"""Gravar a captura, ou um trecho dela: o HDF5 e o recorte que mantém a conferência das amostras."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from ..cabecalho import CabecalhoArquivo
from ..decimacao import FATOR_MAXIMO, faixa_util_hz, quadros_reduzidos
from ..erros import ErroSHAN
from ..hdf5 import crc32_das_amostras_do_h5, exportar_hdf5, ler_cabecalho_bruto
from ..recorte import Edicao, Reducao, recortar_bin, recortar_hdf5
from ._captura import Captura


def _atributos_do_cabecalho(cab: CabecalhoArquivo) -> dict[str, Any]:
    atributos = dict(cab.para_attrs_hdf5())
    if cab.frequencia_pru_hz is not None:
        atributos["frequencia_pru_hz"] = cab.frequencia_pru_hz
    return atributos


def _atributos_das_amostras(captura: Captura, posicoes: Sequence[int]) -> dict[str, Any]:
    """Os atributos com que um ``.h5`` diz o que são os códigos dos canais de ``posicoes``: a calibração e a origem."""
    ctx, canais = captura.contexto, [captura.canais[i] for i in posicoes]

    def por_canal(valores: Sequence[float]) -> np.ndarray:
        return np.array([valores[i] for i in posicoes], dtype=np.float64)

    return {
        "arquivo_origem": captura.hdf5.arquivo if captura.hdf5 is not None else captura.caminho.name,
        "formato_amostra": captura.formato,
        "canais_ordem": np.array([c.numero for c in canais], dtype=np.uint8),
        "faixa_v_por_canal": por_canal(ctx.faixas),
        "ganho_por_canal": por_canal(ctx.ganhos),
        "offset_v_por_canal": por_canal(ctx.offsets),
        "grandeza_por_canal": np.array([c.grandeza for c in canais], dtype=np.uint8),
        "sonda_id_por_canal": np.array([c.sonda_id for c in canais], dtype="S32"),
        "correcao_sonda_aplicada_por_canal": np.zeros(len(canais), dtype=np.uint8),
    }


def cabecalho_para_hdf5(captura: Captura) -> tuple[dict, bytes] | None:
    """O cabeçalho da captura como o ``--export-hdf5`` o grava: os atributos (os do cabeçalho, a frequência da PRU e
    o arquivo de origem) e os bytes dele (o ``/cabecalho_bruto``). Para quem exporta um trecho da captura noutro
    leiaute (a exportação dos dados da interface). None sem o cabeçalho."""
    cab = captura.cabecalho
    if cab is None:
        return None
    atributos = _atributos_do_cabecalho(cab)
    atributos["arquivo_origem"] = captura.hdf5.arquivo if captura.hdf5 is not None else captura.caminho.name
    if captura.tipo == "h5":
        bruto = ler_cabecalho_bruto(captura.caminho) or b""
    else:
        with open(captura.caminho, "rb") as f:
            bruto = f.read(cab.tamanho_cabecalho)
    return atributos, bruto


def exportar_captura_hdf5(
    captura: Captura,
    destino: Path,
    *,
    versao_codigo: str = "",
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> bool | None:
    """A captura inteira num ``.h5`` (o ``adc_tool --export-hdf5``: as amostras brutas, o cabeçalho byte a byte, a calibração e os
    perfis das sondas), relido e conferido. Um ``.h5`` é copiado; um ``.csv``, recortado de ponta a ponta. Devolve a conferência
    das amostras gravadas contra o CRC do ``ler_adc`` (None sem ele, ou num ``.h5`` de só um trecho). O arquivo sai inteiro, ou
    não sai."""
    destino = Path(destino)
    if destino.exists():
        raise ErroSHAN(f"'{destino}' já existe.", o_que_fazer="Escolha outro nome.", ajuda="recortar")
    parcial = destino.with_name(destino.name + ".parcial")
    metade = (lambda f: progresso(0.6 * f)) if progresso is not None else None
    ctx, cab = captura.contexto, captura.cabecalho
    try:
        if captura.tipo == "bin":
            exportar_hdf5(
                captura.caminho,
                parcial,
                captura.formato,
                ctx.canais,
                cab,
                ctx.faixas,
                ctx.ganhos,
                ctx.offsets,
                False,
                ctx.offset_amostras,
                0,
                None,
                grandeza_por_canal=[c.grandeza for c in captura.canais],
                sonda_id_por_canal=[c.sonda_id for c in captura.canais],
                versao_codigo=versao_codigo or None,
                perfis_por_canal={c.numero: c.perfil for c in captura.canais if c.perfil is not None},
                progresso=metade,
                cancelado=cancelado,
            )
        elif captura.tipo == "h5":
            shutil.copyfile(captura.caminho, parcial)
        else:
            c = captura
            numeros, quadros = tuple(canal.numero for canal in c.canais), c.quadros
            plano = PlanoDoRecorte(
                0, quadros, numeros, c.canais[0].taxa_hz, ".h5", c.amostras.nbytes, c.amostras.nbytes
            )
            recortar_captura(captura, plano, parcial, aplicativo=versao_codigo, progresso=metade, cancelado=cancelado)
        certo = cab.crc32_amostras if cab is not None else None
        if captura.tipo == "h5" and (
            captura.hdf5 is None or cab is None or captura.hdf5.trecho != (0, cab.total_amostras_gravadas)
        ):
            certo = None
        resto = (lambda f: progresso(0.6 + 0.4 * f)) if progresso is not None else None
        confere = None if certo is None else crc32_das_amostras_do_h5(parcial, resto, cancelado) == certo
        parcial.replace(destino)
    finally:
        parcial.unlink(missing_ok=True)
    if progresso is not None:
        progresso(1.0)
    return confere


@dataclass(frozen=True)
class PlanoDoRecorte:
    """O que um recorte vai gravar: os quadros ``[inicio, fim)`` da captura (um quadro, uma amostra de cada canal), só
    com os ``canais`` (os números deles) e uma amostra a cada ``fator``."""

    inicio: int
    fim: int
    canais: tuple[int, ...]
    taxa_hz: float  # a de cada canal, na captura
    extensao: str  # ".bin" (com o cabeçalho) ou ".h5"
    bytes: int
    bytes_da_origem: int
    fator: int = 1

    @property
    def quadros(self) -> int:
        """As amostras de cada canal no arquivo novo."""
        return quadros_reduzidos(self.fim - self.inicio, self.fator)

    @property
    def inicio_s(self) -> float:
        return self.inicio / self.taxa_hz

    @property
    def fim_s(self) -> float:
        return self.fim / self.taxa_hz

    @property
    def duracao_s(self) -> float:
        return (self.fim - self.inicio) / self.taxa_hz

    @property
    def taxa_nova_hz(self) -> float:
        return self.taxa_hz / self.fator

    @property
    def faixa_util_hz(self) -> float:
        """Até onde o espectro de cada canal é o da captura: a metade da taxa, ou a parte plana do filtro antialias."""
        return faixa_util_hz(self.taxa_hz, self.fator) if self.fator > 1 else self.taxa_hz / 2


def planejar_recorte(
    captura: Captura, inicio_s: float, fim_s: float, *, canais: Sequence[int] | None = None, fator: int = 1
) -> PlanoDoRecorte:
    """O recorte de ``captura`` entre dois tempos (s, desde a primeira amostra), na amostra mais perto de cada um e sem
    passar das pontas. ``canais``: os que ficam (os números; todos, sem eles); ``fator``: uma amostra a cada tantas,
    depois do filtro antialias (``decimacao``). Levanta :class:`ErroSHAN` quando não há o que recortar."""
    k, taxa = len(captura.canais), captura.canais[0].taxa_hz
    inicio = max(0, round(min(inicio_s, fim_s) * taxa))
    fim = min(captura.quadros, round(max(inicio_s, fim_s) * taxa))
    ficam = tuple(c.numero for c in captura.canais if canais is None or c.numero in canais)
    if not ficam or (canais is not None and not set(canais) <= set(ficam)):
        raise ErroSHAN("escolha pelo menos um dos canais da captura.")
    if not 1 <= fator <= FATOR_MAXIMO:
        raise ErroSHAN(
            f"a taxa se reduz por um número inteiro de 2 a {FATOR_MAXIMO}.",
            o_que_fazer="Escolha um número dessa faixa.",
            ajuda="recortar",
        )
    if quadros_reduzidos(fim - inicio, fator) < 2:
        raise ErroSHAN(
            "o trecho não tem amostras da captura.",
            o_que_fazer="Escolha um trecho dentro da captura.",
            ajuda="recortar",
        )
    reduz = len(ficam) < k or fator > 1
    if (inicio, fim) == (0, captura.quadros) and not reduz:
        raise ErroSHAN(
            "o trecho é a captura inteira.",
            o_que_fazer="Escolha um trecho menor, menos canais ou uma taxa menor.",
            ajuda="recortar",
        )
    cab = captura.cabecalho
    if reduz and cab is not None and not cab.crc32_valido:
        raise ErroSHAN(
            "o cabeçalho da captura está estragado: o recorte dela vai com todos os canais e a mesma taxa.",
            o_que_fazer="Marque todos os canais e a taxa original, ou copie a captura de novo da placa.",
            ajuda="recortar",
        )
    # O .bin guarda o cabeçalho refeito. Um cabeçalho com o CRC errado vai para o .h5 como está: refazer o CRC esconderia
    # que ele está estragado. Até a v8, o .bin não tem onde dizer que o atraso entre os canais não é mais o da varredura.
    em_bin = captura.tipo == "bin" and cab is not None and cab.crc32_valido and captura.formato == "uint16"
    if reduz and len(ficam) > 1 and cab is not None and cab.versao_cabecalho < 9:
        em_bin = False
    itens = quadros_reduzidos(fim - inicio, fator) * len(ficam) * captura.amostras.dtype.itemsize
    tamanho = itens + (cab.tamanho_cabecalho if em_bin and cab is not None else 0)
    try:
        da_origem = captura.caminho.stat().st_size
    except OSError:
        da_origem = captura.amostras.nbytes
    return PlanoDoRecorte(inicio, fim, ficam, taxa, ".bin" if em_bin else ".h5", tamanho, da_origem, fator)


def _reducao_do_plano(captura: Captura, plano: PlanoDoRecorte) -> tuple[Reducao, dict[str, Any]]:
    """A redução do plano e o que a edição diz dela."""
    numeros = [c.numero for c in captura.canais]
    posicoes = tuple(numeros.index(n) for n in plano.canais)
    cab, k = captura.cabecalho, len(numeros)
    atrasos = cab.atraso_de_amostragem_por_canal_s if cab is not None else ()
    if len(atrasos) != k:
        atrasos = tuple(i / (plano.taxa_hz * k) for i in range(k))
    ficam = tuple(atrasos[i] - atrasos[posicoes[0]] for i in posicoes)
    reducao = Reducao(posicoes, k, plano.fator, ficam)
    detalhes: dict[str, Any] = {}
    if len(posicoes) < k:
        detalhes["canais"] = list(plano.canais)
    if plano.fator > 1:
        detalhes |= {"fator": plano.fator, "faixa_util_hz": plano.faixa_util_hz}
    da_varredura = (i / (plano.taxa_nova_hz * len(posicoes)) for i in range(len(posicoes)))
    if any(abs(a - b) > 1e-12 for a, b in zip(ficam, da_varredura, strict=True)):
        detalhes["atrasos_s"] = [round(a, 12) for a in ficam]
    return reducao, detalhes


def recortar_captura(
    captura: Captura,
    plano: PlanoDoRecorte,
    destino: Path,
    *,
    aplicativo: str = "",
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Grava o recorte de ``plano`` em ``destino``, com a origem escrita no arquivo (``recorte.py``). Com a mesma taxa, os
    códigos do ADC são copiados bit a bit. A captura só é lida. O arquivo sai inteiro e conferido, ou não sai: levanta
    :class:`ErroSHAN`, ou :class:`Cancelado` se ``cancelado()`` interrompeu."""
    destino, cab = Path(destino), captura.cabecalho
    if destino.exists() and destino.samefile(captura.caminho):
        raise ErroSHAN(
            f"'{destino.name}' é a própria captura: o recorte vai num arquivo novo.",
            o_que_fazer="Escolha outro nome.",
            ajuda="recortar",
        )
    reducao, detalhes = _reducao_do_plano(captura, plano)
    edicao = Edicao(
        operacao="recorte",
        origem=captura.caminho.name,
        inicio=plano.inicio,
        fim=plano.fim,
        inicio_s=plano.inicio_s,
        fim_s=plano.fim_s,
        crc32_amostras=captura.crc32_amostras,
        id_captura=cab.id_captura if cab is not None else "",
        crc32_cabecalho=cab.header_crc32 if cab is not None else None,
        em=datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
        aplicativo=aplicativo,
        detalhes=detalhes,
    )
    if plano.extensao == ".bin":
        assert cab is not None  # o planejar_recorte só diz .bin com ele
        return recortar_bin(
            captura.caminho,
            cab,
            captura.amostras,
            destino,
            edicao,
            taxa_hz=plano.taxa_hz,
            reducao=reducao,
            progresso=progresso,
            cancelado=cancelado,
        )
    com_cabecalho = cabecalho_para_hdf5(captura)
    k = reducao.canais
    base = captura.hdf5.trecho[0] if captura.hdf5 is not None else 0
    quadros_de_antes = (base + plano.inicio * k, base + plano.fim * k)
    if not reducao.nenhuma:  # o cabeçalho refeito já começa no trecho, e as amostras de antes tinham outra conta
        quadros_de_antes = (0, plano.quadros * len(plano.canais))
    atributos: dict[str, Any] = {
        **(com_cabecalho[0] if com_cabecalho is not None else {}),
        **_atributos_das_amostras(captura, reducao.posicoes),
        "trecho_inicio_amostra_bruta": quadros_de_antes[0],
        "trecho_fim_amostra_bruta": quadros_de_antes[1],
    }
    if com_cabecalho is None:
        atributos["taxa_total_hz"] = plano.taxa_nova_hz * len(plano.canais)
    return recortar_hdf5(
        captura.amostras,
        destino,
        edicao,
        atributos,
        reducao=reducao,
        cabecalho=cab,
        taxa_hz=plano.taxa_hz,
        base=base // k,
        edicoes_antes=captura.edicoes,
        cabecalho_bruto=com_cabecalho[1] if com_cabecalho is not None else None,
        copiar_de=captura.caminho if captura.tipo == "h5" else None,
        progresso=progresso,
        cancelado=cancelado,
    )
