# Legislação Municipal de Lucas do Rio Verde (MT) em Markdown

Acervo de atos normativos (Lei Orgânica, leis complementares, leis ordinárias e decretos) do Município de Lucas do Rio Verde convertidos para Markdown, para consulta e para alimentar ferramentas de IA no trabalho diário.

> **Atenção:** estes arquivos são uma conversão automática dos documentos de trabalho. Não substituem a publicação oficial. Antes de citar um dispositivo, confira no original publicado.

## Organização

```
Leis Complementares/   leis complementares (mesma estrutura de pastas do acervo original)
Leis/                  leis ordinárias, Lei Orgânica e emendas, Regimento Interno, legislação de servidores
Decretos/              decretos de 1989 a 2026
Fichas/                fichas de consulta por tema (leia Fichas/LEIAME.md)
INDICE.md              resumo, com links para os índices por tipo
indices/               índice descritivo por tipo (número, data, ementa, link do portal, arquivo)
indice.json            todos os metadados em formato de dados
```

Cada arquivo `.md` começa com um cabeçalho de metadados:

```yaml
---
titulo: "Lei Com. 028 2002 (Código de Obras)"
tipo: "Lei Complementar"
numero: "28"
ano: 2002
data: "2002-07-04"
ementa: "Dispõe sobre o Código de Obras do Município de Lucas do Rio Verde ..."
link: "https://leis.org/prefeitura/mt/lucas-do-rio-verde/lei/lei-complementar/2002/28/l"
arquivo_original: "Leis Complementares/Lei Com. 028 2002 (Código de Obras).doc"
formato_original: "doc"
metodo_conversao: "extracao_texto"   # ou "ocr"
data_conversao: "2026-12-22"
---
```

Campos opcionais:

- `anexo: true`: o arquivo é um anexo (tabela, quadro, mapa) de outro ato.
- `situacao_indicada`: o nome do arquivo ou da pasta indica que o ato foi revogado ou não está vigente.
- `aviso`: aparece quando o texto foi obtido por OCR de um documento escaneado e pode conter erros de leitura.
- `paginas`: número de páginas do PDF original.

## Link do portal oficial

Toda resposta baseada em lei municipal deve trazer o link do ato no portal leis.org, que está no campo `link`. O formato é:

- Lei Ordinária: `https://leis.org/prefeitura/mt/lucas-do-rio-verde/lei/lei-ordinaria/<ano>/<número>/l`
- Lei Complementar: `https://leis.org/prefeitura/mt/lucas-do-rio-verde/lei/lei-complementar/<ano>/<número>/l`
- Decreto: `https://leis.org/prefeitura/mt/lucas-do-rio-verde/lei/decreto/<ano>/<número>/d`

O número vai sem zeros à esquerda. Os anexos levam o link do ato a que pertencem. Quando o número lido no texto diverge do nome do arquivo, o campo `numero_nome_arquivo` registra a divergência.

## Orientações para uso com IA

- **Versões compiladas.** Há vários arquivos para a mesma lei: o texto original e versões "com alteração da Lei X". O texto compilado mais recente costuma ter "com alterações" no título.
- **Metadados vêm do nome do arquivo.** Número e ano foram extraídos do nome do arquivo. Em caso de dúvida, vale o texto do próprio ato.
- **Textos de OCR.** Arquivos com `metodo_conversao: "ocr"` podem ter palavras trocadas. Use-os para localizar o ato e confira o original.
- **Mapas, plantas e anexos visuais.** Têm versões em imagem JPEG leve, numa pasta ao lado do `.md`, com o nome `<nome do arquivo> - imagens/`:
  - páginas de PDF viram `pagina-001.jpg`, `pagina-002.jpg`...
  - figuras embutidas em documentos Word viram `imagem-01.jpg`...

  O `.md` correspondente traz no cabeçalho `imagens: N` e `pasta_imagens: "..."`, e no final uma seção **"Imagens do documento"** com os links. Para achar um mapa:
  1. procure em `indice.json` os itens com o campo `imagens`;
  2. abra a pasta indicada em `pasta_imagens`.

  Os mapas têm até 3500 px no lado maior; as páginas escaneadas, até 1600 px.

## Observações sobre o acervo

- Muitas leis e decretos antigos (de 1989 aos anos 2000) estavam em Word, mas com o ato escaneado como imagem. O texto foi obtido por OCR: esses arquivos têm `metodo_conversao: "ocr"` e um `aviso` no cabeçalho, e a imagem original fica na pasta `- imagens/`.
- Quando havia versão Word e PDF do mesmo ato com conteúdo igual, ficou só a versão Word.
- Não foram convertidos: arquivos `.rar` (não há descompactador disponível) e arquivos corrompidos na origem (conteúdo zerado).
