# Decisão: escala 5x2 em todos os editais (29/12/2026)

**Decisão do usuário:** todos os planos, de qualquer edital, passam a ser feitos na escala 5x2.

## Como ficou

- Cada pessoa trabalha 5 dias e folga 2 por semana: 42 h por semana, 8h24 por dia (a mesma conta
  já usada pelo usuário na escala da coleta e na varrição mecanizada).
- O serviço continua nos dias que o edital pede. As quantidades de pessoal do edital são lidas
  como **postos por dia**; as folgas de segunda a sábado são cobertas por folguistas, 1 para cada
  5 postos, arredondado para cima por função e turno.
- Quem trabalha no domingo folga mais um dia na semana: 1 folguista para cada 5 pessoas do
  domingo. O app escreve a regra, mas não soma, porque o edital não diz quantos trabalham no
  domingo.
- Turnos: mesmo início e intervalo do edital; o fim acompanha a jornada de 8h24. Turno sem
  jornada no edital fica como está.
- A tela não oferece outra escala. Valor de escala vindo do edital não troca a 5x2; o app avisa
  para confirmar com o órgão.

## Varrição de segunda a sexta (opção, mesmo dia)

- O usuário pediu primeiro a varrição sempre de segunda a sexta e em seguida preferiu uma
  **opção na tela**. Ela começa desmarcada (dias do edital) e fica guardada por contrato.
- Marcada: varrição manual e mecanizada em 5 dias por semana e 22 por mês (5 × 4,33), sem
  folguistas, porque todos folgam no sábado e no domingo. Varrição de feiras e eventos fica de fora.
- Com menos dias, o mesmo km por mês dá mais km por dia para cada equipe.
- **Como a semana fecha (regra do usuário):** D1 = segunda a sexta; a A2 (ter/qui) faz par com a A3
  (seg/qua/sex); a A1 fica como está, um circuito por dia. Quando a frequência é de 3 ou de 2 vezes
  por semana, os circuitos saem em pares A3 + A2 (a A3 na área com mais gente por km) e o app avisa,
  porque parte fica com frequência diferente da pedida.
- O app avisa quando o edital pede sábado ou domingo e quando há plano atual, cujos circuitos
  ficam com os dias de antes. Na conferência da varrição manual a opção vira o parâmetro
  `dias_varricao_semana` = 5; sem a opção (6), o método não muda.
- **Informação que o edital não deixa clara** vira observação na tela e no texto do plano (dias da
  varrição; quantidade de pessoal por dia ou total da equipe).
- A escolha vai na cópia do perfil (`escala.SEG_SEX`); desmarcar volta aos dias de antes.

## Alternativas não seguidas (escolha do app, a confirmar com o usuário)

- **Ler a quantidade do edital como total da equipe** (menos gente na rua por dia e circuitos
  maiores), como na Reformulação da varrição manual, em que o efetivo total é fixo. Nos editais
  novos o app supõe que a quantidade é a equipe de cada turno. Se um edital der o total com as
  reservas, os folguistas não devem ser somados: ajustar as quantidades na tela.
- **Mudar o perfil lido do edital:** ele tem de continuar igual ao edital, para conferência.

## Consequências

- A jornada útil da coleta passa de 5h20 para 6h24: circuitos maiores, menos circuitos por
  veículo.
- Planos já criados não mudam sozinhos; é preciso criar de novo.
- O novo horário dos turnos precisa do aceite do órgão quando o edital fixa os horários.
