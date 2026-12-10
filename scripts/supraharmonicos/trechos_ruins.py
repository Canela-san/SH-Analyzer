"""Os trechos marcados como ruins (um conector solto, uma saturação) e a conta de intervalos que eles pedem, sem mais nada
do pacote.

Um trecho é ``(início, fim)``, com o fim fora dele, em amostras ou em segundos. As contas que somam janelas (o Welch, o
espectrograma, as bandas IEC) pulam as janelas que tocam num deles: cortar as amostras ruins e colar as pontas inventaria uma
quebra de fase, e zerá-las, um degrau. As de um segmento só (a FFT sincronizada) usam a maior parte boa."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

Trechos = Sequence[tuple[float, float]]


def juntar[N: (int, float)](trechos: Iterable[tuple[N, N]]) -> tuple[tuple[N, N], ...]:
    """Os trechos em ordem, sem os vazios e com os que se tocam num só."""
    saida: list[tuple[N, N]] = []
    for a, b in sorted(t for t in trechos if t[1] > t[0]):
        if saida and a <= saida[-1][1]:
            saida[-1] = (saida[-1][0], max(saida[-1][1], b))
        else:
            saida.append((a, b))
    return tuple(saida)


def dentro[N: (int, float)](trechos: Iterable[tuple[N, N]], inicio: N, fim: N) -> tuple[tuple[N, N], ...]:
    """A parte dos trechos que cai em ``[inicio, fim)``."""
    return juntar((max(a, inicio), min(b, fim)) for a, b in trechos)


def fora[N: (int, float)](trechos: Iterable[tuple[N, N]], inicio: N, fim: N) -> tuple[tuple[N, N], ...]:
    """As partes de ``[inicio, fim)`` que não estão em nenhum dos trechos."""
    saida, onde = [], inicio
    for a, b in dentro(trechos, inicio, fim):
        saida.append((onde, a))
        onde = b
    return juntar([*saida, (onde, fim)])


def sem[N: (int, float)](trechos: Iterable[tuple[N, N]], inicio: N, fim: N) -> tuple[tuple[N, N], ...]:
    """Os trechos sem a parte deles que cai em ``[inicio, fim)``."""
    return juntar(parte for a, b in trechos for parte in ((a, min(b, inicio)), (max(a, fim), b)))


def tocam(inicios, fins, trechos: Trechos) -> np.ndarray:
    """Quais das janelas ``[inicios[k], fins[k])`` têm alguma amostra num dos trechos."""
    inicios, fins = np.asarray(inicios), np.asarray(fins)
    juntos = juntar(trechos)
    if not juntos:
        return np.zeros(len(inicios), dtype=bool)
    comecos, finais = np.array(juntos).T
    proximo = np.searchsorted(finais, inicios, side="right")  # o primeiro trecho que acaba depois do começo da janela
    return (proximo < len(juntos)) & (comecos[np.minimum(proximo, len(juntos) - 1)] < fins)


__all__ = ["Trechos", "dentro", "fora", "juntar", "sem", "tocam"]
