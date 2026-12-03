"""A grade de leitura (docs/gui-plano-v1.1.md, B.4): linhas para ler os valores sem pôr o mouse em cima.

A :class:`~.faixa.GradeDoTema` (as linhas fracas nas marcas principais, sempre ligadas) fica como está; esta é a que o
usuário liga pelo botão Grade (**G**) de qualquer gráfico, em três estados (o G passa por eles):

* **desligada** (o padrão ao abrir);
* **horizontais:** as linhas de nível (Y constante), a principal em cada marca com número, na cor ``grade_forte`` do
  tema (mais forte que a do tema), e as secundárias, do nível de marcas de baixo, tracejadas;
* **completa:** e as verticais (o tempo, a frequência), principais e secundárias. Na frequência log, as secundárias
  são as de 2 a 9 de cada década, a grade clássica de ler espectro.

As linhas são calculadas uma vez por mudança da vista (como na ``GradeDoTema``), e o retângulo do item é o da faixa
de agora (``retangulo_da_vista``: o ``viewRect`` do PyQtGraph pode chegar velho). Num gráfico de imagem (o
espectrograma, as bandas), a grade fica por cima da imagem; nos outros, atrás das curvas.
"""

from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QLineF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from ..tema.aplicar import aparencia
from ..tema.tokens import Tema
from .traco_lod import retangulo_da_vista

DESLIGADA, HORIZONTAIS, COMPLETA = 0, 1, 2
MODOS = (DESLIGADA, HORIZONTAIS, COMPLETA)
DECADAS_COM_SECUNDARIA = 8          # mais décadas que isso à vista: as linhas de 2 a 9 viram um borrão
LINHAS_NO_MAXIMO = 400               # por eixo e por nível (um eixo de 1 a 10⁹ não trava a pintura)


def _niveis_lineares(eixo: pg.AxisItem, inicio: float, fim: float, pixels: float) -> tuple[np.ndarray, np.ndarray]:
    """As posições das marcas principais e das secundárias de um eixo linear, pelo espaçamento do próprio eixo."""
    if not (math.isfinite(inicio) and math.isfinite(fim)) or fim <= inicio:
        return np.empty(0), np.empty(0)
    niveis = eixo.tickSpacing(inicio, fim, max(pixels, 1.0))
    saida = []
    for espacamento, deslocamento in niveis[:2]:
        primeiro = math.ceil((inicio - deslocamento) / espacamento) * espacamento + deslocamento
        n = int((fim - primeiro) / espacamento) + 1
        saida.append((espacamento, primeiro + espacamento * np.arange(max(0, min(n, LINHAS_NO_MAXIMO)))))
    if not saida:
        return np.empty(0), np.empty(0)
    principal = saida[0][1]
    if len(saida) < 2:
        return principal, np.empty(0)
    espacamento, secundarias = saida[0][0], saida[1][1]
    fracao = secundarias / espacamento
    repetida = np.abs(fracao - np.round(fracao)) * espacamento < saida[1][0] * 0.01
    return principal, secundarias[~repetida]


def _niveis_log(inicio: float, fim: float) -> tuple[np.ndarray, np.ndarray]:
    """No eixo log (as posições são o log₁₀ do valor): as décadas e, com poucas à vista, as de 2 a 9."""
    if not (math.isfinite(inicio) and math.isfinite(fim)) or fim <= inicio:
        return np.empty(0), np.empty(0)
    decadas = np.arange(math.floor(inicio), math.ceil(fim) + 1, dtype=float)[:LINHAS_NO_MAXIMO]
    principal = decadas[(decadas >= inicio) & (decadas <= fim)]
    if len(decadas) > DECADAS_COM_SECUNDARIA + 1:
        return principal, np.empty(0)
    secundarias = (decadas[:, None] + np.log10(np.arange(2, 10))[None, :]).ravel()
    return principal, secundarias[(secundarias >= inicio) & (secundarias <= fim)]


def niveis_do_eixo(eixo: pg.AxisItem, inicio: float, fim: float, pixels: float) -> tuple[np.ndarray, np.ndarray]:
    """As posições (na unidade da vista) das linhas principais e das secundárias de ``eixo`` entre ``inicio`` e
    ``fim``, com a conversão do eixo (a escala própria de um traço: ``EixoDoTema.conversao``)."""
    if getattr(eixo, "logMode", False):
        return _niveis_log(inicio, fim)
    k, c = getattr(eixo, "conversao", (1.0, 0.0))
    principal, secundarias = _niveis_lineares(eixo, (inicio - c) / k, (fim - c) / k, pixels)
    return k * principal + c, k * secundarias + c


class GradeDeLeitura(pg.GraphicsObject):
    """A grade de leitura de uma caixa (ver o começo do arquivo). ``definir_modo`` liga e desliga."""

    def __init__(self, eixo_x: pg.AxisItem, eixo_y: pg.AxisItem):
        super().__init__()
        self._eixo_x, self._eixo_y = eixo_x, eixo_y
        self.modo = DESLIGADA
        self._cor = QColor(aparencia().tema.grade_forte)
        self._chave = None
        self._principais: list[QLineF] = []
        self._secundarias: list[QLineF] = []
        self.setZValue(-90)                   # acima da grade do tema (-100), atrás das curvas
        self.so_na_tela = True                # a figura tem a grade dela (o estilo)
        self.hide()
        for eixo in (eixo_x, eixo_y):
            sinal = getattr(eixo, "conversaoMudou", None)
            if sinal is not None:
                sinal.connect(self._mudou)

    def definir_modo(self, modo: int) -> None:
        if modo not in MODOS:
            raise ValueError(f"modo da grade inválido: {modo!r}")
        self.modo = modo
        self._chave = None
        self.setVisible(modo != DESLIGADA)
        self.update()

    def por_cima(self, acima: bool) -> None:
        """Por cima de tudo (num gráfico de imagem) ou atrás das curvas."""
        self.setZValue(15 if acima else -90)

    def aplicar_tema(self, t: Tema) -> None:
        self._cor = QColor(t.grade_forte)
        self.update()

    def _mudou(self, *_) -> None:
        self._chave = None
        self.update()

    def viewRangeChanged(self):
        self.prepareGeometryChange()
        self.update()

    def boundingRect(self) -> QRectF:
        r = retangulo_da_vista(self)
        return QRectF() if r is None else r

    def _calcular(self, vb: pg.ViewBox) -> None:
        (x0, x1), (y0, y1) = vb.viewRange()
        conversoes = tuple(getattr(e, "conversao", None) for e in (self._eixo_x, self._eixo_y))
        logs = (getattr(self._eixo_x, "logMode", False), getattr(self._eixo_y, "logMode", False))
        chave = (x0, x1, y0, y1, vb.width(), vb.height(), conversoes, logs, self.modo)
        if chave == self._chave:
            return
        self._chave = chave
        py, sy = niveis_do_eixo(self._eixo_y, y0, y1, vb.height())
        self._principais = [QLineF(x0, y, x1, y) for y in py]
        self._secundarias = [QLineF(x0, y, x1, y) for y in sy]
        if self.modo == COMPLETA:                     # as verticais só no segundo estado (nem calculadas antes)
            px, sx = niveis_do_eixo(self._eixo_x, x0, x1, vb.width())
            self._principais += [QLineF(x, y0, x, y1) for x in px]
            self._secundarias += [QLineF(x, y0, x, y1) for x in sx]

    @property
    def linhas(self) -> tuple[list[QLineF], list[QLineF]]:
        """As linhas principais e as secundárias do último desenho (para os testes)."""
        vb = self.getViewBox()
        if vb is not None:
            self._calcular(vb)
        return self._principais, self._secundarias

    def paint(self, p: QPainter, *args) -> None:
        vb = self.getViewBox()
        if vb is None or self.modo == DESLIGADA:
            return
        self._calcular(vb)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        caneta = QPen(self._cor, 1.0)
        caneta.setCosmetic(True)
        p.setPen(caneta)
        p.drawLines(self._principais)
        if self._secundarias:
            fraca = QColor(self._cor)
            fraca.setAlphaF(0.75)
            tracejada = QPen(fraca, 1.0, Qt.PenStyle.DashLine)
            tracejada.setCosmetic(True)
            p.setPen(tracejada)
            p.drawLines(self._secundarias)


__all__ = ["COMPLETA", "DESLIGADA", "GradeDeLeitura", "HORIZONTAIS", "MODOS", "niveis_do_eixo"]
