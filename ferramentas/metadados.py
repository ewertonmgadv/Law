#!/usr/bin/env python3
"""Enriquece o cabeçalho YAML de cada .md: tipo, número, ano (pelo texto do ato quando possível),
data, ementa e link do portal leis.org. Também remove duplicatas Word/PDF de conteúdo igual.

Uso: metadados.py <repo> [--dedup]
"""
import sys, re, json, difflib, shutil
from pathlib import Path

REPO = Path(sys.argv[1])
DEDUP = "--dedup" in sys.argv
MESES = {m: i for i, m in enumerate(["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho",
                                     "agosto", "setembro", "outubro", "novembro", "dezembro"], 1)}
SLUG = {"Lei Complementar": ("lei-complementar", "l"), "Lei Ordinária": ("lei-ordinaria", "l"),
        "Decreto": ("decreto", "d")}
VERBOS = r"(Disp[õo]e|Altera|Autoriza|Institui|Cria|Denomina|Concede|Declara|Revoga|Estabelece|Regulamenta|" \
         r"Fixa|Ratifica|Abre|Aprova|Acrescenta|Prorroga|Nomeia|Exonera|Homologa|Reconhece|Define|Organiza|" \
         r"Reestrutura|Determina|Proíbe|Proibe|Torna|Inclui|Modifica|Suplementa|Desafeta|Afeta|Doa|Convoca|" \
         r"Designa|Delega|Credencia|Atualiza|Consolida|Estima|Orça|Orca|Ajusta|Reajusta|Concede|Destina)"

def sem_acento(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

def ler(md):
    t = md.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    meta, corpo = {}, t
    if m:
        corpo = t[m.end():]
        for linha in m.group(1).splitlines():
            k, _, v = linha.partition(": ")
            try: meta[k] = json.loads(v)
            except Exception: meta[k] = v
    return meta, corpo

def gravar(md, meta, corpo):
    def val(v):
        if isinstance(v, bool): return "true" if v else "false"
        if isinstance(v, int): return str(v)
        return json.dumps(str(v), ensure_ascii=False)
    cab = "---\n" + "\n".join(f"{k}: {val(v)}" for k, v in meta.items() if v not in (None, "")) + "\n---\n"
    md.write_text(cab + corpo, encoding="utf-8")

def tipo_por_pasta(rel: Path, meta):
    top = rel.parts[0].lower()
    nome = sem_acento(str(rel)).lower()
    if "complementar" in top: return "Lei Complementar"
    if top.startswith("decreto"): return "Decreto"
    if top.startswith("lei"):
        if "organica" in nome: return "Lei Orgânica"
        if "regimento" in nome: return "Regimento Interno"
        if re.search(r"\blei\.? ?com(p|plementar)?\b", nome): return "Lei Complementar"
        return "Lei Ordinária"
    return meta.get("tipo", "Ato normativo")

CAB_RE = re.compile(r"(LEI\s+COMPLEMENTAR|LEI\s+ORDIN[AÁ]RIA|LEI|DECRETO)\s*(MUNICIPAL\s*)?N[º°oO.\s]*\.?\s*([\d.]{1,7})\s*[/,\-–]?\s*(?:DE\s+)?(\d{1,2}\s+DE\s+\w+\s+DE\s+[\d.]{4,5}|(?:19|20)\d{2}|\d{2})?", re.I)

def do_texto(corpo):
    """número/ano/data/ementa a partir do texto do ato."""
    linhas = [re.sub(r"\*\*|__", "", l).strip(" *#\t") for l in corpo.splitlines()[:120] if l.strip(" *#\t-|")]
    res = {}
    for i, l in enumerate(linhas[:40]):
        m = CAB_RE.match(l)          # só título no início da linha (não citação no meio do texto)
        if m and len(l) <= 110 and re.fullmatch(r"\d{1,2}\.\d{3}|\d{1,5}", m.group(3)) \
                and not re.search(r"aut[óo]grafo|projeto", l, re.I):
            if i <= 8:
                res["numero_texto"] = m.group(3).replace(".", "").lstrip("0") or "0"
            resto = " ".join(linhas[i:i + 3])
            d = re.search(r"(\d{1,2})[º°o]?\s+DE\s+([A-Za-zçÇ]+)\s+DE\s+(\d\.?\d{3})", resto, re.I)
            if d and sem_acento(d.group(2)).lower() in MESES:
                ano = int(d.group(3).replace(".", ""))
                res["data"] = f"{ano:04d}-{MESES[sem_acento(d.group(2)).lower()]:02d}-{int(d.group(1)):02d}"
                res["ano_texto"] = ano
            else:
                y = re.search(r"[/\-]\s*((?:19|20)\d{2})\b", l)
                if y: res["ano_texto"] = int(y.group(1))
            # ementa: próxima linha que começa com verbo típico ou SÚMULA/EMENTA
            for j, l2 in enumerate(linhas[i + 1:i + 12], i + 1):
                l2 = re.sub(r"^(S[ÚU]MULA|EMENTA)\s*:?\s*", "", l2, flags=re.I).strip(" *\"“”")
                if re.match(VERBOS, l2, re.I):
                    for l3 in linhas[j + 1:j + 5]:          # continua frase quebrada (PDF)
                        if l2.rstrip().endswith(".") or re.match(r"(O\s+PREFEITO|A\s+PREFEIT|DECRETA|CONSIDERANDO|Art\.?|A\s+C[ÂA]MARA|[A-ZÁÉÍÓÚÃÕ ]{12,},)", l3):
                            break
                        l2 += " " + l3.strip(" *\"“”")
                    res["ementa"] = re.sub(r"\s+", " ", l2)[:400]
                    break
            break
    if "data" not in res:
        for l in linhas[:25]:
            d = re.search(r"DATA\s*:?\s*(\d{1,2})[º°o]?\s+DE\s+([A-Za-zçÇ]+)\s+DE\s+(\d\.?\d{3})", l, re.I)
            if d and sem_acento(d.group(2)).lower() in MESES:
                ano = int(d.group(3).replace(".", ""))
                res["data"] = f"{ano:04d}-{MESES[sem_acento(d.group(2)).lower()]:02d}-{int(d.group(1)):02d}"
                break
    if "ementa" not in res:
        for j, l in enumerate(linhas[:30]):
            l2 = re.sub(r"^(S[ÚU]MULA|EMENTA)\s*:?\s*", "", l, flags=re.I).strip(" *\"“”")
            if re.match(VERBOS + r"\s", l2) and len(l2) > 25:
                for l3 in linhas[j + 1:j + 5]:
                    if l2.rstrip().endswith(".") or re.match(r"(O\s+PREFEITO|A\s+PREFEIT|DECRETA|CONSIDERANDO|Art\.?|A\s+C[ÂA]MARA|[A-ZÁÉÍÓÚÃÕ ]{12,},)", l3):
                        break
                    l2 += " " + l3.strip(" *\"“”")
                res["ementa"] = re.sub(r"\s+", " ", l2)[:400]; break
    return res

NUM_RE = re.compile(r"(\d{1,5})[\s./_-]+((?:19|20)\d{2}|\d{2})(?!\d)")

def do_nome(rel: Path):
    for parte in [rel.stem] + [p for p in reversed(rel.parts[:-1])]:
        m = NUM_RE.search(parte)
        if m and not re.match(r"(19|20)\d{2}$", m.group(1)):
            ano = m.group(2)
            if len(ano) == 2: ano = ("19" if int(ano) > 30 else "20") + ano
            return m.group(1).lstrip("0") or "0", int(ano)
    # nome curto ("Lei 010", "Decreto 123"): número do nome e ano da pasta mais próxima
    m = re.match(r"\s*(?:lei|dec(?:reto)?|decr|derc)[\s.\-_]*(?:n[º°o.]*\s*)?(\d{1,5})(?!\d)", rel.stem, re.I)
    if m:
        for parte in reversed(rel.parts[:-1]):
            y = re.search(r"\b((?:19|20)\d{2})\b", parte)
            if y: return m.group(1).lstrip("0") or "0", int(y.group(1))
    return None, None

def processar(md: Path):
    meta, corpo = ler(md)
    if not meta: return
    rel = md.relative_to(REPO)
    meta["tipo"] = tipo_por_pasta(rel, meta)
    n_nome, a_nome = do_nome(rel)
    t = do_texto(corpo) if not meta.get("anexo") else {}
    ocr = meta.get("metodo_conversao") == "ocr"
    if ocr and n_nome:                      # OCR lê mal números do cabeçalho: vale o nome do arquivo
        t.pop("numero_texto", None)
    numero = t.get("numero_texto") or n_nome
    if meta.get("numero_manual"):           # número corrigido à mão (ex.: texto com número errado): prevalece
        numero = str(meta["numero_manual"]); t.pop("numero_texto", None)
    ano = (a_nome if ocr and a_nome else None) or t.get("ano_texto") or a_nome
    if t.get("numero_texto") and n_nome and t["numero_texto"] != n_nome:
        meta["numero_nome_arquivo"] = n_nome          # divergência: registra para conferência
    else:
        meta.pop("numero_nome_arquivo", None)
    if numero: meta["numero"] = numero
    if ano: meta["ano"] = ano
    if t.get("data"): meta["data"] = t["data"]
    if t.get("ementa"): meta["ementa"] = t["ementa"]
    if meta["tipo"] in SLUG and numero and ano:
        s, suf = SLUG[meta["tipo"]]
        meta["link"] = f"https://leis.org/prefeitura/mt/lucas-do-rio-verde/lei/{s}/{ano}/{numero}/{suf}"
    else:
        meta.pop("link", None)
    # ordem dos campos
    ordem = ["titulo", "tipo", "numero", "ano", "data", "ementa", "link"]
    novo = {k: meta[k] for k in ordem if k in meta}
    novo.update({k: v for k, v in meta.items() if k not in novo})
    gravar(md, novo, corpo)

def normal(t):
    t = re.sub(r"^---\n.*?\n---\n", "", t, flags=re.S)
    return re.findall(r"\w+", sem_acento(t).lower())

def dedup():
    removidos = []
    for md in sorted(REPO.rglob("* (pdf).md")):
        base = md.name[:-len(" (pdf).md")]
        for ext in ("doc", "docx", "docm", "odt", "rtf"):
            par = md.with_name(f"{base} ({ext}).md")
            if not par.exists(): continue
            if md.with_name(md.stem + " - imagens").exists(): break        # PDF visual: mantém
            a, b = normal(par.read_text(encoding="utf-8")), normal(md.read_text(encoding="utf-8"))
            r = difflib.SequenceMatcher(None, a[:6000], b[:6000], autojunk=False).quick_ratio()
            if r >= 0.90:
                md.unlink(); removidos.append((str(md.relative_to(REPO)), round(r, 3)))
                novo = par.with_name(base + ".md")                         # nome limpo para o que ficou
                if not novo.exists(): par.rename(novo)
            break
    return removidos

if __name__ == "__main__":
    if DEDUP:
        rem = dedup()
        print(len(rem), "PDFs duplicados removidos")
        Path("/home/claude/dedup_log.json").write_text(json.dumps(rem, ensure_ascii=False, indent=1))
    for md in sorted(REPO.rglob("*.md")):
        if md.name in ("README.md", "INDICE.md") or md.relative_to(REPO).parts[0].startswith(".") or md.relative_to(REPO).parts[0] == "Fichas": continue
        processar(md)
