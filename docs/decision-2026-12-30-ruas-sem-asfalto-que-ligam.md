# Varrição manual: ruas sem asfalto que ligam ruas varridas, e alerta do Censo

Data: 2026-12-30 · Decisão do usuário · Completa `decision-2026-12-29-varricao-por-distancia.md`

## O problema

Ruas marcadas como terra no OpenStreetMap ficavam fora da varrição, mas várias passam no meio do
bairro e devem ser varridas. Conferir rua por rua não serve: tem que valer para todo edital.

## O que foi testado

| Fonte | Resultado |
|---|---|
| Censo 2022 do IBGE, entorno por setor (quadras com via pavimentada) | Bom para conferir o asfalto; baixa em segundos |
| Imagem CBERS-4A do INPE (2 m), pela cor da rua | Ajuda pouco além do Censo e demora vários minutos por cidade |
| Mapa mundial de piso de Heidelberg | Quase sem cobertura nas ruas de bairro |

As ruas que o usuário apontou eram mesmo de terra pelas fontes. O que elas têm em comum não é o
piso, é a ligação.

## A decisão

- Rua sem asfalto entra quando é **urbana**, **tem casas** (15 ou mais domicílios por km no setor do
  IBGE) e **liga ruas já varridas**, a pé ou pela mecanizada. Rua sem saída fica fora.
- A conta do plano diz quantos km são asfaltados e quantos entraram pela ligação.
- **Alerta do Censo:** rua sem informação de piso continua contando como asfaltada, mas é apontada
  quando menos da metade das quadras do setor tem via pavimentada.
- As ruas dos dois casos ficam na aba "Conferir piso" da planilha dos circuitos. Os alertas são
  internos: não vão para o documento do órgão.
- Vale só na frequência "distancia"; o contrato do SLU não muda.

## Riscos aceitos

- Se o edital só pagar via pavimentada, essas ruas podem não ser pagas. O programa avisa.
- A regra foi ajustada com poucos exemplos: conferir no mapa em cada cidade.
- Sem os setores do IBGE não há o dado de casas, e nenhuma rua sem asfalto entra.

Testes: `tests/test_varricao_distancia.py`.
