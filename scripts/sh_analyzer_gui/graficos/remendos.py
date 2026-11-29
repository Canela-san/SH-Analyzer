"""Os remendos no PyQtGraph, enquanto a correção não sai numa versão dele (docs/gui-melhorias.md, seção 7).

**O ``downsample``** (``pyqtgraph.functions``): a redução das imagens grandes (o mapa de bandas de 1 h, 18 000
janelas, liga o ``setAutoDownsample``) muda a forma do vetor com ``d1.shape = ...``, que o NumPy 2.5 depreciou e uma
versão futura vai recusar (as bandas parariam de desenhar). O remendo é a mesma conta com o ``reshape``, e só entra
enquanto o código do PyQtGraph ainda tem a linha depreciada: atualizado o PyQtGraph, ele sai sozinho.
"""

from __future__ import annotations

import inspect

import numpy as np
import pyqtgraph.functions as fn

LINHA_DEPRECIADA = "d1.shape = tuple(s)"


def _downsample(data, n, axis=0, nanPolicy="propagate"):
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


def remendar() -> None:
    if fn.downsample is not _downsample and precisa_do_remendo():
        fn.downsample = _downsample
