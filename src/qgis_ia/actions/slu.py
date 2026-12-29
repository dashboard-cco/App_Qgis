# -*- coding: utf-8 -*-
"""
Actions: Planos de Serviço do SLU-DF (Edital Pregão 90005/2026, Anexo G).

Cria os arquivos exigidos (File Geodatabase .gdb, tabela .xlsx, texto .docx),
confere um .gdb contra as regras do Anexo G e preenche os campos calculáveis.

Usa só GDAL/OGR (osgeo), openpyxl e a biblioteca padrão. Nada aqui importa o
QGIS no topo do módulo, então dá para testar fora do QGIS. A única parte que
usa o QGIS (carregar camadas no projeto) importa sob demanda.
"""
import datetime as _dt
import os
import re
import shutil
import unicodedata
import zipfile
from xml.sax.saxutils import escape as _xml

from osgeo import gdal, ogr, osr

try:
    from .. import edital_slu as E
    from .. import varricao_manual as VM
except ImportError:  # execução fora do pacote (testes)
    import edital_slu as E
    import varricao_manual as VM


_GEOM = {"Point": ogr.wkbPoint, "MultiLineString": ogr.wkbMultiLineString,
         "MultiPolygon": ogr.wkbMultiPolygon}
MAX_ITENS_RETORNO = 200
TOL = 0.01  # tolerância geométrica, em metros
# tolerância (cluster) da topologia do órgão: "Must Be Inside" é medido com ela. Com 1 cm
# passavam pontas de rota de 1 mm a 1 cm fora do polígono, que a topologia do ArcMap acusa
TOL_TOPOLOGIA = 0.001


def _exc():
    """Liga exceções do GDAL só dentro do bloco (não mexe no resto do QGIS)."""
    return gdal.ExceptionMgr(useExceptions=True)


def _srs():
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(E.EPSG)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return srs


def _servico_lote_de_gdb(gdb_path, servico=None, lote=None):
    """Deduz serviço e lote do nome do arquivo (ex.: CC01.gdb -> P1, 1)."""
    base = os.path.splitext(os.path.basename(os.path.normpath(gdb_path)))[0].upper()
    m = re.match(r"^([A-Z]{2})0?([123])", base)
    if servico is None:
        if not m or m.group(1) not in E.SIGLA_PARA_SERVICO:
            raise ValueError(f"Não deu para deduzir o serviço pelo nome '{base}'. "
                             "Informe 'servico' (P1..P12) e 'lote'.")
        servico = E.SIGLA_PARA_SERVICO[m.group(1)]
    if lote is None:
        if not m:
            raise ValueError("Informe 'lote' (1, 2 ou 3).")
        lote = int(m.group(2))
    return E.normaliza_servico(servico), E.normaliza_lote(lote)


# =============================================================== criar .gdb
def slu_criar_gdb(servico, lote, pasta_saida, sobrescrever=False, carregar=True,
                  limite_df=None, turnos=None, numero_equipes=None, geometrias=None):
    """Cria o File Geodatabase vazio no padrão do Anexo G (camadas, campos,
    apelidos, domínios e SIRGAS 2000 / UTM 23S).

    Para serviços sob demanda (P3, P4, P7, P8, P10, P11, P12), se 'limite_df'
    (arquivo vetorial com o limite do DF) for informado, já grava 1 polígono por
    turno, com lote, código, nome, dias (seg-sáb) e endereçamento preenchidos.

    'geometrias' (poligono, linha, ponto): cria só as camadas dessas geometrias; sem ela,
    todas as do Anexo G.
    """
    servico, lote = E.normaliza_servico(servico), E.normaliza_lote(lote)
    camadas = _camadas_escolhidas(servico, lote, geometrias)
    if not camadas:
        raise ValueError(f"{servico} ({E.SERVICOS[servico]['nome']}) não exige .gdb "
                         "(item 3.2 do Anexo G). Gere só o .docx e o .xlsx.")
    codigo = E.lote_codigo(servico, lote)
    os.makedirs(pasta_saida, exist_ok=True)
    path = os.path.join(pasta_saida, f"{codigo}.gdb")
    if os.path.exists(path):
        if not sobrescrever:
            raise FileExistsError(f"Já existe: {path}. Use sobrescrever=true para recriar.")
        shutil.rmtree(path)

    with _exc():
        drv = ogr.GetDriverByName("OpenFileGDB")
        ds = drv.CreateDataSource(path)
        for nome, (desc, tipo, valores) in E.dominios(servico, lote).items():
            if tipo == "int":
                dom = ogr.CreateCodedFieldDomain(nome, desc, ogr.OFTInteger, ogr.OFSTInt16,
                                                 {str(k): v for k, v in valores.items()})
            else:
                dom = ogr.CreateCodedFieldDomain(nome, desc, ogr.OFTString, ogr.OFSTNone,
                                                 {str(k): v for k, v in valores.items()})
            ds.AddFieldDomain(dom)

        srs = _srs()
        for cam in camadas:
            lyr = ds.CreateLayer(cam["nome"], srs, _GEOM[cam["geometria"]],
                                 options=["GEOMETRY_NAME=Shape"])
            for c in cam["campos"]:
                lyr.CreateField(_field_defn(c))

        inseridos = 0
        if limite_df and E.SERVICOS[servico]["grupo"] == "demanda" and \
                any(c["nome"] == "lm_area_circuito_planejado" for c in camadas):
            inseridos = _inserir_poligonos_demanda(ds, servico, lote, limite_df,
                                                   turnos or ["Diurno"], numero_equipes)
        ds = None

    if carregar:
        _carregar_no_projeto(path, [c["nome"] for c in camadas], grupo=codigo)
    return {"success": True, "gdb": path, "servico": servico, "lote": codigo,
            "camadas": [{"nome": c["nome"], "geometria": c["geometria"],
                         "campos": [f["nome"] for f in c["campos"]]} for c in camadas],
            "poligonos_inseridos": inseridos}


GEOMETRIAS = {"poligono": "MultiPolygon", "linha": "MultiLineString", "ponto": "Point"}


def _camadas_escolhidas(servico, lote, geometrias=None):
    camadas = E.esquema(servico, lote)
    if geometrias is None:
        return camadas
    tipos = {GEOMETRIAS[g] for g in geometrias}
    return [c for c in camadas if c["geometria"] in tipos
            or c["geometria"] not in GEOMETRIAS.values()]


def _field_defn(c):
    tipo = c["tipo"]
    if tipo == "str":
        fd = ogr.FieldDefn(c["nome"], ogr.OFTString)
        fd.SetWidth(c["tamanho"] or 255)
    elif tipo == "int16":
        fd = ogr.FieldDefn(c["nome"], ogr.OFTInteger)
        fd.SetSubType(ogr.OFSTInt16)
    elif tipo == "int":
        fd = ogr.FieldDefn(c["nome"], ogr.OFTInteger)
    elif tipo == "real":
        fd = ogr.FieldDefn(c["nome"], ogr.OFTReal)
    elif tipo == "datetime":
        fd = ogr.FieldDefn(c["nome"], ogr.OFTDateTime)
    else:
        raise ValueError(tipo)
    if c.get("apelido"):
        fd.SetAlternativeName(c["apelido"])
    if c.get("dominio"):
        fd.SetDomainName(c["dominio"])
    return fd


def _inserir_poligonos_demanda(ds, servico, lote, limite_df, turnos, numero_equipes):
    src = gdal.OpenEx(limite_df, gdal.OF_VECTOR)
    if src is None:
        raise ValueError(f"Não abri o limite do DF: {limite_df}")
    sl = src.GetLayer(0)
    uniao = None
    for f in sl:
        g = f.GetGeometryRef()
        if g is None:
            continue
        g = g.Clone()
        uniao = g if uniao is None else uniao.Union(g)
    if uniao is None:
        raise ValueError("O arquivo de limite do DF não tem geometrias.")
    s_srs = sl.GetSpatialRef()
    if s_srs is not None:
        s_srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        uniao.TransformTo(_srs())
    uniao = ogr.ForceToMultiPolygon(uniao)

    lyr = ds.GetLayerByName("lm_area_circuito_planejado")
    dias = [1, 1, 1, 1, 1, 1, 0]  # diário = segunda a sábado (Tabela 3)
    n = 0
    for turno in turnos:
        turno = str(turno).strip().capitalize()
        cod = E.codigo_circuito_demanda(servico, lote, turno)
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(uniao)
        f.SetField("lote", E.lote_codigo(servico, lote))
        f.SetField("codigo_circuito", cod)
        f.SetField("nome_circuito", E.nome_circuito(servico, cod, dias, 0, lote=lote))
        f.SetField("enderecamento", f"Lote {lote:02d}")
        for campo, v in zip(E.DIAS_CAMPOS, dias):
            f.SetField(campo, v)
        f.SetField("frequencia", E.frequencia_texto(dias))
        f.SetField("id_tipo_servico", E.SERVICOS[servico]["codigo"])
        f.SetField("ciclo", 0)
        f.SetField("flag_semana", 0)
        f.SetField("turno", turno)
        if numero_equipes is not None:
            f.SetField("numero_equipes", int(numero_equipes))
        lyr.CreateFeature(f)
        n += 1
    return n


def _carregar_no_projeto(gdb_path, nomes, grupo=None):
    """Adiciona as camadas do .gdb ao projeto aberto (só dentro do QGIS)."""
    try:
        from qgis.core import QgsProject, QgsVectorLayer
    except ImportError:
        return []
    proj = QgsProject.instance()
    root = proj.layerTreeRoot()
    node = root.findGroup(grupo) if grupo else None
    if grupo and node is None:
        node = root.insertGroup(0, grupo)
    carregadas = []
    for nome in nomes:
        lyr = QgsVectorLayer(f"{gdb_path}|layername={nome}", nome, "ogr")
        if lyr.isValid():
            proj.addMapLayer(lyr, node is None)
            if node is not None:
                node.addLayer(lyr)
            carregadas.append(nome)
    return carregadas


# ============================================================ leitura .gdb
class _Gdb:
    """Leitura simplificada de um .gdb: camadas e campos sem diferenciar maiúsculas."""

    def __init__(self, path, update=False):
        flags = gdal.OF_VECTOR | (gdal.OF_UPDATE if update else 0)
        self.ds = gdal.OpenEx(path, flags)
        if self.ds is None:
            raise ValueError(f"Não consegui abrir o .gdb: {path}")
        self.camadas = {}
        for i in range(self.ds.GetLayerCount()):
            lyr = self.ds.GetLayerByIndex(i)
            self.camadas[lyr.GetName().lower()] = lyr

    def layer(self, nome):
        return self.camadas.get(nome.lower())

    @staticmethod
    def campos(lyr):
        d = lyr.GetLayerDefn()
        return {d.GetFieldDefn(i).GetName().lower(): d.GetFieldDefn(i).GetName()
                for i in range(d.GetFieldCount())}


def _val(f, campos, nome):
    real = campos.get(nome.lower())
    if real is None:
        return None
    idx = f.GetFieldIndex(real)
    if not f.IsFieldSetAndNotNull(idx):
        return None
    v = f.GetField(idx)
    return v.strip() if isinstance(v, str) else v


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", str(s or ""))
                if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).strip().lower()


def _ponto_ref(g):
    if g is None or g.IsEmpty():
        return None, None
    try:
        p = g.PointOnSurface() if g.GetDimension() == 2 else None
    except Exception:
        p = None
    if p is None or p.IsEmpty():
        if g.GetGeometryType() in (ogr.wkbPoint, ogr.wkbPoint25D):
            p = g
        else:
            env = g.GetEnvelope()
            return (env[0] + env[1]) / 2, (env[2] + env[3]) / 2
    return round(p.GetX(), 3), round(p.GetY(), 3)


# ================================================================ validar
class _Relatorio:
    def __init__(self):
        self.itens = []

    def add(self, nivel, regra, msg, camada="", fid=None, codigo=None, geom=None):
        x, y = _ponto_ref(geom) if geom is not None else (None, None)
        self.itens.append({"nivel": nivel, "regra": regra, "camada": camada, "fid": fid,
                           "codigo_circuito": codigo, "mensagem": msg, "x": x, "y": y})

    def erro(self, *a, **k):
        self.add("erro", *a, **k)

    def aviso(self, *a, **k):
        self.add("aviso", *a, **k)


def _camada_quantificacao(gdb):
    """(camada, nome) da polilinha de quantificação: o nome do Roteiro 2026 ou o antigo."""
    for nome in E.CAMADAS_QUANTIFICACAO:
        lyr = gdb.layer(nome)
        if lyr is not None:
            return lyr, nome
    return None, E.CAMADA_QUANTIFICACAO


def slu_validar_gdb(gdb_path, servico=None, lote=None, topologia_linhas=True,
                    relatorio_xlsx=None, carregar_erros=False, roteiro_2026=True,
                    regras_varricao=True, parametros=None):
    """Confere o .gdb contra o Roteiro de elaboração dos planos (antigo Anexo G): esquema,
    CRS, atributos (códigos, nomes, frequência, ciclo/semana, domínios) e regras
    topológicas. roteiro_2026: regras do Roteiro do Pregão 90005/2026 (sem circuito
    misto). regras_varricao: na Varrição Manual (P5), também as regras do método 5x2
    (varricao_manual.py; teto, fechamento das equipes, circuito espalhado, ponto perto da
    borda), como avisos, e o resumo em 'varricao_5x2'. parametros: os valores do edital
    para essas regras ({nome: valor}, ver varricao_manual.PARAMETROS; o que faltar fica com
    o padrão do método). Devolve um resumo e os primeiros problemas; o relatório completo
    vai para 'relatorio_xlsx'."""
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)
    grupo = E.SERVICOS[servico]["grupo"]
    lote_cod = E.lote_codigo(servico, lote)
    rel = _Relatorio()
    t0 = _dt.datetime.now()

    gdb = _Gdb(gdb_path)
    esperado = E.esquema(servico, lote)

    # ------------------------------------------------ esquema e CRS
    for cam in esperado:
        lyr = gdb.layer(cam["nome"])
        if lyr is None and cam["nome"] == E.CAMADA_QUANTIFICACAO:
            lyr, antigo = _camada_quantificacao(gdb)
            if lyr is not None:
                rel.aviso("esquema", f"Camada de quantificação com o nome antigo '{antigo}': "
                          f"o Roteiro 2026 chama de '{E.CAMADA_QUANTIFICACAO}'", antigo)
                cam = dict(cam, nome=antigo)
        if lyr is None:
            rel.erro("esquema", f"Camada obrigatória ausente: {cam['nome']}", cam["nome"])
            continue
        campos = _Gdb.campos(lyr)
        for c in cam["campos"]:
            if c["nome"].lower() not in campos:
                nivel = "aviso" if c["nome"] in ("ciclo", "flag_semana", "turno") else "erro"
                rel.add(nivel, "esquema", f"Campo ausente: {c['nome']}", cam["nome"])
        if lyr.GetName() != cam["nome"]:
            rel.aviso("esquema", f"Nome da camada '{lyr.GetName()}' difere do padrão "
                      f"'{cam['nome']}' (maiúsculas/minúsculas)", cam["nome"])
        srs = lyr.GetSpatialRef()
        if srs is None or not srs.IsSame(_srs()):
            code = srs.GetAuthorityCode(None) if srs is not None else None
            if str(code) != str(E.EPSG):
                rel.erro("crs", f"CRS deve ser SIRGAS 2000 / UTM 23S (EPSG:{E.EPSG}); "
                         f"encontrado: {srs.GetName() if srs else 'nenhum'}", cam["nome"])

    # ------------------------------------------------ polígonos
    lpol = gdb.layer("lm_area_circuito_planejado")
    poligonos = {}   # codigo -> {"geom", "ra", "tipo_servico", "fid"}
    if lpol is not None:
        cp = _Gdb.campos(lpol)
        vistos = {}
        lpol.ResetReading()
        for f in lpol:
            fid, g = f.GetFID(), f.GetGeometryRef()
            g = g.Clone() if g is not None else None
            cod = _int(_val(f, cp, "codigo_circuito"))
            ctx = dict(camada="lm_area_circuito_planejado", fid=fid, codigo=cod, geom=g)
            _checa_lote(rel, _val(f, cp, "lote"), lote_cod, ctx)
            ts = _int(_val(f, cp, "id_tipo_servico"))
            for m in E.valida_codigo_circuito(servico, lote, cod, ts):
                rel.erro("codigo_circuito", m, **ctx)
            if cod is not None:
                if cod in vistos:
                    rel.erro("codigo_circuito", f"Código Circuito {cod} duplicado "
                             f"(também no FID {vistos[cod]})", **ctx)
                vistos[cod] = fid
            ra = _int(_val(f, cp, "codigo_ra"))
            _checa_ra(rel, ra, grupo, lote, ctx)
            if g is None or g.IsEmpty():
                rel.erro("geometria", "Polígono sem geometria", **ctx)
            elif not g.IsValid():
                rel.erro("geometria", "Polígono com geometria inválida", **ctx)
            dias = [_int(_val(f, cp, d)) for d in E.DIAS_CAMPOS]
            for d, v in zip(E.DIAS_NOMES, dias):
                if v not in (0, 1):
                    rel.erro("dias", f"Campo {d} deve ser 0 ou 1 (está {v})", **ctx)
            ciclo = _int(_val(f, cp, "ciclo"))
            semana = _int(_val(f, cp, "flag_semana"))
            if semana is None:
                semana = _int(_val(f, cp, "semana_execucao"))
            _checa_ciclo(rel, ciclo, semana, "ciclo" in cp, ctx)
            freq = _val(f, cp, "frequencia")
            esperado_freq = E.frequencia_texto(dias)
            if not freq:
                rel.erro("frequencia", "Frequência vazia", **ctx)
            elif _norm(freq) != _norm(esperado_freq):
                rel.aviso("frequencia", f"Frequência '{freq}' não confere com os dias "
                          f"marcados (esperado '{esperado_freq}')", **ctx)
            nome = _val(f, cp, "nome_circuito")
            if cod is not None:
                ok, info = E.valida_nome_circuito(servico, nome, cod, dias, ciclo or 0, ra, lote)
                if not ok:
                    rel.erro("nome_circuito", f"Nome '{nome}': {info}", **ctx)
            for campo, rot in (("horario_inicio", "Horário de Início"),
                               ("horario_termino", "Horário de Término")):
                if _val(f, cp, campo) is None:
                    rel.erro("horario", f"{rot} vazio", **ctx)
            _checa_tipo_servico(rel, servico, ts, ctx)
            if roteiro_2026 and ts in E.TIPOS_MISTOS:
                rel.erro("circuito_misto", f"Circuito misto (tipo {ts}) não é aceito pelo Roteiro "
                         "2026 (item 2.4.3): separar em um circuito porta a porta e outro "
                         "ponto a ponto", **ctx)
            eq = _int(_val(f, cp, "id_tipo_equipamento"))
            if eq is None:
                rel.erro("equipamento", "Tipo de Equipamento vazio", **ctx)
            elif eq not in E.EQUIPAMENTOS:
                rel.erro("equipamento", f"Tipo de Equipamento {eq} fora da Tabela 4", **ctx)
            elif grupo in E.EQUIPAMENTOS_POR_GRUPO and eq not in E.EQUIPAMENTOS_POR_GRUPO[grupo]:
                rel.aviso("equipamento", f"Equipamento {eq} ({E.EQUIPAMENTOS[eq]}) incomum para "
                          f"{E.SERVICOS[servico]['nome']}", **ctx)
            end = _val(f, cp, "enderecamento")
            _checa_enderecamento(rel, end, grupo, ts, lote, ctx)
            if grupo == "varricao":
                _checa_texto_endereco(rel, end, "Endereçamento", ctx)
            if not _val(f, cp, "local_destinacao") and grupo != "demanda":
                rel.aviso("destinacao", "Local de Destinação vazio", **ctx)
            if grupo == "coleta" and not _val(f, cp, "local_pesagem"):
                rel.aviso("pesagem", "Local de Pesagem vazio", **ctx)
            turno = _val(f, cp, "turno")
            if turno is not None and turno not in E.TURNOS:
                rel.erro("turno", f"Turno '{turno}' deve ser 'Diurno' ou 'Noturno'", **ctx)
            if grupo == "demanda":
                if cod is not None and len(str(cod)) == 5 and turno in E.TURNOS:
                    t = "01" if turno == "Diurno" else "02"
                    if str(cod)[3:] != t:
                        rel.erro("codigo_circuito", f"Código {cod} indica turno "
                                 f"{str(cod)[3:]} mas o campo Turno é {turno}", **ctx)
                neq = _int(_val(f, cp, "numero_equipes"))
                if not neq or neq <= 0:
                    rel.erro("numero_equipes", "Número de Equipes vazio ou zero", **ctx)
            if cod is not None and g is not None and not g.IsEmpty():
                if cod in poligonos:
                    poligonos[cod]["geom"] = poligonos[cod]["geom"].Union(g)
                else:
                    poligonos[cod] = {"geom": g, "ra": ra, "tipo_servico": ts, "fid": fid,
                                      "dias": dias, "turno": turno}
        _checa_sobreposicao_poligonos(rel, poligonos)
        _checa_buraco_de_outro_turno(rel, poligonos)
        if grupo == "varricao":
            _checa_furos_e_vaos(rel, poligonos)

    # ------------------------------------------------ linhas
    precisa_linha = _circuitos_que_precisam(poligonos, grupo, "linha")
    linhas_por_circ = {}
    linhas_com_fid = []                                # (fid, circuito, linha), para as regras do método
    llin = gdb.layer("st_circuito_planejado")
    if llin is not None and grupo != "demanda":
        cl = _Gdb.campos(llin)
        lmin, lmax = (50, 130) if grupo == "coleta" else (50, 200)
        geoms = []
        varre = []                                     # rota que varre (sem a via de passagem), para as ruas cortadas
        llin.ResetReading()
        for f in llin:
            fid, g = f.GetFID(), f.GetGeometryRef()
            g = g.Clone() if g is not None else None
            cod = _int(_val(f, cl, "codigo_circuito"))
            ctx = dict(camada="st_circuito_planejado", fid=fid, codigo=cod, geom=g)
            _checa_lote(rel, _val(f, cl, "lote"), lote_cod, ctx)
            _checa_filho(rel, cod, _int(_val(f, cl, "codigo_ra")), poligonos, ctx)
            desl = _int(_val(f, cl, "deslocamento"))
            if desl not in (0, 1):
                rel.erro("deslocamento", f"Deslocamento deve ser 0 (via de coleta/varrição) ou "
                         f"1 (via de passagem); está {desl}", **ctx)
            if g is None or g.IsEmpty():
                rel.erro("geometria", "Linha sem geometria", **ctx)
                continue
            if g.GetGeometryCount() > 1 and ogr.GT_Flatten(g.GetGeometryType()) == \
                    ogr.wkbMultiLineString:
                rel.erro("single_part", f"Linha multipart ({g.GetGeometryCount()} partes): "
                         "Must Be Single Part", **ctx)
            comp = g.Length()
            if comp > lmax + TOL:
                rel.erro("comprimento", f"Linha com {comp:.1f} m (máx. {lmax} m)", **ctx)
            elif comp < lmin - TOL:
                rel.aviso("comprimento", f"Linha com {comp:.1f} m (mín. {lmin} m; aceito só em "
                          "rotatórias e cruzamentos)", **ctx)
            if not g.IsSimple():
                rel.aviso("self_intersect", "Linha cruza a si mesma (Must Not Self-Intersect; "
                          "exceção só em tesourinhas/viadutos)", **ctx)
            if cod in poligonos and not _dentro(g, poligonos[cod]):
                rel.erro("linha_dentro_poligono", "Linha fora do polígono do seu circuito "
                         "(Must Be Inside)", **ctx)
            if cod is not None:
                linhas_por_circ.setdefault(cod, []).append(g)
                linhas_com_fid.append((fid, cod, g))
                if desl == 0:
                    varre.append((cod, g))
            geoms.append((fid, cod, g))
        if topologia_linhas:
            _checa_topologia_linhas(rel, geoms)
        if grupo == "varricao":
            _checa_ruas_cortadas(rel, varre)
            _checa_partes_soltas(rel, poligonos, linhas_por_circ)
    for cod in sorted(precisa_linha - set(linhas_por_circ)):
        rel.erro("circuito_sem_linha", f"Circuito {cod} não tem linhas de rota",
                 "st_circuito_planejado", codigo=cod, geom=poligonos[cod]["geom"])
    if roteiro_2026 and grupo == "coleta":
        for cod in sorted(linhas_por_circ):
            if cod in poligonos and poligonos[cod]["tipo_servico"] in (5, 6):
                rel.erro("linha_ponto_a_ponto", f"Circuito ponto a ponto {cod} com polilinhas: o "
                         "Roteiro 2026 (item 4.2.1.3) não admite linhas no ponto a ponto",
                         "st_circuito_planejado", codigo=cod, geom=poligonos[cod]["geom"])

    # ------------------------------------------------ pontos início/fim
    lpt = gdb.layer("st_circuito_inicio_fim")
    precisa_ponto = _circuitos_que_precisam(poligonos, grupo, "ponto", roteiro_2026)
    tipos_por_circ = {}
    pontos_por_circ = {}     # para conferir, no ponto a ponto, se caem sobre um contêiner
    if lpt is not None and grupo != "demanda":
        cpt = _Gdb.campos(lpt)
        lpt.ResetReading()
        for f in lpt:
            fid, g = f.GetFID(), f.GetGeometryRef()
            g = g.Clone() if g is not None else None
            cod = _int(_val(f, cpt, "codigo_circuito"))
            ctx = dict(camada="st_circuito_inicio_fim", fid=fid, codigo=cod, geom=g)
            _checa_lote(rel, _val(f, cpt, "lote"), lote_cod, ctx)
            _checa_filho(rel, cod, _int(_val(f, cpt, "codigo_ra")), poligonos, ctx)
            tipo = _int(_val(f, cpt, "tipo"))
            if tipo not in (0, 1):
                rel.erro("tipo_ponto", f"Tipo deve ser 1 (início) ou 0 (fim); está {tipo}", **ctx)
            elif cod is not None:
                tipos_por_circ.setdefault(cod, []).append(tipo)
            turno = _val(f, cpt, "turno")
            if turno not in E.TURNOS:
                rel.erro("turno", f"Turno '{turno}' deve ser 'Diurno' ou 'Noturno'", **ctx)
            if _val(f, cpt, "horario") is None:
                rel.erro("horario", "Horário vazio", **ctx)
            if not _val(f, cpt, "endereco"):
                rel.aviso("endereco", "Endereço Início/Fim vazio", **ctx)
            elif grupo == "varricao":
                _checa_texto_endereco(rel, _val(f, cpt, "endereco"), "Endereço Início/Fim", ctx)
            if g is None or g.IsEmpty():
                rel.erro("geometria", "Ponto sem geometria", **ctx)
                continue
            if cod is not None:
                pontos_por_circ.setdefault(cod, []).append((fid, g))
            if cod in poligonos and not poligonos[cod]["geom"].Contains(g):
                rel.erro("ponto_dentro_poligono", "Ponto fora do polígono do seu circuito "
                         "(Must Be Properly Inside)", **ctx)
            linhas = linhas_por_circ.get(cod)
            if linhas and min(g.Distance(lg) for lg in linhas) > TOL:
                rel.erro("ponto_sobre_linha", "Ponto não está sobre uma linha do circuito "
                         "(Point Must Be Covered By Line)", **ctx)
    for cod in sorted(precisa_ponto):
        tipos = tipos_por_circ.get(cod, [])
        if tipos.count(1) != 1 or tipos.count(0) != 1:
            rel.erro("inicio_fim", f"Circuito {cod} deve ter 1 ponto de início e 1 de fim "
                     f"(tem {tipos.count(1)} início e {tipos.count(0)} fim)",
                     "st_circuito_inicio_fim", codigo=cod, geom=poligonos[cod]["geom"])

    # ------------------------------------------------ contêineres (coleta)
    if grupo == "coleta":
        lct = gdb.layer("st_conteiner")
        com_conteiner = set()
        conts_por_circ = {}
        if lct is not None:
            cc = _Gdb.campos(lct)
            vistos = {}
            lct.ResetReading()
            for f in lct:
                fid, g = f.GetFID(), f.GetGeometryRef()
                g = g.Clone() if g is not None else None
                cod = _int(_val(f, cc, "codigo_circuito"))
                ctx = dict(camada="st_conteiner", fid=fid, codigo=cod, geom=g)
                _checa_lote(rel, _val(f, cc, "lote"), lote_cod, ctx)
                _checa_filho(rel, cod, _int(_val(f, cc, "codigo_ra")), poligonos, ctx)
                ce = _int(_val(f, cc, "codigo_conteiner"))
                if ce is None:
                    rel.erro("codigo_conteiner", "Código do Equipamento vazio", **ctx)
                elif (ce, cod) in vistos:
                    rel.aviso("codigo_conteiner", f"Contêiner {ce} repetido no circuito {cod}",
                              **ctx)
                vistos[(ce, cod)] = fid
                if cod in poligonos:
                    com_conteiner.add(cod)
                    if g is not None:
                        conts_por_circ.setdefault(cod, []).append(g)
                    ts = _int(str(cod)[1]) if len(str(cod)) == 6 else None
                    if ts in (0, 1):
                        rel.erro("conteiner_circuito", f"Contêiner ligado ao circuito {cod}, que "
                                 "é porta a porta (deve ser ponto a ponto ou misto)", **ctx)
                    if g is not None and not poligonos[cod]["geom"].Contains(g):
                        rel.erro("ponto_dentro_poligono", "Contêiner fora do polígono do seu "
                                 "circuito (Must Be Properly Inside)", **ctx)
        for cod in sorted(_circuitos_que_precisam(poligonos, grupo, "conteiner") - com_conteiner):
            rel.erro("circuito_sem_conteiner", f"Circuito ponto a ponto/misto {cod} sem "
                     "contêineres", "st_conteiner", codigo=cod, geom=poligonos[cod]["geom"])
        if roteiro_2026:
            # item 4.2.1.1: no ponto a ponto, início e fim no 1º e no último contêiner
            for cod, pts_c in sorted(pontos_por_circ.items()):
                if cod not in poligonos or poligonos[cod]["tipo_servico"] not in (5, 6):
                    continue
                cts = conts_por_circ.get(cod, [])
                for fid, g in pts_c:
                    if cts and min(g.Distance(c) for c in cts) > TOL:
                        rel.erro("inicio_fim_conteiner", "Ponto de início/fim do circuito ponto a "
                                 "ponto fora de um contêiner (Roteiro 2026, item 4.2.1.1)",
                                 "st_circuito_inicio_fim", fid=fid, codigo=cod, geom=g)

    # ------------------------------------------------ quantificação (varrição)
    km_q = {}      # sarjeta por circuito (regras da varrição manual)
    if grupo == "varricao":
        lq, nome_q = _camada_quantificacao(gdb)
        qtd = {}
        sarjetas = []
        km_campo = []      # (fid, código, extensao_sarjeta, geometria): o km acompanha o desenho
        if lq is not None:
            cq = _Gdb.campos(lq)
            lq.ResetReading()
            for f in lq:
                fid, g = f.GetFID(), f.GetGeometryRef()
                g = g.Clone() if g is not None else None
                cod = _int(_val(f, cq, "codigo_circuito"))
                if g is not None and cod is not None:
                    sarjetas.append((fid, cod, g))
                ctx = dict(camada=nome_q, fid=fid, codigo=cod, geom=g)
                _checa_lote(rel, _val(f, cq, "lote"), lote_cod, ctx)
                _checa_filho(rel, cod, _int(_val(f, cq, "codigo_ra")), poligonos, ctx)
                qtd[cod] = qtd.get(cod, 0) + 1
                ext = _val(f, cq, "extensao_sarjeta")
                if ext is None or ext <= 0:
                    rel.erro("extensao_sarjeta", "Extensão de Sarjeta vazia ou zero", **ctx)
                else:
                    km_q[cod] = km_q.get(cod, 0.0) + float(ext)
                    if g is not None and cod is not None:
                        km_campo.append((fid, cod, float(ext), g))
            srs = lq.GetSpatialRef()
            if srs is not None and srs.IsProjected():
                _checa_km_da_sarjeta(rel, km_campo, nome_q, metros=srs.GetLinearUnits())
        for cod in poligonos:
            n = qtd.get(cod, 0)
            if n != 1:
                rel.erro("quantificacao", f"Circuito {cod} deve ter exatamente 1 Linha de "
                         f"Quantificação (tem {n})", nome_q, codigo=cod,
                         geom=poligonos[cod]["geom"])
        _checa_sarjeta_dupla(rel, sarjetas, poligonos, nome_q)

    # ------------------------------------------------ regras da varrição manual (5x2)
    resumo_5x2 = None
    if servico == "P5" and regras_varricao and poligonos:
        resumo_5x2 = _regras_varricao_manual(rel, poligonos, km_q, pontos_por_circ,
                                             linhas_por_circ, parametros, linhas_com_fid)

    gdb = None
    erros = [i for i in rel.itens if i["nivel"] == "erro"]
    avisos = [i for i in rel.itens if i["nivel"] == "aviso"]
    por_regra = {}
    for i in rel.itens:
        k = f"{i['nivel']}:{i['regra']}"
        por_regra[k] = por_regra.get(k, 0) + 1
    out = {
        "gdb": gdb_path, "servico": servico, "lote": lote_cod,
        "circuitos": len(poligonos), "erros": len(erros), "avisos": len(avisos),
        "aprovado_sem_erros": not erros,
        "por_regra": dict(sorted(por_regra.items(), key=lambda kv: -kv[1])),
        "itens": rel.itens[:MAX_ITENS_RETORNO],
        "itens_omitidos": max(0, len(rel.itens) - MAX_ITENS_RETORNO),
        "segundos": round((_dt.datetime.now() - t0).total_seconds(), 1),
        "observacao": "Regra 'Must Not Have Dangles' não é conferida: o Anexo G admite "
                      "exceções (ruas sem saída, limite entre circuitos) que só o "
                      "técnico consegue marcar.",
    }
    if resumo_5x2:
        out["varricao_5x2"] = resumo_5x2
    if relatorio_xlsx:
        out["relatorio_xlsx"] = _salvar_relatorio(rel.itens, out, relatorio_xlsx)
    if carregar_erros:
        out["camada_erros"] = _camada_erros(rel.itens, os.path.basename(gdb_path))
    return out


def _checa_linhas_do_metodo(rel, poligonos, linhas, par):
    """Linhas da rota pelo método (16/12/2026): no máximo `linha_max_m` (o órgão aceita até 200 m;
    acima disso já é erro `comprimento`), e linha dupla (14/12/2026): duas linhas do MESMO
    circuito lado a lado na mesma rua (varricao_manual.linha_dupla), que viram uma só.
    linhas = [(fid, circuito, linha OGR)]."""
    lin = "st_circuito_planejado"
    maximo = par["linha_max_m"]
    por_circ = {}
    for fid, cod, g in linhas or ():
        if cod not in poligonos or g is None or g.IsEmpty():
            continue
        comp = g.Length()
        if maximo + TOL < comp <= 200 + TOL:
            n, parte = VM.partes_iguais(comp, maximo)
            rel.aviso("linha_metodo", f"Linha com {comp:.1f} m: o método divide em {n} partes iguais "
                      f"de {parte:.1f} m (máx. {VM.texto_valor('linha_max_m', maximo)} m)", lin,
                      fid=fid, codigo=cod, geom=g)
        for p in VM.partes(g):
            pts = p.GetPoints() or []
            if len(pts) >= 2:
                x0, x1, y0, y1 = p.GetEnvelope()
                por_circ.setdefault(cod, []).append((x0, x1, y0, y1, fid, p, pts))
    dist = VM.LINHA_DUPLA["distancia_m"]
    for cod, L in sorted(por_circ.items()):
        L.sort(key=lambda t: t[0])
        for i, (ax0, ax1, ay0, ay1, fa, ga, pa) in enumerate(L):
            for bx0, bx1, by0, by1, fb, gb, pb in L[i + 1:]:
                if bx0 > ax1 + dist:
                    break
                if fb == fa or by0 > ay1 + dist or by1 < ay0 - dist:
                    continue
                d = VM.linha_dupla(pa, pb)
                if d:
                    rel.aviso("linha_dupla", f"Linhas {fa} e {fb} do circuito {cod} lado a lado na mesma "
                              f"rua ({d['lado_a_lado_m']:.0f} m, a {d['separacao_m']:.1f} m uma da outra): "
                              "deixar uma só, interligada", lin, fid=fa, codigo=cod, geom=ga)


def _regras_varricao_manual(rel, poligonos, km_q, pontos_por_circ, linhas_por_circ,
                            parametros=None, linhas_com_fid=None):
    """Regras do método da varrição manual em 5x2 (varricao_manual.py e
    docs/regras-varricao-manual.md), com os valores do edital (parametros; o que faltar fica
    com o padrão do método). Tudo como aviso: são regras da contratada, não do Roteiro do
    órgão. O circuito espalhado é medido nas linhas da rota. Devolve o resumo do fechamento
    das equipes."""
    pol = "lm_area_circuito_planejado"
    problemas = []
    par = VM.parametros(parametros, problemas)
    for m in problemas + VM.conferir_parametros(par):
        rel.aviso("parametros", m)
    fator = VM.unidade_km(km_q.values())
    circs = [{"codigo": cod, "ra": p.get("ra"), "turno": p.get("turno"),
              "dias": p.get("dias") or (), "km": km_q.get(cod, 0.0) * fator}
             for cod, p in poligonos.items()]
    r = VM.fechar(circs, grupos_folga=VM.GRUPOS_FOLGA_DF, par=par)
    for a in r["acima"]:
        p = poligonos[a["codigo"]]
        rel.aviso("teto_varredor", f"Circuito {a['codigo']} com {a['km_varredor']:.2f} km de "
                  f"sarjeta por varredor (teto {r['teto']:.2f})", pol, fid=p["fid"],
                  codigo=a["codigo"], geom=p["geom"])
    for c in r["fora"]:
        p = poligonos[c["codigo"]]
        rel.aviso("frequencia_metodo", f"Circuito {c['codigo']} varre no sábado, e a varrição "
                  "escolhida é de segunda a sexta" if c.get("sabado") else
                  f"Circuito {c['codigo']} com {c['dias']} dias de segunda "
                  "a sábado: o método 5x2 fecha só D1, A3, A2 e A1", pol, fid=p["fid"],
                  codigo=c["codigo"], geom=p["geom"])
    for m in r["avisos"]:
        if "acima do teto" not in m:          # o teto já saiu circuito por circuito
            rel.aviso("fechamento_5x2", m, pol)
    lim = VM.limites_espalhado(par)
    for cod, linhas in linhas_por_circ.items():
        p = poligonos.get(cod)
        if p is None:
            continue
        try:
            e = VM.espalhado([x for g in linhas for x in VM.partes(g)],
                             encosta=par["encosta_m"], lim=lim)
        except Exception:   # geometria que o OGR não mede não impede a conferência
            continue
        if e["motivos"]:
            rel.aviso("circuito_espalhado", f"Circuito {cod}: " + "; ".join(e["motivos"]), pol,
                      fid=p["fid"], codigo=cod, geom=p["geom"])
    for cod, pts in pontos_por_circ.items():
        p = poligonos.get(cod)
        if p is None:
            continue
        for fid, g in pts:
            if p["geom"].Contains(g):
                d = VM.distancia_borda(g, p["geom"])
                if d < par["ponto_borda_m"]:
                    rel.aviso("ponto_borda", f"Ponto a {d:.2f} m da borda do polígono (mínimo "
                              f"{VM.texto_valor('ponto_borda_m', par['ponto_borda_m'])} m)",
                              "st_circuito_inicio_fim", fid=fid, codigo=cod, geom=g)
    _checa_linhas_do_metodo(rel, poligonos, linhas_com_fid, par)
    return {"circuitos": r["n"], "media_km_varredor": r["media"],
            "meta_km_varredor": par["media_alvo_km_varredor"], "teto_km_varredor": r["teto"],
            "acima_do_teto": len(r["acima"]),
            "tamanho_medio": VM.tamanho_medio_texto(km=r["tamanho_medio"]),
            "tamanho_medio_regra": par["tamanho_medio"],
            "turnos": r["turnos"], "por_ra": r["linhas"], "so_domingo": len(r["domingo"]),
            "parametros": par, "parametros_ajustados": VM.ajustados(par)}


def _checa_lote(rel, valor, esperado, ctx):
    if valor is None:
        rel.erro("lote", f"Lote vazio (deve ser '{esperado}')", **ctx)
    elif valor != esperado:
        rel.erro("lote", f"Lote '{valor}' deve ser '{esperado}' (maiúsculas)", **ctx)


def _checa_ra(rel, ra, grupo, lote, ctx):
    if grupo == "demanda":
        if ra is not None:
            rel.erro("codigo_ra", "Serviço sob demanda: Código RA deve ficar nulo", **ctx)
        return
    if ra is None:
        rel.erro("codigo_ra", "Código RA vazio", **ctx)
    elif not (E.RA_MIN <= ra <= E.RA_MAX):
        rel.erro("codigo_ra", f"Código RA {ra} fora do intervalo 1-35", **ctx)
    elif any(ra in s for s in E.RA_POR_LOTE.values()) and ra not in E.RA_POR_LOTE[lote]:
        rel.aviso("codigo_ra", f"RA {ra} ({E.RA[ra]}) não pertence ao Lote {lote} "
                  "(Quadro 01 do edital)", **ctx)


def _checa_ciclo(rel, ciclo, semana, tem_campo, ctx):
    if not tem_campo:
        return
    if ciclo not in (0, 1, 2):
        rel.erro("ciclo", f"Ciclo deve ser 0, 1 ou 2; está {ciclo}", **ctx)
        return
    validos = {0: {0}, 1: {1, 2}, 2: {1, 2, 3, 4}}[ciclo]
    if semana not in validos:
        rel.erro("semana", f"Ciclo {ciclo} ({E.CICLO[ciclo]}) exige Semana em "
                 f"{sorted(validos)}; está {semana}", **ctx)


def _checa_tipo_servico(rel, servico, ts, ctx):
    info = E.SERVICOS[servico]
    if ts is None:
        rel.erro("tipo_servico", "Tipo de Serviço vazio", **ctx)
    elif info["grupo"] == "coleta" and ts not in info["tipos_servico"]:
        rel.erro("tipo_servico", f"Tipo de Serviço {ts} inválido para {info['nome']} "
                 f"({'/'.join(map(str, info['tipos_servico']))})", **ctx)
    elif info["grupo"] != "coleta" and ts != info["codigo"]:
        rel.erro("tipo_servico", f"Tipo de Serviço deve ser {info['codigo']}; está {ts}", **ctx)


def _checa_enderecamento(rel, end, grupo, ts, lote, ctx):
    if not end:
        rel.erro("enderecamento", "Endereçamento vazio", **ctx)
        return
    if grupo == "demanda":
        if end != f"Lote {lote:02d}":
            rel.aviso("enderecamento", f"Endereçamento deve ser 'Lote {lote:02d}'", **ctx)
    elif ts in (5, 6):
        if not re.fullmatch(r"[\d\s,;]+", end):
            rel.aviso("enderecamento", "Circuito ponto a ponto: o endereçamento deve ser a "
                      "lista dos códigos dos contêineres, em ordem de coleta", **ctx)
    elif ts in (8, 9):
        if "coleta porta a porta" not in end.lower() or "&" not in end:
            rel.aviso("enderecamento", "Circuito misto: use 'Coleta porta a porta - "
                      "<endereços> & Coleta Contêineres - <códigos>'", **ctx)


def _checa_texto_endereco(rel, texto, campo, ctx):
    """Defeito de forma no texto do endereço (varricao_manual.problemas_texto_endereco): espaço repetido ou sobrando,
    crase no lugar do apóstrofo, nome cortado com * e o mesmo número com e sem zero."""
    achou = VM.problemas_texto_endereco(texto)
    if achou:
        rel.aviso("texto_endereco", f"{campo}: {'; '.join(achou)}", **ctx)


def _checa_filho(rel, cod, ra, poligonos, ctx):
    if cod is None:
        rel.erro("codigo_circuito", "Código Circuito vazio", **ctx)
    elif cod not in poligonos:
        rel.erro("codigo_circuito", f"Circuito {cod} não existe na camada de polígonos", **ctx)
    elif ra is None:
        rel.erro("codigo_ra", "Código RA vazio", **ctx)
    elif poligonos[cod]["ra"] is not None and ra != poligonos[cod]["ra"]:
        rel.aviso("codigo_ra", f"Código RA {ra} difere do polígono do circuito "
                  f"({poligonos[cod]['ra']})", **ctx)


def _circuitos_que_precisam(poligonos, grupo, oque, roteiro_2026=False):
    """Quais circuitos exigem linhas / pontos início-fim / contêineres. No Roteiro 2026 o
    ponto a ponto também tem início e fim (no 1º e no último contêiner, item 4.2.1.1)."""
    out = set()
    for cod, p in poligonos.items():
        s = str(cod)
        if grupo == "varricao" and oque in ("linha", "ponto"):
            out.add(cod)
        elif grupo == "coleta" and len(s) == 6:
            ts = int(s[1])
            if oque in ("linha", "ponto") and ts in (0, 1, 8, 9):
                out.add(cod)
            if oque == "ponto" and roteiro_2026 and ts in (5, 6):
                out.add(cod)
            if oque == "conteiner" and ts in (5, 6, 8, 9):
                out.add(cod)
    return out


def _dentro(g, pol):
    buf = pol.get("buf")
    if buf is None:
        buf = pol["buf"] = pol["geom"].Buffer(TOL_TOPOLOGIA)
    return buf.Contains(g)


def _checa_km_da_sarjeta(rel, sarjetas, camada, metros=1.0, tol=VM.KM_DESENHO_TOL_M):
    """O km da sarjeta no campo (extensao_sarjeta) acompanha o desenho: diferença de mais de 1 m é aviso
    (varricao_manual.km_fora_do_desenho). Ex.: meio-fio passado à mão no ArcMap, com o km de antes no campo. A unidade
    do campo (km ou m) sai da mediana (unidade_km); `metros` = metros por unidade do sistema de coordenadas, que tem
    de ser projetado. sarjetas = [(fid, código, extensão no campo, geometria)]."""
    fator = VM.unidade_km([e for _, _, e, _ in sarjetas])
    for fid, cod, ext, g in sarjetas:
        comp = g.Length() * metros
        d = VM.km_fora_do_desenho(ext, comp, fator, tol)
        if d is None:
            continue
        km = lambda v: f"{v:.3f} km".replace(".", ",")
        dif = f"{abs(d):.1f} m".replace(".", ",")
        rel.aviso("km_sarjeta_desenho", f"Circuito {cod}: a extensão da sarjeta no campo ({km(ext * fator)}) não bate "
                  f"com o desenho ({km(comp / 1000.0)}; diferença de {dif}). O km e o km/mês acompanham o desenho: "
                  "recalcular", camada, fid, cod, g)


def _checa_sarjeta_dupla(rel, sarjetas, poligonos, camada, minimo=0.05, perto=0.001):
    """A mesma sarjeta em dois circuitos do mesmo turno conta o km duas vezes: erro (é a regra
    Must Not Overlap da quantificação). Entre o diurno e o noturno, e com circuito só de
    domingo, a repetição é do desenho e não entra. A sarjeta repetida fica com o circuito de
    maior frequência."""
    def semana(cod):
        d = (poligonos.get(cod) or {}).get("dias") or []
        return sum(1 for v in d[:6] if v)
    itens = [(fid, cod, g, g.GetEnvelope()) for fid, cod, g in sarjetas
             if not g.IsEmpty() and cod in poligonos and semana(cod) > 0]
    for i, (fa, ca, ga, ea) in enumerate(itens):
        faixa = None
        for fb, cb, gb, eb in itens[i + 1:]:
            if ca == cb or poligonos[ca].get("turno") != poligonos[cb].get("turno"):
                continue
            if not _envelopes_cruzam(ea, eb) or not ga.Intersects(gb):
                continue
            if faixa is None:
                faixa = ga.Buffer(perto, 2)
            inter = gb.Intersection(faixa)
            if inter is None or inter.IsEmpty() or inter.GetDimension() < 1:
                continue
            # só conta pedaço contínuo com mais de 5 cm: onde as sarjetas só se cruzam ou se
            # encostam na ponta, a faixa de 1 mm pega milímetros e não é repetição
            partes = [inter] if inter.GetGeometryCount() == 0 else                 [inter.GetGeometryRef(k) for k in range(inter.GetGeometryCount())]
            m = sum(x.Length() for x in partes if x.Length() > minimo)
            if m > minimo:
                if semana(ca) != semana(cb):
                    quem = f"Fica com o de maior frequência ({ca if semana(ca) > semana(cb) else cb})"
                else:
                    quem = "Têm a mesma frequência: fica com o circuito em cujo polígono está"
                rel.erro("sarjeta_dois_circuitos", f"{m:.1f} m de sarjeta estão nos circuitos {ca} e "
                         f"{cb}, do mesmo turno: o km conta duas vezes. {quem}", camada, fb, cb, inter)


def _envelopes_cruzam(a, b):
    return not (a[1] < b[0] or b[1] < a[0] or a[3] < b[2] or b[3] < a[2])


def _area_poligonal(g):
    """Área só das partes de polígono. O OGR devolve área também para linha fechada (o resultado da interseção de
    dois polígonos que só se tocam na borda de um buraco), o que acusava sobreposição que não existe."""
    if g is None or g.IsEmpty():
        return 0.0
    t = ogr.GT_Flatten(g.GetGeometryType())
    if t in (ogr.wkbPolygon, ogr.wkbMultiPolygon):
        return g.GetArea()
    if t == ogr.wkbGeometryCollection:
        return sum(_area_poligonal(g.GetGeometryRef(k)) for k in range(g.GetGeometryCount()))
    return 0.0


def _checa_sobreposicao_poligonos(rel, poligonos):
    itens = [(cod, p["geom"], p["geom"].GetEnvelope(), p["fid"]) for cod, p in poligonos.items()]
    for i in range(len(itens)):
        ci, gi, ei, fi = itens[i]
        for j in range(i + 1, len(itens)):
            cj, gj, ej, _ = itens[j]
            if not _envelopes_cruzam(ei, ej) or not gi.Intersects(gj):
                continue
            inter = gi.Intersection(gj)
            area = _area_poligonal(inter)
            if area > 1.0:
                ti, tj = poligonos[ci].get("turno"), poligonos[cj].get("turno")
                if ti and tj and ti != tj:
                    # área varrida duas vezes ao dia (de dia e de noite): o polígono da noite é igual
                    # ao do dia, um sobre o outro. Não é erro; fica registrado à parte.
                    rel.aviso("poligono_dia_noite", f"Polígonos dos circuitos {ci} ({ti}) e {cj} "
                              f"({tj}) se sobrepõem em {area:.0f} m²: área varrida de dia e de "
                              "noite (confira se a área é a mesma nos dois turnos)",
                              "lm_area_circuito_planejado", fi, ci, inter)
                    continue
                rel.aviso("poligono_overlap", f"Polígonos dos circuitos {ci} e {cj} se sobrepõem "
                          f"em {area:.0f} m² (Must Not Overlap; exceção se a área é atendida "
                          "por dois circuitos)", "lm_area_circuito_planejado", fi, ci, inter)


def _turno_do_poligono(p):
    """Turno do circuito nas regras de polígono: o circuito só de domingo é um turno à parte."""
    dias = p.get("dias") or []
    if len(dias) == 7 and dias[6] == 1 and not any(dias[:6]):
        return "Domingo"
    return p.get("turno")


def _buracos(g):
    """Os buracos (anéis de dentro) de um polígono ou multipolígono OGR, cada um como polígono."""
    multi = g.GetGeometryName() == "MULTIPOLYGON"
    for k in range(g.GetGeometryCount() if multi else 1):
        parte = g.GetGeometryRef(k) if multi else g
        if parte is None:
            continue
        for a in range(1, parte.GetGeometryCount()):        # anel 0 = borda de fora; os outros são buracos
            b = ogr.Geometry(ogr.wkbPolygon)
            b.AddGeometry(parte.GetGeometryRef(a).Clone())
            yield b


def _txt_area(a):
    if a < 1e-4:
        return f"{a * 1e6:.0f} mm²"
    if a < 0.01:
        return f"{a * 1e4:.1f} cm²".replace(".", ",")
    return f"{a:.2f} m²".replace(".", ",")


def _txt_largura(m):
    return f"{m * 1000:.1f} mm".replace(".", ",") if m < 0.01 else f"{m * 100:.0f} cm"


def _checa_furos_e_vaos(rel, poligonos, area_max=VM.FURO_AREA_M2, largura_max=VM.FURO_LARGURA_M,
                        vao_min=VM.VAO_MIN_M, fio=VM.FURO_FIO_M, perto=0.001, cobre=0.99, minimo_outro=0.5):
    """Lugar sem polígono de nenhum circuito do turno, pequeno (menos de 1 m²) ou estreito (largura média = 2 × área ÷
    perímetro, abaixo de 20 cm), achado nos buracos da união dos polígonos de cada turno (varricao_manual.fecha_furo):
      - furo_vazio: cercado por um polígono só. Sobra de acerto de divisa (cruzamento refeito, grade do banco). O de
        menos de 1 mm de largura nunca é ilha e sempre entra no polígono; o maior pode ser ilha (canteiro) e só entra
        se o plano de antes tinha polígono ali;
      - vao_entre_vizinhos: entre dois ou mais polígonos do turno, com 2 mm de largura ou mais. Vai para o vizinho
        com mais divisa com ele, se o plano de antes cobria o lugar. Abaixo de 2 mm não se vê e fica dentro da
        tolerância do ArcGIS (1 mm): fica.
    O furo de 0,5 m² ou mais coberto pelo outro turno já sai como 'buraco_outro_turno'. O circuito só de domingo é um
    turno à parte. A divisa de cada polígono com o buraco é medida numa faixa de `perto` m em volta dele."""
    por_turno = {}
    for cod, p in poligonos.items():
        g = p["geom"]
        por_turno.setdefault(_turno_do_poligono(p), []).append((cod, g, g.GetEnvelope()))
    outros_turnos = [(cod, p["geom"], p["geom"].GetEnvelope(), _turno_do_poligono(p)) for cod, p in poligonos.items()]
    for t, lista in por_turno.items():
        nome_t = t or "sem turno"
        col = ogr.Geometry(ogr.wkbMultiPolygon)
        for _, g, _ in lista:
            if g.GetGeometryName() == "MULTIPOLYGON":
                for k in range(g.GetGeometryCount()):
                    col.AddGeometry(g.GetGeometryRef(k))
            else:
                col.AddGeometry(g)
        try:
            uniao = col.UnionCascaded()
        except Exception:  # noqa: BLE001 - geometria inválida: a conferência segue sem esta regra
            uniao = None
        if uniao is None:
            rel.aviso("vao_entre_vizinhos", f"Não deu para juntar os polígonos do turno {nome_t} e procurar furos e "
                      "vãos: confira a geometria", "lm_area_circuito_planejado")
            continue
        for b in _buracos(uniao):
            area = b.GetArea()
            larg = VM.largura_media(area, b.GetGeometryRef(0).Length())
            if area >= area_max and larg >= largura_max:
                continue                                   # miolo de quarteirão, ilha, canteiro
            faixa = b.Buffer(perto)
            ef = faixa.GetEnvelope()
            divisa = {}                                    # circuito -> metros de divisa com o buraco
            for cod, g, e in lista:
                if _envelopes_cruzam(ef, e) and faixa.Intersects(g):
                    a = _area_poligonal(faixa.Intersection(g))
                    if a > 0:
                        divisa[cod] = a / perto
            if not divisa:
                continue
            dono = max(divisa, key=divisa.get)
            fid = poligonos[dono].get("fid")
            if len(divisa) == 1:
                if area >= minimo_outro and t and t != "Domingo":
                    eb, outro = b.GetEnvelope(), 0.0
                    for cj, gj, ej, tj in outros_turnos:
                        if tj and tj != t and tj != "Domingo" and _envelopes_cruzam(eb, ej) and b.Intersects(gj):
                            outro += _area_poligonal(b.Intersection(gj))
                    if outro >= cobre * area:
                        continue                           # já sai como buraco_outro_turno
                txt = ("sobra de acerto, não é ilha: entra no polígono" if larg < fio else
                       "se não for ilha e o plano de antes tinha polígono ali, entra no polígono")
                rel.aviso("furo_vazio", f"Polígono do circuito {dono} ({nome_t}) tem um furo vazio de "
                          f"{_txt_area(area)}, com {_txt_largura(larg)} de largura média: {txt}",
                          "lm_area_circuito_planejado", fid, dono, b)
            elif larg >= vao_min:
                outros = ", ".join(str(c) for c in sorted(divisa, key=divisa.get, reverse=True) if c != dono)
                rel.aviso("vao_entre_vizinhos", f"Vão de {_txt_area(area)}, com {_txt_largura(larg)} de largura "
                          f"média, sem polígono entre os circuitos {dono} e {outros} ({nome_t}): se o plano de antes "
                          f"cobria o lugar, entra no {dono}, que tem mais divisa com ele",
                          "lm_area_circuito_planejado", fid, dono, b)


def _partes_xy(g):
    """Coordenadas (x, y) de cada parte de uma linha OGR (a curva vira segmentos)."""
    if g is None or g.IsEmpty():
        return []
    if g.HasCurveGeometry():
        g = g.GetLinearGeometry()
    partes = [g.GetGeometryRef(k) for k in range(g.GetGeometryCount())] if g.GetGeometryCount() else [g]
    return [[(p[0], p[1]) for p in (parte.GetPoints() or [])] for parte in partes if parte is not None]


def _comprimento(g):
    """Comprimento só das partes de linha (a interseção de uma linha com um polígono pode trazer pontos soltos)."""
    if g is None or g.IsEmpty():
        return 0.0
    t = ogr.GT_Flatten(g.GetGeometryType())
    if t in (ogr.wkbLineString, ogr.wkbLinearRing):
        return g.Length()
    if t in (ogr.wkbMultiLineString, ogr.wkbGeometryCollection):
        return sum(_comprimento(g.GetGeometryRef(k)) for k in range(g.GetGeometryCount()))
    return 0.0


def _caixa(e):
    x0, x1, y0, y1 = e
    return ogr.CreateGeometryFromWkt(f"POLYGON(({x0} {y0},{x1} {y0},{x1} {y1},{x0} {y1},{x0} {y0}))")


def _checa_ruas_cortadas(rel, linhas):
    """Rua que segue reta por um nó de 2 ou 3 ruas e troca de circuito nele (varricao_manual.ruas_cortadas): o
    meio-fio do lado reto troca de circuito sem esquina. A troca de circuito fica num nó em que as ruas fazem esquina.
    linhas = [(circuito, geometria)], só a rota que varre (a via de passagem fica de fora)."""
    xy = [(c, cs) for c, g in linhas for cs in _partes_xy(g)]
    for x, y, a, b, graus in VM.ruas_cortadas(xy):
        p = ogr.Geometry(ogr.wkbPoint)
        p.AddPoint_2D(x, y)
        rel.aviso("rua_cortada_no_no", f"A rua segue reta pelo nó ({graus:.0f} graus) e troca do circuito {a} para o "
                  f"{b}: o meio-fio do lado reto troca de circuito sem esquina. A troca fica num nó em que as ruas "
                  "fazem esquina: passar o trecho até a próxima esquina para um dos dois",
                  "st_circuito_planejado", None, a, p)


def _checa_partes_soltas(rel, poligonos, linhas_por_circ, area_max=VM.PARTE_SOLTA_M2, perto=0.01):
    """Parte do polígono de um circuito pequena (menos de 50 m²), separada do resto e sem rota dele (nenhuma linha a
    até `perto` m): ninguém a varre. Vai para o vizinho com mais divisa, se ele tem metade da borda dela ou mais
    (varricao_manual.vizinho_da_parte_solta). Divisa = a borda da parte a até `perto` m do vizinho do MESMO turno
    (14/12/2026: a parte não vai para um circuito do outro turno; o circuito só de domingo é um turno à parte)."""
    todos = [(cod, p["geom"], p["geom"].GetEnvelope(), _turno_do_poligono(p)) for cod, p in poligonos.items()]
    for cod, p in sorted(poligonos.items()):
        g = p["geom"]
        if g.GetGeometryName() != "MULTIPOLYGON" or g.GetGeometryCount() < 2:
            continue
        linhas = [(ln, ln.GetEnvelope()) for ln in linhas_por_circ.get(cod, [])]
        for k in range(g.GetGeometryCount()):
            parte = g.GetGeometryRef(k)
            area = parte.GetArea()
            if area >= area_max:
                continue
            e = parte.GetEnvelope()
            ep = (e[0] - 2 * perto, e[1] + 2 * perto, e[2] - 2 * perto, e[3] + 2 * perto)
            if any(_envelopes_cruzam(ep, el) and parte.Distance(ln) <= perto for ln, el in linhas):
                continue
            borda = ogr.ForceToLineString(parte.GetGeometryRef(0).Clone())
            perimetro = borda.Length()
            caixa = _caixa(ep)
            divisas = {}
            turno = _turno_do_poligono(p)
            for c2, g2, e2, t2 in todos:
                if c2 != cod and t2 == turno and _envelopes_cruzam(ep, e2):
                    perto2 = g2.Intersection(caixa)
                    d = _comprimento(borda.Intersection(perto2.Buffer(perto))) if not perto2.IsEmpty() else 0.0
                    if d > 0:
                        divisas[c2] = d
            viz = VM.vizinho_da_parte_solta(area, False, divisas, perimetro)
            if viz is not None:
                txt = (f"vai para o {viz}, que tem mais divisa com ela ({divisas[viz]:.2f} m de "
                       f"{perimetro:.2f} m de borda)").replace(".", ",")
            else:
                txt = "nenhum vizinho tem metade da borda dela: olhar se é para apagar ou passar"
            rel.aviso("parte_solta_sem_rota", f"Polígono do circuito {cod} tem uma parte separada de "
                      f"{_txt_area(area)}, sem rota do circuito (ninguém a varre): {txt}",
                      "lm_area_circuito_planejado", p.get("fid"), cod, parte)


def _checa_buraco_de_outro_turno(rel, poligonos, cobre=0.99, minimo=0.5):
    """Buraco dentro do polígono de um circuito que está todo coberto pelo polígono de um circuito do outro turno:
    sobra da regra antiga de não sobrepor dia e noite. O polígono de cada turno cobre a rua dele inteira (o miolo de
    quarteirão, sem polígono de ninguém, não é acusado). O circuito só de domingo é um turno à parte."""
    itens = [(cod, p["geom"], p["geom"].GetEnvelope(), _turno_do_poligono(p)) for cod, p in poligonos.items()]
    for ci, gi, ei, ti in itens:
        if not ti:
            continue
        for k in range(max(1, gi.GetGeometryCount()) if gi.GetGeometryName() == "MULTIPOLYGON" else 1):
            parte = gi.GetGeometryRef(k) if gi.GetGeometryName() == "MULTIPOLYGON" else gi
            if parte is None:
                continue
            for a in range(1, parte.GetGeometryCount()):        # anel 0 = borda de fora; os outros são buracos
                buraco = ogr.Geometry(ogr.wkbPolygon)
                buraco.AddGeometry(parte.GetGeometryRef(a).Clone())
                area = buraco.GetArea()
                if area < minimo:
                    continue
                eb = buraco.GetEnvelope()
                coberto = 0.0
                for cj, gj, ej, tj in itens:
                    if (cj == ci or not tj or tj == ti or "Domingo" in (ti, tj) or not _envelopes_cruzam(eb, ej)
                            or not buraco.Intersects(gj)):
                        continue
                    inter = buraco.Intersection(gj)
                    coberto += _area_poligonal(inter)
                if coberto >= cobre * area:
                    rel.aviso("buraco_outro_turno", f"Polígono do circuito {ci} ({ti}) tem um buraco de "
                              f"{area:.0f} m² coberto só pelo polígono do outro turno: o polígono de cada "
                              "turno cobre a rua dele inteira", "lm_area_circuito_planejado",
                              poligonos[ci].get("fid"), ci, buraco)


def _extremos(g):
    pts = []
    for k in range(max(1, g.GetGeometryCount())):
        part = g.GetGeometryRef(k) if g.GetGeometryCount() else g
        n = part.GetPointCount()
        if n:
            pts.append(part.GetPoint_2D(0))
            pts.append(part.GetPoint_2D(n - 1))
    return pts


def _checa_topologia_linhas(rel, geoms, celula=250.0):
    """Must Not Overlap e Must Not Intersect entre linhas, com grade espacial."""
    grade = {}
    envs = {}
    for idx, (fid, cod, g) in enumerate(geoms):
        e = g.GetEnvelope()
        envs[idx] = e
        for cx in range(int(e[0] // celula), int(e[1] // celula) + 1):
            for cy in range(int(e[2] // celula), int(e[3] // celula) + 1):
                grade.setdefault((cx, cy), []).append(idx)
    testados = set()
    for membros in grade.values():
        for a_i in range(len(membros)):
            ia = membros[a_i]
            for ib in membros[a_i + 1:]:
                par = (ia, ib) if ia < ib else (ib, ia)
                if par in testados:
                    continue
                testados.add(par)
                if not _envelopes_cruzam(envs[ia], envs[ib]):
                    continue
                fa, ca, ga = geoms[ia]
                fb, cb, gb = geoms[ib]
                if not ga.Intersects(gb):
                    continue
                inter = ga.Intersection(gb)
                if inter is None or inter.IsEmpty():
                    continue
                if inter.GetDimension() >= 1 and inter.Length() > TOL:
                    if ca == cb:
                        rel.erro("linha_overlap", f"Linhas FID {fa} e {fb} do mesmo circuito se "
                                 f"sobrepõem em {inter.Length():.1f} m (Must Not Overlap)",
                                 "st_circuito_planejado", fa, ca, inter)
                    else:
                        rel.aviso("linha_overlap_circuitos", f"Linha FID {fa} (circuito {ca}) "
                                  f"sobrepõe a FID {fb} (circuito {cb}) em "
                                  f"{inter.Length():.1f} m (Must Not Overlap; confira se é a "
                                  "mesma via em circuitos distintos)",
                                  "st_circuito_planejado", fa, ca, inter)
                    continue
                pts =[inter] if inter.GetGeometryCount() == 0 else \
                    [inter.GetGeometryRef(k) for k in range(inter.GetGeometryCount())]
                for p in pts:
                    if p.GetPointCount() == 0:
                        continue
                    x, y = p.GetX(), p.GetY()
                    ea = any(abs(x - px) <= TOL and abs(y - py) <= TOL for px, py in _extremos(ga))
                    eb = any(abs(x - px) <= TOL and abs(y - py) <= TOL for px, py in _extremos(gb))
                    if not (ea and eb):
                        rel.aviso("linha_intersect", f"Linhas FID {fa} e {fb} se cruzam sem "
                                  "quebra no cruzamento (Must Not Intersect; exceção em "
                                  "tesourinhas/viadutos)", "st_circuito_planejado", fa, ca, p)
                        break


def _salvar_relatorio(itens, resumo, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumo"
    for k in ("gdb", "servico", "lote", "circuitos", "erros", "avisos", "aprovado_sem_erros"):
        ws.append([k, str(resumo[k])])
    ws.append([])
    ws.append(["Regra", "Ocorrências"])
    for k, v in resumo["por_regra"].items():
        ws.append([k, v])
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 60
    w2 = wb.create_sheet("Problemas")
    cab = ["nivel", "regra", "camada", "fid", "codigo_circuito", "mensagem", "x", "y"]
    w2.append(cab)
    for c in w2[1]:
        c.font = Font(bold=True)
    verm = PatternFill("solid", fgColor="F8D7DA")
    amar = PatternFill("solid", fgColor="FFF3CD")
    for i in itens:
        w2.append([i[k] for k in cab])
        fill = verm if i["nivel"] == "erro" else amar
        w2.cell(w2.max_row, 1).fill = fill
    w2.auto_filter.ref = w2.dimensions
    w2.freeze_panes = "A2"
    for col, w in zip("ABCDEFGH", (8, 22, 28, 8, 16, 90, 14, 14)):
        w2.column_dimensions[col].width = w
    if resumo.get("varricao_5x2"):
        _aba_fechamento_5x2(wb, resumo["varricao_5x2"], Font)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    wb.save(path)
    return path


def _aba_fechamento_5x2(wb, v, Font):
    """Aba do relatório com o fechamento das equipes da varrição manual em 5x2."""
    ws = wb.create_sheet("Fechamento 5x2")
    ws.append(["Fechamento das equipes da varrição manual em 5x2 "
               "(regras em docs/regras-varricao-manual.md do App_Qgis)"])
    ws.append(["Média geral, km de sarjeta por varredor", v["media_km_varredor"]])
    ws.append(["Meta de referência / teto", f"{v['meta_km_varredor']:.2f} / "
               f"{v['teto_km_varredor']:.2f}"])
    ws.append(["Circuitos acima do teto", v["acima_do_teto"]])
    ws.append(["Texto do mapa A4", v["tamanho_medio"]])
    ws.append([])
    cab = ["Turno", "Circuitos", "Equipes de 6 dias", "Duplas de 5 dias", "Folguistas" if (v.get("parametros") or {}).get(
               "dias_varricao_semana") != 5 else "Equipes extras (avulsos)",
           "Duplas na 5x2", "Duplas na 6x1 (mesmos dias)", "Média km/varredor"]
    ws.append(cab)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for t, x in v["turnos"].items():
        ws.append([t, x["circuitos"], x["equipes_6dias"], x["duplas_5dias"], x["folguistas"],
                   x["duplas"], x["duplas_6x1"], x["media"]])
    ws.append([])
    cab = ["RA", "Turno", "Grupo de folga", "Circuitos", "D1", "A3", "A2", "A1",
           "Equipes de 6 dias", "Duplas de 5 dias", "Avulsos A3", "Avulsos A2", "Avulsos A1",
           "Média km/varredor", "Maior km/varredor"]
    ws.append(cab)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for x in v["por_ra"]:
        ws.append([x["ra"], x["turno"], x["grupo"], x["circuitos"], x["D1"], x["A3"], x["A2"],
                   x["A1"], x["equipes_6dias"], x["duplas_5dias"], x["avulsos_a3"],
                   x["avulsos_a2"], x["avulsos_a1"], x["media"], x["maior"]])
    par = v.get("parametros")
    if par:
        ws.append([])
        ws.append(["Parâmetros usados (valores do edital; o que o edital não diz fica com o "
                   "padrão do método)"])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        cab = ["Parâmetro", "Valor", "Unidade", "Origem", "Nome"]
        ws.append(cab)
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
        aj = v.get("parametros_ajustados") or {}
        for p in VM.PARAMETROS:
            if p["nome"] in par:
                ws.append([p["rotulo"], VM.texto_valor(p["nome"], par[p["nome"]]),
                           p["unidade"], "edital" if p["nome"] in aj else "padrão do método",
                           p["nome"]])
    ws.column_dimensions["A"].width = 44
    for col in "BCDEFGHIJKLMNO":
        ws.column_dimensions[col].width = 14


def _camada_erros(itens, nome_base):
    try:
        from qgis.core import QgsProject, QgsVectorLayer, QgsFeature, QgsGeometry, QgsPointXY
    except ImportError:
        return None
    lyr = QgsVectorLayer(f"Point?crs=EPSG:{E.EPSG}&field=nivel:string(10)&field=regra:string(40)"
                         "&field=camada:string(40)&field=fid:integer&field=codigo_circuito:integer"
                         "&field=mensagem:string(255)", f"Problemas {nome_base}", "memory")
    feats = []
    for i in itens:
        if i["x"] is None:
            continue
        f = QgsFeature(lyr.fields())
        f.setAttributes([i["nivel"], i["regra"], i["camada"], i["fid"], i["codigo_circuito"],
                         i["mensagem"][:255]])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(i["x"], i["y"])))
        feats.append(f)
    lyr.dataProvider().addFeatures(feats)
    lyr.updateExtents()
    QgsProject.instance().addMapLayer(lyr)
    return lyr.name()


# ============================================================== preencher
def slu_preencher_atributos(gdb_path, servico=None, lote=None, sobrescrever=False, backup=True):
    """Preenche os campos que o Anexo G define por regra: lote, frequência e nome
    do circuito (a partir dos dias e do ciclo), tipo de serviço (do código), semana
    padrão, código RA das linhas/pontos (do polígono), turno com inicial maiúscula,
    extensão da sarjeta (comprimento da linha de quantificação) e endereçamento dos
    serviços sob demanda. Com sobrescrever=false só preenche campos vazios."""
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)
    grupo = E.SERVICOS[servico]["grupo"]
    lote_cod = E.lote_codigo(servico, lote)
    copia = None
    if backup:
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.normpath(gdb_path)
        copia = base[:-4] + f"_backup_{stamp}.gdb" if base.lower().endswith(".gdb") \
            else base + f"_backup_{stamp}"
        shutil.copytree(base, copia)

    alterados = {}
    pendencias = []
    with _exc():
        gdb = _Gdb(gdb_path, update=True)

        def grava(lyr, f, campos, nome, valor):
            real = campos.get(nome.lower())
            if real is None:
                return False
            atual = _val(f, campos, nome)
            if atual == valor or (atual not in (None, "") and not sobrescrever):
                return False
            if valor is None:
                f.SetFieldNull(real)
            else:
                f.SetField(real, valor)
            return True

        ra_por_circ = {}
        lpol = gdb.layer("lm_area_circuito_planejado")
        if lpol is not None:
            cp = _Gdb.campos(lpol)
            n = 0
            lpol.ResetReading()
            feats = list(lpol)
            for f in feats:
                mud = False
                cod = _int(_val(f, cp, "codigo_circuito"))
                mud |= _forca(f, cp, "lote", lote_cod)
                dias = [_int(_val(f, cp, d)) for d in E.DIAS_CAMPOS]
                if any(d is not None for d in dias):
                    for campo, v in zip(E.DIAS_CAMPOS, dias):
                        if v is None:
                            mud |= grava(lpol, f, cp, campo, 0)
                    dias = [d or 0 for d in dias]
                ciclo = _int(_val(f, cp, "ciclo"))
                if ciclo is None and "ciclo" in cp:
                    mud |= grava(lpol, f, cp, "ciclo", 0)
                    ciclo = 0
                if ciclo == 0 and _val(f, cp, "flag_semana") is None:
                    mud |= grava(lpol, f, cp, "flag_semana", 0)
                if any(dias):
                    mud |= grava(lpol, f, cp, "frequencia", E.frequencia_texto(dias))
                if cod is not None and _val(f, cp, "id_tipo_servico") is None:
                    ts = E.tipo_servico_do_codigo(servico, cod)
                    if ts is not None:
                        mud |= grava(lpol, f, cp, "id_tipo_servico", ts)
                ra = _int(_val(f, cp, "codigo_ra"))
                if grupo == "demanda":
                    mud |= _forca(f, cp, "codigo_ra", None)
                    mud |= grava(lpol, f, cp, "enderecamento", f"Lote {lote:02d}")
                    turno = _val(f, cp, "turno")
                    if turno:
                        mud |= _forca(f, cp, "turno", turno.capitalize())
                ra_por_circ[cod] = ra
                if cod is not None and any(dias):
                    nome_atual = _val(f, cp, "nome_circuito")
                    try:
                        if grupo == "demanda":
                            novo = E.nome_circuito(servico, cod, dias, ciclo or 0, lote=lote)
                        elif ra == 1:
                            m = re.match(r"^(Asa (Norte|Sul))\b", nome_atual or "")
                            novo = E.nome_circuito(servico, cod, dias, ciclo or 0,
                                                   nome_ra=m.group(1)) if m else None
                            if novo is None:
                                pendencias.append(f"Circuito {cod} (Plano Piloto): escreva "
                                                  "'Asa Norte' ou 'Asa Sul' no início do nome")
                        elif ra is not None:
                            novo = E.nome_circuito(servico, cod, dias, ciclo or 0, codigo_ra=ra)
                        else:
                            novo = None
                            pendencias.append(f"Circuito {cod}: sem Código RA, nome não gerado")
                    except ValueError as e:
                        novo = None
                        pendencias.append(f"Circuito {cod}: {e}")
                    if novo:
                        mud |= grava(lpol, f, cp, "nome_circuito", novo)
                if mud:
                    lpol.SetFeature(f)
                    n += 1
            alterados["lm_area_circuito_planejado"] = n

        for nome in ("st_circuito_inicio_fim", "st_circuito_planejado", "st_conteiner") \
                + E.CAMADAS_QUANTIFICACAO:
            lyr = gdb.layer(nome)
            if lyr is None:
                continue
            c = _Gdb.campos(lyr)
            n = 0
            lyr.ResetReading()
            feats = list(lyr)
            for f in feats:
                mud = _forca(f, c, "lote", lote_cod)
                cod = _int(_val(f, c, "codigo_circuito"))
                if cod in ra_por_circ and ra_por_circ[cod] is not None:
                    mud |= grava(lyr, f, c, "codigo_ra", ra_por_circ[cod])
                turno = _val(f, c, "turno")
                if turno and turno.capitalize() in E.TURNOS and turno != turno.capitalize():
                    mud |= _forca(f, c, "turno", turno.capitalize())
                if nome in E.CAMADAS_QUANTIFICACAO:
                    g = f.GetGeometryRef()
                    if g is not None:
                        mud |= grava(lyr, f, c, "extensao_sarjeta", round(g.Length(), 2))
                if mud:
                    lyr.SetFeature(f)
                    n += 1
            alterados[nome] = n
        gdb = None
    return {"success": True, "gdb": gdb_path, "lote": lote_cod, "backup": copia,
            "feicoes_alteradas": alterados, "pendencias": pendencias[:100],
            "dica": "Rode slu_validar_gdb em seguida para ver o que ainda falta."}


def slu_atualizar_dias(gdb_path, codigos, servico=None, lote=None):
    """Depois de mudar os dias de circuitos (ex.: 2 -> 3 vezes por semana): acerta só a
    frequência e a lógica no fim do nome (ex.: 'A2TS' -> 'A3SQS'), sem mexer no resto do
    nome. Devolve {codigo: nome novo}."""
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)
    alvo = {int(c) for c in codigos}
    feitos = {}
    with _exc():
        gdb = _Gdb(gdb_path, update=True)
        lpol = gdb.layer("lm_area_circuito_planejado")
        cp = _Gdb.campos(lpol)
        lpol.ResetReading()
        for f in list(lpol):
            cod = _int(_val(f, cp, "codigo_circuito"))
            if cod not in alvo:
                continue
            dias = [_int(_val(f, cp, d)) or 0 for d in E.DIAS_CAMPOS]
            ciclo = _int(_val(f, cp, "ciclo")) or 0
            ra = _int(_val(f, cp, "codigo_ra"))
            nome = (_val(f, cp, "nome_circuito") or "").strip()
            # a lógica é a última palavra; o nome-base (RA) fica como o plano escreve
            base_ra = {"nome_ra": "Asa Norte"} if ra == 1 else {"codigo_ra": ra}
            try:
                logica = E.nome_circuito(servico, cod, dias, ciclo, **base_ra).split()[-1]
            except (ValueError, TypeError):
                continue
            partes = nome.split()
            novo = " ".join(partes[:-1] + [logica]) if len(partes) > 1 else nome
            f.SetField(cp["nome_circuito"], novo)
            if "frequencia" in cp:
                f.SetField(cp["frequencia"], E.frequencia_texto(dias))
            lpol.SetFeature(f)
            feitos[cod] = novo
    return feitos


CAMADAS_COM_CODIGO = ("lm_area_circuito_planejado", "st_circuito_planejado",
                      "st_circuito_inicio_fim", "st_conteiner") + E.CAMADAS_QUANTIFICACAO


def grupos_por_ra(pares):
    """{RA: grupo} pela maioria: o grupo (3º e 4º dígitos do código, ex.: '25' = Plano
    Piloto) que mais circuitos daquela RA usam. pares = [(codigo, ra)]."""
    from collections import Counter, defaultdict
    cont = defaultdict(Counter)
    for cod, ra in pares:
        if cod is not None and ra is not None and len(str(int(cod))) == 6:
            cont[int(ra)][str(int(cod))[2:4]] += 1
    return {ra: c.most_common(1)[0][0] for ra, c in cont.items()}


def novos_codigos_por_ra(pares, grupos, usados=None, so=None):
    """{codigo_antigo: codigo_novo} para os circuitos cujo grupo no código não é o da RA:
    mesmo lote e tipo (1º e 2º dígitos), grupo da RA e o próximo número livre.
    so = códigos que podem mudar (None = todos)."""
    usados = set(usados or ()) | {int(c) for c, _ in pares if c is not None}
    out = {}
    for cod, ra in sorted(pares, key=lambda x: x[0] or 0):
        if cod is None or ra is None or int(ra) not in grupos:
            continue
        if so is not None and int(cod) not in so:
            continue
        s_ = str(int(cod))
        if len(s_) != 6 or s_[2:4] == grupos[int(ra)]:
            continue
        pref = s_[:2] + grupos[int(ra)]
        for n in range(100):
            novo = int(f"{pref}{n:02d}")
            if novo not in usados:
                usados.add(novo)
                out[int(cod)] = novo
                break
    return out


def slu_recodificar_por_ra(gdb_path, referencia=None, servico=None, lote=None):
    """Os 3º e 4º dígitos do Código Circuito indicam a região (ex.: 25 = Plano Piloto, 23 =
    Sudoeste/Cruzeiro). Circuito cuja RA mudou (ex.: depois do ajuste da frota) ganha o código
    do grupo da RA, em todas as camadas e no nome. O grupo de cada RA vem da maioria dos
    circuitos do próprio plano (e da 'referencia', ex.: o plano original, se dada). Com a
    referência, só mudam os circuitos novos ou cuja RA mudou (os códigos antigos fora do
    padrão ficam como estão). Devolve {codigo_antigo: codigo_novo}."""
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)

    def pares_de(g):
        gg = _Gdb(g)
        lp = gg.layer("lm_area_circuito_planejado")
        cp = _Gdb.campos(lp)
        lp.ResetReading()
        return [(_int(_val(f, cp, "codigo_circuito")), _int(_val(f, cp, "codigo_ra")))
                for f in lp]

    with _exc():
        pares = pares_de(gdb_path)
        ref = pares_de(referencia) if referencia else []
        grupos = grupos_por_ra(pares + ref)
        so = None
        if referencia:
            ra_ref = {c: r for c, r in ref}
            so = {c for c, r in pares if c not in ra_ref or ra_ref[c] != r}
        troca = novos_codigos_por_ra(pares, grupos, so=so)
        if not troca:
            return {}
        gdb = _Gdb(gdb_path, update=True)
        for nome in CAMADAS_COM_CODIGO:
            lyr = gdb.layer(nome)
            if lyr is None:
                continue
            cp = _Gdb.campos(lyr)
            if "codigo_circuito" not in cp:
                continue
            lyr.ResetReading()
            for f in list(lyr):
                cod = _int(_val(f, cp, "codigo_circuito"))
                if cod not in troca:
                    continue
                f.SetField(cp["codigo_circuito"], troca[cod])
                if "nome_circuito" in cp and _val(f, cp, "nome_circuito"):
                    f.SetField(cp["nome_circuito"],
                               str(_val(f, cp, "nome_circuito")).replace(str(cod),
                                                                         str(troca[cod])))
                lyr.SetFeature(f)
    return troca


def slu_dividir_linhas(gdb_path, servico=None, lote=None, backup=True):
    """Divide as linhas do circuito planejado acima do máximo do Anexo G (coleta 130 m,
    varrição 200 m) em partes iguais e separa linhas com várias partes (Must Be Single
    Part). Os atributos são copiados para cada parte."""
    import math
    from shapely import wkb as _wkb
    from shapely.ops import substring
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)
    grupo = E.SERVICOS[servico]["grupo"]
    lmax = 130 if grupo == "coleta" else 200
    copia = None
    if backup:
        stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        copia = os.path.normpath(gdb_path)[:-4] + f"_backup_{stamp}.gdb"
        shutil.copytree(gdb_path, copia)
    divididas = partes_novas = 0
    with _exc():
        gdb = _Gdb(gdb_path, update=True)
        lyr = gdb.layer("st_circuito_planejado")
        if lyr is None:
            return {"success": True, "divididas": 0, "partes_novas": 0, "backup": copia}
        tipo = lyr.GetGeomType()
        lyr.ResetReading()
        trocar = []
        for f in lyr:
            g = f.GetGeometryRef()
            if g is None or g.IsEmpty():
                continue
            lin = g.GetLinearGeometry() if g.HasCurveGeometry() else g   # curvas do ArcGIS
            s = _wkb.loads(bytes(lin.ExportToIsoWkb()))
            if s.has_z:
                from shapely import force_2d
                s = force_2d(s)
            linhas = list(getattr(s, "geoms", [s]))
            pedacos = []
            for ln in linhas:
                n = max(1, math.ceil(ln.length / lmax - 1e-9))
                pedacos += [substring(ln, ln.length * i / n, ln.length * (i + 1) / n)
                            for i in range(n)] if n > 1 else [ln]
            if len(pedacos) > 1:
                trocar.append((f.GetFID(), pedacos))
        for fid, pedacos in trocar:
            orig = lyr.GetFeature(fid)
            for pd in pedacos:
                nf = ogr.Feature(lyr.GetLayerDefn())
                nf.SetFrom(orig)
                nf.SetGeometry(ogr.ForceTo(ogr.CreateGeometryFromWkb(pd.wkb), tipo))
                lyr.CreateFeature(nf)
                partes_novas += 1
            lyr.DeleteFeature(fid)
            divididas += 1
        gdb = None
    return {"success": True, "divididas": divididas, "partes_novas": partes_novas,
            "maximo_m": lmax, "backup": copia}


def _forca(f, campos, nome, valor):
    real = campos.get(nome.lower())
    if real is None:
        return False
    if _val(f, campos, nome) == valor:
        return False
    if valor is None:
        f.SetFieldNull(real)
    else:
        f.SetField(real, valor)
    return True


# ================================================================ .xlsx
def slu_exportar_xlsx(gdb_path, saida_xlsx, servico=None, lote=None):
    """Tabela .xlsx com as tabelas de atributos do .gdb (item 3.1.2): uma aba por
    camada, cabeçalhos com os nomes do Anexo G, horários em HH:MM:SS e códigos com
    a descrição do domínio ao lado."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)
    doms = {k: v[2] for k, v in E.dominios(servico, lote).items()}
    gdb = _Gdb(gdb_path)
    wb = Workbook()
    wb.remove(wb.active)
    resumo = {}
    ordem = [c["nome"] for c in E.esquema(servico, lote)]
    nomes = [n for n in ordem if gdb.layer(n) is not None]
    for nome in nomes:
        lyr = gdb.layer(nome)
        defn = lyr.GetLayerDefn()
        campos = []
        for i in range(defn.GetFieldCount()):
            fd = defn.GetFieldDefn(i)
            if fd.GetName().lower() in ("shape_length", "shape_area"):
                continue
            campos.append(fd)
        ws = wb.create_sheet(nome[:31])
        cab = []
        for fd in campos:
            cab.append(fd.GetAlternativeName() or fd.GetName())
            if fd.GetDomainName() in doms and fd.GetName().lower() not in ("lote",):
                cab.append(f"{fd.GetAlternativeName() or fd.GetName()} (descrição)")
        ws.append(cab)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E78")
            c.alignment = Alignment(wrap_text=True, vertical="center")
        n = 0
        lyr.ResetReading()
        for f in lyr:
            row = []
            for fd in campos:
                idx = f.GetFieldIndex(fd.GetName())
                v = f.GetField(idx) if f.IsFieldSetAndNotNull(idx) else None
                if v is not None and fd.GetType() == ogr.OFTDateTime:
                    v = _hora(v)
                row.append(v)
                if fd.GetDomainName() in doms and fd.GetName().lower() not in ("lote",):
                    tab = doms[fd.GetDomainName()]
                    row.append(tab.get(v, tab.get(str(v))) if v is not None else None)
            ws.append(row)
            n += 1
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for i, _ in enumerate(cab, start=1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = 18
        resumo[nome] = n
    gdb = None
    os.makedirs(os.path.dirname(os.path.abspath(saida_xlsx)), exist_ok=True)
    wb.save(saida_xlsx)
    return {"success": True, "xlsx": saida_xlsx, "linhas_por_aba": resumo}


def _hora(v):
    """'2024/01/01 07:00:00' -> '07:00:00' (o Anexo G pede só o horário)."""
    m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", str(v))
    if not m:
        return v
    return f"{int(m.group(1)):02d}:{m.group(2)}:{m.group(3) or '00'}"


def slu_gerar_programacao_trimestral(servico, lote, ano, trimestre, saida_xlsx):
    """Tabela .xlsx da programação trimestral dos serviços sob demanda (seção 7,
    Tabela 5): uma linha por dia do trimestre, agrupada por semana, com as colunas
    Semana, Dia, Região Administrativa, Setor, Endereços, Realizado (S/N) e
    Justificativa. RA com lista suspensa das RAs do lote."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    servico, lote = E.normaliza_servico(servico), E.normaliza_lote(lote)
    if servico not in E.SERVICOS_TRIMESTRAIS:
        raise ValueError(f"{servico} não é serviço sob demanda; programação trimestral só para "
                         f"{', '.join(E.SERVICOS_TRIMESTRAIS)}.")
    semanas = E.dias_do_trimestre(ano, trimestre)
    info = E.SERVICOS[servico]
    wb = Workbook()
    ws = wb.active
    ws.title = f"{E.TRIMESTRE_NOME[int(trimestre)]} Tri {ano}"[:31]
    titulo = (f"Serviço: {servico} - {info['nome']} - Lote {lote:02d} - "
              f"{E.TRIMESTRE_NOME[int(trimestre)]} Trimestre {ano}")
    cab = ["Semana", "Dia", "Região Administrativa", "Setor", "Endereços", "Realizado (S/N)",
           "Justificativa (Observação)"]
    ws.append([titulo])
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(cab))
    ws.append(cab)
    fino = Side(style="thin", color="808080")
    borda = Border(left=fino, right=fino, top=fino, bottom=fino)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws["A1"].font = Font(bold=True, size=12)
    ws["A1"].alignment = centro
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = centro
        c.border = borda
    linha = 3
    for datas in semanas:
        ini = linha
        for d in datas:
            ws.cell(linha, 2, d.strftime("%d/%m/%y"))
            for col in range(1, len(cab) + 1):
                ws.cell(linha, col).border = borda
                ws.cell(linha, col).alignment = centro
            linha += 1
        ws.cell(ini, 1, E.rotulo_semana(datas))
        if linha - 1 > ini:
            ws.merge_cells(start_row=ini, start_column=1, end_row=linha - 1, end_column=1)
    ultima = linha - 1
    sn = DataValidation(type="list", formula1='"S,N"', allow_blank=True)
    ws.add_data_validation(sn)
    sn.add(f"F3:F{ultima}")
    ras = [E.RA[c] for c in sorted(E.RA_POR_LOTE[lote])]
    listas = wb.create_sheet("Listas")
    for i, nome in enumerate(ras, start=1):
        listas.cell(i, 1, nome)
    listas.sheet_state = "hidden"
    dv = DataValidation(type="list", formula1=f"Listas!$A$1:$A${len(ras)}", allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"C3:C{ultima}")
    for col, w in zip("ABCDEFG", (22, 11, 24, 20, 34, 12, 36)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A3"
    os.makedirs(os.path.dirname(os.path.abspath(saida_xlsx)), exist_ok=True)
    wb.save(saida_xlsx)
    return {"success": True, "xlsx": saida_xlsx, "dias": ultima - 2, "semanas": len(semanas)}


# ================================================================= .docx
def slu_gerar_docx(servico, lote, saida_docx, empresa=None, dados=None, gdb_path=None,
                   com_gdb=True, com_tabela=True):
    """Texto .docx do Plano de Serviço (item 3.1.1) em Arial 12 / títulos 14
    (edital, item 7.8), com as seções exigidas. 'dados' preenche as seções
    ({título da seção: texto}); as vazias ficam com a orientação do edital para
    completar. Se 'gdb_path' for informado, inclui o quadro de circuitos. 'com_gdb' e
    'com_tabela' dizem se esses arquivos acompanham o texto (lista de arquivos do plano)."""
    servico, lote = E.normaliza_servico(servico), E.normaliza_lote(lote)
    info = E.SERVICOS[servico]
    dados = {_norm(k): v for k, v in (dados or {}).items()}
    corpo = []
    corpo.append(_p(f"Plano de Serviço — {servico} - {info['nome']}", "Title"))
    corpo.append(_p(f"Lote {lote:02d}" + (f" — {empresa}" if empresa else ""), "Subtitle"))
    corpo.append(_p("Elaborado conforme o Anexo G do Edital do Pregão Presencial nº 90005/2026 "
                    "(SLU-DF) — Roteiro de Elaboração dos Planos de Serviço."))
    arquivos = ["TEXTO (.docx) — este documento"]
    if info["grupo"] != "sem_gdb" and com_gdb:
        arquivos.append(f"ARQUIVO VETORIAL File Geodatabase ({E.lote_codigo(servico, lote)}.gdb)")
    if com_tabela:
        arquivos.append("TABELA (.xlsx) — " + ("programação trimestral" if servico in
                                               E.SERVICOS_TRIMESTRAIS else "tabela de atributos"))
    corpo.append(_p("Arquivos que compõem este Plano de Serviço", "Heading1"))
    for a in arquivos:
        corpo.append(_p("• " + a))
    for n, (titulo, orientacao) in enumerate(E.SECOES_DOCX, start=1):
        corpo.append(_p(f"{n}. {titulo}", "Heading1"))
        texto = dados.get(_norm(titulo))
        if texto:
            for par in str(texto).split("\n"):
                corpo.append(_p(par))
        else:
            corpo.append(_p(f"[Preencher: {orientacao}]", italico=True, cor="7F7F7F"))
    if gdb_path:
        corpo.append(_p("Quadro de circuitos", "Heading1"))
        corpo.append(_tabela_circuitos(gdb_path, servico, lote))
    _escreve_docx(saida_docx, "".join(corpo))
    pendentes = [t for t, _ in E.SECOES_DOCX if not dados.get(_norm(t))]
    return {"success": True, "docx": saida_docx, "secoes_a_preencher": pendentes}


def _p(texto, estilo=None, italico=False, cor=None):
    ppr = f'<w:pPr><w:pStyle w:val="{estilo}"/></w:pPr>' if estilo else ""
    rpr = ""
    if italico or cor:
        rpr = "<w:rPr>" + ("<w:i/>" if italico else "") + \
              (f'<w:color w:val="{cor}"/>' if cor else "") + "</w:rPr>"
    return f'<w:p>{ppr}<w:r>{rpr}<w:t xml:space="preserve">{_xml(str(texto))}</w:t></w:r></w:p>'


def _tabela_circuitos(gdb_path, servico, lote):
    gdb = _Gdb(gdb_path)
    lyr = gdb.layer("lm_area_circuito_planejado")
    cab = ["Código", "Nome do Circuito", "Frequência", "Início", "Término", "Turno",
           "Equipamento"]
    linhas = []
    if lyr is not None:
        c = _Gdb.campos(lyr)
        lyr.ResetReading()
        for f in lyr:
            eq = _int(_val(f, c, "id_tipo_equipamento"))
            linhas.append([_val(f, c, "codigo_circuito"), _val(f, c, "nome_circuito"),
                           _val(f, c, "frequencia"),
                           _hora(_val(f, c, "horario_inicio") or ""),
                           _hora(_val(f, c, "horario_termino") or ""),
                           _val(f, c, "turno"), E.EQUIPAMENTOS.get(eq, eq)])
    gdb = None
    linhas.sort(key=lambda r: r[0] or 0)

    def cel(t, neg=False):
        r = "<w:rPr><w:b/><w:sz w:val=\"18\"/></w:rPr>" if neg else \
            "<w:rPr><w:sz w:val=\"18\"/></w:rPr>"
        return (f'<w:tc><w:p><w:r>{r}<w:t xml:space="preserve">'
                f'{_xml("" if t is None else str(t))}</w:t></w:r></w:p></w:tc>')
    borda = "".join(f'<w:{b} w:val="single" w:sz="4" w:color="808080"/>'
                    for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
    xml = (f'<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="5000" w:type="pct"/>'
           f'<w:tblBorders>{borda}</w:tblBorders></w:tblPr>')
    xml += "<w:tr>" + "".join(cel(h, True) for h in cab) + "</w:tr>"
    for r in linhas:
        xml += "<w:tr>" + "".join(cel(v) for v in r) + "</w:tr>"
    return xml + "</w:tbl><w:p/>"


def _escreve_docx(path, corpo_xml):
    ns = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    documento = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}>'
                 f'<w:body>{corpo_xml}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                 '<w:pgMar w:top="1418" w:right="1134" w:bottom="1134" w:left="1701" '
                 'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    fonte = E.FONTE_DOCX
    corpo_sz, tit_sz = E.TAM_CORPO_PT * 2, E.TAM_TITULO_PT * 2
    rf = f'<w:rFonts w:ascii="{fonte}" w:hAnsi="{fonte}" w:cs="{fonte}" w:eastAsia="{fonte}"/>'
    estilos = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:styles {ns}>'
        f'<w:docDefaults><w:rPrDefault><w:rPr>{rf}<w:sz w:val="{corpo_sz}"/>'
        f'<w:szCs w:val="{corpo_sz}"/><w:lang w:val="pt-BR"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="360" w:lineRule="auto"/>'
        '<w:jc w:val="both"/></w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        '</w:style>'
        '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/>'
        '<w:basedOn w:val="Normal"/><w:pPr><w:jc w:val="center"/><w:spacing w:after="60"/></w:pPr>'
        f'<w:rPr><w:b/><w:sz w:val="{tit_sz + 4}"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/>'
        '<w:basedOn w:val="Normal"/><w:pPr><w:jc w:val="center"/><w:spacing w:after="240"/></w:pPr>'
        f'<w:rPr><w:sz w:val="{tit_sz}"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>'
        '<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/>'
        '<w:spacing w:before="240" w:after="120"/><w:jc w:val="left"/><w:outlineLvl w:val="0"/>'
        f'</w:pPr><w:rPr><w:b/><w:sz w:val="{tit_sz}"/><w:szCs w:val="{tit_sz}"/></w:rPr>'
        '</w:style>'
        '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/></w:style>'
        '</w:styles>')
    tipos = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" '
             'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/'
             'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '<Override PartName="/word/styles.xml" ContentType="application/'
             'vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                'relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", tipos)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", documento)
        z.writestr("word/styles.xml", estilos)
        z.writestr("word/_rels/document.xml.rels", doc_rels)


# ============================================================== shapefile
def slu_exportar_shapefile(gdb_path, pasta_saida, servico=None, lote=None):
    """Exporta as camadas do .gdb para shapefile (edital, item 7.8, pede mapas em
    .shp). Atenção: o shapefile corta nomes de campo em 10 caracteres; o mapa de
    nomes vai no retorno."""
    servico, lote = _servico_lote_de_gdb(gdb_path, servico, lote)
    codigo = E.lote_codigo(servico, lote)
    pasta = os.path.join(pasta_saida, f"{codigo}_shp")
    os.makedirs(pasta, exist_ok=True)
    gdb = _Gdb(gdb_path)
    saida = {}
    with _exc():
        for cam in E.esquema(servico, lote):
            lyr = gdb.layer(cam["nome"])
            if lyr is None:
                continue
            arq = os.path.join(pasta, f"{codigo}_{cam['nome']}.shp")
            gdal.VectorTranslate(arq, gdb.ds, layers=[lyr.GetName()], format="ESRI Shapefile",
                                 layerName=f"{codigo}_{cam['nome']}",
                                 options=["-lco", "ENCODING=UTF-8", "-overwrite"])
            sds = gdal.OpenEx(arq, gdal.OF_VECTOR)
            sl = sds.GetLayer(0)
            novos = [sl.GetLayerDefn().GetFieldDefn(i).GetName()
                     for i in range(sl.GetLayerDefn().GetFieldCount())]
            orig = [lyr.GetLayerDefn().GetFieldDefn(i).GetName()
                    for i in range(lyr.GetLayerDefn().GetFieldCount())]
            saida[cam["nome"]] = {"arquivo": arq, "feicoes": sl.GetFeatureCount(),
                                  "campos_renomeados": {o: n for o, n in zip(orig, novos)
                                                        if o != n}}
            sds = None
    gdb = None
    return {"success": True, "pasta": pasta, "camadas": saida}


# ===================================================== plano completo e info
def slu_gerar_plano(servico, lote, pasta_saida, ano=None, trimestre=None, gdb_existente=None,
                    empresa=None, dados_texto=None, limite_df=None, turnos=None,
                    numero_equipes=None, carregar=True, geometrias=None, tabela=True,
                    texto=True):
    """Gera de uma vez os arquivos do Plano de Serviço exigidos no item 3.1:
    .gdb (vazio no padrão, ou usa 'gdb_existente'), .xlsx (tabela de atributos ou
    programação trimestral) e .docx. Pasta: <pasta_saida>/<Pn>_<sigla+lote>.
    'geometrias' (poligono, linha, ponto), 'tabela' e 'texto': para criar só uma parte."""
    servico, lote = E.normaliza_servico(servico), E.normaliza_lote(lote)
    info = E.SERVICOS[servico]
    rotulo = E.lote_codigo(servico, lote) if info["sigla"] else f"Lote{lote:02d}"
    pasta = os.path.join(pasta_saida, f"{servico}_{rotulo}")
    os.makedirs(pasta, exist_ok=True)
    out = {"success": True, "pasta": pasta, "arquivos": {}}
    gdb = None
    if info["grupo"] != "sem_gdb":
        if gdb_existente:
            gdb = gdb_existente
            out["arquivos"]["gdb"] = gdb
        else:
            alvo = os.path.join(pasta, f"{rotulo}.gdb")
            if os.path.exists(alvo):
                gdb = alvo
                out["arquivos"]["gdb"] = alvo
                out["aviso"] = ("Já havia um .gdb na pasta; foi mantido (apague-o para criar com "
                                "outras camadas).")
            elif _camadas_escolhidas(servico, lote, geometrias):
                r = slu_criar_gdb(servico, lote, pasta, carregar=carregar, limite_df=limite_df,
                                  turnos=turnos, numero_equipes=numero_equipes,
                                  geometrias=geometrias)
                gdb = r["gdb"]
                out["arquivos"]["gdb"] = gdb
    if servico in E.SERVICOS_TRIMESTRAIS and tabela:
        hoje = _dt.date.today()
        ano = int(ano or hoje.year)
        trimestre = int(trimestre or (hoje.month - 1) // 3 + 1)
        x = os.path.join(pasta, f"{rotulo}_programacao_{ano}_T{trimestre}.xlsx")
        slu_gerar_programacao_trimestral(servico, lote, ano, trimestre, x)
        out["arquivos"]["xlsx_programacao"] = x
    if gdb and tabela:
        x = os.path.join(pasta, f"{rotulo}_tabela_atributos.xlsx")
        slu_exportar_xlsx(gdb, x, servico, lote)
        out["arquivos"]["xlsx_atributos"] = x
    out["secoes_docx_a_preencher"] = []
    if not texto:
        return out
    d = os.path.join(pasta, f"{servico}_{rotulo}_plano_de_servico.docx")
    r = slu_gerar_docx(servico, lote, d, empresa=empresa, dados=dados_texto,
                       gdb_path=gdb if gdb and info["grupo"] != "demanda" else None,
                       com_gdb=bool(gdb), com_tabela=any(k.startswith("xlsx")
                                                         for k in out["arquivos"]))
    out["arquivos"]["docx"] = d
    out["secoes_docx_a_preencher"] = r["secoes_a_preencher"]
    return out


def slu_info_edital(servico=None):
    """Resumo das regras do Anexo G: serviços, siglas, camadas, campos, códigos."""
    if servico:
        s = E.normaliza_servico(servico)
        info = dict(E.SERVICOS[s])
        info["servico"] = s
        info["camadas"] = [{"nome": c["nome"], "geometria": c["geometria"],
                            "campos": [(f["nome"], f["apelido"] or f["nome"], f["tipo"])
                                       for f in c["campos"]]}
                           for c in E.esquema(s, 1)]
        if info["grupo"] == "coleta":
            info["codigo_circuito"] = ("6 dígitos: lote + tipo de serviço "
                                       f"({info['tipos_servico']}) + sequência")
        elif info["grupo"] == "varricao":
            info["codigo_circuito"] = f"6 dígitos: lote + {info['codigo']} + sequência"
        elif info["grupo"] == "demanda":
            info["codigo_circuito"] = (f"5 dígitos: lote + {info['codigo']} + turno "
                                       "(01 Diurno, 02 Noturno)")
        info["programacao_trimestral"] = s in E.SERVICOS_TRIMESTRAIS
        return info
    return {
        "servicos": {k: {"nome": v["nome"], "sigla": v["sigla"], "grupo": v["grupo"]}
                     for k, v in E.SERVICOS.items()},
        "crs": f"EPSG:{E.EPSG} (SIRGAS 2000 / UTM 23S)",
        "arquivos_por_plano": ".docx (texto), .xlsx (atributos ou programação trimestral), "
                              ".gdb (exceto P9)",
        "nome_circuito": "Nome RA + código + lógica (D1 diário; S+SEG semanal; A+n+iniciais "
                         "alternado; M/Q + dia para mensal/quinzenal). Plano Piloto: 'Asa Norte' "
                         "ou 'Asa Sul'. Sob demanda: 'Lote 0N' + código + lógica",
        "linhas": "single-part, 50-130 m (coleta) ou 50-200 m (varrição)",
        "ra": E.RA, "ra_por_lote": {k: sorted(v) for k, v in E.RA_POR_LOTE.items()},
        "equipamentos_tabela4": E.EQUIPAMENTOS,
    }


TOOLS = {
    "slu_info_edital": slu_info_edital,
    "slu_criar_gdb": slu_criar_gdb,
    "slu_validar_gdb": slu_validar_gdb,
    "slu_preencher_atributos": slu_preencher_atributos,
    "slu_recodificar_por_ra": slu_recodificar_por_ra,
    "slu_exportar_xlsx": slu_exportar_xlsx,
    "slu_gerar_programacao_trimestral": slu_gerar_programacao_trimestral,
    "slu_gerar_docx": slu_gerar_docx,
    "slu_exportar_shapefile": slu_exportar_shapefile,
    "slu_gerar_plano": slu_gerar_plano,
}
