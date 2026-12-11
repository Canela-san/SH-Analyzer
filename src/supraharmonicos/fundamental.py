"""Fundamental da rede: estimativa, corte em ciclos inteiros e refino de pico.

Depende de: ``erros``, ``sinal_em_blocos``."""

import logging
import math
from typing import cast

import numpy as np

from .erros import ErroSHAN
from .sinal_em_blocos import BLOCO, Sinal, SinalEmBlocos, margem_do_filtro

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 5. Fundamental: estimativa, corte em ciclos inteiros, interpolação de pico
# ---------------------------------------------------------------------------


def refinar_pico_parabolico(espectro_db: np.ndarray, indice_pico: int) -> tuple[float, float]:
    """Interpolação parabólica (log-magnitude) ao redor de um pico já
    localizado por argmax -- corrige o erro de quantização do bin
    (scalloping loss) sem precisar de uma FFT maior. Retorna (delta_bins em
    [-0.5, 0.5], amplitude_db estimada no vértice da parábola)."""
    n = len(espectro_db)
    if indice_pico <= 0 or indice_pico >= n - 1:
        return 0.0, float(espectro_db[indice_pico])

    y_menos, y_pico, y_mais = espectro_db[indice_pico - 1 : indice_pico + 2]
    denominador = y_menos - 2.0 * y_pico + y_mais
    if denominador == 0:
        return 0.0, float(y_pico)

    delta = float(np.clip(0.5 * (y_menos - y_mais) / denominador, -0.5, 0.5))
    amplitude_vertice = y_pico - 0.25 * (y_menos - y_mais) * delta
    return delta, float(amplitude_vertice)


def estimar_frequencia_fundamental(sinal: np.ndarray, fs: float, freq_min: float, freq_max: float) -> float:
    """Estimativa grosseira via FFT + Hann fixa (independente de --janela --
    só uma ferramenta de triagem para o corte do passa-baixa que segue; a
    precisão real vem do refinamento por cruzamento de zero). O pico é
    refinado por interpolação parabólica para reduzir o erro de quantização
    do bin sem precisar de uma FFT maior."""
    n = len(sinal)
    if n < 16:
        raise ErroSHAN("poucos dados para estimar a frequência fundamental.")

    from scipy.fft import rfft, rfftfreq  # sob demanda: só quem calcula paga o SciPy

    janela = np.hanning(n)
    espectro_db = 20 * np.log10(np.maximum(np.abs(cast(np.ndarray, rfft((sinal - np.mean(sinal)) * janela))), 1e-12))
    freqs = rfftfreq(n, 1.0 / fs)

    banda = (freqs >= freq_min) & (freqs <= freq_max)
    if not np.any(banda):
        raise ErroSHAN(
            f"nenhuma componente de frequência entre {freq_min} Hz e {freq_max} Hz. Ajuste --freq-min/--freq-max ou -f."
        )

    indices_banda = np.where(banda)[0]
    idx_pico = indices_banda[np.argmax(espectro_db[indices_banda])]
    delta, _ = refinar_pico_parabolico(espectro_db, idx_pico)
    resolucao_bin = freqs[1] - freqs[0]
    return float(freqs[idx_pico] + delta * resolucao_bin)


def detectar_cruzamentos_por_zero(sinal_filtrado: np.ndarray) -> np.ndarray:
    """Cruzamentos ascendentes com posição FRACIONÁRIA (interpolação linear
    entre a amostra negativa e a positiva) -- mais preciso que o índice
    inteiro mais próximo, principalmente em fs baixa relativa à fundamental."""
    indices = np.where((sinal_filtrado[:-1] < 0) & (sinal_filtrado[1:] >= 0))[0]
    if len(indices) == 0:
        return np.array([])

    y0 = sinal_filtrado[indices]
    y1 = sinal_filtrado[indices + 1]
    fracao = -y0 / (y1 - y0)
    return indices + fracao


def refinar_periodo_fundamental(posicoes_cruzamento: np.ndarray, fs: float):
    """periodo = (último - primeiro) / n_ciclos -- dilui o erro de detecção
    de cada cruzamento por todos os ciclos observados, em vez de concentrá-lo
    num único intervalo."""
    n_ciclos_disponiveis = len(posicoes_cruzamento) - 1
    if n_ciclos_disponiveis < 1:
        raise ErroSHAN(
            "cruzamentos por zero insuficientes para estimar o período "
            "da fundamental (janela curta demais, ou sinal sem componente "
            "periódica clara nessa faixa)."
        )
    periodo_amostras = (posicoes_cruzamento[-1] - posicoes_cruzamento[0]) / n_ciclos_disponiveis
    return periodo_amostras / fs, n_ciclos_disponiveis


def estimar_amostras_para_n_ciclos(n_ciclos: int, fs: float, freq_min: float, margem_ciclos: int = 5) -> int:
    """Estima quantas amostras bastam para conter N ciclos completos, usando
    freq_min (período mais longo da faixa de busca) mais uma margem -- evita
    filtrar/varrer uma captura inteira quando --fft N (análise de distúrbios
    momentâneos) só precisa dos primeiros N ciclos."""
    amostras_por_ciclo_pior_caso = fs / freq_min
    return int(np.ceil((n_ciclos + margem_ciclos) * amostras_por_ciclo_pior_caso))


FRACAO_MINIMA_DA_FUNDAMENTAL = 1e-3
SEM_CICLOS = "não foi possível encontrar ciclos completos na janela selecionada. Tente aumentar --inicio/--fim."
SEM_FUNDAMENTAL = "o trecho não tem uma fundamental entre"
"""O começo das duas mensagens de :func:`cruzamentos_da_fundamental` sem a f₁ (a interface as reescreve com as palavras
dela: ``areas/analise/medidas.py``)."""
"""A fundamental (o que passa pelo passa-baixa abaixo do 3º harmônico) precisa ter pelo menos isto do valor RMS do
trecho (-60 dB): abaixo disso, os cruzamentos por zero são de ruído."""


PEDACOS_DA_ESTIMATIVA = 8
AMOSTRAS_DA_ESTIMATIVA = 1 << 20


def _estimar_em_blocos(sinal: SinalEmBlocos, fs: float, freq_min: float, freq_max: float) -> float:
    """A estimativa grosseira da fundamental de um sinal longo: a mediana das de até 8 pedaços de 1 M amostras,
    espalhados por ele (um afundamento ou uma falta de energia num deles não a leva junto)."""
    sobra = max(0, len(sinal) - AMOSTRAS_DA_ESTIMATIVA)
    inicios = np.unique(np.linspace(0, sobra, PEDACOS_DA_ESTIMATIVA).astype(np.int64))
    return float(
        np.median(
            [
                estimar_frequencia_fundamental(sinal[int(a) : int(a) + AMOSTRAS_DA_ESTIMATIVA], fs, freq_min, freq_max)
                for a in inicios
            ]
        )
    )


def _passar_o_passa_baixas(sinal: np.ndarray, sos: np.ndarray, borda: int) -> tuple[np.ndarray, float, float]:
    """``(cruzamentos, rms_total, rms_fundamental)`` do sinal centrado, filtrado por ``sos`` (fase zero); os dois RMS
    sem ``borda`` amostras de cada lado."""
    from scipy.signal import sosfiltfilt  # sob demanda: só quem calcula paga o SciPy

    # Remove nível DC antes de filtrar/detectar cruzamentos: sem isso, um
    # sinal com offset residual poderia nunca cruzar o zero literal.
    centrado = sinal - np.mean(sinal)
    filtrado = sosfiltfilt(sos, centrado)
    miolo = slice(borda, len(filtrado) - borda)
    return (
        detectar_cruzamentos_por_zero(filtrado),
        float(np.sqrt(np.mean(centrado[miolo] ** 2))),
        float(np.sqrt(np.mean(filtrado[miolo] ** 2))),
    )


def _passar_o_passa_baixas_em_blocos(sinal: SinalEmBlocos, sos: np.ndarray, borda: int):
    """:func:`_passar_o_passa_baixas` de um sinal longo: duas passadas (a média e o filtro), um bloco de cada vez."""
    from scipy.signal import sosfiltfilt

    n = len(sinal)
    media = sum(float(bloco.sum()) for _, bloco in sinal.blocos()) / n
    margem = margem_do_filtro(sos)
    cruzamentos, soma_total, soma_fundamental = [], 0.0, 0.0
    for a in range(0, n, BLOCO):
        b = min(n, a + BLOCO)
        a0, b0 = max(0, a - margem), min(n, b + margem + 1)
        centrado = sinal[a0:b0] - media
        filtrado = sosfiltfilt(sos, centrado)
        # Uma amostra a mais: o cruzamento entre a última deste bloco e a primeira do seguinte é deste.
        cruzamentos.append(a + detectar_cruzamentos_por_zero(filtrado[a - a0 : b - a0 + 1]))
        miolo = slice(max(a, borda) - a0, max(a, min(b, n - borda)) - a0)
        soma_total += float(np.sum(centrado[miolo] ** 2))
        soma_fundamental += float(np.sum(filtrado[miolo] ** 2))
    no_miolo = max(1, n - 2 * borda)
    return (
        np.concatenate(cruzamentos),
        float(np.sqrt(soma_total / no_miolo)),
        float(np.sqrt(soma_fundamental / no_miolo)),
    )


CICLOS_DO_PERIODO_LOCAL = 5
"""Quantos ciclos do miolo dão o período que refaz os cruzamentos da borda ao lado deles."""


def _refazer_os_das_bordas(posicoes: np.ndarray, n: int, borda: float) -> np.ndarray:
    """Os cruzamentos a menos de ``borda`` amostras do começo e do fim de um trecho de ``n``, refeitos com o período dos
    ciclos vizinhos: lá o transitório do filtro (o sosfiltfilt estende o trecho de forma ímpar) os desloca até ~1 % do ciclo,
    e os dois da ponta decidem a frequência e o corte em ciclos inteiros. Num trecho de 1 s, a f₁ errava ~7 mHz por isso
    (agora, 0,003 mHz), e o 3º harmônico de 0,25 s, até 2 %. Um trecho curto demais para ter um miolo fica como está."""
    miolo = posicoes[(posicoes > borda) & (posicoes < n - 1 - borda)]
    if len(miolo) < 3:
        return posicoes
    k = min(CICLOS_DO_PERIODO_LOCAL, len(miolo) - 1)
    antes, depois = (miolo[k] - miolo[0]) / k, (miolo[-1] - miolo[-1 - k]) / k
    return np.concatenate(
        (
            miolo[0] - antes * np.arange(math.floor(miolo[0] / antes), 0, -1),
            miolo,
            miolo[-1] + depois * np.arange(1, math.floor((n - 1 - miolo[-1]) / depois) + 1),
        )
    )


def cruzamentos_da_fundamental(
    sinal: Sinal, fs: float, freq_min: float, freq_max: float, freq_estimada: float | None = None
) -> tuple[np.ndarray, float]:
    """Instantes (em amostras, com fração) dos cruzamentos por zero ascendentes da FUNDAMENTAL de ``sinal``, e a
    frequência média medida por eles. O sinal é centrado e passa por um passa-baixa abaixo do 3º harmônico antes da
    detecção, para que ruído e supraharmônicos não criem cruzamentos falsos. Erro se não há uma fundamental em
    [freq_min, freq_max] (um --filtro-passa-alta acima dela, um sinal de teste sem a rede).

    É a base de :func:`recortar_ciclos_inteiros` (``--fft``) e das janelas sincronizadas do ``--bandas-iec``.

    ``freq_estimada``: a estimativa grosseira já conhecida (a medida no pedaço anterior de um trecho longo), que só
    escolhe o corte do passa-baixa; sem ela, a FFT do sinal inteiro a estima (mais da metade do custo daqui). Um
    ``SinalEmBlocos`` é percorrido aos pedaços, e a estimativa sai de alguns deles."""
    if freq_estimada is None or not (0.5 * freq_min <= freq_estimada <= 2.0 * freq_max):
        if isinstance(sinal, SinalEmBlocos):
            freq_estimada = _estimar_em_blocos(sinal, fs, freq_min, freq_max)
        else:
            freq_estimada = estimar_frequencia_fundamental(sinal, fs, freq_min, freq_max)

    # Corte do passa-baixa: acima o bastante da fundamental para não
    # atenuá-la, abaixo do 3º harmônico para eliminar ruído/supraharmônicos
    # que atrapalhariam a detecção de cruzamento por zero. SOS em vez de
    # (b, a): fs/f0 é extremo aqui (dezenas de milhares para 1) e a forma
    # polinomial clássica perde precisão numérica nesse regime.
    corte = min(freq_estimada * 2.5, 0.45 * fs)
    from scipy.signal import butter  # sob demanda: só quem calcula paga o SciPy

    sos = butter(4, corte / (fs / 2.0), btype="low", output="sos")

    # A fundamental tem de existir, e não só ter cruzamentos: num tom de teste sem a rede (130 kHz sozinho), o que
    # passa pelo passa-baixa é o ruído de quantização do ADC, ~110 dB abaixo do sinal, e os cruzamentos dele davam um
    # "f0" dentro da busca (65,9 Hz) e uma FFT sincronizada a nada.
    # No miolo: nas bordas, o transitório do filtro (o sosfiltfilt estende o trecho de forma ímpar) com um tom forte
    # chega a metade da amplitude dele e esconderia a falta da fundamental. ~4 períodos do corte de cada lado.
    borda = min(len(sinal) // 4, int(4 * fs / corte))
    posicoes_cruzamento, rms_total, rms_fundamental = (
        _passar_o_passa_baixas_em_blocos(sinal, sos, borda)
        if isinstance(sinal, SinalEmBlocos)
        else _passar_o_passa_baixas(sinal, sos, borda)
    )
    if rms_total > 0 and rms_fundamental < FRACAO_MINIMA_DA_FUNDAMENTAL * rms_total:
        raise ErroSHAN(
            f"{SEM_FUNDAMENTAL} {freq_min:g} e {freq_max:g} Hz: o que passa abaixo de "
            f"{corte:.0f} Hz está {20 * np.log10(max(rms_fundamental, 1e-300) / rms_total):.0f} dB abaixo do sinal "
            f"(um sinal de teste sem a rede? um --filtro-passa-alta acima dela?). Use --welch, que não precisa de "
            f"fundamental."
        )

    posicoes_cruzamento = _refazer_os_das_bordas(posicoes_cruzamento, len(sinal), 4 * fs / corte)
    if len(posicoes_cruzamento) < 2:
        raise ErroSHAN(SEM_CICLOS)

    periodo_s, _ = refinar_periodo_fundamental(posicoes_cruzamento, fs)
    f0 = 1.0 / periodo_s
    # Os cruzamentos por zero só medem a fundamental se ela existe no trecho. Sem ela (um --filtro-passa-alta acima
    # dela, um tom de teste sem 60 Hz), sobram cruzamentos de ruído e o "período" sai qualquer coisa: antes, a
    # análise seguia com f0 = 0,3 Hz e uma tabela de harmônicos sem sentido.
    if not (0.9 * freq_min <= f0 <= 1.1 * freq_max):
        raise ErroSHAN(
            f"a fundamental medida pelos cruzamentos por zero ({f0:.4g} Hz) está fora da busca "
            f"({freq_min:g} a {freq_max:g} Hz): o trecho não tem uma fundamental nesse intervalo (um "
            f"--filtro-passa-alta acima dela? um sinal de teste sem a rede?). Ajuste --freq-min/--freq-max, ou use "
            f"--welch, que não precisa de fundamental."
        )
    return posicoes_cruzamento, f0


AMOSTRAS_DA_FFT_UNICA = 1 << 25
"""A FFT única de um sinal em blocos vai até 32 M amostras (84 s a 400 kS/s, ~1 GB na conta)."""


def _ciclos_que_cabem(sinal: SinalEmBlocos, fs: float, freq_min: float, n_ciclos_pedido: int | None) -> int | None:
    """Os ciclos da FFT única de um sinal em blocos: os pedidos, ou os primeiros que cabem na memória, com um aviso."""
    if (n_ciclos_pedido is not None and n_ciclos_pedido > 0) or len(sinal) <= AMOSTRAS_DA_FFT_UNICA:
        return n_ciclos_pedido
    cabem = int(AMOSTRAS_DA_FFT_UNICA / fs * freq_min) - 5  # a margem do estimar_amostras_para_n_ciclos
    log.warning(
        f"a FFT única de {len(sinal)} amostras por canal não cabe na memória: usando os {cabem} primeiros ciclos "
        f"(~{cabem / freq_min:.0f} s). Peça outro número de ciclos, ou use o Welch para o trecho inteiro."
    )
    return cabem


def recortar_ciclos_inteiros(sinal: Sinal, fs: float, freq_min: float, freq_max: float, n_ciclos_pedido: int | None):
    """Recorta 'sinal' para um número inteiro de ciclos da fundamental,
    alinhado ao primeiro cruzamento por zero ascendente. Eficaz para a
    fundamental e seus harmônicos (fase travada ao ciclo de rede); NÃO
    elimina vazamento de supraharmônicos, cuja fase é independente do ciclo
    de rede -- para esses, ver calcular_espectro_welch.

    n_ciclos_pedido: None -> todos os ciclos completos da janela; int N ->
    só os N primeiros (análise de distúrbios momentâneos), pré-truncando o
    sinal a uma estimativa generosa de amostras necessárias antes de
    filtrar/buscar cruzamentos, para não processar uma captura inteira só
    para olhar os primeiros milissegundos.

    Retorna (sinal_recortado, idx_inicio, idx_fim, f0_estimada, n_ciclos_usados).
    """
    if isinstance(sinal, SinalEmBlocos):
        n_ciclos_pedido = _ciclos_que_cabem(sinal, fs, freq_min, n_ciclos_pedido)
        if n_ciclos_pedido is None or n_ciclos_pedido <= 0:
            sinal = np.asarray(sinal)
    sinal_analise = sinal
    if n_ciclos_pedido is not None and n_ciclos_pedido > 0:
        limite = estimar_amostras_para_n_ciclos(n_ciclos_pedido, fs, freq_min)
        if limite < len(sinal_analise):
            sinal_analise = sinal_analise[:limite]

    posicoes_cruzamento, f0 = cruzamentos_da_fundamental(sinal_analise, fs, freq_min, freq_max)
    n_ciclos_disponiveis = len(posicoes_cruzamento) - 1

    if n_ciclos_pedido is None or n_ciclos_pedido <= 0:
        n_ciclos_usados = n_ciclos_disponiveis
    else:
        n_ciclos_usados = min(n_ciclos_pedido, n_ciclos_disponiveis)
        if n_ciclos_pedido > n_ciclos_disponiveis:
            log.warning(
                f"--fft pediu {n_ciclos_pedido} ciclos, mas só "
                f"{n_ciclos_disponiveis} completos estão disponíveis na "
                f"janela processada. Usando {n_ciclos_usados}."
            )

    idx_inicio = int(round(posicoes_cruzamento[0]))
    idx_fim = int(round(posicoes_cruzamento[n_ciclos_usados]))
    return sinal[idx_inicio:idx_fim], idx_inicio, idx_fim, f0, n_ciclos_usados
