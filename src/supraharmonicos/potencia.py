"""A potência de uma tensão e uma corrente (a IEEE 1459-2010) e o XY de dois sinais (F7.3).

Depende de: ``constantes``, ``erros``, ``fundamental``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from .constantes import FREQ_MAX_FUNDAMENTAL, FREQ_MIN_FUNDAMENTAL, GRANDEZA_CORRENTE, GRANDEZA_TENSAO
from .erros import ErroSHAN
from .fundamental import cruzamentos_da_fundamental

MAXIMO_DE_PONTOS_DO_XY = 200_000
"""Até tantos pontos, o XY é a curva; acima, a densidade (a persistência)."""
COLUNAS_DA_DENSIDADE = 256


@dataclass(frozen=True)
class Potencia:
    """As grandezas da IEEE 1459-2010 (seção 3.2, monofásico) de uma tensão ``v`` e uma corrente ``i`` num número
    inteiro de ciclos da fundamental da tensão:

    * ``v_rms``, ``i_rms``: os valores eficazes totais; ``v1``, ``i1``: os da fundamental;
    * ``p``: a potência ativa (a média de v·i); ``s = v_rms·i_rms``: a aparente; ``fp = p / s``: o fator de potência;
    * ``p1``, ``q1``, ``s1``: as da fundamental (``q1 = v1·i1·sen θ1``, positiva quando a corrente atrasa: indutiva);
    * ``cos_fi1``: o fator de potência de deslocamento; ``fi1_graus``: θ1, o ângulo da tensão menos o da corrente;
    * ``sn = sqrt(s² − s1²)``: a potência aparente não fundamental; ``thd_v``, ``thd_i`` em fração (I_H / I_1).
    """

    f1_hz: float
    ciclos: int
    v_rms: float
    i_rms: float
    v1: float
    i1: float
    p: float
    s: float
    fp: float
    p1: float
    q1: float
    s1: float
    cos_fi1: float
    fi1_graus: float
    sn: float
    thd_v: float
    thd_i: float


def _media_continua(y: np.ndarray, c0: float, c1: float):
    """A média de ``y`` (amostrado nos índices inteiros) de ``c0`` a ``c1`` (com fração): a integral pelo trapézio,
    com as pontas interpoladas. Num número inteiro de ciclos que não cai em amostras inteiras, a média de um produto
    de senos não erra pelo pedaço de amostra que sobra (o erro fica o do trapézio, (ωΔt)²/12)."""
    i0, i1 = math.ceil(c0), math.floor(c1)
    dentro = np.trapezoid(y[i0 : i1 + 1]) if i1 > i0 else 0.0
    esquerda = y[i0 - 1] + (c0 - (i0 - 1)) * (y[i0] - y[i0 - 1]) if i0 > c0 else y[i0]
    direita = y[i1] + (c1 - i1) * (y[i1 + 1] - y[i1]) if c1 > i1 else y[i1]
    return (dentro + (i0 - c0) * (esquerda + y[i0]) / 2 + (c1 - i1) * (y[i1] + direita) / 2) / (c1 - c0)


def potencia(
    v: np.ndarray,
    i: np.ndarray,
    taxa_hz: float,
    *,
    freq_min: float = FREQ_MIN_FUNDAMENTAL,
    freq_max: float = FREQ_MAX_FUNDAMENTAL,
) -> Potencia:
    """A potência de ``v`` e ``i`` (as mesmas amostras no tempo, a mesma taxa). Os ciclos inteiros vão do primeiro
    ao último cruzamento por zero subindo da fundamental de ``v`` (o motor os acha). Levanta ``ErroSHAN`` sem
    uma fundamental ou com menos de um ciclo."""
    v = np.asarray(v, dtype=np.float64)
    i = np.asarray(i, dtype=np.float64)
    if v.shape != i.shape:
        raise ErroSHAN(f"a tensão e a corrente têm tamanhos diferentes ({len(v)} e {len(i)} amostras)")
    if len(v) < 4:
        raise ErroSHAN("o trecho é curto demais para a potência")
    cruzamentos, f1 = cruzamentos_da_fundamental(v, taxa_hz, freq_min, freq_max)
    if len(cruzamentos) < 2:
        raise ErroSHAN("o trecho tem menos de um ciclo inteiro da fundamental da tensão")
    c0, c1 = float(cruzamentos[0]), float(cruzamentos[-1])
    ciclos = len(cruzamentos) - 1
    f1_exata = ciclos * taxa_hz / (c1 - c0)
    a, b = max(0, math.floor(c0) - 1), min(len(v), math.ceil(c1) + 2)
    vv, ii = v[a:b], i[a:b]
    c0, c1 = c0 - a, c1 - a
    giro = np.exp(-1j * 2 * np.pi * f1_exata * (np.arange(len(vv)) - c0) / taxa_hz)
    v1f = complex(_media_continua(vv * giro, c0, c1)) * math.sqrt(2)  # o fasor RMS da fundamental
    i1f = complex(_media_continua(ii * giro, c0, c1)) * math.sqrt(2)
    v_rms = math.sqrt(float(_media_continua(vv * vv, c0, c1)))
    i_rms = math.sqrt(float(_media_continua(ii * ii, c0, c1)))
    p = float(_media_continua(vv * ii, c0, c1))
    s = v_rms * i_rms
    v1, i1 = abs(v1f), abs(i1f)
    theta = float(np.angle(v1f) - np.angle(i1f))
    theta = (theta + math.pi) % (2 * math.pi) - math.pi
    p1, q1, s1 = v1 * i1 * math.cos(theta), v1 * i1 * math.sin(theta), v1 * i1
    vh = math.sqrt(max(v_rms**2 - v1**2, 0.0))
    ih = math.sqrt(max(i_rms**2 - i1**2, 0.0))
    return Potencia(
        f1_hz=float(f1_exata if math.isfinite(f1_exata) else f1),
        ciclos=ciclos,
        v_rms=v_rms,
        i_rms=i_rms,
        v1=v1,
        i1=i1,
        p=p,
        s=s,
        fp=p / s if s > 0 else math.nan,
        p1=p1,
        q1=q1,
        s1=s1,
        cos_fi1=math.cos(theta),
        fi1_graus=math.degrees(theta),
        sn=math.sqrt(max(s * s - s1 * s1, 0.0)),
        thd_v=vh / v1 if v1 > 0 else math.nan,
        thd_i=ih / i1 if i1 > 0 else math.nan,
    )


def e_corrente(unidade: str, grandeza: int | None) -> bool | None:
    """Se o sinal é uma corrente (True) ou uma tensão (False); None: nenhuma das duas (a derivada, a temperatura). Sem o
    ganho da sonda, a corrente está em volts no pino do ADC, e só a grandeza do canal diz que ela é uma corrente."""
    if unidade == "A":
        return True
    if unidade != "V" or grandeza not in (None, GRANDEZA_TENSAO, GRANDEZA_CORRENTE):
        return None
    return grandeza == GRANDEZA_CORRENTE


def tensao_e_corrente(
    x, y, unidades: tuple[str, str], grandezas: tuple[int | None, int | None] = (None, None)
) -> tuple[Any, Any, str]:
    """``(tensão, corrente, unidade da corrente)``: qual dos dois sinais é cada uma, em qualquer ordem. Levanta
    ``ErroSHAN`` sem o par: o produto de duas correntes (ou de duas tensões) não é uma potência."""
    papeis = tuple(e_corrente(u, g) for u, g in zip(unidades, grandezas, strict=True))
    if papeis == (False, True):
        return x, y, unidades[1]
    if papeis == (True, False):
        return y, x, unidades[0]
    nomes = [
        f"em {u or '—'}" if p is None else "uma corrente" if p else "uma tensão"
        for p, u in zip(papeis, unidades, strict=True)
    ]
    raise ErroSHAN(
        f"a potência é entre uma tensão (V) e uma corrente (A), e aqui um sinal é {nomes[0]} e o outro, {nomes[1]}",
        o_que_fazer="Escolha um traço de cada. Se a grandeza de um canal está errada, corrija os dados da captura.",
        ajuda="xy",
    )


def unidades_da_potencia(unidade_da_corrente: str) -> tuple[str, str, str]:
    """As unidades da potência ativa, da aparente e da reativa. Com a corrente em volts no pino, o produto está em V²: chamar
    isso de watts daria um número errado."""
    return ("W", "VA", "var") if unidade_da_corrente == "A" else ("V²", "V²", "V²")


@dataclass(frozen=True)
class ResultadoDoXY:
    """O XY de dois traços: a curva (``x``, ``y``, até :data:`MAXIMO_DE_PONTOS_DO_XY` pontos) ou a densidade (a
    persistência: quantas amostras caem em cada célula, com os limites); e a potência, quando os dois são uma tensão
    e uma corrente (ou o pedido)."""

    x: np.ndarray | None
    y: np.ndarray | None
    densidade: np.ndarray | None
    limites: tuple[float, float, float, float]
    n: int
    potencia: Potencia | None = None
    problema_da_potencia: str = ""
    unidade_da_corrente: str = "A"  # "V" sem o ganho da sonda: a potência sai em V² (unidades_da_potencia)


def xy(
    vx: np.ndarray,
    vy: np.ndarray,
    taxa_hz: float,
    *,
    com_potencia: bool = True,
    unidades: tuple[str, str] = ("V", "A"),
    grandezas: tuple[int | None, int | None] = (None, None),
    colunas: int = COLUNAS_DA_DENSIDADE,
) -> ResultadoDoXY:
    """O XY de ``vx`` (horizontal) e ``vy`` (vertical), as mesmas amostras no tempo. ``unidades`` e
    ``grandezas``: as dos dois, para a potência saber qual é a tensão (:func:`tensao_e_corrente`); sem uma de cada,
    ``problema_da_potencia`` diz por quê."""
    if len(vx) != len(vy):
        raise ErroSHAN(f"os dois traços têm tamanhos diferentes no trecho ({len(vx)} e {len(vy)} amostras)")
    n = len(vx)
    if n == 0:
        raise ErroSHAN("o trecho está vazio")
    limites = (float(np.min(vx)), float(np.max(vx)), float(np.min(vy)), float(np.max(vy)))
    if n <= MAXIMO_DE_PONTOS_DO_XY:
        r = ResultadoDoXY(np.asarray(vx), np.asarray(vy), None, limites, n)
    else:
        x0, x1, y0, y1 = limites
        densidade, _bx, _by = np.histogram2d(
            vx, vy, bins=colunas, range=((x0, x1 if x1 > x0 else x0 + 1), (y0, y1 if y1 > y0 else y0 + 1))
        )
        r = ResultadoDoXY(None, None, densidade, limites, n)
    if com_potencia:
        try:
            v, i, unidade = tensao_e_corrente(vx, vy, unidades, grandezas)
            r = replace(r, potencia=potencia(v, i, taxa_hz), unidade_da_corrente=unidade)
        except ErroSHAN as e:
            r = replace(r, problema_da_potencia=str(e))
    return r
