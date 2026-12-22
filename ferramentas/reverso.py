import sys
sys.argv=[sys.argv[0],"/mnt/user-data/uploads/Legislação - Claude","/home/claude/leis-lucas-do-rio-verde","Leis Complementares"]
import converter as c
raiz=c.SRC/c.SUB
for arq in sorted(raiz.rglob("*"),reverse=True):
    if arq.is_file(): c.processar(arq, arq.relative_to(c.SRC))
