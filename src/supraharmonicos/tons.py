"""Medir tons (CIE-04): a frequência, o RMS e a fase de cada tom de uma faixa, sem depender de onde os bins da FFT caem.

Quatro caminhos para achar as frequências:

* ``interpolada``: o pico da FFT com a janela Hann, corrigido pelos dois vizinhos. Para uma janela Hann e um tom sozinho, a
  conta é exata: ``δ = 2·(|X₊|−|X₋|)/(|X₋|+2|X₀|+|X₊|)``. Para tons a mais de ~4/T um do outro;
* ``goertzel``: as frequências são dadas; mede só elas, com o custo de uma passada cada;
* ``esprit`` e ``music``: os subespaços do sinal e do ruído, na faixa trazida à banda base. Separam tons mais próximos que
  1/T, se o ruído deixar. O ESPRIT tira as frequências da rotação do subespaço; o MUSIC, dos picos de um pseudoespectro.

Com as frequências achadas, o RMS e a fase saem de um ajuste de mínimos quadrados de todos os tons juntos, ponderado pela
Hann: o vizinho não entra no número de cada um.

Depende de: ``erros``, ``sinal_em_blocos``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from .erros import ErroSHAN, conferir_cancelamento
from .sinal_em_blocos import Sinal

BLOCO = 1 << 18
ORDEM_DO_SUBESPACO = 300
INSTANTANEOS = 20_000
PONTOS_DO_PSEUDOESPECTRO = 1 << 15
ATENUACAO_DA_BANDA_BASE_DB = 120.0
"""A rede está ~100 dB acima de um supraharmônico pequeno: o filtro que isola a faixa precisa de mais que isso."""
TONS_NO_MAXIMO = 64


@dataclass(frozen=True)
class TomMedido:
    """``fase_graus``: no referencial seno, na primeira amostra do sinal."""

    frequencia_hz: float
    rms: float
    fase_graus: float


def _hann(a: int, b: int, n: int) -> np.ndarray:
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(a, b) / n)


BINS_DO_PISO = 60


def piso_e_maior(
    sinal: np.ndarray, fs: float, frequencias_hz: Sequence[float] | np.ndarray
) -> tuple[list[float], tuple[float, float]]:
    """O RMS do ruído por bin da Hann em volta de cada frequência (a mediana dos bins, que não sente os tons), e a frequência e
    o RMS da maior componente do sinal: o que a incerteza de cada tom pede."""
    n = len(sinal)
    x = np.asarray(sinal, dtype=np.float64)
    rms = np.abs(np.fft.rfft((x - np.mean(x)) * _hann(0, n, n))) * math.sqrt(2) / (n / 2)
    pisos = []
    for f in frequencias_hz:
        k = round(f * n / fs)
        perto = rms[max(k - BINS_DO_PISO, 1) : k + BINS_DO_PISO + 1]
        pisos.append(
            float(np.median(perto)) / math.sqrt(math.log(2)) if len(perto) else 0.0
        )  # a mediana de uma Rayleigh
    k = 1 + int(np.argmax(rms[1:])) if len(rms) > 1 else 0
    return pisos, (k * fs / n, float(rms[k]))


# ------------------------------------------------------------------ a DFT interpolada


def dft_interpolada(
    sinal: np.ndarray,
    fs: float,
    faixa_hz: tuple[float, float],
    quantos: int | None = None,
    acima_do_piso_db: float = 20.0,
) -> np.ndarray:
    """As frequências dos tons da faixa, em ordem, pelos picos da FFT com a Hann interpolada em três bins. ``quantos``: só os
    mais altos; sem ele, os que passam do piso (a mediana da faixa) em ``acima_do_piso_db``."""
    n = len(sinal)
    x = np.asarray(sinal, dtype=np.float64)
    m = np.abs(np.fft.rfft((x - np.mean(x)) * _hann(0, n, n)))
    m[0] = 0.0
    k0, k1 = max(1, math.ceil(faixa_hz[0] * n / fs)), min(len(m) - 2, math.floor(faixa_hz[1] * n / fs))
    if k1 - k0 < 8:
        raise ErroSHAN(
            f"a faixa de {faixa_hz[0]:g} a {faixa_hz[1]:g} Hz tem menos de 8 bins neste trecho: use uma faixa mais larga ou um "
            "trecho maior."
        )
    k = np.arange(k0, k1 + 1)
    locais = k[(m[k] >= m[k - 1]) & (m[k] > m[k + 1])]
    piso = float(np.median(m[k0 : k1 + 1]))
    minimo = 0.0 if quantos is not None else piso * 10 ** (acima_do_piso_db / 20)
    # Os lóbulos laterais de um tom forte também são picos: um candidato só vale acima do que os já aceitos (e a maior
    # componente do trecho, dentro ou fora da faixa) deixam no lugar dele, |W(d)| ≤ 2/(π·d·(d²−1)) do pico.
    aceitos: list[int] = []
    fortes = [int(np.argmax(m))]
    for c in locais[np.argsort(-m[locais])]:
        if m[c] < minimo or len(aceitos) >= (quantos or TONS_NO_MAXIMO):
            break
        outros = np.array([f for f in fortes if f != c])
        d = np.abs(outros - c).astype(float)
        if len(d) and (np.min(d) < 3 or m[c] < 2 * float(np.sum(m[outros] * 2 / (np.pi * d * (d**2 - 1))))):
            continue
        aceitos.append(int(c))
        fortes.append(int(c))
    picos = np.array(sorted(aceitos), dtype=int)
    menos, centro, mais = m[picos - 1], m[picos], m[picos + 1]
    return (picos + 2 * (mais - menos) / (menos + 2 * centro + mais)) * fs / n


# ------------------------------------------------------------------ o Goertzel


def goertzel(
    sinal: Sinal,
    fs: float,
    frequencias_hz: Sequence[float] | np.ndarray,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> list[TomMedido]:
    """O nível e a fase em cada frequência dada (qualquer uma, não só as dos bins), com a Hann: a recorrência de Goertzel, em
    blocos (um ``SinalEmBlocos`` não vai para a memória)."""
    from scipy.signal import lfilter  # sob demanda: só quem calcula paga o SciPy

    n = len(sinal)
    w = 2 * np.pi * np.asarray(frequencias_hz, dtype=np.float64) / fs
    soma = np.zeros(len(w), dtype=complex)
    media = float(np.mean(np.asarray(sinal[0 : min(n, BLOCO)], dtype=np.float64)))
    for a in range(0, n, BLOCO):
        conferir_cancelamento(cancelado)
        b = min(n, a + BLOCO)
        y = (np.asarray(sinal[a:b], dtype=np.float64) - media) * _hann(a, b, n)
        for i, wi in enumerate(w):
            s = lfilter([1.0], [1.0, -2 * math.cos(wi), 1.0], np.append(y, 0.0))
            soma[i] += (s[-1] - np.exp(-1j * wi) * s[-2]) * np.exp(-1j * wi * b)
        if progresso is not None:
            progresso(b / n)
    amplitude = 2 * soma / (n / 2)  # a soma da Hann periódica é N/2
    return [
        TomMedido(float(f), float(abs(z)) / math.sqrt(2), _no_referencial_seno(z))
        for f, z in zip(frequencias_hz, amplitude, strict=True)
    ]


def _no_referencial_seno(z: complex) -> float:
    graus = math.degrees(math.atan2(z.imag, z.real)) + 90.0
    return graus - 360.0 * math.ceil((graus - 180.0) / 360.0)  # em (−180, 180]


# ------------------------------------------------------------------ os subespaços


def banda_base(sinal: np.ndarray, fs: float, faixa_hz: tuple[float, float]) -> tuple[np.ndarray, float, float]:
    """A faixa do sinal trazida a 0 Hz e decimada: ``(z, taxa, centro)``, com ``z`` complexo. As bordas, onde o filtro não tem
    o sinal inteiro, ficam de fora."""
    from scipy.signal import firwin, kaiser_beta, kaiserord, upfirdn  # sob demanda: só quem calcula paga o SciPy

    largura, centro = faixa_hz[1] - faixa_hz[0], (faixa_hz[0] + faixa_hz[1]) / 2
    passo = max(1, int(fs / (1.6 * largura)))
    if passo == 1:
        h = np.ones(1)
    else:
        transicao = fs / passo - largura
        n_h = kaiserord(ATENUACAO_DA_BANDA_BASE_DB, 2 * transicao / fs)[0] | 1
        corte = (largura + transicao) / 2
        h = firwin(n_h, corte, window=("kaiser", kaiser_beta(ATENUACAO_DA_BANDA_BASE_DB)), fs=fs)
    n_bom = (len(sinal) - len(h)) // passo + 1
    if n_bom < 24:
        raise ErroSHAN(
            f"a faixa de {largura:g} Hz é estreita demais para um trecho de {len(sinal) / fs:.3g} s: use uma faixa mais larga ou "
            "um trecho maior."
        )
    k = np.arange(len(h))
    x = np.asarray(sinal, dtype=np.float64)
    y = upfirdn(h * np.exp(2j * np.pi * centro / fs * k), x - np.mean(x), down=passo)
    primeiro = -(-(len(h) - 1) // passo)  # a primeira saída com o filtro inteiro dentro do sinal
    y = y[primeiro : primeiro + n_bom]
    m = np.arange(primeiro, primeiro + len(y))
    return y * np.exp(-2j * np.pi * centro / fs * passo * m), fs / passo, centro


def _subespaco(z: np.ndarray, quantos: int | None, ocupacao: float) -> np.ndarray:
    """A base do subespaço do sinal (uma coluna por tom), dos autovetores da covariância de ida e volta de ``z``.

    Sem ``quantos``, entram os autovalores acima do que o ruído branco da faixa chega a dar: a mediana dos que caem na
    ``ocupacao`` da banda, vezes a folga de Marchenko e Pastur."""
    from scipy.linalg import eigh

    ordem = min(len(z) // 3, ORDEM_DO_SUBESPACO)
    janelas = np.lib.stride_tricks.sliding_window_view(z, ordem)
    janelas = janelas[:: max(1, len(janelas) // INSTANTANEOS)]
    r = janelas.T @ janelas.conj() / len(janelas)
    r = (r + r[::-1, ::-1].conj()) / 2
    valores, vetores = eigh(r)
    valores, vetores = valores[::-1], vetores[:, ::-1]
    if quantos is None:
        ruido = float(np.median(valores[: max(4, int(ocupacao * ordem))]))
        folga = (1 + math.sqrt(ordem / len(janelas))) ** 2
        quantos = int(np.count_nonzero(valores > 3 * folga * ruido))
    return vetores[:, : min(quantos, ordem // 2)]


def esprit(z: np.ndarray, taxa_hz: float, quantos: int | None = None, ocupacao: float = 0.6) -> np.ndarray:
    """As frequências (em Hz, da banda base) pela rotação do subespaço do sinal entre as amostras e as seguintes."""
    u = _subespaco(z, quantos, ocupacao)
    if not u.shape[1]:
        return np.empty(0)
    rotacao = np.linalg.lstsq(u[:-1], u[1:], rcond=None)[0]
    return np.sort(np.angle(np.linalg.eigvals(rotacao)) * taxa_hz / (2 * np.pi))


def music(
    z: np.ndarray, taxa_hz: float, quantos: int | None = None, ocupacao: float = 0.6
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(frequências, grade, pseudoespectro em dB)``: os picos de ``1/(1 − |projeção no subespaço do sinal|²)``."""
    from scipy.signal import find_peaks

    u = _subespaco(z, quantos, ocupacao)
    n = PONTOS_DO_PSEUDOESPECTRO
    projecao = np.sum(np.abs(np.fft.fft(u, n, axis=0)) ** 2, axis=1) / u.shape[0]
    db = np.fft.fftshift(-10 * np.log10(np.maximum(1 - projecao, 1e-12)))
    grade = np.fft.fftshift(np.fft.fftfreq(n, 1 / taxa_hz))
    achados, _ = find_peaks(db)
    achados = np.sort(achados[np.argsort(-db[achados])][: u.shape[1]])
    a, b, c = db[achados - 1], db[achados], db[achados + 1]
    delta = np.where(a - 2 * b + c < 0, 0.5 * (a - c) / np.where(a - 2 * b + c < 0, a - 2 * b + c, -1.0), 0.0)
    return grade[achados] + delta * taxa_hz / n, grade, db


# ------------------------------------------------------------------ o RMS e a fase


def ajustar_tons(
    sinal: Sinal,
    fs: float,
    frequencias_hz: Sequence[float] | np.ndarray,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> list[TomMedido]:
    """O RMS e a fase dos tons nas frequências dadas, todos juntos: os mínimos quadrados ponderados pela Hann (o que está fora
    deles, como a rede, entra só pelos lóbulos dela)."""
    f = np.asarray(frequencias_hz, dtype=np.float64)
    n, p = len(sinal), len(f)
    if not p:
        return []
    a_normal, b_normal = np.zeros((2 * p + 1, 2 * p + 1)), np.zeros(2 * p + 1)
    for a in range(0, n, BLOCO):
        conferir_cancelamento(cancelado)
        b = min(n, a + BLOCO)
        fase = 2 * np.pi * np.outer(f, np.arange(a, b) / fs)
        base = np.vstack((np.sin(fase), np.cos(fase), np.ones(b - a)))
        com_peso = base * _hann(a, b, n)
        a_normal += com_peso @ base.T
        b_normal += com_peso @ np.asarray(sinal[a:b], dtype=np.float64)
        if progresso is not None:
            progresso(b / n)
    c = np.linalg.lstsq(a_normal, b_normal, rcond=1e-12)[0]
    seno, cosseno = c[:p], c[p : 2 * p]
    return [
        TomMedido(float(fi), math.hypot(s, k) / math.sqrt(2), math.degrees(math.atan2(k, s)))
        for fi, s, k in zip(f, seno, cosseno, strict=True)
    ]
