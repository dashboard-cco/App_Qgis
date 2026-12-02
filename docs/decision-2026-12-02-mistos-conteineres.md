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
