"""Cada análise por um nome, com os mesmos parâmetros em todo lugar: a tela, um script e o lote (CIE-13).

``analisar("espectro", entrada, metodo="welch", resolucao_hz=50)`` devolve um :class:`ResultadoDaAnalise`. Os nomes são os
dos tipos de vista da interface, e :data:`ANALISES` é o registro: uma extensão acrescenta a dela (:func:`registrar_analise`)."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..erros import ErroSHAN
from . import _analises as ans
from ._bandas import ParametrosBandasIEC, ParametrosHarmonicos
from ._comum import Cancelar, Progresso
from ._entrada import EntradaDaAnalise, ResultadoDaAnalise
from ._espectro import ParametrosEspectro
from ._espectrograma import ParametrosEspectrograma

type Calcular = Callable[..., ResultadoDaAnalise]


@dataclass(frozen=True)
class AnaliseRegistrada:
    """Uma análise pelo nome: o que ela calcula, os parâmetros que aceita (o nome e o padrão de cada um) e quantos sinais
    pede. ``origem``: de onde veio a de uma extensão (vazio: a do programa)."""

    id: str
    nome: str
    calcular: Calcular
    parametros: dict[str, Any]
    sinais: int = 1
    origem: str = ""


ANALISES: dict[str, AnaliseRegistrada] = {}
"""As análises, pelo id: as do programa, na ordem das vistas, e depois as das extensões."""


def registrar_analise(analise: AnaliseRegistrada) -> AnaliseRegistrada:
    """Põe (ou troca) uma análise no registro."""
    ANALISES[analise.id] = analise
    return analise


def analisar(
    tipo: str,
    entrada: EntradaDaAnalise,
    *,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
    **parametros: Any,
) -> ResultadoDaAnalise:
    """A análise ``tipo`` sobre a ``entrada``. Levanta ``ErroSHAN`` com o motivo: um nome ou um parâmetro que não existe, um
    segundo sinal que falta, ou a conta que não dá."""
    analise = ANALISES.get(tipo)
    if analise is None:
        raise ErroSHAN(f"a análise {tipo!r} não existe: as que existem são {', '.join(ANALISES)}")
    sobram = sorted(set(parametros) - set(analise.parametros))
    if sobram:
        aceitos = ", ".join(analise.parametros) or "nenhum"
        raise ErroSHAN(f"a análise {tipo} não tem o parâmetro {', '.join(sobram)} (aceita: {aceitos})")
    if analise.sinais == 2 and entrada.segundo is None:
        raise ErroSHAN(
            f"a análise {tipo} compara dois sinais: falta o segundo",
            o_que_fazer="Escolha o segundo traço (num script, entrada.com_o_segundo).",
        )
    return analise.calcular(entrada, progresso=progresso, cancelado=cancelado, **parametros)


def _padroes(classe: type) -> dict[str, Any]:
    return {f.name: f.default for f in dataclasses.fields(classe)}


_DO_INSTRUMENTO = {
    "nivel": 0.0,
    "borda": "subindo",
    "histerese": 0.0,
    "tempo_por_divisao": 0.0,
    "posicao_do_disparo": 0.1,
    "rejeitar_af": False,
    "maximo": 2000,
}

for _a in (
    AnaliseRegistrada("tempo", "Tempo", ans._tempo, {"fundamental": True}),
    AnaliseRegistrada("espectro", "Espectro", ans._espectro, {**_padroes(ParametrosEspectro), "picos": 5}),
    AnaliseRegistrada("bandas", "Bandas IEC", ans._bandas, _padroes(ParametrosBandasIEC)),
    AnaliseRegistrada(
        "espectrograma",
        "Espectrograma",
        ans._espectrograma,
        {**_padroes(ParametrosEspectrograma), "crista_hz": None, "crista_largura_hz": 2000.0},
    ),
    AnaliseRegistrada("harmonicos", "Harmônicos", ans._harmonicos, _padroes(ParametrosHarmonicos)),
    AnaliseRegistrada("sonda", "Perfis de sonda", ans._sonda, {}),
    AnaliseRegistrada("xy", "XY e potência", ans._xy, {}, sinais=2),
    AnaliseRegistrada("histograma", "Histograma", ans._histograma, {"colunas": 200}),
    AnaliseRegistrada(
        "eventos", "Eventos", ans._eventos, {"referencia": None, "tensao": None, "supraharmonicos": True}
    ),
    AnaliseRegistrada("qualidade", "Qualidade", ans._qualidade, {"marcar": None}),
    AnaliseRegistrada(
        "transferencia",
        "Transferência",
        ans._transferencia,
        {"resolucao_hz": 100.0, "confianca": 0.95},
        sinais=2,
    ),
    AnaliseRegistrada("metricas", "Métricas", ans._metricas, {"harmonicos": None}),
    AnaliseRegistrada("instrumento", "Instrumento", ans._instrumento, _DO_INSTRUMENTO),
):
    registrar_analise(_a)
del _a
