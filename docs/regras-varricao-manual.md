# Regras da Varrição Manual (P5) em escala 5x2

Método usado na Reformulação do P5 (dezembro de 2026), que passou o plano de varrição manual
da escala 6x1 para a 5x2 com o mesmo efetivo. São regras da contratada, decididas com o
usuário ao longo do trabalho. Elas valem para qualquer plano de varrição manual feito no App_Qgis.

No código:
- `src/qgis_ia/varricao_manual.py`: parâmetros, regras no formato do perfil e as contas;
- `src/qgis_ia/actions/slu.py` → `slu_validar_gdb`: confere o plano de varrição manual (P5)
  com estas regras. Os problemas saem como **avisos**, porque não são regras do Roteiro do
  órgão. O resumo do fechamento sai em `varricao_5x2`. Para desligar, use `regras_varricao=False`;
- `src/qgis_ia/planos/perfil.py` → `perfil_slu_df()`: as regras entram no perfil SLU
  (tipo `dimensionamento`, `validacao` ou `formato`) e são usadas na redação e na conferência dos planos;
- testes: `tests/test_varricao_manual.py` e `tests/test_parametros_varricao.py`.

Os números de efetivo do contrato não ficam no repositório. Use `efetivo={'Diurno': n, 'Noturno': m}` em `fechar()`.

## Valores que cada edital pede

Os números deste documento (teto, média, dupla, 5x2, 4,33, distâncias) são o **padrão do
método**, tirados do lote de referência. Cada edital pede valores diferentes, então todos são
ajustáveis (`PARAMETROS` em `varricao_manual.py`). O que o edital não diz fica com o padrão.

| Nome | Padrão | O que é |
|---|---|---|
| `varredores_por_equipe` | 2 | pessoas que varrem juntas um circuito (2 = dupla) |
| `dias_trabalho_semana` | 5 | escala de cada pessoa: 5 = 5x2, 6 = 6x1 (de 4 a 6). Desde 29/12/2026 é sempre 5 nos planos: o valor do edital não troca (`escala.py`) |
| `dias_varricao_semana` | 6 | 6 = segunda a sábado; 5 = segunda a sexta (opção da tela do edital): D1 seg a sex, A3 (seg-qua-sex) + A2 (ter-qui) fecham a semana, A1 um por dia, sem folguista |
| `semanas_mes` | 4,33 | km por mês = km × dias por semana × semanas |
| `teto_km_varredor` | 3,30 | km de sarjeta por varredor por dia, no máximo |
| `teto_preferido_km_varredor` | 3,15 | até onde é preferível ficar |
| `media_alvo_km_varredor` | 2,88 | meta da média geral do plano |
| `tamanho_medio` | por_dia | como calcular o tamanho médio do mapa (`por_dia` ou `simples`, item 8) |
| `turmas_domingo` | 2 | ciclos do rodízio do domingo: 1 domingo a cada N (era 3 até 11/12/2026) |
| `max_avulsos_a3`, `_a2`, `_a1` | 1, 2, 4 | avulsos por RA e turno, no máximo |
| `encosta_m`, `vizinha_m` | 30, 120 | ruas do mesmo bloco e rua vizinha (m) |
| `salto_bloco_m`, `isolado_max_m` | 250, 700 | pedaço separado do corpo e bloco isolado (m) |
| `travessia_m` | 200 | ruas de frente na divisa de uma travessia (m) |
| `ponto_borda_m` | 1 | início e fim a pelo menos isso da borda (m) |
| `apoio_raio_m` | 30 | raio do ponto de apoio na regra antiga, um registro para cada circuito perto (m) |
| `apoio_max_m` | 300 | ponto de apoio do mapa A4: um por circuito, a até esta distância da área (m; item 8) |
| `domingos_mes` | 4,42 | km por mês do domingo = km de cada domingo × domingos por mês (item 6) |
| `linha_max_m` | 70 | linha da rota no máximo, em partes iguais (m; item 5). O órgão aceita até 200 |
| `espalhado_*` | 250, 400, 60, 3, 3, 800, 150 | limites do aviso de circuito espalhado (item 4) |

Onde ajustar:
- **Perfil do contrato**, seção `parametros`: a leitura do edital pela IA grava só os valores que
  o edital pede (`{servico, nome, valor, fonte}`; o valor fica como no edital, ex.: "3,30 km").
  A janela "Planos do Contrato" mostra a seção, e o Criar Todos usa esses valores.
- **Janela inicial** (Varrição Manual → "2. Detalhes do projeto" → "Valores do edital"): os 8
  primeiros da tabela. Começam com o que o perfil traz e, no resto, com o padrão do método.
  Os botões "Valores sugeridos" e "Padrão do método" voltam a eles. Ficam no
  `qgis_ia_projeto.json`. Ao reabrir, o que o usuário mudou fica e o resto segue o perfil (se o
  edital foi lido depois).
- **Conferência**: `slu_validar_gdb(..., parametros={nome: valor})`.
  - Valor que não vale (texto sem número, fora do limite, nome desconhecido) fica com o padrão e
    sai como aviso `parametros`. Ele não impede o plano.
  - Também sai aviso quando os valores não combinam entre si (`conferir_parametros()`), por
    exemplo um teto preferível acima do teto.
- **No código**:
  - `parametros(ajustes)` junta os valores do edital com o padrão;
  - `regras(par)` escreve as regras com os valores;
  - `fechar(..., par=...)` e `limites_espalhado(par)` usam os valores nas contas.

---

## 1. Escala e contas

- A equipe é uma **dupla**.
- Na 5x2 cada dupla trabalha 5 dias, com a folga intercalada de segunda a sábado.
- **km por mês** = km de sarjeta × dias por semana × **4,33**.
  - O domingo é à parte: km de cada domingo × **4,42** domingos por mês (item 6).
  - km por mês do plano = segunda a sábado × 4,33 + domingo × 4,42 (`km_mes_com_domingo()`, decisão de 16/12/2026).
    Assim o total da tabela bate com a soma dos campos de km por mês da base.
- O km de varrição é medido na sarjeta (meio-fio).
  - No plano do edital, `extensao_sarjeta` é gravada em metros; no plano atual, em km.
  - O plugin descobre a unidade pela mediana (acima de 50 = metros).
  - A extensão guardada no campo é **igual ao comprimento desenhado** da sarjeta (item 9).
- A caminhada entre pedaços do mesmo circuito não entra no km de sarjeta.

## 2. Teto e média

Os números abaixo são o padrão do método. O edital pode pedir outros (ver "Valores que cada
edital pede").

- **Teto**: 3,30 km de sarjeta por varredor por dia, ou seja, 6,60 por dupla.
  - O teto começou em 3,02 e depois foi para 3,15.
  - O usuário liberou 3,30 para fechar a conta.
  - O preferível continua sendo até 3,15.
- **Média**:
  - a média GERAL do plano fica o mais perto possível da meta;
  - meta = sarjeta da semana ÷ varredores-dia (`media_alvo()`); no lote de referência, 2,88;
  - a média não é cobrada por RA.
- **Média do plano** = Σ (km × dias por semana) ÷ (2 × Σ dias por semana).
- Antes de dizer que um grupo não cabe no teto:
  - somar o km do grupo fechado (circuitos que só encostam entre si) e comparar com n × 6,60;
  - conferir se há sarjeta repetida.
- O usuário pode decidir deixar um circuito acima do teto. A conferência só avisa.
- **km por mês acima do de hoje:** o usuário pode compensar passando uma rua para um circuito de menos dias:
  - a rua muda o km/mês em comprimento da sarjeta × (dias do destino − dias da origem) × 4,33;
  - para baixar E km/mês, bastam E ÷ ((dias da origem − dias do destino) × 4,33) km (`metros_para_compensar()`);
  - ex.: 4,37 km/mês a mais pedem pelo menos 202 m de D1 para A1, 253 m para A2 e 337 m para A3;
  - ele escolhe a rua; o destino não pode passar do teto, e o número de equipes não muda.

## 3. Fechamento das equipes

**Por RA e por turno**, com diurno e noturno sem misturar: cada turno cabe no próprio efetivo.

| Frequência | Dias por semana | Como fecha |
|---|---|---|
| D1 | 6 | 1 equipe por circuito, em qualquer número |
| A3 | 3 | em pares: seg-qua-sex + ter-qui-sáb |
| A2 | 2 | em trios: seg-qui + ter-sex + qua-sáb |
| A1 | 1 | em seis, um por dia de seg a sáb, ou em cinco de seg a sex, como **dupla de 5 dias** (sem folga a cobrir) |

- **Folgas:**
  - cada equipe de 6 dias tem 1 folga por semana;
  - a folga é coberta por um **folguista** do mesmo turno, da própria RA ou de RA próxima;
  - o folguista cobre 5 folgas.
- **Avulso:**
  - é o circuito que sobra de um par de A3, de um trio de A2 ou de seis A1;
  - é feito pelo folguista nos dias em que ele não cobre folga.
- **Folguistas do grupo** = (folgas + dias de avulso) ÷ 5, arredondado para cima.
  - Cada A3 avulso pede um folguista próprio.
  - Cabem 2 A2 avulsos num folguista.
  - Com outra escala no edital (`dias_trabalho_semana` = d):
    - cada equipe de 6 dias tem (6 − d) folgas por semana: 1 na 5x2, nenhuma na 6x1;
    - folguistas = (folgas + dias de avulso) ÷ d, arredondado para cima.
- **Duplas do turno** = equipes de 6 dias + duplas de 5 dias + folguistas. O total tem de caber no efetivo do turno.
- **Grupos de RAs que dividem folguista:**
  - são formados pela distância entre as áreas varridas;
  - no DF (`GRUPOS_FOLGA_DF`): Plano Piloto + Sudoeste + Cruzeiro + Varjão; Lago Norte; Paranoá + Itapoã; Sobradinho I + II + Fercal; Planaltina; São Sebastião;
  - RA fora de grupo fica sozinha.
- **Exceção travada pelo usuário:** RA distante, onde os varredores moram no local (Fercal), fica com a dupla própria de 5 dias e sem folguista.
- **Na conta do plano pronto** (`fechar()`):
  - equipes de 6 dias = D1 + pares de A3 + trios de A2 + A1 de sábado;
  - de seg a sex, o que passa do sábado vira dupla de 5 dias;
  - o que não fecha por igual vira avulso.
- **O mesmo plano tem de fechar nas 3 formas:** hoje 6x1, nova 5x2 e nova 6x1 com os mesmos dias.
  - Por RA e turno, no máximo **1 A3, 2 A2 e 4 A1 avulsos**.
  - A A1 de sábado não passa da A1 do dia útil mais fraco.
  - Na 6x1, cada grupo de RAs e turno precisa de uma dupla por circuito do **dia mais cheio**.
- **Frequência = os dias da semana do circuito**, não só quantos dias.
  - Enquanto os circuitos são desenhados, os dias podem ser trocados, desde que o número de dias por semana continue o mesmo.
  - Depois que o plano vai ao órgão, nenhuma escala, simulação ou quadro troca o dia de um circuito.
  - Ajuste de dias para fechar nas 3 formas: uma vez só, no plano, antes de enviar.
- **Entre as opções que fecham** (no planejamento):
  - vale a de menos duplas;
  - no desempate, a de média mais perto da meta.

## 4. Divisão em circuitos

- **Área:**
  - o circuito fecha dentro da área (RA, ou área própria quando o órgão separa, como Vila Planalto, Granja do Torto e Noroeste);
  - a dupla pode mudar de área de um dia para o outro.
- **Via inteira:** uma via fica num só circuito; a sarjeta não é cortada no meio da via.
  - exceção, quando o usuário pede ("separa essas duas sarjetas em dois circuitos"): via com uma linha de rota para cada meio-fio pode ficar com cada meio-fio num circuito, o do lado dele. Cada linha continua inteira no seu circuito, e a divisa do polígono passa no meio da via.
- **Área em outro nível** (parte de cima, com escada para descer e subir):
  - é circuito só dela. Não se junta com o circuito da rua de baixo, mesmo encostando, porque a dupla teria de descer a escada e subir de novo ("é inviável");
  - o km fecha em cadeia pelos vizinhos do mesmo turno e das mesmas varrições: o circuito com km sobrando passa uma ponta para o vizinho, e este para o próximo;
  - pode ficar com partes do polígono dos dois lados da via de baixo (que é de outro circuito), mas não pode virar espalhado.
- **Desenho do usuário com cores** (um traço por circuito, num print): o laço de uma cor leva o que fica dentro dele, mesmo que hoje seja de um terceiro circuito. O que o desenho não pinta serve para fechar o km, sempre com vizinho de rua.
- **Circuito compacto:**
  - é um bloco de ruas vizinhas, sem rua alternada com outro circuito;
  - vizinha = rua que encosta (até 30 m) ou que fica a até 120 m sem outra rua do grupo no meio;
  - afinidade entre ruas = metros em que elas correm lado a lado.
- **Pedaços:**
  - um pedaço separado do corpo só vale até **250 m**;
  - os **700 m** valem só para ligar ao circuito mais perto um bloco de ruas que **já é isolado**;
  - os 700 m nunca servem para completar km nem para equilibrar.
  - Por que: o usuário rejeitou uma geração inteira por causa de pedacinhos longe ("andar 800 m para fazer 145 m de via, qual a lógica?").
- **Pedaço longe do corpo:** vai para o circuito do mesmo grupo mais perto, se estiver mais perto dele que do próprio corpo e se couber no teto.
- **Equilíbrio:**
  - os circuitos do mesmo grupo (turno e frequência) ficam com km parecido;
  - o equilíbrio só ajuda circuito mais de 0,3 km abaixo da média do grupo;
  - prefere trocas que não criam pedaço.
  - **rebalancear depois que o usuário tira sarjeta do plano** (pedido "rebalanceia esses circuitos"):
    - primeiro a rota e o polígono acompanham a sarjeta dele: trecho que ficou sem sarjeta é apagado, com a parte dele do polígono (a área sai do plano); trecho cuja sarjeta passou para outro circuito vai junto;
    - depois, só pontas encostadas (rua sem saída, fim de faixa, parte solta), entre circuitos do mesmo turno e das mesmas varrições, até todos ficarem perto da média do grupo. Quem dá pode passar para o vizinho e este para o próximo, em cadeia;
    - ninguém ganha parte de polígono, e nenhum circuito passa a ser espalhado;
    - a rua que o usuário passou à mão para um circuito fica nele. A ligação que segura essa rua no resto do circuito também fica, mesmo que isso deixe a conta menos redonda;
    - ponto de início ou fim só muda se perdeu a rota ou o polígono. Vai para a ponta livre mais perto, que não seja a do outro ponto do circuito.
  - **rebalancear com troca de turno** (pedido "rebalanceie esses circuitos, não tem problema mudar o turno um pouco só não deixe as vias longe"; 4 D1 da mesma área, 2 de dia e 2 de noite):
    - entre o dia e a noite, só quando o usuário deixa mudar o turno;
    - passam só ruas encostadas no circuito que recebe; nenhuma rua fica longe;
    - em cadeia quando um circuito só encosta em outro: o que tem km a menos recebe do único vizinho, e este recebe do próximo. Ex.: o de dia que só encosta no outro de dia recebe dele, e este recebe do de noite;
    - a rua que segue reta por um nó fica num circuito só (`rua_cortada_no_no`). A troca de circuito fica num nó em que as ruas fazem esquina. Se a avenida passa só até o nó da rua que desce, o meio-fio do lado reto troca de circuito em frente a ela, e as pontas da ilha também. Passar junto o trecho até a próxima rua (ex.: os dois lados da ilha, 23 m e 25 m); a rua de antes passa a terminar na avenida e recua no cruzamento;
      - a conferência avisa (`rua_cortada_no_no`) o nó de 2 ou 3 ruas em que um circuito termina e outro começa, seguindo reto (160 graus ou mais, medidos a 10 m). No cruzamento de 4 ruas, não: os dois lados do meio-fio têm esquina. A rota do outro turno ou a de domingo que segue pelos dois lados não conta;
    - depois de passar, a troca nova no lado reto do meio-fio vai para a esquina mais perto (ex.: o bico entre a rua e o bolsão que passou: 3,8 m até a esquina). A parte pequena do polígono que sobra separada e sem rota vai para o vizinho com mais divisa;
    - de preferência, a parte solta de quem dá vai para quem encosta nela: quem dá fica com menos partes;
    - o aviso de espalhado que aparece só por causa das partes que o circuito já tinha vai para o usuário, com a explicação. Ex.: a fileira de prédios fica inteira num circuito e passa de 800 m de ponta a ponta, e os 2 pedaços soltos já existiam. Rua nova longe, não;
    - entre circuitos com os mesmos dias, o km/mês não muda. Dizer quantos km de sarjeta mudaram de turno.
- **Troca de ruas entre circuitos do mesmo dia, ou circuito novo feito com ruas dos outros** (decisão de 15/12/2026):
  - os circuitos que não estão na troca não mudam em nenhuma camada, nem por fiapo nem por acerto de ponto
    (`mudou_fora_da_troca()` aponta os que mudaram);
  - a borda de fora do conjunto trocado continua a mesma;
  - vão ou sobreposição de menos de 1 mm entre dois circuitos trocados vai para o que tem rota nele, ou para o de
    mais divisa;
  - parte sem rota do próprio circuito (até 150 m²) vai para o vizinho trocado com mais divisa;
  - vão de menos de 1 mm que vira buraco dentro de um polígono entra nesse polígono.
- **Barreiras** (a distância em linha reta não basta):
  - **dura**: via que a dupla não atravessa com segurança; o circuito não cruza. No DF: Eixo Rodoviário (Eixão) e Estrada Parque Polícia Militar;
  - **de uma travessia**: o circuito só passa para o outro lado por ruas de frente a até **200 m**, e pedaço longe do outro lado não vale. No DF: L2, W3 e L4 Sul.
- **Beira de lago:**
  - o circuito não fica com pedaços em margens opostas de um braço do lago;
  - a ligação reta entre as partes não pode cruzar a água.
- **Aviso de circuito espalhado** (medido nas linhas da rota; `espalhado()`):
  - pedaço = linhas que se encostam (até 30 m);
  - a dupla anda de pedaço em pedaço pelo elo mais curto, a partir do pedaço mais comprido;
  - o circuito é marcado quando acontece um destes casos:
    - algum pedaço fica a mais de 250 m do resto;
    - anda mais de 400 m entre pedaços;
    - tem 4 pedaços ou mais com mais de 60 m entre eles;
    - tem 3 pedaços ou mais espalhados por mais de 800 m;
    - anda até um pedaço mais do que o comprimento dele (e mais de 150 m).
- **Antes de gerar:**
  - fechar a conta (quantos circuitos de cada frequência por RA e turno);
  - gerar e rever **RA por RA** com o usuário;
  - quando ele disser "não gere ainda", só calcular e discutir.

## 5. Geometria do plano

- **Polígonos:**
  - sem sobreposição e sem buracos;
  - a linha de eixo fica dentro do próprio polígono;
  - depois de qualquer acerto, conferir se sobrou buraco pequeno, vão ou lasquinha:
    - o buraco ou vão pequeno entra no polígono que está em volta;
    - pequeno = menos de 1 m², ou estreito = menos de 20 cm de largura média (2 × área ÷ perímetro). Procurar nos buracos da união dos polígonos de cada turno (o circuito só de domingo é um turno à parte), no plano inteiro (`varricao_manual.fecha_furo`):
      - **furo vazio** (cercado por um polígono só): o de menos de 1 mm de largura é sobra de acerto, nunca é ilha, e sempre fecha. O resto fecha se o plano de antes tinha polígono em 90% dele ou mais; senão pode ser ilha (canteiro, poste) e fica;
      - **vão entre vizinhos** (encosta em dois ou mais polígonos do turno): com 2 mm de largura ou mais, e coberto pelo plano de antes, vai para o vizinho com mais divisa com ele. Com menos de 2 mm não se vê e fica dentro da tolerância do ArcGIS (1 mm) e da resolução do banco: fica;
      - o furo coberto só pelo polígono do outro turno também fecha: cada turno cobre a rua dele;
      - fechar o furo é tirar o anel de dentro, sem mexer em nenhuma coordenada. O vão entra pela união com o vizinho, sem passar pela grade de 1 mm (a grade cria lasquinha nova com o outro vizinho);
      - a conferência avisa (`furo_vazio`, `vao_entre_vizinhos`);
    - se o outro turno tem o mesmo vão no mesmo lugar, entra nos dois, para a área de dia e de noite continuar igual;
    - pedacinho solto de um vizinho dentro do buraco sai do vizinho;
    - parte nova do polígono, pequena (menos de 50 m²), separada do resto e sem rota do circuito, vai para o vizinho com mais divisa, se ele tem metade da borda dela ou mais (`vizinho_da_parte_solta`). Ex.: 4,31 m² do canteiro em volta do meio-fio que foi para o vizinho, depois de refazer o cruzamento. A conferência avisa (`parte_solta_sem_rota`) toda parte assim, nova ou antiga, com o vizinho que fica com ela;
    - lasquinha solta, sem rota, sai do circuito e vai para o vizinho que encosta nela;
    - a parte solta vai só para vizinho do **mesmo turno** (decisão de 14/12/2026; o circuito só de domingo é um turno
      à parte). A conferência mede a divisa só com os vizinhos do mesmo turno;
    - parte solta sem rota e sem meio-fio do circuito (meio-fio a até 1 m conta como dela) sai do polígono, de
      qualquer tamanho: ninguém a varre;
    - a diferença entre a borda antiga e a nova, do lado de fora do polígono, não é vão;
    - vão do desenho entre dois vizinhos volta para quem tinha o lugar antes;
  - o buraco grande que é miolo de quarteirão fica.
- **Duas feições de polígono com o mesmo código** (um corte no ArcMap; decisão de 15/12/2026): juntar as duas antes
  das outras conferências. O polígono juntado por engano volta ao de antes, com a divisa refeita pelo meio-fio de
  agora, e a feição a mais do mesmo circuito volta para a principal.
- **Sobreposição de polígonos do mesmo turno** (decisões de 14 e 15/12/2026; `dono_da_sobreposicao()`):
  - fica com o circuito que tem meio-fio na peça; sem meio-fio de ninguém, com o que tem rota nela;
  - meio-fio dos dois na peça = exceção: o usuário marca na topologia (o script não decide);
  - a rota ou o ponto do outro dentro da peça impede passar tudo: a peça é dividida no meio do caminho entre as
    rotas, e a faixa em volta de cada rota e de cada ponto fica com o dono;
  - a faixa sem rota vai para o dono do meio-fio;
  - a ponta de esquina do meio-fio (até 25 cm) não conta;
  - a parte solta que sobra vai para o vizinho;
  - dia × noite e tesourinha são exceção (desenho).
- **Divisa devolvida** (quando o usuário aponta a divisa no lugar errado; decisões de 15 e 16/12/2026):
  - a base é o polígono de antes da edição mais o que o usuário mudou de propósito; só volta a peça que foi para o
    vizinho;
  - a divisa é refeita só até 3 m da rota ou do meio-fio do lado errado; a ponta de esquina até 25 cm não conta;
  - a área dos dois juntos não muda, e os outros vizinhos também não;
  - a divisão pela zona não deixa parte solta: a parte que encosta na zona, sem rota nem meio-fio do dono (mais de
    0,25 m) e que encosta no outro circuito vai para o outro;
  - divisa refeita por linha reta: a peça larga é dividida pela linha mais perto; a peça fina volta só com o vértice
    que passou do ponto de troca do meio-fio, com a coordenada exata;
  - meio-fio do outro lado da rota do vizinho não se resolve pelo polígono;
  - a divisa que acompanha a ponta de uma linha é refeita só numa faixa de 0,6 m em volta do pedaço que está fora,
    sem passar o polígono inteiro pela grade; o buraquinho novo que nenhum polígono do turno cobre é fechado.
- **A rota (planejado) nunca sai do próprio polígono; a sarjeta (quantificação) pode sair:**
  - vale também para a ponta do trecho que vai até a rua do vizinho no cruzamento;
  - a medida é a da topologia do órgão: regra "Must Be Inside", com tolerância de **1 mm**;
    - acerto feito com tolerância maior (5 cm, ou uma folga de 2 cm em volta da rota do vizinho) deixa pontas de 1 mm a alguns centímetros de fora, e a topologia acusa todas;
  - quando o usuário ajusta a rota pela sarjeta, é o polígono que acompanha:
    - a divisa é refeita pela linha mais perto (rota e sarjeta, a cada 1 m), só numa faixa em volta do que mudou;
    - a ponta que termina em cima da rota do vizinho leva um triângulo fino do polígono dele, com o bico exatamente no fim do trecho. A divisa encosta na rota do vizinho só nesse ponto, e as duas rotas ficam dentro dos próprios polígonos;
    - onde a rota corre rente à divisa, um pouco fora, entra a faixa entre ela e o polígono: o pedaço inteiro que está fora, esticado 5 mm para dentro em cada ponta e com 5 mm de folga;
    - o vão estreito sem polígono, onde a ponta passa, entra no circuito dela;
    - o ponto de início ou fim que ficaria em cima da divisa nova vai antes para outra ponta livre da rota;
    - lasquinha do vizinho que o corte solta vai para o circuito que encosta nela, mas o que acabou de entrar pelo acerto não é lasquinha;
  - o banco arredonda os vértices para a grade de 1 mm, e um vértice novo desloca a divisa em até 0,7 mm. Por isso o acerto é conferido depois de gravado, e repetido se sobrar pedaço fora;
  - a conferência do plugin (`linha_dentro_poligono`) dá erro com a tolerância da topologia (1 mm);
  - para fechar um plano, validar também a topologia do ArcMap numa cópia e contar os erros de "Must Be Inside" que não são exceção: tem de dar zero;
    - a validação do ArcMap só refaz as áreas alteradas dentro dele. O que é gravado por fora não marca área alterada, e a topologia guardada no banco fica mostrando a conta antiga, para mais ou para menos;
    - para a conta real: numa cópia, acrescentar uma regra qualquer à topologia (isso marca o plano inteiro como alterado), validar e contar;
    - a validação muda a geometria: junta os vértices que estão a menos de 1 mm uns dos outros. Por isso é feita numa cópia;
  - bico de polígono com menos de 2 mm de largura some nessa validação, e a ponta de rota que só ele cobria volta a ficar fora. Onde a validação completa ainda acusar a ponta:
    - no nó onde ela encontra rota de vizinho, o circuito fica com o setor em volta do trecho, até a bissetriz com cada ramo de rota do vizinho que sai do mesmo nó (no máximo 90 graus de cada lado, alguns centímetros de raio);
    - onde não há rota de vizinho por perto, com um disco de 5 mm em volta da ponta.
  - regravar um polígono inteiro (ao passar uma rua para ele, tudo vai para a grade de 1 mm) mexe 1 a 2 mm nas divisas longe do que mudou, e pode tirar o bico que deixava a ponta de rota do vizinho a menos de 1 mm da divisa:
    - com os vértices iguais nos dois polígonos, a validação juntava a ponta com o vértice e aceitava; com eles diferentes, acusa "Must Be Inside" na rota do vizinho, que nem mudou;
    - acerto (`trecho_de_antes`): o trecho da divisa entre os dois vértices iguais aos de antes mais perto do nó volta a ser o de antes. O resto do polígono fica;
    - o vizinho que só mudou nesse trecho (por exemplo, pelo acerto de 1 mm) volta inteiro ao de antes;
    - por isso a validação completa do ArcMap entra no ensaio, antes de gravar, e não só no fim.
- **Cruzamento entre circuitos diferentes:**
  - o polígono é quebrado no meio-fio;
  - quem fica com o cruzamento:
    - se só um dos circuitos **segue** pelo cruzamento, fica ele;
    - se os dois seguem, ou os dois terminam, fica a via mais longa;
  - o eixo de quem perde recua 0,5 m para dentro do próprio polígono;
  - a largura da rua é medida pela sarjeta, entre 6 e 25 m do nó;
    - cada lado do eixo é medido à parte, só com a sarjeta paralela a ele (mediana das distâncias de 0,8 a 12 m). Os dois lados podem dar bem diferentes: numa rua deu 2,41 m de um lado e 3,51 m do outro (`meias_larguras`);
  - se der menos de 60% da largura típica da área, usa a típica;
  - quando uma rua troca de circuito, o cruzamento é refeito por essa regra:
    - o eixo de quem passou a seguir é esticado até o nó, para a rota ficar contínua;
    - o eixo de quem passou a perder recua até 0,5 m depois do meio-fio, medido na perpendicular (a rua chega na diagonal: o recuo ao longo da linha é maior; `recuo_no_cruzamento`);
    - o pedaço do cruzamento entre os meios-fios da rua que segue, que ainda era de quem perdeu, passa para quem segue;
    - o ponto de início ou fim que estava no nó vai para a ponta nova;
    - vale também entre o dia e a noite: a rua que passou para um circuito da noite e termina no nó de uma rua do dia que segue recua do mesmo jeito, e o pedaço do cruzamento volta para o circuito do dia (e o contrário, da noite para o dia).
- **Pontas que não encostam** (consertar antes de dividir):
  - no T, a ponta solta é prolongada até a outra linha, se ela estiver a até 3,5 m;
    - a outra linha é quebrada no ponto do encontro (fica com o pedaço maior; o outro vira linha nova com os mesmos atributos). Ponta no meio de outra linha dá o aviso `linha_intersect` no plugin, mesmo sem erro na topologia do ArcMap, e a rede de rotas é quebrada nos encontros;
  - na esquina (L), as duas pontas vão até o canto, se ele estiver a até 3,5 m;
  - ponta solta a até 8 m do eixo de outro circuito, apontando para ele, conta como T.
- **Linhas de rota, uma a uma:**
  - sem linha multiparte: cada parte vira uma linha simples, com os mesmos atributos;
  - duas linhas do mesmo circuito que se cruzam são quebradas no ponto do cruzamento;
  - trecho repetido dentro do mesmo circuito é aparado;
  - passarela e tesourinha, dia x noite e domingo podem cruzar e repetir: é do desenho, e vira exceção na topologia;
  - ponta de rota a menos de 0,5 m de outra linha do mesmo circuito é ligada a ela; a linha que passa do nó é cortada
    no nó (decisão de 14/12/2026);
  - o trecho que ficou no circuito antigo depois que o usuário mudou o polígono em volta dele passa para o circuito do
    polígono.
- **Comprimento das linhas da rota** (decisão de 16/12/2026):
  - no máximo **70 m** (`linha_max_m`), divididas em partes iguais (`partes_iguais()`: 150 m = 3 de 50 m). O órgão
    aceita até 200 m na varrição; acima disso continua erro (`comprimento`). Entre 70 e 200 m é aviso do método
    (`linha_metodo`);
  - com linhas de até 70 m, o aviso de mínimo de 50 m do órgão vira ruído (muitas partes ficam entre 35 e 70 m):
    **a rever** com o usuário;
  - linha com menos de **5 m** (`linha_curta()`):
    - solta, sem ligação nenhuma: sai;
    - que liga a outro circuito: sai, junto com a cadeia de linhas curtas;
    - ligada a uma linha do mesmo circuito: junta com ela, primeiro com a vizinha de 5 m ou mais, e nunca na ponta
      que tem ponto de início ou fim;
    - entre duas junções a menos de 1 m: o nó é ajustado (as ruas se encontram num nó só);
    - entre junções a metros, saindo de uma junção com a outra ponta solta, ou com a ponta no meio de outra linha:
      fica.
- **Linha dupla** (decisão de 14/12/2026; `linha_dupla()`, aviso `linha_dupla`): no plano de antes, cada meio-fio
  da rua era de um circuito, com a sua linha. Quando os dois ficam no mesmo circuito, a rua fica com duas linhas, e o
  certo é uma só, interligada.
  - critério: mesmo circuito; paralelas (até 10 graus); a até 3,5 m uma da outra; lado a lado por 8 m ou por 80% da
    menor; separação quase constante (até 1 m entre 10% e 90% das medidas, a cada 1 m). Linhas que só se encostam
    na ponta não contam;
  - não entram: ruas que se juntam em ângulo fechado e as duas pistas de rua com canteiro (mais de 3,5 m);
  - fica a linha do lado do ponto de início ou fim; sem ponto, a mais comprida;
  - a travessa que chegava na linha que sai passa a chegar na que fica, e esta é quebrada ali (nó novo);
  - a linha que fica é esticada até o nó ou até o fim da rua;
  - nenhuma ligação pode sobrepor outra linha, cruzar ou sair do polígono;
  - depois de esticar até o nó, conferir que a ponta ficou dentro do polígono; se não, a divisa acompanha;
  - ao apagar uma das duas, conferir que ela não era a única linha do circuito naquele trecho;
  - ponta que encosta no meio da linha do vizinho a centímetros do nó vai para o nó;
  - nó novo colado em outro nó: os dois viram um só.
- **Cruzamento em dois níveis** (ponte, viaduto, tesourinha; decisão de 15/12/2026):
  - o meio-fio não troca de circuito no cruzamento: cada via fica inteira no seu circuito;
  - a rota de cima passa por cima sem nó;
  - os dois polígonos cobrem o cruzamento (a sobreposição é exceção).
- **Pista dupla:** o trecho curto (até 20 m) de travessa preso entre dois cortes da mesma via principal (o canteiro) é apagado, e o polígono dele vai para a via principal.
- **Limpeza:**
  - fiapos e espinhos com menos de 0,6 m de largura vão para o vizinho com maior divisa;
  - nunca vai para o vizinho o pedaço onde passa a própria linha de eixo;
  - sobreposição com menos de 1 m² entre vizinhos do mesmo turno é fiapo: fica com o circuito que tem rota nele (ou a rota mais perto) e sai do outro. As das passarelas ficam;
  - quando uma rua passa entre circuitos de turnos diferentes (ou entre semana e domingo), o acerto da divisa pode deixar lasquinhas novas de um polígono sobre o outro (menos de 1 m² por par de circuitos). Elas saem; a sobreposição entre turnos que já existia antes do acerto fica:
    - lasquinha com as duas rotas dentro é dividida pela rota mais perto;
    - com a rota de um só, fica com ele; sem rota, fica com o circuito da rota mais perto;
    - a lasquinha entre turnos que já existia também não pode alargar. O polígono regravado na grade de 1 mm avança alguns décimos de milímetro rente a ela, até longe do que mudou: o que cresceu sai do polígono que avançou (se os dois avançaram, do que tem a rota mais longe);
    - o acerto de 1 mm e o dos fiapos, repetidos depois, podem criar outra lasquinha: repetir os três até não sobrar nenhuma;
    - conferir na topologia completa do ArcMap (numa cópia): a conta de "Must Not Overlap" não pode subir;
  - para gravar polígono, arredondar na resolução do banco (0,1 mm). A grade de 1 mm desloca a divisa inteira e cria fiapos novos com os vizinhos;
  - o nó onde duas divisas se cruzam fora da grade do banco (0,1 mm) é arredondado ao gravar e deixa uma lasquinha de centésimos de milímetro entre os dois vizinhos (ex.: 0,02 mm × 0,7 m). Não se vê e não é sobreposição: a conferência conta só a peça com mais de 0,5 mm de largura ou mais de 1 cm².
- **O meio-fio acompanha a rua:**
  - a sarjeta fica no circuito da rua que ela acompanha;
  - quando uma rua muda de circuito, todo o meio-fio dela vai junto;
  - nenhuma sarjeta pode ficar a mais de 30 m das ruas do próprio circuito e 10 m mais perto da rua de outro circuito do mesmo turno;
  - quando o pedido é passar **só a sarjeta** (sem a rua):
    - as duas pontas do pedaço que passa ficam na esquina, nunca no lado reto do meio-fio;
    - a rota e o polígono ficam onde estão; o km, o km/mês e os relatórios dos dois circuitos acompanham a sarjeta;
    - a sarjeta passa a ficar longe da rua do próprio circuito. O aviso fica, e a rota e o polígono só passam se o usuário quiser (perguntar antes);
    - avisar se quem recebe passa do teto;
    - quando o usuário pede depois para arrumar o resto, a rota e o polígono do mesmo lado passam até as mesmas esquinas, só com a sarjeta mantida (o km não muda), e o aviso de sarjeta longe acaba. A rua que segue reta pelo nó, fora do que ele marcou (ex.: o trecho em frente a uma ilha), fica onde está e vira pergunta (`rua_cortada_no_no`). Se o usuário decidir deixar, fica, e o aviso daquele nó continua.
- **Sarjeta dividida:**
  - a troca de circuito na sarjeta só é certa **na esquina**;
  - meio da rua, fim de rua e ponta de ilha são erro;
  - quando uma rua troca de circuito, o pedacinho de meio-fio que vai junto e fica no meio do meio-fio de outros (no lado reto do T, ou o começo da rua do vizinho logo depois da esquina, com as duas pontas no meio-fio de outro circuito) volta para o circuito que tinha esse meio-fio. Vale também entre o dia e a noite;
    - se ninguém em volta tinha esse meio-fio, ele fica com o vizinho dos dois lados (`dono_do_pedacinho`). Isso acontece quando o meio-fio era do próprio circuito, que tinha a rua toda, e a rua passou para o vizinho. Ex.: a avenida dupla passou para o vizinho, e 0,88 m do meio-fio do canteiro, em frente à rua que ficou, sobrou no meio do meio-fio dele;
    - meio-fio de um circuito no meio do meio-fio do vizinho (dentro do polígono do vizinho, com o vizinho dos dois lados e longe da esquina) passa para o vizinho, emendado na linha dele sem nó novo; o km, o km/mês e o relatório acompanham (decisão de 16/12/2026);
  - a troca que cai no lado reto de um T (o meio-fio segue reto e muda de circuito no ponto em que a rua de frente chega) vai para a esquina mais perto (`esquina_do_meio_fio`):
    - esquina = ângulo de 40 a 150 graus entre os dois lados, medido com 10 m de cada lado; 160 graus ou mais é linha reta (`troca_em_linha_reta`);
    - o meio-fio que chega ao T é cortado no vértice do meio da curva da esquina. O pedaço entre a esquina e o T volta para o circuito que já tinha o meio-fio daquele lado, juntado à linha dele (sem nó novo);
    - entre duas esquinas possíveis, fica a que devolve o meio-fio a quem já tinha a rua daquele lado. A outra daria a um circuito o meio-fio de uma rua que é só do vizinho;
    - só a sarjeta muda (km, km/mês e relatórios); os polígonos ficam;
  - o balão de retorno fica num circuito só;
  - sarjeta repetida só se for no mesmo circuito;
  - a mesma sarjeta em dois circuitos do **mesmo turno** conta o km duas vezes: é erro (`sarjeta_dois_circuitos`);
    - ela fica com o circuito de **maior frequência** (mais dias de segunda a sábado);
    - com a mesma frequência, fica com o circuito em cujo polígono está, ou com o da rota mais perto;
    - o outro circuito perde o pedaço, e o km dele é recalculado;
  - entre o diurno e o noturno, e com circuito só de domingo, a repetição é do desenho.
- **Rua com circuito de dia e de noite:** o polígono fica com um só, e o eixo do outro passa por dentro dele (aceito).
- **Área varrida duas vezes ao dia** (de dia e de noite, marcada pelo órgão ou pela empresa):
  - a área é **exatamente a mesma** nos dois turnos: a sarjeta, a rota e o polígono da noite são os do dia, um sobre o outro;
  - ficam de fora da noite só as vias marcadas como só de dia, com a faixa de polígono delas;
  - passagem interna que só a noite tinha passa a ser também do dia;
  - a divisão em circuitos pode ser diferente em cada turno (ex.: 2 circuitos de dia e 3 de noite);
  - o meio-fio e as ruas da noite fora da área marcada não mudam;
  - a conferência registra a sobreposição dia x noite à parte (`poligono_dia_noite`), não como erro;
  - o polígono de **cada turno** cobre a rua dele inteira, mesmo onde há polígono do outro turno. Buraco ou falha no polígono de um turno ocupado só pelo polígono do outro turno é erro: sobra da regra antiga de não sobrepor dia e noite. A conferência avisa (`buraco_outro_turno`). O miolo de quarteirão, sem polígono de ninguém, não é buraco;
  - no mapa A4 de cada circuito aparece só o polígono dele: uma falha assim aparece como buraco no trecho.
  - quando o usuário desenha a sarjeta da noite em cima da do dia, o resto acompanha:
    - a rota de dia que estiver em outro circuito de dia passa para o circuito de dia que tem a sarjeta, com a parte do polígono dela;
    - a noite recebe a cópia exata dessa rota e a mesma área de polígono;
    - o km da noite é recalculado pela sarjeta desenhada;
    - a ponta de trecho passado que fica dentro do polígono do vizinho recua até ficar 0,5 m dentro do próprio polígono;
    - ponto de início ou fim que ficou sem linha (o trecho foi apagado) vai para a ponta de trecho do próprio circuito mais perto;
    - o resto dos dois circuitos não muda: só a área marcada fica com os dois polígonos.
  - **avenida com faixas** (de dia o polígono são as faixas dos lados e de noite a faixa do meio, ou o contrário): o polígono fica nos dois turnos, e só ele muda:
    - trecho companheiro é o que anda lado a lado com a rota do outro turno: metade ou mais do comprimento a até 20 m dela;
    - o dia ganha a parte do polígono de cada noturno que fica mais perto dos trechos companheiros dele do que dos outros trechos do mesmo noturno;
    - cada noturno ganha a parte do polígono de dia que fica mais perto da rota dele;
    - a noite só ganha o que é do circuito de dia da avenida ou vão vazio: polígono de outro circuito de dia vizinho não entra;
    - falhas que somem: o vão com menos de 2 m entre as faixas, o buraquinho de milímetro, o pedaço cercado que só tinha polígono do outro turno e a mordida na boca da travessa que é só de um turno;
    - a ilha sem polígono de ninguém (canteiro, rotatória) continua buraco nos dois turnos;
    - o que é só de um turno (travessa, transversal) continua só dele;
    - a lasquinha solta que sobra do fechamento dos vãos sai.
- **Passarelas e tesourinhas:** nos cruzamentos com elas, os polígonos podem ficar um sobre o outro. A conferência conta essas sobreposições à parte.
- **Pontos de início e fim** (decisões de 14 a 16/12/2026):
  - ficam na **última ponta** de uma linha do próprio circuito (nó do circuito aceito), com a coordenada exata da
    ponta, dentro do polígono e a pelo menos **1 m** da borda;
  - padrão: início na ponta de via mais ao norte e fim na mais ao sul;
  - ponto em cima de divisa, ou a menos de 1 m dela, é erro da topologia ("Must Be Properly Inside"). O ponto não
    vai para outra rua (`afastar_ponto_da_borda()`):
    - na divisa, a linha termina no ponto: a ponta da linha recua junto com o ponto até ele ficar a 1 m da borda;
    - se o recuo passaria de 2 m (a linha corre junto da divisa), a divisa acompanha o ponto: um disco de 1,05 m em
      volta dele, tirado do vizinho do mesmo turno, sem chegar na rota, no meio-fio nem nos pontos do vizinho;
    - ponto no meio de uma linha, a 1 a 2 m de um nó do circuito na divisa: o pedacinho até o nó sai e o ponto
      fica na ponta;
    - ponto num nó de duas linhas: um pedaço de uma das linhas é cortado, e o ponto fica na ponta dela;
    - ponto a menos de 1 m da divisa numa ponta solta recua com a ponta da linha; num nó onde a rota continua, a
      divisa acompanha o ponto;
  - ponto que ficou sem linha (o usuário apagou a rota onde ele estava) vai para a ponta da rota do próprio
    circuito mais perto do lugar de antes (nó aceito), a 1 m ou mais da borda e que não seja a do outro ponto do
    circuito (`ponta_para_o_ponto()`). O endereço muda só se a via mudar;
  - no nó onde as rotas de dois circuitos se encontram, a divisa passa pelo nó: cada circuito fica com o setor em volta da própria rota, até a bissetriz com a rota do vizinho;
    - dar a um deles um disco em volta do nó deixa o ponto do outro colado na divisa;
  - ponto que um acerto automático levou para longe volta para o lugar de antes.
- **Edição à mão da sarjeta** (ArcMap ou QGIS): depois dela, recalcular `extensao_sarjeta`. A rota, a área e os pontos acompanham a sarjeta editada.
  - quando o usuário passa meio-fio de um circuito para outro, o campo de km (extensão e km/mês, na mesma
    proporção), a rota e o polígono acompanham, e o relatório da RA também (decisões de 15/12/2026).

## 6. Domingo

- **Folguistas do domingo** = pessoas que varrem no domingo ÷ 5. Na 6x1 era ÷ 6.
  - Eles cobrem na semana a folga de quem varreu no domingo.
- **km por mês do domingo** = km de cada domingo × **4,42** domingos por mês (`domingos_mes`; decisão de 16/12/2026,
  antes × 4,33). Os outros dias continuam × 4,33.
- **Faixas varridas em domingos alternados** (ex.: Faixas do Eixão, Norte num domingo e Sul no outro):
  - é uma dupla que se alterna;
  - o km do mês conta metade: cada faixa × 2,21 (`km_mes_domingo(alterna=True)`).
- **Rodízio em 2 ciclos** (decisão de 11/12/2026; antes eram 3 turmas):
  - Ciclo 1 = domingo da 1ª semana, Ciclo 2 = domingo da 2ª semana, e volta para o Ciclo 1
    (`ciclo_do_domingo`);
  - os circuitos de domingo são varridos todo domingo; só as faixas alternadas (Eixão) são de 15 em 15 dias. Com 2
    ciclos, cada equipe de faixa faz sempre a mesma: Ciclo 1 a dos domingos ímpares, Ciclo 2 a dos pares
    (`faixa_do_domingo`);
  - cada circuito de domingo tem 1 equipe por ciclo, escolhida entre as equipes de 6 dias do diurno mais perto;
  - essas equipes são só da RA do domingo (a RA central, onde ficam os circuitos de domingo). Equipes de RAs vizinhas
    não entram, nem para um circuito de domingo que fica numa RA vizinha;
  - cada equipe varre 1 domingo a cada 2 (de 15 em 15 dias);
  - os folguistas do domingo são fixos e folgam sempre no mesmo dia;
  - a folga do domingo cai em dia diferente da folga normal, de preferência colada nela.

## 7. Duplas, VMs e nomes

- **VM** = equipamento = a dupla de hoje.
- **Cada equipe nova fica com o VM que mais varre hoje o mesmo lugar:**
  - mede-se a área em comum entre o polígono de hoje e o novo;
  - o casamento é ótimo, por grupo de folga e turno;
  - os VMs que sobram vão para os folguistas do grupo;
  - o que ainda faltar vai pelo centro mais perto.
- **Nomes das duplas** (listas "VM e Dupla" em PDF e planilhas "DUPLAS" em .xlsx):
  - o PDF ganha da planilha; a planilha só completa o que falta;
  - entre versões do mesmo arquivo ("X.pdf" e "X (1).pdf"), vale só a mais nova;
  - os arquivos são lidos do mais antigo para o mais novo (`listas_validas()`, `juntar_listas()`);
  - chave do VM com 3 algarismos (`chave_vm()`: "VM 18" → "VM018").
- **Turno da lista contra a planilha de distribuição** (`corrigir_turnos()`):
  - quando o VM está num turno na lista de duplas e em outro na planilha de quem faz o quê
    hoje, vale o turno da lista;
  - o VM fica com o circuito do turno da lista, na mesma RA, que ninguém faz na distribuição,
    se houver um só;
  - se houver mais de um, ou nenhum, ele fica sem circuito de hoje e o planejamento decide;
  - o erro é avisado a quem cuida da planilha, que não é alterada.
- **As RAs distantes fecham entre elas:**
  - o número de varredores fecha dentro de cada grupo de RAs próximas; ninguém muda de grupo;
  - cada dupla nova fica com um VM de hoje do próprio grupo e do mesmo turno;
  - dupla sem VM no grupo = falta gente; VM sem dupla no grupo = sobra;
  - dentro do grupo, quem sobra cobre o que falta: primeiro no mesmo turno, depois trocando de turno;
  - o que ainda falta é reserva da região ou contratação; o que ainda sobra é remanejado;
  - conferência: em cada grupo, novo − hoje = o que falta − o que sobra.
- **Relação dos varredores por RA e onde falta gente:**
  - uma linha por pessoa: equipe nova, VM, turno, RA de hoje e RA nova;
  - situação de cada pessoa:
    - fica na mesma RA;
    - vem de outra RA do mesmo grupo;
    - falta gente: dupla sem VM do próprio grupo;
    - falta nome: VM sem nome nas listas;
  - saldo de cada RA e turno: novo − hoje = chegam − saem + falta gente − sobram + 3º varredor
    novo − 3º varredor de hoje;
  - o 3º varredor de uma equipe que deixa de ter 3º conta como sobra do grupo.
- **Escala nominal (planilha para preencher):**
  - separada por RA e turno (diurno, noturno e, na RA do domingo, o domingo); as equipes em ordem de circuito e,
    depois, os folguistas;
  - uma pessoa por linha, com a matrícula numa coluna só. A matrícula é **número**: o zero da frente não conta
    ("0123" e "123" são a mesma matrícula), tanto na lista quanto na busca do nome;
  - o nome vem de uma aba "Funcionários" pela matrícula (PROCV). Os nomes nos dias do folguista e no domingo também são
    fórmula, ligados às linhas da equipe: trocou a matrícula, muda em todo lugar;
  - matrícula vazia ou que não é número (por exemplo, "-" no 3º varredor sem nome) = "falta a matrícula";
  - **amarelo = erro na matrícula**, por formatação condicional (muda sozinho quando a matrícula muda): matrícula
    repetida em "Funcionários" com nomes diferentes (a fórmula acha só a primeira) ou matrícula que não está lá;
  - ao refazer a escala, a matrícula digitada e as linhas acrescentadas em "Funcionários" ficam como estão;
  - depois que o Excel calcula, conferir os nomes e as linhas amarelas contra o esperado antes de trocar a planilha.
- **Folgas na própria escala nominal (decisão de 11/12/2026):** os dias de folga e o domingo de cada pessoa já aparecem
  na escala nominal; a planilha não tem abas de folga à parte (do domingo e da semana). O rodízio e as folgas continuam
  montados e conferidos, porque a escala parte deles.
- **Lista de funcionários × lista oficial de equipes (decisão de 11/12/2026):** conferir a lista de funcionários da
  escala com a lista oficial (VM, matrícula e nome de cada pessoa), só lendo as duas (`comparar_nomes()`,
  `matriculas_vizinhas()`, `matriculas_trocadas()`):
  - pela matrícula (número; o zero da frente não conta): quem está nas duas, só numa e só na outra; para quem está nas
    duas, o nome, o turno, o VM e o monitor;
  - nomes: acento, caixa, pontuação, "(FÉRIAS)" e os conectores (DE, DA, DO, DOS, DAS, E) não contam. Nome com menos
    sobrenomes ou com iniciais, na mesma ordem e com o mesmo primeiro nome, é a mesma pessoa abreviada (as iniciais
    valem dos dois lados); letra, acento ou espaço diferente é "grafia";
  - **mesma pessoa com matrícula diferente** só quando o VM amarra: mesmo VM e nome que não é diferente. Sem VM
    (reserva, substituto), só com nome igual ou abreviado e números vizinhos (um algarismo diferente ou dois vizinhos
    trocados, como "4512" e "4521"). Nome parecido sozinho não basta: "MARINA" e "MARIANA" são duas pessoas;
  - o número da planilha que já é de outra pessoa com esse nome na lista oficial está certo (homônimos);
  - nome só com o primeiro nome não serve para juntar ninguém;
  - na escala nominal, apontar as equipes cujo VM tem outras pessoas na lista oficial;
  - o resultado vai numa planilha à parte, uma aba por assunto. A lista de funcionários não muda sem o usuário dizer
    qual número vale.
- **Lista de funcionários editada pelo usuário: a escala acompanha (decisão de 14/12/2026).** Ele troca ou apaga a
  matrícula de alguém, ou digita a pessoa de novo no fim com o número certo, sem avisar (`acompanhar_matriculas()`):
  - cada linha da escala aponta, pelo número que tinha, para uma pessoa da lista de antes; a mesma pessoa é procurada
    na lista de depois pelo nome (acento, caixa, pontuação e "(FÉRIAS)" não contam);
  - número trocado → a linha fica com o número novo. A pessoa digitada de novo com outro número, com a linha velha
    ainda na lista → vale o número que não estava na lista de antes;
  - número apagado → a linha fica sem matrícula ("falta a matrícula"), com uma nota de quem ficou com o número;
  - número repetido na lista de antes → decide o VM da linha. Sem VM que decida, ou com homônimos, a linha fica como
    está e vai para o usuário;
  - número novo que ainda é de outra pessoa → avisar (a escala também mostra em amarelo, como repetida);
  - a linha que o usuário já acertou à mão fica como está;
  - a linha velha da pessoa digitada de novo sai; a nova fica como o usuário digitou, só completada nos campos vazios
    (turno, VM, monitor e trecho) com os da velha. A lista de origem fica vazia: a linha foi digitada
    (`linhas_velhas_repetidas()`).
- **Ao refazer a lista de funcionários** (`quem_entra_das_listas()`, decisão de 14/12/2026): as linhas da aba ficam como
  estão, inclusive as sem matrícula; das listas (PDFs e planilhas de duplas) entram só as pessoas novas.
  - quem está na aba com outro número, ou sem número, não volta das listas antigas com o número velho. Lição: a
    regravação tirava as linhas sem matrícula e trazia de volta os números que o usuário tinha trocado;
  - o homônimo que só está nas listas também fica de fora. Por isso, quem não volta sai numa lista à parte, para
    conferir;
  - linha sem matrícula não acha ninguém pelo número, e duas linhas sem matrícula não são "matrícula repetida".
- **O VM da equipe segue a dupla** (`vms_das_equipes()`, decisão de 14/12/2026). Na escala nominal, o VM de cada equipe
  é fórmula, pela lista de funcionários:
  - é o VM da 1ª pessoa da equipe que tem VM na lista (vale a 1ª linha da matrícula). RESERVA, matrícula vazia ou fora
    da lista passam a vez; "VM115" vale como "VM 115". Trocou a matrícula, muda o VM;
  - VM novo (o usuário pede VMs que ainda não têm dupla) entra na lista como linha de VM novo: 2 linhas por VM, uma vez
    só. A equipe sem ninguém com VM recebe, de cima para baixo, os VMs novos que nenhuma dupla da escala usa; quando
    acabam, a equipe fica "sem VM". A linha do VM novo diz para qual equipe ele vai;
  - quando o usuário resolve um problema (põe a dupla de um VM na escala, acerta um VM na lista), o VM vai com a dupla
    e as outras equipes se ajustam sozinhas. Os textos que citam o VM ("quem varre", "no lugar do", domingo) pegam o
    VM da linha da equipe;
  - o mesmo VM em duas equipes fica em amarelo (a dupla foi separada);
  - lição: com o VM pelo lugar (sugestão da relação de varredores), havia equipes mostrando o VM de outra dupla e
    equipes "sem VM" a mais, porque a lista tinha menos VMs que equipes.
- **Nota à mão na Observação fica** (`observacao_com_notas()`, decisão de 14/12/2026): ao refazer a escala, o texto do
  gerador é refeito e as linhas que ele não escreve ficam embaixo. Linha que começa como um texto do gerador é dele e é
  refeita, mesmo que tenha mudado. Por isso todo texto novo do gerador tem de começar como um dos que ele já conhece
  (senão vira nota na regravação seguinte).
- **Observação da sugestão × matrícula digitada** (`matricula_de_outra_pessoa()`, decisão de 14/12/2026): a
  Observação escrita para a pessoa sugerida sai quando a matrícula digitada é de **outra pessoa** (nome diferente na
  lista de funcionários), ou quando a vaga sem sugestão é preenchida. O mesmo nome com outro número (matrícula
  corrigida), "-" e vazio ficam com a Observação.
- **Dias do folguista** (`texto_dia_folguista()`, decisão de 16/12/2026): no dia em que faz um circuito sem par,
  "faz o <tipo> <circuito> (reserva)", em azul; o dia livre é "reserva", em cinza.
- **Planilha de duplas por dia** (decisões de 15 e 16/12/2026): quantas duplas varrem de fato em cada dia, de segunda a
  domingo (`duplas_por_dia()`), tirada da escala nominal:
  - uma aba por grupo de RAs, com os grupos que o usuário escolher; uma tabela por turno com as RAs do grupo juntas;
    a coluna do VM e, na folga, o VM de quem varre no lugar; os folguistas ficam fora da conta;
  - no alto de cada aba, a tabela antes × depois (6x1 × 5x2, Novo − Hoje e a soma do grupo), conferida com a escala
    e com a base;
  - o folguista só cobre outra aba se for do mesmo grupo de folga, e isso fica anotado nas duas abas;
  - **igual ao quadro**: a planilha bate célula a célula com a escala nominal, na mesma ordem da aba nominal (o teste
    lê o quadro direto); a coluna Dom tem cor própria;
  - **toda linha mostra 5 dias de trabalho e 2 folgas** (`semana_cinco_e_duas()`). As duplas do rodízio do domingo
    aparecem em duas tabelas: na semana normal, o domingo é só "folga"; na **semana do domingo**, as 2 folgas e o
    circuito do domingo, com o Ciclo 1 em cima e o Ciclo 2 embaixo, cada um aberto por uma faixa com o número de
    duplas, na ordem da parte do domingo da aba nominal (`blocos_semana_domingo()`);
  - o domingo em rodízio tem uma conta por ciclo; a folga a mais da semana do ciclo é coberta pelos folguistas do
    domingo;
  - conferir que toda RA da escala, todo circuito da base e toda dupla do rodízio estão em alguma aba
    (`faltam_nas_abas()`);
  - na regravação, uma aba só sai se as RAs dela continuam em outra aba (`abas_que_saem()`);
  - toda aba gerada grava o papel **A4** (`abas_sem_a4()`): sem isso, ao salvar a pasta inteira em PDF, a aba pode
    ficar de fora sem aviso.
- **O que o usuário digitou não se perde (lição de 11/12/2026):** uma regravação trocou pela sugestão matrículas
  digitadas à mão, sem erro nenhum, porque a leitura reconhecia a linha de pessoa pelo começo do texto da fórmula e a
  fórmula tinha mudado. Por isso:
  - reconhecer a linha pelo que a fórmula faz (a busca na lista), não pelo começo do texto dela;
  - se a aba existe e a leitura não acha nenhuma linha, parar com erro (nunca seguir com "nada digitado");
  - ida e volta: quem monta a aba lê de volta o que montou e confere que acha as mesmas matrículas;
  - antes de trocar a planilha, comparar as matrículas das linhas de equipe com as da planilha de antes: têm de ser
    iguais. Mudou uma, não grava;
  - a mesma leitura serve a quem gera e a quem confere (um módulo só).
- **A planilha é do usuário:** ele ordena tabelas, muda abas de lugar e põe linhas de título no meio. Então:
  - conta corrida (coluna "Contagem") com fórmula que não depende da ordem das linhas (soma da 1ª linha da tabela
    até a linha atual), e contagem de equipes pelas linhas que têm número de pessoas;
  - aba refeita volta para o lugar onde estava;
  - ordenar leva o texto, mas não a altura da linha: ajustar a altura depois;
  - abas largas saem deitadas e ajustadas a 1 página de largura.
- **Uma sugestão de nomes só:** a planilha não fica com duas abas que dão VM e nomes por regras diferentes (a sugestão
  só pelo lugar e a que fecha dentro do grupo de RAs). Vale a da escala nominal; a outra sai.
- **Quadro para leigos:**
  - nunca mostrar dupla quebrada (por exemplo, 211,6);
  - explicar equipe por equipe, com os circuitos, até fechar o total de pessoas;
  - ao contar equipes, dizer o que entra: as duplas de segunda a sábado são uma conta; as duplas de folguistas do
    domingo entram à parte (não somar as duas sem avisar).
- Nomes e matrículas são dados pessoais: **nunca** entram no repositório.

## 8. Mapas A4 por circuito e pontos de apoio

- **Mapa A4:**
  - uma página por circuito: Data Driven Pages no ArcMap ou Atlas no QGIS;
  - nome da página = código do circuito;
  - PDFs em `Mapas_A4/PDF/<RA>/<código>.pdf`.
- **Pontos de apoio** (NR-38):
  - cada página mostra só os pontos cujo campo `CIRCUITO` é o código da página: consulta por página no ArcMap, filtro por `@atlas_pagename` no QGIS;
  - **um ponto de apoio por circuito** (decisão de 15/12/2026; `um_ponto_por_circuito()`):
    - o lugar mais perto da área do circuito (dentro da área conta 0 m), entre os que aparecem no mapa dele (dentro
      do quadro da página, a 5 mm ou mais da beirada); no empate, o mais perto da rota;
    - lugar a mais de **300 m** da área não conta: o circuito fica sem ponto;
    - um lugar pode servir a vários circuitos: primeiro usa os registros repetidos que o lugar já tinha, depois faz
      cópia (mesma posição e campos); o registro que sobra fica com circuito 0, e nada é apagado
      (`registros_de_apoio()`). Os pontos não saem do lugar;
    - entrega: só os pontos com circuito, um por circuito, e um .lyr com o filtro por página;
  - regra antiga (`pontos_apoio_por_circuito()`), ainda no código para ligar os pontos aos circuitos novos: cada lugar
    vira um registro para **cada** circuito cuja área fica a até 30 m (sem nenhum, o mais perto), com os campos
    `CIRC_ANT` e `DIST_M`, num shapefile em UTF-8, sem alterar o original.
- **Descritivo em PDF A4** (decisão de 16/12/2026): uma página por circuito, com o cabeçalho em todas, na ordem do
  mapa A4 (página N do descritivo = circuito da página N do mapa; `ordem_do_mapa()`). Refazer quando a planilha do
  descritivo ou o mapa mudarem. No Excel, não usar "redefinir todas as quebras de página": volta a escala para 100%.
- **Texto do tamanho médio:**
  - "TAMANHO MÉDIO GERAL: x,xx km" = média por varredor, arredondada **uma vez** em 2 casas, × 2;
  - exemplo: 2,89 × 2 = 5,78 (`tamanho_medio_texto()`).
  - A média pode ser de dois jeitos (`tamanho_medio`; cada edital pode pedir um):
    - `por_dia` (padrão): pesada pelos dias de varrição de seg a sáb, Σ km × dias ÷ Σ dias. É a
      média que a equipe varre num dia de trabalho;
    - `simples`: média dos circuitos, cada um conta uma vez.
  - Circuito só de domingo fica de fora.
  - Na varrição mecanizada a equipe é a máquina: use `varredores=1` em `tamanho_medio()`.
- **Logos:** ficam na pasta `Codigo/Logos` da plataforma, fora do repositório.

## 9. Como gravar

- **O plano novo sai de uma cópia inteira do plano original:**
  - mantém domínios, apelidos, tabelas e ferramentas;
  - só as feições que mudam são editadas;
  - nunca recriar as camadas.
- **Antes de cada gravação:**
  - fazer cópia de segurança (`copia_<ddmm_hhmmss>_antes_<o que>`);
  - criar uma trava (`GRAVANDO.txt`), que é apagada no fim;
  - se outra sessão estiver gravando, esperar.
- **Nunca** restaurar o plano inteiro a partir de uma cópia: desfazer só o que mudou.
- **A conferência de cada gravação compara antes e depois, no plano inteiro:**
  - furos vazios e vãos entre vizinhos: nenhum novo, nem os de menos de 1 mm;
  - trocas de circuito do meio-fio em linha reta: nenhuma nova;
  - sobreposição do mesmo turno: nenhuma nova que se veja;
  - sobreposição entre turnos (dia x noite, semana x domingo): nenhuma nova. Quando uma parte do polígono passa entre dois circuitos do mesmo turno, a sobreposição dela com o domingo ou com o outro turno vai junto. Não é nova: comparar com os dois circuitos juntos, vizinho por vizinho, e só a soma que sobe (mais de 0,01 m²) é nova (`sobreposicao_nova_entre_turnos`). Ex.: 498 m² de um circuito de domingo sobre quem deu viraram 249 m² sobre cada um dos dois. Na conferência do plugin aparece um `poligono_dia_noite` a mais (o par de quem recebeu), que é o mesmo pedaço;
  - Um acerto de cruzamentos deixou 10 furos de menos de 1 mm dentro de polígonos, que só apareceram na revisão seguinte: a conferência dele não contava furos.
- **Conferência completa do plano, a pedido ("confere tudo"):** só leitura, num retrato do plano. Conferir é ler: nada é corrigido sem o usuário pedir.
  - primeiro comparar o retrato com o último estado gravado. O que o usuário desenhou à mão no meio tempo (ex.: polígono redesenhado para acompanhar a sarjeta) vale como decisão dele, e as regras são conferidas em cima desse desenho;
  - as 4 camadas com os mesmos circuitos: uma sarjeta, um início e um fim por circuito, e rota que varre em todos;
  - frequência escrita igual aos dias marcados; turno, horário e frequência iguais entre área, sarjeta e pontos;
  - km do campo igual ao desenho, e km/mês = km × dias × semanas do mês;
  - rota dentro do próprio polígono; sobreposição que se vê no mesmo turno só nas passarelas; pontos em cima da rota do próprio circuito;
  - topologia completa do ArcMap numa cópia, antes × depois, também depois de cada gravação que mexe em polígono: a sobreposição entre turnos do polígono mexido volta como erro até a exceção ser marcada de novo;
  - descritivo, relatórios e totais do quadro iguais à base;
  - o resultado separa três coisas: erro novo (corrigir), sobra antiga pequena (perguntar) e aviso do desenho (dia × noite, domingo, passarelas, trechos curtos, ponto a 0,5 m da divisa);
  - divisa desenhada à mão em cima do eixo de uma rua (cada meio-fio num circuito): a rota cai alguns centímetros para fora do próprio polígono e aparece como erro de rota fora. O acerto é na divisa, que passa para o outro lado do eixo; a rota continua no circuito dela.
- **Gravação por fora do ArcMap não marca área alterada:**
  - a validação da topologia não refaz o que o script mexeu, e a lista de erros do usuário fica velha;
  - depois de gravar, regravar a mesma geometria das feições mudadas numa sessão de edição do ArcGIS: a área fica marcada, e o "Validar" do usuário passa a refazê-la;
  - de preferência com o ArcMap fechado. Com ele aberto a marcação entra, mas a sessão termina com erro de trava;
  - a contagem de áreas alteradas pode parar num teto (999) e não diz se a marcação entrou: conferir pela área coberta, antes x depois;
  - a regravação pelo ArcGIS junta os vértices que estão a menos de 1 mm uns dos outros (tolerância) e pode tirar buraquinho vazio. A borda mexe até 1 mm e pode criar fiapo com o vizinho. Depois de marcar, conferir de novo (rota dentro, fiapos, sobreposição); o fiapo que aparecer sai por fora, e a área continua marcada;
  - ao validar aparecem também os erros que são do desenho (dia x noite, domingo, passarelas, pontas soltas), para marcar como exceção.
- **Edição ao mesmo tempo com o usuário** (ArcMap):
  - avisar antes de gravar;
  - só gravar sem `*.ed.lock`;
  - depois, fazer rota, área e pontos acompanharem o que ele editou;
  - se ele mesmo já fez a rota, o polígono e o ponto acompanharem a sarjeta, o desenho dele fica, depois de conferido nas regras. Só o km acompanha: extensão da sarjeta e km/mês pela geometria, e os relatórios;
  - o km da sarjeta e o km/mês sempre acompanham o desenho. O meio-fio passado à mão deixa o campo com o km de antes; a conferência avisa (`km_sarjeta_desenho`);
    - a extensão guardada no campo tem de ser **igual ao comprimento desenhado**, e o km/mês = km × dias por semana × 4,33 (o domingo × 4,42). A diferença pode vir do plano original;
    - ao corrigir, gravar **só os campos** (extensão, comprimento em km e km/mês), sem a geometria junto: regravar a geometria faz o ArcGIS marcar "área alterada" na topologia em volta do circuito (decisão de 21/12/2026);
    - a conferência da correção: só esses campos mudaram, só nos circuitos corrigidos; as outras camadas ficaram iguais; nenhuma área alterada nova; extensão = desenho em todos os circuitos; a diferença do total é só a dos corrigidos;
  - antes de gravar, comparar a principal com o retrato do ensaio. Se ele mexeu nesse meio-tempo, tirar retrato novo e repetir o ensaio em cima do que ele fez.
- **Prints do usuário:**
  - cor = frequência;
  - tracejado = noturno;
  - a coordenada da barra é o canto de cima à esquerda;
  - dois círculos com "muda esses dois" = os dois grupos trocam de dia entre si;
  - seta que leva vias para circuito de outra frequência: perguntar antes de gravar;
  - mudança de print que foi desfeita e o usuário pede de volta: refazer os mesmos passos da primeira vez, na mesma ordem. O km de cada circuito tem de voltar exatamente ao daquela vez, e o endereçamento volta ao texto daquela vez. A seta para outra frequência continua precisando de pergunta;
  - seta que devolve ao circuito de antes uma rua que uma gravação já tinha trocado:
    - desfazer só as feições daquela gravação, voltando exatamente às de antes dela (geometria e campos), e o relatório da RA também;
    - antes, conferir que estão como aquela gravação deixou. Se alguma mudou depois, não restaurar: refazer pelos passos normais;
  - trecho que, com a troca, fica longe do resto do circuito (aviso de circuito espalhado): perguntar para onde vai;
    - ele vai inteiro (rota, polígono e sarjeta);
    - as pontas que paravam antes do cruzamento do circuito que recebe vão até o nó (regra do cruzamento);
    - o ponto de início ou fim que ficava nele vai para a ponta livre mais perto do circuito de antes.
  - círculo em volta de dois circuitos do mesmo turno e das mesmas varrições, com "rebalanceia":
    - primeiro olhar as partes soltas de um que ficam dentro da área do outro. Exemplo: uma rua que desce pelo meio das ruas do vizinho, com os cruzamentos do vizinho, fica cortada em pedaços soltos;
    - esses pedaços passam inteiros para o vizinho. O circuito que dá fica com menos partes, ninguém ganha parte e o km/mês não muda (só o dia dessas ruas);
    - só depois, se ainda faltar km, outras pontas encostadas;
  - laço numa parte solta de um circuito com "→ D1" (o usuário pede a mudança de frequência, então não precisa perguntar):
    - quando o print não diz qual D1, vai para o D1 vizinho que mais precisa de km;
    - se a parte só encosta numa parte solta de outro D1, e essa parte liga ao D1 que recebe (ex.: estacionamento e a rua de acesso dele), passam as duas: primeiro a ligação, depois a parte (`cadeia_de_partes`). Passar a parte direto daria uma parte nova a quem recebe;
    - o ponto de início ou fim que ficava na parte vai para a ponta livre mais perto do circuito que a perdeu;
    - o circuito que perdeu a parte pode ficar abaixo de 5 km quando não encosta em nenhum circuito do mesmo turno e das mesmas varrições. Gravar assim e avisar; ruas de outra frequência para completar só com pergunta;
    - avisar quanto o km/mês sobe (km da parte × diferença de dias × 4,33).
- **Renumeração:**
  - o código segue a faixa da RA;
  - em sequência: área, diurno/noturno, D1/A3/A2/A1;
  - no Plano Piloto, só Asa Sul e Asa Norte, divididas pelo Eixo Monumental.
- **Endereçamento e descritivo:**
  - o endereçamento vem do mapa (lotes e nomes das vias);
  - o descritivo sai no formato do original;
  - quando uma rua troca de circuito, o endereçamento de quem perdeu e de quem ganhou é refeito pelo mapa, e o descritivo acompanha. A referência é o texto gravado na base: a planilha do descritivo fica igual a ele, em texto, turno e frequência;
  - o endereçamento segue o **meio-fio** do circuito, não a rota (decisão de 15/12/2026): passar só a sarjeta muda o endereçamento dos dois circuitos. Conferir item a item: baias e avenida larga enganam o texto feito pela rota;
  - ponto de início ou fim que vai para outra via: o endereço do ponto acompanha;
  - erro de digitação do mapa vai para uma lista de grafia, aplicada ao ler os nomes (ex.: EXIO → EIXO, SOBRADINO → SOBRADINHO, CONJUTO → CONJUNTO). Assim as grafias diferentes da mesma rua se juntam;
  - o texto antigo que fica (onde o mapa não cobre a rota) é corrigido à mão: erro de digitação, ponto no lugar de vírgula ("BLOCOS D, E. F. G"), trecho repetido no fim e minúscula;
  - onde o mapa não tem lote nem nome de via (ex.: estacionamentos de prédios em fileira, chamados por bloco), o texto vem do que o usuário informa (fotos, placas, "estes são do circuito X"). A posição de cada bloco sai de um mapa aberto (nome do prédio) ou do cadastro de lotes, e cada bloco fica só no texto do circuito cujo polígono o cobre. O que o mapa da rota dá (vias com nome) entra junto;
  - o endereço do ponto de início e fim cita o lugar onde o ponto está. Quando o texto da área muda de lado ou de bloco, conferir também os pontos do circuito (ex.: o ponto em frente a um bloco do lado sul citava a via do lado norte);
  - o endereço do ponto tirado do lote pode vir com o nome cortado em 50 letras ("... SENHORA DE FAT*") e com espaços repetidos ("SCS   PJ 13"). O nome é completado pelo setor do lote, com a quadra e o conjunto do lote mais perto;
  - o mesmo número com e sem zero ("RUA 07" e "RUA 7") é um número só: fica o com zero. Trecho igual repetido fica, porque pode ser de setores diferentes;
  - a conferência avisa (`texto_endereco`) espaço repetido ou sobrando, crase no lugar do apóstrofo, nome cortado com * e o mesmo número com e sem zero, no endereçamento da área e no endereço do ponto.

## 10. O que a conferência do plugin faz com estas regras

`slu_validar_gdb(gdb, servico='P5', parametros={...})` acrescenta, como avisos (com os valores
do edital; sem `parametros`, os do padrão do método):

| Regra | Aviso |
|---|---|
| `teto_varredor` | circuito acima do teto por varredor (padrão 3,30 km) |
| `frequencia_metodo` | circuito com 4 ou 5 dias de seg a sáb (o método fecha só D1, A3, A2 e A1) |
| `fechamento_5x2` | avulsos acima do limite, A3/A2 com dias fora do padrão, A1 de sábado demais, efetivo insuficiente |
| `circuito_espalhado` | os critérios do item 4 |
| `ponto_borda` | ponto de início ou fim perto demais da borda do polígono (padrão 1 m) |
| `linha_metodo` | linha da rota entre o máximo do método (padrão 70 m) e os 200 m do órgão; o texto diz em quantas partes iguais dividir |
| `linha_dupla` | duas linhas do mesmo circuito lado a lado na mesma rua (item 5): deixar uma só, interligada |
| `parametros` | valor do edital que não vale (fica o padrão) ou valores que não combinam entre si |

Na conferência geral da varrição (com ou sem as regras do método) há mais dois erros que vieram deste plano:

| Regra | Erro |
|---|---|
| `linha_dentro_poligono` | rota fora do polígono do próprio circuito, com a tolerância da topologia (1 mm) |
| `sarjeta_dois_circuitos` | a mesma sarjeta em dois circuitos do mesmo turno (5 cm ou mais em comum) |

E estes avisos de polígono:

| Regra | Aviso |
|---|---|
| `buraco_outro_turno` | buraco de 0,5 m² ou mais no polígono de um turno, coberto só pelo polígono do outro turno |
| `furo_vazio` | lugar sem polígono do turno, cercado por um polígono só, pequeno (menos de 1 m²) ou estreito (menos de 20 cm de largura média). O texto diz se é sobra de acerto (menos de 1 mm) ou se pode ser ilha |
| `vao_entre_vizinhos` | o mesmo entre dois ou mais polígonos do turno, com 2 mm de largura ou mais; o texto diz o vizinho com mais divisa |
| `parte_solta_sem_rota` | parte do polígono pequena (menos de 50 m²), separada do resto e sem rota do circuito; o texto diz o vizinho do mesmo turno que fica com ela (com metade da borda ou mais) |
| `rua_cortada_no_no` | rua que segue reta por um nó de 2 ou 3 ruas e troca de circuito nele (item 4) |

E este aviso da quantificação:

| Regra | Aviso |
|---|---|
| `km_sarjeta_desenho` | a extensão da sarjeta no campo não bate com o desenho (mais de 1 m de diferença), como quando o meio-fio é passado à mão. O km e o km/mês acompanham o desenho |

E este aviso do texto (área e ponto):

| Regra | Aviso |
|---|---|
| `texto_endereco` | endereçamento da área ou endereço do ponto com espaço repetido ou sobrando, crase no lugar do apóstrofo, nome cortado com * ou o mesmo número com e sem zero ("RUA 07, 7") |

O relatório .xlsx da conferência ganha a aba "Fechamento 5x2", com a tabela "Parâmetros usados"
(valor e origem: edital ou padrão do método). O resultado traz também `varricao_5x2`:
- por turno: equipes de 6 dias, duplas de 5 dias, folguistas, duplas na 5x2 e na 6x1, média e grupos de folga;
- por RA;
- a média geral e o texto do tamanho médio;
- `parametros` (todos os valores usados) e `parametros_ajustados` (só os do edital).

Conferido no plano real do P5 (só leitura):
- o fechamento na 5x2 e na 6x1 dá os mesmos números dos scripts da Reformulação;
- o aviso de espalhado marca exatamente os mesmos circuitos do script original;
- o tamanho médio sai "5,78 km".

## 11. Áreas de atuação (modo KM_AREA)

Outro jeito de montar o plano (decisões de 17 a 21/12/2026): em vez de circuitos fixos, cada RA é dividida em
**áreas de atuação** (circuitos vizinhos juntos), e cada área recebe varredores pelo km de sarjeta dela.

- **Conta** (`varredores_justos()`, `repartir_varredores()`):
  - varredores de cada área = km de sarjeta por semana dentro do polígono da área ÷ (2,88 × 5);
  - o total da RA é a soma arredondada, ou o total que o usuário decidir;
  - o total é repartido pelos maiores restos;
  - toda área fica com pelo menos 1 varredor e nenhuma acima do teto (3,30): a que passa ganha 1, tirado da área que
    fica com menos carga sem passar do teto;
  - se o total não cabe no teto, a conta para e diz o mínimo: aí o usuário decide passar quadras ou mudar o total;
  - equipes 5x2 da área = Σ (parte do circuito na área × dias por semana) ÷ 5 (`equipes_5x2()`): por equipe, 0,83
    D1, 1,67 A3, 2,5 A2 ou 5 A1.
- **Divisa entre áreas:**
  - é o eixo da rua: as células de cada quadra saem do Voronoi do meio-fio a cada 2 m, e a borda fica no meio da rua;
  - a quadra vai inteira para a área que tem mais meio-fio nela; o km é contado pela sarjeta dentro do polígono;
  - sem vão entre áreas: vão que encosta numa área só entra nela; o que encosta em mais de uma é repartido pelo
    Voronoi das bordas a cada 2 m;
  - um polígono por região: pedaço cercado vai para o vizinho com mais divisa; tira com menos de 24 m de largura e
    caco com menos de 1.000 m² vão para o vizinho; pedaço solto que não encosta em ninguém fica;
  - desenho solto do usuário (um contorno à mão): o pedaço vai para o contorno que cobre 50% ou mais dele; se um 2º
    contorno cobre 20% ou mais, o pedaço é repartido por quadra.
- **Ajustar** (decisão de 21/12/2026):
  - área acima do teto passa ao vizinho a **menor** célula de quadra da divisa que já basta para caber no teto, com
    folga de 0,1 km por semana (`celula_que_basta()`); a divisa continua no eixo da rua;
  - se o vizinho passar do teto com isso, ele passa uma quadra adiante, em cadeia. Esse passo a mais tem de ser
    dito ao usuário, porque ele não pediu;
  - juntar duas áreas: a área inteira entra na outra, e o varredor dela deixa de existir.
- **Corte desenhado pelo usuário** (uma linha entre duas áreas; decisão de 21/12/2026):
  - a linha vira divisa no eixo da rua mais perto; cada quadra vai **inteira** para o lado da linha onde está a maior
    parte dela (`lado_da_quadra()`);
  - a ponta solta da linha é esticada até a divisa, até 60 m;
  - os pedaços entre a divisa antiga e a linha trocam de área;
  - conferência: pontos a 40 m de cada lado da linha, a cada 10 m (`pontos_do_corte()`), e pelo menos 95% deles na
    área daquele lado (`corte_confere()`).
- **Conferência** do modo KM_AREA:
  - cada área entre o mínimo para não passar do teto e a conta arredondada para cima (`faixa_de_varredores()`);
  - o total igual ao decidido (sem decisão, a conta arredondada);
  - nenhum vão entre áreas;
  - divisa perto do meio-fio (a menos de 1,5 m) em no máximo 2% dela.

## 12. Planejado gerado do meio-fio

Para refazer a rota (planejado), o polígono e os pontos só a partir da sarjeta (decisão de 16/12/2026;
`PLANEJADO_DO_MEIO_FIO`):

- **Rota no meio da rua:**
  - pontos a cada 1 m no meio-fio; Voronoi desses pontos;
  - fica a aresta entre lados opostos da rua, com 2 a 30 m de largura e a até 15 m do meio-fio;
  - sai o que fica dentro de quadra fechada ou de ilha;
  - cada aresta vai para os circuitos donos dos dois lados (rua com um meio-fio de cada circuito fica nos dois);
  - por circuito: simplificar 0,3 m, tirar pedaço solto com menos de 5 m e cortar em partes iguais de até 70 m.
- **Polígono** = buffer de 10 m da rota.
- **Pontos** (`inicio_fim_pelas_pontas()`): circuito mais comprido de norte a sul, início na ponta mais ao norte e fim
  na mais ao sul; senão, início a oeste e fim a leste.
- **Em aberto** com o usuário: a sobreposição entre polígonos (buffer puro ou cortado) e o endereçamento, que sai vazio.
