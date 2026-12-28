# Fichas de consulta

Cada ficha resume, por tema, onde está a legislação municipal, o que ela diz e quem alterou o quê. Serve para chegar rápido ao dispositivo certo. **Não substitui a leitura do texto:** antes de citar um artigo, abra o arquivo da lei e, em peça ou parecer, confira a publicação oficial.

## Regras

- **Só legislação.** Este repositório é público. Nunca registre nome de cliente ou servidor, matrícula, número de processo, fatos ou estratégia de caso.
- Uma ficha por tema, em `Fichas/<tema-sem-acento>.md`, a partir de [MODELO.md](MODELO.md). Antes de criar, procure em [INDICE.md](INDICE.md) se o tema já existe.
- Redação alterada não é apagada: fica no histórico, com o período em que valeu.
- Dúvida ou possível conflito entre normas vai em "Pontos a confirmar", sem ser dada como resolvida.

## Conferência de leis novas

1. **Na chegada:** a sincronização (`ferramentas/atualizar.py`) roda `ferramentas/conferir_fichas.py`, que compara os atos novos com cada ficha e anota no bloco "Pendências" os que citam um ato da ficha ou tratam do mesmo tema.
2. **Na consulta:** antes de usar a ficha, rode `python3 ferramentas/conferir_fichas.py . --ficha <nome>`.

A triagem é automática, a conclusão não. Para resolver uma pendência: leia o ato, atualize a ficha se for o caso, ponha a data do dia em `conferida_em`, inclua em `atos_vistos` o caminho dos atos já lidos que entraram nesse mesmo dia e rode `python3 ferramentas/conferir_fichas.py . --gravar`.

A conferência só enxerga o que está neste repositório. Lei publicada e ainda não incluída não aparece.
