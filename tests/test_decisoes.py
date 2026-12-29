# -*- coding: utf-8 -*-
"""
Primeira tela (uma caixa para os arquivos do edital) e as opções tiradas da leitura:
o que fazer, tamanhos de sarjeta, equipamentos e pessoal. Só dados inventados.

    "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" tests\\test_decisoes.py
"""
import faulthandler
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(AQUI, "..", "src", "qgis_ia")
sys.path.insert(0, PLUGIN)
sys.path.insert(0, os.path.join(PLUGIN, "actions"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
tmp = tempfile.mkdtemp(prefix="qgisia_decisoes_")
os.environ["APP_QGIS_EMPRESA"] = os.path.join(tmp, "empresa.json")

from osgeo import ogr  # noqa: E402

import criar_todos as CT  # noqa: E402
import decisoes as DC  # noqa: E402
import escala as ESC  # noqa: E402
from planos import perfil as PF  # noqa: E402

FALHAS = []
TOTAL = [0]
faulthandler.dump_traceback_later(int(os.environ.get("TESTE_LIMITE", "300")), exit=True)


def check(cond, msg):
    TOTAL[0] += 1
    if not cond:
        FALHAS.append(msg)
        print("FALHOU:", msg)


def escreve(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)
    return caminho


def camadas(arq):
    ds = ogr.Open(arq)
    return {ds.GetLayerByIndex(i).GetName() for i in range(ds.GetLayerCount())}


def texto_docx(arq):
    with zipfile.ZipFile(arq) as z:
        return z.read("word/document.xml").decode("utf-8")


F = {"documento": "Edital X", "paginas": "7"}
SLU = ("Pregão Presencial nº 90005/2026 — SLU/DF. Serviço de Limpeza Urbana.\n"
       "Lote 1, Lote 2 e Lote 3. Coleta Convencional, Varrição Manual.\n") * 20


def perfil_generico():
    """Edital inventado, sem camadas definidas: coleta (S1) e varrição manual (S2)."""
    p = PF.vazio()
    p["_meta"]["documentos"] = ["Edital X"]
    p["contrato"].update(titulo="Pregão 12/2026", orgao="Prefeitura de Exemplo",
                         municipio="Exemplo", uf="SP")
    p["lotes"] = [{"codigo": "1", "nome": "Lote 1", "regioes": [], "fonte": F}]

    def serv(c, n):
        return {"codigo": c, "sigla": "", "nome": n, "unidade_medida": "", "lotes": ["1"],
                "frequencia": "", "sob_demanda": False, "fonte": F}

    def ent(n, fmt, servs, secoes=()):
        return {"nome": n, "formato": fmt, "descricao": "setorização e rotas", "prazo": "",
                "servicos": servs, "nome_arquivo": "", "secoes": list(secoes), "como_fazer": "",
                "fonte": F}

    def rec(s, cat, n, d, nt):
        return {"servico": s, "lote": "", "categoria": cat, "nome": n, "codigo_no_plano": "",
                "diurno": d, "noturno": nt, "domingo": False, "fonte": F}
    p["servicos"] = [serv("S1", "Coleta domiciliar"), serv("S2", "Varrição manual de vias")]
    p["entregaveis"] = [ent("Plano da coleta", "Word (.docx)", ["S1"], ["Frota", "Equipe"]),
                        ent("Plano da varrição", "Word (.docx)", ["S2"], ["Equipe"])]
    p["recursos"] = [rec("S1", "equipamento", "Caminhão compactador", 3, 1),
                     rec("S1", "pessoal", "Coletor", 9, 3),
                     rec("S2", "pessoal", "Varredor", 12, 0)]
    check(not PF.valida(p), f"perfil inventado válido: {PF.valida(p)[:3]}")
    return p


QUADRADO = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
            "geometry": {"type": "Polygon", "coordinates": [[
                [-47.01, -22.01], [-46.99, -22.01], [-46.99, -21.99], [-47.01, -21.99],
                [-47.01, -22.01]]]}}]}


def internet_falsa(url, dados=None, **_):
    if "localidades" in url:
        return json.dumps([{"id": 3599999, "nome": "Exemplo"}]).encode()
    if "malhas" in url:
        return json.dumps(QUADRADO).encode()
    ruas = []
    for i in range(6):
        y, x = -22.005 + i * 0.002, -47.005 + i * 0.002
        ruas.append([{"lat": y, "lon": -47.005}, {"lat": y, "lon": -46.995}])
        ruas.append([{"lat": -22.005, "lon": x}, {"lat": -21.995, "lon": x}])
    return json.dumps({"elements": [
        {"type": "way", "id": i + 1, "tags": {"highway": "residential", "name": f"Rua {i + 1}"},
         "geometry": g} for i, g in enumerate(ruas)]}).encode()


# ====================================================================== pasta do contrato
def test_pasta():
    base = os.path.join(tmp, "pastas")
    a = escreve(os.path.join(base, "Cidade", "Edital", "Edital X.txt"), "x")
    b = escreve(os.path.join(base, "Cidade", "Edital", "Anexo I.txt"), "x")
    check(DC.pasta_do_contrato([a, b]) == os.path.join(base, "Cidade"),
          "arquivos na pasta 'Edital': o contrato é a pasta de cima")
    c = escreve(os.path.join(base, "Downloads", "Edital Y.txt"), "y")
    d = os.path.join(base, "Downloads")
    check(DC.pasta_do_contrato([c]) == d, "outra pasta: a própria")
    p = perfil_generico()
    PF.salvar(p, os.path.join(d, "App_Qgis", "Contrato", "contrato.json"))
    check(DC.pasta_do_contrato([c]) == os.path.join(d, "Edital Y"),
          "já há outro edital lido ali: pasta própria, sem misturar")
    x = escreve(os.path.join(d, "Edital X.txt"), "x")
    check(DC.pasta_do_contrato([x]) == d, "o mesmo edital: reaproveita a leitura")
    check(DC.separar([a, a, os.path.join(base, "foto.png")]) ==
          ([a], [os.path.join(base, "foto.png")]), "separa o que o app não lê")
    n = escreve(os.path.join(d, "Anexo novo.txt"), "x")
    A = DC.analisar_arquivos([x, n])
    check(A["nao_lidos"] == ["Anexo novo"] and
          any(q["codigo"] == "arquivos_novos" for q in A["problemas"]),
          "avisa do arquivo que ficou fora da leitura")
    check([os.path.basename(q["caminho"]) for q in A["documentos"]] ==
          ["Edital X.txt", "Anexo novo.txt"], "só os arquivos escolhidos (não a pasta toda)")


# ====================================================================== SLU
def test_slu():
    pasta = os.path.join(tmp, "slu")
    A = DC.analisar_arquivos([escreve(os.path.join(pasta, "Edital 90005.txt"), SLU)])
    op = DC.opcoes(A)
    g = {x["grupo"]: x for x in op["grupos"]}
    check(len(g) == 12 and g["P1"]["lotes"] == ["1", "2", "3"], "12 serviços × 3 lotes")
    it = g["P1"]["itens"]
    check("lm_area_circuito_planejado" in it["poligono"]["tem"]
          and "st_circuito_planejado" in it["linha"]["tem"]
          and "st_circuito_inicio_fim" in it["ponto"]["tem"], f"camadas do edital: {it}")
    check(not g["P9"]["itens"]["poligono"]["tem"] and g["P9"]["itens"]["texto"]["tem"],
          "P9 não pede camada")
    check([s["chave"] for s in op["sarjeta"]] == ["P5"], "sarjeta só na varrição manual")
    rec = {r["chave"]: r for r in op["recursos"]}
    comp = next(r for r in op["recursos"] if r["servico"] == "P1" and r["lote"] == "1"
                and r["edital"] == [32, 17])
    check(comp["categoria"] == "equipamento" and len(rec) == len(op["recursos"]),
          "frota do Anexo R, chaves sem repetir")
    # escolhas: lote 1, P1 só com polígono e tabela; P9 só texto; P5 com teto 3,5
    for x in op["lotes"]:
        x["marcado"] = x["lote"] == "1"
    for x in op["grupos"]:
        x["marcado"] = x["grupo"] in ("P1", "P3", "P9")
    for k in ("linha", "ponto"):
        it[k]["marcado"] = False
    g["P9"]["itens"]["tabela"]["marcado"] = False
    g["P3"]["itens"]["poligono"]["marcado"] = False
    comp["valor"] = [30, 17]
    teto = next(c for c in op["sarjeta"][0]["campos"] if c["nome"] == "teto_km_varredor")
    check(teto["lido"] == 3.3 and teto["origem"] == "padrão do método", f"teto: {teto}")
    teto["valor"] = 3.5
    check(DC.faltando(op) == [], f"nada falta: {DC.faltando(op)}")
    dec = DC.escolhas_de(op)
    check(list(dec["recursos"].values()) == [[30, 17]] and
          dec["parametros"] == {"P5": {"teto_km_varredor": 3.5}}, "guarda só o que mudou")
    B = DC.confirmar(A, dec)
    ids = [x["id"] for x in B["planos"] if x["marcado"]]
    check(ids == ["P1-1", "P3-1", "P9-1"], f"planos marcados: {ids}")
    R = CT.criar(B, ids, os.path.join(pasta, "saida"), baixar=False, redigir=False)
    check(R["falhas"] == 0, f"criou: {[r.get('erro') for r in R['planos']]}")
    arq = {r["id"]: r["arquivos"] for r in R["planos"] if r.get("ok")}
    gdb = arq["P1-1"]["gdb"]
    check(camadas(gdb) == set(it["poligono"]["tem"]), f"só polígonos: {camadas(gdb)}")
    check("xlsx_atributos" in arq["P1-1"] and "docx" in arq["P1-1"], "tabela e texto do P1")
    t = texto_docx(arq["P1-1"]["docx"])
    check("30 diurno" in t and "32 diurno" not in t, f"texto com 30 compactadores, não 32: {[t[m.start() - 60:m.end()] for m in re.finditer('diurno', t)]}")
    p3 = camadas(arq["P3-1"]["gdb"]) if "gdb" in arq["P3-1"] else set()
    check("lm_area_circuito_planejado" not in p3, f"P3 sem polígono: {p3}")
    check(set(arq["P9-1"]) == {"docx"} and "TABELA (.xlsx)" not in
          texto_docx(arq["P9-1"]["docx"]), f"P9 só com o texto: {set(arq['P9-1'])}")
    # o perfil do edital não muda; as escolhas voltam
    p = PF.carregar(os.path.join(pasta, "App_Qgis", "Contrato", "contrato.json"))
    check(any(r["diurno"] == 32 for r in p["recursos"]) and
          not any(r["diurno"] == 30 and r["servico"] == "P1" and r["lote"] == "1"
                  for r in p["recursos"]), "contrato.json continua como no edital")
    A2 = DC.analisar_arquivos(A["arquivos"])
    op2 = DC.opcoes(A2)
    check(DC.escolhas_de(op2) == dec, "reabre com as mesmas escolhas")
    # volta ao edital: a planilha da empresa (criada antes) não segura o número antigo
    for r in op2["recursos"]:
        r["valor"] = list(r["edital"])
    C = DC.confirmar(A2, DC.escolhas_de(op2))
    R = CT.criar(C, ["P1-1"], os.path.join(pasta, "saida2"), baixar=False, redigir=False,
                 validar=False)
    check("32 diurno" in texto_docx(R["planos"][0]["arquivos"]["docx"]), "volta aos 32 do edital")
    # nada escolhido
    for v in op2["grupos"][0]["itens"].values():
        v["marcado"] = False
    check("P1" in DC.faltando(op2)[0], f"plano sem nada a fazer: {DC.faltando(op2)}")
    for x in op2["lotes"]:
        x["marcado"] = False
    check("lote" in DC.faltando(op2)[0], "sem lote")


# ====================================================================== qualquer edital
def novo_generico(nome):
    pasta = os.path.join(tmp, nome)
    ed = escreve(os.path.join(pasta, "Edital X.txt"),
                 "Pregão 12/2026.\n 2 Varrição manual de vias km 600,00\n" + "texto " * 60)
    PF.salvar(perfil_generico(), os.path.join(pasta, "App_Qgis", "Contrato", "contrato.json"))
    return pasta, ed


def test_generico():
    pasta, ed = novo_generico("generico")
    A = DC.analisar_arquivos([ed])
    op = DC.opcoes(A)
    check([g["nome"] for g in op["grupos"]] == ["Plano da coleta", "Plano da varrição"],
          f"um plano por documento: {[g['nome'] for g in op['grupos']]}")
    itens = op["grupos"][0]["itens"]
    check([itens[k]["tem"] for k in DC.GEOMETRIAS] == [["setores"], ["rotas"], ["pontos"]],
          "sem camadas no edital: setores, rotas e pontos")
    s = op["sarjeta"][0]
    campos = {c["nome"]: c for c in s["campos"]}
    check(len(op["sarjeta"]) == 1 and s["chave"] == "S2|1"
          and campos["km_mes"]["valor"] == 600 and campos["km_mes"]["origem"] == "edital",
          f"km de sarjeta lido do edital: {campos['km_mes']}")
    # coleta: sem linhas; varrição: sem polígono e sem texto; 5 caminhões; 900 km/mês
    itens["linha"]["marcado"] = False
    v = op["grupos"][1]["itens"]
    v["poligono"]["marcado"] = v["texto"]["marcado"] = False
    r = op["recursos"][0]
    r["valor"] = [5, 0]
    campos["km_mes"]["valor"] = 900.0
    B = DC.confirmar(A, DC.escolhas_de(op))
    par = CT.parametros(B, "S1", "1")
    check((par["veiculos_diurno"], par["veiculos_noturno"]) == (5, 0),
          f"a conta dos circuitos usa os 5 caminhões: {par}")
    check(CT.parametros(B, "S2", "1")["km_mes"] == 900, "e os 900 km de sarjeta")
    # dimensionamento já salvo para a coleta, com velocidade mudada à mão; troca a frota de novo
    dims = CT.dimensionamento_salvo(pasta)
    dims["S1|1"] = dict(par, velocidade_kmh=9.0)
    CT.guardar_dimensionamento(pasta, dims)
    r["valor"] = [4, 2]
    B = DC.confirmar(A, DC.escolhas_de(op))
    par = CT.parametros(B, "S1", "1")
    check((par["veiculos_diurno"], par["veiculos_noturno"], par["velocidade_kmh"]) == (4, 2, 9.0),
          f"frota nova sem perder o que foi ajustado: {par}")
    check(CT.parametros(B, "S2", "1")["km_mes"] == 900, "a sarjeta continua")
    ids = [x["id"] for x in B["planos"] if x["marcado"]]
    R = CT.criar(B, ids, os.path.join(pasta, "saida"), baixar_fn=internet_falsa, redigir=False)
    check(R["falhas"] == 0, f"criou: {[x.get('erro') for x in R['planos']]}")
    a1, a2 = (x["arquivos"] for x in R["planos"])
    check(camadas(a1["mapa"]) == {"setores", "pontos"}, f"coleta sem linhas: {camadas(a1['mapa'])}")
    check(camadas(a2["mapa"]) == {"rotas", "pontos"}, f"varrição sem polígono: {camadas(a2['mapa'])}")
    check(any(k.startswith("docx") for k in a1) and not any(k.startswith("docx") for k in a2),
          "texto só no que foi marcado")
    ds = ogr.Open(a1["mapa"])
    check(ds.GetLayerByName("setores").GetFeatureCount() > 0, "circuitos da coleta desenhados")
    ds = ogr.Open(a2["mapa"])
    check(ds.GetLayerByName("rotas").GetFeatureCount() > 0, "rotas da varrição desenhadas")
    ds = None
    t = texto_docx(next(c for k, c in a1.items() if k.startswith("docx")))
    check("4 diurno" in t and "2 noturno" in t and "3 diurno" not in t,
          "texto da coleta com a frota escolhida")
    # varrição de segunda a sexta: nenhum circuito no sábado; desmarcar volta ao edital
    def dias_dos_circuitos(saida):
        R = CT.criar(B, ids, os.path.join(pasta, saida), baixar_fn=internet_falsa, redigir=False)
        check(R["falhas"] == 0, f"criou: {[x.get('erro') for x in R['planos']]}")
        ds = ogr.Open(R["planos"][1]["arquivos"]["mapa"])
        dias = {f.GetField("dias") for f in ds.GetLayerByName("setores")}
        return dias, texto_docx(next(c for k, c in R["planos"][1]["arquivos"].items()
                                     if k.startswith("docx")))
    check(op["seg_sex"]["servicos"] == ["S2"] and not op["seg_sex"]["marcado"],
          "opção de segunda a sexta: só na varrição e desmarcada")
    v["poligono"]["marcado"] = v["texto"]["marcado"] = True
    B = DC.confirmar(A, DC.escolhas_de(op))
    dias, t = dias_dos_circuitos("saida_sab")
    check(any("sáb" in d for d in dias) and "Folguistas —" in t, f"sem marcar, com sábado: {dias}")
    op["seg_sex"]["marcado"] = True
    B = DC.confirmar(A, DC.escolhas_de(op))
    par = CT.parametros(B, "S2", "1")
    check((par["dias_semana"], par["dias_mes"], par["km_mes"]) == (5, 22, 900), f"5 dias: {par}")
    dias, t = dias_dos_circuitos("saida_sex")
    check(dias and not any("sáb" in d or "dom" in d for d in dias) and "sem folguistas" in t
          and "Folguistas —" not in t, f"marcado, até sexta e sem folguistas: {dias}")
    check(any(x["codigo"] == "edital_nao_claro" and "dias da varrição" in x["solucao"]
              for x in A["problemas"]) and "Observação:" in t, "o edital não diz os dias: observação")
    # 3 vezes por semana: a A2 (ter, qui) fecha a semana da A3 (seg, qua, sex)
    CT.guardar_dimensionamento(pasta, {"S2|1": dict(par, frequencia="trissemanal", diaria_em="",
                                                    equipes=2)})
    B = DC.aplicar(A, DC.carregar(pasta))
    dias, t = dias_dos_circuitos("saida_a3a2")
    check(dias == {"seg, qua, sex", "ter, qui"}, f"A3 + A2: {dias}")
    CT.guardar_dimensionamento(pasta, {"S2|1": par})      # como a janela dos circuitos guarda
    check(DC.opcoes(A)["seg_sex"]["marcado"], "a escolha fica guardada")
    op["seg_sex"]["marcado"] = False
    B = DC.confirmar(A, DC.escolhas_de(op))
    par = CT.parametros(B, "S2", "1")
    check((par["dias_semana"], par["dias_mes"], par["km_mes"]) == (6, 26, 900),
          f"desmarcou: volta aos dias do edital: {par}")
    check(ESC.SEG_SEX not in A["perfil"], "o perfil do edital não muda")
    # sem nenhuma geometria: sem mapa e sem baixar ruas
    for k in DC.GEOMETRIAS:
        itens[k]["marcado"] = v[k]["marcado"] = False
    v["texto"]["marcado"] = True
    B = DC.confirmar(A, DC.escolhas_de(op))
    check(not CT.servicos_setorizaveis(B), "sem mapa não há circuitos para dividir")

    def proibido(*a, **k):
        raise AssertionError("não devia baixar nada")
    R = CT.criar(B, ids, os.path.join(pasta, "saida2"), baixar_fn=proibido, redigir=False)
    check(R["falhas"] == 0 and not any("mapa" in x["arquivos"] for x in R["planos"])
          and not any(x["codigo"] in ("falha_ibge", "falha_osm") for x in B["problemas"]),
          "só textos: sem mapa e sem internet")


def test_camadas_do_edital():
    """Edital de fora do SLU que define as camadas: cria só as das geometrias escolhidas."""
    pasta, ed = novo_generico("camadas")
    p = perfil_generico()

    def cam(n, g):
        return {"nome": n, "descricao": "", "geometria": g, "servicos": ["S1"], "fonte": F,
                "campos": [{"nome": "codigo", "tipo": "texto", "tamanho": 10, "obrigatorio": True,
                            "descricao": "", "valores_permitidos": [], "valor_padrao": ""}]}
    p["camadas"] = [cam("area", "poligono"), cam("eixo", "linha"), cam("inicio", "ponto")]
    arq = os.path.join(pasta, "App_Qgis", "Contrato", "contrato.json")
    for ents in (p["entregaveis"], []):       # com documentos exigidos e sem (um por serviço)
        p["entregaveis"] = ents
        PF.salvar(p, arq)
        A = DC.analisar_arquivos([ed])
        op = DC.opcoes(A)
        g = next(x for x in op["grupos"] if "S1" in x["servicos"])
        check(g["itens"]["linha"]["tem"] == ["eixo"], f"camada do edital: {g['itens']}")
        g["itens"]["linha"]["marcado"] = g["itens"]["texto"]["marcado"] = False
        g["itens"]["poligono"]["marcado"] = True
        B = DC.aplicar(A, DC.escolhas_de(op))
        pid = next(x["id"] for x in B["planos"] if x["grupo"] == g["grupo"])
        R = CT.criar(B, [pid], os.path.join(pasta, f"saida{len(ents)}"),
                     baixar_fn=internet_falsa, redigir=False)
        r = R["planos"][0]
        check(r.get("ok"), f"criou: {r.get('erro')}")
        m = r["arquivos"].get("mapa") or r["arquivos"].get("plano")
        check(camadas(m) == {"area", "inicio"}, f"sem a linha: {camadas(m)}")
        check(not any(k.startswith("docx") for k in r["arquivos"]), "sem texto")
        check(r["validacao"]["erros"] >= 1, "a conferência avisa a camada que o edital pede")


# ====================================================================== tela
def test_tela():
    from unittest import mock

    from qgis.core import QgsApplication
    qgs = QgsApplication([], False)
    qgs.initQgis()
    import inicio as I
    import pagina_edital as PE
    from planos.janela import _Sinal
    from qgis.PyQt.QtWidgets import QPushButton

    class Cfg(dict):
        def value(self, k, padrao=None, **_):
            return self.get(k, padrao)

        def setValue(self, k, v):
            self[k] = v

    class Iface:
        def mainWindow(self):
            return None

    class Leitora:
        def __init__(self):
            self._sinal = _Sinal()
            self.canceladas = 0

        def cancelar_leitura(self):
            self.canceladas += 1
            self._sinal.leitura_fim.emit(False, "Leitura cancelada.")

    jl, pedidos = Leitora(), []

    def abrir_planos(pasta=None, documentos=None, ler=False, oculta=False):
        pedidos.append((pasta, documentos, ler, oculta))
        return jl

    sim, nao = PE.QMessageBox.StandardButton.Yes, PE.QMessageBox.StandardButton.No
    pasta = os.path.join(tmp, "tela")
    ed = escreve(os.path.join(pasta, "Edital X.txt"),
                 "Pregão 12/2026.\n 2 Varrição manual de vias km 600,00\n" + "texto " * 60)
    arq = os.path.join(pasta, "App_Qgis", "Contrato", "contrato.json")
    with mock.patch.object(I, "QgsSettings", return_value=Cfg()), \
            mock.patch.object(PE.QMessageBox, "question", return_value=nao) as perg, \
            mock.patch.object(PE.QMessageBox, "information") as info:
        jan = I.JanelaInicio(Iface(), abrir_chat=lambda: None, abrir_planos=abrir_planos)
        pg = jan.pagina_edital
        botoes = jan.pilha.widget(I.PAG_INICIO).findChildren(QPushButton)
        check(jan.pilha.currentIndex() == I.PAG_INICIO and botoes == [jan.caixa],
              "primeira tela: só a caixa")
        with mock.patch.object(I.QFileDialog, "getOpenFileNames", return_value=([], "")):
            jan.caixa.click()
        check(jan.pilha.currentIndex() == I.PAG_INICIO, "cancelar a escolha não muda nada")
        jan.abrir_arquivos([os.path.join(pasta, "foto.png")])
        check(info.called and jan.pilha.currentIndex() == I.PAG_INICIO, "só arquivo que não lê")

        # edital ainda não lido: pergunta antes de gastar a assinatura
        with mock.patch.object(I.QFileDialog, "getOpenFileNames", return_value=([ed], "")):
            jan.caixa.click()
        check(jan.pilha.currentIndex() == I.PAG_EDITAL and perg.called and not pedidos,
              "pergunta antes de ler; com 'não', não lê")
        check(not pg.rol.isVisibleTo(jan) and not pg.bt_criar.isVisibleTo(jan)
              and pg.bt_ler.text() == "Ler o edital", "sem leitura, sem opções")
        perg.return_value = sim
        pg.bt_ler.click()
        check(pedidos == [(pasta, [ed], True, True)], f"pede a leitura: {pedidos}")
        check(not pg.bt_voltar.isEnabled() and pg.bt_cancelar.isVisibleTo(jan), "lendo")
        jl._sinal.leitura.emit(37, "Lendo Edital X, p. 1-3")
        check(pg.barra.barra.value() == 37, "andamento na tela")
        # parou no meio, com o perfil pela metade: não vale
        PF.salvar(PF.vazio(), arq)
        pg.bt_cancelar.click()
        check(jl.canceladas == 1 and not os.path.exists(arq)
              and os.path.exists(arq.replace("contrato.json", "contrato_incompleto.json"))
              and pg.bt_voltar.isEnabled() and not pg.rol.isVisibleTo(jan)
              and "não terminou" in pg.lb_avisos.text(), "leitura cancelada não deixa meio perfil")
        # agora termina
        pg.bt_ler.click()
        PF.salvar(perfil_generico(), arq)
        jl._sinal.leitura_fim.emit(True, "ok")
        check(pg.rol.isVisibleTo(jan) and pg.arv.topLevelItemCount() == 2, "as opções aparecem")
        # ler de novo e falhar: volta o perfil bom
        bom = open(arq, "rb").read()
        pg.bt_ler.click()
        PF.salvar(PF.vazio(), arq)
        jl._sinal.leitura_fim.emit(False, "sem internet")
        check(open(arq, "rb").read() == bom and pg.rol.isVisibleTo(jan)
              and "sem internet" in pg.lb_avisos.text(), "falhou ao reler: fica a leitura boa")

        # varrição de segunda a sexta
        w = pg.campos[("S2|1", "dias_semana")]
        i_v = next(i for i, r in enumerate(pg.op["recursos"]) if r["servico"] == "S2")
        check(pg.ck_seg_sex.isVisibleTo(jan) and not pg.ck_seg_sex.isChecked() and w.value() == 6
              and pg.tab.item(i_v, 5).text() == "3", "opção desmarcada: dias do edital")
        pg.ck_seg_sex.click()
        check(pg.escolhas()["varricao_seg_sex"] and w.value() == 5 and not w.isEnabled()
              and pg.tab.item(i_v, 5).text() == "0" and pg.tab.item(1, 5).text() != "0"
              and pg.escolhas()["sarjeta"]["S2|1"]["dias_semana"] == 6,
              "marcada: 5 dias, varrição sem folguistas e coleta com")
        pg.ck_seg_sex.click()
        check(w.value() == 6 and w.isEnabled() and pg.tab.item(i_v, 5).text() == "3",
              "desmarcada: volta")

        # opções
        it = pg.itens["E1"]
        col = {k: i for i, k in enumerate(DC.ITENS, start=1)}
        check(it.text(col["tabela"]) == "—" and it.checkState(col["linha"]) == PE._LIGADO,
              "o que o edital não pede fica sem caixa")
        it.setCheckState(col["linha"], PE._DESLIGADO)
        check(not pg.escolhas()["fazer"]["E1"]["linha"], "desmarca a linha")
        check(pg.gb_sarjeta.isVisibleTo(jan) and pg.campos[("S2|1", "km_mes")].value() == 600,
              "sarjeta do edital")
        chave = pg.op["recursos"][0]["chave"]
        pg.contagens[(chave, 0)].setValue(5)
        check(pg.escolhas()["recursos"] == {chave: [5, 1]} and "1 quantidade" in pg.lb_rec.text(),
              "muda os caminhões")

        class Roda:                      # a roda do mouse não muda número sem querer
            ignorado = False

            def ignore(self):
                self.ignorado = True
        roda = Roda()
        pg.contagens[(chave, 0)].wheelEvent(roda)
        check(roda.ignorado and pg.contagens[(chave, 0)].value() == 5, "roda do mouse não muda")
        pg.itens["E2"].setCheckState(0, PE._DESLIGADO)
        check(not pg.gb_sarjeta.isVisibleTo(jan) and pg.tab.isRowHidden(2)
              and pg.bt_criar.text() == "Criar 1 plano(s)", "sem varrição: some a sarjeta dela")
        pg._marcar_todos(False)
        check(not pg.bt_criar.isEnabled(), "nada marcado")
        pg._marcar_todos(True)
        pg.bt_voltar.click()
        check(jan.pilha.currentIndex() == I.PAG_INICIO, "volta à caixa")
        n = len(pedidos)
        jan.abrir_arquivos([ed])
        check(len(pedidos) == n and pg.contagens[(chave, 0)].value() == 5
              and pg.itens["E1"].checkState(col["linha"]) == PE._DESLIGADO,
              "os mesmos arquivos de novo: sem reler e com as escolhas")
        vis = [w for w in pg.findChildren(PE.QWidget) if w.isVisibleTo(pg)]
        check(sum(isinstance(w, PE._Inteiro) and w.parent() is pg.tab.viewport() for w in vis)
              == len(pg.contagens)
              and sum(isinstance(w, PE.QCheckBox) and w.text() in pg.cks_lote for w in vis)
              == len(pg.cks_lote)
              and sum(isinstance(w, (PE._Decimal, PE._Inteiro, PE._Opcao))
                      and w.parent() is not pg.tab.viewport() for w in vis) == len(pg.campos),
              "remontar a tela não deixa campos antigos por baixo")
        pg.campos[("S2|1", "km_mes")].setValue(800)
        with mock.patch.object(pg, "_dimensionar", return_value=False), \
                mock.patch.object(PE.CT, "criar") as criar:
            pg.bt_criar.click()
        check(not criar.called, "desistiu na conferência dos circuitos: não cria")
        pg.ck_redigir.setChecked(False)
        original = CT.criar
        with mock.patch.object(pg, "_dimensionar", return_value=True), \
                mock.patch.object(PE.CT, "criar", side_effect=lambda *a, **k: original(
                    *a, baixar_fn=internet_falsa, **k)):
            pg.bt_criar.click()
        check("2 plano(s) criado(s)" in pg.lb_fim.text() and pg.bt_pasta.isEnabled(),
              f"cria pela tela: {pg.lb_fim.text()[:300]}")
        mapa = next(r for r in pg.resultado["planos"] if r["id"] == "E1-1")["arquivos"]["mapa"]
        check(camadas(mapa) == {"setores", "pontos"}, "com as escolhas da tela")
        check(CT.dimensionamento_salvo(pasta)["S2|1"]["km_mes"] == 800, "sarjeta guardada")

        # Mais opções: o Criar Todos com as mesmas escolhas
        abertos = []
        with mock.patch.object(I.DialogoCriarTodos, "exec", lambda d: abertos.append(d)):
            pg.bt_mais.click()
        dlg = abertos[0]
        check(dlg.A["planos"][0]["fazer"]["linha"] is False
              and dlg.bt_criar.text() == "Criar 2 plano(s)", "Mais opções leva as escolhas")

        foto = os.environ.get("FOTO_TELA")
        if foto:                 # com QT_QPA_FONTDIR=C:/Windows/Fonts, para sair com letras
            from qgis.PyQt.QtGui import QFont
            letra = QFont("Segoe UI", 9)
            letra.setFamilies(["Segoe UI", "Segoe UI Emoji", "Segoe UI Symbol"])
            qgs.setFont(letra)
            jan.resize(1000, 900)
            jan.show()
            jan.pilha.setCurrentIndex(I.PAG_INICIO)
            qgs.processEvents()
            jan.grab().save(foto + "_1.png")
            jan.pilha.setCurrentIndex(I.PAG_EDITAL)
            pg.lb_fim.clear()
            pg.ck_seg_sex.setChecked(True)
            qgs.processEvents()
            jan.grab().save(foto + "_2.png")
            pg.rol.verticalScrollBar().setValue(9999)
            qgs.processEvents()
            jan.grab().save(foto + "_3.png")
            from qgis.PyQt import sip
            sip.delete(jan)      # já mostrada, não pode ser descartada depois do fim do Qt

    test_leitura_direta(mock, Iface)


def test_leitura_direta(mock, Iface):
    """Planos do Contrato lendo a pedido da janela inicial: sempre avisa o fim, sem mensagens."""
    import time

    from qgis.core import QgsApplication
    from planos import janela as J
    pasta = os.path.join(tmp, "direta")
    ed = escreve(os.path.join(pasta, "Edital X.txt"), "texto " * 60)
    ruim = escreve(os.path.join(pasta, "Ruim.docx"), "não é docx")
    fins = []
    with mock.patch.object(J.QgsSettings, "value", return_value=os.path.join(tmp, "vazia")), \
            mock.patch.object(J.QgsSettings, "setValue"), \
            mock.patch.object(J.QMessageBox, "warning") as avisos, \
            mock.patch.object(J.QMessageBox, "question") as perg, \
            mock.patch.object(J.config_ia, "configurada", return_value=True), \
            mock.patch.object(J.config_ia, "motor", return_value="claude"):
        jan = J.JanelaPlanos(Iface())
        jan._sinal.leitura_fim.connect(lambda ok, t: fins.append((ok, t)))

        def espera(n):
            t0 = time.time()
            while len(fins) < n and time.time() - t0 < 15:
                QgsApplication.processEvents()
                time.sleep(0.01)
        jan.ler_direto(pasta, [ed, ruim])          # sem servidor MCP; um arquivo não abre
        espera(1)
        check(len(fins) == 1 and not fins[0][0] and "MCP" in fins[0][1],
              f"sem servidor: avisa a janela inicial: {fins}")
        check(ed in jan.docs_lidos and jan.estado["documentos"] == [ed, ruim],
              "lê os documentos escolhidos")
        jan.ler_direto(pasta, [ruim])
        espera(2)
        check(len(fins) == 2 and "Nenhum documento" in fins[1][1], f"nenhum legível: {fins[1:]}")
        with mock.patch.object(J.config_ia, "configurada", return_value=False), \
                mock.patch.object(jan, "_configurar_ia"):
            jan.ler_direto(pasta, [ed])
        check(len(fins) == 3 and "configurada" in fins[2][1], "sem conta: avisa")
        check(not avisos.called and not perg.called and not jan.isVisible(),
              "sem mensagens nem janela por cima")
        jan.desligar()


try:
    test_pasta()
    test_slu()
    test_generico()
    test_camadas_do_edital()
    test_tela()
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"{TOTAL[0] - len(FALHAS)} PASS, {len(FALHAS)} FAIL")
sys.exit(1 if FALHAS else 0)
