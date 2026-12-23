"""As análises de terceiros na interface (EST-07), sem o Qt: as opções da vista delas, a entrada de um trecho e o tipo de
vista de cada uma no registro (``tipos_de_vista``). Quem as carrega é a ``api.carregar_extensoes``."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from typing import Any

import supraharmonicos.api as api

from . import espectros as esp
from . import tipos_de_vista
from .qualidade import sinal_do_trecho

ICONE = "pacote"


@dataclasses.dataclass(frozen=True)
class OpcoesDaExtensao(esp._OpcoesComDicionario):
    """A vista de uma extensão: o traço (e o segundo, se a análise compara dois), o trecho e os parâmetros dela. No projeto,
    os parâmetros são um dicionário; aqui, pares (as opções servem de chave do que já foi calculado)."""

    traco: int = 0
    trecho: str = "janela"
    vista_de_tempo: str | None = None
    traco_y: int = 1
    parametros: tuple[tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        esp._validar_comum(self)
        esp._inteiro_em(self.traco_y, 0, 10_000, "segundo traço")
        for par in self.parametros:
            nome, valor = par
            if not isinstance(nome, str) or not isinstance(valor, bool | int | float | str | None):
                raise esp.OpcoesInvalidas(f"parâmetro inválido: {nome} = {valor!r}")
            if isinstance(valor, float) and not math.isfinite(valor):
                raise esp.OpcoesInvalidas(f"parâmetro inválido: {nome} = {valor!r}")

    def com_o_parametro(self, nome: str, valor: Any) -> OpcoesDaExtensao:
        return self.com(parametros=tuple(sorted({**dict(self.parametros), nome: valor}.items())))

    def para_dict(self) -> dict:
        return {**super().para_dict(), "parametros": dict(self.parametros)}

    @classmethod
    def de_dict(cls, dados) -> OpcoesDaExtensao:
        if isinstance(dados, Mapping) and isinstance(dados.get("parametros"), Mapping):
            dados = {**dados, "parametros": tuple(sorted(dados["parametros"].items()))}
        return super().de_dict(dados)


def e_de_extensao(tipo: str) -> bool:
    return tipo.startswith(api.PREFIXO_DAS_EXTENSOES)


def registrar_a_vista(tipo: str, nome: str = "") -> None:
    """O tipo de vista de uma análise de fora. Sem o ``nome`` (um projeto que a usa, com as extensões desligadas), o do id:
    a vista existe, diz o que falta e não se perde ao salvar."""
    if tipo in tipos_de_vista.IDS and not nome:
        return
    nome = nome or tipo.removeprefix(api.PREFIXO_DAS_EXTENSOES).replace("_", " ").capitalize()
    tipos_de_vista.registrar(
        tipos_de_vista.TipoDeVista(
            tipo,
            nome,
            ICONE,
            "extensoes",
            ".areas.analise.vista_da_extensao:VistaDeExtensao",
            OpcoesDaExtensao,
            desenhista="generico",
        )
    )


def das_extensoes() -> list[api.AnaliseRegistrada]:
    """As análises de fora que estão carregadas."""
    return [a for a in list(api.ANALISES.values()) if a.origem]


def entrada_do_trecho(trecho: esp.TrechoDoTraco, unidade: str) -> api.EntradaDaAnalise:
    """O traço no trecho como a entrada de uma análise da api (a mesma da ``api.entrada_do_canal``)."""
    canal = trecho.captura.canal(trecho.numero)
    cru = trecho.cadeia.vazia
    return api.EntradaDaAnalise(
        api.na_memoria_ou_em_blocos(sinal_do_trecho(trecho)),
        canal.taxa_hz,
        unidade,
        inicio=trecho.inicio,
        ignorar=trecho.ruins_dentro,
        codigos=canal.amostras[trecho.inicio : trecho.fim] if cru else None,
        formato=canal.formato,
        degrau=abs(canal.escala * trecho.ganho) if cru else 0.0,
        cabecalho=trecho.captura.cabecalho,
        perfil=canal.perfil,
        tensao=canal.grandeza == api.GRANDEZA_TENSAO,
        grandeza=canal.grandeza,
    )
