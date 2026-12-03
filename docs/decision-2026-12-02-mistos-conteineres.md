# Decisão: separar os circuitos mistos (Roteiro SLU 2026)

Data: 2026-12-02. Quem decide: o usuário (PM). Base: Roteiro SEI 207354384, item 2.4.3 (proíbe circuito misto).

## O que foi decidido
1. **Todos os circuitos mistos são separados**, tanto no CC01 (16 mistos) quanto no CS01 (190516).
   - Os contêineres vão para circuitos de munk, só com contêineres.
   - O porta a porta que sobra vira um circuito próprio, equilibrado em km com os vizinhos porta a porta que coletam nos mesmos dias.
2. **Nenhum dia sem trabalho para o munk:**
   - os circuitos de contêiner são alternados, um seg-qua-sex e outro ter-qui-sáb, e cada munk fica com um par;
   - um circuito ponto a ponto diário (ex.: 152702) **pode continuar diário**. Nesse caso ele ocupa um munk a semana toda.
3. **Equilíbrio pelo tempo, não pelo número de contêineres:**
   - tempo = contêineres × **6 min** + tempo de deslocamento entre eles;
   - o deslocamento segue a malha viária, com a velocidade de cada via: o `maxspeed` do OSM ou, sem ele, o limite do CTB (art. 61) pelo tipo de via;
   - a velocidade tem teto de **77 km/h**, o máximo que o caminhão alcança.
4. **CC01:** o porta a porta que sai dos mistos do munk passa para os **compactadores** (equipamento 0).

## Riscos registrados
- A velocidade máxima da via não é a velocidade real do caminhão no trânsito, então o tempo calculado tende a ser otimista. Fica como parâmetro.
- O `tempo_s` da rede ArquivoRua é constante (14,5 km/h em todos os trechos) e por isso não é usado.
- As áreas que passam de coleta semanal (mistos) para alternada recebem mais coleta. Isso vira ponto para levar ao órgão.
- Os compactadores do edital podem não dar conta do porta a porta a mais. A ferramenta de frota mostra isso depois.
- Nada altera o gdb original: o resultado sai numa cópia.

## 2026-12-02: porta a porta grande dos mistos semanais
- Escolha do PM: **opção 2**, espalhar pelos dias da semana (frota mais estável; a coleta de parte da área muda de dia).
- Alternativa recusada: dividir no mesmo dia (mais compactadores naquele dia).
- Risco: a população de parte da área passa a ter outro dia de coleta; precisa de comunicação.

## 2026-12-02: circuitos distantes da garagem e frota do edital
- Distante = centroide a mais de **15 km** em linha reta da garagem mais próxima (DL Sul ou DL Sobradinho; 75º percentil do CC01). As coordenadas ficam fora do Git e são passadas em `garagens`.
- Escolha do PM: **opção 1**. O distante fica **inteiro, com 1 viagem**, e a hora extra é aceita. Só divide se o peso real (RD, 90% dos dias) passar de **14 t por viagem**.
- Regra permanente do PM: **priorizar a quantidade de veículos do edital (Anexo R)**. Hora extra vem antes de circuito a mais.
- No ajuste de frota (`planos_adequar_frota`), os distantes entram como `fixos`: não são desfeitos, não recebem linhas nem mudam de turno.
- `forcar=false`: nenhum circuito passa de **8h50**. O que não couber na frota do edital vira ponto para o órgão, em vez de circuitos de 10 a 11 h.
- Alternativa recusada: fechar a frota a qualquer custo. Na simulação, isso deu cerca de 440 h/semana de hora extra e circuitos de até 11 h, e desmontou 6 dos 12 distantes.
- Risco: o noturno do CC01 já usa 26 compactadores e o edital novo dá 17. O déficit vai para o órgão com os números.
- **Revisão do PM (mesmo dia):** "o P1 deve bater com o edital, pode estourar as horas". No P1, o ajuste usa `fechar=true` e `forcar=true`, e os distantes continuam `fixos`. Resultado no CC01: 32/17/10, como no edital. O custo é cerca de 388 h/semana de hora extra e 27 circuitos acima de 8h50 (12 noturnos perto de 11 h, terminando por volta das 04h). As horas vão para o órgão como "Horas a mais por falta de caminhões" e "Circuitos acima da jornada".

## 2026-12-03: área diária (P1) e frota do P2
- **P1, decisão do PM:** quando a mesma rua está num circuito seg-qua-sex e noutro ter-qui-sáb, a sobreposição é **aceita**. Só a parte que precisa ser diária fica diária, e isso evita criar um circuito diário. No ajuste de frota, quem já tem a rua não recebe a gêmea.
- **P2, decisões do PM (o P2 tem de bater com a frota do edital, e as horas podem estourar):**
  - **Saída da DL Sobradinho:** fica como está, com 1 compactador de 15 m³ (112805, 112806, 112602, 112807, 112402 e 112403, um por dia).
  - **Munk:** só no Noroeste, diário (160500 e 160501). O porta a porta do munk passa para compactador de 15 m³.
  - **Baú de 30 m³:** sai, porque não está no edital. Os circuitos dele viram compactador de 15 m³ maiores, organizados na DL Sul.
  - **Compactador de 6 m³:** 2 circuitos pequenos perto da DL Sul, um seg-qua-sex e outro ter-qui-sáb, até 1 viagem (cerca de 0,97 t).
  - **Áreas de 2 vezes por semana** (112203, 112518 e 112519): passam a 3 vezes, no padrão do vizinho mais perto. Sem isso, um circuito diário chegaria a 22,6 h.
- Riscos registrados:
  - circuitos de até cerca de 11,8 h e cerca de 102 h/semana de hora extra no P2;
  - novos dias de coleta nas áreas que mudam, que precisam ser comunicados à população;
  - circuitos maiores, com 1 viagem cada, podem dar menos viagens/mês do que o edital paga.
