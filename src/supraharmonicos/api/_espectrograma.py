"""O espectrograma e a crista que se segue nele."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import cristas
from ..constantes import JANELA_PADRAO_WELCH, RESOLUCAO_WELCH_PADRAO, SOBREPOSICAO_WELCH_PADRAO
from ..erros import ErroSHAN
from ..espectro import (
    calcular_espectrograma,
    enbw_bins,
    graus_de_liberdade_do_welch,
    obter_janela,
    resolver_nome_janela,
    rotulo_janela_completo,
    tamanho_segmento_welch,
)
from ..trechos_ruins import Trechos
from ._comum import Cancelar, Progresso
from ._espectro import KAISER_BETA_PADRAO, ParametrosEspectro


@dataclass(frozen=True)
class ParametrosEspectrograma:
    """O espectrograma (``--espectrograma``): os segmentos do Welch (``janela`` None é a Hann), reunidos em até
    ``max_colunas`` colunas, cada uma a média da potência dos seus segmentos."""

    janela: str | None = None
    kaiser_beta: float = KAISER_BETA_PADRAO
    modo: str = "tom"
    resolucao_hz: float = RESOLUCAO_WELCH_PADRAO
    sobreposicao: float = SOBREPOSICAO_WELCH_PADRAO
    max_colunas: int = 600

    @property
    def janela_canonica(self) -> str:
        return resolver_nome_janela(self.janela or JANELA_PADRAO_WELCH)

    def validar(self, taxa_hz: float) -> None:
        ParametrosEspectro(
            "welch", self.janela, self.kaiser_beta, self.modo, self.resolucao_hz, self.sobreposicao
        ).validar(taxa_hz)
        if self.max_colunas < 1:
            raise ErroSHAN(f"o espectrograma precisa de pelo menos 1 coluna (recebido {self.max_colunas}).")


@dataclass(frozen=True, eq=False)
class Espectrograma:
    """``db[k, i]``: o nível da coluna ``k`` (centrada em ``tempos_s[k]``, desde o início do sinal recebido) na
    frequência ``freqs_hz[i]``, na convenção de ``parametros.modo``."""

    tempos_s: np.ndarray
    freqs_hz: np.ndarray
    db: np.ndarray
    parametros: ParametrosEspectrograma
    taxa_hz: float
    janela: str
    rotulo_janela: str


def espectrograma(
    sinal,
    taxa_hz: float,
    parametros: ParametrosEspectrograma = ParametrosEspectrograma(),
    *,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
    ignorar: Trechos = (),
) -> Espectrograma:
    """O espectro ao longo do tempo (``espectro.calcular_espectrograma``, o ``--espectrograma`` da CLI). Lê o sinal
    um lote de segmentos por vez (``sinal`` pode ser um memmap). ``ignorar``: os trechos ruins, em amostras; uma coluna
    só com eles sai com NaN."""
    p = parametros
    p.validar(taxa_hz)
    janela = p.janela_canonica
    tempos, freqs, matriz = calcular_espectrograma(
        sinal,
        taxa_hz,
        janela,
        p.kaiser_beta,
        p.resolucao_hz,
        p.sobreposicao,
        p.modo,
        p.max_colunas,
        progresso=progresso,
        cancelado=cancelado,
        ignorar=ignorar,
    )
    return Espectrograma(
        tempos, freqs, matriz, p, float(taxa_hz), janela, rotulo_janela_completo(janela, p.kaiser_beta)
    )


def seguir_crista(
    espectrograma_: Espectrograma,
    faixa_hz: tuple[float, float],
    *,
    largura_hz: float | None = None,
    salto_hz: float | None = None,
    ignorar_o_parado: bool = False,
) -> cristas.Crista:
    """A emissão mais forte da faixa, seguida no tempo (``cristas.seguir``), com o limiar do ruído deste espectrograma."""
    e, p = espectrograma_, espectrograma_.parametros
    n = tamanho_segmento_welch(e.taxa_hz, p.resolucao_hz)
    janela = obter_janela(e.janela, n, p.kaiser_beta)
    medias = 1.0
    if len(e.tempos_s) > 1:
        passo = max(1, int(round(n * (1.0 - p.sobreposicao))))
        segmentos = max(1, round(float(e.tempos_s[1] - e.tempos_s[0]) * e.taxa_hz / passo))
        medias = graus_de_liberdade_do_welch(janela, passo, segmentos) / 2
    por_bin = 1 / (2 * enbw_bins(e.janela, n, p.kaiser_beta)) if p.modo == "tom" else float(e.freqs_hz[1])
    return cristas.seguir(
        e.tempos_s,
        e.freqs_hz,
        10 ** (e.db / 10) * por_bin,
        faixa_hz,
        largura_hz=largura_hz,
        salto_hz=salto_hz,
        ignorar_o_parado=ignorar_o_parado,
        medias=medias,
    )
