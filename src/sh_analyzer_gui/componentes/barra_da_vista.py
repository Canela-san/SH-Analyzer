"""A barra de cima de cada vista (docs/gui-plano-v1.1.md, B.2): a mesma em todas.

* **À direita da primeira linha, fixas, as ferramentas de leitura:** botões de ícone, na mesma ordem em todas as
  vistas (Exibir, Voltar, Ajustar, Zoom em caixa, Grade, Picos, Valores, Cursores, Anotar, as escalas e a ajuda).
  Nunca quebram de linha. O padrão é só o ícone (o nome fica na dica); os nomes ao lado dos ícones são uma opção
  (:func:`mudar_nomes_nas_ferramentas`: o clique direito na barra, o menu da disposição e as Configurações), e com
  ela, sem espaço, os botões perdem o texto antes de apertar as escolhas.
* **A setinha do menu fica ao lado do ícone** (a grade: ``MenuButtonPopup``, com o espaço dela no QSS do tema), nunca
  por cima dele.
* **As escolhas da vista** (os segmentados, os seletores, as caixas próprias dela) enchem a primeira linha até as
  ferramentas e, o que não couber, desce para as linhas de baixo, que têm a largura inteira (``_LayoutDaBarra``).
* **O "Mais ▾" (VIS-12):** a barra fica numa linha. As ferramentas que não cabem ao lado das escolhas saem da direita
  para a esquerda (a ajuda e o Exibir ficam sempre) e vão para o menu do "Mais", na mesma ordem; nenhuma se perde, e
  cada uma continua na paleta. Com espaço, o "Mais" some.
* **O "Exibir" (o olho, ▾):** as opções menos usadas, em caixas de seleção num menu que não fecha a cada clique. Com
  opção fora do padrão ali dentro (uma ligada, ou uma das que vêm ligadas desligada, como a faixa da sonda do
  espectro), o botão diz quantas (o olho com "2", ou "Exibir · 2" com os nomes), para o estado escondido não
  enganar.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QMenu,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
    QWidgetItem,
)

from ..ajuda import botao_de_ajuda
from ..configuracao import gravar, ler_texto
from ..tema.icones import IconeDoTema
from ..tema.movimento import AparecerEsmaecendo
from .acessibilidade import rotular

LARGURA_MINIMA_DAS_ESCOLHAS = 200  # com menos que isso na primeira linha, as ferramentas ficam só com o ícone
CHAVE_DOS_NOMES = "aparencia/nomes_nas_ferramentas"
FERRAMENTAS_A_VISTA = 3  # VIS-12: as primeiras (Voltar, Ajustar, Zoom) saem para o "Mais" depois das escolhas


def _largura(w: QWidget) -> int:
    """A largura que o layout dá a ``w``: o sizeHint dentro do mínimo e do máximo (como o QWidgetItem, mas medida
    também com ``w`` escondido, como as ferramentas que estão no "Mais")."""
    return w.sizeHint().expandedTo(w.minimumSize()).boundedTo(w.maximumSize()).width()


class _Avisos(QObject):
    nomesMudaram = Signal(bool)


_avisos: _Avisos | None = None


def avisos() -> _Avisos:
    global _avisos
    if _avisos is None:
        _avisos = _Avisos()
    return _avisos


def nomes_nas_ferramentas() -> bool:
    """Se as ferramentas das vistas mostram o nome ao lado do ícone (o padrão: não, só o ícone)."""
    return ler_texto(CHAVE_DOS_NOMES, "nao") == "sim"


def mudar_nomes_nas_ferramentas(ligados: bool) -> None:
    """Grava a escolha e avisa todas as barras abertas (vale na hora)."""
    gravar(CHAVE_DOS_NOMES, "sim" if ligados else "nao")
    avisos().nomesMudaram.emit(bool(ligados))


def acao_dos_nomes(dono: QObject) -> QAction:
    """A caixa "Nomes ao lado dos ícones", ligada à escolha de todas as barras (para os menus)."""
    acao = QAction(_tr("Nomes ao lado dos ícones"), dono)
    acao.setObjectName("nomes_nas_ferramentas")
    acao.setCheckable(True)
    acao.setChecked(nomes_nas_ferramentas())
    acao.setToolTip(_tr("As ferramentas das vistas com o nome ao lado do ícone (o padrão: só o ícone, o nome na dica)"))
    acao.triggered.connect(mudar_nomes_nas_ferramentas)
    avisos().nomesMudaram.connect(acao.setChecked)
    return acao


def _tr(texto: str) -> str:
    return QCoreApplication.translate("BarraDaVista", texto)


class MenuQueFica(AparecerEsmaecendo, QMenu):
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
        if (
            evento.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)
            and acao is not None
            and acao.isCheckable()
            and acao.isEnabled()
        ):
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
        self.largura_minima_da_direita: Callable[[], int] | None = (
            None  # a das ferramentas só com o ícone (a barra diz)
        )

    def definir_direita(self, widget: QWidget) -> None:
        self.addChildWidget(widget)
        self._direita = QWidgetItem(widget)
        self.invalidate()

    # Os nomes em inglês são os que o Qt chama.
    def addItem(self, item: QLayoutItem) -> None:
        self._itens.append(item)

    def inserir(self, indice: int, widget: QWidget) -> None:
        """``widget`` volta à posição ``indice`` das escolhas (do "Mais" para a barra)."""
        self.addChildWidget(widget)
        self._itens.insert(indice, QWidgetItem(widget))
        self.invalidate()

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
        direita = self._tamanho_da_direita()
        if self.largura_minima_da_direita is not None:  # o texto e o do meio saem antes de faltar espaço
            direita = QSize(min(direita.width(), self.largura_minima_da_direita()), direita.height())
        largura = max([direita.width()] + [i.minimumSize().width() for i in self._itens if self._visivel(i)])
        altura = max([direita.height()] + [i.minimumSize().height() for i in self._itens if self._visivel(i)])
        return QSize(largura + m.left() + m.right(), altura + m.top() + m.bottom())

    def _tamanho_da_direita(self) -> QSize:
        item = self._direita
        return item.sizeHint() if item is not None and self._visivel(item) else QSize(0, 0)

    @staticmethod
    def _visivel(item: QLayoutItem | None) -> bool:
        return item is not None and ((w := item.widget()) is None or not w.isHidden())

    def _arranjar(self, r: QRect, so_medir: bool) -> int:
        m = self.contentsMargins()
        area = r.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        direita = self._tamanho_da_direita()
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
                if n == 0 and self._direita is not None and self._visivel(self._direita):
                    self._direita.setGeometry(
                        QRect(QPoint(area.right() - direita.width() + 1, y + (altura - direita.height()) // 2), direita)
                    )
            y += altura + (self._espaco // 2 if n + 1 < len(linhas) and linha else 0)
        return y - r.y() + m.bottom()


def _widgets(layout: QLayout) -> list[QWidget]:
    """Os widgets de um layout, na ordem (sem os espaços)."""
    itens = (layout.itemAt(i) for i in range(layout.count()))
    return [w for item in itens if item is not None and (w := item.widget()) is not None]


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
        self._nomes = nomes_nas_ferramentas()
        self._so_icones = not self._nomes
        avisos().nomesMudaram.connect(self._mudar_nomes)
        self._medir = QTimer(self)
        self._medir.setSingleShot(True)
        self._medir.setInterval(0)
        self._medir.timeout.connect(self._ajustar_textos)
        self.mais = QToolButton()  # VIS-12: o que não cabe na linha
        self.mais.setObjectName("botao_mais")
        self.mais.setText(self.tr("Mais"))
        self.mais.setToolTip(self.tr("As ferramentas que não cabem na barra"))
        self.mais.setProperty("variante", "fantasma")
        self.mais.setAutoRaise(True)
        self.mais.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.mais.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_mais = QMenu(self.mais)
        self.menu_mais.setObjectName("menu_mais")
        self.menu_mais.aboutToShow.connect(self._encher_o_mais)
        self.mais.setMenu(self.menu_mais)
        # As escolhas que não cabem: num painel dentro do menu do "Mais", na ordem da barra (e voltam com espaço).
        self.escolhas_de_fora = QWidget()
        self.escolhas_de_fora.setObjectName("escolhas_no_mais")
        coluna_de_fora = self._coluna_de_fora = QVBoxLayout(self.escolhas_de_fora)
        coluna_de_fora.setContentsMargins(8, 6, 8, 6)
        coluna_de_fora.setSpacing(6)
        # A ação do painel fica sempre no menu (só se esconde): assim o painel é sempre filho do menu, e as
        # escolhas que estão nele continuam dentro da vista (o findChildren, o tema, o fechar).
        self._acao_das_escolhas = QWidgetAction(self.menu_mais)
        self._acao_das_escolhas.setDefaultWidget(self.escolhas_de_fora)
        self.menu_mais.addAction(self._acao_das_escolhas)
        self._separador_do_mais = self.menu_mais.addSeparator()
        self._do_mais: list[QAction] = []  # o que o _encher_o_mais pôs (refeito a cada abertura)
        self._escolhas: list[QWidget] = []  # todas, na ordem da barra (as de fora também)
        self.mais.hide()
        self._linha_das_ferramentas.addWidget(self.mais)
        self._fora: list[QToolButton] = []  # as ferramentas que estão no "Mais", na ordem da barra
        self._ultima_assinatura: tuple = ()

    # ------------------------------------------------------------------ montar

    def adicionar_escolha(self, widget: QWidget) -> QWidget:
        """No fim das escolhas. Um campo logo depois de um rótulo leva o nome dele, para o leitor de tela."""
        if self._escolhas and isinstance(antes := self._escolhas[-1], QLabel):
            rotular(antes.text(), widget)
        self._layout.addWidget(widget)
        self._escolhas.append(widget)
        return widget

    def adicionar_no_meio(self, widget: QWidget) -> QWidget:
        """Logo antes das ferramentas, na primeira linha (a informação da janela de tempo); sai quando falta espaço."""
        self._meio.addWidget(widget)
        return widget

    def adicionar_ferramenta(
        self, acao: QAction | QWidget, nome: str | None = None, *, menu: QMenu | None = None, com_texto: bool = True
    ) -> QWidget:
        """Um botão de ferramenta à direita (ou o ``widget`` pronto). Com ícone e ``com_texto``, o texto vai ao lado
        dele enquanto couber; ``menu`` vira a setinha do botão (a grade: os três estados)."""
        if not isinstance(acao, QAction):
            self._linha_das_ferramentas.insertWidget(self._linha_das_ferramentas.indexOf(self.mais), acao)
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
            botao.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonIconOnly
                if self._so_icones
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
        else:
            botao.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._linha_das_ferramentas.insertWidget(self._linha_das_ferramentas.indexOf(self.mais), botao)
        self._medir.start()
        return botao

    def adicionar_ajuda(self, secao: str) -> QToolButton:
        botao = botao_de_ajuda(secao)
        self._linha_das_ferramentas.addWidget(botao)
        return botao

    def opcao_exibir(self, texto: str, nome: str, dica: str = "", *, ligada_por_padrao: bool = False) -> QAction:
        """Uma caixa de seleção no menu "Exibir ▾" (criado na primeira, no começo das ferramentas). Uma
        ``ligada_por_padrao`` conta no botão quando desligada."""
        if self.exibir is None or self.menu_exibir is None:
            self.menu_exibir = MenuQueFica(self)
            self.menu_exibir.setObjectName("menu_exibir")
            self.menu_exibir.setToolTipsVisible(True)
            self.exibir = QToolButton()
            self.exibir.setObjectName("botao_exibir")
            self.exibir.setToolTip(self.tr("Exibir: o que o gráfico mostra além das curvas"))
            self.exibir.setProperty("variante", "fantasma")
            self.exibir.setAutoRaise(True)
            self.exibir.setIconSize(QSize(16, 16))
            IconeDoTema(self.exibir, "olho")
            self.exibir.setMenu(self.menu_exibir)
            self.exibir.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            self._linha_das_ferramentas.insertWidget(0, self.exibir)
            self._contar()
        acao = QAction(texto, self)
        acao.setObjectName(nome)
        acao.setCheckable(True)
        acao.setProperty("ligada_por_padrao", ligada_por_padrao)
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
        return sum(
            1
            for a in self.menu_exibir.actions()
            if a.isCheckable() and a.isChecked() != bool(a.property("ligada_por_padrao"))
        )

    def _contar(self) -> None:
        if self.exibir is None:
            return
        n = self.ligadas_no_exibir
        if self._nomes and not self._so_icones:
            texto = self.tr("Exibir") if n == 0 else self.tr("Exibir · {}").format(n)
        else:  # só o olho (e quantas estão ligadas); a setinha é do QSS
            texto = "" if n == 0 else str(n)
        self.exibir.setText(texto)
        self.exibir.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon if texto else Qt.ToolButtonStyle.ToolButtonIconOnly
        )

    # ------------------------------------------------------------------ o texto das ferramentas

    def _largura_das_ferramentas(self, com_texto: bool) -> int:
        """A largura de todas as ferramentas na barra, as que estão no "Mais" também (sem o "Mais"): a decisão do
        texto e a do meio não dependem do que o "Mais" levou, e a conta dá o mesmo a cada chamada."""
        total = 0
        visiveis = 0
        for w in _widgets(self._linha_das_ferramentas):
            if w is self.mais or (w.isHidden() and w not in self._fora):
                continue
            visiveis += 1
            if w is self.exibir and isinstance(w, QToolButton):
                texto, estilo = w.text(), w.toolButtonStyle()
                self._contar_como(com_texto)
                total += w.sizeHint().width()
                w.setText(texto)
                w.setToolButtonStyle(estilo)
            elif isinstance(w, QToolButton) and w in self._com_texto:
                estilo = w.toolButtonStyle()
                w.setToolButtonStyle(
                    Qt.ToolButtonStyle.ToolButtonTextBesideIcon if com_texto else Qt.ToolButtonStyle.ToolButtonIconOnly
                )
                total += w.sizeHint().width()
                w.setToolButtonStyle(estilo)
            else:
                total += w.sizeHint().width()
        return total + self._linha_das_ferramentas.spacing() * max(0, visiveis - 1)

    def _ajustar_textos(self) -> None:
        # O do meio (a informação da janela) sai antes de as ferramentas ficarem apertadas demais.
        meio = _widgets(self._meio)
        largura_do_meio = sum(w.sizeHint().width() + 8 for w in meio)
        cabe_o_meio = (
            self.width() - 16 - largura_do_meio - self._largura_das_ferramentas(False)
            >= LARGURA_MINIMA_DAS_ESCOLHAS // 2
        )
        for w in meio:
            if w.isHidden() == cabe_o_meio:
                w.setVisible(cabe_o_meio)
        so_icones = True
        if self._nomes:  # com os nomes: o texto sai antes de apertar as escolhas
            livre = self.width() - 16 - (largura_do_meio if cabe_o_meio else 0) - self._largura_das_ferramentas(True)
            so_icones = livre < LARGURA_MINIMA_DAS_ESCOLHAS
        estilo = Qt.ToolButtonStyle.ToolButtonIconOnly if so_icones else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        mudou = so_icones != self._so_icones
        self._so_icones = so_icones
        for b in self._com_texto:
            if b.toolButtonStyle() != estilo:
                b.setToolButtonStyle(estilo)
        if mudou:
            self._contar()
        self._mandar_ao_mais()
        self._ultima_assinatura = self._assinatura()
        self._layout.invalidate()

    def _candidatas_ao_mais(self) -> list[QToolButton]:
        """As ferramentas que podem ir para o "Mais": os botões de uma ação (o Exibir, a ajuda e os widgets prontos
        ficam na barra), na ordem dela."""
        botoes = []
        for w in _widgets(self._linha_das_ferramentas):
            if (
                isinstance(w, QToolButton)
                and w is not self.exibir
                and w is not self.mais
                and w.defaultAction() is not None
                and not w.objectName().startswith("ajuda_")
            ):
                botoes.append(w)
        return botoes

    def _mandar_ao_mais(self) -> None:
        """Leva ao "Mais" o que não cabe numa linha (VIS-12): primeiro as ferramentas, da direita para a esquerda,
        até sobrarem as de navegação (as :data:`FERRAMENTAS_A_VISTA` primeiras: Voltar, Ajustar, Zoom); depois as
        escolhas do fim (a primeira fica); por último, as de navegação."""
        candidatas = self._candidatas_ao_mais()
        escolhas = [w for w in self._escolhas if not w.isHidden()]  # as escondidas pela vista não contam
        largura_das_escolhas = sum(_largura(w) for w in escolhas) + 8 * len(escolhas)
        meio = sum(_largura(w) + 8 for w in _widgets(self._meio) if not w.isHidden())
        espaco = self._linha_das_ferramentas.spacing()
        fixas = sum(
            _largura(w) + espaco
            for w in _widgets(self._linha_das_ferramentas)
            if w not in candidatas and w is not self.mais and not w.isHidden()
        )
        livre = self.width() - 16 - largura_das_escolhas - meio - fixas
        larguras = [_largura(b) + espaco for b in candidatas]
        das_escolhas = [_largura(w) + 8 for w in escolhas]
        n, m = len(candidatas), 0  # as ferramentas que ficam; as escolhas do fim que saem

        def falta() -> bool:
            mais = self.mais.sizeHint().width() + espaco if n < len(candidatas) or m else 0
            return sum(larguras[:n]) + mais > livre + sum(das_escolhas[len(escolhas) - m :])

        while falta() and n > min(FERRAMENTAS_A_VISTA, len(candidatas)):
            n -= 1
        while falta() and m < len(escolhas) - 1:
            m += 1
        # O rótulo de um campo ("Resolução" antes da caixa) vai junto com ele: nunca fica sozinho na barra.
        while 0 < m < len(escolhas) - 1 and isinstance(escolhas[len(escolhas) - m - 1], QLabel):
            m += 1
        while falta() and n > 0:
            n -= 1
        escolhas_fora = escolhas[len(escolhas) - m :] if m else []
        self._fora = candidatas[n:]
        self._por_as_escolhas(escolhas_fora)
        for b in candidatas:
            dentro = b not in self._fora
            if b.isHidden() == dentro:
                b.setVisible(dentro)
        com_algo = bool(self._fora) or self._coluna_de_fora.count() > 0
        if self.mais.isHidden() == com_algo:
            self.mais.setVisible(com_algo)

    def _por_as_escolhas(self, de_fora: list[QWidget]) -> None:
        """Leva ``de_fora`` para o painel do "Mais" e traz as outras de volta à barra, cada uma no lugar dela."""
        coluna = self._coluna_de_fora
        for w in self._escolhas:
            esta_fora = w.parentWidget() is self.escolhas_de_fora
            visivel = not w.isHidden()  # a troca de pai esconde: a escolha da vista volta logo depois
            if w in de_fora and not esta_fora:
                self._layout.removeWidget(w)
                coluna.addWidget(w)
                w.setVisible(visivel)
            elif w not in de_fora and esta_fora:
                coluna.removeWidget(w)
                na_barra = [x for x in self._escolhas if x.parentWidget() is self and x is not w]
                indice = sum(1 for x in na_barra if self._escolhas.index(x) < self._escolhas.index(w))
                self._layout.inserir(indice, w)
                w.setVisible(visivel)

    def _encher_o_mais(self) -> None:
        for acao in self._do_mais:
            self.menu_mais.removeAction(acao)
            if acao.menu() is not None and acao.menu().parent() is self.menu_mais:
                acao.menu().deleteLater()  # o submenu que este método criou
        self._do_mais = []
        com_escolhas = self._coluna_de_fora.count() > 0
        self._acao_das_escolhas.setVisible(com_escolhas)
        self._separador_do_mais.setVisible(com_escolhas and bool(self._fora))
        for b in self._fora:
            acao = b.defaultAction()
            if b.menu() is not None:
                submenu = QMenu(acao.text(), self.menu_mais)
                submenu.setIcon(acao.icon())
                submenu.addAction(acao)
                submenu.addSeparator()
                for a in b.menu().actions():
                    submenu.addAction(a)
                self._do_mais.append(self.menu_mais.addMenu(submenu))
            else:
                self.menu_mais.addAction(acao)
                self._do_mais.append(acao)

    def _contar_como(self, com_texto: bool) -> None:
        """O texto do Exibir como ficaria com (ou sem) os nomes (para medir a largura)."""
        nomes, so_icones = self._nomes, self._so_icones
        self._nomes, self._so_icones = com_texto, not com_texto
        self._contar()
        self._nomes, self._so_icones = nomes, so_icones

    def _mudar_nomes(self, ligados: bool) -> None:
        self._nomes = bool(ligados)
        self._ajustar_textos()
        self._contar()
        self.updateGeometry()

    @property
    def com_nomes(self) -> bool:
        """Se a escolha dos nomes ao lado dos ícones está ligada (com ela, sem espaço, eles saem do mesmo jeito)."""
        return self._nomes

    def contextMenuEvent(self, evento) -> None:
        """O clique direito na barra: a escolha dos nomes ao lado dos ícones (vale para todas as vistas)."""
        menu = QMenu(self)
        menu.addAction(acao_dos_nomes(menu))
        menu.exec(evento.globalPos())
        menu.deleteLater()

    @property
    def so_icones(self) -> bool:
        return self._so_icones

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._ajustar_textos()

    def event(self, evento) -> bool:
        # Uma escolha que mudou de tamanho (a caixa que ganhou os itens depois dos dados) refaz a conta do "Mais";
        # só quando a medida mudou, para o invalidate do próprio ajuste não virar um laço.
        if evento.type() == QEvent.Type.LayoutRequest and self._assinatura() != self._ultima_assinatura:
            self._medir.start()
        return super().event(evento)

    def _assinatura(self) -> tuple:
        return tuple((w.sizeHint().width(), w.isHidden()) for w in self._escolhas)


__all__ = ["BarraDaVista", "MenuQueFica", "acao_dos_nomes", "mudar_nomes_nas_ferramentas", "nomes_nas_ferramentas"]
