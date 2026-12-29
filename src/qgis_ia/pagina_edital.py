# -*- coding: utf-8 -*-
"""Telas do edital: a caixa para escolher os arquivos (primeira tela) e as opções tiradas da
leitura deles — o que fazer (polígono, linha, pontos, tabela, texto), tamanhos de sarjeta,
equipamentos e pessoal. As regras ficam em decisoes.py."""
import os

from qgis.PyQt.QtCore import Qt, QUrl, pyqtSignal
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
                                 QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGroupBox,
                                 QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                                 QProgressDialog, QPushButton, QScrollArea, QSpinBox,
                                 QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
                                 QVBoxLayout, QWidget)

try:
    from . import criar_todos as CT
    from . import decisoes as DC
    from . import empresa as EMP
    from . import escala as ESC
    from . import pastas as PA
    from . import varricao_manual as VM
    from .planos.barra import BarraLeitura
except ImportError:  # testes: pasta do plugin no sys.path
    import criar_todos as CT
    import decisoes as DC
    import empresa as EMP
    import escala as ESC
    import pastas as PA
    import varricao_manual as VM
    from planos.barra import BarraLeitura

_PAPEL = Qt.ItemDataRole.UserRole
_LIGADO, _DESLIGADO = Qt.CheckState.Checked, Qt.CheckState.Unchecked
FILTRO = "Arquivos do edital (*.pdf *.docx *.txt)"
LARANJA = "#b45f06"
ESTILO_CAIXA = """
QPushButton#caixa { background: palette(base); border: 2px dashed palette(mid);
                    border-radius: 14px; }
QPushButton#caixa:hover, QPushButton#caixa:focus, QPushButton#caixa[arrastando="true"] {
                    border: 2px solid #2a7ab8; background: palette(alternate-base); }
"""


def texto_resultado(r):
    """Resumo de um plano criado (ou o erro dele)."""
    if not r.get("ok"):
        return f"❌ {r.get('erro', '')}"
    v = r.get("validacao") or {}
    txt = "✅ criado"
    if v.get("erros") is not None:
        txt += f" · conferência: {v['erros']} erros"
    fr = r.get("frota") or {}
    if fr.get("relatorio"):
        txt += " · frota adequada"
    elif fr.get("falhou"):
        txt += " · frota falhou"
    if r.get("setores_total"):
        txt += f" · {r['setores_total']} circuitos com ordem de passagem"
    if r.get("redigido"):
        txt += " · texto redigido pelo Claude"
    elif r.get("redigido") is False:
        txt += " · Claude não redigiu"
    if r.get("pendentes"):
        txt += f" · texto: {len(r['pendentes'])} seções a completar"
    if r.get("a_definir"):
        txt += f" · {r['a_definir']} [A DEFINIR]"
    return txt


class CaixaArquivos(QPushButton):
    """A única caixa da primeira tela: clicar (ou arrastar os arquivos até ela)."""
    escolhidos = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("caixa")
        self.setStyleSheet(ESTILO_CAIXA)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(260)
        self.setAccessibleName("Escolher os arquivos do edital")
        lay = QVBoxLayout(self)
        lay.addStretch()
        for txt in ("<span style='font-size:40pt'>📄</span>",
                    "<span style='font-size:18pt; font-weight:600'>Escolha os arquivos do "
                    "edital</span>",
                    "<span style='font-size:10pt'>Clique ou arraste para cá o edital e os "
                    "anexos (PDF, DOCX ou TXT). Pode escolher vários de uma vez.</span>"):
            lb = QLabel(txt)
            lb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lb.setWordWrap(True)
            lb.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(lb)
        lay.addStretch()

    def _realce(self, sim):
        self.setProperty("arrastando", "true" if sim else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    @staticmethod
    def _arquivos(ev):
        return [u.toLocalFile() for u in ev.mimeData().urls()
                if u.isLocalFile() and os.path.isfile(u.toLocalFile())]

    def dragEnterEvent(self, ev):
        if self._arquivos(ev):
            self._realce(True)
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self._realce(False)

    def dropEvent(self, ev):
        self._realce(False)
        arqs = self._arquivos(ev)
        if arqs:
            ev.acceptProposedAction()
            self.escolhidos.emit(arqs)


def _esvaziar(lay):
    """Tira os widgets do layout já: só com deleteLater eles seguem na tela, por baixo dos novos."""
    while lay.count():
        w = lay.takeAt(0).widget()
        if w:
            w.hide()
            w.deleteLater()


# ------------------------------------------------------------------ campos de número: a roda do
# mouse rola a tela, nunca muda o valor sem querer
class _Inteiro(QSpinBox):
    def wheelEvent(self, ev):
        ev.ignore()


class _Decimal(QDoubleSpinBox):
    def wheelEvent(self, ev):
        ev.ignore()


class _Opcao(QComboBox):
    def wheelEvent(self, ev):
        ev.ignore()


class PaginaEdital(QWidget):
    """As opções para decidir sobre o edital."""
    voltar = pyqtSignal()
    COLUNAS = ["Plano"] + [DC.ROTULOS[k] for k in DC.ITENS] + ["Lotes"]

    def __init__(self, abrir_planos=None, rodar=None, mais_opcoes=None, parent=None):
        super().__init__(parent)
        self.abrir_planos = abrir_planos      # Planos do Contrato: quem lê o edital com o Claude
        self.rodar = rodar                    # em_segundo_plano(fn, janela de progresso)
        self.mais_opcoes = mais_opcoes        # função(pasta, fn_analisar): Criar Todos
        self.arquivos, self.A, self.op = [], None, None
        self.resultado = None
        self._plano_atual = None              # None = o da última vez
        self._leitura = None                  # janela que está lendo o edital
        self._perfil_antes = None
        self._montando = False
        self._montar()

    # ================================================================ montagem
    def _montar(self):
        lay = QVBoxLayout(self)
        topo = QHBoxLayout()
        self.bt_voltar = QPushButton("← Outros arquivos")
        self.bt_voltar.clicked.connect(self.voltar.emit)
        topo.addWidget(self.bt_voltar)
        self.lb_titulo = QLabel()
        self.lb_titulo.setWordWrap(True)
        topo.addWidget(self.lb_titulo, 1)
        self.bt_ler = QPushButton("Ler o edital de novo")
        self.bt_ler.setToolTip("O Claude lê todos os arquivos escolhidos outra vez (5 a 20 min)")
        self.bt_ler.clicked.connect(lambda: self.oferecer_leitura(de_novo=True))
        topo.addWidget(self.bt_ler)
        lay.addLayout(topo)
        self.lb_avisos = QLabel()
        self.lb_avisos.setWordWrap(True)
        lay.addWidget(self.lb_avisos)
        self.barra = BarraLeitura()
        lay.addWidget(self.barra)
        self.bt_cancelar = QPushButton("Cancelar a leitura")
        self.bt_cancelar.clicked.connect(self._cancelar_leitura)
        self.bt_cancelar.setVisible(False)
        lay.addWidget(self.bt_cancelar, 0, Qt.AlignmentFlag.AlignLeft)

        self.rol = QScrollArea()
        self.rol.setWidgetResizable(True)
        self.rol.setFrameShape(QFrame.Shape.NoFrame)
        corpo = QWidget()
        cl = QVBoxLayout(corpo)
        self.rol.setWidget(corpo)
        lay.addWidget(self.rol, 1)

        # ------------------------------------------------------ 1. o que fazer
        g = QGroupBox("1. O que fazer")
        gl = QVBoxLayout(g)
        lin = QHBoxLayout()
        lin.addWidget(QLabel("Lotes:"))
        self.lin_lotes = QHBoxLayout()
        lin.addLayout(self.lin_lotes)
        lin.addStretch()
        for txt, v in (("Marcar todos", True), ("Desmarcar todos", False)):
            b = QPushButton(txt)
            b.clicked.connect(lambda _=False, v=v: self._marcar_todos(v))
            lin.addWidget(b)
        gl.addLayout(lin)
        self.arv = QTreeWidget()
        self.arv.setHeaderLabels(self.COLUNAS)
        self.arv.setRootIsDecorated(False)
        self.arv.setAlternatingRowColors(True)
        h = self.arv.header()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c in range(1, len(self.COLUNAS)):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.ResizeToContents)
        self.arv.itemChanged.connect(self._mudou_plano)
        gl.addWidget(self.arv)
        lb = QLabel("<small>Só aparece caixa no que o edital pede; o “—” é o que ele não pede. "
                    "Pare o mouse em cima para ver as camadas e os arquivos.</small>")
        lb.setWordWrap(True)
        gl.addWidget(lb)
        cl.addWidget(g)

        # ------------------------------------------------------ 2. sarjeta
        self.gb_sarjeta = QGroupBox("2. Varrição: dias e tamanhos de sarjeta")
        gl = QVBoxLayout(self.gb_sarjeta)
        self.ck_seg_sex = QCheckBox("Fazer a varrição de segunda a sexta")
        self.ck_seg_sex.setToolTip("Todos folgam no sábado e no domingo, sem folguistas.\n"
                                   "D1: de segunda a sexta. A3 (seg, qua, sex) + A2 (ter, qui): a "
                                   "semana de uma equipe. A1: um circuito por dia.\n"
                                   "Sem marcar, valem os dias do edital.")
        self.ck_seg_sex.toggled.connect(self._mudou_seg_sex)
        gl.addWidget(self.ck_seg_sex)
        self.lb_seg_sex = QLabel()
        self.lb_seg_sex.setWordWrap(True)
        gl.addWidget(self.lb_seg_sex)
        self.lay_sarjeta = QVBoxLayout()
        gl.addLayout(self.lay_sarjeta)
        cl.addWidget(self.gb_sarjeta)

        # ------------------------------------------------------ 3. equipamentos
        self.gb_rec = QGroupBox("3. Quantidade de equipamentos e pessoal")
        gl = QVBoxLayout(self.gb_rec)
        self.tab = QTableWidget(0, 8)
        self.tab.setHorizontalHeaderLabels(["Serviço", "Lote", "Equipamento ou função", "Diurno",
                                            "Noturno", "Folguistas", "Total 5x2",
                                            "Onde está no edital"])
        self.tab.horizontalHeaderItem(5).setToolTip(
            f"Pessoas a mais para cobrir as folgas: 1 para cada {ESC.DIAS_TRABALHO} postos, por "
            "turno")
        self.tab.horizontalHeaderItem(6).setToolTip("Postos do dia e da noite + folguistas")
        self.tab.verticalHeader().setVisible(False)
        self.tab.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tab.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        h = self.tab.horizontalHeader()
        for c in range(self.tab.columnCount()):
            h.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch if c == 2
                                   else QHeaderView.ResizeMode.ResizeToContents)
        gl.addWidget(self.tab)
        lin = QHBoxLayout()
        self.lb_rec = QLabel()
        self.lb_rec.setWordWrap(True)
        lin.addWidget(self.lb_rec, 1)
        self.bt_rec = QPushButton("Voltar às quantidades do edital")
        self.bt_rec.clicked.connect(self._recursos_do_edital)
        lin.addWidget(self.bt_rec)
        gl.addLayout(lin)
        cl.addWidget(self.gb_rec)

        # ------------------------------------------------------ 4. criar
        g = QGroupBox("4. Dados para criar")
        fl = QFormLayout(g)
        lin = QHBoxLayout()
        self.ed_mun = QLineEdit()
        self.ed_mun.setPlaceholderText("município (para baixar o limite e as ruas)")
        self.ed_uf = QLineEdit()
        self.ed_uf.setMaxLength(2)
        self.ed_uf.setFixedWidth(50)
        self.ed_uf.setPlaceholderText("UF")
        lin.addWidget(self.ed_mun, 1)
        lin.addWidget(self.ed_uf)
        fl.addRow("Município:", lin)
        self.ed_empresa = QLineEdit()
        self.ed_empresa.setPlaceholderText("nome da empresa (vai no texto do plano)")
        fl.addRow("Empresa:", self.ed_empresa)
        lin = QHBoxLayout()
        self.lb_atual = QLabel()
        self.lb_atual.setWordWrap(True)
        lin.addWidget(self.lb_atual, 1)
        b = QPushButton("Escolher…")
        b.setToolTip("Pasta .gdb do plano atual, ou a pasta onde estão os planos atuais. O "
                     "original não é alterado: o app trabalha numa cópia.")
        b.clicked.connect(self._escolher_atual)
        lin.addWidget(b)
        self.bt_sem_atual = QPushButton("Não usar")
        self.bt_sem_atual.clicked.connect(lambda: self._trocar_atual(""))
        lin.addWidget(self.bt_sem_atual)
        fl.addRow("Plano atual (opcional):", lin)
        lin = QHBoxLayout()
        self.ed_saida = QLineEdit()
        lin.addWidget(self.ed_saida, 1)
        b = QPushButton("Escolher…")
        b.clicked.connect(self._escolher_saida)
        lin.addWidget(b)
        fl.addRow("Salvar os planos em:", lin)
        self.ck_redigir = QCheckBox("O Claude escreve os textos a partir do edital (1 a 2 min "
                                    "por documento)")
        self.ck_redigir.setChecked(True)
        fl.addRow("", self.ck_redigir)
        cl.addWidget(g)
        cl.addStretch()

        # ------------------------------------------------------ rodapé
        self.lb_fim = QLabel()
        self.lb_fim.setWordWrap(True)
        self.lb_fim.setOpenExternalLinks(True)
        lay.addWidget(self.lb_fim)
        rod = QHBoxLayout()
        self.bt_mais = QPushButton("Mais opções…")
        self.bt_mais.setToolTip("Lista de problemas, planilha da empresa, dimensionamento dos "
                                "circuitos e páginas escaneadas")
        self.bt_mais.clicked.connect(self._abrir_mais)
        self.bt_mais.setVisible(bool(self.mais_opcoes))
        rod.addWidget(self.bt_mais)
        self.bt_pasta = QPushButton("Abrir pasta dos planos")
        self.bt_pasta.setEnabled(False)
        self.bt_pasta.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.ed_saida.text())))
        rod.addWidget(self.bt_pasta)
        rod.addStretch()
        self.bt_criar = QPushButton("Criar")
        self.bt_criar.setMinimumHeight(36)
        f = self.bt_criar.font()
        f.setBold(True)
        f.setPointSize(11)
        self.bt_criar.setFont(f)
        self.bt_criar.clicked.connect(self._criar)
        rod.addWidget(self.bt_criar)
        lay.addLayout(rod)
        self._com_opcoes(False)

    def _com_opcoes(self, sim):
        """Mostra as opções (edital lido) ou só o cabeçalho (ainda sem leitura)."""
        self.rol.setVisible(sim)
        self.bt_criar.setVisible(sim)
        self.bt_pasta.setVisible(sim)
        self.bt_mais.setVisible(sim and bool(self.mais_opcoes))

    def _progresso(self, titulo, n=0):
        pd = QProgressDialog(titulo, "Cancelar", 0, n, self)
        pd.setWindowTitle("App_Qgis")
        pd.setMinimumDuration(0)
        pd.setWindowModality(Qt.WindowModality.WindowModal)
        pd.setValue(0)
        return pd

    # ================================================================ arquivos
    def abrir(self, arquivos):
        """Lê os arquivos escolhidos. True = a página tem o que mostrar."""
        lidos, fora = DC.separar(arquivos)
        if fora:
            QMessageBox.information(
                self, "Arquivos do edital", "Estes arquivos ficaram de fora (o app lê PDF, DOCX "
                "e TXT):\n\n" + "\n".join(os.path.basename(c) for c in fora))
        if not lidos:
            return False
        self.arquivos, self._plano_atual, self.op = lidos, None, None
        self.lb_fim.clear()
        self.bt_pasta.setEnabled(False)
        self.barra.parar()
        for ed in (self.ed_mun, self.ed_uf, self.ed_empresa, self.ed_saida):
            ed.clear()
        return self.analisar()

    def analisar(self, oferecer=True):
        """Lê os arquivos e mostra as opções. Sem a leitura do Claude ainda, oferece fazer."""
        A = self._rodar_analise()
        if A is None:
            return False
        self.A = A
        if A["perfil"] is None and A["escaneados"] and oferecer and self._ler_escaneados():
            A = self._rodar_analise()
            if A is None:
                return False
            self.A = A
        if A["perfil"]:
            self._mostrar()
            return True
        self.op = None
        self._com_opcoes(False)
        self.lb_titulo.setText(f"<b>{len(self.arquivos)} arquivo(s) escolhido(s)</b>")
        self.lb_avisos.setText("<br>".join(f"{CT.ICONE[x['nivel']]} {x['titulo']}. {x['detalhe']}"
                                           for x in A["problemas"][:6]))
        self.bt_ler.setText("Ler o edital")
        self.bt_ler.setEnabled(bool(self.abrir_planos and A["documentos"]))
        if oferecer and self.bt_ler.isEnabled():
            self.oferecer_leitura()
        return True

    def _rodar_analise(self):
        pd = self._progresso("Lendo os arquivos do edital (a 1ª vez demora cerca de 1 min)…")
        return self.rodar(lambda prog, canc: DC.analisar_arquivos(
            self.arquivos, self._plano_atual, prog, canc), pd)

    def _ler_escaneados(self):
        n = len(self.A["escaneados"])
        if QMessageBox.question(
                self, "Páginas escaneadas", f"{n} arquivo(s) são imagem, sem texto. O Claude pode "
                "ler as páginas (cerca de 10 segundos por página, usa a sua assinatura).\n\n"
                "Ler agora?") != QMessageBox.StandardButton.Yes:
            return False
        pd = self._progresso("O Claude está lendo as páginas escaneadas…")
        return bool(self.rodar(lambda prog, canc: CT.ler_escaneados(self.A, prog, canc), pd))

    # ================================================================ leitura do Claude
    def oferecer_leitura(self, de_novo=False):
        docs = self.A["documentos"] if self.A else []
        if self._leitura or not docs or not self.abrir_planos:
            return
        pag = sum(d["paginas"] for d in docs)
        txt = (f"O Claude vai ler {len(docs)} arquivo(s), {pag} página(s), para montar as opções "
               "deste edital. Leva de 5 a 20 minutos e usa a sua assinatura do Claude.")
        if de_novo and self.A["perfil"]:
            txt += "\n\nA leitura de agora será trocada pela nova. As suas escolhas ficam."
        if QMessageBox.question(self, "Ler o edital", txt + "\n\nComeçar?") != \
                QMessageBox.StandardButton.Yes:
            return
        arq = PA.arquivo(self.A["pasta"], CT.ARQ_PERFIL)
        self._perfil_antes = None
        if os.path.exists(arq):
            with open(arq, "rb") as f:
                self._perfil_antes = f.read()
        jan = self.abrir_planos(self.A["pasta"], [d["caminho"] for d in docs], ler=True,
                                oculta=True)
        self._leitura = jan
        jan._sinal.leitura.connect(self.barra.mostrar)
        jan._sinal.leitura_fim.connect(self._fim_leitura)
        self._com_opcoes(False)
        self.bt_voltar.setEnabled(False)
        self.bt_ler.setEnabled(False)
        self.bt_cancelar.setVisible(True)
        self.lb_avisos.setText("Pode continuar usando o QGIS. Quando a leitura terminar, as "
                               "opções aparecem aqui.")
        self.barra.parar()
        self.barra.mostrar(0, "Preparando os arquivos")

    def _cancelar_leitura(self):
        if self._leitura:
            self._leitura.cancelar_leitura()

    def _soltar_leitura(self):
        jan, self._leitura = self._leitura, None
        if jan is not None:
            for sig, fn in ((jan._sinal.leitura, self.barra.mostrar),
                            (jan._sinal.leitura_fim, self._fim_leitura)):
                try:
                    sig.disconnect(fn)
                except (TypeError, RuntimeError):
                    pass
        self.bt_voltar.setEnabled(True)
        self.bt_ler.setEnabled(True)
        self.bt_cancelar.setVisible(False)

    def _fim_leitura(self, ok, texto):
        self._soltar_leitura()
        self.barra.concluir(ok, texto)
        if ok:
            self.analisar(oferecer=False)
            self.barra.setVisible(False)
            return
        self._desfazer_leitura()
        self.analisar(oferecer=False)
        self.lb_avisos.setText("<span style='color:#c00'>A leitura do edital não terminou.</span> "
                               f"{texto[:400]}<br>" + self.lb_avisos.text())

    def _desfazer_leitura(self):
        """A leitura parou no meio: o perfil incompleto não vale. Volta o de antes, se havia."""
        arq = PA.arquivo(self.A["pasta"], CT.ARQ_PERFIL)
        agora = None
        if os.path.exists(arq):
            with open(arq, "rb") as f:
                agora = f.read()
        if agora == self._perfil_antes:
            return
        if agora is not None:
            os.replace(arq, PA.arquivo(self.A["pasta"], "contrato_incompleto.json"))
        if self._perfil_antes is not None:
            with open(arq, "wb") as f:
                f.write(self._perfil_antes)

    # ================================================================ mostrar as opções
    def _mostrar(self):
        A = self.A
        self.op = DC.opcoes(A)
        self._montando = True
        try:
            self._com_opcoes(True)
            self.bt_ler.setText("Ler o edital de novo")
            self.bt_ler.setEnabled(bool(self.abrir_planos and A["documentos"]))
            orgao = A["perfil"]["contrato"].get("orgao") or ""
            self.lb_titulo.setText(f"<span style='font-size:13pt; font-weight:600'>{A['edital']}"
                                   f"</span><br>{orgao}{' · ' if orgao else ''}"
                                   f"{len(self.arquivos)} arquivo(s)")
            avisos = [x for x in A["problemas"] if x["nivel"] != CT.INFO
                      and x["codigo"] not in ("lote_indefinido", "sem_planilha_empresa",
                                              "sem_circuitos")]
            self.lb_avisos.setText("<br>".join(
                f"{CT.ICONE[x['nivel']]} {x['titulo']}. {x['solucao']}" for x in avisos[:5]))
            self._mostrar_lotes()
            self._mostrar_planos()
            self._mostrar_sarjeta()
            self._mostrar_recursos()
            if not self.ed_mun.text():
                self.ed_mun.setText(A.get("municipio") or "")
                self.ed_uf.setText(A.get("uf") or "")
            if not self.ed_empresa.text():
                self.ed_empresa.setText(EMP.nome_empresa({"empresa": EMP.empresa_padrao()}))
            if not self.ed_saida.text():
                self.ed_saida.setText(CT.escolhas(A["pasta"]).get("pasta_saida")
                                      or PA.planos(A["pasta"]))
            pa = A.get("plano_atual") or ""
            n = sum(1 for b in A["leitura"]["bancos"] if b["circuitos"])
            self.lb_atual.setText(f"{pa} ({n} plano(s) com circuitos)" if pa else
                                  "nenhum: os planos saem novos")
            self.bt_sem_atual.setEnabled(bool(pa))
        finally:
            self._montando = False
        self._atualizar()

    def _mostrar_lotes(self):
        _esvaziar(self.lin_lotes)
        self.cks_lote = {}
        for x in self.op["lotes"]:
            ck = QCheckBox(x["lote"])
            ck.setChecked(x["marcado"])
            ck.toggled.connect(lambda v, x=x: (x.update(marcado=v), self._atualizar()))
            self.lin_lotes.addWidget(ck)
            self.cks_lote[x["lote"]] = ck

    def _mostrar_planos(self):
        self.arv.clear()
        self.itens = {}
        for g in self.op["grupos"]:
            cod = f"{g['codigo']}  " if g["codigo"] else ""
            it = QTreeWidgetItem(self.arv, [cod + g["nome"]])
            it.setData(0, _PAPEL, g["grupo"])      # o Qt guarda cópia: só a chave
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, _LIGADO if g["marcado"] else _DESLIGADO)
            dica = "Itens do edital: " + ", ".join(g["servicos"])
            if g["existente"]:
                dica += ("\nParte do plano atual: " + g["existente"]
                         + "\nAs camadas dele são mantidas.")
            it.setToolTip(0, dica)
            for c, k in enumerate(DC.ITENS, start=1):
                v = g["itens"][k]
                if not v["tem"]:
                    it.setText(c, "—")
                    it.setToolTip(c, "O edital não pede")
                elif g["existente"] and k in DC.GEOMETRIAS:
                    it.setText(c, "do atual")
                    it.setToolTip(c, "Vem do plano atual: " + ", ".join(v["tem"]))
                else:
                    it.setCheckState(c, _LIGADO if v["marcado"] else _DESLIGADO)
                    it.setToolTip(c, "\n".join(v["tem"]))
            it.setText(len(self.COLUNAS) - 1, ", ".join(g["lotes"]))
            self.itens[g["grupo"]] = it
        self._altura(self.arv, self.arv.header(), self.arv.sizeHintForRow(0), len(self.itens), 14)

    @staticmethod
    def _altura(w, cabecalho, linha, n, maximo):
        """Altura certa para as linhas; acima de 'maximo', rola por dentro."""
        w.setFixedHeight(cabecalho.sizeHint().height() + max(linha, w.fontMetrics().height() + 4)
                         * min(max(n, 1), maximo) + 2 * w.frameWidth() + 6)

    def _mudou_plano(self, it, col):
        if self._montando:
            return
        g = next(x for x in self.op["grupos"] if x["grupo"] == it.data(0, _PAPEL))
        v = it.checkState(col) == _LIGADO
        if col == 0:
            g["marcado"] = v
        elif 1 <= col <= len(DC.ITENS):
            g["itens"][DC.ITENS[col - 1]]["marcado"] = v
        self._atualizar()

    def _marcar_todos(self, v):
        for it in self.itens.values():
            it.setCheckState(0, _LIGADO if v else _DESLIGADO)

    def _mostrar_sarjeta(self):
        _esvaziar(self.lay_sarjeta)
        self.campos, self.quadros_sarjeta = {}, {}
        for s in self.op["sarjeta"]:
            q = QWidget()
            fl = QFormLayout(q)
            fl.setContentsMargins(0, 0, 0, 8)
            lb = QLabel(f"<b>{s['servico']} {s['nome']}</b>"
                        + (f" — lote {s['lote']}" if s["lote"] else "")
                        + f"<br><small>{s['nota']}</small>")
            lb.setWordWrap(True)
            fl.addRow(lb)
            for c in s["campos"]:
                w = self._campo(c)
                w.setToolTip(c["ajuda"])
                lin = QHBoxLayout()
                lin.addWidget(w)
                org = c["origem"]
                lin.addWidget(QLabel(f"<small style='color:{LARANJA}'>{org}</small>"
                                     if org.startswith("não") else f"<small>{org}</small>"), 1)
                fl.addRow(c["rotulo"] + ":", lin)
                self.campos[(s["chave"], c["nome"])] = w
            self.lay_sarjeta.addWidget(q)
            self.quadros_sarjeta[s["chave"]] = (s, q)
        self.ck_seg_sex.setChecked(self.op["seg_sex"]["marcado"])
        self._dias_da_varricao()

    def _mudou_seg_sex(self, v):
        if self._montando:
            return
        self.op["seg_sex"]["marcado"] = v
        self._dias_da_varricao()
        self._atualizar()

    def _dias_da_varricao(self):
        """Com a opção marcada, os campos de dias mostram 5 e 22, travados; o que estava neles
        fica guardado e volta ao desmarcar."""
        x = self.op["seg_sex"]
        for s in self.op["sarjeta"]:
            for c in s["campos"]:
                n = {"dias_semana": ESC.DIAS_SEG_SEX, "dias_mes": ESC.DIAS_MES_SEG_SEX}.get(c["nome"])
                if n is None or s["servico"] not in x["servicos"]:
                    continue
                w = self.campos[(s["chave"], c["nome"])]
                w.setEnabled(not x["marcado"])
                w.blockSignals(True)
                w.setValue(n if x["marcado"] else int(c["valor"]))
                w.blockSignals(False)
        self.lb_seg_sex.setText(
            "<small>" + ("Sem folguistas: todos folgam no sábado e no domingo."
                         + "".join(f"<br><span style='color:{LARANJA}'>{a}</span>"
                                   for a in x["avisos"])
                         if x["marcado"] else
                         "Sem marcar, valem os dias do edital.") + "</small>")

    def _campo(self, c):
        def guardar(v):
            if not self._montando:
                c["valor"] = v
                self._atualizar()
        if c["tipo"] == "opcao":
            w = _Opcao()
            for op in c["opcoes"]:
                w.addItem(VM.OPCOES_TAMANHO_MEDIO.get(op, op), op)
            w.setCurrentIndex(max(0, w.findData(c["valor"])))
            w.currentIndexChanged.connect(lambda _i: guardar(w.currentData()))
            return w
        if c["tipo"] == "inteiro":
            w = _Inteiro()
            w.setRange(int(c["minimo"] or 0), int(c["maximo"] or 9_999_999))
            w.setValue(int(c["valor"]))
            w.valueChanged.connect(lambda v: guardar(int(v)))
        else:
            w = _Decimal()
            w.setDecimals(2)
            w.setRange(float(c["minimo"] or 0), 9_999_999.0)
            w.setValue(float(c["valor"]))
            w.valueChanged.connect(lambda v: guardar(round(v, 2)))
        w.setGroupSeparatorShown(True)
        w.setMinimumWidth(150)
        if c["unidade"]:
            w.setSuffix(" " + c["unidade"])
        if c["nome"] == "m_por_varredor":       # 0 = pelo km do edital ÷ equipes
            w.setSpecialValueText("automático")
        return w

    def _mostrar_recursos(self):
        rec = self.op["recursos"]
        for i in range(self.tab.rowCount()):
            for c in (3, 4):
                w = self.tab.cellWidget(i, c)
                if w:
                    w.hide()
        self.tab.setRowCount(0)
        self.tab.setRowCount(len(rec))
        self.contagens = {}
        for i, r in enumerate(rec):
            it = QTableWidgetItem(r["servico"])
            it.setToolTip(r["servico_nome"])
            self.tab.setItem(i, 0, it)
            self.tab.setItem(i, 1, QTableWidgetItem(r["lote"] or "todos"))
            ic = "🚛" if r["categoria"] == "equipamento" else "👷"
            it = QTableWidgetItem(f"{ic} {r['nome']}")
            it.setToolTip(r["nome"])
            self.tab.setItem(i, 2, it)
            for k in (0, 1):
                w = _Inteiro()
                w.setRange(0, 99_999)
                w.setValue(r["valor"][k])
                w.setToolTip(f"No edital: {r['edital'][k]}")
                w.valueChanged.connect(lambda v, r=r, k=k: self._mudou_recurso(r, k, v))
                self.tab.setCellWidget(i, 3 + k, w)
                self.contagens[(r["chave"], k)] = w
            for c in (5, 6):
                it = QTableWidgetItem("—")
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tab.setItem(i, c, it)
            it = QTableWidgetItem(r["fonte"])
            it.setToolTip(r["fonte"])
            self.tab.setItem(i, 7, it)

    def _mudou_recurso(self, r, k, v):
        if self._montando:
            return
        r["valor"][k] = int(v)
        self._atualizar()

    def _recursos_do_edital(self):
        for r in self.op["recursos"]:
            for k in (0, 1):
                self.contagens[(r["chave"], k)].setValue(r["edital"][k])

    def _atualizar(self):
        """Mostra só o que é dos planos e lotes marcados e conta o que será criado."""
        if self._montando or not self.op:
            return
        lotes = {x["lote"] for x in self.op["lotes"] if x["marcado"]}
        marcados = [g for g in self.op["grupos"] if g["marcado"] and set(g["lotes"]) & lotes]
        servs = {c for g in marcados for c in g["servicos"]}
        for s, q in self.quadros_sarjeta.values():
            q.setVisible(s["servico"] in servs and (not s["lote"] or s["lote"] in lotes))
        self.gb_sarjeta.setVisible(bool(servs & set(self.op["seg_sex"]["servicos"])) or any(
            s["servico"] in servs and (not s["lote"] or s["lote"] in lotes)
            for s, _ in self.quadros_sarjeta.values()))
        seg_sex = set(self.op["seg_sex"]["servicos"]) if self.op["seg_sex"]["marcado"] else ()
        n_mud = postos = folgas = 0
        negrito = {}
        for i, r in enumerate(self.op["recursos"]):
            ver = r["servico"] in servs and (not r["lote"] or r["lote"] in lotes)
            self.tab.setRowHidden(i, not ver)
            if r["categoria"] == "pessoal":
                f = 0 if ESC.eh_folguista(r["nome"]) or r["servico"] in seg_sex else \
                    sum(map(ESC.folguistas, r["valor"]))
                self.tab.item(i, 5).setText(str(f))
                self.tab.item(i, 6).setText(str(sum(r["valor"]) + f))
                if ver:
                    postos, folgas = postos + sum(r["valor"]), folgas + f
            for k in (0, 1):
                mudou = r["valor"][k] != r["edital"][k]
                negrito[(r["chave"], k)] = mudou
                n_mud += mudou
        vis = [i for i in range(self.tab.rowCount()) if not self.tab.isRowHidden(i)]
        self._altura(self.tab, self.tab.horizontalHeader(),
                     max([self.tab.rowHeight(i) for i in vis], default=0), len(vis), 12)
        for chave, mudou in negrito.items():
            self.contagens[chave].setStyleSheet(
                f"font-weight:bold; color:{LARANJA}" if mudou else "")
        self.gb_rec.setVisible(bool(self.op["recursos"]))
        txt = (f"{n_mud} quantidade(s) diferente(s) do edital, em laranja. O que foi lido do edital "
               "continua guardado." if n_mud else
               "Quantidades do edital. Pode mudar o que precisar.")
        if postos:
            txt += (f"<br><b>{ESC.frase()}.</b> Pessoal: {postos} postos por dia + {folgas} "
                    f"folguistas = <b>{postos + folgas} pessoas</b>.")
        self.lb_rec.setText(f"<small>{txt}</small>")
        self.bt_rec.setEnabled(n_mud > 0)
        n = sum(len(set(g["lotes"]) & lotes) for g in marcados)
        falta = DC.faltando(self.op)
        self.bt_criar.setText(f"Criar {n} plano(s)")
        self.bt_criar.setEnabled(not falta and not CT.bloqueado(self.A))
        self.bt_criar.setToolTip("Falta: " + "; ".join(falta) if falta else "")

    # ================================================================ dados para criar
    def _escolher_saida(self):
        p = QFileDialog.getExistingDirectory(self, "Salvar os planos em", self.ed_saida.text())
        if p:
            self.ed_saida.setText(os.path.normpath(p))

    def _escolher_atual(self):
        p = QFileDialog.getExistingDirectory(self, "Plano atual: a pasta .gdb, ou a pasta onde "
                                             "estão os planos atuais", self.A["pasta"])
        if p:
            self._trocar_atual(os.path.normpath(p))

    def _trocar_atual(self, caminho):
        self.guardar()                      # as outras escolhas não se perdem
        antes, self._plano_atual = self._plano_atual, caminho
        if not self.analisar(oferecer=False):
            self._plano_atual = antes

    def escolhas(self):
        return DC.escolhas_de(self.op)

    def guardar(self):
        """Guarda as escolhas na pasta do contrato e devolve a análise com elas."""
        if not (self.A and self.op):
            return None
        return DC.confirmar(self.A, self.escolhas())

    # ================================================================ criar
    def _dimensionar(self, B, ids):
        """Mostra a conta dos circuitos antes de criar. False = o usuário desistiu."""
        if not CT.servicos_setorizaveis(B, ids):
            return True
        try:
            from .janela_dimensionamento import DialogoDimensionamento
        except ImportError:
            from janela_dimensionamento import DialogoDimensionamento
        d = DialogoDimensionamento(self, B, ids, self.ed_mun.text().strip(),
                                   self.ed_uf.text().strip().upper(), rodar=self.rodar)
        d.lb_topo.setText("<b>Confira a divisão dos circuitos antes de criar.</b> "
                          + d.lb_topo.text())
        if not (d.calcular() and d.exec()):
            return False
        self._mostrar()                     # as medidas podem ter mudado lá
        return True

    def _criar(self):
        B = self.guardar()
        ids = [x["id"] for x in B["planos"] if x["marcado"]]
        if not self._dimensionar(B, ids):
            return
        pd = self._progresso("Criando os planos…", len(ids))
        kw = dict(empresa=self.ed_empresa.text().strip(), redigir=self.ck_redigir.isChecked(),
                  municipio=self.ed_mun.text().strip(), uf=self.ed_uf.text().strip().upper())
        saida = self.ed_saida.text().strip() or PA.planos(self.A["pasta"])
        R = self.rodar(lambda prog, canc: CT.criar(B, ids, saida, progresso=prog, cancelado=canc,
                                                   **kw), pd)
        if R is None:
            return
        self.resultado = R
        linhas = [f"<b>{R['ok']} plano(s) criado(s)</b>"
                  + (f", <span style='color:#c00'>{R['falhas']} com erro</span>" if R["falhas"]
                     else "")
                  + f". <a href='{QUrl.fromLocalFile(R['relatorio']).toString()}'>Abrir o "
                    "relatório</a>"]
        for r in R["planos"][:8]:
            linhas.append(f"{r['nome']} (lote {r['lote']}): {texto_resultado(r)}"
                          + (f" · {r['aviso']}" if r.get("aviso") else ""))
        if len(R["planos"]) > 8:
            linhas.append(f"… e mais {len(R['planos']) - 8}, no relatório.")
        self.lb_fim.setText("<br>".join(linhas))
        self.bt_pasta.setEnabled(True)
        QApplication.processEvents()

    def _abrir_mais(self):
        self.guardar()
        arquivos, atual = self.arquivos, self.A.get("plano_atual") or ""

        def fn(prog, canc):
            A = DC.analisar_arquivos(arquivos, atual, prog, canc)
            return DC.aplicar(A, DC.carregar(A["pasta"])) if A["perfil"] else A
        self.mais_opcoes(self.A["pasta"], fn)
        self.analisar(oferecer=False)       # lá dentro dá para mudar escolhas
