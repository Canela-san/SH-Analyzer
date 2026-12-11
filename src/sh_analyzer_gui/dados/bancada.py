"""As métricas de bancada (F7.8, ME-05) e o assistente de aliasing (ES-06; docs/history/gui-progress.md, 4h), sem Qt.

**As métricas** (:func:`medir`) são as do ``medir_captura``: as contas são do motor (``api.bancada``), e aqui o traço
vira o sinal que elas medem.

**O aliasing** (:func:`aliasing`): duas a quatro capturas do mesmo sinal em taxas diferentes; os picos de cada uma
(o Welch, acima do piso), pareados pelo ``supraharmonicos.aliasing``: cada componente sai real, imagem (com a entrada
de onde veio) ou ambíguo. As amostras são as do pino do ADC (a sonda e a cadeia não entram: o filtro do ADC atenua
igual nas duas taxas, e as amplitudes têm de bater).

**A zona das imagens** (:func:`limite_das_imagens_hz`): o único anti-aliasing é o passa-baixa de 2ª ordem do ADS8688
(~15 kHz); acima do limite, uma entrada em fs − f chega ao espectro menos de 20 dB abaixo de uma real em f, e um pico
dali pode ser uma imagem.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np
import supraharmonicos.api as api
from supraharmonicos.api import (
    CORTE_SUPRAHARMONICOS_PADRAO,
    DISTANCIA_MINIMA_PICOS_PADRAO,
    DURACAO_TRANSITORIO_FAIXA_S,
    converter_para_tensao,
)

from .espectros import TrechoDoTraco
from .qualidade import sinal_do_trecho

al = api.aliasing  # as contas do assistente de aliasing
mc = api.metricas_captura  # e as do medir_captura

MAXIMO_DE_AMOSTRAS = api.bancada.MAXIMO_DE_AMOSTRAS
SATURACAO_AVISO = api.bancada.SATURACAO_AVISO
CORTE_DO_ADC_HZ = 15_000.0
ORDEM_DO_FILTRO_DO_ADC = 2
MARGEM_DAS_IMAGENS_DB = 20.0


MetricasDeBancada = api.bancada.MetricasDeBancada


def medir(
    trecho: TrechoDoTraco, *, harmonicos: int = mc.HARMONICOS_PADRAO, cancelado: Callable[[], bool] | None = None
) -> api.bancada.MetricasDeBancada:
    """As métricas de bancada do trecho (``api.bancada.medir``). Levanta ``api.ErroSHAN`` num trecho curto."""
    canal = trecho.captura.canal(trecho.numero)
    avisos = []
    if trecho.ruins_dentro:  # a FFT e o jitter são de um pedaço contínuo
        trecho = trecho.maior_parte_boa()
        avisos.append(
            f"há um trecho marcado como ruim: só a maior parte sem ele, a partir de "
            f"{trecho.inicio / canal.taxa_hz:.6g} s"
        )
    crus = trecho.cadeia.vazia and trecho.materializada is None
    if not crus:
        avisos.append(
            "o traço passa por uma cadeia: o ruído, o SINAD e o ENOB descrevem o traço, não o ADC (para o "
            "ADC, meça o canal sem cadeia)"
        )
    m = api.bancada.medir(
        sinal_do_trecho(trecho),
        canal.taxa_hz,
        lsb=canal.escala * abs(trecho.ganho),
        inicio=trecho.inicio,
        codigos=canal.amostras[trecho.inicio : trecho.fim] if crus else None,
        formato=canal.formato,
        cabecalho=trecho.captura.cabecalho,
        harmonicos=harmonicos,
        cancelado=cancelado,
    )
    return replace(m, avisos=(*avisos, *m.avisos))


# ------------------------------------------------------------------ a zona das imagens


def atenuacao_do_adc_db(f_hz: float | np.ndarray) -> float | np.ndarray:
    """O quanto o passa-baixa do ADS8688 atenua em ``f_hz`` (dB, positivo): o modelo de Butterworth de 2ª ordem em
    :data:`CORTE_DO_ADC_HZ` (o datasheet, 8.3.5; aproximado: o perfil da sonda mede o de verdade)."""
    return 10.0 * np.log10(1.0 + (np.asarray(f_hz, dtype=np.float64) / CORTE_DO_ADC_HZ) ** (2 * ORDEM_DO_FILTRO_DO_ADC))


def limite_das_imagens_hz(taxa_hz: float, margem_db: float = MARGEM_DAS_IMAGENS_DB) -> float:
    """A menor frequência (até a Nyquist) em que uma entrada em ``taxa − f`` chega ao espectro menos de
    ``margem_db`` abaixo de uma real de mesma amplitude em f: dali para cima, um pico pode ser uma imagem."""
    f = np.linspace(0.0, taxa_hz / 2, 4097)[1:]
    vantagem = atenuacao_do_adc_db(taxa_hz - f) - atenuacao_do_adc_db(f)
    perto = np.nonzero(vantagem < margem_db)[0]
    return float(f[perto[0]]) if len(perto) else taxa_hz / 2


# ------------------------------------------------------------------ o assistente de aliasing


@dataclass(frozen=True)
class ParametrosDoAliasing:
    """Os do ``aliasing`` da CLI, com os mesmos padrões."""

    freq_min_hz: float = CORTE_SUPRAHARMONICOS_PADRAO
    freq_max_hz: float | None = None
    acima_do_piso_db: float = 20.0
    resolucao_hz: float = 25.0
    tolerancia_hz: float = 100.0
    tolerancia_db: float = 3.0
    f_max_entrada_hz: float = 1e6
    inicio_s: float = 1e-3
    max_segundos: float = 10.0


FRACAO_DA_NYQUIST = 0.98


@dataclass(frozen=True)
class ResultadoDoAliasing:
    componentes: list
    taxas_hz: list[float]
    faixas_hz: list[tuple[float, float]]
    pisos_db: list[float]
    n_picos: list[int]
    ambiguas: list[tuple[float, float]] = field(default_factory=list)
    unidade: str = "dBV no pino do ADC"

    @property
    def reais(self) -> int:
        return sum(
            1
            for c in self.componentes
            if c.frequencia_entrada_hz is not None and all(r for r, p in zip(c.reais, c.picos) if p is not None)
        )

    @property
    def sem_par(self) -> int:
        return sum(1 for c in self.componentes if c.frequencia_entrada_hz is None)


def aliasing(
    capturas: list[tuple[api.Captura, int]],
    p: ParametrosDoAliasing = ParametrosDoAliasing(),
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> ResultadoDoAliasing:
    """O pareamento das capturas ``(captura, canal)`` (ver o começo do módulo). Levanta ``api.ErroSHAN`` com o
    motivo: menos de duas, mais de :data:`aliasing.LETRAS`, duas na mesma taxa, curtas demais."""
    if not 2 <= len(capturas) <= len(al.LETRAS):
        raise api.ErroSHAN(f"escolha de 2 a {len(al.LETRAS)} capturas do mesmo sinal, cada uma numa taxa")
    canais = [cap.canal(numero) for cap, numero in capturas]
    taxas = [c.taxa_hz for c in canais]
    for i in range(len(taxas)):
        for j in range(i + 1, len(taxas)):
            if abs(taxas[i] - taxas[j]) <= p.tolerancia_hz:
                raise api.ErroSHAN(
                    f"as capturas {al.LETRAS[i]} e {al.LETRAS[j]} têm a mesma taxa por canal "
                    f"({taxas[i]:.0f} S/s): cada captura tem de estar numa taxa (ex.: 400000, 390625 e "
                    "320000)"
                )
    em_volts = all(c.faixa_confiavel for c in canais)
    faixas, picos, pisos = [], [], []
    for k, (c, fs) in enumerate(zip(canais, taxas)):
        if cancelado is not None and cancelado():
            raise api.Cancelado()
        inicio = int(round(p.inicio_s * fs))
        fim = min(len(c.amostras), inicio + int(p.max_segundos * fs))
        if fim - inicio < 4 * fs / p.resolucao_hz:
            raise api.ErroSHAN(
                f"a captura {al.LETRAS[k]} é curta demais para a resolução de {p.resolucao_hz:g} Hz "
                f"({max(fim - inicio, 0)} amostras)"
            )
        codigos = np.asarray(c.amostras[inicio:fim])
        sinal = (
            converter_para_tensao(codigos, c.faixa_v, 1.0, c.formato, c.offset_v)
            if em_volts
            else codigos.astype(np.float64)
        )
        f_max = min(p.freq_max_hz or math.inf, FRACAO_DA_NYQUIST * fs / 2)
        if f_max <= p.freq_min_hz:
            raise api.ErroSHAN(f"captura {al.LETRAS[k]}: a faixa analisada é vazia ({p.freq_min_hz:g} a {f_max:g} Hz)")
        achados, piso = al.picos_do_sinal(
            sinal, fs, p.freq_min_hz, f_max, p.acima_do_piso_db, p.resolucao_hz, DISTANCIA_MINIMA_PICOS_PADRAO
        )
        faixas.append((p.freq_min_hz, f_max))
        picos.append(achados)
        pisos.append(piso)
        if progresso is not None:
            progresso((k + 1) / (len(canais) + 1))
    componentes = al.parear_varias(picos, taxas, faixas, p.tolerancia_hz, p.tolerancia_db, p.f_max_entrada_hz)
    ambiguas = al.entradas_ambiguas_em_todas(taxas, min(f[1] for f in faixas), p.f_max_entrada_hz, p.tolerancia_hz)
    return ResultadoDoAliasing(
        componentes,
        taxas,
        faixas,
        pisos,
        [len(x) for x in picos],
        ambiguas,
        "dBV no pino do ADC" if em_volts else "dB re 1 LSB",
    )
