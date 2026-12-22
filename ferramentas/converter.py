#!/usr/bin/env python3
"""Converte atos normativos (doc/docx/pdf/xls/ppt/zip...) em Markdown com cabeçalho YAML.

Uso: converter.py <raiz_origem> <raiz_destino> [subpasta]
 - raiz_origem: pasta com os originais (ex.: /mnt/user-data/uploads/Legislação - Claude)
 - raiz_destino: pasta do repositório
Arquivos já convertidos (md existente) são pulados. Gera log em <destino>/../conversao_log.jsonl
"""
import sys, os, re, json, shutil, subprocess, tempfile, zipfile, datetime, unicodedata
from pathlib import Path

SRC = Path(sys.argv[1]); DST = Path(sys.argv[2])
SUB = sys.argv[3] if len(sys.argv) > 3 else ""
LOG = Path("/home/claude/conversao_log.jsonl")

IGNORAR_EXT = {".db", ".ini", ".dot", ".dotx", ".tmp", ".lnk", ".doc#"}
OFFICE_CONV = {".doc": "docx", ".docm": "docx", ".odt": "docx", ".rtf": "docx", ".wpd": "docx",
               ".xls": "xlsx", ".ods": "xlsx", ".ppt": "pptx", ".pps": "pptx", ".odp": "pptx"}
DIRETO = {".docx", ".xlsx", ".pptx", ".pdf", ".html", ".htm", ".txt", ".csv"}

TIPOS = [
    (r"\blei\s*comp(?:lementar)?\.?|\blei\.?\s*com\.?|\blc\b", "Lei Complementar"),
    (r"\bdec(?:reto)?\.?\b", "Decreto"),
    (r"\bproj(?:eto)?\.?\s*(?:de\s*)?lei", "Projeto de Lei"),
    (r"\blei\b", "Lei"),
]

def tipo_padrao(rel: Path):
    top = rel.parts[0].lower() if rel.parts else ""
    if "complementar" in top: return "Lei Complementar"
    if "decreto" in top: return "Decreto"
    if top.startswith("lei"): return "Lei"
    return "Ato normativo"

def metadados(rel: Path):
    nome = rel.stem
    meta = {"titulo": nome}
    tipo = None
    for pat, t in TIPOS:
        if re.match(r"\s*" + pat, nome, re.I):
            tipo = t; break
    meta["tipo"] = tipo or tipo_padrao(rel)
    m = re.search(r"(?:n[º°o.]*\s*)?(\d{1,5})[\s./_-]+((?:19|20)\d{2}|\d{2})\b", nome)
    if m:
        meta["numero"] = m.group(1).lstrip("0") or "0"
        ano = m.group(2)
        if len(ano) == 2: ano = ("19" if int(ano) > 30 else "20") + ano
        meta["ano"] = int(ano)
    else:
        a = re.search(r"\b((?:19|20)\d{2})\b", str(rel))
        if a: meta["ano"] = int(a.group(1))
    if re.search(r"anexo", str(rel), re.I): meta["anexo"] = True
    if re.search(r"n[ãa]o[\s-]*vigente|revogad", str(rel), re.I): meta["situacao_indicada"] = "revogada/não vigente (conforme nome do arquivo ou pasta)"
    return meta

def yaml_val(v):
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, int): return str(v)
    return json.dumps(str(v), ensure_ascii=False)

def cabecalho(meta):
    linhas = ["---"] + [f"{k}: {yaml_val(v)}" for k, v in meta.items()] + ["---", ""]
    return "\n".join(linhas)

def run(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

def office_para_moderno(arq: Path, tmp: Path):
    alvo = OFFICE_CONV[arq.suffix.lower()]
    prof = tmp / "lo_profile"
    r = run(["soffice", f"-env:UserInstallation=file://{prof}", "--headless", "--convert-to", alvo,
             "--outdir", str(tmp), str(arq)], timeout=300)
    saida = tmp / (arq.stem + "." + alvo)
    if not saida.exists():
        raise RuntimeError("LibreOffice falhou: " + (r.stderr or r.stdout)[-300:])
    return saida

def planilha_md(arq: Path):
    import pandas as pd
    partes = []
    for nome, df in pd.read_excel(arq, sheet_name=None, header=None, dtype=str).items():
        def cel(v):
            s = re.sub(r"\s+", " ", str(v)).strip().replace("|", "/")
            if re.fullmatch(r"-?\d+\.\d{3,}", s):      # valores calculados: 2 casas, como no Excel
                s = f"{float(s):.2f}"
            return s
        df = df.fillna("").map(cel)
        df = df.loc[(df != "").any(axis=1), (df != "").any(axis=0)]
        if df.empty: continue
        partes.append(f"## {nome}\n")
        linhas = df.values.tolist()
        larg = len(linhas[0])
        partes.append("| " + " | ".join(linhas[0]) + " |")
        partes.append("|" + " --- |" * larg)
        for l in linhas[1:]:
            partes.append("| " + " | ".join(l) + " |")
        partes.append("")
    return "\n".join(partes)

def markitdown(arq: Path):
    if arq.suffix.lower() == ".xlsx":
        return planilha_md(arq)
    r = run(["markitdown", str(arq)], timeout=600)
    if r.returncode != 0:
        raise RuntimeError("markitdown falhou: " + r.stderr[-300:])
    return r.stdout

def paginas_pdf(arq: Path):
    r = run(["pdfinfo", str(arq)])
    m = re.search(r"Pages:\s+(\d+)", r.stdout)
    return int(m.group(1)) if m else 0

def ocr_pdf(arq: Path, tmp: Path):
    img = tmp / "pg"
    run(["pdftoppm", "-r", "300", "-gray", "-png", str(arq), str(img)], timeout=3600)
    textos = []
    for p in sorted(tmp.glob("pg-*.png"), key=lambda x: int(re.findall(r"(\d+)\.png$", x.name)[0])):
        r = run(["tesseract", str(p), "-", "-l", "por", "--psm", "3"], timeout=600)
        textos.append(r.stdout.strip())
        p.unlink()
    return "\n\n---\n\n".join(textos)

def limpar(md: str):
    md = re.sub(r"!\[[^\]]*\]\(data:[^)]*\)", "", md)          # imagens embutidas
    md = re.sub(r"\n{3,}", "\n\n", md)
    md = md.replace("\u00a0", " ")
    return md.strip() + "\n"

def converter_arquivo(arq: Path, rel: Path):
    ext = arq.suffix.lower()
    meta = metadados(rel)
    meta["arquivo_original"] = str(rel)
    meta["formato_original"] = ext.lstrip(".")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        alvo = arq
        if ext in OFFICE_CONV:
            alvo = office_para_moderno(arq, tmp)
        texto = markitdown(alvo)
        metodo = "extracao_texto"
        if ext == ".pdf":
            pgs = paginas_pdf(arq)
            util = len(re.sub(r"\s", "", texto))
            if pgs and util / pgs < 200:   # pouco texto por página -> provavelmente escaneado
                texto = ocr_pdf(arq, tmp)
                metodo = "ocr"
            meta["paginas"] = pgs
    meta["metodo_conversao"] = metodo
    if metodo == "ocr":
        meta["aviso"] = "Texto obtido por OCR de documento escaneado; pode conter erros de leitura. Confira no original."
    meta["data_conversao"] = datetime.date.today().isoformat()
    corpo = limpar(texto)
    return cabecalho(meta) + f"# {meta['titulo']}\n\n" + corpo, metodo, len(corpo)

def destino_para(rel: Path):
    return DST / rel.with_suffix(rel.suffix.lower().replace(".", "_", 0) and ".md")

def log(d):
    with open(LOG, "a") as f: f.write(json.dumps(d, ensure_ascii=False) + "\n")

def processar(arq: Path, rel: Path):
    ext = arq.suffix.lower()
    if arq.name.startswith("~$") or ext in IGNORAR_EXT or arq.name.lower() in ("thumbs.db", "desktop.ini"):
        return
    if ext == ".zip":
        with tempfile.TemporaryDirectory() as t:
            try:
                with zipfile.ZipFile(arq) as z:
                    for info in z.infolist():
                        try: info.filename = info.filename.encode("cp437").decode("cp850") if not info.flag_bits & 0x800 else info.filename
                        except Exception: pass
                        z.extract(info, t)
            except Exception as e:
                log({"arquivo": str(rel), "status": "erro", "erro": f"zip: {e}"}); return
            base = Path(t)
            filhos = list(base.iterdir())
            if len(filhos) == 1 and filhos[0].is_dir():   # zip com pasta raiz única -> evita pasta duplicada
                base = filhos[0]
            for f in sorted(base.rglob("*")):
                if f.is_file():
                    processar(f, rel.with_suffix("") / f.relative_to(base))
        return
    if ext not in OFFICE_CONV and ext not in DIRETO:
        log({"arquivo": str(rel), "status": "ignorado", "erro": f"formato {ext}"}); return
    # mesmo nome com extensões diferentes (ex.: .doc e .pdf) -> mantém a extensão no nome do .md
    out = DST / rel.parent / (rel.stem + ".md")
    irmaos = [p for p in arq.parent.glob(glob_escape(arq.stem) + ".*") if p != arq and p.suffix.lower() not in IGNORAR_EXT]
    if irmaos:
        out = DST / rel.parent / (rel.stem + f" ({ext.lstrip('.')}).md")
    if out.exists():
        return
    try:
        md, metodo, n = converter_arquivo(arq, rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        st = "ok" if n > 80 else "vazio"
        log({"arquivo": str(rel), "saida": str(out.relative_to(DST)), "status": st, "metodo": metodo, "caracteres": n})
    except Exception as e:
        log({"arquivo": str(rel), "status": "erro", "erro": str(e)[:400]})

def glob_escape(s):
    return re.sub(r"([\[\]*?])", r"[\1]", s)

if __name__ == "__main__":
    raiz = SRC / SUB if SUB else SRC
    for arq in sorted(raiz.rglob("*")):
        if arq.is_file():
            processar(arq, arq.relative_to(SRC))
