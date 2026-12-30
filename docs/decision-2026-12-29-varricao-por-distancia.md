# Varrição manual: todas as vias asfaltadas, com a frequência caindo do centro para fora

Data: 2026-12-29 · Decisão do usuário

## O problema

O plano da varrição deixava ruas sem circuito. O programa fixava a frequência (diária no centro,
1x por semana no resto) e só escolhia as ruas que coubessem no km do edital. Duas contas pioravam
isso: o km de eixo do edital era lido como km de sarjeta (metade da rua) e o mês tinha sempre 26
dias, mesmo com varrição de segunda a sexta.

## A decisão

- Entram **todas as vias asfaltadas**. O km total é dividido pelos varredores e o que se ajusta é a
  **frequência**: 3x por semana no centro, depois 2x, 1x por semana, a cada 15 dias e, nos lugares
  mais afastados, 1x por mês.
- **Não há circuito diário**: são poucas equipes.
- Vale para os editais em geral. O contrato do SLU continua com a regra dele.

## Como o programa faz

- O piso vem do OpenStreetMap (`surface`). Sem essa informação, a rua urbana conta como asfaltada e
  a estrada rural não. Ficam fora rodovias, vias internas e vias sem asfalto, sempre com aviso.
- Cada equipe faz um circuito por dia. As equipes do centro fecham a semana com 3x (seg, qua, sex) e
  2x (ter, qui). Nas outras, cada dia da semana tem 1 circuito semanal, 2 quinzenais ou 4 mensais.
- Sem escolha na tela, cerca de 1/4 das equipes fica no centro; o campo "equipes no centro" muda isso.
- Edital em "km eixo" conta a rua uma vez. O mês tem 22 dias (5 dias por semana) ou 26 (6 dias).
- Planos salvos com o padrão antigo passam sozinhos para a regra nova; o que o usuário escolheu na
  tela não muda.

## Riscos aceitos

- A sarjeta por varredor pode passar de 3,3 km por dia. O programa avisa quantos varredores seriam
  precisos, mas não muda o quadro do edital.
- Os circuitos afastados são espalhados: a equipe precisa ser levada de carro entre as áreas.
- O piso do OpenStreetMap é incompleto: conferir as ruas consideradas asfaltadas.

Testes: `tests/test_varricao_distancia.py`.
