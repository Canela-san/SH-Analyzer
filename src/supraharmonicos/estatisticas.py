"""As estatísticas e o histograma de um sinal (F7.4), em blocos: o sinal inteiro não vai para a memória.

Depende de: ``erros``, ``sinal_em_blocos``, ``trechos_ruins``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass

import numpy as np

from . import trechos_ruins
from .erros import Cancelado, ErroSHAN
from .sinal_em_blocos import Sinal
from .trechos_ruins import Trechos

BLOCO = 1 << 22
LIMITE_EXATO = 1 << 25
"""Até tantas amostras, os percentis são exatos; acima, saem de um histograma fino."""
COLUNAS_DO_HISTOGRAMA_FINO = 1 << 16
PERCENTIS = (1.0, 5.0, 50.0, 95.0, 99.0)


@dataclass(frozen=True)
class Momentos:
    """Os momentos de um conjunto, combináveis (Chan et al., 1979): n, a média e as somas centrais M2, M3 e M4."""

    n: int = 0
    media: float = 0.0
    m2: float = 0.0
    m3: float = 0.0
    m4: float = 0.0
    minimo: float = math.inf
    maximo: float = -math.inf

    @classmethod
    def de(cls, x: np.ndarray) -> Momentos:
        n = len(x)
        if n == 0:
            return cls()
        media = float(np.mean(x))
        d = x - media
        d2 = d * d
        return cls(
            n,
            media,
            float(np.sum(d2)),
            float(np.sum(d2 * d)),
            float(np.sum(d2 * d2)),
            float(np.min(x)),
            float(np.max(x)),
        )

    def mais(self, o: Momentos) -> Momentos:
        if o.n == 0:
            return self
        if self.n == 0:
            return o
        n = self.n + o.n
        delta = o.media - self.media
        d_n = delta / n
        m2 = self.m2 + o.m2 + delta * d_n * self.n * o.n
        m3 = (
            self.m3
            + o.m3
            + d_n * d_n * delta * self.n * o.n * (self.n - o.n)
            + 3 * d_n * (self.n * o.m2 - o.n * self.m2)
        )
        m4 = (
            self.m4
            + o.m4
            + d_n**3 * delta * self.n * o.n * (self.n**2 - self.n * o.n + o.n**2)
            + 6 * d_n * d_n * (self.n**2 * o.m2 + o.n**2 * self.m2)
            + 4 * d_n * (self.n * o.m3 - o.n * self.m3)
        )
        return Momentos(
            n, self.media + delta * o.n / n, m2, m3, m4, min(self.minimo, o.minimo), max(self.maximo, o.maximo)
        )


@dataclass(frozen=True)
class Estatisticas:
    """As estatísticas de um trecho, na unidade do traço. ``desvio`` é o desvio-padrão da população (o RMS sem o DC,
    o das medidas); a assimetria e a curtose são as da população (a curtose em excesso: 0 numa normal), as da
    ``scipy.stats`` com ``bias=True``. ``percentis_exatos``: falso quando vieram do histograma fino (com o erro de
    ``resolucao_dos_percentis``)."""

    n: int
    media: float
    rms: float
    desvio: float
    assimetria: float
    curtose: float
    minimo: float
    maximo: float
    percentis: dict[float, float]
    percentis_exatos: bool
    resolucao_dos_percentis: float = 0.0
    fator_de_crista: float = math.nan

    @property
    def pico_a_pico(self) -> float:
        return self.maximo - self.minimo


@dataclass(frozen=True)
class Histograma:
    """O histograma do trecho: as bordas das colunas (``n + 1``) e as contagens; ``saturadas_baixo``/``_alto``: as
    amostras no menor e no maior código do ADC (só sem cadeia); ``ocupacao``: a fração da faixa do ADC que o trecho
    usa (de 0 a 1)."""

    bordas: np.ndarray
    contagens: np.ndarray
    saturadas_baixo: int | None = None
    saturadas_alto: int | None = None
    ocupacao: float | None = None
    codigos: bool = False  # as colunas são códigos do ADC (uma por código, ou juntando vários)

    @property
    def total(self) -> int:
        return int(self.contagens.sum())

    def cdf(self) -> np.ndarray:
        """A distribuição acumulada no fim de cada coluna (de 0 a 1)."""
        total = self.total
        return np.cumsum(self.contagens) / total if total else np.zeros(len(self.contagens))


@dataclass(frozen=True)
class ResultadoDoHistograma:
    estatisticas: Estatisticas
    histograma: Histograma


def _limites_do_codigo(dtype) -> tuple[int, int]:
    info = np.iinfo(dtype)
    return int(info.min), int(info.max)


def conferir_as_colunas(colunas: int) -> None:
    if not 2 <= colunas <= 100_000:
        raise ErroSHAN(f"o histograma tem de 2 a 100 000 colunas (pedido: {colunas})")


def histograma_e_estatisticas(
    sinal: Sinal, colunas: int = 200, *, ignorar: Trechos = (), progresso=None, cancelado=None
) -> ResultadoDoHistograma:
    """O histograma (``colunas`` colunas do mínimo ao máximo) e as estatísticas de ``sinal``, na unidade física, em duas
    passadas. ``ignorar``: os trechos ruins, em amostras do sinal."""
    n = len(sinal)
    partes = [(int(a), int(b)) for a, b in trechos_ruins.fora(ignorar, 0, n)] if ignorar else [(0, n)]
    total = sum(b - a for a, b in partes)
    if not total:
        raise ErroSHAN("o trecho está vazio")

    def blocos(progresso) -> Iterator[np.ndarray]:
        feitas = 0
        for a, b in partes:
            for i in range(a, b, BLOCO):
                if cancelado is not None and cancelado():
                    raise Cancelado()
                valores = np.asarray(sinal[i : min(b, i + BLOCO)], dtype=np.float64)
                yield valores
                feitas += len(valores)
                if progresso is not None:
                    progresso(feitas / total)

    return dos_valores(blocos, total, colunas, progresso)


def dos_codigos(
    codigos: Sequence[np.ndarray], escala: float, deslocamento: float, colunas: int, *, progresso=None, cancelado=None
) -> ResultadoDoHistograma:
    """O mesmo dos códigos do ADC (``codigos``: uma parte por trecho bom), com o valor ``escala · código + deslocamento``: a
    contagem é exata, uma passada só, e as estatísticas saem dela."""
    conferir_as_colunas(colunas)
    baixo, alto = _limites_do_codigo(codigos[0].dtype)
    contagem = np.zeros(alto - baixo + 1, dtype=np.int64)
    n, feitos = sum(map(len, codigos)), 0
    for bloco in (parte[i : i + BLOCO] for parte in codigos for i in range(0, len(parte), BLOCO)):
        if cancelado is not None and cancelado():
            raise Cancelado()
        contagem += np.bincount(np.asarray(bloco).astype(np.int64) - baixo, minlength=len(contagem))
        feitos += len(bloco)
        if progresso is not None:
            progresso(feitos / n)
    usados = np.nonzero(contagem)[0]
    c_min, c_max = int(usados[0]), int(usados[-1])
    valores = (np.arange(len(contagem)) + baixo) * escala + deslocamento
    pesos = contagem.astype(np.float64)
    media = float(np.dot(pesos, valores) / n)
    d = valores - media
    m2, m3, m4 = (float(np.dot(pesos, d**k)) for k in (2, 3, 4))
    acumulada = np.cumsum(contagem)
    percentis = {}
    for p in PERCENTIS:  # o np.percentile "linear" sobre os valores ordenados
        posicao = p / 100 * (n - 1)
        k0 = int(math.floor(posicao))
        i0 = int(np.searchsorted(acumulada, k0 + 1))
        i1 = int(np.searchsorted(acumulada, min(k0 + 2, n)))
        percentis[p] = float(valores[i0] + (posicao - k0) * (valores[i1] - valores[i0]))
    est = _estatisticas(n, media, m2, m3, m4, float(valores[c_min]), float(valores[c_max]), percentis, True, 0.0)
    # as colunas: juntam códigos vizinhos (cada coluna, um número inteiro de códigos)
    largura = max(1, math.ceil((c_max - c_min + 1) / colunas))
    inicio = c_min
    fim = c_min + largura * math.ceil((c_max - c_min + 1) / largura)
    juntas = np.zeros(fim - inicio, dtype=np.int64)
    juntas[: c_max - c_min + 1] = contagem[c_min : c_max + 1]
    contagens = juntas.reshape(-1, largura).sum(axis=1)
    bordas = (np.arange(inicio, fim + 1, largura) - 0.5 + baixo) * escala + deslocamento
    if escala < 0:
        bordas, contagens = bordas[::-1], contagens[::-1]
    h = Histograma(bordas, contagens, int(contagem[0]), int(contagem[-1]), (c_max - c_min) / (alto - baixo), True)
    return ResultadoDoHistograma(est, h)


def _estatisticas(n, media, m2, m3, m4, minimo, maximo, percentis, exatos, resolucao) -> Estatisticas:
    var = m2 / n if n else math.nan
    desvio = math.sqrt(var) if var >= 0 else math.nan
    assimetria = (m3 / n) / var**1.5 if var > 0 else math.nan
    curtose = (m4 / n) / var**2 - 3.0 if var > 0 else math.nan
    rms = math.sqrt(var + media * media) if n else math.nan
    pico = max(abs(minimo), abs(maximo))
    crista = pico / rms if rms > 0 else math.nan
    return Estatisticas(
        n, media, rms, desvio, assimetria, curtose, minimo, maximo, percentis, exatos, resolucao, crista
    )


def dos_valores(
    blocos: Callable[[Callable[[float], None] | None], Iterable[np.ndarray]], n: int, colunas: int, progresso=None
) -> ResultadoDoHistograma:
    """O histograma e as estatísticas de ``n`` valores que ``blocos(progresso)`` percorre, na ordem, a cada chamada."""
    conferir_as_colunas(colunas)
    exato = n <= LIMITE_EXATO

    def passada(fator, base):
        andar = progresso
        return (lambda f: andar(base + fator * f)) if andar is not None else None

    momentos = Momentos()
    todos = [] if exato else None
    for parte in blocos(passada(0.5, 0.0)):
        momentos = momentos.mais(Momentos.de(parte))
        if todos is not None:
            todos.append(parte)
    lo, hi = momentos.minimo, momentos.maximo
    if not hi > lo:
        hi = lo + (abs(lo) or 1.0) * 1e-9
    if todos is not None:
        x = np.concatenate(todos)
        contagens, bordas = np.histogram(x, bins=colunas, range=(lo, hi))
        percentis = dict(zip(PERCENTIS, (float(v) for v in np.percentile(x, PERCENTIS))))
        resolucao = 0.0
    else:
        fino = np.zeros(COLUNAS_DO_HISTOGRAMA_FINO, dtype=np.int64)
        for parte in blocos(passada(0.5, 0.5)):
            fino += np.histogram(parte, bins=COLUNAS_DO_HISTOGRAMA_FINO, range=(lo, hi))[0]
        bordas_finas = np.linspace(lo, hi, COLUNAS_DO_HISTOGRAMA_FINO + 1)
        acumulada = np.cumsum(fino) / momentos.n
        percentis = {p: float(np.interp(p / 100, acumulada, bordas_finas[1:])) for p in PERCENTIS}
        resolucao = (hi - lo) / COLUNAS_DO_HISTOGRAMA_FINO
        juntar = COLUNAS_DO_HISTOGRAMA_FINO // math.gcd(COLUNAS_DO_HISTOGRAMA_FINO, colunas)
        if juntar * colunas == COLUNAS_DO_HISTOGRAMA_FINO:
            contagens = fino.reshape(colunas, -1).sum(axis=1)
        else:  # colunas que não dividem o fino: refaz pela posição
            centros = (bordas_finas[:-1] + bordas_finas[1:]) / 2
            contagens = np.histogram(centros, bins=colunas, range=(lo, hi), weights=fino)[0].astype(np.int64)
        bordas = np.linspace(lo, hi, colunas + 1)
    est = _estatisticas(
        momentos.n,
        momentos.media,
        momentos.m2,
        momentos.m3,
        momentos.m4,
        momentos.minimo,
        momentos.maximo,
        percentis,
        exato,
        resolucao,
    )
    return ResultadoDoHistograma(est, Histograma(bordas, contagens))
