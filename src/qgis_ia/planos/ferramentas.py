# -*- coding: utf-8 -*-
"""Ferramentas planos_* chamadas pelo Claude via MCP (rodam dentro do QGIS).

Trabalham na pasta do contrato aberta na janela "Planos do Contrato" (ou na última usada).
Assim o Claude Code / Claude Desktop, com a conta claude.ai da máquina, lê o edital e monta
o perfil do contrato sem precisar de chave de API.
"""
import json
import os

try:
    from .. import pastas as PA
except ImportError:  # testes
    import pastas as PA
from . import checklist, documentos, perfil

JANELA = None          # janela aberta (registrada por JanelaPlanos)
ARQ_PERFIL = "contrato.json"
ARQ_ESTADO = "estado.json"
PASTA_TEXTOS = "textos"


# ------------------------------------------------------------------ contexto
def _pasta():
    if JANELA is not None:
        return JANELA.pasta
    try:
        from qgis.core import QgsProject, QgsSettings
        p = QgsProject.instance().readEntry("qgis_ia", "pasta_contrato", "")[0]
        if p and os.path.isdir(p):
            return p
        p = QgsSettings().value("qgis_ia/planos_pasta", "")
        if p and os.path.isdir(p):
            return p
    except ImportError:
        pass
    raise RuntimeError("Nenhum contrato aberto. Abra QGIS_IA → Planos do Contrato e escolha a pasta.")


def _estado(pasta):
    try:
        with open(PA.arquivo(pasta, ARQ_ESTADO, criar=True), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"documentos": [], "servicos": [], "manuais": {}}


def _docs(pasta):
    cache = PA.arquivo(pasta, PASTA_TEXTOS, criar=True)
    out = []
    for c in _estado(pasta).get("documentos", []):
        if os.path.exists(c):
            out.append(documentos.ler(c, cache))
    return out


def _doc(pasta, nome):
    docs = _docs(pasta)
    for d in docs:
        if d["nome"] == nome:
            return d
    alvo = checklist.norm(nome)
    for d in docs:
        if alvo and alvo in checklist.norm(d["nome"]):
            return d
    raise ValueError(f"Documento '{nome}' não encontrado. Disponíveis: {[d['nome'] for d in docs]}")


def _perfil(pasta):
    arq = PA.arquivo(pasta, ARQ_PERFIL, criar=True)
    return perfil.carregar(arq) if os.path.exists(arq) else None


def _avisar_janela():
    if JANELA is not None:
        try:
            JANELA.perfil_alterado_externamente()
        except Exception:
            pass


# ------------------------------------------------------------------ ferramentas
def planos_situacao():
    pasta = _pasta()
    docs = _docs(pasta)
    p = _perfil(pasta)
    return {
        "pasta": pasta,
        "documentos": [{"nome": d["nome"], "paginas": len(d["paginas"]),
                        "tokens_aprox": documentos.tokens_estimados([d]),
                        "aviso": documentos.aviso_sem_texto(d)} for d in docs],
        "perfil": None if p is None else {
            "resumo": perfil.resumo(p),
            "secoes": {s: (len(p[s]) if s != "contrato" else
                           sum(1 for v in p["contrato"].values() if v)) for s in perfil.SECOES}},
        "servicos_escolhidos": _estado(pasta).get("servicos", []),
    }


def planos_indice(documento):
    d = _doc(_pasta(), documento)
    return {"documento": d["nome"], "total_paginas": len(d["paginas"]),
            "indice": documentos.indice(d)}


def planos_ler_paginas(documento, de, ate):
    return documentos.ler_paginas(_doc(_pasta(), documento), de, ate)


def planos_buscar(termos, documento=""):
    pasta = _pasta()
    docs = [_doc(pasta, documento)] if documento else _docs(pasta)
    achados = documentos.buscar(docs, termos)
    return {"termos": termos, "ocorrencias": len(achados), "achados": achados}


def planos_esquema(secao=""):
    if secao:
        if secao not in perfil.SECOES:
            raise ValueError(f"Seção inválida. Use uma de {list(perfil.SECOES)}")
        return perfil.ESQUEMA["properties"][secao]
    return perfil.ESQUEMA


def planos_ler_perfil(secao=""):
    p = _perfil(_pasta())
    if p is None:
        return {"perfil": None, "aviso": "Ainda não há perfil. Use planos_iniciar_perfil."}
    return p[secao] if secao else p


def planos_iniciar_perfil():
    pasta = _pasta()
    arq = PA.arquivo(pasta, ARQ_PERFIL, criar=True)
    if os.path.exists(arq):
        os.replace(arq, PA.arquivo(pasta, "contrato_anterior.json"))
    p = perfil.vazio()
    p["_meta"]["origem"] = "Claude (MCP)"
    p["_meta"]["documentos"] = [d["nome"] for d in _docs(pasta)]
    perfil.salvar(p, arq)
    _avisar_janela()
    return {"ok": True, "arquivo": arq}


def planos_salvar_secao(secao, dados, acrescentar=False):
    if secao not in perfil.SECOES:
        raise ValueError(f"Seção inválida. Use uma de {list(perfil.SECOES)}")
    if isinstance(dados, str):
        try:
            dados = json.loads(dados)
        except ValueError:
            raise ValueError("'dados' deve ser JSON (objeto ou lista).")
    if secao == "camadas" and isinstance(dados, list):  # valor_padrao é opcional na prática
        for cam in dados:
            for f in (cam.get("campos") or []) if isinstance(cam, dict) else []:
                if isinstance(f, dict):
                    f.setdefault("valor_padrao", "")
    erros = perfil.valida(dados, perfil.ESQUEMA["properties"][secao], secao)
    if erros:
        return {"ok": False, "gravado": False, "erros": erros[:40],
                "total_erros": len(erros)}
    pasta = _pasta()
    arq = PA.arquivo(pasta, ARQ_PERFIL, criar=True)
    p = _perfil(pasta) or perfil.vazio()
    p.setdefault("_meta", {}).setdefault("origem", "Claude (MCP)")
    if secao != "contrato" and acrescentar:
        p[secao] = list(p.get(secao) or []) + list(dados)
    else:
        p[secao] = dados
    perfil.salvar(p, arq)
    _avisar_janela()
    return {"ok": True, "gravado": True, "secao": secao,
            "itens": len(p[secao]) if secao != "contrato" else 1, "resumo": perfil.resumo(p)}


def planos_checklist():
    pasta = _pasta()
    p = _perfil(pasta)
    if p is None:
        raise RuntimeError("Ainda não há perfil do contrato.")
    from .janela import camadas_do_projeto, contar_preenchidos
    itens = checklist.gerar(p, camadas_do_projeto(), _estado(pasta), contar=contar_preenchidos)
    return {"pronto_para_gerar": checklist.pronto(itens), "placar": checklist.placar(itens),
            "itens": [{k: i[k] for k in ("grupo", "titulo", "status", "detalhe", "acao")}
                      for i in itens]}


def planos_validar(plano):
    """Valida um plano (.gdb/.gpkg) contra o perfil; resumo e problemas agrupados."""
    from . import estrutura, validacao
    pasta = _pasta()
    p = _perfil(pasta)
    if p is None:
        raise RuntimeError("Ainda não há perfil do contrato.")
    srv = estrutura.servicos_do_arquivo(p, plano) or _estado(pasta).get("servicos", [])
    r = validacao.validar(p, plano, srv, max_fids=20)
    return {"plano": r["plano"], "servicos": r["servicos"], "resumo": r["resumo"],
            "problemas": [{k: g[k] for k in ("severidade", "camada", "campo", "regra", "mensagem",
                                             "quantidade")} for g in r["erros"][:80]]}


def planos_o_que_falta(plano):
    """Camadas e campos que o perfil exige e o plano existente não tem."""
    from . import estrutura
    pasta = _pasta()
    p = _perfil(pasta)
    if p is None:
        raise RuntimeError("Ainda não há perfil do contrato.")
    srv = estrutura.servicos_do_arquivo(p, plano) or _estado(pasta).get("servicos", [])
    return estrutura.o_que_falta(p, plano, srv)


def planos_frota(plano):
    """Veículos e pessoal que o plano usa (pico por dia e turno) × o que o edital dá."""
    from . import frota
    pasta = _pasta()
    p = _perfil(pasta)
    if p is None:
        raise RuntimeError("Ainda não há perfil do contrato.")
    srv = estrutura_servicos(p, plano, pasta)
    r = frota.comparar(p, plano, srv)
    r["avisos"] = r["avisos"][:30]
    return r


_DIAS_TXT = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")


def _dias_de(v):
    """[7 bool] de uma lista de 7 valores ou de um texto como 'seg-qua-sex'."""
    if isinstance(v, (list, tuple)) and len(v) == 7:
        return [bool(x) for x in v]
    import unicodedata
    t = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode().lower()
    return [d in t for d in _DIAS_TXT]


def _perto_no_plano(plano, perto):
    """Garagem em 'lat,lon' (WGS84) -> ponto no CRS do plano; dias em texto -> 7 bool."""
    from osgeo import ogr
    try:
        from ..actions.mistos import garagens_no_crs
    except ImportError:              # rodando com src/qgis_ia no sys.path (testes)
        from actions.mistos import garagens_no_crs
    from . import estrutura, frota
    mapa = frota.mapear(estrutura.ler(plano))
    ds = ogr.Open(plano)
    wkt = ds.GetLayerByName(mapa["camada"]).GetSpatialRef().ExportToWkt()
    out = []
    for pz in perto:
        pz = dict(pz)
        g = pz["garagem"]
        if isinstance(g, str) or (isinstance(g, (list, tuple)) and abs(float(g[0])) <= 90):
            pz["garagem"] = garagens_no_crs([g], wkt)[0]
        pz["dias"] = _dias_de(pz["dias"])
        out.append(pz)
    return out


def planos_adequar_frota(plano, metodo="auto", distancia=1500, max_receptores=3,
                         outra_regiao=False, aplicar=False, saida="", historico="",
                         horarios=True, mudar_turno=True, equipar=None, desdobrar=None,
                         equip_desdobrar="", redimensionar=None, fechar=None,
                         jornada_max=None, fixos=None, forcar=True, perto=None,
                         tres_vezes=None):
    """Proposta (ou gravação numa cópia) para o plano ficar como o edital pede: horários,
    turnos, frota e — com histórico de operação — jornada e desdobramento."""
    from . import frota
    from . import historico as H
    pasta = _pasta()
    p = _perfil(pasta)
    if p is None:
        raise RuntimeError("Ainda não há perfil do contrato.")
    srv = estrutura_servicos(p, plano, pasta)
    arq = historico or _estado(pasta).get("historico_operacao") or ""
    hist = None
    if arq:
        if not os.path.exists(arq):
            raise FileNotFoundError(f"Histórico não encontrado: {arq}")
        hist = H.ler(arq, cache=PA.arquivo(pasta, "historico_cache.json", criar=True))
    # padrão = o que está escolhido na aba Frota e equipe
    op = _estado(pasta).get("frota_opcoes") or {}
    if equipar is None:
        import re
        cods = [c for c in re.split(r"[\s,;]+", op.get("equipar") or "") if c]
        equipar = {c: op.get("equipar_equip") for c in cods} if op.get("equipar_equip") else {}
    elif isinstance(equipar, list):
        equipar = {str(c): op.get("equipar_equip") or "1" for c in equipar}
    if desdobrar is None:
        desdobrar = (op.get("base") or "") if op.get("desdobrar") else ""
    equip_desdobrar = equip_desdobrar or op.get("desdobrar_equip") or None
    if redimensionar is None:
        redimensionar = op.get("maximo", True)
    if fechar is None:
        fechar = bool(op.get("fechar"))
    jornada_max = float(jornada_max or op.get("jornada_max") or 8 + 50 / 60)
    pr = frota.propor(p, plano, srv, metodo=metodo, distancia=float(distancia),
                      max_receptores=int(max_receptores), outra_regiao=bool(outra_regiao),
                      historico=hist, horarios=bool(horarios), mudar_turno=bool(mudar_turno),
                      equipar=equipar, desdobrar=desdobrar or "",
                      equip_desdobrar=equip_desdobrar,
                      redimensionar=bool(redimensionar) and hist is not None,
                      fechar=bool(fechar) and hist is not None, jornada_max=jornada_max,
                      fixos=fixos or [], forcar=bool(forcar),
                      perto=_perto_no_plano(plano, perto) if perto else None,
                      tres_vezes=tres_vezes or None)
    resumo = {k: pr[k] for k in ("plano", "servicos", "lote", "cabe", "nao_coube", "depois",
                                 "jornada", "historico", "horarios", "mudancas_turno",
                                 "acima_jornada", "equipados", "pontos",
                                 "horas_a_mais", "jornada_max", "fixos", "ruas_gemeas",
                                 "mudancas_dias")}
    resumo["desdobramentos"] = [{k: v for k, v in nv.items() if k != "origens"}
                                | {"origens": [{k: o[k] for k in ("circuito", "inteiro", "turno",
                                                                  "km", "tempo_antes",
                                                                  "tempo_depois")}
                                               for o in nv["origens"]]}
                                for nv in pr["desdobramentos"]]
    resumo["horas_por_dia"] = [h for h in pr["horas_depois"]
                               if h["saldo"] is not None and h["saldo"] < 0] or "sem falta"
    resumo["trocas"] = [{k: t[k] for k in ("nome_de", "turno", "nome_para", "circuitos")}
                        for t in pr["trocas"]]
    resumo["operacoes"] = [{"tipo": o["tipo"], "maximo": bool(o.get("redimensionar")),
                            "circuito": o["circuito"], "turno": o["turno"],
                            "km": o["carga"], "tempo_h": o.get("tempo"),
                            "vai_para": [{k: r.get(k) for k in ("codigo", "km", "carga_depois",
                                                                "tempo_depois", "dias_a_mais",
                                                                "outra_regiao", "turno")}
                                         for r in o["recebem"]]} for o in pr["operacoes"]]
    if aplicar:
        resumo["gravado"] = frota.aplicar(p, plano, pr, saida or None)
        resumo["gravado"]["nomes_acertados"] = _acertar_nomes_slu(resumo["gravado"]["saida"], pr)
    return resumo


def _acertar_nomes_slu(gdb, pr):
    """Plano do SLU: os circuitos que mudaram de dias e os novos perto da garagem ficam com a
    lógica do nome (ex.: 'A3SQS') e a frequência certas."""
    cods = [m["circuito"] for m in pr.get("mudancas_dias") or []] +         [n["codigo"] for n in pr.get("desdobramentos") or [] if n.get("perto")]
    if not cods or not str(gdb).lower().endswith(".gdb"):
        return {}
    try:
        from ..actions import slu
    except ImportError:              # rodando com src/qgis_ia no sys.path (testes)
        from actions import slu
    try:
        return slu.slu_atualizar_dias(gdb, cods)
    except (KeyError, ValueError) as e:     # não é um gdb do padrão SLU
        return {"aviso": f"nomes não acertados: {e}"}


def planos_importar_ligar(origem, camada_origem, plano, camada_destino=""):
    """Ligação automática de uma camada sua a uma camada do plano, com os campos do destino
    (descrição, valores permitidos) e amostras de valores da origem, para completar a ligação."""
    from . import importacao
    pasta = _pasta()
    p = _perfil(pasta)
    srv = estrutura_servicos(p, plano, pasta) if p else []
    ant = importacao.anterior(_estado(pasta), origem, camada_origem, plano, camada_destino or None)
    info = importacao.montar_ligacao(p, origem, camada_origem, plano, camada_destino or None, srv,
                                     anterior=ant)
    return {"ligacao": info["ligacao"],
            "destino": [{k: f[k] for k in ("nome", "descricao", "tipo", "obrigatorio",
                                           "valores_permitidos", "valor_padrao")}
                        for f in info["destino"]["campos"]],
            "origem": [{"nome": f["nome"], "tipo": f["tipo"],
                        "amostra": [v for v, _n in info["amostras"].get(f["nome"], {})
                                    .get("valores", [])[:15]]} for f in info["origem"]["campos"]]}


def planos_importar(origem, camada_origem, plano, camada_destino, campos=None, substituir=False,
                    aplicar=False):
    """Prévia (aplicar=false) ou importação de uma camada sua para a camada do plano.
    `campos`: {campo_destino: {"origem", "fixo", "valores"}} — completa/corrige a automática."""
    from . import importacao
    pasta = _pasta()
    p = _perfil(pasta)
    srv = estrutura_servicos(p, plano, pasta) if p else []
    estado = _estado(pasta)
    ant = importacao.anterior(estado, origem, camada_origem, plano, camada_destino)
    lig = importacao.montar_ligacao(p, origem, camada_origem, plano, camada_destino, srv,
                                    anterior=ant)["ligacao"]
    for nome, spec in (campos or {}).items():
        if nome in lig["campos"] and isinstance(spec, dict):
            atual = lig["campos"][nome]
            for k in ("origem", "fixo"):
                if k in spec:
                    atual[k] = importacao.txt(spec[k])
            if "valores" in spec:
                atual["valores"] = {importacao.txt(a): importacao.txt(b)
                                    for a, b in (spec["valores"] or {}).items()}
            atual["como"] = "ia"
    lig["substituir"] = bool(substituir)
    rel = importacao.executar(lig, p, srv, gravar=bool(aplicar))
    importacao.guardar(estado, lig)
    with open(PA.arquivo(pasta, ARQ_ESTADO, criar=True), "w", encoding="utf-8") as fh:
        json.dump(estado, fh, ensure_ascii=False, indent=2)
    if JANELA is not None:
        try:
            JANELA.estado = estado
            JANELA.aba_importar.info = None
        except Exception:
            pass
    rel["resumo"] = importacao.resumo(rel)
    return rel


def estrutura_servicos(p, plano, pasta):
    from . import estrutura
    return estrutura.servicos_do_arquivo(p, plano) or _estado(pasta).get("servicos", [])


TOOLS = {
    "planos_importar_ligar": planos_importar_ligar,
    "planos_importar": planos_importar,
    "planos_frota": planos_frota,
    "planos_adequar_frota": planos_adequar_frota,
    "planos_validar": planos_validar,
    "planos_o_que_falta": planos_o_que_falta,
    "planos_situacao": planos_situacao,
    "planos_indice": planos_indice,
    "planos_ler_paginas": planos_ler_paginas,
    "planos_buscar": planos_buscar,
    "planos_esquema": planos_esquema,
    "planos_ler_perfil": planos_ler_perfil,
    "planos_iniciar_perfil": planos_iniciar_perfil,
    "planos_salvar_secao": planos_salvar_secao,
    "planos_checklist": planos_checklist,
}
