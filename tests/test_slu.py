# -*- coding: utf-8 -*-
"""
Testes das regras do Anexo G e das ações de arquivo.

Rodar com o Python do QGIS (precisa de osgeo e openpyxl, não precisa do QGIS aberto):
    "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" tests\\test_slu.py
"""
import os
import shutil
import sys
import tempfile
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(AQUI, "..", "src", "qgis_ia")
sys.path.insert(0, PLUGIN)
sys.path.insert(0, os.path.join(PLUGIN, "actions"))

import edital_slu as E  # noqa: E402
import slu  # noqa: E402
from osgeo import gdal, ogr  # noqa: E402

FALHAS = []


def check(cond, msg):
    if not cond:
        FALHAS.append(msg)
        print("FALHOU:", msg)


# ------------------------------------------------ exemplos do próprio Anexo G
SEG, TER, QUA, QUI, SEX, SAB, DOM = range(7)


def dias(*ativos):
    return [1 if i in ativos else 0 for i in range(7)]


def test_nomes_do_anexo():
    check(E.nome_circuito("P1", 102535, dias(TER, QUI), codigo_ra=18) == "Lago Norte 102535 A2TQ",
          "exemplo Lago Norte A2TQ")
    check(E.nome_circuito("P1", 256216, dias(*range(7)), codigo_ra=32)
          == "Sol Nascente/Pôr do Sol 256216 D1", "exemplo Sol Nascente D1")
    check(E.nome_circuito("P1", 380211, dias(SEG, QUA, SEX), codigo_ra=2) == "Gama 380211 A3SQS",
          "exemplo Gama A3SQS")
    check(E.nome_circuito("P5", 236666, dias(SEG), codigo_ra=12) == "Samambaia 236666 SSEG",
          "exemplo Samambaia SSEG")
    check(E.nome_circuito("P6", 145695, dias(SEG, QUA, SEX), codigo_ra=11)
          == "Cruzeiro 145695 A3SQS", "exemplo Cruzeiro A3SQS")
    check(E.nome_circuito("P5", 337524, dias(*range(6)), codigo_ra=2) == "Gama 337524 D1",
          "diário seg-sáb = D1")
    check(E.nome_circuito("P3", 11501, dias(*range(6)), lote=1) == "Lote 01 11501 D1",
          "exemplo sob demanda D1")
    check(E.nome_circuito("P4", 21602, dias(DOM), lote=2) == "Lote 02 21602 SDOM",
          "exemplo sob demanda SDOM")
    check(E.logica_circuito(dias(TER), ciclo=1) == "QTER", "quinzenal")
    check(E.logica_circuito(dias(SEG), ciclo=2) == "MSEG", "mensal")


def test_codigos():
    check(E.valida_codigo_circuito("P1", 1, 102535, 0) == [], "código coleta ok")
    check(E.valida_codigo_circuito("P1", 2, 102535, 0) != [], "lote errado detectado")
    check(E.valida_codigo_circuito("P2", 1, 102535) != [], "CS com dígito de CC detectado")
    check(E.valida_codigo_circuito("P1", 1, 10253) != [], "5 dígitos em coleta detectado")
    check(E.valida_codigo_circuito("P5", 2, 230001) == [], "varrição ok")
    check(E.valida_codigo_circuito("P6", 2, 230001) != [], "VE com dígito de VA detectado")
    for cod, s, l in ((11501, "P3", 1), (21602, "P4", 2), (31701, "P7", 3), (11802, "P8", 1),
                      (22001, "P10", 2), (32102, "P11", 3), (12201, "P12", 1)):
        check(E.valida_codigo_circuito(s, l, cod) == [], f"exemplo sob demanda {cod}")
    check(E.codigo_circuito_demanda("P4", 2, "Noturno") == 21602, "código demanda noturno")


def test_frequencia_e_trimestre():
    check(E.frequencia_texto(dias(SEG, QUA)) == "Segunda e Quarta", "freq 2 dias")
    check(E.frequencia_texto(dias(TER, QUI, SAB)) == "Terça, Quinta e Sábado", "freq 3 dias")
    sem = E.dias_do_trimestre(2025, 2)
    check(sum(len(s) for s in sem) == 91, "2º tri 2025 tem 91 dias")
    alvo = [s for s in sem if s[0].day == 2 and s[0].month == 6][0]
    check(E.rotulo_semana(alvo) == "2 a 8 de junho de 2025", "rótulo da Tabela 5")
    check(E.normaliza_servico("cc") == "P1" and E.normaliza_servico("10") == "P10"
          and E.normaliza_servico("VE02") == "P6", "normaliza serviço")


# ------------------------------------------------ ciclo completo em arquivo
def _feat(lyr, wkt, **attrs):
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
    for k, v in attrs.items():
        f.SetField(k, v)
    lyr.CreateFeature(f)


def test_varricao_ponta_a_ponta(tmp):
    r = slu.slu_criar_gdb("P5", 1, tmp, carregar=False)
    gdb = r["gdb"]
    check(os.path.basename(gdb) == "VA01.gdb", "nome do arquivo VA01.gdb")
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    nomes = sorted(ds.GetLayerByIndex(i).GetName() for i in range(ds.GetLayerCount()))
    check(nomes == ["lm_area_circuito_planejado", "st_circuito_inicio_fim",
                    "st_circuito_planejado", "st_circuito_planejado_real"],
          f"camadas VA (quantificação com o nome do Roteiro 2026): {nomes}")
    check("cod_ra" in (ds.GetFieldDomainNames() or []), "domínio cod_ra gravado")
    pol = ds.GetLayerByName("lm_area_circuito_planejado")
    check(pol.GetSpatialRef().GetAuthorityCode(None) == "31983", "CRS 31983")
    fd = pol.GetLayerDefn().GetFieldDefn(pol.GetLayerDefn().GetFieldIndex("codigo_ra"))
    check(fd.GetAlternativeName() == "Código RA" and fd.GetDomainName() == "cod_ra",
          "apelido e domínio do campo")

    x0, y0, cod = 190000, 8250000, 130001  # lote 1, varrição manual (3), Cruzeiro (RA 11)
    _feat(pol, f"MULTIPOLYGON((({x0-20} {y0-20},{x0+320} {y0-20},{x0+320} {y0+20},"
               f"{x0-20} {y0+20},{x0-20} {y0-20})))",
          codigo_circuito=cod, codigo_ra=11, enderecamento="SHCES Quadra 1",
          horario_inicio="2024/01/01 06:30:00", horario_termino="2024/01/01 14:50:00",
          segunda=1, quarta=1, sexta=1, id_tipo_equipamento=6,
          local_destinacao="Transbordo Sobradinho", turno="Diurno")
    lin = ds.GetLayerByName("st_circuito_planejado")
    for i in range(3):
        _feat(lin, f"MULTILINESTRING(({x0+100*i} {y0},{x0+100*(i+1)} {y0}))",
              codigo_circuito=cod, deslocamento=0)
    pts = ds.GetLayerByName("st_circuito_inicio_fim")
    _feat(pts, f"POINT({x0} {y0})", codigo_circuito=cod, endereco="SHCES Q1",
          horario="2024/01/01 06:30:00", turno="diurno", tipo=1)
    _feat(pts, f"POINT({x0+300} {y0})", codigo_circuito=cod, endereco="SHCES Q1",
          horario="2024/01/01 14:50:00", turno="Diurno", tipo=0)
    q = ds.GetLayerByName("st_circuito_planejado_real")
    _feat(q, f"MULTILINESTRING(({x0} {y0+5},{x0+300} {y0+5}))", codigo_circuito=cod)
    ds = None

    antes = slu.slu_validar_gdb(gdb)
    check(antes["erros"] > 0, "validação acusa campos vazios antes de preencher")

    p = slu.slu_preencher_atributos(gdb, backup=True)
    check(p["backup"] and os.path.isdir(p["backup"]), "backup criado")
    depois = slu.slu_validar_gdb(gdb, relatorio_xlsx=os.path.join(tmp, "rel.xlsx"))
    if depois["erros"]:
        for i in depois["itens"]:
            print("   ", i["nivel"], i["regra"], i["mensagem"])
    check(depois["erros"] == 0, f"sem erros depois de preencher (tem {depois['erros']})")
    check(os.path.exists(os.path.join(tmp, "rel.xlsx")), "relatório xlsx gravado")

    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR)
    f = next(iter(ds.GetLayerByName("lm_area_circuito_planejado")))
    check(f.GetField("nome_circuito") == "Cruzeiro 130001 A3SQS",
          f"nome gerado: {f.GetField('nome_circuito')}")
    check(f.GetField("frequencia") == "Segunda, Quarta e Sexta", "frequência gerada")
    check(f.GetField("lote") == "VA01" and f.GetField("id_tipo_servico") == 3, "lote/tipo")
    qf = next(iter(ds.GetLayerByName("st_circuito_planejado_real")))
    check(abs(qf.GetField("extensao_sarjeta") - 300) < 0.01, "extensão da sarjeta")
    tf = [g.GetField("turno") for g in ds.GetLayerByName("st_circuito_inicio_fim")]
    check(tf == ["Diurno", "Diurno"], "turno capitalizado")
    ds = None

    # erros propositais: linha longa demais e nome errado
    ds = gdal.OpenEx(gdb, gdal.OF_VECTOR | gdal.OF_UPDATE)
    lin = ds.GetLayerByName("st_circuito_planejado")
    _feat(lin, f"MULTILINESTRING(({x0} {y0+10},{x0+250} {y0+10}))", lote="VA01",
          codigo_circuito=cod, codigo_ra=11, deslocamento=0)
    ds = None
    r2 = slu.slu_validar_gdb(gdb)
    check(r2["por_regra"].get("erro:comprimento") == 1, "linha > 200 m detectada")

    x = slu.slu_exportar_xlsx(gdb, os.path.join(tmp, "VA01.xlsx"))
    check(x["linhas_por_aba"]["st_circuito_planejado"] == 4, "xlsx com as 4 linhas")
    from openpyxl import load_workbook
    ws = load_workbook(x["xlsx"])["lm_area_circuito_planejado"]
    cab = [c.value for c in ws[1]]
    check("Horário Início" in cab, "cabeçalho com apelido")
    check(ws.cell(2, cab.index("Horário Início") + 1).value == "06:30:00", "hora HH:MM:SS")

    d = slu.slu_gerar_docx("P5", 1, os.path.join(tmp, "VA01.docx"), empresa="Empresa X",
                           dados={"Horários": "06h30 às 14h50"}, gdb_path=gdb)
    with zipfile.ZipFile(d["docx"]) as z:
        doc = z.read("word/document.xml").decode("utf-8")
        est = z.read("word/styles.xml").decode("utf-8")
    check("Cruzeiro 130001 A3SQS" in doc and "06h30 às 14h50" in doc, "docx com conteúdo")
    check('w:ascii="Arial"' in est and 'w:val="24"' in est, "docx Arial 12")
    check("Horários" not in d["secoes_a_preencher"], "seção preenchida não fica pendente")

    s = slu.slu_exportar_shapefile(gdb, tmp)
    check(s["camadas"]["st_circuito_planejado"]["feicoes"] == 4, "shapefile exportado")


def test_coleta_e_demanda(tmp):
    r = slu.slu_criar_gdb("P2", 3, tmp, carregar=False)
    ds = gdal.OpenEx(r["gdb"], gdal.OF_VECTOR)
    nomes = sorted(ds.GetLayerByIndex(i).GetName() for i in range(ds.GetLayerCount()))
    check(nomes == ["lm_area_circuito_planejado", "st_circuito_inicio_fim",
                    "st_circuito_planejado", "st_conteiner"], f"camadas CS: {nomes}")
    check(os.path.basename(r["gdb"]) == "CS03.gdb", "nome CS03.gdb")
    ds = None
    try:
        slu.slu_criar_gdb("P2", 3, tmp, carregar=False)
        check(False, "não deveria sobrescrever sem pedir")
    except FileExistsError:
        pass

    # limite do DF fictício em EPSG:4674 para testar a reprojeção
    lim = os.path.join(tmp, "df.geojson")
    with open(lim, "w", encoding="utf-8") as fh:
        fh.write('{"type":"FeatureCollection","crs":{"type":"name","properties":{"name":'
                 '"urn:ogc:def:crs:EPSG::4674"}},"features":[{"type":"Feature","properties":{},'
                 '"geometry":{"type":"Polygon","coordinates":[[[-48.2,-15.9],[-47.4,-15.9],'
                 '[-47.4,-15.6],[-48.2,-15.6],[-48.2,-15.9]]]}}]}')
    plano = slu.slu_gerar_plano("P10", 2, tmp, ano=2026, trimestre=1, limite_df=lim,
                                turnos=["Diurno", "Noturno"], numero_equipes=3, carregar=False)
    arqs = plano["arquivos"]
    check(set(arqs) == {"gdb", "xlsx_programacao", "xlsx_atributos", "docx"},
          f"arquivos do plano P10: {set(arqs)}")
    v = slu.slu_validar_gdb(arqs["gdb"])
    regras = set(v["por_regra"])
    check("erro:horario" in regras, "demanda sem horário acusa erro de horário")
    check(not any(k.startswith("erro:") and k not in ("erro:horario", "erro:equipamento")
                  for k in regras), f"demanda: só horário/equipamento pendentes ({regras})")
    ds = gdal.OpenEx(arqs["gdb"], gdal.OF_VECTOR)
    fs = list(ds.GetLayerByName("lm_area_circuito_planejado"))
    check([f.GetField("nome_circuito") for f in fs] == ["Lote 02 22001 D1", "Lote 02 22002 D1"],
          "nomes sob demanda")
    env = fs[0].GetGeometryRef().GetEnvelope()
    check(150000 < env[0] < 260000 and 8.2e6 < env[2] < 8.3e6, f"reprojetado p/ UTM: {env}")
    ds = None
    from openpyxl import load_workbook
    ws = load_workbook(arqs["xlsx_programacao"]).worksheets[0]
    check(ws.max_row == 2 + 90, f"programação 1º tri 2026 = 90 dias (linhas {ws.max_row})")
    check(ws["A1"].value.startswith("Serviço: P10 - Pintura"), "título da programação")

    p9 = slu.slu_gerar_plano("P9", 1, tmp, ano=2026, trimestre=2, carregar=False)
    check("gdb" not in p9["arquivos"] and "xlsx_programacao" in p9["arquivos"],
          "P9 sem .gdb, com programação")


def test_roteiro_2026_sem_misto(tmp):
    """Roteiro 2026, item 2.4.3: circuito misto (tipo 8/9) é erro; com a regra desligada, não."""
    r = slu.slu_criar_gdb("P1", 1, tmp, carregar=False)
    ds = gdal.OpenEx(r["gdb"], gdal.OF_VECTOR | gdal.OF_UPDATE)
    x0, y0 = 190000, 8250000
    _feat(ds.GetLayerByName("lm_area_circuito_planejado"),
          f"MULTIPOLYGON((({x0} {y0},{x0+300} {y0},{x0+300} {y0+300},{x0} {y0+300},{x0} {y0})))",
          lote="CC01", codigo_circuito=180001, codigo_ra=11, id_tipo_servico=8)
    ds = None
    com = slu.slu_validar_gdb(r["gdb"])
    sem = slu.slu_validar_gdb(r["gdb"], roteiro_2026=False)
    check(com["por_regra"].get("erro:circuito_misto") == 1,
          f"circuito misto acusado pelo Roteiro 2026: {com['por_regra']}")
    check("erro:circuito_misto" not in sem["por_regra"], "regra desligada: misto aceito")

    # ponto a ponto (4.2.1.1 e 4.2.1.3): início/fim nos contêineres e sem polilinha
    ds = gdal.OpenEx(r["gdb"], gdal.OF_VECTOR | gdal.OF_UPDATE)
    x1 = x0 + 1000
    _feat(ds.GetLayerByName("lm_area_circuito_planejado"),
          f"MULTIPOLYGON((({x1} {y0},{x1+300} {y0},{x1+300} {y0+300},{x1} {y0+300},{x1} {y0})))",
          lote="CC01", codigo_circuito=150002, codigo_ra=11, id_tipo_servico=5)
    ct = ds.GetLayerByName("st_conteiner")
    for k, (cx, cy) in enumerate(((x1 + 50, y0 + 50), (x1 + 250, y0 + 250))):
        _feat(ct, f"POINT({cx} {cy})", lote="CC01", codigo_circuito=150002, codigo_ra=11,
              codigo_conteiner=900 + k)
    pts = ds.GetLayerByName("st_circuito_inicio_fim")
    _feat(pts, f"POINT({x1+50} {y0+50})", lote="CC01", codigo_circuito=150002, codigo_ra=11,
          tipo=1, turno="Diurno", horario="2026/01/01 07:00:00", endereco="Contêiner 900")
    _feat(pts, f"POINT({x1+150} {y0+150})", lote="CC01", codigo_circuito=150002, codigo_ra=11,
          tipo=0, turno="Diurno", horario="2026/01/01 09:00:00", endereco="meio do caminho")
    _feat(ds.GetLayerByName("st_circuito_planejado"),
          f"MULTILINESTRING(({x1+50} {y0+50},{x1+150} {y0+50}))", lote="CC01",
          codigo_circuito=150002, codigo_ra=11, deslocamento=0)
    ds = None
    v = slu.slu_validar_gdb(r["gdb"])["por_regra"]
    check(v.get("erro:inicio_fim_conteiner") == 1,
          f"ponto a ponto: o fim fora do último contêiner é acusado: {v}")
    check(v.get("erro:linha_ponto_a_ponto") == 1, f"ponto a ponto com polilinha é acusado: {v}")
    v0 = slu.slu_validar_gdb(r["gdb"], roteiro_2026=False)["por_regra"]
    check("erro:inicio_fim_conteiner" not in v0 and "erro:linha_ponto_a_ponto" not in v0,
          f"regra desligada: comportamento do Anexo G: {v0}")


def test_recodificar_por_ra():
    """3º e 4º dígitos do código = região (25 Plano Piloto, 23 Sudoeste/Cruzeiro...)."""
    pares = [(112500, 1), (112501, 1), (112502, 1), (112303, 22), (112304, 22),
             (112302, 1), (110516, 1)]          # 112302 passou para a Asa Norte; 110516 novo
    g = slu.grupos_por_ra(pares)
    check(g == {1: "25", 22: "23"}, f"grupo de cada RA pela maioria: {g}")
    t = slu.novos_codigos_por_ra(pares, g)
    check(t == {110516: 112503, 112302: 112504},
          f"código do grupo da RA, próximo número livre, mesmo lote e tipo: {t}")
    check(slu.novos_codigos_por_ra(pares, g, so={112302}) == {112302: 112503},
          "com a referência, só muda quem mudou de RA")


def test_atualizar_dias(tmp):
    """2 -> 3 vezes por semana: só a lógica no fim do nome e a frequência mudam."""
    r = slu.slu_criar_gdb("P2", 1, tmp, carregar=False)
    ds = gdal.OpenEx(r["gdb"], gdal.OF_VECTOR | gdal.OF_UPDATE)
    x0, y0 = 190000, 8250000
    _feat(ds.GetLayerByName("lm_area_circuito_planejado"),
          f"MULTIPOLYGON((({x0} {y0},{x0+300} {y0},{x0+300} {y0+300},{x0} {y0+300},{x0} {y0})))",
          lote="CS01", codigo_circuito=112518, codigo_ra=1, ciclo=0,
          nome_circuito="Asa Norte 112518 A2TS", frequencia="Terça e Sexta",
          **dict(zip(E.DIAS_CAMPOS, dias(SEG, QUA, SEX))))
    ds = None
    out = slu.slu_atualizar_dias(r["gdb"], ["112518"])
    ds = gdal.OpenEx(r["gdb"], gdal.OF_VECTOR)
    f = next(iter(ds.GetLayerByName("lm_area_circuito_planejado")))
    check(out == {112518: "Asa Norte 112518 A3SQS"} and
          f.GetField("nome_circuito") == "Asa Norte 112518 A3SQS",
          f"nome com a lógica nova e o resto igual: {out}")
    check(f.GetField("frequencia") == E.frequencia_texto(dias(SEG, QUA, SEX)),
          f"frequência: {f.GetField('frequencia')}")


def test_sobreposicao_dia_noite():
    """Polígonos de turnos diferentes um sobre o outro (área varrida de dia e de noite) não são a
    sobreposição comum: saem como 'poligono_dia_noite'. Mesmo turno continua 'poligono_overlap'."""
    def q(x0):
        return ogr.CreateGeometryFromWkt(f"POLYGON(({x0} 0,{x0 + 100} 0,{x0 + 100} 100,{x0} 100,{x0} 0))")
    rel = slu._Relatorio()
    slu._checa_sobreposicao_poligonos(rel, {
        1: {"geom": q(0), "fid": 1, "turno": "Diurno"},
        2: {"geom": q(50), "fid": 2, "turno": "Noturno"},      # dia x noite: 5.000 m²
        3: {"geom": q(400), "fid": 3, "turno": "Diurno"},
        4: {"geom": q(450), "fid": 4, "turno": "Diurno"},      # mesmo turno: 5.000 m²
        5: {"geom": q(900), "fid": 5, "turno": "Noturno"},     # sozinho
    })
    regras = sorted((i["regra"], i["codigo_circuito"]) for i in rel.itens)
    check(regras == [("poligono_dia_noite", 1), ("poligono_overlap", 3)],
          f"dia x noite à parte, mesmo turno como sobreposição: {regras}")
    check(all(i["nivel"] == "aviso" for i in rel.itens), "os dois são aviso, não erro")
    check(all("5000 m²" in i["mensagem"] for i in rel.itens), "área no texto")
    dn = [i["mensagem"] for i in rel.itens if i["regra"] == "poligono_dia_noite"]
    check(dn and "Diurno" in dn[0] and "Noturno" in dn[0], f"turnos no texto: {dn}")


def test_buraco_de_outro_turno():
    """Buraco no polígono de dia coberto pelo polígono da noite é acusado; miolo de quarteirão (sem ninguém) não."""
    dia = ogr.CreateGeometryFromWkt(
        "POLYGON((0 0,100 0,100 100,0 100,0 0),(10 10,20 10,20 20,10 20,10 10),(50 50,80 50,80 80,50 80,50 50))")
    noite = ogr.CreateGeometryFromWkt("POLYGON((5 5,25 5,25 25,5 25,5 5))")       # cobre só o buraco de 10 x 10
    rel = slu._Relatorio()
    slu._checa_buraco_de_outro_turno(rel, {
        1: {"geom": dia, "fid": 1, "turno": "Diurno"},
        2: {"geom": noite, "fid": 2, "turno": "Noturno"},
    })
    regras = [(i["regra"], i["codigo_circuito"]) for i in rel.itens]
    check(regras == [("buraco_outro_turno", 1)], f"só o buraco coberto pela noite é acusado: {regras}")
    check(rel.itens and "100 m²" in rel.itens[0]["mensagem"] and rel.itens[0]["nivel"] == "aviso",
          f"área do buraco no texto, como aviso: {[i['mensagem'] for i in rel.itens]}")
    rel2 = slu._Relatorio()
    slu._checa_buraco_de_outro_turno(rel2, {1: {"geom": dia, "fid": 1, "turno": "Diurno"},
                                             3: {"geom": noite, "fid": 3, "turno": "Diurno"}})
    check(not rel2.itens, "polígono do mesmo turno no buraco não conta (é sobreposição comum)")
    so_domingo = ogr.CreateGeometryFromWkt("POLYGON((45 45,85 45,85 85,45 85,45 45))")  # cobre o miolo de quarteirão
    rel3 = slu._Relatorio()
    slu._checa_buraco_de_outro_turno(rel3, {
        1: {"geom": dia, "fid": 1, "turno": "Diurno", "dias": dias(SEG, TER, QUA, QUI, SEX, SAB)},
        4: {"geom": so_domingo, "fid": 4, "turno": "Noturno", "dias": dias(DOM)},
    })
    check(not rel3.itens, f"circuito só de domingo é turno à parte: {[i['mensagem'] for i in rel3.itens]}")
    # dois turnos com o MESMO buraco (miolo de quarteirão): a interseção do buraco com o outro é só a borda (linha
    # fechada), e o OGR dá área para linha fechada. Não pode acusar nada.
    mesmo = ogr.CreateGeometryFromWkt("POLYGON((0 0,100 0,100 100,0 100,0 0),(50 50,80 50,80 80,50 80,50 50))")
    rel4 = slu._Relatorio()
    slu._checa_buraco_de_outro_turno(rel4, {1: {"geom": ogr.CreateGeometryFromWkt(mesmo.ExportToWkt()), "fid": 1, "turno": "Diurno"},
                                             2: {"geom": mesmo, "fid": 2, "turno": "Noturno"}})
    check(not rel4.itens, f"mesmo buraco nos dois turnos não é buraco coberto: {[i['mensagem'] for i in rel4.itens]}")
    cheio = ogr.CreateGeometryFromWkt("POLYGON((50 50,80 50,80 80,50 80,50 50))")     # encaixa exatamente no buraco
    rel5 = slu._Relatorio()
    slu._checa_sobreposicao_poligonos(rel5, {1: {"geom": mesmo, "fid": 1, "turno": "Diurno"},
                                             2: {"geom": cheio, "fid": 2, "turno": "Diurno"}})
    check(not rel5.itens, f"polígono que encaixa no buraco do outro não se sobrepõe: {[i['mensagem'] for i in rel5.itens]}")


def test_furos_e_vaos():
    """Lugar sem polígono do turno, pequeno (menos de 1 m²) ou estreito (largura média abaixo de 20 cm): cercado por um
    polígono só = furo_vazio; entre dois ou mais = vao_entre_vizinhos (só com 2 mm de largura ou mais). Miolo de
    quarteirão, buraco ocupado pelo vizinho do mesmo turno e furo coberto pelo outro turno (buraco_outro_turno) não."""
    def P(wkt, turno="Diurno", d=None, fid=1):
        return {"geom": ogr.CreateGeometryFromWkt(wkt), "fid": fid, "turno": turno,
                "dias": d or dias(SEG, TER, QUA, QUI, SEX, SAB)}
    caixa = "({x0} 0,{x1} 0,{x1} 100,{x0} 100,{x0} 0)"
    poligonos = {
        # 1: miolo de quarteirão (30 x 30), furo de 0,5 x 0,5 e furo-fio de 5 m x 0,5 mm
        1: P("POLYGON(" + caixa.format(x0=0, x1=100) + ",(10 10,40 10,40 40,10 40,10 10),"
             "(60 60,60.5 60,60.5 60.5,60 60.5,60 60),(70 20,75 20,75 20.0005,70 20.0005,70 20))"),
        # 2 e 3: vizinhos do mesmo turno; o 2 tem um dente de 10 cm x 2 m na divisa e um de 1 mm x 2 m
        2: P("POLYGON((200 0,300 0,300 40,299.9 40,299.9 42,300 42,300 70,299.999 70,299.999 72,300 72,300 100,"
             "200 100,200 0))", fid=2),
        3: P("POLYGON(" + caixa.format(x0=300, x1=400) + ")", fid=3),
        # 4: furo de 0,5 x 0,5 ocupado pelo 5, do mesmo turno; furo de 0,8 x 0,8 coberto pelo 6, da noite
        4: P("POLYGON(" + caixa.format(x0=500, x1=600) + ",(510 10,510.5 10,510.5 10.5,510 10.5,510 10),"
             "(520 20,520.8 20,520.8 20.8,520 20.8,520 20))", fid=4),
        5: P("POLYGON((510 10,510.5 10,510.5 10.5,510 10.5,510 10))", fid=5),
        6: P("POLYGON((519 19,522 19,522 22,519 22,519 19))", turno="Noturno", fid=6),
        # 7: furo de 0,5 x 0,5 que só um circuito de domingo ocupa: o domingo é turno à parte
        7: P("POLYGON(" + caixa.format(x0=700, x1=800) + ",(710 10,710.5 10,710.5 10.5,710 10.5,710 10))", fid=7),
        8: P("POLYGON((709 9,712 9,712 12,709 12,709 9))", turno="Diurno", d=dias(DOM), fid=8),
    }
    rel = slu._Relatorio()
    slu._checa_furos_e_vaos(rel, poligonos)
    achados = sorted((i["regra"], i["codigo_circuito"]) for i in rel.itens)
    check(achados == [("furo_vazio", 1), ("furo_vazio", 1), ("furo_vazio", 7), ("vao_entre_vizinhos", 2)],
          f"furos do 1 e do 7 e o dente de 10 cm entre 2 e 3: {achados}")
    msgs = {(i["regra"], i["codigo_circuito"], "0,5 mm" in i["mensagem"]): i["mensagem"] for i in rel.itens}
    fio = msgs.get(("furo_vazio", 1, True), "")
    check("sobra de acerto" in fio and "25,0 cm²" in fio, f"o furo-fio de 0,5 mm nunca é ilha: {fio}")
    furo = msgs.get(("furo_vazio", 1, False), "")
    check("0,25 m²" in furo and "ilha" in furo and "sobra" not in furo, f"o furo de 0,25 m² pode ser ilha: {furo}")
    vao = msgs.get(("vao_entre_vizinhos", 2, False), "")
    check("0,20 m²" in vao and "entre os circuitos 2 e 3" in vao and "entra no 2" in vao,
          f"o vão vai para quem tem mais divisa com ele (2,2 m contra 2 m): {vao}")
    check(all(i["nivel"] == "aviso" for i in rel.itens), "furo e vão são aviso: a ilha de verdade fica")


def test_km_da_sarjeta():
    """O km da sarjeta no campo acompanha o desenho (14/12): mais de 1 m de diferença é aviso km_sarjeta_desenho.
    O campo pode estar em km (plano atual) ou em metros (plano do edital): a mediana decide."""
    def L(comp, y=0):
        return ogr.CreateGeometryFromWkt(f"LINESTRING(0 {y},{comp} {y})")
    rel = slu._Relatorio()
    slu._checa_km_da_sarjeta(rel, [(1, 10, 6.13, L(6177.9)), (2, 11, 5.14, L(5140.2, 10)),
                                   (3, 12, 5.0, L(5000.6, 20))], "st_quantificacao")
    achados = [(i["regra"], i["codigo_circuito"], i["nivel"]) for i in rel.itens]
    check(achados == [("km_sarjeta_desenho", 10, "aviso")], f"só o 10 tem o km velho no campo: {achados}")
    msg = rel.itens[0]["mensagem"] if rel.itens else ""
    check("6,130 km" in msg and "6,178 km" in msg and "47,9 m" in msg and "acompanham o desenho" in msg,
          f"mensagem com o campo, o desenho e a diferença: {msg}")
    rel2 = slu._Relatorio()
    slu._checa_km_da_sarjeta(rel2, [(1, 10, 6130.0, L(6177.9)), (2, 11, 5140.0, L(5140.2, 10))], "st_quantificacao")
    check([(i["regra"], i["codigo_circuito"]) for i in rel2.itens] == [("km_sarjeta_desenho", 10)],
          f"campo em metros: {[i['mensagem'] for i in rel2.itens]}")


def test_ruas_cortadas_e_partes_soltas():
    """Regras de 14/12 na conferência da varrição: a rua que segue reta por um nó de 2 ou 3 ruas e troca de circuito
    nele (rua_cortada_no_no) e a parte pequena do polígono, separada e sem rota do circuito (parte_solta_sem_rota)."""
    G = ogr.CreateGeometryFromWkt
    rel = slu._Relatorio()
    slu._checa_ruas_cortadas(rel, [(1, G("LINESTRING(-30 0,0 0)")), (2, G("LINESTRING(0 0,30 0)")),
                                   (2, G("LINESTRING(0 0,0 -30)")), (3, G("LINESTRING(100 0,130 0)")),
                                   (3, G("LINESTRING(130 0,160 0)"))])
    achados = [(i["regra"], i["codigo_circuito"], i["x"], i["y"]) for i in rel.itens]
    check(achados == [("rua_cortada_no_no", 1, 0.0, 0.0)], f"só o T em (0, 0) troca de circuito na reta: {achados}")
    msg = rel.itens[0]["mensagem"] if rel.itens else ""
    check("do circuito 1 para o 2" in msg and "esquina" in msg and rel.itens[0]["nivel"] == "aviso", f"mensagem: {msg}")

    def P(wkt, fid):
        return {"geom": G(wkt), "fid": fid, "turno": "Diurno", "dias": dias(SEG, TER, QUA, QUI, SEX, SAB)}
    poligonos = {
        # 1: parte de 2 x 2 m sem rota, com o 2 em volta dela em 3 lados (6 m dos 8 m de borda)
        1: P("MULTIPOLYGON(((0 0,50 0,50 20,0 20,0 0)),((60 0,62 0,62 2,60 2,60 0)))", 1),
        2: P("POLYGON((58 0,60 0,60 2,62 2,62 0,80 0,80 20,58 20,58 0))", 2),
        # 3: a parte pequena tem rota do circuito: fica
        3: P("MULTIPOLYGON(((100 0,150 0,150 20,100 20,100 0)),((160 0,163 0,163 3,160 3,160 0)))", 3),
        # 4: parte de 1 m² sem rota e sem vizinho
        4: P("MULTIPOLYGON(((200 0,250 0,250 20,200 20,200 0)),((260 0,261 0,261 1,260 1,260 0)))", 4),
        # 5: parte de 80 m² sem rota: não é sobra
        5: P("MULTIPOLYGON(((300 0,350 0,350 20,300 20,300 0)),((360 0,370 0,370 8,360 8,360 0)))", 5),
    }
    linhas = {1: [G("LINESTRING(5 10,45 10)")], 2: [G("LINESTRING(65 10,75 10)")],
              3: [G("LINESTRING(105 10,145 10)"), G("LINESTRING(160.5 1,162.5 1)")],
              4: [G("LINESTRING(205 10,245 10)")], 5: [G("LINESTRING(305 10,345 10)")]}
    rel = slu._Relatorio()
    slu._checa_partes_soltas(rel, poligonos, linhas)
    achados = [(i["regra"], i["codigo_circuito"]) for i in rel.itens]
    check(achados == [("parte_solta_sem_rota", 1), ("parte_solta_sem_rota", 4)],
          f"as partes pequenas sem rota do 1 e do 4: {achados}")
    msgs = {i["codigo_circuito"]: i["mensagem"] for i in rel.itens}
    check("4,00 m²" in msgs.get(1, "") and "vai para o 2" in msgs.get(1, "") and "8,00 m de borda" in msgs.get(1, ""),
          f"a do 1 vai para o 2, que a cerca: {msgs.get(1)}")
    check("1,00 m²" in msgs.get(4, "") and "nenhum vizinho" in msgs.get(4, ""), f"a do 4 não tem vizinho: {msgs.get(4)}")

    # a parte solta não vai para circuito do outro turno (14/12)
    noite = dict(poligonos[2], turno="Noturno")
    rel = slu._Relatorio()
    slu._checa_partes_soltas(rel, {1: poligonos[1], 2: noite}, linhas)
    msg = rel.itens[0]["mensagem"] if rel.itens else ""
    check(len(rel.itens) == 1 and "nenhum vizinho" in msg and "vai para o 2" not in msg,
          f"vizinho do outro turno não recebe a parte solta: {msg}")


def test_linhas_do_metodo():
    """Regras de 14 e 16/12 nas linhas da rota da varrição manual: no máximo 70 m pelo método (linha_metodo) e
    duas linhas do mesmo circuito lado a lado na mesma rua (linha_dupla)."""
    import varricao_manual as VM
    G = ogr.CreateGeometryFromWkt
    poligonos = {1: {"geom": G("POLYGON((-10 -10,400 -10,400 10,-10 10,-10 -10))")},
                 2: {"geom": G("POLYGON((-10 10,400 10,400 30,-10 30,-10 10))")}}
    linhas = [(1, 1, G("LINESTRING(0 0,85 0)")),           # 85 m: 2 partes de 42,5 m; com a 2 ao lado: dupla
              (2, 1, G("LINESTRING(0 2,40 2)")),
              (3, 1, G("LINESTRING(100 0,350 0)")),        # 250 m: já é erro de comprimento, sem aviso do método
              (4, 2, G("LINESTRING(0 12,60 12)")),         # 60 m de outro circuito, a 10 m: nada
              (5, 2, G("LINESTRING(100 13,130 13)")),      # mesmo circuito, a 4 m (canteiro): nada
              (6, 2, G("LINESTRING(100 17,130 17)"))]
    rel = slu._Relatorio()
    slu._checa_linhas_do_metodo(rel, poligonos, linhas, VM.parametros(None))
    achados = sorted((i["regra"], i["fid"]) for i in rel.itens)
    check(achados == [("linha_dupla", 1), ("linha_metodo", 1)], f"linha de 85 m e linha dupla: {achados}")
    msgs = {i["regra"]: i["mensagem"] for i in rel.itens}
    check("2 partes iguais de 42.5 m" in msgs.get("linha_metodo", "") and "Linhas 1 e 2 do circuito 1"
          in msgs.get("linha_dupla", ""), f"mensagens: {msgs}")
    rel = slu._Relatorio()
    slu._checa_linhas_do_metodo(rel, poligonos, linhas, VM.parametros({"linha_max_m": 90}))
    check([i["regra"] for i in rel.itens] == ["linha_dupla"], "linha_max_m vem dos valores do edital")


if __name__ == "__main__":
    test_nomes_do_anexo()
    test_codigos()
    test_frequencia_e_trimestre()
    test_recodificar_por_ra()
    test_sobreposicao_dia_noite()
    test_buraco_de_outro_turno()
    test_furos_e_vaos()
    test_km_da_sarjeta()
    test_ruas_cortadas_e_partes_soltas()
    test_linhas_do_metodo()
    tmp = tempfile.mkdtemp(prefix="qgis_ia_slu_")
    try:
        test_varricao_ponta_a_ponta(tmp)
        test_coleta_e_demanda(tmp)
        test_roteiro_2026_sem_misto(tmp)
        test_atualizar_dias(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("OK" if not FALHAS else f"{len(FALHAS)} FALHA(S)")
    sys.exit(1 if FALHAS else 0)
