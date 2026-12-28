# Ferramentas de conversão

Scripts usados para montar este repositório. Rodam em Linux, com Python 3, MarkItDown, LibreOffice (soffice), poppler-utils, Tesseract (por) e Pillow.

Ordem de uso para uma pasta nova (ex.: "Decretos"), com os originais em `<origem>/<pasta>`:

1. `python3 converter.py <origem> <repo> "<pasta>"`: converte doc/docx/pdf/xls/ppt/zip em .md com cabeçalho YAML (usa OCR em PDF escaneado).
2. `python3 imagens.py <origem> <repo> "<pasta>"`: gera os JPEG leves dos anexos visuais e liga as imagens ao .md.
3. `python3 metadados.py <repo> --dedup`: lê tipo, número, ano, data e ementa do texto, monta o link leis.org e remove PDF idêntico à versão Word.
4. `python3 indice.py <repo>`: gera `indice.json`, `INDICE.md` e `indices/<tipo>.md`.
5. `python3 conferir_fichas.py <repo> --gravar`: aponta as fichas de `Fichas/` que podem ter sido afetadas por atos novos. O `atualizar.py` já roda esta etapa.
