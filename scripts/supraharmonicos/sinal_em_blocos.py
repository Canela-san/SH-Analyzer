"""Um sinal longo que nunca está inteiro na memória (DES-02 do docs/master-plan.md).

Uma hora a 400 kS/s são 1,44 G amostras, 11,5 GB em ``float64``. O :class:`SinalEmBlocos` faz as vezes da matriz: tem
tamanho, e ``sinal[a:b]`` lê **só aquele pedaço** do arquivo, na unidade física, já com a correção de sonda e os filtros.
Quem percorre o sinal em ordem (o Welch, o espectrograma, as bandas IEC, os cruzamentos da fundamental) não muda.

**A margem.** Um filtro e a correção de sonda misturam amostras vizinhas. Cada etapa diz até quantas (a sua margem, o
alcance da resposta ao impulso), o pedaço é lido com essa folga dos dois lados e as bordas saem fora: o que fica é o que a
conta sobre o sinal inteiro daria, a ~1e-9. No começo e no fim do sinal não há de onde ler a folga, e a etapa trata a
borda como trata a do sinal inteiro.

Não depende de ninguém do pacote."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from typing import overload

import numpy as np

AMOSTRAS_NA_MEMORIA = 1 << 24
"""Até 16 M amostras (128 MB em ``float64``), quem carrega um trecho o põe na memória de uma vez: cada conta o percorre
mais de uma vez, e a releitura custaria mais. Acima, o trecho vem em blocos."""
BLOCO = 1 << 21
"""As amostras de cada pedaço de quem percorre o sinal sem um tamanho próprio (16 MB em ``float64``)."""

TOLERANCIA_DA_MARGEM = 1e-12
MARGEM_MAXIMA = 1 << 21
"""O teto da margem de uma etapa (2 M amostras: ~5 s a 400 kS/s)."""


class SinalEmBlocos:
    """``n`` amostras em ``float64``, lidas aos pedaços por ``ler(a, b)`` (as amostras ``[a, b)``). Aceita o que as contas
    pedem de um vetor: ``len``, ``sinal[a:b]`` (passo 1) e ``sinal[i]``. ``np.asarray(sinal)`` traz o sinal inteiro, e é
    de propósito que nenhuma conta longa o chama."""

    dtype = np.dtype(np.float64)
    ndim = 1

    def __init__(self, ler: Callable[[int, int], np.ndarray], n: int):
        self._ler = ler
        self._n = int(n)

    def __len__(self) -> int:
        return self._n

    @property
    def shape(self) -> tuple[int]:
        return (self._n,)

    @property
    def size(self) -> int:
        return self._n

    @overload
    def __getitem__(self, indice: slice) -> np.ndarray: ...
    @overload
    def __getitem__(self, indice: int) -> float: ...
    def __getitem__(self, indice: slice | int) -> np.ndarray | float:
        if isinstance(indice, slice):
            a, b, passo = indice.indices(self._n)
            if passo != 1:
                raise IndexError("um sinal em blocos só se lê em ordem (sinal[a:b])")
            return self.ler(a, max(a, b))
        i = range(self._n)[indice]  # o índice negativo, e o IndexError fora do sinal
        return float(self.ler(i, i + 1)[0])

    def __array__(self, dtype=None, copy=None) -> np.ndarray:
        return np.asarray(self.ler(0, self._n), dtype=dtype)

    def ler(self, a: int, b: int) -> np.ndarray:
        """As amostras ``[a, b)``."""
        if a >= b:
            return np.empty(0)
        return np.asarray(self._ler(a, b), dtype=np.float64)

    def trecho(self, inicio: int, fim: int) -> SinalEmBlocos:
        """O pedaço ``[inicio, fim)`` como outro sinal em blocos (``sinal[a:b]`` já o leria)."""
        inicio, fim, _ = slice(inicio, fim).indices(self._n)
        return SinalEmBlocos(lambda a, b: self.ler(inicio + a, inicio + b), max(0, fim - inicio))

    def com(self, margem: int, aplicar: Callable[[np.ndarray], np.ndarray]) -> SinalEmBlocos:
        """O sinal depois de ``aplicar``, que mistura cada amostra com as vizinhas até ``margem`` de distância."""

        def ler(a: int, b: int) -> np.ndarray:
            a0, b0 = max(0, a - margem), min(self._n, b + margem)
            return aplicar(self.ler(a0, b0))[a - a0 : b - a0]

        return SinalEmBlocos(ler, self._n)

    def blocos(self, tamanho: int = BLOCO) -> Iterator[tuple[int, np.ndarray]]:
        """O sinal em ordem: ``(início, amostras)`` de ``tamanho`` em ``tamanho``."""
        for a in range(0, self._n, tamanho):
            yield a, self.ler(a, min(self._n, a + tamanho))


type Sinal = np.ndarray | SinalEmBlocos
"""O que as contas longas percorrem: a matriz, ou o sinal lido aos pedaços."""


def na_memoria_ou_em_blocos(sinal: SinalEmBlocos, limite: int = AMOSTRAS_NA_MEMORIA) -> Sinal:
    """O sinal na memória, se cabe folgado (até ``limite`` amostras); senão, ele mesmo."""
    return np.asarray(sinal) if len(sinal) <= limite else sinal


def margem_do_filtro(sos: np.ndarray) -> int:
    """Até quantas amostras de distância um filtro de fase zero mistura o sinal: a sua resposta ao impulso (o
    ``sosfiltfilt`` de um impulso), até a soma da cauda ficar abaixo de :data:`TOLERANCIA_DA_MARGEM` da soma inteira.
    Quem filtra um sinal aos pedaços lê cada um com essa folga de cada lado. O comprimento da conta sai do polo mais
    perto do círculo unitário (o que demora mais para decair)."""
    from scipy.signal import sosfiltfilt  # sob demanda: só quem filtra paga o SciPy

    raio = max(float(np.max(np.abs(np.roots(secao[3:])))) for secao in sos)
    estimada = math.ceil(math.log(TOLERANCIA_DA_MARGEM) / math.log(raio)) if raio < 1 else MARGEM_MAXIMA
    meio = min(MARGEM_MAXIMA, 4 * estimada + 64)
    impulso = np.zeros(2 * meio + 1)
    impulso[meio] = 1.0
    h = np.abs(sosfiltfilt(sos, impulso))
    # A soma de |h| a partir de cada distância do centro (os dois lados juntos).
    por_distancia = h[meio:].copy()
    por_distancia[1:] += h[meio - 1 :: -1]
    cauda = np.cumsum(por_distancia[::-1])[::-1]
    dentro = np.nonzero(cauda <= TOLERANCIA_DA_MARGEM * cauda[0])[0]
    return int(min(dentro[0] if len(dentro) else meio, MARGEM_MAXIMA))
