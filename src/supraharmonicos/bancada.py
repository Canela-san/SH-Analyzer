"""As métricas de bancada de um sinal (F7.8, ME-05): as do ``medir_captura``, numa chamada só.

As básicas (o DC, o RMS CA, o pico a pico, em LSB), a FFT única com a Kaiser β = 14 (o tom, os harmônicos dobrados para
dentro da Nyquist, o THD, o SINAD, o SNR, o ENOB corrigido pelo fundo de escala, o SFDR e a densidade do ruído), a
continuidade (o salto de fase entre segmentos, em amostras), os saltos nas trocas de buffer da PRU, o jitter da amostragem e
os degraus de tempo nas trocas e nos rebases do contador. O trecho começa depois do transitório da troca de faixa do
ADS8688 (quando começa no começo da captura) e vai até :data:`MAXIMO_DE_AMOSTRAS`, como na CLI.

Depende de: ``cabecalho``, ``constantes``, ``erros``, ``metricas_captura``, ``sinal_em_blocos``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from . import metricas_captura as mc
from .cabecalho import CabecalhoArquivo
from .constantes import DURACAO_TRANSITORIO_FAIXA_S
from .erros import Cancelado, ErroSHAN
from .sinal_em_blocos import Sinal

MAXIMO_DE_AMOSTRAS = 1 << 22
"""As amostras analisadas (≈ 10 s a 400 kS/s), o ``--max-amostras`` padrão do ``medir_captura``."""
SATURACAO_AVISO = 5e-4
"""A fração de amostras no fundo de escala acima da qual o THD e o SINAD perdem o sentido (a da CLI)."""


@dataclass(frozen=True)
class MetricasDeBancada:
    """As métricas de um trecho (as classes do ``metricas_captura``), o LSB e o fundo de escala na unidade do traço,
    a fração saturada (NaN com cadeia: os códigos não dizem) e o trecho medido (``inicio``, em amostras do canal)."""

    basicas: mc.Basicas
    espectro: mc.Espectro
    continuidade: mc.Continuidade | None
    trocas: mc.TrocasBuffer | None
    jitter: mc.Jitter | None
    degraus_trocas: mc.Degraus | None
    degraus_rebases: mc.Degraus | None
    lsb: float
    fundo_de_escala: float
    saturacao: float
    inicio: int
    n_amostras: int
    taxa_hz: float
    avisos: tuple[str, ...] = ()


def _degraus_de_tempo(x, fs: float, tom_hz: float, cab: CabecalhoArquivo, n_canais: int, inicio: int) -> tuple:
    """Os degraus de tempo nas trocas de buffer e nos rebases do relógio (``None`` sem eles: antes do cabeçalho v4)."""
    n = len(x)
    trocas = mc.medir_degraus_de_tempo(
        x, fs, tom_hz, mc.posicoes_das_trocas(cab.samples_per_buffer, n_canais, inicio, n)
    )
    if cab.versao_cabecalho < 4:
        return trocas, None
    rebases = mc.posicoes_dos_rebases(cab.pru_clock_hz, cab.sample_period_ticks, n_canais, inicio, n)
    return trocas, mc.medir_degraus_de_tempo(x, fs, tom_hz, rebases)


def medir(
    sinal: Sinal,
    taxa_hz: float,
    *,
    lsb: float,
    inicio: int = 0,
    codigos: np.ndarray | None = None,
    formato: str = "uint16",
    cabecalho: CabecalhoArquivo | None = None,
    harmonicos: int = mc.HARMONICOS_PADRAO,
    cancelado: Callable[[], bool] | None = None,
) -> MetricasDeBancada:
    """As métricas de bancada de ``sinal`` (contínuo, na unidade física). Levanta ``ErroSHAN`` num trecho curto.

    ``lsb``: o degrau do ADC nessa unidade; ``inicio``: a amostra da captura em que o sinal começa (no zero, o transitório
    da troca de faixa fica de fora); ``codigos``: as mesmas amostras nos códigos do ADC, e o ``formato`` deles (sem eles,
    não há a fração saturada); ``cabecalho``: o da captura, pelas trocas de buffer."""
    fs, avisos = float(taxa_hz), []
    total = len(sinal)
    de = min(total, math.ceil(DURACAO_TRANSITORIO_FAIXA_S * fs)) if inicio == 0 else 0
    ate = min(total, de + MAXIMO_DE_AMOSTRAS)
    if ate - de < mc.AMOSTRAS_MINIMAS:
        raise ErroSHAN(f"o trecho tem {ate - de} amostras: as métricas pedem pelo menos {mc.AMOSTRAS_MINIMAS}")
    if total > ate:
        avisos.append(
            f"só os primeiros {(ate - de) / fs:.3g} s do trecho ({MAXIMO_DE_AMOSTRAS} amostras, o limite do medir_captura)"
        )
    x = np.asarray(sinal[de:ate], dtype=np.float64)
    inicio += de
    if cancelado is not None and cancelado():
        raise Cancelado()
    fundo = lsb * 65536.0
    saturacao = math.nan if codigos is None else mc.fracao_saturada(np.asarray(codigos[de:ate]), formato)
    if saturacao > SATURACAO_AVISO:
        avisos.append(
            f"{saturacao * 100:.3f} % das amostras no fundo de escala: a captura saturou, e a amplitude, o "
            "THD e o SINAD não são confiáveis"
        )
    basicas = mc.calcular_basicas(x, fs, lsb)
    espectro = mc.analisar_espectro(x, fs, None, harmonicos, fundo)
    if cancelado is not None and cancelado():
        raise Cancelado()
    cont = mc.verificar_continuidade(x, fs, espectro.freq_tom_hz) if espectro.tem_tom else None
    cab = cabecalho
    n_canais = max(getattr(cab, "num_canais", 1) or 1, 1) if cab is not None else 1
    por_buffer = getattr(cab, "samples_per_buffer", 0) if cab is not None else 0
    trocas = None
    if cont is not None and por_buffer > 0:
        n = cont.segmentos * cont.amostras_por_segmento
        trocas = mc.comparar_trocas_de_buffer(cont, fs, mc.posicoes_das_trocas(por_buffer, n_canais, inicio, n))
    jitter = degraus_trocas = degraus_rebases = None
    if espectro.tem_tom and espectro.snr_db >= mc.SNR_MINIMO_GRADE_DB:
        jitter = mc.estimar_jitter(x, fs, espectro.freq_tom_hz)
        if cab is not None and por_buffer > 0:
            degraus_trocas, degraus_rebases = _degraus_de_tempo(x, fs, espectro.freq_tom_hz, cab, n_canais, inicio)
    elif espectro.tem_tom:
        avisos.append(
            f"o jitter não foi medido: o tom está só {espectro.snr_db:.0f} dB acima do ruído (precisa de "
            f"{mc.SNR_MINIMO_GRADE_DB:.0f})"
        )
    return MetricasDeBancada(
        basicas,
        espectro,
        cont,
        trocas,
        jitter,
        degraus_trocas,
        degraus_rebases,
        lsb,
        fundo,
        saturacao,
        inicio,
        len(x),
        fs,
        tuple(avisos),
    )
