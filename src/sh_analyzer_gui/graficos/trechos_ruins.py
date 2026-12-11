"""Os trechos marcados como ruins no gráfico do tempo (DAD-02): hachurados na cor de aviso, atrás dos traços, na faixa dos
traços da captura deles. Só na tela: a figura não os desenha.

Os intervalos são pedidos a cada pintura (são poucos): um traço com o tempo próprio anda com a escala dele, e a hachura o
acompanha sem ninguém avisar."""

from __future__ import annotations

from collections.abc import Callable, Iterable

import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor
from shiboken6 import isValid

from ..tema.aplicar import aparencia

OPACIDADE_DO_FUNDO, OPACIDADE_DA_HACHURA = 0.10, 0.45


class SombraDosRuins(pg.GraphicsObject):
    """A hachura numa faixa. ``intervalos()``: os trechos, no tempo da vista."""

    so_na_tela = True
    sem_valores = True

    def __init__(self, intervalos: Callable[[], Iterable[tuple[float, float]]]):
        super().__init__()
        self.intervalos = intervalos
        self.setZValue(-20)  # atrás dos traços
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def viewRangeChanged(self) -> None:
        self.prepareGeometryChange()
        self.update()

    def viewTransformChanged(self) -> None:
        self.viewRangeChanged()

    def boundingRect(self) -> QRectF:
        return self.viewRect() or QRectF()

    def paint(self, pintor, *_args) -> None:
        r = self.boundingRect()
        visiveis = [(max(a, r.left()), min(b, r.right())) for a, b in self.intervalos()]
        visiveis = [(a, b) for a, b in visiveis if b >= a]
        if not visiveis:
            return
        fundo, hachura = QColor(aparencia().tema.aviso), QColor(aparencia().tema.aviso)
        fundo.setAlphaF(OPACIDADE_DO_FUNDO)
        hachura.setAlphaF(OPACIDADE_DA_HACHURA)
        para_a_tela = pintor.transform()
        pintor.save()
        pintor.resetTransform()  # a hachura em pixels, e não esticada com o zoom
        for a, b in visiveis:
            na_tela = para_a_tela.mapRect(QRectF(a, r.top(), b - a, r.height()))
            na_tela.setWidth(max(na_tela.width(), 2.0))  # um trecho mais estreito que um pixel ainda aparece
            pintor.fillRect(na_tela, fundo)
            pintor.fillRect(na_tela, QBrush(hachura, Qt.BrushStyle.BDiagPattern))
        pintor.restore()


class SombrasDosRuins:
    """As hachuras das faixas de uma vista. ``intervalos(caixa)``: os trechos dos traços daquela faixa."""

    def __init__(self, intervalos: Callable[[pg.ViewBox], list[tuple[float, float]]]):
        self._intervalos = intervalos
        self._itens: list[SombraDosRuins] = []

    def por_nas(self, caixas: Iterable[pg.ViewBox]) -> None:
        """Uma hachura em cada caixa com trechos ruins (as faixas ou as marcas mudaram); sem nenhum, nenhuma."""
        for item in self._itens:
            if isValid(item) and (caixa := item.getViewBox()) is not None:
                caixa.removeItem(item)
        self._itens = []
        for caixa in caixas:
            if self._intervalos(caixa):
                item = SombraDosRuins(lambda caixa=caixa: self._intervalos(caixa))
                caixa.addItem(item, ignoreBounds=True)
                self._itens.append(item)


__all__ = ["SombraDosRuins", "SombrasDosRuins"]
