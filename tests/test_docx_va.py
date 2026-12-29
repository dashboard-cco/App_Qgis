# -*- coding: utf-8 -*-
"""O que o Word corta no .docx: figura em parágrafo com altura de linha exata, nome do órgão e
título no cabeçalho, total de km na tabela dos circuitos."""
import os
import re
import struct
import sys
import tempfile
import zipfile
import zlib

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "qgis_ia")
sys.path[:0] = [SRC, os.path.join(SRC, "actions")]
import criar_todos as CT  # noqa: E402
import dimensionamento as DM  # noqa: E402
import docx_va as DV  # noqa: E402

FALHAS = []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        FALHAS.append(msg)


def png(caminho, w, h):
    def parte(tipo, dados):
        return (struct.pack(">I", len(dados)) + tipo + dados
                + struct.pack(">I", zlib.crc32(tipo + dados)))
    with open(caminho, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + parte(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                + parte(b"IDAT", zlib.compress((b"\0" + b"\x80" * w) * h)) + parte(b"IEND", b""))
    return caminho


def figuras(xml):
    return [p for p in re.findall(r"<w:p>.*?</w:p>", xml, re.S) if "<w:drawing" in p]


with tempfile.TemporaryDirectory() as tmp:
    logo = png(os.path.join(tmp, "logo.png"), 240, 200)
    mapa = png(os.path.join(tmp, "mapa.png"), 400, 300)
    arq = DV.gerar({"saida": os.path.join(tmp, "t.docx"), "logo": logo,
                    "cabecalho": {"linha1": "a", "linha2": "b", "linha3": "c"},
                    "blocos": [{"tipo": "paragrafo", "texto": "x"},
                               {"tipo": "imagem", "arquivo": mapa, "legenda": "Mapa"}]})
    with zipfile.ZipFile(arq) as z:
        partes = {"logo do cabeçalho": z.read("word/header1.xml").decode("utf-8"),
                  "imagem do texto": z.read("word/document.xml").decode("utf-8")}
        check('w:lineRule="exact"' in z.read("word/styles.xml").decode("utf-8"),
              "o texto padrão segue com altura exata")
    for nome, xml in partes.items():
        figs = figuras(xml)
        check(len(figs) == 1, f"{nome}: uma figura")
        check(all('w:lineRule="auto"' in p for p in figs), f"{nome}: a linha cresce com a figura")

    orgao = "Prefeitura Municipal de Cidade Inventada – Secretaria Municipal de Serviços Urbanos e Obras (SMSUO)"
    titulo = "Mapeamento das áreas de difícil acesso e setorização da coleta seletiva"
    arq = CT._docx(os.path.join(tmp, "p.docx"), {"contrato": {"orgao": orgao, "titulo": "Edital 1"}},
                   {"servico": "S1", "nome": "Plano", "lote": 1}, "Empresa", [], {}, "", None,
                   titulo=titulo)
    with zipfile.ZipFile(arq) as z:
        cab = z.read("word/header1.xml").decode("utf-8")
    check(orgao in cab and titulo in cab, "cabeçalho com o órgão e o título inteiros")

DM.resumo_parametros = lambda par: []
for tipo in ("coleta", "varricao", "outro"):
    circ = [{"codigo": "C1", "nome": "Centro", "turno": "Diurno", "km": 12345.6, "km_desloc": 1234.5}]
    b = CT._blocos_circuitos({"1.1": {"plano": {"par": {}, "km_vias": 12345.6}, "circuitos": circ,
                                      "tipo": tipo}}, {})
    tab = next(x for x in b if x["tipo"] == "tabela")
    k = next(i for i, c in enumerate(tab["colunas"]) if c.startswith("km"))
    # Arial negrito 8,5: algarismo com 0,556 do corpo, vírgula com 0,278; margens de 120 twips
    texto = tab["linhas"][-1][k]
    pede = sum(0.278 if x == "," else 0.556 for x in texto) * 8.5 * 20 + 240
    check(tab["larguras"][k] * DV.CM >= pede, f"{tipo}: o total {texto} cabe em uma linha")

print(f"{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)
