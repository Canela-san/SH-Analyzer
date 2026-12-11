"""Os tons do trecho de um traço (CIE-04), sem Qt: ``api.medir_tons`` sobre o traço da tela (a cadeia e o ganho), com os
trechos ruins de fora."""

from __future__ import annotations

from dataclasses import dataclass

import supraharmonicos.api as api

from .analises import valores_do_trecho
from .espectros import LIMITE_DA_FFT, TrechoDoTraco


@dataclass(frozen=True, eq=False)
class TonsDoTrecho:
    medidos: api.TonsMedidos
    inicio_s: float  # onde o trecho usado começa, no tempo do canal: a fase é a de lá
    duracao_s: float
    parte: bool  # só a maior parte sem os trechos ruins


def medir(trecho: TrechoDoTraco, parametros: api.ParametrosDosTons, *, progresso=None, cancelado=None) -> TonsDoTrecho:
    """Os tons do trecho (a maior parte sem os ruins). Levanta ``api.ErroSHAN`` com o motivo, e
    ``espectros.AguardandoMaterializacao``."""
    usado = trecho.maior_parte_boa()
    taxa = trecho.captura.canal(trecho.numero).taxa_hz
    if usado.n_amostras > LIMITE_DA_FFT:
        raise api.ErroSHAN(
            f"o trecho tem {usado.n_amostras} amostras, e a medida dos tons vai até {LIMITE_DA_FFT}: use um trecho menor"
        )
    valores = valores_do_trecho(usado, cancelado=cancelado)
    medidos = api.medir_tons(valores, taxa, parametros, progresso=progresso, cancelado=cancelado)
    return TonsDoTrecho(medidos, usado.inicio / taxa, usado.n_amostras / taxa, usado.n_amostras < trecho.n_amostras)
