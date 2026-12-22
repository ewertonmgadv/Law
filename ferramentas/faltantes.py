import sys, json, subprocess
sys.argv = ["lote.py", "/home/claude/fonte", "/home/claude/leis-lucas-do-rio-verde", sys.argv[1], "1"]
import importlib.util
spec = importlib.util.spec_from_file_location("lote", "/home/claude/scripts/lote.py"); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
itens = L.expandir_zips(L.coletar())
falt = [(a, r) for a, r in itens if not L.saida_md(a, r).exists() and str(r) not in L.PULAR]
print(len(falt))
json.dump([[str(a), str(r)] for a, r in falt], open(f"/home/claude/faltantes_{sys.argv[3]}.json", "w"), ensure_ascii=False)
for a, r in falt[:40]: print(r, a.stat().st_size // 1024, "KB")
