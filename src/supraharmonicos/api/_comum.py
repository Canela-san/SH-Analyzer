"""O que as contas da frequência e do tempo dividem: as validações e os tipos do andamento."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from ..erros import ErroSHAN
from ..sinal_em_blocos import Sinal, SinalEmBlocos

FREQ_MIN_FUNDAMENTAL = 45.0  # a busca da fundamental do adc_tool (--freq-min, --freq-max)
FREQ_MAX_FUNDAMENTAL = 65.0
Progresso = Callable[[float], None]
Cancelar = Callable[[], bool]


def _sinal_float(sinal) -> Sinal:
    """O sinal em ``float64`` na memória; o que já vem em blocos fica em blocos."""
    return sinal if isinstance(sinal, SinalEmBlocos) else np.asarray(sinal, dtype=np.float64)


def _validar_fundamental(freq_min: float, freq_max: float) -> None:
    if not (math.isfinite(freq_min) and math.isfinite(freq_max) and 0 < freq_min < freq_max):
        raise ErroSHAN(
            f"a busca da fundamental precisa de 0 < mínimo < máximo (recebido {freq_min:g} a {freq_max:g} Hz)."
        )


def _validar_taxa(taxa_hz: float) -> None:
    if not (math.isfinite(taxa_hz) and taxa_hz > 0):
        raise ErroSHAN(f"a taxa de amostragem precisa ser positiva (recebido {taxa_hz!r} Hz).")
