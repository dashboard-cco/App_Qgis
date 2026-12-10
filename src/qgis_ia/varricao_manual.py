# -*- coding: utf-8 -*-
"""Regras da Varrição Manual (P5) em escala 5x2: o método da Reformulação do P5 (dez/2026).

O texto completo, com o porquê de cada regra, está em docs/regras-varricao-manual.md.
Aqui ficam:
  - os parâmetros (teto, média, distâncias da divisão em circuitos, pontos de apoio);
  - REGRAS: as regras no formato do perfil (planos/perfil.py), para a redação e a conferência;
  - as contas que dá para conferir num plano pronto (actions/slu.py → slu_validar_gdb):
      teto de km por varredor e média geral;
      fechamento das equipes por RA e turno (D1, pares de A3, trios de A2, A1 em seis ou
      dupla de 5 dias), folguistas por grupo de RAs próximas e circuitos avulsos;
      duplas na 5x2 e na 6x1 com os mesmos dias; km por mês;
      circuito espalhado (pedaços longe do corpo);
  - pontos de apoio ligados aos circuitos novos (para os mapas A4 por circuito);
  - versões das listas de duplas (nomes) e o texto do tamanho médio do mapa.
Só a biblioteca padrão; as funções de geometria aceitam geometrias OGR ou shapely, e a de
arquivos usa osgeo.ogr (importado só nela)."""
import math
import os
import re
from collections import defaultdict

# ------------------------------------------------------------------ parâmetros
VARREDORES_POR_EQUIPE = 2         # a equipe é uma dupla
DIAS_POR_DUPLA = 5                # escala 5x2, com a folga intercalada de segunda a sábado
SEMANAS_MES = 4.33                # km por mês = km × dias por semana × 4,33
TETO_KM_VARREDOR = 3.30           # teto liberado (era 3,02; depois 3,15)
TETO_PREFERIDO_KM_VARREDOR = 3.15
MEDIA_ALVO_KM_VARREDOR = 2.88     # média GERAL (não por RA): sarjeta da semana ÷ varredores-dia
ENCOSTA_M = 30.0                  # ruas a até 30 m formam o mesmo bloco
VIZINHA_M = 120.0                 # rua vizinha: até 120 m, sem outra rua do grupo no meio
SALTO_BLOCO_M = 250.0             # pedaço separado do corpo do circuito: só até 250 m
ISOLADO_MAX_M = 700.0             # bloco isolado inteiro: liga ao circuito mais perto, até 700 m
TRAVESSIA_M = 200.0               # divisa de uma travessia: só por ruas de frente a até 200 m
PONTO_BORDA_M = 1.0               # início e fim dentro do polígono, a pelo menos 1 m da borda
SARJETA_LONGE_M = 30.0            # meio-fio a mais de 30 m das ruas do próprio circuito…
SARJETA_MARGEM_M = 10.0           # …e 10 m mais perto da rua de outro circuito do mesmo turno
APOIO_RAIO_M = 30.0               # ponto de apoio: todo circuito cuja área fica a até 30 m
FIAPO_M = 0.6                     # fiapos e espinhos de polígono com menos de 0,6 m
PONTA_M = 3.5                     # pontas que não encostam: prolonga até 3,5 m
PONTA_EIXO_M = 8.0                # ponta solta a até 8 m do eixo de outro circuito = T
RECUO_M = 0.5                     # recuo do eixo para dentro do próprio polígono
CANTEIRO_M = 20.0                 # pista dupla: travessa de até 20 m entre dois cortes
TURMAS_DOMINGO = 3                # domingo em rodízio: cada equipe varre 1 domingo a cada 3
# aviso de circuito espalhado (medido nas linhas da rota; scripts circuitos_espalhados.py)
ESPALHADO = {"pedaco_m": 250.0, "andado_m": 400.0, "afastado_m": 60.0, "afastados": 3,
             "espalhados": 3, "espalhados_m": 800.0, "ruim_m": 150.0}

DIAS = ("seg", "ter", "qua", "qui", "sex", "sáb")
CLASSES = {6: "D1", 3: "A3", 2: "A2", 1: "A1"}
PADROES_A3 = ((1, 0, 1, 0, 1, 0), (0, 1, 0, 1, 0, 1))                       # SQS, TQS
PADROES_A2 = ((1, 0, 0, 1, 0, 0), (0, 1, 0, 0, 1, 0), (0, 0, 1, 0, 0, 1))   # SQ, TS, QS
NOMES_PADRAO = {PADROES_A3[0]: "seg-qua-sex", PADROES_A3[1]: "ter-qui-sáb",
                PADROES_A2[0]: "seg-qui", PADROES_A2[1]: "ter-sex", PADROES_A2[2]: "qua-sáb"}
# limites do plano que fecha nas 3 formas (hoje 6x1, nova 5x2 e nova 6x1)
MAX_AVULSOS = {"A3": 1, "A2": 2, "A1": 4}

# Grupos de RAs próximas que dividem folguista no DF (decisão de 04/12/2026, pela distância
# entre as áreas varridas). RA fora de qualquer grupo fica sozinha.
GRUPOS_FOLGA_DF = {
    "Plano Piloto + Sudoeste + Cruzeiro + Varjão": [1, 22, 11, 23],
    "Lago Norte": [18],
    "Paranoá + Itapoã": [7, 28],
    "Sobradinho I + II + Fercal": [5, 26, 31],
    "Planaltina": [6],
    "São Sebastião": [14],
}

_DOC = "docs/regras-varricao-manual.md (App_Qgis)"


def _r(descricao, tipo, secao):
    return {"descricao": descricao, "tipo": tipo,
            "fonte": {"documento": _DOC, "paginas": secao}}


# Regras no formato do perfil (planos/perfil.py: descricao, tipo, fonte). Não escrever
# "<número> equipes" nos textos: o dimensionamento lê esse padrão nas regras da varrição.
REGRAS = [
    _r("Varrição manual (5x2): a equipe é uma dupla; cada dupla trabalha 5 dias, com a folga "
       "intercalada de segunda a sábado.", "dimensionamento", "1"),
    _r("Varrição manual: km por mês = km de sarjeta × dias por semana × 4,33.",
       "dimensionamento", "1"),
    _r(f"Varrição manual: teto de {TETO_KM_VARREDOR:.2f} km de sarjeta por varredor por dia "
       f"(preferível até {TETO_PREFERIDO_KM_VARREDOR:.2f}); a média GERAL do plano fica o mais "
       f"perto possível da meta (sarjeta da semana ÷ varredores-dia; {MEDIA_ALVO_KM_VARREDOR:.2f} "
       "no lote de referência). A média não é cobrada por RA.", "dimensionamento", "2"),
    _r("Varrição manual: equipes fechadas por RA e por turno, diurno e noturno sem misturar: "
       "D1 em qualquer número; A3 em pares (seg-qua-sex + ter-qui-sáb); A2 em trios (seg-qui, "
       "ter-sex, qua-sáb); A1 em seis (um por dia, de segunda a sábado) ou cinco de segunda a "
       "sexta, como dupla de 5 dias, sem folga a cobrir.", "dimensionamento", "3"),
    _r("Varrição manual: cada equipe de 6 dias tem 1 folga por semana, coberta por um folguista "
       "do mesmo turno, da própria RA ou de RA próxima. Folguistas do grupo = (folgas + dias de "
       "circuito avulso) ÷ 5, arredondado para cima; cada A3 avulso pede um folguista e cabem "
       "dois A2 avulsos num folguista.", "dimensionamento", "3"),
    _r("Varrição manual: o plano tem de fechar também em 6x1 com os mesmos dias: no máximo "
       "1 A3, 2 A2 e 4 A1 avulsos por RA e turno, e a A1 de sábado não passa da A1 do dia útil "
       "mais fraco.", "validacao", "3"),
    _r("Varrição manual: a frequência são os dias da semana do circuito, não só quantos dias. "
       "Depois de enviado ao órgão, nenhuma escala, simulação ou quadro troca o dia de um "
       "circuito.", "validacao", "3"),
    _r("Varrição manual: o circuito fecha dentro da área (RA; áreas próprias quando o órgão "
       "separa), a via inteira fica num só circuito e a sarjeta não é cortada no meio da via.",
       "validacao", "4"),
    _r("Varrição manual: circuito compacto — um bloco de ruas vizinhas (que se encostam até "
       "30 m ou a até 120 m sem outra rua do grupo no meio), sem rua alternada com outro "
       "circuito. Pedaço separado do corpo só até 250 m; os 700 m valem só para ligar um bloco "
       "que já é isolado ao circuito mais perto, nunca para completar km.", "validacao", "4"),
    _r("Varrição manual: barreiras — o circuito não cruza via que a dupla não atravessa com "
       "segurança (no DF, o Eixo Rodoviário e a Estrada Parque Polícia Militar); nas divisas de "
       "uma travessia (L2, W3, L4 Sul) só passa por ruas de frente a até 200 m. A distância em "
       "linha reta não basta.", "validacao", "4"),
    _r("Varrição manual: o meio-fio (sarjeta) acompanha a rua: fica no circuito da rua que ele "
       "acompanha; a troca de circuito na sarjeta só é certa na esquina (meio da rua, fim de rua "
       "e ponta de ilha são erro); balão de retorno num circuito só.", "validacao", "5"),
    _r("Varrição manual: pontos de início e fim na ponta de uma linha do próprio circuito, "
       "dentro do polígono e a pelo menos 1 m da borda.", "validacao", "5"),
    _r("Varrição manual: polígonos sem sobreposição e sem buracos, com a linha de eixo dentro "
       "do próprio polígono; nos cruzamentos, quem segue pelo cruzamento fica com ele (se os "
       "dois seguem, a via mais longa).", "validacao", "5"),
    _r("Varrição manual: pedaço do circuito do outro lado de um braço de lago não vale (não se "
       "atravessa a água); rua com circuito de dia e de noite pode ter o eixo de um dentro do "
       "polígono do outro.", "validacao", "5"),
    _r("Varrição manual: domingo — folguistas do domingo = pessoas do domingo ÷ 5; faixas "
       "varridas em domingos alternados contam metade do km do mês.", "dimensionamento", "6"),
    _r("Varrição manual: mapa A4 por circuito (uma página por circuito), com os pontos de apoio "
       "do próprio circuito; cada ponto de apoio vai para todo circuito cuja área fica a até "
       "30 m, ou para o mais perto. Tamanho médio = média por varredor × 2.", "formato", "8"),
    _r("Varrição manual: o plano novo sai de uma cópia inteira do plano original (mantém "
       "domínios, apelidos e tabelas); só as feições que mudam são editadas, com cópia de "
       "segurança antes de cada gravação.", "formato", "9"),
]


# ------------------------------------------------------------------ contas simples
def dias_semana(dias):
    """Os 6 valores de segunda a sábado (0/1). Aceita 6 ou 7 valores (o 7º é o domingo)."""
    v = [1 if (d or 0) else 0 for d in list(dias)[:6]]
    return tuple(v + [0] * (6 - len(v)))


def classe(dias):
    """'D1', 'A3', 'A2', 'A1' ou None (domingo só, ou 4 e 5 dias, fora do método)."""
    return CLASSES.get(sum(dias_semana(dias)))


def km_mes(km, dias_por_semana, semanas=SEMANAS_MES):
    return km * dias_por_semana * semanas


def km_por_varredor(km_sarjeta, varredores=VARREDORES_POR_EQUIPE):
    return km_sarjeta / float(varredores)


def media_alvo(km_semana, duplas, dias_por_dupla=DIAS_POR_DUPLA,
               varredores=VARREDORES_POR_EQUIPE):
    """Meta de km por varredor: sarjeta da semana ÷ (varredores × duplas × dias de cada dupla)."""
    return km_semana / float(varredores * duplas * dias_por_dupla)


def tamanho_medio_texto(media_varredor, varredores=VARREDORES_POR_EQUIPE):
    """Texto do mapa A4: a média por varredor (2 casas) × 2, ex.: 2,89 → 'TAMANHO MÉDIO GERAL:
    5,78 km' (pedido do usuário em 10/12/2026)."""
    v = round(round(media_varredor, 2) * varredores, 2)
    return f"TAMANHO MÉDIO GERAL: {v:.2f} km".replace(".", ",")


def folguistas_domingo(pessoas_domingo, dias_trabalho=DIAS_POR_DUPLA):
    """Pessoas que só cobrem na semana a folga de quem varreu no domingo: pessoas do domingo
    ÷ 5 na 5x2 (÷ 6 na 6x1), arredondado para cima."""
    return int(math.ceil(pessoas_domingo / float(dias_trabalho)))


def km_mes_domingo(km, alterna=False, semanas=SEMANAS_MES):
    """Domingo: todo domingo = km × 4,33; faixa em domingos alternados = metade."""
    return km * semanas / (2.0 if alterna else 1.0)


def unidade_km(valores):
    """Fator para km: o plano do edital grava a sarjeta em metros, o plano atual em km.
    Mediana acima de 50 = metros."""
    v = sorted(x for x in valores if x)
    if not v:
        return 1.0
    return 0.001 if v[len(v) // 2] > 50 else 1.0


# ------------------------------------------------------------------ fechamento 5x2
def _grupo_de(ra, grupos_folga):
    for nome, ras in (grupos_folga or {}).items():
        if ra in ras:
            return nome
    return f"RA {ra}"


def fechar(circuitos, grupos_folga=None, teto=TETO_KM_VARREDOR, efetivo=None,
           varredores=VARREDORES_POR_EQUIPE):
    """Fecha as equipes de um plano pronto (os dias de cada circuito já valem).

    circuitos: [{"codigo", "ra", "turno" ('Diurno'/'Noturno'), "dias" (seg..sáb[, dom]),
                 "km" (sarjeta da equipe, em km)}]
    grupos_folga: {nome: [RAs]} que dividem folguista; RA fora de grupo fica sozinha.
    efetivo: {turno: duplas disponíveis} (opcional).
    Devolve dict com 'linhas' (por RA e turno), 'turnos', 'acima' (circuitos acima do teto),
    'fora' (circuitos fora do método), 'avisos', 'media' e 'n'."""
    Q = {}
    acima, fora, domingo = [], [], []
    for c in circuitos:
        d = dias_semana(c.get("dias") or ())
        n = sum(d)
        turno = "Noturno" if str(c.get("turno") or "").lower().startswith("not") else "Diurno"
        km = float(c.get("km") or 0.0)
        if n == 0:
            domingo.append(c.get("codigo"))
            continue
        if km > varredores * teto + 1e-6:
            acima.append({"codigo": c.get("codigo"), "km": round(km, 3),
                          "km_varredor": round(km / varredores, 3)})
        q = Q.setdefault((c.get("ra"), turno), dict(
            D1=0, A3=defaultdict(int), A2=defaultdict(int), A1=[0] * 6, fora=0,
            km=[], n=0, dias=0, Wd=0.0))
        q["n"] += 1
        q["dias"] += n
        q["Wd"] += km * n
        q["km"].append(km / varredores)
        if n == 6:
            q["D1"] += 1
        elif n == 3:
            q["A3"][d] += 1
        elif n == 2:
            q["A2"][d] += 1
        elif n == 1:
            q["A1"][d.index(1)] += 1
        else:
            q["fora"] += 1
            fora.append({"codigo": c.get("codigo"), "dias": n})

    avisos, linhas = [], []
    for (ra, turno), q in sorted(Q.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        nome = f"RA {ra} {turno}"
        a3 = [q["A3"].get(p, 0) for p in PADROES_A3]
        a2 = [q["A2"].get(p, 0) for p in PADROES_A2]
        a3_fora = sum(q["A3"].values()) - sum(a3)
        a2_fora = sum(q["A2"].values()) - sum(a2)
        for k, nm in ((a3_fora, "A3"), (a2_fora, "A2")):
            if k:
                avisos.append(f"{nome}: {k} {nm} com dias fora do padrão (A3: seg-qua-sex ou "
                              "ter-qui-sáb; A2: seg-qui, ter-sex ou qua-sáb)")
        pares, trios = min(a3), min(a2)
        x3 = sum(a3) - 2 * pares + a3_fora
        x2 = sum(a2) - 3 * trios + a2_fora
        a1 = q["A1"]
        m = min(a1[:5])
        sab = a1[5]
        if sab > m:
            avisos.append(f"{nome}: A1 de sábado ({sab}) maior que a do dia útil mais fraco "
                          f"({m}); por dia: {a1}")
            sab = m
        b = m - sab                                     # duplas de 5 dias (seg a sex)
        r1 = sum(a1[:5]) - 5 * m + (a1[5] - sab)        # A1 avulsos
        for k, nm in ((x3, "A3"), (x2, "A2"), (r1, "A1")):
            if k > MAX_AVULSOS[nm]:
                avisos.append(f"{nome}: {k} {nm} avulsos (máximo {MAX_AVULSOS[nm]} para fechar "
                              "nas 3 formas)")
        P = q["D1"] + pares + trios + sab
        linhas.append(dict(
            ra=ra, turno=turno, grupo=_grupo_de(ra, grupos_folga), circuitos=q["n"],
            D1=q["D1"], A3=sum(q["A3"].values()), A2=sum(q["A2"].values()), A1=sum(a1),
            a3=a3, a2=a2, a1=list(a1), fora=q["fora"],
            equipes_6dias=P, duplas_5dias=b, avulsos_a3=x3, avulsos_a2=x2, avulsos_a1=r1,
            dias_avulso=3 * x3 + 2 * x2 + r1, circuito_dias=q["dias"],
            media=round(q["Wd"] / (varredores * q["dias"]), 3),
            menor=round(min(q["km"]), 3), maior=round(max(q["km"]), 3), _Wd=q["Wd"]))

    turnos = {}
    for turno in ("Diurno", "Noturno"):
        L = [x for x in linhas if x["turno"] == turno]
        if not L:
            continue
        grupos = []
        for g in sorted({x["grupo"] for x in L}):
            G = [x for x in L if x["grupo"] == g]
            p = sum(x["equipes_6dias"] for x in G)
            dv = sum(x["dias_avulso"] for x in G)
            x3 = sum(x["avulsos_a3"] for x in G)
            x2 = sum(x["avulsos_a2"] for x in G)
            f = int(math.ceil((p + dv) / 5.0))
            minimo = x3 + int(math.ceil(x2 / 2.0))
            if minimo > f:
                avisos.append(f"{turno} – {g}: avulsos demais para {f} folguista(s) (A3 {x3}, "
                              f"A2 {x2}); precisa de {minimo}")
                f = minimo
            # 6x1 com os mesmos dias: uma dupla por circuito no dia mais cheio do grupo
            por_dia = [0] * 6
            for c in circuitos:
                if _grupo_de(c.get("ra"), grupos_folga) == g and (
                        "Noturno" if str(c.get("turno") or "").lower().startswith("not")
                        else "Diurno") == turno:
                    for i, v in enumerate(dias_semana(c.get("dias") or ())):
                        por_dia[i] += v
            grupos.append(dict(grupo=g, folgas=p, dias_avulso=dv, folguistas=f,
                               dias_livres=5 * f - p - dv, duplas_6x1=max(por_dia),
                               por_dia=por_dia))
        P = sum(x["equipes_6dias"] for x in L)
        B = sum(x["duplas_5dias"] for x in L)
        F = sum(g["folguistas"] for g in grupos)
        dias = sum(x["circuito_dias"] for x in L)
        t = dict(equipes_6dias=P, duplas_5dias=B, folguistas=F, duplas=P + B + F,
                 duplas_6x1=sum(g["duplas_6x1"] for g in grupos),
                 circuitos=sum(x["circuitos"] for x in L), circuito_dias=dias,
                 media=round(sum(x["_Wd"] for x in L) / (varredores * dias), 3),
                 grupos=grupos)
        if efetivo and turno in efetivo:
            t["efetivo"] = efetivo[turno]
            if t["duplas"] > efetivo[turno]:
                avisos.append(f"{turno}: precisa de {t['duplas']} duplas e o efetivo é "
                              f"{efetivo[turno]}")
        turnos[turno] = t
    Wt = sum(x["_Wd"] for x in linhas)
    dt = sum(x["circuito_dias"] for x in linhas)
    for x in linhas:
        x.pop("_Wd")
    if acima:
        avisos.append(f"{len(acima)} circuito(s) acima do teto de {teto:.2f} km por varredor")
    return dict(linhas=linhas, turnos=turnos, acima=acima, fora=fora, domingo=domingo,
                avisos=avisos, n=sum(x["circuitos"] for x in linhas),
                media=round(Wt / (varredores * dt), 3) if dt else 0.0,
                # sem arredondar: o texto do tamanho médio arredonda uma vez só (2 casas)
                media_exata=Wt / (varredores * dt) if dt else 0.0)


# ------------------------------------------------------------------ geometria
def _dist(a, b):
    f = getattr(a, "distance", None) or getattr(a, "Distance")
    return float(f(b))


def _tamanho(g):
    for nome in ("area", "Area", "length", "Length"):
        v = getattr(g, nome, None)
        if v is not None:
            v = v() if callable(v) else v
            if v:
                return float(v)
    return 0.0


def partes(g):
    """Partes de uma geometria OGR (multi ou simples, com curvas) ou shapely."""
    if g is None:
        return []
    if hasattr(g, "GetGeometryCount"):            # OGR
        if g.HasCurveGeometry():
            g = g.GetLinearGeometry()
        nome = g.GetGeometryName().upper()
        if nome.startswith("MULTI") or nome == "GEOMETRYCOLLECTION":
            return [g.GetGeometryRef(i).Clone() for i in range(g.GetGeometryCount())]
        return [g.Clone()]
    return list(getattr(g, "geoms", [g]))


def _caixa(g):
    """(xmin, ymin, xmax, ymax) de geometria OGR ou shapely."""
    if hasattr(g, "GetEnvelope"):
        x0, x1, y0, y1 = g.GetEnvelope()
        return x0, y0, x1, y1
    return tuple(g.bounds)


def espalhado(geoms, encosta=ENCOSTA_M, lim=None):
    """Aviso de circuito espalhado, igual ao da Reformulação do P5. geoms: as linhas da rota do
    circuito (ou as partes delas). Pedaço = linhas que se encostam (até `encosta` m). A dupla
    anda de pedaço em pedaço pelo elo mais curto, a partir do pedaço mais comprido.
    Marca o circuito quando:
      - algum pedaço fica a mais de 250 m do resto; ou
      - anda mais de 400 m no total entre pedaços; ou
      - tem 4 pedaços ou mais com mais de 60 m entre eles; ou
      - tem 3 pedaços ou mais e se espalha por mais de 800 m; ou
      - anda até um pedaço mais do que o comprimento dele (e mais de 150 m).
    Devolve dict(pedacos, saltos [(metros, comprimento do pedaço)], andado, maior_salto,
    extensao, motivos); motivos vazio = circuito compacto."""
    lim = dict(ESPALHADO, **(lim or {}))
    gs = [g for g in geoms if g is not None and _tamanho(g) > 0]
    n = len(gs)
    pai = list(range(n))

    def raiz(i):
        while pai[i] != i:
            pai[i] = pai[pai[i]]
            i = pai[i]
        return i
    D = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            D[i][j] = D[j][i] = _dist(gs[i], gs[j])
            if D[i][j] <= encosta:
                pai[raiz(i)] = raiz(j)
    grupos = defaultdict(list)
    for i in range(n):
        grupos[raiz(i)].append(i)
    # pedaços do mais comprido para o mais curto
    P = sorted(grupos.values(), key=lambda b: -sum(_tamanho(gs[a]) for a in b))
    k = len(P)
    comp = [sum(_tamanho(gs[a]) for a in b) for b in P]
    dP = [[min(D[a][b] for a in P[i] for b in P[j]) if i != j else 0.0 for j in range(k)]
          for i in range(k)]
    saltos = []           # (metros até o resto, comprimento do pedaço), na ordem do caminho
    dentro, fora = [0], list(range(1, k))
    while fora:
        d, i = min(((dP[i][j], i) for i in fora for j in dentro), key=lambda t: t[0])
        saltos.append((round(d, 1), round(comp[i], 1)))
        dentro.append(i)
        fora.remove(i)
    andado = sum(s[0] for s in saltos)
    maior = max((s[0] for s in saltos), default=0.0)
    ext = 0.0
    if k >= lim["espalhados"]:
        cx = [_caixa(gs[a]) for b in P for a in b]
        ext = max(max(c[2] for c in cx) - min(c[0] for c in cx),
                  max(c[3] for c in cx) - min(c[1] for c in cx))
    longos = [s for s in saltos if s[0] > lim["afastado_m"]]
    ruins = [s for s in saltos if s[0] > lim["ruim_m"] and s[0] > s[1]]
    motivos = []
    if maior > lim["pedaco_m"]:
        motivos.append(f"pedaço a {maior:.0f} m do resto (limite {lim['pedaco_m']:.0f} m)")
    if andado > lim["andado_m"]:
        motivos.append(f"anda {andado:.0f} m entre pedaços (limite {lim['andado_m']:.0f} m)")
    if len(longos) >= lim["afastados"]:
        motivos.append(f"{len(longos) + 1} pedaços afastados (mais de "
                       f"{lim['afastado_m']:.0f} m entre eles)")
    if ext > lim["espalhados_m"]:
        motivos.append(f"espalhado por {ext:.0f} m")
    if ruins:
        d, c = max(ruins)
        motivos.append(f"anda {d:.0f} m para fazer {c:.0f} m de via")
    return dict(pedacos=k, saltos=saltos, andado=round(andado, 1), maior_salto=round(maior, 1),
                extensao=round(ext, 1), motivos=motivos)


def distancia_borda(ponto, poligono):
    """Distância do ponto até a borda do polígono (OGR ou shapely)."""
    borda = poligono.GetBoundary() if hasattr(poligono, "GetBoundary") else poligono.boundary
    return _dist(ponto, borda)


# ------------------------------------------------------------------ pontos de apoio
def ligar_pontos_apoio(lugares, areas, raio=APOIO_RAIO_M):
    """Liga cada ponto de apoio aos circuitos novos.

    lugares: [(chave, geometria do ponto)]; a chave junta o que é o mesmo lugar (mesma posição
             e mesmo nome — use chave_lugar).
    areas: {codigo do circuito: geometria da área}.
    Regra: o lugar vai para TODO circuito cuja área fica a até `raio` m; se nenhuma fica, vai
    para o circuito mais perto. Devolve [(chave, codigo, distância)] e, à parte, os lugares
    que ficaram longe (acima do raio)."""
    vistos, out, longe = set(), [], []
    cods = list(areas)
    for chave, p in lugares:
        if chave in vistos:
            continue
        vistos.add(chave)
        dist = sorted((_dist(areas[c], p), c) for c in cods)
        if not dist:
            continue
        alvo = [(d, c) for d, c in dist if d <= raio] or [dist[0]]
        if alvo[0][0] > raio:
            longe.append((chave, alvo[0][1], round(alvo[0][0], 1)))
        out.extend((chave, c, round(d, 1)) for d, c in alvo)
    return out, longe


def chave_lugar(x, y, nome):
    """Mesmo lugar = mesma posição (0,1 m) e mesmo nome (sem diferença de maiúsculas)."""
    return (round(x, 1), round(y, 1), str(nome or "").strip().lower())


def pontos_apoio_por_circuito(entrada, plano, saida, raio=APOIO_RAIO_M,
                              camada_areas="lm_area_circuito_planejado",
                              campo_codigo="codigo_circuito", campo_nome="ESTABELECI",
                              campo_circuito="CIRCUITO"):
    """Arquivo de pontos de apoio para os mapas A4: um registro por circuito novo (regra de
    ligar_pontos_apoio). Mantém os campos de entrada; `campo_circuito` recebe o código novo e
    ganha CIRC_ANT (código antigo) e DIST_M (distância à área). Só lê o plano.
    Devolve dict(lugares, registros, circuitos_com_ponto, circuitos, longe, saida)."""
    from osgeo import ogr
    de = ogr.Open(entrada)
    if de is None:
        raise ValueError(f"Não abriu os pontos de apoio: {entrada}")
    la = de.GetLayer()
    dfn = la.GetLayerDefn()
    nomes = [dfn.GetFieldDefn(i).GetName() for i in range(dfn.GetFieldCount())]
    lug, atr = [], {}
    for f in la:
        g = f.GetGeometryRef()
        if g is None:
            continue
        nome = f.GetField(campo_nome) if campo_nome in nomes else ""
        k = chave_lugar(g.GetX(), g.GetY(), nome)
        if k not in atr:
            atr[k] = (g.Clone(), {c: f.GetField(c) for c in nomes})
            lug.append((k, atr[k][0]))
    dp = ogr.Open(plano, 0)
    if dp is None or dp.GetLayerByName(camada_areas) is None:
        raise ValueError(f"Não achou {camada_areas} em {plano}")
    areas = {}
    for f in dp.GetLayerByName(camada_areas):
        g = f.GetGeometryRef()
        c = f.GetField(campo_codigo)
        if g is None or c is None:
            continue
        g = g.Clone()
        areas[c] = areas[c].Union(g) if c in areas else g
    ligs, longe = ligar_pontos_apoio(lug, areas, raio)
    drv = ogr.GetDriverByName("GPKG" if saida.lower().endswith(".gpkg") else "ESRI Shapefile")
    if os.path.exists(saida):
        drv.DeleteDataSource(saida)
    ds = drv.CreateDataSource(saida)
    opc = [] if saida.lower().endswith(".gpkg") else ["ENCODING=UTF-8"]
    lo = ds.CreateLayer(os.path.splitext(os.path.basename(saida))[0], la.GetSpatialRef(),
                        ogr.wkbPoint, options=opc)
    for i in range(dfn.GetFieldCount()):
        lo.CreateField(dfn.GetFieldDefn(i))
    if campo_circuito not in nomes:
        lo.CreateField(ogr.FieldDefn(campo_circuito, ogr.OFTInteger64))
    for nome, tipo in (("CIRC_ANT", ogr.OFTInteger64), ("DIST_M", ogr.OFTReal)):
        fd = ogr.FieldDefn(nome, tipo)
        if tipo == ogr.OFTReal:
            fd.SetWidth(10)
            fd.SetPrecision(1)
        lo.CreateField(fd)
    por = defaultdict(int)
    for k, c, d in ligs:
        g, at = atr[k]
        f = ogr.Feature(lo.GetLayerDefn())
        f.SetGeometry(g)
        for campo, v in at.items():
            if v is not None:
                f.SetField(campo, v)
        ant = at.get(campo_circuito)
        f.SetField(campo_circuito, int(c))
        try:
            if ant is not None:
                f.SetField("CIRC_ANT", int(ant))
        except (TypeError, ValueError):
            pass
        f.SetField("DIST_M", d)
        lo.CreateFeature(f)
        por[c] += 1
    ds = None
    return dict(lugares=len(lug), registros=len(ligs), circuitos_com_ponto=len(por),
                circuitos=len(areas), longe=longe, saida=saida)


# ------------------------------------------------------------------ listas de duplas
def listas_validas(arquivos, mtime=os.path.getmtime):
    """Versões de uma mesma lista ('X.pdf' e 'X (1).pdf', sem diferença de maiúsculas): vale
    só a mais nova (data do arquivo). Devolve as válidas da mais antiga para a mais nova, para
    a mais nova ser lida por último."""
    grupos = {}
    for a in arquivos:
        base = re.sub(r"\s*\(\d+\)(?=\.[^.]+$)", "", os.path.basename(a).lower())
        if base not in grupos or mtime(a) > mtime(grupos[base]):
            grupos[base] = a
    return sorted(grupos.values(), key=mtime)


def juntar_listas(listas):
    """listas: [(tipo 'pdf'/'xlsx', {VM: dados})], cada uma já da mais antiga para a mais nova.
    O PDF ganha da planilha; entre arquivos do mesmo tipo, vale o lido por último."""
    out, origem = {}, {}
    for prioridade in ("xlsx", "pdf"):
        for tipo, dados in listas:
            if tipo == prioridade:
                for vm, v in dados.items():
                    out[vm] = v
                    origem[vm] = tipo
    return out, origem


def chave_vm(texto):
    """'VM 18', 'vm018', 'VM-18' → 'VM018' (3 algarismos)."""
    m = re.search(r"(\d+)", str(texto or ""))
    return f"VM{int(m.group(1)):03d}" if m else None
