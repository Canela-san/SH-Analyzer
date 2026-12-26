"""A seleção de um trecho do tempo no gráfico (a edição dos dados, DAD-01): duas bordas que se arrastam e o resto do
gráfico esmaecido, em todas as faixas da vista. Só na tela: a figura não a desenha.

Com a seleção ligada, arrastar no gráfico (``CaixaComEscalas.selecionando``) desenha um trecho novo, e a roda e o botão do
meio continuam a andar e a ampliar."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

import pyqtgraph as pg
from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from ..tema.aplicar import aparencia
from ..tema.tokens import Tema
from .escalas import CaixaComEscalas

if TYPE_CHECKING:
    from .ima_da_vista import ImaDaVista

OPACIDADE_DO_RESTO = 0.66


class _Resto(pg.GraphicsObject):
    """O que fica de fora do trecho, coberto com a cor do fundo do gráfico: os dados aparecem apagados."""

    so_na_tela = True
    sem_valores = True

    def __init__(self, a: float, b: float, cor: QColor):
        super().__init__()
        self.a, self.b, self.cor = a, b, cor
        self.setZValue(15)  # acima dos traços e das anotações, abaixo dos cursores
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def definir(self, a: float, b: float) -> None:
        """O trecho andou: só as faixas por onde as bordas passaram se pintam de novo (o gráfico inteiro, com 8 traços,
        custa ~25 ms)."""
        r = self.boundingRect()
        for antes, agora in ((self.a, a), (self.b, b)):
            if antes != agora:
                self.update(QRectF(min(antes, agora), r.top(), abs(agora - antes), r.height()))
        self.a, self.b = a, b

    def viewRangeChanged(self) -> None:
        self.prepareGeometryChange()
        self.update()

    def viewTransformChanged(self) -> None:
        self.viewRangeChanged()

    def boundingRect(self) -> QRectF:
        return self.viewRect() or QRectF()

    def paint(self, pintor, *_args) -> None:
        r = self.boundingRect()
        a, b = max(r.left(), min(self.a, r.right())), min(r.right(), max(self.b, r.left()))
        pintor.fillRect(QRectF(r.left(), r.top(), a - r.left(), r.height()), self.cor)
        pintor.fillRect(QRectF(b, r.top(), r.right() - b, r.height()), self.cor)


class _Borda(pg.InfiniteLine):
    """Um lado do trecho, com a seta que aponta para fora dele."""

    so_na_tela = True
    sem_valores = True

    def __init__(self, x: float, marca: str):
        super().__init__(x, angle=90, movable=True)
        self.setZValue(40)
        self.addMarker(marca, 0.5, 12)

    @property
    def instante(self) -> float:
        return float(self.getXPos())


class SelecaoDeTrecho(QObject):
    """``mudou()``: o trecho andou (a cada passo do arrasto). ``trecho``: ``(a, b)`` em segundos, ou ``None`` desligada;
    as bordas ficam em ``limites`` (o começo e o fim dos dados)."""

    mudou = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.trecho: tuple[float, float] | None = None
        self.limites = (0.0, 1.0)
        self._caixas: list[CaixaComEscalas] = []
        self._restos: list[_Resto] = []
        self._bordas: list[tuple[_Borda, _Borda]] = []
        self._mexendo = False
        self.ima: ImaDaVista | None = None  # o da vista: as bordas vão aos zeros e aos picos
        aparencia().mudou.connect(self._pintar)

    # ------------------------------------------------------------------ ligar, desligar, pôr nas caixas

    def ligar(self, trecho: tuple[float, float], limites: tuple[float, float]) -> None:
        self.limites = limites
        self.trecho = self._cortar(*trecho)
        self.por_nas(self._caixas)
        self.mudou.emit()

    def desligar(self) -> None:
        self.trecho = None
        self.por_nas(self._caixas)

    def por_nas(self, caixas: Iterable[pg.ViewBox]) -> None:
        """Nas ``caixas`` da vista de agora (as faixas mudaram): o que havia sai, e, ligada, entra de novo."""
        for item in [*self._restos, *(b for par in self._bordas for b in par)]:
            if isValid(item) and item.getViewBox() is not None:
                item.getViewBox().removeItem(item)
        for caixa in self._caixas:
            if isValid(caixa):
                caixa.selecionando = False
                caixa.trechoArrastado.disconnect(self._arrastou)
                caixa.trechoSolto.disconnect(self._largou)
        self._restos, self._bordas = [], []
        self._caixas = [c for c in caixas if isinstance(c, CaixaComEscalas)]
        for caixa in self._caixas:
            caixa.trechoArrastado.connect(self._arrastou)
            caixa.trechoSolto.connect(self._largou)
        if self.trecho is None:
            return
        a, b = self.trecho
        for caixa in self._caixas:
            caixa.selecionando = True
            resto = _Resto(a, b, QColor())
            bordas = _Borda(a, "<|"), _Borda(b, "|>")
            for borda in bordas:
                borda.sigPositionChanged.connect(self._borda_andou)
                borda.sigPositionChangeFinished.connect(self._largou)
                caixa.addItem(borda, ignoreBounds=True)
            caixa.addItem(resto, ignoreBounds=True)
            self._restos.append(resto)
            self._bordas.append(bordas)
        self._pintar()

    # ------------------------------------------------------------------ o trecho

    def _cortar(self, a: float, b: float) -> tuple[float, float]:
        a, b = sorted((float(a), float(b)))
        minimo, maximo = self.limites
        return min(max(a, minimo), maximo), max(min(b, maximo), minimo)

    def definir(self, a: float, b: float) -> None:
        """O trecho de ``a`` a ``b`` (em qualquer ordem), cortado nos limites."""
        if self.trecho is None:
            return
        self.trecho = self._cortar(a, b)
        self._mexendo = True
        try:
            for resto, bordas in zip(self._restos, self._bordas, strict=True):
                resto.definir(*self.trecho)
                for borda, x in zip(bordas, self.trecho, strict=True):
                    borda.setValue(x)
        finally:
            self._mexendo = False
        self.mudou.emit()

    def _borda_andou(self, linha: pg.InfiniteLine) -> None:
        if self._mexendo:
            return
        par = next((p for p in self._bordas if linha in p), None)
        if par is not None:
            x = self._no_ima(linha.getViewBox(), linha.instante)
            a, b = par[0].instante, par[1].instante
            self.definir(*((x, b) if linha is par[0] else (a, x)))

    def _arrastou(self, de: float, para: float) -> None:
        """O arrasto no gráfico: do ponto onde ele começou até o mouse, cada um no ponto que o ímã pega ali."""
        caixa = self.sender()
        self.definir(self._no_ima(caixa, de, marcar=False), self._no_ima(caixa, para))

    def _no_ima(self, caixa, x: float, marcar: bool = True) -> float:
        if self.ima is None or caixa is None:
            return x
        return self.ima.no_x(caixa, x, QApplication.keyboardModifiers(), marcar=marcar)

    def _largou(self, *_) -> None:
        if self.ima is not None:
            self.ima.soltar()

    # ------------------------------------------------------------------ o tema

    def _pintar(self, tema: Tema | None = None) -> None:
        if not isValid(self):
            return
        t = tema if isinstance(tema, Tema) else aparencia().tema
        cor = QColor(t.afundada)
        cor.setAlphaF(OPACIDADE_DO_RESTO)
        for resto in self._restos:
            resto.cor = cor
            resto.update()
        for borda in (b for par in self._bordas for b in par):
            borda.setPen(pg.mkPen(t.acento, width=2))
            borda.setHoverPen(pg.mkPen(t.acento, width=4))


__all__ = ["SelecaoDeTrecho"]
