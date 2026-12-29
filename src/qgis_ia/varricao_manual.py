# -*- coding: utf-8 -*-
"""Regras da Varrição Manual (P5) em escala 5x2: o método da Reformulação do P5 (dez/2026).

O texto completo, com o porquê de cada regra, está em docs/regras-varricao-manual.md.
Aqui ficam:
  - os parâmetros (teto, média, distâncias da divisão em circuitos, pontos de apoio). Cada
    edital pede valores diferentes: PARAMETROS traz o padrão do método e parametros() junta os
    valores do edital (perfil do contrato, detalhes do projeto ou quem chama a conferência);
  - regras(par) / REGRAS: as regras no formato do perfil (planos/perfil.py), com os valores,
    para a redação e a conferência;
  - as contas que dá para conferir num plano pronto (actions/slu.py → slu_validar_gdb):
      teto de km por varredor e média geral;
      fechamento das equipes por RA e turno (D1, pares de A3, trios de A2, A1 em seis ou
      dupla de 5 dias), folguistas por grupo de RAs próximas e circuitos avulsos;
      duplas na 5x2 e na 6x1 com os mesmos dias; km por mês;
      circuito espalhado (pedaços longe do corpo);
  - pontos de apoio ligados aos circuitos novos (para os mapas A4 por circuito);
  - versões das listas de duplas (nomes), o turno da lista contra a planilha de distribuição e
    o tamanho médio do mapa;
  - a matrícula da escala nominal (número, repetidas) e a conferência da lista de funcionários
    com a lista oficial de equipes (comparar nomes; a mesma pessoa com outro número);
  - a lista de funcionários editada pelo usuário: a escala acompanha o número trocado ou apagado
    e, ao refazer a lista, as listas antigas não trazem o número velho de volta;
  - o VM da equipe na escala nominal segue a dupla, os VMs novos vão para as equipes sem VM e a
    nota à mão na Observação fica quando a escala é refeita;
  - regras de 14 a 21/12/2026: km do domingo × 4,42; linhas da rota de no máximo 70 m, linhas
    curtas e linha dupla; ponto de início/fim a 1 m da borda; sobreposição do mesmo turno; um
    ponto de apoio por mapa; modo por área de atuação (KM_AREA); planilha de duplas por dia.
Só a biblioteca padrão; as funções de geometria aceitam geometrias OGR ou shapely, e a de
arquivos usa osgeo.ogr (importado só nela)."""
import difflib
import math
import os
import re
import unicodedata
from collections import Counter, defaultdict, deque

# ------------------------------------------------------------------ parâmetros
VARREDORES_POR_EQUIPE = 2         # a equipe é uma dupla
DIAS_POR_DUPLA = 5                # escala 5x2, com a folga intercalada de segunda a sábado
SEMANAS_MES = 4.33                # km por mês = km × dias por semana × 4,33
TETO_KM_VARREDOR = 3.30           # teto liberado (era 3,02; depois 3,15)
TETO_PREFERIDO_KM_VARREDOR = 3.15
MEDIA_ALVO_KM_VARREDOR = 2.88     # média GERAL (não por RA): sarjeta da semana ÷ varredores-dia
ENCOSTA_M = 30.0                  # ruas a até 30 m formam o mesmo bloco
VIZINHA_M = 120.0                 # rua vizinha: até 120 m, sem outra rua do grupo no meio
SALTO_BLOCO_M = 250.0             # pedaço separado do corpo do circuito: só até 250 m
ISOLADO_MAX_M = 700.0             # bloco isolado inteiro: liga ao circuito mais perto, até 700 m
TRAVESSIA_M = 200.0               # divisa de uma travessia: só por ruas de frente a até 200 m
PONTO_BORDA_M = 1.0               # início e fim dentro do polígono, a pelo menos 1 m da borda
SARJETA_LONGE_M = 30.0            # meio-fio a mais de 30 m das ruas do próprio circuito…
SARJETA_MARGEM_M = 10.0           # …e 10 m mais perto da rua de outro circuito do mesmo turno
APOIO_RAIO_M = 30.0               # ponto de apoio: todo circuito cuja área fica a até 30 m
FIAPO_M = 0.6                     # fiapos e espinhos de polígono com menos de 0,6 m
PONTA_M = 3.5                     # pontas que não encostam: prolonga até 3,5 m
PONTA_EIXO_M = 8.0                # ponta solta a até 8 m do eixo de outro circuito = T
RECUO_M = 0.5                     # recuo do eixo para dentro do próprio polígono
CANTEIRO_M = 20.0                 # pista dupla: travessa de até 20 m entre dois cortes
FURO_AREA_M2 = 1.0                # lugar sem polígono do turno (furo ou vão): pequeno = menos de 1 m²…
FURO_LARGURA_M = 0.20             # …ou estreito = largura média (2 × área ÷ perímetro) abaixo de 20 cm
FURO_FIO_M = 0.001                # furo com menos de 1 mm de largura nunca é ilha: sempre fecha
VAO_MIN_M = 0.002                 # vão entre vizinhos com menos de 2 mm: não se vê (tolerância do ArcGIS), fica
FURO_COBRE_ANTES = 0.90           # o resto só fecha se o plano de antes tinha polígono em 90% dele
ESQUINA_GRAUS = (40.0, 150.0)     # meio-fio: esquina = ângulo de 40 a 150 graus entre os dois lados…
RETA_GRAUS = 160.0                # …e linha reta = 160 graus ou mais…
MEDIR_ANGULO_M = 10.0             # …medidos com 10 m de cada lado do encontro
MESMA_RUA_M = 1.0                 # braços da rota que saem do nó com o ponto a 10 m a menos de 1 m: a mesma rua
PEDACINHO_M = 6.0                 # pedacinho de meio-fio no meio do meio-fio de outros: menos de 6 m
KM_DESENHO_TOL_M = 1.0            # km da sarjeta no campo x comprimento desenhado: diferença acima de 1 m = aviso
PARTE_SOLTA_M2 = 50.0             # parte nova do polígono, sem rota, menor que 50 m²: sobra que vai para o vizinho
PARTE_SOLTA_DIVISA = 0.5          # …o vizinho com mais divisa, se ele tem metade da borda dela ou mais
SOBREPOSICAO_TOL_M2 = 0.01        # sobreposição entre turnos, antes x depois: subir até 0,01 m² na soma é arredondamento
TURMAS_DOMINGO = 2                # domingo em rodízio em 2 ciclos (1ª e 2ª semana): 1 domingo a cada 2
#                                   (decisão de 11/12/2026; antes eram 3 turmas)
DOMINGOS_MES = 4.42               # km por mês do domingo = km de cada domingo × 4,42 (decisão de 16/12/2026; era × 4,33)
LINHA_MAX_M = 70.0                # linha da rota (planejado) com no máximo 70 m, em partes iguais (16/12/2026)
LINHA_CURTA_M = 5.0               # linha da rota com menos de 5 m: apagar, juntar, ajustar o nó ou deixar
AJUSTE_NO_M = 1.0                 # linha curta entre duas junções a menos de 1 m: ajusta o nó; a metros, fica
RECUO_PONTO_MAX_M = 2.0           # ponto perto da borda: a ponta da linha recua com ele até 2 m…
DISCO_PONTO_M = 1.05              # …mais que isso, a divisa acompanha o ponto (disco de 1,05 m tirado do vizinho)
APOIO_MAX_M = 300.0               # ponto de apoio: um por circuito, o lugar mais perto da área, a até 300 m
PONTA_ESQUINA_M = 0.25            # ponta de esquina do meio-fio até 25 cm não conta (sobreposição, devolução de divisa)
ZONA_DEVOLUCAO_M = 3.0            # divisa devolvida só em volta (3 m) da rota ou do meio-fio do lado errado
ZONA_PONTA_M = 0.6                # divisa que acompanha a ponta da linha: só 0,6 m em volta do pedaço que está fora
PARTE_SEM_ROTA_TROCA_M2 = 150.0   # troca de ruas: parte sem rota do próprio circuito (até 150 m²) vai para o mexido vizinho
PARTE_SARJETA_M = 1.0             # parte solta do polígono: meio-fio do circuito a até 1 m conta como dela
# duas linhas da rota do mesmo circuito lado a lado na mesma rua (linha dupla, 14/12/2026)
LINHA_DUPLA = {"distancia_m": 3.5, "graus": 10.0, "lado_a_lado_m": 8.0, "fracao": 0.8,
               "variacao_m": 1.0, "passo_m": 1.0}
# planejado gerado do meio-fio (linha do meio da rua, 16/12/2026)
PLANEJADO_DO_MEIO_FIO = {"passo_m": 1.0, "largura_m": (2.0, 30.0), "meio_fio_max_m": 15.0,
                         "simplifica_m": 0.3, "buffer_m": 10.0}
# modo KM_AREA (áreas de atuação; 17 a 21/12/2026)
AREA_CELULA_M = 2.0               # célula de cada quadra: Voronoi do meio-fio a cada 2 m (a borda é o eixo da rua)
AREA_TIRA_M = 24.0                # tira mais fina que 24 m encostada em outra área passa para ela…
AREA_CACO_M2 = 1000.0             # …e caco menor que 1.000 m² também
AREA_AJUSTE_FOLGA_KM = 0.1        # ao passar quadra para caber no teto, folga de 0,1 km por semana
AREA_CONTORNO = (0.5, 0.2)        # desenho solto: o contorno leva o pedaço que cobre em 50%; o 2º com 20% reparte
# corte desenhado pelo usuário entre duas áreas (21/12/2026): a ponta solta da linha é esticada
# até a divisa (até 60 m); a conferência põe pontos a 40 m de cada lado da linha, a cada 10 m,
# e pelo menos 95% deles têm de cair na área daquele lado
AREA_CORTE = {"estica_m": 60.0, "lado_m": 40.0, "passo_m": 10.0, "minimo": 0.95}
COR_RESERVA_FAZ = "0000FF"        # escala: dia em que o folguista faz um circuito sem par (azul)
COR_RESERVA = "808080"            # escala: dia livre do folguista, "reserva" (cinza)
PAPEL_A4 = 9                      # tamanho do papel A4 (xlPaperA4 no Excel; paperSize no openpyxl)
# aviso de circuito espalhado (medido nas linhas da rota; scripts circuitos_espalhados.py)
ESPALHADO = {"pedaco_m": 250.0, "andado_m": 400.0, "afastado_m": 60.0, "afastados": 3,
             "espalhados": 3, "espalhados_m": 800.0, "ruim_m": 150.0}

DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb")
CLASSES = {6: "D1", 3: "A3", 2: "A2", 1: "A1"}
PADROES_A3 = ((1, 0, 1, 0, 1, 0), (0, 1, 0, 1, 0, 1))                       # SQS, TQS
PADROES_A2 = ((1, 0, 0, 1, 0, 0), (0, 1, 0, 0, 1, 0), (0, 0, 1, 0, 0, 1))   # SQ, TS, QS
# plano só de segunda a sexta (decisão de 29/12/2026): D1 = seg a sex; a A2 (ter-qui) faz par com
# a A3 (seg-qua-sex) e fecha a semana; A1 = um circuito por dia
A3_SEG_SEX, A2_SEG_SEX = PADROES_A3[0], (0, 1, 0, 1, 0, 0)
NOMES_PADRAO = {A2_SEG_SEX: "ter-qui", PADROES_A3[0]: "seg-qua-sex", PADROES_A3[1]: "ter-qui-sáb",
                PADROES_A2[0]: "seg-qui", PADROES_A2[1]: "ter-sex", PADROES_A2[2]: "qua-sáb"}
# limites do plano que fecha nas 3 formas (hoje 6x1, nova 5x2 e nova 6x1)
MAX_AVULSOS = {"A3": 1, "A2": 2, "A1": 4}

# Grupos de RAs próximas que dividem folguista no DF (decisão de 04/12/2026, pela distância
# entre as áreas varridas). RA fora de qualquer grupo fica sozinha.
GRUPOS_FOLGA_DF = {
    "Plano Piloto + Sudoeste + Cruzeiro + Varjão": [1, 22, 11, 23],
    "Lago Norte": [18],
    "Paranoá + Itapoã": [7, 28],
    "Sobradinho I + II + Fercal": [5, 26, 31],
    "Planaltina": [6],
    "São Sebastião": [14],
}

_DOC = "docs/regras-varricao-manual.md (App_Qgis)"


# ------------------------------------------------------------------ parâmetros por edital
# Cada edital pede valores diferentes. Os padrões são os do método da Reformulação (lote de
# referência) e valem quando o edital não diz outro.
#   grupo "edital": aparecem nos detalhes do projeto (janela inicial) para o usuário ajustar;
#   grupo "metodo": limites e distâncias do método; dá para ajustar pelo perfil do contrato
#                   (seção "parametros") ou pelo qgis_ia_projeto.json.
def _p(nome, rotulo, valor, tipo, grupo, unidade="", ajuda="", opcoes=None, minimo=None,
       casas=2, maximo=None):
    return {"nome": nome, "rotulo": rotulo, "valor": valor, "tipo": tipo, "grupo": grupo,
            "unidade": unidade, "ajuda": ajuda, "opcoes": opcoes, "minimo": minimo,
            "maximo": maximo, "casas": casas}


PARAMETROS = [
    _p("varredores_por_equipe", "Varredores por equipe", VARREDORES_POR_EQUIPE, "inteiro",
       "edital", "pessoas", "Quantas pessoas varrem juntas um circuito (2 = dupla).", minimo=1),
    _p("dias_trabalho_semana", "Dias de trabalho por semana", DIAS_POR_DUPLA, "inteiro",
       "edital", "dias", "Escala de cada pessoa: 5 = 5x2 (folga no domingo e em mais um dia, "
       "coberta por folguista); 6 = 6x1 (folga só no domingo).", minimo=4, maximo=6),
    _p("dias_varricao_semana", "Dias de varrição por semana", 6, "inteiro", "metodo", "dias",
       "6 = segunda a sábado; 5 = segunda a sexta (opção da tela do edital): D1 de segunda a "
       "sexta, A3 com A2 fechando a semana e ninguém para cobrir folga.", minimo=5, maximo=6),
    _p("semanas_mes", "Semanas por mês", SEMANAS_MES, "decimal", "edital", "semanas",
       "km por mês = km de sarjeta × dias por semana × semanas por mês."),
    _p("teto_km_varredor", "Teto de sarjeta por varredor", TETO_KM_VARREDOR, "decimal",
       "edital", "km por dia", "Nenhum circuito passa deste km de sarjeta por varredor por dia."),
    _p("teto_preferido_km_varredor", "Teto preferível por varredor", TETO_PREFERIDO_KM_VARREDOR,
       "decimal", "edital", "km por dia",
       "Até onde é preferível ficar; acima dele, só quando não houver outro jeito."),
    _p("media_alvo_km_varredor", "Média-alvo por varredor", MEDIA_ALVO_KM_VARREDOR, "decimal",
       "edital", "km por dia", "Meta da média GERAL do plano (sarjeta da semana ÷ "
       "varredores-dia). Não é cobrada por RA."),
    _p("tamanho_medio", "Tamanho médio do mapa", "por_dia", "opcao", "edital", "",
       "Como calcular o 'TAMANHO MÉDIO GERAL' do mapa: por_dia = média dos circuitos pesada "
       "pelos dias de varrição (Σ km × dias ÷ Σ dias); simples = média dos circuitos.",
       opcoes=("por_dia", "simples")),
    _p("turmas_domingo", "Ciclos do domingo", TURMAS_DOMINGO, "inteiro", "edital", "ciclos",
       "Domingo em rodízio em N ciclos: o Ciclo 1 varre o domingo da 1ª semana, o Ciclo 2 o da "
       "2ª, e assim por diante; cada equipe varre 1 domingo a cada N semanas.", minimo=1),
    _p("max_avulsos_a3", "A3 avulsos por RA e turno (máximo)", MAX_AVULSOS["A3"], "inteiro",
       "metodo", "circuitos", "Para o plano fechar também em 6x1 com os mesmos dias.", minimo=0),
    _p("max_avulsos_a2", "A2 avulsos por RA e turno (máximo)", MAX_AVULSOS["A2"], "inteiro",
       "metodo", "circuitos", "Para o plano fechar também em 6x1 com os mesmos dias.", minimo=0),
    _p("max_avulsos_a1", "A1 avulsos por RA e turno (máximo)", MAX_AVULSOS["A1"], "inteiro",
       "metodo", "circuitos", "Para o plano fechar também em 6x1 com os mesmos dias.", minimo=0),
    _p("encosta_m", "Ruas que se encostam (mesmo bloco)", ENCOSTA_M, "decimal", "metodo", "m",
       "Ruas a até esta distância formam o mesmo bloco (e o mesmo pedaço da rota).", casas=0),
    _p("vizinha_m", "Rua vizinha", VIZINHA_M, "decimal", "metodo", "m",
       "Rua vizinha: até esta distância, sem outra rua do grupo no meio.", casas=0),
    _p("salto_bloco_m", "Pedaço separado do corpo (máximo)", SALTO_BLOCO_M, "decimal", "metodo",
       "m", "Pedaço do circuito separado do corpo só até esta distância.", casas=0),
    _p("isolado_max_m", "Bloco isolado ligado ao mais perto (máximo)", ISOLADO_MAX_M, "decimal",
       "metodo", "m", "Só para ligar um bloco que já é isolado ao circuito mais perto.", casas=0),
    _p("travessia_m", "Ruas de frente na divisa de uma travessia", TRAVESSIA_M, "decimal",
       "metodo", "m", "Na divisa de uma travessia, só passa por ruas de frente a até esta "
       "distância.", casas=0),
    _p("ponto_borda_m", "Ponto de início e fim: distância da borda", PONTO_BORDA_M, "decimal",
       "metodo", "m", "Início e fim dentro do polígono, a pelo menos esta distância da borda.",
       casas=0),
    _p("apoio_raio_m", "Raio do ponto de apoio", APOIO_RAIO_M, "decimal", "metodo", "m",
       "O ponto de apoio vai para todo circuito cuja área fica a até esta distância.", casas=0),
    _p("apoio_max_m", "Ponto de apoio do mapa: distância máxima", APOIO_MAX_M, "decimal",
       "metodo", "m", "Um ponto de apoio por mapa: o lugar mais perto da área do circuito, a até "
       "esta distância; sem lugar assim, o circuito fica sem ponto.", casas=0),
    _p("domingos_mes", "Domingos por mês", DOMINGOS_MES, "decimal", "metodo", "domingos",
       "km por mês do domingo = km de cada domingo × domingos por mês (faixas em domingos "
       "alternados contam metade)."),
    _p("linha_max_m", "Linha da rota: comprimento máximo do método", LINHA_MAX_M, "decimal",
       "metodo", "m", "A rota é dividida em partes iguais de no máximo este comprimento (o "
       "órgão aceita até 200 m na varrição).", casas=0),
    _p("espalhado_pedaco_m", "Espalhado: pedaço longe do resto", ESPALHADO["pedaco_m"],
       "decimal", "metodo", "m", "Aviso quando um pedaço da rota fica mais longe que isso do "
       "resto.", casas=0),
    _p("espalhado_andado_m", "Espalhado: total andado entre pedaços", ESPALHADO["andado_m"],
       "decimal", "metodo", "m", "Aviso quando a soma dos saltos entre pedaços passa disso.",
       casas=0),
    _p("espalhado_afastado_m", "Espalhado: salto que conta como afastado",
       ESPALHADO["afastado_m"], "decimal", "metodo", "m",
       "Salto entre pedaços acima disso conta como afastado.", casas=0),
    _p("espalhado_afastados", "Espalhado: saltos afastados (quantos)", ESPALHADO["afastados"],
       "inteiro", "metodo", "saltos", "Aviso a partir deste número de saltos afastados.",
       minimo=1),
    _p("espalhado_espalhados", "Espalhado: pedaços para medir a extensão",
       ESPALHADO["espalhados"], "inteiro", "metodo", "pedaços",
       "A partir deste número de pedaços, confere por quantos metros eles se espalham.",
       minimo=1),
    _p("espalhado_espalhados_m", "Espalhado: extensão dos pedaços", ESPALHADO["espalhados_m"],
       "decimal", "metodo", "m", "Aviso quando os pedaços se espalham por mais que isso.",
       casas=0),
    _p("espalhado_ruim_m", "Espalhado: anda mais que o pedaço", ESPALHADO["ruim_m"], "decimal",
       "metodo", "m", "Aviso quando anda mais que isso, e mais que o próprio pedaço, para "
       "chegar a um pedaço.", casas=0),
]
PARAMETRO = {p["nome"]: p for p in PARAMETROS}
NOMES_PARAMETROS = [p["nome"] for p in PARAMETROS]
OPCOES_TAMANHO_MEDIO = {"por_dia": "Média por dia de varrição (Σ km × dias ÷ Σ dias)",
                        "simples": "Média simples dos circuitos"}


def padroes(grupo=None):
    """{nome: valor padrão}; grupo 'edital' ou 'metodo' filtra."""
    return {p["nome"]: p["valor"] for p in PARAMETROS if grupo in (None, p["grupo"])}


def converter(nome, valor):
    """Valor de um parâmetro no tipo certo. Aceita o texto do edital: '3,30', '3,30 km',
    '2 varredores', '5x2' (vale o primeiro número; com vírgula, o ponto é de milhar). ValueError
    (com o motivo) se o nome não existe ou o valor não vale."""
    p = PARAMETRO.get(nome)
    if p is None:
        raise ValueError(f"parâmetro desconhecido: {nome}")
    if p["tipo"] == "opcao":
        s = str(valor).strip().lower().replace(" ", "_").replace("-", "_")
        if s not in p["opcoes"]:
            raise ValueError("use " + " ou ".join(p["opcoes"]))
        return s
    if isinstance(valor, bool) or valor is None:
        raise ValueError("deve ser número")
    if isinstance(valor, str):
        m = re.search(r"[-+]?\d[\d.,]*", valor)
        s = m.group(0).rstrip(".,") if m else ""
        if "," in s:                       # '3,30' ou '1.234,5'
            s = s.replace(".", "").replace(",", ".")
        try:
            valor = float(s)
        except ValueError:
            raise ValueError("deve ser número") from None
    v = float(valor)
    if math.isnan(v) or math.isinf(v):
        raise ValueError("deve ser número")
    if p["tipo"] == "inteiro":
        if v != int(v):
            raise ValueError("deve ser número inteiro")
        v = int(v)
        if v < (p["minimo"] or 0):
            raise ValueError(f"o mínimo é {p['minimo'] or 0}")
        if p["maximo"] is not None and v > p["maximo"]:
            raise ValueError(f"o máximo é {p['maximo']}")
        return v
    if v <= 0:
        raise ValueError("deve ser maior que zero")
    return v


def conferir_parametros(par):
    """Valores que não combinam entre si (não impedem a conta; a conferência avisa)."""
    par = parametros(par)
    out = []

    def T(n):
        return texto_valor(n, par[n])
    if par["teto_preferido_km_varredor"] > par["teto_km_varredor"]:
        out.append(f"Teto preferível ({T('teto_preferido_km_varredor')}) acima do teto "
                   f"({T('teto_km_varredor')}) de km por varredor")
    if par["media_alvo_km_varredor"] > par["teto_km_varredor"]:
        out.append(f"Média-alvo ({T('media_alvo_km_varredor')}) acima do teto "
                   f"({T('teto_km_varredor')}) de km por varredor")
    if par["encosta_m"] > par["vizinha_m"]:
        out.append(f"Ruas que se encostam ({T('encosta_m')} m) acima da rua vizinha "
                   f"({T('vizinha_m')} m)")
    return out


def parametros(ajustes=None, avisos=None):
    """Todos os parâmetros: os padrões do método com os ajustes do edital ({nome: valor};
    vazio ou None = padrão). Nome desconhecido ou valor que não vale fica com o padrão e vai
    para 'avisos' (lista), se dada."""
    par = padroes()
    for nome, v in (ajustes or {}).items():
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        try:
            par[nome] = converter(nome, v)
        except ValueError as e:
            if avisos is not None:
                p = PARAMETRO.get(nome)
                avisos.append(f"Parâmetro {nome}: {e}" if p is None else
                              f"{p['rotulo']} ({nome}) = {v!r}: {e}; vale o padrão "
                              f"{texto_valor(nome, p['valor'])}")
    return par


def ajustados(par):
    """Só os parâmetros diferentes do padrão: {nome: valor}."""
    pad = padroes()
    return {k: v for k, v in (par or {}).items() if k in pad and v != pad[k]}


def parametros_do_perfil(perfil, servico="P5"):
    """Ajustes {nome: valor} da seção 'parametros' do perfil do contrato (planos/perfil.py)
    para o serviço; item sem serviço vale para todos. Nome que não existe fica de fora. A
    escala do edital também: todos os planos são em 5x2 (escala.py, decisão de 29/12/2026); e a
    varrição de segunda a sexta é escolha do usuário na tela."""
    out = {}
    for x in (perfil or {}).get("parametros") or []:
        s = str(x.get("servico") or "").strip().upper()
        if s and s != str(servico).upper():
            continue
        if x.get("nome") in ("dias_trabalho_semana", "dias_varricao_semana"):
            continue
        if x.get("nome") in PARAMETRO and str(x.get("valor") or "").strip():
            out[x["nome"]] = x["valor"]
    return out


def texto_valor(nome, v):
    """Valor para texto, no formato brasileiro: 3.3 → '3,30'; 30.0 (metros) → '30'."""
    p = PARAMETRO[nome]
    if p["tipo"] == "opcao":
        return str(v)
    if p["tipo"] == "inteiro":
        return str(int(v))
    v = float(v)
    if p["casas"] == 0:
        return str(int(v)) if v == int(v) else f"{v:.2f}".rstrip("0").replace(".", ",")
    return f"{v:.{p['casas']}f}".replace(".", ",")


def limites_espalhado(par=None):
    """Limites do aviso de circuito espalhado (as chaves de ESPALHADO) pelos parâmetros."""
    par = parametros(par)
    return {k: par["espalhado_" + k] for k in ESPALHADO}


def _r(descricao, tipo, secao):
    return {"descricao": descricao, "tipo": tipo,
            "fonte": {"documento": _DOC, "paginas": secao}}


def regras(par=None):
    """Regras no formato do perfil (planos/perfil.py: descricao, tipo, fonte), com os valores
    dos parâmetros (padrão do método ou os do edital). Não escrever "<número> equipes" nos
    textos: o dimensionamento lê esse padrão nas regras da varrição."""
    par = parametros(par)

    def T(nome):
        return texto_valor(nome, par[nome])
    v, d = par["varredores_por_equipe"], par["dias_trabalho_semana"]
    dupla = "dupla" if v == 2 else "equipe"
    quem = ("a equipe é de 1 varredor" if v == 1 else "a equipe é uma dupla" if v == 2 else
            f"a equipe tem {v} varredores")
    escala = f"{d}x{7 - d}" if d < 7 else "7 dias"
    folga = ("com a folga intercalada de segunda a sábado" if d == 5 else
             "com folga no domingo" if d == 6 else "")
    if d < 6:
        n = 6 - d
        folguistas = (f"Varrição manual: cada equipe de 6 dias tem {n} folga{'s' if n > 1 else ''}"
                      f" por semana, coberta{'s' if n > 1 else ''} por folguista do mesmo turno, "
                      "da própria RA ou de RA próxima. Folguistas do grupo = (folgas + dias de "
                      f"circuito avulso) ÷ {d}, arredondado para cima; cada A3 avulso pede um "
                      "folguista e cabem dois A2 avulsos num folguista.")
    else:
        folguistas = (f"Varrição manual: na escala de {d} dias não há folga de segunda a sábado; "
                      f"folguistas só para os circuitos avulsos: dias de circuito avulso ÷ {d}, "
                      "arredondado para cima; cada A3 avulso pede um folguista e cabem dois A2 "
                      "avulsos num folguista.")
    if par["tamanho_medio"] == "simples":
        tm = "média simples dos circuitos" + (f", por varredor, × {v}" if v > 1 else "")
    else:
        tm = ("média por varredor (pesada pelos dias de varrição) × " + str(v) if v > 1 else
              "média dos circuitos pesada pelos dias de varrição")
    recuo = f"{RECUO_M:.1f}".replace(".", ",")
    seg_sex = par["dias_varricao_semana"] == 5
    if seg_sex:
        folga = "de segunda a sexta, com folga no sábado e no domingo"
        folguistas = ("Varrição manual: de segunda a sexta não há folga a cobrir nem folguista; o "
                      "circuito avulso pede equipe extra: dias de circuito avulso ÷ 5, "
                      "arredondado para cima.")
    fecha = ("Varrição manual: equipes fechadas por RA e por turno, diurno e noturno sem misturar, de "
             "segunda a sexta: D1 em qualquer número (seg a sex); A3 com A2 fechando a semana "
             "(seg-qua-sex + ter-qui); A1 em cinco (um por dia).")
    return [
        _r(f"Varrição manual ({escala}): {quem}; cada {dupla} trabalha {d} dias por semana"
           + (f", {folga}" if folga else "") + ".", "dimensionamento", "1"),
        _r(f"Varrição manual: km por mês = km de sarjeta × dias por semana × {T('semanas_mes')}.",
           "dimensionamento", "1"),
        _r(f"Varrição manual: teto de {T('teto_km_varredor')} km de sarjeta por varredor por dia "
           f"(preferível até {T('teto_preferido_km_varredor')}); a média GERAL do plano fica o "
           "mais perto possível da meta (sarjeta da semana ÷ varredores-dia; "
           f"{T('media_alvo_km_varredor')} pelo edital ou pelo lote de referência). A média não "
           "é cobrada por RA.", "dimensionamento", "2"),
        _r(fecha if seg_sex else
           "Varrição manual: equipes fechadas por RA e por turno, diurno e noturno sem misturar: "
           "D1 em qualquer número; A3 em pares (seg-qua-sex + ter-qui-sáb); A2 em trios "
           "(seg-qui, ter-sex, qua-sáb); A1 em seis (um por dia, de segunda a sábado)"
           + (f" ou cinco de segunda a sexta, como {dupla} de 5 dias, sem folga a cobrir"
              if d == 5 else "") + ".", "dimensionamento", "3"),
        _r(folguistas, "dimensionamento", "3"),
        _r(f"Varrição manual: o plano tem de fechar também em 6x1 com os mesmos dias: no máximo "
           f"{T('max_avulsos_a3')} A3, {T('max_avulsos_a2')} A2 e {T('max_avulsos_a1')} A1 "
           "avulsos por RA e turno, e a A1 de sábado não passa da A1 do dia útil mais fraco.",
           "validacao", "3"),
        _r("Varrição manual: a frequência são os dias da semana do circuito, não só quantos dias. "
           "Depois de enviado ao órgão, nenhuma escala, simulação ou quadro troca o dia de um "
           "circuito.", "validacao", "3"),
        _r("Varrição manual: o circuito fecha dentro da área (RA; áreas próprias quando o órgão "
           "separa), a via inteira fica num só circuito e a sarjeta não é cortada no meio da "
           "via.", "validacao", "4"),
        _r(f"Varrição manual: circuito compacto — um bloco de ruas vizinhas (que se encostam até "
           f"{T('encosta_m')} m ou a até {T('vizinha_m')} m sem outra rua do grupo no meio), sem "
           f"rua alternada com outro circuito. Pedaço separado do corpo só até "
           f"{T('salto_bloco_m')} m; os {T('isolado_max_m')} m valem só para ligar um bloco que "
           "já é isolado ao circuito mais perto, nunca para completar km.", "validacao", "4"),
        _r("Varrição manual: rebalancear circuitos passa só ruas encostadas no circuito que recebe, "
           "em cadeia quando um só encosta no outro (quem dá passa ao vizinho, e este ao próximo); "
           "nenhuma rua fica longe e ninguém ganha parte de polígono. A rua que segue reta por um nó "
           "fica num circuito só: a troca de circuito fica num nó em que as ruas fazem esquina. Entre "
           "o dia e a noite, só quando o usuário deixa mudar o turno. Entre circuitos com os mesmos "
           "dias, o km/mês não muda.", "validacao", "4"),
        _r("Varrição manual: barreiras — o circuito não cruza via que a equipe não atravessa com "
           "segurança (no DF, o Eixo Rodoviário e a Estrada Parque Polícia Militar); nas divisas "
           f"de uma travessia (L2, W3, L4 Sul) só passa por ruas de frente a até "
           f"{T('travessia_m')} m. A distância em linha reta não basta.", "validacao", "4"),
        _r("Varrição manual: o meio-fio (sarjeta) acompanha a rua: fica no circuito da rua que "
           "ele acompanha; a troca de circuito na sarjeta só é certa na esquina (meio da rua, fim "
           "de rua e ponta de ilha são erro); balão de retorno num circuito só. Quando uma rua "
           "troca de circuito, o pedacinho do meio-fio da rua de frente que foi junto volta para "
           "quem tinha esse meio-fio; se ninguém em volta tinha, fica com o vizinho dos dois lados. A troca que cai no lado reto de um T vai para a esquina mais "
           f"perto (ângulo de {ESQUINA_GRAUS[0]:.0f} a {ESQUINA_GRAUS[1]:.0f} graus, medido com "
           f"{MEDIR_ANGULO_M:.0f} m de cada lado; {RETA_GRAUS:.0f} graus ou mais é linha reta), e o "
           "meio-fio entre a esquina e o T volta para o circuito que já o tinha.", "validacao", "5"),
        _r("Varrição manual: pontos de início e fim na última ponta de uma linha do próprio "
           "circuito (nó do circuito aceito), com a coordenada exata da ponta, dentro do polígono e "
           f"a pelo menos {T('ponto_borda_m')} m da borda. Na divisa, a linha termina no ponto e "
           f"recua com ele; se o recuo passaria de {RECUO_PONTO_MAX_M:.0f} m, a divisa acompanha o "
           "ponto. O ponto não vai para outra rua; o que fica sem linha vai para a ponta mais perto "
           "da rota do próprio circuito.", "validacao", "5"),
        _r(f"Varrição manual: linha da rota com no máximo {T('linha_max_m')} m, dividida em partes "
           f"iguais; linha com menos de {LINHA_CURTA_M:.0f} m solta ou que só liga a outro circuito "
           "sai, a ligada a uma linha do mesmo circuito junta com ela (nunca na ponta que tem ponto "
           f"de início ou fim), e entre duas junções a menos de {AJUSTE_NO_M:.0f} m o nó é ajustado. "
           "Duas linhas do mesmo circuito lado a lado na mesma rua viram uma só, interligada.",
           "validacao", "5"),
        _r("Varrição manual: polígonos sem sobreposição e sem buracos, com a linha de eixo dentro "
           "do próprio polígono; nos cruzamentos, quem segue pelo cruzamento fica com ele (se os "
           "dois seguem, a via mais longa). Quando uma rua troca de circuito, o cruzamento é "
           "refeito: o eixo de quem passou a seguir vai até o nó, e o de quem passou a perder "
           f"recua até {recuo} m depois do meio-fio, medido na perpendicular (a meia largura da "
           "rua sai da sarjeta paralela, de cada lado do eixo). Vale também entre o dia e a "
           "noite. A parte pequena do polígono que sobra separada e sem rota vai para o vizinho com "
           "mais divisa.", "validacao", "5"),
        _r(f"Varrição manual: lugar sem polígono do turno, pequeno (menos de {FURO_AREA_M2:.0f} m²) "
           f"ou estreito (menos de {FURO_LARGURA_M * 100:.0f} cm de largura média), é furo (cercado "
           "por um polígono) ou vão (entre vizinhos): o furo com menos de "
           f"{FURO_FIO_M * 1000:.0f} mm de largura sempre entra no polígono em volta; o resto entra "
           f"se o plano de antes tinha polígono em {FURO_COBRE_ANTES:.0%} dele, e o vão vai para o "
           f"vizinho com mais divisa; vão com menos de {VAO_MIN_M * 1000:.0f} mm não se vê e fica. "
           "Cada turno cobre a rua dele: o furo coberto só pelo outro turno também entra. Depois "
           "de cada gravação, nenhum furo ou vão novo.", "validacao", "5"),
        _r("Varrição manual: pedaço do circuito do outro lado de um braço de lago não vale (não "
           "se atravessa a água); rua com circuito de dia e de noite pode ter o eixo de um dentro "
           "do polígono do outro.", "validacao", "5"),
        _r("Varrição manual: área varrida duas vezes ao dia (de dia e de noite) é exatamente a "
           "mesma nos dois turnos: a sarjeta, a rota e o polígono da noite são os do dia, um sobre "
           "o outro, tirando só as vias marcadas como só de dia. A divisão em circuitos pode ser "
           "diferente em cada turno; a sobreposição dia x noite é registrada à parte.",
           "validacao", "5"),
        _r(f"Varrição manual: domingo em rodízio em {T('turmas_domingo')} ciclos (o Ciclo 1 varre "
           f"o domingo da 1ª semana, o Ciclo 2 o da 2ª, e volta; cada equipe varre 1 domingo a cada "
           f"{T('turmas_domingo')}), só com equipes da RA do domingo (sem RAs vizinhas, nem para "
           f"circuito de domingo na RA vizinha); folguistas do domingo = pessoas do domingo ÷ {d}, "
           f"arredondado para cima; km por mês do domingo = km de cada domingo × "
           f"{T('domingos_mes')}, e as faixas varridas em domingos alternados contam metade.",
           "dimensionamento", "6"),
        _r("Varrição manual: na escala nominal, a matrícula é número (o zero da frente não conta: "
           "\"0123\" = \"123\") e o nome vem da lista de funcionários pela matrícula; matrícula "
           "repetida na lista com nomes diferentes, ou fora da lista, fica em amarelo. A lista de "
           "funcionários é conferida com a lista oficial de equipes: a mesma pessoa com outro "
           "número só no mesmo VM (sem VM, só com os números diferentes em um algarismo ou em dois "
           "vizinhos trocados); nome parecido sozinho não basta. Quando o usuário troca ou apaga "
           "uma matrícula na lista de funcionários, a escala acompanha (número apagado = linha sem "
           "matrícula, com nota de quem ficou com o número); ao refazer a lista, a linha sem "
           "matrícula fica e a pessoa não volta das listas antigas com o número velho. O VM da "
           "equipe segue a dupla: é o da 1ª pessoa com VM na lista de funcionários (\"VM115\" = "
           "\"VM 115\"); equipe sem ninguém com VM recebe, de cima para baixo, um VM novo da lista "
           "que nenhuma dupla usa, ou fica sem VM; o mesmo VM em duas equipes fica em amarelo. Nota "
           "à mão na Observação fica quando a escala é refeita. As folgas ficam na própria escala "
           "nominal, sem abas de folga à parte.",
           "formato", "7"),
        _r("Varrição manual: planilha de duplas por dia tirada da escala e igual a ela célula a "
           "célula, na mesma ordem: uma aba por grupo de RAs, uma tabela por turno, o VM de cada "
           "dupla (na folga, o de quem varre no lugar), folguistas fora da conta; toda linha com 5 "
           "dias de trabalho e 2 folgas, e a semana do domingo à parte (Ciclo 1 em cima, Ciclo 2 "
           "embaixo). Toda aba gerada grava o papel A4.", "formato", "7"),
        _r("Varrição manual: mapa A4 por circuito (uma página por circuito), com um ponto de apoio "
           "por circuito: o lugar mais perto da área que aparece no mapa do circuito, a até "
           f"{T('apoio_max_m')} m (sem lugar assim, fica sem ponto); um lugar pode servir a vários "
           f"circuitos e o que sobra fica com circuito 0. Tamanho médio = {tm}.", "formato",
           "8"),
        _r(f"Varrição manual: o km da sarjeta e o km/mês acompanham o desenho: quando o meio-fio é "
           f"editado à mão, o km é recalculado pela geometria, e os relatórios também (diferença de "
           f"mais de {KM_DESENHO_TOL_M:.0f} m entre o campo e o desenho é aviso). O endereçamento "
           "segue o meio-fio do circuito, não a rota.", "validacao", "9"),
        _r("Varrição manual, por área de atuação (modo KM_AREA): varredores de cada área = km de "
           f"sarjeta por semana dentro da área ÷ ({T('media_alvo_km_varredor')} × {d}); o total da "
           "RA, arredondado ou decidido pelo usuário, é repartido pelos maiores restos, com pelo "
           f"menos 1 varredor por área e nenhuma acima do teto de {T('teto_km_varredor')} km. A "
           "divisa entre áreas é o eixo da rua, a quadra vai inteira para uma área e áreas "
           "vizinhas não deixam vão entre elas. Área acima do teto passa ao vizinho a menor quadra "
           f"da divisa que basta, com folga de {AREA_AJUSTE_FOLGA_KM:.1f} km por semana; corte "
           "desenhado pelo usuário vira divisa no eixo da rua mais perto, com a quadra inteira "
           "para o lado da maior parte.".replace("0.1", "0,1"), "dimensionamento", "11"),
        _r("Varrição manual: o plano novo sai de uma cópia inteira do plano original (mantém "
           "domínios, apelidos e tabelas); só as feições que mudam são editadas, com cópia de "
           "segurança antes de cada gravação. Cada gravação é conferida antes x depois: nenhum "
           "furo, vão ou sobreposição nova. A sobreposição com o domingo ou com o outro turno que "
           "vai junto com a parte do polígono passada entre dois circuitos do mesmo turno não é "
           "nova: os dois contam juntos.", "formato", "9"),
    ]


# Regras com os valores padrão do método (perfil SLU-DF pronto, testes).
REGRAS = regras()


# ------------------------------------------------------------------ contas simples
def dias_semana(dias):
    """Os 6 valores de segunda a sábado (0/1). Aceita 6 ou 7 valores (o 7º é o domingo)."""
    v = [1 if (d or 0) else 0 for d in list(dias)[:6]]
    return tuple(v + [0] * (6 - len(v)))


def classe(dias, seg_sex=False):
    """'D1', 'A3', 'A2', 'A1' ou None (domingo só, ou 4 e 5 dias, fora do método). Com
    seg_sex, a D1 é a de segunda a sexta e o sábado está fora."""
    d = dias_semana(dias)
    if seg_sex:
        return None if d[5] else CLASSES.get(6 if sum(d) == 5 else sum(d))
    return CLASSES.get(sum(d))


def km_mes(km, dias_por_semana, semanas=SEMANAS_MES):
    return km * dias_por_semana * semanas


def metros_para_compensar(km_mes_a_mais, dias_de, dias_para, semanas=SEMANAS_MES):
    """Quantos metros de sarjeta precisam passar de um circuito com `dias_de` dias por semana
    para um com `dias_para` dias para o km/mês baixar `km_mes_a_mais`. Ex.: o plano novo passa
    4,37 km/mês do de hoje; de D1 (6 dias) para A1 (1 dia) bastam 201,8 m; para A3, 336,4 m."""
    tira = (dias_de - dias_para) * semanas
    if tira <= 0:
        raise ValueError("a rua só baixa o km/mês se for para um circuito com menos dias")
    return max(0.0, km_mes_a_mais) * 1000.0 / tira


def km_por_varredor(km_sarjeta, varredores=VARREDORES_POR_EQUIPE):
    return km_sarjeta / float(varredores)


def media_alvo(km_semana, duplas, dias_por_dupla=DIAS_POR_DUPLA,
               varredores=VARREDORES_POR_EQUIPE):
    """Meta de km por varredor: sarjeta da semana ÷ (varredores × duplas × dias de cada dupla)."""
    return km_semana / float(varredores * duplas * dias_por_dupla)


def tamanho_medio(circuitos, regra="por_dia", varredores=VARREDORES_POR_EQUIPE):
    """Tamanho médio geral do mapa, em km de sarjeta por equipe: a média por varredor
    arredondada em 2 casas × varredores (como o texto do mapa A4).
    circuitos: [{"km" (sarjeta da equipe), "dias" (seg..sáb[, dom])}]; circuito só de domingo
    fica de fora.
    regra 'por_dia' (padrão): média pesada pelos dias de varrição de segunda a sábado
              (Σ km × dias ÷ Σ dias), a média que a dupla varre num dia de trabalho;
    regra 'simples': média dos circuitos, cada circuito conta uma vez.
    Cada edital pode pedir uma (parâmetro 'tamanho_medio')."""
    L = [(float(c.get("km") or 0.0), sum(dias_semana(c.get("dias") or ())))
         for c in circuitos]
    L = [(km, n) for km, n in L if n > 0]
    if not L:
        return 0.0
    if converter("tamanho_medio", regra) == "simples":
        m = sum(km for km, _ in L) / len(L)
    else:
        m = sum(km * n for km, n in L) / float(sum(n for _, n in L))
    return round(round(m / varredores, 2) * varredores, 2)


def tamanho_medio_texto(media_varredor=None, varredores=VARREDORES_POR_EQUIPE, km=None):
    """Texto do mapa A4: a média por varredor (2 casas) × 2, ex.: 2,89 → 'TAMANHO MÉDIO GERAL:
    5,78 km' (pedido do usuário em 10/12/2026). Com km= (o tamanho_medio() já calculado), só
    escreve o texto."""
    if km is None:
        km = round(round(media_varredor, 2) * varredores, 2)
    return f"TAMANHO MÉDIO GERAL: {km:.2f} km".replace(".", ",")


def folguistas_domingo(pessoas_domingo, dias_trabalho=DIAS_POR_DUPLA):
    """Pessoas que só cobrem na semana a folga de quem varreu no domingo: pessoas do domingo
    ÷ 5 na 5x2 (÷ 6 na 6x1), arredondado para cima."""
    return int(math.ceil(pessoas_domingo / float(dias_trabalho)))


def km_mes_domingo(km, alterna=False, domingos=DOMINGOS_MES):
    """Domingo: km de cada domingo × 4,42 domingos por mês (decisão de 16/12/2026; era × 4,33).
    Faixa varrida em domingos alternados (as faixas se alternam nos 2 ciclos) conta metade: cada
    uma × 2,21."""
    return km * domingos / (2.0 if alterna else 1.0)


def km_mes_com_domingo(circuitos, semanas=SEMANAS_MES, domingos=DOMINGOS_MES):
    """km por mês do plano = segunda a sábado × 4,33 + domingo × 4,42 (16/12/2026). Assim a
    tabela bate com a soma de KM_Mes + KM_Dom da base.
    circuitos: [{"km", "dias" (seg..sáb[, dom]), "alterna" (faixa de domingos alternados)}].
    Devolve {"seg_sab", "domingo", "total"}."""
    ss = dom = 0.0
    for c in circuitos:
        km = float(c.get("km") or 0.0)
        d = list(c.get("dias") or ())
        ss += km_mes(km, sum(dias_semana(d)), semanas)
        if len(d) > 6 and d[6]:
            dom += km_mes_domingo(km, bool(c.get("alterna")), domingos)
    return {"seg_sab": ss, "domingo": dom, "total": ss + dom}


def ciclo_do_domingo(domingo, ciclos=TURMAS_DOMINGO):
    """Ciclo (1, 2, ...) que varre o n-ésimo domingo (1 = o primeiro): Ciclo 1 no domingo da
    1ª semana, Ciclo 2 no da 2ª, e volta para o 1."""
    return (domingo - 1) % ciclos + 1


def faixa_do_domingo(domingo):
    """Faixa varrida em domingos alternados: 1 nos domingos ímpares, 2 nos pares. Com nº par
    de ciclos, cada ciclo faz sempre a mesma faixa (2 ciclos: Ciclo 1 = faixa 1, Ciclo 2 = 2)."""
    return 1 if domingo % 2 else 2


def unidade_km(valores):
    """Fator para km: o plano do edital grava a sarjeta em metros, o plano atual em km.
    Mediana acima de 50 = metros."""
    v = sorted(x for x in valores if x)
    if not v:
        return 1.0
    return 0.001 if v[len(v) // 2] > 50 else 1.0


# ------------------------------------------------------------------ fechamento 5x2
def _grupo_de(ra, grupos_folga):
    for nome, ras in (grupos_folga or {}).items():
        if ra in ras:
            return nome
    return f"RA {ra}"


def fechar(circuitos, grupos_folga=None, teto=None, efetivo=None, varredores=None, par=None):
    """Fecha as equipes de um plano pronto (os dias de cada circuito já valem).

    circuitos: [{"codigo", "ra", "turno" ('Diurno'/'Noturno'), "dias" (seg..sáb[, dom]),
                 "km" (sarjeta da equipe, em km)}]
    grupos_folga: {nome: [RAs]} que dividem folguista; RA fora de grupo fica sozinha.
    efetivo: {turno: duplas disponíveis} (opcional).
    par: valores do edital ({nome: valor}, ver PARAMETROS); o que faltar fica com o padrão.
         teto= e varredores= ganham de par (compatibilidade).
    Folguistas do grupo = (folgas + dias de circuito avulso) ÷ dias de trabalho por semana,
    arredondado para cima. Folgas: cada equipe de 6 dias tem (6 − dias de trabalho) por semana
    (1 na 5x2, nenhuma na 6x1); cada dupla de 5 dias, (5 − dias de trabalho), se passar de 0.
    Devolve dict com 'linhas' (por RA e turno), 'turnos', 'acima' (circuitos acima do teto),
    'fora' (circuitos fora do método), 'avisos', 'media', 'tamanho_medio', 'parametros' e 'n'."""
    par = parametros(par)
    teto = par["teto_km_varredor"] if teto is None else float(teto)
    varredores = par["varredores_por_equipe"] if varredores is None else int(varredores)
    dias_trab = par["dias_trabalho_semana"]
    seg_sex = par["dias_varricao_semana"] == 5
    folga6, folga5 = max(0, 6 - dias_trab), max(0, 5 - dias_trab)
    max_av = {k: par["max_avulsos_" + k.lower()] for k in MAX_AVULSOS}
    Q = {}
    acima, fora, domingo = [], [], []
    for c in circuitos:
        d = dias_semana(c.get("dias") or ())
        n = sum(d)
        turno = "Noturno" if str(c.get("turno") or "").lower().startswith("not") else "Diurno"
        km = float(c.get("km") or 0.0)
        if n == 0:
            domingo.append(c.get("codigo"))
            continue
        if km > varredores * teto + 1e-6:
            acima.append({"codigo": c.get("codigo"), "km": round(km, 3),
                          "km_varredor": round(km / varredores, 3)})
        q = Q.setdefault((c.get("ra"), turno), dict(
            D1=0, A3=defaultdict(int), A2=defaultdict(int), A1=[0] * 6, fora=0,
            km=[], n=0, dias=0, Wd=0.0))
        q["n"] += 1
        q["dias"] += n
        q["Wd"] += km * n
        q["km"].append(km / varredores)
        if seg_sex and classe(d, True) is None:
            q["fora"] += 1
            fora.append({"codigo": c.get("codigo"), "dias": n, "sabado": bool(d[5])})
        elif n == 6 or (seg_sex and n == 5):
            q["D1"] += 1
        elif n == 3:
            q["A3"][d] += 1
        elif n == 2:
            q["A2"][d] += 1
        elif n == 1:
            q["A1"][d.index(1)] += 1
        else:
            q["fora"] += 1
            fora.append({"codigo": c.get("codigo"), "dias": n})

    avisos, linhas = [], []
    for (ra, turno), q in sorted(Q.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        nome = f"RA {ra} {turno}"
        a3 = [q["A3"].get(p, 0) for p in ((A3_SEG_SEX,) if seg_sex else PADROES_A3)]
        a2 = [q["A2"].get(p, 0) for p in ((A2_SEG_SEX,) if seg_sex else PADROES_A2)]
        a3_fora = sum(q["A3"].values()) - sum(a3)
        a2_fora = sum(q["A2"].values()) - sum(a2)
        for k, nm in ((a3_fora, "A3"), (a2_fora, "A2")):
            if k:
                avisos.append(f"{nome}: {k} {nm} com dias fora do padrão "
                              + ("(de segunda a sexta, A3: seg-qua-sex; A2: ter-qui)" if seg_sex
                                 else "(A3: seg-qua-sex ou ter-qui-sáb; A2: seg-qui, ter-sex "
                                 "ou qua-sáb)"))
        if seg_sex:                       # A3 + A2 = os 5 dias de uma equipe
            pares, trios = min(a3[0], a2[0]), 0
            x3, x2 = a3[0] - pares + a3_fora, a2[0] - pares + a2_fora
        else:
            pares, trios = min(a3), min(a2)
            x3 = sum(a3) - 2 * pares + a3_fora
            x2 = sum(a2) - 3 * trios + a2_fora
        a1 = q["A1"]
        m = min(a1[:5])
        sab = a1[5]
        if sab > m:
            avisos.append(f"{nome}: A1 de sábado ({sab}) maior que a do dia útil mais fraco "
                          f"({m}); por dia: {a1}")
            sab = m
        b = m - sab                                     # duplas de 5 dias (seg a sex)
        r1 = sum(a1[:5]) - 5 * m + (a1[5] - sab)        # A1 avulsos
        for k, nm in ((x3, "A3"), (x2, "A2"), (r1, "A1")):
            if k > max_av[nm]:
                avisos.append(f"{nome}: {k} {nm} avulsos (máximo {max_av[nm]}"
                              + (")" if seg_sex else " para fechar nas 3 formas)"))
        P = q["D1"] + pares + trios + sab
        if seg_sex:                       # todas as equipes são de 5 dias, sem folga a cobrir
            P, b = 0, b + P
        linhas.append(dict(
            ra=ra, turno=turno, grupo=_grupo_de(ra, grupos_folga), circuitos=q["n"],
            D1=q["D1"], A3=sum(q["A3"].values()), A2=sum(q["A2"].values()), A1=sum(a1),
            a3=a3, a2=a2, a1=list(a1), fora=q["fora"],
            equipes_6dias=P, duplas_5dias=b, avulsos_a3=x3, avulsos_a2=x2, avulsos_a1=r1,
            dias_avulso=3 * x3 + 2 * x2 + r1, circuito_dias=q["dias"],
            media=round(q["Wd"] / (varredores * q["dias"]), 3),
            menor=round(min(q["km"]), 3), maior=round(max(q["km"]), 3), _Wd=q["Wd"]))

    turnos = {}
    for turno in ("Diurno", "Noturno"):
        L = [x for x in linhas if x["turno"] == turno]
        if not L:
            continue
        grupos = []
        for g in sorted({x["grupo"] for x in L}):
            G = [x for x in L if x["grupo"] == g]
            p = sum(x["equipes_6dias"] for x in G)
            cobrir = p * folga6 + sum(x["duplas_5dias"] for x in G) * folga5
            dv = sum(x["dias_avulso"] for x in G)
            x3 = sum(x["avulsos_a3"] for x in G)
            x2 = sum(x["avulsos_a2"] for x in G)
            f = int(math.ceil((cobrir + dv) / float(dias_trab)))
            minimo = x3 + int(math.ceil(x2 / 2.0))
            if minimo > f:
                avisos.append(f"{turno} – {g}: avulsos demais para {f} "
                              f"{'equipe(s) extra' if seg_sex else 'folguista(s)'} (A3 {x3}, "
                              f"A2 {x2}); precisa de {minimo}")
                f = minimo
            # 6x1 com os mesmos dias: uma dupla por circuito no dia mais cheio do grupo
            por_dia = [0] * 6
            for c in circuitos:
                if _grupo_de(c.get("ra"), grupos_folga) == g and (
                        "Noturno" if str(c.get("turno") or "").lower().startswith("not")
                        else "Diurno") == turno:
                    for i, v in enumerate(dias_semana(c.get("dias") or ())):
                        por_dia[i] += v
            grupos.append(dict(grupo=g, folgas=cobrir, dias_avulso=dv, folguistas=f,
                               dias_livres=dias_trab * f - cobrir - dv,
                               duplas_6x1=max(por_dia), por_dia=por_dia))
        P = sum(x["equipes_6dias"] for x in L)
        B = sum(x["duplas_5dias"] for x in L)
        F = sum(g["folguistas"] for g in grupos)
        dias = sum(x["circuito_dias"] for x in L)
        t = dict(equipes_6dias=P, duplas_5dias=B, folguistas=F, duplas=P + B + F,
                 duplas_6x1=sum(g["duplas_6x1"] for g in grupos),
                 circuitos=sum(x["circuitos"] for x in L), circuito_dias=dias,
                 media=round(sum(x["_Wd"] for x in L) / (varredores * dias), 3),
                 grupos=grupos)
        if efetivo and turno in efetivo:
            t["efetivo"] = efetivo[turno]
            if t["duplas"] > efetivo[turno]:
                avisos.append(f"{turno}: precisa de {t['duplas']} duplas e o efetivo é "
                              f"{efetivo[turno]}")
        turnos[turno] = t
    Wt = sum(x["_Wd"] for x in linhas)
    dt = sum(x["circuito_dias"] for x in linhas)
    for x in linhas:
        x.pop("_Wd")
    if acima:
        avisos.append(f"{len(acima)} circuito(s) acima do teto de {teto:.2f} km por varredor")
    return dict(linhas=linhas, turnos=turnos, acima=acima, fora=fora, domingo=domingo,
                avisos=avisos, n=sum(x["circuitos"] for x in linhas),
                media=round(Wt / (varredores * dt), 3) if dt else 0.0,
                # sem arredondar: o texto do tamanho médio arredonda uma vez só (2 casas)
                media_exata=Wt / (varredores * dt) if dt else 0.0,
                tamanho_medio=tamanho_medio(circuitos, par["tamanho_medio"], varredores),
                teto=teto, varredores=varredores, parametros=par)


# ------------------------------------------------------------------ geometria
def _dist(a, b):
    f = getattr(a, "distance", None) or getattr(a, "Distance")
    return float(f(b))


def _tamanho(g):
    for nome in ("area", "Area", "length", "Length"):
        v = getattr(g, nome, None)
        if v is not None:
            v = v() if callable(v) else v
            if v:
                return float(v)
    return 0.0


def partes(g):
    """Partes de uma geometria OGR (multi ou simples, com curvas) ou shapely."""
    if g is None:
        return []
    if hasattr(g, "GetGeometryCount"):            # OGR
        if g.HasCurveGeometry():
            g = g.GetLinearGeometry()
        nome = g.GetGeometryName().upper()
        if nome.startswith("MULTI") or nome == "GEOMETRYCOLLECTION":
            return [g.GetGeometryRef(i).Clone() for i in range(g.GetGeometryCount())]
        return [g.Clone()]
    return list(getattr(g, "geoms", [g]))


def _caixa(g):
    """(xmin, ymin, xmax, ymax) de geometria OGR ou shapely."""
    if hasattr(g, "GetEnvelope"):
        x0, x1, y0, y1 = g.GetEnvelope()
        return x0, y0, x1, y1
    return tuple(g.bounds)


def espalhado(geoms, encosta=ENCOSTA_M, lim=None):
    """Aviso de circuito espalhado, igual ao da Reformulação do P5. geoms: as linhas da rota do
    circuito (ou as partes delas). Pedaço = linhas que se encostam (até `encosta` m). A dupla
    anda de pedaço em pedaço pelo elo mais curto, a partir do pedaço mais comprido.
    Marca o circuito quando (limites padrão do método; `lim` troca, ver limites_espalhado):
      - algum pedaço fica a mais de 250 m do resto; ou
      - anda mais de 400 m no total entre pedaços; ou
      - tem 4 pedaços ou mais com mais de 60 m entre eles; ou
      - tem 3 pedaços ou mais e se espalha por mais de 800 m; ou
      - anda até um pedaço mais do que o comprimento dele (e mais de 150 m).
    Devolve dict(pedacos, saltos [(metros, comprimento do pedaço)], andado, maior_salto,
    extensao, motivos); motivos vazio = circuito compacto."""
    lim = dict(ESPALHADO, **(lim or {}))
    gs = [g for g in geoms if g is not None and _tamanho(g) > 0]
    n = len(gs)
    pai = list(range(n))

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i
    D = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            D[i][j] = D[j][i] = _dist(gs[i], gs[j])
            if D[i][j] <= encosta:
                pai[raiz(i)] = raiz(j)
    grupos = defaultdict(list)
    for i in range(n):
        grupos[raiz(i)].append(i)
    # pedaços do mais comprido para o mais curto
    P = sorted(grupos.values(), key=lambda b: -sum(_tamanho(gs[a]) for a in b))
    k = len(P)
    comp = [sum(_tamanho(gs[a]) for a in b) for b in P]
    dP = [[min(D[a][b] for a in P[i] for b in P[j]) if i != j else 0.0 for j in range(k)]
          for i in range(k)]
    saltos = []           # (metros até o resto, comprimento do pedaço), na ordem do caminho
    dentro, fora = [0], list(range(1, k))
    while fora:
        d, i = min(((dP[i][j], i) for i in fora for j in dentro), key=lambda t: t[0])
        saltos.append((round(d, 1), round(comp[i], 1)))
        dentro.append(i)
        fora.remove(i)
    andado = sum(s[0] for s in saltos)
    maior = max((s[0] for s in saltos), default=0.0)
    ext = 0.0
    if k >= lim["espalhados"]:
        cx = [_caixa(gs[a]) for b in P for a in b]
        ext = max(max(c[2] for c in cx) - min(c[0] for c in cx),
                  max(c[3] for c in cx) - min(c[1] for c in cx))
    longos = [s for s in saltos if s[0] > lim["afastado_m"]]
    ruins = [s for s in saltos if s[0] > lim["ruim_m"] and s[0] > s[1]]
    motivos = []
    if maior > lim["pedaco_m"]:
        motivos.append(f"pedaço a {maior:.0f} m do resto (limite {lim['pedaco_m']:.0f} m)")
    if andado > lim["andado_m"]:
        motivos.append(f"anda {andado:.0f} m entre pedaços (limite {lim['andado_m']:.0f} m)")
    if len(longos) >= lim["afastados"]:
        motivos.append(f"{len(longos) + 1} pedaços afastados (mais de "
                       f"{lim['afastado_m']:.0f} m entre eles)")
    if ext > lim["espalhados_m"]:
        motivos.append(f"espalhado por {ext:.0f} m")
    if ruins:
        d, c = max(ruins)
        motivos.append(f"anda {d:.0f} m para fazer {c:.0f} m de via")
    return dict(pedacos=k, saltos=saltos, andado=round(andado, 1), maior_salto=round(maior, 1),
                extensao=round(ext, 1), motivos=motivos)


def distancia_borda(ponto, poligono):
    """Distância do ponto até a borda do polígono (OGR ou shapely)."""
    borda = poligono.GetBoundary() if hasattr(poligono, "GetBoundary") else poligono.boundary
    return _dist(ponto, borda)


def _abre_anel(anel):
    cs = [(float(p[0]), float(p[1])) for p in anel]
    return cs[:-1] if len(cs) > 1 and cs[0] == cs[-1] else cs


def _area_com_sinal(cs):
    n = len(cs)
    return sum(cs[i][0] * cs[(i + 1) % n][1] - cs[(i + 1) % n][0] * cs[i][1] for i in range(n)) / 2.0


def trecho_de_antes(anel_atual, anel_antes, ponto):
    """Volta ao de antes só o trecho de uma divisa em volta de `ponto`.

    Quando um polígono é regravado inteiro (o banco arredonda tudo na grade de 1 mm ao passar uma
    rua para ele), os vértices das divisas longe do que mudou andam 1 a 2 mm. Onde a rota de um
    vizinho termina a menos de 1 mm da divisa, a validação do ArcMap (que junta o que está a menos
    de 1 mm) só aceitava a ponta porque os dois polígonos tinham os mesmos vértices ali; com eles
    diferentes, acusa "Must Be Inside" na rota do vizinho, que nem mudou. O acerto devolve ao anel o
    trecho de antes entre os dois vértices mais perto de `ponto` que estão iguais nos dois anéis (um
    de cada lado); o resto do anel fica como está.

    anel_atual, anel_antes: [(x, y)] do mesmo anel, depois e antes (fechados ou não).
    Devolve (anel novo fechado, vértices que saíram, vértices que entraram), ou None quando não há
    vértice igual dos dois lados ou o trecho de antes daria a volta no anel."""
    cE, cR = _abre_anel(anel_atual), _abre_anel(anel_antes)
    n, m = len(cE), len(cR)
    comum = set(cE) & set(cR)
    if n < 3 or m < 3 or not comum:
        return None
    if (_area_com_sinal(cE) > 0) != (_area_com_sinal(cR) > 0):
        cR = cR[::-1]
    px, py = float(ponto[0]), float(ponto[1])
    iN = min(range(n), key=lambda i: math.hypot(cE[i][0] - px, cE[i][1] - py))
    a = b = iN
    while cE[a % n] not in comum:
        a -= 1
    while cE[b % n] not in comum:
        b += 1
    if a == b:                                   # o vértice mais perto já é o de antes
        return cE + [cE[0]], [], []
    if b - a >= n:
        return None
    iA, iB = cR.index(cE[a % n]), cR.index(cE[b % n])
    k = (iB - iA) % m
    if k == 0 or k > m // 2:
        return None
    meio = [cR[(iA + j) % m] for j in range(1, k)]
    resto = [cE[i % n] for i in range(b, a + n + 1)]      # de B até A pelo resto do anel
    saem = [cE[i % n] for i in range(a + 1, b)]
    return resto + meio + [resto[0]], saem, meio


def meias_larguras(medidas, perto=(6.0, 25.0), afastado=(0.8, 12.0), paralela=0.9, minimo=3,
                   tipica=None):
    """Meia largura da rua de cada lado do eixo, pela sarjeta (regra do cruzamento).

    Só conta a sarjeta paralela ao eixo, de 6 a 25 m do nó: perto do nó a sarjeta faz a curva da
    esquina, e longe dele já é outra quadra. Cada lado é medido à parte, porque os dois podem ser
    bem diferentes (13/12: uma rua de São Sebastião deu 2,41 m de um lado e 3,51 m do outro).

    medidas: [(lado, distância da sarjeta ao eixo, distância ao nó, cosseno do ângulo entre a
    sarjeta e o eixo)]. O lado pode ter qualquer rótulo (ex.: "esq" e "dir" no sentido do eixo).
    tipica: meia largura típica da área. O lado que der menos de 60% dela fica com a típica.
    Devolve {lado: (meia largura, nº de medidas usadas)}, com a mediana das medidas que ficam. O
    lado com menos de `minimo` medidas fica com a típica, ou com None quando não há típica."""
    por_lado = {}
    for lado, dist, ao_no, cos in medidas:
        ds = por_lado.setdefault(lado, [])        # o lado aparece mesmo sem medida que sirva
        if (perto[0] <= ao_no <= perto[1] and afastado[0] < dist < afastado[1]
                and abs(cos) >= paralela):
            ds.append(float(dist))
    out = {}
    for lado, ds in por_lado.items():
        if len(ds) < minimo:
            out[lado] = (tipica, len(ds))
            continue
        ds = sorted(ds)
        n = len(ds)
        w = ds[n // 2] if n % 2 else (ds[n // 2 - 1] + ds[n // 2]) / 2.0
        if tipica is not None and w < 0.6 * tipica:
            w = tipica
        out[lado] = (w, n)
    return out


def recuo_no_cruzamento(sai, seno, recuo=RECUO_M, passo=0.05, folga=3.0):
    """Quanto o eixo de quem passou a perder o cruzamento recua, medido ao longo dele a partir do nó.

    sai: distância, ao longo do eixo, do nó até o meio-fio da rua que segue;
    seno: seno do ângulo entre o eixo e esse meio-fio (1 = chega em ângulo reto).
    A ponta fica `recuo` depois do meio-fio, medido na perpendicular. Quando a rua chega na
    diagonal, o recuo ao longo do eixo é maior. Anda de `passo` em `passo` (5 cm) e para em
    `sai + folga`. Ex.: meio-fio a 2,42 m e rua chegando a 84,7° dá 2,97 m, e não 2,92."""
    r = sai + recuo
    while (r - sai) * abs(seno) < recuo - 1e-9 and r < sai + folga:
        r += passo
    return round(r, 3)


def cadeia_de_partes(parte, destino, encosta, pode=None):
    """Partes que passam, e em que ordem, para `parte` chegar ao circuito `destino` sem ninguém
    ganhar parte de polígono.

    Caso do Lago Norte (13/12): o usuário manda um estacionamento (parte solta de um A1) para o D1,
    mas ele só encosta numa parte solta de outro D1 (a rua de acesso), e essa rua encosta no D1
    que recebe. Passar o estacionamento direto daria uma parte nova ao D1; passando antes a rua de
    acesso, as duas chegam encostadas.

    parte: (circuito, n) da parte pedida; destino: código do circuito que recebe.
    encosta: {(circuito, n): conjunto de (circuito, n) que ela toca}.
    pode: função (circuito, n) -> bool para as partes do meio do caminho (ex.: só partes soltas do
    mesmo turno e das mesmas varrições do destino). Sem ela, qualquer parte serve.
    Devolve a lista na ordem de passar (a que encosta no destino primeiro, `parte` por último),
    pelo caminho com menos partes; None quando não há caminho."""
    vistos = {parte: None}
    fila = deque([parte])
    while fila:
        p = fila.popleft()
        vizinhas = sorted(encosta.get(p, ()), key=lambda x: (str(x[0]), x[1]))
        if any(q[0] == destino for q in vizinhas):
            ordem = []
            while p is not None:
                ordem.append(p)
                p = vistos[p]
            return ordem
        for q in vizinhas:
            if q in vistos or (pode is not None and not pode(q)):
                continue
            vistos[q] = p
            fila.append(q)
    return None


def largura_media(area, perimetro):
    """Largura média de um furo ou vão: 2 × área ÷ perímetro (uma faixa comprida de largura L dá L)."""
    return 2.0 * area / perimetro if perimetro else 0.0


def fecha_furo(area, perimetro, cobre_antes, entre_vizinhos=False):
    """O que fazer com um lugar sem polígono do turno dentro do plano (buraco da união dos polígonos do turno).

    Caso de 13/12: o acerto dos cruzamentos deixou furos de menos de 1 mm de largura dentro de polígonos, e a
    revisão do arquivo achou outros pequenos e estreitos, de acertos antigos. Cada turno cobre a rua dele, então o
    furo coberto só pelo outro turno também conta.
    area, perimetro: do furo ou vão; cobre_antes: fração dele (0 a 1) que o plano de antes cobria com polígono;
    entre_vizinhos: True quando encosta em dois ou mais polígonos do turno (vão), False quando um só o cerca (furo).
      - grande (1 m² ou mais e 20 cm ou mais de largura média): miolo de quarteirão ou ilha, fica;
      - vão com menos de 2 mm: não se vê e fica dentro da tolerância do ArcGIS (1 mm), fica;
      - furo com menos de 1 mm: sobra de acerto, nunca é ilha, fecha;
      - o resto fecha se o plano de antes cobria 90% ou mais dele (o vão vai para o vizinho com mais divisa com
        ele); senão pode ser ilha (canteiro, poste) e fica.
    Devolve (fecha, motivo)."""
    larg = largura_media(area, perimetro)
    if area >= FURO_AREA_M2 and larg >= FURO_LARGURA_M:
        return False, "grande: miolo de quarteirão ou ilha"
    if entre_vizinhos and larg < VAO_MIN_M:
        return False, "vão de menos de 2 mm: não se vê"
    if not entre_vizinhos and larg < FURO_FIO_M:
        return True, "furo de menos de 1 mm: sobra de acerto"
    if cobre_antes >= FURO_COBRE_ANTES:
        return True, "o plano de antes tinha polígono ali"
    return False, "o plano de antes não tinha polígono ali: pode ser ilha"


def _xy(coords):
    return [(float(p[0]), float(p[1])) for p in coords]


def _ponto_ao_longo(cs, s):
    """Ponto da linha cs a s metros do começo (limitado às pontas)."""
    s = max(s, 0.0)
    for i in range(1, len(cs)):
        seg = math.hypot(cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1])
        if s <= seg:
            t = s / seg if seg else 0.0
            return (cs[i - 1][0] + t * (cs[i][0] - cs[i - 1][0]), cs[i - 1][1] + t * (cs[i][1] - cs[i - 1][1]))
        s -= seg
    return cs[-1]


def _angulo(v, a, b):
    """Ângulo em v entre os lados v→a e v→b, em graus (180 = segue reto, 90 = esquina em L)."""
    u, w = (a[0] - v[0], a[1] - v[1]), (b[0] - v[0], b[1] - v[1])
    nu, nw = math.hypot(*u), math.hypot(*w)
    if nu < 1e-6 or nw < 1e-6:
        return None
    return math.degrees(math.acos(max(-1.0, min(1.0, (u[0] * w[0] + u[1] * w[1]) / (nu * nw)))))


def angulo_no_encontro(a, b, medir=MEDIR_ANGULO_M, encosta=0.05):
    """Ângulo entre dois meios-fios que se encontram ponta com ponta, medido no encontro até o ponto a `medir` m
    em cada linha (ou a outra ponta, se ela for mais curta). a, b: [(x, y)].
    Devolve o ângulo em graus, ou None quando as pontas não se encostam (até `encosta` m)."""
    ca, cb = _xy(a), _xy(b)
    for xa in (ca, ca[::-1]):
        for xb in (cb, cb[::-1]):
            if math.hypot(xa[0][0] - xb[0][0], xa[0][1] - xb[0][1]) <= encosta:
                return _angulo(xa[0], _ponto_ao_longo(xa, medir), _ponto_ao_longo(xb, medir))
    return None


def troca_em_linha_reta(a, b, medir=MEDIR_ANGULO_M, reta=RETA_GRAUS):
    """Meio-fio de dois circuitos que se encontram seguindo reto (160 graus ou mais): troca de circuito no meio da
    rua ou no lado reto de um T, que é erro (a troca só é certa na esquina). Devolve o ângulo, ou None."""
    g = angulo_no_encontro(a, b, medir)
    return g if g is not None and g >= reta else None


def esquina_do_meio_fio(coords, ponta=-1, medir=MEDIR_ANGULO_M, graus=ESQUINA_GRAUS):
    """Vértice da esquina mais perto de uma ponta do meio-fio (ponta 0 = começo, -1 = fim).

    Regra (13/12): quando a troca de circuito cai no lado reto de um T (o meio-fio segue reto e muda de circuito
    onde a rua de frente chega), ela vai para a esquina mais perto. O meio-fio que chega ao T é cortado nesse
    vértice, e o pedaço entre a esquina e o T volta para o circuito que já tinha o meio-fio daquele lado, juntado
    à linha dele (sem nó novo).
    Em cada vértice, o ângulo é medido com `medir` m de cada lado ao longo da linha; esquina = 40 a 150 graus.
    A curva da esquina tem vários vértices que passam, a menos de `medir` m um do outro: fica o de menor ângulo (o
    meio da curva) na primeira curva a partir da ponta.
    Devolve (índice do vértice em coords, ângulo em graus) ou None quando não há esquina."""
    if ponta not in (0, -1):
        raise ValueError("ponta: 0 (começo) ou -1 (fim)")
    cs = _xy(coords)
    if ponta == -1:
        cs = cs[::-1]
    melhor, andado, ultimo = None, 0.0, None
    for i in range(1, len(cs) - 1):
        andado += math.hypot(cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1])
        antes = _ponto_ao_longo(cs[i::-1], medir)               # volta pela linha até a ponta
        depois = _ponto_ao_longo(cs[i:], medir)
        g = _angulo(cs[i], antes, depois)
        if g is not None and graus[0] <= g <= graus[1]:
            if ultimo is not None and andado - ultimo > medir:
                break                                           # já é a esquina seguinte
            ultimo = andado
            if melhor is None or g < melhor[1]:
                melhor = (i, g)
        elif melhor is not None:
            break                                               # passou da primeira curva que é esquina
    if melhor is None:
        return None
    i, g = melhor
    return (len(cs) - 1 - i if ponta == -1 else i), round(g, 1)


def dono_do_pedacinho(vizinhos_ini, vizinhos_fim, dono_antes=None, parte_antes=0.0, fracao=FURO_COBRE_ANTES):
    """Para quem vai o pedacinho de meio-fio de um circuito (menos de 6 m) que ficou no meio do meio-fio de outros,
    com as duas pontas encostando na sarjeta de outro circuito, de qualquer turno. Devolve (circuito, motivo) ou
    (None, motivo).
      - volta para quem tinha esse meio-fio antes, se é um dos vizinhos e tinha 90% dele ou mais: o pedacinho foi
        junto com a rua que trocou de circuito (lado reto do T, começo da rua do vizinho depois da esquina);
      - se ninguém em volta tinha, fica com o vizinho dos dois lados, quando as duas pontas encostam no mesmo e só
        nele. Regra de 14/12: a avenida dupla passou para o vizinho, e 0,88 m do meio-fio do canteiro, em frente à
        rua que ficou, sobrou no meio do meio-fio dele;
      - senão, olhar: o pedacinho fica onde está e vai para o usuário."""
    ini, fim = set(vizinhos_ini or ()), set(vizinhos_fim or ())
    if dono_antes is not None and dono_antes in ini | fim and parte_antes >= fracao:
        return dono_antes, "volta para quem tinha esse meio-fio antes"
    if len(ini) == 1 and ini == fim:
        return next(iter(ini)), "fica com o vizinho dos dois lados (ninguém em volta tinha esse meio-fio)"
    return None, "sem dono claro: olhar"


def rua_cortada_no_no(bracos, medir=MEDIR_ANGULO_M, reta=RETA_GRAUS, junta=MESMA_RUA_M):
    """Rua que segue reta por um nó e troca de circuito nele. bracos = [(circuito, coords saindo do nó)], só da rota
    que varre (a via de passagem fica de fora). Devolve [(circuito_a, circuito_b, graus)].

    Regra (14/12): ao passar ruas de um circuito para outro, a rua que segue reta por um nó fica num circuito só; a
    troca de circuito fica num nó em que as ruas fazem esquina. Senão o meio-fio do lado reto troca de circuito em
    frente à rua que chega (troca_em_linha_reta), e as pontas da ilha, quando há, também. Ex.: a avenida passou até o
    nó da rua que desce, e o trecho de 23 m até a próxima rua ficou no circuito de antes; passaram juntos os dois lados
    da ilha, e a rua de antes passou a terminar na avenida.
    Como conta:
      - braços que saem para o mesmo lado (o ponto a `medir` m a menos de `junta` m) são a mesma rua: ex. a rota do dia
        e a da noite na mesma avenida;
      - só no nó de 2 ou 3 ruas (no meio da rua ou num T). No cruzamento de 4 ou mais, os dois lados do meio-fio têm
        esquina, e a troca ali é certa;
      - corte = um circuito termina no nó de um lado e o outro começa nele do outro lado, seguindo reto. O circuito que
        segue pelos dois lados (o de domingo, o do outro turno) não conta."""
    ruas = []                                   # [ponto a `medir` m, {circuitos}]
    for c, cs in bracos:
        xy = _xy(cs)
        if len(xy) < 2:
            continue
        p = _ponto_ao_longo(xy, medir)
        for r in ruas:
            if math.hypot(r[0][0] - p[0], r[0][1] - p[1]) < junta:
                r[1].add(c)
                break
        else:
            ruas.append([p, {c}, xy[0]])
    if len(ruas) not in (2, 3):
        return []
    out = set()
    for i in range(len(ruas)):
        for j in range(i + 1, len(ruas)):
            (pa, ca, no), (pb, cb, _) = ruas[i], ruas[j]
            g = _angulo(no, pa, pb)
            if g is None or g < reta:
                continue
            for a in ca - cb:
                for b in cb - ca:
                    out.add((min(a, b), max(a, b), round(g, 1)))
    return sorted(out)


def ruas_cortadas(linhas, medir=MEDIR_ANGULO_M, reta=RETA_GRAUS, junta=MESMA_RUA_M, casas=2):
    """Todos os nós da rota em que a rua segue reta e troca de circuito (rua_cortada_no_no). linhas = [(circuito,
    coords)], só a rota que varre. O nó é a ponta das linhas, arredondada a `casas` casas (2 = 1 cm).
    Devolve [(x, y, circuito_a, circuito_b, graus)]."""
    nos = {}
    for c, cs in linhas:
        xy = _xy(cs)
        if len(xy) < 2:
            continue
        for ponta in (xy, xy[::-1]):
            nos.setdefault((round(ponta[0][0], casas), round(ponta[0][1], casas)), []).append((c, ponta))
    out = []
    for (x, y), bracos in sorted(nos.items()):
        if len(bracos) < 2:
            continue
        for a, b, g in rua_cortada_no_no(bracos, medir, reta, junta):
            out.append((x, y, a, b, g))
    return out


def vizinho_da_parte_solta(area, tem_rota, divisas, perimetro, area_max=PARTE_SOLTA_M2, minimo=PARTE_SOLTA_DIVISA):
    """Para quem vai a parte nova do polígono de um circuito, pequena (menos de 50 m²) e sem rota dele: o vizinho com
    mais divisa, se ele tem pelo menos metade da borda dela. divisas = {circuito: metros de divisa}. None = fica.

    Regra (14/12): depois de passar ruas e refazer os cruzamentos, sobra às vezes um pedaço do polígono de quem deu,
    separado do resto e sem rota (ex.: 4,31 m² do canteiro em volta do meio-fio que foi para o vizinho). É uma parte
    nova que ninguém varre: vai para o vizinho que a cerca."""
    if tem_rota or area >= area_max or not divisas:
        return None
    c, d = max(divisas.items(), key=lambda kv: kv[1])
    return c if d >= minimo * perimetro else None


def sobreposicao_nova_entre_turnos(antes, depois, grupos=(), tol=SOBREPOSICAO_TOL_M2):
    """Sobreposição entre turnos (dia x noite, semana x domingo) que é nova depois de uma gravação. antes e depois =
    {(circuito_a, circuito_b): m²}, um par por circuitos de turnos diferentes que se sobrepõem. grupos = [{a, b}, ...]:
    circuitos do mesmo turno que trocaram parte do polígono entre si. Devolve {(lado, vizinho): (m² antes, m² depois)}
    só onde a soma subiu mais que `tol`; o lado que é um grupo vem como texto ("a+b").

    Regra (14/12): quando uma parte do polígono passa de um circuito para outro do mesmo turno, a sobreposição que ela
    tinha com o domingo ou com o outro turno vai junto: o par de quem recebeu com o vizinho aparece, e o de quem deu
    diminui. Não é sobreposição nova. Compara-se com os circuitos do grupo juntos, vizinho por vizinho; nova é a que
    sobe na soma. Ex.: 498 m² de um circuito de domingo sobre quem deu viraram 249 m² sobre cada um dos dois."""
    lado = {}
    for g in grupos:
        nome = "+".join(str(c) for c in sorted(g, key=str))
        for c in g:
            lado[c] = nome

    def somar(pares):
        out = {}
        for (a, b), m2 in pares.items():
            la, lb = lado.get(a, a), lado.get(b, b)
            if la == lb:                        # os dois no mesmo grupo: é do mesmo turno, não entra aqui
                continue
            if (b in lado) != (a in lado):      # o grupo vem primeiro
                k = (la, lb) if a in lado else (lb, la)
            else:                               # senão, em ordem: (a, b) e (b, a) são o mesmo par
                k = (la, lb) if str(la) <= str(lb) else (lb, la)
            out[k] = out.get(k, 0.0) + float(m2 or 0.0)
        return out

    a, d = somar(antes), somar(depois)
    return {k: (round(a.get(k, 0.0), 3), round(v, 3)) for k, v in sorted(d.items(), key=lambda kv: str(kv[0]))
            if v - a.get(k, 0.0) > tol}


def km_fora_do_desenho(extensao, comprimento_m, fator=1.0, tol=KM_DESENHO_TOL_M):
    """Diferença em metros entre o km da sarjeta gravado no campo (extensao_sarjeta × fator = km; o fator sai de
    unidade_km) e o comprimento desenhado, quando passa de `tol`; None quando bate.

    Regra (14/12): o km e o km/mês acompanham o desenho. Quando o usuário passa meio-fio à mão no ArcMap, o campo
    fica com o km de antes (ex.: 47,9 m de meio-fio passados de um circuito para o outro, e os dois com o km velho).
    Recalcular pela geometria, o km/mês na mesma proporção, e os relatórios."""
    if extensao is None or comprimento_m is None:
        return None
    d = float(extensao) * fator * 1000.0 - float(comprimento_m)
    return d if abs(d) > tol else None


_NUMEROS_NO_FIM = re.compile(r"^(.*?\D)\s*(\d+[A-Z]?(?:\s*,\s*\d+[A-Z]?)*)$")


def problemas_texto_endereco(texto):
    """Defeitos de forma no texto do endereçamento da área ou do endereço do ponto (lista vazia = sem defeito).

    Regra (14/12): o endereço de ponto tirado do lote pode vir com o nome cortado ("... SENHORA DE FAT*": o endereço
    do lote é cortado em 50 letras) e com espaços repetidos ("SCS   PJ 13"); o texto do plano antigo, com crase no
    lugar do apóstrofo ("D`ARMAS"); e o mapa dá às vezes o mesmo número com e sem zero ("RUA 05, 6, 06A, 07, 7, 08";
    "BAIRRO BELA VISTA RUA 1; BAIRRO BELA VISTA RUA 01"). O nome cortado é completado pelo setor do lote; dos números
    fica o com zero. Trecho igual repetido não é defeito: pode ser de setores diferentes
    ("ACAMP DFL ...; RUA 2; ACAMP TAMBORIL RUA 1; RUA 2")."""
    t = texto or ""
    if not t.strip():
        return []
    achou = []
    if t != t.strip():
        achou.append("espaço no começo ou no fim")
    if re.search(r"\s{2,}", t.strip()):
        achou.append("espaço repetido")
    if "`" in t:
        achou.append("crase no lugar do apóstrofo")
    if t.rstrip().endswith("*"):
        achou.append("texto cortado (termina em *)")
    visto = {}
    for parte in t.upper().split(";"):
        m = _NUMEROS_NO_FIM.match(parte.strip())
        if not m:
            continue
        prefixo = re.sub(r"\s+", " ", m.group(1)).strip()
        for v in re.split(r"\s*,\s*", m.group(2)):
            k = (prefixo, v.lstrip("0") or "0")
            if visto.setdefault(k, v) != v:
                achou.append(f"o mesmo número com e sem zero ({prefixo} {visto[k]} e {v})")
                break
        else:
            continue
        break
    return achou


# ------------------------------------------------------------------ pontos de apoio
def ligar_pontos_apoio(lugares, areas, raio=APOIO_RAIO_M):
    """Liga cada ponto de apoio aos circuitos novos.

    lugares: [(chave, geometria do ponto)]; a chave junta o que é o mesmo lugar (mesma posição
             e mesmo nome — use chave_lugar).
    areas: {codigo do circuito: geometria da área}.
    Regra: o lugar vai para TODO circuito cuja área fica a até `raio` m; se nenhuma fica, vai
    para o circuito mais perto. Devolve [(chave, codigo, distância)] e, à parte, os lugares
    que ficaram longe (acima do raio)."""
    vistos, out, longe = set(), [], []
    cods = list(areas)
    for chave, p in lugares:
        if chave in vistos:
            continue
        vistos.add(chave)
        dist = sorted((_dist(areas[c], p), c) for c in cods)
        if not dist:
            continue
        alvo = [(d, c) for d, c in dist if d <= raio] or [dist[0]]
        if alvo[0][0] > raio:
            longe.append((chave, alvo[0][1], round(alvo[0][0], 1)))
        out.extend((chave, c, round(d, 1)) for d, c in alvo)
    return out, longe


def chave_lugar(x, y, nome):
    """Mesmo lugar = mesma posição (0,1 m) e mesmo nome (sem diferença de maiúsculas)."""
    return (round(x, 1), round(y, 1), str(nome or "").strip().lower())


def pontos_apoio_por_circuito(entrada, plano, saida, raio=APOIO_RAIO_M,
                              camada_areas="lm_area_circuito_planejado",
                              campo_codigo="codigo_circuito", campo_nome="ESTABELECI",
                              campo_circuito="CIRCUITO"):
    """Arquivo de pontos de apoio para os mapas A4: um registro por circuito novo (regra de
    ligar_pontos_apoio). Mantém os campos de entrada; `campo_circuito` recebe o código novo e
    ganha CIRC_ANT (código antigo) e DIST_M (distância à área). Só lê o plano.
    Devolve dict(lugares, registros, circuitos_com_ponto, circuitos, longe, saida)."""
    from osgeo import ogr
    de = ogr.Open(entrada)
    if de is None:
        raise ValueError(f"Não abriu os pontos de apoio: {entrada}")
    la = de.GetLayer()
    dfn = la.GetLayerDefn()
    nomes = [dfn.GetFieldDefn(i).GetName() for i in range(dfn.GetFieldCount())]
    lug, atr = [], {}
    for f in la:
        g = f.GetGeometryRef()
        if g is None:
            continue
        nome = f.GetField(campo_nome) if campo_nome in nomes else ""
        k = chave_lugar(g.GetX(), g.GetY(), nome)
        if k not in atr:
            atr[k] = (g.Clone(), {c: f.GetField(c) for c in nomes})
            lug.append((k, atr[k][0]))
    dp = ogr.Open(plano, 0)
    if dp is None or dp.GetLayerByName(camada_areas) is None:
        raise ValueError(f"Não achou {camada_areas} em {plano}")
    areas = {}
    for f in dp.GetLayerByName(camada_areas):
        g = f.GetGeometryRef()
        c = f.GetField(campo_codigo)
        if g is None or c is None:
            continue
        g = g.Clone()
        areas[c] = areas[c].Union(g) if c in areas else g
    ligs, longe = ligar_pontos_apoio(lug, areas, raio)
    drv = ogr.GetDriverByName("GPKG" if saida.lower().endswith(".gpkg") else "ESRI Shapefile")
    if os.path.exists(saida):
        drv.DeleteDataSource(saida)
    ds = drv.CreateDataSource(saida)
    opc = [] if saida.lower().endswith(".gpkg") else ["ENCODING=UTF-8"]
    lo = ds.CreateLayer(os.path.splitext(os.path.basename(saida))[0], la.GetSpatialRef(),
                        ogr.wkbPoint, options=opc)
    for i in range(dfn.GetFieldCount()):
        lo.CreateField(dfn.GetFieldDefn(i))
    if campo_circuito not in nomes:
        lo.CreateField(ogr.FieldDefn(campo_circuito, ogr.OFTInteger64))
    for nome, tipo in (("CIRC_ANT", ogr.OFTInteger64), ("DIST_M", ogr.OFTReal)):
        fd = ogr.FieldDefn(nome, tipo)
        if tipo == ogr.OFTReal:
            fd.SetWidth(10)
            fd.SetPrecision(1)
        lo.CreateField(fd)
    por = defaultdict(int)
    for k, c, d in ligs:
        g, at = atr[k]
        f = ogr.Feature(lo.GetLayerDefn())
        f.SetGeometry(g)
        for campo, v in at.items():
            if v is not None:
                f.SetField(campo, v)
        ant = at.get(campo_circuito)
        f.SetField(campo_circuito, int(c))
        try:
            if ant is not None:
                f.SetField("CIRC_ANT", int(ant))
        except (TypeError, ValueError):
            pass
        f.SetField("DIST_M", d)
        lo.CreateFeature(f)
        por[c] += 1
    ds = None
    return dict(lugares=len(lug), registros=len(ligs), circuitos_com_ponto=len(por),
                circuitos=len(areas), longe=longe, saida=saida)


# ------------------------------------------------------------------ listas de duplas
def listas_validas(arquivos, mtime=os.path.getmtime):
    """Versões de uma mesma lista ('X.pdf' e 'X (1).pdf', sem diferença de maiúsculas): vale
    só a mais nova (data do arquivo). Devolve as válidas da mais antiga para a mais nova, para
    a mais nova ser lida por último."""
    grupos = {}
    for a in arquivos:
        base = re.sub(r"\s*\(\d+\)(?=\.[^.]+$)", "", os.path.basename(a).lower())
        if base not in grupos or mtime(a) > mtime(grupos[base]):
            grupos[base] = a
    return sorted(grupos.values(), key=mtime)


def juntar_listas(listas):
    """listas: [(tipo 'pdf'/'xlsx', {VM: dados})], cada uma já da mais antiga para a mais nova.
    O PDF ganha da planilha; entre arquivos do mesmo tipo, vale o lido por último."""
    out, origem = {}, {}
    for prioridade in ("xlsx", "pdf"):
        for tipo, dados in listas:
            if tipo == prioridade:
                for vm, v in dados.items():
                    out[vm] = v
                    origem[vm] = tipo
    return out, origem


def chave_vm(texto):
    """'VM 18', 'vm018', 'VM-18' → 'VM018' (3 algarismos)."""
    m = re.search(r"(\d+)", str(texto or ""))
    return f"VM{int(m.group(1)):03d}" if m else None


def matricula(valor):
    """Matrícula como número: o zero da frente não conta ('0123', 123 e 123.0 são a mesma;
    decisão de 11/12/2026). None se vazia; o texto como está se não for número (ex.: '-' no
    3º varredor sem nome, que na escala aparece como "falta a matrícula")."""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    s = str(valor if valor is not None else "").strip()
    if not s:
        return None
    return int(s) if s.isdigit() else s


def matriculas_repetidas(pessoas):
    """pessoas: [(matrícula, nome)]. {matrícula: [nomes]} das que aparecem com nomes
    diferentes: vão em amarelo na escala, porque a busca do nome (PROCV) acha só o primeiro.
    A mesma pessoa em duas listas (mesma matrícula e mesmo nome) não é erro."""
    nomes = {}
    for m, n in pessoas:
        m, n = matricula(m), str(n or "").strip()
        if isinstance(m, int) and n and n not in nomes.setdefault(m, []):
            nomes[m].append(n)
    return {m: ns for m, ns in nomes.items() if len(ns) > 1}


# Lista de funcionários da escala x lista oficial de equipes (VM, matrícula e nome), decisão de
# 11/12/2026: a mesma pessoa pode estar com o número errado de um dos lados.
CONECTORES_NOME = frozenset({"DE", "DA", "DO", "DOS", "DAS", "E"})
SEMELHANCA_GRAFIA = 0.85    # difflib: daqui para cima, nomes que diferem em letra, acento ou espaço
_FERIAS = re.compile(r"\(?\s*F[ÉE]RIAS[^)]*\)?|/\s*F[ÉE]RIAS", re.I)


def nome_limpo(nome):
    """Nome para comparar: sem "(FÉRIAS)", maiúsculo, sem acento nem pontuação, espaços simples."""
    t = unicodedata.normalize("NFD", _FERIAS.sub(" ", str(nome or "")))
    t = "".join(c for c in t if not unicodedata.combining(c)).upper()
    return " ".join(re.sub(r"[^A-Z ]", " ", t).split())


def _partes_nome(nome):
    return [p for p in nome_limpo(nome).split() if p not in CONECTORES_NOME]


def _mesma_parte(a, b):
    """'SILVA' = 'SILVA'; a inicial 'S' casa com o nome que começa por ela, dos dois lados."""
    return a == b or (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b))


def _abreviado(pa, pb):
    """O nome mais curto cabe no mais longo, na mesma ordem (iniciais valem), com o mesmo
    primeiro nome."""
    curto, longo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
    if not curto or not _mesma_parte(curto[0], longo[0]):
        return False
    j = 0
    for p in curto:
        while j < len(longo) and not _mesma_parte(p, longo[j]):
            j += 1
        if j == len(longo):
            return False
        j += 1
    return True


def comparar_nomes(a, b):
    """'igual' (só acento, pontuação ou "(FÉRIAS)" diferente) | 'abreviado' (menos sobrenomes ou
    iniciais; DE, DA, DOS... não contam) | 'grafia' (letra, acento ou espaço) | 'diferente'.
    'grafia' não prova que é a mesma pessoa: "MARINA" e "MARIANA" também dão 'grafia'."""
    la, lb = nome_limpo(a), nome_limpo(b)
    if la == lb:
        return "igual"
    pa, pb = _partes_nome(a), _partes_nome(b)
    if _abreviado(pa, pb):
        return "abreviado"
    if difflib.SequenceMatcher(None, la, lb).ratio() >= SEMELHANCA_GRAFIA:
        return "grafia"
    ja, jb = "".join(pa), "".join(pb)          # espaço a mais ou a menos ("JOAOPEDRO")
    curto, longo = (ja, jb) if len(ja) <= len(jb) else (jb, ja)
    parecido = difflib.SequenceMatcher(None, curto, longo[:len(curto) + 2]).ratio()
    return "grafia" if curto and parecido >= SEMELHANCA_GRAFIA else "diferente"


def matriculas_vizinhas(a, b):
    """Erro de digitação provável: o mesmo número de algarismos e 1 diferente, ou 2 vizinhos
    trocados ("4512" e "4521"). O zero da frente não conta."""
    a, b = str(matricula(a)), str(matricula(b))
    if len(a) != len(b) or a == b or not (a.isdigit() and b.isdigit()):
        return False
    dif = [i for i in range(len(a)) if a[i] != b[i]]
    return len(dif) == 1 or (len(dif) == 2 and dif[1] == dif[0] + 1
                             and a[dif[0]] == b[dif[1]] and a[dif[1]] == b[dif[0]])


def _por_matricula(lista):
    d = defaultdict(list)
    for x in lista:
        d[matricula(x.get("matricula"))].append(x)
    return d


def _tem_nome(pessoas, nome):
    """Alguém da lista tem nome compatível (comparar_nomes não dá 'diferente')."""
    return any(comparar_nomes(x.get("nome"), nome) != "diferente" for x in pessoas or ())


def matriculas_trocadas(oficial, planilha):
    """A mesma pessoa com matrícula diferente na lista oficial de equipes e na lista de
    funcionários da escala (decisão de 11/12/2026). oficial, planilha: [{"matricula", "nome",
    "vm"}], vm pode faltar. Devolve [(pessoa da oficial, linha da planilha)] quando:
      - a planilha não tem a pessoa com o número da oficial (com nome compatível);
      - o nome da oficial tem nome e sobrenome;
      - o VM é o mesmo e o nome não é 'diferente' (comparar_nomes); sem VM para amarrar (reserva,
        substituto), só com nome igual ou abreviado e matrículas vizinhas;
      - o número da planilha não é de outra pessoa com esse nome na oficial (aí ele está certo).
    Nome parecido sozinho não basta: duas pessoas podem ter nomes que diferem numa letra. Aqui
    só se aponta; quem cuida da lista decide qual número vale."""
    na_oficial, na_planilha = _por_matricula(oficial), _por_matricula(planilha)
    linhas = [(f, matricula(f.get("matricula")), chave_vm(f.get("vm"))) for f in planilha]
    pares = []
    for p in oficial:
        mp, vp, nome = matricula(p.get("matricula")), chave_vm(p.get("vm")), p.get("nome")
        if not isinstance(mp, int) or len(_partes_nome(nome)) < 2 \
                or _tem_nome(na_planilha.get(mp), nome):
            continue
        aceita = ("igual", "abreviado", "grafia") if vp else ("igual", "abreviado")
        for f, mf, vf in linhas:
            amarra = (vf == vp) if vp else matriculas_vizinhas(mp, mf)
            if not isinstance(mf, int) or mf == mp or not amarra:
                continue
            if comparar_nomes(nome, f.get("nome")) in aceita \
                    and not _tem_nome(na_oficial.get(mf), f.get("nome")):
                pares.append((p, f))
    return pares


# Lista de funcionários editada pelo usuário (decisão de 14/12/2026): ele troca ou apaga a
# matrícula de alguém, ou digita a pessoa de novo no fim com o número certo, sem avisar. A escala
# acompanha; ao refazer a lista, as listas antigas não trazem o número velho de volta.
CAMPOS_DA_LINHA_VELHA = ("turno", "vm", "monitor", "trecho")


def _numeros_por_nome(lista):
    """{nome_limpo: {matrículas}}; None = linha sem matrícula."""
    d = defaultdict(set)
    for x in lista:
        k = nome_limpo(x.get("nome"))
        if k:
            d[k].add(matricula(x.get("matricula")))
    return d


def _donos(lista, m, menos=""):
    """Nomes da lista com a matrícula m, tirando a pessoa 'menos' (nome_limpo)."""
    return [x.get("nome") for x in lista
            if matricula(x.get("matricula")) == m and nome_limpo(x.get("nome")) != menos]


def _pessoa_da_linha(linha, quem):
    """A pessoa da lista de antes a que a linha da escala se refere: a única com o número ou, com o
    número repetido, a única do VM da linha. None se não der para saber."""
    if len(quem) > 1:
        vm = chave_vm(linha.get("vm"))
        quem = [x for x in quem if vm and chave_vm(x.get("vm")) == vm]
    return quem[0] if len(quem) == 1 else None


def _ja_acertada(linha, pessoa, donos_novos):
    """A linha já é de quem ficou com o número: o VM da linha é o desse novo dono (um só) e não o
    da pessoa de antes."""
    vm = chave_vm(linha.get("vm"))
    return bool(vm) and vm != chave_vm(pessoa.get("vm")) and len(donos_novos) == 1 \
        and chave_vm(donos_novos[0].get("vm")) == vm


def _mudanca(linha, de, para, situacao, pessoa, nota):
    return dict(linha=linha, de=de, para=para, situacao=situacao, pessoa=pessoa, nota=nota)


def acompanhar_matriculas(antes, depois, escala):
    """A escala acompanha a lista de funcionários que o usuário editou (decisão de 14/12/2026).

    antes, depois: a lista antes e depois da edição, [{"matricula", "nome", "vm" (pode faltar)}];
    escala: as linhas de pessoa da escala, [{"matricula", "vm" (pode faltar), ...}].
    Cada linha da escala aponta, pelo número, para uma pessoa da lista de antes; a mesma pessoa
    (nome_limpo: acento, caixa, pontuação e "(FÉRIAS)" não contam) é procurada na lista de depois:
      - número trocado → a linha fica com o número novo ('trocada');
      - a pessoa digitada de novo com o número novo, com a linha velha ainda na lista → vale o
        número que não estava na lista de antes ('trocada');
      - número apagado (a pessoa ficou sem número) → a linha fica vazia, "falta a matrícula"
        ('apagada'), com uma nota de quem ficou com o número, se alguém ficou;
      - número de duas pessoas na lista de antes (repetido) → decide o VM da linha; sem VM que
        decida, ou com homônimos, a linha fica como está e vai para o usuário ('ambigua');
      - número igual, ou pessoa que saiu da lista (a escala já avisa) → a linha fica como está;
      - a linha que o usuário já acertou à mão (o número dela ficou com outra pessoa, do VM da
        linha) → fica como está.
    A escala entra com os números que tinha antes da edição da lista. Devolve [{linha, de, para,
    situacao, pessoa, nota}] só das linhas que mudam ou precisam do usuário. Não muda nada no
    lugar."""
    por_numero = _por_matricula(antes)
    velhos, novos = _numeros_por_nome(antes), _numeros_por_nome(depois)

    def mudou(x):
        k = nome_limpo(x.get("nome"))
        return novos.get(k) != velhos.get(k)
    out = []
    for linha in escala:
        m = matricula(linha.get("matricula"))
        if not isinstance(m, int) or m not in por_numero:
            continue
        p = _pessoa_da_linha(linha, por_numero[m])
        if p is None:
            if any(mudou(x) for x in por_numero[m]):
                out.append(_mudanca(linha, m, m, "ambigua", None,
                                    f"a {m} é de mais de uma pessoa na lista: confira de quem é a linha"))
            continue
        k, nome = nome_limpo(p.get("nome")), p.get("nome")
        if _ja_acertada(linha, p, [x for x in depois if matricula(x.get("matricula")) == m
                                   and nome_limpo(x.get("nome")) != k]):
            continue
        de_antes, de_depois = velhos.get(k, set()), novos.get(k)
        if not de_depois or de_depois == de_antes:
            continue
        ganhou = {n for n in de_depois - de_antes if isinstance(n, int)}
        if len(de_antes) > 1 or len(ganhou) > 1:
            out.append(_mudanca(linha, m, m, "ambigua", nome,
                                f"{nome}: mais de um número na lista; confira qual vale"))
        elif ganhou:
            para = ganhou.pop()
            outros = _donos(depois, para, menos=k)
            nota = f"a {para} também está com {', '.join(outros)} na lista" if outros else None
            out.append(_mudanca(linha, m, para, "trocada", nome, nota))
        elif m not in de_depois and None in de_depois:
            donos = _donos(depois, m, menos=k)
            nota = f"{nome}: sem matrícula na lista de funcionários" + (
                f" (a {m} ficou com {', '.join(donos)})" if donos else "")
            out.append(_mudanca(linha, m, None, "apagada", nome, nota))
    return out


def linhas_velhas_repetidas(antes, depois, campos=CAMPOS_DA_LINHA_VELHA):
    """A pessoa digitada de novo com o número novo e a linha velha ainda na lista (decisão de
    14/12/2026). antes, depois: [{"matricula", "nome", ...}]. Devolve [(linha velha, linha nova,
    {campo: valor})]: a velha sai (é a mesma pessoa com o número antigo); a nova, que é do
    usuário, fica como ele digitou e só os campos vazios dela são completados com os da velha.
    A lista de origem não vem: a linha nova foi digitada, não veio de lista. Com homônimos (dois
    números para o mesmo nome antes), não se mexe."""
    velhos = _numeros_por_nome(antes)
    por_nome = defaultdict(list)
    for x in depois:
        if isinstance(matricula(x.get("matricula")), int) and nome_limpo(x.get("nome")):
            por_nome[nome_limpo(x.get("nome"))].append(x)
    out = []
    for k, xs in por_nome.items():
        de_antes = velhos.get(k, set())
        velhas = [x for x in xs if matricula(x.get("matricula")) in de_antes]
        novas = [x for x in xs if matricula(x.get("matricula")) not in de_antes]
        if len(de_antes) != 1 or len(novas) != 1 or not velhas:
            continue
        nova = novas[0]
        for v in velhas:
            completa = {c: v.get(c) for c in campos
                        if not str(nova.get(c) or "").strip() and str(v.get(c) or "").strip()}
            out.append((v, nova, completa))
    return out


def quem_entra_das_listas(aba, listas):
    """Ao refazer a lista de funcionários (decisão de 14/12/2026): as linhas da aba ficam como
    estão, inclusive as sem matrícula (o usuário apagou o número ou ainda não sabe); das listas
    (PDFs e planilhas de duplas) entram só as pessoas novas. aba, listas: [{"matricula", "nome",
    ...}]. Não entram:
      - quem já está na aba com o mesmo número e o mesmo nome (nome_limpo);
      - o número que já está na aba, se as listas dão um nome só para ele (o nome foi corrigido à
        mão na aba). Sem número não conta: linha sem matrícula não acha ninguém pelo número;
      - quem está na aba com outro número ou sem número: o usuário trocou ou apagou o número, e a
        lista antiga traria o velho de volta. Um homônimo que só está nas listas também fica de
        fora; por isso esses voltam à parte, para quem cuida da lista conferir.
    Devolve (entram, nao_voltam): [pessoa da lista], [(pessoa da lista, números dela na aba)]."""
    tem = {(matricula(x.get("matricula")), nome_limpo(x.get("nome"))) for x in aba}
    na_aba = {matricula(x.get("matricula")) for x in aba} - {None}
    nomes_lista = defaultdict(set)
    for p in listas:
        nomes_lista[matricula(p.get("matricula"))].add(nome_limpo(p.get("nome")))
    numeros = _numeros_por_nome(aba)
    entram, nao_voltam = [], []
    for p in listas:
        m, k = matricula(p.get("matricula")), nome_limpo(p.get("nome"))
        if (m, k) in tem or (m in na_aba and len(nomes_lista[m]) == 1):
            continue
        if k and numeros.get(k, set()) - {m}:
            nao_voltam.append((p, sorted(numeros[k], key=str)))
            continue
        entram.append(p)
        tem.add((m, k))
    return entram, nao_voltam


def _vm_da_lista(texto):
    """VM escrito na lista de funcionários ('VM 45', 'VM045', 'vm 45' → 'VM045'); RESERVA, vazio e
    número sem "VM" não são VM (None)."""
    return chave_vm(texto) if "VM" in str(texto or "").upper() else None


def vms_das_equipes(equipes, lista):
    """VM de cada equipe da escala nominal: segue a dupla (decisão de 14/12/2026).

    equipes: [{"equipe", "matriculas": [...]}], na ordem da escala (de cima para baixo);
    lista: a lista de funcionários, na ordem da aba: [{"matricula", "vm", "vm_novo" (True na linha
           de VM novo, que entrou sem a dupla)}].
    - o VM da equipe é o da 1ª pessoa dela que tem VM na lista (vale a 1ª linha da matrícula);
      RESERVA, matrícula vazia ou fora da lista passam a vez; "VM115" = "VM 115";
    - equipe sem ninguém com VM recebe, de cima para baixo, os VMs novos que nenhuma dupla da
      escala usa (cada VM novo uma vez, mesmo escrito em duas linhas); acabaram, fica sem VM;
    - na planilha é fórmula: quando a dupla de um VM novo chega a uma equipe, o VM vai com ela e
      as outras equipes sem VM se ajustam sozinhas.
    Devolve ({equipe: VM ou None}, {VM novo: equipe que recebe}, [VMs que duas equipes têm pela
    dupla: a dupla foi separada, vai para o amarelo])."""
    vm_mat = {}
    for x in lista:
        m = matricula(x.get("matricula"))
        if isinstance(m, int):
            vm_mat.setdefault(m, _vm_da_lista(x.get("vm")))
    dupla = {}
    for e in equipes:
        vms = (vm_mat.get(matricula(m)) for m in e.get("matriculas") or ())
        dupla[e["equipe"]] = next((v for v in vms if v), None)
    usados = Counter(v for v in dupla.values() if v)
    livres = []
    for x in lista:
        v = _vm_da_lista(x.get("vm"))
        if x.get("vm_novo") and v and v not in usados and v not in livres:
            livres.append(v)
    vm, recebe = dict(dupla), {}
    for eq, v in zip([eq for eq, v in dupla.items() if not v], livres):
        vm[eq], recebe[v] = v, eq
    return vm, recebe, sorted(v for v, n in usados.items() if n > 1)


def observacao_com_notas(gerada, antes, do_gerador):
    """Observação refeita sem perder a nota à mão (decisão de 14/12/2026): o texto novo do gerador
    e, embaixo, as linhas que já estavam na célula e que o gerador não escreve. do_gerador: os
    começos dos textos do gerador (linha que começa assim é dele e é refeita, mesmo que tenha
    mudado)."""
    notas = [linha for linha in str(antes or "").split("\n")
             if linha.strip() and linha != gerada and not linha.startswith(tuple(do_gerador))]
    return "\n".join(([gerada] if gerada else []) + notas)


def _turno(t):
    s = str(t or "").strip().lower()
    if not s:
        return None
    return "Noturno" if s.startswith(("not", "noi")) else "Diurno"


def corrigir_turnos(distribuicao, listas, circuitos):
    """Turno da lista de duplas contra a planilha de distribuição (decisão de 11/12/2026).

    distribuicao: {chave (VM): {"turno", "circuitos": [códigos]}} — quem faz o quê hoje;
    listas: {chave: turno} — o turno na lista mais nova (PDF ou planilha; listas_validas e
            juntar_listas);
    circuitos: {código: {"ra", "turno"}} — os circuitos de hoje.
    Quando os turnos diferem, vale o da lista. Fica com o circuito do turno da lista, na mesma
    RA, que ninguém faz na distribuição, se houver um só; senão, fica sem circuito de hoje (o
    planejamento decide). Aceita 'Dia'/'Noite' e 'Diurno'/'Noturno'. Muda 'distribuicao' no
    lugar e devolve [{chave, de, para, antes, circuito (o novo ou None), livres}]."""
    feitos = {c for d in distribuicao.values() for c in d.get("circuitos") or ()}
    out = []
    for k in sorted(distribuicao, key=str):
        d = distribuicao[k]
        de, para = _turno(d.get("turno")), _turno(listas.get(k))
        if not de or not para or de == para:
            continue
        antes = sorted(d.get("circuitos") or (), key=str)
        ras = {circuitos[c].get("ra") for c in antes if c in circuitos}
        livres = sorted((c for c, p in circuitos.items() if p.get("ra") in ras
                         and _turno(p.get("turno")) == para and c not in feitos), key=str)
        novo = livres[0] if len(livres) == 1 else None
        d["turno"] = para
        d["circuitos"] = [novo] if novo is not None else []
        if novo is not None:
            feitos.add(novo)
        out.append(dict(chave=k, de=de, para=para, antes=antes, circuito=novo,
                        livres=len(livres)))
    return out


# ------------------------------------------------------------------ regras de 14 a 21/12/2026
# Rota (planejado): linhas de no máximo 70 m, linhas curtas e linha dupla
def partes_iguais(comprimento, maximo=LINHA_MAX_M):
    """Em quantas partes iguais dividir uma linha da rota para nenhuma passar do máximo do
    método (70 m; decisão de 16/12/2026). Devolve (n, comprimento de cada parte)."""
    n = max(1, int(math.ceil(comprimento / float(maximo) - 1e-9)))
    return n, comprimento / n


def linha_curta(comprimento, pontas, curta=LINHA_CURTA_M, ajuste=AJUSTE_NO_M):
    """O que fazer com uma linha da rota com menos de 5 m (decisão de 16/12/2026).

    pontas = as 2 pontas da linha, cada uma um dict:
      "mesmo": linhas do mesmo circuito que chegam nela; "outro": linhas de outro circuito;
      "meio": a ponta encosta no meio de outra linha (T); "ponto": tem ponto de início/fim;
      "vizinha_m": comprimento da linha do mesmo circuito que continua nela (quando é uma só).
    Devolve None (5 m ou mais) ou {"acao", "motivo"[, "ponta"]}:
      - solta, sem ligação nenhuma: "apagar";
      - ligação com outro circuito (uma ponta só encosta em outro circuito): "apagar", junto com
        a cadeia de linhas curtas;
      - ligada a uma linha do mesmo circuito: "juntar" com ela, primeiro com a vizinha de 5 m ou
        mais, e nunca na ponta que tem ponto de início/fim ("ponta" = 0 ou 1);
      - entre duas junções a menos de 1 m: "ajustar" (as ruas se encontram no mesmo nó);
      - entre junções a metros, saindo de uma junção com a outra ponta solta ou com a ponta no
        meio de outra linha: "fica"."""
    if comprimento >= curta:
        return None
    P = [dict(mesmo=int(p.get("mesmo") or 0), outro=int(p.get("outro") or 0),
              meio=bool(p.get("meio")), ponto=bool(p.get("ponto")),
              vizinha_m=float(p.get("vizinha_m") or 0.0)) for p in pontas]
    if any(p["meio"] for p in P):
        return {"acao": "fica", "motivo": "ponta no meio de outra linha"}
    if any(p["mesmo"] == 0 and p["outro"] > 0 for p in P):
        return {"acao": "apagar", "motivo": "liga a outro circuito (apaga com a cadeia)"}
    if all(p["mesmo"] == 0 and p["outro"] == 0 for p in P):
        return {"acao": "apagar", "motivo": "solta, sem ligação"}
    juntas = [i for i, p in enumerate(P) if p["mesmo"] == 1 and not p["ponto"]]
    if juntas:
        i = max(juntas, key=lambda k: (P[k]["vizinha_m"] >= curta, P[k]["vizinha_m"], -k))
        return {"acao": "juntar", "ponta": i, "motivo": "ligada a uma linha do mesmo circuito"}
    if all(p["mesmo"] >= 2 for p in P):
        if comprimento < ajuste:
            return {"acao": "ajustar", "motivo": "entre duas junções a centímetros"}
        return {"acao": "fica", "motivo": "entre duas junções a metros"}
    return {"acao": "fica", "motivo": "sai de uma junção ou só junta na ponta do ponto"}


def _mais_perto(p, cs):
    """(distância, t, direção) do ponto p até a linha cs: t = posição ao longo do segmento mais
    perto (0 ou 1 = na ponta da linha) e direção = (dx, dy) desse segmento."""
    melhor = None
    n = len(cs)
    for i in range(1, n):
        (ax, ay), (bx, by) = cs[i - 1], cs[i]
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if not L2 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
        d = math.hypot(ax + t * dx - p[0], ay + t * dy - p[1])
        na_ponta = (i == 1 and t <= 1e-9) or (i == n - 1 and t >= 1 - 1e-9)
        if melhor is None or d < melhor[0]:
            melhor = (d, na_ponta, (dx, dy))
    return melhor


def _comprimento_cs(cs):
    return sum(math.hypot(cs[i][0] - cs[i - 1][0], cs[i][1] - cs[i - 1][1]) for i in range(1, len(cs)))


def linha_dupla(a, b, lim=None):
    """Duas linhas da rota do MESMO circuito lado a lado na mesma rua (decisão de 14/12/2026).
    No plano de antes cada meio-fio da rua era de um circuito, com a sua linha; quando os dois
    ficam no mesmo circuito, a rua fica com duas linhas, e o certo é uma só, interligada.

    Critério (LINHA_DUPLA): paralelas (até 10 graus), a até 3,5 m, lado a lado por 8 m ou por
    80% da menor, com a separação quase constante (até 1 m entre 10% e 90% das amostras, a cada
    1 m da menor). Só conta a amostra cujo ponto mais perto fica no meio da outra linha (linhas
    que só se encostam na ponta não são dupla). Não entram duas ruas que se juntam em ângulo
    fechado nem as duas pistas de rua com canteiro (mais de 3,5 m). Linhas uma em cima da outra
    são trecho repetido (outra regra).
    a, b = listas de (x, y). Devolve None ou {"lado_a_lado_m", "separacao_m"}."""
    lim = dict(LINHA_DUPLA, **(lim or {}))
    a, b = _xy(a), _xy(b)
    la, lb = _comprimento_cs(a), _comprimento_cs(b)
    curta, longa, lc = (a, b, la) if la <= lb else (b, a, lb)
    if lc <= 0:
        return None
    n = max(1, int(lc // lim["passo_m"]))
    cos_max = math.cos(math.radians(lim["graus"]))
    ds = []
    for k in range(n + 1):
        s = min(lc, k * lim["passo_m"] + (lc - n * lim["passo_m"]) / 2.0)
        p = _ponto_ao_longo(curta, s)
        q = _ponto_ao_longo(curta, min(lc, s + 0.5))
        r = _ponto_ao_longo(curta, max(0.0, s - 0.5))
        u = (q[0] - r[0], q[1] - r[1])
        d, na_ponta, v = _mais_perto(p, longa)
        nu, nv = math.hypot(*u), math.hypot(*v)
        if na_ponta or not nu or not nv or d > lim["distancia_m"]:
            continue
        if abs(u[0] * v[0] + u[1] * v[1]) / (nu * nv) < cos_max:
            continue
        ds.append(d)
    lado = len(ds) * lim["passo_m"]
    if not ds or (lado < lim["lado_a_lado_m"] and lado < lim["fracao"] * lc):
        return None
    ds.sort()
    p10, p90 = ds[int(0.1 * (len(ds) - 1))], ds[int(round(0.9 * (len(ds) - 1)))]
    if p90 - p10 > lim["variacao_m"] or ds[len(ds) // 2] < 0.1:
        return None
    return {"lado_a_lado_m": lado, "separacao_m": ds[len(ds) // 2]}


# Pontos de início e fim
def afastar_ponto_da_borda(distancia_borda, recuo_m, minimo=PONTO_BORDA_M,
                           recuo_max=RECUO_PONTO_MAX_M, disco=DISCO_PONTO_M):
    """Como deixar o ponto de início/fim a 1 m ou mais da borda do polígono (15/12/2026).
    recuo_m = quanto a ponta da linha teria de recuar, junto com o ponto, para ficar a `minimo`
    da borda. Devolve None (já está), ("recuar", metros) — a linha termina no ponto, recuada —
    ou ("disco", raio): a linha corre junto da divisa e o recuo passaria de 2 m, então a divisa
    acompanha o ponto, com um disco de 1,05 m tirado do vizinho do mesmo turno (sem chegar na
    rota, no meio-fio nem nos pontos dele)."""
    if distancia_borda >= minimo - 1e-9:
        return None
    if recuo_m <= recuo_max + 1e-9:
        return ("recuar", recuo_m)
    return ("disco", disco)


def ponta_para_o_ponto(lugar, pontas, minimo=PONTO_BORDA_M, ocupadas=()):
    """Para onde vai o ponto de início/fim que ficou sem linha (o usuário apagou a rota onde
    ele estava; 14 e 16/12/2026): a ponta mais perto do lugar de antes, entre as pontas da rota
    do próprio circuito (nó do circuito aceito) a `minimo` ou mais da borda e que não são a do
    outro ponto do circuito (`ocupadas`). Vai com a coordenada exata da ponta.
    pontas = [(x, y, distância da borda)]. None = nenhuma serve."""
    ocup = {(round(x, 3), round(y, 3)) for x, y in ocupadas}
    ok = [(math.hypot(x - lugar[0], y - lugar[1]), (x, y)) for x, y, d in pontas
          if d >= minimo - 1e-9 and (round(x, 3), round(y, 3)) not in ocup]
    return min(ok)[1] if ok else None


def inicio_fim_pelas_pontas(pontas):
    """Pontos do planejado gerado do meio-fio (16/12/2026): circuito mais comprido de norte a
    sul, INÍCIO na ponta mais ao norte e FIM na mais ao sul; mais comprido de oeste a leste,
    INÍCIO a oeste e FIM a leste. pontas = [(x, y)] em coordenadas planas (y cresce para o
    norte). Devolve (início, fim)."""
    pontas = _xy(pontas)
    xs, ys = [p[0] for p in pontas], [p[1] for p in pontas]
    if max(ys) - min(ys) >= max(xs) - min(xs):
        return (max(pontas, key=lambda p: (p[1], -p[0])), min(pontas, key=lambda p: (p[1], -p[0])))
    return (min(pontas, key=lambda p: (p[0], -p[1])), max(pontas, key=lambda p: (p[0], p[1])))


# Polígonos: sobreposição do mesmo turno e troca de ruas
def dono_da_sobreposicao(a, b, ponta=PONTA_ESQUINA_M):
    """Para quem vai a sobreposição de polígono entre dois circuitos do MESMO turno (14 e
    15/12/2026). a, b = {"meio_fio_m": metros de meio-fio do circuito dentro da peça, "rota":
    rota ou ponto do circuito dentro da peça}. A ponta de esquina do meio-fio (até 25 cm) não
    conta. Devolve:
      "a"/"b": fica com quem tem meio-fio na peça (sem meio-fio de ninguém, com quem tem rota);
      "excecao": meio-fio nos dois (o usuário marca a exceção na topologia; o script não decide);
      "dividir": a rota ou o ponto do outro também está na peça e impede passar tudo: divide no
                 meio do caminho entre as rotas (a faixa em volta de cada rota e de cada ponto
                 fica com o dono);
      None: nenhum dos dois tem meio-fio nem rota na peça (fica com o vizinho pela divisa).
    Dia x noite e tesourinha (dois níveis) são do desenho e não passam por aqui."""
    ma, mb = float(a.get("meio_fio_m") or 0) > ponta, float(b.get("meio_fio_m") or 0) > ponta
    ra, rb = bool(a.get("rota")), bool(b.get("rota"))
    if ma and mb:
        return "excecao"
    if ma:
        return "dividir" if rb else "a"
    if mb:
        return "dividir" if ra else "b"
    if ra and rb:
        return "dividir"
    return "a" if ra else "b" if rb else None


def mudou_fora_da_troca(antes, depois, mexidos):
    """Troca de ruas entre circuitos do mesmo dia, ou circuito novo feito com ruas dos outros
    (15/12/2026): os circuitos que não estão na troca não mudam em nenhuma camada, nem por fiapo
    nem por acerto de ponto. antes/depois = {(camada, circuito): assinatura (geometria e
    campos)}. Devolve os circuitos de fora da troca que mudaram (ordenados)."""
    mex = set(mexidos)
    chaves = set(antes) | set(depois)
    return sorted({c for cam, c in chaves if c not in mex and antes.get((cam, c)) != depois.get((cam, c))},
                  key=str)


# Pontos de apoio dos mapas A4: um por circuito
def um_ponto_por_circuito(candidatos, dist_max=APOIO_MAX_M):
    """Ponto de apoio de cada mapa A4 (15/12/2026): cada circuito fica com UM lugar, o mais
    perto da área dele (dentro da área conta 0 m; no empate, o mais perto da rota), entre os
    que aparecem no mapa do circuito (dentro do quadro da página, a 5 mm ou mais da beirada) e
    ficam a até 300 m da área. Sem lugar assim, o circuito fica sem ponto.
    candidatos = {circuito: [{"lugar", "dist_area", "dist_rota", "no_mapa"}]}.
    Devolve {circuito: lugar ou None}."""
    out = {}
    for c, L in candidatos.items():
        ok = [x for x in L if x.get("no_mapa", True) and float(x["dist_area"]) <= dist_max + 1e-9]
        out[c] = min(ok, key=lambda x: (float(x["dist_area"]), float(x.get("dist_rota") or 0.0),
                                        str(x["lugar"])))["lugar"] if ok else None
    return out


def registros_de_apoio(escolha, registros):
    """Registros do arquivo de pontos de apoio depois da escolha (15/12/2026). Um lugar pode
    servir a vários circuitos: usa primeiro os registros que o lugar já tinha (repetidos); se
    faltar, faz uma cópia (mesma posição e campos). O registro que nenhum circuito usa fica com
    circuito 0 (não aparece em nenhum mapa); nada é apagado. Os pontos não saem do lugar.
    escolha = {circuito: lugar ou None}; registros = {lugar: [id do registro, ...]}.
    Devolve ({id: circuito ou 0}, [(lugar, circuito) de cada cópia nova])."""
    por_lugar = defaultdict(list)
    for c in sorted(escolha, key=str):
        if escolha[c] is not None:
            por_lugar[escolha[c]].append(c)
    atrib, copias = {}, []
    for lugar, ids in registros.items():
        cs = por_lugar.get(lugar, [])
        for i, rid in enumerate(ids):
            atrib[rid] = cs[i] if i < len(cs) else 0
        copias += [(lugar, c) for c in cs[len(ids):]]
    for lugar, cs in por_lugar.items():
        if lugar not in registros:
            copias += [(lugar, c) for c in cs]
    return atrib, copias


# Modo KM_AREA (áreas de atuação, sem circuitos fixos)
def varredores_justos(km_semana, media=MEDIA_ALVO_KM_VARREDOR, dias=DIAS_POR_DUPLA):
    """Quantidade justa de varredores de uma área de atuação: km de sarjeta por semana dentro
    da área ÷ (média-alvo × dias de trabalho) — no padrão, ÷ (2,88 × 5) (17/12/2026)."""
    return km_semana / float(media * dias)


def repartir_varredores(km_semana, total=None, media=MEDIA_ALVO_KM_VARREDOR,
                        dias=DIAS_POR_DUPLA, teto=TETO_KM_VARREDOR):
    """Varredores inteiros de cada área de atuação (modo KM_AREA; 17, 18 e 21/12/2026).
    km_semana = {área: km de sarjeta por semana dentro do polígono da área}.
      - a conta de cada área é varredores_justos(); o total da RA é a soma arredondada, ou o
        total que o usuário decidir (`total`);
      - o total é repartido pelos maiores restos;
      - depois, toda área fica com pelo menos 1 varredor e nenhuma acima do teto: a que passa
        ganha 1, tirado da que fica com menos carga sem passar do teto.
    Cada área fica entre o mínimo para não passar do teto e a conta arredondada para cima.
    ValueError se o total não cabe no teto (o texto diz o mínimo): aí o usuário decide passar
    quadras de uma área para outra ou mudar o total. Devolve {área: varredores}."""
    conta = {a: varredores_justos(k, media, dias) for a, k in km_semana.items()}
    if total is None:
        total = int(math.floor(sum(conta.values()) + 0.5))
    minimo = {a: max(1, int(math.ceil(k / (teto * dias) - 1e-9))) for a, k in km_semana.items()}
    if sum(minimo.values()) > total:
        raise ValueError(f"{total} varredores não cabem no teto de {teto:.2f} km por varredor: o "
                         f"mínimo é {sum(minimo.values())}".replace(".", ","))
    n = {a: int(math.floor(c)) for a, c in conta.items()}
    sobra = total - sum(n.values())
    ordem = sorted(conta, key=lambda a: (-(conta[a] - n[a]), str(a)))
    for a in ordem[:max(0, sobra)]:
        n[a] += 1
    for a in reversed(ordem[len(ordem) + min(0, sobra):] if sobra < 0 else []):
        n[a] -= 1

    def carga(a, k):
        return km_semana[a] / (k * dias) if k > 0 else float("inf")
    while True:
        falta = [a for a in n if n[a] < minimo[a]]
        if not falta:
            return n
        a = max(falta, key=lambda x: (carga(x, n[x]), str(x)))
        doa = [b for b in n if b != a and n[b] - 1 >= minimo[b]]
        b = min(doa, key=lambda x: (carga(x, n[x] - 1), str(x)))
        n[b] -= 1
        n[a] += 1


def faixa_de_varredores(km_semana, media=MEDIA_ALVO_KM_VARREDOR, teto=TETO_KM_VARREDOR,
                        dias=DIAS_POR_DUPLA):
    """Conferência do modo KM_AREA (21/12/2026): cada área fica entre o mínimo para não passar
    do teto e a conta arredondada para cima (e com pelo menos 1). Devolve (mínimo, máximo)."""
    minimo = max(1, int(math.ceil(km_semana / float(teto * dias) - 1e-9)))
    return minimo, max(minimo, int(math.ceil(varredores_justos(km_semana, media, dias) - 1e-9)))


def celula_que_basta(celulas, km_area, varredores, teto=TETO_KM_VARREDOR, dias=DIAS_POR_DUPLA,
                     folga=AREA_AJUSTE_FOLGA_KM):
    """Ajuste de uma área de atuação acima do teto (21/12/2026): passa ao vizinho a MENOR célula
    de quadra da divisa que já basta para a área caber no teto com `varredores`, com folga de
    0,1 km por semana. celulas = [(id, km por semana da célula)] da divisa com o vizinho.
    Devolve o id, ou None se a área já cabe; ValueError se nenhuma célula sozinha basta."""
    passa = km_area - varredores * teto * dias
    if passa <= 1e-9:
        return None
    ok = [(float(k), str(i), i) for i, k in celulas if float(k) >= passa + folga - 1e-9]
    if not ok:
        raise ValueError(f"nenhuma quadra da divisa sozinha tira {passa + folga:.2f} km por "
                         "semana".replace(".", ","))
    return min(ok)[2]


def lado_da_quadra(partes):
    """Corte desenhado pelo usuário entre duas áreas (21/12/2026): a divisa vai para o eixo da
    rua mais perto da linha e cada quadra vai INTEIRA para o lado da linha onde está a maior
    parte dela. partes = {lado: área da quadra daquele lado}. Devolve o lado."""
    return max(sorted(partes, key=str), key=lambda k: float(partes[k]))


def pontos_do_corte(linha, lado_m=None, passo_m=None):
    """Pontos da conferência de um corte desenhado (21/12/2026): a cada 10 m ao longo da linha,
    um ponto a 40 m de cada lado (perpendicular). linha = [(x, y)].
    Devolve [(ponto à esquerda, ponto à direita)] no sentido do desenho."""
    lado_m = AREA_CORTE["lado_m"] if lado_m is None else lado_m
    passo_m = AREA_CORTE["passo_m"] if passo_m is None else passo_m
    cs = _xy(linha)
    L = _comprimento_cs(cs)
    out = []
    for k in range(int(L // passo_m) + 1):
        s = k * passo_m
        a, b = _ponto_ao_longo(cs, max(0.0, s - 0.5)), _ponto_ao_longo(cs, min(L, s + 0.5))
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if not n:
            continue
        p = _ponto_ao_longo(cs, s)
        nx, ny = -dy / n * lado_m, dx / n * lado_m
        out.append(((p[0] + nx, p[1] + ny), (p[0] - nx, p[1] - ny)))
    return out


def corte_confere(acertos, total, minimo=None):
    """O corte desenhado está certo quando pelo menos 95% dos pontos de pontos_do_corte() caem
    na área daquele lado. Devolve (confere, fração)."""
    minimo = AREA_CORTE["minimo"] if minimo is None else minimo
    f = acertos / float(total) if total else 0.0
    return f >= minimo - 1e-9, f


def equipes_5x2(circuitos, dias_trabalho=DIAS_POR_DUPLA):
    """Equipes de uma área na 5x2 (18/12/2026): a equipe trabalha 5 dias, então cobre 5 ÷ (dias
    por semana do circuito) circuitos: 0,83 D1, 1,67 A3, 2,5 A2 ou 5 A1. Equipes = Σ (parte do
    circuito na área × dias por semana) ÷ 5. circuitos = [(dias por semana, fração na área)]."""
    return sum(float(d) * float(f) for d, f in circuitos) / float(dias_trabalho)


# Escala nominal e planilha de duplas por dia
def matricula_de_outra_pessoa(digitada, sugerida, nomes):
    """A Observação escrita para a sugestão sai quando a matrícula digitada é de OUTRA pessoa
    (14/12/2026). O mesmo nome com outro número (matrícula corrigida), "-" e vazio ficam com a
    Observação. Vaga sem sugestão (falta gente) preenchida com alguém da lista: outra pessoa.
    nomes = {matrícula: nome} da lista de funcionários."""
    m = matricula(digitada)
    if m is None or not isinstance(m, int):
        return False
    s = matricula(sugerida)
    if m == s:
        return False
    tab = {matricula(k): v for k, v in nomes.items()}
    nd, ns = tab.get(m), tab.get(s) if isinstance(s, int) else None
    if not nd:
        return False
    if not ns:
        return True
    return comparar_nomes(nd, ns) not in ("igual", "abreviado")


def semana_cinco_e_duas(dias):
    """Toda linha da escala mostra 5 dias de trabalho e 2 folgas (15/12/2026). dias = os 7
    textos de segunda a domingo; folga = texto que começa com "folga" (o dia livre do folguista,
    "reserva", é dia de trabalho). Devolve (dias de trabalho, folgas)."""
    t = [str(x or "").strip().lower() for x in dias]
    folgas = sum(1 for x in t if x.startswith("folga"))
    return sum(1 for x in t if x and not x.startswith("folga")), folgas


def texto_dia_folguista(tipo=None, circuito=None):
    """Dia do folguista na escala (16/12/2026): quando faz um circuito sem par, "faz o <tipo>
    <circuito> (reserva)", em azul; o dia livre é "reserva", em cinza. Devolve (texto, cor)."""
    if circuito is None:
        return "reserva", COR_RESERVA
    return f"faz o {tipo} {circuito} (reserva)" if tipo else f"faz o {circuito} (reserva)", COR_RESERVA_FAZ


def blocos_semana_domingo(duplas):
    """Tabela da semana do domingo (15/12/2026): o Ciclo 1 em cima e o Ciclo 2 embaixo, cada um
    aberto por uma faixa com o número de duplas; em cada ciclo, a ordem da parte do domingo da
    aba nominal. Na tabela da semana normal, a folga do domingo dessas duplas é só "folga": o
    ciclo aparece só aqui. duplas = [{"ciclo", "ordem", ...}] → [(faixa, [duplas])]."""
    out = []
    for c in sorted({d["ciclo"] for d in duplas}):
        L = sorted((d for d in duplas if d["ciclo"] == c), key=lambda d: d["ordem"])
        out.append((f"Ciclo {c}: {len(L)} dupla{'s' if len(L) != 1 else ''}", L))
    return out


def duplas_por_dia(equipes):
    """Relatório de duplas efetivas por dia (15/12/2026): de segunda a domingo, quantas duplas
    varrem, sem os folguistas. equipes = [{"dias": 7 valores (1 = varre), "folguista"}].
    Devolve a lista das 7 contagens."""
    out = [0] * 7
    for e in equipes:
        if e.get("folguista"):
            continue
        for i, v in enumerate(list(e.get("dias") or ())[:7]):
            out[i] += 1 if v else 0
    return out


def abas_que_saem(antes, depois):
    """Regravação da planilha de duplas por dia (15/12/2026): as abas seguem os grupos de RAs
    que o usuário escolhe, e uma aba só sai se as RAs dela continuam em outra aba.
    antes/depois = {aba: [RAs]}. Devolve (abas que saem, RAs que ficariam sem aba)."""
    novas = {ra for ras in depois.values() for ra in ras}
    saem = sorted((a for a in antes if a not in depois), key=str)
    perdidas = sorted({ra for a in saem for ra in antes[a] if ra not in novas}, key=str)
    return [a for a in saem if not set(antes[a]) - novas], perdidas


def faltam_nas_abas(abas, ras=(), circuitos=(), duplas=()):
    """Conferência da planilha de duplas por dia do contrato inteiro (15/12/2026): todas as RAs
    da escala, todos os circuitos da base e todas as duplas do rodízio do domingo estão em
    alguma aba. abas = {aba: {"ras", "circuitos", "duplas"}}. Devolve o que falta."""
    tem = {k: {x for a in abas.values() for x in a.get(k) or ()} for k in ("ras", "circuitos", "duplas")}
    return {"ras": sorted(set(ras) - tem["ras"], key=str),
            "circuitos": sorted(set(circuitos) - tem["circuitos"], key=str),
            "duplas": sorted(set(duplas) - tem["duplas"], key=str)}


def abas_sem_a4(papeis):
    """Toda aba gerada grava o papel A4 (15/12/2026): sem isso, ao salvar a pasta de trabalho
    inteira em PDF, uma aba pode ficar de fora sem aviso. papeis = {aba: tamanho do papel}
    (9 = A4 no Excel e no openpyxl). Devolve as abas sem A4."""
    return [a for a, p in papeis.items() if str(p).strip() != str(PAPEL_A4)]


def ordem_do_mapa(descritivo, paginas_mapa):
    """Descritivo em PDF A4 (16/12/2026): uma página por circuito, com o cabeçalho em todas, na
    ordem do mapa A4 (página N = circuito da página N do mapa). Devolve (circuitos do descritivo
    na ordem do mapa, os que não estão no mapa, os do mapa que faltam no descritivo)."""
    tem = set(descritivo)
    return ([c for c in paginas_mapa if c in tem], [c for c in descritivo if c not in set(paginas_mapa)],
            [c for c in paginas_mapa if c not in tem])
