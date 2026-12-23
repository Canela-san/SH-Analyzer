"""A página da figura na tela (o centro do F1): a imagem que o Matplotlib desenhou (a prévia, ``area.py``), no
**tamanho real** (os milímetros da página na tela, pelo dpi físico dela) ou do tamanho que cabe; o painel escolhido
com a moldura do acento; o clique num painel o escolhe.

A imagem chega desenhada no dpi que :meth:`PaginaDaFigura.dpi_do_desenho` pede (o da tela, vezes o zoom e a escala
do monitor): ela aparece pixel a pixel, sem reamostrar.

**A visão** (FG-05, embaixo, ao lado do zoom): a prévia em tons de cinza ou com um daltonismo simulado
(``dados/visao_de_cores.py``), sem desenhar de novo; a exportação sai com as cores.

**O zoom** (docs/gui-melhorias.md, 5.2): o "caber", o "tamanho real" e, com o Ctrl e a roda fora de um eixo (num eixo,
a roda amplia os dados), de 25 % a 300 %. **A régua** em mm, em cima e à esquerda, marca a largura da coluna da
revista (o modelo de página): a figura mais larga que ela aparece em laranja na régua.

**Arrastar** (5.2): uma vista (da árvore do projeto ou da lista das vistas) solta na página vira um painel na célula
vazia, ou troca a vista do painel em que caiu (``vistaSolta``); um painel arrastado com o Shift troca de lugar com o
outro em que cair, ou vai para a célula vazia, e pelo canto de baixo à direita ocupa mais células (``painelSolto``).
Na composição livre (a prancheta), o mesmo gesto move o painel para qualquer lugar ou muda o tamanho dele pelo canto,
com as guias nas bordas e no meio das áreas dos dados dos outros painéis e no meio da página (``painelArrastado``).
O clique direito num elemento pede o menu dele (``menuPedido``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ...componentes.arrastar_vista import vista_dos_dados
from ...componentes.basicos import Botao, texto_ao_lado
from ...componentes.esqueleto import VARREDURA_MS, pintar_a_forma_de_um_grafico, pintar_o_brilho
from ...componentes.painel import EstadoVazio
from ...configuracao import gravar, ler_texto
from ...dados.mapa_da_pagina import LINHAS, MOVEIS, TIPOS, Elemento
from ...dados.visao_de_cores import VISOES, simular
from ...tema import movimento
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema
from ...utilidades_do_qt import pai

MARGEM = 32  # px em volta da página
DPI_SEM_TELA = 96.0  # sem o tamanho físico da tela (offscreen, um monitor que não diz)
FOLGA_DAS_LINHAS = 4.0  # px para cada lado das divisões da grade e da borda de baixo
TAMANHO_DA_ALCA = 6
ARRASTO_MINIMO = 4  # px até o clique virar arrasto
GRUDE = 5.0  # px: a distância em que o arrastado gruda numa guia
ZOOM_POR_PASSO = 0.8  # um passo da roda (com o Ctrl) num eixo: 80 % dos limites
ESPERA_DO_PENDENTE_MS = 2000  # o arrasto solto fica na tela até a página nova (ou até isto)
SETAS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
ZOOM_DA_PAGINA = (0.25, 3.0)  # o zoom livre (o Ctrl e a roda fora dos eixos)
PASSO_DO_ZOOM_DA_PAGINA = 1.2
ALTURA_DA_REGUA = 16  # px, dentro da MARGEM
CANTO_DO_PAINEL = 14  # px: o Shift+arrasto daqui do canto de baixo à direita estica o painel
CHAVE_DA_REGUA = "figuras/regua"
PAPEL, FORMA_NO_PAPEL = "#ffffff", "#e7e9ed"  # a folha em branco: o papel é branco também no tema escuro


def pixels_por_polegada() -> float:
    """Quantos pixels lógicos a tela tem numa polegada de verdade (o "tamanho real")."""
    tela = QGuiApplication.primaryScreen()
    if tela is None:
        return DPI_SEM_TELA
    fisico, razao = tela.physicalDotsPerInch(), tela.devicePixelRatio() or 1.0
    logico = fisico / razao if fisico > 0 else 0.0
    return logico if 48.0 <= logico <= 400.0 else DPI_SEM_TELA


CHAVE_DO_CABER = "figuras/caber"


def caber_salvo() -> bool:
    """A página abre no "caber" (o padrão) ou no tamanho real, como o usuário deixou da última vez."""
    return ler_texto(CHAVE_DO_CABER, "sim") != "nao"


class _Arrasto:
    """Um arrasto em andamento: o elemento, de onde a mão saiu, o modo ("mover" ou "tamanho", o canto do inset) e
    quanto andou (pixels lógicos), com as guias em que grudou."""

    def __init__(self, elemento: Elemento, origem: QPointF, modo: str):
        self.elemento, self.origem, self.modo = elemento, origem, modo
        self.andou = False
        self.delta = QPointF()
        self.guias: tuple[list[float], list[float]] = ([], [])


class _EditorNoLugar(QFrame):
    """O texto editado em cima dele mesmo na página (o duplo clique): Enter grava, Esc desiste, sair grava. Com a
    matemática entre ``$``, a prévia embaixo, desenhada como na figura (ou por que não se desenha)."""

    terminou = Signal(object, str)  # o elemento e o texto (só quando grava)

    def __init__(self, folha: QWidget, elemento: Elemento, texto: str, caixa: QRectF):
        super().__init__(folha)
        self.setObjectName("editor_no_lugar")
        self.elemento, self._fechado = elemento, False
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(2)
        self.campo = QLineEdit(texto)
        self.campo.setObjectName("texto_no_lugar")
        self.campo.setToolTip(self.tr("Enter grava; Esc desiste. A matemática entre $ aparece embaixo."))
        self.previa = QLabel()
        self.previa.setObjectName("previa_no_lugar")
        coluna.addWidget(self.campo)
        coluna.addWidget(self.previa)
        self.campo.textChanged.connect(self._mostrar_a_previa)
        self.campo.returnPressed.connect(self.gravar)
        self.campo.installEventFilter(self)
        largura = max(caixa.width() + 40, 160)
        self.setFixedWidth(round(min(largura, max(folha.width() - 4, 160))))
        x = min(max(caixa.left() - 20, 0), max(folha.width() - self.width(), 0))
        self.move(round(x), round(max(caixa.top() - 3, 0)))
        self._mostrar_a_previa(texto)
        self.show()
        self.campo.selectAll()
        self.campo.setFocus(Qt.FocusReason.OtherFocusReason)

    def _mostrar_a_previa(self, texto: str) -> None:
        from ...componentes.matematica import imagem_do_texto
        from ...dados.desenho_da_figura import erro_no_texto

        if "$" not in texto:
            self.previa.hide()
        else:
            erro = erro_no_texto(texto)
            imagem = (
                None if erro else imagem_do_texto(texto, 14.0, aparencia().tema.texto, self.devicePixelRatioF() or 1.0)
            )
            if imagem is not None:
                self.previa.setPixmap(QPixmap.fromImage(imagem))
            else:
                self.previa.setText(self.tr("Não se desenha: {}").format(erro or "?"))
            self.previa.show()
        self.adjustSize()

    def gravar(self) -> None:
        if not self._fechado:
            self._fechado = True
            self.terminou.emit(self.elemento, self.campo.text())
            self.deleteLater()

    def desistir(self) -> None:
        if not self._fechado:
            self._fechado = True
            pai(self).setFocus(Qt.FocusReason.OtherFocusReason)
            self.deleteLater()

    def eventFilter(self, objeto, evento) -> bool:
        if objeto is self.campo:
            if evento.type() == QEvent.Type.KeyPress and evento.key() == Qt.Key.Key_Escape:
                self.desistir()
                return True
            if evento.type() == QEvent.Type.FocusOut:
                self.gravar()
        return super().eventFilter(objeto, evento)


def _guia_mais_perto(proprios: Iterable[float], guias: Iterable[float]) -> tuple[float, float] | None:
    """O ajuste e a guia mais perto de um dos ``proprios``, dentro do :data:`GRUDE` (``None`` sem nenhuma)."""
    guias = list(guias)
    perto = [(g - v, g) for v in proprios for g in guias if abs(g - v) <= GRUDE]
    return min(perto, key=lambda p: abs(p[0]), default=None)


def _tracos_da_regua(total_mm: float, por_mm: float) -> Iterator[tuple[int, float, bool]]:
    """Cada traço da régua: o milímetro, o tamanho e se leva o número (os de 1 mm só quando cabem)."""
    passo_do_numero = 10 if por_mm >= 2.5 else 20 if por_mm >= 1.2 else 50
    for mm in range(int(total_mm) + 1):
        tamanho = 8 if mm % 10 == 0 else 5 if mm % 5 == 0 else 2.5
        if tamanho > 2.5 or por_mm >= 2.0:
            yield mm, tamanho, mm > 0 and mm % passo_do_numero == 0


class _Folha(QWidget):
    """A página desenhada, com a moldura do painel escolhido, e a edição pelo mouse (docs/gui-melhorias.md, 5.2):

    * **passar** por um elemento do mapa (``dados/mapa_da_pagina.py``) o contorna; **clicar** o escolhe (as alças nos
      cantos) e emite ``clicado(painel)`` e ``elementoEscolhido(elemento)``;
    * **arrastar** a legenda, o rótulo, os nomes dos eixos, uma anotação ou o inset os leva (o inset muda de tamanho
      pelo canto de baixo à direita), com as guias nas bordas e no meio dos eixos e da página (o Alt solta delas);
      arrastar os dados anda com os limites; as divisões da grade e a borda de baixo da página mudam as alturas e as
      larguras. Enquanto a mão anda, só a tela mostra o arrasto; soltar emite ``elementoArrastado`` (um passo de
      desfazer). Ctrl e a roda num eixo o ampliam; **Ctrl e arrastar nos dados** desenha a lupa (``lupaPedida``: o
      trecho vira o inset do painel, com as linhas de ligação); o **duplo clique nos dados** volta os limites ao
      automático (``automaticoPedido``);
    * **o teclado:** as setas movem o escolhido 0,5 pt (com o Shift, 5 pt); Tab e Shift+Tab passam de um elemento a
      outro; Enter ou F2 editam o texto; Esc solta o escolhido;
    * **o duplo clique** num texto (o rótulo, um nome de eixo, uma anotação, uma entrada da legenda) o edita ali
      mesmo (``textoEditado``).
    """

    clicado = Signal(str)
    elementoEscolhido = Signal(object)  # Elemento | None
    elementoArrastado = Signal(object, float, float, str)  # o elemento, dx e dy em pixels da imagem, o modo
    zoomPedido = Signal(object, float, float, float)  # o eixo, o ponto em pixels da imagem, o fator
    textoEditado = Signal(object, str)
    menuPedido = Signal(object, str, QPoint)  # o elemento (ou None), o painel embaixo e o ponto na tela
    paginaAmpliada = Signal(float)  # os passos da roda com o Ctrl, fora de um eixo
    vistaSolta = Signal(str, float, float)  # a vista e onde caiu (a fração da página)
    painelSolto = Signal(str, float, float, str)  # o painel, onde caiu (a fração da página), "levar" ou "esticar"
    painelArrastado = Signal(str, float, float, str)  # na prancheta: o painel, quanto andou (fração), o modo
    lupaPedida = Signal(object, float, float, float, float)  # o eixo e os dois cantos, em pixels da imagem
    automaticoPedido = Signal(object)  # o eixo: os limites de volta ao automático

    def __init__(self):
        super().__init__()
        self.setObjectName("folha_da_figura")
        self.setAccessibleName(self.tr("A página da figura"))
        self._lupa: tuple | None = None  # o Ctrl + arrasto nos dados: (o eixo, o começo, o agora)
        self.setAcceptDrops(True)
        self._vista_em: QPointF | None = None  # a vista arrastada sobre a página, ainda no ar
        self._painel: tuple[str, QPointF, str] | None = None  # o painel no Shift+arrasto: id, origem, modo
        self._painel_em: QPointF | None = None
        self._painel_d = QPointF()  # na prancheta: o deslocamento, já grudado nas guias
        self._guias_do_painel: tuple[list[float], list[float]] = ([], [])
        self.prancheta = False  # a composição livre: o Shift+arrasto move e estica o painel
        self.vazias: list[tuple[float, float, float, float]] = []  # as células sem painel (fração da página)
        self.imagem: QImage | None = None
        self.paineis_que_vem: list[tuple[float, float, float, float]] = []  # a folha em branco: a área dos dados deles
        self._brilho: QVariantAnimation | None = None
        self.caixas: dict[str, tuple[float, float, float, float]] = {}  # em pixels da imagem
        self.escolhido: str | None = None
        self.elementos: list[Elemento] = []
        self.elemento: Elemento | None = None  # o escolhido
        self.sobre: Elemento | None = None  # o que está embaixo do mouse
        self.dpi = 96.0
        self.texto_para_editar: Callable[[Elemento], str] = lambda e: e.texto
        self._arrasto: _Arrasto | None = None
        self._pendente: _Arrasto | None = None  # o arrasto solto, até a página nova chegar
        self.editor: _EditorNoLugar | None = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @property
    def esperando(self) -> bool:
        """Se a folha está em branco, à espera do desenho."""
        return self._brilho is not None

    def esperar(self, tamanho: QSize, paineis: list[tuple[float, float, float, float]]) -> None:
        """A folha em branco no tamanho da página, com a forma dos painéis que vêm (``paineis``: a área dos dados de cada
        um, ``(x, y, largura, altura)`` em fração da página), até :meth:`mostrar` (FIG-08)."""
        self.imagem, self.caixas, self.elementos, self.elemento, self.sobre = None, {}, [], None, None
        self._pendente, self.paineis_que_vem = None, list(paineis)
        self.setFixedSize(tamanho)
        if self._brilho is None:
            self._brilho = QVariantAnimation(self)
            self._brilho.setStartValue(0.0)
            self._brilho.setEndValue(1.0)
            self._brilho.setDuration(VARREDURA_MS)
            self._brilho.setLoopCount(-1)
            self._brilho.valueChanged.connect(lambda _v: self.update())
            if not movimento.sem_animacao():
                self._brilho.start()
        self.update()

    @property
    def animando(self) -> bool:
        """Se o brilho da folha em branco está andando: só com ela à vista."""
        return self._brilho is not None and self._brilho.state() == QVariantAnimation.State.Running

    def hideEvent(self, evento) -> None:
        super().hideEvent(evento)
        if self.animando and self._brilho is not None:
            self._brilho.pause()

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        if self._brilho is not None and self._brilho.state() == QVariantAnimation.State.Paused:
            self._brilho.resume()

    def parar_de_esperar(self) -> None:
        """O desenho chegou (ou falhou): sem o brilho."""
        if self._brilho is not None:
            self._brilho.stop()
            self._brilho.deleteLater()
            self._brilho = None

    def _pintar_a_espera(self) -> None:
        """O papel e, no lugar de cada painel, a forma de um gráfico, com o brilho que varre."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.fillRect(r, QColor(PAPEL))
        for x, y, largura, altura in self.paineis_que_vem:
            area = QRectF(r.width() * x, r.height() * y, r.width() * largura, r.height() * altura)
            pintar_a_forma_de_um_grafico(p, area, QColor(FORMA_NO_PAPEL))
        if self.animando and self._brilho is not None:
            pintar_o_brilho(p, r, float(self._brilho.currentValue()), QColor("#000000"))
        p.end()

    def mostrar(self, imagem: QImage, caixas: dict, elementos=(), dpi: float = 96.0) -> None:
        self.parar_de_esperar()
        self.imagem, self.caixas, self.dpi = imagem, dict(caixas), dpi
        self.elementos = list(elementos)
        self._pendente = None
        self.elemento = self._de_novo(self.elemento)
        self.sobre = self._de_novo(self.sobre)
        razao = imagem.devicePixelRatio() or 1.0
        self.setFixedSize(QSize(round(imagem.width() / razao), round(imagem.height() / razao)))
        self.update()

    def _de_novo(self, elemento: Elemento | None) -> Elemento | None:
        if elemento is None:
            return None
        return next((e for e in self.elementos if e.identidade == elemento.identidade), None)

    def _fator(self) -> float:
        """De pixel da imagem para pixel lógico do widget."""
        return 1.0 / (self.imagem.devicePixelRatio() or 1.0) if self.imagem is not None else 1.0

    def caixa(self, id_: str) -> QRectF | None:
        """A caixa do painel ``id_`` no widget (pixels lógicos)."""
        c = self.caixas.get(id_)
        if c is None:
            return None
        f = self._fator()
        return QRectF(QPointF(c[0] * f, c[1] * f), QPointF(c[2] * f, c[3] * f))

    def retangulo(self, elemento: Elemento) -> QRectF:
        """A caixa do elemento no widget (pixels lógicos)."""
        f = self._fator()
        x0, y0, x1, y1 = elemento.caixa
        return QRectF(QPointF(x0 * f, y0 * f), QPointF(x1 * f, y1 * f))

    def painel_em(self, x: float, y: float) -> str | None:
        ponto = QPointF(x, y)
        return next((i for i in self.caixas if (r := self.caixa(i)) is not None and r.contains(ponto)), None)

    def elemento_em(self, x: float, y: float, tipos=None) -> Elemento | None:
        ponto = QPointF(x, y)
        for e in self.elementos:
            if tipos is not None and e.tipo not in tipos:
                continue
            r = self.retangulo(e)
            if e.tipo in LINHAS:
                r = r.adjusted(-FOLGA_DAS_LINHAS, -FOLGA_DAS_LINHAS, FOLGA_DAS_LINHAS, FOLGA_DAS_LINHAS)
            elif r.width() < 1 or r.height() < 1:
                continue
            if r.contains(ponto):
                return e
        return None

    def _no_canto_do_inset(self, e: Elemento, ponto: QPointF) -> bool:
        r = self.retangulo(e)
        return e.tipo == "inset" and (ponto - r.bottomRight()).manhattanLength() <= 2 * TAMANHO_DA_ALCA

    # ------------------------------------------------------------------ desenhar

    def paintEvent(self, _evento) -> None:
        if self.imagem is None:
            if self.esperando:
                self._pintar_a_espera()
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawImage(QRectF(0, 0, self.width(), self.height()), self.imagem)
        acento = QColor(aparencia().tema.acento)
        caixa = self.caixa(self.escolhido) if self.escolhido else None
        if caixa is not None:
            p.setPen(QPen(acento, 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(caixa.adjusted(-3, -3, 3, 3))
        if self.vazias:
            self._pintar_as_vazias(p)
        if self._vista_em is not None or (self._painel is not None and self._painel_em is not None):
            self._pintar_o_alvo(p, acento)
        if self._lupa is not None:
            _e, a, b = self._lupa
            p.setPen(QPen(acento, 1.2, Qt.PenStyle.DashLine))
            fundo = QColor(acento)
            fundo.setAlphaF(0.12)
            p.setBrush(fundo)
            p.drawRect(QRectF(a, b).normalized())
        arrasto = self._arrasto if self._arrasto is not None and self._arrasto.andou else self._pendente
        if arrasto is not None:
            self._pintar_o_arrasto(p, arrasto, acento)
        else:
            self._pintar_os_contornos(p, acento)
        p.end()

    def _pintar_os_contornos(self, p: QPainter, acento: QColor) -> None:
        """O elemento sob o mouse, tracejado, e o escolhido, com as alças."""
        if self.sobre is not None and self.sobre != self.elemento and self.sobre.tipo != "eixo":
            p.setPen(QPen(acento, 1.0, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            self._contornar(p, self.sobre)
        if self.elemento is None or self.elemento.tipo == "eixo":
            return
        p.setPen(QPen(acento, 1.5))
        self._contornar(p, self.elemento)
        if self.elemento.tipo not in LINHAS:
            p.setBrush(QColor("#ffffff"))
            r = self.retangulo(self.elemento).adjusted(-2, -2, 2, 2)
            meia, alca = QPointF(TAMANHO_DA_ALCA / 2, TAMANHO_DA_ALCA / 2), QSize(TAMANHO_DA_ALCA, TAMANHO_DA_ALCA)
            for canto in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
                p.drawRect(QRectF(canto - meia, alca))

    def _pintar_as_vazias(self, p: QPainter) -> None:
        """As células sem painel, tracejadas (só na tela: a exportação as deixa em branco)."""
        cor = QColor(aparencia().tema.mudo)
        p.save()
        p.setPen(QPen(cor, 1.0, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for x0, y0, x1, y1 in self.vazias:
            r = QRectF(
                x0 * self.width(), y0 * self.height(), (x1 - x0) * self.width(), (y1 - y0) * self.height()
            ).adjusted(6, 6, -6, -6)
            if r.width() > 20 and r.height() > 20:
                p.drawRect(r)
                p.drawText(
                    r,
                    Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                    self.tr("célula vazia\n(arraste uma vista)"),
                )
        p.restore()

    def _pintar_o_alvo(self, p: QPainter, acento: QColor) -> None:
        """Onde a vista ou o painel arrastado vai cair: o painel embaixo (contornado) ou o ponto da célula vazia."""
        ponto = self._vista_em if self._vista_em is not None else self._painel_em
        if ponto is None:
            return
        p.setPen(QPen(acento, 2.0, Qt.PenStyle.DashLine))
        fundo = QColor(acento)
        fundo.setAlpha(40)
        p.setBrush(fundo)
        alvo = self.painel_em(ponto.x(), ponto.y())
        if self._painel is not None and self.prancheta:
            self._pintar_na_prancheta(p, acento, self._painel)
            return
        if self._painel is not None:
            origem = self.caixa(self._painel[0])
            if origem is not None and self._painel[2] == "esticar":
                p.drawRect(QRectF(origem.topLeft(), ponto).normalized())
                return
            if origem is not None:
                p.drawRect(origem.translated(ponto - self._painel[1]))
        debaixo = self.caixa(alvo) if alvo is not None else None
        if debaixo is not None and (self._painel is None or alvo != self._painel[0]):
            p.drawRect(debaixo.adjusted(-2, -2, 2, 2))
        else:
            p.drawEllipse(ponto, 6, 6)

    def _pintar_na_prancheta(self, p: QPainter, acento: QColor, painel: tuple[str, QPointF, str]) -> None:
        """O painel arrastado na prancheta: a área dos dados no lugar (ou no tamanho) novo, e as guias usadas."""
        area = self.area_dos_dados(painel[0])
        if area is None:
            return
        d = self._painel_d
        r = QRectF(area.topLeft(), area.bottomRight() + d) if painel[2] == "esticar" else area.translated(d)
        p.drawRect(r)
        guias_x, guias_y = self._guias_do_painel
        p.setPen(QPen(acento, 1.0, Qt.PenStyle.DotLine))
        for x in guias_x:
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        for y in guias_y:
            p.drawLine(QPointF(0, y), QPointF(self.width(), y))

    def area_dos_dados(self, id_: str) -> QRectF | None:
        """A área dos dados do painel (a união dos eixos dele, sem os números e os nomes), em pixels lógicos."""
        retangulos = [self.retangulo(e) for e in self.elementos if e.tipo == "eixo" and e.painel == id_]
        if not retangulos:
            return self.caixa(id_)
        r = retangulos[0]
        for outro in retangulos[1:]:
            r = r.united(outro)
        return r

    def _guias_dos_outros(self, id_: str) -> tuple[list[float], list[float]]:
        """Os x e os y das guias: as bordas e o meio das áreas dos dados dos outros painéis, e o meio da página."""
        xs, ys = [self.width() / 2], [self.height() / 2]
        for outro in {e.painel for e in self.elementos if e.tipo == "eixo" and e.painel and e.painel != id_}:
            if (r := self.area_dos_dados(outro)) is not None:
                xs += [r.left(), r.center().x(), r.right()]
                ys += [r.top(), r.center().y(), r.bottom()]
        return xs, ys

    def _grudar_o_painel(self, id_: str, modo: str, d: QPointF) -> tuple[QPointF, tuple[list[float], list[float]]]:
        """O deslocamento do painel na prancheta grudado nas guias (as bordas e o meio das áreas dos dados dos outros
        painéis e o meio da página): ao mover, as bordas e o meio dele; ao esticar, a direita e a de baixo."""
        area = self.area_dos_dados(id_)
        if area is None:
            return d, ([], [])
        xs, ys = self._guias_dos_outros(id_)
        if modo == "esticar":
            proprios_x, proprios_y = (area.right() + d.x(),), (area.bottom() + d.y(),)
        else:
            r = area.translated(d)
            proprios_x, proprios_y = (r.left(), r.center().x(), r.right()), (r.top(), r.center().y(), r.bottom())

        usadas_x, usadas_y = [], []
        ajuste = _guia_mais_perto(proprios_x, xs)
        if ajuste is not None:
            d = QPointF(d.x() + ajuste[0], d.y())
            usadas_x.append(ajuste[1])
        ajuste = _guia_mais_perto(proprios_y, ys)
        if ajuste is not None:
            d = QPointF(d.x(), d.y() + ajuste[0])
            usadas_y.append(ajuste[1])
        return d, (usadas_x, usadas_y)

    def _contornar(self, p: QPainter, e: Elemento) -> None:
        r = self.retangulo(e)
        if e.tipo in LINHAS:
            p.drawLine(
                QPointF(r.left(), min(r.top(), self.height() - 1.0)),
                QPointF(r.right(), min(r.bottom(), self.height() - 1.0)),
            )
        else:
            p.drawRect(r.adjusted(-2, -2, 2, 2))

    def _pintar_o_arrasto(self, p: QPainter, a: _Arrasto, acento: QColor) -> None:
        e, d = a.elemento, a.delta
        if self.imagem is None:
            return
        r = self.retangulo(e)
        f = self._fator()
        origem = QRectF(r.left() / f, r.top() / f, r.width() / f, r.height() / f)
        tracejado = QPen(acento, 1.0, Qt.PenStyle.DashLine)
        if e.tipo == "eixo":
            p.save()
            p.setClipRect(r)
            p.fillRect(r, QColor("#ffffff"))
            p.drawImage(r.translated(d), self.imagem, origem)
            p.restore()
        elif e.tipo in LINHAS:
            p.setPen(QPen(acento, 1.5))
            linha = r.translated(d)
            y = min(linha.top(), self.height() - 1.0)
            p.drawLine(QPointF(linha.left(), y), QPointF(linha.right(), min(linha.bottom(), self.height() - 1.0)))
            if e.tipo == "fundo":
                altura_mm = (r.top() + d.y()) / f / self.dpi * 25.4
                p.drawText(QPointF(8, y - 6), self.tr("altura: {} mm").format(f"{altura_mm:.0f}"))
        elif a.modo == "tamanho":
            p.setPen(tracejado)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(r.topLeft(), r.bottomRight() + d))
        else:
            p.setOpacity(0.75)  # o lugar de antes, apagado
            p.fillRect(r, QColor("#ffffff"))
            p.setOpacity(1.0)
            p.drawImage(r.translated(d), self.imagem, origem)
            p.setPen(tracejado)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r.translated(d).adjusted(-2, -2, 2, 2))
        guias_x, guias_y = a.guias
        if guias_x or guias_y:
            p.setPen(QPen(acento, 1.0, Qt.PenStyle.DotLine))
            for x in guias_x:
                p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
            for y in guias_y:
                p.drawLine(QPointF(0, y), QPointF(self.width(), y))

    # ------------------------------------------------------------------ as guias

    def guias(self, movido: Elemento) -> tuple[list[float], list[float]]:
        """Onde o elemento gruda: as bordas e o meio dos eixos e o meio da página (pixels lógicos)."""
        xs, ys = [self.width() / 2], [self.height() / 2]
        for e in self.elementos:
            if e.tipo == "eixo" or (e.tipo == "inset" and e is not movido):
                r = self.retangulo(e)
                xs += [r.left(), r.center().x(), r.right()]
                ys += [r.top(), r.center().y(), r.bottom()]
        return xs, ys

    def grudar(self, movido: Elemento, d: QPointF) -> tuple[QPointF, tuple[list[float], list[float]]]:
        """O deslocamento ``d`` ajustado para uma borda ou o meio do elemento cair numa guia (a menos de
        :data:`GRUDE` px), e as guias usadas."""
        r = self.retangulo(movido).translated(d)
        xs, ys = self.guias(movido)

        usadas_x, usadas_y = [], []
        ajuste_x = _guia_mais_perto((r.left(), r.center().x(), r.right()), xs)
        if ajuste_x is not None:
            d = QPointF(d.x() + ajuste_x[0], d.y())
            usadas_x.append(ajuste_x[1])
        ajuste_y = _guia_mais_perto((r.top(), r.center().y(), r.bottom()), ys)
        if ajuste_y is not None:
            d = QPointF(d.x(), d.y() + ajuste_y[0])
            usadas_y.append(ajuste_y[1])
        return d, (usadas_x, usadas_y)

    # ------------------------------------------------------------------ o mouse

    def mousePressEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            ponto = evento.position()
            id_ = self.painel_em(ponto.x(), ponto.y())
            if id_ is not None and evento.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                area = self.area_dos_dados(id_) if self.prancheta else self.caixa(id_)
                canto = area.bottomRight() if area is not None else ponto
                modo = "esticar" if (ponto - canto).manhattanLength() <= 2 * CANTO_DO_PAINEL else "levar"
                self._painel, self._painel_em = (id_, ponto, modo), None
                self.clicado.emit(id_)
                return
            e = self.elemento_em(ponto.x(), ponto.y())
            if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
                eixo = self.elemento_em(ponto.x(), ponto.y(), tipos=("eixo",))
                if eixo is not None and eixo.eixo is not None:
                    self._lupa = (eixo, ponto, ponto)
                    self.clicado.emit(eixo.painel)
                    return
            if e is not None:
                self._arrasto = _Arrasto(e, ponto, "tamanho" if self._no_canto_do_inset(e, ponto) else "mover")
            else:
                id_ = self.painel_em(ponto.x(), ponto.y())
                if id_ is not None:
                    self.clicado.emit(id_)
        super().mousePressEvent(evento)

    def mouseMoveEvent(self, evento) -> None:
        ponto = evento.position()
        if self._lupa is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            self._lupa = (self._lupa[0], self._lupa[1], ponto)
            self.update()
            return
        if self._painel is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            if self._painel_em is not None or (ponto - self._painel[1]).manhattanLength() >= ARRASTO_MINIMO:
                self._painel_em = ponto
                if self.prancheta:
                    d = ponto - self._painel[1]
                    if evento.modifiers() & Qt.KeyboardModifier.AltModifier:  # o Alt solta das guias
                        self._painel_d, self._guias_do_painel = d, ([], [])
                    else:
                        self._painel_d, self._guias_do_painel = self._grudar_o_painel(
                            self._painel[0], self._painel[2], d
                        )
                self.setCursor(
                    Qt.CursorShape.SizeFDiagCursor if self._painel[2] == "esticar" else Qt.CursorShape.ClosedHandCursor
                )
                self.update()
            return
        a = self._arrasto
        if a is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            d = ponto - a.origem
            if not a.andou and d.manhattanLength() < ARRASTO_MINIMO:
                return
            e = a.elemento
            if e.tipo == "eixo" and e.eixo is not None:
                if not (e.eixo.arrasta_x or e.eixo.arrasta_y):
                    return
                d = QPointF(d.x() if e.eixo.arrasta_x else 0.0, d.y() if e.eixo.arrasta_y else 0.0)
            elif e.tipo in ("divisao_linha", "fundo"):
                d = QPointF(0.0, d.y())
            elif e.tipo == "divisao_coluna":
                d = QPointF(d.x(), 0.0)
            a.guias = ([], [])
            if e.tipo in MOVEIS and a.modo == "mover" and not evento.modifiers() & Qt.KeyboardModifier.AltModifier:
                d, a.guias = self.grudar(e, d)
            a.andou, a.delta = True, d
            self.update()
            return
        sobre = self.elemento_em(ponto.x(), ponto.y())
        if sobre != self.sobre:
            self.sobre = sobre
            self.setCursor(self._cursor(sobre, ponto))
            self.update()
        elif sobre is not None and sobre.tipo == "inset":
            self.setCursor(self._cursor(sobre, ponto))
        super().mouseMoveEvent(evento)

    def _cursor(self, e: Elemento | None, ponto: QPointF) -> Qt.CursorShape:
        if e is None:
            return Qt.CursorShape.PointingHandCursor
        if e.tipo in ("divisao_linha", "fundo"):
            return Qt.CursorShape.SizeVerCursor
        if e.tipo == "divisao_coluna":
            return Qt.CursorShape.SizeHorCursor
        if self._no_canto_do_inset(e, ponto):
            return Qt.CursorShape.SizeFDiagCursor
        if e.tipo == "eixo":
            arrasta = e.eixo is not None and (e.eixo.arrasta_x or e.eixo.arrasta_y)
            return Qt.CursorShape.OpenHandCursor if arrasta else Qt.CursorShape.PointingHandCursor
        if e.tipo == "entrada":
            return Qt.CursorShape.IBeamCursor
        return Qt.CursorShape.SizeAllCursor

    def leaveEvent(self, evento) -> None:
        if self.sobre is not None:
            self.sobre = None
            self.update()
        super().leaveEvent(evento)

    def mouseReleaseEvent(self, evento) -> None:
        if self._lupa is not None:
            e, a, b = self._lupa
            self._lupa = None
            self.update()
            if (b - a).manhattanLength() >= ARRASTO_MINIMO:
                f = self._fator()
                self.lupaPedida.emit(e, a.x() / f, a.y() / f, b.x() / f, b.y() / f)
            return
        if self._painel is not None:
            (id_, _origem, modo), solto = self._painel, self._painel_em
            self._painel = self._painel_em = None
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update()
            d, self._painel_d, self._guias_do_painel = self._painel_d, QPointF(), ([], [])
            if solto is not None and evento.button() == Qt.MouseButton.LeftButton:
                if self.prancheta:
                    self.painelArrastado.emit(id_, d.x() / max(self.width(), 1), d.y() / max(self.height(), 1), modo)
                else:
                    self.painelSolto.emit(id_, *self._fracao(solto), modo)
            return
        a, self._arrasto = self._arrasto, None
        if a is not None and evento.button() == Qt.MouseButton.LeftButton:
            if not a.andou:
                self.escolher_elemento(a.elemento)
            else:
                f = self._fator()
                self.elemento = a.elemento if a.elemento.tipo not in LINHAS else None
                self._pendente = a
                QTimer.singleShot(ESPERA_DO_PENDENTE_MS, self._soltar_o_pendente)
                self.elementoArrastado.emit(a.elemento, a.delta.x() / f, a.delta.y() / f, a.modo)
            self.update()
        super().mouseReleaseEvent(evento)

    def _soltar_o_pendente(self) -> None:
        if self._pendente is not None:
            self._pendente = None
            self.update()

    def mouseDoubleClickEvent(self, evento) -> None:
        ponto = evento.position()
        e = self.elemento_em(ponto.x(), ponto.y())
        if e is not None and e.editavel:
            self._arrasto = None
            self.elemento = e
            self.editar(e)
            return
        if e is not None and e.tipo == "eixo" and e.eixo is not None:
            self._arrasto = None
            self.automaticoPedido.emit(e)
            return
        super().mouseDoubleClickEvent(evento)

    def wheelEvent(self, evento) -> None:
        if evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            ponto = evento.position()
            e = self.elemento_em(ponto.x(), ponto.y(), tipos=("eixo",))
            passos = evento.angleDelta().y() / 120.0
            if e is not None and e.eixo is not None and (e.eixo.arrasta_x or e.eixo.arrasta_y) and passos:
                f = self._fator()
                self.zoomPedido.emit(e, ponto.x() / f, ponto.y() / f, ZOOM_POR_PASSO**passos)
                evento.accept()
                return
            if passos:  # fora de um eixo: o zoom da página
                self.paginaAmpliada.emit(passos)
                evento.accept()
                return
        super().wheelEvent(evento)

    def contextMenuEvent(self, evento) -> None:
        ponto = QPointF(evento.pos())
        e = self.elemento_em(ponto.x(), ponto.y())
        if e is not None and e.tipo in LINHAS:
            e = None
        painel = self.painel_em(ponto.x(), ponto.y()) or (e.painel if e is not None else "")
        if e is not None:
            self.escolher_elemento(e)
        elif painel:
            self.clicado.emit(painel)
        self.menuPedido.emit(e, painel or "", evento.globalPos())
        evento.accept()

    # ------------------------------------------------------------------ soltar uma vista

    def _fracao(self, ponto: QPointF) -> tuple[float, float]:
        return ponto.x() / max(self.width(), 1), ponto.y() / max(self.height(), 1)

    def dragEnterEvent(self, evento) -> None:
        if vista_dos_dados(evento.mimeData()) is not None:
            evento.acceptProposedAction()
            self._vista_em = evento.position()
            self.update()
        else:
            super().dragEnterEvent(evento)

    def dragMoveEvent(self, evento) -> None:
        if vista_dos_dados(evento.mimeData()) is not None:
            evento.acceptProposedAction()
            self._vista_em = evento.position()
            self.update()
        else:
            super().dragMoveEvent(evento)

    def dragLeaveEvent(self, evento) -> None:
        self._vista_em = None
        self.update()
        super().dragLeaveEvent(evento)

    def dropEvent(self, evento) -> None:
        vista = vista_dos_dados(evento.mimeData())
        self._vista_em = None
        self.update()
        if vista is None:
            super().dropEvent(evento)
            return
        evento.acceptProposedAction()
        self.vistaSolta.emit(vista, *self._fracao(evento.position()))

    # ------------------------------------------------------------------ escolher, o teclado e editar

    def escolher_elemento(self, e: Elemento | None) -> None:
        self.elemento = e
        if e is not None and e.painel:
            self.clicado.emit(e.painel)
        self.elementoEscolhido.emit(e)
        self.update()

    def _percorriveis(self) -> list[Elemento]:
        return sorted(
            (e for e in self.elementos if e.tipo not in LINHAS),
            key=lambda e: (e.caixa[1] // 40, e.caixa[0], TIPOS.index(e.tipo)),
        )

    def focusNextPrevChild(self, proximo: bool) -> bool:
        if self.editor is not None and isValid(self.editor):
            return super().focusNextPrevChild(proximo)
        lista = self._percorriveis()
        if not lista:
            return super().focusNextPrevChild(proximo)
        atual = lista.index(self.elemento) if self.elemento in lista else (-1 if proximo else len(lista))
        k = atual + (1 if proximo else -1)
        if not 0 <= k < len(lista):
            self.escolher_elemento(None)
            return super().focusNextPrevChild(proximo)
        self.escolher_elemento(lista[k])
        return True

    def keyPressEvent(self, evento) -> None:
        e, tecla = self.elemento, evento.key()
        if tecla == Qt.Key.Key_Escape and e is not None:
            self.escolher_elemento(None)
            return
        if e is not None and e.tipo in MOVEIS and tecla in SETAS:
            passo = (5.0 if evento.modifiers() & Qt.KeyboardModifier.ShiftModifier else 0.5) * self.dpi / 72.0
            dx, dy = SETAS[tecla]
            self.elementoArrastado.emit(e, dx * passo, dy * passo, "mover")
            return
        if e is not None and e.editavel and tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            self.editar(e)
            return
        super().keyPressEvent(evento)

    def editar(self, e: Elemento) -> None:
        """O texto do elemento num campo em cima dele (Enter grava, Esc desiste)."""
        if self.editor is not None and isValid(self.editor):
            self.editor.gravar()
        self.editor = _EditorNoLugar(self, e, self.texto_para_editar(e), self.retangulo(e))
        self.editor.terminou.connect(self.textoEditado)
        self.update()


class AlcaDoArrasto(QToolButton):
    """O botão que se arrasta para fora do aplicativo (o gerenciador de arquivos, o Inkscape, o LibreOffice, o Overleaf
    no navegador): ``arrastoPedido`` sai quando o arrasto começa; quem ouve grava o arquivo e começa o ``QDrag``."""

    arrastoPedido = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("arrastar_a_figura")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        texto_ao_lado(self)
        self.setAutoRaise(True)
        self._inicio: QPointF | None = None

    def mousePressEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self._inicio = evento.position()
        super().mousePressEvent(evento)

    def mouseMoveEvent(self, evento) -> None:
        if (
            self._inicio is not None
            and (evento.position() - self._inicio).manhattanLength() >= QApplication.startDragDistance()
        ):
            self._inicio = None
            self.setDown(False)
            self.arrastoPedido.emit()
            return
        super().mouseMoveEvent(evento)

    def mouseReleaseEvent(self, evento) -> None:
        self._inicio = None
        super().mouseReleaseEvent(evento)


class _Suporte(QWidget):
    """Em volta da folha, na margem: a régua em mm, em cima e à esquerda, com a largura da coluna da revista."""

    def __init__(self, pagina: PaginaDaFigura):
        super().__init__()
        self.pagina = pagina

    def paintEvent(self, _evento) -> None:
        pagina, folha = self.pagina, self.pagina.folha
        sem_folha = folha.imagem is None and not folha.esperando
        if not pagina.regua or pagina._tamanho_mm is None or sem_folha or folha.width() < 10:
            return
        largura_mm, altura_mm = pagina._tamanho_mm
        r = QRectF(folha.geometry())
        por_mm = r.width() / largura_mm
        t = aparencia().tema
        p = QPainter(self)
        fonte = QFont(self.font())
        fonte.setPixelSize(9)
        p.setFont(fonte)
        cima = QRectF(r.left(), r.top() - ALTURA_DA_REGUA - 2, r.width(), ALTURA_DA_REGUA)
        esquerda = QRectF(r.left() - ALTURA_DA_REGUA - 2, r.top(), ALTURA_DA_REGUA, r.height())
        for faixa in (cima, esquerda):
            p.fillRect(faixa, QColor(t.elevada))
        if pagina.coluna_mm:
            self._pintar_a_coluna(p, cima, por_mm, pagina.coluna_mm, largura_mm)
        p.setPen(QPen(QColor(t.mudo), 1.0))
        for mm, tamanho, com_numero in _tracos_da_regua(largura_mm, por_mm):
            x = cima.left() + mm * por_mm
            p.drawLine(QPointF(x, cima.bottom()), QPointF(x, cima.bottom() - tamanho))
            if com_numero:
                p.drawText(QPointF(x + 2, cima.top() + 9), str(mm))
        for mm, tamanho, com_numero in _tracos_da_regua(altura_mm, por_mm):
            y = esquerda.top() + mm * por_mm
            p.drawLine(QPointF(esquerda.right(), y), QPointF(esquerda.right() - tamanho, y))
            if com_numero:
                p.save()
                p.translate(esquerda.left() + 9, y + 2)
                p.rotate(-90)
                p.drawText(QPointF(-14, 0), str(mm))
                p.restore()
        p.end()

    def _pintar_a_coluna(self, p: QPainter, cima: QRectF, por_mm: float, coluna: float, largura_mm: float) -> None:
        """A coluna da revista na régua de cima; além dela, o aviso."""
        t = aparencia().tema
        fim = min(coluna, largura_mm) * por_mm
        dentro = QColor(t.acento)
        dentro.setAlpha(45)
        p.fillRect(QRectF(cima.left(), cima.top(), fim, cima.height()), dentro)
        if largura_mm > coluna + 0.05:
            fora = QColor(t.aviso)
            fora.setAlpha(80)
            p.fillRect(QRectF(cima.left() + fim, cima.top(), cima.width() - fim, cima.height()), fora)
        p.setPen(QPen(QColor(t.acento), 1.5))
        p.drawLine(QPointF(cima.left() + fim, cima.top()), QPointF(cima.left() + fim, cima.bottom()))


class PaginaDaFigura(QWidget):
    """A página no centro, com o zoom embaixo: "tamanho real", "caber" ou o livre (o Ctrl e a roda fora dos eixos),
    e a régua em mm."""

    painelClicado = Signal(str)
    zoomMudou = Signal()
    elementoEscolhido = Signal(object)
    elementoArrastado = Signal(object, float, float, str)
    zoomPedido = Signal(object, float, float, float)
    textoEditado = Signal(object, str)
    menuPedido = Signal(object, str, QPoint)
    vistaSolta = Signal(str, float, float)
    painelSolto = Signal(str, float, float, str)
    painelArrastado = Signal(str, float, float, str)
    lupaPedida = Signal(object, float, float, float, float)
    automaticoPedido = Signal(object)
    novaFiguraPedida = Signal()  # os botões da página vazia
    analisePedida = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("pagina_da_figura")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.caber = caber_salvo()  # o padrão: caber (com o teto de 2×); False: o tamanho real
        self.escala = 1.0  # sem o "caber": 1 é o tamanho real; o Ctrl e a roda mudam
        self.regua = ler_texto(CHAVE_DA_REGUA, "sim") != "nao"
        self.coluna_mm: float | None = None  # a largura da coluna da revista (o modelo de página)
        self._tamanho_mm: tuple[float, float] | None = None
        self._desenho = None  # (pixels, caixas): a última página, nas cores dela

        self.folha = _Folha()
        self.folha.clicado.connect(self.painelClicado)
        self.folha.elementoEscolhido.connect(self.elementoEscolhido)
        self.folha.elementoArrastado.connect(self.elementoArrastado)
        self.folha.zoomPedido.connect(self.zoomPedido)
        self.folha.textoEditado.connect(self.textoEditado)
        self.folha.menuPedido.connect(self.menuPedido)
        self.folha.vistaSolta.connect(self.vistaSolta)
        self.folha.painelSolto.connect(self.painelSolto)
        self.folha.painelArrastado.connect(self.painelArrastado)
        self.folha.lupaPedida.connect(self.lupaPedida)
        self.folha.automaticoPedido.connect(self.automaticoPedido)
        self.folha.paginaAmpliada.connect(self.ampliar)
        self.rolagem = QScrollArea()
        self.rolagem.setObjectName("rolagem_da_pagina")
        self.rolagem.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # o Tab para na folha, que está dentro dela
        self.rolagem.setWidgetResizable(False)
        self.rolagem.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rolagem.viewport().installEventFilter(self)  # o Ctrl e a roda na margem: o zoom da página
        suporte = _Suporte(self)
        suporte.setObjectName("suporte_da_folha")
        dentro = QVBoxLayout(suporte)
        dentro.setContentsMargins(MARGEM, MARGEM, MARGEM, MARGEM)
        dentro.addWidget(self.folha, 0, Qt.AlignmentFlag.AlignCenter)
        self.rolagem.setWidget(suporte)
        # Sem figura: o que fazer, com o botão do passo seguinte (sem gráfico nenhum, ir à Análise plotar um; com
        # eles, fazer a figura). As propriedades à direita ficam apagadas até ela existir.
        self.botao_ir_para_a_analise = Botao(self.tr("Ir para a Análise"), "primario", "onda")
        self.botao_ir_para_a_analise.setObjectName("ir_para_a_analise")
        self.botao_ir_para_a_analise.clicked.connect(self.analisePedida)
        self.botao_pagina_em_branco = Botao(self.tr("Página em branco"), "secundario", "pagina")
        self.botao_pagina_em_branco.setObjectName("pagina_em_branco")
        self.botao_pagina_em_branco.setToolTip(
            self.tr("Uma figura sem gráfico: para uma imagem, ou para arrastar as vistas até ela depois")
        )
        self.botao_pagina_em_branco.clicked.connect(self.novaFiguraPedida)
        self.botao_nova_figura = Botao(self.tr("Nova figura"), "primario", "mais")
        self.botao_nova_figura.setObjectName("nova_figura_da_pagina")
        self.botao_nova_figura.setToolTip(self.tr("Com o gráfico aberto na Análise (ou uma página em branco, sem ele)"))
        self.botao_nova_figura.clicked.connect(self.novaFiguraPedida)
        botoes = QWidget()
        linha_dos_botoes = QHBoxLayout(botoes)
        linha_dos_botoes.setContentsMargins(0, 0, 0, 0)
        linha_dos_botoes.setSpacing(8)
        for botao in (self.botao_pagina_em_branco, self.botao_ir_para_a_analise, self.botao_nova_figura):
            linha_dos_botoes.addWidget(botao)
        self.vazio = EstadoVazio("", " ", icone_nome="imagem", botao=botoes, largura_do_texto=460)
        self.vazio.setObjectName("pagina_vazia")
        self.com_graficos = True

        self.zoom = QLabel()
        self.zoom.setObjectName("zoom_da_pagina")
        self.real = QToolButton()
        self.real.setObjectName("tamanho_real")
        self.real.setToolTip(
            self.tr("100 %: o tamanho real (os milímetros da página na tela), para conferir as letras")
        )
        IconeDoTema(self.real, "zoom")
        self.real.clicked.connect(lambda: self.definir_caber(False))
        self.ajustar = QToolButton()
        self.ajustar.setObjectName("caber_na_tela")
        self.ajustar.setToolTip(self.tr("Caber na tela"))
        IconeDoTema(self.ajustar, "expandir")
        self.ajustar.clicked.connect(lambda: self.definir_caber(True))
        self.botao_regua = QToolButton()
        self.botao_regua.setObjectName("regua_da_pagina")
        self.botao_regua.setToolTip(self.tr("A régua em mm, com a largura da coluna da revista"))
        self.botao_regua.setCheckable(True)
        self.botao_regua.setChecked(self.regua)
        IconeDoTema(self.botao_regua, "regua", papel_ligado="acento")
        self.botao_regua.toggled.connect(self.mostrar_a_regua)
        self.visao = QComboBox()
        self.visao.setObjectName("visao_da_pagina")
        for id_, nome in VISOES.items():
            self.visao.addItem(self.tr(nome), id_)
        self.visao.setToolTip(
            self.tr(
                "A prévia como sai numa impressão em tons de cinza, ou como a vê quem tem "
                "daltonismo. Só a prévia muda: a exportação sai com as cores."
            )
        )
        self.visao.currentIndexChanged.connect(self._mostrar_o_desenho)
        barra = QWidget()
        barra.setObjectName("barra_do_zoom")
        linha_do_zoom = QHBoxLayout(barra)
        linha_do_zoom.setContentsMargins(4, 4, 4, 4)
        # O vetorial num gesto: o Exportar (Ctrl+E, no último formato e na última pasta) e a alça que se arrasta
        # para fora com o arquivo.
        self.botao_exportar = QToolButton()
        self.botao_exportar.setObjectName("exportar_da_pagina")
        self.botao_exportar.setText(self.tr("Exportar"))
        texto_ao_lado(self.botao_exportar)
        self.botao_exportar.setAutoRaise(True)
        IconeDoTema(self.botao_exportar, "baixar")
        self.alca_do_arrasto = AlcaDoArrasto()
        self.alca_do_arrasto.setText(self.tr("Arrastar"))
        IconeDoTema(self.alca_do_arrasto, "mao")
        linha_do_zoom.addWidget(self.botao_exportar)
        linha_do_zoom.addWidget(self.alca_do_arrasto)
        linha_do_zoom.addSpacing(10)
        linha_do_zoom.addWidget(self.visao)
        linha_do_zoom.addSpacing(6)
        linha_do_zoom.addWidget(self.zoom)
        linha_do_zoom.addWidget(self.real)
        linha_do_zoom.addWidget(self.ajustar)
        linha_do_zoom.addWidget(self.botao_regua)

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self.rolagem, 1)
        coluna.addWidget(self.vazio, 1)
        rodape = QHBoxLayout()
        rodape.setContentsMargins(12, 8, 12, 12)
        rodape.addStretch(1)
        rodape.addWidget(barra)
        coluna.addLayout(rodape)
        self.mostrar_vazio(True)

    def mostrar_vazio(self, vazio: bool, com_graficos: bool = True) -> None:
        """A página (``vazio``: sem figura, o aviso no lugar dela). ``com_graficos``: se o projeto tem um gráfico
        para a figura (sem ele, o aviso manda à Análise; com ele, oferece a figura nova)."""
        self.rolagem.setVisible(not vazio)
        self.vazio.setVisible(vazio)
        if vazio:  # a página de uma figura apagada não aparece no lugar da próxima
            self.folha.imagem, self._desenho = None, None
            self.folha.parar_de_esperar()
        pai(self.zoom).setVisible(not vazio)
        self.com_graficos = com_graficos
        if com_graficos:
            self.vazio.titulo.setText(self.tr("Nenhuma figura ainda"))
            self.vazio.texto.setText(
                self.tr(
                    "Uma figura põe os gráficos da Análise numa página pronta para o artigo ou o relatório. A Nova "
                    "figura começa com o gráfico aberto na Análise; depois, dá para arrastar até ela as outras vistas, "
                    "da lista à esquerda. As propriedades, à direita, valem quando a figura existe."
                )
            )
        else:
            self.vazio.titulo.setText(self.tr("Nenhum gráfico para pôr numa figura"))
            self.vazio.texto.setText(
                self.tr(
                    "Uma figura põe os gráficos da Análise numa página pronta para o artigo ou o relatório. Abra uma "
                    "captura e plote um canal na Análise; depois, volte aqui para montar a figura. As propriedades, à "
                    "direita, valem quando a figura existe."
                )
            )
        self.botao_ir_para_a_analise.setVisible(not com_graficos)
        self.botao_pagina_em_branco.setVisible(not com_graficos)
        self.botao_nova_figura.setVisible(com_graficos)

    # ------------------------------------------------------------------ o zoom

    def definir_tamanho(self, largura_mm: float, altura_mm: float, coluna_mm: float | None = None) -> None:
        self._tamanho_mm = (largura_mm, altura_mm)
        self.coluna_mm = coluna_mm

    def mostrar_a_regua(self, ver: bool) -> None:
        self.regua = bool(ver)
        gravar(CHAVE_DA_REGUA, "sim" if ver else "nao")
        if self.botao_regua.isChecked() != self.regua:
            self.botao_regua.setChecked(self.regua)
        pai(self.folha).update()

    def ampliar(self, passos: float) -> None:
        """O zoom livre: ``passos`` da roda (o Ctrl, fora de um eixo) a partir do que a tela mostra."""
        escala = min(max(self.fator_de_zoom() * PASSO_DO_ZOOM_DA_PAGINA**passos, ZOOM_DA_PAGINA[0]), ZOOM_DA_PAGINA[1])
        if abs(escala - 1.0) < 0.04:
            escala = 1.0  # perto do tamanho real, ele
        mudou = self.caber or abs(escala - self.escala) > 1e-6
        self.caber, self.escala = False, escala
        if mudou:
            self.zoomMudou.emit()

    def eventFilter(self, objeto: QObject, evento) -> bool:
        if (
            objeto is self.rolagem.viewport()
            and evento.type() == QEvent.Type.Wheel
            and evento.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            passos = evento.angleDelta().y() / 120.0
            if passos:
                self.ampliar(passos)
                return True
        return super().eventFilter(objeto, evento)

    def fator_de_zoom(self) -> float:
        """O zoom livre (1: o tamanho real); no "caber", o que deixa a página inteira na área (sem passar do tamanho
        real × 2)."""
        if not self.caber or self._tamanho_mm is None:
            return self.escala if not self.caber else 1.0
        ppp = pixels_por_polegada()
        largura = self._tamanho_mm[0] / 25.4 * ppp
        altura = self._tamanho_mm[1] / 25.4 * ppp
        area = self.rolagem.viewport().size()
        livre_x, livre_y = max(area.width() - 2 * MARGEM, 50), max(area.height() - 2 * MARGEM, 50)
        return max(0.1, min(livre_x / largura, livre_y / altura, 2.0))

    def dpi_do_desenho(self) -> float:
        """O dpi em que a prévia é desenhada: a página aparece no tamanho pedido, pixel a pixel."""
        razao = self.devicePixelRatioF() or 1.0
        return pixels_por_polegada() * self.fator_de_zoom() * razao

    def definir_caber(self, caber: bool) -> None:
        """O "caber" ou o tamanho real (o zoom livre volta a 100 %)."""
        if caber != self.caber or (not caber and self.escala != 1.0):
            self.caber = caber
            self.escala = 1.0
            gravar(CHAVE_DO_CABER, "sim" if caber else "nao")
            self.zoomMudou.emit()

    def esperar(self, paineis: list[tuple[float, float, float, float]]) -> None:
        """A folha em branco, no tamanho e no zoom da página, até o desenho chegar (FIG-08). ``paineis``: a área dos dados
        de cada um, em fração da página."""
        if self._tamanho_mm is None:
            return
        self._desenho = None
        ppp = pixels_por_polegada() * self.fator_de_zoom()
        self.folha.esperar(QSize(*(max(1, round(mm / 25.4 * ppp)) for mm in self._tamanho_mm)), paineis)
        pai(self.folha).adjustSize()
        pai(self.folha).update()
        self.zoom.setText(self.tr("Desenhando…"))

    def mostrar(self, pixels, caixas: dict, dpi: float, elementos=()) -> None:
        """A página desenhada: ``pixels`` RGBA (altura × largura × 4) em ``dpi``, e o mapa dela (os elementos que o
        mouse escolhe, arrasta e edita)."""
        self._desenho = (pixels, caixas, dpi, list(elementos))
        self._mostrar_o_desenho()

    def _mostrar_o_desenho(self, *_a) -> None:
        if self._desenho is None:
            return
        pixels, caixas, dpi, elementos = self._desenho
        pixels = simular(pixels, self.visao.currentData())
        altura, largura = pixels.shape[:2]
        imagem = QImage(pixels.data, largura, altura, 4 * largura, QImage.Format.Format_RGBA8888).copy()
        # Desenhada em outro dpi (a primeira passada, na metade), ela aparece do tamanho da página assim mesmo.
        esperado = self.dpi_do_desenho()
        razao = self.devicePixelRatioF() or 1.0
        imagem.setDevicePixelRatio(razao * dpi / esperado if esperado > 0 and abs(dpi - esperado) > 1e-6 else razao)
        self.folha.mostrar(imagem, caixas, elementos, dpi)
        pai(self.folha).adjustSize()
        pai(self.folha).update()  # a régua acompanha
        zoom = round(self.fator_de_zoom() * 100)
        if self.caber:
            self.zoom.setText(self.tr("{} % · cabe na tela").format(zoom))
        elif self.escala == 1.0:
            self.zoom.setText(self.tr("{} % · tamanho real").format(zoom))
        else:
            self.zoom.setText(self.tr("{} %").format(zoom))

    def escolher(self, id_: str | None) -> None:
        self.folha.escolhido = id_
        if self.folha.elemento is not None and self.folha.elemento.painel not in ("", id_):
            self.folha.elemento = None
        self.folha.update()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        if self.caber:
            self.zoomMudou.emit()
