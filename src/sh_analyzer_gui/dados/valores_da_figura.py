"""As conferências dos valores de uma figura (os números, as cores), sem Qt: ``figura.py`` e ``objetos_da_pagina.py``
recusam com elas o que não vale, sempre com a razão."""

from __future__ import annotations

import math
import string


class FiguraInvalida(ValueError):
    """Uma figura, um painel, um objeto ou um estilo que não vale (a mensagem diz por quê)."""


TAMANHO_PT = (4.0, 400.0)
ESPESSURA_PT = (0.1, 10.0)


def no_intervalo(valor, intervalo: tuple[float, float], o_que: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not intervalo[0] <= valor <= intervalo[1]:
        raise FiguraInvalida(f"{o_que} fora de {intervalo[0]:g} a {intervalo[1]:g}: {valor!r}")
    return float(valor)


def prender(valor: float, intervalo: tuple[float, float]) -> float:
    """``valor``, ou o limite do ``intervalo`` que ele passou."""
    return min(max(valor, intervalo[0]), intervalo[1])


def booleano(valor, o_que: str) -> bool:
    if not isinstance(valor, bool):
        raise FiguraInvalida(f"{o_que} tem de ser verdadeiro ou falso: {valor!r}")
    return valor


def cor_em_hexa(valor, o_que: str) -> str:
    """Uma cor ``#rrggbb`` (em minúsculas)."""
    if not (
        isinstance(valor, str) and len(valor) == 7 and valor[0] == "#" and all(c in string.hexdigits for c in valor[1:])
    ):
        raise FiguraInvalida(f"{o_que}: cor inválida {valor!r} (use #rrggbb)")
    return valor.lower()


def numeros(valores, n: int, o_que: str) -> tuple[float, ...]:
    """``n`` números finitos numa tupla."""
    try:
        saida = tuple(float(v) for v in valores)
    except (TypeError, ValueError):
        raise FiguraInvalida(f"{o_que}: {valores!r} não são {n} números") from None
    if len(saida) != n or not all(math.isfinite(v) for v in saida):
        raise FiguraInvalida(f"{o_que}: {valores!r} não são {n} números")
    return saida


__all__ = [
    "ESPESSURA_PT",
    "TAMANHO_PT",
    "FiguraInvalida",
    "booleano",
    "cor_em_hexa",
    "no_intervalo",
    "numeros",
    "prender",
]
