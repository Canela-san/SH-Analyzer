"""O modo Instrumento **de um traço** (F7.9, AN-08 e AN-06), sem Qt: os ciclos sobrepostos no disparo de um dos traços.

As contas são do motor (``api.disparo``); aqui, o traço vira o sinal que elas percorrem, do canal inteiro (a janela de um
disparo perto da borda do trecho passa dela)."""

from __future__ import annotations

from collections.abc import Callable

import supraharmonicos.api as api
from supraharmonicos.api import disparo as _motor

from .espectros import TrechoDoTraco
from .qualidade import ler

CORTE_DO_REJEITAR_AF_HZ = _motor.CORTE_DO_REJEITAR_AF_HZ
MAXIMO_DE_CICLOS = _motor.MAXIMO_DE_CICLOS
PEDACO = _motor.PEDACO
PONTOS_DO_CICLO_MEDIO = _motor.PONTOS_DO_CICLO_MEDIO
CicloMedio = _motor.CicloMedio
Densidade = _motor.Densidade
Disparo = _motor.Disparo
disparos = _motor.disparos
passo_125 = _motor.passo_125
sinal_de_disparo = _motor.sinal_de_disparo


def _canal(trecho: TrechoDoTraco) -> tuple[api.SinalEmBlocos, float]:
    """O canal inteiro do traço, com a cadeia, o ganho e o offset dele, e a taxa."""
    canal = trecho.captura.canal(trecho.numero)
    return api.SinalEmBlocos(lambda a, b: ler(trecho, a, b), len(canal.amostras)), canal.taxa_hz


def sem_os_ruins(
    disparo: _motor.Disparo, trecho: TrechoDoTraco, antes_s: float, depois_s: float, *, deslocamento_s: float = 0.0
) -> _motor.Disparo:
    """Os disparos cuja janela não toca num trecho marcado como ruim de ``trecho`` (o do traço de disparo ou outro, com o
    ``deslocamento_s`` do :func:`ciclo_medio`)."""
    taxa = trecho.captura.canal(trecho.numero).taxa_hz
    return _motor.sem_os_ruins(disparo, taxa, trecho.ruins, antes_s, depois_s, deslocamento_s=deslocamento_s)


def disparos_do_trecho(
    trecho: TrechoDoTraco,
    nivel: float,
    borda: str,
    histerese: float,
    antes_s: float,
    depois_s: float,
    *,
    tempo_morto_s: float = 0.0,
    rejeitar_af_hz: float = 0.0,
    maximo: int = MAXIMO_DE_CICLOS,
    pedaco: int = PEDACO,
    cancelado: Callable[[], bool] | None = None,
) -> _motor.Disparo:
    """Os disparos do trecho, com a janela inteira dentro dele (``api.disparo.achar_disparos``)."""
    sinal, taxa = _canal(trecho)
    return _motor.achar_disparos(
        sinal,
        taxa,
        nivel,
        borda,
        histerese,
        antes_s,
        depois_s,
        inicio=trecho.inicio,
        fim=trecho.fim,
        ruins=trecho.ruins,
        tempo_morto_s=tempo_morto_s,
        rejeitar_af_hz=rejeitar_af_hz,
        maximo=maximo,
        pedaco=pedaco,
        cancelado=cancelado,
    )


def densidade(
    trecho: TrechoDoTraco,
    disparo: _motor.Disparo,
    antes_s: float,
    depois_s: float,
    faixa: tuple[float, float],
    *,
    colunas: int = 400,
    linhas: int = 256,
    deslocamento_s: float = 0.0,
    cancelado: Callable[[], bool] | None = None,
) -> _motor.Densidade:
    """A persistência do traço nos ciclos do disparo (``api.disparo.densidade``)."""
    sinal, taxa = _canal(trecho)
    return _motor.densidade(
        sinal,
        taxa,
        disparo,
        antes_s,
        depois_s,
        faixa,
        colunas=colunas,
        linhas=linhas,
        deslocamento_s=deslocamento_s,
        cancelado=cancelado,
    )


def ciclo_medio(
    trecho: TrechoDoTraco,
    disparo: _motor.Disparo,
    antes_s: float,
    depois_s: float,
    *,
    pontos: int = PONTOS_DO_CICLO_MEDIO,
    deslocamento_s: float = 0.0,
    cancelado: Callable[[], bool] | None = None,
) -> _motor.CicloMedio:
    """A média e o desvio dos ciclos do traço (``api.disparo.ciclo_medio``)."""
    sinal, taxa = _canal(trecho)
    return _motor.ciclo_medio(
        sinal, taxa, disparo, antes_s, depois_s, pontos=pontos, deslocamento_s=deslocamento_s, cancelado=cancelado
    )
