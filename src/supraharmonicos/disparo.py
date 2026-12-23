"""Os ciclos de um sinal sobrepostos num disparo, como num osciloscópio (F7.9, AN-08 e AN-06).

* **O disparo** (:func:`disparos`): os instantes (com a fração da amostra, pela interpolação linear) em que o traço
  de disparo cruza o nível na borda pedida, com a histerese (o sinal tem de voltar para o outro lado do nível, a uma
  distância dela, antes do próximo: o ruído em cima do nível não dispara de novo) e o tempo morto (*holdoff*: um
  disparo só depois do fim da janela do anterior, como no osciloscópio). Com o **rejeitar AF**
  (:func:`sinal_de_disparo`), o disparo é procurado no traço passado por um passa-baixa de :data:`CORTE_DO_REJEITAR_AF_HZ`
  (Butterworth de 2ª ordem, de ida e volta: sem atraso, o instante do disparo é o do traço): a rede dispara uma vez
  por ciclo mesmo com um surto de supraharmônicos por cima, que cruzaria o nível dezenas de vezes.
* **A persistência** (:func:`densidade`): cada amostra de cada ciclo cai numa célula (o tempo desde o disparo, o
  valor): a contagem é exata (as amostras, sem interpolar), e o "fósforo" é ela em escala logarítmica.
* **O ciclo médio** (:func:`ciclo_medio`): os ciclos interpolados numa grade comum e a média e o desvio em cada
  instante; e as medidas dele (o RMS, o pico a pico, a média) e as do disparo (o período, a frequência e o desvio do
  período, o *jitter* do disparo).

O sinal é lido em pedaços: a captura inteira não vai para a memória.

Depende de: ``erros``, ``sinal_em_blocos``, ``trechos_ruins``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from . import trechos_ruins
from .erros import Cancelado, ErroSHAN
from .sinal_em_blocos import Sinal
from .trechos_ruins import Trechos

PEDACO = 1 << 21
MAXIMO_DE_CICLOS = 5000
CICLOS_DO_INSTRUMENTO = 2000
CORTE_DO_REJEITAR_AF_HZ = 1_000.0
CICLOS_DA_MARGEM_DO_FILTRO = 8
"""A margem lida de cada lado do pedaço para o passa-baixa de ida e volta (em períodos do corte): a resposta dele
some em ~1 período; com 8, a borda do pedaço não muda o disparo."""
PONTOS_DO_CICLO_MEDIO = 1000
BORDAS = ("subindo", "descendo")


def disparos(
    x: np.ndarray, nivel: float, borda: str = "subindo", histerese: float = 0.0, tempo_morto: float = 0.0
) -> np.ndarray:
    """Os instantes (em amostras de ``x``, com fração) dos disparos: ``x`` cruza ``nivel`` na ``borda`` depois de ter
    estado do outro lado a ``histerese`` dele; e cada um a pelo menos ``tempo_morto`` amostras do anterior."""
    if borda not in BORDAS:
        raise ValueError(f"borda inválida: {borda!r} (use {', '.join(BORDAS)})")
    y = np.asarray(x, dtype=np.float64) - nivel
    if borda == "descendo":
        y = -y
    h = abs(histerese)
    acima = y >= 0
    candidatos = np.nonzero(acima[1:] & ~acima[:-1])[0] + 1  # y passa de < 0 a >= 0 entre i-1 e i
    if not len(candidatos):
        return np.zeros(0)
    # o gatilho de Schmitt: um cruzamento só vale se o sinal esteve abaixo de −histerese depois do cruzamento
    # anterior (o ruído em cima do nível cruza de novo sem se afastar dele)
    indices = np.arange(len(y))
    ultimo_armado = np.maximum.accumulate(np.where(y < -h, indices, -1))
    anterior = np.concatenate([[-1], candidatos[:-1]])
    validos = candidatos[ultimo_armado[candidatos - 1] > anterior]
    y0, y1 = y[validos - 1], y[validos]
    instantes = (validos - 1) + np.where(y1 != y0, -y0 / np.where(y1 != y0, y1 - y0, 1.0), 0.0)
    if tempo_morto <= 0 or len(instantes) < 2:
        return instantes
    saida = [instantes[0]]
    for t in instantes[1:]:
        if t - saida[-1] >= tempo_morto:
            saida.append(t)
    return np.array(saida)


def sinal_de_disparo(x: np.ndarray, taxa_hz: float, corte_hz: float = 0.0) -> np.ndarray:
    """O sinal em que o disparo é procurado: ``x``, ou (``corte_hz`` > 0, o rejeitar AF) ``x`` passado por um
    Butterworth de 2ª ordem em ``corte_hz``, de ida e volta (sem atraso). Levanta ``ErroSHAN`` se o corte não cabe
    na taxa."""
    if not corte_hz > 0:
        return np.asarray(x, dtype=np.float64)
    if corte_hz >= 0.4 * taxa_hz:
        raise ErroSHAN(f"o rejeitar AF ({corte_hz:g} Hz) precisa de uma taxa acima de {corte_hz / 0.4:g} Hz")
    import scipy.signal

    sos = scipy.signal.butter(2, corte_hz, fs=taxa_hz, output="sos")
    x = np.asarray(x, dtype=np.float64)
    if len(x) <= 3 * (2 * len(sos) + 1):
        return x
    return scipy.signal.sosfiltfilt(sos, x)


AMOSTRAS_DA_ESCALA = 1 << 20
"""O começo do trecho que escolhe a histerese e o tempo por divisão automáticos."""
DIVISOES_DE_TEMPO = 10
HISTERESE_AUTOMATICA = 0.02
"""A histerese automática, da faixa do sinal de disparo."""


def ajuste_automatico(
    sinal: Sinal,
    taxa_hz: float,
    nivel: float = 0.0,
    borda: str = "subindo",
    *,
    histerese: float = 0.0,
    tempo_por_divisao: float = 0.0,
    posicao: float = 0.1,
    rejeitar_af_hz: float = 0.0,
) -> tuple[float, float, float]:
    """``(histerese, antes_s, depois_s)`` do disparo num trecho: a histerese pedida ou 2 % da faixa dele, e a janela das dez
    divisões (a pedida, ou dois ciclos na tela) com o disparo na ``posicao`` (a fração antes dele)."""
    amostra = sinal_de_disparo(sinal[: min(len(sinal), AMOSTRAS_DA_ESCALA)], taxa_hz, rejeitar_af_hz)
    if len(amostra) < 4:
        raise ErroSHAN("o trecho é curto demais para o Instrumento")
    histerese = histerese or HISTERESE_AUTOMATICA * float(np.ptp(amostra))
    if not tempo_por_divisao > 0:
        primeiros = disparos(amostra, nivel, borda, histerese)
        periodo = float(np.median(np.diff(primeiros))) if len(primeiros) > 2 else len(amostra) / 2
        tempo_por_divisao = passo_125(2 * periodo / taxa_hz / DIVISOES_DE_TEMPO)
    largura = DIVISOES_DE_TEMPO * tempo_por_divisao
    return histerese, posicao * largura, (1 - posicao) * largura


@dataclass(frozen=True)
class Disparo:
    """Os disparos de um trecho: os instantes (em amostras do canal de disparo, desde o começo da captura) e o
    período entre eles (as estatísticas, em s)."""

    instantes: np.ndarray
    taxa_hz: float

    @property
    def n(self) -> int:
        return len(self.instantes)

    @property
    def periodos_s(self) -> np.ndarray:
        return np.diff(self.instantes) / self.taxa_hz

    @property
    def ciclos(self) -> np.ndarray:
        """Quantos períodos há de cada disparo ao seguinte: 1, ou mais onde um trecho ruim (ou o tempo morto) tirou
        disparos. A primeira conta é pela mediana, e a segunda pela média dos vizinhos de um ciclo só, que não acumula
        erro num buraco de centenas de ciclos."""
        p = self.periodos_s
        mediana = float(np.median(p)) if len(p) else 0.0
        if not mediana > 0:
            return np.ones(len(p))
        um = np.rint(p / mediana) == 1
        base = float(np.mean(p[um])) if um.any() else mediana
        return np.maximum(np.rint(p / base), 1.0)

    @property
    def periodo_s(self) -> float:
        """A inclinação da reta (mínimos quadrados) pelos instantes dos disparos. A mediana dos períodos erra quando uma
        ondulação faz o cruzamento pular de um período dela para outro: os períodos ficam em degraus, e a mediana cai
        num deles (61 mHz de erro numa corrente com 16 kHz por cima; pela reta, menos de 0,01 mHz)."""
        if self.n < 2:
            return math.nan
        k = np.concatenate([[0.0], np.cumsum(self.ciclos)])
        k -= np.mean(k)
        t = (self.instantes - np.mean(self.instantes)) / self.taxa_hz
        return float(np.dot(k, t) / np.dot(k, k))

    @property
    def desvio_do_periodo_s(self) -> float:
        """O desvio dos períodos em torno do médio (o *jitter* do disparo), sem o tempo dos ciclos que faltam."""
        p = self.periodos_s
        return float(np.std(p - self.ciclos * self.periodo_s)) if len(p) > 1 else math.nan


def sem_os_ruins(
    disparo: Disparo, taxa_hz: float, ruins: Trechos, antes_s: float, depois_s: float, *, deslocamento_s: float = 0.0
) -> Disparo:
    """Os disparos cuja janela não toca num dos trechos ``ruins`` (em amostras de um sinal de ``taxa_hz``: o de disparo ou
    outro, com o ``deslocamento_s`` do :func:`ciclo_medio`)."""
    if not ruins:
        return disparo
    t = disparo.instantes * (taxa_hz / disparo.taxa_hz) + deslocamento_s * taxa_hz
    tocam = trechos_ruins.tocam(t - antes_s * taxa_hz, t + depois_s * taxa_hz + 1, ruins)
    return Disparo(disparo.instantes[~tocam], disparo.taxa_hz)


def achar_disparos(
    sinal: Sinal,
    taxa_hz: float,
    nivel: float,
    borda: str,
    histerese: float,
    antes_s: float,
    depois_s: float,
    *,
    inicio: int = 0,
    fim: int | None = None,
    ruins: Trechos = (),
    tempo_morto_s: float = 0.0,
    rejeitar_af_hz: float = 0.0,
    maximo: int = MAXIMO_DE_CICLOS,
    pedaco: int = PEDACO,
    cancelado: Callable[[], bool] | None = None,
) -> Disparo:
    """Os disparos de ``sinal`` (a captura inteira, a matriz ou um ``SinalEmBlocos``) entre as amostras ``inicio`` e
    ``fim``, lidos em pedaços, com a janela inteira (``antes_s``, ``depois_s``) ali dentro e fora dos ``ruins``; até
    ``maximo``. As janelas podem se sobrepor (uma de dois ciclos tem um disparo a cada ciclo: a persistência e o
    ciclo médio usam todos); ``tempo_morto_s`` afasta os disparos, como o *holdoff* do osciloscópio;
    ``rejeitar_af_hz`` procura o disparo no traço por um passa-baixa (:func:`sinal_de_disparo`), com uma margem lida
    de cada lado do pedaço para o filtro não sentir a borda."""
    taxa, fim = float(taxa_hz), len(sinal) if fim is None else fim
    antes, depois = antes_s * taxa, depois_s * taxa
    instantes: list[float] = []
    ultimo = -math.inf
    sobra = int(antes + depois) + 2  # o pedaço começa antes: o gatilho se arma de novo ali
    margem = int(math.ceil(CICLOS_DA_MARGEM_DO_FILTRO * taxa / rejeitar_af_hz)) if rejeitar_af_hz > 0 else 0
    pos = inicio
    while pos < fim and len(instantes) < maximo:
        if cancelado is not None and cancelado():
            raise Cancelado()
        b = min(fim, pos + max(pedaco, 4 * sobra))
        a = max(inicio, pos - sobra)
        a_lido, b_lido = max(inicio, a - margem), min(fim, b + margem)
        x = sinal_de_disparo(sinal[a_lido:b_lido], taxa, rejeitar_af_hz)[a - a_lido : b - a_lido]
        achados = disparos(x, nivel, borda, histerese) + a
        for t in achados:
            if t <= ultimo + 0.5 or t - ultimo < tempo_morto_s * taxa or t - antes < inicio or t + depois > fim - 1:
                continue  # o mesmo de um pedaço anterior, o tempo morto, a janela fora do trecho
            if ruins and trechos_ruins.tocam([t - antes], [t + depois + 1], ruins)[0]:
                continue
            instantes.append(float(t))
            ultimo = t
            if len(instantes) >= maximo:
                break
        pos = b
    return Disparo(np.array(instantes), taxa)


@dataclass(frozen=True)
class Densidade:
    """A contagem das amostras de cada célula: ``contagens[coluna, linha]`` (o tempo desde o disparo, o valor) e os
    limites (s e unidade do traço)."""

    contagens: np.ndarray
    tempo: tuple[float, float]
    valor: tuple[float, float]
    amostras: int  # as amostras que caíram dentro (a soma das contagens)
    fora: int  # as que ficaram fora da faixa de valores


def _janelas(n: int, deslocamento: float, instantes: np.ndarray, antes: float, depois: float, cancelado=None):
    """Cada ciclo: os índices (do canal do traço) e os tempos relativos ao disparo (em amostras do traço), com o
    ``deslocamento`` (em amostras do traço) entre o tempo do disparo e o do traço."""
    for t in instantes:
        if cancelado is not None and cancelado():
            raise Cancelado()
        centro = t + deslocamento
        i0, i1 = max(0, math.ceil(centro - antes)), min(n, math.floor(centro + depois) + 1)
        if i1 - i0 < 2:
            continue
        yield i0, i1, np.arange(i0, i1) - centro


def densidade(
    sinal: Sinal,
    taxa_hz: float,
    disparo: Disparo,
    antes_s: float,
    depois_s: float,
    faixa: tuple[float, float],
    *,
    colunas: int = 400,
    linhas: int = 256,
    deslocamento_s: float = 0.0,
    cancelado: Callable[[], bool] | None = None,
) -> Densidade:
    """A persistência do traço nos ciclos do disparo: cada amostra conta 1 na célula dela (ver o começo do módulo).
    ``deslocamento_s``: o instante do disparo no tempo deste traço menos o no do traço de disparo (os deslocamentos
    no tempo e as taxas diferentes)."""
    taxa = float(taxa_hz)
    escala = taxa / disparo.taxa_hz
    antes, depois = antes_s * taxa, depois_s * taxa
    y0, y1 = faixa
    if not y1 > y0:
        raise ErroSHAN("a faixa de valores da persistência é vazia")
    contagens = np.zeros((colunas, linhas), dtype=np.int64)
    dentro = fora = 0
    for i0, i1, rel in _janelas(
        len(sinal), deslocamento_s * taxa, disparo.instantes * escala, antes, depois, cancelado
    ):
        y = np.asarray(sinal[i0:i1], dtype=np.float64)
        c = np.minimum(np.floor((rel + antes) / (antes + depois) * colunas).astype(np.int64), colunas - 1)
        r = np.floor((y - y0) / (y1 - y0) * linhas).astype(np.int64)
        ok = (c >= 0) & (c < colunas) & (r >= 0) & (r < linhas)
        np.add.at(contagens, (c[ok], r[ok]), 1)
        dentro += int(np.count_nonzero(ok))
        fora += int(len(ok) - np.count_nonzero(ok))
    return Densidade(contagens, (-antes_s, depois_s), (y0, y1), dentro, fora)


@dataclass(frozen=True)
class CicloMedio:
    """A média e o desvio dos ciclos em cada instante da grade (s desde o disparo), e as medidas do ciclo médio."""

    tempos_s: np.ndarray
    media: np.ndarray
    desvio: np.ndarray
    ciclos: int
    minimo: float
    maximo: float
    periodo_s: float = math.nan  # o do disparo: diz quantos ciclos inteiros a janela tem

    @property
    def ciclos_inteiros(self) -> int:
        """Quantos períodos inteiros do disparo cabem na janela; 0: o RMS e a média são os da janela toda."""
        if len(self.tempos_s) < 2 or not self.periodo_s > 0:
            return 0
        return int((self.tempos_s[-1] - self.tempos_s[0]) / self.periodo_s + 1e-9)

    def _na_janela(self, y: np.ndarray) -> float:
        """A média de ``y`` no maior número inteiro de ciclos da janela (o trapézio, com a ponta interpolada). Num pedaço de
        ciclo, a média depende de onde a janela começa: o RMS de 1,2 ciclo da rede sai 6 % abaixo do de um."""
        t, n = self.tempos_s, self.ciclos_inteiros
        if n:
            fim = t[0] + n * self.periodo_s
            dentro = t < fim
            y, t = np.append(y[dentro], np.interp(fim, t, y)), np.append(t[dentro], fim)
        return float(np.trapezoid(y, t) / (t[-1] - t[0]))

    @property
    def rms(self) -> float:
        return math.sqrt(self._na_janela(self.media**2)) if len(self.media) > 1 else math.nan

    @property
    def pico_a_pico(self) -> float:
        return float(np.max(self.media) - np.min(self.media)) if len(self.media) else math.nan

    @property
    def valor_medio(self) -> float:
        return self._na_janela(self.media) if len(self.media) > 1 else math.nan


def ciclo_medio(
    sinal: Sinal,
    taxa_hz: float,
    disparo: Disparo,
    antes_s: float,
    depois_s: float,
    *,
    pontos: int = PONTOS_DO_CICLO_MEDIO,
    deslocamento_s: float = 0.0,
    cancelado: Callable[[], bool] | None = None,
) -> CicloMedio:
    """Os ciclos do traço interpolados (linear) na grade de ``pontos`` instantes, a média e o desvio (Welford: um
    ciclo de cada vez), e o mínimo e o máximo das amostras dos ciclos (para a escala)."""
    taxa = float(taxa_hz)
    escala = taxa / disparo.taxa_hz
    antes, depois = antes_s * taxa, depois_s * taxa
    grade = np.linspace(-antes, depois, pontos)
    media = np.zeros(pontos)
    m2 = np.zeros(pontos)
    n = 0
    minimo, maximo = math.inf, -math.inf
    for i0, i1, rel in _janelas(
        len(sinal), deslocamento_s * taxa, disparo.instantes * escala, antes, depois, cancelado
    ):
        y = np.asarray(sinal[i0:i1], dtype=np.float64)
        if rel[0] > grade[0] + 1 or rel[-1] < grade[-1] - 1:
            continue  # o ciclo da borda da captura: incompleto
        v = np.interp(grade, rel, y)
        n += 1
        delta = v - media
        media += delta / n
        m2 += delta * (v - media)
        minimo, maximo = min(minimo, float(np.min(y))), max(maximo, float(np.max(y)))
    desvio = np.sqrt(m2 / (n - 1)) if n > 1 else np.zeros(pontos)
    return CicloMedio(
        grade / taxa,
        media if n else np.full(pontos, np.nan),
        desvio,
        n,
        minimo if n else math.nan,
        maximo if n else math.nan,
        disparo.periodo_s,
    )


def passo_125(valor: float) -> float:
    """O menor passo da série 1-2-5 (…, 0,1, 0,2, 0,5, 1, 2, 5, 10…) que não é menor que ``valor``: a escala por
    divisão do osciloscópio."""
    if not valor > 0 or not math.isfinite(valor):
        return 1.0
    decada = 10.0 ** math.floor(math.log10(valor))
    for m in (1.0, 2.0, 5.0, 10.0):
        if m * decada >= valor * (1 - 1e-9):
            return m * decada
    return 10.0 * decada
