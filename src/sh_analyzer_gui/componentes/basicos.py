"""Os componentes simples (docs/gui-plan.md, 12.8): o botão com variante e ícone, o ícone solto (num rótulo), o campo
numérico com unidade, o seletor segmentado e o cartão de medida. A aparência vem do QSS do tema (``tema.aplicar.gerar_qss``); os ícones
são recoloridos quando o tema muda."""

from __future__ import annotations

import math
from typing import cast

from PySide6.QtCore import Property, QEvent, QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionTab,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..tema import movimento
from ..tema.aplicar import aparencia
from ..tema.fontes import com_algarismos_tabulares
from ..tema.icones import IconeDoTema, icone, icone_com_estados
from ..tema.tokens import TAMANHOS, Tema
from .numeros import NumeroInvalido, decimal, formatar_si, ler_numero

VARIANTES = ("primario", "secundario", "fantasma", "perigo")


def repolir(widget: QWidget) -> None:
    """Reaplica o QSS depois de mudar uma propriedade usada nos seletores (``[invalido="true"]``)."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


VAO_A_MAIS = 2
"""O que o ícone ganha de largura ao lado de um texto: com os 4 px do Qt, 6 px entre os dois (DEF-09)."""


def tamanho_do_icone(lado: int, com_texto: bool) -> QSize:
    """O ``iconSize`` de um botão com um ícone de ``lado`` px: com um texto ao lado, mais largo (o motor dos ícones desenha à
    esquerda e deixa o vão)."""
    return QSize(lado + VAO_A_MAIS if com_texto else lado, lado)


def texto_ao_lado(botao: QToolButton, ligado: bool = True) -> None:
    """Põe o texto ao lado do ícone de um botão de ferramenta, com o vão certo, ou deixa só o ícone. É o único lugar que mexe
    nisto (um teste confere). Chame depois do ``setIconSize``."""
    lado = botao.iconSize().height()
    estilo = Qt.ToolButtonStyle.ToolButtonTextBesideIcon if ligado else Qt.ToolButtonStyle.ToolButtonIconOnly
    if botao.toolButtonStyle() != estilo:
        botao.setToolButtonStyle(estilo)
    # Da direita para a esquerda (a seta depois do texto), o vão do Qt basta: o a mais ficaria do lado de fora.
    da_esquerda = botao.layoutDirection() == Qt.LayoutDirection.LeftToRight
    botao.setIconSize(tamanho_do_icone(lado, ligado and da_esquerda))


class Botao(QPushButton):
    """Um botão com ``variante`` (primário, secundário, fantasma, perigo) e, se quiser, um ícone do tema."""

    def __init__(
        self,
        texto: str = "",
        variante: str = "secundario",
        icone_nome: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(texto, parent)
        if variante not in VARIANTES:
            raise ValueError(f"variante desconhecida: {variante!r} (use {', '.join(VARIANTES)})")
        self.variante = variante
        self.icone_nome = icone_nome
        if variante != "secundario":
            self.setProperty("variante", variante)
        self.setText(texto)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        aparencia().mudou.connect(self._recolorir)
        self._recolorir(aparencia().tema)

    def setText(self, texto: str) -> None:
        super().setText(texto)
        self.setIconSize(tamanho_do_icone(16, bool(texto)))

    def _recolorir(self, tema: Tema) -> None:
        if self.icone_nome:
            cor = {"primario": tema.acento_texto, "fantasma": tema.texto2, "perigo": tema.erro}.get(
                self.variante, tema.texto
            )
            self.setIcon(icone_com_estados(self.icone_nome, cor, cor, tema.mudo))  # desligado, na cor do texto dele


class RotuloDeIcone(QLabel):
    """Um ícone parado, fora de um botão (ao lado do rótulo de um indicador, numa linha de resumo), na cor de um papel
    do tema e redesenhado a cada troca. :meth:`trocar` muda o desenho ou a cor."""

    def __init__(self, nome: str, papel: str = "mudo", tamanho: int = 14, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(tamanho, tamanho)
        self.nome, self.papel, self.tamanho = nome, papel, tamanho
        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)

    def trocar(self, nome: str | None = None, papel: str | None = None) -> None:
        self.nome, self.papel = nome or self.nome, papel or self.papel
        self._tema_mudou(aparencia().tema)

    def _tema_mudou(self, tema: Tema) -> None:
        self.setPixmap(
            icone(self.nome, getattr(tema, self.papel), self.tamanho).pixmap(
                QSize(self.tamanho, self.tamanho), self.devicePixelRatioF()
            )
        )


class CampoComUnidade(QLineEdit):
    """O campo numérico: aceita "2,5k", "2500", "1,2 mV" (``componentes.numeros``), mostra o valor com o prefixo do
    SI e a unidade, e marca em vermelho o que não for número (sem perder o valor anterior).

    ``valorMudou(float)`` sai quando um valor novo e válido é confirmado (Enter ou saída do campo)."""

    valorMudou = Signal(float)

    def __init__(
        self,
        unidade: str = "",
        valor: float = 0.0,
        *,
        minimo: float = -math.inf,
        maximo: float = math.inf,
        digitos: int = 4,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.unidade, self.minimo, self.maximo, self.digitos = unidade, minimo, maximo, digitos
        self._valor = float(valor)
        self._varios = False
        self.setFont(com_algarismos_tabulares(self.font()))
        self.setText(self._formatar(self._valor))
        self.editingFinished.connect(self._confirmar)
        self.textEdited.connect(lambda _: self._marcar(False))
        aparencia().mudou.connect(self._reescrever)

    def _formatar(self, valor: float) -> str:
        return formatar_si(valor, self.unidade, self.digitos)

    def _ler(self, texto: str) -> float:
        """O valor digitado (levanta ``NumeroInvalido``)."""
        return ler_numero(texto, self.unidade)

    def _reescrever(self, _tema=None) -> None:
        """O valor escrito de novo (o separador decimal pode ter mudado), se o usuário não está digitando nele."""
        if not self._varios and not self.isModified():
            self.setText(self._formatar(self._valor))

    @property
    def valor(self) -> float:
        return self._valor

    def definir_valor(self, valor: float) -> None:
        self._varios = False
        self.setPlaceholderText("")
        self._valor = float(valor)
        self.setText(self._formatar(self._valor))
        self._marcar(False)

    def definir_varios(self, texto: str = "vários") -> None:
        """Vários valores diferentes (a edição de vários traços): o campo fica vazio, com ``texto`` de dica, e só
        avisa quando o usuário digitar um valor."""
        self._varios = True
        self.clear()
        self.setPlaceholderText(texto)
        self._marcar(False)

    def marcar_invalido(self, motivo: str) -> None:
        """Marca o campo em vermelho com o motivo na dica (quem recusou foi quem recebeu o valor)."""
        self.setToolTip(motivo)
        self._marcar(True)

    def _marcar(self, invalido: bool) -> None:
        if bool(self.property("invalido")) != invalido:
            self.setProperty("invalido", invalido)
            repolir(self)

    def _confirmar(self) -> None:
        if getattr(self, "_varios", False) and not self.text().strip():
            return
        try:
            novo = self._ler(self.text())
        except NumeroInvalido as e:
            self.setToolTip(str(e))
            self._marcar(True)
            return
        if not self.minimo <= novo <= self.maximo:
            self.setToolTip(f"fora da faixa ({self._formatar(self.minimo)} a {self._formatar(self.maximo)})")
            self._marcar(True)
            return
        self.setToolTip("")
        mudou = novo != self._valor or getattr(self, "_varios", False)
        self.definir_valor(novo)
        if mudou:
            self.valorMudou.emit(novo)


class Segmentado(QWidget):
    """O seletor segmentado: opções exclusivas lado a lado, com ícone se quiser. ``escolhaMudou(int)`` dá o índice
    escolhido. Uma opção pode ser desabilitada (:meth:`habilitar`), com a dica do porquê. Com ``colunas``, as opções
    quebram a linha a cada tantas (os sete formatos da exportação, na largura da lateral).

    A "pílula" da escolhida é pintada aqui, e não pelo QSS do botão: ela desliza até a opção nova em 160 ms (MOV-03,
    pelo ``tema.movimento``). O raio dela vem do QSS (``qproperty-raio_da_pilula``)."""

    escolhaMudou = Signal(int)
    DESLIZE_MS = 160

    def __init__(
        self,
        opcoes: list[str],
        escolhida: int = 0,
        parent: QWidget | None = None,
        *,
        icones: list[str] | None = None,
        colunas: int | None = None,
    ):
        super().__init__(parent)
        if not opcoes:
            raise ValueError("o seletor precisa de pelo menos uma opção")
        if icones is not None and len(icones) != len(opcoes):
            raise ValueError("um ícone para cada opção")
        self.setObjectName("segmentado")
        # O estilo vem da propriedade, não do nome: um seletor com o nome dele (o "contraste", o "opengl_dos_graficos")
        # perdia o desenho de segmentado e ficava com os botões soltos, cada um com a borda dele.
        self.setProperty("segmentado", True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        linha = QHBoxLayout(self) if colunas is None else QGridLayout(self)
        linha.setContentsMargins(2, 2, 2, 2)
        linha.setSpacing(2)
        self._grupo = QButtonGroup(self)
        self._grupo.setExclusive(True)
        for i, texto in enumerate(opcoes):
            b = QToolButton()
            b.setText(texto)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if icones is not None:
                b.setIconSize(QSize(15, 15))
                texto_ao_lado(b)
                IconeDoTema(b, icones[i], "texto2", papel_ligado="acento", tamanho=15)
            b.installEventFilter(self)
            self._grupo.addButton(b, i)
            if isinstance(linha, QGridLayout):
                linha.addWidget(b, i // (colunas or 1), i % (colunas or 1))
            else:
                linha.addWidget(b)
        self._grupo.button(escolhida).setChecked(True)
        self._pilula: QRectF | None = None  # só durante o deslize; parada, é a do botão escolhido
        self._raio = 6.0
        self._antes = escolhida
        self._sob_o_ponteiro: QToolButton | None = None
        self._ponteiro = 0.0
        self._grupo.idToggled.connect(self._ao_marcar)
        self._grupo.idToggled.connect(lambda i, marcado: marcado and self.escolhaMudou.emit(i))

    def eventFilter(self, objeto, evento) -> bool:
        """O fundo do botão sob o ponteiro, pintado por este widget com um esmaecer de 100 ms (MOV-09)."""
        if evento.type() == QEvent.Type.Enter and isinstance(objeto, QToolButton) and objeto.isEnabled():
            self._sob_o_ponteiro = objeto
            movimento.variar(self, "ponteiro", 0.0, 1.0, self._mudar_o_ponteiro, "micro")
        elif evento.type() == QEvent.Type.Leave and objeto is self._sob_o_ponteiro:
            movimento.variar(self, "ponteiro", self._ponteiro, 0.0, self._mudar_o_ponteiro, "micro")
        return False

    def _mudar_o_ponteiro(self, valor: float) -> None:
        self._ponteiro = float(valor)
        self.update()

    def _ler_pilula(self) -> QRectF:
        if self._pilula is not None:
            return QRectF(self._pilula)
        b = self._grupo.checkedButton()
        return QRectF(b.geometry()) if b is not None else QRectF()

    def _escrever_pilula(self, retangulo: QRectF) -> None:
        self._pilula = QRectF(retangulo)
        self.update()

    pilula = Property(QRectF, _ler_pilula, _escrever_pilula)

    def _ler_raio(self) -> float:
        return self._raio

    def _escrever_raio(self, raio: float) -> None:
        self._raio = float(raio)
        self.update()

    raio_da_pilula = Property(float, _ler_raio, _escrever_raio)

    def _ao_marcar(self, indice: int, marcado: bool) -> None:
        if not marcado:
            return
        antes, self._antes = self._antes, indice
        botao_de_antes = self._grupo.button(antes)
        if self._pilula is not None:
            origem = QRectF(self._pilula)  # do meio do caminho de um deslize anterior
        elif botao_de_antes is not None and antes != indice:
            origem = QRectF(botao_de_antes.geometry())
        else:
            return
        if not self.isVisible():
            return
        movimento.animar(
            self,
            "pilula",
            origem,
            QRectF(self._grupo.button(indice).geometry()),
            self.DESLIZE_MS,
            movimento.ENTRADA,
            ao_terminar=self._assentar,
        )

    def _assentar(self) -> None:
        self._pilula = None
        self.update()

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        sob = self._sob_o_ponteiro
        if sob is not None and self._ponteiro > 0 and not sob.isChecked():
            realce = QColor(aparencia().tema.texto)
            realce.setAlphaF(0.06 * self._ponteiro)
            p.setBrush(realce)
            p.drawRoundedRect(QRectF(sob.geometry()), self._raio, self._raio)
        b = self._grupo.checkedButton()
        retangulo = self._ler_pilula()
        if b is None or not b.isEnabled() or retangulo.isEmpty():
            return
        cor = QColor(aparencia().tema.acento)
        cor.setAlphaF(0.13)
        p.setBrush(cor)
        p.drawRoundedRect(retangulo, self._raio, self._raio)

    @property
    def escolhida(self) -> int:
        return self._grupo.checkedId()

    def escolher(self, indice: int) -> None:
        self._grupo.button(indice).setChecked(True)

    def botao(self, indice: int) -> QToolButton:
        return cast(QToolButton, self._grupo.button(indice))

    def habilitar(self, indice: int, habilitado: bool = True, dica: str = "") -> None:
        b = self._grupo.button(indice)
        b.setEnabled(habilitado)
        b.setToolTip(dica)


class Suspenso(QComboBox):
    """O :class:`Segmentado` num menu: as mesmas chamadas, no espaço da opção mais larga. Para quatro opções ou mais numa barra
    estreita. ``dicas``: a de cada opção, na lista aberta."""

    escolhaMudou = Signal(int)

    def __init__(self, opcoes: list[str], dicas: list[str] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.addItems(opcoes)
        for i, dica in enumerate(dicas or []):
            self.setItemData(i, dica, Qt.ItemDataRole.ToolTipRole)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.currentIndexChanged.connect(self.escolhaMudou)

    @property
    def escolhida(self) -> int:
        return self.currentIndex()

    def escolher(self, indice: int) -> None:
        self.setCurrentIndex(indice)


class Interruptor(QCheckBox):
    """Liga e desliga, desenhado como um interruptor (o trilho e a bolinha, no acento quando ligado): uma
    ``QCheckBox`` sem texto, para a direita de uma linha das Configurações, onde a caixa de marcar sozinha mal
    aparecia. O nome vai no ``setAccessibleName``."""

    LARGURA, ALTURA = 36, 20

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.realce = movimento.Realce(self)
        aparencia().mudou.connect(self.update)

    def sizeHint(self) -> QSize:
        return QSize(self.LARGURA + 4, self.ALTURA + 4)  # e o anel do foco

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, posicao: QPoint) -> bool:
        return self.rect().contains(posicao)

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        trilho = QRectF(2, (self.height() - self.ALTURA) / 2, self.LARGURA, self.ALTURA)
        ligado, ativo = self.isChecked(), self.isEnabled()
        cor = QColor(t.acento if ligado else t.borda_forte)
        if not ativo:
            cor.setAlphaF(0.45)
        else:
            cor = movimento.misturar(cor, QColor(t.texto), 0.12 * self.realce.ponteiro)
        anel = QColor(t.texto2 if ligado else t.acento)
        anel.setAlphaF(self.realce.foco)
        p.setPen(QPen(anel, 1.5) if self.realce.foco > 0 else Qt.PenStyle.NoPen)
        p.setBrush(cor)
        p.drawRoundedRect(trilho, self.ALTURA / 2, self.ALTURA / 2)
        lado = self.ALTURA - 6
        x = trilho.right() - 3 - lado if ligado else trilho.left() + 3
        bolinha = QColor(t.acento_texto if ligado else (t.texto2 if t.escuro else "#ffffff"))
        if not ativo:
            bolinha.setAlphaF(0.6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bolinha)
        p.drawEllipse(QRectF(x, trilho.top() + 3, lado, lado))
        p.end()


class BarraDeAbas(QTabBar):
    """A barra de abas que se arrastam com o texto junto do ícone e do ×.

    Com o QSS do tema (o ``padding`` do ``QTabBar::tab``), o ``QStyleSheetStyle`` do Qt 6 põe o texto da aba no
    ``tabRect(tabIndex)``, a posição final, e não no retângulo que a animação desloca: ao arrastar uma aba, as vizinhas
    deslizavam com o ícone e o ×, e o texto pulava na hora. O deslocamento de cada aba está no × dela (o Qt o move junto
    com a aba): enquanto uma aba desliza, o Qt a pinta sem o texto, e a barra pinta o texto no lugar deslocado. Parada,
    a pintura é toda do Qt."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._deslizando: dict[int, QPoint] = {}

    def _deslocamento(self, indice: int) -> QPoint | None:
        """Quanto a aba ``indice`` está fora do lugar (a animação do arrasto), pelo × dela; ``None`` sem o ×."""
        botao = self.tabButton(indice, QTabBar.ButtonPosition.RightSide)
        if botao is None or botao.isHidden():
            return None
        opcao = QStyleOptionTab()
        super().initStyleOption(opcao, indice)
        lugar = self.style().subElementRect(QStyle.SubElement.SE_TabBarTabRightButton, opcao, self)
        return botao.pos() - lugar.topLeft()

    def initStyleOption(self, opcao: QStyleOptionTab, indice: int) -> None:  # noqa: N802 -- o nome do Qt
        super().initStyleOption(opcao, indice)
        if indice in self._deslizando:
            opcao.text = ""  # o texto desta, a barra pinta (paintEvent)

    def paintEvent(self, evento) -> None:
        deslizando = {}
        for i in range(self.count()):
            d = self._deslocamento(i)
            if d is not None and not d.isNull():
                deslizando[i] = d
        self._deslizando = deslizando
        try:
            super().paintEvent(evento)
        finally:
            self._deslizando = {}
        if not deslizando:
            return
        t = aparencia().tema
        p = QPainter(self)
        p.setFont(self.font())
        for i, d in deslizando.items():
            opcao = QStyleOptionTab()
            super().initStyleOption(opcao, i)
            texto = self.style().subElementRect(QStyle.SubElement.SE_TabBarTabText, opcao, self).translated(d)
            selecionada = bool(opcao.state & QStyle.StateFlag.State_Selected)
            p.setPen(QColor(t.texto if selecionada else t.texto2))
            p.drawText(texto, int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextShowMnemonic), opcao.text)


class RolagemVertical(QScrollArea):
    """Uma coluna que só rola na vertical (as propriedades das Figuras, o inspetor, o formulário da captura): o
    conteúdo tem sempre a largura da área. Sem isto, um conteúdo mais largo que a lateral ficava cortado à direita, e o
    Tab ou o gesto de lado do touchpad o empurravam para a esquerda, cortando os rótulos (o relato de 03/12/2026). O
    que não cabe tem de quebrar a linha (``tests/gui/test_gui_laterais_cabem.py`` confere as laterais)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def setWidget(self, widget: QWidget) -> None:
        # O mínimo do layout não alarga o conteúdo além da área: ele fica com a largura dela.
        if (layout := widget.layout()) is not None:
            layout.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        widget.setSizePolicy(QSizePolicy.Policy.Ignored, widget.sizePolicy().verticalPolicy())
        super().setWidget(widget)


class CartaoDeMedida(QFrame):
    """O cartão de uma medida: o rótulo, o valor (algarismos tabulares) e a unidade com o prefixo do SI."""

    def __init__(
        self, rotulo: str, valor: float = math.nan, unidade: str = "", digitos: int = 4, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.setObjectName("cartao")
        self.unidade, self.digitos = unidade, digitos
        self._rotulo = QLabel(rotulo)
        self._rotulo.setObjectName("rotulo")
        fonte = self._rotulo.font()
        fonte.setPixelSize(TAMANHOS["legenda"])
        self._rotulo.setFont(fonte)
        self._valor = QLabel()
        self._valor.setObjectName("valor")
        fonte = com_algarismos_tabulares(self._valor.font())
        fonte.setPixelSize(TAMANHOS["titulo_painel"])
        fonte.setWeight(fonte.Weight.DemiBold)
        self._valor.setFont(fonte)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(10, 6, 10, 8)
        coluna.setSpacing(1)
        coluna.addWidget(self._rotulo)
        coluna.addWidget(self._valor)
        self.definir(valor)
        aparencia().mudou.connect(self._reescrever)

    def definir(self, valor: float, unidade: str | None = None, *, com_prefixo: bool = True) -> None:
        """O valor e a unidade; ``com_prefixo=False`` escreve o número sem o prefixo do SI (o LSB, os bits, os dB e
        as amostras não têm múltiplos: 0,5 LSB, e não 500 mLSB)."""
        if unidade is not None:
            self.unidade = unidade
        self._numero, self._com_prefixo = valor, com_prefixo
        self._valor.setText(self._escrito())

    def _escrito(self) -> str:
        if getattr(self, "_com_prefixo", True):
            return formatar_si(self._numero, self.unidade, self.digitos)
        if not math.isfinite(self._numero):
            return formatar_si(self._numero, self.unidade, self.digitos)
        return f"{decimal(f'{self._numero:.{self.digitos}g}').replace('-', '−')} {self.unidade}".strip()

    def _formatar(self, valor: float) -> str:
        return formatar_si(valor, self.unidade, self.digitos)

    def _ler(self, texto: str) -> float:
        """O valor digitado (levanta ``NumeroInvalido``)."""
        return ler_numero(texto, self.unidade)

    def _reescrever(self, _tema=None) -> None:
        """O valor escrito de novo (o separador decimal pode ter mudado)."""
        self._valor.setText(self._escrito())

    @property
    def texto(self) -> str:
        return self._valor.text()
