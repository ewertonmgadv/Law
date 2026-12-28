#!/usr/bin/env python3
"""Confere se atos que entraram no acervo depois da última conferência afetam as fichas de Fichas/.

Uso: conferir_fichas.py <repo> [--ficha <nome do arquivo sem .md>] [--gravar]

Para cada ficha, examina os atos com data_conversao >= conferida_em que ainda não estejam em
"atos_vistos" (funciona em clone raso: não depende do histórico do git) e aponta:
  - cita:  o texto do ato novo menciona um ato listado na ficha (com alteração/revogação ou só citação);
  - tema:  o ato novo não cita, mas o texto contém uma palavra-chave da ficha (possível alteração indireta).
É uma triagem: quem decide se a ficha muda é a leitura do ato. Com --gravar, escreve as pendências no
bloco próprio de cada ficha e refaz Fichas/INDICE.md. Imprime um JSON na última linha.
"""
import sys, re, json, unicodedata
from pathlib import Path

REPO = Path(sys.argv[1])
GRAVAR = "--gravar" in sys.argv
SO = sys.argv[sys.argv.index("--ficha") + 1] if "--ficha" in sys.argv else None
PASTA = REPO / "Fichas"
INI, FIM = "<!-- pendencias:inicio -->", "<!-- pendencias:fim -->"
FORA = {"LEIAME.md", "INDICE.md", "MODELO.md"}
TIPO = {"LC": r"(?:lei\s+complementar|lei\s+comp?l?\w{0,3}\.?|lei\s+municipal\s+complementar|\blc\b)",
        "Lei": r"\blei\b(?!\s+(?:municipal\s+)?comp)", "Decreto": r"\bdec(?:reto|\.)?"}
MUDA = re.compile(r"alterad|\baltera|revog|acresc|acrescid|nova redacao|passa(?:m)? a vigorar")

def plano(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.replace("º", "o").replace("°", "o").replace("*", "").lower())

def ler(p):
    t = p.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    meta = {}
    for l in (m.group(1).splitlines() if m else []):
        k, _, v = l.partition(": ")
        try: meta[k] = json.loads(v)
        except Exception: meta[k] = v
    return meta, t

def padrao(ato):
    """'LC 223/2022' -> regex que acha 'Lei Complementar nº 223, de 07 de abril de 2022', 'LC 0223/22'..."""
    m = re.match(r"(LC|Lei|Decreto)\s+(\d+)/(\d{4})$", ato)
    if not m: raise ValueError(f"ato fora do formato 'LC|Lei|Decreto número/ano': {ato}")
    t, n, a = m.groups()
    num = (n[:-3] + r"\.?" + n[-3:]) if len(n) > 3 else n
    tipo = r"(?P<lc>" + TIPO["LC"] + r")|\blei\b" if t == "LC" else TIPO[t]   # LC citada só como "Lei nº 42/2006"
    return re.compile(r"(?:" + tipo + ")" + r"(?:\s+municipal|\s+ordinaria)*\s*(?:n[o.]*\s*)?0*" + num + r"(?!\d|\.\d)(?P<fim>.{0,45})"), a

def cita(texto, ato):
    """None | 'cita' | 'altera ou revoga'. Descarta se o ano logo após o número for outro (ex.: lei federal)."""
    rx, ano = padrao(ato); achou = None
    for m in rx.finditer(texto):
        y = re.search(r"^\s*/\s*(\d{4}|\d{2})\b|\b((?:19|20)\d\d)\b", m.group("fim"))
        if ato.startswith("LC") and not m.group("lc") and not y: continue     # "Lei nº 42" sem ano: ambíguo
        if y:
            v = y.group(1) or y.group(2)
            if v not in (ano, ano[2:]): continue
        if MUDA.search(texto[max(0, m.start() - 160): m.end() + 120]): return "altera ou revoga"
        achou = "cita"
    return achou

indice = json.loads((REPO / "indice.json").read_text(encoding="utf-8"))
saida, erros, linhas, cache = {}, [], [], {}
for f in sorted(PASTA.glob("*.md")):
    if f.name in FORA: continue
    meta, bruto = ler(f)
    try:
        desde, vistos = meta["conferida_em"], set(meta.get("atos_vistos", []))
        for a in meta["atos"]: padrao(a)
    except Exception as e:
        erros.append(f"{f.name}: cabeçalho inválido ({e})"); continue
    linhas.append((f, meta, bruto))
    if SO and f.stem != SO: continue
    chaves = [plano(p) for p in meta.get("palavras_chave", [])]
    pend = []
    for i in indice:
        c = i["caminho"]
        if i.get("data_conversao", "9999") < desde or c in vistos: continue
        if c not in cache:
            try: cache[c] = plano((REPO / c).read_text(encoding="utf-8", errors="replace"))
            except FileNotFoundError: cache[c] = ""
        t = cache[c]
        hits = [f"{r} {a}" for a in meta["atos"] if (r := cita(t, a))]
        tema = [p for p in chaves if p in t]
        if hits or tema:
            pend.append({"ato": f"{i.get('tipo')} {i.get('numero', '?')}/{i.get('ano', '?')}", "arquivo": c,
                         "motivo": "; ".join(hits) or "mesmo tema, sem citar: " + ", ".join(tema)})
    saida[f.stem] = pend

if GRAVAR:
    for f, meta, bruto in linhas:
        if f.stem not in saida: continue
        corpo = "\n".join(f"- **{p['ato']}** ({p['motivo']}): `{p['arquivo']}`" for p in saida[f.stem]) or "Nenhuma."
        if INI not in bruto or FIM not in bruto:
            erros.append(f"{f.name}: sem bloco de pendências"); continue
        a, resto = bruto.split(INI, 1); b = resto.split(FIM, 1)[1]
        novo = f"{a}{INI}\n{corpo}\n{FIM}{b}"
        if novo != bruto: f.write_text(novo, encoding="utf-8")
    L = ["# Índice das fichas", "", "Gerado por `ferramentas/conferir_fichas.py`. Como usar: [LEIAME.md](LEIAME.md).", "",
         "| Tema | Palavras-chave | Atos | Conferida em | Pendências |", "| --- | --- | --- | --- | --- |"]
    for f, meta, _ in linhas:
        blk = f.read_text(encoding="utf-8").partition(INI)[2].partition(FIM)[0]
        n = sum(l.startswith("- **") for l in blk.splitlines())
        L.append(f"| [{meta.get('tema', f.stem)}]({f.name.replace(' ', '%20')}) | {', '.join(meta.get('palavras_chave', []))} | "
                 f"{', '.join(meta['atos'])} | {meta['conferida_em']} | {n or 'nenhuma'} |")
    (PASTA / "INDICE.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print(json.dumps({"fichas_com_pendencia": {k: v for k, v in saida.items() if v},
                  "fichas_conferidas": len(saida), "erros": erros}, ensure_ascii=False))
