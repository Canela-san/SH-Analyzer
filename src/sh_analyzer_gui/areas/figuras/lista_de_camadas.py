"""As camadas da página das Figuras (docs/plan-v1.5.md, FIG-04 e FIG-06): cada painel e cada objeto numa linha, o da frente
em cima. O clique escolhe na página, o olho esconde, o cadeado trava, arrastar muda a ordem e o duplo clique dá um nome.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import NamedTuple

from PySide6.QtCore import QEvent, QModelIndex, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ... import idioma
from ...dados.figura import Figura, Painel
from ...dados.objetos_da_pagina import Objeto
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema, icone

ALTURA = 28
BOTAO = 22  # px: a largura do olho e a do cadeado
PAPEL_ID = int(Qt.ItemDataRole.UserRole)
PAPEL_DA_CAMADA = PAPEL_ID + 1
ICONES_DO_TIPO = {
    "texto": "texto",
    "linha": "linha",
    "seta": "seta",
    "polilinha": "quebrada",
    "retangulo": "retangulo",
    "elipse": "elipse",
    "poligono": "poligono",
    "chave": "chaveta",
    "balao": "balao",
    "chamada": "chamada",
    "imagem": "imagem",
    "equacao": "equacao",
    "legenda": "legenda",
    "qr": "qr",
}


class CamadaNaLista(NamedTuple):
    id: str
    nome: str
    icone: str
    oculta: bool = False
    travada: bool = False
    grupo: str = ""
    renomeavel: bool = True  # o nome de um painel é o da vista ou o do título dele


def camadas(figura: Figura, nome_do_painel, icone_do_painel) -> list[CamadaNaLista]:
    """As linhas da lista, a da frente primeiro."""
    saida = []
    for id_ in reversed(figura.em_camadas()):
        i = figura.item(id_)
        if isinstance(i, Objeto):
            nome = idioma.t(i.rotulo)
            saida.append(CamadaNaLista(id_, nome, ICONES_DO_TIPO[i.tipo], i.oculto, i.travado, i.grupo))
        elif isinstance(i, Painel):
            saida.append(CamadaNaLista(id_, nome_do_painel(i), icone_do_painel(i), i.oculto, i.travado, i.grupo, False))
    return saida


class _DesenhoDaCamada(QStyledItemDelegate):
    def sizeHint(self, opcao, indice) -> QSize:
        return QSize(super().sizeHint(opcao, indice).width(), ALTURA)

    @staticmethod
    def zonas(linha) -> tuple[QRectF, QRectF]:
        """O olho e o cadeado, à direita."""
        r = QRectF(linha)
        cadeado = QRectF(r.right() - BOTAO - 2, r.top(), BOTAO, r.height())
        return cadeado.translated(-BOTAO, 0), cadeado

    def paint(self, p: QPainter, opcao: QStyleOptionViewItem, indice: QModelIndex) -> None:
        t, c = aparencia().tema, indice.data(PAPEL_DA_CAMADA)
        if not isinstance(c, CamadaNaLista):
            super().paint(p, opcao, indice)
            return
        escolhida = bool(opcao.state & QStyle.StateFlag.State_Selected)
        em_cima = bool(opcao.state & QStyle.StateFlag.State_MouseOver)
        caixa = QRectF(opcao.rect).adjusted(0, 1, 0, -1)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if escolhida or em_cima:
            fundo = QColor(t.acento if escolhida else t.texto)
            fundo.setAlphaF(0.13 if escolhida else 0.05)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fundo)
            p.drawRoundedRect(caixa, 5, 5)
        x = caixa.left() + 8
        if c.grupo:  # os do mesmo grupo, com a barrinha à esquerda
            p.setPen(QPen(QColor(t.borda_forte), 2.0))
            p.drawLine(int(x), int(caixa.top()), int(x), int(caixa.bottom()))
            x += 8
        cor = t.mudo if c.oculta else t.acento if escolhida else t.texto
        meio = caixa.center().y()
        p.drawPixmap(int(x), int(meio - 8), icone(c.icone, t.mudo if c.oculta else t.texto2).pixmap(16, 16))
        x += 24
        olho, cadeado = self.zonas(opcao.rect)
        if c.oculta or em_cima or escolhida:
            self._botao(p, olho, "olho", t.mudo if c.oculta else t.texto2, riscado=c.oculta)
        if c.travada or em_cima or escolhida:
            self._botao(p, cadeado, "cadeado" if c.travada else "cadeado_aberto", t.texto if c.travada else t.mudo)
        p.setFont(opcao.font)
        p.setPen(QColor(cor))
        largura = max(olho.left() - x - 4, 0.0)
        texto = QFontMetrics(opcao.font).elidedText(c.nome, Qt.TextElideMode.ElideRight, int(largura))
        p.drawText(QRectF(x, caixa.top(), largura, caixa.height()), Qt.AlignmentFlag.AlignVCenter, texto)
        p.restore()

    @staticmethod
    def _botao(p: QPainter, onde: QRectF, nome: str, cor: str, riscado: bool = False) -> None:
        c = onde.center()
        p.drawPixmap(int(c.x() - 7), int(c.y() - 7), icone(nome, cor, 14).pixmap(14, 14))
        if riscado:
            p.setPen(QPen(QColor(cor), 1.4))
            p.drawLine(int(c.x() - 6), int(c.y() + 6), int(c.x() + 6), int(c.y() - 6))

    def createEditor(self, parent, _opcao, _indice):
        campo = QLineEdit(parent)
        campo.setObjectName("nome_da_camada")
        return campo

    def setEditorData(self, campo, indice) -> None:
        campo.setText(indice.data(PAPEL_DA_CAMADA).nome)
        campo.selectAll()

    def setModelData(self, campo, _modelo, indice) -> None:
        lista = self.parent()
        if isinstance(lista, ListaDeCamadas):
            lista.renomeou.emit(indice.data(PAPEL_ID), campo.text())

    def updateEditorGeometry(self, campo, opcao, _indice) -> None:
        campo.setGeometry(opcao.rect.adjusted(28, 1, 0, -1).intersected(opcao.rect).adjusted(0, 0, -2 * BOTAO, 0))


class ListaDeCamadas(QListWidget):
    escolheu = Signal(list)
    mudouAOrdem = Signal(str, int)  # o id e o lugar na pilha (0: o fundo)
    olhoClicado = Signal(str)
    cadeadoClicado = Signal(str)
    renomeou = Signal(str, str)
    menuPedido = Signal(QPoint)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("lista_de_camadas")
        self.setAccessibleName(self.tr("Camadas"))
        self.setItemDelegate(_DesenhoDaCamada(self))
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda p: self.menuPedido.emit(self.viewport().mapToGlobal(p)))
        self.itemSelectionChanged.connect(self._escolheu)
        self._linhas: list[CamadaNaLista] = []
        self._mudando = False
        aparencia().mudou.connect(self._tema_mudou)

    def _tema_mudou(self, _tema) -> None:
        self.viewport().update()

    def mostrar(self, linhas: Sequence[CamadaNaLista], escolhidas: Collection[str]) -> None:
        """As camadas de agora; só refaz a lista quando uma linha é outra."""
        self._mudando = True
        try:
            antes, linhas = self._linhas, list(linhas)
            if linhas != antes:
                self._linhas = linhas
                if [a.id for a in linhas] != [a.id for a in antes] or self.count() != len(antes):
                    antes = []
                    self.clear()
                    for _c in linhas:
                        self.addItem(QListWidgetItem())
                for k, c in enumerate(linhas):
                    if antes and antes[k] == c:
                        continue
                    item = self.item(k)
                    item.setText(c.nome)
                    item.setData(PAPEL_ID, c.id)
                    item.setData(PAPEL_DA_CAMADA, c)
                    editavel = Qt.ItemFlag.ItemIsEditable
                    item.setFlags(item.flags() | editavel if c.renomeavel else item.flags() & ~editavel)
            self.escolher(escolhidas)
        finally:
            self._mudando = False

    def ids(self) -> list[str]:
        return [self.item(k).data(PAPEL_ID) for k in range(self.count())]

    def escolher(self, ids: Collection[str]) -> None:
        """A escolha da página, aqui; a primeira fica à vista."""
        antes, self._mudando = self._mudando, True
        try:
            daqui, mudou = self.ids(), False
            for k, id_ in enumerate(daqui):
                item = self.item(k)
                if item.isSelected() != (id_ in ids):
                    item.setSelected(id_ in ids)
                    mudou = True
            primeira = next((k for k, i in enumerate(daqui) if i in ids), None)
            if mudou and primeira is not None:
                self.scrollToItem(self.item(primeira))
        finally:
            self._mudando = antes

    def _escolheu(self) -> None:
        if not self._mudando:
            self.escolheu.emit([i.data(PAPEL_ID) for i in self.selectedItems()])

    def _zona_em(self, ponto: QPoint) -> tuple[str, str]:
        """O id da linha e o que está sob o mouse nela: ``olho``, ``cadeado`` ou nada."""
        item = self.itemAt(ponto)
        if item is None:
            return "", ""
        olho, cadeado = _DesenhoDaCamada.zonas(self.visualItemRect(item))
        zona = "olho" if olho.contains(ponto) else "cadeado" if cadeado.contains(ponto) else ""
        return item.data(PAPEL_ID), zona

    def mousePressEvent(self, evento) -> None:
        id_, zona = self._zona_em(evento.position().toPoint())
        if zona and evento.button() == Qt.MouseButton.LeftButton:
            (self.olhoClicado if zona == "olho" else self.cadeadoClicado).emit(id_)
            return
        super().mousePressEvent(evento)

    def mouseDoubleClickEvent(self, evento) -> None:
        if self._zona_em(evento.position().toPoint())[1]:
            self.mousePressEvent(evento)
            return
        super().mouseDoubleClickEvent(evento)

    def viewportEvent(self, evento) -> bool:
        if evento.type() == QEvent.Type.ToolTip:
            _id, zona = self._zona_em(evento.pos())
            dicas = {
                "olho": self.tr("Mostrar ou esconder"),
                "cadeado": self.tr("Travar ou destravar"),
                "": self.tr("Arraste para mudar a ordem; o duplo clique muda o nome"),
            }
            QToolTip.showText(evento.globalPos(), dicas[zona] if _id else "", self)
            return True
        return super().viewportEvent(evento)

    def dropEvent(self, evento) -> None:
        antes = self.ids()
        super().dropEvent(evento)
        self.reordenou(antes)

    def reordenou(self, antes: list[str]) -> None:
        """Depois do arrasto: a linha que mudou de lugar sai com o lugar novo dela, contado do fundo."""
        depois = self.ids()
        self._linhas = []  # a figura nova refaz as linhas
        if depois == antes or sorted(depois) != sorted(antes):
            return
        for id_ in depois:
            if [i for i in antes if i != id_] == [i for i in depois if i != id_]:
                self.mudouAOrdem.emit(id_, len(depois) - 1 - depois.index(id_))
                return


class PainelDeCamadas(QWidget):
    """O título, com os botões da ordem, e a lista."""

    ordemPedida = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("painel_de_camadas")
        self.lista = ListaDeCamadas()
        titulo = QLabel(self.tr("Camadas"))
        titulo.setObjectName("grupo_de_inserir")
        cabeca = QHBoxLayout()
        cabeca.setContentsMargins(10, 6, 6, 2)
        cabeca.setSpacing(0)
        cabeca.addWidget(titulo, 1)
        self.botoes: dict[str, QToolButton] = {}
        for como, nome_do_icone, dica in (
            ("avancar", "cima", self.tr("Avançar uma camada (Ctrl+])")),
            ("recuar", "baixo", self.tr("Recuar uma camada (Ctrl+[)")),
            ("frente", "frente", self.tr("Trazer para a frente (Ctrl+Shift+])")),
            ("tras", "tras", self.tr("Enviar para trás (Ctrl+Shift+[)")),
        ):
            b = QToolButton()
            b.setObjectName(f"camada_{como}")
            b.setProperty("variante", "fantasma")
            b.setAutoRaise(True)
            b.setFixedSize(QSize(26, 24))
            b.setToolTip(dica)
            b.setAccessibleName(dica)
            IconeDoTema(b, nome_do_icone)
            b.clicked.connect(lambda _=False, c=como: self.ordemPedida.emit(c))
            self.botoes[como] = b
            cabeca.addWidget(b)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addLayout(cabeca)
        coluna.addWidget(self.lista, 1)

    def mostrar(self, linhas: Sequence[CamadaNaLista], escolhidas: Collection[str]) -> None:
        self.lista.mostrar(linhas, escolhidas)
        self._ligar_os_botoes(escolhidas)

    def escolher(self, escolhidas: Collection[str]) -> None:
        self.lista.escolher(escolhidas)
        self._ligar_os_botoes(escolhidas)

    def _ligar_os_botoes(self, escolhidas: Collection[str]) -> None:
        for b in self.botoes.values():
            b.setEnabled(bool(escolhidas))


__all__ = ["CamadaNaLista", "ListaDeCamadas", "PainelDeCamadas", "camadas"]
