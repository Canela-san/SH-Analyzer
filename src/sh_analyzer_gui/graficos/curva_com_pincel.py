"""Uma curva de pontos dados (o espectro na frequência logarítmica) com a aparência do traço: a mesma espessura, o mesmo
tracejado e o mesmo contorno do ``TracoLOD``, pelo mesmo pincel (``graficos/pincel_do_traco.py``)."""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QPainter, QPen

from ..dados.aparencia_do_traco import AparenciaDoTraco
from .pincel_do_traco import PincelDoTraco


class CurvaComPincel(pg.PlotCurveItem):
    def __init__(self, nome: str = ""):
        super().__init__()
        self.nome = nome
        self.versao = 0  # os dados mudaram: o desenho guardado não vale
        self._pincel: PincelDoTraco | None = None
        self._nome_na_curva = False

    def definir_aparencia(self, aparencia: AparenciaDoTraco, cor: QColor, fundo: QColor) -> None:
        caneta = QPen(cor, 1.0)
        caneta.setCosmetic(True)
        self.setPen(caneta)
        self._pincel = None if aparencia.simples else PincelDoTraco(aparencia, cor, fundo)
        self._nome_na_curva = aparencia.nome_na_curva
        self.update()

    def setData(self, *args, **kargs) -> None:  # o nome é o do PyQtGraph
        self.versao = getattr(self, "versao", 0) + 1
        super().setData(*args, **kargs)

    def paint(self, p: QPainter, opt, widget) -> None:
        x, y = self.getData()
        if self._pincel is None or x is None or y is None or len(x) < 2:
            super().paint(p, opt, widget)
            return
        self._pincel.pintar_a_curva(p, self, x, y, self.versao)
        if self._nome_na_curva:
            self._pincel.pintar_o_nome(p, self, self._ponta(x, y))

    def _ponta(self, x, y):
        vb = self.getViewBox()
        visivel = self.mapRectFromView(vb.viewRect()) if vb is not None else None
        direita = visivel.right() if visivel is not None else x[-1]
        i = max(int((x <= direita).sum()) - 1, 0)
        return QPointF(float(x[i]), float(y[i]))


__all__ = ["CurvaComPincel"]
