# -*- coding: utf-8 -*-
"""Escala 5x2 em todos os editais (escala.py): turnos, folguistas, textos, dimensionamento,
aviso ao usuário e dados que vão para o Claude. Só dados inventados. Sem QGIS aberto.

Uso (Python do QGIS): python-qgis-ltr.bat tests/test_escala.py
"""
import copy
import json
import os
import re
import shutil
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ("src/qgis_ia/actions", "src/qgis_ia"):
    sys.path.insert(0, os.path.join(RAIZ, *sub.split("/")))
sys.stdout.reconfigure(encoding="utf-8")

import criar_todos as CT  # noqa: E402
import dimensionamento as DM  # noqa: E402
import empresa as EMP  # noqa: E402
import escala as ESC  # noqa: E402
import varricao_manual as VM  # noqa: E402
from planos import frota as F  # noqa: E402
from planos import redacao as R  # noqa: E402
import setorizacao as SZ  # noqa: E402

FALHAS, TOTAL = [], [0]


def check(c, m):
    TOTAL[0] += 1
    print(("PASS " if c else "FAIL ") + m)
    if not c:
        FALHAS.append(m)


def rec(nome, d, n, domingo=False, cat="pessoal", serv="S1"):
    return {"servico": serv, "lote": "1", "categoria": cat, "nome": nome, "diurno": d,
            "noturno": n, "domingo": domingo, "fonte": {}}


PERFIL = {
    "contrato": {"edital": "Pregão 1/2026", "orgao": "Prefeitura de Exemplo"},
    "servicos": [{"codigo": "S1", "nome": "Coleta domiciliar", "frequencia": "3x por semana",
                  "lotes": ["1"], "fonte": {}},
                 {"codigo": "S2", "nome": "Varrição manual de vias", "frequencia": "",
                  "lotes": ["1"], "fonte": {}}],
    "recursos": [rec("Motorista", 12, 5, True), rec("Coletor", 36, 0, True),
                 rec("Caminhão", 12, 5, True, "equipamento"), rec("Varredor", 59, 0, serv="S2")],
    "turnos": [{"servico": "S1", "nome": "Diurno", "inicio": "06:00", "fim": "14:20",
                "jornada": "07:20", "equipamento": "", "fonte": {}},
               {"servico": "S1", "nome": "Noturno", "inicio": "16:00", "fim": "00:20",
                "jornada": "07:20", "equipamento": "", "fonte": {}},
               {"servico": "S2", "nome": "Diurno", "inicio": "08:00", "fim": "18:00",
                "jornada": "", "equipamento": "", "fonte": {}}],
    "equipes": [], "regras": [], "parametros": [], "pendencias": [], "insumos": []}

# ------------------------------------------------------------ conta
check(ESC.JORNADA_H == 8.4 and ESC.texto_jornada() == "8h24", "42 h ÷ 5 dias = 8h24")
check([ESC.folguistas(n) for n in (0, 1, 5, 6, 10, 59)] == [0, 1, 1, 2, 2, 12],
      "1 folguista para cada 5 postos, para cima")
check(all(5 * ESC.folguistas(n) >= n and 5 * (ESC.folguistas(n) - 1) < n for n in range(1, 300)),
      "os folguistas cobrem todas as folgas de seg a sáb, sem sobrar um")

# ------------------------------------------------------------ turnos
antes = copy.deepcopy(PERFIL)
t = ESC.turnos(PERFIL)
check([(x["inicio"], x["fim"], x["jornada"]) for x in t[:2]] ==
      [("06:00", "15:24", "08:24"), ("16:00", "01:24", "08:24")],
      "mesmo início e intervalo de 1 h; o fim acompanha a jornada (passa da meia-noite)")
check(t[2] == PERFIL["turnos"][2], "turno sem jornada no edital fica como está")
check(PERFIL == antes, "o perfil do edital não muda")
check(ESC.adaptar_turno(t[0]) == t[0], "adaptar duas vezes dá o mesmo")
check(ESC.adaptar_turno({"inicio": "07:00", "fim": "15:50", "jornada": "07:20"})["fim"] == "16:54",
      "guarda o intervalo do edital (1h30)")
check(ESC.adaptar_turno({"inicio": "", "fim": "", "jornada": "07:20"})["jornada"] == "08:24",
      "sem horário: só a jornada")
tur = F.turnos_edital(PERFIL, ["S1"])
check(tur[0]["fim"] == 15 * 60 + 24 and abs(tur[0]["jornada"] - 8.4) < 1e-9,
      "adequação da frota usa os turnos em 5x2")

# ------------------------------------------------------------ o edital fala em outra escala
check(ESC.outra_escala(PERFIL) == ["jornada de 7h20"], f"{ESC.outra_escala(PERFIL)}")
check(ESC.outra_escala({"regras": [{"descricao": "Escala 6 x 1, vigia em 12X36"}]})
      == ["escala 12x36", "escala 6x1"], "acha 6x1 e 12x36 no texto")
check(ESC.outra_escala({"regras": [{"descricao": "caixa de 16x10 m e escala 5x2"}]}) == []
      and ESC.outra_escala(None) == [], "não confunde medidas nem a própria 5x2")
check(ESC.outra_escala({"parametros": [{"nome": "dias_trabalho_semana", "valor": "6"}]})
      == ["6 dias de trabalho por semana"], "parâmetro do edital com 6 dias")
check(VM.parametros_do_perfil({"parametros": [
    {"servico": "P5", "nome": "dias_trabalho_semana", "valor": "6x1"},
    {"servico": "P5", "nome": "teto_km_varredor", "valor": "3,5"}]}) == {"teto_km_varredor": "3,5"},
      "varrição manual: a escala do edital não troca a 5x2")

# ------------------------------------------------------------ textos
txt = EMP.textos(PERFIL, "S1", "1", "CC", ["Diurno", "Noturno"], {},
                 ["Pessoal da operação", "Horários"])
ps = txt["Pessoal da operação"]
check("Motorista: 3 (diurno); Motorista: 1 (noturno); Coletor: 8 (diurno)" in ps
      and "65 pessoas (53 postos + 12 folguistas)" in ps, f"pessoal: {ps}")
check("domingo" in ps and "domingo" not in EMP.textos(
    PERFIL, "S2", "1", "VA", ["Diurno"], {}, ["Pessoal da operação"])["Pessoal da operação"],
      "folga de quem trabalha no domingo só onde há domingo")
check("06:00 às 15:24 (jornada 08:24)" in txt["Horários"] and "Escala 5x2" in txt["Horários"],
      "horários em 5x2")
emp = {"pessoal": [{"servico": "S1", "lote": "1", "turno": "Diurno", "funcao": "Motorista",
                    "quantidade": 10},
                   {"servico": "S1", "lote": "1", "turno": "Diurno",
                    "funcao": "Motorista folguista", "quantidade": 2}]}
ps = EMP.textos(PERFIL, "S1", "1", "CC", ["Diurno"], emp, ["Pessoal da operação"])[
    "Pessoal da operação"]
check("Folguistas —" not in ps and ps.count("folguista") == 1,
      "quadro da empresa já com folguistas: não soma de novo")

# ------------------------------------------------------------ dimensionamento
pc = DM.padrao(PERFIL, "S1", "1", qtds=[])
check(pc["jornada_h"] == 8.4 and pc["dias_semana"] == 7 and
      abs(DM.capacidade(pc)[0] - 6.4 * 5) < 1e-9, "coleta: 6h24 coletando × 5 km/h = 32 km")
pv = DM.padrao(PERFIL, "S2", "1", qtds=[])
check(pv["dias_semana"] == 6 and pv["varredores"] == 59,
      "o serviço continua nos dias do edital, com os mesmos postos por dia")
check("59 varredores por dia + 12 folguistas = 71" in DM.resumo_parametros(pv)[-1],
      f"{DM.resumo_parametros(pv)[-1]}")
check(DM.atualizar_salvo({"jornada_h": 7.33})["jornada_h"] == 8.4
      and DM.atualizar_salvo({"jornada_h": "7,33"})["jornada_h"] == 8.4
      and DM.atualizar_salvo({"jornada_h": 8.0}) == {"jornada_h": 8.0}
      and DM.atualizar_salvo({"tipo": "varricao"}) == {"tipo": "varricao"},
      "salvo com 7h20 (padrão antigo) passa a 8h24; o digitado fica")

# ------------------------------------------------------------ dados para o Claude redigir
d = json.loads(R.dados(PERFIL, {"nome": "Plano"}, ["S1"], "1", [], {}))
check(d["turnos"][0]["jornada"] == "08:24" and {
    (x["funcao"], x["turno"]): x["folguistas"] for x in d["escala_de_trabalho"]["folguistas"]}
      == {("Motorista", "diurno"): 3, ("Motorista", "noturno"): 1, ("Coletor", "diurno"): 8},
      "o Claude recebe os turnos e os folguistas da 5x2")
check(re.search(r"em 5x2", R.INSTRUCOES) and "\\" not in R.INSTRUCOES, "e a regra da escala")

# ------------------------------------------------------------ varrição de segunda a sexta (opção)
Q = copy.deepcopy(PERFIL)
Q["servicos"].append({"codigo": "S3", "nome": "Varrição mecanizada", "frequencia": "contínua",
                      "lotes": ["1"], "fonte": {}})
Q["servicos"].append({"codigo": "S4", "nome": "Varrição de feiras livres", "frequencia": "",
                      "lotes": ["1"], "fonte": {}})
Z = dict(copy.deepcopy(Q), **{ESC.SEG_SEX: True})
check([ESC.seg_a_sex(Z, s) for s in ("S1", "S2", "S3", "S4")] == [False, True, True, False]
      and not ESC.seg_a_sex(Q, "S2"), "só na varrição, só com a opção marcada; feira fica fora")
check(ESC.varricao_no_fim_de_semana(Q) == ["S3"], "acha a varrição que o edital pede no fim de semana")
v0, v1 = DM.padrao(Q, "S2", "1", qtds=[]), DM.padrao(Z, "S2", "1", qtds=[])
check((v0["dias_semana"], v0["dias_mes"], v1["dias_semana"], v1["dias_mes"]) == (6, 26, 5, 22),
      "5 dias por semana e 22 por mês")
m1 = DM.padrao(Z, "S3", "1", qtds=[])
check(m1["dias_mes"] == 22 and "dias_semana" not in m1, "varredeira também: 22 dias por mês")
check(DM.padrao(Z, "S1", "1", qtds=[]) == DM.padrao(Q, "S1", "1", qtds=[]), "a coleta não muda")
check(DM.atualizar_salvo(json.loads(json.dumps(v1))) == v0
      and DM.dias_escolhidos(DM.dias_escolhidos(v1, Z, "S2"), Q, "S2") == v0,
      "desmarcar volta aos dias de antes, mesmo já salvo")
check("folguistas =" not in DM.resumo_parametros(v1)[-1]
      and "sem folguistas" in DM.resumo_parametros(v1)[-1], "a conta sai sem folguistas")
tx = EMP.textos(Z, "S2", "1", "VA", ["Diurno"], {}, ["Pessoal da operação"])["Pessoal da operação"]
check("sem folguistas" in tx and "Folguistas —" not in tx, f"texto: {tx}")
d = json.loads(R.dados(Z, {"nome": "Plano"}, ["S1", "S2"], "1", [], {}))["escala_de_trabalho"]
check(d["varricao_segunda_a_sexta"] == ["S2"] and {x["servico"] for x in d["folguistas"]} == {"S1"},
      "o Claude recebe a varrição de segunda a sexta")
check([SZ.por_slot(f, 5) for f in ("diaria", "trissemanal", "bissemanal", "semanal", "quinzenal")]
      == [1, 1, 2, 5, 10]
      and [SZ.por_slot(f, 6) for f in ("diaria", "trissemanal", "bissemanal", "semanal")]
      == [1, 2, 3, 6] and SZ.por_slot("semanal", 7) == 7, "circuitos por equipe na semana")
check(not any("sáb" in x or "dom" in x for f in SZ.NOME_FREQ
              for _, x in SZ.dias_da_frequencia(f, 5)), "nenhum circuito no sábado ou no domingo")

check(SZ.dias_da_frequencia("a3a2", 5) == [("SQS", "seg, qua, sex"), ("TQ", "ter, qui")],
      "A3 + A2 = os 5 dias da equipe")
a, b, c_, e = (1, 0, 1, 0, 1, 0), (0, 1, 0, 1, 0, 0), (1, 1, 1, 1, 1, 0), (0, 0, 0, 0, 0, 1)
A1 = [tuple(int(i == j) for i in range(6)) for j in range(5)]
def fecha(dias, **par):
    return VM.fechar([{"codigo": i, "ra": 1, "turno": "Diurno", "dias": d, "km": 5.0}
                      for i, d in enumerate(dias)], par=par)
f = fecha([c_, a, b] + A1, dias_varricao_semana=5)
t = f["turnos"]["Diurno"]
check((t["duplas_5dias"], t["equipes_6dias"], t["folguistas"], t["duplas"]) == (3, 0, 0, 3)
      and not f["avisos"] and not f["fora"], f"D1, A3 + A2 e cinco A1 = 3 equipes, sem folguista: {f['avisos']}")
f = fecha([a, a, b, e], dias_varricao_semana=5)
check(f["turnos"]["Diurno"]["folguistas"] == 1 and [x["sabado"] for x in f["fora"]] == [True],
      "A3 sem par pede equipe extra; circuito de sábado fica fora")
check(len(fecha([c_])["fora"]) == 1, "sem a opção, o método não muda")
check(any("seg-qua-sex + ter-qui)" in r["descricao"] for r in VM.regras({"dias_varricao_semana": 5}))
      and not any("seg-qua-sex + ter-qui)" in r["descricao"] for r in VM.REGRAS),
      "a regra escrita acompanha a opção")

# ------------------------------------------------------------ o edital não é claro
O = copy.deepcopy(Q)
check(ESC.observacoes(O, "S1") == ESC.observacoes(O, "S3") + ESC.observacoes(O, "S1")
      and "por dia ou o total" in ESC.observacoes(O, "S1")[0], f"pessoal: {ESC.observacoes(O, 'S1')}")
check(len(ESC.observacoes(O, "S2")) == 2 and "não deixa claros os dias" in ESC.observacoes(O, "S2")[0],
      "varrição sem dias no edital: observação")
O["regras"] = [{"descricao": "Varrição mecanizada: contínua."}, {"descricao": "Praças: varrição diária."}]
check(len(ESC.observacoes(O, "S2")) == 2, "regra de outra varrição não serve")
O["regras"] = [{"descricao": "Varrição manual: 3 vezes por semana."},
               {"descricao": "Manter os varredores previstos por turno."}]
check(not ESC.observacoes(O, "S2"), "edital claro: sem observação")
O[ESC.SEG_SEX] = True
check("sábado ou no domingo" in " ".join(ESC.observacoes(O, "S3")), "opção contra o que o edital pede")
check(not ESC.observacoes(dict(Q, _meta={"origem": "perfil pronto SLU-DF"}), "S2"),
      "perfil pronto não veio da leitura")
tx = EMP.textos(Q, "S2", "1", "VA", ["Diurno"], {}, ["Pessoal da operação"])["Pessoal da operação"]
check("Observação: " in tx and "Confirmar com o órgão." in tx, "a observação vai no texto do plano")
d = json.loads(R.dados(Q, {"nome": "Plano"}, ["S2"], "1", [], {}))["escala_de_trabalho"]
check(len(d["observacoes"]["S2"]) == 2, "e nos dados do Claude")

# ------------------------------------------------------------ dimensionamento já salvo na pasta
tmp = tempfile.mkdtemp(prefix="qgisia_escala_")
try:
    CT.guardar_escolhas(tmp, {"dimensionamento": {"S1|1": dict(pc, jornada_h=7.33)}})
    check(CT.dimensionamento_salvo(tmp)["S1|1"]["jornada_h"] == 8.4, "contrato já aberto antes")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"{TOTAL[0] - len(FALHAS)} PASS, {len(FALHAS)} FAIL")
sys.exit(1 if FALHAS else 0)
