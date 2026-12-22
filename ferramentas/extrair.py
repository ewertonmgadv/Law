#!/usr/bin/env python3
"""Extrai os ZIPs enviados para /home/claude/fonte/<Leis|Decretos>/..., normalizando barras
e acentos, abrindo ZIPs aninhados e ignorando arquivos repetidos (mesmo caminho)."""
import zipfile, io, sys, re, json
from pathlib import Path, PurePosixPath

DEST = Path("/home/claude/fonte")
UP = Path("/mnt/user-data/uploads/Legislação - Claude")
ZIPS = Path("/home/claude/zips")
stats = {"novos": 0, "repetidos": 0, "zips_internos": 0}

def nome(i):
    n = i.filename
    if not i.flag_bits & 0x800:
        try: n = i.filename.encode("cp437").decode("cp850", "replace")
        except UnicodeEncodeError: pass          # já veio decodificado (campo Unicode extra)
    return n.replace("\\", "/")

def extrair(z: zipfile.ZipFile, base: Path):
    for i in z.infolist():
        if i.is_dir() or nome(i).endswith("/"): continue
        rel = PurePosixPath(nome(i))
        if rel.suffix.lower() == ".zip" and re.search(r"(Leis|Decretos) \d{4}-\d{4}", rel.name):
            stats["zips_internos"] += 1
            with z.open(i) as f:
                interno = zipfile.ZipFile(io.BytesIO(f.read()))
            # ZIP antigo feito pelo usuário: conteúdo relativo à pasta Leis/ ou Decretos/
            raiz = base
            extrair(interno, raiz)
            continue
        alvo = base / rel
        # ZIP interno pode trazer a pasta raiz repetida (Leis/Leis 2001/...)
        partes = alvo.relative_to(DEST).parts
        if len(partes) > 2 and partes[0] == partes[1]:
            alvo = DEST.joinpath(partes[0], *partes[2:])
        if alvo.exists() and alvo.stat().st_size == i.file_size:
            stats["repetidos"] += 1; continue
        alvo.parent.mkdir(parents=True, exist_ok=True)
        with z.open(i) as src, open(alvo, "wb") as dst:
            while True:
                b = src.read(1 << 20)
                if not b: break
                dst.write(b)
        stats["novos"] += 1

fontes = sorted(list(UP.glob("*.zip")) + list(ZIPS.glob("*.zip")))
for zp in fontes:
    if zp.name.startswith("Leis - Leis 2017"):
        base = DEST / "Leis" / "Leis 2017"
    elif zp.name.startswith("Leis"):
        base = DEST / "Leis"
    elif zp.name.startswith("Decretos"):
        base = DEST / "Decretos"
    else:
        continue
    antes = stats["novos"]
    extrair(zipfile.ZipFile(zp), base)
    print(f"{zp.name}: +{stats['novos'] - antes}", flush=True)
print(json.dumps(stats))
