"""A captura em palavras e em dados: o resumo do cabeçalho, o instante da primeira amostra e o dicionário dele."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import fields
from datetime import UTC, datetime, timedelta

import numpy as np

from ..cabecalho import descrever_edicoes
from ._captura import Captura


def _talvez(valor, formato: str = "{}") -> str | None:
    return None if valor is None or valor == "" else formato.format(valor)


def _o_mesmo(texto: str) -> str:
    return texto


def instante_da_primeira_amostra(captura: Captura) -> datetime | None:
    """A hora (UTC) da primeira amostra, pelo relógio da placa: o início do cabeçalho mais, num ``.h5`` de um trecho, o
    começo dele. ``None`` sem o cabeçalho, ou com a hora zerada."""
    cab = captura.cabecalho
    if cab is None or not cab.timestamp_unix:
        return None
    taxa = cab.frequencia_pru_hz or cab.frequencia_hz
    depois = captura.hdf5.trecho[0] / taxa if captura.hdf5 is not None and taxa else 0.0
    try:
        return datetime.fromtimestamp(cab.timestamp_unix, tz=UTC) + timedelta(
            seconds=depois, microseconds=(cab.timestamp_ns or 0) / 1000
        )
    except (OverflowError, OSError, ValueError):
        return None


def _inicio_do_trecho(captura: Captura, data: Callable[[str], str] | None) -> str | None:
    """A hora da primeira amostra de um ``.h5`` que não começa no começo da captura (o cabeçalho dele é o do ``.bin``)."""
    if captura.hdf5 is None or captura.hdf5.trecho[0] <= 0:
        return None
    quando = instante_da_primeira_amostra(captura)
    return None if quando is None else quando.isoformat() if data is None else data(quando.isoformat())


def descrever_cabecalho(
    captura: Captura,
    numero: Callable[[float, str], str] = format,
    data: Callable[[str], str] | None = None,
    traduzir: Callable[[str], str] = _o_mesmo,
) -> list[tuple[str, list[tuple[str, str]]]]:
    """O cabeçalho em seções de ``(rótulo, valor)`` para mostrar (o inspetor da interface): a captura, os canais, a
    integridade, a BeagleBone e a PRU. Só o que o cabeçalho traz: um campo de uma versão anterior fica de fora, em
    vez de aparecer como "?". Sem o cabeçalho, o que se sabe: o arquivo, a taxa e os canais informados ao abrir; num
    ``.h5``, também de onde ele veio. ``numero(valor, especificacao)`` escreve cada número (``".3f"``, ``"g"``,
    ``"d"``): o padrão é o ``format`` do Python; a interface passa o dela (o separador decimal, o de milhar).
    ``data(iso)`` escreve o início da captura (o padrão é o ISO 8601 em UTC; a interface passa a hora local).
    ``traduzir(texto)`` traduz as frases dos valores (o padrão: nenhuma); os rótulos ficam em português, e quem mostra
    os traduz."""
    cab = captura.cabecalho
    try:
        tamanho_bytes = captura.caminho.stat().st_size
        mega = tamanho_bytes >= 1e6
        tamanho = f"{numero(tamanho_bytes / 1e6, '.1f')} MB" if mega else f"{numero(tamanho_bytes / 1e3, '.0f')} kB"
    except OSError:  # o arquivo apagado, movido ou num pendrive tirado depois de aberto
        tamanho = "—"
    captura_secao = [("Arquivo", captura.caminho.name), ("Tamanho", tamanho)]
    if captura.tipo != "bin":
        captura_secao.append(
            (
                "Tipo",
                {"bin": ".bin", "csv": traduzir(".csv do adc_tool"), "h5": traduzir(".h5 do adc_tool --export-hdf5")}[
                    captura.tipo
                ],
            )
        )
    if captura.hdf5 is not None and captura.hdf5.importado_de:
        from .. import sinteticos

        sintetico = captura.hdf5.importado_de.startswith(sinteticos.ORIGEM)  # a receita inteira vem depois do nome
        captura_secao += [("Importado de", sinteticos.ORIGEM if sintetico else captura.hdf5.importado_de)]
    elif captura.hdf5 is not None:
        inicio, fim = captura.hdf5.trecho
        captura_secao += [
            ("Exportado de", _talvez(captura.hdf5.arquivo)),
            ("Trecho exportado", traduzir("amostras brutas {} a {}").format(numero(inicio, "d"), numero(fim, "d"))),
            ("Exportado por", _talvez(captura.hdf5.versao_codigo)),
        ]
    captura_secao += [("Edição", frase) for frase in descrever_edicoes(captura.edicoes, traduzir)]
    canais = []
    for c in captura.canais:
        sonda = traduzir(", sonda {}").format(c.sonda_id) if c.sonda_id else ""
        suposta = "" if c.faixa_confiavel else traduzir(" (suposta)")
        canais.append(
            (
                f"Canal {c.numero}",
                traduzir("{}, faixa {} V{}, ganho {}{}").format(
                    traduzir(c.nome_grandeza), numero(c.faixa_v, "g"), suposta, numero(c.ganho, "g"), sonda
                ),
            )
        )
    if cab is None:
        parametros = captura.parametros
        captura_secao += [
            ("Cabeçalho", traduzir("nenhum: a taxa e os canais foram informados ao abrir")),
            ("Taxa total", f"{numero(parametros.taxa_total_hz, 'g')} Hz" if parametros else None),
            ("Amostras", numero(len(captura.amostras), "d")),
        ]
        secoes = [("Captura", captura_secao), ("Canais", canais)]
        return [(titulo, [(r, v) for r, v in linhas if v is not None]) for titulo, linhas in secoes]
    duracao = cab.duracao_real_segundos
    origem = traduzir(" (do .bin de origem)") if captura.tipo != "bin" else ""
    captura_secao += [
        (
            "Cabeçalho",
            f"v{cab.versao_cabecalho}{origem}"
            + ("" if cab.crc32_valido else traduzir(" (CRC do cabeçalho NÃO confere)")),
        ),
        ("Início (relógio da placa)", cab.timestamp_iso_utc if data is None else data(cab.timestamp_iso_utc)),
        ("Início do trecho", _inicio_do_trecho(captura, data)),
        ("Duração", None if duracao is None else f"{numero(duracao, '.3f')} s"),
        ("Taxa total", f"{numero(int(cab.frequencia_hz), 'd')} Hz"),
        ("Taxa medida", None if cab.taxa_medida_hz is None else f"{numero(cab.taxa_medida_hz, '.2f')} Hz"),
        ("Amostras", numero(int(cab.total_amostras_gravadas), "d")),
        ("Título", _talvez(cab.titulo)),
        ("Descrição", _talvez(cab.descricao)),
        ("Identificador", _talvez(cab.id_captura)),
        ("Máquina", _talvez(cab.hostname)),
        ("Comando", _talvez(cab.linha_de_comando, "ler_adc {}")),
    ]
    canais += [(f"Sinal {i + 1}", linha) for i, linha in enumerate(cab.descrever_sinal_por_canal(traduzir))]
    integridade = [("Problema", texto) for texto in cab.descrever_problemas(traduzir)]
    integridade += [
        ("Grade", cab.descrever_grade(traduzir)),
        ("SPI", cab.descrever_spi(traduzir)),
        ("CRC das amostras", _talvez(cab.crc32_amostras, traduzir("0x{:08X} (gravado)"))),
        ("Pior bloco", None if cab.pior_bloco_ms is None else f"{numero(cab.pior_bloco_ms, 'g')} ms"),
    ]
    placa = [("Firmware", _talvez(cab.versao_firmware))]
    placa += [(f"Sistema {i + 1}", linha) for i, linha in enumerate(cab.descrever_sistema(traduzir))]
    secoes = [("Captura", captura_secao), ("Canais", canais), ("Integridade", integridade), ("BeagleBone", placa)]
    return [(titulo, [(r, v) for r, v in linhas if v is not None]) for titulo, linhas in secoes]


def cabecalho_em_dict(captura: Captura) -> dict:
    """O cabeçalho inteiro, campo a campo, num dicionário que vai direto para o ``json.dumps`` (copiar o cabeçalho,
    guardá-lo junto de um resultado): o arquivo e o tipo dele, cada campo do ``CabecalhoArquivo`` (``None`` onde a
    versão do arquivo não grava), as tuplas como listas, e os derivados que a CLI mostra (o início em ISO 8601, a taxa
    da PRU, a duração real). Os números saem como estão no cabeçalho, sem arredondar. Sem o cabeçalho, os
    ``parametros`` informados ao abrir; num ``.h5``, também de onde ele veio (``hdf5``)."""
    cab = captura.cabecalho
    dados: dict = {"arquivo": captura.caminho.name, "tipo": captura.tipo, "formato_amostras": captura.formato}
    if captura.edicoes:
        dados["edicoes"] = list(captura.edicoes)
    if captura.hdf5 is not None:
        dados["hdf5"] = {
            "arquivo_origem": captura.hdf5.arquivo,
            "trecho": list(captura.hdf5.trecho),
            "versao_codigo": captura.hdf5.versao_codigo,
        }
    if captura.parametros is not None:
        dados["parametros"] = {
            "taxa_total_hz": captura.parametros.taxa_total_hz,
            "canais": list(captura.parametros.canais),
        }
    if cab is None:
        return dados
    for campo in fields(cab):
        if campo.name != "edicoes_json":  # as edições vão lidas, e não como texto
            dados[campo.name] = _para_json(getattr(cab, campo.name))
    dados["timestamp_iso_utc"] = cab.timestamp_iso_utc
    dados["frequencia_pru_hz"] = _para_json(cab.frequencia_pru_hz)
    dados["duracao_real_segundos"] = _para_json(cab.duracao_real_segundos)
    return dados


def _para_json(valor):
    """Um valor do cabeçalho no que o JSON aceita: as tuplas viram listas, os escalares do numpy viram os do Python,
    os bytes viram hexadecimal e um número não finito vira ``None`` (o JSON não tem NaN)."""
    if isinstance(valor, (tuple, list)):
        return [_para_json(v) for v in valor]
    if isinstance(valor, np.generic):
        valor = valor.item()
    if isinstance(valor, bytes):
        return valor.hex()
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    return valor
