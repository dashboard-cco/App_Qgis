# QgisIA

Plugin QGIS com assistente de IA (Claude) para geoprocessamento.

A partir da v2.1.0, gera e confere os **Planos de Serviço do SLU-DF** no padrão do
Anexo G do Edital do Pregão Presencial nº 90005/2026 (pasta `Edital/`): File Geodatabase
(.gdb), tabelas (.xlsx), texto (.docx) e shapefile. Detalhes em
[src/qgis_ia/README.md](src/qgis_ia/README.md).

## Janela inicial: os arquivos do edital

O ícone **QGIS_IA** abre uma tela com **uma caixa só**: clique (ou arraste) para escolher o
edital e os anexos (PDF, DOCX ou TXT, vários de uma vez). O app lê os arquivos e mostra as
opções para decidir, **todas tiradas da leitura**:

1. **O que fazer** — os planos que o edital pede, por lote, com uma caixa para cada coisa:
   **Polígono**, **Linha**, **Pontos**, **Tabela** (.xlsx) e **Texto** (.docx). O "—" é o que o
   edital não pede.
2. **Tamanhos de sarjeta** (quando há varrição) — no edital do SLU-DF, as medidas da
   conferência; nos outros, a quantidade do edital, as sarjetas por via, os metros por
   varredor/dia, as equipes e os dias por semana, usados na divisão dos circuitos. Ao lado de
   cada valor aparece de onde ele veio; o que não foi achado fica em laranja.
3. **Quantidade de equipamentos e pessoal** — por serviço, lote e turno, com a página do
   edital. O que for diferente do edital fica em laranja, e há um botão para voltar.
4. **Dados para criar** — município, empresa, plano atual (opcional) e pasta de saída.

Num edital novo, o app **pergunta antes** de pedir a leitura ao Claude (5 a 20 min); depois a
leitura fica guardada. O edital do SLU-DF (Pregão 90005/2026) já tem a leitura pronta. As
escolhas ficam em `criar_todos.json`, só no que difere do edital; o perfil lido
(`contrato.json`) **nunca muda** com elas. Se a leitura falhar ou for cancelada, volta a
anterior. **Mais opções…** abre o *Criar Todos*, com as mesmas escolhas.

### Escala 5x2 em todos os editais

Todos os planos saem em **5x2** ([decisão de 29/12/2026](docs/decision-2026-12-29-escala-5x2.md)):
cada pessoa trabalha 5 dias e folga 2 por semana, 42 h por semana, **8h24 por dia**.

- O **serviço continua nos dias que o edital pede** (ex.: segunda a sábado). As quantidades de
  pessoal do edital são os postos de cada dia, e as folgas são cobertas por **folguistas: 1 para
  cada 5 postos**, por função e turno. A tela e o texto do plano mostram os folguistas e o total.
- **Horários:** mesmo início e mesmo intervalo do edital, com a jornada de 8h24
  (ex.: 06:00 às 14:20 vira 06:00 às 15:24). Quando o edital traz outra jornada ou escala, o app
  avisa para confirmar com o órgão.
- **Varrição de segunda a sexta (opção):** a caixa *Fazer a varrição de segunda a sexta*, na tela do
  edital, vale para a manual e a mecanizada (menos a de feiras). Todos folgam no sábado e no
  domingo, sem folguistas: 5 dias por semana, 22 por mês. D1 = segunda a sexta; A3 (seg/qua/sex) + A2
  (ter/qui) fecham a semana de uma equipe; A1 = um circuito por dia. Sem marcar, valem os dias do edital. Os
  circuitos de um plano já existente não mudam de dia.
- **Edital que não é claro** (dias da varrição, pessoal por dia ou total): o app avisa e escreve uma
  observação no texto do plano, dizendo como fez.
- Vale no dimensionamento dos circuitos, na adequação da frota, nos circuitos de contêineres, nos
  textos (também nos redigidos pelo Claude) e na conferência da varrição manual. As regras ficam
  em `escala.py`; o perfil lido do edital não muda.

**Criar Todos** (botão *Mais opções…*) serve para **qualquer licitação**, mesmo que só exista
o edital.

- **Perfil do contrato.** Tudo sai do perfil (`contrato.json`), que o Claude monta lendo o
  edital (botão *Ler o edital com o Claude*). Ele traz os serviços, lotes, camadas, frota,
  pessoal, turnos, município/UF e, para cada arquivo exigido, o **padrão do nome**
  (ex.: `{sigla}{lote}.gdb`), o formato, as **seções** do texto e **como fazer**. O edital do
  SLU-DF (Pregão 90005/2026) já tem perfil pronto, e para ele o app usa o gerador do Anexo G.
- **Planos que o contrato pede.** Em qualquer edital, os planos são **os documentos que o
  edital exige**: ex.: "Plano de Trabalho Operacional" dos itens 1.1 a 1.5, com as seções
  pedidas. Os arquivos do mesmo conjunto de serviços (texto, mapa, tabela) ficam juntos, um
  plano por lote. O **Claude redige cada seção** a partir das páginas do edital e dos anexos
  citadas no perfil, com a frota, o pessoal e os dados da empresa. O que só a empresa ou o
  órgão definem sai em vermelho como `[A DEFINIR: …]`. Quando o documento pede setorização ou
  rotas, o plano ganha um mapa `.gpkg` (setores, rotas e pontos, ou as camadas do edital)
  sobre as vias do OpenStreetMap, com **circuitos e ordem de passagem** (ver
  *Dimensionamento* abaixo). No SLU-DF continua um plano por serviço e lote (Anexo G).
  Cada um mostra de onde vem: plano atual da pasta (copiado; o original não muda), **vias do
  OpenStreetMap** quando não há plano (o limite do município vem do IBGE, e tudo fica em
  `Base/`), ou só documentos.
- **Problemas**, cada um com a solução sugerida. Lotes e planos podem ser marcados ou
  desmarcados, e a escolha fica guardada na pasta (`criar_todos.json`).
- **Etapas de *Criar*:**
  - adequação de **frota e jornada**, quando a pasta tem o histórico de operação
    (ex.: `TabelaPadrão.xlsx`);
  - **correção automática**: no SLU, preenche os campos calculáveis e divide as linhas acima
    de 130/200 m; em outro edital, cria as camadas e campos que faltam e põe os valores
    padrão;
  - **conferência** com as regras do edital;
  - tabela `.xlsx`;
  - texto `.docx` com as seções do edital.
- **Texto do plano.** A frota e o pessoal vêm do edital. Sem placa, os veículos são
  identificados por **código** (`CC01-D01` = serviço + lote, turno D/N e número). Empresa,
  contatos e procedimentos vêm da **`planilha_modelo_empresa.xlsx`** da pasta; se ela não
  existir, o app cria um modelo já preenchido com a frota e o pessoal do edital.
- **Resultado:** a planilha `Criar_Todos_<data>.xlsx`, com as abas Planos e Problemas.

### Dimensionamento, circuitos e ordem de passagem

Botão **📐 Dimensionamento** (abre sozinho antes do primeiro *Criar*): a análise de cada
serviço **antes** de criar, com os valores do edital (dá para mudar e *Recalcular*):

- **Coleta (domiciliar, seletiva):** veículos por turno, dias por semana, frequência
  (diária no centro, trissemanal nos demais… como diz o edital), jornada, tempo fora do
  circuito, velocidade, viagens por turno, carga por viagem e t/mês → **capacidade de um
  circuito** (km e t). Cada bairro (km de vias + população do IBGE) pede um nº de circuitos;
  bairros pequenos juntam com o vizinho de mesma frequência, os grandes são divididos (o
  circuito fica dentro dos bairros). A frota fecha a conta: cada veículo-turno faz 1 circuito
  diário, 2 trissemanais (`-SQS` seg/qua/sex e `-TQS` ter/qui/sáb, vizinhos), 3 bissemanais
  ou 6 semanais. Se a frota não der, o app avisa quanto passa da capacidade (ponto para o
  órgão).
- **Varrição manual, todas as vias asfaltadas (padrão desde 29/12/2026):** km total ÷ varredores,
  ajustando a **frequência** do centro para fora: 3x por semana, 2x, 1x, a cada 15 dias e 1x por
  mês nos lugares mais afastados; sem circuito diário. O piso vem do OpenStreetMap; terra,
  rodovia e via interna ficam fora, com aviso. A rua sem asfalto entra quando é urbana, tem casas e
  liga ruas varridas; o Censo 2022 aponta as que podem ser de terra (aba "Conferir piso" da
  planilha). Ver
  [docs/decision-2026-12-30-ruas-sem-asfalto-que-ligam.md](docs/decision-2026-12-30-ruas-sem-asfalto-que-ligam.md).
  Saem as avenidas que a mecanizada do lote já varre e os pedaços soltos com menos de 300 m; ver
  [docs/decision-2026-12-30-sem-mecanizada-nem-pedacos-soltos.md](docs/decision-2026-12-30-sem-mecanizada-nem-pedacos-soltos.md).
  O campo *equipes no centro* muda quantas equipes
  ficam com 3x e 2x. Edital em "km eixo" conta a rua uma vez; nos outros o km é de sarjeta (os
  dois lados). Ver
  [docs/decision-2026-12-29-varricao-por-distancia.md](docs/decision-2026-12-29-varricao-por-distancia.md).
- **Varrição manual com frequência fixa (opção na tela):** km/mês ÷ dias ÷ equipes = km por
  equipe/dia. Só entram ruas com casas (setor do IBGE com pelo menos 15
  domicílios por km de via): estradas e vias sem calçada ficam de fora. Bairros de varrição
  diária (centro) primeiro; nas outras equipes, as ruas de cada bairro são escolhidas
  **juntas** (começa na avenida mais movimentada e cresce rua vizinha por rua vizinha), para
  a equipe andar pouco entre uma rua e outra. O percurso a pé ignora a mão de direção,
  começa no próprio circuito e é repartido entre as **duplas**.
- **Varrição manual em 5x2 (regras da Reformulação do P5):** teto de 3,30 km de sarjeta por
  varredor, média geral perto da meta, equipes fechadas por RA e turno (D1, pares de A3,
  trios de A2, A1 em seis ou dupla de 5 dias), folguistas por grupo de RAs próximas,
  circuito compacto, barreiras, sarjeta que acompanha a rua, mapas A4 por circuito com os
  pontos de apoio. Tudo em [docs/regras-varricao-manual.md](docs/regras-varricao-manual.md);
  as contas em `src/qgis_ia/varricao_manual.py`. A conferência do plano de varrição manual
  (`slu_validar_gdb`) avisa o que foge dessas regras e traz o resumo do fechamento
  (`varricao_5x2`). Esses números são o padrão do método. **Cada edital pede valores
  diferentes**, então são ajustáveis: teto, média, varredores por equipe, escala, semanas por
  mês, tamanho médio do mapa e os limites do método. Os valores vêm do perfil do contrato
  (seção `parametros`, lida do edital) e do quadro "Valores do edital" nos detalhes do
  projeto. O que o edital não diz fica com o padrão.
- **Varrição mecanizada:** avenidas; km por varredeira/turno (também em sarjetas) →
  circuitos em rodízio.
- A varrição manual e a mecanizada saem **sempre em arquivos separados** (pasta, mapa,
  planilha e texto próprios), mesmo quando o edital pede um documento só.
- **Drenagem, capina…:** uma área por equipe.

**Divisas dos circuitos:** cada circuito é feito de **quadras inteiras** (polígonos fechados
pelas vias e pelo limite do município), então a divisa entre dois circuitos é sempre uma via
ou o limite do município, nunca o meio de uma quadra.

**Base** (em `App_Qgis/Base/`, baixada uma vez): limite (IBGE), vias (OpenStreetMap),
**setores censitários do Censo 2022 com população** (lidos direto do servidor do IBGE, só o
município) e **bairros**: os do IBGE quando a prefeitura informou; senão, cada setor
censitário vai para o ponto de bairro do OSM mais próximo. `bairros.gpkg` tem o campo
`frequencia` (diaria, trissemanal, bissemanal, semanal, quinzenal ou nao): mude no QGIS e
recalcule.

**Tratamento das vias do OSM** (logo depois de baixar, e uma vez nos arquivos baixados antes):
tira as linhas duplicadas (mesma geometria, em qualquer sentido, e trechos sobrepostos) e
quebra as linhas em todos os encontros, inclusive pontas que encostam no meio de outra via
("T"). Viadutos e túneis que só se cruzam, sem nó em comum, não são quebrados. O arquivo fica
com um trecho por linha (campo `trecho`).

**Ordem de passagem** (roteirização por arcos, "carteiro chinês"): o percurso passa por
todas as vias do circuito e volta ao início, repetindo o mínimo (deslocamento), preferindo a
mão de direção. No mapa: `setores` (circuito, veículo, turno, dias, frequência, bairros, km,
km de deslocamento, t por coleta, horas) e `rotas` (um trecho por linha, campo `ordem`,
`via`, `tipo` serviço/deslocamento e `dupla`). Planilha `<plano>_circuitos.xlsx`: abas
Dimensionamento, Circuitos e Itinerários (rua a rua).

**Textos (.docx)** no padrão visual da Valor Ambiental / CCIO (o mesmo do DocumentoPadrãoCCIO):
faixa verde, logo e cabeçalho em três linhas, rodapé com a página, títulos verdes em Arial,
tabelas com cabeçalho verde e linhas zebradas, `[A DEFINIR]` em vermelho. O logo é lido de
`~/.app_qgis/logo_empresa.png` (fora do Git). Quando o plano tem circuitos, o texto ganha o
**Anexo A — Dimensionamento e circuitos** (a conta e a tabela dos circuitos). Os planos do
padrão SLU (Anexo G) continuam no formato que o edital do SLU exige.

O assistente por mensagens (chat) e os Planos do Contrato continuam no menu *QGIS_IA*.

## Planos do Contrato (em desenvolvimento)

Janela própria no QGIS (menu *QGIS_IA → Planos do Contrato*) para criar o plano que o
contrato pede, a partir do edital e das especificações técnicas:

1. **Documentos** — coloque o edital, os anexos e as especificações (PDF, DOCX ou TXT).
2. **Requisitos** — a IA lê tudo e monta o perfil do contrato (`contrato.json`): serviços,
   lotes, camadas e campos exigidos, entregáveis, insumos, regras, valores que o edital pede
   para o método (`parametros`: teto e média de km por varredor, escala…) e pendências, cada
   item com documento e página. Também há perfis prontos (SLU-DF 90005/2026).
3. **O que falta** — checklist que compara o perfil com o projeto aberto: 🟢 tem,
   🟡 incompleto, 🔴 falta, ⚪ confirmar.
4. **Plano** — *Completar perfil com modelo*: lê os .gdb/.gpkg modelo do contratante (ou um
   plano já aceito) e põe no perfil os nomes técnicos de camadas e campos, tamanhos e domínios.
   *Plano existente*: mostra o que falta no seu plano e **cria só o que falta** (camadas e
   campos com domínio), sem apagar nada e com cópia de segurança. Campos com **valor padrão**
   no perfil recebem esse valor nos registros vazios (ex.: `ciclo` e `flag_semana` = 0, pois só
   valem para coleta quinzenal/mensal e os circuitos semanais ficam zerados).
5. **Trazer dados** — copia uma camada sua (shapefile, GeoPackage, .gdb, GeoJSON, KML, CSV…)
   para uma camada do plano, ou para um **plano novo** vazio (.gdb/.gpkg) criado do perfil. A
   camada de destino é escolhida pela geometria e pelos campos; os campos são ligados pelo nome
   e o **Claude sugere o resto** (nomes abreviados, valores por extenso). Nos campos com domínio,
   cada valor da origem é ligado a um código do contrato ("SOBRADINHO" → 5). Na cópia, os tipos
   são convertidos (Sim/Não → 1/0, hora em texto, decimal com vírgula), entram o valor fixo e o
   valor padrão do perfil, e a geometria é reprojetada e ajustada (polígono → multipolígono).
   *Prévia* mostra o que vai acontecer sem gravar; *Importar* acrescenta ou substitui, com
   cópia de segurança. A ligação fica salva para a próxima vez.
6. **Frota e equipe** — adequa o plano já feito ao edital novo (seções *recursos*, *equipes*
   e *turnos* do perfil). Compara veículos (pico por dia e turno) e pessoal (veículos ×
   equipe padrão) com o edital e propõe como ficar como o edital pede:
   - **horários** de cada circuito = turno do edital (SLU P1: 06h00-14h20, munk/papa-lixo
     08h00-16h20, noturno 16h00-00h20);
   - equipamento que o edital não tem no turno **muda de turno** se o outro turno tem sobra
     (ex.: munk noturno → diurno); senão, troca pelo mais parecido com sobra;
   - veículos a mais → tira circuitos, **juntando** a um vizinho ou **dividindo** entre 2-4
     vizinhos (mesmo equipamento, turno e dias);
   - com o **histórico de operação** (planilha de RDs, ex.: `TabelaPadrão.xlsx`: tempo total,
     refeição, produtivo/improdutivo e peso/setor por viagem), cada circuito tem o seu tempo
     real (mediana) e a **jornada da escala 5x2 (8h24)** vira limite: quem recebe linhas tem de
     caber nela (tempo de coleta da parte recebida + viagens a mais ao destino) e circuitos
     acima dela passam linhas a vizinhos com folga. Mostra as **horas por dia** que o plano
     precisa × veículos do edital × 8h24, e o que ainda falta;
   - **passar para outro equipamento** os circuitos que você escolher (ex.: o munk da DL Sul
     faz o Noroeste, circuito misto);
   - **desdobrar**: a sobra de munk do edital vira **circuitos novos mistos** (semienterrado +
     porta a porta) que saem da base escolhida (ex.: DL Sobradinho). Eles recebem circuitos
     inteiros do turno que falta (noturno → dia) e a parte acima da jornada dos circuitos da
     base, até 8h24 e só nos dias em que o munk sobra. O código novo segue o padrão do plano
     (ex.: 18 + região + nº);
   - **redimensionar ao máximo** (padrão): o que ainda passa do edital tira circuitos inteiros
     repartindo as linhas entre até 8 vizinhos a até 5 km, enchendo cada um até 8h24 —
     primeiro no mesmo turno, depois no outro turno —, e os circuitos acima da jornada
     passam linhas do mesmo jeito;
   - **fechar a frota com horas a mais** (opcional, ex.: até 8h50): o turno que ainda passa
     dos veículos do edital fecha no número do edital — os circuitos tirados são repartidos
     entre os vizinhos (já com a 2ª viagem ao destino) e um equilíbrio passa linhas do mais
     carregado ao vizinho até baixar o maior tempo. As horas acima de 8h24 ficam
     **especificadas por circuito** (aba *Horas a mais*: início, término real, horas a mais,
     viagens — "falta de caminhões") e o término real é gravado na cópia;
   - **pontos para levar ao órgão**: o que não coube (horas que faltam por dia, veículos e
     pessoal a mais, circuitos acima da jornada) e o que a proposta mudou e precisa de aceite
     (áreas que mudam de turno ou de frequência, circuitos mistos novos, ordem de passagem),
     cada um com situação e proposta. O plano da licitação sai conforme o edital; esses pontos
     são negociados com o órgão depois de ganhar.

   Grava numa cópia (`<plano>_adequado.gdb`); relatório em .xlsx. Sem roteirização: a ordem
   de passagem dos circuitos que receberam linhas deve ser revista.
7. **Validar** — confere o plano contra o perfil: camadas, geometria, sistema, campos, tipos,
   tamanhos, obrigatórios vazios, valores fora do domínio e geometrias inválidas. Clique duplo
   seleciona as feições no mapa; relatório em .xlsx.

A leitura usa a **conta Claude da máquina** (Claude Code logado em claude.ai), ligada ao QGIS
por MCP (ferramentas `planos_*`); a chave de API é só alternativa.

Na primeira vez que o QGIS abre numa máquina nova, o app verifica a conta Claude (Claude Code
instalado e logado) e ajuda no login; sem ela, aceita uma chave de API (testa chave, modelo e
crédito). Código em [src/qgis_ia/planos/](src/qgis_ia/planos/).

## Versões

| Versão | Arquivo |
|--------|---------|
| v1.0.0 | `qgis-claude-ai-v1.0.0.zip` |
| v1.1.0 | `qgis-claude-ai-v1.1.0.zip` (código-fonte em `v1.1.0/`) |
| v2.0.0 | `qgis_ia-v2.0.0.zip` |
| v2.1.0 | `qgis_ia-v2.1.0.zip` — Planos de Serviço SLU-DF |
| v2.2.0 | `qgis_ia-v2.2.0.zip` — `duplicar_camada_com_ra` |
| v2.3.0 | `qgis_ia-v2.3.0.zip` — redesenho do plano de coleta (`slu_redesenhar_coleta`) |
| v2.4.0 | `qgis_ia-v2.4.0.zip` (código-fonte em `src/qgis_ia/`) — planilha de soltura (`slu_planilha_soltura`) |

Os zips também estão publicados na aba **Releases** do repositório.

## Instalação

No QGIS: *Complementos → Gerenciar e instalar complementos → Instalar a partir de ZIP* e selecione o zip da versão desejada.

## Testes

```
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_slu.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_registro.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_duplicar_ra.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_redesenho.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_soltura.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_planos.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_planos_fase2.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_planos_frota.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_planos_importacao.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_projetos.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_varricao_manual.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_parametros_varricao.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_decisoes.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_escala.py
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" tests\test_varricao_distancia.py
```
