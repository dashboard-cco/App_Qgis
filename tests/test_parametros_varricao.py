# -*- coding: utf-8 -*-
"""
Valores do edital ajustáveis na Varrição Manual (varricao_manual.PARAMETROS): cada edital pede
um valor diferente (teto e média de km por varredor, varredores por equipe, escala, semanas por
mês, tamanho médio do mapa, limites do método). Confere:
  - leitura dos valores (texto do edital, valor que não vale, padrão do método);
  - regras com os valores, fechamento das equipes, tamanho médio, circuito espalhado;
  - turno da lista de duplas contra a planilha de distribuição;
  - seção 'parametros' do perfil do contrato, leitura pela IA e janela dos planos;
  - conferência do plano (slu_validar_gdb) e relatório com os parâmetros usados;
  - detalhes do projeto e janela inicial (valores do edital só na Varrição Manual).

Rodar com o Python do QGIS:
    "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" tests\\test_parametros_varricao.py
"""
import json
import os
import shutil
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(AQUI, "..", "src", "qgis_ia")
sys.path.insert(0, PLUGIN)
sys.path.insert(0, os.path.join(PLUGIN, "actions"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import varricao_manual as VM  # noqa: E402
from shapely.geometry import LineString  # noqa: E402

FALHAS = []
TOTAL = [0]


def check(cond, msg):
    TOTAL[0] += 1
    print(("PASS  " if cond else "FAIL  ") + msg)
    if not cond:
        FALHAS.append(msg)


def erro(fn, *a):
    """Texto do ValueError de fn(*a), ou None se não deu erro."""
    try:
        fn(*a)
    except ValueError as e:
        return str(e)
    return None


SQS, TQS = (1, 0, 1, 0, 1, 0), (0, 1, 0, 1, 0, 1)
SQ = (1, 0, 0, 1, 0, 0)
D1 = (1, 1, 1, 1, 1, 1)
DOM = (0, 0, 0, 0, 0, 0, 1)


def a1(i):
    d = [0] * 6
    d[i] = 1
    return tuple(d)


def circ(cod, dias, km=6.0, ra=1, turno="Diurno"):
    return {"codigo": cod, "ra": ra, "turno": turno, "dias": dias, "km": km}


# ------------------------------------------------------------------ valores
def test_valores():
    nomes = [p["nome"] for p in VM.PARAMETROS]
    check(len(nomes) == len(set(nomes)) and nomes == VM.NOMES_PARAMETROS,
          "nomes dos parâmetros únicos")
    check(set(VM.padroes("edital")) == {
        "varredores_por_equipe", "dias_trabalho_semana", "semanas_mes", "teto_km_varredor",
        "teto_preferido_km_varredor", "media_alvo_km_varredor", "tamanho_medio",
        "turmas_domingo"}, "8 valores do edital na janela")
    pad = VM.padroes()
    check((pad["teto_km_varredor"], pad["teto_preferido_km_varredor"],
           pad["media_alvo_km_varredor"], pad["varredores_por_equipe"],
           pad["dias_trabalho_semana"], pad["semanas_mes"], pad["tamanho_medio"],
           pad["turmas_domingo"]) == (3.30, 3.15, 2.88, 2, 5, 4.33, "por_dia", 2),
          "padrão do método = valores da Reformulação")
    check(pad["encosta_m"] == VM.ENCOSTA_M and pad["max_avulsos_a2"] == VM.MAX_AVULSOS["A2"]
          and all(pad["espalhado_" + k] == v for k, v in VM.ESPALHADO.items()),
          "limites do método com os mesmos valores das constantes")
    check(all(p["ajuda"] and p["rotulo"] for p in VM.PARAMETROS), "todo parâmetro tem ajuda")

    C = VM.converter
    check(C("teto_km_varredor", "3,30") == 3.3 and C("teto_km_varredor", "3,30 km") == 3.3
          and C("teto_km_varredor", 3) == 3.0 and C("teto_km_varredor", "3.5") == 3.5,
          "decimal: '3,30', '3,30 km', 3 e '3.5'")
    check(C("espalhado_espalhados_m", "1.000,0") == 1000.0, "'1.000,0' = mil (ponto de milhar)")
    check(C("dias_trabalho_semana", "5x2") == 5 and C("dias_trabalho_semana", "6x1") == 6
          and C("varredores_por_equipe", "2 varredores") == 2, "inteiro: '5x2', '2 varredores'")
    check("máximo é 6" in (erro(C, "dias_trabalho_semana", 7) or "")
          and "mínimo é 4" in (erro(C, "dias_trabalho_semana", 3) or ""),
          "dias de trabalho por semana entre 4 e 6")
    check("inteiro" in (erro(C, "varredores_por_equipe", "2,5") or "")
          and "mínimo é 1" in (erro(C, "varredores_por_equipe", 0) or ""),
          "varredores: inteiro, pelo menos 1")
    check("maior que zero" in (erro(C, "teto_km_varredor", "-1") or "")
          and "número" in (erro(C, "teto_km_varredor", "abc") or "")
          and "número" in (erro(C, "teto_km_varredor", True) or ""),
          "decimal maior que zero; texto sem número não vale")
    check(C("tamanho_medio", "Por dia") == "por_dia" and C("tamanho_medio", "SIMPLES") == "simples"
          and "por_dia ou simples" in (erro(C, "tamanho_medio", "media") or ""),
          "tamanho médio: por_dia ou simples")
    check("desconhecido" in (erro(C, "nao_existe", 1) or ""), "nome desconhecido")
    check(C("max_avulsos_a3", 0) == 0, "avulsos podem ser zero")

    av = []
    par = VM.parametros({"teto_km_varredor": "abc", "nao_existe": 1, "semanas_mes": "",
                         "media_alvo_km_varredor": None, "turmas_domingo": "4"}, av)
    check(par["teto_km_varredor"] == 3.3 and par["semanas_mes"] == 4.33
          and par["media_alvo_km_varredor"] == 2.88 and par["turmas_domingo"] == 4,
          "valor que não vale ou vazio fica com o padrão; o válido entra")
    check(len(av) == 2 and "Teto de sarjeta por varredor" in av[0]
          and "vale o padrão 3,30" in av[0] and "nao_existe" in av[1],
          f"avisos dos valores que não valem: {av}")
    check(VM.parametros(par) == par, "parametros() de novo não muda nada")
    check(VM.ajustados(VM.parametros({"teto_km_varredor": 3.5, "semanas_mes": 4.33}))
          == {"teto_km_varredor": 3.5}, "ajustados = só o que difere do padrão")
    check(VM.texto_valor("teto_km_varredor", 3.3) == "3,30"
          and VM.texto_valor("encosta_m", 30.0) == "30" and VM.texto_valor("encosta_m", 30.5)
          == "30,5" and VM.texto_valor("dias_trabalho_semana", 5) == "5",
          "valor em texto no formato brasileiro")
    check(VM.conferir_parametros(None) == [], "padrão do método combina")
    c = VM.conferir_parametros({"teto_preferido_km_varredor": 3.5, "media_alvo_km_varredor": 4})
    check(len(c) == 2 and "Teto preferível (3,50) acima do teto (3,30)" in c[0]
          and "Média-alvo (4,00)" in c[1], f"valores que não combinam entre si: {c}")

    perfil = {"parametros": [
        {"servico": "P5", "nome": "teto_km_varredor", "valor": "3,50"},
        {"servico": "P6", "nome": "teto_km_varredor", "valor": "9"},
        {"servico": "", "nome": "semanas_mes", "valor": "4,30"},
        {"servico": "p5", "nome": "nao_existe", "valor": "1"},
        {"servico": "P5", "nome": "turmas_domingo", "valor": " "}]}
    check(VM.parametros_do_perfil(perfil, "P5") == {"teto_km_varredor": "3,50",
                                                    "semanas_mes": "4,30"},
          "perfil: só os do serviço (ou sem serviço), com nome conhecido e valor")
    check(VM.parametros_do_perfil(None) == {} and VM.parametros_do_perfil({}, "P5") == {},
          "sem perfil, sem ajustes")


# ------------------------------------------------------------------ regras
def test_regras():
    import dimensionamento as DM
    check(VM.REGRAS == VM.regras() and len(VM.REGRAS) == 25, "REGRAS = regras() com o padrão")
    padrao = " ".join(r["descricao"] for r in VM.REGRAS)
    check("o zero da frente não conta" in padrao and "fica em amarelo" in padrao,
          "regra da matrícula na escala nominal (zero da frente; repetida em amarelo)")
    check("a escala acompanha" in padrao and "a linha sem matrícula fica" in padrao
          and "não volta das listas antigas com o número velho" in padrao,
          "lista de funcionários editada: a escala acompanha e o número velho não volta")
    check("O VM da equipe segue a dupla" in padrao and "um VM novo da lista que nenhuma dupla usa" in padrao
          and "Nota à mão na Observação fica" in padrao,
          "VM da equipe segue a dupla, VMs novos para as equipes sem VM e nota à mão que fica")
    check("duas vezes ao dia" in padrao and "exatamente a mesma nos dois turnos" in padrao
          and "só de dia" in padrao, "regra da área varrida de dia e de noite")
    check("Vale também entre o dia e a noite." in padrao
          and "volta para quem tinha esse meio-fio" in padrao,
          "cruzamento refeito também entre dia e noite; pedacinho de meio-fio volta para quem tinha")
    check("se ninguém em volta tinha, fica com o vizinho dos dois lados" in padrao,
          "pedacinho de meio-fio que ninguém em volta tinha fica com o vizinho dos dois lados")
    check("só quando o usuário deixa mudar o turno" in padrao and "só ruas encostadas no circuito que recebe" in padrao
          and "nenhuma rua fica longe" in padrao, "rebalancear entre o dia e a noite só com o usuário deixando")
    check("A rua que segue reta por um nó fica num circuito só" in padrao
          and "sobra separada e sem rota vai para o vizinho com mais divisa" in padrao,
          "rua reta por um nó num circuito só; parte solta sem rota vai para o vizinho")
    check("o km da sarjeta e o km/mês acompanham o desenho" in padrao and "mais de 1 m" in padrao,
          "o km acompanha o desenho (aviso acima de 1 m)")
    check("lado reto de um T vai para a esquina mais perto" in padrao
          and "ângulo de 40 a 150 graus, medido com 10 m de cada lado" in padrao
          and "160 graus ou mais é linha reta" in padrao,
          "troca de circuito no lado reto do T vai para a esquina")
    check("pequeno (menos de 1 m²) ou estreito (menos de 20 cm de largura média)" in padrao
          and "menos de 1 mm de largura sempre entra" in padrao and "em 90% dele" in padrao
          and "vão com menos de 2 mm não se vê e fica" in padrao
          and "nenhum furo ou vão novo" in padrao, "furo vazio e vão entre vizinhos")
    check("nenhum furo, vão ou sobreposição nova" in padrao and "os dois contam juntos" in padrao,
          "antes x depois: a sobreposição entre turnos que vai junto com a parte passada não é nova")
    check("teto de 3,30 km" in padrao and "preferível até 3,15" in padrao and "2,88" in padrao
          and "× 4,33" in padrao and "até 30 m" in padrao and "(5x2)" in padrao
          and "÷ 5, arredondado" in padrao and "1 domingo a cada 2" in padrao
          and "em 2 ciclos" in padrao,
          "regras com os valores padrão")
    r = VM.regras({"teto_km_varredor": "3,5", "media_alvo_km_varredor": 3,
                   "encosta_m": 40, "semanas_mes": "4,3"})
    t = " ".join(x["descricao"] for x in r)
    check("teto de 3,50 km" in t and "3,00 pelo edital" in t and "até 40 m" in t
          and "× 4,30" in t, "regras com os valores do edital")
    check("no máximo 70 m" in padrao and "a até 300 m" in padrao and "× 4,42" in padrao
          and "segue o meio-fio do circuito, não a rota" in padrao
          and "modo KM_AREA" in padrao and "Toda aba gerada grava o papel A4" in padrao,
          "regras de 14 a 21/12: linha de 70 m, apoio a 300 m, domingo × 4,42, endereço, KM_AREA, A4")
    t = " ".join(x["descricao"] for x in VM.regras({"linha_max_m": 60, "apoio_max_m": 250,
                                                     "domingos_mes": "4,5"}))
    check("no máximo 60 m" in t and "a até 250 m" in t and "× 4,50" in t,
          "linha máxima, distância do ponto de apoio e domingos por mês vêm do perfil")
    r = VM.regras({"varredores_por_equipe": 1, "dias_trabalho_semana": 6,
                   "tamanho_medio": "simples"})
    t = " ".join(x["descricao"] for x in r)
    check("(6x1)" in t and "1 varredor" in t and "não há folga de segunda a sábado" in t
          and "Tamanho médio = média simples dos circuitos." in t,
          "regras na 6x1, equipe de 1 varredor, tamanho médio simples")
    r = VM.regras({"dias_trabalho_semana": 4, "varredores_por_equipe": 3})
    t = " ".join(x["descricao"] for x in r)
    check("(4x3)" in t and "2 folgas por semana" in t and "tem 3 varredores" in t
          and "× 3" in t, "regras na 4x3 com equipe de 3 varredores")
    ok = True
    for par in (None, {"varredores_por_equipe": 1}, {"varredores_por_equipe": 3},
                {"dias_trabalho_semana": 6}, {"dias_trabalho_semana": 4},
                {"tamanho_medio": "simples"}, {"max_avulsos_a3": 2, "turmas_domingo": 4}):
        rr = VM.regras(par)
        ok = ok and len(rr) == 25 and not any(
            DM._numero_antes(x["descricao"], "equipes") for x in rr)
    check(ok, "nenhuma combinação escreve '<n> equipes' (o dimensionamento lê esse padrão)")


# ------------------------------------------------------------------ fechamento
def test_fechamento():
    cs = [circ(1, D1, km=6.7)]
    check([a["codigo"] for a in VM.fechar(cs)["acima"]] == [1], "6,7 km: acima do teto 3,30")
    r = VM.fechar(cs, par={"teto_km_varredor": "3,5"})
    check(not r["acima"] and r["teto"] == 3.5, "teto do edital 3,50: não fica acima")
    check(VM.fechar(cs, teto=4.0, par={"teto_km_varredor": 3.0})["teto"] == 4.0,
          "teto= explícito ganha do par (compatibilidade)")
    r1 = VM.fechar([circ(1, D1, km=3.4)], par={"varredores_por_equipe": 1})
    check(r1["acima"] and r1["media"] == 3.4 and r1["varredores"] == 1,
          "equipe de 1 varredor: km do circuito = km por varredor")
    check(not VM.fechar([circ(1, D1, km=3.4)])["acima"], "dupla: 3,4 km = 1,7 por varredor")

    cs = [circ(i, D1) for i in range(1, 5)] + [circ(5, SQ)]     # 4 equipes + 1 A2 avulso
    f = {d: VM.fechar(cs, par={"dias_trabalho_semana": d})["turnos"]["Diurno"]
         for d in (4, 5, 6)}
    check(f[5]["folguistas"] == 2 and f[5]["grupos"][0]["dias_livres"] == 4,
          "5x2: (4 folgas + 2 dias de avulso) ÷ 5 = 2 folguistas")
    check(f[6]["folguistas"] == 1 and f[6]["grupos"][0]["folgas"] == 0
          and f[6]["grupos"][0]["dias_livres"] == 4,
          "6x1: sem folga a cobrir; 2 dias de avulso ÷ 6 = 1 folguista")
    check(f[4]["folguistas"] == 3 and f[4]["grupos"][0]["folgas"] == 8,
          "4x3: 2 folgas por equipe; (8 + 2) ÷ 4 = 3 folguistas")
    check(all(f[d]["duplas"] == 4 + f[d]["folguistas"] for d in f), "duplas = equipes + folguistas")
    cs5 = [circ(i + 1, a1(i)) for i in range(5)]                # dupla de 5 dias (seg a sex)
    check(VM.fechar(cs5)["turnos"]["Diurno"]["folguistas"] == 0
          and VM.fechar(cs5, par={"dias_trabalho_semana": 4})["turnos"]["Diurno"]
          ["folguistas"] == 1, "dupla de 5 dias: sem folga na 5x2; na 4x3, 1 folga coberta")

    cs = [circ(1, SQS)]
    check(not [a for a in VM.fechar(cs)["avisos"] if "avulsos" in a], "1 A3 avulso: sem aviso")
    av = VM.fechar(cs, par={"max_avulsos_a3": 0})["avisos"]
    check(any("1 A3 avulsos (máximo 0" in a for a in av), "máximo de avulsos do edital")
    r = VM.fechar([circ(1, D1)], par={"nao_existe": 1, "teto_km_varredor": "x"})
    check(r["teto"] == 3.3 and r["parametros"]["teto_km_varredor"] == 3.3,
          "valor que não vale no fechamento: fica o padrão")


# ------------------------------------------------------------------ tamanho médio
def test_tamanho_medio():
    cs = [{"km": 6.0, "dias": D1}, {"km": 3.0, "dias": a1(0)}, {"km": 99.0, "dias": DOM}]
    T = VM.tamanho_medio
    check(T(cs, "por_dia", 1) == 5.57, f"por dia, 1 varredor: (36 + 3) ÷ 7 = 5,57 ({T(cs, 'por_dia', 1)})")
    check(T(cs, "simples", 1) == 4.5, "simples, 1 varredor: (6 + 3) ÷ 2 = 4,50 (domingo fora)")
    check(T(cs, "por_dia", 2) == 5.58, f"por dia, dupla: 2,79 × 2 = 5,58 ({T(cs, 'por_dia', 2)})")
    check(T(cs, "simples", 2) == 4.5, "simples, dupla: 2,25 × 2 = 4,50")
    check(T([], "por_dia") == 0.0 and T([{"km": 5.0, "dias": DOM}]) == 0.0,
          "sem circuito de segunda a sábado: 0")
    check(erro(T, cs, "media") is not None, "regra que não existe dá erro")
    check(VM.tamanho_medio_texto(km=5.58) == "TAMANHO MÉDIO GERAL: 5,58 km"
          and VM.tamanho_medio_texto(2.89) == "TAMANHO MÉDIO GERAL: 5,78 km",
          "texto do mapa pelo tamanho médio ou pela média por varredor")
    cs = [circ(1, D1, km=5.78947), circ(2, SQS, km=5.7891)]
    r = VM.fechar(cs)
    check(r["tamanho_medio"] == round(round(r["media_exata"], 2) * 2, 2) == 5.78,
          "fechamento: tamanho médio por dia = média por varredor (2 casas) × 2 = 5,78")
    cs = [circ(1, D1, km=6.0), circ(2, a1(0), km=3.0)]
    check(VM.fechar(cs, par={"tamanho_medio": "simples"})["tamanho_medio"] == 4.5
          and VM.fechar(cs)["tamanho_medio"] == 5.58, "fechamento com a regra do edital")


# ------------------------------------------------------------------ circuito espalhado
def test_espalhado():
    def L(x0, x1):
        return LineString([(x0, 0), (x1, 0)])
    check(VM.limites_espalhado() == VM.ESPALHADO, "limites padrão do espalhado")
    lim = VM.limites_espalhado({"espalhado_pedaco_m": 400})
    check(lim["pedaco_m"] == 400.0 and lim["andado_m"] == 400.0, "limite do edital no espalhado")
    g = [L(0, 500), L(800, 1100)]
    check(VM.espalhado(g)["motivos"] and not VM.espalhado(g, lim=lim)["motivos"],
          "pedaço a 300 m: aviso com 250 m, sem aviso com 400 m")
    g = [L(0, 100), L(135, 200)]
    check(VM.espalhado(g)["pedacos"] == 2 and VM.espalhado(g, encosta=40)["pedacos"] == 1,
          "ruas que se encostam: 35 m separa com 30 m e junta com 40 m")


# ------------------------------------------------------------------ turno da lista
def test_turnos():
    dist = {"VM001": {"turno": "Noite", "circuitos": ["N1"]},
            "VM002": {"turno": "Noite", "circuitos": ["N1"]},
            "VM003": {"turno": "Dia", "circuitos": ["D2"]},
            "VM004": {"turno": "Dia", "circuitos": ["D9"]},
            "VM005": {"turno": "Diurno", "circuitos": []}}
    listas = {"VM001": "Diurno", "VM003": "DIURNO", "VM004": "Noturno"}
    circs = {"N1": {"ra": 5, "turno": "Noturno"}, "D1": {"ra": 5, "turno": "Diurno"},
             "D2": {"ra": 5, "turno": "Diurno"}, "D9": {"ra": 7, "turno": "Diurno"},
             "N7a": {"ra": 7, "turno": "Noturno"}, "N7b": {"ra": 7, "turno": "Noturno"}}
    c = VM.corrigir_turnos(dist, listas, circs)
    check([x["chave"] for x in c] == ["VM001", "VM004"], "só quem tem outro turno na lista")
    check(c[0] == {"chave": "VM001", "de": "Noturno", "para": "Diurno", "antes": ["N1"],
                   "circuito": "D1", "livres": 1}
          and dist["VM001"] == {"turno": "Diurno", "circuitos": ["D1"]},
          "vale o turno da lista e o único circuito sem VM do turno na RA")
    check(c[1]["circuito"] is None and c[1]["livres"] == 2
          and dist["VM004"] == {"turno": "Noturno", "circuitos": []},
          "dois circuitos sem VM: fica sem circuito (o planejamento decide)")
    check(dist["VM002"]["circuitos"] == ["N1"] and dist["VM003"]["circuitos"] == ["D2"],
          "quem não muda fica igual")


# ------------------------------------------------------------------ perfil e IA
def test_perfil():
    from planos import janela  # noqa: F401  (a janela importa sem erro)
    from planos import leitor_claude as LC, perfil, specs, extracao
    check(perfil.LISTAS[-2:] == ("parametros", "pendencias") and "parametros" in perfil.SECOES,
          "seção 'parametros' no perfil, antes das pendências")
    check(perfil.vazio()["parametros"] == [] and perfil.normaliza({"contrato": {}})["parametros"]
          == [], "perfil novo e perfil antigo ganham a seção vazia")
    esq = perfil.ESQUEMA["properties"]["parametros"]["items"]
    check(esq["properties"]["nome"]["enum"] == VM.NOMES_PARAMETROS
          and esq["additionalProperties"] is False, "nomes do esquema = PARAMETROS")
    p = perfil.vazio()
    p["parametros"] = [{"servico": "P5", "nome": "teto_km_varredor", "valor": "3,50",
                        "fonte": {"documento": "Edital", "paginas": "12"}}]
    check(perfil.valida(p) == [], "perfil com parâmetro válido")
    p["parametros"].append({"servico": "P5", "nome": "teto", "valor": "3"})
    e = perfil.valida(p)
    check(any("não é um de" in x for x in e) and any("fonte: faltando" in x for x in e),
          f"nome fora da lista e fonte faltando: {e}")
    s = perfil.perfil_slu_df()
    check(not perfil.valida(s) and s["parametros"] == [], "perfil SLU: padrão do método")
    check(specs._SECAO["enum"] == list(perfil.SECOES), "planos_salvar_secao aceita 'parametros'")
    check(LC.Andamento.TOTAL_SECOES == len(perfil.SECOES) == 13, "13 seções na leitura")
    check("parametros (só os valores" in LC.PEDIDO and '"parametros"' in extracao.SISTEMA,
          "a IA é instruída a ler os parâmetros do edital")


# ------------------------------------------------------------------ conferência
def test_conferencia(tmp):
    import slu
    import test_varricao_manual as TV
    from openpyxl import load_workbook
    os.makedirs(tmp, exist_ok=True)
    gdb = TV.montar_gdb(tmp)
    padrao = slu.slu_validar_gdb(gdb, topologia_linhas=False)
    regras = {i["regra"] for i in padrao["itens"]}
    check({"teto_varredor", "circuito_espalhado", "ponto_borda"} <= regras
          and "parametros" not in regras, "padrão do método: teto, espalhado e ponto na borda")
    v = padrao["varricao_5x2"]
    check(v["teto_km_varredor"] == 3.3 and v["parametros_ajustados"] == {}
          and v["tamanho_medio_regra"] == "por_dia", "resumo com o padrão do método")
    xlsx = os.path.join(tmp, "conf_edital.xlsx")
    ed = slu.slu_validar_gdb(gdb, topologia_linhas=False, relatorio_xlsx=xlsx, parametros={
        "teto_km_varredor": "4,0", "ponto_borda_m": 0.4, "espalhado_pedaco_m": 1000,
        "espalhado_andado_m": 1000, "espalhado_ruim_m": 1000, "media_alvo_km_varredor": "2,5",
        "tamanho_medio": "simples"})
    regras = {i["regra"] for i in ed["itens"]}
    check(not {"teto_varredor", "circuito_espalhado", "ponto_borda"} & regras,
          f"com os valores do edital, sem esses avisos: {sorted(regras)}")
    check(ed["erros"] == padrao["erros"], "os valores do edital não mudam os erros do Roteiro")
    v = ed["varricao_5x2"]
    check(v["teto_km_varredor"] == 4.0 and v["meta_km_varredor"] == 2.5
          and v["tamanho_medio_regra"] == "simples"
          and v["parametros_ajustados"]["teto_km_varredor"] == 4.0
          and v["tamanho_medio"].startswith("TAMANHO MÉDIO GERAL:"),
          "resumo com os valores do edital")
    wb = load_workbook(xlsx)
    linhas = [list(r) for r in wb["Fechamento 5x2"].iter_rows(values_only=True)]
    wb.close()
    check(any(r[0] and str(r[0]).startswith("Parâmetros usados") for r in linhas)
          and ["Teto de sarjeta por varredor", "4,00", "km por dia", "edital",
               "teto_km_varredor"] == linhas[[r[0] for r in linhas].index(
                   "Teto de sarjeta por varredor")][:5]
          and ["Semanas por mês", "4,33", "semanas", "padrão do método", "semanas_mes"]
          == linhas[[r[0] for r in linhas].index("Semanas por mês")][:5],
          "relatório: tabela dos parâmetros usados, com a origem")
    ruim = slu.slu_validar_gdb(gdb, topologia_linhas=False, parametros={
        "teto_km_varredor": "abc", "nao_existe": 1, "teto_preferido_km_varredor": 3.5})
    msgs = [i["mensagem"] for i in ruim["itens"] if i["regra"] == "parametros"]
    check(len(msgs) == 3 and any("Teto preferível" in m for m in msgs)
          and "teto_varredor" in {i["regra"] for i in ruim["itens"]},
          f"valor que não vale: aviso 'parametros' e fica o padrão ({msgs})")


# ------------------------------------------------------------------ detalhes do projeto
def test_projetos(tmp):
    import projetos as P
    from unittest import mock
    vazia = os.path.join(tmp, "proj_vazio")
    os.makedirs(vazia)
    d = P.detalhes_sugeridos(P.ler_pasta(vazia), "P5")
    check(d["parametros"] == VM.padroes("edital"), "P5 sem perfil: padrão do método")
    check("parametros" not in P.detalhes_sugeridos(P.ler_pasta(vazia), "P6"),
          "P6 sem valores ajustáveis (ainda)")
    pasta = os.path.join(tmp, "proj_edital")
    os.makedirs(os.path.join(pasta, "App_Qgis", "Contrato"))
    perfil = {"parametros": [
        {"servico": "P5", "nome": "teto_km_varredor", "valor": "3,50", "fonte": {}},
        {"servico": "P5", "nome": "encosta_m", "valor": "40 m", "fonte": {}},
        {"servico": "P5", "nome": "teto_preferido_km_varredor", "valor": "x", "fonte": {}},
        {"servico": "P1", "nome": "semanas_mes", "valor": "4", "fonte": {}}]}
    with open(os.path.join(pasta, "App_Qgis", "Contrato", "contrato.json"), "w",
              encoding="utf-8") as f:
        json.dump(perfil, f)
    s = P.parametros_sugeridos(pasta, "P5")
    check(s["teto_km_varredor"] == 3.5 and s["encosta_m"] == 40.0
          and s["teto_preferido_km_varredor"] == 3.15 and s["semanas_mes"] == 4.33
          and len(s) == 9, f"sugestão = perfil do contrato + padrão do método ({s})")
    antigo = os.path.join(tmp, "proj_antigo")
    os.makedirs(antigo)
    with open(os.path.join(antigo, "contrato.json"), "w", encoding="utf-8") as f:
        json.dump(perfil, f)
    check(P.parametros_sugeridos(antigo, "P5")["teto_km_varredor"] == 3.5
          and os.path.exists(os.path.join(antigo, "contrato.json"))
          and not os.path.exists(os.path.join(antigo, "App_Qgis")),
          "perfil no lugar antigo: lê sem mover nem criar pastas")
    check(P.parametros_do_perfil(perfil, "P1") == {} and P.parametros_do_perfil(perfil, "P5")
          ["teto_km_varredor"] == "3,50", "Criar Todos: ajustes do perfil só na varrição manual")
    J = P.juntar_parametros
    check(J({"t": 3.5}, {"t": 3.3}, {"t": 3.3}) == {"t": 3.5}
          and J({"t": 3.5}, {"t": 3.4}, {"t": 3.3}) == {"t": 3.4}
          and J({"t": 3.5}, {"t": 3.3}, None) == {"t": 3.3},
          "ao reabrir: o que o usuário mudou fica; o resto segue o perfil")
    d = dict(d, pasta_saida=os.path.join(tmp, "saida_p5"), lote=1,
             parametros=dict(d["parametros"], teto_km_varredor="abc"))
    check(P.faltando(d) == [], "valor que não vale não impede o plano (a conferência avisa)")
    chamadas = []
    original = P.slu.slu_validar_gdb

    def espiao(*a, **k):
        chamadas.append(k.get("parametros"))
        return original(*a, **k)
    d["parametros"]["teto_km_varredor"] = 3.6
    with mock.patch.object(P.slu, "slu_validar_gdb", side_effect=espiao):
        P.criar_plano(d, carregar=False)
    check(chamadas and chamadas[0]["teto_km_varredor"] == 3.6,
          "criar plano: a conferência recebe os valores do edital")


# ------------------------------------------------------------------ janela inicial
def test_janela(tmp):
    from qgis.core import QgsApplication
    from unittest import mock
    qgs = QgsApplication([], False)
    qgs.initQgis()
    import inicio as I
    import projetos as P

    class Cfg(dict):
        def value(self, k, padrao=None, **_):
            return self.get(k, padrao)

        def setValue(self, k, v):
            self[k] = v

    class Iface:
        def mainWindow(self):
            return None

    pasta = os.path.join(tmp, "janela_p5")
    os.makedirs(pasta)
    with mock.patch.object(I, "QgsSettings", return_value=Cfg()):
        jan = I.JanelaInicio(Iface(), abrir_chat=lambda: None, abrir_planos=lambda *a, **k: None)
        jan.abrir_projeto("P5", pasta)
        w = jan.wd_param
        check(jan.gb_param.isVisibleTo(jan) and set(w) == set(VM.padroes("edital")),
              "Varrição Manual: quadro com os 8 valores do edital")
        check(abs(w["teto_km_varredor"].value() - 3.3) < 1e-9
              and w["dias_trabalho_semana"].value() == 5
              and w["tamanho_medio"].currentData() == "por_dia", "começa no padrão do método")
        w["teto_km_varredor"].setValue(3.5)
        w["tamanho_medio"].setCurrentIndex(w["tamanho_medio"].findData("simples"))
        det = jan._ler_formulario()
        check(det["parametros"]["teto_km_varredor"] == 3.5
              and det["parametros"]["tamanho_medio"] == "simples"
              and det["parametros_base"]["teto_km_varredor"] == 3.3,
              "o formulário leva os valores e a sugestão de quando salvou")
        jan._salvar()
        # o edital é lido depois (perfil com teto 3,60 e semanas 4,30)
        os.makedirs(os.path.join(pasta, "App_Qgis", "Contrato"), exist_ok=True)
        with open(os.path.join(pasta, "App_Qgis", "Contrato", "contrato.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"parametros": [
                {"servico": "P5", "nome": "teto_km_varredor", "valor": "3,60"},
                {"servico": "P5", "nome": "semanas_mes", "valor": "4,30"}]}, f)
        jan.abrir_projeto("P5", pasta)
        check(abs(w["teto_km_varredor"].value() - 3.5) < 1e-9
              and abs(w["semanas_mes"].value() - 4.3) < 1e-9
              and w["tamanho_medio"].currentData() == "simples",
              "reabre: o que o usuário mudou fica, o resto vem do perfil")
        jan.bt_param_sugeridos.click()
        check(abs(w["teto_km_varredor"].value() - 3.6) < 1e-9
              and w["tamanho_medio"].currentData() == "por_dia", "volta à sugestão do perfil")
        jan.bt_param_padrao.click()
        check(abs(w["teto_km_varredor"].value() - 3.3) < 1e-9
              and abs(w["semanas_mes"].value() - 4.33) < 1e-9, "volta ao padrão do método")
        check(jan.bt_criar.isEnabled(), "pode criar o plano")
        p6 = os.path.join(tmp, "janela_p6")
        os.makedirs(p6)
        jan.abrir_projeto("P6", p6)
        check(not jan.gb_param.isVisibleTo(jan) and "parametros" not in jan._ler_formulario(),
              "Varrição Mecanizada: sem o quadro")
        check(P.carregar_projeto(pasta, "P5")["parametros"]["teto_km_varredor"] == 3.5,
              "projeto salvo com os valores do edital")


if __name__ == "__main__":
    test_valores()
    test_regras()
    test_fechamento()
    test_tamanho_medio()
    test_espalhado()
    test_turnos()
    tmp = tempfile.mkdtemp(prefix="qgis_ia_par_")
    try:
        test_perfil()
        test_conferencia(os.path.join(tmp, "conf"))
        test_projetos(tmp)
        test_janela(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{TOTAL[0] - len(FALHAS)} PASS, {len(FALHAS)} FAIL")
    sys.exit(1 if FALHAS else 0)
