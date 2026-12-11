"""Corrigir o que a captura declara (a sonda, o ganho, a faixa, os textos) numa cópia, sem tocar nas amostras."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from .. import formato_shan as shan
from ..cabecalho import CabecalhoArquivo, interpretar_cabecalho, refazer_cabecalho
from ..constantes import NOMES_GRANDEZA
from ..erros import ErroSHAN
from ..recorte import Edicao, Reducao, copiar_bin_com_outros_dados, recortar_hdf5
from ._captura import Captura
from ._recorte import _atributos_das_amostras, _atributos_do_cabecalho, cabecalho_para_hdf5


@dataclass(frozen=True)
class CorrecaoDoCanal:
    """O que corrigir num canal (``None``: fica como está). ``ganho``: as unidades físicas por volt no pino; 0 volta ao
    não declarado, com os valores em volts."""

    grandeza: int | None = None  # constantes.GRANDEZA_*
    sonda_id: str | None = None
    ganho: float | None = None


@dataclass(frozen=True)
class Correcoes:
    titulo: str | None = None
    descricao: str | None = None
    canais: Mapping[int, CorrecaoDoCanal] = field(default_factory=dict)  # pelo número do canal


def o_que_se_corrige(captura: Captura) -> frozenset[str]:
    """Os campos que a captura tem onde guardar: ``titulo`` e ``descricao`` (o cabeçalho), ``sonda`` (desde a v2),
    ``grandeza`` e ``ganho``. Vazio quando o cabeçalho está estragado: corrigi-lo esconderia isso."""
    cab = captura.cabecalho
    if cab is None:
        return frozenset({"grandeza", "ganho"})
    if not cab.crc32_valido:
        return frozenset()
    sempre = {"titulo", "descricao", "grandeza", "ganho"}
    return frozenset(sempre | ({"sonda"} if cab.versao_cabecalho >= 2 else set()))


def _texto_do_campo(texto: str, campo: str, versao: int) -> bytes:
    tamanho = next(shan.tamanho([c]) for c in shan.leiaute(versao) if c.nome == campo)
    if len(texto.encode()) >= tamanho:
        raise ErroSHAN(
            f"o texto não cabe: {len(texto.encode())} bytes, de {tamanho - 1} possíveis nesta captura.",
            o_que_fazer="Encurte o título ou a descrição até caber.",
            ajuda="corrigir",
        )
    return texto.encode()


@dataclass(frozen=True)
class _DadosDoCanal:
    grandeza: int
    sonda_id: str
    ganho: float  # 0: não declarado

    def corrigido(self, correcao: CorrecaoDoCanal) -> _DadosDoCanal:
        novo = replace(self, **{n: v for n, v in vars(correcao).items() if v is not None})
        if novo.grandeza not in NOMES_GRANDEZA:
            raise ErroSHAN(
                f"grandeza desconhecida: {novo.grandeza}.",
                o_que_fazer="Use tensão, corrente ou temperatura.",
                ajuda="corrigir",
            )
        if not novo.sonda_id.isascii() or len(novo.sonda_id) > 31:
            raise ErroSHAN(
                f"o nome da sonda tem até 31 letras sem acento: {novo.sonda_id!r}.",
                o_que_fazer="Encurte o nome e tire os acentos.",
                ajuda="corrigir",
            )
        if not math.isfinite(novo.ganho):
            raise ErroSHAN(
                "o ganho de um canal é um número.", o_que_fazer="Escreva um número, como 19,357.", ajuda="corrigir"
            )
        return novo

    def o_que_mudou(self, novo: _DadosDoCanal) -> dict[str, Any]:
        """Os valores de antes dos campos que mudaram."""
        return {nome: valor for nome, valor in vars(self).items() if valor != getattr(novo, nome)}


@dataclass(frozen=True)
class _CamposCorrigidos:
    """As correções nos campos do cabeçalho e, por canal, nos do contexto; ``antes``: o que eles diziam."""

    fixa: dict[str, Any]
    canais: list[_DadosDoCanal]
    antes: dict[str, Any]

    def mudou(self, campo: str) -> bool:
        return any(campo in dele for dele in self.antes.get("canais", {}).values())


def _textos_corrigidos(cab: CabecalhoArquivo | None, correcoes: Correcoes) -> tuple[dict[str, Any], dict[str, Any]]:
    """O título e a descrição que mudam: ``(os campos novos, os valores de antes)``."""
    fixa, antes = {}, {}
    for nome in ("titulo", "descricao"):
        novo = getattr(correcoes, nome)
        atual = getattr(cab, nome) if cab is not None else ""
        if novo is None or novo == atual:
            continue
        if cab is None:
            raise ErroSHAN(
                "a captura não tem um cabeçalho com o título e a descrição.",
                o_que_fazer="Anote no caderno, ou no título da figura.",
                ajuda="corrigir",
            )
        fixa[nome], antes[nome] = _texto_do_campo(novo, nome, cab.versao_cabecalho), atual
    return fixa, antes


def _aplicar_as_correcoes(captura: Captura, correcoes: Correcoes) -> _CamposCorrigidos:
    cab = captura.cabecalho
    fixa, antes = _textos_corrigidos(cab, correcoes)
    de = [_DadosDoCanal(c.grandeza, c.sonda_id, c.ganho if c.ganho_declarado else 0.0) for c in captura.canais]
    para = [
        d.corrigido(correcoes.canais.get(c.numero, CorrecaoDoCanal())) for d, c in zip(de, captura.canais, strict=True)
    ]
    mudancas = {
        str(c.numero): mudou for c, d, p in zip(captura.canais, de, para, strict=True) if (mudou := d.o_que_mudou(p))
    }
    if mudancas:
        antes["canais"] = mudancas
    campos = _CamposCorrigidos(fixa, para, antes)
    if campos.mudou("sonda_id") and "sonda" not in o_que_se_corrige(captura):
        raise ErroSHAN(
            "a captura não tem onde guardar a sonda.",
            o_que_fazer="Escolha o perfil na correção de sonda do traço: ele vale só no projeto.",
            ajuda="corrigir",
        )
    if cab is not None and cab.versao_cabecalho >= 2 and cab.num_canais == len(para):
        fixa["grandeza_por_canal"] = [*(p.grandeza for p in para), *[0xFF] * (shan.N - len(para))]
        fixa["sonda_id_por_canal"] = [p.sonda_id.encode() for p in para]
    return campos


def o_que_muda(captura: Captura, correcoes: Correcoes) -> bool:
    """Se as ``correcoes`` mudam alguma coisa. Levanta :class:`ErroSHAN` com uma que a captura não pode guardar."""
    return bool(_aplicar_as_correcoes(captura, correcoes).antes)


def corrigir_captura(
    captura: Captura,
    correcoes: Correcoes,
    destino: Path,
    *,
    aplicativo: str = "",
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Uma cópia de ``captura`` com os dados sobre ela corrigidos, e os de antes guardados na edição (DAD-02). As amostras
    são as mesmas, e a captura só é lida. ``destino`` sem a extensão certa a recebe: o ``.bin`` continua ``.bin`` se tem
    onde guardar a correção (o ganho, só desde a v9), e o resto sai em ``.h5``. Devolve o arquivo gravado."""
    if not o_que_se_corrige(captura):
        raise ErroSHAN(
            "o cabeçalho da captura está estragado: corrigir os dados dela esconderia isso.",
            o_que_fazer="Copie a captura de novo da placa, ou abra-a como um arquivo sem cabeçalho.",
            ajuda="corrigir",
        )
    campos, cab = _aplicar_as_correcoes(captura, correcoes), captura.cabecalho
    if not campos.antes:
        raise ErroSHAN("nada mudou.", o_que_fazer="Mude algum campo antes de gravar a cópia.", ajuda="corrigir")
    ganhos = [c.ganho for c in campos.canais]
    v9 = cab is not None and cab.versao_cabecalho >= 9
    desde = 9 if campos.mudou("ganho") else 2 if "canais" in campos.antes else 1  # a versão que guarda a correção
    em_bin = captura.tipo == "bin" and captura.formato == "uint16" and cab is not None and cab.versao_cabecalho >= desde
    destino = Path(destino).with_suffix(".bin" if em_bin else ".h5")
    if destino.exists() and destino.samefile(captura.caminho):
        raise ErroSHAN(
            f"'{destino.name}' é a própria captura: a cópia corrigida vai num arquivo novo.",
            o_que_fazer="Escolha outro nome.",
            ajuda="corrigir",
        )
    quadros, taxa = captura.quadros, captura.canais[0].taxa_hz
    edicao = Edicao(
        operacao="correcao",
        origem=captura.caminho.name,
        inicio=0,
        fim=quadros,
        inicio_s=0.0,
        fim_s=quadros / taxa,
        crc32_amostras=captura.crc32_amostras,
        id_captura=cab.id_captura if cab is not None else "",
        crc32_cabecalho=cab.header_crc32 if cab is not None else None,
        em=datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
        aplicativo=aplicativo,
        detalhes={"antes": campos.antes},
    )
    if em_bin:
        assert cab is not None
        extensao = {"ganho_por_canal": ganhos} if v9 else {}
        return copiar_bin_com_outros_dados(
            captura.caminho,
            cab,
            captura.amostras,
            destino,
            edicao,
            campos.fixa,
            extensao,
            progresso=progresso,
            cancelado=cancelado,
        )
    com_cabecalho = cabecalho_para_hdf5(captura)
    bruto = refazer_cabecalho(com_cabecalho[1], fixa=campos.fixa) if com_cabecalho is not None else None
    if bruto is not None and v9:
        bruto = refazer_cabecalho(bruto, extensao={"ganho_por_canal": ganhos})
    novo_cab = interpretar_cabecalho(bruto, destino) if bruto is not None else None
    k = len(captura.canais)
    trecho = captura.hdf5.trecho if captura.hdf5 is not None else (0, quadros * k)
    atributos: dict[str, Any] = {
        **(_atributos_do_cabecalho(novo_cab) if novo_cab is not None else {"taxa_total_hz": taxa * k}),
        **_atributos_das_amostras(captura, range(k)),
        "trecho_inicio_amostra_bruta": trecho[0],
        "trecho_fim_amostra_bruta": trecho[1],
        "ganho_por_canal": np.array([g or 1.0 for g in ganhos], dtype=np.float64),
        "grandeza_por_canal": np.array([c.grandeza for c in campos.canais], dtype=np.uint8),
        "sonda_id_por_canal": np.array([c.sonda_id for c in campos.canais], dtype="S32"),
    }
    return recortar_hdf5(
        captura.amostras,
        destino,
        edicao,
        atributos,
        reducao=Reducao(tuple(range(k)), k),
        edicoes_antes=captura.edicoes,
        cabecalho_bruto=bruto,
        copiar_de=captura.caminho if captura.tipo == "h5" else None,
        progresso=progresso,
        cancelado=cancelado,
    )
