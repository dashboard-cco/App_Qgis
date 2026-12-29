# -*- coding: utf-8 -*-
"""Escala de trabalho dos planos: 5x2 em todos os editais (decisão do usuário, 2026-12-29).

Cada pessoa trabalha 5 dias e folga 2 por semana: 42 h por semana, 8h24 por dia (a mesma conta
da escala da coleta e da varrição mecanizada). O SERVIÇO continua nos dias que o edital pede
(ex.: segunda a sábado): quem folga num desses dias é coberto por um folguista.

Varrição de segunda a sexta (opção do usuário na tela do edital, 2026-12-29): todos trabalham os
mesmos 5 dias e folgam no sábado e no domingo, então a varrição não tem folguista. A escolha vai
na cópia do perfil usada para criar os planos (chave SEG_SEX), nunca no perfil do edital.

O perfil lido do edital não muda: aqui se tira dele a versão em 5x2 (turnos com a jornada nova,
folguistas). Sem QGIS e sem interface.
"""
import json
import math
import re
import unicodedata

NOME = "5x2"
DIAS_TRABALHO = 5
HORAS_SEMANA = 42.0
JORNADA_H = HORAS_SEMANA / DIAS_TRABALHO          # 8,4 h = 8h24
JORNADA_MIN = int(round(JORNADA_H * 60))
JORNADA_ANTIGA_H = 7.33                           # o padrão do app até 28/12/2026 (6 dias, 44 h)
INTERVALO_MIN = 60
SEG_SEX = "_varricao_seg_sex"                     # no perfil: a varrição é de segunda a sexta
DIAS_SEG_SEX = 5
DIAS_MES_SEG_SEX = 22                             # 5 dias × 4,33 semanas


def hhmm(minutos):
    m = int(round(minutos)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def texto_jornada():
    return f"{JORNADA_MIN // 60}h{JORNADA_MIN % 60:02d}"


def _min(v):
    m = re.match(r"\s*(\d{1,2})\s*[:hH]\s*(\d{2})?", str(v or ""))
    return int(m.group(1)) * 60 + int(m.group(2) or 0) if m else None


# ====================================================================== turnos
def adaptar_turno(t):
    """Turno do edital em 5x2: mesmo início e mesmo intervalo, jornada de 8h24 e o fim que
    resulta. Turno sem jornada no edital fica como está (não dá para saber o intervalo)."""
    jor = _min(t.get("jornada"))
    if not jor or jor == JORNADA_MIN:
        return dict(t)
    novo = dict(t, jornada=hhmm(JORNADA_MIN))
    ini, fim = _min(t.get("inicio")), _min(t.get("fim"))
    if ini is not None and fim is not None:
        intervalo = (fim - ini) % 1440 - jor
        if not 0 <= intervalo <= 180:
            intervalo = INTERVALO_MIN
        novo["fim"] = hhmm(ini + JORNADA_MIN + intervalo)
    return novo


def turnos(p):
    """Os turnos do perfil, já em 5x2."""
    return [adaptar_turno(t) for t in (p or {}).get("turnos") or []]


def outra_escala(p):
    """O que o edital diz que é diferente da 5x2 de 42 h (lista de textos curtos)."""
    p = p or {}
    out = []
    jor = sorted({_min(t.get("jornada")) for t in p.get("turnos") or []} - {None, 0, JORNADA_MIN})
    if jor:
        out.append("jornada de " + ", ".join(f"{j // 60}h{j % 60:02d}" for j in jor))
    txt = json.dumps([p.get(k) for k in ("regras", "turnos", "equipes", "recursos", "parametros",
                                         "pendencias")], ensure_ascii=False)
    achou = {f"{a}x{b}" for a, b in re.findall(r"(?<!\d)(6|12)\s*[xX×]\s*(1|36)(?!\d)", txt)}
    out += [f"escala {x}" for x in sorted(achou & {"6x1", "12x36"})]
    for x in p.get("parametros") or []:
        if x.get("nome") == "dias_trabalho_semana" and \
                re.match(r"\s*[467]\b(?!\s*[xX])", str(x.get("valor") or "")):
            out.append(f"{str(x['valor']).strip()} dias de trabalho por semana")
    return out


# ====================================================================== varrição seg a sex
def _sa(s):
    return unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()


def eh_varricao(nome):
    """Serviço de varrição (manual ou mecanizada). A de feiras e eventos fica nos dias deles."""
    n = _sa(nome)
    return "varri" in n and "feira" not in n and "evento" not in n


def seg_a_sex(p, servico):
    """O usuário escolheu a varrição de segunda a sexta e este serviço (código) é de varrição?"""
    return bool((p or {}).get(SEG_SEX)) and any(
        s.get("codigo") == servico and eh_varricao(s.get("nome")) for s in p.get("servicos") or [])


def varricao_no_fim_de_semana(p):
    """Códigos dos serviços de varrição em que o edital fala em sábado ou domingo."""
    p = p or {}
    pad = re.compile(r"sabado|doming|fi[mn]s? de semana|continu|todos os dias|"
                     r"\b[67]\s*(?:\([a-z]+\)\s*)?(?:x|dias|vezes)\b")
    out = []
    for s in p.get("servicos") or []:
        if not eh_varricao(s.get("nome")):
            continue
        c = s.get("codigo")
        if pad.search(_sa(s.get("frequencia"))) or any(
                r.get("servico") == c and r.get("domingo") for r in p.get("recursos") or []):
            out.append(c)
    return out


# ====================================================================== o edital não é claro
_DIAS_CLAROS = re.compile(r"diari|\d\s*x\b|vezes|semanal|alternad|segunda|sabado|doming|continu|"
                          r"fi[mn]s? de semana|todos os dias|dias (?:por|na|da) semana|dias uteis")
_PESSOAL_CLARO = re.compile(
    r"(?:posto|equipe|funcionari|varredor|trabalhador|empregado|pessoa|pessoal|gari)[^.;]{0,60}"
    r"(?:por dia|por turno|em cada turno|diariamente|simultane)")


def _servico(p, codigo):
    return next((s for s in (p or {}).get("servicos") or [] if s.get("codigo") == codigo), {})


def dias_claros(p, codigo):
    """O edital diz em que dias (ou quantas vezes) é a varrição deste serviço?"""
    s = _servico(p, codigo)
    if _DIAS_CLAROS.search(_sa(s.get("frequencia"))):
        return True

    def tipo(t):
        return ("manual" in t, "mecaniz" in t, bool(re.search(r"praca|parque|feira", t)))
    meu = tipo(_sa(s.get("nome")))
    return any("varri" in d and tipo(d) == meu and _DIAS_CLAROS.search(d)
               for d in (_sa(r.get("descricao")) for r in p.get("regras") or []))


def pessoal_claro(p):
    """O edital diz que a quantidade de pessoal é a de cada dia ou turno?"""
    return any(_PESSOAL_CLARO.search(_sa(r.get("descricao"))) for r in p.get("regras") or [])


def observacoes(p, codigo, pessoal=True):
    """O que o edital não deixa claro neste serviço e como o app fez (lista de frases).
    pessoal=False: o pessoal veio do quadro da empresa, não do edital."""
    p = p or {}
    if str((p.get("_meta") or {}).get("origem") or "").startswith("perfil pronto"):
        return []                                 # não veio da leitura dos documentos
    s, out = _servico(p, codigo), []
    marcado = seg_a_sex(p, codigo)
    if eh_varricao(s.get("nome")):
        if marcado and codigo in varricao_no_fim_de_semana(p):
            out.append("O edital pede a varrição também no sábado ou no domingo; o plano está de "
                       "segunda a sexta.")
        elif marcado and "diari" in _sa(s.get("frequencia")):
            out.append("O edital pede varrição diária, sem dizer se inclui sábado e domingo; o "
                       "plano está de segunda a sexta.")
        if not dias_claros(p, codigo):
            out.append("O edital não deixa claros os dias da varrição; "
                       + ("o plano está de segunda a sexta." if marcado else
                          "foram usados os dias calculados pelo app."))
    if pessoal and not marcado and not pessoal_claro(p) and any(
            r.get("servico") == codigo and r.get("categoria") == "pessoal"
            for r in p.get("recursos") or []):
        out.append("O edital não deixa claro se a quantidade de pessoal é por dia ou o total da "
                   "equipe; foi considerada por dia, com os folguistas à parte.")
    return out


def texto_observacoes(p, codigo, pessoal=True):
    obs = observacoes(p, codigo, pessoal)
    return f"Observação: {' '.join(obs)} Confirmar com o órgão." if obs else ""


# ====================================================================== pessoal
def folguistas(postos):
    """Folguistas para cobrir a folga de segunda a sábado de 'postos' pessoas por dia: 1 para
    cada 5. Também é a conta do domingo: quem trabalha nele folga mais um dia na semana."""
    n = max(0, int(postos or 0))
    return math.ceil(n / DIAS_TRABALHO)


def eh_folguista(funcao):
    return "folguista" in str(funcao or "").lower()


def frase():
    return (f"Escala {NOME}: cada pessoa trabalha {DIAS_TRABALHO} dias e folga 2 por semana "
            f"({HORAS_SEMANA:.0f} h por semana, {texto_jornada()} por dia)")


def frase_seg_sex():
    return ("Varrição de segunda a sexta: todos folgam no sábado e no domingo, sem folguistas")


def texto_pessoal(linhas, domingo=False, seg_sex=False):
    """Texto dos folguistas para a seção de pessoal. linhas: [{"funcao", "turno",
    "quantidade"}] = postos por dia. '' se já houver folguista na lista (quadro da empresa)."""
    linhas = [x for x in linhas if int(x.get("quantidade") or 0) > 0]
    if not linhas or any(eh_folguista(x.get("funcao")) for x in linhas):
        return ""
    if seg_sex:
        return f"{frase()}. {frase_seg_sex()}."
    partes = [f"{x['funcao']}: {folguistas(x['quantidade'])}"
              + (f" ({x['turno'].lower()})" if x.get("turno") else "") for x in linhas]
    postos = sum(int(x["quantidade"]) for x in linhas)
    total = postos + sum(folguistas(x["quantidade"]) for x in linhas)
    txt = (f"{frase()}. As quantidades acima são os postos de cada dia; as folgas são cobertas "
           f"por folguistas, 1 para cada {DIAS_TRABALHO} postos.\n"
           f"Folguistas — {'; '.join(partes)}.\n"
           f"Total com folguistas: {total} pessoas ({postos} postos + {total - postos} "
           "folguistas).")
    if domingo:
        txt += (f"\nQuem trabalha no domingo folga em outro dia: para cada {DIAS_TRABALHO} "
                "pessoas escaladas no domingo, mais 1 folguista na semana.")
    return txt
