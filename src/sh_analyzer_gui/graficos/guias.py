"""O que o ímã e o ângulo mostram sobre o gráfico (docs/plan-v1.5.md, 4.1): a marca do ponto pego, com a etiqueta, e a
curva de quem são os zeros e os picos (tracejada).

**A marca é um item pequeno**, do tamanho dela na tela: enquanto o mouse anda, só esse pedaço se pinta de novo (um item
do tamanho do gráfico faria os traços se pintarem inteiros a cada movimento). A curva só se pinta quando a vista muda,
ou no pedaço por onde um cursor passou.

As formas são as do AutoCAD, para quem já as conhece: o quadrado na ponta, o triângulo no meio, o círculo no centro, o
losango no quadrante, o X na interseção.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any, cast

import numpy as np
import pyqtgraph as pg
from pyqtgraph import functions as fn
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPolygonF

from ..dados.encaixe import Encaixe
from ..tema.aplicar import aparencia
from ..tema.fontes import fonte_da_interface
from ..tema.tokens import TAMANHOS, Tema

Z_DA_MARCA, Z_DA_CURVA = 45, 12
R = 6.0  # o meio lado da marca, em pixels
SOBRA_DA_GUIA = 6.0  # quanto a guia passa do que ela alinha
FOLGA = 7.0  # da marca à etiqueta
TRACO_PX, VAO_PX, PASSO_PX = 6.0, 4.0, 2.0  # a curva tracejada


class MarcaDoIma(pg.GraphicsObject):
    """A marca e a etiqueta do ponto pego, em pixels da tela, presas no ponto do gráfico."""

    so_na_tela = True
    sem_valores = True

    def __init__(self) -> None:
        super().__init__()
        self.setFlag(self.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setZValue(Z_DA_MARCA)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.simbolo, self.texto = "", ""
        self._etiqueta = QRectF()
        self._ocupa = QRectF()
        self._fonte = fonte_da_interface(TAMANHOS["dica"] if "dica" in TAMANHOS else TAMANHOS["corpo"])
        self.hide()

    def mostrar(self, x: float, y: float, simbolo: str, texto: str, na_tela: QPointF, caixa: QRectF) -> None:
        """No ponto ``(x, y)`` do gráfico, que está em ``na_tela`` (px da cena); ``caixa``: o retângulo do gráfico, para a
        etiqueta não sair dele."""
        if (simbolo, texto) != (self.simbolo, self.texto) or self._sai(na_tela, caixa):
            self.prepareGeometryChange()
            self.simbolo, self.texto = simbolo, texto
            self._etiqueta = self._lugar(na_tela, caixa)
            self._ocupa = QRectF(-R - 2, -R - 2, 2 * R + 4, 2 * R + 4).united(self._etiqueta.adjusted(-1, -1, 1, 1))
            self.update()
        self.setPos(x, y)
        self.show()

    def _sai(self, p: QPointF, caixa: QRectF) -> bool:
        return not self._etiqueta.isEmpty() and not caixa.contains(self._etiqueta.translated(p))

    def _lugar(self, p: QPointF, caixa: QRectF) -> QRectF:
        """À direita e acima do ponto; perto da borda, do outro lado."""
        if not self.texto:
            return QRectF()
        r = QFontMetricsF(self._fonte).boundingRect(
            QRectF(0, 0, 2000, 2000), int(Qt.AlignmentFlag.AlignLeft), self.texto
        )
        w, h = r.width() + 12, r.height() + 6
        x = R + FOLGA if p.x() + R + FOLGA + w <= caixa.right() else -R - FOLGA - w
        y = -R - FOLGA - h if p.y() - R - FOLGA - h >= caixa.top() else R + FOLGA
        return QRectF(x, y, w, h)

    def boundingRect(self) -> QRectF:
        return self._ocupa

    def viewRangeChanged(self) -> None:
        """A posição é do gráfico, e o tamanho, da tela: nada a refazer no zoom."""

    def viewTransformChanged(self) -> None:
        """Idem."""

    def paint(self, p: QPainter, *_args) -> None:
        t = aparencia().tema
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fundo = QColor(t.afundada)
        for cor, w in ((fundo, 4.0), (QColor(t.ok), 1.8)):  # o contorno a separa do traço por baixo
            p.setPen(QPen(cor, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.MiterJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            desenhar_simbolo(p, self.simbolo)
        if self.texto:
            p.setPen(QPen(QColor(t.ok), 1.0))
            p.setBrush(QColor(t.elevada))
            p.drawRoundedRect(self._etiqueta, 4, 4)
            p.setPen(QColor(t.texto))
            p.setFont(self._fonte)
            p.drawText(self._etiqueta.adjusted(6, 3, -6, -3), int(Qt.AlignmentFlag.AlignLeft), self.texto)


def _ponta(p: QPainter) -> None:
    p.drawRect(QRectF(-R + 1, -R + 1, 2 * R - 2, 2 * R - 2))


def _meio(p: QPainter) -> None:
    p.drawPolygon(QPolygonF([QPointF(0, -R), QPointF(R, R * 0.8), QPointF(-R, R * 0.8)]))


def _centro(p: QPainter) -> None:
    p.drawEllipse(QPointF(0, 0), R, R)
    p.drawEllipse(QPointF(0, 0), 0.6, 0.6)


def _quadrante(p: QPainter) -> None:
    p.drawPolygon(QPolygonF([QPointF(0, -R), QPointF(R, 0), QPointF(0, R), QPointF(-R, 0)]))


def _xis(p: QPainter) -> None:
    p.drawLine(QLineF(-R, -R, R, R))
    p.drawLine(QLineF(-R, R, R, -R))


def _perpendicular(p: QPainter) -> None:
    p.drawPolyline(QPolygonF([QPointF(-R, -R), QPointF(-R, R), QPointF(R, R)]))
    p.drawPolyline(QPolygonF([QPointF(-R, 0), QPointF(0, 0), QPointF(0, R)]))


def _tangente(p: QPainter) -> None:
    p.drawEllipse(QPointF(0, 1.5), R - 1.5, R - 1.5)
    p.drawLine(QLineF(-R, -R + 1.5, R, -R + 1.5))


def _proximo(p: QPainter) -> None:
    p.drawPolygon(QPolygonF([QPointF(-R, -R), QPointF(R, -R), QPointF(-R, R), QPointF(R, R)]))


def _extremo(p: QPainter, s: int) -> None:
    """O pico (``s`` = 1) e o vale (-1)."""
    p.drawPolyline(QPolygonF([QPointF(-R, s * R * 0.8), QPointF(0, 0), QPointF(R, s * R * 0.8)]))
    p.drawLine(QLineF(-R, -s * 3, R, -s * 3))


def _angulo(p: QPainter) -> None:
    p.drawEllipse(QPointF(0, 0), R - 1, R - 1)
    p.drawLine(QLineF(0, 0, (R - 1) * math.cos(math.pi / 4), -(R - 1) * math.sin(math.pi / 4)))


def _amostra(p: QPainter) -> None:
    p.drawEllipse(QPointF(0, 0), R - 2.5, R - 2.5)


def _zero(p: QPainter) -> None:
    """O círculo cortado pela horizontal."""
    p.drawEllipse(QPointF(0, 0), R - 1, R - 1)
    p.drawLine(QLineF(-R - 1, 0, R + 1, 0))


SIMBOLOS: dict[str, Callable[[QPainter], None]] = {
    "ponta": _ponta,
    "meio": _meio,
    "centro": _centro,
    "quadrante": _quadrante,
    "x": _xis,
    "perpendicular": _perpendicular,
    "tangente": _tangente,
    "proximo": _proximo,
    "pico": lambda p: _extremo(p, 1),
    "vale": lambda p: _extremo(p, -1),
    "angulo": _angulo,
    "amostra": _amostra,
}


def desenhar_simbolo(p: QPainter, simbolo: str) -> None:
    """A marca ``simbolo`` em volta do zero, com a caneta do pintor (a do zero, para um que não tem a sua)."""
    SIMBOLOS.get(simbolo, _zero)(p)


def pintar_o_alinhamento(p: QPainter, e: Encaixe) -> None:
    """As guias de alinhamento (ANG-02): a linha em que as bordas ou os meios se encontram, e os vãos iguais com as duas
    pontas marcadas. As contas são em pixels."""
    p.setPen(QPen(QColor(aparencia().tema.destaque), 1.0))
    for g in e.guias:
        de, ate = g.de - SOBRA_DA_GUIA, g.ate + SOBRA_DA_GUIA
        p.drawLine(QLineF(g.valor, de, g.valor, ate) if g.eixo == "x" else QLineF(de, g.valor, ate, g.valor))
    for v in e.vaos:
        deitado = v.eixo == "x"
        p.drawLine(QLineF(v.de, v.em, v.ate, v.em) if deitado else QLineF(v.em, v.de, v.em, v.ate))
        for ponta in (v.de, v.ate):
            p.drawLine(
                QLineF(ponta, v.em - 4, ponta, v.em + 4) if deitado else QLineF(v.em - 4, ponta, v.em + 4, ponta)
            )


class CurvaDeReferencia(pg.GraphicsObject):
    """A curva de quem são os zeros e os picos, tracejada, na cor dos cursores."""

    so_na_tela = True
    sem_valores = True

    def __init__(self) -> None:
        super().__init__()
        self.setZValue(Z_DA_CURVA)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(self.GraphicsItemFlag.ItemUsesExtendedStyleOption)
        self.curva = None  # (x) -> y, nas unidades da caixa; NaN onde não há
        self.chave: object = None
        self.hide()

    def mostrar(self, curva, chave: object) -> None:
        """A função ``curva``; a mesma ``chave``: já é ela que está na tela."""
        if chave != self.chave or not self.isVisible():
            self.curva, self.chave = curva, chave
            self.show()
            self.update()

    def esconder(self) -> None:
        self.chave = None
        self.hide()

    def boundingRect(self) -> QRectF:
        return self.viewRect() or QRectF()

    def viewRangeChanged(self) -> None:
        if self.isVisible():
            self.prepareGeometryChange()
            self.update()

    def viewTransformChanged(self) -> None:
        super().viewTransformChanged()
        self.viewRangeChanged()

    def paint(self, p: QPainter, opcao=None, *_args) -> None:
        if self.curva is None:
            return
        t = p.transform()
        vista = self.boundingRect()
        exposto = vista if opcao is None else opcao.exposedRect
        a, b = t.mapRect(exposto).left() - TRACO_PX, t.mapRect(exposto).right() + TRACO_PX
        periodo, origem = TRACO_PX + VAO_PX, t.map(QPointF(0.0, 0.0)).x() if abs(t.dx()) < 1e7 else 0.0
        k = np.arange(math.floor((a - origem) / periodo), math.ceil((b - origem) / periodo) + 1)
        if not 0 < len(k) < 5000:
            return
        passos = np.arange(0.0, TRACO_PX + 1e-9, PASSO_PX)
        x_px = (origem + k[:, None] * periodo + passos).ravel()
        y = np.asarray(self.curva((x_px - t.dx()) / t.m11()), dtype=float)
        y_px = y * t.m22() + t.dy()
        ligar = np.tile(np.append(np.ones(len(passos) - 1, dtype=np.int32), 0), len(k)).astype(np.int32)
        finitos = np.isfinite(y_px)
        ligar[:-1] &= finitos[:-1] & finitos[1:]
        caminho = fn.arrayToQPath(x_px, np.where(finitos, y_px, 0.0), connect=cast(Any, ligar), finiteCheck=False)
        cor = QColor(aparencia().tema.destaque)
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(cor, 1.0))
        p.drawPath(caminho)
        p.restore()

    def aplicar_tema(self, _t: Tema) -> None:
        self.update()


__all__ = ["CurvaDeReferencia", "MarcaDoIma", "desenhar_simbolo"]
