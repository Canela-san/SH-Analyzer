"""A lista das anotações da vista aberta (docs/gui-melhorias.md, seção 3): a aba "Anotações" do painel de baixo.

Cada linha é uma anotação: o tipo, o texto e onde ela está (o tempo ou a frequência). Os grupos (``Anotacao.grupo``)
são as pastas da lista: a caixa de um grupo mostra e esconde todas as dele juntas, e a de uma linha, só ela. O clique
numa linha escolhe a anotação no gráfico e leva a vista até ela (se ela estiver fora); o duplo clique muda o texto.
Os botões: travar ou destravar todas, mostrar todas e pôr as escolhidas num grupo. Cada mudança é um passo de desfazer
(pelo dono das anotações da vista, ``anotacoes.AnotacoesDaVista``).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QInputDialog,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ...componentes.basicos import Botao
from ...componentes.fluxo import LayoutDeFluxo
from ...componentes.numeros import quantos, separador_decimal
from ...componentes.painel import EstadoVazio
from ...dados.anotacoes import TIPOS, Anotacao, formatar

PAPEL_ID = Qt.ItemDataRole.UserRole
PAPEL_GRUPO = Qt.ItemDataRole.UserRole + 1


class ListaDeAnotacoes(QWidget):
    """A lista das anotações da vista à frente. :meth:`mostrar` troca a vista (``widget``: o da aba, com ``vista`` e
    ``anotacoes``; ``None`` sem vista ou numa vista sem anotações)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("lista_de_anotacoes")
        self.widget = None
        self.pedir_grupo = self._pedir_grupo  # os testes trocam (o diálogo do sistema)
        self.resumo = QLabel()
        self.resumo.setObjectName("resumo_das_anotacoes")
        self.botao_travar = Botao(self.tr("Travar todas"), "fantasma", "cadeado")
        self.botao_travar.setObjectName("travar_todas")
        self.botao_travar.clicked.connect(self.travar_ou_destravar_todas)
        self.botao_mostrar = Botao(self.tr("Mostrar todas"), "fantasma", "olho")
        self.botao_mostrar.setObjectName("mostrar_todas")
        self.botao_mostrar.clicked.connect(self.mostrar_todas)
        self.botao_grupo = Botao(self.tr("Pôr no grupo…"), "fantasma", "camadas")
        self.botao_grupo.setObjectName("por_no_grupo")
        self.botao_grupo.setToolTip(self.tr("Junta as anotações escolhidas num grupo (um nome vazio as tira dele)"))
        self.botao_grupo.clicked.connect(lambda: self.por_no_grupo())
        self.botoes = (self.botao_grupo, self.botao_mostrar, self.botao_travar)
        topo = LayoutDeFluxo()  # numa janela estreita, os botões descem para a linha de baixo
        topo.setContentsMargins(10, 6, 10, 0)
        for w in (self.resumo, *self.botoes):
            topo.addWidget(w)
        self.vazio = EstadoVazio(self.tr("Sem anotações"), " ", icone_nome="texto", compacto=True)
        self.arvore = QTreeWidget()
        self.arvore.setObjectName("arvore_das_anotacoes")
        self.arvore.setHeaderLabels([self.tr("Anotação"), self.tr("Texto"), self.tr("Onde")])
        self.arvore.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.arvore.setRootIsDecorated(True)
        self.arvore.setUniformRowHeights(True)
        cabecalho = self.arvore.header()
        cabecalho.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        cabecalho.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        cabecalho.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.arvore.itemChanged.connect(self._caixa_mudou)
        self.arvore.itemClicked.connect(self._clicou)
        self.arvore.itemDoubleClicked.connect(self._duplo_clique)
        self.arvore.itemSelectionChanged.connect(self._escolha_mudou)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(4)
        coluna.addLayout(topo)
        coluna.addWidget(self.arvore, 1)
        coluna.addWidget(self.vazio, 1)
        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(0)
        self._espera.timeout.connect(self.atualizar)
        self.mostrar(None)

    # ------------------------------------------------------------------ a vista

    @property
    def dono(self):
        w = self.widget
        return getattr(w, "anotacoes", None) if w is not None and isValid(w) else None

    @property
    def vista(self):
        dono = self.dono
        return dono.vista if dono is not None else None

    def mostrar(self, widget) -> None:
        antigo = self.dono
        if antigo is not None:
            try:
                antigo.vista.mudou.disconnect(self._vista_mudou)
                antigo.selecaoMudou.disconnect(self._escolha_do_grafico)
            except (RuntimeError, TypeError):
                pass
        self.widget = widget if getattr(widget, "anotacoes", None) is not None else None
        dono = self.dono
        if dono is not None:
            dono.vista.mudou.connect(self._vista_mudou)
            dono.selecaoMudou.connect(self._escolha_do_grafico)
        self.atualizar()

    def _vista_mudou(self, _vista, campos) -> None:
        if not campos or "anotacoes" in campos:
            self._espera.start()

    # ------------------------------------------------------------------ a árvore

    def _onde(self, a: Anotacao) -> str:
        dono = self.dono
        unidade = "Hz" if dono is not None and dono.frequencia else "s"
        sep = separador_decimal()
        if a.x1 is not None and a.tipo != "seta":
            return f"{formatar(a.x0, unidade, sep)} → {formatar(a.x1, unidade, sep)}"
        return formatar(a.x0, unidade, sep)

    def atualizar(self) -> None:
        vista = self.vista
        anotacoes = tuple(vista.anotacoes) if vista is not None else ()
        escolhidas = set(self.dono.selecionadas) if self.dono is not None else set()
        with QSignalBlocker(self.arvore):
            self.arvore.clear()
            grupos: dict[str, QTreeWidgetItem] = {}
            for a in anotacoes:
                pai = None
                if a.grupo:
                    pai = grupos.get(a.grupo)
                    if pai is None:
                        pai = grupos[a.grupo] = QTreeWidgetItem(self.arvore, [a.grupo])
                        pai.setData(0, PAPEL_GRUPO, a.grupo)
                        pai.setFlags(pai.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
                        fonte = pai.font(0)
                        fonte.setBold(True)
                        pai.setFont(0, fonte)
                        pai.setExpanded(True)
                texto = self.dono.texto_de(a).replace("\n", " ") if self.dono is not None else ""
                nome = TIPOS[a.tipo] + ("  🔒" if a.travada else "")
                item = QTreeWidgetItem(pai if pai is not None else self.arvore, [nome, texto, self._onde(a)])
                item.setData(0, PAPEL_ID, a.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, Qt.CheckState.Unchecked if a.oculta else Qt.CheckState.Checked)
                item.setToolTip(0, self.tr("A caixa mostra ou esconde a anotação (no gráfico e na figura)"))
                if a.id in escolhidas:
                    item.setSelected(True)
        n = len(anotacoes)
        self.vazio.texto.setText(
            self.tr("Abra uma vista para ver as anotações dela.")
            if vista is None
            else self.tr("O clique direito no gráfico (ou a barra de anotação) põe uma nesta vista.")
        )
        for w in (self.resumo, *self.botoes, self.arvore):
            w.setVisible(n > 0)
        self.vazio.setVisible(not n)
        if n:
            ocultas = sum(a.oculta for a in anotacoes)
            self.resumo.setText(
                quantos(n, self.tr("{} anotação nesta vista"), self.tr("{} anotações nesta vista"))
                + (self.tr(" ({} escondidas)").format(ocultas) if ocultas else "")
            )
        todas_travadas = bool(n) and all(a.travada for a in anotacoes)
        self.botao_travar.setText(self.tr("Destravar todas") if todas_travadas else self.tr("Travar todas"))
        self.botao_mostrar.setEnabled(any(a.oculta for a in anotacoes))

    def _anotacao(self, id_: str) -> Anotacao | None:
        vista = self.vista
        return next((a for a in vista.anotacoes if a.id == id_), None) if vista is not None else None

    def _caixa_mudou(self, item: QTreeWidgetItem, coluna: int) -> None:
        if coluna != 0 or self.dono is None:
            return
        id_ = item.data(0, PAPEL_ID)
        if id_ is not None:
            a = self._anotacao(id_)
            oculta = item.checkState(0) == Qt.CheckState.Unchecked
            if a is not None and a.oculta != oculta:
                self.dono.mudar(
                    [a.com(oculta=oculta)], self.tr("Esconder a anotação") if oculta else self.tr("Mostrar a anotação")
                )
            return
        grupo = item.data(0, PAPEL_GRUPO)
        estado = item.checkState(0)
        if grupo is None or estado == Qt.CheckState.PartiallyChecked or self.vista is None or self.dono is None:
            return
        oculta = estado == Qt.CheckState.Unchecked
        novas = [a.com(oculta=oculta) for a in self.vista.anotacoes if a.grupo == grupo and a.oculta != oculta]
        if novas:
            self.dono.mudar(
                novas,
                self.tr("Esconder o grupo {}").format(grupo) if oculta else self.tr("Mostrar o grupo {}").format(grupo),
            )

    def _ids_escolhidos(self) -> list[str]:
        return [i.data(0, PAPEL_ID) for i in self.arvore.selectedItems() if i.data(0, PAPEL_ID) is not None]

    def _escolha_mudou(self) -> None:
        if self.dono is not None:
            self.dono.escolher(self._ids_escolhidos())

    def _escolha_do_grafico(self) -> None:
        """A escolha feita no gráfico aparece na lista."""
        dono = self.dono
        if dono is None:
            return
        with QSignalBlocker(self.arvore):
            for k in range(self.arvore.topLevelItemCount()):
                topo = self.arvore.topLevelItem(k)
                if topo is None:
                    continue
                for item in [topo, *(topo.child(j) for j in range(topo.childCount()))]:
                    id_ = item.data(0, PAPEL_ID) if item is not None else None
                    if item is not None and id_ is not None:
                        item.setSelected(id_ in dono.selecionadas)

    def _clicou(self, item: QTreeWidgetItem, _coluna: int) -> None:
        id_ = item.data(0, PAPEL_ID)
        a = self._anotacao(id_) if id_ is not None else None
        if a is not None:
            self.ir_para(a)

    def _duplo_clique(self, item: QTreeWidgetItem, _coluna: int) -> None:
        id_ = item.data(0, PAPEL_ID)
        a = self._anotacao(id_) if id_ is not None else None
        if a is not None and self.dono is not None:
            self.dono.editar_texto(a)

    # ------------------------------------------------------------------ as ações

    def ir_para(self, a: Anotacao) -> None:
        """Escolhe a anotação no gráfico e, se ela estiver fora, leva a vista até ela com a mesma largura de agora
        (ou com uma folga em volta, se ela for mais larga que a janela)."""
        dono = self.dono
        w: Any = self.widget  # a vista de tempo ou a de espectro
        if dono is None:
            return
        dono.escolher([a.id])
        caixa = dono.caixa_da_faixa(a.faixa)
        if caixa is None or not isValid(caixa):
            return
        (v0, v1), _ = caixa.viewRange()
        x0, x1 = a.limites()[:2]
        e0, e1 = (float(v) for v in dono.para_eixo_np([x0, x1]))
        if v0 <= e0 and e1 <= v1:
            dono.destacar(caixa, x0, None if x1 == x0 else x1)
            return
        largura = v1 - v0
        if e1 - e0 > largura * 0.9:
            folga = 0.15 * (e1 - e0)
            n0, n1 = e0 - folga, e1 + folga
        else:
            centro = (e0 + e1) / 2
            n0, n1 = centro - largura / 2, centro + largura / 2
        d0, d1 = (float(v) for v in dono.do_eixo_np([n0, n1]))
        if dono.frequencia and hasattr(w, "mostrar_frequencias"):
            w.mostrar_frequencias(d0, d1, animar=True)
        elif hasattr(w, "mostrar_tempo"):
            w.mostrar_tempo(d0, d1, animar=True)
        QTimer.singleShot(60, lambda: dono.destacar(caixa, x0, None if x1 == x0 else x1) if isValid(caixa) else None)

    def travar_ou_destravar_todas(self) -> None:
        vista, dono = self.vista, self.dono
        if vista is None or dono is None or not vista.anotacoes:
            return
        travar = not all(a.travada for a in vista.anotacoes)
        novas = [a.com(travada=travar) for a in vista.anotacoes if a.travada != travar]
        dono.mudar(novas, self.tr("Travar todas as anotações") if travar else self.tr("Destravar todas as anotações"))

    def mostrar_todas(self) -> None:
        vista, dono = self.vista, self.dono
        if vista is None or dono is None:
            return
        novas = [a.com(oculta=False) for a in vista.anotacoes if a.oculta]
        if novas:
            dono.mudar(novas, self.tr("Mostrar todas as anotações"))

    def _pedir_grupo(self, sugestao: str) -> str | None:
        texto, ok = QInputDialog.getText(
            self, self.tr("Pôr no grupo"), self.tr("O nome do grupo (vazio: tira do grupo)"), text=sugestao
        )
        return texto.strip() if ok else None

    def por_no_grupo(self, nome: str | None = None) -> bool:
        """As escolhidas na lista (ou no gráfico) vão para o grupo ``nome`` (pergunta, se ``None``)."""
        vista, dono = self.vista, self.dono
        if vista is None or dono is None:
            return False
        ids = set(self._ids_escolhidos()) or set(dono.selecionadas)
        escolhidas = [a for a in vista.anotacoes if a.id in ids]
        if not escolhidas:
            return False
        if nome is None:
            nome = self.pedir_grupo(escolhidas[0].grupo)
            if nome is None:
                return False
        novas = [a.com(grupo=nome) for a in escolhidas if a.grupo != nome]
        if novas:
            dono.mudar(novas, self.tr("Pôr no grupo {}").format(nome) if nome else self.tr("Tirar do grupo"))
        return True
