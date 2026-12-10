"""As colunas de pixel de cada curva e a leitura em lotes da redução exata. Parte do desenho das figuras (EST-04; a
página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
from supraharmonicos.api import Cancelado

from ..consulta import Amostras, consultar
from ..piramide import Piramide
from .base import COLUNAS_POR_PIXEL, _Curva


def _envoltoria_nas_colunas(piramide: Piramide, valores: np.ndarray, bordas: np.ndarray):
    """O mínimo e o máximo de cada coluna pela pirâmide (uma consulta de tantas colunas quantas as bordas pedem; a
    coluna mais estreita que um bloco fica com a do bloco vizinho)."""
    n = len(bordas) - 1
    consulta = consultar(piramide, valores, float(bordas[0]), float(bordas[-1]), n)
    if isinstance(consulta, Amostras):
        posicoes = np.searchsorted(bordas, consulta.indices, side="right") - 1
        mn_bloco = mx_bloco = np.asarray(consulta.valores, np.float64)
    else:
        centros = (consulta.bordas[:-1] + consulta.bordas[1:]) / 2
        posicoes = np.searchsorted(bordas, centros, side="right") - 1
        mn_bloco, mx_bloco = consulta.minimos.astype(np.float64), consulta.maximos.astype(np.float64)
    posicoes = np.clip(posicoes, 0, n - 1)
    mn, mx = np.full(n, np.inf), np.full(n, -np.inf)
    np.fmin.at(mn, posicoes, mn_bloco)
    np.fmax.at(mx, posicoes, mx_bloco)
    vazias = mn > mx
    if vazias.any() and not vazias.all():
        cheias = np.flatnonzero(~vazias)
        perto = cheias[np.clip(np.searchsorted(cheias, np.flatnonzero(vazias)), 0, len(cheias) - 1)]
        mn[vazias], mx[vazias] = mn[perto], mx[perto]
    return mn, mx


def _argextremos(
    valores: np.ndarray, bordas: np.ndarray, lote: int, ler: Callable[[int], None] | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """A posição da (primeira) mínima e da (primeira) máxima de cada coluna, lendo as amostras em lotes (de ~``lote``)
    de colunas inteiras. Os NaN não contam; uma coluna só de NaN fica com a primeira posição."""
    n_colunas = len(bordas) - 1
    i_min, i_max = bordas[:-1].copy(), bordas[:-1].copy()
    c = 0
    while c < n_colunas:
        fim = max(int(np.searchsorted(bordas, bordas[c] + lote, side="right")) - 1, c + 1)
        trecho = np.asarray(valores[bordas[c] : bordas[fim]])
        relativas = bordas[c:fim] - bordas[c]
        tamanhos = np.diff(bordas[c : fim + 1])
        coluna = np.repeat(np.arange(fim - c), tamanhos)
        for saida, reduzir in ((i_min, np.fmin), (i_max, np.fmax)):
            extremos_ = reduzir.reduceat(trecho, relativas)
            onde = np.flatnonzero(trecho == np.repeat(extremos_, tamanhos))
            colunas, primeira = np.unique(coluna[onde], return_index=True)
            saida[c + colunas] = bordas[c] + onde[primeira]
        if ler is not None:
            ler(len(trecho))
        c = fim
    return i_min, i_max


def _colunas_e_janela(curva: _Curva) -> tuple[int, int, int, int]:
    """As colunas do eixo na tela (``k0``, ``k1``: os meios pixels) e as posições da janela (``i0``, ``i1``)."""
    eixo = curva.eixo
    xa, xb = sorted(v / curva.fator_x for v in eixo.get_xlim())
    caixa = eixo.get_window_extent()
    k0, k1 = math.floor(caixa.x0 * COLUNAS_POR_PIXEL), math.ceil(caixa.x1 * COLUNAS_POR_PIXEL)
    n = len(curva.valores)
    i0 = max(0, math.floor((xa - curva.x0) / curva.passo) - 1)
    i1 = min(n, math.ceil((xb - curva.x0) / curva.passo) + 2)
    return k0, k1, i0, i1


class _Leitura:
    """A conta do progresso da redução: as amostras que a redução exata vai ler, e as já lidas."""

    def __init__(self, curvas: list[_Curva], *, exato: bool, todos: bool, progresso, cancelado):
        self.progresso, self.cancelado, self.lidas = progresso, cancelado, 0
        self.total = 0
        if exato and not todos:
            for c in curvas:
                if c.desenho_log is None:
                    k0, k1, i0, i1 = _colunas_e_janela(c)
                    if i1 - i0 > 4 * (k1 - k0):
                        self.total += i1 - i0

    def leu(self, n: int) -> None:
        if self.cancelado is not None and self.cancelado():
            raise Cancelado()
        self.lidas += n
        if self.progresso is not None and self.total:
            self.progresso(min(1.0, self.lidas / self.total))
