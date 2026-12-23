#!/usr/bin/env python3
"""Extrai imagens leves (JPEG) de anexos visuais (mapas, plantas, pranchas, escaneados)
e liga cada imagem ao .md correspondente.

Uso: imagens.py <raiz_origem> <repo> <subpasta>
Regras:
 - PDF: vira imagem página a página se for visual (nome de mapa/prancha/perímetro/zoneamento/viário/OUC,
   página maior que A3, muitas imagens por página, ou anexo com pouco texto -> escaneado).
 - Word (doc/docx/docm/odt): extrai imagens embutidas grandes; descarta brasão/timbre
   (imagem que se repete em 3+ documentos) e imagens pequenas.
 - ZIP: processa o conteúdo.
Saída: pasta "<nome do md> - imagens/" ao lado do .md; o .md ganha `imagens:` no cabeçalho
e uma seção "## Imagens" com os links.
"""
import sys, re, json, hashlib, shutil, subprocess, tempfile, zipfile, collections
from pathlib import Path
from urllib.parse import quote
from PIL import Image
Image.MAX_IMAGE_PIXELS = None

SRC, REPO, SUB = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
MAPA_RE = re.compile(r"mapa|prancha|planta|croqui|per[ií]metro|zoneamento|vi[aá]rio|\bOUC\b|_OUC", re.I)
WORD = {".doc", ".docx", ".docm", ".odt"}
LADO_MAPA, Q_MAPA = 3500, 70        # mapas: legíveis, mas leves
LADO_DOC, Q_DOC = 1600, 60          # páginas escaneadas
LOG = Path("/home/claude/imagens_log.jsonl")
try:    # brasões/timbres já conhecidos (repetidos em 3+ documentos do acervo)
    TIMBRES = set(json.load(open(Path(sys.argv[2]) / "ferramentas" / "timbres.json")))
except Exception:
    TIMBRES = set()

def run(cmd, timeout=900):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

IGN = {".db", ".ini", ".dot", ".dotx", ".tmp", ".lnk", ".shs", ".doc#", ".rar", ".bak", ".wbk"}
def md_para(arq: Path, rel: Path):
    """Mesmo caminho de .md que o converter.py / lote.py geram."""
    ext = arq.suffix.lower()
    irmaos = [p for p in arq.parent.iterdir() if p != arq and p.stem == arq.stem and p.suffix.lower() not in IGN]
    nome = rel.stem + (f" ({ext.lstrip('.')})" if irmaos else "") + ".md"
    return REPO / rel.parent / nome

def salvar_jpeg(img: Image.Image, destino: Path, lado, q):
    if img.mode not in ("RGB", "L"):
        fundo = Image.new("RGB", img.size, "white")
        try: fundo.paste(img, mask=img.convert("RGBA").split()[-1])
        except Exception: fundo = img.convert("RGB")
        img = fundo
    img.thumbnail((lado, lado), Image.LANCZOS)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "JPEG", quality=q, optimize=False, progressive=True)

# ---------- PDF ----------
def pdf_visual(arq: Path, rel: Path):
    info = run(["pdfinfo", str(arq)]).stdout
    m = re.search(r"Pages:\s+(\d+)", info); n = int(m.group(1)) if m else 0
    s = re.search(r"Page size:\s+([\d.]+) x ([\d.]+)", info)
    maior = max(float(s.group(1)), float(s.group(2))) if s else 0
    texto = run(["pdftotext", str(arq), "-"]).stdout
    tpp = len(re.sub(r"\s", "", texto)) / max(n, 1)
    nimg = max(run(["pdfimages", "-list", str(arq)]).stdout.count("\n") - 2, 0)
    nome = str(rel)
    eh_mapa = bool(MAPA_RE.search(arq.name)) or maior > 1000 or nimg / max(n, 1) > 20
    escaneado_anexo = tpp < 300 and re.search(r"anex", nome, re.I)
    if tpp >= 500 and re.search(r"memorial|memoriais|tabela", arq.name, re.I):
        return None          # texto já extraído; imagem não acrescenta
    if not (eh_mapa or escaneado_anexo):
        return None
    if not eh_mapa and n > 40:
        return None          # anexo escaneado longo (ex.: PPA/LOA): fica só o texto do OCR
    return n, maior, eh_mapa

def imagens_pdf(arq: Path, pasta: Path, n, maior, eh_mapa):
    lado, q = (LADO_MAPA, Q_MAPA) if eh_mapa else (LADO_DOC, Q_DOC)
    dpi = max(50, min(200, int(lado / (maior / 72))))
    saidas = []
    with tempfile.TemporaryDirectory() as t:
        for pg in range(1, n + 1):
            run(["pdftoppm", "-f", str(pg), "-l", str(pg), "-r", str(dpi), "-png", str(arq), f"{t}/p"])
            png = sorted(Path(t).glob("p*.png"))
            if not png: continue
            destino = pasta / f"pagina-{pg:03d}.jpg"
            with Image.open(png[0]) as im:
                salvar_jpeg(im, destino, lado, q)
            png[0].unlink()
            saidas.append(destino)
    return saidas

# ---------- Word ----------
def midias_word(arq: Path, tmp: Path):
    alvo = arq
    try:
        cache = Path("/home/claude/tmpconv") / arq.relative_to(SRC).parts[0] / (hashlib.md5(str(arq).encode()).hexdigest()[:16] + ".docx")
    except ValueError:
        cache = Path("/nao/existe")
    if arq.suffix.lower() != ".docx" and cache.exists():
        alvo = cache
    elif arq.suffix.lower() != ".docx":
        run(["soffice", f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to", "docx",
             "--outdir", str(tmp), str(arq)], timeout=600)
        alvo = tmp / (arq.stem + ".docx")
        if not alvo.exists(): return []
    res = []
    try:
        z = zipfile.ZipFile(alvo)
    except Exception:
        return []
    for i in z.infolist():
        if "/media/" not in i.filename: continue
        dados = z.read(i)
        res.append((Path(i.filename).name, dados))
    return res

def para_imagem(nome, dados, tmp: Path):
    ext = Path(nome).suffix.lower()
    f = tmp / ("m_" + hashlib.md5(dados).hexdigest()[:10] + ext)
    f.write_bytes(dados)
    if ext in (".wmf", ".emf"):
        run(["soffice", f"-env:UserInstallation=file://{tmp}/lo", "--headless", "--convert-to", "png",
             "--outdir", str(tmp), str(f)], timeout=300)
        f = f.with_suffix(".png")
        if not f.exists(): return None
    try:
        im = Image.open(f); im.load(); return im
    except Exception:
        return None

def log(d):
    with open(LOG, "a") as fh: fh.write(json.dumps(d, ensure_ascii=False) + "\n")

def anexar_ao_md(md: Path, imgs):
    if not md.exists() or not imgs: return
    txt = md.read_text(encoding="utf-8")
    txt = re.sub(r"\n## Imagens do documento\n.*", "\n", txt, flags=re.S).rstrip() + "\n"
    txt = re.sub(r"^(imagens|pasta_imagens): .*\n", "", txt, flags=re.M)
    pasta_rel = imgs[0].parent.relative_to(md.parent)
    txt = txt.replace("\n---\n", f"\nimagens: {len(imgs)}\npasta_imagens: {json.dumps(str(imgs[0].parent.relative_to(REPO)), ensure_ascii=False)}\n---\n", 1)
    linhas = ["", "## Imagens do documento", "",
              f"Este anexo é visual (mapa, planta ou documento escaneado). Imagens em `{pasta_rel}/`:", ""]
    for i, im in enumerate(imgs, 1):
        url = quote(f"{pasta_rel}/{im.name}")
        linhas.append(f"![{md.stem} – imagem {i}]({url})")
    md.write_text(txt + "\n".join(linhas) + "\n", encoding="utf-8")

def pasta_de(md: Path):
    return md.with_name(md.stem + " - imagens")

# ---------- principal ----------
def coletar(raiz: Path, base_rel: Path, itens):
    for arq in sorted(raiz.rglob("*")):
        if not arq.is_file() or arq.name.startswith("~$"): continue
        rel = base_rel / arq.relative_to(raiz)
        ext = arq.suffix.lower()
        if ext == ".zip":
            t = Path(tempfile.mkdtemp())
            with zipfile.ZipFile(arq) as z: z.extractall(t)
            filhos = list(t.iterdir())
            b = filhos[0] if len(filhos) == 1 and filhos[0].is_dir() else t
            coletar(b, rel.with_suffix(""), itens)
        elif ext == ".pdf" or ext in WORD:
            itens.append((arq, rel))

def main():
    itens = []
    raiz = SRC / SUB
    coletar(raiz, Path(SUB), itens)
    # 1) PDFs
    for arq, rel in itens:
        if arq.suffix.lower() != ".pdf": continue
        md = md_para(arq, rel)
        if not md.exists(): continue
        if pasta_de(md).exists(): continue        # já processado
        v = pdf_visual(arq, rel)
        if not v: continue
        pasta = pasta_de(md)
        if pasta.exists(): shutil.rmtree(pasta)
        imgs = imagens_pdf(arq, pasta, *v)
        anexar_ao_md(md, imgs)
        log({"arquivo": str(rel), "tipo": "pdf", "imagens": len(imgs), "mapa": v[2]})
    # 2) Word: 1ª passada só conta repetições (brasão/timbre); 2ª passada extrai as que valem
    contagem = collections.Counter()
    docs = []
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for arq, rel in itens:
            if arq.suffix.lower() not in WORD: continue
            md = md_para(arq, rel)
            if not md.exists(): continue
            hs = set()
            for nome, dados in midias_word(arq, tmp):
                hs.add(hashlib.md5(dados).hexdigest())
            if hs:
                contagem.update(hs); docs.append((arq, rel, md))
        for arq, rel, md in docs:
            boas, vistos = [], set()
            for nome, dados in midias_word(arq, tmp):
                h = hashlib.md5(dados).hexdigest()
                if h in vistos or contagem[h] >= 3 or h in TIMBRES: continue
                vistos.add(h)
                if len(dados) < 40_000 and not nome.lower().endswith((".wmf", ".emf")): continue
                im = para_imagem(nome, dados, tmp)
                if im is None: continue
                if im.width * im.height < 250_000 or min(im.size) < 300: continue
                boas.append(im)
            if not boas: continue
            pasta = pasta_de(md)
            if pasta.exists(): shutil.rmtree(pasta)
            imgs = []
            for i, im in enumerate(boas, 1):
                destino = pasta / f"imagem-{i:02d}.jpg"
                salvar_jpeg(im, destino, LADO_MAPA, Q_MAPA); imgs.append(destino)
            anexar_ao_md(md, imgs)
            log({"arquivo": str(rel), "tipo": "word", "imagens": len(imgs)})

if __name__ == "__main__":
    main()
