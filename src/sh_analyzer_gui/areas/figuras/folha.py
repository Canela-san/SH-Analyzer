"""A folha das Figuras: a página desenhada, com a mão em cima dela (docs/plan-v1.5.md, FIG-01 a FIG-04).

Duas mãos dividem o mouse. **A dos objetos** (``mao.py``) escolhe, move, estica, gira e cria os objetos livres e, na
composição livre, os painéis. **A dos elementos** (aqui) cuida do que mora dentro de um painel: a legenda, os nomes dos
eixos, as anotações, o inset e os limites. O item de cima ganha o clique.

O que se vê é a figura de agora com as camadas do último desenho (``camadas_na_tela.py``): nada espera o Matplotlib para
andar. As alças, as guias e o laço ficam por cima, em ``sobre_a_folha.py``, para passarem da borda da página.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QLineEdit, QVBoxLayout, QWidget
from shiboken6 import isValid

from ...componentes.arrastar_vista import imagens_dos_dados, objeto_dos_dados, vista_dos_dados
from ...componentes.esqueleto import VARREDURA_MS, pintar_a_forma_de_um_grafico, pintar_o_brilho
from ...dados import arrumar
from ...dados.arrumar import Quadro
from ...dados.figura import Figura, Painel
from ...dados.mapa_da_pagina import DO_PAINEL, LINHAS, MOVEIS, TIPOS, Elemento
from ...dados.objetos_da_pagina import DE_TEXTO, Objeto
from ...modelo.objetos import novo_id
from ...tema import movimento
from ...tema.aplicar import aparencia
from ...utilidades_do_qt import pai
from .camadas_na_tela import PaginaPronta, Pilha, pintar
from .mao import Alca, Mao

FOLGA_DAS_LINHAS = 4.0  # px para cada lado das divisões da grade e da borda de baixo
TAMANHO_DA_ALCA = 6
ARRASTO_MINIMO = 4  # px até o clique virar arrasto
GRUDE = 5.0  # px: a distância em que um elemento gruda numa guia
ZOOM_POR_PASSO = 0.8  # um passo da roda (com o Ctrl) num eixo: 80 % dos limites
ESPERA_DO_PENDENTE_MS = 2000  # o arrasto solto fica na tela até a página nova (ou até isto)
SETAS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
CANTO_DO_PAINEL = 14  # px: o Shift+arrasto daqui do canto de baixo à direita estica o painel
CURSORES = (
    Qt.CursorShape.SizeHorCursor,
    Qt.CursorShape.SizeBDiagCursor,
    Qt.CursorShape.SizeVerCursor,
    Qt.CursorShape.SizeFDiagCursor,
)
"""O cursor de esticar em cada direção: 0°, 45°, 90° e 135°."""
FOLGA_DA_CURVA = 5.0  # px do clique até a curva
MARCAS_NA_CURVA = 9
PAPEL, FORMA_NO_PAPEL = "#ffffff", "#e7e9ed"  # a folha em branco: o papel é branco também no tema escuro


class _Arrasto:
    """Um arrasto em andamento: o elemento, de onde a mão saiu, o modo ("mover" ou "tamanho", o canto do inset) e
    quanto andou (pixels lógicos), com as guias em que grudou."""

    def __init__(self, elemento: Elemento, origem: QPointF, modo: str, clicado: Elemento | None = None):
        self.elemento, self.origem, self.modo = elemento, origem, modo
        self.clicado = clicado or elemento  # numa curva ou nos números, o que anda é o eixo, e o clique escolhe a parte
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


class Folha(QWidget):
    """A página desenhada e o mouse nela.

    * **Nos objetos livres** e, na composição livre, nos painéis: a :class:`Mao`.
    * **Nos elementos de um painel** (``dados/mapa_da_pagina.py``): passar contorna; clicar escolhe e emite
      ``clicado(painel)`` e ``elementoEscolhido(elemento)``; arrastar a legenda, o rótulo, os nomes dos eixos, uma
      anotação ou o inset os leva (o inset muda de tamanho pelo canto de baixo à direita), com as guias nas bordas e no
      meio dos eixos e da página (o Alt solta delas). As divisões da grade e a borda de baixo da página mudam as alturas e
      as larguras. Soltar emite ``elementoArrastado`` (um passo de desfazer). O duplo clique num texto o edita ali mesmo.
    * **Nos dados:** Ctrl e a roda ampliam; Ctrl e arrastar desenha a lupa (``lupaPedida``). Numa figura em grade,
      arrastar anda com os limites, e o duplo clique os volta ao automático (``automaticoPedido``). Na composição livre
      arrastar leva o painel: o duplo clique entra nos dados dele (``modo_dos_dados``), e o Esc sai.
    * **O teclado:** as setas movem o escolhido; Tab passa de um para outro; Enter ou F2 editam o texto; Esc larga.
    """

    clicado = Signal(str)
    elementoEscolhido = Signal(object)  # Elemento | None
    elementoArrastado = Signal(object, float, float, str)  # o elemento, dx e dy em pixels da imagem, o modo
    zoomPedido = Signal(object, float, float, float)  # o eixo, o ponto em pixels da imagem, o fator
    textoEditado = Signal(object, str)
    menuPedido = Signal(object, str, QPoint)  # o elemento (ou None), o painel embaixo e o ponto na tela
    paginaAmpliada = Signal(float)  # os passos da roda com o Ctrl, fora de um eixo
    vistaSolta = Signal(str, float, float)  # a vista e onde caiu (a fração da página)
    formaSolta = Signal(str, object)  # o id da forma pronta e onde caiu (mm)
    imagensSoltas = Signal(list, object)  # os arquivos e onde caíram (mm)
    painelSolto = Signal(str, float, float, str)  # o painel, onde caiu (a fração da página), "levar" ou "esticar"
    lupaPedida = Signal(object, float, float, float, float)  # o eixo e os dois cantos, em pixels da imagem
    automaticoPedido = Signal(object)  # o eixo: os limites de volta ao automático
    selecaoMudou = Signal(list)  # os ids dos itens escolhidos (objetos e, na composição livre, painéis)
    figuraMudada = Signal(object, str, bool)  # a figura nova, o texto do passo, se junta com o anterior
    previaPedida = Signal(object)  # a figura do gesto em curso, para desenhar; None: o gesto acabou
    ferramentaMudou = Signal(object)  # Ferramenta | None
    itemClicado = Signal(str)  # o clique (sem arrastar) num item da mão
    paginaClicada = Signal()  # o clique onde não há nada: a escolha é a página
    edicaoPedida = Signal(str, bool)  # o objeto cujo texto se edita, se ele acabou de nascer
    menuDosItensPedido = Signal(QPoint)  # o clique direito num objeto livre, já escolhido
    pintou = Signal()  # a tela mudou: o que fica por cima acompanha

    def __init__(self):
        super().__init__()
        self.setObjectName("folha_da_figura")
        self.setAccessibleName(self.tr("A página da figura"))
        self._lupa: tuple | None = None  # o Ctrl + arrasto nos dados: (o eixo, o começo, o agora)
        self.setAcceptDrops(True)
        self._vista_em: QPointF | None = None  # a vista arrastada sobre a página, ainda no ar
        self._painel: tuple[str, QPointF, str] | None = None  # o painel no Shift+arrasto da grade: id, origem, modo
        self._painel_em: QPointF | None = None
        self.vazias: list[tuple[float, float, float, float]] = []  # as células sem painel (fração da página)
        self.pronta: PaginaPronta | None = None  # o último desenho
        self._figura: Figura | None = None  # a de agora, talvez à frente do desenho
        self.razao = 1.0  # quantos pixels do desenho cabem num pixel lógico
        self.pilha = Pilha()
        self.mao = Mao(self, novo_id)
        self.clique: QPointF | None = None  # onde o botão desceu por último
        self.modo_dos_dados = ""  # na composição livre, o painel em que arrastar anda com os limites
        self.em_edicao = ""  # o objeto cujo texto está no editor: a camada dele não aparece
        self.suporte: QWidget | None = None  # o que fica em volta, com as alças que passam da página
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
        self.pronta, self.caixas, self.elementos, self.elemento, self.sobre = None, {}, [], None, None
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

    def mostrar(self, pronta: PaginaPronta, razao: float = 1.0) -> None:
        """O desenho novo. ``razao``: os pixels dele em cada pixel lógico da folha. O de outra figura (pedido antes de
        a escolhida mudar) não entra: a folha segue a do projeto."""
        if self._figura is not None and self._figura.id != pronta.figura.id:
            return
        self.parar_de_esperar()
        self.pronta, self.razao = pronta, razao
        self.caixas, self.dpi, self.elementos = dict(pronta.caixas), pronta.dpi, list(pronta.elementos)
        if self._figura is None:
            self.figura = pronta.figura
        self._pendente = None
        self.elemento = self._de_novo(self.elemento)
        self.sobre = self._de_novo(self.sobre)
        self.setFixedSize(QSize(round(pronta.largura / razao), round(pronta.altura / razao)))
        self.atualizar()

    def limpar(self) -> None:
        """Sem página nenhuma."""
        self.pronta = None
        self.figura = None

    # ------------------------------------------------------------------ a figura de agora

    @property
    def figura(self) -> Figura | None:
        return self._figura

    @figura.setter
    def figura(self, figura: Figura | None) -> None:
        """A figura do projeto mudou (ou a mão acabou de a mudar): a tela a mostra com as camadas que tem."""
        outra = figura is None or self._figura is None or figura.id != self._figura.id
        self._figura = figura
        if outra:
            self.mao.gesto, self.modo_dos_dados = None, ""
        if self.modo_dos_dados and (figura is None or not figura.livre or figura.item(self.modo_dos_dados) is None):
            self.modo_dos_dados = ""
        self.mao.escolher([] if outra else self.mao.selecao)

    @property
    def selecao(self) -> list[str]:
        return self.mao.selecao

    @property
    def prancheta(self) -> bool:
        """Se a página é a composição livre: os painéis se movem como os objetos."""
        return self._figura is not None and self._figura.livre

    @property
    def por_mm(self) -> float:
        """Quantos pixels lógicos tem um milímetro da página."""
        figura = self.pronta.figura if self.pronta is not None else self._figura
        return max(self.width(), 1) / figura.largura_mm if figura is not None else 1.0

    def quadros(self, figura: Figura) -> dict[str, Quadro]:
        """O quadro de cada item da ``figura``, com o que o último desenho achou dos textos."""
        return arrumar.quadros(figura, self.pronta.desenhados if self.pronta is not None else None)

    def _a_vista(self) -> Figura | None:
        """A figura que se pinta: a de agora, se as camadas do último desenho servem a ela."""
        if self.pronta is None:
            return None
        desenhada, agora = self.pronta.figura, self.mao.figura
        serve = (
            agora is not None
            and agora.id == desenhada.id
            and agora.livre == desenhada.livre
            and (agora.largura_mm, agora.altura_mm) == (desenhada.largura_mm, desenhada.altura_mm)
            and (agora.livre or agora.paineis == desenhada.paineis or not self._mudou_a_grade(agora, desenhada))
        )
        return agora if serve else desenhada

    @staticmethod
    def _mudou_a_grade(a: Figura, b: Figura) -> bool:
        """Na grade, um painel que muda de célula espera o desenho: a camada dele não estica bem."""
        lugares = [{p.id: (p.linha, p.coluna, p.linhas, p.colunas, p.oculto) for p in f.paineis} for f in (a, b)]
        grades = [(f.linhas, f.colunas, f.pesos_das_linhas, f.pesos_das_colunas) for f in (a, b)]
        return lugares[0] != lugares[1] or grades[0] != grades[1]

    @property
    def imagem(self) -> QImage | None:
        """A página inteira numa imagem, como está na tela (sem as alças)."""
        figura = self._a_vista()
        if self.pronta is None or figura is None:
            return None
        imagem = QImage(self.pronta.largura, self.pronta.altura, QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(imagem)
        self._pintar_as_camadas(p, figura)
        p.end()
        imagem.setDevicePixelRatio(self.razao)
        return imagem

    def _pintar_as_camadas(self, p: QPainter, figura: Figura) -> None:
        """As camadas, com o ``p`` nos pixels do desenho."""
        assert self.pronta is not None
        gesto = self.mao.gesto
        vivos = set(self.mao.selecao) | set(gesto.ids if gesto is not None else ())
        emprestadas = gesto.emprestadas if gesto is not None else None
        menos = (self.em_edicao,) if self.em_edicao else ()
        pintar(p, self.pronta, figura, self.quadros(figura), self.pilha, vivos, emprestadas, menos)

    def atualizar(self) -> None:
        """Repinta a página e o que fica por cima dela."""
        (self.suporte or self).update()
        self.pintou.emit()

    def _de_novo(self, elemento: Elemento | None) -> Elemento | None:
        if elemento is None:
            return None
        return next((e for e in self.elementos if e.identidade == elemento.identidade), None)

    def _fator(self) -> float:
        """De pixel da imagem para pixel lógico do widget."""
        return 1.0 / (self.razao or 1.0)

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
        """O elemento de um painel no ponto; os de um item da mão, por baixo de outro, não contam. De várias curvas perto
        dele, a mais perto."""
        ponto, f = QPointF(x, y), self._fator()
        curvas = [
            (d, -k, e)
            for k, e in enumerate(self.elementos)
            if e.tipo == "curva"
            and self.retangulo(e)
            .adjusted(-FOLGA_DA_CURVA, -FOLGA_DA_CURVA, FOLGA_DA_CURVA, FOLGA_DA_CURVA)
            .contains(ponto)
            and (d := e.distancia(x / f, y / f, FOLGA_DA_CURVA / f)) < math.inf
        ]
        curva = min(curvas, key=lambda c: c[:2])[2] if curvas else None
        for e in self.elementos:
            if e.tipo == "curva":
                if e is curva and (tipos is None or "curva" in tipos):
                    return e
                continue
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
        figura = self._a_vista()
        if self.pronta is None or figura is None:
            if self.esperando:
                self._pintar_a_espera()
            return
        p = QPainter(self)
        p.save()
        p.scale(self.width() / self.pronta.largura, self.height() / self.pronta.altura)
        self._pintar_as_camadas(p, figura)
        p.restore()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        acento = QColor(aparencia().tema.acento)
        caixa = self.caixa(self.escolhido) if self.escolhido and not self.prancheta and not self.selecao else None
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
        elif self.mao.gesto is None:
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
        if self.elemento.tipo not in (*LINHAS, "curva", "numeros_x", "numeros_y"):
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

    def area_dos_dados(self, id_: str) -> QRectF | None:
        """A área dos dados do painel (a união dos eixos dele, sem os números e os nomes), em pixels lógicos."""
        retangulos = [self.retangulo(e) for e in self.elementos if e.tipo == "eixo" and e.painel == id_]
        if not retangulos:
            return self.caixa(id_)
        r = retangulos[0]
        for outro in retangulos[1:]:
            r = r.united(outro)
        return r

    def _contornar(self, p: QPainter, e: Elemento) -> None:
        r = self.retangulo(e)
        if e.tipo == "curva":
            self._marcar_a_curva(p, e)
        elif e.tipo in LINHAS:
            p.drawLine(
                QPointF(r.left(), min(r.top(), self.height() - 1.0)),
                QPointF(r.right(), min(r.bottom(), self.height() - 1.0)),
            )
        else:
            p.drawRect(r.adjusted(-2, -2, 2, 2))

    def _marcar_a_curva(self, p: QPainter, e: Elemento) -> None:
        """Umas marcas ao longo da curva, em vez de um contorno por cima dela."""
        if e.pontos is None or e.eixo is None:
            return
        (x0, y0, x1, y1), pontos, f = e.eixo.caixa, e.pontos, self._fator()
        x, y = pontos[:, 0], pontos[:, 1]
        dentro = pontos[(x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)]
        p.setBrush(QColor("#ffffff"))
        meia = TAMANHO_DA_ALCA / 2
        for k in np.linspace(0, len(dentro) - 1, min(MARCAS_NA_CURVA, len(dentro))).astype(int):
            p.drawRect(QRectF(dentro[k, 0] * f - meia, dentro[k, 1] * f - meia, TAMANHO_DA_ALCA, TAMANHO_DA_ALCA))

    def _pintar_o_arrasto(self, p: QPainter, a: _Arrasto, acento: QColor) -> None:
        e, d = a.elemento, a.delta
        imagem = self.imagem
        if imagem is None:
            return
        r = self.retangulo(e)
        f = self._fator()
        origem = QRectF(r.left() / f, r.top() / f, r.width() / f, r.height() / f)
        tracejado = QPen(acento, 1.0, Qt.PenStyle.DashLine)
        if e.tipo == "eixo":
            p.save()
            p.setClipRect(r)
            p.fillRect(r, self.pronta.cor if self.pronta is not None else QColor(PAPEL))
            p.drawImage(r.translated(d), imagem, origem)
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
            p.drawImage(r.translated(d), imagem, origem)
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

    def _da_mao(self, ponto: QPointF, e: Elemento | None):
        """O elemento que fica com o gesto, e não a mão: o que está dentro de um painel. Na composição livre, os dados e as
        margens de um painel são dele inteiro."""
        if e is None or (self.prancheta and e.tipo in DO_PAINEL and e.painel != self.modo_dos_dados):
            return None
        return e

    def mousePressEvent(self, evento) -> None:
        ponto, mods = evento.position(), evento.modifiers()
        if evento.button() == Qt.MouseButton.RightButton and self.mao.fechar_os_pontos():
            return
        if evento.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(evento)
            return
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.clique = ponto
        e = self.elemento_em(ponto.x(), ponto.y())
        if self.modo_dos_dados and (e is None or e.painel != self.modo_dos_dados):
            self.entrar_nos_dados("")
        if self.mao.apertar(ponto, mods, self._da_mao(ponto, e)):
            if self.elemento is not None:
                self.elemento = None
                self.elementoEscolhido.emit(None)
            return
        self._apertar_no_painel(ponto, mods, e)

    def _apertar_no_painel(self, ponto: QPointF, mods, e: Elemento | None) -> None:
        """O gesto que não é da mão: levar um painel da grade (Shift), a lupa (Ctrl) ou arrastar o elemento ``e``."""
        id_ = self.painel_em(ponto.x(), ponto.y())
        if id_ is not None and mods & Qt.KeyboardModifier.ShiftModifier and not self.prancheta:
            caixa = self.caixa(id_)
            canto = caixa.bottomRight() if caixa is not None else ponto
            modo = "esticar" if (ponto - canto).manhattanLength() <= 2 * CANTO_DO_PAINEL else "levar"
            self._painel, self._painel_em = (id_, ponto, modo), None
            self.clicado.emit(id_)
            return
        if mods & Qt.KeyboardModifier.ControlModifier:
            eixo = self.elemento_em(ponto.x(), ponto.y(), tipos=("eixo",))
            if eixo is not None and eixo.eixo is not None:
                self._lupa = (eixo, ponto, ponto)
                self.clicado.emit(eixo.painel)
                return
        if e is not None:
            modo = "tamanho" if self._no_canto_do_inset(e, ponto) else "mover"
            self._arrasto = _Arrasto(self._corpo(e), ponto, modo, e)
        elif id_ is not None:
            self.clicado.emit(id_)

    def clicou_no_item(self, id_: str, ponto: QPointF) -> None:
        """O clique (sem arrastar) num item da mão: num painel, também a parte dele que está ali."""
        if id_ in self.caixas:
            self.escolher_elemento(self.elemento_em(ponto.x(), ponto.y(), tipos=DO_PAINEL))
            self.clicado.emit(id_)
        self.itemClicado.emit(id_)

    def _corpo(self, e: Elemento) -> Elemento:
        """O eixo de uma curva ou dos números dele; qualquer outro elemento é ele mesmo."""
        if e.tipo not in DO_PAINEL or e.eixo is None:
            return e
        iguais = (o for o in self.elementos if o.tipo == "eixo" and o.painel == e.painel and o.eixo == e.eixo)
        return next(iguais, e)

    @property
    def arrastando(self) -> bool:
        """Se um elemento, um painel ou a lupa está sendo arrastado."""
        andou = self._arrasto is not None and self._arrasto.andou
        return andou or self._lupa is not None or self._painel_em is not None

    def entrar_nos_dados(self, id_: str) -> None:
        """Na composição livre, arrastar passa a andar com os limites do painel ``id_`` (``""``: sai)."""
        if id_ != self.modo_dos_dados:
            self.modo_dos_dados = id_
            self.mao.escolher([])
            self.mudar_o_cursor()
            self.atualizar()

    def editar_o_texto(self, id_: str, novo: bool = False) -> None:
        self.edicaoPedida.emit(id_, novo)

    def mouseMoveEvent(self, evento) -> None:
        ponto, mods = evento.position(), evento.modifiers()
        if self.mao.gesto is not None:
            self.mao.mexer(ponto, mods)
            return
        if self._lupa is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            self._lupa = (self._lupa[0], self._lupa[1], ponto)
            self.update()
            return
        if self._painel is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            if self._painel_em is not None or (ponto - self._painel[1]).manhattanLength() >= ARRASTO_MINIMO:
                self._painel_em = ponto
                self.setCursor(
                    Qt.CursorShape.SizeFDiagCursor if self._painel[2] == "esticar" else Qt.CursorShape.ClosedHandCursor
                )
                self.update()
            return
        if self._arrasto is not None and evento.buttons() & Qt.MouseButton.LeftButton:
            self._levar_o_elemento(self._arrasto, ponto, mods)
            return
        self._passou(ponto)
        super().mouseMoveEvent(evento)

    def _levar_o_elemento(self, a: _Arrasto, ponto: QPointF, mods) -> None:
        """Quanto o elemento arrastado andou, nas direções em que ele anda e com as guias."""
        d = ponto - a.origem
        if not a.andou and d.manhattanLength() < ARRASTO_MINIMO:
            return
        e = a.elemento
        if e.tipo == "eixo" and e.eixo is not None:
            if not (e.eixo.arrasta_x or e.eixo.arrasta_y):
                return
            no_x, no_y = (
                a.clicado.tipo != "numeros_y",
                a.clicado.tipo != "numeros_x",
            )  # nos números, só o eixo deles
            d = QPointF(d.x() if e.eixo.arrasta_x and no_x else 0.0, d.y() if e.eixo.arrasta_y and no_y else 0.0)
        elif e.tipo in ("divisao_linha", "fundo"):
            d = QPointF(0.0, d.y())
        elif e.tipo == "divisao_coluna":
            d = QPointF(d.x(), 0.0)
        a.guias = ([], [])
        if e.tipo in MOVEIS and a.modo == "mover" and not mods & Qt.KeyboardModifier.AltModifier:
            d, a.guias = self.grudar(e, d)
        a.andou, a.delta = True, d
        self.update()

    def _passou(self, ponto: QPointF) -> None:
        """O mouse sem botão: o que está embaixo dele e o cursor."""
        item = self.mao.item_em(ponto) if self.mao.ferramenta is None else ""
        e = self.elemento_em(ponto.x(), ponto.y())
        if self._da_mao(ponto, e) is None or (item and item not in self.caixas):
            e = None
        elif item:
            item = ""
        if (e, item) != (self.sobre, self.mao.sobre):
            self.sobre, self.mao.sobre = e, item
            self.atualizar()
        self.mudar_o_cursor(ponto)

    def mudar_o_cursor(self, ponto: QPointF | None = None) -> None:
        ponto = ponto if ponto is not None else QPointF(self.mapFromGlobal(QCursor.pos()))
        alca = self.mao.alca_em(ponto) if self.mao.ferramenta is None else None
        if self.mao.ferramenta is not None:
            cursor = Qt.CursorShape.CrossCursor
        elif alca is not None:
            cursor = self._cursor_da_alca(alca)
        elif self.mao.sobre:
            cursor = Qt.CursorShape.SizeAllCursor
        else:
            cursor = self._cursor(self.sobre, ponto)
        for w in (self, self.suporte):
            if w is not None and w.cursor().shape() != cursor:
                w.setCursor(cursor)

    def _cursor_da_alca(self, alca: Alca) -> Qt.CursorShape:
        if not isinstance(alca.dado, tuple):
            return Qt.CursorShape.PointingHandCursor if alca.tipo == "giro" else Qt.CursorShape.CrossCursor
        q = self.mao.caixa_da_selecao()
        graus = math.degrees(math.atan2(-alca.dado[1], alca.dado[0])) + (q.giro if q is not None else 0.0)
        return CURSORES[round(graus / 45.0) % 4]

    def _cursor(self, e: Elemento | None, ponto: QPointF) -> Qt.CursorShape:
        if e is None:
            return Qt.CursorShape.ArrowCursor if self.prancheta else Qt.CursorShape.PointingHandCursor
        if e.tipo in ("divisao_linha", "fundo"):
            return Qt.CursorShape.SizeVerCursor
        if e.tipo == "divisao_coluna":
            return Qt.CursorShape.SizeHorCursor
        if self._no_canto_do_inset(e, ponto):
            return Qt.CursorShape.SizeFDiagCursor
        if e.tipo in ("curva", "numeros_x", "numeros_y"):
            return Qt.CursorShape.PointingHandCursor
        if e.tipo == "eixo":
            arrasta = e.eixo is not None and (e.eixo.arrasta_x or e.eixo.arrasta_y)
            return Qt.CursorShape.OpenHandCursor if arrasta else Qt.CursorShape.PointingHandCursor
        if e.tipo == "entrada":
            return Qt.CursorShape.IBeamCursor
        return Qt.CursorShape.SizeAllCursor

    def leaveEvent(self, evento) -> None:
        if self.sobre is not None or self.mao.sobre:
            self.sobre, self.mao.sobre = None, ""
            self.atualizar()
        super().leaveEvent(evento)

    def mouseReleaseEvent(self, evento) -> None:
        if self.mao.gesto is not None:
            if evento.button() == Qt.MouseButton.LeftButton:
                self.mao.soltar(evento.position(), evento.modifiers())
                self.mudar_o_cursor(evento.position())
            return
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
            if solto is not None and evento.button() == Qt.MouseButton.LeftButton:
                self.painelSolto.emit(id_, *self._fracao(solto), modo)
            return
        a, self._arrasto = self._arrasto, None
        if a is not None and evento.button() == Qt.MouseButton.LeftButton:
            if not a.andou:
                self.escolher_elemento(a.clicado)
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
        if self.mao.fechar_os_pontos():
            return
        e = self.elemento_em(ponto.x(), ponto.y())
        item = self.mao.item_em(ponto)
        if item and self._da_mao(ponto, e) is None or (item and item not in self.caixas):
            self._duplo_clique_no_item(item)
            return
        if e is not None and e.editavel:
            self._arrasto = None
            self.elemento = e
            self.editar(e)
            return
        if e is not None and e.tipo in DO_PAINEL and e.eixo is not None:
            self._arrasto = None
            self.automaticoPedido.emit(self._corpo(e))
            return
        super().mouseDoubleClickEvent(evento)

    def _duplo_clique_no_item(self, id_: str) -> None:
        """Num texto, edita; num painel, entra nos dados; num item de um grupo, escolhe só ele."""
        self.mao.gesto = None
        item = self._figura.item(id_) if self._figura is not None else None
        if id_ in self.caixas:
            self.entrar_nos_dados(id_)
        elif isinstance(item, Objeto) and item.tipo in (*DE_TEXTO, "qr"):
            self.mao.escolher([id_])
            self.editar_o_texto(id_)
        else:
            self.mao.escolher([id_])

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
        item = self.mao.item_em(ponto)
        if item and (item not in self.caixas or self._da_mao(ponto, e) is None):
            if item not in self.selecao:
                self.mao.escolher(self.mao.do_grupo(item))
            if item not in self.caixas:
                self.menuDosItensPedido.emit(evento.globalPos())
                evento.accept()
                return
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
        dados = evento.mimeData()
        if vista_dos_dados(dados) is not None:
            evento.acceptProposedAction()
            self._vista_em = evento.position()
            self.update()
        elif objeto_dos_dados(dados) is not None or imagens_dos_dados(dados):
            evento.acceptProposedAction()
        else:
            super().dragEnterEvent(evento)

    def dragMoveEvent(self, evento) -> None:
        if vista_dos_dados(evento.mimeData()) is not None:
            evento.acceptProposedAction()
            self._vista_em = evento.position()
            self.update()
        elif objeto_dos_dados(evento.mimeData()) is not None or imagens_dos_dados(evento.mimeData()):
            evento.acceptProposedAction()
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
        forma, imagens = objeto_dos_dados(evento.mimeData()), imagens_dos_dados(evento.mimeData())
        if vista is None and forma is None and not imagens:
            super().dropEvent(evento)
            return
        evento.acceptProposedAction()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if vista is None:
            onde = self.mao.mm(evento.position())
            if forma is not None:
                self.formaSolta.emit(forma, onde)
            else:
                self.imagensSoltas.emit(imagens, onde)
            return
        self.vistaSolta.emit(vista, *self._fracao(evento.position()))

    # ------------------------------------------------------------------ escolher, o teclado e editar

    def escolher_elemento(self, e: Elemento | None) -> None:
        self.elemento = e
        if e is not None and e.painel:
            self.clicado.emit(e.painel)
        self.elementoEscolhido.emit(e)
        self.update()

    def _percorriveis(self) -> list[Elemento | str]:
        """O que o Tab percorre, de cima para baixo e da esquerda para a direita: os elementos e os itens da mão."""
        onde: list[tuple[tuple, Elemento | str]] = [
            ((e.caixa[1] * self._fator() // 40, e.caixa[0] * self._fator(), TIPOS.index(e.tipo)), e)
            for e in self.elementos
            if e.tipo not in (*LINHAS, "curva", "numeros_x", "numeros_y") and not (self.prancheta and e.tipo == "eixo")
        ]
        figura = self._figura
        for id_, q in self.quadros(figura).items() if figura is not None else ():
            item = figura.item(id_) if figura is not None else None
            if item is None or item.oculto or item.travado or (isinstance(item, Painel) and not self.prancheta):
                continue
            onde.append(((q.y * self.por_mm // 40, q.x * self.por_mm, -1), id_))
        return [e for _onde, e in sorted(onde, key=lambda o: o[0])]

    def focusNextPrevChild(self, proximo: bool) -> bool:
        if self.editor is not None and isValid(self.editor):
            return super().focusNextPrevChild(proximo)
        lista = self._percorriveis()
        if not lista:
            return super().focusNextPrevChild(proximo)
        atual = self.selecao[0] if self.selecao else self.elemento
        k = lista.index(atual) if atual in lista else (-1 if proximo else len(lista))
        k += 1 if proximo else -1
        if not 0 <= k < len(lista):
            self.mao.escolher([])
            self.escolher_elemento(None)
            return super().focusNextPrevChild(proximo)
        agora = lista[k]
        if isinstance(agora, str):
            if self.elemento is not None:
                self.escolher_elemento(None)
            self.mao.escolher([agora])
        else:
            self.mao.escolher([])
            self.escolher_elemento(agora)
        return True

    def _desistir(self) -> bool:
        """O Esc: larga o gesto, sai dos dados ou solta o elemento, um de cada vez."""
        if self.mao.desistir():
            return True
        if self.modo_dos_dados:
            self.entrar_nos_dados("")
        elif self.elemento is not None:
            self.escolher_elemento(None)
        else:
            return False
        return True

    def keyPressEvent(self, evento) -> None:
        e, tecla = self.elemento, evento.key()
        if tecla == Qt.Key.Key_Escape and self._desistir():
            return
        if tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2):
            if self.mao.fechar_os_pontos():
                return
            if len(self.selecao) == 1 and self.selecao[0] not in self.caixas:
                self._duplo_clique_no_item(self.selecao[0])
                return
        if self.mao.setas(tecla, evento.modifiers()):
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
