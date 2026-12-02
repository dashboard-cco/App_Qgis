# Pesquisa: setorização e circuitos automáticos (2026-12-01)

## Novo Roteiro SLU (Brasilia\Edital\SEI_207354384_Roteiro.pdf), substitui o Anexo G
- 2.4.5: coleta com **1 viagem por circuito**. O Anexo G dizia "1 ou 2". Duas viagens só em caso excepcional.
- 2.4.3: **proibido circuito misto** (porta a porta + ponto a ponto); os códigos 8 e 9 saíram. No CS01.gdb, o 190516 está no formato misto.
- 4.2.1.1 e 4.2.1.3: ponto a ponto **sem polilinha**. Início e fim no primeiro e no último contêiner; polígono = buffer de 20 m.
- 2.5.5: varrição manual com **~4.000 m de sarjeta por varredor** (linhas de quantificação).
- 2.5.6: espaçamento de 10 m entre linhas em locais amplos (praças, calçadões, estacionamentos).
- 2.5.7: Varrição por Área (AA0X, código 25, KMAREA), só com polígono (item 6). O Roteiro **não** diz onde ela se aplica.
- Novos serviços KMAREA só com polígono:
  - LU (35): resíduos de limpeza urbana;
  - DA (36): difícil acesso, moto-lixo;
  - RR (23): rejeito das IRR.
- Equipamentos novos 28–48.
- Camada de quantificação: o Roteiro diz `st_circuito_planejado_real`; o modelo VA01.gdb usa `st_quantificacao`. **Confirmar com o NUGEO.**

## Estudos lidos
1. **Mourão, Nunes e Prins 2009 (EJOR):** SARP. Montagem comum aos métodos:
   - sementes MaxDist: a primeira é a tarefa mais longe do depósito; as seguintes maximizam a menor distância às já escolhidas;
   - a cada rodada cresce o setor com menor carga estimada;
   - o setor "fecha" ao atingir o limite L.

   Os métodos:
   - **CTH** (cresce por circuitos de demanda mínima numa malha equilibrada): 4,7% acima do limite inferior, porém mais desequilibrado.
   - **STH** (uma rua por vez, a mais próxima da semente): 5,5%.
   - **BIH** (insere a rua já na viagem): menor desequilíbrio. Custo de inserção de u entre a e b = D(a,u) + t(u) + D(u,b) − D(a,b); viagem nova = D(σ,u) + t(u) + D(u,σ) + tempo de descarga.

   Pontos práticos:
   - distância medida pela malha (U-distância), não em linha reta;
   - métricas de avaliação: custo, desequilíbrio (max − min), diâmetro e dispersão.
2. **Cortinhal, Mourão e Nunes 2015 (CIO WP 1/2015):** STH com restrição de vizinhança (só entra rua que toca o setor), seguido de hill climbing ou busca tabu.
   - Movimentos: Change (mover) e Swap (trocar).
   - Lista restrita de pares próximos: D ≤ Dmin + 0,5·(Dmax − Dmin).
   - Nota = soma normalizada de rota total + componentes conexos + desequilíbrio, com pesos 1,1,1; **os três critérios juntos são indispensáveis**.
   - Parâmetros: MaxIt 600, MaxImpIt 40, tabu 7.
   - Em Seixal, o desequilíbrio caiu de mais de 50 min para menos de 5 min.
3. **Negreiros et al. 2023 (SisRot LIX, Graphvs; software comercial, concorrente):**
   - varrição em São Paulo com 2 varredores por lutocar, 5,5–7 km por equipe por dia, jornada de 7h20;
   - **um varredor por lado da rua** reduziu a caminhada em 36,68%;
   - coleta em Campo Grande: 4 setores viraram 3, distância −28,5%.
4. **Wøhlk e Laporte 2019:** só o resumo. Coordenar os dias entre tipos de resíduo custou +12,4% de rota.
5. **Material em espanhol** (teses de Quito, Cañar, Facatativá, UNAM e outras): Network Analyst, colônia de formigas e GRASP. Nada além dos estudos acima. A ideia útil: **minimizar conversões** na rota de varrição (General Alvarado, Argentina).

## Comparação com o app (setorizacao.py)
Já tem: bissecao, `_crescer` por vizinhança, `contiguos` e `equilibrar` (move trechos da divisa, ±5%, mantendo o circuito numa peça só).
Falta:
- nota com os 3 critérios;
- movimento Swap;
- distância pela malha;
- estimativa de tempo por viagem (BIH).

## Plano proposto (aguardando decisão do usuário)
1. Regras do Roteiro:
   - coleta com 1 viagem e sem misto;
   - ponto a ponto sem linhas;
   - separar o 190516.
2. Varrição a 4 km × varredores, com um varredor por lado da sarjeta.
3. Serviços só com polígono: LU, DA, RR e AA.
4. Equilíbrio no estilo Cortinhal: nota com 3 critérios e Swap.
5. Pranchas com **Atlas** do QGIS (equivalente ao Data Driven Pages do ArcGIS), a partir de um modelo .qpt.

Andamento (2026-12-02), item 1 do plano:
- **Feito:**
  - opção `um_por_viagem` no dimensionamento da coleta. Vem ligada nos contratos do SLU (Pregão 90005) e desligada nos demais;
  - com a opção ligada, o circuito tem a carga de 1 viagem e o veículo faz N circuitos por turno, com códigos -V1, -V2;
  - validador, com o parâmetro `roteiro_2026` (padrão ligado):
    - circuito misto (tipos 8 e 9) é erro;
    - ponto a ponto com polilinha é erro;
    - início e fim do ponto a ponto devem ficar sobre um contêiner;
    - a camada de quantificação passa a ser `st_circuito_planejado_real`, aceitando o nome antigo com aviso;
  - redesenho: o ponto a ponto perde as linhas e ganha início e fim no 1º e no último contêiner;
  - frota ("desdobrar"): no SLU, o circuito novo do munk é só de contêineres (decisão do usuário, opção 2). Ele recebe circuitos ponto a ponto inteiros, sem as linhas de porta a porta.
- **Mistos separados** (2026-12-02, actions/mistos.py, ferramenta `slu_separar_mistos`; decisão em docs/decision-2026-12-02-mistos-conteineres.md):
  - **CS01:** o 190516 virou o porta a porta 110516 e mais 2 circuitos diários de contêiner (37 + 37 LEVs, cerca de 228 min cada). Precisa de 2 munks, e o edital não tem nenhum livre: ponto para o órgão;
  - **CC01:** os 17 mistos viraram porta a porta (ex.: 182302 → 102302) e 519 contêineres foram para 10 munks. São 3 diários (249–259 min) e 7 pares SQS/TQS (183–288 min). O porta a porta foi reequilibrado com os vizinhos (ex.: o grupo do 182302 passou de 17–49 km para 21–31 km);
  - **validação:** 0 erros do Roteiro. Os 92 erros que restam no CC01 já existiam no original, que tinha 144.
- **Varrição por varredor** (opção `m_por_varredor`: 4000 no SLU e 0 nos demais): 1 varredor por circuito com 4 km de sarjeta (2 km de rua). A rota passa por cada rua uma vez em cada sentido, de modo que o varredor sai varrendo a sarjeta de um lado e volta pela do outro, sem andar sem varrer.
- **Porta a porta grande espalhado pelos dias** (decisão do PM, 2026-12-02, opção 2): o que passar de 1,5 × o km típico (mediana do plano, ~20 km no CC01) é dividido em partes de mesmo km; a 1ª fica no dia original e as outras vão para os dias com menos compactadores, com a mesma frequência semanal. CC01: 12 circuitos de 38–134 km viraram 51 de 17–23 km (ex.: 102422, 134 km só terça → 6 × ~22 km, seg a sáb). A sobreposição de polígonos não aumentou (344 km² nos dois; vem das áreas rurais de dias diferentes).
- **Início/fim corrigidos** na cópia: todo ponto fora da linha ou do polígono do seu circuito vai para a linha, dentro do polígono (4 no CC01, inclusive os que já vinham errados). CC01: 85 erros (original 144), todos de tipos que já existiam (78 linhas > 130 m, sobreposição de linha, linha fora do polígono).
- Limite: no padrão de 2 dias, o deslocamento é circular em seg–sáb (seg+sex pode virar ter+sáb ou seg+qua), então o intervalo entre as coletas muda um pouco.

Decisões do usuário (2026-12-02):
- Carga de uma viagem: **8 t na convencional**. Na seletiva (revisto em 2026-12-02), **o que manda é bater as viagens/mês do edital**, porque o P2 é pago por viagem:
  - padrão de **2,43 t**, a capacidade da memória de cálculo do P2 (Anexos D/E/F);
  - no SLU, a carga = t/mês ÷ viagens/mês do P2: Lote 1 = 1.858,85 t ÷ 1.027 ≈ 1,81 t; Lote 2 = 2.638,52 ÷ 1.179 ≈ 2,24 t; Lote 3 = 1.036,37 ÷ 463 ≈ 2,24 t;
  - campo `viagens_mes` no dimensionamento (meta de viagens; 0 = usa a carga digitada).
- Camada de quantificação: **`st_circuito_planejado_real`**, como está no Roteiro novo.
- Regras novas valem para o SLU, mas entram como **opções no app**, para poder ligar e desligar.
- Modelos de prancha: Codigo\modelo_layout\. São PDFs do padrão SLU:
  - A3 paisagem para a coleta;
  - A4 paisagem para a varrição.

  Cada prancha tem:
  - o mapa sobre imagem de satélite;
  - a faixa CIRCUITO | FREQUÊNCIA | TURNO | legenda | TAMANHO MÉDIO GERAL;
  - o rodapé com os logos SLU/GDF/Valor, o nº do contrato, a fonte, a escala, o norte, o QR code e o título "MAPA DOS CIRCUITOS DE … - LOTE 0X / RA".
