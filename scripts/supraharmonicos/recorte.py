"""O recorte de uma captura (DAD-01 do docs/master-plan.md): os quadros ``[início, fim)`` num arquivo novo, com os
códigos do ADC copiados bit a bit. O arquivo de origem só é lido.

* **Um ``.bin`` com o cabeçalho** (v1 a v9) vira outro ``.bin`` da mesma versão (:func:`recortar_bin`). Muda só o que
  depende do trecho: o instante do início e do fim, o número de amostras, a medida do sinal de cada canal e os dois CRC.
  Os blocos viram um só, porque o corte não cai numa troca de buffer; o tamanho dos originais fica na edição. O resto é o
  da captura inteira, os contadores da PRU também.
* **O que não tem onde guardar a origem** (o ``.bin`` legado, o ``.csv``) e o que já é um ``.h5`` viram um ``.h5`` no
  leiaute do ``--export-hdf5`` (:func:`recortar_hdf5`), com a calibração e o cabeçalho de origem. Um ``.bin`` com o CRC do
  cabeçalho errado também: refazer o CRC esconderia que ele está estragado.

**A edição** diz o que foi feito: a operação, o arquivo de origem, o CRC das amostras dele e o intervalo. Na v9, vai num
espaço da reserva do cabeçalho (``formato_shan.EDICAO_V9``); até a v8, onde não há espaço, vai em texto no fim da
descrição; no ``.h5``, no atributo ``edicoes``. O recorte de um recorte guarda as duas.

A memória não depende do tamanho: tudo anda em blocos, e o arquivo sai inteiro ou não sai (um ``.parcial`` renomeado no
fim, depois de relido e conferido).

Depende de: ``cabecalho``, ``constantes``, ``erros``, ``formato_shan``, ``hdf5``."""

from __future__ import annotations

import hashlib
import json
import math
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from . import formato_shan as shan
from .cabecalho import CabecalhoArquivo, interpretar_cabecalho, refazer_cabecalho
from .erros import ErroSHAN, conferir_cancelamento
from .hdf5 import escrever_codigos_hdf5

BLOCO_DO_RECORTE = 1 << 22
"""Os códigos de cada pedaço lido e gravado (8 MB)."""


@dataclass(frozen=True)
class Edicao:
    """O que foi feito para o arquivo sair de outro. ``inicio`` e ``fim`` são quadros (um código de cada canal) do
    arquivo de origem."""

    operacao: str
    origem: str
    inicio: int
    fim: int
    inicio_s: float
    fim_s: float
    crc32_amostras: int | None = None  # o das amostras da origem (v9)
    id_captura: str = ""
    crc32_cabecalho: int | None = None
    em: str = ""  # quando (ISO 8601)
    aplicativo: str = ""
    detalhes: Mapping[str, Any] = field(default_factory=dict)

    def para_dict(self) -> dict[str, Any]:
        d = {
            "operacao": self.operacao,
            "origem": self.origem,
            "inicio": self.inicio,
            "fim": self.fim,
            "inicio_s": self.inicio_s,
            "fim_s": self.fim_s,
            "crc32_amostras": self.crc32_amostras,
            "id_captura": self.id_captura,
            "crc32_cabecalho": self.crc32_cabecalho,
            "em": self.em,
            "aplicativo": self.aplicativo,
            **self.detalhes,
        }
        return {nome: valor for nome, valor in d.items() if valor not in (None, "")}

    @property
    def em_poucas_palavras(self) -> str:
        """Para a descrição de um cabeçalho sem espaço próprio (até a v8)."""
        return f"[{self.operacao} de {self.inicio_s:.6g} a {self.fim_s:.6g} s de {self.origem}]"


def juntar_edicoes(antes: Sequence[Mapping[str, Any]], nova: Edicao, limite: int | None = None) -> str:
    """As edições de ``antes`` e a ``nova``, em JSON. Com ``limite`` (bytes), as mais antigas saem até caber, menos a
    primeira, que aponta para a captura original."""
    lista = [dict(e) for e in antes] + [nova.para_dict()]

    def texto() -> str:
        return json.dumps(lista, ensure_ascii=False, separators=(",", ":"))

    while limite is not None and len(texto().encode()) > limite and len(lista) > 2:
        del lista[1]
    if limite is not None and len(texto().encode()) > limite:
        lista = [{"operacao": nova.operacao, "inicio": nova.inicio, "fim": nova.fim}]
    return texto()


@dataclass(frozen=True)
class _Medida:
    """O que o ``ler_adc`` mede de cada canal, refeito no trecho. As somas são exatas (inteiros do Python)."""

    crc: int
    minimos: list[int]
    maximos: list[int]
    saturadas: list[int]
    medias: list[float]
    desvios: list[float]


class _Medidor:
    def __init__(self, canais: int):
        self.canais, self.n, self.crc = canais, 0, 0
        self.minimos, self.maximos = [65535] * canais, [0] * canais
        self.saturadas, self.somas, self.quadrados = [0] * canais, [0] * canais, [0] * canais

    def por(self, codigos: np.ndarray) -> None:
        """Mais um bloco de quadros inteiros (``uint16``, intercalados)."""
        self.crc = zlib.crc32(codigos.tobytes(), self.crc)
        self.n += len(codigos) // self.canais
        for i in range(self.canais):
            c = codigos[i :: self.canais]
            self.minimos[i] = min(self.minimos[i], int(c.min()))
            self.maximos[i] = max(self.maximos[i], int(c.max()))
            self.saturadas[i] += int(np.count_nonzero((c == 0) | (c == 65535)))
            inteiros = c.astype(np.int64)
            self.somas[i] += int(inteiros.sum())
            self.quadrados[i] += int(np.dot(inteiros, inteiros))

    def medida(self) -> _Medida:
        n = self.n
        variancias = [(n * q - s * s) / (n * n) for s, q in zip(self.somas, self.quadrados, strict=True)]
        return _Medida(
            self.crc,
            self.minimos,
            self.maximos,
            self.saturadas,
            [s / n for s in self.somas],
            [math.sqrt(max(0.0, v)) for v in variancias],
        )


def recortar_bin(
    origem: Path,
    cabecalho: CabecalhoArquivo,
    amostras: np.ndarray,
    destino: Path,
    edicao: Edicao,
    *,
    taxa_hz: float,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Os quadros ``[edicao.inicio, edicao.fim)`` de ``amostras`` (os códigos intercalados de ``origem``) em
    ``destino``, com o ``cabecalho`` refeito para o trecho. ``taxa_hz`` é a de cada canal. Levanta
    :class:`~supraharmonicos.erros.ErroSHAN` se o arquivo relido não traz os códigos copiados."""
    k = cabecalho.num_canais
    with open(origem, "rb") as f:
        bruto = f.read(cabecalho.tamanho_cabecalho)
    destino = Path(destino)
    parcial = destino.with_name(destino.name + ".parcial")
    medidor = _Medidor(k)
    try:
        with open(parcial, "wb") as saida:
            saida.write(bruto)  # o lugar do cabeçalho; o certo sai no fim, com o CRC e a medida do sinal
            for bloco in _blocos(amostras, k, edicao, progresso, cancelado, parte=0.8):
                codigos = bloco.astype("<u2", copy=False)
                medidor.por(codigos)
                saida.write(codigos.tobytes())
            saida.seek(0)
            saida.write(_cabecalho_do_trecho(bruto, cabecalho, edicao, medidor.medida(), taxa_hz))
        _conferir(parcial, medidor.crc, progresso, cancelado)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    parcial.replace(destino)
    if progresso is not None:
        progresso(1.0)
    return destino


def recortar_hdf5(
    amostras: np.ndarray,
    canais: int,
    destino: Path,
    edicao: Edicao,
    atributos: Mapping[str, Any],
    *,
    edicoes_antes: Sequence[Mapping[str, Any]] = (),
    cabecalho_bruto: bytes | None = None,
    copiar_de: Path | None = None,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Os quadros ``[edicao.inicio, edicao.fim)`` num ``.h5`` no leiaute do ``--export-hdf5``. ``atributos``: a
    calibração e a origem (os do :func:`~supraharmonicos.hdf5.exportar_hdf5`). ``copiar_de``: o ``.h5`` de origem, de
    onde vêm os outros atributos e os perfis de sonda."""
    destino = Path(destino)
    parcial = destino.with_name(destino.name + ".parcial")
    try:
        escrever_codigos_hdf5(
            parcial,
            _blocos(amostras, canais, edicao, progresso, cancelado, parte=1.0),
            edicao.fim - edicao.inicio,
            canais,
            amostras.dtype,
            {**atributos, "edicoes": juntar_edicoes(edicoes_antes, edicao)},
            cabecalho_bruto=cabecalho_bruto,
            copiar_de=copiar_de,
        )
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    parcial.replace(destino)
    if progresso is not None:
        progresso(1.0)
    return destino


def _blocos(amostras: np.ndarray, canais: int, edicao: Edicao, progresso, cancelado, parte: float):
    """Os códigos do trecho, em pedaços de quadros inteiros. ``parte``: a fração do trabalho que esta passada é."""
    a, b = edicao.inicio * canais, edicao.fim * canais
    passo = max(1, BLOCO_DO_RECORTE // canais) * canais
    for i in range(a, b, passo):
        conferir_cancelamento(cancelado)
        j = min(b, i + passo)
        yield np.asarray(amostras[i:j])
        if progresso is not None:
            progresso(parte * (j - a) / (b - a))


def _conferir(caminho: Path, crc: int, progresso, cancelado) -> None:
    """Relê o arquivo gravado: o cabeçalho com o CRC dele, e os códigos com o ``crc`` dos que foram copiados."""
    with open(caminho, "rb") as f:
        cab = interpretar_cabecalho(f.read(shan.TAMANHO_DA_V9), caminho)
        if cab is None or not cab.crc32_valido:
            raise ErroSHAN(f"'{caminho.name}': o cabeçalho relido não confere; o disco falhou na gravação?")
        f.seek(cab.tamanho_cabecalho)
        total = cab.total_amostras_gravadas * 2
        lido, relido = 0, 0
        while pedaco := f.read(2 * BLOCO_DO_RECORTE):
            conferir_cancelamento(cancelado)
            relido = zlib.crc32(pedaco, relido)
            lido += len(pedaco)
            if progresso is not None:
                progresso(0.8 + 0.19 * lido / max(1, total))
    if lido != total or relido != crc:
        raise ErroSHAN(f"'{caminho.name}': os códigos relidos não são os copiados; o disco falhou na gravação?")


def _cabecalho_do_trecho(bruto: bytes, cab: CabecalhoArquivo, edicao: Edicao, medida: _Medida, taxa_hz: float) -> bytes:
    """O cabeçalho de ``bruto`` para só o trecho da ``edicao``."""
    quadros = edicao.fim - edicao.inicio
    total = quadros * cab.num_canais
    inicio_ns = cab.timestamp_unix * 10**9 + (cab.timestamp_ns or 0) + round(edicao.inicio / taxa_hz * 1e9)
    fixa: dict[str, Any] = {
        "timestamp_unix": inicio_ns // 10**9,
        "total_amostras_gravadas": total,
        "duracao_pedida_segundos": 0.0,  # ninguém pediu esta duração ao ler_adc
    }
    if total < 1 << 32:  # o campo tem 32 bits; acima (3 h a 400 kS/s), os blocos ficam como estavam
        fixa |= {"samples_per_buffer": total, "blocos_gravados": 1}
    if cab.versao_cabecalho >= 8:
        fixa["timestamp_ns"] = inicio_ns % 10**9
    if cab.versao_cabecalho < 9:
        tamanho = 272 if cab.versao_cabecalho >= 8 else 256
        fixa["descricao"] = _descricao_com(cab.descricao, edicao.em_poucas_palavras, tamanho)
        return refazer_cabecalho(bruto, fixa=fixa)
    fim_ns = inicio_ns + round(quadros / taxa_hz * 1e9)
    extensao = {
        "crc32_amostras": medida.crc,
        "timestamp_fim_unix": fim_ns // 10**9,
        "timestamp_fim_ns": fim_ns % 10**9,
        "duracao_monotonica_s": quadros / taxa_hz,
        "id_captura": _identificador(cab, edicao),
        "codigo_minimo": medida.minimos,
        "codigo_maximo": medida.maximos,
        "amostras_saturadas": medida.saturadas,
        "media_codigos": medida.medias,
        "desvio_codigos": medida.desvios,
    }
    texto = juntar_edicoes(cab.edicoes, edicao, shan.TAMANHO_DA_EDICAO - 1)
    return refazer_cabecalho(bruto, fixa=fixa, extensao=extensao, edicao={"edicoes": texto.encode()})


def _identificador(cab: CabecalhoArquivo, edicao: Edicao) -> bytes:
    """Os 16 bytes do identificador do recorte: outros, e sempre os mesmos para o mesmo trecho da mesma captura."""
    semente = f"{cab.id_captura}|{cab.crc32_amostras}|{edicao.operacao}|{edicao.inicio}|{edicao.fim}"
    return hashlib.blake2b(semente.encode(), digest_size=16).digest()


def _descricao_com(descricao: str, edicao: str, tamanho: int) -> bytes:
    """A descrição com a edição no fim, em ``tamanho`` bytes com o nulo. Falta espaço: quem encurta é a descrição."""
    sufixo = edicao.encode()[: tamanho - 1]
    sobra = tamanho - 1 - len(sufixo) - 1
    inicio = descricao.encode()
    if len(inicio) > sobra:
        inicio = inicio[: max(0, sobra - 3)].decode(errors="ignore").encode() + "…".encode()
    texto = (inicio + b" " + sufixo) if descricao else sufixo
    return texto.decode(errors="ignore").encode()
