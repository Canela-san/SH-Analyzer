"""As medidas de uma região do tempo e o aquecimento das contas."""

from __future__ import annotations

import sys
import threading
import types
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np

from ..constantes import FREQ_MAX_FUNDAMENTAL, FREQ_MIN_FUNDAMENTAL
from ..erros import ErroSHAN
from ..fundamental import cruzamentos_da_fundamental
from ..metricas_captura import calcular_basicas
from ._captura import Captura, sinal_do_canal

FUNDAMENTAL_NAO_CALCULADA = "a fundamental não foi calculada neste trecho"


@dataclass(frozen=True)
class MedidasDaRegiao:
    """As medidas de um trecho de um canal, na unidade do canal (com o ganho e o offset de quem chamou)."""

    n_amostras: int
    duracao_s: float
    media: float
    rms: float  # com o DC
    rms_ac: float  # sem o DC (o desvio padrão)
    minimo: float
    maximo: float
    pico_a_pico: float
    pico: float  # o maior valor absoluto
    f1_hz: float | None  # a fundamental pelos cruzamentos por zero; None sem uma fundamental no trecho
    problema_f1: str = ""  # por que não há f1 ('' se há)


def medir_regiao(
    captura: Captura,
    canal: int,
    inicio: int,
    fim: int,
    *,
    corrigir_sonda: bool = False,
    ganho: float = 1.0,
    offset: float = 0.0,
    freq_min: float = FREQ_MIN_FUNDAMENTAL,
    freq_max: float = FREQ_MAX_FUNDAMENTAL,
    fundamental: bool = True,
) -> MedidasDaRegiao:
    """As medidas das amostras ``[inicio, fim)`` de ``canal`` (nunca do desenho): a média, os RMS, os extremos e a
    fundamental, pelas mesmas contas da CLI (``metricas_captura.calcular_basicas`` e
    ``fundamental.cruzamentos_da_fundamental``, a busca do ``--fft``). ``ganho`` e ``offset`` são os do traço,
    aplicados depois da conversão do canal. Levanta ``ErroSHAN`` com menos de 2 amostras; um trecho sem fundamental
    só deixa ``f1_hz`` vazio, com o motivo. Com ``fundamental=False``, a f1 não é calculada (ela é a conta cara:
    ~1 s a cada 4 M amostras, contra ~0,02 s das outras)."""
    c = captura.canal(canal)
    sinal = sinal_do_canal(captura, canal, inicio, fim, corrigir_sonda=corrigir_sonda) * ganho + offset
    return medir_sinal(sinal, c.taxa_hz, freq_min=freq_min, freq_max=freq_max, fundamental=fundamental)


def medir_sinal(
    sinal,
    taxa_hz: float,
    *,
    freq_min: float = FREQ_MIN_FUNDAMENTAL,
    freq_max: float = FREQ_MAX_FUNDAMENTAL,
    fundamental: bool = True,
) -> MedidasDaRegiao:
    """As medidas de :func:`medir_regiao` sobre um sinal já na unidade física (o de um traço com a sua cadeia de
    transformações, por exemplo). Levanta ``ErroSHAN`` com menos de 2 amostras."""
    sinal = np.asarray(sinal, dtype=np.float64)
    basicas = calcular_basicas(sinal, taxa_hz)
    if not fundamental:
        f1, problema = None, FUNDAMENTAL_NAO_CALCULADA
    else:
        try:
            _, f1, problema = *cruzamentos_da_fundamental(sinal, taxa_hz, freq_min, freq_max), ""
        except ErroSHAN as e:
            f1, problema = None, str(e)
    return MedidasDaRegiao(
        n_amostras=basicas.n_amostras,
        duracao_s=basicas.duracao_s,
        media=basicas.media,
        rms=basicas.rms_total,
        rms_ac=basicas.rms_ac,
        minimo=basicas.minimo,
        maximo=basicas.maximo,
        pico_a_pico=basicas.pico_a_pico,
        pico=max(abs(basicas.minimo), abs(basicas.maximo)),
        f1_hz=f1,
        problema_f1=problema,
    )


_aquecido = threading.Event()
_trava_do_aquecimento = threading.Lock()


def _percentil_do_scipy(*args, **kwargs):
    """O ``scipy.stats.scoreatpercentile`` de verdade, carregado no primeiro uso (ver :func:`_sem_o_stats`)."""
    from scipy.stats import scoreatpercentile

    return scoreatpercentile(*args, **kwargs)


@contextmanager
def _sem_o_stats():
    """Enquanto o ``scipy.signal`` é importado, um ``scipy.stats`` de uma função só no lugar do inteiro.

    O ``scipy.signal`` importa o ``scipy.stats`` por uma função do ``find_peaks_cwt``, que ninguém aqui usa, e ele é 40 % do
    tempo da primeira conta (~0,8 s com o GIL preso). A função do lugar dele chama a de verdade, e depois deste bloco
    ``import scipy.stats`` carrega o inteiro, como sempre."""
    nome = "scipy.stats"
    if nome in sys.modules:
        yield
        return
    leve = types.ModuleType(nome)
    leve.scoreatpercentile = _percentil_do_scipy  # type: ignore[attr-defined]
    sys.modules[nome] = leve
    try:
        yield
    finally:
        if sys.modules.get(nome) is leve:
            del sys.modules[nome]


def aquecer() -> None:
    """Importa agora os módulos que as contas importam sob demanda (o SciPy da fundamental, do espectro, dos filtros,
    da sonda e da exportação). A interface chama isto em segundo plano logo depois de abrir (a primeira medida não paga
    a importação, ~1,2 s com o GIL preso) e **no começo de toda tarefa**: duas threads importando o SciPy ao mesmo
    tempo podem cair no deadlock das travas de importação do Python (``_DeadlockError`` em ``scipy.linalg``), e a
    conta de uma delas falhava. Com a trava, só uma importa, e as outras esperam; depois da primeira vez, custa nada."""
    if _aquecido.is_set():
        return
    with _trava_do_aquecimento:
        if _aquecido.is_set():
            return
        with _sem_o_stats():
            import scipy.fft  # noqa: F401
            import scipy.interpolate  # noqa: F401
            import scipy.io  # noqa: F401
            import scipy.optimize  # noqa: F401
            import scipy.signal  # noqa: F401
            import scipy.signal.windows  # noqa: F401

        _aquecido.set()
