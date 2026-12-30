# Varrição manual: sem as avenidas da mecanizada e sem pedaços soltos

Data: 2026-12-30 · Decisão do usuário · Completa `decision-2026-12-29-varricao-por-distancia.md`

## O problema

O plano da varrição manual contava avenidas que a mecanizada do mesmo contrato já varre, e trechos
curtos que não ligam em nenhuma outra rua.

## A decisão

- **Mecanizada:** se o contrato tem varrição mecanizada no lote, as vias dela saem da manual. Sai
  junto a sobra presa só nessas avenidas: restos com menos de 60 m e, até 300 m, as alças e os
  trechos com o mesmo nome da avenida.
- **Pedaço solto:** conjunto de ruas com menos de 300 m, sem ligação com outra rua, sai. Se a ponta
  fica a menos de 2 m de outra rua, é falha do desenho e a rua continua.
- A conta do plano diz os km que ficam com a mecanizada. Os km de pedaços soltos aparecem só no
  aviso interno.
- Contrato sem mecanizada no lote: a equipe a pé varre as avenidas.
- Vale só na frequência "distancia"; o contrato do SLU não muda.

## Riscos aceitos

- A retirada olha o contrato, não o que foi marcado na tela: sem criar o plano da mecanizada, as
  avenidas dela não aparecem em plano nenhum.
- Uma vila isolada com menos de 300 m de rua também sai. O aviso pede para conferir no mapa.

Testes: `tests/test_varricao_distancia.py`.
