"""Os índices de qualidade de energia de um sinal (F7.6; docs/history/gui-progress.md, 4h).

**Os índices** (:func:`indices`) seguem a IEC 61000-4-30 (classe A, onde dá): a janela de medição é de 10 ciclos numa
rede de 50 Hz e de 12 numa de 60 Hz (~200 ms), **sincronizada** com a fundamental (os cruzamentos por zero do motor,
``fundamental.cruzamentos_da_fundamental``); em cada uma, a frequência (os ciclos ÷ o tempo deles), o RMS, a FFT retangular
dos ciclos inteiros (os harmônicos caem nos bins h·N), e daí o THD (até a 40ª, a IEC 61000-4-7), o fator K (o da
corrente: Σh²·I²ₕ ÷ ΣI²ₕ, até a 50ª), o fator de crista (o pico ÷ o RMS), o fator de forma (o RMS ÷ a média do módulo)
e o RMS das faixas de 2 a 9 kHz e de 9 a 150 kHz (os supraharmônicos, a soma da potência dos bins da faixa). **A
agregação** de 150/180 ciclos (~3 s) junta 15 janelas: o RMS das grandezas de RMS, a média das outras. **As
estatísticas** de cada índice: o mínimo, a média, o P95, o P99 e o máximo das janelas.

A captura inteira não vai para a memória: o sinal é lido em pedaços de :data:`PEDACO` amostras, com a sobreposição de
alguns ciclos (os cruzamentos de um pedaço não dependem da borda dele). Vários pedaços são lidos e filtrados ao mesmo
tempo (DES-08); as janelas, que seguem umas às outras, saem na ordem, com as FFTs em lotes.

Depende de: ``constantes``, ``erros``, ``fundamental``, ``sinal_em_blocos``, ``trechos_ruins``.
"""

from __future__ import annotations

import math
import os
from collections import deque
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from . import trechos_ruins
from .constantes import FREQ_MAX_FUNDAMENTAL, FREQ_MIN_FUNDAMENTAL
from .erros import Cancelado, ErroSHAN
from .fundamental import cruzamentos_da_fundamental
from .sinal_em_blocos import Sinal
from .trechos_ruins import Trechos

PEDACO = 1 << 20
"""As amostras de cada pedaço lido (~10 s a 200 kS/s)."""
JANELAS_POR_LOTE = 16
"""As janelas de uma mesma FFT: juntas, o processador as calcula de quatro em quatro, e as threads não disputam a trava
do Python (uma janela por tarefa rendia só 1,7×)."""
SOBRA_EM_CICLOS = 3
SOBREPOSICAO_S = (12 + 2 * SOBRA_EM_CICLOS + 1) / 45.0
"""O que um pedaço repete do anterior: a última janela dele pode ter ficado de fora, mais as sobras dos dois lados."""
PEDACO_MINIMO_S = (2 * 12 + 2 * SOBRA_EM_CICLOS) / 45.0
"""O menor pedaço: duas janelas e as sobras dos dois lados na menor fundamental (45 Hz)."""
ORDEM_DO_THD = 40
ORDEM_DO_FATOR_K = 50
JANELAS_DA_AGREGACAO = 15
FAIXAS_SUPRA = ((2_000.0, 9_000.0), (9_000.0, 150_000.0))
LIMIAR_DO_AFUNDAMENTO = 0.90
LIMIAR_DA_ELEVACAO = 1.10
INDICES = ("frequencia", "rms", "thd", "fator_k", "crista", "forma", "supra_2_9k", "supra_9_150k")
NOMES_DOS_INDICES = {
    "frequencia": "Frequência",
    "rms": "RMS",
    "thd": "THD",
    "fator_k": "Fator K",
    "crista": "Fator de crista",
    "forma": "Fator de forma",
    "supra_2_9k": "RMS de 2 a 9 kHz",
    "supra_9_150k": "RMS de 9 a 150 kHz",
}
INDICES_DE_RMS = ("rms", "supra_2_9k", "supra_9_150k")


@dataclass(frozen=True)
class EstatisticaDoIndice:
    minimo: float
    media: float
    p95: float
    p99: float
    maximo: float


@dataclass(frozen=True)
class IndicesDeQualidade:
    """Os índices de cada janela de 10/12 ciclos (``inicios_s``: o começo de cada uma, no tempo do canal, em s, a
    partir do começo da captura) e os agregados de 150/180 ciclos; ``ciclos_por_janela``: 10 ou 12."""

    inicios_s: np.ndarray
    valores: dict[str, np.ndarray]
    agregados_s: np.ndarray
    agregados: dict[str, np.ndarray]
    ciclos_por_janela: int
    estatisticas: dict[str, EstatisticaDoIndice] = field(default_factory=dict)
    trechos_sem_fundamental: int = 0
    rms_meio_minimo: np.ndarray | None = None  # o menor e o maior RMS de meio ciclo em cada janela
    rms_meio_maximo: np.ndarray | None = None

    @property
    def n_janelas(self) -> int:
        return len(self.inicios_s)

    def marcadas(self, referencia: float | None = None) -> np.ndarray:
        """As janelas marcadas (o *flagging* da IEC 61000-4-30): as que têm um RMS de meio ciclo abaixo de 90 % ou
        acima de 110 % da referência (a dada, ou a mediana do RMS das janelas), num afundamento, numa elevação ou numa
        interrupção. A norma tira os valores delas das estatísticas, e marca os agregados que as incluem: a
        frequência, o THD e os outros índices de uma janela com um degrau na tensão não descrevem a rede."""
        vazio = np.zeros(self.n_janelas, dtype=bool)
        if self.rms_meio_minimo is None or self.rms_meio_maximo is None or not self.n_janelas:
            return vazio
        ref = referencia or float(np.nanmedian(self.valores["rms"]))
        if not ref > 0:
            return vazio
        with np.errstate(invalid="ignore"):
            return (self.rms_meio_minimo < LIMIAR_DO_AFUNDAMENTO * ref) | (
                self.rms_meio_maximo > LIMIAR_DA_ELEVACAO * ref
            )

    def agregados_marcados(self, marcadas: np.ndarray) -> np.ndarray:
        """Os agregados que incluem uma janela marcada."""
        n_ag = len(self.agregados_s)
        if not n_ag:
            return np.zeros(0, dtype=bool)
        return marcadas[: n_ag * JANELAS_DA_AGREGACAO].reshape(n_ag, JANELAS_DA_AGREGACAO).any(axis=1)

    def estatisticas_de(self, manter: np.ndarray) -> dict[str, EstatisticaDoIndice]:
        """As estatísticas só das janelas de ``manter`` (as não marcadas, por exemplo)."""
        return {nome: _estatistica(v[manter]) for nome, v in self.valores.items()}


def _estatistica(x: np.ndarray) -> EstatisticaDoIndice:
    x = x[np.isfinite(x)]
    if not len(x):
        return EstatisticaDoIndice(*(math.nan,) * 5)
    return EstatisticaDoIndice(
        float(np.min(x)), float(np.mean(x)), float(np.percentile(x, 95)), float(np.percentile(x, 99)), float(np.max(x))
    )


def _indices_das_janelas(
    x: np.ndarray, janelas: list[tuple[int, int, float]], n_ciclos: int, taxa_hz: float, threads: int
) -> list[dict[str, float]]:
    """Os índices de cada janela ``(início, fim, duração em s)`` de ``x``, na ordem; as de mesmo tamanho (duas amostras
    de diferença, no máximo, numa rede estável) vão em lotes para a FFT."""
    from scipy.fft import rfft  # sob demanda: só quem calcula paga o SciPy

    por_tamanho: dict[int, list[int]] = {}
    for k, (i0, i1, _) in enumerate(janelas):
        por_tamanho.setdefault(i1 - i0, []).append(k)
    prontas: list[dict[str, float]] = [{} for _ in janelas]
    for quais in por_tamanho.values():
        for j in range(0, len(quais), JANELAS_POR_LOTE):
            lote = quais[j : j + JANELAS_POR_LOTE]
            sinais = np.stack([x[janelas[k][0] : janelas[k][1]] for k in lote])
            espectros = np.asarray(rfft(sinais, axis=1, workers=threads))
            for k, sinal, espectro in zip(lote, sinais, espectros):
                prontas[k] = _indices_da_janela(sinal, espectro, n_ciclos, janelas[k][2], taxa_hz)
    return prontas


def _indices_da_janela(
    x: np.ndarray, espectro: np.ndarray, n_ciclos: int, duracao_s: float, taxa_hz: float
) -> dict[str, float]:
    """Os índices de uma janela ``x`` e da FFT dela."""
    n = len(x)
    rms = math.sqrt(float(np.mean(x * x)))  # sem o np.dot: as threads da OpenBLAS girariam à espera, tomando os núcleos
    potencia = (np.real(espectro) ** 2 + np.imag(espectro) ** 2) * (2.0 / n**2)  # o RMS² de cada componente (sem o DC)
    potencia[0] /= 2.0
    harmonicos = np.array(
        [potencia[h * n_ciclos] if h * n_ciclos < len(potencia) else 0.0 for h in range(1, ORDEM_DO_FATOR_K + 1)]
    )
    h1 = harmonicos[0]
    thd = math.sqrt(float(np.sum(harmonicos[1:ORDEM_DO_THD]))) / math.sqrt(h1) if h1 > 0 else math.nan
    ordens = np.arange(1, ORDEM_DO_FATOR_K + 1)
    fator_k = float(np.sum(ordens**2 * harmonicos) / np.sum(harmonicos)) if np.sum(harmonicos) > 0 else math.nan
    media_abs = float(np.mean(np.abs(x)))
    resolucao = 1.0 / duracao_s
    faixas = []
    for f0, f1 in FAIXAS_SUPRA:
        i0, i1 = math.ceil(f0 / resolucao), math.floor(min(f1, taxa_hz / 2) / resolucao)
        faixas.append(math.sqrt(float(np.sum(potencia[i0 : i1 + 1]))) if i1 >= i0 else math.nan)
    return {
        "frequencia": n_ciclos / duracao_s,
        "rms": rms,
        "thd": thd,
        "fator_k": fator_k,
        "crista": max(float(np.max(x)), -float(np.min(x))) / rms if rms > 0 else math.nan,
        "forma": rms / media_abs if media_abs > 0 else math.nan,
        "supra_2_9k": faixas[0],
        "supra_9_150k": faixas[1],
    }


def cruzamentos_da_rede(x: np.ndarray, taxa_hz: float, estimada: float | None = None) -> tuple[np.ndarray, float]:
    """Os cruzamentos da fundamental do pedaço. ``estimada``: a frequência medida no pedaço anterior (ela só escolhe o
    corte do passa-baixa, e a FFT que a estimaria era mais da metade do custo dos índices: v1.1, D.1)."""
    return cruzamentos_da_fundamental(x, taxa_hz, FREQ_MIN_FUNDAMENTAL, FREQ_MAX_FUNDAMENTAL, freq_estimada=estimada)


def rms_de_meio_ciclo(x: np.ndarray, cruz: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """O RMS de um ciclo, atualizado a cada meio ciclo (os meios ciclos entre os cruzamentos subindo): os instantes
    (o fim de cada janela, em amostras de ``x``) e os valores."""
    meios = np.sort(np.concatenate([cruz, (cruz[:-1] + cruz[1:]) / 2]))
    if len(meios) < 3:
        return np.zeros(0), np.zeros(0)
    quadrados = np.concatenate([[0.0], np.cumsum(np.asarray(x, dtype=np.float64) ** 2)])
    idx = np.clip(np.round(meios).astype(np.int64), 0, len(x))
    a, b = idx[:-2], idx[2:]
    validos = b > a
    a, b = a[validos], b[validos]
    return meios[2:][validos], np.sqrt(np.maximum(quadrados[b] - quadrados[a], 0.0) / (b - a))


@dataclass(frozen=True, eq=False)
class _Pedaco:
    """As amostras ``[a, b)`` do trecho, com o que as janelas precisam; ``f1`` zero: sem a fundamental."""

    a: int
    b: int
    x: np.ndarray
    f1: float = 0.0
    cruzamentos: np.ndarray = field(default_factory=lambda: np.zeros(0))  # em amostras, do começo do pedaço
    fins_meio: np.ndarray = field(default_factory=lambda: np.zeros(0))
    rms_meio: np.ndarray = field(default_factory=lambda: np.zeros(0))


def _preparar(sinal: Sinal, a: int, b: int, taxa_hz: float, estimada: float | None) -> _Pedaco:
    x = np.asarray(sinal[a:b], dtype=np.float64)
    try:
        cruz, f1 = cruzamentos_da_rede(x, taxa_hz, estimada)
    except ErroSHAN:
        return _Pedaco(a, b, x)
    return _Pedaco(a, b, x, f1, cruz, *rms_de_meio_ciclo(x, cruz))


def _pedacos(sinal: Sinal, taxa_hz: float, pedaco: int, threads: int) -> Iterator[_Pedaco]:
    """Os pedaços do trecho, na ordem, cada um repetindo :data:`SOBREPOSICAO_S` do anterior. Enquanto um é usado, os
    seguintes são preparados em outras threads; o primeiro com a fundamental vai sozinho, porque é dele a frequência que
    poupa a FFT da estimativa nos outros."""
    import scipy.fft  # noqa: F401  # antes das threads: o SciPy importado por duas ao mesmo tempo pode travar
    import scipy.signal  # noqa: F401

    n = len(sinal)
    passo = pedaco - int(SOBREPOSICAO_S * taxa_hz)
    inicios = iter(range(0, max(1, n - pedaco + passo), passo))
    estimada = None
    for a in inicios:
        p = _preparar(sinal, a, min(n, a + pedaco), taxa_hz, None)
        yield p
        if p.f1:
            estimada = p.f1
            break
    executor = ThreadPoolExecutor(threads, thread_name_prefix="qualidade")
    try:
        fila: deque[Future[_Pedaco]] = deque()
        for a in inicios:
            fila.append(executor.submit(_preparar, sinal, a, min(n, a + pedaco), taxa_hz, estimada))
            if len(fila) >= threads:
                yield fila.popleft().result()
        while fila:
            yield fila.popleft().result()
    finally:  # cancelada no meio: os da fila nem começam
        executor.shutdown(cancel_futures=True)


def indices(
    sinal: Sinal,
    taxa_hz: float,
    *,
    inicio: int = 0,
    ignorar: Trechos = (),
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
    pedaco: int | None = None,
    threads: int | None = None,
) -> IndicesDeQualidade:
    """Os índices de qualidade de ``sinal`` (a matriz ou um ``SinalEmBlocos``, na unidade física; ver o começo do módulo).
    Levanta ``ErroSHAN`` sem a fundamental. ``inicio``: a amostra da captura em que o sinal começa (os instantes contam
    dela). ``ignorar``: os trechos ruins, em amostras do sinal: as janelas que tocam num deles ficam sem valores.
    ``threads``: quantos pedaços preparar ao mesmo tempo (padrão: até 4, com dois núcleos livres).

    As janelas de cada pedaço seguem do cruzamento dele mais perto de onde a última do anterior acabou (``alvo``): ficam
    contíguas, como na norma."""
    taxa, threads = float(taxa_hz), threads or max(1, min(4, (os.cpu_count() or 1) - 2))
    pedaco = max(pedaco or PEDACO, int(math.ceil(PEDACO_MINIMO_S * taxa)))
    fim = len(sinal)
    if fim < 4:
        raise ErroSHAN("o trecho é curto demais para os índices de qualidade")
    inicios, linhas, extremos = [], [], []
    sem_fundamental = 0
    n_ciclos = None
    alvo, continua = 0.0, False
    for p in _pedacos(sinal, taxa, pedaco, threads):
        if cancelado is not None and cancelado():
            raise Cancelado()
        if not p.f1:
            sem_fundamental += 1
            alvo, continua = float(p.b), False
            continue
        if n_ciclos is None:
            n_ciclos = 12 if p.f1 > 55.0 else 10
        # O fim do pedaço tem o transitório do filtro dos cruzamentos (sosfiltfilt): as janelas param umas sobras antes
        # dele, e o pedaço seguinte, que começa antes, as refaz desde o alvo.
        sobra = 0 if p.b >= fim else int(SOBRA_EM_CICLOS * taxa / max(p.f1, 1.0))
        cruz = p.cruzamentos
        k = int(np.argmin(np.abs(cruz - (alvo - p.a)))) if continua else int(np.searchsorted(cruz, alvo - p.a))
        marcas = cruz[k::n_ciclos]
        marcas = marcas[marcas <= len(p.x) - sobra]
        if len(marcas) < 2:
            continue
        janelas = [(round(c0), round(c1), (c1 - c0) / taxa) for c0, c1 in pairwise(marcas.tolist())]
        linhas += _indices_das_janelas(p.x, janelas, n_ciclos, taxa, threads)
        inicios += ((p.a + marcas[:-1]) / taxa).tolist()
        for j0, j1 in pairwise(np.searchsorted(p.fins_meio, marcas, side="right")):
            meio = p.rms_meio[j0:j1]
            extremos.append((float(np.min(meio)), float(np.max(meio))) if len(meio) else (math.nan, math.nan))
        alvo, continua = p.a + float(marcas[-1]), True
        if progresso is not None:
            progresso(alvo / fim)
    if not linhas or n_ciclos is None:
        raise ErroSHAN("o trecho não tem uma fundamental de 45 a 65 Hz: os índices de qualidade precisam dela")
    _esvaziar_as_ruins(ignorar, taxa, inicios, linhas, extremos, n_ciclos)
    return _montar(np.array(inicios) + inicio / taxa, linhas, n_ciclos, sem_fundamental, np.array(extremos))


def _esvaziar_as_ruins(ignorar: Trechos, taxa: float, inicios: list, linhas: list[dict], extremos: list, n: int):
    """As janelas (de ``n`` ciclos) que tocam num trecho marcado como ruim ficam sem valores: fora das estatísticas, e o
    agregado que tem uma delas também."""
    if not ignorar:
        return
    comecos = np.array(inicios) * taxa
    fins = comecos + n * taxa / np.array([linha["frequencia"] for linha in linhas])
    ruins = trechos_ruins.tocam(np.round(comecos), np.round(fins), ignorar)
    if ruins.all():
        raise ErroSHAN("nenhuma janela fica fora dos trechos marcados como ruins")
    for k in np.nonzero(ruins)[0]:
        linhas[k] = dict.fromkeys(linhas[k], math.nan)
        extremos[k] = (math.nan, math.nan)


def _montar(
    inicios: np.ndarray, linhas: list[dict], n_ciclos: int, sem_fundamental: int, extremos: np.ndarray
) -> IndicesDeQualidade:
    valores = {nome: np.array([linha[nome] for linha in linhas]) for nome in INDICES}
    n_ag = len(inicios) // JANELAS_DA_AGREGACAO
    agregados = {}
    for nome, v in valores.items():
        blocos = v[: n_ag * JANELAS_DA_AGREGACAO].reshape(n_ag, JANELAS_DA_AGREGACAO) if n_ag else np.zeros((0, 1))
        agregados[nome] = np.sqrt(np.mean(blocos**2, axis=1)) if nome in INDICES_DE_RMS else np.mean(blocos, axis=1)
    agregados_s = inicios[: n_ag * JANELAS_DA_AGREGACAO : JANELAS_DA_AGREGACAO] if n_ag else np.zeros(0)
    estatisticas = {nome: _estatistica(v) for nome, v in valores.items()}
    return IndicesDeQualidade(
        inicios,
        valores,
        agregados_s,
        agregados,
        n_ciclos,
        estatisticas,
        sem_fundamental,
        extremos[:, 0].copy(),
        extremos[:, 1].copy(),
    )
