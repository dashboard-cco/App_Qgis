# -*- coding: utf-8 -*-
"""
Separa os circuitos mistos de um plano de coleta (P1/P2), como pede o Roteiro SLU 2026
(item 2.4.3: não pode haver circuito misto). Decisão do usuário: docs/decision-2026-12-02-
mistos-conteineres.md.

  1. Contêineres (dos mistos e dos ponto a ponto atuais) viram circuitos de munk só de
     contêineres: os diários continuam diários; os demais viram pares alternados
     seg-qua-sex / ter-qui-sáb, um par por munk, para nenhum munk ficar com dia vazio.
     Os circuitos são equilibrados pelo TEMPO: contêineres × 6 min + deslocamento pela
     malha viária (velocidade da via, até 77 km/h). Sem polilinha; início e fim no 1º e
     no último contêiner; polígono = buffer de 20 m (itens 4.2.1.1 a 4.2.1.4).
  2. O porta a porta do misto vira um circuito porta a porta (código novo) e é equilibrado
     em km com os vizinhos porta a porta que coletam nos mesmos dias.
Grava uma CÓPIA do .gdb (o original não muda) e valida a cópia.
"""
import heapq
import math
import os
import shutil
from collections import Counter, defaultdict

import numpy as np
import shapely
from osgeo import gdal, ogr
from shapely.geometry import MultiPoint, MultiPolygon, Point
from shapely.ops import unary_union
from shapely.strtree import STRtree

try:
    from .. import edital_slu as E
    from .. import escala as ESC
    from ..setorizacao import bissecao
    from . import redesenho as RD
    from . import slu
except ImportError:  # testes fora do pacote
    import edital_slu as E
    import escala as ESC
    from setorizacao import bissecao
    import redesenho as RD
    import slu

# ---------------------------------------------------------------- parâmetros (decisões)
MIN_POR_CONTEINER = 6.0           # min para coletar um contêiner (usuário, 2026-12-02)
VEL_MAX_KMH = 77.0                # velocidade máxima do caminhão (usuário, 2026-12-02)
# sem maxspeed no OSM: limite do CTB (art. 61) pelo tipo de via
VEL_CTB_KMH = {"motorway": 80, "trunk": 80, "primary": 60, "secondary": 60,
               "tertiary": 40, "motorway_link": 60, "trunk_link": 60, "primary_link": 60,
               "secondary_link": 40, "tertiary_link": 40, "residential": 30,
               "unclassified": 30, "living_street": 20, "service": 20, "track": 20}
VEL_SEM_TIPO_KMH = 30.0
VEL_FORA_DA_REDE_KMH = 25.0       # sem caminho pela rede: linha reta × fator
FATOR_DESVIO = 1.4                # linha reta → caminho pelas ruas
LIMITE_BUSCA_S = 1200.0           # busca de caminho entre contêineres até 20 min
VIZINHOS_REDE = 15                # tempo pela rede até os 15 contêineres mais próximos
JORNADA_UTIL_H = ESC.JORNADA_H - 2.0   # jornada da 5x2 (8h24) − garagem, descarga e refeição
BUF_PONTO_A_PONTO = 20.0          # polígono do ponto a ponto (item 4.2.1.4)
DIST_VIZINHO = 1500.0             # porta a porta: vizinhos até 1,5 km
DIST_ENCOSTA = 50.0               # linha passa ao vizinho que tem linha a até 50 m (1 quadra)
TOL_EQUILIBRIO = 0.05             # porta a porta: ±5% do km médio
MAX_MOVIMENTOS = 4000
KM_DISTANTE = 15.0                # circuito a mais de 15 km (reta) da garagem é "distante"
T_VIAGEM_DISTANTE = 14.0          # distante: até 14 t por viagem (decisão do PM, 2026-12-02)
P_PESO_RD = 0.9                   # peso de referência: 90% dos dias abaixo dele
FATOR_ESPALHAR = 1.5              # porta a porta acima de 1,5 × o km típico é dividido em
                                  # partes de 1 dia cada (decisão do PM, 2026-12-02: opção 2)
AMOSTRA_M = 15.0                  # amostragem das linhas para refazer os polígonos
DIAS_DIARIO = (1, 1, 1, 1, 1, 1, 0)
DIAS_SQS = (1, 0, 1, 0, 1, 0, 0)
DIAS_TQS = (0, 1, 0, 1, 0, 1, 0)
TS_PORTA = {"P1": 0, "P2": 1}
TS_PONTO = {"P1": 5, "P2": 6}
EQUIP_CONTEINER = {"P1": 1, "P2": 3}       # 19 m³ c/ munk; 15 m³ c/ munk (LEV) — Anexo R
EQUIP_PORTA = {"P1": 0}                     # CC01: compactadores (usuário, 2026-12-02)


# ======================================================================= velocidade
def kmh_texto(v):
    """'60', '60 km/h', '40;60' → 60/40; vazio ou sem número → None."""
    if v in (None, ""):
        return None
    num = ""
    for ch in str(v):
        if ch.isdigit():
            num += ch
        elif num:
            break
    return float(num) if num else None


def velocidade_kmh(maxspeed, highway, vmax=VEL_MAX_KMH):
    """Velocidade da via: maxspeed do OSM, senão o limite do CTB pelo tipo; teto vmax."""
    v = kmh_texto(maxspeed) or VEL_CTB_KMH.get(highway or "", VEL_SEM_TIPO_KMH)
    return max(5.0, min(float(v), vmax))


def _ler_sem_geometria(path, campos):
    ds = gdal.OpenEx(path, gdal.OF_VECTOR)
    if ds is None:
        raise ValueError(f"Não consegui abrir {path}")
    lyr = ds.GetLayer(0)
    lyr.SetIgnoredFields(["OGR_GEOMETRY"])
    nomes = {lyr.GetLayerDefn().GetFieldDefn(i).GetName().lower(): i
             for i in range(lyr.GetLayerDefn().GetFieldCount())}
    out = []
    for f in lyr:
        out.append({c: (f.GetField(nomes[c.lower()]) if c.lower() in nomes else None)
                    for c in campos})
    return out


def tempos_trechos(rede, vias_osm_match, vias_osm, vmax=VEL_MAX_KMH):
    """Segundos para atravessar cada trecho da rede, na velocidade da via."""
    osm = {str(a["osm_id"]): (a["maxspeed"], a["highway"])
           for a in _ler_sem_geometria(vias_osm, ("osm_id", "maxspeed", "highway"))}
    casa = {a["ID"]: (str(a["osm_id_cand"]) if a["osm_id_cand"] else None, a["highway_cand"])
            for a in _ler_sem_geometria(vias_osm_match, ("ID", "osm_id_cand", "highway_cand"))}
    out = []
    for i, id_ in enumerate(rede.ids):
        oid, hw = casa.get(id_, (None, None))
        ms, hw2 = osm.get(oid, (None, None))
        out.append(rede.comp[i] / (velocidade_kmh(ms, hw or hw2, vmax) / 3.6))
    return out


# ======================================================================= tempos entre contêineres
def _no_da_rede(rede, p):
    i = int(rede.arvore.nearest(p))
    a, b = rede.no_xy[rede.u[i]], rede.no_xy[rede.v[i]]
    return rede.u[i] if (a[0] - p.x) ** 2 + (a[1] - p.y) ** 2 <= \
        (b[0] - p.x) ** 2 + (b[1] - p.y) ** 2 else rede.v[i]


def _busca(rede, tempo, origem, alvos, limite=LIMITE_BUSCA_S):
    """Dijkstra pelo tempo, na mão das vias, até achar todos os alvos (ou o limite)."""
    dist, fila, achou, falta = {origem: 0.0}, [(0.0, origem)], {}, set(alvos)
    while fila and falta:
        d, n = heapq.heappop(fila)
        if d > dist.get(n, math.inf):
            continue
        if d > limite:
            break
        if n in falta:
            achou[n] = d
            falta.discard(n)
        for viz, _, idx, _ in rede.adj[n]:
            nd = d + tempo[idx]
            if nd < dist.get(viz, math.inf):
                dist[viz] = nd
                heapq.heappush(fila, (nd, viz))
    return achou


class Tempos:
    """Tempo (s) entre contêineres: pela rede (só até os VIZINHOS mais próximos de cada um,
    que é o que a divisão e a rota usam), senão linha reta × desvio."""

    def __init__(self, xy, rede=None, tempo=None, vizinhos=VIZINHOS_REDE):
        self.xy = np.asarray(xy, dtype=float)
        self.m = {}
        n = len(self.xy)
        self.perto = []
        for k in range(n):
            d = np.hypot(*(self.xy - self.xy[k]).T)
            self.perto.append([int(j) for j in np.argsort(d)[1:vizinhos + 1]])
        if rede is not None and n:
            nos = [_no_da_rede(rede, Point(x, y)) for x, y in self.xy]
            por_no = defaultdict(list)
            for k, no in enumerate(nos):
                por_no[no].append(k)
            for k, no in enumerate(nos):
                alvos = {nos[j] for j in self.perto[k]}
                for no_alvo, t in _busca(rede, tempo, no, alvos, LIMITE_BUSCA_S).items():
                    for j in por_no[no_alvo]:
                        self.m[(k, j)] = t

    def t(self, i, j):
        if i == j:
            return 0.0
        if (i, j) in self.m:
            return self.m[(i, j)]
        d = float(np.hypot(*(self.xy[i] - self.xy[j])))
        return d * FATOR_DESVIO / (VEL_FORA_DA_REDE_KMH / 3.6)


def ordem_rota(ids, T):
    """Ordem de coleta (caminho aberto): vizinho mais próximo de cada início + 2-opt."""
    ids = list(ids)
    if len(ids) <= 2:
        return ids

    def custo(r):
        return sum(T.t(a, b) for a, b in zip(r[:-1], r[1:]))

    melhor = None
    for ini in ids:
        r, resto = [ini], set(ids) - {ini}
        while resto:
            nx = min(resto, key=lambda j: T.t(r[-1], j))
            r.append(nx)
            resto.discard(nx)
        if melhor is None or custo(r) < custo(melhor):
            melhor = r
    r = melhor
    mudou = True
    while mudou:
        mudou = False
        for i in range(1, len(r) - 1):
            for j in range(i + 1, len(r)):
                novo = r[:i] + r[i:j + 1][::-1] + r[j + 1:]
                if custo(novo) + 1e-6 < custo(r):
                    r, mudou = novo, True
    return r


def tempo_circuito_min(ids, T, min_cont=MIN_POR_CONTEINER):
    """Tempo do circuito (min) com a rota otimizada (usar no resultado final)."""
    r = ordem_rota(ids, T)
    desloc = sum(T.t(a, b) for a, b in zip(r[:-1], r[1:])) / 60.0
    return len(ids) * min_cont + desloc


def tempo_estimado_min(ids, T, min_cont=MIN_POR_CONTEINER):
    """Estimativa rápida (vizinho mais próximo a partir da ponta), para a busca."""
    ids = list(ids)
    if len(ids) < 2:
        return len(ids) * min_cont
    cen = T.xy[ids].mean(axis=0)
    r = [max(ids, key=lambda i: float(np.hypot(*(T.xy[i] - cen))))]
    resto = set(ids) - {r[0]}
    desloc = 0.0
    while resto:
        nx = min(resto, key=lambda j: T.t(r[-1], j))
        desloc += T.t(r[-1], nx)
        r.append(nx)
        resto.discard(nx)
    return len(ids) * min_cont + desloc / 60.0


# ======================================================================= divisão equilibrada
def particionar(ids, T, k, min_cont=MIN_POR_CONTEINER, max_iter=3000):
    """k grupos de contêineres, vizinhos, com tempos parecidos (minimiza o maior tempo):
    bisseção pelo peso e depois troca contêineres da divisa do grupo mais demorado."""
    ids = list(ids)
    if k <= 1 or len(ids) <= k:
        return [ids] if k <= 1 else [[i] for i in ids] + [[] for _ in range(k - len(ids))]
    xy = T.xy[ids]
    rot = bissecao(xy, np.ones(len(ids)), k)
    grupos = [[ids[j] for j in range(len(ids)) if rot[j] == g] for g in range(k)]
    rapido = _equilibrar_grupos(grupos, T, lambda g: tempo_estimado_min(g, T, min_cont),
                                max_iter)
    # acabamento com o tempo da rota otimizada (o que vai para o relatório)
    return _equilibrar_grupos(rapido, T, lambda g: tempo_circuito_min(g, T, min_cont),
                              ITER_ACABAMENTO)


ITER_ACABAMENTO = 80


def _equilibrar_grupos(grupos, T, tempo_fn, max_iter):
    """Troca contêineres da divisa entre grupos vizinhos enquanto a soma dos desvios²
    em relação à média diminui: todo grupo acima da média cede para um vizinho mais leve."""
    grupos = [list(g) for g in grupos]
    cache = {}

    def tempo(g):
        chave = tuple(sorted(g))
        if chave not in cache:
            cache[chave] = tempo_fn(g) if g else 0.0
        return cache[chave]

    for _ in range(max_iter):
        ts = [tempo(g) for g in grupos]
        media = sum(ts) / len(ts)
        dono = {c: n for n, g in enumerate(grupos) for c in g}
        feito = False
        for gi in sorted(range(len(grupos)), key=lambda i: -ts[i]):
            if ts[gi] <= media or len(grupos[gi]) < 2:
                break
            cand = []
            for c in grupos[gi]:
                for j in T.perto[c]:
                    h = dono.get(j)
                    if h is not None and h != gi and ts[h] < ts[gi]:
                        cand.append((T.t(c, j), c, h))
                        break
            cand.sort()
            for _, c, h in cand[:12]:
                novo_g = [x for x in grupos[gi] if x != c]
                novo_h = grupos[h] + [c]
                antes = (ts[gi] - media) ** 2 + (ts[h] - media) ** 2
                depois = (tempo(novo_g) - media) ** 2 + (tempo(novo_h) - media) ** 2
                if depois < antes - 1e-6:
                    grupos[gi], grupos[h] = novo_g, novo_h
                    feito = True
                    break
            if feito:
                break
        if not feito:
            break
    return grupos


def parear(grupos, T):
    """Pares de grupos vizinhos (o mesmo munk faz SQS e TQS)."""
    cen = [T.xy[g].mean(axis=0) if g else np.zeros(2) for g in grupos]
    livres = set(range(len(grupos)))
    pares = []
    while len(livres) > 1:
        a = min(livres)
        livres.discard(a)
        b = min(livres, key=lambda j: float(np.hypot(*(cen[a] - cen[j]))))
        livres.discard(b)
        pares.append((a, b))
    if livres:
        pares.append((livres.pop(), None))
    return pares


# ======================================================================= porta a porta
def _km(linhas):
    return sum(x[0].length for x in linhas if x[1] != 1) / 1000.0


def equilibrar_porta(circs, tol=TOL_EQUILIBRIO, max_mov=MAX_MOVIMENTOS):
    """circs: {codigo: [(geom, desloc, fid)]} do mesmo grupo (mesmos dias, vizinhos).
    Passa linhas de coleta da divisa do maior para o menor vizinho até ±tol do km médio.
    Devolve {fid: codigo_novo} das linhas que mudaram de circuito."""
    if len(circs) < 2:
        return {}
    cods = list(circs)
    alvo = sum(_km(circs[c]) for c in cods) / len(cods)
    mov = {}
    for _ in range(max_mov):
        kms = {c: _km(circs[c]) for c in cods}
        arv = {c: STRtree([x[0] for x in circs[c]]) for c in cods if circs[c]}
        melhor = None
        # do mais pesado para o mais leve: se o mais pesado não encosta num vizinho mais
        # leve, tenta o seguinte acima do alvo
        for h in sorted(cods, key=lambda c: -kms[c]):
            if kms[h] <= alvo * (1 + tol):
                break
            for k, (g, d, fid) in enumerate(circs[h]):
                if d == 1:
                    continue
                for c, t in arv.items():
                    if c == h or kms[c] >= kms[h] - g.length / 1000.0:
                        continue
                    dd = g.distance(t.geometries[t.nearest(g)])
                    if dd <= DIST_ENCOSTA and (melhor is None or kms[c] < melhor[0]):
                        melhor = (kms[c], k, c, h)
            if melhor is not None:
                break
        if melhor is None:
            break
        _, k, c, h = melhor
        item = circs[h].pop(k)
        circs[c].append(item)
        mov[item[2]] = c
    return mov


def padroes_dias(dias):
    """Mesmos dias deslocados dentro de seg–sáb (frequência e espaçamento iguais); o
    primeiro é o próprio padrão. Domingo fica como está. Ex.: só seg → seg, ter, …, sáb."""
    uteis = tuple(dias[:6])
    out = []
    for s in range(6):
        p = uteis[-s:] + uteis[:-s] if s else uteis
        p = tuple(p) + tuple(dias[6:])
        if p not in out:
            out.append(p)
    return out


def dividir_linhas(linhas, k):
    """Divide [(geom, desloc, fid)] em k partes vizinhas com o mesmo km de coleta
    (bisseção pelo eixo mais comprido; deslocamento pesa 0)."""
    if k <= 1 or len(linhas) < 2:
        return [list(linhas)]
    pts = np.array([(g.interpolate(0.5, normalized=True).x,
                     g.interpolate(0.5, normalized=True).y) for g, _, _ in linhas])
    pesos = np.array([0.0 if d == 1 else g.length for g, d, _ in linhas])
    rot = bissecao(pts, pesos, min(k, len(linhas)))
    partes = [[] for _ in range(int(rot.max()) + 1)]
    for r, x in zip(rot, linhas):
        partes[int(r)].append(x)
    return [p for p in partes if p]


def pontas(linhas):
    """1º e último ponto de uma lista de linhas (que podem vir multipart)."""
    partes = [p for g in linhas for p in getattr(g, "geoms", [g]) if not p.is_empty]
    if not partes:
        return None, None
    return Point(partes[0].coords[0]), Point(partes[-1].coords[-1])


def ponto_no_circuito(p, linhas, area=None):
    """Início/fim sobre as linhas do circuito e dentro do seu polígono (a ponta da linha
    pode cair na divisa com o vizinho). Devolve o próprio p se já estiver certo."""
    from shapely.ops import nearest_points
    ml = unary_union(linhas)                     # linhas podem vir multipart
    if ml.is_empty:
        return p
    dentro = area is None or area.buffer(-PRECISAO_M * 10).contains(p)
    if p.distance(ml) <= TOL_PONTO_M and dentro:
        return p
    if area is not None:
        ml_dentro = ml.intersection(area.buffer(-1.0))
        if not ml_dentro.is_empty:
            ml = ml_dentro
    return nearest_points(ml, p)[0]


# ======================================================================= RD real
def ler_rd(path, codigos):
    """RDs reais (TabelaPadrão.xlsx) dos circuitos pedidos, pelo planos/historico.py:
    {codigo: {trab (h, sem refeição), improd, peso, peso_viagem (t, percentil 90), …}}."""
    try:
        from ..planos import historico as H
    except ImportError:
        from planos import historico as H
    circ = H.ler(path)["circuitos"]
    return {int(c): circ[str(c)] for c in codigos if str(c) in circ}


def garagens_no_crs(garagens, wkt):
    """[(lat, lon)] em WGS84 → [Point] no CRS do plano."""
    from osgeo import osr
    src = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst = osr.SpatialReference()
    dst.ImportFromWkt(wkt)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(src, dst)
    out = []
    for g in garagens:
        lat, lon = (float(x) for x in (g.split(",") if isinstance(g, str) else g))
        out.append(Point(*tr.TransformPoint(lon, lat)[:2]))
    return out


T_FORA_CIRCUITO_H = 2.0           # garagem, descarga e refeição (8h24 − 6h24 úteis)


def historico_para_copia(h, resultado, min_cont=MIN_POR_CONTEINER):
    """Histórico (planos/historico.ler) válido para a cópia: os códigos novos não estão nos
    RDs. Porta a porta herda o RD do misto de origem menos o tempo dos contêineres que saíram;
    circuito de contêiner novo usa o tempo calculado aqui + o tempo fora do circuito.
    Sem isso o ajuste de frota estima pelo km (5 km/h) e corta os circuitos distantes."""
    import copy
    h = copy.deepcopy(h)
    circ = h["circuitos"]
    tira = resultado.get("conteineres_por_misto") or {}
    for c, x in (resultado.get("porta_a_porta_novos") or {}).items():
        base = circ.get(str(c))
        if not base:
            continue
        d = copy.deepcopy(base)
        menos = int(tira.get(str(c), tira.get(c, 0)) or 0) * min_cont / 60
        for k in ("trab", "prod"):
            if d.get(k) is not None:
                d[k] = max(0.5, d[k] - menos)
        circ[str(x)] = d
    for n in resultado.get("circuitos_conteiner") or []:
        circ.setdefault(str(n["codigo"]), {
            "n": 0, "trab": n["tempo_min"] / 60 + T_FORA_CIRCUITO_H, "prod": n["tempo_min"] / 60,
            "improd": T_FORA_CIRCUITO_H, "peso": None, "viagens": 1, "peso_viagem": None,
            "extra_pct": 0.0})
    return h


def frota_edital(gdb_atual, saida_gdb):
    """Veículos por tipo e turno da cópia × edital (planos/frota.comparar, que conta um
    veículo para dois circuitos do mesmo turno sem horários sobrepostos). Serviço e lote
    vêm do plano original (o nome da cópia pode não ter o número do lote no fim)."""
    try:
        from ..planos import estrutura, frota as F, perfil
    except ImportError:
        from planos import estrutura, frota as F, perfil
    p = perfil.perfil_slu_df()
    r = F.comparar(p, saida_gdb, servicos=estrutura.servicos_do_arquivo(p, gdb_atual),
                   lote=F.lote_do_arquivo(p, gdb_atual))
    return [{k: l.get(k) for k in ("codigo", "nome", "turno", "plano", "edital", "situacao")}
            for l in r["linhas"] if l.get("categoria") == "equipamento"]


def partes_distante(rd, t_viagem=T_VIAGEM_DISTANTE):
    """Circuito distante (decisão do PM, opção 1): fica inteiro mesmo com hora extra, para
    seguir a frota do edital; só divide se o peso passar de t_viagem. Sem RD: inteiro."""
    if not rd or not rd.get("peso_viagem"):
        return 1
    return max(1, math.ceil(rd["peso_viagem"] * rd.get("viagens", 1) / t_viagem - 1e-9))


def deve_espalhar(km, alvo_km, padroes, equip):
    """Porta a porta grande (> FATOR_ESPALHAR × o típico) com outro dia possível. O código
    do compactador é 0: "sem equipamento" é None, não 0."""
    return bool(alvo_km) and km > alvo_km * FATOR_ESPALHAR and len(padroes) > 1         and equip is not None


def escolher_dias(n, padroes, carga):
    """n partes: a 1ª fica no padrão original; as demais vão para os padrões com menos
    veículos em uso (carga = veículos por dia, atualizada aqui)."""
    escolha = [padroes[0]]
    livres = list(padroes[1:])
    for _ in range(n - 1):
        p = min(livres, key=lambda q: (max(c for c, s in zip(carga, q) if s), livres.index(q)))
        livres.remove(p)
        escolha.append(p)
    for p in escolha[1:]:
        for d, s in enumerate(p):
            carga[d] += s
    return escolha


def repartir_area(area, linhas_por_dono):
    """Polígonos sem sobreposição dentro de 'area': cada ponto vai para o dono da linha
    mais próxima (Voronoi de pontos das linhas)."""
    pts, dono = [], []
    for d, ls in linhas_por_dono.items():
        for g in ls:
            # 1 m para dentro das pontas: a ponta é dividida com o circuito vizinho, e a
            # divisa tem de cair nela (senão o começo da linha fica no polígono do outro)
            folga = min(1.0, g.length / 4)
            n = max(2, int(g.length // AMOSTRA_M) + 1)
            for s in np.linspace(folga, g.length - folga, n):
                pts.append(g.interpolate(s))
                dono.append(d)
    if not pts:
        return {}
    celulas = shapely.voronoi_polygons(MultiPoint(pts), extend_to=area)
    arv = STRtree(pts)
    partes = defaultdict(list)
    for cel in celulas.geoms:
        ix = arv.query(cel, predicate="contains")
        if len(ix):
            partes[dono[int(ix[0])]].append(cel)
    out = {}
    for d, cs in partes.items():
        # + faixa estreita nas próprias linhas: onde linhas de dois circuitos se cruzam, o
        # corte passaria no meio e deixaria um pedaço de linha fora do seu polígono
        regiao = unary_union(cs).intersection(area)
        fora = unary_union(linhas_por_dono.get(d, [])).difference(regiao)
        faixa = fora.buffer(FAIXA_LINHA_M) if not fora.is_empty else None
        out[d] = _so_poligonos(shapely.make_valid(
            unary_union([regiao, faixa]) if faixa is not None else regiao))
    return out


FAIXA_LINHA_M = 0.75
TOL_PONTO_M = 0.005               # metade da tolerância do validador (1 cm)


PRECISAO_M = 0.001               # grade de 1 mm: o .gdb arredonda as coordenadas


def _so_poligonos(g):
    """MultiPolygon válido só com as partes de área (sobras de linha/ponto saem), já na
    grade de 1 mm (sem isso o arredondamento do .gdb cria autointerseção no anel)."""
    g = shapely.make_valid(shapely.set_precision(g, PRECISAO_M))
    partes = []
    for x in getattr(g, "geoms", [g]):
        if x.geom_type == "Polygon" and x.area > 0:
            partes.append(x)
        elif x.geom_type == "MultiPolygon":
            partes.extend(p for p in x.geoms if p.area > 0)
    return MultiPolygon(partes)


# ======================================================================= auxiliares
def _dias(a):
    return tuple(1 if a.get(d) else 0 for d in E.DIAS_CAMPOS)


def _ts(a):
    return a.get("id_tipo_servico")


def _codigo_livre(usados, lote, ts, meio):
    meio = str(meio).zfill(2)[-2:]
    for n in range(100):
        c = int(f"{lote}{ts}{meio}{n:02d}")
        if c not in usados:
            usados.add(c)
            return c
    c = max(usados) + 1
    usados.add(c)
    return c


def prefixo_nome(nome, codigo):
    """'Asa Sul 190516 D1' → 'Asa Sul' (no Plano Piloto o nome começa por Asa Norte/Sul)."""
    nome = str(nome or "")
    i = nome.find(str(codigo))
    if i <= 0:
        return None
    return nome[:i].strip() or None


def _nome(servico, codigo, dias, ra, prefixo=None):
    try:
        return E.nome_circuito(servico, codigo, dias, 0, codigo_ra=ra,
                               nome_ra=prefixo if ra == 1 else None)
    except ValueError:
        return None


def _carga_por_dia(pols, equip, turno="Diurno"):
    por_dia = [0] * 7
    for _, a in pols:
        if a.get("id_tipo_equipamento") == equip and (a.get("turno") or "Diurno") == turno:
            for d, s in enumerate(_dias(a)):
                por_dia[d] += s
    return por_dia


def _pico_por_dia(pols, equip, turno="Diurno"):
    return max(_carga_por_dia(pols, equip, turno))


# ======================================================================= principal
def slu_separar_mistos(gdb_atual, saida_gdb, rede_gdb=None, vias_osm_match=None, vias_osm=None,
                       rede_camada="ArquivoRua", sentidos=None, servico=None, lote=None,
                       veiculos_conteiner=None, min_por_conteiner=MIN_POR_CONTEINER,
                       vel_max_kmh=VEL_MAX_KMH, km_alvo_porta=None, garagens=None,
                       tabela_rd=None, km_distante=KM_DISTANTE,
                       t_viagem_distante=T_VIAGEM_DISTANTE, sobrescrever=False, validar=True):
    """Separa os circuitos mistos (Roteiro SLU 2026) numa cópia do plano. Ver o módulo."""
    servico, lote = slu._servico_lote_de_gdb(gdb_atual, servico, lote)
    if servico not in TS_PORTA:
        raise ValueError(f"Só coleta convencional/seletiva (P1/P2); recebi {servico}.")
    ts_porta, ts_ponto = TS_PORTA[servico], TS_PONTO[servico]
    ts_misto = {"P1": 8, "P2": 9}[servico]
    eq_cont = EQUIP_CONTEINER[servico]
    lote_cod = E.lote_codigo(servico, lote)
    avisos = []

    campos_pol = ["codigo_circuito", "codigo_ra", "nome_circuito", "horario_inicio",
                  "horario_termino", "frequencia", "id_tipo_servico", "id_tipo_equipamento",
                  "local_pesagem", "local_destinacao", "turno", "ciclo", "flag_semana",
                  "enderecamento"] + E.DIAS_CAMPOS
    pols = RD._ler(gdb_atual, "lm_area_circuito_planejado", campos_pol)
    lins = RD._ler(gdb_atual, "st_circuito_planejado", ("codigo_circuito", "deslocamento"))
    pts = RD._ler(gdb_atual, "st_circuito_inicio_fim", ("codigo_circuito", "tipo"))
    conts = RD._ler(gdb_atual, "st_conteiner", ("codigo_circuito", "codigo_conteiner"))
    por_cod = {a["codigo_circuito"]: (g, a) for g, a in pols}
    # misto pelo tipo de serviço ou pelo código (2º dígito 8/9 com tipo porta a porta também
    # precisa de código porta a porta)
    mistos = [c for c, (_, a) in por_cod.items()
              if _ts(a) == ts_misto or str(c)[1:2] == str(ts_misto)]
    pontos_ant = [c for c, (_, a) in por_cod.items() if _ts(a) == ts_ponto]
    if not mistos and not pontos_ant:
        return {"success": True, "mensagem": "Plano sem circuitos mistos nem ponto a ponto.",
                "mistos": 0}

    # ------------------------------------------------ contêineres a redistribuir
    origem = set(mistos) | set(pontos_ant)
    cts = [(g, a) for g, a in conts if a["codigo_circuito"] in origem]
    diario = [len([1 for s in _dias(por_cod[a["codigo_circuito"]][1]) if s]) >= 6
              for _, a in cts]
    xy = [(g.x, g.y) for g, _ in cts]
    rede = tempo = None
    if rede_gdb:
        rede = RD.Rede(rede_gdb, rede_camada, sentidos)
        tempo = tempos_trechos(rede, vias_osm_match, vias_osm, vel_max_kmh) \
            if vias_osm_match and vias_osm else [c / (VEL_SEM_TIPO_KMH / 3.6) for c in rede.comp]
    else:
        avisos.append("Sem rede viária: tempo entre contêineres pela linha reta × 1,4 a "
                      f"{VEL_FORA_DA_REDE_KMH:.0f} km/h.")
    T = Tempos(xy, rede, tempo)

    # ------------------------------------------------ quantos munks
    restantes = [(g, a) for g, a in pols if a["codigo_circuito"] not in origem]
    edital = (E.FROTA_ANEXO_R.get((servico, lote)) or {}).get(eq_cont, {}).get("Diurno", 0)
    livres = edital - _pico_por_dia(restantes, eq_cont)
    V = veiculos_conteiner or max(1, livres)
    idx_d = [k for k in range(len(cts)) if diario[k]]
    idx_a = [k for k in range(len(cts)) if not diario[k]]
    D = 0
    if idx_d:
        # munks para os diários: tempo total (coleta + ida ao vizinho mais próximo) ÷ jornada
        desl = sum(min((T.t(k, j) for j in T.perto[k] if j in set(idx_d)), default=0.0)
                   for k in idx_d) / 60.0
        D = max(1, math.ceil((len(idx_d) * min_por_conteiner + desl) / 60.0
                             / JORNADA_UTIL_H - 0.05))
    grupos_d = particionar(idx_d, T, D, min_por_conteiner) if D else []
    # diários: mais um munk enquanto algum circuito passar da jornada útil
    while grupos_d and D < len(idx_d) and max(
            tempo_circuito_min(g, T, min_por_conteiner) for g in grupos_d) > JORNADA_UTIL_H * 60:
        D += 1
        grupos_d = particionar(idx_d, T, D, min_por_conteiner)
    va = max(1, V - D) if idx_a else 0
    if D + va > livres:
        avisos.append(f"Os contêineres precisam de {D + va} munk(s) no diurno ({D} diário(s), "
                      f"{va} em pares alternados) e o edital tem {max(0, livres)} livre(s) de "
                      f"{edital} (os demais já fazem outros circuitos): ponto para o órgão.")
    grupos_a = particionar(idx_a, T, 2 * va, min_por_conteiner) if idx_a else []
    pares = parear(grupos_a, T) if grupos_a else []

    # ------------------------------------------------ porta a porta dos mistos
    usados = {int(c) for c in por_cod}
    novo_cod = {}
    eq_porta = EQUIP_PORTA.get(servico)
    if eq_porta is None:
        cont_eq = Counter(a["id_tipo_equipamento"] for _, a in pols
                          if _ts(a) == ts_porta and a["id_tipo_equipamento"] != eq_cont)
        eq_porta = cont_eq.most_common(1)[0][0] if cont_eq else None
    for c in mistos:
        s = str(c)
        cand = int(f"{s[0]}{ts_porta}{s[2:]}")
        novo_cod[c] = cand if cand not in usados else _codigo_livre(usados, s[0], ts_porta, s[2:4])
        usados.add(novo_cod[c])
    lin_por = defaultdict(list)
    for g, a in lins:
        lin_por[a["codigo_circuito"]].append((g, a["deslocamento"], a["_fid"]))
    equilibrio, mov_linhas, areas_novas, linhas_finais = [], {}, {}, {}
    # km típico do porta a porta (mediana dos que não vêm de misto): o que passar de
    # FATOR_ESPALHAR × isso é dividido em partes de 1 dia cada (opção 2 do PM)
    kms_porta = sorted(_km(lin_por.get(c, [])) for c, (_, a) in por_cod.items()
                       if c not in origem and _ts(a) == ts_porta and lin_por.get(c))
    alvo_km = km_alvo_porta or (kms_porta[len(kms_porta) // 2] if kms_porta else None)
    cargas = {}
    espalhados = []
    distantes = []
    pts_gar = []
    if garagens:
        ds0 = gdal.OpenEx(gdb_atual, gdal.OF_VECTOR)
        pts_gar = garagens_no_crs(garagens, ds0.GetLayerByName(
            "lm_area_circuito_planejado").GetSpatialRef().ExportToWkt())
        ds0 = None
    rd = ler_rd(tabela_rd, mistos) if tabela_rd else {}
    n_cont = Counter(a["codigo_circuito"] for _, a in cts)
    for c in mistos:
        g0, a0 = por_cod[c]
        x = novo_cod[c]
        grupo = {x: list(lin_por.get(c, []))}
        for c2, (g2, a2) in por_cod.items():
            if c2 in origem or _ts(a2) != ts_porta or _dias(a2) != _dias(a0) \
                    or (a2.get("turno") or "") != (a0.get("turno") or "") \
                    or g2.distance(g0) > DIST_VIZINHO or c2 in areas_novas:
                continue
            grupo[c2] = list(lin_por.get(c2, []))
        antes = {k: round(_km(v), 2) for k, v in grupo.items()}
        mov = equilibrar_porta(grupo)
        mov_linhas.update(mov)
        depois = {k: round(_km(v), 2) for k, v in grupo.items()}
        equilibrio.append({"misto": c, "porta_a_porta": x, "antes_km": antes,
                           "depois_km": depois, "linhas_movidas": len(mov)})
        if mov:
            orig = {k: (por_cod[k][0] if k != x else g0) for k in grupo}
            area = unary_union([p.buffer(0) for p in orig.values()])
            areas_novas.update(repartir_area(area, {k: [g for g, _, _ in v]
                                                    for k, v in grupo.items()}))
        elif x not in areas_novas:
            areas_novas[x] = g0
        if mov:
            for k, v in grupo.items():
                linhas_finais[k] = [g for g, d, _ in v if d != 1]
        km_x = _km(grupo[x])
        pads = padroes_dias(_dias(a0))
        dist_km = min(g0.centroid.distance(p) for p in pts_gar) / 1000 if pts_gar else None
        k_forcado = None
        if dist_km is not None and dist_km > km_distante:
            r_c = rd.get(c)
            k_forcado = min(len(pads), partes_distante(r_c, t_viagem=t_viagem_distante))
            sem_cont = (r_c["trab"] - n_cont.get(c, 0) * min_por_conteiner / 60
                        if r_c and r_c.get("trab") else None)
            distantes.append({"misto": c, "porta_a_porta": x, "km_garagem": round(dist_km, 1),
                              "km": round(km_x, 1), "partes": k_forcado, "rd": r_c,
                              "horas_sem_conteiner": round(sem_cont, 1) if sem_cont else None})
        if k_forcado == 1:
            pass
        elif k_forcado or deve_espalhar(km_x, alvo_km, pads, eq_porta):
            turno = a0.get("turno") or "Diurno"
            if turno not in cargas:
                cargas[turno] = _carga_por_dia(
                    [(g, a | {"id_tipo_equipamento": eq_porta}) if c in mistos else (g, a)
                     for c, (g, a) in por_cod.items() if c not in pontos_ant], eq_porta, turno)
            k = k_forcado or min(len(pads), max(2, round(km_x / alvo_km)))
            partes = dividir_linhas(grupo[x], k)
            dias_p = escolher_dias(len(partes), pads, cargas[turno])
            cods = [x] + [_codigo_livre(usados, str(x)[0], ts_porta, str(x)[2:4])
                          for _ in partes[1:]]
            area_x = areas_novas.get(x, g0)
            areas_novas.update(repartir_area(area_x, {c: [g for g, _, _ in p]
                                                      for c, p in zip(cods, partes)}))
            for c, p in zip(cods, partes):
                for _, _, fid in p:
                    mov_linhas[fid] = c
                linhas_finais[c] = [g for g, d, _ in p if d != 1]
            for c, p, dd in zip(cods[1:], partes[1:], dias_p[1:]):
                espalhados.append({"codigo": c, "de": x, "dias": dd,
                                   "linhas": [g for g, d, _ in p if d != 1]})
            equilibrio[-1]["espalhado"] = {
                str(c): {"km": round(_km(p), 2), "dias": E.frequencia_texto(dd)}
                for c, p, dd in zip(cods, partes, dias_p)}
            avisos.append(f"{x} ({km_x:.0f} km, {E.frequencia_texto(_dias(a0))}) dividido em "
                          f"{len(partes)} circuitos em dias diferentes: {cods}.")

    jornada_h = JORNADA_UTIL_H + 2.0          # útil + garagem/descarga/refeição (8h24)
    extra = [d for d in distantes if d["partes"] == 1 and (d["horas_sem_conteiner"] or 0) > jornada_h]
    if distantes:
        avisos.append(f"{len(distantes)} porta a porta distante(s) (> {km_distante:.0f} km da "
                      f"garagem) dimensionado(s) pelo peso real até {t_viagem_distante:.0f} t: "
                      f"{sum(1 for d in distantes if d['partes'] == 1)} inteiro(s).")
    if extra:
        avisos.append("Hora extra aceita para seguir a frota do edital (dia real do RD sem os "
                      "contêineres): " + ", ".join(f"{d['porta_a_porta']} {d['horas_sem_conteiner']} h"
                                                   for d in extra) + ".")
    # ------------------------------------------------ circuitos de contêiner
    novos = []
    meio = Counter(str(a["codigo_circuito"])[2:4] for _, a in cts).most_common(1)
    meio = meio[0][0] if meio else "00"

    def novo_conteiner(g, dias, munk):
        ordem = ordem_rota(g, T)
        fonte = Counter(cts[k][1]["codigo_circuito"] for k in g).most_common(1)[0][0]
        a_f = por_cod[fonte][1]
        ras = Counter(por_cod[cts[k][1]["codigo_circuito"]][1]["codigo_ra"] for k in g)
        pref = Counter(prefixo_nome(por_cod[cts[k][1]["codigo_circuito"]][1]["nome_circuito"],
                                    cts[k][1]["codigo_circuito"]) for k in g)
        return {"codigo": _codigo_livre(usados, lote, ts_ponto, meio), "ordem": ordem,
                "dias": dias, "munk": munk, "ra": ras.most_common(1)[0][0], "fonte": a_f,
                "prefixo": pref.most_common(1)[0][0],
                "tempo_min": round(tempo_circuito_min(g, T, min_por_conteiner), 1),
                "conteineres": len(g)}

    munk = 0
    for g in grupos_d:
        if g:
            munk += 1
            novos.append(novo_conteiner(g, DIAS_DIARIO, munk))
    for a, b in pares:
        munk += 1
        for gi, dias in ((a, DIAS_SQS), (b, DIAS_TQS)):
            if gi is not None and grupos_a[gi]:
                novos.append(novo_conteiner(grupos_a[gi], dias, munk))
    acima = [n for n in novos if n["tempo_min"] > JORNADA_UTIL_H * 60]
    if acima:
        avisos.append(f"{len(acima)} circuito(s) de contêiner passam da jornada útil "
                      f"({JORNADA_UTIL_H:.1f} h): {[n['codigo'] for n in acima]}.")
    sem_dia = [d for d in range(6) if not any(n["dias"][d] for n in novos)]
    if sem_dia and novos:
        avisos.append(f"Dias sem coleta de contêiner: {[E.DIAS_NOMES[d] for d in sem_dia]}.")

    # ------------------------------------------------ grava a cópia
    if os.path.exists(saida_gdb):
        if not sobrescrever:
            raise FileExistsError(f"{saida_gdb} já existe (use sobrescrever=true).")
        shutil.rmtree(saida_gdb)
    shutil.copytree(gdb_atual, saida_gdb)
    _gravar(saida_gdb, servico, lote_cod, por_cod, mistos, pontos_ant, novo_cod, eq_porta,
            mov_linhas, areas_novas, novos, cts, ts_porta, ts_ponto, eq_cont, linhas_finais,
            espalhados)
    pontos_ajustados = ajustar_inicio_fim(saida_gdb)
    out = {"success": True, "gdb": saida_gdb, "servico": servico, "lote": lote,
           "mistos": len(mistos), "ponto_a_ponto_antes": len(pontos_ant),
           "conteineres": len(cts), "munks": munk, "porta_a_porta_novos": novo_cod,
           "equilibrio_porta_a_porta": equilibrio, "km_tipico_porta_a_porta": alvo_km,
           "porta_a_porta_espalhados": len(espalhados), "distantes": distantes,
           "conteineres_por_misto": {str(c): n_cont.get(c, 0) for c in mistos},
           "pontos_inicio_fim_ajustados": pontos_ajustados,
           "circuitos_conteiner": [{k: n[k] for k in ("codigo", "munk", "conteineres",
                                                      "tempo_min")}
                                   | {"dias": E.frequencia_texto(n["dias"])} for n in novos],
           "avisos": avisos}
    out["frota"] = frota_edital(gdb_atual, saida_gdb)
    excede = [f"{l['nome']} {l['turno']}: {l['plano']} no plano × {l['edital']} no edital"
              for l in out["frota"] if l["situacao"] == "excede"]
    if excede:
        avisos.append("Veículos acima do edital (prioridade: seguir a frota do edital; rode o "
                      "ajuste de frota nesta cópia): " + "; ".join(excede) + ".")
    if validar:
        v = slu.slu_validar_gdb(saida_gdb)
        out["validacao"] = {"erros": v["erros"], "avisos": v["avisos"],
                            "por_regra": v["por_regra"]}
    return out


# ======================================================================= gravação
def _campos(lyr):
    d = lyr.GetLayerDefn()
    return {d.GetFieldDefn(i).GetName().lower(): d.GetFieldDefn(i).GetName()
            for i in range(d.GetFieldCount())}


def _set(f, campos, nome, valor):
    real = campos.get(nome.lower())
    if real is not None and valor is not None:
        f.SetField(real, valor)


def _gravar(gdb, servico, lote_cod, por_cod, mistos, pontos_ant, novo_cod, eq_porta,
            mov_linhas, areas, novos, cts, ts_porta, ts_ponto, eq_cont, linhas_finais,
            espalhados=()):
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    lp = ds.GetLayerByName("lm_area_circuito_planejado")
    ll = ds.GetLayerByName("st_circuito_planejado")
    lt = ds.GetLayerByName("st_circuito_inicio_fim")
    lc = ds.GetLayerByName("st_conteiner")
    cp, cl, ct, cc = _campos(lp), _campos(ll), _campos(lt), _campos(lc)
    misto_novo = {c: novo_cod[c] for c in mistos}
    base_espalhado = {n["de"]: None for n in espalhados}
    lp.ResetReading()
    apagar = []
    for f in lp:
        cod = f.GetField(cp["codigo_circuito"])
        if cod in pontos_ant:
            apagar.append(f.GetFID())
            continue
        alvo = misto_novo.get(cod, cod)
        mudou = False
        if cod in misto_novo:
            dias = [f.GetField(cp[d]) for d in E.DIAS_CAMPOS if d in cp]
            ra = f.GetField(cp["codigo_ra"])
            pref = prefixo_nome(f.GetField(cp["nome_circuito"]), cod)
            _set(f, cp, "codigo_circuito", alvo)
            _set(f, cp, "id_tipo_servico", ts_porta)
            _set(f, cp, "id_tipo_equipamento", eq_porta)
            _set(f, cp, "nome_circuito", _nome(servico, alvo, dias, ra, pref))
            end = f.GetField(cp["enderecamento"]) or ""
            if "&" in end:
                end = end.split("&")[0].replace("Coleta porta a porta -", "").strip()
                _set(f, cp, "enderecamento", end)
            mudou = True
        if alvo in areas and areas[alvo] is not None and not areas[alvo].is_empty:
            f.SetGeometry(RD._ogr(areas[alvo]))
            mudou = True
        if mudou:
            lp.SetFeature(f)
        if alvo in base_espalhado:
            base_espalhado[alvo] = f.Clone()
    for fid in apagar:
        lp.DeleteFeature(fid)
    # porta a porta grande dividido (opção 2): cada parte vira um circuito com outro dia
    inicio_fim = []
    for n in espalhados:
        f = base_espalhado[n["de"]].Clone()
        f.SetFID(-1)                 # feição nova (o clone traz o FID do original)
        f.SetGeometry(RD._ogr(areas[n["codigo"]]))
        ra = f.GetField(cp["codigo_ra"])
        pref = prefixo_nome(f.GetField(cp["nome_circuito"]), n["de"])
        _set(f, cp, "codigo_circuito", n["codigo"])
        for d, s in zip(E.DIAS_CAMPOS, n["dias"]):
            _set(f, cp, d, s)
        _set(f, cp, "frequencia", E.frequencia_texto(n["dias"]))
        _set(f, cp, "nome_circuito", _nome(servico, n["codigo"], n["dias"], ra, pref))
        lp.CreateFeature(f)
        ini, fim = pontas(n["linhas"])
        inicio_fim.append((n, ra, f.GetField(cp["horario_inicio"]),
                           f.GetField(cp["horario_termino"]), f.GetField(cp["turno"]), ini, fim))

    # linhas: ponto a ponto sem polilinha; misto recodificado; movidas mudam de circuito
    ll.ResetReading()
    apagar = []
    for f in ll:
        cod = f.GetField(cl["codigo_circuito"])
        if cod in pontos_ant:
            apagar.append(f.GetFID())
            continue
        novo = mov_linhas.get(f.GetFID(), misto_novo.get(cod, cod))
        if novo != cod:
            _set(f, cl, "codigo_circuito", novo)
            ll.SetFeature(f)
    for fid in apagar:
        ll.DeleteFeature(fid)

    # pontos início/fim: os do ponto a ponto antigo saem; os do misto mudam de código; os
    # que ficaram fora das linhas do circuito (após o equilíbrio) vão para a linha mais perto
    from shapely import wkb as swkb
    from shapely.geometry import MultiLineString
    lt.ResetReading()
    apagar = []
    for f in lt:
        cod = f.GetField(ct["codigo_circuito"])
        if cod in pontos_ant:
            apagar.append(f.GetFID())
            continue
        final = misto_novo.get(cod, cod)
        mudou = final != cod
        if mudou:
            _set(f, ct, "codigo_circuito", final)
        if linhas_finais.get(final) and f.GetGeometryRef() is not None:
            p = swkb.loads(bytes(f.GetGeometryRef().ExportToWkb()))
            novo = ponto_no_circuito(p, linhas_finais[final], areas.get(final))
            if novo is not p:
                f.SetGeometry(RD._ogr(novo))
                mudou = True
        if mudou:
            lt.SetFeature(f)
    for fid in apagar:
        lt.DeleteFeature(fid)
    for n, ra, h_ini, h_fim, turno, ini, fim in inicio_fim:
        for tipo, p, hora in ((1, ini, h_ini), (0, fim, h_fim)):
            if p is None:
                continue
            p = ponto_no_circuito(p, n["linhas"], areas.get(n["codigo"]))
            f = ogr.Feature(lt.GetLayerDefn())
            f.SetGeometry(RD._ogr(p))
            _set(f, ct, "lote", lote_cod)
            _set(f, ct, "codigo_circuito", n["codigo"])
            _set(f, ct, "codigo_ra", ra)
            _set(f, ct, "tipo", tipo)
            _set(f, ct, "horario", hora)
            _set(f, ct, "turno", turno)
            lt.CreateFeature(f)

    # contêineres: vão para o circuito novo
    dono = {}
    for n in novos:
        for k in n["ordem"]:
            dono[cts[k][1]["_fid"]] = n
    lc.ResetReading()
    for f in lc:
        n = dono.get(f.GetFID())
        if n is not None:
            _set(f, cc, "codigo_circuito", n["codigo"])
            _set(f, cc, "codigo_ra", n["ra"])
            lc.SetFeature(f)

    # polígonos e pontos dos circuitos de contêiner
    for n in novos:
        geoms = [cts[k][0] for k in n["ordem"]]
        poly = unary_union([g.buffer(BUF_PONTO_A_PONTO) for g in geoms])
        if poly.geom_type == "Polygon":
            poly = MultiPolygon([poly])
        a = n["fonte"]
        f = ogr.Feature(lp.GetLayerDefn())
        f.SetGeometry(RD._ogr(poly))
        _set(f, cp, "lote", lote_cod)
        _set(f, cp, "codigo_circuito", n["codigo"])
        _set(f, cp, "codigo_ra", n["ra"])
        for d, s in zip(E.DIAS_CAMPOS, n["dias"]):
            _set(f, cp, d, s)
        _set(f, cp, "frequencia", E.frequencia_texto(n["dias"]))
        _set(f, cp, "nome_circuito", _nome(servico, n["codigo"], n["dias"], n["ra"],
                                           n["prefixo"]))
        _set(f, cp, "enderecamento", ", ".join(
            str(cts[k][1]["codigo_conteiner"]) for k in n["ordem"]
            if cts[k][1]["codigo_conteiner"] is not None))
        _set(f, cp, "id_tipo_servico", ts_ponto)
        _set(f, cp, "id_tipo_equipamento", eq_cont)
        for k in ("horario_inicio", "horario_termino", "local_pesagem", "local_destinacao"):
            _set(f, cp, k, a.get(k))
        _set(f, cp, "turno", "Diurno")
        _set(f, cp, "ciclo", 0)
        _set(f, cp, "flag_semana", 0)
        lp.CreateFeature(f)
        for tipo, k, hora in ((1, n["ordem"][0], a.get("horario_inicio")),
                              (0, n["ordem"][-1], a.get("horario_termino"))):
            f = ogr.Feature(lt.GetLayerDefn())
            f.SetGeometry(RD._ogr(cts[k][0]))
            _set(f, ct, "lote", lote_cod)
            _set(f, ct, "codigo_circuito", n["codigo"])
            _set(f, ct, "codigo_ra", n["ra"])
            _set(f, ct, "tipo", tipo)
            _set(f, ct, "horario", hora)
            _set(f, ct, "turno", "Diurno")
            _set(f, ct, "endereco", f"Contêiner {cts[k][1]['codigo_conteiner'] or ''}".strip())
            lt.CreateFeature(f)
    ds = None


def ajustar_inicio_fim(gdb):
    """Todo ponto de início/fim fora da linha ou do polígono do seu circuito vai para a
    linha, dentro do polígono (corrige também os que já vinham errados do plano)."""
    from shapely import wkb as swkb
    pols = {a["codigo_circuito"]: g for g, a in
            RD._ler(gdb, "lm_area_circuito_planejado", ("codigo_circuito",))}
    lins = defaultdict(list)
    for g, a in RD._ler(gdb, "st_circuito_planejado", ("codigo_circuito",)):
        lins[a["codigo_circuito"]].append(g)
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    lt = ds.GetLayerByName("st_circuito_inicio_fim")
    ct = _campos(lt)
    movidos = []
    lt.ResetReading()
    for f in lt:
        cod = f.GetField(ct["codigo_circuito"])
        if not lins.get(cod) or f.GetGeometryRef() is None:
            continue
        p = swkb.loads(bytes(f.GetGeometryRef().ExportToWkb()))
        novo = ponto_no_circuito(p, lins[cod], pols.get(cod))
        if novo is not p:
            f.SetGeometry(RD._ogr(novo))
            lt.SetFeature(f)
            movidos.append({"codigo": cod, "fid": f.GetFID(),
                            "metros": round(p.distance(novo), 1)})
    ds = None
    return movidos


TOOLS = {"slu_separar_mistos": slu_separar_mistos}
