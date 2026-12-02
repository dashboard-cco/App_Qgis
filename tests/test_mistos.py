# -*- coding: utf-8 -*-
"""
Separar circuitos mistos (Roteiro SLU 2026): funções puras + o CS01 real (cópia; sem rede
viária, para o teste ser rápido — a rede só muda o tempo entre contêineres).

    "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" tests\\test_mistos.py
"""
import os
import shutil
import sys
import tempfile
from collections import Counter

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.environ.get("APP_QGIS_DADOS") or os.path.join(AQUI, "..", "..", "..", "Brasilia")
PLUGIN = os.path.join(AQUI, "..", "src", "qgis_ia")
sys.path.insert(0, PLUGIN)
sys.path.insert(0, os.path.join(PLUGIN, "actions"))

import numpy as np  # noqa: E402
from shapely.geometry import LineString, Point, Polygon  # noqa: E402

import mistos as M  # noqa: E402

FALHAS = []


def check(cond, msg):
    if not cond:
        FALHAS.append(msg)
        print("FALHOU:", msg)


# ------------------------------------------------------------ velocidade da via
check(M.kmh_texto("60") == 60 and M.kmh_texto("40 km/h") == 40 and M.kmh_texto("") is None
      and M.kmh_texto("BR:urban") is None, "maxspeed do OSM em número")
check(M.velocidade_kmh("110", "trunk") == 77.0, "teto de 77 km/h do caminhão")
check(M.velocidade_kmh(None, "residential") == 30 and M.velocidade_kmh(None, "primary") == 60
      and M.velocidade_kmh(None, None) == M.VEL_SEM_TIPO_KMH, "sem maxspeed: limite do CTB")

# ------------------------------------------------------------ divisão equilibrada (sem rede)
rng = np.random.default_rng(7)
# dois bairros: um denso (perto) e um espalhado — mesma quantidade não é mesmo tempo
xy = np.vstack([rng.uniform(0, 600, (40, 2)), rng.uniform(3000, 9000, (20, 2))])
T = M.Tempos(xy)
grupos = M.particionar(list(range(len(xy))), T, 4)
tempos = [M.tempo_circuito_min(g, T) for g in grupos]
check(sorted(sum(grupos, [])) == list(range(len(xy))), "cada contêiner em exatamente 1 grupo")
check(max(tempos) - min(tempos) <= 0.25 * np.mean(tempos),
      f"grupos equilibrados pelo tempo (até 25% da média): {[round(t) for t in tempos]}")
n_cont = [len(g) for g in grupos]
check(max(n_cont) != min(n_cont), f"quantidade diferente onde a distância pesa: {n_cont}")
pares = M.parear(grupos, T)
check(len(pares) == 2 and sorted(sum(([a, b] for a, b in pares), [])) == [0, 1, 2, 3],
      f"pares de grupos para cada munk (SQS + TQS): {pares}")
r = M.ordem_rota([0, 1, 2, 3, 4], M.Tempos([[0, 0], [100, 0], [50, 0], [300, 0], [200, 0]]))
check(r in ([0, 2, 1, 4, 3], [3, 4, 1, 2, 0]), f"rota sem vai e volta: {r}")

check(M.prefixo_nome("Asa Sul 190516 D1", 190516) == "Asa Sul"
      and M.prefixo_nome("190516 D1", 190516) is None
      and M.prefixo_nome("Cruzeiro 1", 190516) is None, "prefixo do nome (Asa Norte/Sul)")

# ------------------------------------------------------------ porta a porta: equilíbrio em km
lin = lambda x0, x1: LineString([(x0, 0), (x1, 0)])
grande = [(lin(i * 100, i * 100 + 100), 0, i) for i in range(30)]          # 3 km
pequeno = [(lin(3000 + i * 100, 3100 + i * 100), 0, 100 + i) for i in range(10)]  # 1 km
circs = {"A": list(grande), "B": list(pequeno)}
mov = M.equilibrar_porta(circs)
kms = {k: M._km(v) for k, v in circs.items()}
check(abs(kms["A"] - kms["B"]) <= 0.25 and kms["A"] <= 2.0 * 1.05 + 1e-9 and len(mov) >= 9 and all(c == "B" for c in mov.values()),
      f"porta a porta: linhas da divisa passam para o vizinho menor ({kms}, {len(mov)})")
areas = M.repartir_area(Polygon([(-50, -50), (4050, -50), (4050, 50), (-50, 50)]),
                        {k: [g for g, _, _ in v] for k, v in circs.items()})
check(all(a.is_valid for a in areas.values()) and areas["A"].intersection(areas["B"]).area < 1
      and all(areas[k].buffer(0.5).contains(g) for k, v in circs.items() for g, _, _ in v),
      "polígonos refeitos sem sobreposição e contendo as linhas de cada circuito")

# ------------------------------------------------------------ porta a porta grande: espalhar
SEG = (1, 0, 0, 0, 0, 0, 0)
pad = M.padroes_dias(SEG)
check(len(pad) == 6 and pad[0] == SEG and all(sum(p) == 1 and p[6] == 0 for p in pad),
      f"só segunda: 6 opções de 1 dia (seg a sáb), a 1ª é a original: {pad}")
check(M.padroes_dias((1, 0, 0, 1, 0, 0, 0)) == [(1, 0, 0, 1, 0, 0, 0), (0, 1, 0, 0, 1, 0, 0),
                                                (0, 0, 1, 0, 0, 1, 0)],
      "seg+qui: mantém 2 dias e o espaçamento")
check(len(M.padroes_dias((1, 1, 1, 1, 1, 1, 0))) == 1, "diário não tem para onde espalhar")
longa = [(lin(i * 100, i * 100 + 100), 0, i) for i in range(60)]           # 6 km
partes = M.dividir_linhas(longa, 3)
check(len(partes) == 3 and all(abs(M._km(p) - 2.0) <= 0.11 for p in partes)
      and sorted(x[2] for p in partes for x in p) == list(range(60)),
      f"divide em 3 partes de ~2 km sem perder linha: {[M._km(p) for p in partes]}")
carga = [5, 2, 4, 1, 3, 6, 0]
esc = M.escolher_dias(3, pad, carga)
check(esc[0] == SEG and esc[1] == (0, 0, 0, 1, 0, 0, 0) and esc[2] == (0, 1, 0, 0, 0, 0, 0)
      and carga == [5, 3, 4, 2, 3, 6, 0],
      f"1ª parte no dia original; as outras nos dias com menos veículos: {esc} {carga}")

from shapely.geometry import MultiLineString  # noqa: E402
ini, fim = M.pontas([MultiLineString([[(0, 0), (1, 0)], [(5, 0), (6, 0)]]), lin(10, 20)])
check((ini.x, fim.x) == (0, 20) and M.pontas([]) == (None, None),
      "início e fim do circuito dividido mesmo com linha multipart (regressão)")
quad = Polygon([(0, -5), (10, -5), (10, 5), (0, 5)])
q = M.ponto_no_circuito(Point(10, 0), [lin(0, 20)], quad)
check(quad.buffer(-0.5).contains(q) and q.distance(lin(0, 20)) < 1e-6
      and M.ponto_no_circuito(Point(5, 0), [lin(0, 20)], quad).x == 5,
      "início/fim na divisa vai para a linha dentro do polígono (regressão)")
q = M.ponto_no_circuito(Point(5, 0.3), [lin(0, 20)], quad)
check(q.distance(lin(0, 20)) < 0.01, "ponto a 30 cm da linha vai para a linha (tolerância 1 cm)")
check(M.deve_espalhar(134, 20, pad, 0) and not M.deve_espalhar(25, 20, pad, 0)
      and not M.deve_espalhar(134, 20, pad[:1], 0) and not M.deve_espalhar(134, 20, pad, None),
      "espalha o porta a porta grande; compactador tem código 0 (regressão)")

# ------------------------------------------------------------ distantes: RD real e frota do edital
h0 = {"circuitos": {"182408": {"n": 37, "trab": 8.8, "prod": 7.5, "improd": 1.2, "peso": 4.9,
                               "viagens": 1, "peso_viagem": 7.0, "extra_pct": 60.0}}}
h1 = M.historico_para_copia(h0, {"porta_a_porta_novos": {182408: 102422},
                                 "conteineres_por_misto": {"182408": 16},
                                 "circuitos_conteiner": [{"codigo": 152701, "tempo_min": 240}]})
check(abs(h1["circuitos"]["102422"]["trab"] - 7.2) < 1e-9
      and abs(h1["circuitos"]["152701"]["trab"] - 6.0) < 1e-9
      and h0["circuitos"]["182408"]["trab"] == 8.8 and "102422" not in h0["circuitos"],
      "código novo herda o RD do misto menos 6 min por contêiner (regressão: frota pelo km)")
check(M.partes_distante({"peso_viagem": 9.9, "viagens": 1}) == 1
      and M.partes_distante({"peso_viagem": 15, "viagens": 1}) == 2
      and M.partes_distante({"peso_viagem": 8, "viagens": 2}) == 2
      and M.partes_distante(None) == 1 and M.partes_distante({"peso_viagem": 14.0}) == 1,
      "distante fica inteiro (hora extra aceita) até 14 t; acima, divide pelo peso")
# pontos genéricos (as garagens reais ficam fora do Git)
gs = M.garagens_no_crs([(-15.8, -47.9), "-15.7,-47.8"],
                       'PROJCS["SIRGAS 2000 / UTM zone 23S",GEOGCS["SIRGAS 2000",DATUM['
                       '"Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",SPHEROID['
                       '"GRS 1980",6378137,298.257222101]],PRIMEM["Greenwich",0],UNIT["degree",'
                       '0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER['
                       '"latitude_of_origin",0],PARAMETER["central_meridian",-45],PARAMETER['
                       '"scale_factor",0.9996],PARAMETER["false_easting",500000],PARAMETER['
                       '"false_northing",10000000],UNIT["metre",1]]')
check(abs(gs[0].x - 189304) < 5 and abs(gs[0].y - 8251045) < 5 and abs(gs[1].x - 199878) < 5,
      f"garagem em lat/lon no CRS do plano (UTM 23S): {[(g.x, g.y) for g in gs]}")

# ------------------------------------------------------------ CS01 real (190516 misto)
cs01 = os.path.join(DADOS, "CS01", "Saida", "CS01_edital", "CS01.gdb")
if os.path.isdir(cs01):
    tmp = tempfile.mkdtemp(prefix="qgisia_mistos_")
    try:
        saida = os.path.join(tmp, "CS01_roteiro2026.gdb")
        r = M.slu_separar_mistos(cs01, saida)
        check(r["mistos"] == 1 and r["porta_a_porta_novos"] == {190516: 110516},
              f"190516 vira o porta a porta 110516: {r['porta_a_porta_novos']}")
        regras = r["validacao"]["por_regra"]
        check(not any(k in regras for k in ("erro:circuito_misto", "erro:inicio_fim_conteiner",
                                            "erro:linha_ponto_a_ponto", "erro:nome_circuito")),
              f"cópia sem erro do Roteiro 2026: {regras}")
        check(r["validacao"]["erros"] == 0, f"CS01 sem erros: {regras}")
        cc = r["circuitos_conteiner"]
        check(sum(c["conteineres"] for c in cc) == r["conteineres"] == 74,
              f"os 74 contêineres do 190516 em circuitos ponto a ponto: {cc}")
        por_munk = Counter(c["munk"] for c in cc)
        dias_ok = all(c["dias"].startswith("Segunda, Terça") or por_munk[c["munk"]] == 2
                      for c in cc)
        check(dias_ok, f"cada munk: um diário ou um par alternado (sem dia vazio): {cc}")
        check(all(c["tempo_min"] <= M.JORNADA_UTIL_H * 60 for c in cc),
              f"circuitos de contêiner dentro da jornada útil: {cc}")
        check(r["frota"] and any(l["edital"] is not None for l in r["frota"]),
              f"frota da cópia comparada com o edital do lote do original: {r['frota']}")
        check(os.path.isdir(cs01) and not os.path.samefile(cs01, saida), "o original não muda")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
else:
    print("(sem os dados do CS01: parte real pulada)")

print("OK" if not FALHAS else f"{len(FALHAS)} FALHA(S)")
sys.exit(1 if FALHAS else 0)
