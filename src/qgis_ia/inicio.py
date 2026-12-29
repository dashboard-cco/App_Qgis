# -*- coding: utf-8 -*-
"""Janela inicial do App_Qgis: uma caixa só, para escolher os arquivos do edital. Lidos os
arquivos, aparecem as opções do edital (pagina_edital.py): o que fazer, tamanhos de sarjeta,
equipamentos.

Aqui fica também o Criar Todos (botão "Mais opções…").
"""
import os

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QFont
from qgis.PyQt.QtWidgets import (QApplication, QCheckBox, QDialog, QFileDialog, QFormLayout,
                                 QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                                 QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                                 QWidget)

try:
    from . import criar_todos as CT
    from . import pastas as PA
    from .pagina_edital import FILTRO, CaixaArquivos, PaginaEdital, texto_resultado
    from .planos.barra import BarraLeitura
    from . import projetos as P
except ImportError:  # testes: pasta do plugin no sys.path
    import criar_todos as CT
    import pastas as PA
    from pagina_edital import FILTRO, CaixaArquivos, PaginaEdital, texto_resultado
    from planos.barra import BarraLeitura
    import projetos as P

CFG_ULTIMA = "qgis_ia/projetos_ultima_pasta"
_PAPEL = Qt.ItemDataRole.UserRole

NOME_APP = "App_Qgis"
PAG_INICIO, PAG_EDITAL = 0, 1


def _abrir(caminho):
    QDesktopServices.openUrl(QUrl.fromLocalFile(caminho))


def em_segundo_plano(fn, pd):
    """Roda fn(progresso, cancelado) numa thread, com a janela de progresso 'pd' viva.
    Devolve o resultado, ou None se der erro/cancelar (o erro aparece numa mensagem)."""
    import threading
    import time
    estado = {"txt": None, "res": None, "erro": None, "cancelar": False, "i": 0, "n": 0}

    def prog(t, i=None, n=None):
        estado["txt"] = t
        if n:
            estado["i"], estado["n"] = i or 0, n

    def trabalho():
        try:
            estado["res"] = fn(prog, lambda: estado["cancelar"])
        except Exception as e:
            estado["erro"] = e

    t = threading.Thread(target=trabalho, daemon=True)
    t.start()
    while t.is_alive():
        if estado["txt"]:
            pd.setLabelText(estado["txt"])
        if estado["n"]:
            pd.setMaximum(estado["n"])
            pd.setValue(estado["i"])
        estado["cancelar"] = pd.wasCanceled()
        QApplication.processEvents()
        time.sleep(0.05)
    cancelado = pd.wasCanceled()
    pd.close()
    if cancelado:
        return None
    if estado["erro"] is not None:
        QMessageBox.warning(pd.parent(), NOME_APP, str(estado["erro"]))
        return None
    return estado["res"]


class JanelaInicio(QDialog):
    def __init__(self, iface, abrir_chat=None, abrir_planos=None, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.abrir_chat = abrir_chat          # função: mostra o assistente (chat)
        self.abrir_planos = abrir_planos      # função(pasta, documentos): Planos do Contrato
        self.setWindowTitle(NOME_APP)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinMaxButtonsHint)
        self.resize(1000, 780)
        lay = QVBoxLayout(self)
        self.pilha = QStackedWidget()
        lay.addWidget(self.pilha)
        self.pilha.addWidget(self._pagina_inicio())
        self.pagina_edital = PaginaEdital(abrir_planos, rodar=em_segundo_plano,
                                          mais_opcoes=self._mais_opcoes)
        self.pagina_edital.voltar.connect(self._voltar_arquivos)
        self.pilha.addWidget(self.pagina_edital)

    # ================================================================ página inicial
    def _pagina_inicio(self):
        """Só uma caixa: escolher os arquivos do edital."""
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(40, 40, 40, 40)
        self.caixa = CaixaArquivos()
        self.caixa.clicked.connect(self.escolher_arquivos)
        self.caixa.escolhidos.connect(self.abrir_arquivos)
        lay.addWidget(self.caixa)
        return w

    def escolher_arquivos(self):
        ini = QgsSettings().value(CFG_ULTIMA, "") or os.path.expanduser("~")
        arqs, _ = QFileDialog.getOpenFileNames(self, "Escolha os arquivos do edital", ini, FILTRO)
        if arqs:
            self.abrir_arquivos(arqs)

    def abrir_arquivos(self, arquivos):
        """Lê os arquivos e mostra as opções do edital."""
        if self.pagina_edital.abrir(arquivos):
            QgsSettings().setValue(CFG_ULTIMA, os.path.dirname(os.path.abspath(arquivos[0])))
            self.pilha.setCurrentIndex(PAG_EDITAL)

    def _voltar_arquivos(self):
        self.pagina_edital.guardar()
        self.pilha.setCurrentIndex(PAG_INICIO)

    def _mais_opcoes(self, pasta, analisar):
        dlg = DialogoCriarTodos(self, pasta, fn_analisar=analisar)
        if dlg.analisar():
            dlg.exec()

    def closeEvent(self, ev):
        if self.pilha.currentIndex() == PAG_EDITAL:
            self.pagina_edital.guardar()
        super().closeEvent(ev)


# ====================================================================== criar todos
class DialogoCriarTodos(QDialog):
    """Mostra os planos que o contrato pede (serviço × lote), os problemas com a solução
    sugerida e cria os marcados."""

    COLS = ["Plano", "Lote", "De onde vem", "Problemas", "Resultado"]

    def __init__(self, parent, pasta, abrir_planos=None, fn_analisar=None):
        super().__init__(parent)
        self.fn_analisar = fn_analisar        # função(progresso, cancelado); padrão: a pasta toda
        self.pasta = pasta
        self.abrir_planos = abrir_planos or getattr(parent, "abrir_planos", None)
        self.A = None
        self.resultado = None
        self.itens = {}
        self.setWindowTitle(f"Criar Todos — {pasta}")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinMaxButtonsHint)
        self.resize(1080, 780)
        lay = QVBoxLayout(self)
        self.lb_resumo = QLabel()
        self.lb_resumo.setWordWrap(True)
        lay.addWidget(self.lb_resumo)

        lin = QHBoxLayout()
        self.lin_lotes = QHBoxLayout()
        lin.addWidget(QLabel("Lotes:"))
        lin.addLayout(self.lin_lotes)
        lin.addStretch()
        for txt, fn in (("Marcar todos", lambda: self._marcar_todos(True)),
                        ("Desmarcar todos", lambda: self._marcar_todos(False))):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            lin.addWidget(b)
        lay.addLayout(lin)
        self.cks_lote = {}

        self.arv_planos = QTreeWidget()
        self.arv_planos.setHeaderLabels(self.COLS)
        for i, w in enumerate((300, 45, 320, 90)):
            self.arv_planos.setColumnWidth(i, w)
        self.arv_planos.itemChanged.connect(self._contar)
        self.arv_planos.itemDoubleClicked.connect(self._abrir_resultado)
        lay.addWidget(self.arv_planos, 3)

        lay.addWidget(QLabel("<b>Problemas que podem aparecer</b> <small>(clique para ver o "
                             "texto completo)</small>"))
        self.arv_prob = QTreeWidget()
        self.arv_prob.setHeaderLabels(["Problema", "O que acontece", "Solução sugerida"])
        self.arv_prob.setColumnWidth(0, 300)
        self.arv_prob.setColumnWidth(1, 400)
        lay.addWidget(self.arv_prob, 2)
        self.lb_prob = QLabel("")
        self.lb_prob.setWordWrap(True)
        self.lb_prob.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.arv_prob.currentItemChanged.connect(
            lambda it, _a: it and self.lb_prob.setText(
                f"<b>{it.text(0)}</b><br>{it.text(1)}<br><i>Solução:</i> {it.text(2)}"))
        lay.addWidget(self.lb_prob)
        lin = QHBoxLayout()
        self.bt_ia = QPushButton("📖 Ler o edital com o Claude")
        self.bt_ia.setToolTip("Abre os Planos do Contrato com esta pasta e o Claude lê o edital "
                              "(5 a 20 min). Depois clique em Analisar de novo.")
        self.bt_ia.clicked.connect(self._ler_ia)
        lin.addWidget(self.bt_ia)
        self.bt_emp = QPushButton("🏢 Planilha da empresa")
        self.bt_emp.setToolTip(f"Abre a {CT.EMP.NOME}.xlsx da pasta (cria o modelo com a frota "
                               "e o pessoal do edital se ainda não existir)")
        self.bt_emp.clicked.connect(self._planilha_empresa)
        lin.addWidget(self.bt_emp)
        self.bt_ocr = QPushButton("🔎 Ler escaneados com o Claude")
        self.bt_ocr.setToolTip("Páginas sem texto viram imagem e o Claude transcreve "
                               "(≈ 10 s por página; usa a sua assinatura)")
        self.bt_ocr.clicked.connect(self._ler_escaneados)
        self.bt_ocr.setVisible(False)
        lin.addWidget(self.bt_ocr)
        self.bt_dim = QPushButton("📐 Dimensionamento")
        self.bt_dim.setToolTip("Antes de criar: frota e frequência do edital, jornada da 5x2 → nº de "
                               "circuitos → divisão pelos bairros (dá para mudar os valores)")
        self.bt_dim.clicked.connect(lambda: self.dimensionamento())
        lin.addWidget(self.bt_dim)
        b = QPushButton("🔄 Analisar de novo")
        b.clicked.connect(self.analisar)
        lin.addWidget(b)
        lin.addStretch()
        lay.addLayout(lin)

        fl = QFormLayout()
        self.ed_empresa = QLineEdit()
        self.ed_empresa.setPlaceholderText("nome da empresa (padrão: o da planilha da empresa)")
        fl.addRow("Empresa:", self.ed_empresa)
        lin = QHBoxLayout()
        self.ed_mun = QLineEdit()
        self.ed_mun.setPlaceholderText("município (para o limite do IBGE e as vias do OSM)")
        self.ed_uf = QLineEdit()
        self.ed_uf.setMaxLength(2)
        self.ed_uf.setFixedWidth(50)
        self.ed_uf.setPlaceholderText("UF")
        lin.addWidget(self.ed_mun, 1)
        lin.addWidget(self.ed_uf)
        fl.addRow("Município:", lin)
        lin = QHBoxLayout()
        self.ed_saida = QLineEdit(PA.planos(pasta))
        lin.addWidget(self.ed_saida, 1)
        b = QPushButton("Escolher…")
        b.clicked.connect(self._escolher_saida)
        lin.addWidget(b)
        fl.addRow("Salvar os planos em:", lin)
        op = QHBoxLayout()
        self.ck_baixar = QCheckBox("Sem plano atual: baixar vias (OpenStreetMap) e limite (IBGE)")
        self.ck_frota = QCheckBox("Adequar frota e jornada (com histórico)")
        self.ck_corrigir = QCheckBox("Corrigir automaticamente")
        self.ck_validar = QCheckBox("Conferir com as regras do edital")
        self.ck_redigir = QCheckBox("Redigir o texto com o Claude")
        self.ck_redigir.setToolTip("O Claude escreve cada seção exigida a partir das páginas do "
                                   "edital (≈ 1 a 2 min por documento; usa a sua assinatura)")
        for ck in (self.ck_redigir, self.ck_baixar, self.ck_frota, self.ck_corrigir,
                   self.ck_validar):
            ck.setChecked(True)
            op.addWidget(ck)
        op.addStretch()
        fl.addRow("Etapas:", op)
        lay.addLayout(fl)

        self.barra_ia = BarraLeitura()
        lay.addWidget(self.barra_ia)
        self._janela_leitura = None
        rod = QHBoxLayout()
        self.lb_fim = QLabel()
        self.lb_fim.setWordWrap(True)
        self.lb_fim.setOpenExternalLinks(True)
        rod.addWidget(self.lb_fim, 1)
        self.bt_pasta = QPushButton("Abrir pasta dos planos")
        self.bt_pasta.setEnabled(False)
        self.bt_pasta.clicked.connect(lambda: _abrir(self.ed_saida.text()))
        rod.addWidget(self.bt_pasta)
        self.bt_criar = QPushButton("Criar")
        f = QFont()
        f.setBold(True)
        self.bt_criar.setFont(f)
        self.bt_criar.setMinimumHeight(32)
        self.bt_criar.clicked.connect(self._criar)
        rod.addWidget(self.bt_criar)
        b = QPushButton("Fechar")
        b.clicked.connect(self.reject)
        rod.addWidget(b)
        lay.addLayout(rod)

    # ---------------------------------------------------------------- análise
    def _progresso(self, titulo, n=0):
        from qgis.PyQt.QtWidgets import QProgressDialog
        pd = QProgressDialog(titulo, "Cancelar", 0, n, self)
        pd.setWindowTitle("Criar Todos")
        pd.setMinimumDuration(0)
        pd.setWindowModality(Qt.WindowModality.WindowModal)
        pd.setValue(0)
        return pd

    def analisar(self):
        pd = self._progresso("Lendo a pasta e os documentos (a 1ª vez demora ~1 min)…")

        def prog(txt, *_):
            pd.setLabelText(txt)
            QApplication.processEvents()

        try:
            self.A = (self.fn_analisar(prog, pd.wasCanceled) if self.fn_analisar else
                      CT.analisar(self.pasta, progresso=prog, cancelado=pd.wasCanceled))
        except Exception as e:
            pd.close()
            QMessageBox.warning(self.parent(), "Criar Todos", f"Não consegui ler a pasta: {e}")
            return False
        cancelado = pd.wasCanceled()
        pd.close()
        if cancelado:
            return False
        self._mostrar()
        return True

    def _mostrar(self):
        A = self.A
        n_docs = len(A["documentos"])
        n_gdb = sum(1 for b in A["leitura"]["bancos"] if b["circuitos"])
        self.lb_resumo.setText(
            f"<b>{A['edital'] or 'Edital ainda não lido'}</b> · {n_docs} documento(s) · "
            f"{n_gdb} plano(s) atual(is) na pasta"
            + (f"<br>Perfil: {A['perfil_origem']} · {len(A['servicos'])} serviço(s) · lotes "
               f"{', '.join(A['lotes'])} <small>(marcados pela {A['lotes_origem']})</small>"
               if A["perfil"] else ""))
        while self.lin_lotes.count():
            w = self.lin_lotes.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.cks_lote = {}
        for lote in A["lotes"] if A["perfil"] else []:
            ck = QCheckBox(f"Lote {lote}")
            ck.setChecked(lote in A.get("lotes_marcados", A["lotes"]))
            ck.toggled.connect(lambda v, l=lote: self._marcar_lote(l, v))
            self.lin_lotes.addWidget(ck)
            self.cks_lote[lote] = ck
        if not self.ed_mun.text():
            self.ed_mun.setText(A.get("municipio") or "")
        if not self.ed_uf.text():
            self.ed_uf.setText(A.get("uf") or "")

        a = self.arv_planos
        a.blockSignals(True)
        a.clear()
        codigos = {p["codigo"]: p for p in A["problemas"]}
        self.itens = {}
        for pl in A["planos"]:
            t = P.TIPO.get(pl["servico"])
            nome = f"{t['icone'] + '  ' if t else ''}{pl['servico']} {pl['nome']}"
            probs = " ".join(CT.ICONE[codigos[c]["nivel"]] for c in pl["problemas"]
                             if c in codigos)
            it = QTreeWidgetItem(a, [nome, str(pl["lote"]), pl["origem"]
                                     + (f" · {pl['circuitos']} circuitos" if pl["circuitos"]
                                        else ""), probs, ""])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked if pl.get("marcado", True)
                             else Qt.CheckState.Unchecked)
            it.setData(0, _PAPEL, pl["id"])
            it.setToolTip(0, "Arquivos: " + ", ".join(pl.get("arquivos") or []))
            it.setToolTip(3, "\n".join(f"{CT.ICONE[codigos[c]['nivel']]} {codigos[c]['titulo']}"
                                       for c in pl["problemas"] if c in codigos))
            if pl["plano_existente"]:
                f = it.font(0)
                f.setBold(True)
                it.setFont(0, f)
            self.itens[pl["id"]] = it
        a.blockSignals(False)

        p = self.arv_prob
        p.clear()
        for x in A["problemas"]:
            it = QTreeWidgetItem(p, [f"{CT.ICONE[x['nivel']]} {x['titulo']}", x["detalhe"],
                                     x["solucao"]])
            for c in range(3):
                it.setToolTip(c, it.text(c))
        if not A["problemas"]:
            QTreeWidgetItem(p, ["✅ Nenhum problema encontrado", "", ""])
        acoes = {x.get("acao") for x in A["problemas"]}
        self.bt_ia.setVisible(bool(A["documentos"]) and bool(self.abrir_planos))
        self.bt_ia.setStyleSheet("font-weight:bold" if "ler_ia" in acoes else "")
        self.bt_emp.setEnabled(bool(A["perfil"]))
        self.bt_dim.setEnabled(bool(A["perfil"]))
        self.bt_ocr.setVisible(bool(A.get("escaneados")))
        self._contar()

    def _marcar_lote(self, lote, v):
        for pl in self.A["planos"]:
            if pl["lote"] == lote:
                self.itens[pl["id"]].setCheckState(0, Qt.CheckState.Checked if v
                                                   else Qt.CheckState.Unchecked)

    def _marcar_todos(self, v):
        for it in self.itens.values():
            it.setCheckState(0, Qt.CheckState.Checked if v else Qt.CheckState.Unchecked)

    def _marcados(self):
        return [pid for pid, it in self.itens.items()
                if it.checkState(0) == Qt.CheckState.Checked]

    def _contar(self, *_):
        n = len(self._marcados())
        self.bt_criar.setText(f"Criar {n} plano(s)")
        trava = CT.bloqueado(self.A) if self.A else True
        self.bt_criar.setEnabled(n > 0 and not trava)
        self.bt_criar.setToolTip("Resolva primeiro os problemas marcados com ⛔" if trava else "")

    def _escolher_saida(self):
        p = QFileDialog.getExistingDirectory(self, "Salvar os planos em", self.ed_saida.text())
        if p:
            self.ed_saida.setText(os.path.normpath(p))

    def _ler_ia(self):
        if not self.abrir_planos:
            return
        jan = self.abrir_planos(self.pasta, [d["caminho"] for d in self.A["documentos"]],
                                ler=True)
        self.lb_fim.setText("Confirme a leitura na janela Planos do Contrato. O andamento "
                            "aparece aqui; no fim a pasta é analisada de novo sozinha.")
        sinal = getattr(jan, "_sinal", None)
        if sinal is None:
            return
        self._desligar_leitura()
        self._janela_leitura = sinal
        sinal.leitura.connect(self.barra_ia.mostrar)
        sinal.leitura_fim.connect(self._fim_leitura_ia)

    def _desligar_leitura(self):
        s = self._janela_leitura
        if s is None:
            return
        for sig, fn in ((s.leitura, self.barra_ia.mostrar), (s.leitura_fim, self._fim_leitura_ia)):
            try:
                sig.disconnect(fn)
            except (TypeError, RuntimeError):
                pass
        self._janela_leitura = None

    def _fim_leitura_ia(self, ok, texto):
        self._desligar_leitura()
        self.barra_ia.concluir(ok, texto)
        if ok:
            self.lb_fim.setText("O Claude terminou de ler o edital. Analisando a pasta de novo…")
            self.analisar()
            self.lb_fim.setText("Edital lido e pasta analisada: confira os planos e os problemas.")
        else:
            self.lb_fim.setText("<span style='color:#c00'>A leitura do edital não terminou.</span> "
                                "Veja a mensagem na janela Planos do Contrato e tente de novo.")

    def done(self, r):
        self._desligar_leitura()
        super().done(r)

    def _ler_escaneados(self):
        pd = self._progresso("Lendo as páginas escaneadas com o Claude…")
        res = em_segundo_plano(lambda prog, canc: CT.ler_escaneados(self.A, prog, canc), pd)
        if res is None:
            return
        lidas = sum(r["paginas_lidas"] for r in res)
        faltaram = sum(len(r["faltaram"]) for r in res)
        self.analisar()
        self.lb_fim.setText(f"Claude leu {lidas} página(s) escaneada(s)"
                            + (f"; {faltaram} não deram certo (tente de novo)." if faltaram
                               else "."))

    def _planilha_empresa(self):
        """Monta a planilha da empresa com o que já está no edital (o Claude lê procedimentos,
        locais e responsáveis). No SLU, o modelo com a frota do Anexo R."""
        if self.A["slu"]:
            planos = [(x["servico"], x["lote"], x["sigla"]) for x in self.A["planos"]]
            arq = CT.EMP.criar_modelo(self.pasta, self.A["perfil"], planos)
            _abrir(arq)
            self.lb_fim.setText(f"Planilha da empresa: {os.path.basename(arq)}.")
            return
        pd = self._progresso("Montando a planilha da empresa com o edital…")
        info = em_segundo_plano(lambda prog, canc: CT.preparar_planilha(self.A, prog, canc), pd)
        if not info:
            return
        _abrir(info["arquivo"])
        partes = [f"{info['veiculos']} veículos", f"{info['pessoal']} linhas de pessoal",
                  f"{info['procedimentos']} procedimentos", f"{info['locais']} locais",
                  f"{info['responsaveis']} funções responsáveis"]
        msg = f"<b>Planilha montada com o edital</b> ({os.path.basename(info['arquivo'])}): " \
              + ", ".join(partes) + ". Complete os dados da empresa, nomes e o que está " \
              "[A DEFINIR], salve e crie os planos."
        if info["arquivo"].endswith("_sugerida.xlsx"):
            msg += " <i>A sua planilha já tinha dados seus: esta é uma sugestão ao lado, " \
                   "nada foi apagado.</i>"
        elif info.get("substituiu"):
            msg += " <i>A versão anterior ficou em App_Qgis\\Contrato.</i>"
        if info.get("claude") is False:
            msg += f" <span style='color:#c00'>O Claude não respondeu ({info['erro_claude'][:120]}); " \
                   "saiu só a frota e o pessoal.</span>"
        self.lb_fim.setText(msg)

    # ---------------------------------------------------------------- dimensionamento
    def dimensionamento(self, antes_de_criar=False):
        """Abre a análise do dimensionamento. Devolve True se o usuário confirmou."""
        try:
            from .janela_dimensionamento import DialogoDimensionamento
        except ImportError:
            from janela_dimensionamento import DialogoDimensionamento
        ids = self._marcados()
        if not CT.servicos_setorizaveis(self.A, ids):
            if not antes_de_criar:
                QMessageBox.information(self, "Dimensionamento",
                                        "Nenhum plano marcado tem circuitos de coleta ou "
                                        "varrição para dimensionar.")
            return True
        d = DialogoDimensionamento(self, self.A, ids, self.ed_mun.text().strip(),
                                   self.ed_uf.text().strip().upper(), rodar=em_segundo_plano)
        if antes_de_criar:
            d.lb_topo.setText("<b>Confira o dimensionamento antes de criar.</b> "
                              + d.lb_topo.text())
        if not d.calcular():
            return False
        return d.exec() == QDialog.DialogCode.Accepted

    # ---------------------------------------------------------------- criar
    def _criar(self):
        ids = self._marcados()
        if self.ck_baixar.isChecked() and CT.servicos_setorizaveis(self.A, ids) and                 not CT.dimensionamento_salvo(self.pasta):
            if not self.dimensionamento(antes_de_criar=True):
                return
        pd = self._progresso("Criando os planos…", len(ids))
        kw = dict(empresa=self.ed_empresa.text().strip(),
                  validar=self.ck_validar.isChecked(), corrigir=self.ck_corrigir.isChecked(),
                  frota=self.ck_frota.isChecked(), baixar=self.ck_baixar.isChecked(),
                  redigir=self.ck_redigir.isChecked(),
                  municipio=self.ed_mun.text().strip(), uf=self.ed_uf.text().strip().upper())
        saida = self.ed_saida.text().strip()
        R = em_segundo_plano(lambda prog, canc: CT.criar(self.A, ids, saida, progresso=prog,
                                                         cancelado=canc, **kw), pd)
        if R is None:
            return
        self.resultado = R
        for r in R["planos"]:
            it = self.itens[r["id"]]
            txt = texto_resultado(r)
            if r.get("ok"):
                it.setData(4, _PAPEL, r["pasta"])
            it.setText(4, txt)
            it.setToolTip(4, txt)
        self._mostrar_problemas_depois()
        self.bt_pasta.setEnabled(True)
        self.lb_fim.setText(
            f"<b>{R['ok']} plano(s) criado(s)</b>"
            + (f", <span style='color:#c00'>{R['falhas']} com erro</span>" if R["falhas"] else "")
            + f". Relatório: <a href='{QUrl.fromLocalFile(R['relatorio']).toString()}'>"
            f"{os.path.basename(R['relatorio'])}</a> (clique duplo num plano abre a pasta dele)")

    def _mostrar_problemas_depois(self):
        p = self.arv_prob
        p.clear()
        for x in self.A["problemas"]:
            it = QTreeWidgetItem(p, [f"{CT.ICONE[x['nivel']]} {x['titulo']}", x["detalhe"],
                                     x["solucao"]])
            for c in range(3):
                it.setToolTip(c, it.text(c))

    def _abrir_resultado(self, it, _col):
        c = it.data(4, _PAPEL)
        if c and os.path.isdir(c):
            _abrir(c)
