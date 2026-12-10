"""Os saltos programados do gráfico (docs/master-plan.md, MOV-06): o "ajustar tudo", o "voltar o zoom", o + e o −, o
"ir para o evento" e o "ir para a anotação" levam o intervalo das caixas ao destino em 200 ms (OutCubic), pelo
``tema.movimento``.

O que está sob a mão do usuário não passa por aqui e continua imediato: a roda, o arrasto, o zoom em caixa, as setas e
a propagação dos eixos ligados (que repete o gesto feito numa vista nas outras).

:func:`saltar` não sabe calcular destino nenhum: quem salta faz o salto de sempre (``pular``), e ele lê onde as caixas
foram parar, as devolve ao começo no mesmo passo (nada é pintado no meio) e interpola até lá. Assim o destino é o
exato de sempre, com ou sem animação.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

import pyqtgraph as pg
from shiboken6 import isValid

from ..tema import movimento

NOME = "salto"


def _faixas(vb: pg.ViewBox) -> tuple[tuple[float, float], tuple[float, float]]:
    (x0, x1), (y0, y1) = vb.viewRange()
    return (float(x0), float(x1)), (float(y0), float(y1))


def saltar(caixas: Iterable[pg.ViewBox], pular: Callable[[], object]) -> None:
    """Faz ``pular()`` (que muda o intervalo de ``caixas`` na hora) e anima cada caixa do intervalo de antes ao novo.
    Um salto no meio de outro parte de onde as caixas estão."""
    caixas = [vb for vb in caixas if vb is not None and isValid(vb)]
    if movimento.sem_animacao() or not caixas:
        pular()
        return
    for vb in caixas:
        movimento.parar(vb, NOME)
    inicio = {vb: _faixas(vb) for vb in caixas}
    pular()
    for vb in caixas:
        if not isValid(vb):
            continue
        de, para = inicio[vb], _faixas(vb)
        if de == para:
            continue
        vb.setRange(xRange=de[0], yRange=de[1], padding=0)
        movimento.variar(vb, NOME, 0.0, 1.0, _passo(vb, de, para), "medio", movimento.ENTRADA)


def _passo(vb: pg.ViewBox, de, para) -> Callable[[float], None]:
    (ax0, ax1), (ay0, ay1) = de
    (bx0, bx1), (by0, by1) = para

    def passo(t: float) -> None:
        if not isValid(vb):
            return
        if t >= 1.0:  # o fim exato, sem o erro de arredondamento da interpolação
            vb.setRange(xRange=(bx0, bx1), yRange=(by0, by1), padding=0)
            return
        vb.setRange(
            xRange=(ax0 + (bx0 - ax0) * t, ax1 + (bx1 - ax1) * t),
            yRange=(ay0 + (by0 - ay0) * t, ay1 + (by1 - ay1) * t),
            padding=0,
        )

    return passo


def saltando(vb: pg.ViewBox) -> bool:
    """Se a caixa está no meio de um salto animado."""
    return movimento.em_andamento(vb, NOME) is not None


__all__ = ["saltando", "saltar"]
