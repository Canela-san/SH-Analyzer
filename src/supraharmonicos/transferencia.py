"""A função de transferência entre dois sinais (F7.7): o ganho e a fase com o intervalo de confiança, e a coerência.

Depende de: ``erros``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import cast

import numpy as np

from .erros import Cancelado, ErroSHAN

PEDACO_DA_TRANSFERENCIA = 1 << 20
"""As amostras de cada pedaço lido na transferência (os segmentos inteiros que cabem nele)."""
SOBREPOSICAO_DO_HANN = 0.167
"""A correlação entre segmentos vizinhos da Hann com 50 % de sobreposição (Welch, 1967): ν ≈ 2K / (1 + 2c²)."""


def medias_equivalentes(medias: int) -> float:
    """As médias independentes que valem ``medias`` segmentos da Hann com 50 % de sobreposição: ν/2."""
    return medias / (1 + 2 * SOBREPOSICAO_DO_HANN**2)


@dataclass(frozen=True)
class Transferencia:
    """A função de transferência H₁ = P_xy / P_xx (a saída ``y`` sobre a entrada ``x``), a coerência, a densidade
    espectral cruzada e as das duas (V²/Hz, de um lado), pelo Welch (Hann, 50 % de sobreposição, a média de cada
    segmento tirada), com ``medias`` segmentos de ``amostras_por_segmento``."""

    frequencias: np.ndarray
    h: np.ndarray
    coerencia: np.ndarray
    pxy: np.ndarray
    pxx: np.ndarray
    pyy: np.ndarray
    medias: int
    amostras_por_segmento: int = 0

    @property
    def magnitude_db(self) -> np.ndarray:
        with np.errstate(divide="ignore"):
            return 20 * np.log10(np.abs(self.h))

    @property
    def fase_graus(self) -> np.ndarray:
        return np.degrees(np.angle(self.h))

    def intervalo(self, confianca: float = 0.95) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """O intervalo de confiança de H₁ em cada frequência: |H| mínimo e máximo (dB; −∞ quando o círculo de
        confiança passa pela origem) e a meia largura da fase (°; 180 quando passa). O círculo em volta de Ĥ tem o raio
        r² = 2/(n−2) · F₂,ₙ₋₂(confiança) · (1 − γ²)/γ² · |Ĥ|² (Bendat e Piersol, *Random Data*, 4ª ed., 9.2.4), com
        n as médias independentes (:func:`medias_equivalentes`). Vale para o ruído na saída, não na entrada."""
        from scipy.special import fdtri  # o F.ppf do scipy.stats é esta conta, sem o módulo inteiro (~0,8 s)

        n = medias_equivalentes(self.medias)
        vazio = np.full(len(self.h), np.nan)
        if n <= 2.0:
            return vazio, vazio.copy(), vazio.copy()
        g2 = np.clip(self.coerencia, 1e-12, 1.0)
        modulo = np.abs(self.h)
        raio = np.sqrt(2.0 / (n - 2.0) * fdtri(2, n - 2.0, confianca) * (1.0 - g2) / g2) * modulo
        with np.errstate(divide="ignore", invalid="ignore"):
            baixo = np.where(modulo > raio, 20 * np.log10(np.maximum(modulo - raio, 1e-300)), -np.inf)
            alto = 20 * np.log10(modulo + raio)
            fase = np.where(modulo > raio, np.degrees(np.arcsin(np.clip(raio / modulo, 0.0, 1.0))), 180.0)
        return baixo, alto, fase


def transferencia(x: np.ndarray, y: np.ndarray, taxa_hz: float, resolucao_hz: float) -> Transferencia:
    """H₁, a coerência e as densidades de ``x`` (a entrada) e ``y`` (a saída), com segmentos de ``taxa/resolução``
    amostras: os mesmos números do ``scipy.signal.welch``/``csd`` (Hann, 50 %, ``detrend="constant"``). Levanta
    ``ErroSHAN`` com menos de dois segmentos."""
    if len(x) != len(y):
        raise ErroSHAN(f"a entrada e a saída têm tamanhos diferentes ({len(x)} e {len(y)} amostras)")
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    return transferencia_lida(lambda i, j: x[i:j], lambda i, j: y[i:j], len(x), taxa_hz, resolucao_hz)


def transferencia_lida(
    ler_x,
    ler_y,
    m: int,
    taxa_hz: float,
    resolucao_hz: float,
    *,
    progresso=None,
    cancelado=None,
    pedaco: int | None = None,
) -> Transferencia:
    """A :func:`transferencia` de dois sinais de ``m`` amostras lidos aos pedaços por ``ler_x(i, j)`` e ``ler_y(i, j)``."""
    from numpy.lib.stride_tricks import sliding_window_view
    from scipy.signal import get_window

    if not resolucao_hz > 0:
        raise ErroSHAN("a resolução tem de ser positiva")
    n = int(round(taxa_hz / resolucao_hz))
    if n < 8:
        raise ErroSHAN("a resolução pedida é grossa demais para a taxa")
    if m < 2 * n:
        raise ErroSHAN(
            f"o trecho tem {m} amostras, e a resolução de {resolucao_hz:g} Hz pede pelo menos {2 * n} (dois segmentos)"
        )
    passo = n - n // 2
    segmentos = 1 + (m - n) // passo
    janela = cast(np.ndarray, get_window("hann", n))  # o SciPy 1.18 a tipa pela API de arrays
    por_pedaco = max(1, ((pedaco or PEDACO_DA_TRANSFERENCIA) - n) // passo + 1)
    sxx = np.zeros(n // 2 + 1)
    syy = np.zeros(n // 2 + 1)
    sxy = np.zeros(n // 2 + 1, dtype=np.complex128)
    for k0 in range(0, segmentos, por_pedaco):
        if cancelado is not None and cancelado():
            raise Cancelado()
        k1 = min(segmentos, k0 + por_pedaco)
        i, j = k0 * passo, (k1 - 1) * passo + n
        espectros = []
        for leitor in (ler_x, ler_y):
            partes = sliding_window_view(np.asarray(leitor(i, j), dtype=np.float64), n)[::passo]
            espectros.append(np.fft.rfft((partes - partes.mean(axis=1, keepdims=True)) * janela, axis=1))
        fx, fy = espectros
        sxx += np.sum(fx.real**2 + fx.imag**2, axis=0)
        syy += np.sum(fy.real**2 + fy.imag**2, axis=0)
        sxy += np.sum(np.conj(fx) * fy, axis=0)
        if progresso is not None:
            progresso(k1 / segmentos)
    escala = np.full(n // 2 + 1, 2.0 / (taxa_hz * float(np.sum(janela**2)) * segmentos))
    escala[0] /= 2
    if n % 2 == 0:
        escala[-1] /= 2
    pxx, pyy, pxy = sxx * escala, syy * escala, sxy * escala
    with np.errstate(divide="ignore", invalid="ignore"):
        h = pxy / pxx
        coerencia = (pxy.real**2 + pxy.imag**2) / (pxx * pyy)
    frequencias = np.fft.rfftfreq(n, 1.0 / taxa_hz)
    return Transferencia(frequencias, h, np.clip(np.nan_to_num(coerencia), 0.0, 1.0), pxy, pxx, pyy, segmentos, n)


def intervalo_de_confianca_db(
    medias: int, confianca: float = 0.95, *, graus: float | None = None
) -> tuple[float, float]:
    """O intervalo de confiança de uma densidade do Welch, em dB em volta da estimativa: com ν graus de liberdade
    (``graus``, de ``espectro.graus_de_liberdade_do_welch``; sem eles, a Hann com 50 % de sobreposição: ν =
    2·:func:`medias_equivalentes`), o verdadeiro fica entre ν·P/χ²(ν, 1−α/2) e ν·P/χ²(ν, α/2)."""
    from scipy.special import gammaincinv  # o χ².ppf do scipy.stats é esta conta, sem o módulo inteiro (~0,8 s)

    nu = graus if graus is not None else 2 * medias_equivalentes(medias)
    if not nu > 0:
        return math.nan, math.nan
    alfa = 1 - confianca
    qui2 = lambda p: 2 * float(gammaincinv(nu / 2, p))  # noqa: E731
    return 10 * math.log10(nu / qui2(1 - alfa / 2)), 10 * math.log10(nu / qui2(alfa / 2))
