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
- testes: `tests/test_varricao_manual.py`.

Os números de efetivo do contrato não ficam no repositório. Use `efetivo={'Diurno': n, 'Noturno': m}` em `fechar()`.

---

## 1. Escala e contas

- A equipe é uma **dupla**.
- Na 5x2 cada dupla trabalha 5 dias, com a folga intercalada de segunda a sábado.
- **km por mês** = km de sarjeta × dias por semana × **4,33**.
- O km de varrição é medido na sarjeta (meio-fio).
  - No plano do edital, `extensao_sarjeta` é gravada em metros; no plano atual, em km.
  - O plugin descobre a unidade pela mediana (acima de 50 = metros).
- A caminhada entre pedaços do mesmo circuito não entra no km de sarjeta.

## 2. Teto e média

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
  - a linha de eixo fica dentro do próprio polígono.
- **Cruzamento entre circuitos diferentes:**
  - o polígono é quebrado no meio-fio;
  - quem fica com o cruzamento:
    - se só um dos circuitos **segue** pelo cruzamento, fica ele;
    - se os dois seguem, ou os dois terminam, fica a via mais longa;
  - o eixo de quem perde recua 0,5 m para dentro do próprio polígono;
  - a largura da rua é medida pela sarjeta, entre 6 e 25 m do nó;
  - se der menos de 60% da largura típica da área, usa a típica.
- **Pontas que não encostam** (consertar antes de dividir):
  - no T, a ponta solta é prolongada até a outra linha, se ela estiver a até 3,5 m;
  - na esquina (L), as duas pontas vão até o canto, se ele estiver a até 3,5 m;
  - ponta solta a até 8 m do eixo de outro circuito, apontando para ele, conta como T.
- **Pista dupla:** o trecho curto (até 20 m) de travessa preso entre dois cortes da mesma via principal (o canteiro) é apagado, e o polígono dele vai para a via principal.
- **Limpeza:**
  - fiapos e espinhos com menos de 0,6 m de largura vão para o vizinho com maior divisa;
  - nunca vai para o vizinho o pedaço onde passa a própria linha de eixo.
- **O meio-fio acompanha a rua:**
  - a sarjeta fica no circuito da rua que ela acompanha;
  - quando uma rua muda de circuito, todo o meio-fio dela vai junto;
  - nenhuma sarjeta pode ficar a mais de 30 m das ruas do próprio circuito e 10 m mais perto da rua de outro circuito do mesmo turno.
- **Sarjeta dividida:**
  - a troca de circuito na sarjeta só é certa **na esquina**;
  - meio da rua, fim de rua e ponta de ilha são erro;
  - o balão de retorno fica num circuito só;
  - sarjeta repetida só se for no mesmo circuito.
- **Rua com circuito de dia e de noite:** o polígono fica com um só, e o eixo do outro passa por dentro dele (aceito).
- **Passarelas e tesourinhas:** nos cruzamentos com elas, os polígonos podem ficar um sobre o outro. A conferência conta essas sobreposições à parte.
- **Pontos de início e fim:**
  - ficam na ponta de uma linha do próprio circuito, dentro do polígono e a pelo menos **1 m** da borda;
  - padrão: início na ponta de via mais ao norte e fim na mais ao sul.
- **Edição à mão da sarjeta** (ArcMap ou QGIS): depois dela, recalcular `extensao_sarjeta`. A rota, a área e os pontos acompanham a sarjeta editada.

## 6. Domingo

- **Folguistas do domingo** = pessoas que varrem no domingo ÷ 5. Na 6x1 era ÷ 6.
  - Eles cobrem na semana a folga de quem varreu no domingo.
- **Faixas varridas em domingos alternados** (ex.: Faixas do Eixão, Norte num domingo e Sul no outro):
  - é uma dupla que se alterna;
  - o km do mês conta metade (`km_mes_domingo(alterna=True)`).
- **Rodízio:**
  - cada circuito de domingo tem 1 equipe por turma (3 turmas), escolhida entre as equipes de 6 dias do diurno mais perto;
  - cada equipe varre 1 domingo a cada 3;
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
- **Quadro para leigos:**
  - nunca mostrar dupla quebrada (por exemplo, 211,6);
  - explicar equipe por equipe, com os circuitos, até fechar o total de pessoas.
- Nomes e matrículas são dados pessoais: **nunca** entram no repositório.

## 8. Mapas A4 por circuito e pontos de apoio

- **Mapa A4:**
  - uma página por circuito: Data Driven Pages no ArcMap ou Atlas no QGIS;
  - nome da página = código do circuito;
  - PDFs em `Mapas_A4/PDF/<RA>/<código>.pdf`.
- **Pontos de apoio** (NR-38):
  - cada página mostra só os pontos cujo campo `CIRCUITO` é o código da página: consulta por página no ArcMap, filtro por `@atlas_pagename` no QGIS;
  - quando os circuitos mudam, os pontos têm de ser ligados de novo aos circuitos novos (`pontos_apoio_por_circuito()`):
    - cada lugar (mesma posição e mesmo nome) vira um registro para **cada** circuito cuja área fica a até **30 m**;
    - se nenhuma fica, vai para o circuito mais perto;
    - campos novos: `CIRC_ANT` (circuito antigo) e `DIST_M` (distância até a área);
    - a saída é um shapefile em UTF-8;
    - o arquivo original não é alterado.
- **Texto do tamanho médio:**
  - "TAMANHO MÉDIO GERAL: x,xx km" = média por varredor, arredondada **uma vez** em 2 casas, × 2;
  - exemplo: 2,89 × 2 = 5,78 (`tamanho_medio_texto()`).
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
- **Edição ao mesmo tempo com o usuário** (ArcMap):
  - avisar antes de gravar;
  - só gravar sem `*.ed.lock`;
  - depois, fazer rota, área e pontos acompanharem o que ele editou.
- **Prints do usuário:**
  - cor = frequência;
  - tracejado = noturno;
  - a coordenada da barra é o canto de cima à esquerda;
  - dois círculos com "muda esses dois" = os dois grupos trocam de dia entre si;
  - seta que leva vias para circuito de outra frequência: perguntar antes de gravar.
- **Renumeração:**
  - o código segue a faixa da RA;
  - em sequência: área, diurno/noturno, D1/A3/A2/A1;
  - no Plano Piloto, só Asa Sul e Asa Norte, divididas pelo Eixo Monumental.
- **Endereçamento e descritivo:**
  - o endereçamento vem do mapa (lotes e nomes das vias);
  - o descritivo sai no formato do original.

## 10. O que a conferência do plugin faz com estas regras

`slu_validar_gdb(gdb, servico='P5')` acrescenta, como avisos:

| Regra | Aviso |
|---|---|
| `teto_varredor` | circuito acima de 3,30 km por varredor |
| `frequencia_metodo` | circuito com 4 ou 5 dias de seg a sáb (o método fecha só D1, A3, A2 e A1) |
| `fechamento_5x2` | avulsos acima do limite, A3/A2 com dias fora do padrão, A1 de sábado demais, efetivo insuficiente |
| `circuito_espalhado` | os critérios do item 4 |
| `ponto_borda` | ponto de início ou fim a menos de 1 m da borda do polígono |

O relatório .xlsx da conferência ganha a aba "Fechamento 5x2". O resultado traz também `varricao_5x2`:
- por turno: equipes de 6 dias, duplas de 5 dias, folguistas, duplas na 5x2 e na 6x1, média e grupos de folga;
- por RA;
- a média geral e o texto do tamanho médio.

Conferido no plano real do P5 (só leitura):
- o fechamento na 5x2 e na 6x1 dá os mesmos números dos scripts da Reformulação;
- o aviso de espalhado marca exatamente os mesmos circuitos do script original;
- o tamanho médio sai "5,78 km".
