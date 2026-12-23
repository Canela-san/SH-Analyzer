"""As bandas de 200 Hz da IEC 61000-4-7 e a tabela dos harmônicos."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..bandas_iec import (
    FREQ_MIN_IEC_HZ,
    LARGURA_BANDA_IEC_HZ,
    BandasIEC,
    agregar_iec,
    calcular_bandas_iec,
    ciclos_por_janela_iec,
    janelas_dos_cruzamentos,
)
from ..constantes import FREQ_MAX_FUNDAMENTAL, FREQ_MIN_FUNDAMENTAL
from ..erros import ErroSHAN
from ..fundamental import cruzamentos_da_fundamental, recortar_ciclos_inteiros
from ..harmonicos import CICLOS_CONFIAVEIS, TabelaHarmonicos, calcular_harmonicos  # noqa: F401 (publicado)
from ..trechos_ruins import Trechos
from ._avisos import Aviso, capturar_avisos
from ._comum import Cancelar, Progresso, _sinal_float, _validar_fundamental, _validar_taxa

ORDEM_MAXIMA_IEC = 40  # a IEC 61000-4-7 define o THD até a ordem 40


@dataclass(frozen=True)
class ParametrosBandasIEC:
    """As bandas da IEC 61000-4-7, anexo B (``--bandas-iec``; ver ``bandas_iec``): de ``freq_min`` a ``freq_max``
    (a Nyquist, por padrão), de ``largura_hz`` cada, em janelas de 200 ms. ``sincronizar``: janelas de 10 ou 12
    ciclos da fundamental medida (``--bandas-iec-sincronizar``); ``agregar``: também as séries de ~3 s e de 10 min
    (``--bandas-iec-agregar``)."""

    freq_min: float = FREQ_MIN_IEC_HZ
    freq_max: float | None = None
    largura_hz: float = LARGURA_BANDA_IEC_HZ
    sincronizar: bool = False
    agregar: bool = False
    freq_min_fundamental: float = FREQ_MIN_FUNDAMENTAL
    freq_max_fundamental: float = FREQ_MAX_FUNDAMENTAL

    def validar(self, taxa_hz: float) -> None:
        _validar_taxa(taxa_hz)
        if not (math.isfinite(self.largura_hz) and self.largura_hz > 0):
            raise ErroSHAN(f"a largura das bandas precisa ser positiva (recebido {self.largura_hz:g} Hz).")
        nyquist = taxa_hz / 2.0
        maximo = nyquist if self.freq_max is None else min(self.freq_max, nyquist)
        if self.freq_min < 0 or maximo - self.freq_min < self.largura_hz:
            raise ErroSHAN(
                f"nenhuma banda de {self.largura_hz:g} Hz cabe entre {self.freq_min:g} e {maximo:g} Hz "
                f"(Nyquist: {nyquist:g} Hz).",
                o_que_fazer="Reduza a frequência mínima, ou use uma captura com uma taxa maior.",
                ajuda="bandas",
            )
        if self.sincronizar:
            _validar_fundamental(self.freq_min_fundamental, self.freq_max_fundamental)


@dataclass(frozen=True, eq=False)
class ResultadoBandasIEC:
    """As bandas (``bandas_iec.BandasIEC``: os níveis de cada banda em cada janela e as estatísticas) e o que as
    produziu."""

    bandas: BandasIEC
    parametros: ParametrosBandasIEC
    janelas_descartadas: int = 0  # sincronizadas: as que não tinham os ciclos dentro de ±0,03 %
    avisos: tuple[Aviso, ...] = ()


def bandas_iec(
    sinal,
    taxa_hz: float,
    parametros: ParametrosBandasIEC = ParametrosBandasIEC(),
    *,
    referencia=None,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
    ignorar: Trechos = (),
) -> ResultadoBandasIEC:
    """As bandas de ``sinal`` pela IEC 61000-4-7, anexo B: as contas do ``adc_tool --bandas-iec``
    (``bandas_iec.calcular_bandas_iec`` e ``agregar_iec``).

    Sincronizadas, as janelas seguem a fundamental de ``referencia`` (por padrão o próprio sinal). A CLI usa o
    primeiro canal de tensão: a tensão da rede sempre tem a fundamental, e uma corrente pode não ter. As janelas
    são lidas uma a uma (``sinal`` pode ser um memmap), com ``progresso`` e ``cancelado``. ``ignorar``: os trechos ruins,
    em amostras; as janelas que tocam num deles saem com NaN, fora das estatísticas."""
    p = parametros
    p.validar(taxa_hz)
    limites = ciclos = f0 = None
    descartadas = 0
    with capturar_avisos() as avisos:
        if p.sincronizar:
            ref = _sinal_float(sinal if referencia is None else referencia)
            cruzamentos, f0 = cruzamentos_da_fundamental(ref, taxa_hz, p.freq_min_fundamental, p.freq_max_fundamental)
            ciclos = ciclos_por_janela_iec(f0)
            limites, descartadas = janelas_dos_cruzamentos(cruzamentos, ciclos)
            if len(limites) < 1:
                raise ErroSHAN(
                    f"as bandas sincronizadas precisam de pelo menos {ciclos} ciclos completos e estáveis "
                    f"da fundamental no trecho; há {len(cruzamentos) - 1} ciclo(s)."
                )
            if descartadas:
                avisos.append(
                    Aviso(
                        "aviso",
                        f"{descartadas} janela(s) descartada(s) por não terem {ciclos} ciclos "
                        "dentro de ±0,03 % (a borda do trecho, ou um salto de fase ou uma falta "
                        "de tensão; a IEC 61000-4-30 manda sinalizar esses intervalos).",
                    )
                )
        resultado = calcular_bandas_iec(
            sinal,
            taxa_hz,
            p.freq_min,
            p.freq_max,
            p.largura_hz,
            limites=limites,
            ciclos_por_janela=ciclos,
            f0_hz=f0,
            progresso=progresso,
            cancelado=cancelado,
            ignorar=ignorar,
        )
        if p.agregar:
            resultado = agregar_iec(resultado)
            if not resultado.agregados:
                avisos.append(
                    Aviso(
                        "aviso",
                        f"o trecho tem {len(resultado.tempos_s)} janela(s); um intervalo de "
                        "150/180 ciclos (~3 s) precisa de 15. Nenhuma série agregada.",
                    )
                )
    return ResultadoBandasIEC(resultado, p, descartadas, tuple(avisos))


@dataclass(frozen=True)
class ParametrosHarmonicos:
    """A tabela dos harmônicos (``--fft --harmonicos N``): as ordens 1 a ``ordem_maxima`` num trecho recortado em
    ciclos inteiros da fundamental (``n_ciclos`` None: todos os ciclos completos do trecho)."""

    ordem_maxima: int = ORDEM_MAXIMA_IEC
    n_ciclos: int | None = None
    freq_min_fundamental: float = FREQ_MIN_FUNDAMENTAL
    freq_max_fundamental: float = FREQ_MAX_FUNDAMENTAL

    def validar(self, taxa_hz: float) -> None:
        _validar_taxa(taxa_hz)
        _validar_fundamental(self.freq_min_fundamental, self.freq_max_fundamental)
        if self.ordem_maxima < 1:
            raise ErroSHAN(f"a ordem máxima dos harmônicos precisa ser >= 1 (recebido {self.ordem_maxima}).")
        if self.n_ciclos is not None and self.n_ciclos < 1:
            raise ErroSHAN(f"o número de ciclos precisa ser >= 1 (recebido {self.n_ciclos}).")


@dataclass(frozen=True, eq=False)
class ResultadoHarmonicos:
    """A tabela (``harmonicos.TabelaHarmonicos``: cada ordem com a componente, o grupo, o subgrupo e a fase, e o THD,
    o THDG e o THDS) e o trecho de ciclos inteiros que a produziu, ``[inicio_local, fim_local)`` no sinal recebido."""

    tabela: TabelaHarmonicos
    parametros: ParametrosHarmonicos
    inicio_local: int
    fim_local: int
    avisos: tuple[Aviso, ...] = ()


def harmonicos(sinal, taxa_hz: float, parametros: ParametrosHarmonicos = ParametrosHarmonicos()) -> ResultadoHarmonicos:
    """Os harmônicos de ``sinal`` pela IEC 61000-4-7 (``harmonicos.calcular_harmonicos``), da janela retangular
    sincronizada pelos cruzamentos por zero: as contas do ``adc_tool --fft --harmonicos``. Levanta ``ErroSHAN`` se o
    trecho não tem a fundamental."""
    p = parametros
    p.validar(taxa_hz)
    with capturar_avisos() as avisos:
        trecho, inicio, fim, f0, n_ciclos = recortar_ciclos_inteiros(
            _sinal_float(sinal), taxa_hz, p.freq_min_fundamental, p.freq_max_fundamental, p.n_ciclos
        )
        tabela = calcular_harmonicos(trecho, taxa_hz, f0, n_ciclos, p.ordem_maxima)
    return ResultadoHarmonicos(tabela, p, inicio, fim, tuple(avisos))
