# -*- coding: utf-8 -*-
"""As escolhas do usuário sobre o edital: dos arquivos escolhidos até o que será criado.

    pasta_do_contrato(arquivos)   → onde ficam os planos e o que foi lido
    analisar_arquivos(arquivos)   → a análise do Criar Todos, só com esses arquivos
    opcoes(A)                     → o que dá para decidir, tudo tirado da leitura do edital:
                                    o que fazer (polígono, linha, pontos, tabela, texto),
                                    tamanhos de sarjeta e quantidades de equipamentos/pessoal
    aplicar(A, dec)               → a análise com as escolhas, pronta para criar_todos.criar
    confirmar(A, dec)             → guarda as escolhas na pasta do contrato

O perfil do edital (contrato.json) nunca muda com as escolhas: elas ficam em
criar_todos.json, seção "decisoes", e só guardam o que é diferente do edital.

Sem interface; a tela fica em pagina_edital.py.
"""
import copy
import os

try:
    from . import criar_todos as CT
    from . import dimensionamento as DM
    from . import escala as ESC
    from . import pastas as PA
    from . import projetos as P
    from . import varricao_manual as VM
    from .planos import documentos, estrutura, perfil as PF
except ImportError:  # testes
    import criar_todos as CT
    import dimensionamento as DM
    import escala as ESC
    import pastas as PA
    import projetos as P
    import varricao_manual as VM
    from planos import documentos, estrutura, perfil as PF

EXTENSOES = documentos.EXTENSOES
GEOMETRIAS = CT.GEOMETRIAS_PLANO                     # poligono, linha, ponto
ITENS = GEOMETRIAS + ("tabela", "texto")
ROTULOS = {"poligono": "Polígono", "linha": "Linha", "ponto": "Pontos",
           "tabela": "Tabela (.xlsx)", "texto": "Texto (.docx)"}

# medidas da varrição que entram na divisão dos circuitos (dimensionamento.CAMPOS)
SARJETA = {"varricao": ("km_mes", "lados", "m_por_varredor", "equipes", "dias_semana"),
           "varricao_mec": ("km_mes", "lados", "dias_mes")}
# o que, no dimensionamento, vem das quantidades de equipamentos e pessoal
DA_FROTA = ("veiculos_diurno", "veiculos_noturno", "varredores", "equipes", "maquinas")
# pastas que guardam só os documentos: o contrato é a pasta de cima
SO_DOCUMENTOS = ("edital", "editais", "anexos", "documentos", "licitacao")


# ====================================================================== arquivos → contrato
def separar(arquivos):
    """(documentos que o app lê, os que ele não lê)."""
    lidos, fora = [], []
    for c in arquivos:
        c = os.path.normpath(c)
        destino = lidos if c.lower().endswith(EXTENSOES) else fora
        if c not in destino:
            destino.append(c)
    return lidos, fora


def _nomes(arquivos):
    return {os.path.splitext(os.path.basename(c))[0] for c in arquivos}


def _docs_do_perfil(p):
    return set((p.get("_meta") or {}).get("documentos") or
               [d.get("nome") for d in p.get("documentos") or []])


def eh_deste_edital(p, arquivos, pasta=None):
    """O perfil já lido é destes arquivos? No SLU, vale o nº do pregão no nome do arquivo ou
    no texto; nos outros, basta um dos documentos lidos estar entre os escolhidos."""
    if not p:
        return False
    if CT.eh_slu(p):
        if any("90005" in n for n in _nomes(arquivos)):
            return True
        cache = os.path.join(PA.contrato(pasta), CT.PASTA_TEXTOS) if pasta else None
        textos = []
        for c in arquivos:
            try:
                textos += documentos.ler(c, cache)["paginas"]
            except Exception:
                continue
        return CT._eh_edital_slu("\n".join(textos))
    return bool(_docs_do_perfil(p) & _nomes(arquivos))


def pasta_do_contrato(arquivos):
    """Pasta do contrato destes arquivos: a que já tem a leitura deles, se houver; senão, a
    pasta onde eles estão (ou a de cima, se for uma pasta "Edital"). Se ali já existe a
    leitura de OUTRO edital, uma subpasta com o nome do 1º arquivo, para não misturar."""
    pastas = sorted({os.path.dirname(os.path.abspath(c)) for c in arquivos})
    try:
        comum = os.path.commonpath(pastas)
    except ValueError:                      # discos diferentes
        comum = pastas[0]
    if os.path.dirname(comum) == comum:     # raiz do disco
        comum = os.path.dirname(os.path.abspath(arquivos[0]))
    acima = os.path.dirname(comum)
    propria = os.path.join(comum, os.path.splitext(os.path.basename(arquivos[0]))[0][:50].strip())
    for c in (comum, acima, propria):
        if eh_deste_edital(P.perfil_do_contrato(c), arquivos, c):
            return c
    destino = acima if CT._sa(os.path.basename(comum)) in SO_DOCUMENTOS and \
        os.path.dirname(acima) != acima else comum
    return propria if P.perfil_do_contrato(destino) else destino


def analisar_arquivos(arquivos, plano_atual=None, progresso=None, cancelado=None):
    """A análise do edital só com os arquivos escolhidos. plano_atual: .gdb/.gpkg (ou pasta)
    de onde partir; None = o da última vez; "" = nenhum."""
    pasta = pasta_do_contrato(arquivos)
    if plano_atual is None:
        plano_atual = CT.escolhas(pasta).get("plano_atual") or ""
    A = CT.analisar(pasta, progresso, cancelado, arquivos=arquivos, plano_atual=plano_atual)
    A["arquivos"], A["plano_atual"] = list(arquivos), plano_atual
    A["nao_lidos"] = []
    if A["perfil"] and not A["slu"]:
        A["nao_lidos"] = sorted(_nomes(arquivos) - _docs_do_perfil(A["perfil"]))
        if A["nao_lidos"]:
            A["problemas"].insert(0, {
                "nivel": CT.ATENCAO, "codigo": "arquivos_novos", "planos": [], "acao": "ler_ia",
                "titulo": f"{len(A['nao_lidos'])} arquivo(s) ainda fora da leitura do edital",
                "detalhe": "; ".join(A["nao_lidos"]) + ".",
                "solucao": "Clique em 'Ler o edital de novo' para incluir esses arquivos."})
    return A


# ====================================================================== opções
def carregar(pasta):
    d = CT.escolhas(pasta).get("decisoes")
    return d if isinstance(d, dict) else {}


def _camadas(A, pl):
    """{geometria: [nomes das camadas]} que o plano terá."""
    out = {g: [] for g in GEOMETRIAS}
    if not pl["geo"]:
        return out
    cams = estrutura.camadas_exigidas(A["perfil"], pl.get("servicos") or [pl["servico"]])
    if cams:
        for c in cams:
            if c["geometria"] in out:
                out[c["geometria"]].append(c["nome"])
    elif pl.get("entregavel") is not None:
        for g, (nome, _, _) in zip(GEOMETRIAS, CT.CAMADAS_GENERICAS):
            out[g].append(nome)
    return out


def _arquivos(pl, ext):
    return [a for a in pl["arquivos"] if a.lower().endswith(ext)]


def _chaves_recursos(p):
    """[(chave estável, recurso)]: o mesmo item pode se repetir no edital."""
    vistos, out = {}, []
    for r in p.get("recursos") or []:
        k = "|".join(str(r.get(c) or "") for c in ("servico", "lote", "categoria", "nome"))
        vistos[k] = vistos.get(k, 0) + 1
        out.append((k if vistos[k] == 1 else f"{k}#{vistos[k]}", r))
    return out


def opcoes(A):
    """O que dá para decidir neste edital, já com o que o usuário escolheu da última vez."""
    p = A["perfil"]
    dec = carregar(A["pasta"])
    serv = {s["codigo"]: s for s in p.get("servicos") or []}
    # ------------------------------------------------------------ o que fazer
    grupos = {}
    for pl in A["planos"]:
        g = grupos.get(pl["grupo"])
        if g is None:
            salvo = (dec.get("fazer") or {}).get(pl["grupo"]) or {}
            cams = _camadas(A, pl)
            itens = {k: {"tem": cams[k], "marcado": bool(cams[k]) and salvo.get(k, True)}
                     for k in GEOMETRIAS}
            # sem documento de texto no edital, o app faz o texto padrão do plano
            texto = _arquivos(pl, ".docx") or \
                (["texto do plano"] if pl.get("entregavel") is None else [])
            for k, tem in (("tabela", _arquivos(pl, ".xlsx")), ("texto", texto)):
                itens[k] = {"tem": tem, "marcado": bool(tem) and salvo.get(k, True)}
            g = grupos[pl["grupo"]] = {
                "grupo": pl["grupo"], "nome": pl["nome"],
                "servicos": pl.get("servicos") or [pl["servico"]], "lotes": [],
                "codigo": pl["servico"] if pl.get("entregavel") is None else "",
                "marcado": bool(salvo.get("marcado", True)), "itens": itens, "existente": ""}
        g["lotes"].append(pl["lote"])
        if pl["plano_existente"]:           # as camadas do plano atual ficam como estão
            g["existente"] = pl["plano_existente"]
    # ------------------------------------------------------------ equipamentos e pessoal
    recursos = []
    mudados = dec.get("recursos") or {}
    for k, r in _chaves_recursos(p):
        edital = [int(r.get("diurno") or 0), int(r.get("noturno") or 0)]
        recursos.append({
            "chave": k, "servico": r.get("servico") or "",
            "servico_nome": serv.get(r.get("servico"), {}).get("nome", ""),
            "lote": CT._lote(r["lote"]) if r.get("lote") else "", "categoria": r["categoria"],
            "nome": r["nome"], "edital": edital, "valor": list(mudados.get(k) or edital),
            "fonte": PF.fonte_txt(r)})
    return {"lotes": [{"lote": x, "marcado": x in (dec.get("lotes") or A["lotes_marcados"])}
                      for x in A["lotes"]],
            "grupos": list(grupos.values()), "recursos": recursos, "sarjeta": _sarjeta(A, dec),
            "seg_sex": _seg_sex(A, dec)}


def _seg_sex(A, dec):
    """A opção "varrição de segunda a sexta": serviços em que vale e o que avisar."""
    p = A["perfil"]
    presentes = {c for x in A["planos"] for c in x.get("servicos") or [x["servico"]]}
    servs = [s["codigo"] for s in p.get("servicos") or []
             if s["codigo"] in presentes and ESC.eh_varricao(s.get("nome"))]
    return {"servicos": servs, "marcado": bool(servs and dec.get("varricao_seg_sex")),
            "avisos": avisos_seg_sex(p, A["planos"])}


def avisos_seg_sex(p, planos):
    out = []
    fds = ESC.varricao_no_fim_de_semana(p)
    if fds:
        out.append(f"O edital pede varrição também no sábado ou no domingo ({', '.join(fds)}): "
                   "confirme com o órgão a varrição só de segunda a sexta.")
    nomes = {s["codigo"]: s.get("nome") for s in p.get("servicos") or []}
    diaria = [s["codigo"] for s in p.get("servicos") or [] if ESC.eh_varricao(s.get("nome"))
              and s["codigo"] not in fds and "diari" in ESC._sa(s.get("frequencia"))]
    if diaria:
        out.append(f"O edital pede varrição diária ({', '.join(diaria)}), sem dizer se inclui "
                   "sábado e domingo: confirme com o órgão.")
    if any(x["plano_existente"] and any(ESC.eh_varricao(nomes.get(c)) for c in
                                        x.get("servicos") or [x["servico"]]) for x in planos):
        out.append("Os circuitos do plano atual ficam com os dias de antes: acerte os que são de "
                   "sábado ou domingo.")
    return out


def _sarjeta(A, dec):
    """Medidas de sarjeta: [{"chave", "servico", "lote", "nome", "nota", "campos": [...]}].
    chave "P5" = valores do método, usados na conferência; "1.6|1" = serviço|lote, usados na
    divisão dos circuitos."""
    p = A["perfil"]
    serv = {s["codigo"]: s for s in p.get("servicos") or []}
    presentes = {c for x in A["planos"] for c in x.get("servicos") or [x["servico"]]}
    out = []
    for s in P.SERVICOS_COM_PARAMETROS if A["slu"] else ():
        if s not in presentes:
            continue
        aj = P.parametros_do_perfil(p, s)
        par = VM.parametros(aj)
        salvo = (dec.get("parametros") or {}).get(s) or {}
        out.append({
            "chave": s, "servico": s, "lote": "", "nome": serv[s]["nome"],
            "nota": "Valem na conferência do plano.",
            "campos": [{"nome": x["nome"], "rotulo": x["rotulo"], "tipo": x["tipo"],
                        "opcoes": x["opcoes"], "unidade": x["unidade"], "ajuda": x["ajuda"],
                        "minimo": x["minimo"], "maximo": x["maximo"],
                        "lido": par[x["nome"]], "valor": salvo.get(x["nome"], par[x["nome"]]),
                        "origem": "edital" if x["nome"] in aj else "padrão do método"}
                       for x in VM.PARAMETROS if x["grupo"] == "edital"
                       and x["nome"] != "dias_trabalho_semana"]})      # sempre 5x2 (escala.py)
    todos = dict(A, planos=[{k: v for k, v in x.items() if k != "fazer"} for x in A["planos"]])
    for c, lote, nome in CT.servicos_setorizaveis(todos):
        tipo = DM.tipo_servico(nome)
        if tipo not in SARJETA:
            continue
        par = CT.parametros(A, c, lote)
        lido = DM.padrao(p, c, lote, qtds=_quantidades(A))
        ditos = [f"{VM.PARAMETRO[x['nome']]['rotulo'].lower()}: {x['valor']}"
                 for x in p.get("parametros") or []
                 if x.get("servico") in ("", c) and x.get("nome") in VM.PARAMETRO]
        campos = []
        for k, rot, tp in DM.CAMPOS[tipo]:
            if k not in SARJETA[tipo]:
                continue
            origem = "conta do app"
            if k == "km_mes":
                origem = "edital" if lido.get(k) else "não achei no edital: informe"
            campos.append({"nome": k, "rotulo": rot.split(" (")[0], "ajuda": rot, "unidade": "",
                           "tipo": "inteiro" if tp is int else "decimal", "opcoes": None,
                           "minimo": 1 if k == "lados" else 0, "maximo": 2 if k == "lados" else None,
                           "lido": lido[k], "valor": par[k], "origem": origem})
        out.append({"chave": f"{c}|{lote}", "servico": c, "lote": lote, "nome": nome,
                    "nota": "Valem na divisão dos circuitos."
                            + (f" O edital diz: {'; '.join(ditos)}." if ditos else ""),
                    "campos": campos})
    return out


def _quantidades(A):
    if "_qtds" not in A:
        A["_qtds"] = DM.quantidades_edital(A["pasta"])
    return A["_qtds"]


# ====================================================================== escolhas
def escolhas_de(op):
    """As escolhas no formato guardado, a partir das opções (com o que o usuário mudou)."""
    par, sarjeta = {}, {}
    for s in op["sarjeta"]:
        if "|" in s["chave"]:
            sarjeta[s["chave"]] = {c["nome"]: c["valor"] for c in s["campos"]}
        else:
            par[s["chave"]] = {c["nome"]: c["valor"] for c in s["campos"]
                               if c["valor"] != c["lido"]}
    return {"lotes": [x["lote"] for x in op["lotes"] if x["marcado"]],
            "fazer": {g["grupo"]: dict({k: v["marcado"] for k, v in g["itens"].items()
                                        if v["tem"]}, marcado=g["marcado"])
                      for g in op["grupos"]},
            "recursos": {r["chave"]: list(r["valor"]) for r in op["recursos"]
                         if r["valor"] != r["edital"]},
            "parametros": par, "sarjeta": sarjeta,
            "varricao_seg_sex": op["seg_sex"]["marcado"]}


def aplicar(A, dec):
    """Cópia da análise com as escolhas: planos marcados, o que fazer em cada um e o perfil
    com as quantidades escolhidas. O perfil do edital vai junto em '_perfil_edital'."""
    p = copy.deepcopy(A["perfil"])
    mudados = set()
    for k, r in _chaves_recursos(p):
        if k in (dec.get("recursos") or {}):
            r["diurno"], r["noturno"] = (int(x) for x in dec["recursos"][k])
            mudados.add((r.get("servico"), str(r.get("lote") or ""), r["categoria"]))
    B = dict(A, perfil=p, _perfil_edital=A["perfil"], _recursos_mudados=mudados,
             _parametros=dec.get("parametros") or {}, problemas=list(A["problemas"]))
    B.pop("_setorizados", None)
    if dec.get("varricao_seg_sex"):
        p[ESC.SEG_SEX] = True
        avisos = avisos_seg_sex(p, A["planos"])
        if avisos:
            B["problemas"].append({
                "nivel": CT.ATENCAO, "codigo": "varricao_seg_sex", "planos": [], "acao": "",
                "titulo": "Varrição de segunda a sexta",
                "detalhe": "Escolha feita na tela do edital.", "solucao": " ".join(avisos)})
    lotes = set(dec.get("lotes") or [])
    B["planos"] = []
    for pl in A["planos"]:
        d = (dec.get("fazer") or {}).get(pl["grupo"]) or {}
        fazer = {k: bool(d.get(k, True)) for k in ITENS}
        novo = dict(pl, fazer=fazer, marcado=pl["lote"] in lotes and bool(d.get("marcado", True)))
        novo["osm"] = bool(pl["osm"] and any(fazer[g] for g in GEOMETRIAS))
        B["planos"].append(novo)
    B["lotes_marcados"] = [x for x in A["lotes"] if x in lotes]
    return B


def faltando(op):
    """O que impede de criar (lista de textos)."""
    if not any(x["marcado"] for x in op["lotes"]):
        return ["marque pelo menos um lote"]
    marcados = [g for g in op["grupos"] if g["marcado"]
                and set(g["lotes"]) & {x["lote"] for x in op["lotes"] if x["marcado"]}]
    if not marcados:
        return ["marque pelo menos um plano"]
    vazios = [g["codigo"] or g["nome"] for g in marcados
              if not g["existente"] and not any(v["marcado"] for v in g["itens"].values())]
    return [f"escolha o que fazer em: {', '.join(vazios)}"] if vazios else []


def confirmar(A, dec):
    """Guarda as escolhas. As medidas de sarjeta que o usuário mudou vão para o
    dimensionamento, e um dimensionamento já salvo recebe as quantidades novas da frota."""
    antes = carregar(A["pasta"]).get("recursos") or {}
    agora = dec.get("recursos") or {}
    trocou = {k.split("|")[0] for k in set(antes) | set(agora) if antes.get(k) != agora.get(k)}
    salvo = dict(CT.dimensionamento_salvo(A["pasta"]))
    B = aplicar(A, dec)
    for chave, par in list(salvo.items()):
        c, _, lote = chave.partition("|")
        if c in trocou:
            novo = DM.padrao(B["perfil"], c, lote, qtds=_quantidades(A)) or {}
            # na varrição manual, o nº de equipes é uma medida da tela, não da frota
            salvo[chave] = dict(par, **{k: novo[k] for k in DA_FROTA if k in novo and k in par
                                        and not (k == "equipes" and "varredores" in par)})
    for chave, valores in (dec.get("sarjeta") or {}).items():
        c, _, lote = chave.partition("|")
        par = salvo.get(chave) or DM.padrao(B["perfil"], c, lote, qtds=_quantidades(A))
        # só o que mudou em relação ao que a tela mostrava
        mostrado = CT.parametros(A, c, lote)
        novos = {k: v for k, v in valores.items() if v != mostrado.get(k)}
        if par and novos:       # sem os dias da opção seg a sex, que é aplicada ao ler
            salvo[chave] = DM.converter(dict(DM.atualizar_salvo(par), **novos))
    CT.guardar_escolhas(A["pasta"], {
        "decisoes": {k: v for k, v in dec.items() if k != "sarjeta"},
        "plano_atual": A.get("plano_atual") or "", "dimensionamento": salvo})
    return B
