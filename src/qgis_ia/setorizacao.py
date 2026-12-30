# -*- coding: utf-8 -*-
"""Setorização e roteirização dos serviços de coleta e varrição (2ª versão).

Primeiro o DIMENSIONAMENTO (planejar), depois a DIVISÃO e a ORDEM DE PASSAGEM:

Coleta (domiciliar, seletiva)
  1. Capacidade de um circuito = (jornada − tempo fora) × velocidade (km) e
     viagens × carga por viagem (t).
  2. Cada bairro: km de vias, população (IBGE) → t/dia; a frequência do bairro dá o pico
     (trissemanal: segunda-feira junta 3 dias) → circuitos necessários.
  3. Bairro pequeno (menos de ~0,6 circuito) junta com o vizinho de mesma frequência;
     bairro grande é dividido em vários circuitos (cada circuito fica dentro do bairro).
  4. A frota fecha a conta: cada veículo-turno faz 1 circuito diário, ou 2 trissemanais
     (seg/qua/sex e ter/qui/sáb), 3 bissemanais ou 6 semanais. A frota toda é usada
     (o edital veda subutilização); se faltar frota, o app avisa (ponto para o órgão).
Varrição manual (frequência "distancia", o padrão)
  Entram todas as vias asfaltadas. Os km são repartidos pelos varredores e o que se ajusta é
  a frequência: 3x por semana no centro, depois 2x, 1x, a cada 15 dias e 1x por mês nos
  lugares afastados; nenhuma via asfaltada fica sem circuito (varredura_por_distancia).
  Entra também a rua urbana sem asfalto que tem casas e liga ruas varridas (vias_de_ligacao).
  Saem as avenidas que a mecanizada do mesmo lote já faz e os pedaços soltos (limpar_vias).
Varrição manual com frequência fixa (SLU e quem escolher)
  km/mês ÷ dias ÷ equipes = km por equipe/dia (o tamanho do circuito). Bairros de
  varrição diária (centro) primeiro; as outras equipes fazem um circuito por dia da
  semana, com os km repartidos pelos bairros pela população (avenidas e ruas mais densas
  primeiro). Cada circuito é repartido entre as duplas na ordem de passagem.
Varrição mecanizada
  Avenidas; km por varredeira/turno → circuitos em rodízio.
Zonas (drenagem, capina…)
  Uma área por equipe.

Ordem de passagem: roteirizacao.rota (percurso que passa por todas as vias do circuito).
Sem QGIS (osgeo + shapely + numpy + networkx).
"""
import math
import re
import unicodedata
from collections import defaultdict

import numpy as np
from osgeo import ogr
from shapely.geometry import MultiLineString, MultiPoint
from shapely.ops import unary_union
from shapely.strtree import STRtree

try:
    from . import dimensionamento as DM
    from . import empresa as EMP
    from . import roteirizacao as RT
except ImportError:  # testes
    import dimensionamento as DM
    import empresa as EMP
    import roteirizacao as RT

VIAS = {
    "coleta": {"residential", "living_street", "unclassified", "tertiary", "secondary",
               "primary", "road", "tertiary_link", "secondary_link", "primary_link"},
    "varricao_mec": {"trunk", "primary", "secondary"},
    "varricao": {"residential", "living_street", "unclassified", "tertiary", "secondary",
                 "primary", "pedestrian", "road"},
    "zona": {"residential", "living_street", "unclassified", "tertiary", "secondary",
             "primary", "pedestrian", "service", "road"},
}
PRIORIDADE = {"primary": 0, "trunk": 0, "secondary": 1, "tertiary": 2, "pedestrian": 2,
              "residential": 3, "living_street": 3, "unclassified": 4, "road": 4}
PASSO_PONTOS = 60.0
JUNTAR_ABAIXO = 0.6          # bairro com menos que isso de circuito junta com o vizinho
DENS_MIN_VARRICAO = 15.0     # domicílios por km de via: abaixo disso não há calçada/casas
SALTO_MAX = 800.0            # m: maior caminhada entre dois grupos de ruas do circuito
FATOR_ANDAR = {"primary": 0.5, "secondary": 0.5, "tertiary": 0.75, "pedestrian": 0.75}
DIAS = {
    "diaria": [("", "seg a dom")],
    "trissemanal": [("SQS", "seg, qua, sex"), ("TQS", "ter, qui, sáb")],
    "bissemanal": [("SQ", "seg, qui"), ("TS", "ter, sex"), ("QS", "qua, sáb")],
    "semanal": [("SEG", "seg"), ("TER", "ter"), ("QUA", "qua"), ("QUI", "qui"),
                ("SEX", "sex"), ("SAB", "sáb"), ("DOM", "dom")],
    "quinzenal": [(f"{s}{d}", f"{n} (semana {s})") for s in (1, 2)
                  for d, n in (("SEG", "seg"), ("TER", "ter"), ("QUA", "qua"), ("QUI", "qui"),
                               ("SEX", "sex"), ("SAB", "sáb"), ("DOM", "dom"))],
}
# varrição de segunda a sexta: a A2 faz par com a A3 e fecha a semana da equipe (decisão do
# usuário, 2026-12-29); D1 = seg a sex e A1 = um circuito por dia
DIAS["a3a2"] = [("SQS", "seg, qua, sex"), ("TQ", "ter, qui")]
# tipo de piso no OpenStreetMap ("surface"); sem a informação, vale a área urbana
PISO_PAVIMENTADO = {"asphalt", "paved", "concrete", "chipseal", "paving_stones", "sett",
                    "cobblestone", "unhewn_cobblestone", "brick", "bricks"}
PISO_SEM_ASFALTO = {"unpaved", "ground", "dirt", "earth", "gravel", "fine_gravel", "compacted",
                    "sand", "grass", "mud", "soil", "clay", "pebblestone", "rock"}
VIAS_VARRIDAS = VIAS["varricao"] | {"primary_link", "secondary_link", "tertiary_link"}
PAV_MIN_CENSO = 0.5          # menos que isso das quadras do setor pavimentadas (Censo) = conferir
SOLTA_KM = 0.3               # pedaço de rua mais curto que isso, sem ligação = solto
RESTO_KM = 0.06              # pedaço mais curto que isso preso só na avenida da mecanizada
ENCOSTA_M = 2.0              # ponta a menos disso de outra rua: falha do desenho, não é solta
RODOVIAS = {"motorway", "motorway_link", "trunk", "trunk_link"}
ORDEM_DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
NOME_FREQ = {"diaria": "Diária", "trissemanal": "Trissemanal (3x/semana)",
             "bissemanal": "Bissemanal (2x/semana)", "semanal": "Semanal (1x/semana)",
             "quinzenal": "Quinzenal", "mensal": "Mensal (1x/mês)", "a3a2": "3x + 2x na semana (A3 + A2)"}

tipo_servico = DM.tipo_servico


def _sa(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


def lados(par):
    """Sarjetas varridas por via (o km de varrição do edital é medido na sarjeta)."""
    try:
        return max(1, min(2, int(float(par.get("lados") or 2))))
    except (TypeError, ValueError):
        return 2


def dias_da_frequencia(freq, dias_semana):
    """[(sufixo, dias)] que cabem na semana do serviço: de segunda a sexta (5 dias) não há
    ter/qui/sáb nem qua/sáb."""
    if freq == "diaria":
        return [("", {7: "seg a dom", 6: "seg a sáb"}.get(int(dias_semana), "seg a sex"))]
    vale = ORDEM_DIAS[:max(1, min(7, int(dias_semana)))]
    todos = DIAS.get(freq) or [("", "")]
    return [(s, d) for s, d in todos
            if all(x.split(" ")[0] in vale for x in d.split(", "))] or todos[:1]


def _aviso_a3a2(pedida):
    return ("Varrição de segunda a sexta: cada equipe fecha a semana com um circuito de 3 vezes "
            "(seg, qua, sex) e um de 2 vezes (ter, qui). "
            + ("Se o edital exigir 3 vezes em todos os bairros, confirme com o órgão."
               if pedida == "trissemanal" else "Os de 3 vezes passam das 2 vezes previstas."))


def por_slot(freq, dias_semana):
    """Circuitos que um veículo-turno (ou equipe) faz na semana com essa frequência."""
    return len(dias_da_frequencia(freq, dias_semana))


def por_varredor(par):
    """Metros de sarjeta por varredor (Roteiro SLU 2026); 0 = regra antiga (km ÷ equipes)."""
    try:
        return max(0.0, float(par.get("m_por_varredor") or 0))
    except (TypeError, ValueError):
        return 0.0


def viagens_por_circuito(par):
    """Roteiro SLU 2026 (item 2.4.5): cada circuito de coleta é coletado em 1 viagem; o
    veículo faz tantos circuitos por turno quanto as viagens. Devolve quantos circuitos um
    veículo-turno faz por dia (1 = regra antiga: um circuito por turno, com várias viagens)."""
    if par.get("tipo") != "coleta" or not int(float(par.get("um_por_viagem") or 0)):
        return 1
    return max(1, int(float(par.get("viagens") or 1)))


def pico(freq, dias_semana):
    """Dias de lixo acumulado no pior dia de coleta (segunda-feira)."""
    if freq == "diaria":
        return 1 if int(dias_semana) >= 7 else 2
    return {"trissemanal": 3, "bissemanal": 4, "semanal": 7, "quinzenal": 14}.get(freq, 3)


def acumulo(freq, dias_semana):
    """Dias de lixo acumulado em média por coleta (o dimensionamento usa a média; o pico
    da segunda-feira vira alerta)."""
    if freq == "diaria":
        return 7.0 / max(1, min(7, int(dias_semana)))
    return {"trissemanal": 7 / 3, "bissemanal": 3.5, "semanal": 7.0, "quinzenal": 14.0}.get(freq, 7 / 3)


# ------------------------------------------------------------------ divisão geométrica
def bissecao(pontos, pesos, k):
    """Rótulos 0..k-1: bisseção recursiva pelo eixo mais comprido, cortando no peso
    proporcional ao nº de partes de cada lado (partes com a mesma carga). Os rótulos
    seguem a ordem espacial (vizinhos têm números seguidos)."""
    rot = np.zeros(len(pontos), dtype=int)

    def parte(idx, k, base):
        if k <= 1 or len(idx) <= 1:
            rot[idx] = base
            return
        p = pontos[idx]
        eixo = 0 if np.ptp(p[:, 0]) >= np.ptp(p[:, 1]) else 1
        ordem = idx[np.argsort(p[:, eixo], kind="stable")]
        k1 = k // 2
        acum = np.cumsum(pesos[ordem])
        corte = int(np.searchsorted(acum, acum[-1] * k1 / k)) + 1
        corte = min(max(corte, 1), len(ordem) - 1)
        parte(ordem[:corte], k1, base)
        parte(ordem[corte:], k - k1, base + k1)

    parte(np.arange(len(pontos)), k, 0)
    return rot


def poligonos(geoms_vias, rotulos, k, area):
    """Polígono de cada parte: Voronoi dos pontos das vias, dissolvido por parte e
    recortado na área (bairro/grupo/município) — cobre a área toda, sem sobreposição."""
    import shapely
    uni, dono, vistos = [], [], set()
    for i, ln in enumerate(geoms_vias):
        n = max(1, int(ln.length // PASSO_PONTOS))
        for j in range(n + 1):
            pt = ln.interpolate(min(ln.length, j * PASSO_PONTOS))
            ch = (round(pt.x, 1), round(pt.y, 1))
            if ch in vistos:
                continue
            vistos.add(ch)
            uni.append(pt)
            dono.append(i)
    if k == 1 or len(uni) < 3:
        return [_so_poligonos(area)] + [None] * (k - 1)
    cel = shapely.voronoi_polygons(MultiPoint(uni), extend_to=area.envelope.buffer(2000),
                                   ordered=True).geoms
    por = [[] for _ in range(k)]
    for c, d in zip(cel, dono):
        por[rotulos[d]].append(c)
    out = []
    for lst in por:
        g = unary_union(lst).intersection(area) if lst else None
        out.append(_so_poligonos(g))
    return out


def poligonos_quadras(T, ii, rot, n, area):
    """Polígono de cada parte feito com QUADRAS inteiras (a divisa entre circuitos fica
    numa via ou no limite do município). Cada quadra vai para a parte das vias em volta
    dela; as que não têm via do serviço em volta ficam com a parte vizinha. Depois, uma
    via que ficou no meio do polígono de outra parte passa para essa parte (`rot` é
    corrigido aqui). Devolve None se não houver quadras (aí vale o Voronoi)."""
    import shapely
    from shapely.strtree import STRtree
    if n <= 1:
        return [_so_poligonos(area)]
    qs = T.quadras_em(area)
    if len(qs) < n:
        return None
    geoms = [T.segs[i]["geom"] for i in ii]
    meios = shapely.points([[g.interpolate(0.5, normalized=True).x,
                             g.interpolate(0.5, normalized=True).y] for g in geoms])
    arv = STRtree(geoms)
    lab = [-1] * len(qs)
    for k, q in enumerate(qs):
        hits = arv.query(q.buffer(1.5), predicate="intersects")
        if not len(hits):
            continue
        d = shapely.distance(q.exterior, meios[hits])
        peso = defaultdict(float)
        for j, dj in zip(hits, d):
            if dj < 2.0:
                peso[rot[int(j)]] += geoms[int(j)].length
        if peso:
            lab[k] = max(peso, key=peso.get)
    if all(x < 0 for x in lab):
        return None
    # quadras sem via do serviço em volta: ficam com a vizinha
    aq = STRtree(qs)
    viz = [[int(j) for j in aq.query(q.buffer(0.5), predicate="intersects") if int(j) != k]
           for k, q in enumerate(qs)]
    for _ in range(300):
        mud = False
        for k in range(len(qs)):
            if lab[k] >= 0:
                continue
            peso = defaultdict(float)
            for j in viz[k]:
                if lab[j] >= 0:
                    peso[lab[j]] += 1.0
            if peso:
                lab[k] = max(peso, key=peso.get)
                mud = True
        if not mud:
            break
    if any(x < 0 for x in lab):
        com = [k for k in range(len(qs)) if lab[k] >= 0]
        cs = np.array([[qs[k].centroid.x, qs[k].centroid.y] for k in com])
        for k in range(len(qs)):
            if lab[k] < 0:
                c = qs[k].centroid
                lab[k] = lab[com[int(np.argmin((cs[:, 0] - c.x) ** 2 + (cs[:, 1] - c.y) ** 2))]]
    out = []
    for p in range(n):
        lst = [qs[k] for k in range(len(qs)) if lab[k] == p]
        out.append(_so_poligonos(unary_union(lst)) if lst else None)
    # via no MEIO do polígono de outra parte (as quadras dos dois lados são dela) → muda
    validos = [(p, g) for p, g in enumerate(out) if g is not None]
    if validos:
        ap = STRtree([g for _, g in validos])
        for j, m in enumerate(meios):
            hit = [validos[int(h)][0] for h in ap.query(m, predicate="intersects")
                   if validos[int(h)][1].contains_properly(m)]
            if len(hit) == 1 and hit[0] != rot[j]:
                rot[j] = hit[0]
    return out


def _so_poligonos(g):
    """Só as partes de área (a interseção pode deixar linhas/pontos soltos na borda)."""
    if g is None or g.is_empty:
        return None
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g.buffer(0)
    partes = [x for x in getattr(g, "geoms", []) if x.geom_type in ("Polygon", "MultiPolygon")]
    return unary_union(partes).buffer(0) if partes else None


# ------------------------------------------------------------------ vias de cada serviço
def _piso(s):
    """True = pavimentada, False = sem asfalto, None = o OpenStreetMap não diz."""
    p = _sa(s.get("piso")).split(";")[0].split(":")[0].strip()
    return True if p in PISO_PAVIMENTADO else False if p in PISO_SEM_ASFALTO else None


def asfaltada(s):
    """Via asfaltada (ou calçada). Sem a informação do piso: sim na área urbana, não na rural."""
    p = _piso(s)
    return bool(s.get("urbano")) if p is None else p


def vias_de_ligacao(T):
    """Índices das ruas sem asfalto que entram na varrição (regra do usuário, 2026-12-30): na
    área urbana, com casas (DENS_MIN_VARRICAO domicílios por km, do IBGE) e que ligam ruas já
    varridas pela equipe a pé ou pela mecanizada. Rua sem saída não entra. Sem o dado de casas
    a rua fica fora."""
    if getattr(T, "_ligacao", None) is not None:
        return T._ligacao
    varridos = {n for s in T.segs
                if s["highway"] == "trunk" or (s["highway"] in VIAS_VARRIDAS and asfaltada(s))
                for n in (s["u"], s["v"])}
    ficam = {i for i, s in enumerate(T.segs)
             if s["highway"] in VIAS_VARRIDAS and s["urbano"] and _piso(s) is False
             and (s.get("dens_setor") or 0) >= DENS_MIN_VARRICAO}
    por_no = defaultdict(set)
    for i in ficam:
        for n in (T.segs[i]["u"], T.segs[i]["v"]):
            por_no[n].add(i)
    # tira as pontas sem saída, uma a uma, até sobrar só o que liga
    fila = list(ficam)
    while fila:
        i = fila.pop()
        if i not in ficam:
            continue
        pontas = (T.segs[i]["u"], T.segs[i]["v"])
        if pontas[0] == pontas[1] or any(n not in varridos and len(por_no[n]) < 2 for n in pontas):
            ficam.discard(i)
            for n in pontas:
                por_no[n].discard(i)
                fila.extend(por_no[n])
    # cada conjunto precisa chegar em duas esquinas varridas (a volta na mesma esquina não liga)
    T._ligacao, vistos = set(), set()
    for i in ficam:
        if i in vistos:
            continue
        grupo, pilha = set(), [i]
        while pilha:
            j = pilha.pop()
            if j not in grupo:
                grupo.add(j)
                pilha += [k for n in (T.segs[j]["u"], T.segs[j]["v"]) for k in por_no[n]]
        vistos |= grupo
        if len({n for j in grupo for n in (T.segs[j]["u"], T.segs[j]["v"])} & varridos) >= 2:
            T._ligacao |= grupo
    return T._ligacao


def piso_a_conferir(T, idx):
    """Ruas do serviço com o piso em dúvida, da mais comprida para a mais curta: as sem asfalto
    que entraram por ligar ruas varridas e as sem informação de piso em setor onde o Censo viu
    menos da metade das quadras com via pavimentada. [{"via", "bairro", "km", "motivo", "terra"}]"""
    soma = defaultdict(float)
    for i in idx:
        s = T.segs[i]
        terra, pav = _piso(s) is False, s.get("pav_setor")
        if terra or (_piso(s) is None and pav is not None and pav < PAV_MIN_CENSO):
            b = T.bairros[s["bairro"]]["nome"] if T.bairros and s["bairro"] >= 0 else ""
            soma[(s["nome"] or "(sem nome)", b, terra)] += s["km"]
    return [{"via": v, "bairro": b, "km": km, "terra": terra, "motivo":
             "Marcada como sem asfalto no OpenStreetMap; entrou por ligar ruas varridas" if terra
             else "Sem informação de piso; no Censo 2022 a maioria das quadras do setor não é "
                  "pavimentada"}
            for (v, b, terra), km in sorted(soma.items(), key=lambda x: (-x[1], x[0]))]


def vias_do_servico(T, tipo, par):
    out = []
    if tipo == "varricao" and par.get("frequencia") == DM.POR_DISTANCIA:
        liga = vias_de_ligacao(T)
        return [i for i, s in enumerate(T.segs)
                if s["highway"] in VIAS_VARRIDAS and (asfaltada(s) or i in liga)
                and not (T.bairros and s["bairro"] >= 0
                         and T.bairros[s["bairro"]].get("frequencia") == "nao")]
    for i, s in enumerate(T.segs):
        if s["highway"] not in VIAS[tipo]:
            continue
        b = T.bairros[s["bairro"]] if T.bairros and s["bairro"] >= 0 else None
        if b is not None and b.get("frequencia") == "nao":
            continue
        if tipo in ("varricao", "varricao_mec") or (tipo == "coleta" and par.get("so_urbano")):
            if not s["urbano"]:
                continue
        if tipo in ("coleta", "varricao") and s.get("dom_setor") == 0:
            continue              # setor censitário sem domicílios (mata, indústria, represa)
        if tipo == "varricao" and s.get("dens_setor") is not None and \
                s["dens_setor"] < DENS_MIN_VARRICAO:
            continue              # estrada/via sem casas dos lados: ninguém varre a pé
        out.append(i)
    return out


def vias_da_mecanizada(T, p, lote):
    """Índices das vias que a varrição mecanizada do contrato faz no lote (nenhuma se não há)."""
    def num(x):
        m = re.search(r"\d+", str(x))
        return str(int(m.group())) if m else str(x).strip()
    for s in p.get("servicos") or []:
        lotes = {num(x) for x in s.get("lotes") or []}
        if tipo_servico(s.get("nome")) == "varricao_mec" and (not lotes or num(lote) in lotes):
            return vias_do_servico(T, "varricao_mec", {})
    return []


def _pedacos(T, idx):
    """Os conjuntos de ruas ligadas entre si pelas esquinas."""
    por_no, vistos, out = defaultdict(list), set(), []
    for i in idx:
        por_no[T.segs[i]["u"]].append(i)
        por_no[T.segs[i]["v"]].append(i)
    for i in idx:
        if i in vistos:
            continue
        pedaco, pilha = [], [i]
        vistos.add(i)
        while pilha:
            j = pilha.pop()
            pedaco.append(j)
            for k in por_no[T.segs[j]["u"]] + por_no[T.segs[j]["v"]]:
                if k not in vistos:
                    vistos.add(k)
                    pilha.append(k)
        out.append(pedaco)
    return out


def limpar_vias(T, idx, mecanizada=()):
    """Tira da varrição manual o que a equipe a pé não faz (regra do usuário, 2026-12-30): as
    vias da mecanizada, a sobra delas (alças e restos curtos) e os pedaços soltos, que não
    ligam em outra rua. Devolve (índices que ficam, {"mec": tiradas, "soltas": tiradas})."""
    mec = set(mecanizada)
    fora = {"mec": mec & set(idx), "soltas": set()}
    nos = {n for i in mec for n in (T.segs[i]["u"], T.segs[i]["v"])}
    nomes = {T.segs[i]["nome"] for i in mec} - {"", None}
    fica, soltos = [], []
    for ped in _pedacos(T, [i for i in idx if i not in mec]):
        km = _km(T, ped)
        if any(n in nos for i in ped for n in (T.segs[i]["u"], T.segs[i]["v"])):
            sobra = all(T.segs[i]["highway"].endswith("_link") or T.segs[i]["nome"] in nomes
                        for i in ped)
            if km < RESTO_KM or (km < SOLTA_KM and sobra):
                fora["mec"].update(ped)
                continue
        elif km < SOLTA_KM:
            soltos.append(ped)
            continue
        fica += ped
    geoms = [T.segs[i]["geom"] for i in fica]
    arv = STRtree(geoms) if geoms else None
    for ped in soltos:
        encosta = arv is not None and any(
            geoms[int(arv.nearest(T.segs[i]["geom"]))].distance(T.segs[i]["geom"]) < ENCOSTA_M
            for i in ped)
        if encosta:
            fica += ped
        else:
            fora["soltas"].update(ped)
    return sorted(fica), fora


def _freq_bairro(T, b, par, usa_arquivo):
    nome = _sa(T.bairros[b]["nome"]).split()
    palavras = [w.strip() for w in _sa(par.get("diaria_em")).split(",") if w.strip()]
    if any(p in nome for p in palavras):
        return "diaria"
    f = T.bairros[b].get("frequencia")
    if usa_arquivo and f in DIAS:
        return f
    return par.get("frequencia") if par.get("frequencia") in DIAS else "trissemanal"


def _juntar(T, grupos, need_min=JUNTAR_ABAIXO):
    """Junta os grupos (bairros) pequenos com o vizinho de mesma frequência."""
    viz = T.vizinhos_bairros()
    dono = {}
    for gi, g in enumerate(grupos):
        for b in g["bairros"]:
            dono[b] = gi
    vivos = set(range(len(grupos)))
    fixos = set()
    while True:
        cand = [gi for gi in vivos if gi not in fixos and grupos[gi]["need"] < need_min]
        if not cand:
            break
        gi = min(cand, key=lambda x: grupos[x]["need"])
        vz = {dono[v] for b in grupos[gi]["bairros"] for v in viz.get(b, ())
              if v in dono and dono[v] != gi and dono[v] in vivos}
        vz = [x for x in vz if grupos[x]["freq"] == grupos[gi]["freq"]]
        if not vz:
            fixos.add(gi)
            continue
        alvo = min(vz, key=lambda x: grupos[x]["need"])
        a, g = grupos[alvo], grupos[gi]
        for k in ("bairros", "idx", "idx_todos"):
            if k in a and k in g:
                a[k] += g[k]
        for k in ("km", "t_dia", "pop", "need"):
            a[k] += g[k]
        for b in g["bairros"]:
            dono[b] = alvo
        vivos.discard(gi)
        fixos.discard(alvo)
    return [grupos[gi] for gi in sorted(vivos)]


def planejar(T, tipo, par, idx=None, usa_freq_arquivo=True, mecanizada=()):
    """Dimensionamento: grupos (bairros) com nº de circuitos e a conta da frota. mecanizada: as
    vias que a varrição mecanizada do contrato já faz (vias_da_mecanizada)."""
    par = DM.converter(par)
    if tipo == "varricao" and par.get("frequencia") == DM.POR_DISTANCIA and T.bairros:
        return varredura_por_distancia(T, par, idx, mecanizada)
    idx = vias_do_servico(T, tipo, par) if idx is None else idx
    carga = T.carga(idx)
    pop_tot = sum(carga.values()) or 1.0
    al = []
    vpc = viagens_por_circuito(par)
    if tipo == "coleta":
        cap_km, cap_t = DM.capacidade(par)
        if vpc > 1:                    # 1 circuito por viagem: o turno vira vpc circuitos
            cap_km, cap_t = cap_km / vpc, cap_t / vpc
        t_dia = DM.t_mes_total(par) / 30.0        # + resíduo da varrição recolhido junto
        slots = int(par["veiculos_diurno"]) + int(par["veiculos_noturno"])
        ds = int(par["dias_semana"])
    elif tipo == "varricao":
        cap_t, t_dia = 1.0, 0.0
        ds = int(par["dias_semana"])
        if por_varredor(par):
            # Roteiro SLU (2.5.5): 1 varredor por circuito, ~4 km de sarjeta (= 2 km de rua
            # com os dois lados); um circuito por varredor por dia
            cap_km = por_varredor(par) / 1000.0 / lados(par)
            slots = max(1, int(par["varredores"]))
        else:
            # o km do edital é de sarjeta: cada via tem `lados` sarjetas (2 = os dois lados)
            cap_km = float(par["km_mes"]) / DM.dias_mes(par) \
                / max(1, int(par["equipes"])) / lados(par)
            slots = int(par["equipes"])
    elif tipo == "varricao_mec":
        cap_km = float(par["km_mes"]) / max(1, int(par["dias_mes"])) / max(1, int(par["maquinas"])) \
            / lados(par)
        cap_t, t_dia, slots, ds = 1.0, 0.0, int(par["maquinas"]), 7
    else:
        cap_km, cap_t, t_dia, slots, ds = 1.0, 1.0, 0.0, int(par.get("equipes") or 1), 6
    if cap_km <= 0.1 and tipo in ("varricao", "varricao_mec"):
        al.append("Sem a quantidade de km por mês do edital: informe para dimensionar.")
        cap_km = 15.0

    km_tot = sum(T.segs[i]["km"] for i in idx)
    plano = {"tipo": tipo, "par": par, "cap_km": cap_km, "cap_t": cap_t, "slots": slots,
             "km_vias": km_tot, "alertas": al, "grupos": [], "idx": idx, "carga": carga,
             "pop": pop_tot, "t_dia": t_dia, "dias_semana": ds, "vpc": vpc}

    if tipo in ("varricao_mec", "zona") or not T.bairros:
        if tipo == "varricao_mec":
            n = max(slots, int(round(km_tot / cap_km))) if km_tot else 0
            vezes = float(par["km_mes"]) / lados(par) / km_tot if km_tot else 0
            plano["vezes_mes"] = vezes
            if km_tot and vezes < 4:
                al.append(f"As avenidas somam {km_tot:.0f} km: com {float(par['km_mes']):.0f} km/mês "
                          f"cada uma é varrida só {vezes:.1f} vez(es) por mês.")
            freq = "rodizio"
        elif tipo == "zona":
            n, freq = slots, "zona"
        else:
            freq = par.get("frequencia") or "trissemanal"
            if freq == DM.POR_DISTANCIA:
                freq = "semanal"
                al.append("Sem os bairros do município não dá para baixar a frequência do centro "
                          "para fora: todos os circuitos ficaram com 1x por semana.")
            if tipo == "varricao" and ds == 5 and freq in ("trissemanal", "bissemanal"):
                al.append(_aviso_a3a2(freq))
                freq = "a3a2"
            n = max(1, slots * por_slot(freq, ds) * vpc)
        plano["grupos"] = [{"bairros": [], "nomes": ["Município"], "idx": list(idx), "freq": freq,
                            "km": km_tot, "t_dia": t_dia, "pop": pop_tot, "need": n, "n": n}]
        plano["circuitos"] = n
        plano["slots_usados"] = slots if n else 0
        return plano

    # ---------------- por bairro
    usa_arq = usa_freq_arquivo and not (tipo == "coleta" and par.get("so_urbano"))
    if tipo == "varricao":
        usa_arq = False
    pedida = ""
    por_b = defaultdict(list)
    for i in idx:
        por_b[T.segs[i]["bairro"]].append(i)
    grupos = []
    for b, ii in por_b.items():
        if b < 0:
            continue
        f = _freq_bairro(T, b, par, usa_arq)
        if tipo == "varricao" and ds == 5 and f in ("trissemanal", "bissemanal"):
            pedida, f = f, "a3a2"
        km = sum(T.segs[i]["km"] for i in ii)
        pop = sum(carga[i] for i in ii)
        grupos.append({"bairros": [b], "idx": ii, "freq": f, "km": km, "pop": pop,
                       "t_dia": t_dia * pop / pop_tot, "need": 0.0})

    if pedida:
        al.append(_aviso_a3a2(pedida))
    if tipo == "varricao":
        _varricao_selecionar(T, plano, grupos, cap_km, slots, ds)
        grupos = plano["grupos_sel"]
    for g in grupos:
        if tipo == "coleta":
            # nº de circuitos pelo peso (t por coleta); km só sem a geração do edital
            g["need"] = g["t_dia"] * acumulo(g["freq"], ds) / cap_t if t_dia else g["km"] / cap_km
        else:
            g["need"] = g["km"] / cap_km

    def custo(g):
        return 1.0 / (por_slot(g["freq"], ds) * vpc)

    # a frota toda é usada: o "tamanho" de um circuito é ajustado para caber nela
    escala = 1.0
    if tipo == "coleta" and slots:
        escala = sum(g["need"] * custo(g) for g in grupos) / slots or 1.0
        plano["ocupacao"] = escala
        if escala > 1.05:
            al.append(f"Frota insuficiente para a capacidade calculada: cada circuito fica com "
                      f"{escala:.0%} da capacidade (km/t por turno). Ponto para o órgão, ou "
                      "aumentar viagens/velocidade, ou reduzir a frequência.")
        for g in grupos:
            g["need"] = g["need"] / escala
    def usado(gs):
        return sum(g["n"] * custo(g) for g in gs)

    if tipo == "varricao":
        # junta bairros vizinhos até o nº de grupos caber nos circuitos das equipes
        base = grupos
        for lim in (JUNTAR_ABAIXO, 0.8, 1.0, 1.3, 1.6, 2.0, 3.0, 5.0):
            grupos = _juntar(T, [dict(g, bairros=list(g["bairros"]), idx=list(g["idx"]),
                                      **({"idx_todos": list(g["idx_todos"])} if "idx_todos" in g else {}))
                                 for g in base], lim)
            for g in grupos:
                g["n"] = max(1, int(round(g["need"])))
            dia = [g for g in grupos if g["freq"] == "diaria"]
            sem = [g for g in grupos if g["freq"] != "diaria"]
            n_d = sum(g["n"] for g in dia)
            resto = max(0, slots - n_d)
            alvo = resto * (por_slot(sem[0]["freq"], ds) if sem else 0)
            if len(sem) <= alvo:
                break
        if n_d > slots:
            al.append(f"A varrição diária precisa de {n_d} equipes e o edital tem {slots}.")
        # bairros juntados: escolhe as ruas de novo no grupo todo, num bloco só (a pé)
        for g in sem:
            if len(g["bairros"]) > 1 and g.get("idx_todos"):
                g["idx"] = _crescer(T, g["idx_todos"], g["km"], carga)
                g["km"] = sum(T.segs[i]["km"] for i in g["idx"])
                g["pop"] = sum(carga.get(i, 0) for i in g["idx"])
        _repartir(sem, alvo)
    else:
        # junta mais bairros enquanto a frota não fecha (cada circuito ≥ 1 veículo-turno)
        base = grupos
        for lim in (JUNTAR_ABAIXO, 0.7, 0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 2.0):
            grupos = _juntar(T, [dict(g, bairros=list(g["bairros"]), idx=list(g["idx"]))
                                 for g in base], lim)
            _alocar(grupos, slots, custo, ds, vpc)
            if usado(grupos) <= slots + 1e-9:
                break
        if usado(grupos) > slots + 1e-9:
            al.append(f"Frota insuficiente: os bairros pedem {usado(grupos):.1f} veículos-turno "
                      f"e o edital tem {slots} (ponto para o órgão).")
    acima_km, acima_t = [], []
    for g in grupos:
        g["nomes"] = [T.bairros[b]["nome"] for b in g["bairros"]]
        g["km_circ"] = g["km"] / g["n"]
        g["t_circ"] = g["t_dia"] * acumulo(g["freq"], ds) / g["n"]
        g["t_pico"] = g["t_dia"] * pico(g["freq"], ds) / g["n"]
        if tipo == "coleta":
            if g["km_circ"] > cap_km * 1.15:
                acima_km.append(g)
            if g["t_pico"] > cap_t * 1.3:
                acima_t.append(g)
    if acima_km:
        m = max(acima_km, key=lambda g: g["km_circ"])
        al.append(f"{sum(g['n'] for g in acima_km)} circuito(s) acima de {cap_km:.0f} km "
                  f"(maior: {m['km_circ']:.0f} km em {', '.join(m['nomes'][:2])}) — em geral "
                  "área rural, com poucas casas; conferir.")
    if acima_t:
        m = max(acima_t, key=lambda g: g["t_pico"])
        al.append(f"{sum(g['n'] for g in acima_t)} circuito(s) passam de {cap_t:.0f} t no pico "
                  f"(segunda-feira; maior: {m['t_pico']:.1f} t em {', '.join(m['nomes'][:2])}) — "
                  + ("o Roteiro SLU só aceita a 2ª viagem como exceção: se repetir, dividir "
                     "o circuito." if vpc > 1 or par.get("um_por_viagem") else
                     "prever viagem extra nesse dia."))
    plano["grupos"] = grupos
    plano["circuitos"] = sum(g["n"] for g in grupos)
    plano["slots_usados"] = usado(grupos)
    return plano


def _alocar(grupos, slots, custo, ds, vpc=1):
    """Nº de circuitos de cada grupo: arredonda o need e ajusta até usar a frota toda,
    com conjuntos completos por veículo-turno (ex.: 2 trissemanais; com 1 circuito por
    viagem, 2 × viagens)."""
    def usado():
        return sum(g["n"] * custo(g) for g in grupos)

    for g in grupos:
        g["n"] = max(1, int(round(g["need"])))
    while True:
        cands = [g for g in grupos if usado() + custo(g) <= slots + 1e-9]
        if not cands:
            break
        max(cands, key=lambda x: x["need"] / x["n"])["n"] += 1
    while usado() > slots + 1e-9:
        cands = [g for g in grupos if g["n"] > 1]
        if not cands:
            break
        min(cands, key=lambda x: x["need"] / x["n"])["n"] -= 1
    for f in {g["freq"] for g in grupos}:
        gs = [g for g in grupos if g["freq"] == f]
        k = por_slot(f, ds) * vpc
        # completa o conjunto do veículo-turno subindo (se a frota comporta TODOS os que
        # faltam) ou descendo; decidir uma vez evita subir 1 e descer 1 para sempre
        falta = -sum(g["n"] for g in gs) % k
        if falta and usado() + falta * custo(gs[0]) <= slots + 1e-9:
            for _ in range(falta):
                max(gs, key=lambda x: x["need"] / x["n"])["n"] += 1
        else:
            for _ in range(sum(g["n"] for g in gs) % k):
                cc = [g for g in gs if g["n"] > 1]
                if not cc:
                    break
                min(cc, key=lambda x: x["need"] / x["n"])["n"] -= 1


def _repartir(grupos, alvo):
    """Distribui `alvo` circuitos entre os grupos pelo need (maiores restos)."""
    if not grupos:
        return
    tot = sum(g["need"] for g in grupos) or 1.0
    base = [max(1, int(alvo * g["need"] / tot)) for g in grupos]
    for g, n in zip(grupos, base):
        g["n"] = n
    while sum(g["n"] for g in grupos) < alvo:
        max(grupos, key=lambda x: x["need"] / x["n"])["n"] += 1
    while sum(g["n"] for g in grupos) > alvo:
        cc = [g for g in grupos if g["n"] > 1]
        if not cc:
            break
        min(cc, key=lambda x: x["need"] / x["n"])["n"] -= 1


def _varricao_selecionar(T, plano, grupos, cap_km, slots, ds):
    """Varrição: os bairros diários entram inteiros; nos outros, o km que as equipes
    restantes conseguem na semana é repartido pela população, avenidas primeiro."""
    dia = [g for g in grupos if g["freq"] == "diaria"]
    sem = [g for g in grupos if g["freq"] != "diaria"]
    km_d = sum(g["km"] for g in dia)
    n_d = math.ceil(km_d / cap_km - 0.15) if km_d else 0
    n_d = min(n_d, slots)
    resto = max(0, slots - n_d)
    f = sem[0]["freq"] if sem else "semanal"
    orcamento = resto * por_slot(f, ds) * cap_km
    # repartição pela população, sem passar do km de cada bairro (enchimento)
    quota = {id(g): 0.0 for g in sem}
    livres = [g for g in sem if g["km"] > 0]
    sobra = orcamento
    while livres and sobra > 0.01:
        pop = sum(g["pop"] for g in livres) or len(livres)
        prox = []
        dist = 0.0
        for g in livres:
            q = sobra * ((g["pop"] or 1) / pop)
            add = min(q, g["km"] - quota[id(g)])
            quota[id(g)] += add
            dist += add
            if quota[id(g)] < g["km"] - 0.01:
                prox.append(g)
        sobra -= dist
        if dist < 0.01:
            break
        livres = prox
    carga = plano["carga"]
    sel = []
    for g in sem:
        q = quota[id(g)]
        if q <= 0.05:
            continue
        esc = _crescer(T, g["idx"], q, carga)
        km = sum(T.segs[i]["km"] for i in esc)
        g2 = dict(g, idx=esc, km=km, pop=sum(carga.get(i, 0) for i in esc),
                  idx_todos=list(g["idx"]))
        sel.append(g2)
    plano["grupos_sel"] = dia + sel
    plano["km_semanal_sem_varricao"] = sum(g["km"] for g in sem) - sum(g["km"] for g in sel)
    if plano["km_semanal_sem_varricao"] > 1:
        plano["alertas"].append(
            f"{plano['km_semanal_sem_varricao']:.0f} km de vias ficaram sem circuito: o km do "
            "edital não cobre todas nessa frequência. Com a frequência \"distancia\" todas "
            "entram.")
    if sobra > cap_km:
        plano["alertas"].append(f"Sobram {sobra:.0f} km/semana de capacidade: todas as vias "
                                "urbanas já cabem — dá para aumentar a frequência.")


def _crescer(T, idx, q, carga):
    """Escolhe ~q km de vias do bairro JUNTAS (para a equipe andar de uma rua para a
    vizinha): começa na via mais importante e mais densa e vai crescendo pela malha,
    rua vizinha por rua vizinha; avenidas "contam menos" e entram antes."""
    import heapq
    if not idx:
        return []
    adj = defaultdict(list)
    for i in idx:
        adj[T.segs[i]["u"]].append(i)
        adj[T.segs[i]["v"]].append(i)

    def semente(rest, perto=None):
        if perto is None:
            return min(rest, key=lambda i: (PRIORIDADE.get(T.segs[i]["highway"], 5),
                                            -(carga.get(i, 0) / max(T.segs[i]["km"], 1e-6))))
        return min(rest, key=lambda i: T.segs[i]["geom"].distance(perto))

    resto, esc, km = set(idx), [], 0.0
    while resto and km < q:
        sel = MultiLineString([T.segs[i]["geom"] for i in esc]) if esc else None
        s0 = semente(resto, sel.centroid if sel is not None else None)
        if sel is not None and T.segs[s0]["geom"].distance(sel) > SALTO_MAX:
            # o resto está longe (outro núcleo): a pé não compensa; procura a rua mais
            # perto do que já foi escolhido, senão para
            s0 = min(resto, key=lambda i: T.segs[i]["geom"].distance(sel))
            if T.segs[s0]["geom"].distance(sel) > SALTO_MAX:
                break
        fila = [(0.0, s0)]
        while fila and km < q:
            c, i = heapq.heappop(fila)
            if i not in resto:
                continue
            resto.discard(i)
            esc.append(i)
            km += T.segs[i]["km"]
            passo = T.segs[i]["geom"].length * FATOR_ANDAR.get(T.segs[i]["highway"], 1.0)
            for n in (T.segs[i]["u"], T.segs[i]["v"]):
                for j in adj[n]:
                    if j in resto:
                        heapq.heappush(fila, (c + passo, j))
    return esc


# ------------------------------------------------------------------ varrição: frequência pela distância
def repartir_frequencias(km, cap_km, equipes, ds, no_centro=0):
    """Quantos circuitos de cada frequência cobrem `km` de vias, com cada equipe fazendo um
    circuito de até `cap_km` por dia: {"trissemanal", "bissemanal", "semanal", "quinzenal",
    "mensal"} + "falta" (True se nem assim cabe). As equipes do centro fecham a
    semana com 3x e 2x; nas outras, cada dia da semana recebe 1 circuito semanal, 2 a cada 15
    dias ou 4 mensais, o quanto precisar para todas as vias caberem."""
    precisa = max(1, math.ceil(km / cap_km - 0.02))

    def centro(e):
        if ds < 5:
            return {}
        if ds == 5:
            return {"trissemanal": e, "bissemanal": e}      # a A2 fecha a semana com a A3
        return {"trissemanal": 2 * (e - e // 2), "bissemanal": 3 * (e // 2)}

    def resto(e):
        colunas = (equipes - e) * ds
        return colunas, precisa - sum(centro(e).values()) - colunas

    e = min(equipes, no_centro if no_centro > 0 else max(1, round(equipes / 4)))
    if ds < 5:
        e = 0
    while e > 0 and resto(e)[1] > 3 * resto(e)[0]:
        e -= 1                                # não cabe: menos equipes no centro
    while (no_centro <= 0 and 0 < e < equipes and resto(e)[1] < 0
           and resto(e + 1)[1] <= 3 * resto(e + 1)[0]):
        e += 1                                # sobra: mais equipes no centro
    colunas, extra = resto(e)
    falta = extra > 3 * colunas
    extra = max(0, min(extra, 3 * colunas))
    # cada dia de quinzenais rende 1 circuito a mais que o semanal; cada dia de mensais, 3
    mensais = extra // 6
    while extra - 3 * mensais + mensais > colunas:
        mensais += 1
    quinzenais = max(0, extra - 3 * mensais)
    n = dict(centro(e), semanal=colunas - quinzenais - mensais, quinzenal=2 * quinzenais,
             mensal=4 * mensais)
    return dict({k: v for k, v in n.items() if v}, falta=falta)


def _centro(T, idx, nome):
    """Ponto do centro da cidade: as vias do(s) bairro(s) com esse nome; senão, a média das vias
    ponderada pela população."""
    palavras = [w.strip() for w in _sa(nome).split(",") if w.strip()]
    no_centro = [i for i in idx if T.segs[i]["bairro"] >= 0 and any(
        w in _sa(T.bairros[T.segs[i]["bairro"]]["nome"]).split() for w in palavras)]
    carga = {i: T.segs[i]["km"] for i in no_centro} if no_centro else T.carga(idx)
    if not sum(carga.values()):
        carga = {i: T.segs[i]["km"] for i in idx}
    m = {i: T.segs[i]["geom"].interpolate(0.5, normalized=True) for i in carga}
    tot = sum(carga.values())
    return (sum(m[i].x * v for i, v in carga.items()) / tot,
            sum(m[i].y * v for i, v in carga.items()) / tot, bool(no_centro))


ERRO_FAIXA = 0.35            # faixa de frequência: erro aceito sem dividir bairro (em circuitos)


def _faixas(T, idx, ponto, alvos):
    """Divide as vias em faixas de km `alvos`, do centro para fora, com bairros inteiros; o
    bairro que cruza a divisa de duas faixas só é dividido se o erro passar de ERRO_FAIXA."""
    dist = {}
    for i in idx:
        m = T.segs[i]["geom"].interpolate(0.5, normalized=True)
        dist[i] = math.hypot(m.x - ponto[0], m.y - ponto[1])
    por_b = defaultdict(list)
    for i in idx:
        por_b[T.segs[i]["bairro"]].append(i)
    km_de = {b: sum(T.segs[i]["km"] for i in ii) for b, ii in por_b.items()}
    media = {b: sum(dist[i] * T.segs[i]["km"] for i in ii) / max(km_de[b], 1e-9)
             for b, ii in por_b.items()}
    fila = sorted(por_b, key=media.get)
    faixas, atual, acum, limite = [], [], 0.0, 0.0
    pend = [(sorted(por_b[b], key=dist.get), km_de[b]) for b in fila]
    for k, (alvo, erro) in enumerate(alvos):
        limite += alvo
        if k == len(alvos) - 1:
            atual = [i for ii, _ in pend for i in ii]
            pend = []
        while pend:
            ii, km = pend[0]
            if acum + km <= limite + min(erro, km / 2):
                atual += ii
                acum += km
                pend.pop(0)
                continue
            if limite - acum > erro:          # divide o bairro: as ruas mais perto do centro
                parte = []
                while ii and acum + T.segs[ii[0]]["km"] / 2 <= limite:
                    acum += T.segs[ii[0]]["km"]
                    parte.append(ii[0])
                    ii = ii[1:]
                atual += parte
                pend[0] = (ii, sum(T.segs[i]["km"] for i in ii))
                if not ii:
                    pend.pop(0)
            break
        faixas.append(atual)
        atual = []
    return faixas


JUNTO_M = 150.0              # ruas a menos que o dobro disso formam a mesma área
AREA_PEQUENA = 0.6           # área solta com menos que isso de circuito não fica sozinha


def _km(T, ii):
    return sum(T.segs[i]["km"] for i in ii)


def _areas(T, ii, km_min=0.0):
    """As vias de uma faixa separadas em áreas soltas (ex.: norte e sul da cidade). A área com
    menos de km_min junta com a mais próxima (a equipe é levada de uma para a outra)."""
    import shapely
    from shapely.strtree import STRtree
    if not ii:
        return []
    partes = _partes(unary_union(shapely.buffer(
        np.array([T.segs[i]["geom"] for i in ii], dtype=object), JUNTO_M, quad_segs=2)))
    arv, por = STRtree(partes), defaultdict(list)
    for i in ii:
        por[int(arv.nearest(T.segs[i]["geom"]))].append(i)
    areas = [[partes[k], x] for k, x in por.items()]
    while len(areas) > 1:
        menor = min(areas, key=lambda a: _km(T, a[1]))
        if _km(T, menor[1]) >= km_min:
            break
        areas.remove(menor)
        perto = min(areas, key=lambda a: a[0].distance(menor[0]))
        perto[0], perto[1] = unary_union([perto[0], menor[0]]), perto[1] + menor[1]
    return [x for _, x in areas]


def _soltas_mudam_de_faixa(T, faixas, medio):
    """Área solta pequena, encostada em outra faixa, passa para ela (de preferência a mais perto
    do centro): sozinha, daria um circuito muito menor que os outros."""
    for k in range(len(faixas) - 1, -1, -1):
        areas = _areas(T, faixas[k])
        if len(areas) < 2:
            continue
        for a in areas:
            if _km(T, a) >= AREA_PEQUENA * medio:
                continue
            nos = {n for i in a for n in (T.segs[i]["u"], T.segs[i]["v"])}
            toca = [j for j in (k - 1, k + 1) if 0 <= j < len(faixas) and any(
                T.segs[i]["u"] in nos or T.segs[i]["v"] in nos for i in faixas[j])]
            if toca:
                fora = set(a)
                faixas[k] = [i for i in faixas[k] if i not in fora]
                faixas[toca[0]] = faixas[toca[0]] + a
    return faixas


def _circuitos_por_area(kms, n):
    """Reparte n circuitos entre as áreas pelo km (Sainte-Laguë: tamanhos os mais parecidos).
    Com mais áreas que circuitos, devolve None (as áreas ficam juntas)."""
    if len(kms) > n:
        return None
    out = [1] * len(kms)
    for _ in range(n - len(kms)):
        k = max(range(len(kms)), key=lambda j: kms[j] / (out[j] + 0.5))
        out[k] += 1
    return out


def varredura_por_distancia(T, par, idx=None, mecanizada=()):
    """Varrição de todas as vias asfaltadas: km ÷ varredores e a frequência ajustada, de 3x por
    semana no centro até 1x por mês longe (regra do usuário, 2026-12-29)."""
    tiradas = {"mec": set(), "soltas": set()}
    if idx is None:
        idx, tiradas = limpar_vias(T, vias_do_servico(T, "varricao", par), mecanizada)
    idx = list(idx)
    ds, dm = max(1, min(7, int(par["dias_semana"]))), DM.dias_mes(par)
    varredores = max(1, int(par.get("varredores") or 1))
    equipes = varredores if por_varredor(par) else max(1, int(par["equipes"]))
    por_equipe = varredores / equipes
    la, km_mes = lados(par), float(par.get("km_mes") or 0)
    al, internos = [], []
    if por_varredor(par):
        cap = por_varredor(par) / 1000.0 / la
    elif km_mes > 0:
        cap = km_mes / dm / equipes / la
    else:
        cap = DM.SARJETA_MAX_KM / 2 * por_equipe
        internos.append("Sem a quantidade de km por mês do edital: usei "
                        f"{_br(DM.SARJETA_MAX_KM)} km de sarjeta por varredor por dia.")
    km_tot = sum(T.segs[i]["km"] for i in idx)
    carga = T.carga(idx)
    pop = sum(carga.values()) or 1.0
    plano = {"tipo": "varricao", "modo": DM.POR_DISTANCIA, "par": par, "cap_km": cap, "cap_t": 1.0,
             "slots": equipes, "km_vias": km_tot, "alertas": al, "avisos_internos": internos,
             "contas": [], "grupos": [], "idx": idx, "carga": carga, "pop": pop, "t_dia": 0.0,
             "dias_semana": ds, "vpc": 1, "tiradas": tiradas, "circuitos": 0, "slots_usados": 0}
    if not idx:
        return plano
    n = repartir_frequencias(km_tot, cap, equipes, ds, int(par.get("equipes_centro") or 0))
    falta = n.pop("falta")
    freqs = list(n)
    circ = sum(n.values())
    medio = km_tot / circ
    x, y, achou = _centro(T, idx, par.get("centro_em") or "centro")
    plano["centro"] = (x, y)
    if not achou:
        al.append(f"Não há bairro com o nome \"{par.get('centro_em')}\": o centro ficou no meio da "
                  "área mais povoada.")
    faixas = _faixas(T, idx, (x, y), [(n[f] * medio, ERRO_FAIXA * medio * n[f] ** 0.5)
                                      for f in freqs])
    faixas = _soltas_mudam_de_faixa(T, faixas, medio)
    grupos = []
    for f, ii in zip(freqs, faixas):
        if not ii:                            # cidade pequena: sobrou frequência sem rua
            continue
        areas = _areas(T, ii, AREA_PEQUENA * medio)
        ns = _circuitos_por_area([_km(T, a) for a in areas], n[f])
        grupos += [(f, a, k) for a, k in zip(areas, ns)] if ns else [(f, ii, n[f])]
    for f, ii, k in grupos:
        km = sum(T.segs[i]["km"] for i in ii)
        bs = sorted({T.segs[i]["bairro"] for i in ii if T.segs[i]["bairro"] >= 0},
                    key=lambda b: -sum(T.segs[i]["km"] for i in ii if T.segs[i]["bairro"] == b))
        plano["grupos"].append({
            "bairros": bs, "nomes": [T.bairros[b]["nome"] for b in bs], "idx": ii, "freq": f,
            "km": km, "pop": sum(carga.get(i, 0) for i in ii), "t_dia": 0.0, "need": km / cap,
            "n": k, "km_circ": km / k, "t_circ": 0.0, "t_pico": 0.0})
    plano["circuitos"] = sum(g["n"] for g in plano["grupos"])
    plano["slots_usados"] = equipes
    plano["falta"] = falta
    _contas_distancia(T, plano, plano["grupos"])
    return plano


def _br(x, casas=1):
    return f"{x:,.{casas}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


VEZES_MES = {"trissemanal": 3 * 52 / 12, "bissemanal": 2 * 52 / 12, "semanal": 52 / 12,
             "quinzenal": 2.0, "mensal": 1.0}
_DITO = {"trissemanal": "3x por semana", "bissemanal": "2x por semana", "semanal": "1x por semana",
         "quinzenal": "a cada 15 dias", "mensal": "1x por mês"}


def _contas_distancia(T, plano, itens):
    """As contas em frases: para a tela, a planilha e o texto do plano. itens: os grupos do
    planejamento ou, depois da divisão, os circuitos prontos (o acerto da divisa entre eles
    muda um pouco o km de cada frequência)."""
    par, km_tot, la = plano["par"], plano["km_vias"], lados(plano["par"])
    varredores = max(1, int(par.get("varredores") or 1))
    por_equipe = varredores / plano["slots"]
    plano["contas"], plano["alertas"], plano["avisos_internos"] = [], [
        x for x in plano["alertas"] if x.startswith("Não há bairro")], [
        x for x in plano["avisos_internos"] if x.startswith("Sem a quantidade")]
    grupos = {}
    for g in itens:
        km, k = grupos.get(g["freq"], (0.0, 0))
        grupos[g["freq"]] = (km + g["km"], k + g.get("n", 1))
    grupos = {f: grupos[f] for f in VEZES_MES if f in grupos}
    medio = km_tot / sum(k for _, k in grupos.values())
    feito = sum(km * VEZES_MES[f] for f, (km, _) in grupos.items())
    plano["km_mes_feito"] = feito
    c = plano["contas"]
    plano["conferir"] = piso_a_conferir(T, plano["idx"])
    km_terra = sum(x["km"] for x in plano["conferir"] if x["terra"])
    quais = ("km de vias asfaltadas" if not km_terra else
             f"km de vias ({_br(km_tot - km_terra)} asfaltadas e {_br(km_terra)} sem asfalto que "
             "ligam ruas varridas)")
    c.append(f"{_br(km_tot)} {quais} ÷ {varredores} varredores = "
             f"{_br(km_tot / varredores)} km de rua para cada um manter.")
    tiradas = plano.get("tiradas") or {"mec": set(), "soltas": set()}
    if tiradas["mec"]:
        c.append(f"Outros {_br(_km(T, tiradas['mec']))} km de avenidas e seus acessos ficam com a "
                 "varrição mecanizada.")
    c.append(f"Cada equipe faz um circuito por dia, de {_br(medio)} km de rua em média "
             f"({_br(medio / por_equipe)} km por varredor).")
    c.append("Frequência do centro para fora: " + "; ".join(
        f"{_DITO[f]}, {_br(km, 0)} km ({k} circuito{'s' if k > 1 else ''})"
        for f, (km, k) in grupos.items()) + ".")
    pedido = float(par.get("km_mes") or 0)
    c.append(f"Varrição no mês: cerca de {_br(feito * la, 0)} km"
             + (f", para {_br(pedido, 0)} km estimados no edital." if pedido else "."))
    if plano["falta"]:
        plano["alertas"].append(
            f"Nem com 1x por mês nos bairros afastados as vias cabem: os circuitos ficam com "
            f"{_br(medio)} km e a equipe faz {_br(plano['cap_km'])} km por dia.")
    elif pedido and feito * la < 0.85 * pedido:
        plano["alertas"].append(f"Sobra capacidade: a varrição de todas as vias asfaltadas soma "
                                f"{_br(feito * la, 0)} km por mês e o edital estima "
                                f"{_br(pedido, 0)} km. Dá para pôr mais equipes no centro.")
    sarjeta = 2 * medio / por_equipe
    if sarjeta > DM.SARJETA_MAX_KM * 1.02 and not por_varredor(par):
        plano["avisos_internos"].append(
            f"Cada varredor faria {_br(sarjeta)} km de sarjeta por dia (os dois lados da rua). "
            f"Para ficar em {_br(DM.SARJETA_MAX_KM)} km seriam "
            f"{math.ceil(varredores * sarjeta / DM.SARJETA_MAX_KM)} varredores por dia.")
    fora, liga = defaultdict(float), vias_de_ligacao(T)
    for i, s in enumerate(T.segs):
        if i in tiradas["mec"] or i in tiradas["soltas"]:
            continue
        if s["highway"] in RODOVIAS:
            fora["rodovia"] += s["km"]
        elif s["highway"] not in VIAS_VARRIDAS:
            fora["interna"] += s["km"]
        elif i in liga:
            continue
        elif not asfaltada(s):
            fora["terra" if _piso(s) is False else "rural"] += s["km"]
        elif _piso(s) is None:
            fora["suposta"] += s["km"]
    textos = [f"{_br(fora[k], 0)} km {t}" for k, t in (
        ("terra", "sem asfalto"), ("rural", "de via rural sem informação de piso"),
        ("rodovia", "de rodovia"),
        ("interna", "de vias internas (condomínios, estacionamentos, acessos)")) if fora[k] >= 0.5]
    if textos:
        plano["avisos_internos"].append("Ficaram fora da varrição manual: " + "; ".join(textos) + ".")
    km_solto = _km(T, tiradas["soltas"])
    if km_solto >= 0.05:
        plano["avisos_internos"].append(
            f"{_br(km_solto)} km de pedaços de rua soltos (menos de {SOLTA_KM * 1000:.0f} m, sem "
            "ligação com outra rua) ficaram fora: conferir no mapa se algum deve ser varrido.")
    if fora["suposta"] >= 0.5:
        plano["avisos_internos"].append(
            f"{_br(fora['suposta'], 0)} km de ruas da área urbana não têm o piso informado no "
            "OpenStreetMap e foram considerados asfaltados: conferir.")
    if km_terra >= 0.05:
        plano["avisos_internos"].append(
            f"{_br(km_terra)} km de ruas sem asfalto entraram por ligar ruas varridas. Se o edital "
            "só pagar via pavimentada, confirme com o órgão. A lista está na planilha dos circuitos, "
            "aba \"Conferir piso\".")
    km_censo = sum(x["km"] for x in plano["conferir"] if not x["terra"])
    if km_censo >= 0.05:
        plano["avisos_internos"].append(
            f"{_br(km_censo)} km de ruas sem informação de piso ficam em setores onde o Censo 2022 "
            "viu a maioria das quadras sem pavimento: podem ser de terra. A lista está na planilha "
            "dos circuitos, aba \"Conferir piso\".")


def _perto_primeiro(circuitos, ponto):
    return sorted(circuitos, key=lambda c: math.hypot(c["vias_geom"].centroid.x - ponto[0],
                                                      c["vias_geom"].centroid.y - ponto[1]))


def _vizinhos(cs, k):
    """Lotes de k circuitos vizinhos."""
    if len(cs) > k > 1:
        pts = np.array([[c["vias_geom"].centroid.x, c["vias_geom"].centroid.y] for c in cs])
        rot = bissecao(pts, np.ones(len(cs)), math.ceil(len(cs) / k))
        cs = [cs[i] for i in np.argsort(rot, kind="stable")]
    return [cs[j:j + k] for j in range(0, len(cs), k)]


def _agenda_por_distancia(plano, circuitos):
    """O que cada equipe faz: [[circuito, …]], um circuito por dia, com c["agenda"] = (sufixo do
    código, dias). As equipes do centro fecham a semana com 3x e 2x; as outras têm, em cada dia
    da semana, 1 circuito semanal, 2 quinzenais ou 4 mensais."""
    ds, por_f, unidades = plano["dias_semana"], defaultdict(list), []
    for c in _perto_primeiro([c for c in circuitos if c["idx"]], plano["centro"]):
        por_f[c["freq"]].append(c)
    if ds == 5:                                # a mesma equipe: 3x (seg, qua, sex) + 2x (ter, qui)
        a3, a2 = por_f.pop("trissemanal", []), por_f.pop("bissemanal", [])
        for k in range(max(len(a3), len(a2))):
            unidades.append(a3[k:k + 1] + a2[k:k + 1])
            for cs, ag in zip((a3, a2), DIAS["a3a2"]):
                for c in cs[k:k + 1]:
                    c["agenda"] = ag
    for f in ("trissemanal", "bissemanal"):
        opc = dias_da_frequencia(f, ds)
        for lote in _vizinhos(por_f.pop(f, []), len(opc)):
            unidades.append(lote)
            for x, ag in zip(lote, opc):
                x["agenda"] = ag
    colunas = [[c] for c in por_f.pop("semanal", [])] + _vizinhos(por_f.pop("quinzenal", []), 2) \
        + _vizinhos(por_f.pop("mensal", []), 4)
    if not colunas:
        return unidades
    pts = np.array([[np.mean([c["vias_geom"].centroid.x for c in col]),
                     np.mean([c["vias_geom"].centroid.y for c in col])] for col in colunas])
    rot = bissecao(pts, np.ones(len(colunas)), math.ceil(len(colunas) / ds))
    ordem = [colunas[i] for i in np.argsort(rot, kind="stable")]
    for j in range(0, len(ordem), ds):
        unidade = []
        for (suf, dia), col in zip(DIAS["semanal"][:ds], ordem[j:j + ds]):
            o = "º" if dia in ("sáb", "dom") else "ª"
            for k, c in enumerate(col):
                if c["freq"] == "semanal":
                    c["agenda"] = (suf, dia)
                elif c["freq"] == "quinzenal":
                    c["agenda"] = (f"{suf}-Q{k + 1}", f"{k + 1}{o} e {k + 3}{o} {dia} do mês")
                else:
                    c["agenda"] = (f"{suf}-M{k + 1}", f"{k + 1}{o} {dia} do mês")
                unidade.append(c)
        unidades.append(unidade)
    return unidades


# ------------------------------------------------------------------ divisão + roteiro
def dividir(T, plano):
    """Circuitos: cada grupo é dividido em n partes equilibradas (dentro dos bairros)."""
    tipo, cap_km, cap_t = plano["tipo"], plano["cap_km"], plano["cap_t"]
    carga, pop, t_dia, ds = plano["carga"], plano["pop"], plano["t_dia"], plano["dias_semana"]
    area_mun = T.limite
    circuitos = []
    areas = []
    for gi, g in enumerate(plano["grupos"]):
        ii = g["idx"]
        if not ii:
            continue
        n = min(g["n"], len(ii))
        pk = acumulo(g["freq"], ds) if g["freq"] in DIAS else 1
        t_seg = np.array([t_dia * carga.get(i, 0) / pop for i in ii])
        km = np.array([T.segs[i]["km"] for i in ii])
        # coleta: o tamanho do circuito é o PESO (t por coleta); sem a geração do edital, km
        pesos = t_seg * pk / cap_t if tipo == "coleta" and t_dia else km / cap_km
        pts = np.array([[T.segs[i]["geom"].interpolate(0.5, normalized=True).x,
                         T.segs[i]["geom"].interpolate(0.5, normalized=True).y] for i in ii])
        rot = bissecao(pts, pesos, n)
        if g["bairros"]:
            area = unary_union([T.bairros[b]["geom"] for b in g["bairros"]]).buffer(0)
        else:
            area = area_mun if area_mun is not None else \
                MultiLineString([T.segs[i]["geom"] for i in ii]).convex_hull.buffer(200)
        areas.append(area)
        polis = None
        if hasattr(T, "quadras_em"):
            polis = poligonos_quadras(T, ii, rot, n, area)
        if polis is None:
            polis = poligonos([T.segs[i]["geom"] for i in ii], rot, n, area)
        for k in range(n):
            sel = [ii[j] for j in range(len(ii)) if rot[j] == k]
            if not sel:
                continue
            circuitos.append({"grupo": gi, "parte": k, "idx": sel, "geom": polis[k],
                              "vias_geom": MultiLineString([T.segs[i]["geom"] for i in sel]),
                              "freq": g["freq"], "nomes": g["nomes"], "pk": pk,
                              "km": sum(T.segs[i]["km"] for i in sel),
                              "t": sum(t_dia * carga.get(i, 0) / pop for i in sel) * pk})
    if plano.get("modo") == DM.POR_DISTANCIA:      # bairro dividido entre duas frequências
        refazer_poligonos(T, circuitos, areas, plano)
    contiguos(T, circuitos, areas, plano)
    _ciclo_equilibrio(T, circuitos, areas, plano)
    return circuitos


# ------------------------------------------------------------------ circuitos do mesmo tamanho
TOL_EQUILIBRIO = 0.05        # ±5% do alvo
MAX_MOVIMENTOS = 40000


def _peso_fn(T, plano):
    """Tamanho de cada trecho no circuito: coleta = t por coleta (o peso); demais = km."""
    if plano["tipo"] == "coleta" and plano.get("t_dia") and plano.get("pop"):
        carga, pop, t_dia = plano["carga"], plano["pop"], plano["t_dia"]
        return lambda i, ci: t_dia * carga.get(i, 0) / pop * ci.get("pk", 1)
    return lambda i, ci: T.segs[i]["km"]


def _atualizar(T, plano, ci):
    ci["km"] = sum(T.segs[i]["km"] for i in ci["idx"])
    if plano["tipo"] == "coleta" and plano.get("t_dia") and plano.get("pop"):
        w = _peso_fn(T, plano)
        ci["t"] = sum(w(i, ci) for i in ci["idx"])
    ci["vias_geom"] = MultiLineString([T.segs[i]["geom"] for i in ci["idx"]])
    # o equilíbrio pode passar ruas de um bairro vizinho: a lista de bairros acompanha
    if getattr(T, "bairros", None) and ci["nomes"] != ["Município"]:
        km_b = defaultdict(float)
        for i in ci["idx"]:
            b = T.segs[i].get("bairro", -1)
            if b is not None and b >= 0:
                km_b[T.bairros[b]["nome"]] += T.segs[i]["km"]
        if km_b:
            ci["nomes"] = sorted(km_b, key=lambda x: -km_b[x])


def equilibrar(T, circuitos, plano, tol=TOL_EQUILIBRIO, max_mov=MAX_MOVIMENTOS):
    """Circuitos da mesma frequência com o mesmo tamanho (coleta: t por coleta; varrição
    e demais: km). Passa trechos da divisa do maior para o vizinho menor, um a um, sem
    separar o circuito em pedaços. Na varrição semanal o alvo é o km do edital por
    circuito: o circuito pequeno pega ruas ainda não escolhidas em volta dele, e o grande
    solta ruas da ponta. Guarda em plano["equilibrio"] o antes/depois."""
    cs = [ci for ci in circuitos if ci["idx"]]
    if not cs:
        return
    segs = T.segs
    w = _peso_fn(T, plano)
    n = len(cs)
    conj = [set(ci["idx"]) for ci in cs]
    dono = {i: k for k in range(n) for i in conj[k]}
    no = defaultdict(set)                       # nó → trechos que estão em circuito
    for i in dono:
        no[segs[i]["u"]].add(i)
        no[segs[i]["v"]].add(i)
    m = [sum(w(i, cs[k]) for i in conj[k]) for k in range(n)]
    classe = [ci["freq"] for ci in cs]
    alvo = {}
    for f in set(classe):
        ks = [k for k in range(n) if classe[k] == f]
        alvo[f] = sum(m[k] for k in ks) / len(ks)
    livres = set()
    if plano["tipo"] == "varricao" and plano.get("modo") != DM.POR_DISTANCIA:
        livres = set(plano["idx"]) - set(dono)
        for f in alvo:
            if f != "diaria":
                alvo[f] = plano["cap_km"]
    antes = list(m)

    def rel(k):
        a = alvo[classe[k]]
        return m[k] / a if a else 1.0

    def outra_ponta(j, x):
        return segs[j]["v"] if segs[j]["u"] == x else segs[j]["u"]

    def conectado_sem(k, i, limite=800):
        u, v = segs[i]["u"], segs[i]["v"]
        if len(no[u] & conj[k]) <= 1 or len(no[v] & conj[k]) <= 1:
            return True                         # ponta: sair não separa o circuito
        vistos, fila = {u}, [u]
        while fila and len(vistos) < limite:
            x = fila.pop()
            for j in no[x] & conj[k]:
                if j == i:
                    continue
                y = outra_ponta(j, x)
                if y == v:
                    return True
                if y not in vistos:
                    vistos.add(y)
                    fila.append(y)
        return False

    def tirar(i, k):
        conj[k].discard(i)
        m[k] -= w(i, cs[k])
        dono.pop(i, None)
        no[segs[i]["u"]].discard(i)
        no[segs[i]["v"]].discard(i)

    def por(i, k):
        conj[k].add(i)
        m[k] += w(i, cs[k])
        dono[i] = k
        no[segs[i]["u"]].add(i)
        no[segs[i]["v"]].add(i)

    # 1) varrição semanal: cada circuito no km do edital, com ruas livres vizinhas
    if livres:
        nf = defaultdict(set)
        for i in livres:
            nf[segs[i]["u"]].add(i)
            nf[segs[i]["v"]].add(i)
        carga = plano["carga"]

        def dens(i):
            return carga.get(i, 0) / max(segs[i]["km"], 1e-6)

        def soltar(i, k):
            tirar(i, k)
            livres.add(i)
            nf[segs[i]["u"]].add(i)
            nf[segs[i]["v"]].add(i)

        def pegar(i, k):
            livres.discard(i)
            nf[segs[i]["u"]].discard(i)
            nf[segs[i]["v"]].discard(i)
            por(i, k)

        def grupos_de(k):
            rest, out = set(conj[k]), []
            while rest:
                s0 = rest.pop()
                g, fila = {s0}, [segs[s0]["u"], segs[s0]["v"]]
                while fila:
                    x = fila.pop()
                    for j in no[x] & rest:
                        rest.discard(j)
                        g.add(j)
                        fila += [segs[j]["u"], segs[j]["v"]]
                out.append(g)
            return sorted(out, key=lambda g: sum(segs[i]["km"] for i in g), reverse=True)

        def crescer_livre(semente, a):
            """Ruas livres ligadas à semente, as mais povoadas primeiro, até ~a km."""
            import heapq
            esc, km, fila, visto = [], 0.0, [(-dens(semente), semente)], {semente}
            while fila and km < a * (1 - tol):
                _, i = heapq.heappop(fila)
                if km + segs[i]["km"] > a * (1 + tol):
                    continue
                esc.append(i)
                km += segs[i]["km"]
                for x in (segs[i]["u"], segs[i]["v"]):
                    for j in nf[x]:
                        if j not in visto:
                            visto.add(j)
                            heapq.heappush(fila, (-dens(j), j))
            return esc, km

        for k in range(n):
            if classe[k] == "diaria":
                continue
            # um grupo de ruas só (a pé): os grupos soltos voltam a ficar livres
            for g in grupos_de(k)[1:]:
                for i in g:
                    soltar(i, k)
        for k in range(n):
            if classe[k] == "diaria":
                continue
            a = alvo[classe[k]]
            while m[k] < a * (1 - tol):
                viz = {j for i in conj[k] for x in (segs[i]["u"], segs[i]["v"]) for j in nf[x]}
                viz = [j for j in viz if m[k] + segs[j]["km"] <= a * (1 + tol)]
                if not viz:
                    break
                j = max(viz, key=dens)
                pegar(j, k)
            while m[k] > a * (1 + tol) and len(conj[k]) > 1:
                pontas = [i for i in conj[k] if len(no[segs[i]["u"]] & conj[k]) <= 1
                          or len(no[segs[i]["v"]] & conj[k]) <= 1]
                if not pontas:
                    break
                i = min(pontas, key=dens)
                soltar(i, k)
            if m[k] < a * (1 - tol):
                # não cresce (cercado por outros circuitos): monta de novo onde há ruas livres
                for i in list(conj[k]):
                    soltar(i, k)
                melhor = ([], 0.0)
                for sem in sorted(livres, key=dens, reverse=True)[:40]:
                    esc, km = crescer_livre(sem, a)
                    if km > melhor[1]:
                        melhor = (esc, km)
                    if km >= a * (1 - tol):
                        break
                for i in melhor[0]:
                    pegar(i, k)

    # 2) troca entre vizinhos da mesma frequência (sempre baixa a soma dos quadrados)
    for _ in range(max_mov):
        feito = False
        for x in sorted(range(n), key=lambda k: -rel(k)):
            if rel(x) <= 1 + tol:
                break
            a = alvo[classe[x]]
            cands = []
            for i in conj[x]:
                for nd in (segs[i]["u"], segs[i]["v"]):
                    for j in no[nd]:
                        y = dono.get(j)
                        if y is None or y == x or classe[y] != classe[x]:
                            continue
                        novo = max(m[x] - w(i, cs[x]), m[y] + w(i, cs[y])) / a
                        if novo < rel(x) - 1e-9:
                            cands.append((novo, i, y))
            for _, i, y in sorted(set(cands))[:40]:
                if conectado_sem(x, i):
                    tirar(i, x)
                    por(i, y)
                    feito = True
                    break
            if feito:
                break
        if not feito:
            break

    for k, ci in enumerate(cs):
        ci["idx"] = sorted(conj[k])
        _atualizar(T, plano, ci)
    plano["equilibrio"] = {"medida": "t por coleta" if plano["tipo"] == "coleta"
                           and plano.get("t_dia") else "km",
                           "alvo": {f: round(a, 2) for f, a in alvo.items()},
                           "antes": [round(x, 2) for x in antes],
                           "depois": [round(x, 2) for x in m]}


def equilibrar_quadras(T, circuitos, areas, plano, tol=TOL_EQUILIBRIO, max_mov=60000):
    """Equilíbrio por QUADRAS inteiras: cada circuito é um conjunto de quadras ligadas, e
    as ruas acompanham as quadras (rua entre duas quadras do mesmo circuito é dele; rua
    na divisa fica com um dos dois lados). O maior circuito passa ao vizinho menor (mesma
    frequência) uma quadra da divisa, ou só uma rua da divisa (ajuste fino), sem se
    separar. O polígono é a união das quadras — não desmancha o equilíbrio.
    Devolve False se não há quadras (aí vale o equilíbrio por ruas)."""
    from shapely.strtree import STRtree
    cs = [ci for ci in circuitos if ci["idx"] and ci.get("geom") is not None]
    if len(cs) < 2 or not hasattr(T, "quadras_em"):
        return False
    extra = [T.limite] if plano.get("tipo") in ("coleta", "zona") and \
        getattr(T, "limite", None) is not None else []
    area = _uniao(list(areas) + extra) if areas or extra else None
    qs = T.quadras_em(area) if area is not None else []
    if len(qs) < len(cs):
        return False
    segs = T.segs
    w = _peso_fn(T, plano)
    n, nq = len(cs), len(qs)
    classe = [ci["freq"] for ci in cs]
    arv_q = STRtree(qs)
    arv_c = STRtree([ci["geom"] for ci in cs])
    # ruas ↔ quadras dos lados
    dono = {}
    for k, ci in enumerate(cs):
        for i in ci["idx"]:
            dono[i] = k
    lados_de = {}
    q_ruas = defaultdict(list)
    for i in dono:
        mm = segs[i]["geom"].interpolate(0.5, normalized=True)
        hs = [int(j) for j in arv_q.query(mm.buffer(1.0), predicate="intersects")]
        hs = sorted(hs, key=lambda j: qs[j].distance(mm))[:2]
        lados_de[i] = hs
        for j in hs:
            q_ruas[j].append(i)
    # rótulo de cada quadra: o circuito com mais ruas em volta dela (segue o equilíbrio
    # por ruas); sem rua do serviço em volta, o polígono atual
    lab = []
    for j, q in enumerate(qs):
        cont = defaultdict(float)
        for i in q_ruas[j]:
            cont[dono[i]] += segs[i]["km"]
        if cont:
            lab.append(max(cont, key=cont.get))
            continue
        p = q.representative_point()
        hit = arv_c.query(p, predicate="within")
        lab.append(int(hit[0]) if len(hit) else int(arv_c.nearest(p)))
    # vizinhança das quadras (divisa de mais de 1 m)
    viz = [set() for _ in range(nq)]
    for a in range(nq):
        for b in arv_q.query(qs[a].buffer(0.5), predicate="intersects"):
            b = int(b)
            if b > a and qs[a].boundary.intersection(qs[b].boundary).length > 1.0:
                viz[a].add(b)
                viz[b].add(a)
    por_rot = defaultdict(set)
    for j, k in enumerate(lab):
        por_rot[k].add(j)

    def componentes(k):
        rest, comps = set(por_rot[k]), []
        while rest:
            s0 = rest.pop()
            comp, fila = {s0}, [s0]
            while fila:
                x = fila.pop()
                for y in viz[x]:
                    if y in rest:
                        rest.discard(y)
                        comp.add(y)
                        fila.append(y)
            comps.append(comp)
        return sorted(comps, key=len, reverse=True)

    def rotular(j, k):
        por_rot[lab[j]].discard(j)
        lab[j] = k
        por_rot[k].add(j)

    # quadras soltas do circuito vão para o vizinho de mesma frequência
    for _ in range(3):
        for k in range(n):
            for comp in componentes(k)[1:]:
                cont = defaultdict(int)
                for j in comp:
                    for y in viz[j]:
                        if lab[y] != k:
                            cont[lab[y]] += 1
                mesmas = {c: v for c, v in cont.items() if classe[c] == classe[k]}
                alvo_k = max(mesmas or cont, key=(mesmas or cont).get) if cont else None
                if alvo_k is not None:
                    for j in comp:
                        rotular(j, alvo_k)

    def permitido(i):
        """Circuitos que podem ficar com a rua i (os das quadras dos lados, mesma frequência)."""
        ks = {lab[j] for j in lados_de.get(i, [])}
        return {c for c in ks if classe[c] == classe[dono[i]]}

    # ruas acompanham as quadras
    for i in list(dono):
        ok = permitido(i)
        if ok and dono[i] not in ok:
            dono[i] = min(ok)
    m = [0.0] * n
    vias_de = defaultdict(set)
    for i, k in dono.items():
        m[k] += w(i, cs[k])
        vias_de[k].add(i)
    alvo = {}
    for f in set(classe):
        ks = [k for k in range(n) if classe[k] == f]
        alvo[f] = sum(m[k] for k in ks) / len(ks)

    def rel(k):
        a = alvo[classe[k]]
        return m[k] / a if a else 1.0

    def passar(i, x, y):
        m[x] -= w(i, cs[x])
        m[y] += w(i, cs[y])
        dono[i] = y
        vias_de[x].discard(i)
        vias_de[y].add(i)

    def liga_sem(k, j, limite=4000):
        """O circuito k continua ligado sem a quadra j."""
        resto = por_rot[k] - {j}
        if not resto:
            return False
        vz = [y for y in viz[j] if y in resto]
        if len(vz) <= 1:
            return True
        alvo_ = set(vz[1:])
        vistos, fila = {vz[0]}, [vz[0]]
        while fila and len(vistos) < limite:
            x = fila.pop()
            for y in viz[x]:
                if y in resto and y not in vistos:
                    if y in alvo_:
                        alvo_.discard(y)
                        if not alvo_:
                            return True
                    vistos.add(y)
                    fila.append(y)
        return not alvo_

    def regiao_corte(k, j):
        """Quadra j + as partes do circuito k que ficariam soltas sem ela (todas menos
        a maior). Serve para passar uma quadra que liga duas partes do circuito."""
        resto = por_rot[k] - {j}
        comps, sobra = [], set(resto)
        while sobra:
            s0 = sobra.pop()
            c, fila = {s0}, [s0]
            while fila:
                x = fila.pop()
                for y in viz[x]:
                    if y in sobra:
                        sobra.discard(y)
                        c.add(y)
                        fila.append(y)
            comps.append(c)
        comps.sort(key=len, reverse=True)
        R = {j}
        for c in comps[1:]:
            R |= c
        return R

    def ruas_que_saem(k, R):
        return [i for q in R for i in q_ruas[q] if dono.get(i) == k and
                not any(lab[q2] == k and q2 not in R for q2 in lados_de[i])]

    for _ in range(max_mov):
        feito = False
        for x in sorted(range(n), key=lambda k: -rel(k)):
            if rel(x) <= 1 + tol:
                break
            a = alvo[classe[x]]
            cands = []
            # (a) rua da divisa: troca de lado
            for i in vias_de[x]:
                for y in permitido(i) - {x}:
                    novo = max(m[x] - w(i, cs[x]), m[y] + w(i, cs[y])) / a
                    if novo < rel(x) - 1e-9:
                        cands.append((novo, 0, "rua", i, y, None))
            # (b) quadra da divisa
            for j in por_rot[x]:
                for y in {lab[b] for b in viz[j]} - {x}:
                    if classe[y] != classe[x]:
                        continue
                    sai = [i for i in q_ruas[j] if dono.get(i) == x and
                           not any(lab[q] == x for q in lados_de[i] if q != j)]
                    d = sum(w(i, cs[x]) for i in sai)
                    novo = max(m[x] - d, m[y] + d) / a
                    if d > 0 and novo < rel(x) - 1e-9:
                        cands.append((novo, 1, "quadra", j, y, sai))
            cands.sort(key=lambda c: (c[0], c[1]))
            for _, _, tipo_, j, y, sai in cands[:80]:
                if tipo_ == "rua":
                    passar(j, x, y)
                    feito = True
                    break
                if liga_sem(x, j):
                    rotular(j, y)
                    for i in sai:
                        passar(i, x, y)
                    feito = True
                    break
                R = regiao_corte(x, j)
                if len(R) * 2 < len(por_rot[x]):
                    sai_r = list(set(ruas_que_saem(x, R)))
                    d = sum(w(i, cs[x]) for i in sai_r)
                    if d > 0 and max(m[x] - d, m[y] + d) < m[x] - 1e-9:
                        for q in R:
                            rotular(q, y)
                        for i in sai_r:
                            passar(i, x, y)
                        feito = True
                        break
            if feito:
                break
        if not feito:
            # o menor puxa do vizinho maior (rua ou quadra da divisa)
            for x in sorted(range(n), key=rel):
                if rel(x) >= 1 - tol:
                    break
                a = alvo[classe[x]]
                cands = []
                for j in por_rot[x]:
                    for b_ in viz[j]:
                        y = lab[b_]
                        if y == x or classe[y] != classe[x]:
                            continue
                        for i in q_ruas[b_]:
                            if dono.get(i) == y and x in permitido(i) and \
                                    m[x] + w(i, cs[x]) < m[y] - 1e-9:
                                cands.append((-(m[y] - m[x]), 0, "rua", i, y, None))
                        sai = [i for i in q_ruas[b_] if dono.get(i) == y and
                               not any(lab[q] == y for q in lados_de[i] if q != b_)]
                        d = sum(w(i, cs[y]) for i in sai)
                        if d > 0 and m[x] + d < m[y] - 1e-9:
                            cands.append((-(m[y] - m[x]) + d / a, 1, "quadra", b_, y, sai))
                cands.sort(key=lambda c: (c[0], c[1]))
                for _, _, tipo_, j, y, sai in cands[:80]:
                    if tipo_ == "rua":
                        passar(j, y, x)
                        feito = True
                        break
                    if liga_sem(y, j):
                        rotular(j, x)
                        for i in sai:
                            passar(i, y, x)
                        feito = True
                        break
                    R = regiao_corte(y, j)
                    if len(R) * 2 < len(por_rot[y]):
                        sai_r = list(set(ruas_que_saem(y, R)))
                        d = sum(w(i, cs[y]) for i in sai_r)
                        if d > 0 and m[x] + d < m[y] - 1e-9:
                            for q in R:
                                rotular(q, x)
                            for i in sai_r:
                                passar(i, y, x)
                            feito = True
                            break
                if feito:
                    break
        if not feito:
            break

    novos = defaultdict(list)
    for i, k in dono.items():
        novos[k].append(i)
    for k, ci in enumerate(cs):
        ci["idx"] = sorted(novos.get(k, []))
        g = _uniao([qs[j] for j in por_rot[k]]) if por_rot[k] else None
        ci["geom"] = g if g is not None else ci["geom"]
        _atualizar(T, plano, ci)
    return True


RODADAS_EQUILIBRIO = 4


def _desvio(T, circuitos, plano):
    """Maior desvio (relativo à média da frequência) entre os circuitos."""
    w = _peso_fn(T, plano)
    por = defaultdict(list)
    for ci in circuitos:
        if ci["idx"]:
            por[ci["freq"]].append(sum(w(i, ci) for i in ci["idx"]))
    d = 0.0
    for v in por.values():
        mu = sum(v) / len(v)
        if mu:
            d = max(d, max(abs(x - mu) / mu for x in v))
    return d


def _ciclo_equilibrio(T, circuitos, areas, plano, rodadas=RODADAS_EQUILIBRIO):
    """Equilibra, refaz os polígonos e deixa cada circuito num pedaço só; repete e fica
    com a rodada de menor desvio (os polígonos por quadra inteira mexem um pouco nas
    vias da divisa)."""
    campos = ("idx", "geom", "km", "t", "vias_geom")
    melhor = (_desvio(T, circuitos, plano), [{k: ci.get(k) for k in campos} for ci in circuitos])
    for _ in range(rodadas):
        equilibrar(T, circuitos, plano)
        if plano.get("tipo") == "varricao" and plano.get("modo") != DM.POR_DISTANCIA:
            # circuito a pé é uma seleção de ruas: o polígono segue as ruas
            refazer_poligonos(T, circuitos, areas, plano, quadras=False)
        elif not equilibrar_quadras(T, circuitos, areas, plano):
            refazer_poligonos(T, circuitos, areas, plano)
        contiguos(T, circuitos, areas, plano)
        d = _desvio(T, circuitos, plano)
        if d < melhor[0] - 1e-6:
            melhor = (d, [{k: ci.get(k) for k in campos} for ci in circuitos])
        if d <= TOL_EQUILIBRIO * 2:
            break
    for ci, st_ in zip(circuitos, melhor[1]):
        ci.update(st_)
    plano["desvio_tamanho"] = melhor[0]


def refazer_poligonos(T, circuitos, areas, plano, quadras=True):
    """Polígonos de todos os circuitos de novo, com as vias depois do equilíbrio (quadras
    inteiras; sem quadras, Voronoi)."""
    cs = [ci for ci in circuitos if ci["idx"]]
    if not cs:
        return
    ii = [i for ci in cs for i in ci["idx"]]
    rot = np.array([k for k, ci in enumerate(cs) for _ in ci["idx"]])
    extra = [T.limite] if plano.get("tipo") in ("coleta", "zona") and \
        getattr(T, "limite", None) is not None else []
    area = _uniao(list(areas) + extra) if areas or extra else None
    if area is None:
        return
    polis = None
    if quadras and len(cs) > 1 and hasattr(T, "quadras_em"):
        polis = poligonos_quadras(T, ii, rot, len(cs), area)
    if polis is None:
        polis = poligonos([T.segs[i]["geom"] for i in ii], rot, len(cs), area)
    novos = defaultdict(list)
    for j, i in enumerate(ii):
        novos[int(rot[j])].append(i)
    for k, ci in enumerate(cs):
        ci["idx"] = novos.get(k, [])
        ci["geom"] = polis[k]
        _atualizar(T, plano, ci)


# ------------------------------------------------------------------ circuito num pedaço só
AREA_MIN = 5.0                # m²: pedaços menores que isso são resto de arredondamento


def _partes(g):
    if g is None or g.is_empty:
        return []
    return [x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon" and x.area > AREA_MIN]


def _uniao(gs):
    import shapely
    u = shapely.set_precision(unary_union([g for g in gs if g is not None]), 0.001)
    ps = _partes(u)
    return unary_union(ps) if ps else None


def contiguos(T, circuitos, areas, plano):
    """Cada circuito num pedaço só e a área do serviço toda coberta:
    1. sobra da área (sem circuito) vai para o circuito dono das vias dentro dela, senão
       para o vizinho com a divisa mais longa;
    2. pedaço solto de um circuito (o pedaço principal é o que tem mais vias dele) vai,
       com as vias dentro dele, para o vizinho de mesma frequência com a divisa mais longa
       (senão qualquer vizinho). Pedaço sem vizinho (ilha) fica.
    Recalcula km, tempo e vias dos circuitos que mudaram."""
    import shapely
    from shapely.strtree import STRtree
    cs = [ci for ci in circuitos if ci["geom"] is not None]
    if len(cs) < 2:
        return
    for ci in cs:
        ci["geom"] = _uniao([ci["geom"]])
    cs = [ci for ci in cs if ci["geom"] is not None]
    meio = {}

    def m(i):
        if i not in meio:
            meio[i] = T.segs[i]["geom"].interpolate(0.5, normalized=True)
        return meio[i]

    def divisa(q, g):
        return q.buffer(1.0).intersection(g).area if g is not None else 0.0

    # 1) sobra da área
    # coleta e zona atendem o município todo: a divisa externa é o limite do município
    # (os bairros do OSM deixam tiras na borda); a varrição só a área das ruas escolhidas
    extra = [T.limite] if plano.get("tipo") in ("coleta", "zona") and \
        getattr(T, "limite", None) is not None else []
    tudo = _uniao(list(areas) + extra) if areas or extra else None
    if tudo is not None:
        sobra = shapely.set_precision(tudo.difference(_uniao([c["geom"] for c in cs])), 0.001)
        partes = _partes(sobra)
        if partes:
            pts, dono_de = [], []
            for k, ci in enumerate(cs):
                for i in ci["idx"]:
                    pts.append(m(i))
                    dono_de.append((k, T.segs[i]["km"]))
            arv_p = STRtree(pts)
            arv_c = STRtree([c["geom"] for c in cs])
            novos = defaultdict(list)
            for q in partes:
                dono = defaultdict(float)
                for j in arv_p.query(q, predicate="contains"):
                    k, km = dono_de[int(j)]
                    dono[k] += km
                if dono:
                    novos[max(dono, key=dono.get)].append(q)
                    continue
                viz = [(divisa(q, cs[int(j)]["geom"]), int(j))
                       for j in arv_c.query(q.buffer(1.0), predicate="intersects")]
                viz = [v for v in viz if v[0] > AREA_MIN]
                if viz:
                    novos[max(viz)[1]].append(q)
            for k, qs in novos.items():
                cs[k]["geom"] = _uniao([cs[k]["geom"]] + qs)

    # 2) pedaços soltos
    mudou = set()
    for _ in range(500):
        trocou = False
        arv = STRtree([c["geom"] for c in cs])
        for k, ci in enumerate(cs):
            ps = _partes(ci["geom"])
            if len(ps) < 2:
                continue

            def km_em(q):
                return sum(T.segs[i]["km"] for i in ci["idx"] if q.contains(m(i)))
            ps.sort(key=lambda q: (km_em(q), q.area), reverse=True)
            for q in ps[1:]:
                viz = []
                for j in arv.query(q.buffer(1.0), predicate="intersects"):
                    j = int(j)
                    if j == k:
                        continue
                    d = divisa(q, cs[j]["geom"])
                    if d > AREA_MIN:
                        viz.append((cs[j]["freq"] == ci["freq"], d, j))
                if not viz:
                    continue                      # ilha: fica no circuito
                _, _, j = max(viz)
                cj = cs[j]
                ir = [i for i in ci["idx"] if q.buffer(0.5).contains(m(i))]
                if len(ir) == len(ci["idx"]):
                    continue                      # não esvazia um circuito
                ci["idx"] = [i for i in ci["idx"] if i not in set(ir)]
                cj["idx"] = cj["idx"] + ir
                ci["geom"] = _uniao([ci["geom"].difference(q)])
                cj["geom"] = _uniao([cj["geom"], q])
                mudou |= {id(ci), id(cj)}
                trocou = True
            if trocou:
                break                             # árvore desatualizada: recomeça
        if not trocou:
            break
    if not mudou:
        return
    for ci in cs:
        if id(ci) in mudou:
            _atualizar(T, plano, ci)


def _ruas(T, idx, n=3):
    km = defaultdict(float)
    for i in idx:
        if T.segs[i]["nome"]:
            km[T.segs[i]["nome"]] += T.segs[i]["km"]
    r = sorted(km, key=lambda x: -km[x])
    return ", ".join(r[:n]) + ("…" if len(r) > n else "")


def codigos(p, servico, lote, plano, circuitos):
    """Veículo/equipe, turno, dias e código de cada circuito."""
    s = next((x for x in p.get("servicos") or [] if x["codigo"] == servico), {})
    sigla = (s.get("sigla") or "").strip() or f"S{servico}"
    tipo, par, ds = plano["tipo"], plano["par"], plano["dias_semana"]
    veic = EMP.veiculos_do_edital(p, servico, lote, sigla)
    if tipo == "varricao" or not veic:
        n = plano["slots"]
        veic = [{"identificacao": EMP.ident_veiculo(sigla, lote, "Diurno", i + 1)
                 .replace("-D", "-E"), "turno": "Diurno"} for i in range(n)]
    # unidades de trabalho (o que um veículo-turno faz na semana)
    unidades = []
    if tipo == "varricao_mec":
        nm = max(1, plano["slots"])
        for j in range(nm):
            unidades.append([c for k, c in enumerate(circuitos) if k % nm == j])
    elif tipo == "zona":
        unidades = [[c] for c in circuitos]
    elif plano.get("modo") == DM.POR_DISTANCIA:
        unidades = _agenda_por_distancia(plano, circuitos)
    else:
        vpc = plano.get("vpc", 1)
        por_f = defaultdict(list)
        for c in circuitos:
            por_f[c["freq"]].append(c)
        for f, cs in por_f.items():
            k = por_slot(f, ds) * vpc
            nu = math.ceil(len(cs) / k)
            if nu > 1 and k > 1:
                # circuitos do mesmo veículo vizinhos: bisseção dos centros em nu partes
                pts = np.array([[c_["geom"].centroid.x, c_["geom"].centroid.y]
                                if c_["geom"] is not None else [0.0, 0.0] for c_ in cs])
                rot = bissecao(pts, np.ones(len(cs)), nu)
                ordem = [cs[i] for i in np.argsort(rot, kind="stable")]
            else:
                ordem = cs
            for j in range(0, len(ordem), k):
                unidades.append(ordem[j:j + k])
            if f == "a3a2":            # no par, a área com mais gente por km fica com a A3
                gente = plano["carga"]
                for u in unidades[-nu:]:
                    u.sort(key=lambda c: -sum(gente.get(i, 0) for i in c["idx"])
                           / max(1e-6, c["km"]))
                if len(cs) % 2:
                    plano["alertas"].append("Um circuito de 3 vezes (seg, qua, sex) ficou sem o "
                                            "de 2 vezes para fechar a semana da equipe.")
    # mais densos (centro) com o turno noturno, se houver
    dens = lambda u: sum(c["t"] for c in u) / max(1e-6, sum(c["km"] for c in u)) \
        if tipo == "coleta" else -sum(c["km"] for c in u)
    if plano.get("modo") != DM.POR_DISTANCIA:      # a agenda já vem do centro para fora
        unidades.sort(key=lambda u: (0 if u[0]["freq"] == "diaria" else 1, -dens(u)))
    noturnos = [v for v in veic if v["turno"] == "Noturno"]
    diurnos = [v for v in veic if v["turno"] != "Noturno"]
    ordem_v = noturnos + diurnos if tipo == "coleta" else diurnos + noturnos
    sem_veic = 0
    for ui, u in enumerate(unidades):
        if ui < len(ordem_v):
            v = ordem_v[ui]
        else:
            sem_veic += 1
            v = {"identificacao": f"{sigla}-L{int(lote):02d}-X{sem_veic:02d}"
                 if str(lote).isdigit() else f"{sigla}-X{sem_veic:02d}", "turno": "Diurno"}
        for k, c in enumerate(u):
            c["veiculo"], c["turno"] = v["identificacao"], v["turno"]
            if tipo == "varricao_mec":
                c["codigo"] = f"{v['identificacao']}-C{k + 1:02d}"
                c["dias"] = f"rodízio: circuito {k + 1} de {len(u)} (1 por turno)" \
                    + (", seg a sex" if "_dias" in par else "")
                c["frequencia"] = f"{plano.get('vezes_mes', 0):.1f} vez(es)/mês"
            elif tipo == "zona":
                c["codigo"], c["dias"], c["frequencia"] = v["identificacao"], "", "conforme demanda"
            elif c.get("agenda"):
                suf, c["dias"] = c["agenda"]
                c["codigo"] = f"{v['identificacao']}-{suf}"
                c["frequencia"] = NOME_FREQ[c["freq"]]
            else:
                # 1 circuito por viagem: o veículo faz vpc circuitos no mesmo dia (-V1, -V2…)
                vpc = plano.get("vpc", 1)
                kd, kv = divmod(k, vpc)
                opc = dias_da_frequencia(c["freq"], ds)
                suf, dias = opc[kd] if kd < len(opc) else (f"{kd + 1}", "")
                if vpc > 1:
                    suf = f"{suf}-V{kv + 1}" if suf else f"V{kv + 1}"
                    c["viagem_turno"] = kv + 1
                c["codigo"] = v["identificacao"] + (f"-{suf}" if suf else "")
                c["dias"] = dias
                if c["freq"] == "a3a2":
                    c["freq"] = "bissemanal" if kd else "trissemanal"
                c["frequencia"] = NOME_FREQ.get(c["freq"], c["freq"])
    if sem_veic:
        plano["alertas"].append(f"{sem_veic} conjunto(s) de circuitos sem veículo/equipe "
                                "(códigos X..): falta frota.")
    circuitos.sort(key=lambda c: c["codigo"])
    return circuitos


def inicio_padrao(T):
    if T.limite is not None:
        c = T.limite.representative_point()
        return (c.x, c.y)
    return None


def setorizar(p, servicos, lote, T, params=None, rotear=True, progresso=None, cancelado=None):
    """Planeja, divide, codifica e roteiriza cada serviço. params: {serviço: parâmetros}
    (os do dimensionamento na tela); sem eles, os padrões do edital.
    Devolve {servico: {"plano", "circuitos", "tipo"}}."""
    params = params or {}
    res = {}
    rede = None
    for c in servicos:
        par = params.get(c) or DM.padrao(p, c, lote)
        if not par:
            continue
        tipo = par["tipo"]
        plano = planejar(T, tipo, par, mecanizada=vias_da_mecanizada(T, p, lote))
        if not plano["circuitos"]:
            continue
        circ = dividir(T, plano)
        codigos(p, c, lote, plano, circ)
        if plano.get("modo") == DM.POR_DISTANCIA:
            _contas_distancia(T, plano, [ci for ci in circ if ci["idx"]])
        if rotear and tipo != "zona":
            if rede is None:
                rede = RT.Rede(T.segs)
            ini = inicio_padrao(T)
            a_pe = tipo == "varricao"
            # 1 varredor por circuito com 2 sarjetas: cada rua na ida (um lado) e na volta
            sarjeta = a_pe and bool(por_varredor(plano["par"])) and lados(plano["par"]) == 2
            dup = 0
            if tipo == "varricao" and not por_varredor(plano["par"]):
                dup = max(1, int(plano["par"]["varredores"]) // max(1, int(plano["par"]["equipes"])) // 2)
            for k, ci in enumerate(circ):
                if cancelado and cancelado():
                    raise InterruptedError("Cancelado.")
                if progresso:
                    progresso(f"Ordem de passagem {c}: circuito {k + 1}/{len(circ)}…", k, len(circ))
                if a_pe:      # a equipe começa no próprio circuito (é levada até lá)
                    m = ci["vias_geom"].centroid
                    r = RT.rota(rede, ci["idx"], (m.x, m.y), a_pe=True, por_sarjeta=sarjeta)
                else:
                    r = RT.rota(rede, ci["idx"], ini)
                ci["rota"] = r
                ci["itinerario"] = RT.itinerario(T.segs, r["passos"], dup)
                # no mapa cada via aparece uma vez (sem linha em cima de linha)
                ci["itinerario_mapa"] = RT.itinerario(T.segs, RT.passos_unicos(r["passos"]), dup)
                ci["km_desloc"] = r["km_deslocamento"]
        if tipo == "varricao":
            # com 2 sarjetas por rua, o varredor anda 2× o km de rua varrendo
            fator = 2 if (por_varredor(plano["par"]) and lados(plano["par"]) == 2) else 1
            longe = [ci for ci in circ if ci.get("km_desloc", 0) > 0.8 * ci["km"] * fator]
            if longe:
                # por distância os afastados são espalhados mesmo: aviso só para quem planeja
                onde = "avisos_internos" if plano.get("modo") == DM.POR_DISTANCIA else "alertas"
                plano[onde].append(
                    f"{len(longe)} circuito(s) a pé andam mais sem varrer do que varrendo "
                    f"({', '.join(ci.get('codigo', '') for ci in longe[:4])}"
                    f"{'…' if len(longe) > 4 else ''}): bairros com muitas ruas sem saída ou "
                    "espalhadas — conferir no mapa; pode valer levar a equipe de carro.")
        for ci in circ:
            ci["nome"] = " + ".join(ci["nomes"][:3]) + ("…" if len(ci["nomes"]) > 3 else "")
            if ci["nome"] == "Município" or not ci["nome"]:
                ci["nome"] = _ruas(T, ci["idx"])
            ci["ruas"] = _ruas(T, ci["idx"], 5)
            ci["horas"] = _horas(plano, ci)
        res[c] = {"plano": plano, "circuitos": circ, "tipo": tipo}
    return res


def _viagens(plano, ci):
    """Viagens do caminhão no circuito: t por coleta ÷ t por viagem (arredonda para cima)."""
    tv = DM.t_viagem_efetiva(plano["par"])
    return max(1, math.ceil(ci["t"] / tv - 0.05)) if tv and ci.get("t") else None


def _horas(plano, ci):
    par, tipo = plano["par"], plano["tipo"]
    if tipo == "coleta":
        # com 1 circuito por viagem, o tempo fora do circuito do turno é repartido entre eles
        return ci["km"] / float(par["velocidade_kmh"]) + \
            float(par["improdutivo_h"]) / plano.get("vpc", 1) + ci.get("km_desloc", 0) / 20.0
    return None


# ------------------------------------------------------------------ resumo / gravar
def resumo(res):
    """Linhas por serviço para a tela e o relatório."""
    out = []
    for c, r in res.items():
        pl, circ = r["plano"], r["circuitos"]
        por_f = defaultdict(int)
        for ci in circ:
            por_f[ci.get("frequencia") or ci["freq"]] += 1
        km = [ci["km"] for ci in circ] or [0]
        out.append({"servico": c, "tipo": r["tipo"], "circuitos": len(circ),
                    "por_frequencia": dict(por_f), "km_min": min(km), "km_max": max(km),
                    "km_medio": sum(km) / len(km), "cap_km": pl["cap_km"],
                    "cap_t": pl["cap_t"], "slots": pl["slots"],
                    "slots_usados": pl.get("slots_usados"), "grupos": len(pl["grupos"]),
                    "km_vias": pl["km_vias"], "alertas": list(pl["alertas"]),
                    "km_desloc": sum(ci.get("km_desloc", 0) for ci in circ)})
    return out


CAMPOS_SETORES = [("bairros", ogr.OFTString), ("veiculo", ogr.OFTString),
                  ("km", ogr.OFTReal), ("km_desloc", ogr.OFTReal), ("t_coleta", ogr.OFTReal),
                  ("horas", ogr.OFTReal), ("viagens", ogr.OFTInteger), ("origem", ogr.OFTString)]
CAMPOS_ROTAS = [("via", ogr.OFTString), ("tipo", ogr.OFTString), ("dupla", ogr.OFTInteger),
                ("km", ogr.OFTReal), ("origem", ogr.OFTString)]


def gravar(gpkg, p, res):
    """Grava os circuitos (setores) e a ordem de passagem (rotas: um trecho por linha,
    na ordem) no mapa do plano, trocando o que o app gravou antes. Devolve o nº de
    circuitos."""
    ds = ogr.Open(gpkg, 1)
    for nome, campos in (("setores", CAMPOS_SETORES), ("rotas", CAMPOS_ROTAS)):
        lyr = ds.GetLayerByName(nome)
        if lyr is None:
            continue
        defn = lyr.GetLayerDefn()
        for k, t in campos:
            if defn.GetFieldIndex(k) < 0:
                lyr.CreateField(ogr.FieldDefn(k, t))
        lyr.SetAttributeFilter("origem = 'App_Qgis'")
        for fid in [f.GetFID() for f in lyr]:
            lyr.DeleteFeature(fid)
        lyr.SetAttributeFilter(None)
    ls, lr = ds.GetLayerByName("setores"), ds.GetLayerByName("rotas")
    n = 0

    def put(f, campos):
        d = f.GetDefnRef()
        for k, v in campos.items():
            if d.GetFieldIndex(k) >= 0 and v is not None:
                f.SetField(k, v)

    ds.StartTransaction()
    for c, r in res.items():
        pl = r["plano"]
        obs = ("Gerado pelo App_Qgis: dimensionamento pela frota/jornada/frequência do edital, "
               "divisão por bairros (IBGE/OSM) e ordem de passagem calculada. Revisar.")
        for ci in r["circuitos"]:
            if ci["geom"] is not None and ls is not None:
                f = ogr.Feature(ls.GetLayerDefn())
                f.SetGeometry(ogr.ForceToMultiPolygon(ogr.CreateGeometryFromWkb(ci["geom"].wkb)))
                put(f, {"codigo": ci["codigo"], "nome": ci["nome"][:250], "servico": c,
                        "frequencia": ci.get("frequencia", "")[:250], "turno": ci.get("turno"),
                        "dias": ci.get("dias"), "observacao": obs, "origem": "App_Qgis",
                        "bairros": ", ".join(ci["nomes"])[:250], "veiculo": ci.get("veiculo"),
                        "km": round(ci["km"], 2), "km_desloc": round(ci.get("km_desloc", 0), 2),
                        "t_coleta": round(ci["t"], 2) if r["tipo"] == "coleta" else None,
                        "horas": round(ci["horas"], 2) if ci.get("horas") else None,
                        "viagens": _viagens(pl, ci) if r["tipo"] == "coleta" else None})
                ls.CreateFeature(f)
            if lr is None:
                continue
            itin = ci.get("itinerario_mapa") or ci.get("itinerario")
            if itin:
                for it in itin:
                    fr = ogr.Feature(lr.GetLayerDefn())
                    fr.SetGeometry(ogr.ForceToMultiLineString(
                        ogr.CreateGeometryFromWkb(it["geom"].wkb)))
                    put(fr, {"codigo": ci["codigo"], "setor": ci["codigo"], "servico": c,
                             "turno": ci.get("turno"), "ordem": it["ordem"],
                             "via": it["via"][:250],
                             "tipo": "servico" if it["servico"] else "deslocamento",
                             "dupla": it["dupla"] or None, "km": round(it["km"], 3),
                             "observacao": ("" if it["servico"] else
                                            "deslocamento sem serviço (via já feita ou ligação)"),
                             "origem": "App_Qgis"})
                    lr.CreateFeature(fr)
            elif ci.get("vias_geom") is not None:
                fr = ogr.Feature(lr.GetLayerDefn())
                fr.SetGeometry(ogr.ForceToMultiLineString(
                    ogr.CreateGeometryFromWkb(ci["vias_geom"].wkb)))
                put(fr, {"codigo": ci["codigo"], "setor": ci["codigo"], "servico": c,
                         "turno": ci.get("turno"), "tipo": "servico",
                         "km": round(ci["km"], 3), "origem": "App_Qgis",
                         "observacao": "Vias da área (sem ordem de passagem)."})
                lr.CreateFeature(fr)
        n += len(r["circuitos"])
    ds.CommitTransaction()
    ds = None
    return n


def planilha(destino, res, nomes_servicos=None):
    """Planilha do dimensionamento, dos circuitos e dos itinerários (ordem de passagem)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Dimensionamento"
    ws.append(["Serviço", "Item", "Valor"])
    for c, r in res.items():
        pl = r["plano"]
        nm = (nomes_servicos or {}).get(c, "")
        ws.append([f"{c} {nm}", "Tipo", DM.ROTULOS_TIPO.get(r["tipo"], r["tipo"])])
        for k, rot, _ in DM.CAMPOS.get(r["tipo"], []):
            if k in pl["par"]:
                ws.append([c, rot, pl["par"][k]])
        for lin in DM.resumo_parametros(pl["par"]):
            ws.append([c, "Conta", lin])
        ws.append([c, "Vias do serviço (km)", round(pl["km_vias"], 1)])
        ws.append([c, "Circuitos", len(r["circuitos"])])
        ws.append([c, "Veículos/equipes-turno usados", f"{pl.get('slots_usados', 0):.1f} de {pl['slots']}"])
        for lin in pl.get("contas") or []:
            ws.append([c, "Conta", lin])
        for a in pl["alertas"] + (pl.get("avisos_internos") or []):
            ws.append([c, "ALERTA", a])
        ws.append([])
    wc = wb.create_sheet("Circuitos")
    wc.append(["Serviço", "Circuito", "Veículo/equipe", "Turno", "Frequência", "Dias",
               "Bairros", "Principais vias", "km de serviço", "km de deslocamento",
               "t por coleta", "Viagens", "Horas estimadas"])
    for c, r in res.items():
        for ci in r["circuitos"]:
            wc.append([c, ci["codigo"], ci.get("veiculo"), ci.get("turno"), ci.get("frequencia"),
                       ci.get("dias"), ", ".join(ci["nomes"]), ci.get("ruas"),
                       round(ci["km"], 2), round(ci.get("km_desloc", 0), 2),
                       round(ci["t"], 2) if r["tipo"] == "coleta" else None,
                       _viagens(r["plano"], ci) if r["tipo"] == "coleta" else None,
                       round(ci["horas"], 2) if ci.get("horas") else None])
    wi = wb.create_sheet("Itinerários")
    wi.append(["Serviço", "Circuito", "Ordem", "Via", "Tipo", "Dupla", "km"])
    for c, r in res.items():
        for ci in r["circuitos"]:
            for it in ci.get("itinerario") or []:
                wi.append([c, ci["codigo"], it["ordem"], it["via"],
                           "serviço" if it["servico"] else "deslocamento",
                           it["dupla"] or None, round(it["km"], 3)])
    abas = [ws, wc, wi]
    piso = [(c, x) for c, r in res.items() for x in r["plano"].get("conferir") or []]
    if piso:
        wp = wb.create_sheet("Conferir piso")
        wp.append(["Serviço", "Rua", "Bairro", "km", "Por que conferir"])
        for c, x in piso:
            wp.append([c, x["via"], x["bairro"], round(x["km"], 3), x["motivo"]])
        abas.append(wp)
    for w in abas:
        for cel in w[1]:
            cel.font = Font(bold=True)
        w.freeze_panes = "A2"
    wb.save(destino)
    return destino
