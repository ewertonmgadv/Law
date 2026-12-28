#!/usr/bin/env python3
"""Gera indice.json (todos os arquivos) e índices descritivos em Markdown:
INDICE.md (resumo + links) e indices/<tipo>.md (uma tabela por tipo, com ementa e link do portal)."""
import json, re, sys
from pathlib import Path

REPO = Path(sys.argv[1])
EXCLUIR = [a.split("=",1)[1] for a in sys.argv[2:] if a.startswith("--excluir=")]
itens = []
for md in sorted(REPO.rglob("*.md")):
    rel = md.relative_to(REPO)
    if rel.parts[0].startswith(".") or rel.parts[0] in ["indices", "ferramentas", "Fichas"] + EXCLUIR or rel.name in ("README.md", "INDICE.md"):
        continue
    txt = md.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"---\n(.*?)\n---\n", txt, re.S)
    meta = {}
    if m:
        for linha in m.group(1).splitlines():
            k, _, v = linha.partition(": ")
            try: meta[k] = json.loads(v)
            except Exception: meta[k] = v
    meta["caminho"] = str(rel)
    itens.append(meta)

(REPO / "indice.json").write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")

def num(i):
    return int(i["numero"]) if str(i.get("numero", "")).isdigit() else 0
def url(c):
    return "../" + c.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
def cel(s):
    return str(s or "").replace("|", "/").replace("\n", " ")

ordem_tipos = ["Lei Orgânica", "Lei Complementar", "Lei Ordinária", "Decreto", "Regimento Interno"]
tipos = sorted({i.get("tipo", "Outros") for i in itens}, key=lambda t: (ordem_tipos.index(t) if t in ordem_tipos else 99, t))
(REPO / "indices").mkdir(exist_ok=True)
resumo = ["# Índice dos atos normativos de Lucas do Rio Verde (MT)", "",
          "Gerado automaticamente a partir do cabeçalho de cada arquivo. Ementa, número e data foram extraídos "
          "do próprio texto do ato; quando não foi possível, usa-se o nome do arquivo.", "",
          "| Tipo | Atos | Anexos | Índice |", "| --- | --- | --- | --- |"]
for t in tipos:
    grupo = [i for i in itens if i.get("tipo", "Outros") == t]
    princ = sorted([i for i in grupo if not i.get("anexo")], key=lambda i: (i.get("ano") or 0, num(i), i["caminho"]))
    anex = sorted([i for i in grupo if i.get("anexo")], key=lambda i: i["caminho"])
    slug = re.sub(r"[^a-z]+", "-", t.lower().replace("ó", "o").replace("á", "a").replace("â", "a")).strip("-")
    resumo.append(f"| {t} | {len(princ)} | {len(anex)} | [indices/{slug}.md](indices/{slug}.md) |")
    L = [f"# {t} — índice descritivo", "", f"{len(princ)} atos e {len(anex)} anexos. "
         "Colunas: número, ano, data, ementa (ou título do arquivo), link do portal leis.org e arquivo no repositório.", "",
         "| Nº | Ano | Data | Ementa | Portal | Arquivo | Obs. |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for i in princ:
        obs = []
        if i.get("metodo_conversao") == "ocr": obs.append("OCR")
        if i.get("situacao_indicada"): obs.append("revogada/não vigente?")
        if i.get("imagens"): obs.append(f"{i['imagens']} img")
        ementa = cel(i.get("ementa") or i.get("titulo"))
        portal = f"[abrir]({i['link']})" if i.get("link") else ""
        L.append(f"| {cel(i.get('numero'))} | {cel(i.get('ano'))} | {cel(i.get('data'))} | {ementa} | {portal} | "
                 f"[{cel(Path(i['caminho']).stem)[:60]}]({url(i['caminho'])}) | {', '.join(obs)} |")
    if anex:
        L += ["", "## Anexos", "", "| Nº | Ano | Anexo | Portal | Obs. |", "| --- | --- | --- | --- | --- |"]
        for i in anex:
            obs = [f"{i['imagens']} img"] if i.get("imagens") else []
            portal = f"[abrir]({i['link']})" if i.get("link") else ""
            L.append(f"| {cel(i.get('numero'))} | {cel(i.get('ano'))} | [{cel(i['caminho'])}]({url(i['caminho'])}) | {portal} | {', '.join(obs)} |")
    (REPO / "indices" / f"{slug}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
(REPO / "INDICE.md").write_text("\n".join(resumo) + "\n", encoding="utf-8")
print(len(itens), "itens;", ", ".join(tipos))
