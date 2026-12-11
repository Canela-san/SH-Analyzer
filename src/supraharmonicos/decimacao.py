"""A redução da taxa de uma captura (DAD-02 do docs/master-plan.md): uma amostra a cada ``fator``, depois de um filtro
antialias, com os códigos do ADC em blocos.

O filtro é um FIR simétrico (a fase não muda) com a janela de Kaiser: **plano até 80 % da nova metade da taxa** (menos de
0,001 dB) e com **100 dB de rejeição da nova metade em diante**, onde uma componente viraria outra, falsa. A amostra ``m`` de
um canal fica no instante da amostra ``início + m·fator`` dele.

Nas pontas da captura, o sinal continua por simetria ímpar em volta da última amostra (a extensão do ``sosfiltfilt``); num
trecho do meio, as amostras de fora dele entram no filtro, e não há ponta. Os valores voltam a ser códigos inteiros: o
arredondamento soma o ruído de quantização do ADC outra vez, agora numa faixa menor.

Depende só do numpy e do scipy."""

from __future__ import annotations

import math
import os
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from functools import lru_cache

import numpy as np

REJEICAO_DB = 100.0
FRACAO_UTIL = 0.8
"""A faixa plana, em fração da nova metade da taxa; o resto dela é a transição do filtro."""
FATOR_MAXIMO = 1000
QUADROS_POR_BLOCO = 1 << 18
MAXIMO_DE_THREADS = 4


def faixa_util_hz(taxa_hz: float, fator: int) -> float:
    """Até onde (Hz) o espectro é o da captura depois da redução de ``taxa_hz`` por ``fator``."""
    return FRACAO_UTIL * taxa_hz / fator / 2


@lru_cache(maxsize=4)
def filtro_antialias(fator: int) -> np.ndarray:
    """Os coeficientes do FIR, com ganho 1 em DC e um número ímpar deles."""
    from scipy.signal import firwin, kaiser_beta, kaiserord  # sob demanda: só quem reduz paga o SciPy

    nova_metade = 1.0 / fator  # em fração da metade da taxa de agora
    transicao = (1.0 - FRACAO_UTIL) * nova_metade
    taps, _ = kaiserord(REJEICAO_DB, transicao)
    meio = math.ceil(taps / 2)
    corte = nova_metade - transicao / 2
    h = firwin(2 * meio + 1, corte, window=("kaiser", kaiser_beta(REJEICAO_DB)))
    h.setflags(write=False)
    return h


def quadros_reduzidos(quadros: int, fator: int) -> int:
    """Quantas amostras de cada canal sobram de ``quadros``: a primeira fica, e uma a cada ``fator`` depois dela."""
    return -(-quadros // fator)


def _com_as_pontas(ler: Callable[[int, int], np.ndarray], n: int, a: int, b: int) -> np.ndarray:
    """Os quadros ``[a, b)``, com a extensão ímpar antes do 0 e depois do ``n``."""
    dentro = np.asarray(ler(max(0, a), min(n, b)), dtype=np.float64)
    if a < 0:
        # 2·x[0] − x[k]: pode faltar sinal para espelhar numa captura mais curta que o filtro; a ponta se repete.
        k = np.minimum(np.arange(-a, 0, -1), n - 1)
        espelho = np.asarray(ler(0, int(k.max()) + 1), dtype=np.float64)
        dentro = np.concatenate([2 * espelho[:1] - espelho[k], dentro])
    if b > n:
        k = np.maximum(n - 1 - np.arange(1, b - n + 1), 0)
        base = int(k.min())
        espelho = np.asarray(ler(base, n), dtype=np.float64)
        dentro = np.concatenate([dentro, 2 * espelho[-1:] - espelho[k - base]])
    return dentro


def reduzir_em_blocos(
    ler: Callable[[int, int], np.ndarray],
    n: int,
    inicio: int,
    fim: int,
    fator: int,
    tipo: np.dtype,
    *,
    quadros_por_bloco: int = QUADROS_POR_BLOCO,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Os quadros ``[início, fim)`` de um sinal de ``n`` quadros com a taxa reduzida, em blocos ``(códigos, saturadas)``:
    os códigos (``tipo``, uma coluna por canal) e quantos deles, em cada canal, vêm de um intervalo com uma amostra no
    código mínimo ou no máximo (o filtro esconderia a saturação). ``ler(a, b)``: os quadros ``[a, b)``, um canal por
    coluna. Os blocos são calculados em várias threads e saem na ordem."""
    from scipy.signal import oaconvolve

    h = filtro_antialias(fator)
    meio = len(h) // 2
    limites = np.iinfo(tipo)
    total = quadros_reduzidos(fim - inicio, fator)
    passo = max(1, quadros_por_bloco // fator)

    def bloco(m: int) -> tuple[np.ndarray, np.ndarray]:
        quantos = min(passo, total - m)
        a = inicio + m * fator
        x = np.ascontiguousarray(_com_as_pontas(ler, n, a - meio, a + (quantos - 1) * fator + meio + 1).T)
        y = oaconvolve(x, h[None, :], mode="valid", axes=1)[:, ::fator]
        codigos = np.clip(np.rint(y.T), limites.min, limites.max).astype(tipo)
        bruto = np.asarray(ler(a, min(fim, a + quantos * fator)))
        na_ponta = (bruto == limites.min) | (bruto == limites.max)
        saturadas = np.logical_or.reduceat(na_ponta, np.arange(0, len(bruto), fator), axis=0)
        return codigos, np.count_nonzero(saturadas, axis=0)

    threads = max(1, min(MAXIMO_DE_THREADS, (os.cpu_count() or 1) - 2))
    executor = ThreadPoolExecutor(threads, thread_name_prefix="decimacao")
    try:
        fila: deque[Future[tuple[np.ndarray, np.ndarray]]] = deque()
        for m in range(0, total, passo):
            fila.append(executor.submit(bloco, m))
            if len(fila) > threads:
                yield fila.popleft().result()
        while fila:
            yield fila.popleft().result()
    finally:  # quem pede parou no meio: os da fila nem começam
        executor.shutdown(cancel_futures=True)
