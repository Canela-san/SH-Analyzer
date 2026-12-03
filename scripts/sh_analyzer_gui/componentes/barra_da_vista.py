"""A barra de cima de cada vista (docs/gui-plano-v1.1.md, B.2): a mesma em todas.

* **À direita da primeira linha, fixas, as ferramentas de leitura:** botões de ícone, na mesma ordem em todas as
  vistas (Exibir, Voltar, Ajustar, Zoom em caixa, Grade, Picos, Valores, Cursores, Anotar, as escalas e a ajuda).
  Nunca quebram de linha: sem espaço, perdem o texto e ficam só com o ícone.
* **As escolhas da vista** (os segmentados, os seletores, as caixas próprias dela) enchem a primeira linha até as
  ferramentas e, o que não couber, desce para as linhas de baixo, que têm a largura inteira (``_LayoutDaBarra``).
* **"Exibir ▾":** as opções menos usadas, em caixas de seleção num menu que não fecha a cada clique. Com opção ligada
  ali dentro, o botão diz quantas ("Exibir · 2"), para o estado escondido não enganar.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QHBoxLayout, QLayout, QLayoutItem, QMenu, QSizePolicy, QToolButton, QWidget, QWidgetItem

from ..ajuda import botao_de_ajuda

LARGURA_MINIMA_DAS_ESCOLHAS = 200    # com menos que isso na primeira linha, as ferramentas ficam só com o ícone


class MenuQueFica(QMenu):
    """Um menu de caixas de seleção que não fecha a cada clique (ligar duas opções não pede abrir o menu duas
    vezes)."""

    def mouseReleaseEvent(self, evento) -> None:
        acao = self.actionAt(evento.position().toPoint())
        if acao is not None and acao.isCheckable() and acao.isEnabled():
            acao.trigger()
            evento.accept()
            return
        super().mouseReleaseEvent(evento)

    def keyPressEvent(self, evento) -> None:
        acao = self.activeAction()
        if (evento.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) and acao is not None
                and acao.isCheckable() and acao.isEnabled()):
            acao.trigger()
            return
        super().keyPressEvent(evento)


class _LayoutDaBarra(QLayout):
    """As escolhas em fluxo, com o bloco da direita (as ferramentas) fixo no fim da primeira linha: a primeira linha
    das escolhas vai até ele; as de baixo têm a largura inteira. Cada linha fica centrada na altura dela."""

    def __init__(self, parent: QWidget, espaco: int = 8):
        super().__init__(parent)
        self._itens: list[QLayoutItem] = []
        self._direita: QWidgetItem | None = None
        self._espaco = espaco
        self.largura_minima_da_direita = None          # a das ferramentas só com o ícone (a barra diz)

    def definir_direita(self, widget: QWidget) -> None:
        self.addChildWidget(widget)
        self._direita = QWidgetItem(widget)
        self.invalidate()

    # Os nomes em inglês são os que o Qt chama.
    def addItem(self, item: QLayoutItem) -> None:
        self._itens.append(item)

    def count(self) -> int:
        return len(self._itens) + (1 if self._direita is not None else 0)

    def itemAt(self, indice: int) -> QLayoutItem | None:
        if 0 <= indice < len(self._itens):
            return self._itens[indice]
        return self._direita if indice == len(self._itens) else None

    def takeAt(self, indice: int) -> QLayoutItem | None:
        if 0 <= indice < len(self._itens):
            return self._itens.pop(indice)
        if indice == len(self._itens) and self._direita is not None:
            item, self._direita = self._direita, None
            return item
        return None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, largura: int) -> int:
        return self._arranjar(QRect(0, 0, largura, 0), so_medir=True)

    def setGeometry(self, retangulo: QRect) -> None:
        super().setGeometry(retangulo)
        self._arranjar(retangulo, so_medir=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        m = self.contentsMargins()
        direita = self._direita.sizeHint() if self._visivel(self._direita) else QSize(0, 0)
        if self.largura_minima_da_direita is not None:     # o texto e o do meio saem antes de faltar espaço
            direita = QSize(min(direita.width(), self.largura_minima_da_direita()), direita.height())
        largura = max([direita.width()] + [i.minimumSize().width() for i in self._itens if self._visivel(i)])
        altura = max([direita.height()] + [i.minimumSize().height() for i in self._itens if self._visivel(i)])
        return QSize(largura + m.left() + m.right(), altura + m.top() + m.bottom())

    @staticmethod
    def _visivel(item: QLayoutItem | None) -> bool:
        return item is not None and (item.widget() is None or not item.widget().isHidden())

    def _arranjar(self, r: QRect, so_medir: bool) -> int:
        m = self.contentsMargins()
        area = r.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        direita = self._direita.sizeHint() if self._visivel(self._direita) else QSize(0, 0)
        limite = area.right() - (direita.width() + self._espaco if direita.width() else 0)
        linhas: list[list[tuple[QLayoutItem, QSize, int]]] = [[]]
        x = area.x()
        for item in self._itens:
            if not self._visivel(item):
                continue
            tamanho = item.sizeHint()
            if x + tamanho.width() - 1 > limite and (linhas[-1] or len(linhas) == 1):
                linhas.append([])
                x, limite = area.x(), area.right()
            linhas[-1].append((item, tamanho, x))
            x += tamanho.width() + self._espaco
        y = area.y()
        for n, linha in enumerate(linhas):
            altura = max([t.height() for _, t, _ in linha] + ([direita.height()] if n == 0 else [0]))
            if not so_medir:
                for item, tamanho, x in linha:
                    item.setGeometry(QRect(QPoint(x, y + (altura - tamanho.height()) // 2), tamanho))
                if n == 0 and self._visivel(self._direita):
                    self._direita.setGeometry(QRect(QPoint(area.right() - direita.width() + 1,
                                                           y + (altura - direita.height()) // 2), direita))
            y += altura + (self._espaco // 2 if n + 1 < len(linhas) and linha else 0)
        return y - r.y() + m.bottom()


class BarraDaVista(QWidget):
    """Ver o começo do arquivo."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("barra_da_vista")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        politica = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        politica.setHeightForWidth(True)
        self.setSizePolicy(politica)
        self._layout = _LayoutDaBarra(self, espaco=8)
        self._layout.setContentsMargins(8, 4, 8, 4)
        self._direita = QWidget()
        self._direita.setObjectName("direita_da_barra")
        linha = QHBoxLayout(self._direita)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(8)
        self._meio = QHBoxLayout()
        self._meio.setContentsMargins(0, 0, 0, 0)
        linha.addLayout(self._meio)
        self.ferramentas = QWidget()
        self.ferramentas.setObjectName("ferramentas_da_vista")
        self._linha_das_ferramentas = QHBoxLayout(self.ferramentas)
        self._linha_das_ferramentas.setContentsMargins(0, 0, 0, 0)
        self._linha_das_ferramentas.setSpacing(2)
        linha.addWidget(self.ferramentas)
        self._layout.definir_direita(self._direita)
        self._layout.largura_minima_da_direita = lambda: self._largura_das_ferramentas(False)
        self.exibir: QToolButton | None = None
        self.menu_exibir: MenuQueFica | None = None
        self._com_texto: list[QToolButton] = []
        self._so_icones = False
        self._medir = QTimer(self)
        self._medir.setSingleShot(True)
        self._medir.setInterval(0)
        self._medir.timeout.connect(self._ajustar_textos)

    # ------------------------------------------------------------------ montar

    def adicionar_escolha(self, widget: QWidget) -> QWidget:
        self._layout.addWidget(widget)
        return widget

    def adicionar_no_meio(self, widget: QWidget) -> QWidget:
        """Logo antes das ferramentas, na primeira linha (a informação da janela de tempo); sai quando falta espaço."""
        self._meio.addWidget(widget)
        return widget

    def adicionar_ferramenta(self, acao: QAction | QWidget, nome: str | None = None, *, menu: QMenu | None = None,
                             com_texto: bool = True) -> QWidget:
        """Um botão de ferramenta à direita (ou o ``widget`` pronto). Com ícone e ``com_texto``, o texto vai ao lado
        dele enquanto couber; ``menu`` vira a setinha do botão (a grade: os três estados)."""
        if not isinstance(acao, QAction):
            self._linha_das_ferramentas.addWidget(acao)
            return acao
        botao = QToolButton()
        botao.setDefaultAction(acao)
        botao.setAutoRaise(True)
        botao.setIconSize(QSize(16, 16))
        botao.setProperty("variante", "fantasma")
        if nome:
            botao.setObjectName(f"botao_{nome}")
        if menu is not None:
            botao.setMenu(menu)
            botao.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        if acao.icon().isNull():
            botao.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        elif com_texto:
            self._com_texto.append(botao)
            botao.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if self._so_icones
                                     else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        else:
            botao.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._linha_das_ferramentas.addWidget(botao)
        self._medir.start()
        return botao

    def adicionar_ajuda(self, secao: str) -> QToolButton:
        botao = botao_de_ajuda(secao)
        self._linha_das_ferramentas.addWidget(botao)
        return botao

    def opcao_exibir(self, texto: str, nome: str, dica: str = "") -> QAction:
        """Uma caixa de seleção no menu "Exibir ▾" (criado na primeira, no começo das ferramentas)."""
        if self.exibir is None or self.menu_exibir is None:
            self.menu_exibir = MenuQueFica(self)
            self.menu_exibir.setObjectName("menu_exibir")
            self.menu_exibir.setToolTipsVisible(True)
            self.exibir = QToolButton()
            self.exibir.setObjectName("botao_exibir")
            self.exibir.setToolTip(self.tr("O que o gráfico mostra além das curvas"))
            self.exibir.setProperty("variante", "fantasma")
            self.exibir.setAutoRaise(True)
            self.exibir.setMenu(self.menu_exibir)
            self.exibir.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self._linha_das_ferramentas.insertWidget(0, self.exibir)
            self._contar()
        acao = QAction(texto, self)
        acao.setObjectName(nome)
        acao.setCheckable(True)
        if dica:
            acao.setToolTip(dica)
        acao.toggled.connect(lambda _=False: self._contar())
        acao.changed.connect(self._contar)
        self.menu_exibir.addAction(acao)
        return acao

    @property
    def ligadas_no_exibir(self) -> int:
        if self.menu_exibir is None:
            return 0
        return sum(1 for a in self.menu_exibir.actions() if a.isCheckable() and a.isChecked())

    def _contar(self) -> None:
        if self.exibir is None:
            return
        n = self.ligadas_no_exibir
        self.exibir.setText(self.tr("Exibir ▾") if n == 0 else self.tr("Exibir · {} ▾").format(n))

    # ------------------------------------------------------------------ o texto das ferramentas

    def _largura_das_ferramentas(self, com_texto: bool) -> int:
        total = 0
        visiveis = 0
        for i in range(self._linha_das_ferramentas.count()):
            w = self._linha_das_ferramentas.itemAt(i).widget()
            if w is None or w.isHidden():
                continue
            visiveis += 1
            if w in self._com_texto:
                estilo = w.toolButtonStyle()
                w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if com_texto
                                     else Qt.ToolButtonStyle.ToolButtonIconOnly)
                total += w.sizeHint().width()
                w.setToolButtonStyle(estilo)
            else:
                total += w.sizeHint().width()
        return total + self._linha_das_ferramentas.spacing() * max(0, visiveis - 1)

    def _ajustar_textos(self) -> None:
        # O do meio (a informação da janela) sai antes de as ferramentas ficarem apertadas demais.
        meio = [self._meio.itemAt(i).widget() for i in range(self._meio.count())]
        meio = [w for w in meio if w is not None]
        largura_do_meio = sum(w.sizeHint().width() + 8 for w in meio)
        cabe_o_meio = self.width() - 16 - largura_do_meio - self._largura_das_ferramentas(False) >= \
            LARGURA_MINIMA_DAS_ESCOLHAS // 2
        for w in meio:
            if w.isHidden() == cabe_o_meio:
                w.setVisible(cabe_o_meio)
        if self._com_texto:
            livre = self.width() - 16 - (largura_do_meio if cabe_o_meio else 0) - self._largura_das_ferramentas(True)
            so_icones = livre < LARGURA_MINIMA_DAS_ESCOLHAS
            estilo = (Qt.ToolButtonStyle.ToolButtonIconOnly if so_icones
                      else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            self._so_icones = so_icones
            for b in self._com_texto:
                if b.toolButtonStyle() != estilo:
                    b.setToolButtonStyle(estilo)
        self._layout.invalidate()

    @property
    def so_icones(self) -> bool:
        return self._so_icones

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._ajustar_textos()


__all__ = ["BarraDaVista", "MenuQueFica"]
