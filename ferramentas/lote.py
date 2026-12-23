#!/usr/bin/env python3
"""Conversão em massa (rápida) de uma pasta para Markdown.

Uso: lote.py <raiz_fonte> <repo> <subpasta> [workers]
 1) converte .doc/.docm/.odt/.rtf/.xls/.ppt em lote com LibreOffice (vários arquivos por chamada);
 2) converte tudo com MarkItDown em processo (sem abrir um programa por arquivo);
 3) PDF escaneado: OCR, exceto se houver versão Word do mesmo ato na pasta (aí o PDF é pulado);
 4) pula o que já existe no repositório. Log em /home/claude/lote_<subpasta>.jsonl
"""
import sys, os, re, json, subprocess, hashlib, datetime, shutil, zipfile, tempfile
from pathlib import Path
from multiprocessing import Pool

FONTE, REPO, SUB = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
WORKERS = int(sys.argv[4]) if len(sys.argv) > 4 else 2
TMP = Path("/home/claude/tmpconv") / SUB
LOG = Path(f"/home/claude/lote_{SUB}.jsonl")
IGNORAR = {".db", ".ini", ".dot", ".dotx", ".tmp", ".lnk", ".shs", ".doc#", ".rar", ".bak", ".wbk"}
OFFICE = {".doc": "docx", ".docm": "docx", ".odt": "docx", ".rtf": "docx", ".wpd": "docx",
          ".xls": "xlsx", ".ods": "xlsx", ".ppt": "pptx", ".pps": "pptx", ".odp": "pptx"}
DIRETO = {".docx", ".xlsx", ".pptx", ".pdf", ".htm", ".html", ".txt", ".csv"}
WORD = {".doc", ".docx", ".docm", ".odt", ".rtf"}

def chave_tmp(arq: Path):
    h = hashlib.md5(str(arq).encode()).hexdigest()[:16]
    return TMP / f"{h}.{OFFICE[arq.suffix.lower()]}"

def saida_md(arq: Path, rel: Path):
    irmaos = [p for p in arq.parent.iterdir() if p != arq and p.stem == arq.stem and p.suffix.lower() not in IGNORAR]
    nome = rel.stem + (f" ({arq.suffix.lower().lstrip('.')})" if irmaos else "") + ".md"
    return REPO / rel.parent / nome

def tem_word_irmao(arq: Path):
    """Há versão Word do mesmo ato? (mesmo nome, ou mesmo nº/ano no início do nome)."""
    for p in arq.parent.iterdir():
        if p.suffix.lower() in WORD and (p.stem == arq.stem or chave_ato(p.name) == chave_ato(arq.name) != None):
            return True
    return False

def chave_ato(nome):
    m = re.search(r"(\d{1,5})[\s./_-]+((?:19|20)\d{2})(?!\d)", nome)
    return (m.group(1).lstrip("0"), m.group(2)) if m else None

def coletar():
    itens = []
    for arq in sorted((FONTE / SUB).rglob("*")):
        if not arq.is_file() or arq.name.startswith("~$") or arq.name.lower() in ("thumbs.db", "desktop.ini"):
            continue
        ext = arq.suffix.lower()
        rel = arq.relative_to(FONTE)
        if re.search(r"xxxx|x\.xxx|zzzz", arq.name, re.I) or re.match(r"(?i)minuta", arq.name) \
                or any(p.upper() == "MINUTAS" for p in rel.parts):
            log({"arquivo": str(rel), "status": "ignorado", "motivo": "minuta (sem número)"}); continue
        if ext in IGNORAR or (ext not in OFFICE and ext not in DIRETO and ext != ".zip"):
            log({"arquivo": str(rel), "status": "ignorado", "motivo": ext}); continue
        itens.append((arq, rel))
    return itens

def log(d):
    with open(LOG, "a") as f: f.write(json.dumps(d, ensure_ascii=False) + "\n")

# ---------- 1) LibreOffice em lote ----------
def lo_lote(args):
    idx, arquivos = args
    perfil = f"/tmp/lo_perfil_{idx}"
    porext = {}
    for a in arquivos: porext.setdefault(OFFICE[a.suffix.lower()], []).append(a)
    for alvo, lst in porext.items():
        # copia com nome único (hash) para não colidir nomes iguais de pastas diferentes
        with tempfile.TemporaryDirectory() as t:
            links = []
            for a in lst:
                dst = Path(t) / (chave_tmp(a).stem + a.suffix.lower())
                try: os.symlink(a, dst)
                except FileExistsError: pass
                links.append(dst)
            for i in range(0, len(links), 40):
                subprocess.run(["soffice", f"-env:UserInstallation=file://{perfil}", "--headless", "--convert-to", alvo,
                                "--outdir", str(TMP)] + [str(x) for x in links[i:i + 40]],
                               capture_output=True, timeout=1800)
    return len(arquivos)

# ---------- 2) conversão ----------
_md = None
def md_conv(path):
    global _md
    if _md is None:
        from markitdown import MarkItDown
        _md = MarkItDown()
    return _md.convert(str(path)).text_content

def planilha_md(arq):
    import pandas as pd
    partes = []
    for nome, df in pd.read_excel(arq, sheet_name=None, header=None, dtype=str).items():
        def cel(v):
            s = re.sub(r"\s+", " ", str(v)).strip().replace("|", "/")
            if re.fullmatch(r"-?\d+\.\d{3,}", s): s = f"{float(s):.2f}"
            return s
        df = df.fillna("").map(cel)
        df = df.loc[(df != "").any(axis=1), (df != "").any(axis=0)]
        if df.empty: continue
        L = df.values.tolist()
        partes += [f"## {nome}\n", "| " + " | ".join(L[0]) + " |", "|" + " --- |" * len(L[0])]
        partes += ["| " + " | ".join(l) + " |" for l in L[1:]] + [""]
    return "\n".join(partes)

def pdf_info(arq):
    out = subprocess.run(["pdfinfo", str(arq)], capture_output=True, text=True).stdout
    m = re.search(r"Pages:\s+(\d+)", out)
    return int(m.group(1)) if m else 0

def ocr(arq):
    textos = []
    with tempfile.TemporaryDirectory() as t:
        n = pdf_info(arq)
        for pg in range(1, n + 1):
            subprocess.run(["pdftoppm", "-f", str(pg), "-l", str(pg), "-r", "250", "-gray", "-png", str(arq), f"{t}/p"],
                           capture_output=True, timeout=600)
            for p in Path(t).glob("p*.png"):
                r = subprocess.run(["tesseract", str(p), "-", "-l", "por"], capture_output=True, text=True, timeout=600)
                textos.append(r.stdout.strip()); p.unlink()
    return "\n\n---\n\n".join(textos)

def texto_grande(arq):
    with tempfile.TemporaryDirectory() as t:
        os.symlink(arq, f"{t}/a{arq.suffix.lower()}")
        subprocess.run(["soffice", f"-env:UserInstallation=file://{t}/lo", "--headless", "--convert-to",
                        "txt:Text (encoded):UTF8", "--outdir", t, f"{t}/a{arq.suffix.lower()}"], capture_output=True, timeout=900)
        f = Path(t) / "a.txt"
        return f.read_text(errors="replace").lstrip("\ufeff") if f.exists() else ""

def ocr_docx(docx):
    textos = []
    with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(docx) as z:
        midias = [i for i in z.infolist() if "/media/" in i.filename and i.file_size > 20000
                  and i.filename.lower().endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif"))]
        for i in sorted(midias, key=lambda x: x.filename):
            p = Path(t) / Path(i.filename).name
            p.write_bytes(z.read(i))
            r = subprocess.run(["tesseract", str(p), "-", "-l", "por"], capture_output=True, text=True, timeout=600)
            textos.append(r.stdout.strip())
    return "\n\n---\n\n".join(x for x in textos if x)

def limpar(md):
    md = re.sub(r"!\[[^\]]*\]\(data:[^)]*\)", "", md)
    md = md.replace("\u00a0", " ")
    return re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"

def cab(meta):
    def v(x):
        if isinstance(x, bool): return "true" if x else "false"
        if isinstance(x, int): return str(x)
        return json.dumps(str(x), ensure_ascii=False)
    return "---\n" + "\n".join(f"{k}: {v(x)}" for k, x in meta.items()) + "\n---\n"

PULAR = set()
for _f in Path("/home/claude").glob(f"lote_{SUB}*.jsonl"):
    for _l in open(_f):
        _x = json.loads(_l)
        if _x["status"] in ("pulado", "erro") and not re.search(r"mapa|planta|prancha|croqui|anexo|per[ií]metro|zoneamento", _x["arquivo"], re.I):
            PULAR.add(_x["arquivo"])

def converter(item):
    arq, rel = item
    out = saida_md(arq, rel)
    if out.exists() or str(rel) in PULAR: return None
    ext = arq.suffix.lower()
    meta = {"titulo": rel.stem}
    if re.search(r"anexo", str(rel), re.I): meta["anexo"] = True
    if re.search(r"n[ãa]o[\s-]*vigente|revogad", str(rel), re.I):
        meta["situacao_indicada"] = "revogada/não vigente (conforme nome do arquivo ou pasta)"
    meta["arquivo_original"] = str(rel); meta["formato_original"] = ext.lstrip(".")
    metodo = "extracao_texto"
    try:
        if ext in WORD and arq.stat().st_size > 30_000_000:
            texto = texto_grande(arq)              # Word gigante (imagens): extrai só o texto via LibreOffice
        elif ext in OFFICE:
            alvo = chave_tmp(arq)
            if not alvo.exists():
                return {"arquivo": str(rel), "status": "erro", "erro": "LibreOffice não converteu"}
            texto = planilha_md(alvo) if alvo.suffix == ".xlsx" else md_conv(alvo)
            if alvo.suffix == ".docx" and len(re.sub(r"\W", "", re.sub(r"!\[[^\]]*\]\([^)]*\)", "", texto))) < 150:
                t2 = ocr_docx(alvo)            # Word que contém só a imagem escaneada do ato
                if len(t2.strip()) > 80:
                    texto, metodo = t2, "ocr"
                    meta["aviso"] = "Documento Word com o ato escaneado em imagem; texto obtido por OCR, pode conter erros. Confira no original."
        elif ext == ".xlsx":
            texto = planilha_md(arq)
        elif ext == ".txt":
            b = arq.read_bytes()
            try: texto = b.decode("utf-8")
            except UnicodeDecodeError: texto = b.decode("cp1252", "replace")
        elif ext == ".pdf":
            texto = md_conv(arq)
            pgs = pdf_info(arq); meta["paginas"] = pgs
            if pgs and len(re.sub(r"\s", "", texto)) / pgs < 200:
                if tem_word_irmao(arq) and not meta.get("anexo") and not re.search(r"mapa|planta|prancha|croqui|anexo|per[ií]metro|zoneamento", arq.name, re.I):
                    return {"arquivo": str(rel), "status": "pulado", "motivo": "PDF escaneado com versão Word do mesmo ato"}
                texto = ocr(arq); metodo = "ocr"
                meta["aviso"] = "Texto obtido por OCR de documento escaneado; pode conter erros de leitura. Confira no original."
        else:
            texto = md_conv(arq)
    except Exception as e:
        return {"arquivo": str(rel), "status": "erro", "erro": str(e)[:300]}
    meta["metodo_conversao"] = metodo
    meta["data_conversao"] = datetime.date.today().isoformat()
    corpo = limpar(texto)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(cab(meta) + f"# {rel.stem}\n\n" + corpo, encoding="utf-8")
    return {"arquivo": str(rel), "status": "ok" if len(corpo) > 80 else "vazio", "metodo": metodo, "caracteres": len(corpo)}

def expandir_zips(itens):
    novos = []
    for arq, rel in itens:
        if arq.suffix.lower() != ".zip":
            novos.append((arq, rel)); continue
        destino = arq.with_suffix("")
        if not destino.exists():
            try:
                with zipfile.ZipFile(arq) as z:
                    for i in z.infolist():
                        n = i.filename if i.flag_bits & 0x800 else i.filename
                        z.extract(i, destino)
            except Exception as e:
                log({"arquivo": str(rel), "status": "erro", "erro": f"zip: {e}"}); continue
        for f in sorted(destino.rglob("*")):
            if f.is_file() and f.suffix.lower() not in IGNORAR and (f.suffix.lower() in OFFICE or f.suffix.lower() in DIRETO):
                novos.append((f, f.relative_to(FONTE)))
    return novos

if __name__ == "__main__":
    TMP.mkdir(parents=True, exist_ok=True)
    itens = expandir_zips(coletar())
    pend_lo = [a for a, r in itens if a.suffix.lower() in OFFICE and not chave_tmp(a).exists()
               and not saida_md(a, r).exists()]
    print(f"{len(itens)} arquivos; {len(pend_lo)} para LibreOffice", flush=True)
    if pend_lo:
        fatias = [(i, pend_lo[i::WORKERS]) for i in range(WORKERS)]
        with Pool(WORKERS) as p:
            p.map(lo_lote, fatias)
    print("LibreOffice concluído", flush=True)
    feitos = 0
    with Pool(WORKERS) as p:
        for r in p.imap_unordered(converter, itens, chunksize=4):
            if r: log(r)
            feitos += 1
            if feitos % 500 == 0: print(f"{feitos}/{len(itens)}", flush=True)
    print("fim", flush=True)
