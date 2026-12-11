"""Seguir uma emissão que muda de frequência (CIE-05): a crista do espectrograma, o caminho mais forte de uma faixa que não dá
saltos impossíveis. Serve ao chaveamento de um inversor ou de um carregador, que anda com a carga e com a tensão.

O caminho sai por programação dinâmica (o algoritmo de Viterbi) sobre o nível acima do piso: em cada coluna, a emissão está
num lugar, e pular de um para outro custa nível. O máximo de cada coluna, sozinho, pularia para o ruído ou para outra emissão
a cada falha. **A emissão tem uma largura**: o nível de cada lugar é a potência somada nela, e a frequência e o RMS saem do que
está dentro dela, menos o piso. Um tom tem a largura da janela; um chaveamento modulado pela rede, 1 a 3 kHz.

Depende de: ``erros``, ``importacao``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .erros import ErroSHAN
from .importacao import CanalImportado, Importado, gravar_como_captura

ACIMA_DO_PISO_DB = {False: 3.0, True: 1.0}
"""O mínimo para a emissão contar, pelo ``ignorar_o_parado``: o piso de uma rede de verdade não é plano, e só com o nível de cada
frequência descontado 1 dB já diz alguma coisa."""
COLUNAS_POR_FALSO_ALARME = 1000
QUANTIL_DO_PISO = 0.25  # e não a mediana: uma emissão larga pode ocupar metade da faixa
CUSTO_DO_SALTO_DB = 10.0
"""O que custa, em nível, um salto do tamanho esperado (``salto_hz``): com menos, um estalo do ruído desvia o caminho; com mais,
ele corta a curva de uma varredura rápida."""
NIVEL_QUE_CONTA_DB = 60.0
SALTO_PADRAO = 1 / 20  # da faixa, por coluna


@dataclass(frozen=True, eq=False)
class Crista:
    """A frequência (o centro de gravidade) e o RMS da emissão em cada instante de ``tempos_s``, e onde ela passa do ruído
    (``presente``). Onde ela não está, a frequência é a interpolada entre os vizinhos, e o RMS é zero."""

    tempos_s: np.ndarray
    frequencia_hz: np.ndarray
    rms: np.ndarray
    presente: np.ndarray
    faixa_hz: tuple[float, float]
    largura_hz: float

    @property
    def fracao_presente(self) -> float:
        return float(np.mean(self.presente)) if len(self.presente) else 0.0


def seguir(
    tempos_s: np.ndarray,
    freqs_hz: np.ndarray,
    potencia: np.ndarray,
    faixa_hz: tuple[float, float],
    *,
    largura_hz: float | None = None,
    salto_hz: float | None = None,
    ignorar_o_parado: bool = False,
    medias: float = 1.0,
) -> Crista:
    """A crista de um espectrograma dentro de ``faixa_hz``. ``potencia[coluna, frequência]``: o RMS² de cada bin, que se soma em
    bandas; uma coluna sem dados (NaN) não conta.

    ``largura_hz``: a da emissão (sem ela, 4 bins: um tom). ``salto_hz``: o quanto a frequência costuma mudar, no máximo, de uma
    coluna para a seguinte (sem ele, 1/20 da faixa); mais que isso custa caro. ``ignorar_o_parado``: tira de cada frequência o
    nível que ela tem quase sempre, para as linhas fixas mais fortes não prenderem o caminho (uma emissão que não anda some
    junto). ``medias``: os segmentos independentes de cada coluna, que dizem o quanto o ruído sozinho sobe acima do piso."""
    dentro = np.flatnonzero((freqs_hz >= faixa_hz[0]) & (freqs_hz <= faixa_hz[1]))
    passo_hz = float(freqs_hz[1] - freqs_hz[0])
    lado = max(2, round((largura_hz or 4 * passo_hz) / passo_hz / 2))  # em bins, para cada lado
    if len(dentro) < 2 * lado + 2 or len(tempos_s) < 2:
        raise ErroSHAN(
            f"a faixa de {faixa_hz[0]:g} a {faixa_hz[1]:g} Hz tem {len(dentro)} frequência(s) em {len(tempos_s)} coluna(s): use uma "
            "faixa mais larga, uma resolução mais fina ou um trecho maior."
        )
    k0, n = int(dentro[0]), len(dentro)
    p = np.asarray(potencia[:, k0 : k0 + n], dtype=np.float64)
    valida = np.all(np.isfinite(p), axis=1)
    if not valida.any():
        raise ErroSHAN("todo o trecho está sem dados: nenhuma crista para seguir.")
    p = np.where(valida[:, None], p, 0.0)
    # O que fica em cada frequência sem a emissão: o nível de quase sempre dela, ou o piso da faixa.
    de_sempre = np.quantile(p[valida], QUANTIL_DO_PISO, axis=0)
    fundo = de_sempre if ignorar_o_parado else np.full(n, float(np.quantile(p[valida], QUANTIL_DO_PISO)))
    somada, do_fundo = _em_volta(p, lado), _em_volta(fundo[None], lado)
    pontos = np.clip(10 * np.log10(np.maximum(somada, 1e-300) / np.maximum(do_fundo, 1e-300)), 0.0, NIVEL_QUE_CONTA_DB)
    salto_hz = (faixa_hz[1] - faixa_hz[0]) * SALTO_PADRAO if salto_hz is None else salto_hz
    caminho = _caminho(pontos, CUSTO_DO_SALTO_DB * passo_hz / max(salto_hz, 2 * passo_hz))
    ruido = _do_ruido(medias * max(1.0, (2 * lado + 1) / 1.5), n)  # os bins vizinhos da Hann andam juntos: 1,5 por um
    presente = valida & (pontos[np.arange(len(p)), caminho] > max(ruido, ACIMA_DO_PISO_DB[ignorar_o_parado]))
    frequencia, rms = _centro_e_rms(np.maximum(p - fundo, 0.0), caminho, lado)
    frequencia = freqs_hz[k0] + frequencia * passo_hz
    if presente.any():
        frequencia = np.interp(tempos_s, tempos_s[presente], frequencia[presente])
    return Crista(
        np.asarray(tempos_s), frequencia, np.where(presente, rms, 0.0), presente, faixa_hz, (2 * lado + 1) * passo_hz
    )


def _em_volta(p: np.ndarray, lado: int) -> np.ndarray:
    """A soma de ``lado`` bins para cada lado de cada um (menos bins nas pontas da faixa)."""
    soma = np.cumsum(np.pad(p, ((0, 0), (1, 0))), axis=1)
    k = np.arange(p.shape[1])
    return soma[:, np.minimum(k + lado + 1, p.shape[1])] - soma[:, np.maximum(k - lado, 0)]


def _centro_e_rms(p: np.ndarray, caminho: np.ndarray, lado: int) -> tuple[np.ndarray, np.ndarray]:
    """O centro de gravidade (em bins) e o RMS da potência a ``lado`` bins do caminho, recentrado duas vezes."""
    n = p.shape[1]
    passos = np.arange(-lado, lado + 1)
    centro = caminho.astype(float)
    soma = np.zeros(len(p))
    for _ in range(3):
        bins = np.round(centro).astype(int)[:, None] + passos
        dentro = (bins >= 0) & (bins < n)
        valores = np.where(dentro, np.take_along_axis(p, np.clip(bins, 0, n - 1), axis=1), 0.0)
        soma = valores.sum(axis=1)
        centro = np.where(soma > 0, (valores * bins).sum(axis=1) / np.maximum(soma, 1e-300), centro)
    return centro, np.sqrt(soma)


def _do_ruido(medias: float, n: int) -> float:
    """Quantos dB acima do piso o ruído sozinho chega numa coluna de ``n`` bins, uma vez em :data:`COLUNAS_POR_FALSO_ALARME`
    (o qui-quadrado de uma média de ``medias`` periodogramas)."""
    from scipy.special import gammaincinv  # sob demanda: só quem calcula paga o SciPy

    m = max(medias, 1.0)
    return 10 * float(
        np.log10(gammaincinv(m, 1 - 1 / (COLUNAS_POR_FALSO_ALARME * n)) / gammaincinv(m, QUANTIL_DO_PISO))
    )


def _caminho(pontos: np.ndarray, custo_por_bin: float) -> np.ndarray:
    """O bin de cada coluna no caminho de maior soma, com cada salto a custar ``custo_por_bin`` por bin. Com o custo em linha reta,
    o melhor anterior de todos os bins sai de dois máximos acumulados (um de cada lado): o preço é o do número de bins."""
    colunas, n = pontos.shape
    bins = np.arange(n)
    rampa = bins * custo_por_bin
    volta = np.zeros((colunas, n), dtype=np.int32)
    soma = pontos[0].copy()
    for k in range(1, colunas):
        subindo = soma + rampa
        maior = np.maximum.accumulate(subindo)
        da_esquerda = np.maximum.accumulate(np.where(subindo == maior, bins, 0))
        valor_da_esquerda = maior - rampa
        descendo = (soma - rampa)[::-1]
        maior = np.maximum.accumulate(descendo)
        da_direita = n - 1 - np.maximum.accumulate(np.where(descendo == maior, bins, 0))[::-1]
        valor_da_direita = maior[::-1] + rampa
        pela_direita = valor_da_direita > valor_da_esquerda
        volta[k] = np.where(pela_direita, da_direita, da_esquerda)
        soma = np.where(pela_direita, valor_da_direita, valor_da_esquerda) + pontos[k]
    caminho = np.empty(colunas, dtype=np.int64)
    caminho[-1] = int(np.argmax(soma))
    for k in range(colunas - 1, 0, -1):
        caminho[k - 1] = volta[k, caminho[k]]
    return caminho


def gravar(crista: Crista, destino: Path, *, de: str, unidade: str = "V", versao_codigo: str = "") -> Path:
    """A crista como uma captura de dois canais, a frequência (Hz) e o RMS (na ``unidade`` do sinal), com uma amostra por coluna
    do espectrograma. ``de``: o nome do traço."""
    t = crista.tempos_s
    passo = float(np.median(np.diff(t)))
    grade = t[0] + np.arange(len(t)) * passo  # a última coluna junta menos segmentos, e fica fora do passo
    canais = (
        CanalImportado("frequência", np.interp(grade, t, crista.frequencia_hz), "Hz"),
        CanalImportado("RMS", np.interp(grade, t, crista.rms), unidade),
    )
    de_hz, ate_hz = crista.faixa_hz
    origem = f"crista de {de}, de {de_hz:g} a {ate_hz:g} Hz, a partir de {t[0] - passo / 2:.6g} s"
    return gravar_como_captura(Importado(canais, 1 / passo, origem), destino, versao_codigo=versao_codigo)
