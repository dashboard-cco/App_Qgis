# -*- coding: utf-8 -*-
"""Varrição de todas as vias asfaltadas, com a frequência caindo do centro para fora (cidade
inventada)."""
import json
import math
import os
import sys
import tempfile
from collections import Counter, defaultdict

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "qgis_ia")
sys.path[:0] = [SRC, os.path.join(SRC, "actions")]
from osgeo import ogr, osr  # noqa: E402

ogr.UseExceptions()
import base_dados as BD  # noqa: E402
import criar_todos as CT  # noqa: E402
import dimensionamento as DM  # noqa: E402
import setorizacao as SZ  # noqa: E402
import territorio as TE  # noqa: E402

FALHAS = []
X0, Y0, PASSO, N = 350000.0, 7390000.0, 200.0, 25          # malha de 25 × 25 quadras
LADO = PASSO * N


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        FALHAS.append(msg)


def srs():
    s = osr.SpatialReference()
    s.ImportFromEPSG(31983)
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


def caixa(x0, y0, x1, y1):
    return f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))"


def camada(arq, nome, tipo, campos, linhas):
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(arq)
    lyr = ds.CreateLayer(nome, srs(), tipo)
    for n, t in campos:
        lyr.CreateField(ogr.FieldDefn(n, t))
    lyr.StartTransaction()
    for wkt, at in linhas:
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
        for k, v in at.items():
            f.SetField(k, v)
        lyr.CreateFeature(f)
    lyr.CommitTransaction()
    ds = None
    return arq


def cidade(pasta):
    """Malha de ruas; o canto sudeste é de terra; uma rodovia e uma via interna."""
    vias, osm = [], 0
    for k in range(N + 1):
        for j in range(N):
            a, b, c = k * PASSO, j * PASSO, (j + 1) * PASSO
            for p, q in (((b, a), (c, a)), ((a, b), (a, c))):
                osm += 1
                mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                terra = mx > 0.8 * LADO and my < 0.2 * LADO
                vias.append((f"LINESTRING({X0 + p[0]} {Y0 + p[1]},{X0 + q[0]} {Y0 + q[1]})",
                             {"osm_id": osm, "highway": "residential", "nome": f"Rua {k}",
                              "mao_unica": 0, "trecho": osm,
                              "piso": "unpaved" if terra else "asphalt" if osm % 2 else ""}))
    for tipo in ("trunk", "service"):
        osm += 1
        d = 90 if tipo == "trunk" else 60
        vias.append((f"LINESTRING({X0 + d} {Y0 + 5},{X0 + d} {Y0 + 150})",
                     {"osm_id": osm, "highway": tipo, "nome": tipo, "mao_unica": 0, "trecho": osm,
                      "piso": "asphalt"}))
    campos = [("osm_id", ogr.OFTInteger64), ("highway", ogr.OFTString), ("nome", ogr.OFTString),
              ("mao_unica", ogr.OFTInteger), ("trecho", ogr.OFTInteger), ("piso", ogr.OFTString)]
    v = camada(os.path.join(pasta, "vias.gpkg"), "vias_osm", ogr.wkbLineString, campos, vias)
    bairros, b = [], LADO / 5
    for i in range(5):
        for j in range(5):
            nome = "Centro" if (i, j) == (2, 2) else f"Bairro {i}{j}"
            bairros.append((caixa(X0 + i * b, Y0 + j * b, X0 + (i + 1) * b, Y0 + (j + 1) * b),
                            {"nome": nome, "frequencia": "", "populacao": 1000, "domicilios": 400,
                             "urbano": 1}))
    bs = camada(os.path.join(pasta, "bairros.gpkg"), "bairros", ogr.wkbPolygon,
                [("nome", ogr.OFTString), ("frequencia", ogr.OFTString),
                 ("populacao", ogr.OFTInteger), ("domicilios", ogr.OFTInteger),
                 ("urbano", ogr.OFTInteger)], bairros)
    lim = camada(os.path.join(pasta, "limite.gpkg"), "limite", ogr.wkbPolygon, [],
                 [(caixa(X0, Y0, X0 + LADO, Y0 + LADO), {})])
    return v, bs, lim


def conta_dos_circuitos():
    """repartir_frequencias em muitos tamanhos de cidade e de equipe."""
    slots = {5: {"trissemanal": 12, "bissemanal": 8}, 6: {"trissemanal": 12, "bissemanal": 8}}
    ruins, faltou, casos = [], 0, 0
    for ds in (5, 6):
        for eq in range(1, 21):
            for km in (5, 40, 120, 300, 700, 1500, 4000):
                for cap in (2.0, 8.0, 17.0):
                    casos += 1
                    n = SZ.repartir_frequencias(km, cap, eq, ds)
                    falta = n.pop("falta")
                    faltou += falta
                    usa = sum(q * {**slots[ds], "semanal": 4, "quinzenal": 2, "mensal": 1}[f]
                              for f, q in n.items())
                    ok = usa <= eq * ds * 4 and all(q > 0 for q in n.values()) and "diaria" not in n
                    # cabe em cada circuito, a não ser quando nem a frequência mínima resolve
                    ok = ok and (falta or sum(n.values()) * cap * 1.03 >= km)
                    ok = ok and (not falta or set(n) == {"mensal"})
                    if not ok:
                        ruins.append((ds, eq, km, cap, n, falta))
    check(not ruins, f"{casos} casos: ninguém faz dois circuitos no dia e o km cabe {ruins[:2]}")
    check(0 < faltou < casos, f"avisa quando nem 1x por mês resolve ({faltou} casos)")
    n = SZ.repartir_frequencias(900, 18.0, 10, 5, no_centro=4)
    check(n["trissemanal"] == 4 == n["bissemanal"], f"equipes no centro escolhidas na tela: {n}")


def agenda_ok(circuitos, ds):
    """Nenhuma equipe com dois circuitos no mesmo dia, em quatro semanas."""
    ocupado = Counter()
    for c in circuitos:
        dias = c["dias"]
        semanas = [int(x[0]) for x in dias.replace(" e ", " ").split() if x[0].isdigit()] or [1, 2, 3, 4]
        nomes = [d for d in SZ.ORDEM_DIAS[:ds] if d in dias.replace(",", "").split()]
        if not nomes:
            return False
        for s in semanas:
            for d in nomes:
                ocupado[(c["veiculo"], s, d)] += 1
    return max(ocupado.values()) == 1


def cidade_inteira(T):
    P = {"contrato": {"titulo": "Edital 1"}, "regras": [], "recursos": [
        {"servico": "1.6", "lote": "1", "categoria": "pessoal", "nome": "Varredor", "diurno": 40,
         "noturno": 0}],
         "servicos": [{"codigo": "1.6", "sigla": "", "nome": "Varrição manual de vias",
                       "lotes": ["1"], "frequencia": "", "unidade_medida": "km eixo"}]}
    par = DM.padrao(P, "1.6", "1", qtds=[("Varrição manual de vias", "km eixo", 900.0)])
    check(par["frequencia"] == "distancia" and par["lados"] == 1 and par["equipes"] == 5,
          f"padrão do edital: por distância e km de eixo: {par}")
    for ds, dm in ((5, 22), (6, 26)):
        res = SZ.setorizar(P, ["1.6"], "1", T, {"1.6": dict(par, dias_semana=ds)}, rotear=ds == 5)
        pl, cs = res["1.6"]["plano"], res["1.6"]["circuitos"]
        quem = Counter(i for c in cs for i in c["idx"])
        asf = {i for i, s in enumerate(T.segs)
               if s["highway"] == "residential" and s["piso"] != "unpaved"}
        check(set(quem) == asf and max(quem.values()) == 1,
              f"{ds} dias: toda via asfaltada em um circuito, e só ela ({len(quem)} de {len(asf)})")
        check("diaria" not in {c["freq"] for c in cs} and agenda_ok(cs, ds)
              and len({c["codigo"] for c in cs}) == len(cs),
              f"{ds} dias: sem diária, um circuito por equipe por dia, códigos únicos")
        check({c["freq"] for c in cs for i in c["idx"]
               if T.bairros[T.segs[i]["bairro"]]["nome"] == "Centro"} == {"trissemanal"},
              f"{ds} dias: o Centro inteiro com 3x por semana")
        d = defaultdict(list)
        for c in cs:
            for i in c["idx"]:
                m = T.segs[i]["geom"].centroid
                d[c["freq"]].append(math.hypot(m.x - pl["centro"][0], m.y - pl["centro"][1]))
        ordem = [f for f in ("trissemanal", "bissemanal", "semanal", "quinzenal", "mensal") if f in d]
        med = [sum(d[f]) / len(d[f]) for f in ordem]
        check(med == sorted(med) and "mensal" in d,
              f"{ds} dias: quanto mais longe, menos vezes: {[(f, round(x)) for f, x in zip(ordem, med)]}")
        kms = [c["km"] for c in cs]
        # cada bairro do canto (10 km) fica inteiro com o circuito de ~8 km
        check(max(kms) < 1.5 * sum(kms) / len(kms), f"{ds} dias: circuitos parecidos: "
              f"{min(kms):.1f} a {max(kms):.1f} km")
        check(0.8 * 900 <= pl["km_mes_feito"] <= 1.05 * 900 and DM.dias_mes(pl["par"]) == dm,
              f"{ds} dias: {pl['km_mes_feito']:.0f} km no mês para 900 do edital")
        texto = next(x for x in pl["contas"] if x.startswith("Frequência"))
        soma = Counter()
        for c in cs:
            soma[c["freq"]] += c["km"]
        check(all(f"{SZ._DITO[f]}, {km:.0f} km" in texto for f, km in soma.items()),
              f"{ds} dias: o texto da conta bate com os circuitos prontos: {texto}")
        check(not any("a pé andam" in x for x in pl["alertas"]),
              f"{ds} dias: aviso de circuito espalhado não vai para o documento")
        itens = [i for b in CT._blocos_circuitos(res, {"1.6": "Varrição"}) if b["tipo"] == "lista"
                 for i in b["itens"]]
        check(any("÷ 40 varredores" in i for i in itens)
              and not any("informe os" in i for i in itens),
              f"{ds} dias: o documento traz a conta, sem lembrete interno")
        area = sum(c["geom"].area for c in cs)
        uniao = SZ._uniao([c["geom"] for c in cs]).area
        check(abs(area - uniao) < 1, f"{ds} dias: polígonos sem sobreposição")
        if ds == 5:
            check(all({p[0] for p in c["rota"]["passos"] if p[3]} == set(c["idx"]) for c in cs),
                  "a ordem de passagem passa por todas as ruas do circuito")
            check(any("÷ 40 varredores" in x for x in pl["contas"])
                  and any("sem asfalto" in x for x in pl["avisos_internos"]),
                  "a conta por varredor e as vias que ficaram fora são explicadas")
    muito = SZ.planejar(T, "varricao", dict(par, km_mes=20.0))
    check(any("não" in x or "Nem" in x for x in muito["alertas"]), "km de menos: avisa")
    fixa = SZ.planejar(T, "varricao", dict(par, frequencia="semanal", km_mes=300.0))
    check(any("sem circuito" in x for x in fixa["alertas"]),
          f"frequência fixa: avisa os km que ficam sem circuito {fixa['alertas']}")


def parametros_antigos():
    P = {"contrato": {}, "servicos": [{"codigo": "1.6", "nome": "Varrição manual de vias",
                                       "unidade_medida": "km.eixo"}]}
    velho = {"tipo": "varricao", "frequencia": "semanal", "diaria_em": "centro", "lados": 2,
             "m_por_varredor": 0.0, "dias_semana": 5, "dias_mes": 26}
    novo = DM.regra_por_distancia(velho, P, "1.6")
    check(novo["frequencia"] == "distancia" and novo["lados"] == 1 and DM.dias_mes(novo) == 22,
          "plano salvo com o padrão antigo passa para a regra nova")
    check(DM.regra_por_distancia(novo, P, "1.6") is novo
          and DM.regra_por_distancia(dict(velho, frequencia="trissemanal"), P, "1.6")["lados"] == 2,
          "o que o usuário escolheu não muda")
    slu = dict(P, contrato={"numero": "90005/2026"})
    check(DM.regra_por_distancia(velho, slu, "1.6") is velho, "o contrato do SLU não muda")


def piso_das_vias(pasta, limite):
    vias = camada(os.path.join(pasta, "velhas.gpkg"), "vias_osm", ogr.wkbLineString,
                  [("osm_id", ogr.OFTInteger64), ("trecho", ogr.OFTInteger)],
                  [("LINESTRING(0 0,1 1)", {"osm_id": k, "trecho": k}) for k in (1, 2)])
    chamadas = []

    def caiu(url, dados=None):
        raise OSError("sem internet")

    def falso(url, dados=None):
        chamadas.append(url)
        return json.dumps({"elements": [{"type": "way", "id": 1, "tags": {"surface": "asphalt"}}]})

    def campo():
        ds = ogr.Open(vias)
        lyr = ds.GetLayer(0)
        if lyr.GetLayerDefn().GetFieldIndex("piso") < 0:
            return None
        return [f.GetField("piso") for f in lyr]
    try:
        BD.completar_piso(vias, limite, baixar=caiu)
        falhou = False
    except ConnectionError:
        falhou = True
    check(falhou and campo() is None, "sem internet: não grava nada e tenta de novo depois")
    check(BD.completar_piso(vias, limite, baixar=falso) and campo() == ["asphalt", None],
          f"base antiga ganha o piso das vias: {campo()}")
    check(not BD.completar_piso(vias, limite, baixar=falso) and len(chamadas) == 1,
          "não consulta de novo")
    S = {"urbano": True}
    check([SZ.asfaltada(dict(S, piso=x)) for x in ("asphalt", "concrete:plates", "dirt", "", "xyz")]
          == [True, True, False, True, True]
          and not SZ.asfaltada({"urbano": False, "piso": ""}),
          "piso: asfalto e calçamento sim, terra não; sem informação só na área urbana")


def trecho(x0, y0, x1, y1, piso="asphalt", dens=40.0, urbano=True, tipo="residential", nome="", pav=None):
    from shapely.geometry import LineString
    return {"geom": LineString([(x0, y0), (x1, y1)]), "km": math.hypot(x1 - x0, y1 - y0) / 1000,
            "u": (float(x0), float(y0)), "v": (float(x1), float(y1)), "highway": tipo, "piso": piso,
            "urbano": urbano, "dens_setor": dens, "nome": nome, "bairro": 0, "setor": 0,
            "mao_unica": 0, "pav_setor": pav}


class Rede:
    setores, limite = [], None

    def __init__(self, segs):
        self.segs = segs
        self.bairros = [{"nome": "Vila A", "frequencia": ""}]


def ruas_de_terra_que_ligam():
    """Rua sem asfalto entra na varrição quando é urbana, tem casas e liga ruas varridas."""
    base = [trecho(0, 0, 100, 0), trecho(100, 0, 200, 0), trecho(0, 100, 100, 100),
            trecho(0, 500, 100, 500, tipo="trunk")]
    casos = {
        "liga direto": [trecho(0, 0, 0, 100, "dirt")],
        "liga em duas partes": [trecho(100, 0, 150, 50, "unpaved"), trecho(150, 50, 100, 100, "ground")],
        "liga numa avenida da mecanizada": [trecho(0, 100, 0, 500, "gravel")],
    }
    fora = {
        "sem saída": [trecho(200, 0, 300, 0, "dirt")],
        "ponta sem saída no meio da ligação": [trecho(150, 50, 180, 90, "dirt")],
        "volta que sai e chega na mesma esquina": [trecho(200, 0, 260, 40, "dirt"),
                                                   trecho(260, 40, 260, -40, "dirt"),
                                                   trecho(260, -40, 200, 0, "dirt")],
        "poucas casas": [trecho(0, 0, 0, 100, "dirt", dens=SZ.DENS_MIN_VARRICAO - 1)],
        "sem o dado de casas": [trecho(0, 0, 0, 100, "dirt", dens=None)],
        "rural": [trecho(0, 0, 0, 100, "dirt", urbano=False)],
        "via interna": [trecho(0, 0, 0, 100, "dirt", tipo="service")],
        "solta": [trecho(900, 900, 950, 900, "dirt")],
    }
    par = {"frequencia": "distancia"}
    for nome, segs in casos.items():
        idx = SZ.vias_do_servico(Rede(base + segs), "varricao", par)
        check(idx == [0, 1, 2] + list(range(4, 4 + len(segs))), f"terra que entra: {nome} {idx}")
    for nome, segs in fora.items():
        junto = casos["liga em duas partes"] if nome.startswith("ponta") else []
        idx = SZ.vias_do_servico(Rede(base + junto + segs), "varricao", par)
        check(idx == [0, 1, 2] + list(range(4, 4 + len(junto))), f"terra que fica fora: {nome} {idx}")
    T = Rede(base + casos["liga direto"])
    T.bairros[0]["frequencia"] = "nao"
    check(SZ.vias_do_servico(T, "varricao", par) == [], "bairro marcado como não varrer continua fora")


def alerta_do_censo():
    segs = [trecho(0, 0, 2000, 0, "", nome="Rua Alfa", pav=0.2), trecho(2000, 0, 3000, 0, "", pav=0.9),
            trecho(3000, 0, 4000, 0, "", pav=None), trecho(0, 0, 0, 1000, "asphalt", pav=0.1),
            trecho(0, 1000, 0, 4000, "dirt", nome="Rua Beta", pav=0.1), trecho(0, 4000, 9, 4000)]
    T = Rede(segs)
    idx = SZ.vias_do_servico(T, "varricao", {"frequencia": "distancia"})
    itens = SZ.piso_a_conferir(T, idx)
    check([(x["via"], x["bairro"], round(x["km"], 1)) for x in itens]
          == [("Rua Beta", "Vila A", 3.0), ("Rua Alfa", "Vila A", 2.0)]
          and "sem asfalto" in itens[0]["motivo"] and "Censo" in itens[1]["motivo"],
          f"ruas para conferir o piso: {itens}")
    par = {"tipo": "varricao", "frequencia": "distancia", "varredores": 10, "equipes": 2, "km_mes": 0,
           "dias_semana": 5, "lados": 1}
    pl = {"par": par, "idx": idx, "km_vias": 10.0, "cap_km": 5.0, "slots": 2, "alertas": [],
          "avisos_internos": [], "falta": False}
    SZ._contas_distancia(T, pl, [{"freq": "semanal", "km": 10.0, "n": 2}])
    check("7,0 asfaltadas e 3,0 sem asfalto que ligam ruas varridas" in pl["contas"][0]
          and any("3,0 km de ruas sem asfalto entraram" in x for x in pl["avisos_internos"])
          and any("2,0 km de ruas sem informação" in x for x in pl["avisos_internos"])
          and not any("km sem asfalto" in x for x in pl["avisos_internos"])
          and not any("Censo" in x or "sem asfalto entraram" in x for x in pl["alertas"]),
          f"a conta separa o que não é asfalto e os alertas são só internos: {pl['contas'][0]}")
    from openpyxl import load_workbook
    with tempfile.TemporaryDirectory() as d:
        xl = SZ.planilha(os.path.join(d, "c.xlsx"),
                         {"1.6": {"plano": pl, "tipo": "varricao", "circuitos": []}})
        linhas = [r[1:3] for r in load_workbook(xl)["Conferir piso"].iter_rows(values_only=True)]
    check(linhas == [("Rua", "Bairro"), ("Rua Beta", "Vila A"), ("Rua Alfa", "Vila A")],
          f"a planilha lista as ruas para conferir: {linhas}")


def censo_na_base(pasta):
    """O app guarda, em cada setor, quantas quadras têm via pavimentada."""
    import io
    import zipfile
    setores = camada(os.path.join(pasta, "setores_ibge.gpkg"), "setores", ogr.wkbPolygon,
                     [("CD_SETOR", ogr.OFTString), ("CD_SIT", ogr.OFTString),
                      ("v0001", ogr.OFTReal), ("v0002", ogr.OFTReal)],
                     [(caixa(k, 0, k + 1, 1), {"CD_SETOR": c, "CD_SIT": "1", "v0001": 9, "v0002": 3})
                      for k, c in enumerate(("990000105000001", "990000105000002P", "990000105000003",
                                             "990000105000004"))])
    csv = ('"COD_SETOR_M22FINAL";"V05400";"V05406";"V05407";"V05408"\r\n'
           '"990000105000001";"10";"3";"6";"1"\r\n"990000105000002";"5";"5";"0";"0"\r\n'
           '"990000105000003";"X";"X";"X";"X"\r\n"110000105000004";"8";"8";"0";"0"\r\n')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("faces_BR.csv", csv)
    chamadas = []

    def falso(url, dados=None):
        chamadas.append(url)
        return b.getvalue()

    def caiu(url, dados=None):
        raise OSError("sem internet")

    def pav():
        return [s.get("pav") for s in TE.ler_setores(setores, 31983)]
    try:
        BD.completar_pavimentacao(setores, baixar=caiu)
        falhou = False
    except OSError:
        falhou = True
    check(falhou and pav() == [None] * 4, "Censo sem internet: não grava nada e tenta de novo depois")
    check(BD.completar_pavimentacao(setores, baixar=falso)
          and [None if x is None else round(x, 2) for x in pav()] == [0.33, 1.0, None, None],
          f"parte das quadras com pavimento, por setor: {pav()}")
    check(not BD.completar_pavimentacao(setores, baixar=falso) and len(chamadas) == 1,
          "Censo: não baixa de novo")


def mecanizada_e_pedacos_soltos():
    """Sai da varrição manual a avenida da mecanizada, a sobra dela e o pedaço solto."""
    av = "Avenida A"
    base = [trecho(0, 0, 1000, 0), trecho(1000, 0, 1000, 2000, tipo="primary", nome=av)]
    casos = {      # nome: (trechos, vai para onde)
        "resto curto na avenida": ([trecho(1000, 2000, 1040, 2000)], "mec"),
        "alça da avenida": ([trecho(1000, 2000, 1200, 2000, tipo="primary_link")], "mec"),
        "sobra com o nome da avenida": ([trecho(1000, 2000, 1200, 2000, nome=av)], "mec"),
        "rua curta na avenida": ([trecho(1000, 2000, 1200, 2000, nome="Rua B")], None),
        "alça comprida": ([trecho(1000, 2000, 1400, 2000, tipo="primary_link")], None),
        "pedaço solto": ([trecho(5000, 0, 5250, 0)], "soltas"),
        "bairro afastado": ([trecho(5000, 0, 5200, 0), trecho(5200, 0, 5200, 200)], None),
        "avenida rural, fora da mecanizada": ([trecho(1000, 2000, 1000, 3000, tipo="primary",
                                                      urbano=False)], None),
        "rua que encosta em outra por falha do desenho": ([trecho(0, 1, 0, 200)], None),
    }
    for nome, (segs, onde) in casos.items():
        T = Rede(base + segs)
        idx = SZ.vias_do_servico(T, "varricao", {"frequencia": "distancia"})
        novos = list(range(2, 2 + len(segs)))
        fica, fora = SZ.limpar_vias(T, idx, SZ.vias_do_servico(T, "varricao_mec", {}))
        quer = {"mec": {1}, "soltas": set()}
        if onde:
            quer[onde] |= set(novos)
        check(fica == [0] + ([] if onde else novos) and fora == quer, f"{nome}: {fica} {fora}")
    T = Rede(base + casos["pedaço solto"][0])
    fica, fora = SZ.limpar_vias(T, [0, 1, 2], [])
    check(fica == [0, 1] and fora == {"mec": set(), "soltas": {2}},
          "sem mecanizada no contrato: a avenida fica com a equipe a pé")

    def contrato(nome, lotes):
        return {"servicos": [{"codigo": "1", "nome": "Varrição manual de vias", "lotes": []},
                             {"codigo": "2", "nome": nome, "lotes": lotes}]}
    mec = "Varrição mecanizada de vias"
    achou = [SZ.vias_da_mecanizada(T, contrato(n, lt), "1") for n, lt in (
        (mec, ["1"]), (mec, ["Lote 01"]), (mec, []), (mec, ["2"]), ("Coleta seletiva", ["1"]))]
    check(achou == [[1], [1], [1], [], []], f"mecanizada só do lote do plano: {achou}")


def contrato_com_mecanizada(T):
    """O plano manual e o mecanizado do mesmo contrato não repetem rua."""
    P = {"contrato": {"titulo": "Edital 1"}, "regras": [], "recursos": [], "servicos": [
        {"codigo": "1.6", "sigla": "", "nome": "Varrição manual de vias", "lotes": ["1"],
         "frequencia": "", "unidade_medida": "km eixo"},
        {"codigo": "1.7", "sigla": "", "nome": "Varrição mecanizada de vias", "lotes": ["1"],
         "frequencia": "", "unidade_medida": "km eixo"}]}
    avenida = [i for i, s in enumerate(T.segs) if s["nome"] in ("Rua 12", "trunk")]
    for i in avenida[:-1]:
        T.segs[i]["highway"] = "primary"
    par = {"1.6": {"tipo": "varricao", "frequencia": "distancia", "equipes": 5, "varredores": 40,
                   "km_mes": 900.0, "lados": 1, "dias_semana": 5, "dias_mes": 22},
           "1.7": {"tipo": "varricao_mec", "maquinas": 1, "turno": "Noturno", "km_mes": 400.0,
                   "lados": 1, "dias_mes": 22}}
    res = SZ.setorizar(P, ["1.6", "1.7"], "1", T, par, rotear=False)
    ruas = {c: {i for ci in res[c]["circuitos"] for i in ci["idx"]} for c in res}
    check(ruas["1.7"] == set(avenida) and not ruas["1.6"] & ruas["1.7"] and len(ruas["1.6"]) > 1000,
          f"nenhuma rua nos dois planos: {len(ruas['1.6'])} e {len(ruas['1.7'])}")
    pl, km = res["1.6"]["plano"], sum(T.segs[i]["km"] for i in avenida[:-1])
    check(any("mecanizada" in x and f"{km:.1f}".replace(".", ",") in x for x in pl["contas"]),
          f"a conta diz os km que ficam com a mecanizada: {pl['contas']}")
    so = SZ.setorizar(dict(P, servicos=P["servicos"][:1]), ["1.6"], "1", T, par, rotear=False)
    check(set(avenida[:-1]) <= {i for ci in so["1.6"]["circuitos"] for i in ci["idx"]}
          and not any("mecanizada" in x for x in so["1.6"]["plano"]["contas"]),
          "contrato sem mecanizada: a avenida é varrida a pé")


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    v_, b_, l_ = cidade(tmp)
    conta_dos_circuitos()
    parametros_antigos()
    piso_das_vias(tmp, l_)
    ruas_de_terra_que_ligam()
    alerta_do_censo()
    censo_na_base(tmp)
    mecanizada_e_pedacos_soltos()
    cidade_inteira(TE.Territorio(v_, l_, None, b_))
    contrato_com_mecanizada(TE.Territorio(v_, l_, None, b_))
print(f"{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)
