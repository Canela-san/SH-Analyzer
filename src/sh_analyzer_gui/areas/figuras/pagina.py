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
Na composição livre, os painéis e os objetos se movem com a mão (``mao.py``).
O clique direito num elemento pede o menu dele (``menuPedido``).
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...componentes.basicos import Botao, texto_ao_lado
from ...componentes.painel import EstadoVazio
from ...configuracao import gravar, ler_texto
from ...dados.visao_de_cores import VISOES
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema
from ...utilidades_do_qt import pai
from .camadas_na_tela import PaginaPronta
from .folha import Folha
from .sobre_a_folha import SobreAFolha

MARGEM = 32  # px em volta da página
DPI_SEM_TELA = 96.0  # sem o tamanho físico da tela (offscreen, um monitor que não diz)
ZOOM_DA_PAGINA = (0.25, 3.0)  # o zoom livre (o Ctrl e a roda fora dos eixos)
PASSO_DO_ZOOM_DA_PAGINA = 1.2
ALTURA_DA_REGUA = 16  # px, dentro da MARGEM
PIXELS_MAXIMOS = 16e6
"""O maior desenho da prévia (64 MB por imagem): um A0 ampliado aparece esticado, em vez de encher a memória."""
CHAVE_DA_REGUA = "figuras/regua"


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


def _tracos_da_regua(total_mm: float, por_mm: float) -> Iterator[tuple[int, float, bool]]:
    """Cada traço da régua: o milímetro, o tamanho e se leva o número (os de 1 mm só quando cabem)."""
    passo_do_numero = 10 if por_mm >= 2.5 else 20 if por_mm >= 1.2 else 50
    for mm in range(int(total_mm) + 1):
        tamanho = 8 if mm % 10 == 0 else 5 if mm % 5 == 0 else 2.5
        if tamanho > 2.5 or por_mm >= 2.0:
            yield mm, tamanho, mm > 0 and mm % passo_do_numero == 0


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
    """Em volta da folha, na margem: a régua em mm, em cima e à esquerda, com a largura da coluna da revista. O mouse na
    margem é da folha: dali se puxa a alça de um objeto encostado na borda e se começa um laço."""

    def __init__(self, pagina: PaginaDaFigura):
        super().__init__()
        self.pagina = pagina
        self._regua: tuple[tuple, QPixmap, QPixmap] | None = None  # do que ela foi feita, a de cima e a do lado
        self.setMouseTracking(True)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self.pagina.sobre.setGeometry(self.rect())

    def _na_folha(self, evento, tratar) -> None:
        folha = self.pagina.folha
        if folha.pronta is None:
            return
        ponto = evento.position() - QPointF(folha.pos())
        tratar(
            QMouseEvent(
                evento.type(), ponto, evento.globalPosition(), evento.button(), evento.buttons(), evento.modifiers()
            )
        )

    def mousePressEvent(self, evento) -> None:
        self._na_folha(evento, self.pagina.folha.mousePressEvent)

    def mouseMoveEvent(self, evento) -> None:
        self._na_folha(evento, self.pagina.folha.mouseMoveEvent)

    def mouseReleaseEvent(self, evento) -> None:
        self._na_folha(evento, self.pagina.folha.mouseReleaseEvent)

    def paintEvent(self, _evento) -> None:
        pagina, folha = self.pagina, self.pagina.folha
        sem_folha = folha.pronta is None and not folha.esperando
        if not pagina.regua or pagina._tamanho_mm is None or sem_folha or folha.width() < 10:
            return
        largura_mm, altura_mm = pagina._tamanho_mm
        r, t, razao = QRectF(folha.geometry()), aparencia().tema, self.devicePixelRatioF()
        # A folha repinta a cada quadro de um arrasto, e o suporte com ela: a régua pronta só se refaz quando muda.
        chave = (r.width(), r.height(), largura_mm, altura_mm, pagina.coluna_mm, t, razao, self.font().family())
        if self._regua is None or self._regua[0] != chave:
            por_mm = r.width() / largura_mm
            de_cima = self._em_cima(por_mm, r.width(), largura_mm, razao)
            self._regua = (chave, de_cima, self._do_lado(por_mm, r.height(), altura_mm, razao))
        p = QPainter(self)
        p.drawPixmap(QPointF(r.left(), r.top() - ALTURA_DA_REGUA - 2), self._regua[1])
        p.drawPixmap(QPointF(r.left() - ALTURA_DA_REGUA - 2, r.top()), self._regua[2])
        p.end()

    def _faixa(self, largura: float, altura: float, razao: float) -> tuple[QPixmap, QPainter]:
        """Uma faixa da régua com o fundo, e o que pinta nela."""
        mapa = QPixmap(math.ceil(largura * razao), math.ceil(altura * razao))
        mapa.setDevicePixelRatio(razao)
        mapa.fill(QColor(aparencia().tema.elevada))
        p = QPainter(mapa)
        fonte = QFont(self.font())
        fonte.setPixelSize(9)
        p.setFont(fonte)
        return mapa, p

    def _em_cima(self, por_mm: float, largura: float, largura_mm: float, razao: float) -> QPixmap:
        mapa, p = self._faixa(largura, ALTURA_DA_REGUA, razao)
        if self.pagina.coluna_mm:
            self._pintar_a_coluna(p, QRectF(0, 0, largura, ALTURA_DA_REGUA), por_mm, self.pagina.coluna_mm, largura_mm)
        p.setPen(QPen(QColor(aparencia().tema.mudo), 1.0))
        for mm, tamanho, com_numero in _tracos_da_regua(largura_mm, por_mm):
            x = mm * por_mm
            p.drawLine(QPointF(x, ALTURA_DA_REGUA), QPointF(x, ALTURA_DA_REGUA - tamanho))
            if com_numero:
                p.drawText(QPointF(x + 2, 9), str(mm))
        p.end()
        return mapa

    def _do_lado(self, por_mm: float, altura: float, altura_mm: float, razao: float) -> QPixmap:
        mapa, p = self._faixa(ALTURA_DA_REGUA, altura, razao)
        p.setPen(QPen(QColor(aparencia().tema.mudo), 1.0))
        for mm, tamanho, com_numero in _tracos_da_regua(altura_mm, por_mm):
            y = mm * por_mm
            p.drawLine(QPointF(ALTURA_DA_REGUA, y), QPointF(ALTURA_DA_REGUA - tamanho, y))
            if com_numero:
                p.save()
                p.translate(9, y + 2)
                p.rotate(-90)
                p.drawText(QPointF(-14, 0), str(mm))
                p.restore()
        p.end()
        return mapa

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
        self._desenho: PaginaPronta | None = None  # a última página, nas cores dela

        self.folha = Folha()
        self.folha.clicado.connect(self.painelClicado)
        self.folha.elementoEscolhido.connect(self.elementoEscolhido)
        self.folha.elementoArrastado.connect(self.elementoArrastado)
        self.folha.zoomPedido.connect(self.zoomPedido)
        self.folha.textoEditado.connect(self.textoEditado)
        self.folha.menuPedido.connect(self.menuPedido)
        self.folha.vistaSolta.connect(self.vistaSolta)
        self.folha.painelSolto.connect(self.painelSolto)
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
        self.folha.suporte = suporte
        self.sobre = SobreAFolha(self.folha, suporte)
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
        self.lugar_das_ferramentas = QHBoxLayout()  # a barra de cima, que a área põe
        self.lugar_das_ferramentas.setContentsMargins(12, 8, 12, 0)
        coluna.addLayout(self.lugar_das_ferramentas)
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
            self._desenho = None
            self.folha.limpar()
            self.folha.parar_de_esperar()
        pai(self.zoom).setVisible(not vazio)
        for k in range(self.lugar_das_ferramentas.count()):
            lugar = self.lugar_das_ferramentas.itemAt(k)
            if lugar is not None and (barra := lugar.widget()) is not None:
                barra.setVisible(not vazio)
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
        dpi = pixels_por_polegada() * self.fator_de_zoom() * razao
        if self._tamanho_mm is not None:
            dpi = min(dpi, math.sqrt(PIXELS_MAXIMOS / (self._tamanho_mm[0] * self._tamanho_mm[1])) * 25.4)
        return dpi

    def pontos_por_polegada(self) -> float:
        """Quantos pixels lógicos da tela tem uma polegada da página, no zoom de agora."""
        return pixels_por_polegada() * self.fator_de_zoom()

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

    def mostrar(self, pronta: PaginaPronta) -> None:
        """A página desenhada: as camadas e o mapa dela (os elementos que o mouse escolhe, arrasta e edita)."""
        self._desenho = pronta
        self._mostrar_o_desenho()

    def _mostrar_o_desenho(self, *_a) -> None:
        if self._desenho is None:
            return
        pronta = self._desenho.com_a_visao(self.visao.currentData())
        # Desenhada em outro dpi (a primeira passada, na metade; o zoom que acabou de mudar), ela aparece do tamanho da
        # página assim mesmo.
        self.folha.mostrar(pronta, pronta.dpi / self.pontos_por_polegada())
        pai(self.folha).adjustSize()
        pai(self.folha).update()  # a régua acompanha
        self._escrever_o_zoom()

    def ajustar_ao_zoom(self) -> None:
        """O desenho que está na tela no tamanho do zoom novo, até o próximo chegar."""
        if self._desenho is not None:
            self._mostrar_o_desenho()

    def _escrever_o_zoom(self) -> None:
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
