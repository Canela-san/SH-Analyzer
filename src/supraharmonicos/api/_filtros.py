"""Os filtros e a sonda: a cadeia de transformações de um traço."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from ..constantes import ORDEM_FILTRO_PADRAO
from ..erros import ErroSHAN
from ..filtros import TipoDoSciPy, aplicar_filtro_digital, projetar_filtro_sos
from ..sonda import PerfilSonda, alcance_da_correcao, carregar_perfil_sonda
from ._comum import _validar_taxa

TIPOS_DE_FILTRO: dict[str, TipoDoSciPy] = {
    "passa_baixas": "low",
    "passa_altas": "high",
    "passa_faixa": "bandpass",
    "rejeita_faixa": "bandstop",
}
"""Os filtros Butterworth, pelo nome da interface, e o tipo do SciPy de cada um."""
ORDEM_MAXIMA_DO_FILTRO = 10


def validar_filtro(tipo: str, cortes, ordem: int, taxa_hz: float) -> tuple[float, ...]:
    """Confere um filtro para um sinal a ``taxa_hz`` e devolve os cortes como uma tupla: um (passa-baixas,
    passa-altas) ou dois, o inferior e o superior (passa-faixa, rejeita-faixa), entre 0 e a Nyquist. Levanta
    ``ErroSHAN`` com o motivo."""
    _validar_taxa(taxa_hz)
    if tipo not in TIPOS_DE_FILTRO:
        raise ErroSHAN(f"filtro desconhecido: {tipo!r} (use {', '.join(TIPOS_DE_FILTRO)}).")
    try:
        cortes = tuple(float(c) for c in np.atleast_1d(np.asarray(cortes, dtype=float)))
    except (TypeError, ValueError):
        raise ErroSHAN(
            f"cortes inválidos para o filtro: {cortes!r}.",
            o_que_fazer="Dê os cortes em Hz, como números positivos.",
            ajuda="transformacoes",
        ) from None
    esperados = 2 if tipo in ("passa_faixa", "rejeita_faixa") else 1
    if len(cortes) != esperados:
        raise ErroSHAN(
            f"o filtro {tipo.replace('_', '-')} tem {esperados} corte(s), não {len(cortes)}.",
            o_que_fazer="Dê um corte no passa-altas e no passa-baixas, e dois no passa-faixa e no rejeita-faixa.",
            ajuda="transformacoes",
        )
    nyquist = taxa_hz / 2.0
    for corte in cortes:
        if not (math.isfinite(corte) and 0.0 < corte < nyquist):
            raise ErroSHAN(f"o corte de {corte:g} Hz precisa ficar entre 0 e a Nyquist do canal ({nyquist:g} Hz).")
    if esperados == 2 and not cortes[0] < cortes[1]:
        raise ErroSHAN(f"o corte inferior ({cortes[0]:g} Hz) precisa ser menor que o superior ({cortes[1]:g} Hz).")
    if not (isinstance(ordem, int) and not isinstance(ordem, bool) and 1 <= ordem <= ORDEM_MAXIMA_DO_FILTRO):
        raise ErroSHAN(
            f"a ordem do filtro precisa ser um inteiro de 1 a {ORDEM_MAXIMA_DO_FILTRO} (recebido {ordem!r})."
        )
    return cortes


def projetar_filtro(tipo: str, cortes, ordem: int, taxa_hz: float) -> np.ndarray:
    """O Butterworth em seções de 2ª ordem (a forma que o ``sosfilt`` do SciPy recebe), já validado."""
    cortes = validar_filtro(tipo, cortes, ordem, taxa_hz)
    return projetar_filtro_sos(taxa_hz, TIPOS_DE_FILTRO[tipo], cortes[0] if len(cortes) == 1 else cortes, ordem)


def filtrar(sinal, taxa_hz: float, tipo: str, cortes, ordem: int = ORDEM_FILTRO_PADRAO) -> np.ndarray:
    """``sinal`` filtrado pelo Butterworth de fase zero (``sosfiltfilt``), como o ``--filtro-passa-alta`` e o
    ``--filtro-passa-baixa`` do ``adc_tool`` (``filtros.aplicar_filtro_digital``) com ``--ordem-filtro``."""
    cortes = validar_filtro(tipo, cortes, ordem, taxa_hz)
    return aplicar_filtro_digital(
        np.asarray(sinal, dtype=np.float64),
        taxa_hz,
        TIPOS_DE_FILTRO[tipo],
        cortes[0] if len(cortes) == 1 else cortes,
        ordem,
    )


def carregar_perfil(caminho: Path | str) -> PerfilSonda:
    """Um perfil de sonda (o ``.json`` do ``gerar_perfil_sonda``) escolhido pelo usuário. Levanta ``ErroSHAN`` para
    um arquivo que falta ou que não é um perfil."""
    return carregar_perfil_sonda(Path(caminho))


def margem_da_correcao_sonda(perfil: PerfilSonda, taxa_hz: float, tolerancia: float = 1e-9) -> int:
    """As amostras de cada lado que um trecho corrigido em pedaços precisa para que o miolo saia como a correção do
    sinal inteiro (``sonda.alcance_da_correcao``): ~16 000 a 200 kS/s para uma sonda de 1 polo em 30 kHz."""
    _validar_taxa(taxa_hz)
    return alcance_da_correcao(perfil, taxa_hz, tolerancia)
