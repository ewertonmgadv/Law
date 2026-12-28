#!/usr/bin/env python3
"""Atualização incremental do repositório com atos copiados do servidor.

Uso: atualizar.py <fonte> <repo> <lista.txt>
  <fonte>     pasta que espelha "Legislação - Claude" com os arquivos novos já copiados
              (ex.: /mnt/user-data/uploads/Legislação - Claude)
  <repo>      clone do repositório
  <lista.txt> linhas "data;acao;caminho relativo" (acao = novo | atualizado), do copiados.log

Etapas: remove .md antigos dos atualizados -> converte (lote.py) -> descarta reservas e minutas
-> imagens (imagens.py) -> metadados (metadados.py --dedup) -> índices (indice.py) -> fichas (conferir_fichas.py).
Imprime um resumo JSON na última linha.
"""
import sys, re, json, subprocess, shutil
from pathlib import Path

FONTE, REPO, LISTA = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
F = REPO / "ferramentas"
RES = re.compile(r"\br\s?e\s?s\s?e\w{0,3}v\w{0,3}a\b|reservad|\bresv\b", re.I)   # reserva, RESEREVA, reservado...
EXC = re.compile(r"reserva (da|das|de|t[ée]cnica)|conting|reservat[óo]rio", re.I)

def run(*a):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True)
    if r.returncode: print(r.stderr[-1500:], file=sys.stderr)
    return r

linhas = [l.strip().split(";", 2) for l in LISTA.read_text(encoding="utf-8-sig").splitlines() if l.count(";") >= 2]
itens = [(a, c.replace("\\", "/")) for _, a, c in linhas]
tops = sorted({c.split("/")[0] for _, c in itens})

# 1) atualizados: apaga o .md (e imagens) gerado antes, para reconverter
indice = json.loads((REPO / "indice.json").read_text(encoding="utf-8")) if (REPO / "indice.json").exists() else []
por_original = {}
for i in indice:
    por_original.setdefault(i.get("arquivo_original", ""), []).append(i["caminho"])
for acao, c in itens:
    if acao == "atualizado":
        for cam in por_original.get(c, []):
            md = REPO / cam
            md.unlink(missing_ok=True)
            img = md.with_name(md.stem + " - imagens")
            if img.exists(): shutil.rmtree(img)

antes = {p for p in REPO.rglob("*.md")}
# 2) conversão
for t in tops:
    if (FONTE / t).exists():
        run(F / "lote.py", FONTE, REPO, t, 2)
novos = sorted(p for p in REPO.rglob("*.md") if p not in antes)

# 3) reservas de número: nome indica reserva e o número no texto não confere com o do nome
def num_cab(txt):
    for l in txt.split("\n---\n", 1)[-1].splitlines()[:25]:
        l = re.sub(r"\*\*|__", "", l).strip(" *#")
        m = re.match(r"(DECRETO|LEI(\s+COMPLEMENTAR)?)\s*(MUNICIPAL\s*)?N[º°oO.\s]*\.?\s*([\d.]{1,7})", l, re.I)
        if m: return m.group(4).replace(".", "").lstrip("0")
def num_nome(n):
    m = re.search(r"(\d{1,5})[\s./_-]+((?:19|20)\d{2})(?!\d)", n)
    return m.group(1).lstrip("0") if m else None
reservas = []
for md in list(novos):
    if RES.search(md.name) and not EXC.search(md.name):
        if num_cab(md.read_text(encoding="utf-8", errors="ignore")) != num_nome(md.name):
            md.unlink(); novos.remove(md); reservas.append(str(md.relative_to(REPO)))

# 4) imagens, metadados e índices
for t in tops:
    if (FONTE / t).exists():
        run(F / "imagens.py", FONTE, REPO, t)
run(F / "metadados.py", REPO, "--dedup")
run(F / "indice.py", REPO)

novos = [p for p in novos if p.exists()]
resumo = {"convertidos": [str(p.relative_to(REPO)) for p in novos],
          "reservas_ignoradas": reservas,
          "atualizados": [c for a, c in itens if a == "atualizado"]}

# 5) fichas: aponta as que podem ter sido afetadas pelos atos novos (Fichas/LEIAME.md)
try:
    fichas = json.loads(run(F / "conferir_fichas.py", REPO, "--gravar").stdout.strip().splitlines()[-1])
    resumo["fichas_com_pendencia"] = fichas["fichas_com_pendencia"]
    resumo["fichas_erros"] = fichas["erros"]
except Exception as e:                       # a conferência nunca impede a sincronização
    resumo["fichas_erros"] = [f"conferência não executada: {e}"]
print(json.dumps(resumo, ensure_ascii=False))
