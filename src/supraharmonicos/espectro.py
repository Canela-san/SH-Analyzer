"""Janelas espectrais e cálculo de espectro: FFT única, Welch, bandas e picos.

Depende de: ``constantes``, ``fundamental``, ``erros``, ``sinal_em_blocos``.

Os segmentos de cada lote do Welch e do espectrograma são transformados em todos os núcleos (``workers=-1``: são FFTs
independentes, e o resultado é o mesmo de uma thread só). As contas que podem ser longas (o Welch e o espectrograma
de uma captura inteira) aceitam ``progresso(fração)``,
chamado a cada lote de segmentos, e ``cancelado()``, conferido antes de cada lote: se ele devolver verdadeiro, a
conta para com ``erros.Cancelado``."""

import math
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from typing import cast

import numpy as np

from .constantes import ALIASES_JANELA, NOMES_EXIBICAO_JANELA, TAMANHO_LOTE_WELCH_PADRAO
from .erros import ErroSHAN, conferir_cancelamento
from .fundamental import refinar_pico_parabolico
from .sinal_em_blocos import Sinal
from .trechos_ruins import Trechos, tocam

# ---------------------------------------------------------------------------
# 6. Janelas espectrais
# ---------------------------------------------------------------------------


def _normalizar_nome_janela(nome: str) -> str:
    """Remove acentos, hifens, espaços e underscores, e converte para
    minúsculas -- 'Blackman-Harris', 'blackmanharris' e 'BLACKMAN_HARRIS'
    resolvem todos para a mesma chave."""
    sem_acento = unicodedata.normalize("NFKD", nome)
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    chave = sem_acento.strip().lower()
    for caractere in ("-", "_", " "):
        chave = chave.replace(caractere, "")
    return chave


def resolver_nome_janela(nome: str) -> str:
    """Validado antes de carregar qualquer arquivo, para dar erro rápido em
    caso de nome digitado errado."""
    chave = _normalizar_nome_janela(nome)
    if chave not in ALIASES_JANELA:
        raise ErroSHAN(
            f"janela '{nome}' não reconhecida em --janela. Aceitos: "
            f"retangular/boxcar, hann/hanning, blackmanharris/blackman-harris, "
            f"flattop/flat-top, kaiser."
        )
    return ALIASES_JANELA[chave]


_JANELA_MAX_EM_CACHE = 1 << 23  # 8 Mi pontos (64 MB): acima disso a janela é refeita, para não prender memória


def obter_janela(nome_canonico: str, n: int, kaiser_beta: float) -> np.ndarray:
    """fftbins=True (variante periódica) -- a recomendada para análise
    espectral por FFT, evita a amostra final redundante da variante
    simétrica (mais apropriada para filtragem no tempo).

    Só leitura e em cache: o Welch, a ENBW e cada canal pedem a mesma janela de novo, e a Kaiser (uma função de
    Bessel por ponto) é cara."""
    if n <= _JANELA_MAX_EM_CACHE:
        return _janela_em_cache(nome_canonico, n, kaiser_beta if nome_canonico == "kaiser" else 0.0)
    return _calcular_janela(nome_canonico, n, kaiser_beta)


def _calcular_janela(nome_canonico: str, n: int, kaiser_beta: float) -> np.ndarray:
    from scipy.signal import get_window  # sob demanda: só quem calcula paga o SciPy

    if nome_canonico == "kaiser":
        return cast(np.ndarray, get_window(("kaiser", kaiser_beta), n, fftbins=True))
    return cast(np.ndarray, get_window(nome_canonico, n, fftbins=True))


@lru_cache(maxsize=8)
def _janela_em_cache(nome_canonico: str, n: int, kaiser_beta: float) -> np.ndarray:
    janela = _calcular_janela(nome_canonico, n, kaiser_beta)
    janela.setflags(write=False)
    return janela


def enbw_bins(nome_canonico: str, n: int, kaiser_beta: float) -> float:
    """Largura de banda equivalente de ruído da janela, em bins: ``N·Σw² / (Σw)²`` (1 para a retangular,
    ~1,5 para a Hann, ~3,8 para a flat-top). Um tom espalha a sua potência por ~ENBW bins de um espectro
    normalizado como 'tom' -- quem SOMA bins (bandas) precisa dividir por ela."""
    janela = obter_janela(nome_canonico, n, kaiser_beta)
    return float(n * np.sum(janela**2) / np.sum(janela) ** 2)


_VALORES_POR_LOTE = 1 << 21  # ~2 M valores por lote de segmentos (16 MB em float64, e o mesmo da FFT complexa)


def _segmentos_por_lote(tamanho_segmento: int) -> int:
    """Quantos segmentos do Welch (e do espectrograma) vão a cada lote: até ``TAMANHO_LOTE_WELCH_PADRAO``, mas sem
    passar de ~2 M valores. Com a resolução padrão (200 Hz a 200 kS/s, 1000 amostras), o lote é o de sempre; numa
    resolução fina (5 Hz: 40 000 amostras), 2048 segmentos seriam 650 MB de uma vez."""
    return max(1, min(TAMANHO_LOTE_WELCH_PADRAO, _VALORES_POR_LOTE // tamanho_segmento))


def _lote_de_segmentos(sinal, primeiro: int, quantos: int, passo: int, tamanho: int) -> np.ndarray:
    """Os ``quantos`` segmentos a partir do ``primeiro``, um por linha, em ``float64``: lê de ``sinal`` só o pedaço
    contíguo que eles cobrem (um memmap e um ``SinalEmBlocos`` nunca vão inteiros para a memória). As linhas são uma
    visão do pedaço: não se escreve nelas."""
    a = primeiro * passo
    pedaco = np.asarray(sinal[a : a + (quantos - 1) * passo + tamanho], dtype=np.float64)
    return np.lib.stride_tricks.sliding_window_view(pedaco, tamanho)[::passo]


def tamanho_segmento_welch(fs: float, resolucao_hz: float) -> int:
    """Amostras por segmento do Welch para a resolução pedida (mínimo de 16)."""
    return max(16, int(round(fs / resolucao_hz)))


def rotulo_janela_completo(nome_canonico: str, kaiser_beta: float) -> str:
    rotulo = NOMES_EXIBICAO_JANELA[nome_canonico]
    if nome_canonico == "kaiser":
        rotulo += f" (beta={kaiser_beta:g})"
    return rotulo


# ---------------------------------------------------------------------------
# 7. Cálculo de espectro: FFT única, Welch, bandas e picos
# ---------------------------------------------------------------------------


def _normalizar_espectro(
    potencia: np.ndarray, fs: float, tamanho_fft: int, janela: np.ndarray, modo: str
) -> np.ndarray:
    """Converte um espectro de potência bruto |X(f)|^2 (de 1 segmento, ou já
    somado/mediado entre vários) para dB, em uma de duas convenções:

    'tom': amplitude linear corrigida pelo ganho coerente da janela (média de
        seus valores) -- sem essa correção a amplitude fica sistematicamente
        abaixo da real, porque a janela atenua energia do sinal antes da FFT.
        Correta para um tom discreto (fundamental, harmônico), cuja energia
        cai essencialmente num único bin.
    'ruido': densidade espectral de potência (PSD, V²/Hz), normalizada pelo
        ganho INCOERENTE da janela (soma de seus valores ao quadrado) --
        correta para conteúdo de banda larga, onde 'tom' daria uma leitura
        que muda artificialmente com o tamanho da FFT/segmento, mesmo para o
        MESMO ruído físico.
    """
    # Espectro de UM lado: cada bin soma o seu par de frequência negativa (fator 2), menos o DC e,
    # com N par, o de Nyquist, que não têm par. (Com N ímpar o último bin TEM par e também dobra.)
    um_lado = np.full(np.shape(potencia)[-1], 2.0)  # a última dimensão é a frequência (1 ou vários segmentos)
    um_lado[0] = 1.0
    if tamanho_fft % 2 == 0:
        um_lado[-1] = 1.0

    if modo == "tom":
        ganho_coerente = np.mean(janela)
        amplitude_linear = (um_lado / (tamanho_fft * ganho_coerente)) * np.sqrt(potencia)
        return 20 * np.log10(np.maximum(amplitude_linear, 1e-12))

    soma_quadrados_janela = np.sum(janela**2)
    psd = um_lado * potencia / (fs * soma_quadrados_janela)
    return 10 * np.log10(np.maximum(psd, 1e-20))


def _media_da_janela(sinal: np.ndarray, janela: np.ndarray) -> np.ndarray | float:
    """A média de cada trecho (a última dimensão) ponderada pela janela: a que se tira antes de janelar.

    Com a média simples, sobrava no trecho janelado um nível constante (a média simples menos a ponderada), que caía no
    0 Hz e, pelo lóbulo principal da janela, nos primeiros bins (na Hann, o 1º com o mesmo nível do 0 Hz). Num sinal
    real o ruído o cobre; num sinal filtrado, com o piso muito mais baixo, ele virava um ponto isolado no primeiro bin
    depois do 0 Hz, ~100 dB acima do resto (o relato de 03/12/2026: o passa-faixa de 37 a 42 kHz e o ponto em 190 mHz
    na FFT, e em 100 Hz no Welch). Tirando a ponderada, o trecho janelado fica sem nível constante (o 0 Hz zera) e o
    vazamento do nível de verdade sai de todos os bins. Na janela retangular, as duas médias são a mesma."""
    return (sinal @ janela) / float(np.sum(janela))


def calcular_espectro(sinal: np.ndarray, fs: float, nome_janela: str, kaiser_beta: float, modo: str = "tom"):
    """FFT de um único segmento -- ver calcular_espectro_welch para o
    caminho com múltiplos segmentos médios. 'modo' escolhe a normalização
    (ver _normalizar_espectro)."""
    n = len(sinal)
    from scipy.fft import rfft, rfftfreq  # sob demanda: só quem calcula paga o SciPy

    janela = obter_janela(nome_janela, n, kaiser_beta)
    sinal = np.asarray(sinal, dtype=np.float64)
    sinal_janelado = (sinal - _media_da_janela(sinal, janela)) * janela
    espectro = cast(np.ndarray, rfft(sinal_janelado))  # o SciPy 1.18 tipa o fft como tuple[Dispatchable]
    freqs = rfftfreq(n, 1.0 / fs)
    potencia = np.abs(espectro) ** 2
    amplitude_db = _normalizar_espectro(potencia, fs, n, janela, modo)
    return freqs, amplitude_db


def _segmentos_bons(n_segmentos: int, passo: int, tamanho: int, ignorar: Trechos) -> np.ndarray | None:
    """Quais segmentos entram na conta; ``None``: todos. Levanta :class:`ErroSHAN` se não sobra nenhum."""
    if not ignorar:
        return None
    inicios = np.arange(n_segmentos) * passo
    bons = ~tocam(inicios, inicios + tamanho, ignorar)
    if not bons.any():
        raise ErroSHAN(f"nenhum segmento de {tamanho} amostras fica fora dos trechos marcados como ruins.")
    return bons


def calcular_espectro_welch(
    sinal: Sinal,
    fs: float,
    nome_janela: str,
    kaiser_beta: float,
    resolucao_hz: float,
    sobreposicao: float,
    modo: str = "ruido",
    *,
    progresso=None,
    cancelado=None,
    ignorar: Trechos = (),
):
    """Espectro médio por segmentação (Welch): reduz a variância da
    estimativa por segmentação + média de periodogramas, ao custo de
    resolução fixa em frequência (fs/resolucao_hz, não o comprimento total
    do sinal).

    Ao contrário do corte em ciclos inteiros (recortar_ciclos_inteiros), não
    tenta eliminar vazamento por sincronismo de ciclo -- ruído de conversores
    chaveados (supraharmônicos) não tem relação de fase com o ciclo da rede,
    então não existe corte "certo" para essa finalidade. Aqui o controle de
    vazamento é a janela espectral e a média entre segmentos, que também
    suaviza deriva de frequência de chaveamento (dithering) ao longo da
    captura.

    Processado em lotes (_lote_de_segmentos) em vez
    de 1 segmento por vez em Python puro ou de todos de uma vez -- equilibra
    desempenho (FFT vetorizada por lote) e memória (uma captura longa com
    50% de sobreposição pode gerar centenas de milhares de segmentos).

    ``ignorar``: os trechos ruins, em amostras (``trechos_ruins``); os segmentos que tocam num deles ficam fora da média,
    e o número devolvido é o dos que entraram.
    """
    from scipy.fft import rfft, rfftfreq  # sob demanda: só quem calcula paga o SciPy

    tamanho_segmento = tamanho_segmento_welch(fs, resolucao_hz)
    passo = max(1, int(round(tamanho_segmento * (1.0 - sobreposicao))))
    n = len(sinal)

    if n < tamanho_segmento:
        raise ErroSHAN(
            f"sinal com {n} amostras insuficiente para 1 segmento de "
            f"Welch de {tamanho_segmento} amostras (--resolucao-welch "
            f"{resolucao_hz:g} Hz). Aumente a janela de captura ou "
            f"--resolucao-welch."
        )

    n_segmentos = (n - tamanho_segmento) // passo + 1
    janela = obter_janela(nome_janela, tamanho_segmento, kaiser_beta)
    freqs = rfftfreq(tamanho_segmento, 1.0 / fs)
    acumulador = np.zeros(len(freqs))
    bons = _segmentos_bons(n_segmentos, passo, tamanho_segmento, ignorar)

    por_lote = _segmentos_por_lote(tamanho_segmento)
    for inicio_lote in range(0, n_segmentos, por_lote):
        conferir_cancelamento(cancelado)
        fim_lote = min(inicio_lote + por_lote, n_segmentos)
        if bons is not None and not bons[inicio_lote:fim_lote].any():
            continue
        lote = _lote_de_segmentos(sinal, inicio_lote, fim_lote - inicio_lote, passo, tamanho_segmento)
        if bons is not None:
            lote = lote[bons[inicio_lote:fim_lote]]
        lote_janelado = (lote - cast(np.ndarray, _media_da_janela(lote, janela))[:, None]) * janela
        espectros = cast(np.ndarray, rfft(lote_janelado, axis=1, workers=-1))  # o lote em todos os núcleos
        acumulador += np.sum(np.abs(espectros) ** 2, axis=0)
        if progresso is not None:
            progresso(fim_lote / n_segmentos)

    if bons is not None:
        n_segmentos = int(np.count_nonzero(bons))
    potencia_media = acumulador / n_segmentos
    amplitude_db = _normalizar_espectro(potencia_media, fs, tamanho_segmento, janela, modo)
    return freqs, amplitude_db, n_segmentos


# ------------------------------------------------------------------ o multitaper e o zoom

NW_PADRAO = 4.0
AMOSTRAS_MAXIMAS_DO_TAPER = 1 << 20  # as janelas de 1 M pontos levam ~2 s; acima, o Welch ou o zoom


@lru_cache(maxsize=4)
def tapers(n: int, nw: float) -> tuple[np.ndarray, np.ndarray]:
    """``(janelas, fora)``: as ``2·NW − 1`` janelas de Slepian (DPSS) de ``n`` pontos, uma por linha, com energia 1, e a fração
    da energia que cada uma deixa fora de ±NW bins. Só leitura e em cache."""
    from scipy.signal.windows import dpss  # sob demanda: só quem calcula paga o SciPy

    janelas, dentro = dpss(n, nw, Kmax=quantos_tapers(nw), return_ratios=True)
    janelas.setflags(write=False)
    return janelas, np.clip(1 - dentro, 1e-15, 1.0)


def quantos_tapers(nw: float) -> int:
    return max(1, int(2 * nw) - 1)


def rotulo_dos_tapers(nw: float) -> str:
    return f"DPSS (NW={nw:g}, {quantos_tapers(nw)} janelas)"


@dataclass(frozen=True, eq=False)
class Multitaper:
    """``psd``: a densidade de um lado (unidade²/Hz); ``tom``: o que leva cada bin dela ao quadrado da amplitude de um tom;
    ``graus``: os graus de liberdade de cada bin (as janelas que o peso deixou, vezes os segmentos)."""

    freqs: np.ndarray
    psd: np.ndarray
    tom: np.ndarray
    graus: np.ndarray
    segmentos: int

    def em_db(self, modo: str) -> np.ndarray:
        if modo == "tom":
            return 10 * np.log10(np.maximum(self.psd * self.tom, 1e-24))
        return 10 * np.log10(np.maximum(self.psd, 1e-20))


def _pesos_adaptativos(por_janela: np.ndarray, fora: np.ndarray, variancia: float) -> np.ndarray:
    """Os pesos de Thomson (1982) de cada janela em cada bin: ``λ·b²``, com ``b = S/(λ·S + (1−λ)·σ²)``. Onde o espectro é
    alto, todas valem; onde ele é baixo, as que deixam a rede vazar saem da média."""
    dentro = (1 - fora)[:, None]
    s = np.mean(por_janela[:2], axis=0)
    vies = fora[:, None] * variancia
    pesos = np.ones_like(por_janela)
    for _ in range(50):
        pesos = dentro * (s / np.maximum(dentro * s + vies, 1e-300)) ** 2
        novo = np.sum(pesos * por_janela, axis=0) / np.maximum(np.sum(pesos, axis=0), 1e-300)
        parou = np.all(np.abs(novo - s) <= 1e-3 * np.maximum(novo, 1e-300))
        s = novo
        if parou:
            break
    return pesos


def calcular_multitaper(
    sinal: Sinal,
    fs: float,
    nw: float,
    resolucao_hz: float,
    *,
    progresso=None,
    cancelado=None,
    ignorar: Trechos = (),
) -> Multitaper:
    """O espectro de Thomson (multitaper): a média da potência do mesmo segmento visto por ``2·NW − 1`` janelas ortogonais, e
    dos segmentos, sem sobreposição. Num trecho curto, dá a variância de várias médias sem perder a resolução do segmento;
    em troca, um tom vira um patamar de ±NW bins.

    Os pesos são os adaptativos: as janelas de ordem alta vazam, e a rede, 100 dB acima, cobriria os supraharmônicos."""
    from scipy.fft import rfft, rfftfreq  # sob demanda: só quem calcula paga o SciPy

    tamanho = tamanho_segmento_welch(fs, resolucao_hz)
    n_segmentos = len(sinal) // tamanho
    if not n_segmentos:
        raise ErroSHAN(
            f"o trecho tem {len(sinal)} amostras, e um segmento do multitaper na resolução de {resolucao_hz:g} Hz precisa "
            f"de {tamanho}: use um trecho maior ou uma resolução mais grossa."
        )
    if tamanho > AMOSTRAS_MAXIMAS_DO_TAPER:
        raise ErroSHAN(
            f"a resolução de {resolucao_hz:g} Hz pede janelas de {tamanho} amostras (o multitaper vai até "
            f"{AMOSTRAS_MAXIMAS_DO_TAPER}): use uma resolução mais grossa, ou o zoom."
        )
    janelas, fora = tapers(tamanho, nw)
    bons = _segmentos_bons(n_segmentos, tamanho, tamanho, ignorar)
    usados = range(n_segmentos) if bons is None else np.flatnonzero(bons)
    por_janela, variancia = np.zeros((len(janelas), tamanho // 2 + 1)), 0.0
    por_lote = max(1, _segmentos_por_lote(tamanho) // len(janelas))
    for inicio in range(0, len(usados), por_lote):
        conferir_cancelamento(cancelado)
        lote = np.stack(
            [np.asarray(sinal[k * tamanho : (k + 1) * tamanho], np.float64) for k in usados[inicio : inicio + por_lote]]
        )
        # O nível constante sai pela média ponderada pela primeira janela, a que fica onde a rede vaza.
        lote = lote - cast(np.ndarray, _media_da_janela(lote, janelas[0]))[:, None]
        variancia += float(np.sum(np.var(lote, axis=1)))
        espectros = cast(np.ndarray, rfft(lote[:, None, :] * janelas, axis=-1, workers=-1))
        por_janela += np.sum(np.abs(espectros) ** 2, axis=0)
        if progresso is not None:
            progresso(min(1.0, (inicio + por_lote) / len(usados)))
    por_janela /= len(usados)
    pesos = _pesos_adaptativos(por_janela, fora, variancia / len(usados))
    soma = np.sum(pesos, axis=0)
    um_lado = np.full(por_janela.shape[1], 2.0)
    um_lado[0] = 1.0
    if tamanho % 2 == 0:
        um_lado[-1] = 1.0
    # |X_k|² de um tom no centro do bin é (A/2)²·(Σw_k)² (A²·(Σw_k)² no 0 Hz e na Nyquist).
    ganho = np.sum(pesos * (janelas.sum(axis=1) ** 2)[:, None], axis=0) / soma
    return Multitaper(
        rfftfreq(tamanho, 1.0 / fs),
        um_lado * np.sum(pesos * por_janela, axis=0) / (soma * fs),
        um_lado * fs / ganho,
        2 * soma**2 / np.sum(pesos**2, axis=0) * len(usados),
        len(usados),
    )


PONTOS_DO_ZOOM = (4096, 1 << 18)


def pontos_do_zoom(n: int, fs: float, faixa_hz: tuple[float, float]) -> int:
    """Quantos pontos o zoom desenha na faixa: 4 por bin da FFT do mesmo trecho, para nenhum tom cair entre eles."""
    menor, maior = PONTOS_DO_ZOOM
    return int(min(max(math.ceil(4 * (faixa_hz[1] - faixa_hz[0]) * n / fs) + 1, menor), maior))


def calcular_zoom(
    sinal: np.ndarray,
    fs: float,
    nome_janela: str,
    kaiser_beta: float,
    faixa_hz: tuple[float, float],
    modo: str = "tom",
):
    """O espectro de um segmento só numa faixa, numa grade fina (a transformada chirp-z, ``scipy.signal.ZoomFFT``): a curva que a FFT amostra a
    cada ``fs/N``. Separa o mesmo que ela (a resolução é a do trecho), e lê a frequência e o nível de um tom sem o erro de
    ele cair entre dois bins. Devolve as frequências e os níveis em dB."""
    from scipy.signal import ZoomFFT  # sob demanda: só quem calcula paga o SciPy

    n = len(sinal)
    m = pontos_do_zoom(n, fs, faixa_hz)
    janela = obter_janela(nome_janela, n, kaiser_beta)
    janelado = (np.asarray(sinal, dtype=np.float64) - _media_da_janela(sinal, janela)) * janela
    potencia = np.abs(ZoomFFT(n, list(faixa_hz), m, fs=fs, endpoint=True)(janelado)) ** 2
    freqs = np.linspace(faixa_hz[0], faixa_hz[1], m)
    um_lado = np.where((freqs <= 0) | (freqs >= fs / 2), 1.0, 2.0)
    if modo == "tom":
        amplitude = um_lado / float(np.sum(janela)) * np.sqrt(potencia)
        return freqs, 20 * np.log10(np.maximum(amplitude, 1e-12))
    return freqs, 10 * np.log10(np.maximum(um_lado * potencia / (fs * float(np.sum(janela**2))), 1e-20))


def calcular_espectrograma(
    sinal: Sinal,
    fs: float,
    nome_janela: str,
    kaiser_beta: float,
    resolucao_hz: float,
    sobreposicao: float,
    modo: str = "tom",
    max_colunas: int = 600,
    *,
    progresso=None,
    cancelado=None,
    ignorar: Trechos = (),
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Espectro ao longo do tempo (STFT): os mesmos segmentos do Welch, mas sem tirar a média de todos.

    Numa captura longa há centenas de milhares de segmentos (10 min a 100 kS/s com 200 Hz de resolução: 243 mil),
    mais do que uma tela ou um arquivo comportam. Por isso os segmentos consecutivos são reunidos em até
    ``max_colunas`` colunas, e cada coluna é a MÉDIA da potência dos seus segmentos (um Welch curto). O tempo de
    cada coluna é o centro dos segmentos que ela reúne.

    Devolve ``(tempos_s, freqs_hz, matriz_db)``, com ``matriz_db`` de forma (colunas, frequências), na mesma
    normalização de :func:`calcular_espectro_welch` (``modo`` 'tom' ou 'ruido'). ``ignorar``: como nela; uma coluna só
    com segmentos ruins sai com NaN."""
    from scipy.fft import rfft, rfftfreq  # sob demanda: só quem calcula paga o SciPy

    tamanho_segmento = tamanho_segmento_welch(fs, resolucao_hz)
    passo = max(1, int(round(tamanho_segmento * (1.0 - sobreposicao))))
    n = len(sinal)
    if n < tamanho_segmento:
        raise ErroSHAN(
            f"sinal com {n} amostras insuficiente para 1 segmento de {tamanho_segmento} amostras "
            f"(--resolucao-welch {resolucao_hz:g} Hz)."
        )
    n_segmentos = (n - tamanho_segmento) // passo + 1
    por_coluna = -(-n_segmentos // max(1, max_colunas))  # teto
    n_colunas = -(-n_segmentos // por_coluna)
    janela = obter_janela(nome_janela, tamanho_segmento, kaiser_beta)
    freqs = rfftfreq(tamanho_segmento, 1.0 / fs)
    acumulado = np.zeros((n_colunas, len(freqs)))
    contagem = np.zeros(n_colunas)
    bons = _segmentos_bons(n_segmentos, passo, tamanho_segmento, ignorar)
    por_lote = _segmentos_por_lote(tamanho_segmento)
    for inicio_lote in range(0, n_segmentos, por_lote):
        conferir_cancelamento(cancelado)
        indices = np.arange(inicio_lote, min(inicio_lote + por_lote, n_segmentos))
        lote = _lote_de_segmentos(sinal, inicio_lote, len(indices), passo, tamanho_segmento)
        if bons is not None:
            lote, indices = lote[bons[indices]], indices[bons[indices]]
            if not len(indices):
                continue
        potencia = (
            np.abs(
                cast(
                    np.ndarray,
                    rfft(
                        (lote - cast(np.ndarray, _media_da_janela(lote, janela))[:, None]) * janela, axis=1, workers=-1
                    ),
                )
            )
            ** 2
        )
        colunas = indices // por_coluna
        np.add.at(acumulado, colunas, potencia)
        np.add.at(contagem, colunas, 1)
        if progresso is not None:
            progresso((indices[-1] + 1) / n_segmentos)
    with np.errstate(invalid="ignore"):  # uma coluna sem nenhum segmento bom: 0/0, o NaN dela
        media = acumulado / contagem[:, None]
    matriz_db = _normalizar_espectro(media, fs, tamanho_segmento, janela, modo)
    primeiro = np.arange(n_colunas) * por_coluna
    ultimo = np.minimum(primeiro + por_coluna, n_segmentos) - 1
    tempos = ((primeiro + ultimo) / 2.0 * passo + tamanho_segmento / 2.0) / fs
    return tempos, freqs, matriz_db


def agrupar_em_bandas(freqs: np.ndarray, amplitude_db: np.ndarray, largura_hz: float, modo: str, enbw: float = 1.0):
    """Resume um espectro fino em bandas de largura fixa (ex.: 200 Hz --
    convenção da literatura de supraharmônicos para tornar o resultado
    comparável entre capturas com resoluções em frequência diferentes, ao
    contrário do valor bin a bin, que muda de significado só porque o
    tamanho da FFT/segmento mudou).

    Cada banda reporta o nível RMS contido nela (dB re 1 unidade do sinal, V
    ou A): para 'ruido' (bins em densidade espectral de potência) é a integral
    da PSD sobre a banda; para 'tom' (bins em amplitude de PICO, corrigida
    pelo ganho coerente da janela) é a soma dos quadrados dos bins convertida
    em RMS (÷2, menos no DC) e dividida pela ``enbw`` da janela, em bins (ver
    :func:`enbw_bins`): com uma janela que não é a retangular, um tom ocupa
    vários bins e a soma sem essa divisão o contaria ENBW vezes (+1,8 dB na
    Hann, +5,8 dB na flat-top). Assim os dois modos dão o mesmo número para o
    mesmo sinal.
    """
    largura_bin = freqs[1] - freqs[0]
    bordas = np.arange(freqs[0], freqs[-1], largura_hz)
    if len(bordas) == 0:
        bordas = np.array([freqs[0]])

    if modo == "tom":
        potencia_linear = 10 ** (amplitude_db / 10.0)  # amplitude de pico² por bin
        potencia_linear[1:] /= 2.0  # pico² -> RMS² (o DC já é o próprio nível)
        potencia_linear /= enbw
    else:
        potencia_linear = (10 ** (amplitude_db / 10.0)) * largura_bin  # PSD * Hz = RMS² por bin

    centros, valores_db = [], []
    for inicio_banda in bordas:
        # (início, fim]: a convenção da IEC 61000-4-7, anexo B (banda b = b-95 Hz..b+100 Hz em bins de 5 Hz).
        mascara = (freqs > inicio_banda) & (freqs <= inicio_banda + largura_hz)
        if not np.any(mascara):
            continue
        energia = np.sum(potencia_linear[mascara])
        centros.append(inicio_banda + largura_hz / 2.0)
        valores_db.append(10 * np.log10(max(energia, 1e-24)))

    return np.array(centros), np.array(valores_db)


PONTOS_POR_RAIA = 256
DIFERENCA_DE_UM_TOM = 0.15
"""Até quanto (da amplitude do pico) a raia vizinha mais longe pode diferir da de um tom sozinho: acima, a emissão é larga,
e a forma da janela não se aplica."""


@lru_cache(maxsize=16)
def _lobulo_da_janela(nome_canonico: str, kaiser_beta: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """O lóbulo principal da janela, para achar onde um tom caiu entre as raias. De ``d`` = 0 a 0,5 raia de distância do
    pico: ``(d, o que o pico perde, a vizinha de perto sobre o pico, a de longe sobre o pico)``."""
    n = 1024  # a forma do lóbulo não depende do tamanho da janela
    janela = obter_janela(nome_canonico, n, kaiser_beta)
    raias = np.arange(3 * PONTOS_POR_RAIA // 2 + 1) / PONTOS_POR_RAIA
    ganho = np.abs(np.exp(-2j * np.pi * np.outer(raias, np.arange(n)) / n) @ janela) / np.sum(janela)
    k = np.arange(PONTOS_POR_RAIA // 2 + 1)
    pico = ganho[k]
    return raias[k], pico, np.maximum.accumulate(ganho[PONTOS_POR_RAIA - k] / pico), ganho[PONTOS_POR_RAIA + k] / pico


def refinar_pico_de_um_tom(
    espectro_db: np.ndarray, indice_pico: int, janela: str, kaiser_beta: float = 0.0
) -> tuple[float, float]:
    """``(delta em raias, nível em dB)`` de um tom sozinho que caiu entre duas raias, pela forma da ``janela``: a razão
    entre o pico e a raia vizinha diz a distância, e a distância diz quanto o nível perdeu (até 3,9 dB na retangular e
    1,4 dB na Hann; a parábola devolve só uma parte). Uma emissão larga, em que as raias não têm a forma de um tom, fica com
    a parábola."""
    if indice_pico <= 0 or indice_pico >= len(espectro_db) - 1:
        return 0.0, float(espectro_db[indice_pico])
    nivel = float(espectro_db[indice_pico])
    menos, mais = (float(10.0 ** ((espectro_db[indice_pico + lado] - nivel) / 20.0)) for lado in (-1, 1))
    distancias, pico, perto, longe = _lobulo_da_janela(janela, kaiser_beta if janela == "kaiser" else 0.0)
    distancia = float(np.interp(max(menos, mais), perto, distancias))
    if abs(min(menos, mais) - float(np.interp(distancia, distancias, longe))) > DIFERENCA_DE_UM_TOM:
        return refinar_pico_parabolico(espectro_db, indice_pico)
    perdido = 20.0 * math.log10(float(np.interp(distancia, distancias, pico)))
    return (distancia if mais >= menos else -distancia), nivel - perdido


def encontrar_picos_espectro(
    freqs: np.ndarray,
    amplitude_db: np.ndarray,
    freq_min: float,
    freq_max: float,
    limiar_db: float,
    distancia_minima_hz: float,
    proeminencia_db: float | None = None,
    *,
    janela: str | None = None,
    kaiser_beta: float = 0.0,
) -> list[dict]:
    """Localiza picos locais dentro de [freq_min, freq_max] acima de
    'limiar_db' (scipy.signal.find_peaks) e refina cada um pela forma da
    ``janela`` do espectro (refinar_pico_de_um_tom; sem ela, pela parábola,
    refinar_pico_parabolico) -- entrega frequência e amplitude de cada
    componente supraharmônica individual sem depender de aumentar N para
    "acertar" o bin exato."""
    mascara = (freqs >= freq_min) & (freqs <= freq_max)
    indices_banda = np.where(mascara)[0]
    if len(indices_banda) < 3:
        return []

    largura_bin = freqs[1] - freqs[0]
    distancia_bins = max(1, int(round(distancia_minima_hz / largura_bin)))

    from scipy.signal import find_peaks  # sob demanda: só quem calcula paga o SciPy

    sub_espectro = amplitude_db[indices_banda]
    # A proeminência (opcional): quanto o pico sobe acima do vale mais alto que o separa de um pico maior. Sem ela, o
    # ombro de um pico ou uma flutuação do ruído (num espectro de milhões de bins, várias passam do limiar) contam.
    indices_locais, _ = find_peaks(sub_espectro, height=limiar_db, distance=distancia_bins, prominence=proeminencia_db)

    picos = []
    for i_local in indices_locais:
        idx_global = indices_banda[i_local]
        delta, amplitude_vertice = (
            refinar_pico_parabolico(amplitude_db, int(idx_global))
            if janela is None
            else refinar_pico_de_um_tom(amplitude_db, int(idx_global), janela, kaiser_beta)
        )
        freq_refinada = freqs[idx_global] + delta * largura_bin
        picos.append({"frequencia_hz": float(freq_refinada), "amplitude_db": float(amplitude_vertice)})
    return picos


def graus_de_liberdade_do_welch(janela: np.ndarray, passo: int, segmentos: int) -> float:
    """Os graus de liberdade ν de uma densidade do Welch com ``segmentos`` segmentos da ``janela``, um a cada
    ``passo`` amostras: ν = 2K / (1 + 2·Σⱼ (1 − j/K)·ρ(j)²), com ρ(j) a correlação da janela com ela mesma deslocada
    de j passos (Percival e Walden, *Spectral Analysis for Physical Applications*, 1993, 7.3). Na Hann com 50 %,
    ρ(1) = 1/6; sem sobreposição, ν = 2K."""
    w = np.asarray(janela, dtype=np.float64)
    n = len(w)
    energia = float(np.dot(w, w))
    if segmentos < 1 or not energia > 0:
        return math.nan
    soma, j = 0.0, 1
    while j < segmentos and j * passo < n:
        rho = float(np.dot(w[: n - j * passo], w[j * passo :])) / energia
        soma += (1.0 - j / segmentos) * rho**2
        j += 1
    return 2.0 * segmentos / (1.0 + 2.0 * soma)
