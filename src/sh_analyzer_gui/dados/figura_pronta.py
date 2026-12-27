"""O que uma figura nova mostra (docs/plan-v1.5.md, FIG-07), sem Qt: três ciclos no tempo e o espectro, cada um com o
título, já no lugar da página. Uma captura inteira num painel é uma mancha; três ciclos mostram a forma de onda."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import numpy as np

from . import figura as fig
from .figura import Figura, Painel

CICLOS = 3
BUSCA_S = 0.2  # 10 ciclos de 50 Hz ou 12 de 60 Hz: os dois caem num bin de 5 Hz
TAXA_DA_BUSCA_HZ = 6000.0
REDES_HZ = (50.0, 60.0)
LADO_A_LADO_MM = 140.0  # a página larga o bastante para dois painéis na mesma linha
TITULOS = {
    "pt-BR": {"tempo": "Forma de onda", "fft": "Espectro (FFT)", "welch": "Espectro (Welch)", "": "Espectro"},
    "en": {"tempo": "Waveform", "fft": "Spectrum (FFT)", "welch": "Spectrum (Welch)", "": "Spectrum"},
}


def rede_do_trecho(valores: np.ndarray, taxa_hz: float) -> float | None:
    """50 ou 60 (Hz), se a rede é a componente mais forte do trecho abaixo de 1 kHz (``None``: não é, ou o trecho é curto).
    Só o bastante para escolher os limites de um eixo: a fundamental medida é a do motor."""
    n = round(BUSCA_S * taxa_hz)
    if n > len(valores) or n < 2 * REDES_HZ[-1] * BUSCA_S:
        return None
    bloco = max(1, int(taxa_hz // TAXA_DA_BUSCA_HZ))
    x = np.asarray(valores[: n - n % bloco], dtype=np.float64).reshape(-1, bloco).mean(axis=1)
    if not np.isfinite(x).all():
        return None
    potencia = np.abs(np.fft.rfft((x - x.mean()) * np.hanning(len(x)))) ** 2
    hz = np.fft.rfftfreq(len(x), bloco / taxa_hz)
    faixa = (hz > 10.0) & (hz <= 1000.0)
    if not faixa.any() or potencia[faixa].max() <= 0.0:
        return None
    pico = float(hz[faixa][np.argmax(potencia[faixa])])
    rede = min(REDES_HZ, key=lambda f: abs(f - pico))
    return rede if abs(rede - pico) <= 0.5 / BUSCA_S else None


def tres_ciclos(janela: tuple[float, float], rede_hz: float | None) -> tuple[float, float] | None:
    """Os limites do x com três ciclos da rede, do começo da ``janela`` (``None``: ela já mostra menos, ou não há rede)."""
    if rede_hz is None:
        return None
    fim = janela[0] + CICLOS / rede_hz
    return (janela[0], fim) if fim < janela[1] else None


def com_os_titulos(paineis: Sequence[tuple[Painel, str]], idioma: str = "pt-BR") -> tuple[Painel, ...]:
    """Cada painel com o título do que mostra (as chaves de :data:`TITULOS`), no idioma da figura."""
    return tuple(replace(p, titulo=TITULOS[idioma][chave]) for p, chave in paineis)


def montar(id_: str, nome: str, id_do_modelo: str, paineis: Sequence[Painel]) -> Figura:
    """Os ``paineis`` na página do modelo: lado a lado na larga, um embaixo do outro nas outras."""
    pagina, n = fig.modelo(id_do_modelo), max(len(paineis), 1)
    deitada = pagina.largura_mm >= LADO_A_LADO_MM and pagina.largura_mm > 1.2 * pagina.altura_mm
    if pagina.livre and not deitada:
        base = fig.nova(id_, nome, id_do_modelo, vista="v")
        x, y, largura, altura = base.paineis[0].caixa or (0.1, 0.1, 0.85, 0.3)
        passo = altura * 1.32  # os números, o nome do eixo de cima e o título do de baixo cabem no vão
        return base.com(
            linhas=n,
            paineis=tuple(
                replace(p, linha=k, coluna=0, caixa=(x, round(y + k * passo, 4), largura, altura))
                for k, p in enumerate(paineis)
            ),
        )
    linhas, colunas = (1, n) if deitada else (n, 1)
    altura = pagina.altura_mm if deitada else min(max(1.0, 0.8 * n) * pagina.altura_mm, pagina.altura_maxima_mm)
    return Figura(
        id_,
        nome,
        id_do_modelo,
        altura_mm=altura,
        linhas=linhas,
        colunas=colunas,
        paineis=tuple(replace(p, linha=k // colunas, coluna=k % colunas) for k, p in enumerate(paineis)),
        livre=pagina.livre,
    )


__all__ = ["CICLOS", "com_os_titulos", "montar", "rede_do_trecho", "tres_ciclos"]
