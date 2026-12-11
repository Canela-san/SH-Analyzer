"""A mira ligada (docs/gui-melhorias.md, 10.1): o instante sob o mouse numa faixa da vista de tempo aparece como uma
linha fina nas outras faixas e nas vistas ligadas a ela no tempo (as bandas, o espectrograma, a qualidade, os
eventos). Só na tela: os valores sob o mouse não a leem, e a figura não a desenha."""

from __future__ import annotations

import pyqtgraph as pg
from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QColor
from shiboken6 import isValid

from ..tema.aplicar import aparencia
from ..tema.tokens import Tema
from ..utilidades_do_qt import so_na_tela


class Mira(QObject):
    """As linhas da mira, uma por caixa, criadas quando preciso."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._linhas: dict[pg.ViewBox, pg.InfiniteLine] = {}
        self._caneta = self._caneta_do_tema(aparencia().tema)

    @staticmethod
    def _caneta_do_tema(t: Tema):
        cor = QColor(t.texto2)
        cor.setAlphaF(0.55)
        return pg.mkPen(cor, width=1, style=Qt.PenStyle.DashLine)

    def mostrar(self, x: float | None, exceto: pg.ViewBox | None, caixas) -> None:
        """A linha em ``x`` em cada caixa de ``caixas`` (menos ``exceto``, a do mouse); ``None`` apaga todas."""
        caixas = [c for c in caixas if c is not None and isValid(c)]
        for caixa in [c for c in self._linhas if c not in caixas or not isValid(c)]:
            linha = self._linhas.pop(caixa)
            if isValid(linha) and isValid(caixa):
                caixa.removeItem(linha)
        for caixa in caixas:
            linha = self._linhas.get(caixa)
            if x is None or caixa is exceto:
                if linha is not None and isValid(linha):
                    linha.hide()
                continue
            if linha is None or not isValid(linha):
                linha = pg.InfiniteLine(x, angle=90, movable=False, pen=self._caneta)
                linha.setZValue(30)
                so_na_tela(linha, sem_valores=True)
                caixa.addItem(linha, ignoreBounds=True)
                self._linhas[caixa] = linha
            linha.setValue(x)
            linha.show()

    def aplicar_tema(self, t: Tema) -> None:
        self._caneta = self._caneta_do_tema(t)
        for linha in self._linhas.values():
            if isValid(linha):
                linha.setPen(self._caneta)


__all__ = ["Mira"]
