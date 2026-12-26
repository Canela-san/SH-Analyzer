"""O ímã ligado a uma vista (docs/plan-v1.5.md, IMA-01 a IMA-04): junta os pontos da onda (os da vista, por uma
:class:`FonteDePontos`) e os dos desenhos (os da camada de anotações), pergunta ao motor (``ima.py``) qual deles o mouse
pega e mostra a marca, a etiqueta e a curva de referência (``guias.py``).

Os cursores, as ferramentas de anotação, as alças e o recorte chamam :meth:`ImaDaVista.pegar` com o ponto do mouse, e
:meth:`ImaDaVista.soltar` quando o gesto acaba.

* **O Ctrl** inverte só naquele gesto: desliga o ímã ligado, e liga o desligado.
* **O Tab** passa ao próximo candidato, com o gesto em andamento (:meth:`ImaDaVista.vigiar`).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any, Protocol

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QTransform
from shiboken6 import isValid

from .. import idioma
from ..idioma import N_
from . import pontos_do_desenho as pd
from .ajustes_do_ima import DaVista, ajustes
from .guias import CurvaDeReferencia, MarcaDoIma
from .ima import Ima, Pego, Pontos

Grupo = tuple[str, np.ndarray, np.ndarray, tuple[str, ...]]
"""Os pontos de um tipo, nas unidades da caixa: o tipo, o x, o y e os rótulos (um por ponto, ou um só)."""

ROTULOS_DOS_DESENHOS = {
    "ponta": N_("ponta"),
    "canto": N_("canto"),
    "meio": N_("meio"),
    "centro": N_("centro"),
    "quadrante": N_("quadrante"),
    "intersecao": N_("interseção"),
    "perpendicular": N_("perpendicular"),
    "tangente": N_("tangente"),
    "proximo": N_("no desenho"),
}
SEM_MODIFICADOR = Qt.KeyboardModifier.NoModifier


class FonteDePontos(Protocol):
    """Os pontos do sinal de uma vista."""

    def preparar(self) -> None:
        """O ímã vai ser usado: calcular o que falta, em segundo plano."""

    def pontos(self, caixa: pg.ViewBox, x0: float, x1: float, ajuste: DaVista, so_x: bool = False) -> Iterable[Grupo]:
        """Os pontos ligados no ``ajuste`` entre ``x0`` e ``x1`` (nas unidades da caixa). ``so_x``: para um cursor."""
        ...

    def curva(self, caixa: pg.ViewBox, pego: Pego) -> tuple[Callable, object] | None:
        """A curva de quem é o ponto (``y = f(x)``) e a chave dela, ou ``None``."""
        ...

    def posicoes(self, caixa: pg.ViewBox | None, ajuste: DaVista) -> np.ndarray:
        """O x de todos os pontos ligados que já se conhecem (Alt e as setas)."""
        ...


class ImaDaVista(QObject):
    """``tipo``: o da vista, para os ajustes ("tempo", "espectro"). ``camada(caixa)``: a das anotações."""

    def __init__(
        self,
        tipo: str,
        fonte: FonteDePontos,
        camada: Callable[[pg.ViewBox], Any] = lambda _caixa: None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.tipo, self.fonte, self.camada = tipo, fonte, camada
        self.ima = Ima()
        self._gesto: tuple[QPointF, Callable[[], None] | None] | None = None
        self._base = 0  # em pegar_um_de: qual dos pontos do desenho grudou por último
        self._marca: MarcaDoIma | None = None
        self._curva: CurvaDeReferencia | None = None
        ajustes().mudou.connect(self._ajustes_mudaram)

    @property
    def ajuste(self) -> DaVista:
        return ajustes().da_vista(self.tipo)

    @property
    def pego(self) -> Pego | None:
        return self.ima.pego

    @staticmethod
    def vale(modificadores=SEM_MODIFICADOR) -> bool:
        """Se o ímã pega neste gesto: o da chave, invertido com o Ctrl."""
        return ajustes().ligado != bool(modificadores & Qt.KeyboardModifier.ControlModifier)

    def _ajustes_mudaram(self) -> None:
        if isValid(self):
            self.soltar()
            if ajustes().ligado:
                self.fonte.preparar()

    # ------------------------------------------------------------------ pegar e soltar

    def pegar(
        self,
        caixa: pg.ViewBox,
        na_cena: QPointF,
        modificadores=SEM_MODIFICADOR,
        *,
        so_x: bool = False,
        exceto: Iterable[str] = (),
        de: QPointF | None = None,
        refazer: Callable[[], None] | None = None,
        extra: Callable[[Pego], str] | None = None,
    ) -> Pego | None:
        """O ponto que o mouse em ``na_cena`` pega, com a marca na tela; ``None``: nenhum (ou o ímã não vale). ``so_x``:
        um cursor, ou uma medida no tempo. ``exceto``: os ids das anotações que não contam (as que se movem). ``de``:
        de onde sai a linha que se desenha. ``refazer()``: refaz o gesto com o mesmo mouse (o Tab trocou o ponto).
        ``extra(pego)``: mais uma linha na etiqueta."""
        if not self.vale(modificadores):
            self.soltar()
            return None
        self.fonte.preparar()
        pontos = self._pontos(caixa, na_cena, so_x, exceto, de)
        pego = self.ima.escolher(pontos, na_cena.x(), na_cena.y(), ajustes().raio, so_x)
        self._gesto = (QPointF(na_cena), refazer)
        self._mostrar(caixa, pego, extra)
        return pego

    def no_x(self, caixa: pg.ViewBox, x: float, modificadores=SEM_MODIFICADOR, *, marcar: bool = True, **como) -> float:
        """O ``x`` (na unidade da caixa) de um cursor ou de uma borda, já no ponto que o ímã pega. ``marcar=False``: sem
        a marca na tela (a outra ponta de um arrasto)."""
        na_cena = QPointF(self.transformacao(caixa).map(QPointF(x, 0.0)).x(), 0.0)
        if marcar:
            pego = self.pegar(caixa, na_cena, modificadores, so_x=True, **como)
        elif self.vale(modificadores):
            pego = Ima().escolher(self._pontos(caixa, na_cena, True, (), None), na_cena.x(), 0.0, ajustes().raio, True)
        else:
            pego = None
        return x if pego is None else pego.x

    def pegar_um_de(
        self,
        caixa: pg.ViewBox,
        na_cena: Sequence[QPointF],
        modificadores=SEM_MODIFICADOR,
        *,
        exceto: Iterable[str] = (),
    ) -> tuple[Pego, int] | None:
        """Um desenho que se move: o ponto dele (dos ``na_cena``) que fica mais perto de um ponto do ímã, e qual é."""
        if not self.vale(modificadores) or not na_cena:
            self.soltar()
            return None
        self.fonte.preparar()
        melhor: tuple[float, Pego, int] | None = None
        for i, p in enumerate(na_cena):
            pego = Ima().escolher(self._pontos(caixa, p, False, exceto, None), p.x(), p.y(), ajustes().raio)
            if pego is None:
                continue
            d = (pego.x_px - p.x()) ** 2 + (pego.y_px - p.y()) ** 2 - (9.0 if i == self._base else 0.0)
            if melhor is None or d < melhor[0]:
                melhor = (d, pego, i)
        if melhor is None:
            self.soltar()
            return None
        _d, pego, self._base = melhor
        self.ima.pego = pego
        self._mostrar(caixa, pego, None)
        return pego, self._base

    def soltar(self) -> None:
        """O gesto acabou (ou o mouse saiu de perto de tudo): a marca e a curva somem."""
        self.ima.soltar()
        self._gesto = None
        for item in (self._marca, self._curva):
            if item is not None and isValid(item):
                item.esconder() if isinstance(item, CurvaDeReferencia) else item.hide()

    def proxima_posicao(self, caixa: pg.ViewBox | None, x: float, sentido: int) -> float | None:
        """O x do ponto seguinte a ``x`` (Alt e as setas): o primeiro à direita (``sentido`` > 0) ou à esquerda."""
        self.fonte.preparar()
        xs = np.unique(self.fonte.posicoes(caixa, self.ajuste))
        folga = 1e-9 * max(abs(x), 1e-9)
        xs = xs[xs > x + folga] if sentido > 0 else xs[xs < x - folga][::-1]
        return float(xs[0]) if len(xs) else None

    # ------------------------------------------------------------------ os pontos

    @staticmethod
    def transformacao(caixa: pg.ViewBox) -> QTransform:
        """Das unidades da caixa para os pixels da cena."""
        if getattr(caixa, "_matrixNeedsUpdate", False):
            caixa.updateMatrix()
        return caixa.childGroup.sceneTransform()

    def _pontos(self, caixa, na_cena: QPointF, so_x: bool, exceto, de: QPointF | None) -> list[Pontos]:
        t, raio, ajuste = self.transformacao(caixa), ajustes().raio, self.ajuste
        if not t.m11() or not t.m22():
            return []
        de_x, ate_x = sorted(((na_cena.x() + d * raio - t.dx()) / t.m11()) for d in (-1.0, 1.0))
        saida = [
            Pontos(tipo, x * t.m11() + t.dx(), y * t.m22() + t.dy(), x, y, rotulos)
            for tipo, x, y, rotulos in self.fonte.pontos(caixa, de_x, ate_x, ajuste, so_x)
            if len(x)
        ]
        camada = self.camada(caixa)
        if camada is None:
            return saida
        formas = camada.formas(frozenset(exceto))
        if so_x:
            pontas = [f.pontos[k] for f in formas for k in ("ponta", "canto", "centro") if k in f.pontos]
            achados = {"ponta": np.concatenate(pontas)} if pontas and "pontas" in ajuste.pontos else {}
        else:
            achados = pd.pontos_perto(
                formas,
                na_cena.x(),
                na_cena.y(),
                raio,
                ajuste.pontos & pd.GRUPOS.keys(),
                None if de is None else (de.x(), de.y()),
            )
        for tipo, p in achados.items():
            x_px, y_px = p[:, 0], p[:, 1]
            rotulo = (idioma.t(ROTULOS_DOS_DESENHOS[tipo]),)
            saida.append(Pontos(tipo, x_px, y_px, (x_px - t.dx()) / t.m11(), (y_px - t.dy()) / t.m22(), rotulo))
        return saida

    # ------------------------------------------------------------------ a marca

    def _mostrar(self, caixa: pg.ViewBox, pego: Pego | None, extra: Callable[[Pego], str] | None) -> None:
        if pego is None:
            for item in (self._marca, self._curva):
                if item is not None and isValid(item):
                    item.hide()
            return
        marca = self._na_caixa(caixa, self._marca, MarcaDoIma)
        self._marca = marca
        retangulo = caixa.mapRectToScene(caixa.boundingRect())
        y_px = pego.y_px if np.isfinite(pego.y_px) else retangulo.center().y()
        y = pego.y if np.isfinite(pego.y) else float(caixa.mapSceneToView(QPointF(pego.x_px, y_px)).y())
        texto = pego.rotulo
        if extra is not None and (mais := extra(pego)):
            texto = f"{texto}\n{mais}"
        marca.mostrar(pego.x, y, pego.simbolo, texto, QPointF(pego.x_px, y_px), retangulo)
        curva = self.fonte.curva(caixa, pego)
        if curva is not None:
            desenho = self._curva = self._na_caixa(caixa, self._curva, CurvaDeReferencia)
            desenho.mostrar(*curva)
        elif self._curva is not None and isValid(self._curva):
            self._curva.esconder()

    @staticmethod
    def _na_caixa(caixa: pg.ViewBox, item, classe):
        """O ``item`` na ``caixa`` (criado, ou trazido da outra faixa)."""
        if item is not None and isValid(item) and item.getViewBox() is caixa:
            return item
        if item is not None and isValid(item) and item.getViewBox() is not None:
            item.getViewBox().removeItem(item)
        item = classe()
        caixa.addItem(item, ignoreBounds=True)
        return item

    # ------------------------------------------------------------------ o Tab

    def vigiar(self, *widgets) -> None:
        """Ouve o Tab nos ``widgets`` da vista (a vista e o gráfico)."""
        for w in widgets:
            w.installEventFilter(self)

    def eventFilter(self, _objeto, evento) -> bool:
        if evento.type() == QEvent.Type.KeyPress and evento.key() == Qt.Key.Key_Tab:
            return self.proximo()
        return False

    def proximo(self) -> bool:
        """O Tab: o próximo candidato sob o mouse, com o gesto refeito. ``False``: não havia outro."""
        if self._gesto is None or self.ima.quantos < 2:
            return False
        ponto, refazer = self._gesto
        self.ima.proximo(ponto.x(), ponto.y())
        if refazer is not None:
            refazer()
        return True


__all__ = ["FonteDePontos", "Grupo", "ImaDaVista"]
