"""A camada das anotações de uma caixa (a F5.8 refeita: o gráfico como caderno): **um item só** por caixa, que
desenha todas as anotações dela, as escolhe, as move, estica e gira pelas alças, e onde as ferramentas da barra de
anotação criam as novas (as formas, os textos e o desenho à mão livre, do mouse ou da mesa digitalizadora).

**Por que um item só:** cada anotação como itens do PyQtGraph (o ``TextItem``, o ``ArrowItem``...) custava vários
itens na cena, e a cena do Qt refaz o índice e a ordem deles a cada quadro do zoom. Aqui, a cada pintura, as
coordenadas das anotações vão para pixels da tela no NumPy (como no ``TracoLOD``) e o QPainter desenha sem a
transformação da vista: as espessuras e os textos ficam do mesmo tamanho em qualquer zoom, e nada pinta um bloco
cheio na escala enorme do tempo bem de perto. O retângulo do item é o da vista (o dos dados, bem de perto, passava
de 2³¹ pixels: ver ``traco_lod.py``).

**Os gestos** (a camada fica por cima dos traços e dos cursores; o que ela não quer passa para a caixa):

* com a ferramenta **Selecionar** (a de sempre), o clique numa anotação a escolhe (Shift: soma ou tira da escolha)
  e o arrasto a move; as alças da escolhida mudam a forma (as pontas da seta, da linha e da cota; as bordas da
  região; os cantos e os lados do retângulo, da elipse e do desenho, que se esticam; o canto do texto, que muda o
  tamanho da fonte); o duplo clique muda o texto. Fora das anotações, nada muda: a caixa anda no tempo, os cursores
  se arrastam e o clique escolhe o traço;
* com uma ferramenta de **forma**, o arrasto desenha a forma de um ponto ao outro (o clique sem arrastar a põe com
  um tamanho padrão); o texto, o marcador e o nível vão no clique;
* com a **caneta** ou o **marca-texto**, o arrasto desenha à mão livre; da mesa digitalizadora, a pressão afina e
  engrossa a linha (:class:`Mesa`), e a ponta de borracha da caneta apaga;
* com a **borracha**, o arrasto apaga os desenhos que ela toca.

Cada gesto é um passo de desfazer, dado ao terminar: quem segura a pilha é o dono (``areas/analise/anotacoes.py``).
"""

from __future__ import annotations

import contextlib
import functools
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pyqtgraph as pg
from pyqtgraph import functions as fn
from PySide6.QtCore import QEvent, QLineF, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPolygonF, QTransform

from ..dados.anotacoes import COTAS, FORMAS, GIRAM, Anotacao
from ..dados.encaixe import Encaixe, deslocar, encaixar
from ..tema.aplicar import aparencia
from ..tema.fontes import fonte_da_interface
from ..tema.tokens import TAMANHOS
from . import angulo as ang
from . import pontos_do_desenho as pd
from .ajustes_do_ima import ajustes
from .guias import pintar_o_alinhamento

Z_DA_CAMADA = 30  # por cima dos traços (0 e 10) e dos cursores (20)
PERTO_PX = 7.0  # o clique a até isto de uma linha é nela
LADO_DA_ALCA = 9.0
GRUDE_DAS_GUIAS_PX = 6.0  # a que distância um desenho que se move se alinha com outro
MINIMO_DO_ARRASTO_PX = 5.0  # um arrasto menor que isto, com uma ferramenta de forma, é um clique
PASSO_DO_DESENHO_PX = 1.5  # o desenho guarda um ponto a cada isto da tela
RAIO_DA_BORRACHA_PX = 9.0
SO_NO_TEMPO = ("regiao",) + COTAS  # o ímã destes só olha o x: a altura deles é a do mouse
TAMANHO_PADRAO_PX = (110.0, 70.0)  # a forma posta com um clique (a seta e a linha: na diagonal)
FONTE_PADRAO_PX = TAMANHOS["corpo"]
_PONTO_POR_PIXEL = 4.0 / 3.0  # a fonte em pt na tela (96 dpi)

FERRAMENTAS_DE_FORMA = ("texto", "seta", "linha", "regiao", "cota", "retangulo", "elipse", "nivel", "marcador")
FERRAMENTAS_DE_DESENHO = ("caneta", "marca_texto")
FERRAMENTAS = ("selecionar",) + FERRAMENTAS_DE_FORMA + FERRAMENTAS_DE_DESENHO + ("borracha",)
NO_CLIQUE = ("texto", "marcador", "nivel")

_TRACOS_DO_QT = {
    "solido": Qt.PenStyle.SolidLine,
    "tracejado": Qt.PenStyle.DashLine,
    "pontilhado": Qt.PenStyle.DotLine,
    "traco_ponto": Qt.PenStyle.DashDotLine,
}
ESPESSURA_DO_TIPO = {
    "texto": 1.5,
    "seta": 1.6,
    "linha": 1.6,
    "regiao": 1.0,
    "cota": 1.3,
    "medida": 1.3,
    "retangulo": 1.6,
    "elipse": 1.6,
    "nivel": 1.4,
    "marcador": 2.0,
    "desenho": 2.4,
}
"""A espessura (px) de cada tipo quando a da anotação é 0."""

CURSORES_DAS_ALCAS = {
    "p0": Qt.CursorShape.CrossCursor,
    "p1": Qt.CursorShape.CrossCursor,
    "x0": Qt.CursorShape.SizeHorCursor,
    "x1": Qt.CursorShape.SizeHorCursor,
    "e": Qt.CursorShape.SizeHorCursor,
    "d": Qt.CursorShape.SizeHorCursor,
    "c": Qt.CursorShape.SizeVerCursor,
    "b": Qt.CursorShape.SizeVerCursor,
    "ce": Qt.CursorShape.SizeFDiagCursor,
    "bd": Qt.CursorShape.SizeFDiagCursor,
    "cd": Qt.CursorShape.SizeBDiagCursor,
    "be": Qt.CursorShape.SizeBDiagCursor,
    "fonte": Qt.CursorShape.SizeFDiagCursor,
    "nivel": Qt.CursorShape.SizeAllCursor,
    "giro": Qt.CursorShape.PointingHandCursor,
}
ALTURA_DA_ALCA_DO_GIRO = 24.0  # acima do meio da borda de cima, em pixels


def espessura(a: Anotacao) -> float:
    return a.espessura or ESPESSURA_DO_TIPO[a.tipo]


def tamanho_da_fonte_px(a: Anotacao) -> float:
    return a.fonte * _PONTO_POR_PIXEL if a.fonte else float(FONTE_PADRAO_PX)


_FONTES: dict[tuple, QFont] = {}


def fonte_da_anotacao(a: Anotacao) -> QFont:
    chave = (round(tamanho_da_fonte_px(a), 2), a.negrito, a.italico)
    fonte = _FONTES.get(chave)
    if fonte is None:
        if len(_FONTES) > 64:
            _FONTES.clear()
        fonte = fonte_da_interface(max(1, round(chave[0])))
        fonte.setBold(a.negrito)
        fonte.setItalic(a.italico)
        _FONTES[chave] = fonte
    return fonte


# ---------------------------------------------------------------------- a mesa digitalizadora


class Mesa(QObject):
    """A pressão da caneta da mesa digitalizadora, para a camada que recebe o mouse que o Qt sintetiza dela. Um filtro
    nos ``viewport`` dos gráficos (:meth:`ouvir`): o evento da mesa segue sem ser aceito, e o Qt o entrega de novo
    como mouse; a camada lê aqui a pressão (``None``: o mouse, sem mesa há :data:`VALIDADE_S`) e se a ponta é a de
    borracha."""

    VALIDADE_S = 0.25
    _TIPOS = (QEvent.Type.TabletPress, QEvent.Type.TabletMove, QEvent.Type.TabletRelease)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._pressao = 1.0
        self._quando = 0.0
        self.borracha = False

    def ouvir(self, widget) -> None:
        widget.installEventFilter(self)

    def eventFilter(self, _objeto, evento) -> bool:
        if evento.type() in self._TIPOS:
            self._pressao = float(evento.pressure())
            self._quando = time.monotonic()
            try:
                from PySide6.QtGui import QPointingDevice

                self.borracha = evento.pointerType() == QPointingDevice.PointerType.Eraser
            except (AttributeError, ImportError):  # pragma: no cover - Qt sem o tipo
                self.borracha = False
        return False

    def pressao(self) -> float | None:
        """A pressão da última leitura da mesa (de 0 a 1), ou ``None`` com o mouse."""
        return self._pressao if time.monotonic() - self._quando < self.VALIDADE_S else None

    def com_borracha(self) -> bool:
        return self.borracha and self.pressao() is not None


_mesa: Mesa | None = None


def mesa() -> Mesa:
    """A mesa do aplicativo (uma só: a pressão é a da caneta, onde quer que ela esteja)."""
    global _mesa
    if _mesa is None:
        _mesa = Mesa()
    return _mesa


# ---------------------------------------------------------------------- a geometria na tela


def _mapear(t: QTransform, xs, ys) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    return xs * t.m11() + ys * t.m21() + t.dx(), xs * t.m12() + ys * t.m22() + t.dy()


def _poligono(x: np.ndarray, y: np.ndarray) -> QPolygonF:
    if not len(x):
        return QPolygonF()
    poligono = fn.create_qpolygonf(len(x))
    pontos = fn.ndarray_from_qpolygonf(poligono)
    pontos[:, 0] = x
    pontos[:, 1] = y
    return poligono


def distancia_a_segmentos(px: float, py: float, xs: np.ndarray, ys: np.ndarray) -> float:
    """A menor distância do ponto à linha que passa por ``(xs, ys)``, em pixels (no NumPy)."""
    if len(xs) == 0:
        return math.inf
    if len(xs) == 1:
        return math.hypot(px - xs[0], py - ys[0])
    ax, ay, bx, by = xs[:-1], ys[:-1], xs[1:], ys[1:]
    dx, dy = bx - ax, by - ay
    comprimento2 = dx * dx + dy * dy
    with np.errstate(invalid="ignore", divide="ignore"):
        u = np.where(comprimento2 > 0, ((px - ax) * dx + (py - ay) * dy) / comprimento2, 0.0)
    u = np.clip(u, 0.0, 1.0)
    cx, cy = ax + u * dx, ay + u * dy
    return float(np.sqrt(np.min((px - cx) ** 2 + (py - cy) ** 2)))


@dataclass
class Geometria:
    """Uma anotação em pixels da tela: os pontos de referência, o retângulo do texto, o caminho do contorno (para o
    clique), o retângulo que ela ocupa e as alças."""

    p0: QPointF
    p1: QPointF | None = None
    texto: str = ""
    retangulo_do_texto: QRectF | None = None
    linha_x: np.ndarray | None = None  # a linha para o clique (seta, linha, cota, desenho, contornos)
    linha_y: np.ndarray | None = None
    area: QRectF | None = None  # o que conta como dentro (as formas cheias, o texto)
    ocupa: QRectF = field(default_factory=QRectF)
    alcas: list[tuple[str, QPointF]] = field(default_factory=list)
    # O giro: o ``retangulo``, a ``area`` e o texto ficam sem ele, e quem pinta (ou procura o mouse) gira em volta do
    # ``centro``; as linhas, as alças e o ``ocupa`` já vêm girados.
    retangulo: QRectF = field(default_factory=QRectF)
    centro: QPointF = field(default_factory=QPointF)
    giro: float = 0.0

    def sem_o_giro(self, ponto: QPointF) -> QPointF:
        """O ponto da tela no sistema da anotação antes do giro."""
        return QPointF(*ang.girar(ponto.x(), ponto.y(), self.centro.x(), self.centro.y(), -self.giro))

    def com_o_giro(self, ponto: QPointF) -> QPointF:
        return QPointF(*ang.girar(ponto.x(), ponto.y(), self.centro.x(), self.centro.y(), self.giro))


def _retangulo_do_texto(texto: str, fonte: QFont, ancora: QPointF, onde: str, folga: float = 0.0) -> QRectF:
    """O retângulo do texto (várias linhas) ancorado: ``onde`` = "be" (o canto de baixo, à esquerda, no ponto), "m"
    (o meio), "c" (em cima do ponto, centrado), "ce" (o canto de cima, à esquerda) ou "d" (à direita, no meio)."""
    medida = QFontMetricsF(fonte).boundingRect(QRectF(0, 0, 4000, 4000), int(Qt.AlignmentFlag.AlignLeft), texto)
    w, h = medida.width() + 2 * folga, medida.height() + 2 * folga
    x, y = ancora.x(), ancora.y()
    if onde == "be":
        return QRectF(x, y - h, w, h)
    if onde == "m":
        return QRectF(x - w / 2, y - h / 2, w, h)
    if onde == "c":
        return QRectF(x - w / 2, y - h - 3, w, h)
    if onde == "ce":
        return QRectF(x, y, w, h)
    return QRectF(x + 8, y - h / 2, w, h)


def _caixa_das_alcas(r: QRectF) -> list[tuple[str, QPointF]]:
    cx, cy = r.center().x(), r.center().y()
    return [
        ("ce", r.topLeft()),
        ("c", QPointF(cx, r.top())),
        ("cd", r.topRight()),
        ("d", QPointF(r.right(), cy)),
        ("bd", r.bottomRight()),
        ("b", QPointF(cx, r.bottom())),
        ("be", r.bottomLeft()),
        ("e", QPointF(r.left(), cy)),
    ]


def _girada(a: Anotacao, g: Geometria) -> Geometria:
    """A geometria com o giro da anotação e a alça dele."""
    g.giro = a.giro
    g.centro = QPointF(g.p0) if a.tipo in ("texto", "marcador") else g.retangulo.center()
    if a.tipo != "marcador":
        g.alcas = [*g.alcas, ("giro", QPointF(g.retangulo.center().x(), g.retangulo.top() - ALTURA_DA_ALCA_DO_GIRO))]
    if not g.giro:
        return g
    cx, cy = g.centro.x(), g.centro.y()
    if g.linha_x is not None and g.linha_y is not None:
        g.linha_x, g.linha_y = ang.girar(g.linha_x, g.linha_y, cx, cy, g.giro)
    g.alcas = [(nome, g.com_o_giro(p)) for nome, p in g.alcas]
    g.ocupa = QPolygonF(
        [g.com_o_giro(p) for p in (g.ocupa.topLeft(), g.ocupa.topRight(), g.ocupa.bottomRight(), g.ocupa.bottomLeft())]
    ).boundingRect()
    return g


def geometria(a: Anotacao, t: QTransform, para_eixo: Callable, tela: QRectF, texto: str) -> Geometria:
    """A anotação ``a`` em pixels (:func:`_sem_giro`), com o giro dela."""
    g = _sem_giro(a, t, para_eixo, tela, texto)
    return _girada(a, g) if a.tipo in GIRAM else g


def _com_a_ponta_em(a: Anotacao, alca: str, x: float, y: float) -> Anotacao | None:
    """A anotação com a ponta, a borda da região ou o nível da ``alca`` em ``(x, y)``, nos dados."""
    if alca in ("p0", "nivel"):
        return a.com(x0=x, y0=y)
    if alca == "p1":
        return a.com(x1=x, y0=y) if a.tipo in COTAS else a.com(x1=x, y1=y)
    outra = a.x1 if alca == "x0" else a.x0
    if outra is None or x == outra:
        return None
    return a.com(x0=min(x, outra), x1=max(x, outra))


def _sem_giro(a: Anotacao, t: QTransform, para_eixo: Callable, tela: QRectF, texto: str) -> Geometria:
    """A anotação ``a`` em pixels: ``t`` leva as coordenadas do eixo à tela, ``para_eixo`` leva o x dos dados ao eixo
    (vetorial), ``tela`` é o retângulo da caixa na tela e ``texto`` o que a anotação escreve (o da cota e o do nível
    já feitos)."""
    fonte = fonte_da_anotacao(a)
    folga = 4.0 if a.caixa else 0.0
    if a.tipo == "desenho":
        pontos = np.asarray(a.pontos, dtype=float)
        xs, ys = _mapear(t, para_eixo(pontos[:, 0]), pontos[:, 1])
        ocupa = QRectF(QPointF(xs.min(), ys.min()), QPointF(xs.max(), ys.max()))
        g = Geometria(QPointF(xs[0], ys[0]), linha_x=xs, linha_y=ys, ocupa=ocupa)
        g.alcas = _caixa_das_alcas(ocupa.adjusted(-3, -3, 3, 3))
        return g
    x = para_eixo(np.array([a.x0] + ([a.x1] if a.x1 is not None else [])))
    y = np.array([a.y0] + ([a.y1 if a.y1 is not None else a.y0] if a.x1 is not None else []))
    xs, ys = _mapear(t, x, y)
    p0 = QPointF(xs[0], ys[0])
    p1 = QPointF(xs[1], ys[1]) if len(xs) > 1 else None
    g = Geometria(p0, p1, texto=texto)
    if p1 is None:
        p1 = p0  # só os tipos de um ponto (o texto, o marcador, o nível), que não o usam
    if a.tipo == "texto":
        r = _retangulo_do_texto(texto, fonte, p0, "be", folga)
        g.retangulo_do_texto = g.area = r
        g.ocupa, g.retangulo = QRectF(r), QRectF(r)
        g.alcas = [("fonte", r.topRight())]
    elif a.tipo in ("seta", "linha"):
        g.linha_x, g.linha_y = np.array([p1.x(), p0.x()]), np.array([p1.y(), p0.y()])
        g.ocupa = QRectF(p0, p1).normalized()
        if texto:
            centro = p1 if a.tipo == "seta" else QPointF((p0.x() + p1.x()) / 2, (p0.y() + p1.y()) / 2)
            g.retangulo_do_texto = _retangulo_do_texto(texto, fonte, centro, "m" if a.tipo == "seta" else "c", folga)
            g.ocupa = g.ocupa.united(g.retangulo_do_texto)
        g.alcas = [("p0", p0), ("p1", p1)]
    elif a.tipo == "regiao":
        r = QRectF(QPointF(min(p0.x(), p1.x()), tela.top()), QPointF(max(p0.x(), p1.x()), tela.bottom()))
        g.ocupa = r
        g.linha_x = np.array([r.left(), r.left(), np.nan, r.right(), r.right()])
        g.linha_y = np.array([r.top(), r.bottom(), np.nan, r.top(), r.bottom()])
        if texto:
            g.retangulo_do_texto = _retangulo_do_texto(texto, fonte, QPointF(r.left() + 4, r.top() + 4), "ce", folga)
        meio = r.center().y()
        g.alcas = [("x0", QPointF(r.left(), meio)), ("x1", QPointF(r.right(), meio))]
    elif a.tipo in COTAS:
        g.linha_x, g.linha_y = np.array([p0.x(), p1.x()]), np.array([p0.y(), p0.y()])
        g.retangulo_do_texto = _retangulo_do_texto(texto, fonte, QPointF((p0.x() + p1.x()) / 2, p0.y()), "c", folga)
        g.ocupa = QRectF(QPointF(min(p0.x(), p1.x()), p0.y() - 7), QPointF(max(p0.x(), p1.x()), p0.y() + 7))
        g.ocupa = g.ocupa.united(g.retangulo_do_texto)
        g.alcas = [("p0", p0), ("p1", QPointF(p1.x(), p0.y()))]
    elif a.tipo in FORMAS:
        r = QRectF(p0, p1).normalized()
        g.ocupa, g.retangulo = QRectF(r), QRectF(r)
        if a.tipo == "retangulo":
            g.linha_x = np.array([r.left(), r.right(), r.right(), r.left(), r.left()])
            g.linha_y = np.array([r.top(), r.top(), r.bottom(), r.bottom(), r.top()])
        else:
            angulos = np.linspace(0, 2 * np.pi, 65)
            g.linha_x = r.center().x() + r.width() / 2 * np.cos(angulos)
            g.linha_y = r.center().y() + r.height() / 2 * np.sin(angulos)
        if a.preenchimento:
            g.area = r
        if texto:
            g.retangulo_do_texto = _retangulo_do_texto(texto, fonte, r.center(), "m", folga)
        g.alcas = _caixa_das_alcas(r)
    elif a.tipo == "nivel":
        g.linha_x = np.array([tela.left(), tela.right()])
        g.linha_y = np.array([p0.y(), p0.y()])
        g.ocupa = QRectF(QPointF(tela.left(), p0.y() - 3), QPointF(tela.right(), p0.y() + 3))
        if texto:
            g.retangulo_do_texto = _retangulo_do_texto(texto, fonte, QPointF(p0.x() + 4, p0.y() - 2), "be", folga)
            g.ocupa = g.ocupa.united(g.retangulo_do_texto)
        g.alcas = [("nivel", p0)]
    else:  # o marcador
        raio = 4.0 + espessura(a)
        g.area = QRectF(p0.x() - raio, p0.y() - raio, 2 * raio, 2 * raio)
        g.ocupa, g.retangulo = QRectF(g.area), QRectF(g.area)
        if texto:
            g.retangulo_do_texto = _retangulo_do_texto(texto, fonte, QPointF(p0.x() + raio - 4, p0.y()), "d", folga)
            g.ocupa = g.ocupa.united(g.retangulo_do_texto)
    return g


def forma_da(a: Anotacao, g: Geometria) -> pd.Forma | None:
    """Os pontos notáveis do desenho, para o ímã (``None``: ele não tem, como um texto vazio)."""
    if a.tipo == "elipse":
        r = g.retangulo
        return pd.de_elipse(pd.Elipse(g.centro.x(), g.centro.y(), r.width() / 2, r.height() / 2, g.giro))
    if g.linha_x is None or g.linha_y is None:
        return pd.de_ponto(g.p0.x(), g.p0.y(), "centro" if a.tipo == "marcador" else "ponta")
    if a.tipo == "retangulo":
        return pd.de_retangulo(g.linha_x[:4], g.linha_y[:4])
    if a.tipo == "nivel":
        return pd.Forma(pd.de_linha(g.linha_x, g.linha_y).segmentos)
    if a.tipo == "regiao":  # as bordas: uma ponta só no x (vale para um cursor ou outra região)
        bordas = np.array([[g.ocupa.left(), np.nan], [g.ocupa.right(), np.nan]])
        return pd.Forma(pd.de_linha(g.linha_x, g.linha_y).segmentos, {"ponta": bordas})
    forma = pd.de_linha(g.linha_x, g.linha_y, com_meios=a.tipo != "desenho")
    if a.tipo == "desenho":  # as pontas da linha à mão, e não cada ponto dela
        forma.pontos["ponta"] = forma.pontos["ponta"][[0, -1]]
    return forma


def distancia(a: Anotacao, g: Geometria, ponto: QPointF, escolhida: bool) -> float:
    """Quantos pixels separam o ponto da anotação (0 dentro dela). Uma forma vazia só conta no contorno, e a região
    nas bordas e no texto (dentro dela, só quando já está escolhida: o arrasto no meio dela continua andando no
    tempo)."""
    sem_giro = g.sem_o_giro(ponto) if g.giro else ponto
    if g.retangulo_do_texto is not None and g.retangulo_do_texto.adjusted(-3, -3, 3, 3).contains(sem_giro):
        return 0.0
    if g.area is not None and g.area.contains(sem_giro):
        return 0.0
    dentro = g.retangulo if a.tipo in FORMAS else g.ocupa
    if escolhida and a.tipo in ("regiao",) + FORMAS and dentro.contains(sem_giro):
        return 0.0
    if a.tipo == "marcador":
        raio = g.area.width() / 2 if g.area is not None else 0.0
        return max(0.0, math.hypot(ponto.x() - g.p0.x(), ponto.y() - g.p0.y()) - raio)
    if g.linha_x is not None and g.linha_y is not None:
        xs, ys = g.linha_x, g.linha_y
        if np.isnan(xs).any():  # trechos separados (as bordas da região)
            partes = np.split(np.arange(len(xs)), np.flatnonzero(np.isnan(xs)))
            return min(
                distancia_a_segmentos(ponto.x(), ponto.y(), xs[i[~np.isnan(xs[i])]], ys[i[~np.isnan(xs[i])]])
                for i in partes
                if (~np.isnan(xs[i])).any()
            )
        d = distancia_a_segmentos(ponto.x(), ponto.y(), xs, ys)
        return max(0.0, d - espessura(a) / 2)
    return math.inf


def mover(a: Anotacao, dx_no_eixo: float, dy: float, para_eixo: Callable, do_eixo: Callable) -> Anotacao:
    """A anotação andada de ``dx_no_eixo`` no eixo x e de ``dy`` no y; com o x dos dados igual ao do eixo, é o
    :meth:`Anotacao.movida`; no espectro em log, cada x anda pela mesma razão."""
    if dx_no_eixo == 0.0 and dy == 0.0:
        return a

    def x(v):
        return do_eixo(para_eixo(np.asarray(v, dtype=float)) + dx_no_eixo)

    if a.tipo == "desenho":
        pontos = np.asarray(a.pontos, dtype=float)
        novos = np.column_stack([x(pontos[:, 0]), pontos[:, 1] + dy])
        return a.com(pontos=tuple(map(tuple, novos.tolist())))
    novos_x = x([a.x0] + ([a.x1] if a.x1 is not None else []))
    return a.com(
        x0=float(novos_x[0]),
        y0=a.y0 + dy,
        x1=float(novos_x[1]) if a.x1 is not None else None,
        y1=None if a.y1 is None else a.y1 + dy,
    )


# ---------------------------------------------------------------------- o desenho


@dataclass
class Cores:
    """As cores do tema que as anotações usam sem cor própria."""

    texto: str = "#e6e6e6"
    acento: str = "#4ea1ff"
    fundo: str = "#20242c"
    escolha: str = "#4ea1ff"
    marca_texto: str = "#facc15"


def _qcor(cor: str, alfa: float = 1.0) -> QColor:
    c = QColor(cor)
    c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


def _ponta(p: QPainter, ponta: QPointF, de: QPointF, tamanho: float, estilo: str, cor: QColor, w: float) -> QPointF:
    """A cabeça da seta em ``ponta`` (vindo de ``de``); devolve onde a linha deve parar (para não furar a cabeça)."""
    dx, dy = ponta.x() - de.x(), ponta.y() - de.y()
    comprimento = math.hypot(dx, dy)
    if comprimento < 1e-9 or estilo == "nenhuma":
        return ponta
    ux, uy = dx / comprimento, dy / comprimento
    if estilo == "circulo":
        raio = 2.5 + w
        p.setBrush(cor)
        p.drawEllipse(ponta, raio, raio)
        return ponta
    largura = tamanho * 0.42
    base = QPointF(ponta.x() - ux * tamanho, ponta.y() - uy * tamanho)
    a = QPointF(base.x() - uy * largura, base.y() + ux * largura)
    b = QPointF(base.x() + uy * largura, base.y() - ux * largura)
    if estilo == "aberta":
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF([a, ponta, b]))
        return ponta
    p.setBrush(cor)
    p.drawPolygon(QPolygonF([ponta, a, b]))
    return QPointF(ponta.x() - ux * tamanho * 0.7, ponta.y() - uy * tamanho * 0.7)


def _escrever(
    p: QPainter, a: Anotacao, r: QRectF, texto: str, cor: QColor, cores: Cores, alinhar=Qt.AlignmentFlag.AlignLeft
) -> None:
    if a.caixa:
        fundo = _qcor(a.preenchimento or cores.fundo, a.opacidade_do_fundo if a.preenchimento else 0.92)
        p.setPen(QPen(cor, 1.0))
        p.setBrush(fundo)
        p.drawRoundedRect(r, 4, 4)
        r = r.adjusted(4, 4, -4, -4)
    p.setFont(fonte_da_anotacao(a))
    p.setPen(cor)
    p.drawText(r, int(alinhar | Qt.AlignmentFlag.AlignVCenter), texto)


def _desenho_com_pressao(p: QPainter, xs, ys, pressoes, w: float, cor: QColor) -> None:
    """A linha à mão livre com a espessura de cada trecho pela pressão: os trechos em 6 grupos de espessura, cada
    grupo um caminho só (um ``drawPath`` por grupo, não um por trecho)."""
    pr = np.asarray(pressoes, dtype=float)
    media = (pr[:-1] + pr[1:]) / 2
    larguras = w * (0.25 + 1.5 * media)
    grupos = np.clip(np.round(larguras / max(w, 1e-6) * 3), 0, 6).astype(int)
    for grupo in np.unique(grupos):
        i = np.flatnonzero(grupos == grupo)
        x = np.empty(2 * len(i))
        y = np.empty(2 * len(i))
        x[0::2], x[1::2] = xs[i], xs[i + 1]
        y[0::2], y[1::2] = ys[i], ys[i + 1]
        caneta = QPen(
            cor, max(0.5, w * grupo / 3), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
        )
        p.setPen(caneta)
        p.drawPath(fn.arrayToQPath(x, y, connect="pairs", finiteCheck=False))


@dataclass(frozen=True)
class _Pincel:
    """O que todo tipo de anotação usa para se desenhar: o pintor já com a caneta dela."""

    p: QPainter
    a: Anotacao
    g: Geometria
    tela: QRectF
    cores: Cores
    cor: QColor
    largura: float
    caneta: QPen

    def texto(self, alinhar: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft) -> None:
        if self.g.retangulo_do_texto is not None:
            _escrever(self.p, self.a, self.g.retangulo_do_texto, self.g.texto, self.cor, self.cores, alinhar)


def _pintar_seta_ou_linha(x: _Pincel) -> None:
    p, a, g, cor, w = x.p, x.a, x.g, x.cor, x.largura
    p1 = g.p1 if g.p1 is not None else g.p0
    fim, comeco = g.p0, p1
    tamanho = 9.0 + 2.6 * w
    if a.tipo == "seta":
        p.setPen(QPen(cor, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.MiterJoin))
        fim = _ponta(p, g.p0, p1, tamanho, a.ponta, cor, w)
        if a.ponta == "dupla":
            comeco = _ponta(p, p1, g.p0, tamanho, "cheia", cor, w)
        p.setPen(x.caneta)
    p.drawLine(QLineF(comeco, fim))
    x.texto(Qt.AlignmentFlag.AlignHCenter)


def _pintar_regiao(x: _Pincel) -> None:
    p, a, r, cores = x.p, x.a, x.g.ocupa, x.cores
    p.fillRect(r, _qcor(a.preenchimento or a.cor or cores.acento, a.opacidade_do_fundo * 0.7))
    borda = QPen(_qcor(a.cor or cores.acento), x.largura, _TRACOS_DO_QT[a.traco])
    p.setPen(borda)
    p.drawLine(QLineF(r.left(), r.top(), r.left(), r.bottom()))
    p.drawLine(QLineF(r.right(), r.top(), r.right(), r.bottom()))
    x.texto()


def _pintar_cota(x: _Pincel) -> None:
    p, g, cor, w = x.p, x.g, x.cor, x.largura
    p1 = g.p1 if g.p1 is not None else g.p0
    y = g.p0.y()
    e, d = QPointF(min(g.p0.x(), p1.x()), y), QPointF(max(g.p0.x(), p1.x()), y)
    p.drawLine(QLineF(e.x(), y - 6, e.x(), y + 6))
    p.drawLine(QLineF(d.x(), y - 6, d.x(), y + 6))
    tamanho = 7.0 + 2.0 * w
    if d.x() - e.x() > 2.2 * tamanho:
        p.setPen(QPen(cor, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin))
        e2 = _ponta(p, e, d, tamanho, "cheia", cor, w)
        d2 = _ponta(p, d, e, tamanho, "cheia", cor, w)
        p.setPen(x.caneta)
        p.drawLine(QLineF(e2, d2))
    else:
        p.drawLine(QLineF(e, d))
    x.texto(Qt.AlignmentFlag.AlignHCenter)


def _pintar_forma(x: _Pincel) -> None:
    if x.a.preenchimento:
        x.p.setBrush(_qcor(x.a.preenchimento, x.a.opacidade_do_fundo))
    if x.a.tipo == "retangulo":
        x.p.drawRect(x.g.retangulo)
    else:
        x.p.drawEllipse(x.g.retangulo)
    x.texto(Qt.AlignmentFlag.AlignHCenter)


def _pintar_nivel(x: _Pincel) -> None:
    y = x.g.p0.y()
    x.p.drawLine(QLineF(x.tela.left(), y, x.tela.right(), y))
    x.texto()


def _pintar_marcador(x: _Pincel) -> None:
    if x.g.area is not None:
        _marcador(x.p, x.a, x.g.p0, x.g.area.width() / 2, x.cor, x.largura)
    x.texto()


def _pintar_desenho(x: _Pincel) -> None:
    p, a, w, xs, ys = x.p, x.a, x.largura, x.g.linha_x, x.g.linha_y
    if xs is None or ys is None:
        return
    if len(xs) == 1:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(x.cor)
        p.drawEllipse(x.g.p0, w / 2, w / 2)
    elif a.pressoes:
        _desenho_com_pressao(p, xs, ys, a.pressoes, w, x.cor)
    else:
        p.drawPolyline(_poligono(xs, ys))


_PINTAR: dict[str, Callable[[_Pincel], None]] = {
    "texto": _Pincel.texto,
    "seta": _pintar_seta_ou_linha,
    "linha": _pintar_seta_ou_linha,
    "regiao": _pintar_regiao,
    **dict.fromkeys(COTAS, _pintar_cota),
    **dict.fromkeys(FORMAS, _pintar_forma),
    "nivel": _pintar_nivel,
    "marcador": _pintar_marcador,
    "desenho": _pintar_desenho,
}


def pintar(p: QPainter, a: Anotacao, g: Geometria, tela: QRectF, cores: Cores) -> None:
    """Desenha a anotação (já em pixels: ``g``) no pintor sem transformação."""
    w = espessura(a)
    cor = _qcor(
        a.cor or (cores.marca_texto if a.tipo == "desenho" and a.espessura >= 10 and not a.cor else cores.texto), 1.0
    )
    p.setOpacity(a.opacidade)
    caneta = QPen(cor, w, _TRACOS_DO_QT[a.traco], Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(caneta)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if g.giro:
        p.save()
        p.translate(g.centro)
        p.rotate(-g.giro)
        p.translate(-g.centro)
    _PINTAR[a.tipo](_Pincel(p, a, g, tela, cores, cor, w, caneta))
    if g.giro:
        p.restore()
    p.setOpacity(1.0)


def _marcador(p: QPainter, a: Anotacao, c: QPointF, raio: float, cor: QColor, w: float) -> None:
    p.setPen(QPen(cor, max(1.2, w * 0.6), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    cheio = _qcor(a.preenchimento or (a.cor or cor.name()), a.opacidade_do_fundo if a.preenchimento else 1.0)
    x, y, r = c.x(), c.y(), raio
    if a.forma in ("x", "mais"):
        if a.forma == "x":
            p.drawLine(QLineF(x - r, y - r, x + r, y + r))
            p.drawLine(QLineF(x - r, y + r, x + r, y - r))
        else:
            p.drawLine(QLineF(x - r, y, x + r, y))
            p.drawLine(QLineF(x, y - r, x, y + r))
        return
    p.setBrush(cheio)
    if a.forma == "circulo":
        p.drawEllipse(c, r, r)
    elif a.forma == "quadrado":
        p.drawRect(QRectF(x - r * 0.85, y - r * 0.85, 1.7 * r, 1.7 * r))
    elif a.forma == "losango":
        p.drawPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r, y), QPointF(x, y + r), QPointF(x - r, y)]))
    elif a.forma == "triangulo":
        p.drawPolygon(
            QPolygonF([QPointF(x, y - r), QPointF(x + r * 0.95, y + r * 0.7), QPointF(x - r * 0.95, y + r * 0.7)])
        )
    else:  # a estrela
        pontos = []
        for k in range(10):
            raio = r if k % 2 == 0 else r * 0.45
            angulo = -math.pi / 2 + k * math.pi / 5
            pontos.append(QPointF(x + raio * math.cos(angulo), y + raio * math.sin(angulo)))
        p.drawPolygon(QPolygonF(pontos))


# ---------------------------------------------------------------------- a camada


def _canto_do_quadrado(comeco: QPointF, agora: QPointF) -> QPointF:
    """O canto do quadrado (e do círculo) na tela, do ``comeco`` para o lado do mouse."""
    tela = agora - comeco
    lado = max(abs(tela.x()), abs(tela.y()))
    return comeco + QPointF(math.copysign(lado, tela.x() or 1), math.copysign(lado, tela.y() or 1))


def _na_proporcao(
    antes: tuple[float, float, float, float], agora: tuple[float, float, float, float], alca: str
) -> tuple[float, float, float, float]:
    """A caixa esticada por um canto com a proporção de ``antes``: o lado que mais cresceu manda, e o canto oposto ao
    da ``alca`` fica onde está."""
    (x0, x1, y0, y1), (nx0, nx1, ny0, ny1) = antes, agora
    fx, fy = (nx1 - nx0) / (x1 - x0), (ny1 - ny0) / (y1 - y0)
    f = max(abs(fx), abs(fy))
    largura, altura = math.copysign(f, fx) * (x1 - x0), math.copysign(f, fy) * (y1 - y0)
    nx0, nx1 = (x1 - largura, nx1) if "e" in alca else (nx0, x0 + largura)
    ny0, ny1 = (y1 - altura, ny1) if "b" in alca else (ny0, y0 + altura)
    return nx0, nx1, ny0, ny1


def _so_no(e: Encaixe, eixo: str) -> Encaixe:
    """O encaixe só numa direção."""
    return replace(
        e,
        dx=e.dx if eixo == "x" else 0.0,
        dy=e.dy if eixo == "y" else 0.0,
        guias=tuple(g for g in e.guias if g.eixo == eixo),
        vaos=tuple(v for v in e.vaos if v.eixo == eixo),
    )


def _caixa(r: QRectF) -> tuple[float, float, float, float]:
    return (r.left(), r.top(), r.right(), r.bottom())


class CamadaDeAnotacoes(pg.GraphicsObject):
    """As anotações de uma caixa (``dono``: ``areas/analise/anotacoes.py``, que dá as anotações, a ferramenta, o
    estilo das novas, a escolha e recebe as mudanças). ``faixa``: o número que as novas levam."""

    def __init__(self, dono, caixa: pg.ViewBox, faixa: int):
        super().__init__()
        self.dono, self.caixa, self.faixa = dono, caixa, faixa
        self.anotacoes: tuple[Anotacao, ...] = ()
        self.cores = Cores()
        self.setZValue(Z_DA_CAMADA)
        self._na_vista = QRectF()
        self._previas: dict[str, Anotacao] = {}  # o id -> a anotação como está no meio de um arrasto
        self._escondidas: set[str] = set()  # as que a borracha está apagando
        self._nova: Anotacao | None = None  # a que uma ferramenta está criando
        self._gesto: dict[str, Any] | None = None  # o arrasto em curso (as chaves dependem do modo)
        self._formas: tuple[object, dict[str, pd.Forma]] = (None, {})  # as de agora, para o ímã
        self._caixas: tuple[object, list[QRectF]] = (None, [])  # as dos desenhos parados, para as guias
        self._guia: tuple[QPointF, QPointF, bool, str] | None = None  # de onde, até onde, se prendeu, a etiqueta
        self._alinhadas: Encaixe | None = None  # as guias do desenho que se move (ANG-02), em pixels da cena
        self.pinturas = 0

    # ------------------------------------------------------------------ o que mostrar

    def definir(self, anotacoes, cores: Cores) -> None:
        self.anotacoes = tuple(anotacoes)
        self.cores = cores
        ids = {a.id for a in self.anotacoes}
        self._previas = {k: v for k, v in self._previas.items() if k in ids}
        self.update()

    def ids(self) -> list[str]:
        return [a.id for a in self.anotacoes]

    def boundingRect(self) -> QRectF:
        return QRectF(self._na_vista)

    def viewRangeChanged(self) -> None:
        caixa = self.getViewBox()
        retangulo = caixa.viewRect() if caixa is not None else QRectF()
        if retangulo != self._na_vista:
            self.prepareGeometryChange()
            self._na_vista = QRectF(retangulo)
        self.update()

    def viewChanged(self, view, oldView) -> None:
        self.viewRangeChanged()

    def _tela(self, t: QTransform) -> QRectF:
        caixa = self.getViewBox()
        if caixa is None:
            return QRectF()
        return t.mapRect(caixa.viewRect())

    def _visiveis(self) -> list[Anotacao]:
        lista = [self._previas.get(a.id, a) for a in self.anotacoes if a.id not in self._escondidas]
        if self._nova is not None:
            lista.append(self._nova)
        return lista

    def _geometria(self, a: Anotacao, t: QTransform, tela: QRectF) -> Geometria:
        return geometria(a, t, self.dono.para_eixo_np, tela, self.dono.texto_de(a))

    # ------------------------------------------------------------------ a pintura

    def paint(self, p: QPainter, *args) -> None:
        self.pinturas += 1
        visiveis = self._visiveis()
        if not visiveis:
            return
        t = p.transform()
        tela = self._tela(t)
        escolhidas = self.dono.selecionadas
        p.save()
        p.resetTransform()
        p.setClipRect(tela)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        marcar = []
        for a in visiveis:
            try:
                g = self._geometria(a, t, tela)
            except (ValueError, FloatingPointError, OverflowError):
                continue
            if not g.ocupa.adjusted(-60, -60, 60, 60).intersects(tela):
                continue
            pintar(p, a, g, tela, self.cores)
            if a.id in escolhidas:
                marcar.append((a, g))
        for a, g in marcar:
            self._pintar_a_escolha(p, a, g, sozinha=len(escolhidas) == 1)
        if self._guia is not None:
            self._pintar_a_guia(p, tela)
        if self._alinhadas is not None:
            # As contas são na cena, e a pintura pode ter um deslocamento dela (a imagem copiada).
            cena = self._transformacao()
            p.translate(t.dx() - cena.dx(), t.dy() - cena.dy())
            pintar_o_alinhamento(p, self._alinhadas)
        p.restore()

    def _pintar_a_guia(self, p: QPainter, tela: QRectF) -> None:
        """A direção em que a ponta prendeu, tracejada, e a etiqueta com o ângulo e as distâncias."""
        assert self._guia is not None
        de, ate, presa, texto = self._guia
        t = aparencia().tema
        if presa:
            guia = QLineF(de, ate)
            guia.setLength(guia.length() + 60.0)
            p.setPen(QPen(QColor(t.ok), 1.0, Qt.PenStyle.DashLine))
            p.drawLine(guia)
        fonte = fonte_da_interface(TAMANHOS["secundario"])
        r = QFontMetricsF(fonte).boundingRect(QRectF(0, 0, 2000, 200), int(Qt.AlignmentFlag.AlignLeft), texto)
        r = QRectF(ate.x() + 14, ate.y() + 14, r.width() + 12, r.height() + 6)
        r.translate(min(0.0, tela.right() - r.right()), min(0.0, tela.bottom() - r.bottom()))
        p.setPen(QPen(QColor(t.ok if presa else t.borda_forte), 1.0))
        p.setBrush(QColor(t.elevada))
        p.drawRoundedRect(r, 4, 4)
        p.setFont(fonte)
        p.setPen(QColor(t.texto))
        p.drawText(r.adjusted(6, 3, -6, -3), int(Qt.AlignmentFlag.AlignLeft), texto)

    def _pintar_a_escolha(self, p: QPainter, a: Anotacao, g: Geometria, sozinha: bool) -> None:
        cor = QColor(self.cores.escolha)
        contorno = QPen(cor, 1.0, Qt.PenStyle.DashLine)
        contorno.setCosmetic(True)
        p.setPen(contorno)
        p.setBrush(Qt.BrushStyle.NoBrush)
        cantos = g.retangulo if g.giro else g.ocupa
        cantos = cantos.adjusted(-4, -4, 4, 4)
        quadro = [cantos.topLeft(), cantos.topRight(), cantos.bottomRight(), cantos.bottomLeft()]
        p.drawPolygon(QPolygonF([g.com_o_giro(c) for c in quadro] if g.giro else quadro))
        if not sozinha or a.travada:
            if a.travada:  # um cadeado pequeno no canto
                canto = g.ocupa.topRight() + QPointF(6, -12)
                p.setPen(QPen(cor, 1.2))
                p.setBrush(cor)
                p.drawRect(QRectF(canto.x(), canto.y() + 4, 8, 6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawArc(QRectF(canto.x() + 1.5, canto.y(), 5, 8), 0, 180 * 16)
            return
        p.setPen(QPen(cor, 1.2))
        p.setBrush(QColor(self.cores.fundo))
        meio = LADO_DA_ALCA / 2
        for nome, ponto in g.alcas:
            if nome == "giro":  # redonda, ligada ao meio da borda de cima
                p.drawLine(QLineF(g.com_o_giro(QPointF(g.retangulo.center().x(), g.retangulo.top() - 4)), ponto))
                p.drawEllipse(ponto, meio, meio)
            else:
                p.drawRect(QRectF(ponto.x() - meio, ponto.y() - meio, LADO_DA_ALCA, LADO_DA_ALCA))

    # ------------------------------------------------------------------ o que está no ponto

    def _transformacao(self) -> QTransform:
        """O item na cena (os eventos chegam na cena; a pintura usa a do pintor, a mesma a menos de um deslocamento)."""
        return self.sceneTransform()

    def em(self, ponto_na_cena: QPointF) -> tuple[Anotacao | None, str | None]:
        """A anotação no ponto da cena (a de cima; a escolhida primeiro) e a alça dela ali (ou ``None``)."""
        t = self._transformacao()
        tela = self._tela(t)
        escolhidas = self.dono.selecionadas
        visiveis = [a for a in self._visiveis() if a is not self._nova]
        if len(escolhidas) == 1:
            for a in visiveis:
                if a.id in escolhidas and not a.travada:
                    g = self._geometria(a, t, tela)
                    for nome, centro in g.alcas:
                        if (
                            abs(centro.x() - ponto_na_cena.x()) <= LADO_DA_ALCA * 0.75
                            and abs(centro.y() - ponto_na_cena.y()) <= LADO_DA_ALCA * 0.75
                        ):
                            return a, nome
        ordem = sorted(reversed(visiveis), key=lambda a: a.id not in escolhidas)
        for a in ordem:
            try:
                g = self._geometria(a, t, tela)
            except (ValueError, FloatingPointError, OverflowError):
                continue
            if distancia(a, g, ponto_na_cena, a.id in escolhidas) <= PERTO_PX:
                return a, None
        return None, None

    def _dados(self, ponto_na_cena: QPointF) -> tuple[float, float]:
        """O ponto da cena nas coordenadas dos dados (o x do eixo levado de volta: o log10 do espectro)."""
        v = self.mapFromScene(ponto_na_cena)
        return float(self.dono.do_eixo_np(np.array([v.x()]))[0]), float(v.y())

    # -- o ímã

    def formas(self, exceto: frozenset[str]) -> list[pd.Forma]:
        """Os desenhos à vista em pixels da cena, para o ímã, menos os de ``exceto`` (os que se movem)."""
        t = self._transformacao()
        chave = (t.m11(), t.m22(), t.dx(), t.dy(), self.anotacoes)
        if self._formas[0] != chave:
            tela, achadas = self._tela(t), {}
            for a in self.anotacoes:
                with contextlib.suppress(ValueError, FloatingPointError, OverflowError):
                    g = self._geometria(a, t, tela)
                    if g.ocupa.adjusted(-60, -60, 60, 60).intersects(tela) and (f := forma_da(a, g)) is not None:
                        achadas[a.id] = f
            self._formas = (chave, achadas)
        return [f for i, f in self._formas[1].items() if i not in exceto]

    def _pegar(self, na_cena: QPointF, modificadores, **como) -> QPointF:
        """O ponto da cena em que o ímã prende o mouse (o próprio, longe de tudo ou sem o ímã), com o gesto refeito no
        Tab. ``como``: o que :meth:`ImaDaVista.pegar` aceita."""
        ima = self.dono.ima
        if ima is None:
            return na_cena
        pego = ima.pegar(self.caixa, na_cena, modificadores, **como)
        if pego is None:
            return na_cena
        if como.get("so_x") or not math.isfinite(pego.y):  # a altura é a do mouse
            return self.mapToScene(QPointF(pego.x, self.mapFromScene(na_cena).y()))
        return self.mapToScene(QPointF(pego.x, pego.y))

    def no_dado(self, na_cena: QPointF, modificadores=Qt.KeyboardModifier.NoModifier, **como) -> tuple[float, float]:
        """O ponto nos dados, já com o ímã."""
        return self._dados(self._pegar(na_cena, modificadores, **como))

    # -- o ângulo

    def _da_ponta(self, de: QPointF, agora: QPointF, modificadores, **como) -> QPointF:
        """Para onde vai a ponta de uma linha que sai de ``de``: o ponto que o ímã pega, a horizontal ou a vertical
        (Shift), o múltiplo do passo de ângulo, ou o mouse."""
        onde = self._pegar(agora, modificadores, de=de, **como)
        a = ajustes()
        presa = False
        if onde != agora:  # o ímã ganha do ângulo
            pass
        elif modificadores & Qt.KeyboardModifier.ShiftModifier:
            tela = agora - de
            onde = QPointF(agora.x(), de.y()) if abs(tela.x()) >= abs(tela.y()) else QPointF(de.x(), agora.y())
            presa = True
        elif a.angulo_ligado:
            base = self._angulo_anterior() if a.do_anterior else 0.0
            d = ang.prender((de.x(), de.y()), (agora.x(), agora.y()), a.passo, a.raio, base)
            onde, presa = QPointF(d.x, d.y), d.presa
        if a.angulo_ligado or presa:
            self._guia = (QPointF(de), onde, presa, self._texto_da_direcao(de, onde))
        return onde

    def _angulo_anterior(self) -> float:
        """O ângulo na tela da última linha (ou seta) posta nesta caixa, para os passos contarem dela."""
        movidas = set(self._previas)
        for a in reversed(self.anotacoes):
            if a.tipo in ("linha", "seta") and a.id not in movidas:
                de, para = self._na_cena(a.x0, a.y0), self._na_cena(a.fim_x, a.fim_y)
                return ang.angulo_de((de.x(), de.y()), (para.x(), para.y()))
        return 0.0

    def _texto_da_direcao(self, de: QPointF, onde: QPointF) -> str:
        graus = ang.angulo_de((de.x(), de.y()), (onde.x(), onde.y()))
        (x0, y0), (x1, y1) = self._dados(de), self._dados(onde)
        return self.dono.texto_da_direcao(graus, x1 - x0, y1 - y0, self.faixa)

    def _so_no_tempo(self, tipo: str) -> bool:
        return tipo in SO_NO_TEMPO

    def _soltar_o_ima(self) -> None:
        self._guia = self._alinhadas = None
        if self.dono.ima is not None:
            self.dono.ima.soltar()

    # ------------------------------------------------------------------ os eventos do PyQtGraph

    def hoverEvent(self, evento) -> None:
        ferramenta = self.dono.ferramenta
        if evento.isExit():
            self.unsetCursor()
            if ferramenta != "selecionar" and self._gesto is None:
                self._soltar_o_ima()
            return
        if ferramenta != "selecionar":
            evento.acceptDrags(Qt.MouseButton.LeftButton)
            evento.acceptClicks(Qt.MouseButton.LeftButton)
            self.setCursor(Qt.CursorShape.CrossCursor)
            if ferramenta in FERRAMENTAS_DE_FORMA:  # antes do clique, a marca já diz onde ele vai cair
                self._mostrar_onde_cai(evento.scenePos(), evento.modifiers())
            return
        a, alca = self.em(evento.scenePos())
        if a is None:
            self.unsetCursor()
            return
        evento.acceptClicks(Qt.MouseButton.LeftButton)
        if a.travada:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            return
        evento.acceptDrags(Qt.MouseButton.LeftButton)
        self.setCursor(
            CURSORES_DAS_ALCAS.get(alca, Qt.CursorShape.SizeAllCursor) if alca else Qt.CursorShape.SizeAllCursor
        )

    def _mostrar_onde_cai(self, na_cena: QPointF, modificadores) -> None:
        so_x = self._so_no_tempo(self.dono.ferramenta)
        refazer = lambda: self._mostrar_onde_cai(na_cena, modificadores)  # noqa: E731
        self._pegar(na_cena, modificadores, so_x=so_x, refazer=refazer)

    def mouseClickEvent(self, evento) -> None:
        botao, ferramenta = evento.button(), self.dono.ferramenta
        if botao == Qt.MouseButton.LeftButton and ferramenta != "selecionar":
            evento.accept()
            if ferramenta in FERRAMENTAS_DE_DESENHO:
                self._comecar_desenho(evento.scenePos())
                self._terminar_desenho()
            elif ferramenta in FERRAMENTAS_DE_FORMA:
                onde = self._pegar(evento.scenePos(), evento.modifiers(), so_x=self._so_no_tempo(ferramenta))
                self._soltar_o_ima()
                self.dono.criar(self._padrao(ferramenta, *self._dados(onde), onde), self, onde)
            return
        a, _alca = self.em(evento.scenePos())
        if botao == Qt.MouseButton.LeftButton:
            if a is None:
                if self.dono.selecionadas and not evento.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.dono.escolher(())
                evento.ignore()
                return
            evento.accept()
            if evento.double():
                self.dono.editar_texto(a, self, evento.scenePos())
                return
            somar = bool(evento.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.dono.escolher((a.id,), somar=somar)
            return
        if botao == Qt.MouseButton.RightButton and a is not None and a.id not in self.dono.selecionadas:
            self.dono.escolher((a.id,))
        evento.ignore()  # o menu é o da caixa

    def mouseDragEvent(self, evento) -> None:
        if evento.button() != Qt.MouseButton.LeftButton:
            evento.ignore()
            return
        if evento.isStart():
            if not self._comecar(evento):
                evento.ignore()
                return
        elif self._gesto is None:
            evento.ignore()
            return
        evento.accept()
        self._continuar(evento.scenePos(), evento.modifiers())
        if evento.isFinish():
            self._terminar()

    # ------------------------------------------------------------------ os gestos

    def _comecar(self, evento) -> bool:
        ferramenta = self.dono.ferramenta
        comeco = evento.buttonDownScenePos()
        if ferramenta in FERRAMENTAS_DE_DESENHO and not mesa().com_borracha():
            self._comecar_desenho(comeco)
            return True
        if ferramenta == "borracha" or (ferramenta in FERRAMENTAS_DE_DESENHO and mesa().com_borracha()):
            self._gesto = {"modo": "borracha", "anterior": comeco}
            self._apagar_perto(comeco, comeco)
            return True
        if ferramenta in FERRAMENTAS_DE_FORMA:
            apertou = comeco
            comeco = self._pegar(comeco, evento.modifiers(), so_x=self._so_no_tempo(ferramenta))
            x, y = self._dados(comeco)
            self._nova = self._padrao(ferramenta, x, y, comeco, arrastando=True)
            self._gesto = {
                "modo": "criar",
                "apertou": apertou,  # onde o botão desceu; o "comeco" já é o ponto do ímã
                "comeco": comeco,
                "ultima": apertou,
                "x": x,
                "y": y,
            }
            return True
        a, alca = self.em(comeco)
        if a is None or a.travada:
            return False
        if a.id not in self.dono.selecionadas:
            somar = bool(evento.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.dono.escolher((a.id,), somar=somar)
        movidas = (
            [b for b in self.anotacoes if b.id in self.dono.selecionadas and not b.travada] if alca is None else [a]
        )
        self._gesto = {
            "modo": "alca" if alca else "mover",
            "alca": alca,
            "comeco": comeco,
            "originais": {b.id: b for b in movidas},
            "alvo": a.id,
        }
        return True

    def _mover_as_escolhidas(self, g: dict, agora: QPointF, modificadores) -> None:
        v0, v = self.mapFromScene(g["comeco"]), self.mapFromScene(agora)
        dx, dy = v.x() - v0.x(), v.y() - v0.y()  # no eixo (o x do espectro em log: o log10)
        if modificadores & Qt.KeyboardModifier.ShiftModifier:  # só na direção maior
            tela = agora - g["comeco"]
            if abs(tela.x()) >= abs(tela.y()):
                dy = 0.0
            else:
                dx = 0.0
        self._previas = {i: self._mover(b, dx, dy) for i, b in g["originais"].items()}
        self._alinhadas = None
        if len(self._previas) == 1 and self.dono.ima is not None and self._mover_com_o_ima(g, dx, dy, modificadores):
            return
        self._alinhar_as_movidas(g, dx, dy, modificadores)

    def _alinhar_as_movidas(self, g: dict, dx: float, dy: float, modificadores) -> None:
        """ANG-02: as bordas e o meio do que se move alinhados com os outros desenhos e com o gráfico, e os vãos iguais.
        Liga e desliga com o ímã (e o Ctrl o inverte, como nele)."""
        ima = self.dono.ima
        if ima is None or not ima.vale(modificadores):
            return
        t = self._transformacao()
        tela = self._tela(t)
        caixas = [self._geometria(b, t, tela).ocupa for b in self._previas.values()]
        movida = functools.reduce(QRectF.united, caixas)
        outras = [_caixa(r) for r in self._paradas(frozenset(self._previas), t, tela)]
        x0, y0 = tela.left(), tela.top()
        encaixe = encaixar(
            _caixa(movida.translated(-x0, -y0)),
            [(a - x0, b - y0, c - x0, d - y0) for a, b, c, d in outras],
            (tela.width(), tela.height()),
            (),
            GRUDE_DAS_GUIAS_PX,
        )
        # O que atravessa o gráfico numa direção (a região no y, o nível no x) não tem com que se alinhar nela.
        if movida.height() >= tela.height() - 1.0:
            encaixe = _so_no(encaixe, "x")
        if movida.width() >= tela.width() - 1.0:
            encaixe = _so_no(encaixe, "y")
        if not encaixe.guias and not encaixe.vaos:
            return
        de, ate = self.mapFromScene(QPointF(0.0, 0.0)), self.mapFromScene(QPointF(encaixe.dx, encaixe.dy))
        dx, dy = dx + ate.x() - de.x(), dy + ate.y() - de.y()
        self._previas = {i: self._mover(b, dx, dy) for i, b in g["originais"].items()}
        self._alinhadas = deslocar(encaixe, x0, y0)

    def _paradas(self, movidas: frozenset[str], t: QTransform, tela: QRectF) -> list[QRectF]:
        """As caixas dos desenhos à vista que não se movem (guardadas durante o gesto: só a vista as muda)."""
        chave = (t.m11(), t.m22(), t.dx(), t.dy(), self.anotacoes, movidas)
        if self._caixas[0] != chave:
            achadas = []
            for a in self.anotacoes:
                if a.id in movidas or a.id in self._escondidas:
                    continue
                with contextlib.suppress(ValueError, FloatingPointError, OverflowError):
                    ocupa = self._geometria(a, t, tela).ocupa
                    if ocupa.intersects(tela):
                        achadas.append(ocupa)
            self._caixas = (chave, achadas)
        return self._caixas[1]

    def _mover_com_o_ima(self, g: dict, dx: float, dy: float, modificadores) -> bool:
        """Um desenho movido sozinho: o ponto dele (uma ponta, um canto, o centro) que passar mais perto de um ponto do
        ímã vai para ele, e o resto acompanha. Devolve se prendeu."""
        ((i, b),) = self._previas.items()
        t = self._transformacao()
        forma = forma_da(b, self._geometria(b, t, self._tela(t)))
        pontos = [p for tipo in ("ponta", "canto", "centro") for p in (forma.pontos.get(tipo, ()) if forma else ())]
        do_desenho = [QPointF(x, y) for x, y in pontos if math.isfinite(y)]
        achado = self.dono.ima.pegar_um_de(self.caixa, do_desenho, modificadores, exceto=(i,))
        if achado is None:
            return False
        pego, k = achado
        de = self.mapFromScene(do_desenho[k])
        self._previas = {i: self._mover(g["originais"][i], dx + pego.x - de.x(), dy + pego.y - de.y())}
        return True

    def _continuar(self, agora: QPointF, modificadores) -> None:
        g = self._gesto
        if g is None:
            return
        modo = g["modo"]
        if modo == "desenho":
            self._seguir_desenho(agora)
        elif modo == "borracha":
            self._apagar_perto(g["anterior"], agora)
            g["anterior"] = agora
        elif modo == "criar":
            self._esticar_a_nova(agora, modificadores)
        elif modo == "mover":
            self._mover_as_escolhidas(g, agora, modificadores)
        else:
            original = g["originais"][g["alvo"]]
            nova = self._pela_alca(original, g["alca"], agora, modificadores)
            if nova is not None:
                self._previas = {original.id: nova}
        self.update()

    def _terminar(self) -> None:
        g, self._gesto = self._gesto, None
        if g is None:
            return
        modo = g["modo"]
        self._soltar_o_ima()
        if modo == "desenho":
            self._terminar_desenho()
        elif modo == "borracha":
            ids, self._escondidas = tuple(self._escondidas), set()
            if ids:
                self.dono.apagar(ids, self.dono.tr("Apagar {} desenho(s)").format(len(ids)))
        elif modo == "criar":
            nova, self._nova = self._nova, None
            tela = QLineF(g["apertou"], g["ultima"]).length()
            if nova is not None:
                if tela < MINIMO_DO_ARRASTO_PX:
                    nova = self._padrao(nova.tipo, g["x"], g["y"], g["comeco"])
                self.dono.criar(nova, self, g["comeco"])
        else:
            previas, self._previas = self._previas, {}
            mudadas = [b for i, b in previas.items() if b != g["originais"].get(i)]
            if mudadas:
                texto = (
                    self.dono.tr("Mover a anotação") if modo == "mover" else self.dono.tr("Mudar a forma da anotação")
                )
                if modo == "mover" and len(mudadas) > 1:
                    texto = self.dono.tr("Mover {} anotações").format(len(mudadas))
                self.dono.mudar(mudadas, texto)
        self.update()

    def _mover(self, a: Anotacao, dx_no_eixo: float, dy: float) -> Anotacao:
        """A anotação andada de ``dx_no_eixo`` no eixo x (no espectro em log, cada x anda pela mesma razão) e ``dy``."""
        return mover(a, dx_no_eixo, 0.0 if a.tipo == "regiao" else dy, self.dono.para_eixo_np, self.dono.do_eixo_np)

    # -- as alças

    def _pela_alca(self, a: Anotacao, alca: str, agora: QPointF, modificadores) -> Anotacao | None:
        if alca == "giro":
            return self._girar_pela_alca(a, agora, modificadores)
        if alca != "fonte":
            agora = self._onde_vai_a_alca(a, alca, agora, modificadores)
        x, y = self._dados(agora)
        try:
            if alca == "fonte":
                return self._fonte_pela_alca(a, agora)
            if alca in ("p0", "p1", "x0", "x1", "nivel"):
                return _com_a_ponta_em(a, alca, x, y)
            if a.giro:
                return self._esticar_a_girada(a, alca, agora, modificadores)
            return self._esticar(a, alca, x, y, modificadores)
        except ValueError:
            return None

    def _onde_vai_a_alca(self, a: Anotacao, alca: str, agora: QPointF, modificadores) -> QPointF:
        """O ponto em que a alça fica: o do mouse, ou o que o ímã pega. A ponta de uma linha sabe onde está a outra (a
        perpendicular e a tangente)."""
        refazer = lambda: self._continuar(agora, modificadores)  # noqa: E731
        if alca in ("p0", "p1") and a.tipo in ("seta", "linha"):
            de = self._na_cena(a.fim_x, a.fim_y) if alca == "p0" else self._na_cena(a.x0, a.y0)
            return self._da_ponta(de, agora, modificadores, exceto=(a.id,), refazer=refazer)
        so_x = self._so_no_tempo(a.tipo)
        return self._pegar(agora, modificadores, so_x=so_x, exceto=(a.id,), refazer=refazer)

    def _girar_pela_alca(self, a: Anotacao, agora: QPointF, modificadores) -> Anotacao:
        """O giro que põe a alça na direção do mouse, no múltiplo do passo de ângulo se está perto dele (com o Ctrl, e com
        o passo desligado, livre)."""
        t = self._transformacao()
        g = self._geometria(a.com(giro=0.0), t, self._tela(t))
        alca = dict(g.alcas)["giro"]
        c = g.centro
        de_antes, de_agora = (ang.angulo_de((c.x(), c.y()), (p.x(), p.y())) for p in (alca, agora))
        ligado = ajustes().angulo_ligado != bool(modificadores & Qt.KeyboardModifier.ControlModifier)
        giro, presa = ang.prender_o_giro(de_agora - de_antes, ajustes().passo if ligado else 0.0)
        self._guia = (QPointF(c), QPointF(agora), presa, self.dono.texto_do_giro(giro))
        return a.com(giro=giro)

    def _esticar_a_girada(self, a: Anotacao, alca: str, agora: QPointF, modificadores) -> Anotacao | None:
        """As alças de uma forma girada: o mouse vai para o sistema dela, e o canto (ou o lado) oposto fica no lugar."""
        t = self._transformacao()
        g = self._geometria(a, t, self._tela(t))
        r, p = g.retangulo, g.sem_o_giro(agora)
        x0, x1 = p.x() if "e" in alca else r.left(), p.x() if "d" in alca else r.right()
        y0, y1 = p.y() if "c" in alca else r.top(), p.y() if "b" in alca else r.bottom()
        if modificadores & Qt.KeyboardModifier.ShiftModifier and len(alca) == 2 and r.width() and r.height():
            lados = _na_proporcao((r.left(), r.right(), -r.bottom(), -r.top()), (x0, x1, -y1, -y0), alca)
            x0, x1, y1, y0 = lados[0], lados[1], -lados[2], -lados[3]
        novo = QRectF(QPointF(x0, y0), QPointF(x1, y1)).normalized()
        if novo.width() < 1.0 or novo.height() < 1.0:
            return None
        novo.moveCenter(g.com_o_giro(novo.center()))
        (nx0, ny0), (nx1, ny1) = self._dados(novo.bottomLeft()), self._dados(novo.topRight())
        return a.com(x0=nx0, y0=ny0, x1=nx1, y1=ny1)

    def _na_cena(self, x: float, y: float) -> QPointF:
        """O ponto dos dados na cena."""
        return self.mapToScene(QPointF(float(self.dono.para_eixo_np(np.array([x]))[0]), y))

    def _fonte_pela_alca(self, a: Anotacao, agora: QPointF) -> Anotacao:
        t = self._transformacao()
        gesto = self._gesto
        assert gesto is not None  # só um arrasto chega aqui
        g = self._geometria(gesto["originais"][a.id], t, self._tela(t))
        assert g.retangulo_do_texto is not None
        altura_antes = max(g.retangulo_do_texto.height(), 1.0)
        canto = g.retangulo_do_texto.bottomLeft()
        altura = max(6.0, canto.y() - agora.y())
        pt = tamanho_da_fonte_px(a) / _PONTO_POR_PIXEL * altura / altura_antes
        return a.com(fonte=round(min(96.0, max(4.0, pt)), 1))

    def _esticar(self, a: Anotacao, alca: str, x: float, y: float, modificadores) -> Anotacao | None:
        if a.tipo not in FORMAS and a.tipo != "desenho":
            return None
        x0, x1, y0, y1 = a.limites()
        # Os cantos na tela: "c" é o de cima (o y maior nos dados), "e" o da esquerda.
        nx0, nx1 = x if "e" in alca else x0, x if "d" in alca else x1
        ny0, ny1 = y if "b" in alca else y0, y if "c" in alca else y1
        if modificadores & Qt.KeyboardModifier.ShiftModifier and len(alca) == 2 and x1 != x0 and y1 != y0:
            nx0, nx1, ny0, ny1 = _na_proporcao((x0, x1, y0, y1), (nx0, nx1, ny0, ny1), alca)
        if a.tipo == "desenho":
            if nx0 == nx1 and x0 != x1 or ny0 == ny1 and y0 != y1:
                return None
            return a.esticada((x0, x1, y0, y1), (nx0, nx1, ny0, ny1))
        if nx0 == nx1 or ny0 == ny1:
            return None
        return a.com(x0=nx0, x1=nx1, y0=ny0, y1=ny1)

    # -- a criação

    def _padrao(self, tipo: str, x: float, y: float, na_cena: QPointF, arrastando: bool = False) -> Anotacao:
        """A anotação ``tipo`` posta em ``(x, y)``: no arrasto, do tamanho zero (o arrasto a estica); no clique, com o
        tamanho padrão na tela."""
        estilo = self.dono.estilo_novo(tipo)
        largura, altura = TAMANHO_PADRAO_PX
        if arrastando:
            fim = na_cena + QPointF(1e-3, -1e-3)
        else:
            fim = (
                na_cena + QPointF(largura, -altura)
                if tipo not in ("seta",)
                else na_cena + QPointF(-largura * 0.7, -altura * 0.8)
            )
        x1, y1 = self._dados(fim)
        if tipo in ("texto", "marcador", "nivel"):
            return Anotacao(self.dono.novo_id(), tipo, x, y, faixa=self.faixa, **estilo)
        if tipo in ("seta", "linha"):
            return Anotacao(self.dono.novo_id(), tipo, x, y, x1, y1, faixa=self.faixa, **estilo)
        if tipo == "regiao":
            return Anotacao(self.dono.novo_id(), tipo, x, 0.0, x1 if x1 != x else x + 1e-12, faixa=self.faixa, **estilo)
        if tipo == "cota":
            return Anotacao(self.dono.novo_id(), tipo, x, y, x1 if x1 != x else x + 1e-12, faixa=self.faixa, **estilo)
        y1 = y1 if y1 != y else y + 1e-12
        x1 = x1 if x1 != x else x + 1e-12
        return Anotacao(self.dono.novo_id(), tipo, x, y, x1, y1, faixa=self.faixa, **estilo)

    def _esticar_a_nova(self, agora: QPointF, modificadores) -> None:
        a, g = self._nova, self._gesto
        if a is None or g is None:
            return
        g["ultima"] = agora
        with contextlib.suppress(ValueError):
            self._nova = self._ate_o_mouse(a, g, agora, modificadores)

    def _ate_o_mouse(self, a: Anotacao, g: dict, agora: QPointF, modificadores) -> Anotacao:
        """A anotação nova do começo do arrasto até o mouse (a mesma, se o arrasto ainda não dá uma que vale)."""
        com_shift = bool(modificadores & Qt.KeyboardModifier.ShiftModifier)
        refazer = lambda: self._continuar(agora, modificadores)  # noqa: E731
        if a.tipo in ("seta", "linha"):
            onde = self._da_ponta(g["comeco"], agora, modificadores, refazer=refazer)
        else:
            onde = self._pegar(agora, modificadores, so_x=self._so_no_tempo(a.tipo), refazer=refazer)
        x, y = self._dados(onde)
        if a.tipo in ("texto", "marcador", "nivel"):
            return a.com(x0=x, y0=y)
        if a.tipo in ("seta", "linha"):
            # A seta aponta para onde o arrasto começou: o alvo é o primeiro clique.
            comeco = {"x0": g["x"], "y0": g["y"]} if a.tipo == "seta" else {}
            return a.com(**comeco, x1=x, y1=y)
        if x == g["x"]:
            return a
        if a.tipo in ("regiao",) + COTAS:
            return a.com(x0=g["x"], x1=x)
        if y == g["y"]:
            return a
        if com_shift:
            x, y = self._dados(_canto_do_quadrado(g["comeco"], agora))
        return a.com(x0=g["x"], y0=g["y"], x1=x, y1=y)

    # -- o desenho à mão livre

    def _comecar_desenho(self, comeco: QPointF) -> None:
        x, y = self._dados(comeco)
        estilo = self.dono.estilo_novo(self.dono.ferramenta)
        pressao = mesa().pressao()
        self._gesto = {
            "modo": "desenho",
            "pontos": [(x, y)],
            "tela": comeco,
            "pressoes": [pressao] if pressao is not None else None,
        }
        self._nova = Anotacao(self.dono.novo_id(), "desenho", x, y, faixa=self.faixa, pontos=((x, y),), **estilo)

    def _seguir_desenho(self, agora: QPointF) -> None:
        g = self._gesto
        if g is None or self._nova is None or QLineF(g["tela"], agora).length() < PASSO_DO_DESENHO_PX:
            return
        g["tela"] = agora
        g["pontos"].append(self._dados(agora))
        if g["pressoes"] is not None:
            pressao = mesa().pressao()
            g["pressoes"].append(pressao if pressao is not None else g["pressoes"][-1])
        self._nova = self._nova.com(
            pontos=tuple(g["pontos"]), pressoes=tuple(g["pressoes"]) if g["pressoes"] is not None else ()
        )

    def _terminar_desenho(self) -> None:
        nova, self._nova, self._gesto = self._nova, None, None
        if nova is not None:
            self.dono.criar(nova, self, None)
        self.update()

    # -- a borracha

    def _apagar_perto(self, de: QPointF, para: QPointF) -> None:
        t = self._transformacao()
        tela = self._tela(t)
        xs, ys = np.array([de.x(), para.x()]), np.array([de.y(), para.y()])
        for a in self.anotacoes:
            if a.tipo != "desenho" or a.travada or a.id in self._escondidas:
                continue
            g = self._geometria(a, t, tela)
            if (
                g.linha_x is None
                or g.linha_y is None
                or not g.ocupa.adjusted(
                    -RAIO_DA_BORRACHA_PX, -RAIO_DA_BORRACHA_PX, RAIO_DA_BORRACHA_PX, RAIO_DA_BORRACHA_PX
                ).intersects(QRectF(de, para).normalized().adjusted(-1, -1, 1, 1))
            ):
                continue
            # A distância entre o trecho da borracha e a linha: dos pontos de uma até a outra, nos dois sentidos.
            perto = min(
                distancia_a_segmentos(de.x(), de.y(), g.linha_x, g.linha_y),
                distancia_a_segmentos(para.x(), para.y(), g.linha_x, g.linha_y),
                min((distancia_a_segmentos(px, py, xs, ys) for px, py in zip(g.linha_x, g.linha_y)), default=math.inf),
            )
            if perto <= RAIO_DA_BORRACHA_PX + espessura(a) / 2:
                self._escondidas.add(a.id)
        self.update()

    def cancelar(self) -> None:
        """Larga o gesto do meio (o Esc, a ferramenta trocada): nada muda."""
        self._gesto, self._nova, self._previas, self._escondidas = None, None, {}, set()
        self._alinhadas = None
        self.update()


__all__ = [
    "FERRAMENTAS",
    "FERRAMENTAS_DE_DESENHO",
    "FERRAMENTAS_DE_FORMA",
    "CamadaDeAnotacoes",
    "Cores",
    "Geometria",
    "Mesa",
    "distancia",
    "geometria",
    "mesa",
    "mover",
    "pintar",
]
