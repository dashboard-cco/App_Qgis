# -*- coding: utf-8 -*-
"""
Testes das regras da Varrição Manual em 5x2 (src/qgis_ia/varricao_manual.py) e da ligação
com a conferência do plano (slu_validar_gdb) e com o perfil SLU.

Rodar com o Python do QGIS (precisa de osgeo e shapely, não precisa do QGIS aberto):
    "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" tests\\test_varricao_manual.py
"""
import math
import os
import shutil
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(AQUI, "..", "src", "qgis_ia")
sys.path.insert(0, PLUGIN)
sys.path.insert(0, os.path.join(PLUGIN, "actions"))

import varricao_manual as VM  # noqa: E402
from osgeo import gdal, ogr, osr  # noqa: E402
from shapely.geometry import LineString, Point, box  # noqa: E402

FALHAS = []
TOTAL = [0]


def check(cond, msg):
    TOTAL[0] += 1
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        FALHAS.append(msg)


SQS, TQS = (1, 0, 1, 0, 1, 0), (0, 1, 0, 1, 0, 1)
SQ, TS, QS = (1, 0, 0, 1, 0, 0), (0, 1, 0, 0, 1, 0), (0, 0, 1, 0, 0, 1)
D1 = (1, 1, 1, 1, 1, 1)


def a1(i):
    d = [0] * 6
    d[i] = 1
    return tuple(d)


def circ(cod, dias, km=6.0, ra=1, turno="Diurno"):
    return {"codigo": cod, "ra": ra, "turno": turno, "dias": dias, "km": km}


# ------------------------------------------------------------------ contas simples
def test_contas():
    check(abs(VM.km_mes(6.3, 3) - 6.3 * 3 * 4.33) < 1e-9, "km por mês = km × dias × 4,33")
    check(math.ceil(VM.metros_para_compensar(4.37, 6, 1)) == 202 and math.ceil(VM.metros_para_compensar(4.37, 6, 2)) == 253
          and math.ceil(VM.metros_para_compensar(4.37, 6, 3)) == 337,
          "compensar 4,37 km/mês: pelo menos 202 m de D1 para A1, 253 m para A2, 337 m para A3")
    check(abs(VM.km_mes(0.3, 1) - VM.km_mes(0.3, 6) + 6.495) < 1e-9, "300 m de D1 para A1 tiram 6,50 km/mês")
    try:
        VM.metros_para_compensar(4.37, 1, 6)
        check(False, "rua para circuito com mais dias não compensa: erro")
    except ValueError:
        check(True, "rua para circuito com mais dias não compensa: erro")
    check(VM.classe(D1) == "D1" and VM.classe(SQS) == "A3" and VM.classe(SQ) == "A2"
          and VM.classe(a1(5)) == "A1", "classe pelos dias")
    check(VM.classe((0, 0, 0, 0, 0, 0, 1)) is None, "só domingo não é classe da 5x2")
    check(VM.classe((1, 1, 1, 1, 0, 0)) is None, "4 dias fica fora do método")
    check(VM.dias_semana([1, None, 1, 0, 1, 0, 1]) == SQS, "7 valores: o domingo sai")
    check(VM.tamanho_medio_texto(2.89) == "TAMANHO MÉDIO GERAL: 5,78 km",
          "tamanho médio 2,89 × 2 = 5,78 (pedido do usuário)")
    check(VM.tamanho_medio_texto(2.8912) == "TAMANHO MÉDIO GERAL: 5,78 km",
          "tamanho médio arredonda a média em 2 casas antes de dobrar")
    check(VM.tamanho_medio_texto(2.8945873) == "TAMANHO MÉDIO GERAL: 5,78 km",
          "tamanho médio arredonda uma vez só (2,8946 → 2,89; o plano real dá 5,78)")
    r = VM.fechar([circ(1, D1, km=5.78947), circ(2, SQS, km=5.7891)])
    check(abs(r["media_exata"] - (5.78947 * 6 + 5.7891 * 3) / 18) < 1e-12,
          "fechamento devolve a média sem arredondar")
    check(VM.folguistas_domingo(20) == 4 and VM.folguistas_domingo(21) == 5
          and VM.folguistas_domingo(24, 6) == 4,
          "folguistas do domingo: pessoas ÷ 5 na 5x2 (÷ 6 na 6x1), para cima")
    check(abs(VM.km_mes_domingo(10, alterna=True) - 10 * 4.42 / 2) < 1e-9 and abs(VM.km_mes_domingo(10) - 44.2) < 1e-9,
          "domingo: km × 4,42 por mês; faixa em domingos alternados conta metade (× 2,21)")
    check(VM.TURMAS_DOMINGO == 2 and [VM.ciclo_do_domingo(w) for w in range(1, 6)] == [1, 2, 1, 2, 1]
          and [VM.ciclo_do_domingo(w, 3) for w in range(1, 5)] == [1, 2, 3, 1],
          "domingo em 2 ciclos: Ciclo 1 na 1ª semana, Ciclo 2 na 2ª, e volta (cada equipe de 15 em 15 dias)")
    check(all(VM.faixa_do_domingo(w) == VM.ciclo_do_domingo(w) for w in range(1, 9)),
          "com 2 ciclos, cada ciclo faz sempre a mesma faixa alternada (ex.: Eixão Sul no Ciclo 1)")
    check(any("só com equipes da RA do domingo" in r["descricao"] for r in VM.REGRAS),
          "regra do domingo: rodízio só com equipes da RA do domingo (sem RAs vizinhas)")
    check(VM.unidade_km([300.0, 250.0, 120.0]) == 0.001 and VM.unidade_km([6.3, 5.9]) == 1.0,
          "sarjeta em metros (plano do edital) ou em km (plano atual)")
    check(abs(VM.media_alvo(6000.0, 200) - 3.0) < 1e-12,
          "meta = sarjeta da semana ÷ (2 × duplas × 5 dias)")


# ------------------------------------------------------------------ fechamento
def test_fechamento():
    cs = [circ(1, D1), circ(2, D1),
          circ(3, SQS), circ(4, SQS), circ(5, TQS),            # 1 par + 1 A3 avulso
          circ(6, SQ), circ(7, TS), circ(8, QS), circ(9, SQ),  # 1 trio + 1 A2 avulso
          circ(10, a1(5), km=6.7)]                             # acima do teto (6,7 > 6,6)
    cs += [circ(11 + i, a1(i)) for i in range(5)] + [circ(16 + i, a1(i)) for i in range(5)]
    cs.append(circ(30, (0, 0, 0, 0, 0, 0, 1)))                # só domingo
    r = VM.fechar(cs)
    L = r["linhas"]
    check(len(L) == 1, "uma linha por RA e turno")
    x = L[0]
    check(x["equipes_6dias"] == 2 + 1 + 1 + 1, f"equipes de 6 dias = D1 + par + trio + A1 de "
          f"sábado ({x['equipes_6dias']})")
    check(x["duplas_5dias"] == 1, "cinco A1 de seg a sex = dupla de 5 dias")
    check((x["avulsos_a3"], x["avulsos_a2"], x["avulsos_a1"]) == (1, 1, 0),
          "avulsos: 1 A3 e 1 A2")
    check(x["dias_avulso"] == 5, "dias de avulso = 3 × A3 + 2 × A2 + A1")
    t = r["turnos"]["Diurno"]
    check(t["folguistas"] == 2, f"folguistas = (5 folgas + 5 dias) ÷ 5 = 2 ({t['folguistas']})")
    check(t["duplas"] == 5 + 1 + 2, f"duplas = equipes + duplas de 5 dias + folguistas "
          f"({t['duplas']})")
    check(t["duplas_6x1"] == 8, f"6x1 com os mesmos dias = dia mais cheio ({t['duplas_6x1']})")
    check([a["codigo"] for a in r["acima"]] == [10], "circuito acima do teto")
    check(r["domingo"] == [30] and r["n"] == len(cs) - 1, "só domingo fica fora do fechamento")
    esperado = sum(c["km"] * sum(c["dias"][:6]) for c in cs) / (2 * sum(
        sum(c["dias"][:6]) for c in cs))
    check(abs(r["media"] - round(esperado, 3)) < 1e-9, "média = Σ km × dias ÷ (2 × Σ dias)")
    check(not [a for a in r["avisos"] if "avulsos" in a], "1 A3 e 1 A2 avulsos não dão aviso")

    # avisos: A1 de sábado demais, A3 avulsos demais, A3 fora do padrão, 4 dias, efetivo
    cs2 = [circ(1, a1(5)), circ(2, a1(5)), circ(3, a1(0)),
           circ(4, SQS), circ(5, SQS), circ(6, (1, 1, 1, 0, 0, 0)), circ(7, (1, 1, 1, 1, 0, 0))]
    r2 = VM.fechar(cs2, efetivo={"Diurno": 1})
    av = " | ".join(r2["avisos"])
    check("A1 de sábado" in av, "aviso: A1 de sábado maior que a do dia útil mais fraco")
    check("A3 avulsos" in av, "aviso: mais de 1 A3 avulso")
    check("fora do padrão" in av, "aviso: A3 com dias fora do padrão")
    check([c["codigo"] for c in r2["fora"]] == [7], "4 dias fica fora do método")
    check("efetivo é 1" in av, "aviso: falta efetivo no turno")
    check(r2["linhas"][0]["avulsos_a3"] == 3, "A3 fora do padrão conta como avulso")

    # grupos de folga e turnos separados
    cs3 = [circ(1, D1, ra=1), circ(2, D1, ra=1), circ(3, D1, ra=22), circ(4, D1, ra=22),
           circ(5, D1, ra=22), circ(6, D1, ra=1, turno="Noturno")]
    sozinhas = VM.fechar(cs3)
    juntas = VM.fechar(cs3, grupos_folga={"Plano + Sudoeste": [1, 22]})
    check(sozinhas["turnos"]["Diurno"]["folguistas"] == 2, "RAs sozinhas: 1 folguista em cada")
    check(juntas["turnos"]["Diurno"]["folguistas"] == 1, "RAs próximas dividem o folguista")
    check(juntas["turnos"]["Noturno"]["equipes_6dias"] == 1 and
          juntas["turnos"]["Noturno"]["folguistas"] == 1, "noturno fecha à parte")
    # cada A3 avulso pede um folguista (aqui: 2 A3 avulsos em RAs diferentes do grupo)
    cs4 = [circ(1, SQS, ra=1), circ(2, SQS, ra=22)]
    r4 = VM.fechar(cs4, grupos_folga={"G": [1, 22]})
    check(r4["turnos"]["Diurno"]["folguistas"] == 2,
          "cada A3 avulso pede um folguista (6 dias de avulso não cabem em 1)")
    r5 = VM.fechar([circ(1, SQ, ra=1), circ(2, TS, ra=22)], grupos_folga={"G": [1, 22]})
    check(r5["turnos"]["Diurno"]["folguistas"] == 1, "dois A2 avulsos cabem num folguista")


# ------------------------------------------------------------------ geometria
def test_geometria():
    def L(x0, x1):
        return LineString([(x0, 0), (x1, 0)])
    e = VM.espalhado([L(0, 100), L(120, 200)])
    check(e["pedacos"] == 1 and not e["motivos"], "linhas a até 30 m = mesmo pedaço")
    e = VM.espalhado([L(0, 500), L(800, 1100)])
    check(e["pedacos"] == 2 and e["maior_salto"] == 300.0 and
          any("pedaço a 300 m" in m for m in e["motivos"]),
          f"pedaço a 300 m do resto: aviso ({e['motivos']})")
    e = VM.espalhado([L(0, 500), L(750, 1100)])
    check(e["maior_salto"] == 250.0 and not e["motivos"],
          f"pedaço a 250 m (no limite): sem aviso ({e['motivos']})")
    e = VM.espalhado([L(0, 300), L(510, 700), L(910, 1000)])
    check(any("entre pedaços" in m for m in e["motivos"]), "mais de 400 m andados: aviso")
    e = VM.espalhado([L(i * 170, i * 170 + 100) for i in range(4)])
    check(any("4 pedaços afastados" in m for m in e["motivos"]),
          f"4 pedaços com mais de 60 m entre eles: aviso ({e['motivos']})")
    e = VM.espalhado([L(i * 150, i * 150 + 100) for i in range(4)])
    check(not e["motivos"], "4 pedaços a 50 m uns dos outros: sem aviso")
    e = VM.espalhado([L(0, 300), L(400, 700), L(800, 1000)])
    check(any("espalhado por 1000 m" in m for m in e["motivos"]),
          f"3 pedaços espalhados por mais de 800 m: aviso ({e['motivos']})")
    e = VM.espalhado([L(0, 500), L(700, 750)])
    check(any("anda 200 m para fazer 50 m" in m for m in e["motivos"]),
          f"anda mais do que o pedaço: aviso ({e['motivos']})")
    g = ogr.CreateGeometryFromWkt("MULTILINESTRING((0 0,500 0),(800 0,1100 0))")
    ps = VM.partes(g)
    check(len(ps) == 2 and VM.espalhado(ps)["maior_salto"] == 300.0, "partes de geometria OGR")
    check(abs(VM.distancia_borda(Point(50, 0.5), box(0, 0, 100, 50)) - 0.5) < 1e-9,
          "distância do ponto até a borda")


def test_trecho_de_antes():
    def ciclo(a):
        """o anel (fechado) como sequência começando no menor vértice, para comparar."""
        a = a[:-1]
        i = a.index(min(a))
        return a[i:] + a[:i]
    # antes: divisa de baixo com um bico de 2 mm em (5, 0); o lado direito tinha (10, 5)
    antes = [(0, 0), (4, 0), (5, 0.002), (5.001, 0.001), (6, 0), (10, 0), (10, 5), (10, 10), (0, 10), (0, 0)]
    # regravado inteiro: o bico sumiu, (4, 0) andou 1 mm e (10, 5) também andou
    atual = [(0, 0), (4.001, 0), (6, 0), (10, 0), (10, 5.001), (10, 10), (0, 10), (0, 0)]
    r = VM.trecho_de_antes(atual, antes, (5, 0.001))
    novo, saem, entram = r
    esperado = [(0, 0), (4, 0), (5, 0.002), (5.001, 0.001), (6, 0), (10, 0), (10, 5.001), (10, 10), (0, 10), (0, 0)]
    check(ciclo(novo) == ciclo(esperado) and saem == [(4.001, 0)] and len(entram) == 3,
          "trecho de antes: só o trecho em volta do ponto volta (o bico), entre os vértices iguais")
    check((10, 5.001) in novo and (10, 5) not in novo, "trecho de antes: o resto do anel fica como está")
    r2 = VM.trecho_de_antes(atual, antes[::-1], (5, 0.001))
    check(r2 is not None and ciclo(r2[0]) == ciclo(esperado), "trecho de antes: anel de antes no outro sentido")
    check(VM.trecho_de_antes([(x + 0.5, y) for x, y in atual], antes, (5, 0)) is None,
          "trecho de antes: sem vértice igual nos dois anéis, não faz nada")
    r3 = VM.trecho_de_antes(atual, antes, (0, 10))
    check(r3 is not None and r3[1] == [] and ciclo(r3[0]) == ciclo(atual),
          "trecho de antes: vértice mais perto já igual ao de antes, anel não muda")


def test_cruzamento():
    # rua com 2,4 m de um lado e 3,5 m do outro, medida entre 6 e 25 m do nó
    med = [("esq", 2.4 + 0.01 * (i % 3 - 1), 6 + i, 0.99) for i in range(15)]
    med += [("dir", 3.5 + 0.01 * (i % 3 - 1), 6 + i, -0.98) for i in range(15)]
    med += [("esq", 1.0, 3.0, 0.5),            # curva da esquina, perto do nó
            ("esq", 0.9, 10.0, 0.3),           # sarjeta que não é paralela ao eixo
            ("dir", 15.0, 12.0, 1.0),          # outra quadra, longe do eixo
            ("dir", 3.4, 30.0, 1.0)]           # longe do nó
    w = VM.meias_larguras(med)
    check(abs(w["esq"][0] - 2.4) < 1e-9 and abs(w["dir"][0] - 3.5) < 1e-9 and w["esq"][1] == 15 and w["dir"][1] == 15,
          "meia largura: cada lado do eixo à parte, só a sarjeta paralela de 6 a 25 m do nó")
    w2 = VM.meias_larguras([("esq", 2.0, 8, 1.0), ("esq", 2.2, 9, 1.0), ("dir", 1.0, 3, 1.0)])
    check(w2 == {"esq": (None, 2), "dir": (None, 0)}, "meia largura: lado com poucas medidas fica sem valor")
    w3 = VM.meias_larguras([("esq", 1.0, 8 + i, 1.0) for i in range(5)] + [("dir", 3.0, 8 + i, 1.0) for i in range(5)],
                           tipica=3.0)
    check(w3 == {"esq": (3.0, 5), "dir": (3.0, 5)}, "meia largura: menos de 60% da típica usa a típica")
    check(VM.recuo_no_cruzamento(2.4, 1.0) == 2.9, "recuo: rua em ângulo reto, 0,5 m depois do meio-fio")
    check(VM.recuo_no_cruzamento(2.42, math.sin(math.radians(84.7))) == 2.97,
          "recuo: rua quase reta (84,7°), 0,5 m na perpendicular dá 2,97 m ao longo do eixo")
    check(VM.recuo_no_cruzamento(3.0, math.sin(math.radians(45))) == 3.75,
          "recuo: rua na diagonal (45°) recua mais ao longo do eixo")
    check(abs(VM.recuo_no_cruzamento(2.0, 0.05) - 5.0) < 0.051, "recuo: para na folga (3 m depois do meio-fio)")


def test_cadeia_de_partes():
    # estacionamento (A, 1) do A1 encosta só na rua de acesso (B, 1) de um D1; a rua encosta no D1 C
    enc = {("A", 1): {("B", 1)}, ("B", 1): {("A", 1), ("C", 0)}, ("C", 0): {("B", 1)}}
    check(VM.cadeia_de_partes(("A", 1), "C", enc) == [("B", 1), ("A", 1)],
          "cadeia de partes: passa antes a rua de acesso e depois o estacionamento")
    check(VM.cadeia_de_partes(("A", 1), "B", enc) == [("A", 1)],
          "cadeia de partes: parte que já encosta no destino vai sozinha")
    check(VM.cadeia_de_partes(("A", 1), "D", enc) is None, "cadeia de partes: sem caminho até o destino")
    check(VM.cadeia_de_partes(("A", 1), "C", enc, pode=lambda p: p != ("B", 1)) is None,
          "cadeia de partes: parte do meio que não pode ir (corpo do circuito, outro turno) corta o caminho")
    # dois caminhos: um com uma parte no meio, outro com duas
    enc2 = {("A", 1): {("B", 1), ("E", 2)}, ("B", 1): {("A", 1), ("F", 3)}, ("F", 3): {("B", 1), ("C", 0)},
            ("E", 2): {("A", 1), ("C", 0)}}
    check(VM.cadeia_de_partes(("A", 1), "C", enc2) == [("E", 2), ("A", 1)],
          "cadeia de partes: pelo caminho com menos partes")


def test_furo_e_vao():
    check(abs(VM.largura_media(5 * 0.04, 2 * (5 + 0.04)) - 0.0397) < 1e-3, "faixa de 5 m x 4 cm: ~4 cm de largura média")
    fio = VM.fecha_furo(5 * 0.0005, 2 * 5.0005, cobre_antes=0.0)
    check(fio[0] and "sobra de acerto" in fio[1], f"furo de 0,5 mm fecha mesmo sem polígono antes: {fio}")
    check(VM.fecha_furo(0.25, 2.0, cobre_antes=0.95)[0], "furo de 0,5 x 0,5 que o plano de antes cobria: fecha")
    ilha = VM.fecha_furo(0.25, 2.0, cobre_antes=0.5)
    check(not ilha[0] and "ilha" in ilha[1], f"furo que o plano de antes não cobria pode ser ilha: fica ({ilha})")
    estreito = VM.fecha_furo(27.26, 2 * 27.26 / 0.156, cobre_antes=0.97)
    check(estreito[0], "furo grande, mas estreito (27 m² com 15,6 cm): fecha se o plano de antes cobria")
    check(not VM.fecha_furo(900.0, 120.0, cobre_antes=1.0)[0], "miolo de quarteirão (30 x 30): fica")
    check(not VM.fecha_furo(2 * 0.0015, 2 * 2.0015, cobre_antes=1.0, entre_vizinhos=True)[0],
          "vão de 1,5 mm entre vizinhos: não se vê, fica")
    check(VM.fecha_furo(2 * 0.05, 2 * 2.05, cobre_antes=1.0, entre_vizinhos=True)[0],
          "vão de 5 cm entre vizinhos que o plano de antes cobria: fecha")


def test_esquina_do_meio_fio():
    # meio-fio que desce a rua de cima (x = 20), faz a curva da esquina (raio 5 m) e segue reto até o T em (-40, 0)
    arco = [(15 + 5 * math.cos(math.radians(-a)), 5 + 5 * math.sin(math.radians(-a))) for a in (0, 22.5, 45, 67.5, 90)]
    cs = [(20, 30)] + arco + [(0, 0), (-40, 0)]
    e = VM.esquina_do_meio_fio(cs, ponta=-1)
    check(e is not None and e[0] == 3 and 100 <= e[1] <= 110,
          f"esquina mais perto do T: o vértice do meio da curva, com uns 107 graus ({e})")
    check(VM.esquina_do_meio_fio(cs, ponta=0) == e, "a mesma esquina vista da outra ponta")
    check(VM.esquina_do_meio_fio([(0, 0), (50, 0), (100, 0.5)], ponta=-1) is None, "meio-fio reto: sem esquina")
    # duas esquinas: a mais perto da ponta pedida, mesmo que a outra seja mais fechada (56 graus)
    dois = [(0, 30), (0, 0), (60, 0), (40, 30)]
    check(VM.esquina_do_meio_fio(dois, ponta=0) == (1, 90.0) and VM.esquina_do_meio_fio(dois, ponta=-1)[0] == 2,
          f"com duas esquinas, fica a mais perto da ponta ({VM.esquina_do_meio_fio(dois, ponta=0)})")
    # ângulo no encontro de dois meios-fios de circuitos diferentes
    a = [(0, 0), (20, 0)]
    g = VM.troca_em_linha_reta(a, [(20, 0), (40, 0.5)])
    check(g is not None and g > 175, f"seguem reto: troca em linha reta ({g})")
    g = VM.angulo_no_encontro(a, [(20, 20), (20, 0)])
    check(g is not None and abs(g - 90) < 1e-6 and VM.troca_em_linha_reta(a, [(20, 20), (20, 0)]) is None,
          f"esquina em L: 90 graus, não é linha reta ({g})")
    check(VM.angulo_no_encontro(a, [(20.5, 0), (40, 0)]) is None, "pontas a 50 cm: não se encontram")


def test_pedacinho_e_km():
    # pedacinho de meio-fio no meio do meio-fio de outros: volta para quem tinha
    check(VM.dono_do_pedacinho([7], [7, 9], dono_antes=7, parte_antes=1.0)[0] == 7,
          "pedacinho que foi junto com a rua volta para quem tinha esse meio-fio")
    # ninguém em volta tinha (era do próprio circuito, que tinha a rua toda): fica com o vizinho dos dois lados
    d = VM.dono_do_pedacinho([4], [4])
    check(d[0] == 4 and "dois lados" in d[1], f"0,88 m no meio do meio-fio do vizinho: fica com ele ({d})")
    check(VM.dono_do_pedacinho([7], [9])[0] is None, "vizinhos diferentes e ninguém tinha: olhar")
    check(VM.dono_do_pedacinho([7, 9], [7, 9])[0] is None, "dois vizinhos dos dois lados: olhar")
    check(VM.dono_do_pedacinho([7], [7], dono_antes=9, parte_antes=1.0)[0] == 7,
          "quem tinha antes não é vizinho: fica com o vizinho dos dois lados")
    check(VM.dono_do_pedacinho([7], [9], dono_antes=9, parte_antes=0.5)[0] is None,
          "quem tinha antes tinha só metade: olhar")
    # o km da sarjeta acompanha o desenho (191: 47,9 m de meio-fio passados à mão, campo com o km de antes)
    d = VM.km_fora_do_desenho(6.13, 6177.9)
    check(d is not None and abs(d + 47.9) < 1e-6, f"campo 47,9 m menor que o desenho ({d})")
    check(VM.km_fora_do_desenho(5.0, 5000.6) is None, "60 cm de diferença: dentro da tolerância de 1 m")
    check(abs(VM.km_fora_do_desenho(6130.0, 6177.9, fator=0.001) + 47.9) < 1e-6, "campo em metros (fator 0,001)")
    check(VM.km_fora_do_desenho(None, 10.0) is None, "sem km no campo: o erro é outro (extensao_sarjeta)")
    # rua que segue reta por um nó fica num circuito só (troca no nó de um T = rua cortada no meio)
    no = (0.0, 0.0)
    bracos = [(1, [no, (-23.0, -1.5)]), (2, [no, (18.0, -3.5)]), (2, [no, (2.0, 17.0)])]
    r = VM.rua_cortada_no_no(bracos)
    check(len(r) == 1 and r[0][:2] == (1, 2) and r[0][2] >= 160, f"avenida do 1 que segue reta no 2: cortada no nó ({r})")
    check(VM.rua_cortada_no_no([(2, b) for _, b in bracos]) == [], "avenida inteira no mesmo circuito: não é corte")
    check(VM.rua_cortada_no_no([(1, [no, (0.0, -20.0)]), (2, [no, (20.0, 0.0)])]) == [], "esquina em L: a troca é certa")
    cruz = [(1, [no, (-20.0, 0.0)]), (2, [no, (20.0, 0.0)]), (3, [no, (0.0, 20.0)]), (3, [no, (0.0, -20.0)])]
    check(VM.rua_cortada_no_no(cruz) == [], "cruzamento de 4 ruas: os dois lados têm esquina, a troca é certa")
    dia_noite = [(1, [no, (-20.0, 0.0)]), (9, [no, (-20.0, 0.3)]), (1, [no, (20.0, 0.0)]), (1, [no, (0.0, -20.0)])]
    check(VM.rua_cortada_no_no(dia_noite) == [], "a rota do dia segue pelos dois lados: a da noite só termina no nó")
    domingo = [(1, [no, (-20.0, 0.0)]), (7, [no, (-20.0, 0.2)]), (2, [no, (20.0, 0.0)]), (7, [no, (20.0, 0.2)]),
               (2, [no, (0.0, -20.0)])]
    check([r[:2] for r in VM.rua_cortada_no_no(domingo)] == [(1, 2)],
          "o circuito de domingo que segue pelos dois lados não esconde a troca do 1 para o 2")
    check([r[:2] for r in VM.rua_cortada_no_no([(5, [no, (-20.0, 0.0)]), (4, [no, (20.0, 1.0)])])] == [(4, 5)],
          "troca no meio da rua (nó de 2 braços): cortada")
    linhas = [(1, [(-30.0, 0.0), (0.0, 0.0)]), (2, [(0.0, 0.0), (30.0, 0.0)]), (2, [(0.0, 0.0), (0.0, -30.0)]),
              (3, [(30.0, 0.0), (30.0, -30.0)]), (6, [(100.0, 0.0), (130.0, 0.0)]), (6, [(130.0, 0.0), (160.0, 0.0)])]
    rc = VM.ruas_cortadas(linhas)
    check(len(rc) == 1 and rc[0][:4] == (0.0, 0.0, 1, 2), f"no plano, só o T em (0, 0): {rc}")
    # parte pequena do polígono que sobra sem rota vai para o vizinho com mais divisa
    check(VM.vizinho_da_parte_solta(4.31, False, {4: 10.82}, 10.82) == 4, "4,31 m² cercados pelo vizinho: vão para ele")
    check(VM.vizinho_da_parte_solta(4.31, True, {4: 10.82}, 10.82) is None, "com rota do circuito: fica")
    check(VM.vizinho_da_parte_solta(80.0, False, {4: 40.0}, 40.0) is None, "parte de 80 m²: não é sobra, fica")
    check(VM.vizinho_da_parte_solta(3.0, False, {4: 2.0, 5: 3.0}, 6.0) == 5 and
          VM.vizinho_da_parte_solta(3.0, False, {4: 2.0, 5: 3.0}, 7.0) is None,
          "o vizinho com mais divisa, se tem metade da borda ou mais")


def test_sobreposicao_entre_turnos():
    # a parte do polígono passou do 2 para o 1 (mesmo turno), com a sobreposição do 7 (domingo) em cima dela
    antes = {(2, 7): 498.477, (1, 6): 120.0}
    depois = {(1, 7): 249.2, (7, 2): 249.269, (1, 6): 120.0}
    n = VM.sobreposicao_nova_entre_turnos(antes, depois)
    check(list(n) == [(1, 7)] and n[(1, 7)] == (0.0, 249.2), f"sem dizer quem trocou, o par (1, 7) parece novo ({n})")
    check(VM.sobreposicao_nova_entre_turnos(antes, depois, grupos=[{1, 2}]) == {},
          "com o 1 e o 2 juntos: os 498 m² viraram 249 + 249, a soma não subiu")
    n = VM.sobreposicao_nova_entre_turnos(antes, {**depois, (1, 7): 300.0}, grupos=[{1, 2}])
    check(list(n) == [("1+2", 7)] and n[("1+2", 7)] == (498.477, 549.269), f"a soma subiu 50,8 m²: nova ({n})")
    check(VM.sobreposicao_nova_entre_turnos(antes, {**depois, (1, 7): 249.209}, grupos=[{1, 2}]) == {},
          "subir 1 dm² ou menos na soma é arredondamento")
    outro = {(1, 7): 249.2, (7, 2): 249.269, (6, 1): 121.0}
    n = VM.sobreposicao_nova_entre_turnos(antes, outro, grupos=[{1, 2}])
    check(list(n) == [("1+2", 6)], f"outro vizinho do grupo que cresceu 1 m² (par escrito ao contrário): novo ({n})")
    check(VM.sobreposicao_nova_entre_turnos({}, {(1, 2): 5.0}, grupos=[{1, 2}]) == {},
          "par de dois circuitos do mesmo grupo (mesmo turno) não entra")
    check(VM.sobreposicao_nova_entre_turnos({(3, 4): 10.0}, {(4, 3): 10.0}) == {}, "(3, 4) e (4, 3) são o mesmo par")


# ------------------------------------------------------------------ pontos de apoio
def test_pontos_apoio(tmp):
    A, B = box(0, 0, 100, 100), box(120, 0, 220, 100)
    lug = [(VM.chave_lugar(110, 50, "Posto 1"), Point(110, 50)),      # entre os dois (10 m)
           (VM.chave_lugar(50, 50, "Posto 2"), Point(50, 50)),        # dentro de A
           (VM.chave_lugar(50, 50, "POSTO 2 "), Point(50, 50)),       # o mesmo lugar
           (VM.chave_lugar(1000, 50, "Posto 3"), Point(1000, 50))]    # longe de tudo
    ligs, longe = VM.ligar_pontos_apoio(lug, {"A": A, "B": B})
    por = {}
    for k, c, d in ligs:
        por.setdefault(k[2], []).append(c)
    check(sorted(por["posto 1"]) == ["A", "B"], "ponto entre dois circuitos vai para os dois")
    check(por["posto 2"] == ["A"], "ponto dentro de um circuito vai só para ele")
    check(len(ligs) == 4, "mesmo lugar (posição e nome) conta uma vez")
    check(por["posto 3"] == ["B"] and longe and longe[0][1] == "B",
          "ponto longe de tudo vai para o mais perto e sai na lista dos longe")

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(31983)
    plano = os.path.join(tmp, "plano.gpkg")
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(plano)
    lyr = ds.CreateLayer("lm_area_circuito_planejado", srs, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("codigo_circuito", ogr.OFTInteger64))
    for cod, wkt in ((131001, "POLYGON((0 0,100 0,100 100,0 100,0 0))"),
                     (131002, "POLYGON((120 0,220 0,220 100,120 100,120 0))")):
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
        f.SetField("codigo_circuito", cod)
        lyr.CreateFeature(f)
    ds = None
    ent = os.path.join(tmp, "apoio.shp")
    ds = ogr.GetDriverByName("ESRI Shapefile").CreateDataSource(ent)
    lyr = ds.CreateLayer("apoio", srs, ogr.wkbPoint, options=["ENCODING=UTF-8"])
    lyr.CreateField(ogr.FieldDefn("ESTABELECI", ogr.OFTString))
    lyr.CreateField(ogr.FieldDefn("CIRCUITO", ogr.OFTInteger64))
    for x, nome, ant in ((110, "Padaria São João", 1), (50, "Posto", 2), (50, "posto", 2)):
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkt(f"POINT({x} 50)"))
        f.SetField("ESTABELECI", nome)
        f.SetField("CIRCUITO", ant)
        lyr.CreateFeature(f)
    ds = None
    saida = os.path.join(tmp, "apoio_novo.shp")
    r = VM.pontos_apoio_por_circuito(ent, plano, saida)
    check(r["lugares"] == 2 and r["registros"] == 3 and r["circuitos_com_ponto"] == 2,
          f"arquivo de pontos de apoio: 2 lugares → 3 registros ({r})")
    ds = ogr.Open(saida)
    fs = [(f.GetField("ESTABELECI"), f.GetField("CIRCUITO"), f.GetField("CIRC_ANT"),
           f.GetField("DIST_M")) for f in ds.GetLayer()]
    ds = None
    check(("Padaria São João", 131001, 1, 10.0) in fs and ("Padaria São João", 131002, 1, 10.0)
          in fs, "registro por circuito, com circuito antigo, distância e acento")
    check(os.path.exists(os.path.join(tmp, "apoio_novo.cpg")), "shapefile em UTF-8 (.cpg)")


# ------------------------------------------------------------------ listas de duplas
def test_listas(tmp):
    arqs = []
    for i, nome in enumerate(("VM e Dupla Lado Norte Diurno.pdf",
                              "VM e Dupla LADO NORTE DIURNO (1).pdf",
                              "VM e Dupla Noturno.pdf")):
        a = os.path.join(tmp, nome)
        open(a, "w").close()
        t = time.time() - 1000 + [0, 500, 100][i]
        os.utime(a, (t, t))
        arqs.append(a)
    v = [os.path.basename(a) for a in VM.listas_validas(arqs)]
    check(v == ["VM e Dupla Noturno.pdf", "VM e Dupla LADO NORTE DIURNO (1).pdf"],
          f"vale só a versão mais nova, lidas da mais antiga para a mais nova ({v})")
    out, origem = VM.juntar_listas([("pdf", {"VM001": "pdf antigo", "VM002": "pdf"}),
                                   ("xlsx", {"VM001": "planilha", "VM003": "planilha"}),
                                   ("pdf", {"VM001": "pdf novo"})])
    check(out == {"VM001": "pdf novo", "VM002": "pdf", "VM003": "planilha"},
          "PDF ganha da planilha; a planilha completa o que falta")
    check(origem["VM003"] == "xlsx" and origem["VM001"] == "pdf", "origem de cada VM")
    check(VM.chave_vm("VM 18") == "VM018" and VM.chave_vm("vm-018") == "VM018"
          and VM.chave_vm("sem número") is None, "chave do VM com 3 algarismos")
    check(VM.matricula("0123") == VM.matricula(123) == VM.matricula(123.0) == VM.matricula(" 00123 ") == 123
          and VM.matricula("") is None and VM.matricula(None) is None and VM.matricula("-") == "-",
          "matrícula: o zero da frente não conta; vazia = None; '-' fica como texto")
    rep = VM.matriculas_repetidas([("0123", "ANA"), (123, "BIA"), ("77", "CAIO"), (77.0, "CAIO"),
                                   ("-", "X"), ("-", "Y"), ("", "Z"), (88, "")])
    check(rep == {123: ["ANA", "BIA"]},
          f"matrícula repetida com nomes diferentes vai em amarelo; mesma pessoa em 2 listas não ({rep})")


# ------------------------------------------------------------------ funcionários x lista oficial
def test_funcionarios():
    cn = VM.comparar_nomes
    check(cn("JOÃO DA SILVA (FÉRIAS)", "joao da silva") == "igual",
          "nome: acento, caixa e (FÉRIAS) não contam")
    check(cn("MARIA DO C. FREITAS LIMA", "MARIA DO CARMO F. LIMA") == "abreviado"
          and cn("OTAVIO DOS REIS", "OTAVIO REIS") == "abreviado"
          and cn("PAULO ROBERTO NUNES", "PAULO NUNES") == "abreviado",
          "nome abreviado: iniciais dos dois lados, conector e sobrenome a menos")
    check(cn("RAFAELA SOUZA", "RAFAELA SOUSA") == "grafia"
          and cn("PEDROHENRIQUE", "PEDRO HENRIQUE ALVES") == "grafia",
          "grafia: letra trocada e espaço a menos")
    check(cn("MARINA COSTA", "MARIANA COSTA") == "grafia" and cn("PAULO NUNES", "PEDRO NUNES") == "diferente"
          and cn("LUCAS MOURA", "TIAGO REIS") == "diferente",
          "nome parecido dá 'grafia' (não prova que é a mesma pessoa); primeiro nome diferente = diferente")
    mv = VM.matriculas_vizinhas
    check(mv("4512", 4521) and mv(4512, "04513") and not mv(4512, 4512) and not mv(4512, 2514)
          and not mv(4512, 45120) and not mv(1234, 4321) and not mv("-", "-") and not mv(None, 1234),
          "matrículas vizinhas: 1 algarismo diferente ou 2 vizinhos trocados; o zero da frente não conta")
    oficial = [{"matricula": 4512, "nome": "ANA PAULA SOUZA LIMA", "vm": "VM 7"},  # outro nº no mesmo VM
               {"matricula": 7310, "nome": "MARINA COSTA", "vm": 3},       # nome parecido em outro VM
               {"matricula": "06021", "nome": "CARLOS EDUARDO MENDES"},    # sem VM, números vizinhos
               {"matricula": 8800, "nome": "BRUNO ALVES", "vm": None},     # sem VM, número longe
               {"matricula": 7731, "nome": "HELENA BARROS"},               # sem VM, vizinho, só grafia
               {"matricula": 3301, "nome": "TIAGO REIS", "vm": 12},        # está certo na planilha
               {"matricula": 5150, "nome": "JULIA", "vm": 15},             # só o primeiro nome
               {"matricula": 2468, "nome": "PEDRO NUNES"},                 # homônimos de números vizinhos
               {"matricula": 2486, "nome": "PEDRO NUNES", "vm": 21}]
    planilha = [{"matricula": 9001, "nome": "ANA P. LIMA", "vm": 7},
                {"matricula": 5800, "nome": "MARIANA COSTA", "vm": 9},
                {"matricula": 6012, "nome": "CARLOS E. MENDES", "vm": 30},
                {"matricula": 1188, "nome": "BRUNO ALVES", "vm": 31},
                {"matricula": 7713, "nome": "HELENA BAROS", "vm": 40},
                {"matricula": 3301, "nome": "TIAGO REIS", "vm": 12},
                {"matricula": 3310, "nome": "TIAGO REIS", "vm": 12},
                {"matricula": 5151, "nome": "JULIA SANTOS", "vm": 15},
                {"matricula": 2486, "nome": "PEDRO NUNES", "vm": 21}]

    def trocadas(of):
        pares = VM.matriculas_trocadas(of, planilha)
        return [(VM.matricula(p["matricula"]), f["matricula"]) for p, f in pares]
    t = trocadas(oficial)
    check(t == [(4512, 9001), (6021, 6012)],
          f"mesma pessoa com outro número: no mesmo VM, ou sem VM com números vizinhos e nome igual ou "
          f"abreviado; nome parecido sozinho, número longe, homônimo e só o primeiro nome não ({t})")
    t = trocadas([dict(oficial[1], vm=9)])
    check(t == [(7310, 5800)], f"no mesmo VM, o nome parecido vira par para conferir ({t})")


# ------------------------------------------------------------------ lista de funcionários editada
def _p(m, nome, vm=None, **extra):
    return dict(matricula=m, nome=nome, vm=vm, **extra)


def test_funcionarios_editados():
    """Decisão de 14/12/2026: o usuário troca ou apaga matrículas na lista de funcionários, ou
    digita a pessoa de novo no fim com o número certo; a escala acompanha e as listas antigas não
    trazem o número velho de volta. Nomes e números inventados."""
    otavio_velho = _p(5120, "OTAVIO TESTE LIMA", "VM 30", turno="Noturno", monitor="M1",
                      trecho="Asa X", lista="Lista.pdf")
    antes = [_p(4410, "LARA TESTE NUNES", "VM 21"), _p(4401, "BEATRIZ TESTE ROCHA", "VM 18"),
             otavio_velho, _p(5210, "NAIR TESTE COSTA", "VM 40"), _p(6000, "RUI TESTE PAZ", "VM 50"),
             _p(7100, "ALICE TESTE MOTA", "VM 60"), _p(7100, "IRENE TESTE VAZ", "VM 61"),
             _p(8100, "CAIO TESTE REIS", "VM 70"), _p(8100, "DARA TESTE SÁ", "VM 71"),
             _p(9100, "JOSE TESTE SILVA", "VM 80"), _p(9200, "JOSÉ TESTE SILVA", "VM 81"),
             _p(9900, "ZECA TESTE SAIU", "VM 90"),
             _p(3030, "TOMAS TESTE TROCA", "VM 91"), _p(3003, "UGO TESTE TROCA", "VM 92"),
             _p(2020, "PIA TESTE LUZ", "VM 15"), _p(2002, "ELI TESTE LUZ", "VM 16")]
    otavio_novo = _p(5210, "ÓTAVIO TESTE LIMA", "VM30", turno=None, monitor="", trecho=None)
    depois = [_p(4401, "LARA TESTE NUNES", "VM 21"),          # trocou (o número era da BEATRIZ)
              _p(None, "BEATRIZ TESTE ROCHA", "VM 18"),       # apagou
              otavio_velho, otavio_novo,                       # digitou de novo no fim; a velha ficou
              _p("", "NAIR TESTE COSTA", "VM 40"),            # apagou (o número foi para o OTAVIO)
              _p(6000, "RUI TESTE PAZ", "VM 50"),
              _p(7010, "ALICE TESTE MOTA", "VM 60"), _p(7100, "IRENE TESTE VAZ", "VM 61"),
              _p(8111, "CAIO TESTE REIS", "VM 70"), _p(8100, "DARA TESTE SÁ", "VM 71"),
              _p(9300, "JOSE TESTE SILVA", "VM 80"), _p(9200, "JOSÉ TESTE SILVA", "VM 81"),
              _p(3003, "TOMAS TESTE TROCA", "VM 91"), _p(3030, "UGO TESTE TROCA", "VM 92"),
              _p(2002, "PIA TESTE LUZ", "VM 15"), _p(2002, "ELI TESTE LUZ", "VM 16")]
    escala = [dict(pos="E1", matricula=4410, vm="VM 21"), dict(pos="E2", matricula=4401, vm="VM 18"),
              dict(pos="E3", matricula=5120, vm="VM 30"), dict(pos="E4", matricula="05210", vm="VM 40"),
              dict(pos="E5", matricula=6000, vm="VM 50"), dict(pos="E6", matricula=7100, vm="VM 60"),
              dict(pos="E7", matricula=7100, vm="VM 61"), dict(pos="E8", matricula=8100, vm="VM 99"),
              dict(pos="E9", matricula=9100, vm="VM 80"), dict(pos="E10", matricula=9900, vm="VM 90"),
              dict(pos="E11", matricula=3030, vm="VM 91"), dict(pos="E12", matricula=3003, vm="VM 92"),
              dict(pos="E13", matricula=4401, vm="VM 21"),     # o usuário já acertou à mão
              dict(pos="E14", matricula=1234, vm="VM 1"), dict(pos="E15", matricula=None, vm="VM 2"),
              dict(pos="E16", matricula=2020, vm="VM 15"), dict(pos="E17", matricula=2002, vm="VM 16")]
    mud = VM.acompanhar_matriculas(antes, depois, escala)
    got = {x["linha"]["pos"]: (x["situacao"], x["para"]) for x in mud}
    esperado = {"E1": ("trocada", 4401), "E2": ("apagada", None), "E3": ("trocada", 5210),
                "E4": ("apagada", None), "E6": ("trocada", 7010), "E8": ("ambigua", 8100),
                "E9": ("ambigua", 9100), "E11": ("trocada", 3003), "E12": ("trocada", 3030),
                "E16": ("trocada", 2002)}
    check(got == esperado,
          "a escala acompanha: número trocado, apagado, digitado de novo no fim, repetido decidido "
          "pelo VM, troca entre duas pessoas; sem VM que decida ou com homônimos vai para o usuário; "
          f"o igual, quem saiu e a linha já acertada ficam ({got})")
    nota = {x["linha"]["pos"]: x["nota"] for x in mud}
    check("a 4401 ficou com LARA TESTE NUNES" in (nota["E2"] or "")
          and nota["E2"].startswith("BEATRIZ TESTE ROCHA: sem matrícula")
          and "a 5210 ficou com ÓTAVIO TESTE LIMA" in (nota["E4"] or ""),
          f"número apagado: a nota diz com quem ficou o número ({nota.get('E2')}; {nota.get('E4')})")
    check("também está com ELI TESTE LUZ" in (nota["E16"] or "") and nota["E1"] is None,
          f"número novo que ainda é de outra pessoa: a nota avisa ({nota.get('E16')})")
    check(all(x["linha"] is escala[int(x["linha"]["pos"][1:]) - 1] for x in mud)
          and escala[0]["matricula"] == 4410, "devolve as linhas da escala sem mudar nada no lugar")

    velhas = VM.linhas_velhas_repetidas(antes, depois)
    check(len(velhas) == 1 and velhas[0][0] is otavio_velho and velhas[0][1] is otavio_novo
          and velhas[0][2] == {"turno": "Noturno", "monitor": "M1", "trecho": "Asa X"},
          "a pessoa digitada de novo: a linha velha sai e a nova só ganha os campos vazios (o VM "
          f"como o usuário digitou; a lista de origem não vem) ({velhas})")

    aba = [x for x in depois if x is not otavio_velho] + [_p(1111, "BIA TESTE DIGITADA")]
    listas = [_p("4410", "LARA TESTE NUNES"), _p("4401", "BEATRIZ TESTE ROCHA"),
              _p("5120", "OTAVIO TESTE LIMA"), _p("5210", "NAIR TESTE COSTA"),
              _p("6000", "RUI TESTE PAZ"), _p("7100", "IRENE T. VAZ"), _p("6500", "GABI TESTE NOVA"),
              _p("", "HUGO TESTE SEM NUMERO"), _p("6111", "RUI TESTE PAZ"), _p("", "BIA TESTE DIGITADA")]
    entram, nao_voltam = VM.quem_entra_das_listas(aba, listas)
    e = [x["nome"] for x in entram]
    n = sorted((p["nome"], [str(m) for m in ms]) for p, ms in nao_voltam)
    check(e == ["GABI TESTE NOVA", "HUGO TESTE SEM NUMERO"],
          "ao refazer a lista, das listas entram só as pessoas novas (com ou sem número; a aba tem "
          f"outras linhas sem número); número apagado e nome corrigido à mão não voltam ({e})")
    check(n == [("BIA TESTE DIGITADA", ["1111"]), ("LARA TESTE NUNES", ["4401"]),
                ("OTAVIO TESTE LIMA", ["5210"]), ("RUI TESTE PAZ", ["6000"])],
          "quem está na aba com outro número não volta com o velho e vai à parte para conferir "
          f"(o homônimo que só está nas listas também) ({n})")
    e, _ = VM.quem_entra_das_listas(aba, [_p("", "HUGO TESTE SEM NUMERO")])
    check([x["nome"] for x in e] == ["HUGO TESTE SEM NUMERO"],
          "o único sem número das listas entra, mesmo com linhas sem número na aba (sem número não "
          f"acha linha nenhuma pelo número) ({e})")


def test_vm_das_equipes():
    """O VM da equipe segue a dupla e os VMs novos vão para as equipes sem VM (decisão de
    14/12/2026). Matrículas e VMs inventados."""
    lista = [dict(matricula=1001, vm="VM 10"), dict(matricula=1002, vm="VM 10"),
             dict(matricula=2001, vm="RESERVA 2"), dict(matricula=2002, vm="VM 20"),
             dict(matricula=3001, vm="VM115"), dict(matricula=8001, vm="VM 80"), dict(matricula=8002, vm="VM 81"),
             dict(matricula=5001, vm="VM 902", vm_novo=True),        # a dupla do 902 já chegou
             dict(matricula=None, vm="VM 900", vm_novo=True), dict(matricula=None, vm="VM 900", vm_novo=True),
             dict(matricula=None, vm="VM 901", vm_novo=True), dict(matricula=None, vm="VM 902", vm_novo=True),
             dict(matricula=7001, vm="VM 70"), dict(matricula=7002, vm="VM 70")]
    equipes = [dict(equipe="EQ-A", matriculas=[1001, 1002]), dict(equipe="EQ-B", matriculas=[2001, 2002]),
               dict(equipe="EQ-C", matriculas=["03001", None]), dict(equipe="EQ-D", matriculas=[5001, 9999]),
               dict(equipe="F-1", matriculas=[None, None]), dict(equipe="F-2", matriculas=["-", 4001]),
               dict(equipe="F-3", matriculas=[None, None]),
               dict(equipe="EQ-E", matriculas=[7001]), dict(equipe="EQ-F", matriculas=[7002]),
               dict(equipe="EQ-G", matriculas=[8001, 8002])]
    vm, recebe, repetidos = VM.vms_das_equipes(equipes, lista)
    check([vm[e] for e in ("EQ-A", "EQ-B", "EQ-C", "EQ-D", "EQ-G")] == ["VM010", "VM020", "VM115", "VM902", "VM080"],
          "o VM da equipe é o da 1ª pessoa com VM: RESERVA (mesmo com número) passa a vez, \"VM115\" = "
          f"\"VM 115\", o zero da frente da matrícula não conta e a dupla do VM novo leva o VM ({vm})")
    check((vm["F-1"], vm["F-2"], vm["F-3"]) == ("VM900", "VM901", None)
          and recebe == {"VM900": "F-1", "VM901": "F-2"},
          "equipes sem VM recebem, de cima para baixo, os VMs novos que nenhuma dupla usa (cada um "
          f"uma vez); acabaram, sem VM ({vm}; {recebe})")
    check(repetidos == ["VM070"], f"o mesmo VM em duas equipes (dupla separada) vai para o amarelo ({repetidos})")
    lista2 = [x for x in lista if x["vm"] != "VM 900"] + [dict(matricula=6001, vm="VM 900")]
    equipes[6]["matriculas"] = [6001, None]                    # a dupla do 900 entrou na F-3
    vm2, recebe2, _ = VM.vms_das_equipes(equipes, lista2)
    check((vm2["F-1"], vm2["F-2"], vm2["F-3"]) == ("VM901", None, "VM900") and recebe2 == {"VM901": "F-1"},
          f"quando a dupla do VM novo chega a uma equipe, o VM vai com ela e as outras se ajustam ({vm2})")
    c = VM.observacao_com_notas
    gerador = ("sugestão:", "o VM varre hoje em")
    check(c("sugestão: nova", "sugestão: velha\nminha nota", gerador) == "sugestão: nova\nminha nota"
          and c("", "minha nota", gerador) == "minha nota" and c("", "o VM varre hoje em X", gerador) == ""
          and c("o VM varre hoje em X", "o VM varre hoje em X", gerador) == "o VM varre hoje em X",
          "Observação refeita: a nota à mão fica embaixo do texto novo; o texto velho do gerador é refeito")


# ------------------------------------------------------------------ perfil
def test_perfil():
    from planos import perfil
    import dimensionamento as DM
    p = perfil.perfil_slu_df()
    textos = [r["descricao"] for r in p["regras"]]
    check(sum(1 for t in textos if t.startswith("Varrição manual")) == len(VM.REGRAS),
          "perfil SLU traz as regras da varrição manual")
    check(not perfil.valida(p), "perfil continua válido no esquema")
    check(all(r["tipo"] in perfil.TIPOS_REGRA for r in VM.REGRAS), "tipos de regra válidos")
    txt = DM._textos_servico(p, "P5", ["varricao manual", "varrição manual"])
    check(not any(DM._numero_antes(t, "equipes") for t in txt),
          "as regras não mudam o nº de equipes lido pelo dimensionamento")


# ------------------------------------------------------------------ conferência do plano
def _feat(lyr, wkt, **attrs):
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
    for k, v in attrs.items():
        f.SetField(k, v)
    lyr.CreateFeature(f)


def montar_gdb(tmp):
    """VA01.gdb de teste com 2 circuitos (também usado em test_parametros_varricao.py):
    130001 (A3 seg-qua-sex, 7.000 m de sarjeta, rua a 430 m do resto) e 130002 (A3
    ter-qui-sáb, 300 m, ponto de fim a 0,5 m da borda)."""
    import slu
    r = slu.slu_criar_gdb("P5", 1, tmp, carregar=False)
    gdb = r["gdb"]
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    pol = ds.GetLayerByName("lm_area_circuito_planejado")
    lin = ds.GetLayerByName("st_circuito_planejado")
    pts = ds.GetLayerByName("st_circuito_inicio_fim")
    q = ds.GetLayerByName("st_circuito_planejado_real")
    x0, y0 = 190000, 8250000
    # 130001: A3 seg-qua-sex, duas partes a 400 m e 7.000 m de sarjeta (acima do teto)
    # 130002: A3 ter-qui-sáb compacto, com o ponto de fim a 0,5 m da borda
    for cod, dx, dias, partes in ((130001, 0, dict(segunda=1, quarta=1, sexta=1), 2),
                                  (130002, 2000, dict(terca=1, quinta=1, sabado=1), 1)):
        xa = x0 + dx
        wkt = f"(({xa-20} {y0-20},{xa+320} {y0-20},{xa+320} {y0+20},{xa-20} {y0+20},{xa-20} {y0-20}))"
        if partes == 2:
            xb = xa + 720
            wkt += f",(({xb} {y0-20},{xb+100} {y0-20},{xb+100} {y0+20},{xb} {y0+20},{xb} {y0-20}))"
        _feat(pol, f"MULTIPOLYGON({wkt})", codigo_circuito=cod, codigo_ra=11,
              enderecamento="SHCES Quadra 1", horario_inicio="2024/01/01 06:30:00",
              horario_termino="2024/01/01 14:50:00", id_tipo_equipamento=6,
              local_destinacao="Transbordo", turno="Diurno", **dias)
        for i in range(3):
            _feat(lin, f"MULTILINESTRING(({xa+100*i} {y0},{xa+100*(i+1)} {y0}))",
                  codigo_circuito=cod, deslocamento=0)
        if partes == 2:     # rua no pedaço separado, a 430 m do resto
            _feat(lin, f"MULTILINESTRING(({xb+10} {y0},{xb+90} {y0}))",
                  codigo_circuito=cod, deslocamento=0)
        _feat(pts, f"POINT({xa} {y0})", codigo_circuito=cod, endereco="SHCES Q1",
              horario="2024/01/01 06:30:00", turno="Diurno", tipo=1)
        yf = y0 + 19.5 if cod == 130002 else y0
        if cod == 130002:
            _feat(lin, f"MULTILINESTRING(({xa+300} {y0},{xa+300} {yf}))",
                  codigo_circuito=cod, deslocamento=0)
        _feat(pts, f"POINT({xa+300} {yf})", codigo_circuito=cod, endereco="SHCES Q1",
              horario="2024/01/01 14:50:00", turno="Diurno", tipo=0)
        _feat(q, f"MULTILINESTRING(({xa} {y0+5},{xa+300} {y0+5}))", codigo_circuito=cod)
    ds = None
    slu.slu_preencher_atributos(gdb, backup=False)
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    q = ds.GetLayerByName("st_circuito_planejado_real")
    for f in q:
        if f.GetField("codigo_circuito") == 130001:
            f.SetField("extensao_sarjeta", 7000.0)
            q.SetFeature(f)
    ds = None
    return gdb


def test_conferencia(tmp):
    import slu
    gdb = montar_gdb(tmp)
    xlsx = os.path.join(tmp, "conferencia.xlsx")
    com = slu.slu_validar_gdb(gdb, relatorio_xlsx=xlsx)
    sem = slu.slu_validar_gdb(gdb, regras_varricao=False)
    from openpyxl import load_workbook
    wb = load_workbook(xlsx)
    check("Fechamento 5x2" in wb.sheetnames, "relatório .xlsx com a aba 'Fechamento 5x2'")
    if "Fechamento 5x2" in wb.sheetnames:
        vals = [c for row in wb["Fechamento 5x2"].iter_rows(values_only=True) for c in row]
        check("Diurno" in vals and "Duplas na 6x1 (mesmos dias)" in vals and 130001 not in vals,
              "aba do fechamento com o resumo por turno e por RA")
    wb.close()
    regras = {i["regra"] for i in com["itens"]}
    check(com["erros"] == sem["erros"], "as regras do método só dão avisos (erros iguais)")
    check("teto_varredor" in regras, "conferência: circuito acima do teto")
    check("circuito_espalhado" in regras, "conferência: circuito espalhado (rua a 430 m do resto)")
    check("ponto_borda" in regras, "conferência: ponto a menos de 1 m da borda")
    check(not {"teto_varredor", "circuito_espalhado", "ponto_borda"} & {
        i["regra"] for i in sem["itens"]}, "regras_varricao=False desliga as regras do método")
    v = com.get("varricao_5x2") or {}
    d = (v.get("turnos") or {}).get("Diurno") or {}
    check(d.get("equipes_6dias") == 1 and d.get("folguistas") == 1 and d.get("duplas") == 2,
          f"resumo 5x2: 1 par de A3 + 1 folguista ({d.get('equipes_6dias')}, "
          f"{d.get('folguistas')}, {d.get('duplas')})")
    check(abs(v.get("media_km_varredor", 0) - (7.0 * 3 + 0.3 * 3) / (2 * 6)) < 0.001,
          "média em km com a sarjeta gravada em metros")
    check("varricao_5x2" not in sem, "sem as regras, sem o resumo 5x2")


def test_rota_dentro(tmp):
    """A rota fora do próprio polígono dá erro com a tolerância da topologia (1 mm): a
    ponta que passa 5 mm da divisa é erro, e com 1 cm de tolerância ela passava."""
    import slu
    pasta = os.path.join(tmp, "dentro")
    os.makedirs(pasta)
    gdb = montar_gdb(pasta)
    xa, y0 = 190000 + 2000, 8250000          # circuito 130002: o polígono vai até y0 + 20

    def erros(mm):
        ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
        _feat(ds.GetLayerByName("st_circuito_planejado"),
              f"MULTILINESTRING(({xa+100} {y0},{xa+100} {y0 + 20 + mm / 1000.0}))",
              codigo_circuito=130002, deslocamento=0)
        ds = None
        r = slu.slu_validar_gdb(gdb, regras_varricao=False)
        return sum(1 for i in r["itens"] if i["regra"] == "linha_dentro_poligono")
    check(erros(0.5) == 0, "ponta da rota 0,5 mm fora do polígono: dentro da tolerância da topologia")
    check(erros(5) == 1, "ponta da rota 5 mm fora do polígono: erro (Must Be Inside)")


def test_sarjeta_dupla(tmp):
    """A mesma sarjeta em dois circuitos do mesmo turno é erro (o km conta duas vezes)."""
    import slu
    pasta = os.path.join(tmp, "dupla")
    os.makedirs(pasta)
    gdb = montar_gdb(pasta)
    conta = lambda: sum(1 for i in slu.slu_validar_gdb(gdb, regras_varricao=False)["itens"]
                        if i["regra"] == "sarjeta_dois_circuitos")
    check(conta() == 0, "sem sarjeta repetida: nenhum erro")
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    q = ds.GetLayerByName("st_circuito_planejado_real")
    x0, y0 = 190000, 8250000          # o 130002 ganha 50 m da sarjeta do 130001
    for f in q:
        if f.GetField("codigo_circuito") == 130002:
            f.SetGeometry(ogr.CreateGeometryFromWkt(
                f"MULTILINESTRING(({x0+2000} {y0+5},{x0+2300} {y0+5}),({x0+10} {y0+5},{x0+60} {y0+5}))"))
            q.SetFeature(f)
    ds = None
    check(conta() == 1, "50 m de sarjeta em dois circuitos do mesmo turno: erro sarjeta_dois_circuitos")


def test_texto_endereco():
    """Defeitos de forma no texto do endereço (14/12)."""
    p = VM.problemas_texto_endereco
    check(p("SHCES Q 1; SQN 102, 103, 302; EQS 504/505") == [], "texto limpo: nenhum defeito")
    check(p("") == [] and p(None) == [], "texto vazio: o aviso é outro (endereco / enderecamento)")
    check(p("SCS   PJ 13") == ["espaço repetido"], "espaço repetido (endereço do lote)")
    check(p("ITAPOA I Q 2 CJ A ") == ["espaço no começo ou no fim"], "espaço no fim")
    check(p("CONDOMÍNIO MESTRE D`ARMAS") == ["crase no lugar do apóstrofo"], "crase no lugar do apóstrofo")
    check(p("SETOR RESIDENCIAL OESTE VILA NOSSA SENHORA DE FAT*") == ["texto cortado (termina em *)"],
          "nome cortado com * (endereço do lote cortado em 50 letras)")
    r = p("RUA 05, 6, 06A, 07, 7, 08; RUA NACIONAL")
    check(len(r) == 1 and "RUA 07 e 7" in r[0], f"o mesmo número com e sem zero na lista ({r})")
    r = p("BAIRRO BELA VISTA RUA 1; BAIRRO BELA VISTA RUA 01; BAIRRO BELA VISTA RUA 2")
    check(len(r) == 1 and "com e sem zero" in r[0], f"o mesmo número com e sem zero em trechos separados ({r})")
    check(p("RUA 05, 6, 06A, 07, 08") == [], "6 e 06A são números diferentes")
    check(p("ACAMP DFL PRACA DO ARMAZEM; RUA 1; RUA 2; ACAMP TAMBORIL RUA 1; RUA 2") == [],
          "trecho igual repetido não é defeito (setores diferentes)")


def test_texto_endereco_conferencia(tmp):
    """A conferência avisa o texto com defeito na área e no ponto (texto_endereco)."""
    import slu
    pasta = os.path.join(tmp, "texto")
    os.makedirs(pasta)
    gdb = montar_gdb(pasta)
    avisos = lambda: [i for i in slu.slu_validar_gdb(gdb)["itens"] if i["regra"] == "texto_endereco"]
    check(avisos() == [], "textos limpos: nenhum aviso texto_endereco")
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    pol = ds.GetLayerByName("lm_area_circuito_planejado")
    for f in pol:
        if f.GetField("codigo_circuito") == 130001:
            f.SetField("enderecamento", "RUA 05, 07, 7; SHCES Q 1")
            pol.SetFeature(f)
    pts = ds.GetLayerByName("st_circuito_inicio_fim")
    for f in pts:
        if f.GetField("codigo_circuito") == 130002 and f.GetField("tipo") == 0:
            f.SetField("endereco", "SCS   PJ 13")
            pts.SetFeature(f)
    ds = None
    a = avisos()
    check(len(a) == 2, f"um aviso na área e um no ponto ({len(a)})")
    check(any("Endereçamento" in i.get("mensagem", str(i)) for i in a) and
          any("Endereço Início/Fim" in i.get("mensagem", str(i)) for i in a), f"campo certo em cada aviso ({a})")


# ------------------------------------------------------------------ regras de 14 a 21/12
def test_linhas_da_rota():
    pad = VM.padroes()
    check(pad["linha_max_m"] == 70 and pad["apoio_max_m"] == 300 and pad["domingos_mes"] == 4.42
          and VM.parametros({"linha_max_m": "60"})["linha_max_m"] == 60,
          "parâmetros novos: linha de 70 m, apoio a 300 m, 4,42 domingos por mês")
    check(VM.partes_iguais(150) == (3, 50.0) and VM.partes_iguais(70) == (1, 70.0)
          and VM.partes_iguais(70.5)[0] == 2 and VM.partes_iguais(3) == (1, 3.0),
          "linha da rota em partes iguais de no máximo 70 m (150 m = 3 de 50 m)")
    lc = VM.linha_curta
    check(lc(5.0, [{}, {}]) is None and lc(30, [{}, {}]) is None, "5 m ou mais não é linha curta")
    check(lc(3, [{}, {}])["acao"] == "apagar", "linha curta solta sai")
    check(lc(3, [{"outro": 1}, {"mesmo": 1, "vizinha_m": 30}])["acao"] == "apagar",
          "linha curta que liga a outro circuito sai (com a cadeia)")
    j = lc(3, [{"mesmo": 1, "vizinha_m": 30}, {"mesmo": 1, "vizinha_m": 2}])
    check(j["acao"] == "juntar" and j["ponta"] == 0, "junta primeiro com a vizinha de 5 m ou mais")
    j = lc(3, [{"mesmo": 1, "vizinha_m": 30, "ponto": True}, {"mesmo": 1, "vizinha_m": 2}])
    check(j["acao"] == "juntar" and j["ponta"] == 1, "nunca junta na ponta que tem ponto de início/fim")
    check(lc(3, [{"mesmo": 1, "ponto": True}, {}])["acao"] == "fica",
          "só junta na ponta do ponto: fica")
    check(lc(0.6, [{"mesmo": 2}, {"mesmo": 3}])["acao"] == "ajustar"
          and lc(3, [{"mesmo": 2}, {"mesmo": 2}])["acao"] == "fica",
          "entre duas junções: a centímetros ajusta o nó, a metros fica")
    check(lc(3, [{"mesmo": 2}, {}])["acao"] == "fica" and lc(3, [{"meio": True}, {}])["acao"] == "fica",
          "sai de uma junção com a outra ponta solta, ou ponta no meio de outra linha: fica")

    d = VM.linha_dupla([(0, 0), (40, 0)], [(0, 2), (40, 2)])
    check(d is not None and abs(d["separacao_m"] - 2.0) < 1e-9 and d["lado_a_lado_m"] >= 30,
          f"duas linhas do mesmo circuito a 2 m, lado a lado: linha dupla ({d})")
    check(VM.linha_dupla([(0, 0), (40, 0)], [(0, 5), (40, 5)]) is None,
          "duas pistas com canteiro (5 m) não são linha dupla")
    check(VM.linha_dupla([(0, 0), (40, 0)], [(0, 0), (40, 7)]) is None,
          "ruas que se juntam em ângulo fechado não são linha dupla")
    check(VM.linha_dupla([(0, 0), (40, 0)], [(20, 1), (20, 40)]) is None
          and VM.linha_dupla([(0, 0), (20, 0)], [(20, 0), (40, 0)]) is None,
          "rua transversal e linha que só continua na ponta não são linha dupla")
    check(VM.linha_dupla([(0, 0), (40, 0)], [(30, 2), (36, 2)]) is not None
          and VM.linha_dupla([(0, 0), (40, 0)], [(34, 2), (50, 2)]) is None,
          "lado a lado: 8 m ou 80% da menor (6 m de 16 m não é dupla)")


def test_pontos_inicio_fim():
    af = VM.afastar_ponto_da_borda
    check(af(1.2, 0) is None and af(0.4, 0.6) == ("recuar", 0.6) and af(0.4, 2.5) == ("disco", 1.05),
          "ponto a menos de 1 m da borda: a linha recua com ele até 2 m; mais que isso, disco de 1,05 m")
    pontas = [(1, 0, 0.5), (3, 0, 2.0), (-5, 0, 3.0)]
    check(VM.ponta_para_o_ponto((0, 0), pontas) == (3, 0)
          and VM.ponta_para_o_ponto((0, 0), pontas, ocupadas=[(3, 0)]) == (-5, 0)
          and VM.ponta_para_o_ponto((0, 0), [(1, 0, 0.5)]) is None,
          "ponto sem linha vai para a ponta mais perto a 1 m da borda (não a do outro ponto)")
    check(VM.inicio_fim_pelas_pontas([(0, 0), (5, 100), (3, 50)]) == ((5, 100), (0, 0))
          and VM.inicio_fim_pelas_pontas([(0, 0), (100, 5), (50, 3)]) == ((0, 0), (100, 5)),
          "planejado do meio-fio: norte-sul = início ao norte; senão início a oeste")


def test_sobreposicao_mesmo_turno():
    do = VM.dono_da_sobreposicao
    check(do({"meio_fio_m": 10}, {}) == "a" and do({}, {"meio_fio_m": 4}) == "b",
          "sobreposição fica com quem tem meio-fio na peça")
    check(do({"meio_fio_m": 0.2}, {"rota": True}) == "b",
          "ponta de esquina do meio-fio (até 25 cm) não conta")
    check(do({"meio_fio_m": 3}, {"meio_fio_m": 3}) == "excecao",
          "meio-fio dos dois na peça: exceção (o usuário marca)")
    check(do({"meio_fio_m": 3}, {"rota": True}) == "dividir" and do({"rota": True}, {"rota": True}) == "dividir",
          "rota ou ponto do outro na peça: divide no meio entre as rotas")
    check(do({}, {}) is None, "ninguém com meio-fio nem rota: fica pela divisa")
    antes = {("sarjeta", "A"): 1, ("sarjeta", "B"): 1, ("poligono", "C"): 1, ("ponto", "E"): 1}
    depois = {("sarjeta", "A"): 2, ("sarjeta", "B"): 3, ("poligono", "C"): 2, ("ponto", "E"): 1,
              ("rota", "D"): 1}
    check(VM.mudou_fora_da_troca(antes, depois, ["A", "B"]) == ["C", "D"],
          "troca de ruas: circuito de fora da troca que mudou em qualquer camada")


def test_um_ponto_de_apoio():
    cand = {"C1": [{"lugar": "L1", "dist_area": 50, "dist_rota": 60},
                   {"lugar": "L2", "dist_area": 0, "dist_rota": 5, "no_mapa": False},
                   {"lugar": "L3", "dist_area": 0, "dist_rota": 10}],
            "C2": [{"lugar": "L3", "dist_area": 120, "dist_rota": 140}],
            "C3": [{"lugar": "L4", "dist_area": 350, "dist_rota": 360}],
            "C4": [{"lugar": "L5", "dist_area": 0, "dist_rota": 40},
                   {"lugar": "L6", "dist_area": 0, "dist_rota": 15}]}
    e = VM.um_ponto_por_circuito(cand)
    check(e == {"C1": "L3", "C2": "L3", "C3": None, "C4": "L6"},
          f"um ponto por circuito: o mais perto que aparece no mapa, até 300 m; empate pela rota ({e})")
    a, c = VM.registros_de_apoio(e, {"L3": [11], "L1": [12], "L6": [13, 14]})
    check(a == {11: "C1", 12: 0, 13: "C4", 14: 0} and c == [("L3", "C2")],
          "lugar de dois circuitos ganha uma cópia; o que sobra fica com circuito 0")
    a, c = VM.registros_de_apoio({"C1": "L3", "C2": "L3"}, {"L3": [11, 15]})
    check(a == {11: "C1", 15: "C2"} and c == [], "registro repetido é usado antes de fazer cópia")


def test_km_area():
    check(abs(VM.varredores_justos(144.0) - 10.0) < 1e-9, "varredores = km por semana ÷ (2,88 × 5)")
    km = {"X": 50.0, "Y": 65.0, "Z": 80.0, "W": 30.0}
    n = VM.repartir_varredores(km)
    check(n == {"X": 4, "Y": 5, "Z": 5, "W": 2}, f"total 16 pelos maiores restos, sem área acima do teto ({n})")
    check(all(k / (n[a] * 5) <= 3.30 + 1e-9 for a, k in km.items())
          and all(VM.faixa_de_varredores(k)[0] <= n[a] <= VM.faixa_de_varredores(k)[1] for a, k in km.items()),
          "cada área entre o mínimo do teto e a conta arredondada para cima")
    check(VM.repartir_varredores(km, 15) == {"X": 4, "Y": 4, "Z": 5, "W": 2},
          "total decidido pelo usuário")
    try:
        VM.repartir_varredores(km, 14)
        check(False, "total que não cabe no teto: erro com o mínimo")
    except ValueError as ex:
        check("o mínimo é 15" in str(ex), "total que não cabe no teto: erro com o mínimo")
    check(VM.repartir_varredores({"P": 3.0, "Q": 64.0}) == {"P": 1, "Q": 4}, "toda área com pelo menos 1")
    check(VM.faixa_de_varredores(100.0) == (7, 7) and VM.faixa_de_varredores(0.5) == (1, 1)
          and VM.faixa_de_varredores(65.0) == (4, 5), "faixa de varredores de cada área")
    cel = [("q1", 1.55), ("q2", 1.7), ("q3", 4.0)]
    check(VM.celula_que_basta(cel, 84.0, 5) == "q2" and VM.celula_que_basta(cel, 80.0, 5) is None,
          "acima do teto passa a menor quadra que basta, com folga de 0,1 km por semana")
    try:
        VM.celula_que_basta([("q1", 0.3)], 84.0, 5)
        check(False, "nenhuma quadra basta: erro")
    except ValueError:
        check(True, "nenhuma quadra basta: erro")
    check(VM.lado_da_quadra({"esquerda": 300.0, "direita": 1200.0}) == "direita",
          "corte desenhado: a quadra vai inteira para o lado da maior parte")
    p = VM.pontos_do_corte([(0, 0), (20, 0)])
    check(len(p) == 3 and p[0] == ((0.0, 40.0), (0.0, -40.0)) and p[2][1] == (20.0, -40.0),
          "conferência do corte: pontos a 40 m de cada lado, a cada 10 m")
    check(VM.corte_confere(19, 20) == (True, 0.95) and not VM.corte_confere(18, 20)[0],
          "corte confere com 95% dos pontos na área do lado")
    check(abs(VM.equipes_5x2([(6, 1.0), (3, 1.0), (2, 0.5)]) - 2.0) < 1e-9,
          "equipes 5x2 = Σ(parte × dias) ÷ 5")


def test_escala_e_planilha():
    nomes = {501: "FULANO DE TAL", 502: "BELTRANO DE TAL", 503: "FULANO DE TAL"}
    mo = VM.matricula_de_outra_pessoa
    check(mo(502, 501, nomes) and mo(502, None, nomes),
          "matrícula de outra pessoa (ou vaga preenchida) tira a Observação da sugestão")
    check(not mo(503, 501, nomes) and not mo("-", 501, nomes) and not mo("", 501, nomes)
          and not mo("0501", 501, nomes) and not mo(999, 501, nomes),
          "mesmo nome com outro número, '-', vazio e a própria sugestão ficam com a Observação")
    check(VM.semana_cinco_e_duas(["X", "X", "folga", "X", "X", "X", "folga"]) == (5, 2)
          and VM.semana_cinco_e_duas(["reserva", "X", "folga", "X", "X", "faz o A3 X (reserva)", "folga"]) == (5, 2)
          and VM.semana_cinco_e_duas(["X"] * 6 + ["folga"]) == (6, 1),
          "toda linha com 5 dias de trabalho e 2 folgas")
    check(VM.texto_dia_folguista() == ("reserva", "808080")
          and VM.texto_dia_folguista("A3", "X1") == ("faz o A3 X1 (reserva)", "0000FF"),
          "folguista: 'faz o <tipo> <circuito> (reserva)' em azul; dia livre 'reserva' em cinza")
    b = VM.blocos_semana_domingo([{"ciclo": 2, "ordem": 1, "id": "d"}, {"ciclo": 1, "ordem": 2, "id": "b"},
                                  {"ciclo": 1, "ordem": 1, "id": "a"}])
    check([f for f, _ in b] == ["Ciclo 1: 2 duplas", "Ciclo 2: 1 dupla"]
          and [x["id"] for x in b[0][1]] == ["a", "b"], "semana do domingo: Ciclo 1 em cima, na ordem da aba")
    check(VM.duplas_por_dia([{"dias": [1, 1, 1, 1, 1, 0, 0]}, {"dias": [0, 1, 1, 1, 1, 1, 0]},
                             {"dias": [1] * 7, "folguista": True}]) == [1, 2, 2, 2, 2, 1, 0],
          "duplas por dia sem os folguistas")
    check(VM.abas_que_saem({"G1": ["RA1", "RA2"], "G2": ["RA3"]}, {"G1": ["RA1", "RA2", "RA3"]}) == (["G2"], [])
          and VM.abas_que_saem({"G1": ["RA1"], "G2": ["RA2", "RA3"]}, {"G1": ["RA1", "RA2"]}) == ([], ["RA3"]),
          "regravação: a aba só sai se as RAs dela continuam em outra aba")
    f = VM.faltam_nas_abas({"G1": {"ras": ["RA1"], "circuitos": ["C1", "C2"], "duplas": ["d1"]}},
                           ras=["RA1", "RA2"], circuitos=["C1", "C2", "C3"], duplas=["d1"])
    check(f == {"ras": ["RA2"], "circuitos": ["C3"], "duplas": []}, "RA, circuito ou dupla fora das abas")
    check(VM.abas_sem_a4({"G1": 9, "G2": "9", "G3": 1}) == ["G3"], "toda aba com papel A4")
    check(VM.ordem_do_mapa(["C3", "C1", "C2", "C9"], ["C1", "C2", "C3", "C4"]) == (["C1", "C2", "C3"], ["C9"], ["C4"]),
          "descritivo A4 na ordem do mapa (página N = circuito N)")
    k = VM.km_mes_com_domingo([{"km": 10, "dias": [1, 0, 1, 0, 1, 0, 1]},
                               {"km": 4, "dias": [0] * 6 + [1], "alterna": True}])
    check(abs(k["seg_sab"] - 129.9) < 1e-9 and abs(k["domingo"] - 53.04) < 1e-9
          and abs(k["total"] - 182.94) < 1e-9, f"km por mês = seg-sáb × 4,33 + domingo × 4,42 ({k})")


if __name__ == "__main__":
    test_contas()
    test_fechamento()
    test_geometria()
    test_trecho_de_antes()
    test_cruzamento()
    test_cadeia_de_partes()
    test_furo_e_vao()
    test_esquina_do_meio_fio()
    test_pedacinho_e_km()
    test_sobreposicao_entre_turnos()
    test_perfil()
    test_funcionarios()
    test_funcionarios_editados()
    test_vm_das_equipes()
    test_texto_endereco()
    test_linhas_da_rota()
    test_pontos_inicio_fim()
    test_sobreposicao_mesmo_turno()
    test_um_ponto_de_apoio()
    test_km_area()
    test_escala_e_planilha()
    tmp = tempfile.mkdtemp(prefix="qgis_ia_va_")
    try:
        test_pontos_apoio(tmp)
        test_listas(tmp)
        test_conferencia(tmp)
        test_rota_dentro(tmp)
        test_sarjeta_dupla(tmp)
        test_texto_endereco_conferencia(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{TOTAL[0] - len(FALHAS)} PASS, {len(FALHAS)} FAIL")
    sys.exit(1 if FALHAS else 0)
