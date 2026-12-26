"""As colunas da envoltória em pixels do dispositivo: uma por pixel, do mínimo ao máximo dela.

Uma linha vertical por coluna escreve na memória de cima a baixo, o pior jeito: a captura inteira a 200 % levava 15 ms por
traço. Um polígono só, com o contorno em degraus de um pixel, pinta os mesmos pixels linha a linha, na metade do tempo. Mas
ele custa pelos degraus: quando o contorno sobe e desce muito de uma coluna para a outra (o zoom do meio, com poucos ciclos
na tela), as linhas verticais ganham. :func:`em_degraus` escolhe.
"""

from __future__ import annotations

import numpy as np
from pyqtgraph import functions as fn
from PySide6.QtGui import QPainterPath

DEGRAUS_POR_PIXEL = 0.04
"""O polígono compensa enquanto o sobe e desce do contorno não passa disto da área das colunas (medido em 26/12/2026)."""
FORA = 1 << 14
"""O que passa muito da tela é cortado: os números do rasterizador do Qt não vão além."""


def em_degraus(x: np.ndarray, alto: np.ndarray, baixo: np.ndarray, sempre: bool = False) -> QPainterPath | None:
    """O contorno das colunas em ``x``, de ``alto`` a ``baixo`` (``alto <= baixo``: o y desce na tela), em pixels.
    ``None``: melhor uma linha por coluna (``sempre`` não pergunta)."""
    if len(x) < 2 or not (np.isfinite(alto).all() and np.isfinite(baixo).all()):
        return None
    coluna = np.floor(x).astype(np.int64)
    topo = np.floor(np.clip(alto, -FORA, FORA))
    base = np.floor(np.clip(baixo, -FORA, FORA)) + 1.0
    passos = np.diff(coluna)
    if not sempre:
        sobe_e_desce = float(np.abs(np.diff(topo)).sum() + np.abs(np.diff(base)).sum())
        if sobe_e_desce > DEGRAUS_POR_PIXEL * float((base - topo).sum()):
            return None
    if (passos <= 0).any():  # duas colunas no mesmo pixel: o pixel vai de um extremo ao outro das duas
        primeiras = np.flatnonzero(np.r_[True, passos > 0])
        topo, base = np.minimum.reduceat(topo, primeiras), np.maximum.reduceat(base, primeiras)
        coluna = coluna[primeiras]
    bordas = np.r_[coluna, coluna[-1] + 1].astype(np.float64)
    ida = np.repeat(bordas, 2)[1:-1]
    xs = np.concatenate([ida, ida[::-1]])
    ys = np.concatenate([np.repeat(topo, 2), np.repeat(base, 2)[::-1]])
    caminho = fn.arrayToQPath(xs, ys, connect="all", finiteCheck=False)
    caminho.closeSubpath()
    return caminho


__all__ = ["em_degraus"]
