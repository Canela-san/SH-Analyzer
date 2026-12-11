"""Os remendos no PyQtGraph, enquanto a correção não sai numa versão dele (docs/gui-melhorias.md, seção 7).

**O ``downsample``** (``pyqtgraph.functions``): a redução das imagens grandes (o mapa de bandas de 1 h, 18 000
janelas, liga o ``setAutoDownsample``) muda a forma do vetor com ``d1.shape = ...``, que o NumPy 2.5 depreciou e uma
versão futura vai recusar (as bandas parariam de desenhar). O remendo é a mesma conta com o ``reshape``, e só entra
enquanto o código do PyQtGraph ainda tem a linha depreciada: atualizado o PyQtGraph, ele sai sozinho.

**A cena de cada gráfico sem o índice BSP** (``GraphicsView``, :func:`ajustar_grafico`): o Qt indexa os itens de
uma cena numa árvore BSP, boa para milhares de itens parados. Nos gráficos, os itens mudam de retângulo a cada zoom (o
traço cortado na vista, a grade, as linhas dos harmônicos), e um item reindexado fora de hora deixa de ser pintado em
parte da tela até a próxima repintura inteira. O Qt recomenda o ``NoIndex`` para as cenas que mudam sempre; com as
poucas dezenas de itens de um gráfico, a busca linear não custa nada (docs/gui-plano-v1.1.md, A.2, a H3).

**Com o OpenGL, a repintura inteira:** o ``QOpenGLWidget`` como viewport com as repinturas parciais
(``MinimalViewportUpdate``, o padrão do PyQtGraph) é uma causa conhecida de área velha e de pisca; com ele ligado,
cada quadro repinta o gráfico inteiro (``FullViewportUpdate``), o que a placa de vídeo faz de graça (a H5).

**A escala nova antes da pintura** (``ViewBox.updateViewRange``): o PyQtGraph a aplicava no meio da pintura, e cada passo
de um arrasto pintava o gráfico duas vezes (``antes_da_pintura.py``).
"""

from __future__ import annotations

import inspect
from typing import Any

import numpy as np
import pyqtgraph as pg
import pyqtgraph.functions as fn
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView

from .antes_da_pintura import ajustar_antes_de_pintar

LINHA_DEPRECIADA = "d1.shape = tuple(s)"


def _downsample(data, n: Any, axis: Any = 0, nanPolicy="propagate"):
    """O ``pyqtgraph.functions.downsample`` 0.14, com o ``reshape`` no lugar de mudar a forma do vetor."""
    if hasattr(axis, "__len__"):
        if not hasattr(n, "__len__"):
            n = [n] * len(axis)
        for i in range(len(axis)):
            data = _downsample(data, n[i], axis[i], nanPolicy=nanPolicy)
        return data
    if n <= 1:
        return data
    pontos = int(data.shape[axis] / n)
    forma = list(data.shape)
    forma[axis] = pontos
    forma.insert(axis + 1, n)
    fatia = [slice(None)] * data.ndim
    fatia[axis] = slice(0, pontos * n)
    d1 = data[tuple(fatia)].reshape(tuple(forma))
    if nanPolicy == "propagate":
        return d1.mean(axis + 1)
    if nanPolicy == "omit":
        return np.nanmean(d1, axis + 1)
    raise ValueError(f"Keyword argument {nanPolicy=} must be one of {'propagate', 'omit'}.")


def precisa_do_remendo() -> bool:
    try:
        return LINHA_DEPRECIADA in inspect.getsource(fn.downsample)
    except (OSError, TypeError):
        return False


def ajustar_grafico(grafico: pg.GraphicsView) -> None:
    """A cena sem o índice BSP e, com o OpenGL, a repintura inteira (ver o começo do arquivo)."""
    cena = grafico.scene()
    if cena is not None and cena.itemIndexMethod() != QGraphicsScene.ItemIndexMethod.NoIndex:
        cena.setItemIndexMethod(QGraphicsScene.ItemIndexMethod.NoIndex)
    com_opengl = type(grafico.viewport()).__name__ != "QWidget"  # o GraphicsViewGLWidget do PyQtGraph
    grafico.setViewportUpdateMode(
        QGraphicsView.ViewportUpdateMode.FullViewportUpdate
        if com_opengl
        else QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate
    )


_iniciar_original = pg.GraphicsView.__init__
_usar_opengl_original = pg.GraphicsView.useOpenGL


def _iniciar(self, *args, **kwargs):
    _iniciar_original(self, *args, **kwargs)
    ajustar_grafico(self)


def _usar_opengl(self, b=True):
    _usar_opengl_original(self, b)
    if self.scene() is not None:  # o __init__ chama antes de ter a cena: o ajuste vem depois dele
        ajustar_grafico(self)


_mudar_a_faixa_original = pg.ViewBox.updateViewRange


def _mudar_a_faixa(self, *args, **kwargs):
    _mudar_a_faixa_original(self, *args, **kwargs)
    if self._matrixNeedsUpdate and self.scene() is not None:
        ajustar_antes_de_pintar(self)


def remendar() -> None:
    if pg.ViewBox.updateViewRange is not _mudar_a_faixa:
        pg.ViewBox.updateViewRange = _mudar_a_faixa
    if fn.downsample is not _downsample and precisa_do_remendo():
        fn.downsample = _downsample
    if pg.GraphicsView.__init__ is not _iniciar:
        pg.GraphicsView.__init__ = _iniciar
        pg.GraphicsView.useOpenGL = _usar_opengl
