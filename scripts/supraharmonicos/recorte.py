"""O recorte de uma captura (DAD-01 do docs/master-plan.md): os quadros ``[início, fim)`` num arquivo novo, com os
códigos do ADC copiados bit a bit. O arquivo de origem só é lido.

O recorte também pode ficar **só com alguns canais** e **reduzir a taxa** (DAD-02, :class:`Reducao`): os canais saem
copiados bit a bit, e a taxa, pelo filtro antialias da ``decimacao``.

* **Um ``.bin`` com o cabeçalho** (v1 a v9) vira outro ``.bin`` da mesma versão (:func:`recortar_bin`). Muda só o que
  depende do trecho: o instante do início e do fim, o número de amostras, a medida do sinal de cada canal e os dois CRC.
  Os blocos viram um só, porque o corte não cai numa troca de buffer; o tamanho dos originais fica na edição. O resto é o
  da captura inteira, os contadores da PRU também.
* **O que não tem onde guardar a origem** (o ``.bin`` legado, o ``.csv``) e o que já é um ``.h5`` viram um ``.h5`` no
  leiaute do ``--export-hdf5`` (:func:`recortar_hdf5`), com a calibração e o cabeçalho de origem. Um ``.bin`` com o CRC do
  cabeçalho errado também: refazer o CRC esconderia que ele está estragado.
* **Com menos canais ou outra taxa**, o cabeçalho diz os canais e a taxa novos, e o atraso entre os canais, que deixa de
  ser o da varredura, vai na edição (``atrasos_s``). Até a v8, que não tem onde guardá-lo, o recorte sai em ``.h5``.

**A edição** diz o que foi feito: a operação, o arquivo de origem, o CRC das amostras dele e o intervalo. Na v9, vai num
espaço da reserva do cabeçalho (``formato_shan.EDICAO_V9``); até a v8, onde não há espaço, vai em texto no fim da
descrição; no ``.h5``, no atributo ``edicoes``. O recorte de um recorte guarda as duas.

A memória não depende do tamanho: tudo anda em blocos, e o arquivo sai inteiro ou não sai (um ``.parcial`` renomeado no
fim, depois de relido e conferido).

Depende de: ``cabecalho``, ``constantes``, ``decimacao``, ``erros``, ``formato_shan``, ``hdf5``."""

from __future__ import annotations

import hashlib
import json
import math
import zlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np

from . import formato_shan as shan
from .cabecalho import CabecalhoArquivo, interpretar_cabecalho, refazer_cabecalho
from .decimacao import quadros_reduzidos, reduzir_em_blocos
from .erros import ErroSHAN, conferir_cancelamento
from .hdf5 import escrever_codigos_hdf5, trocar_o_cabecalho_do_hdf5

BLOCO_DO_RECORTE = 1 << 22
"""Os códigos de cada pedaço lido e gravado (8 MB)."""


@dataclass(frozen=True)
class Reducao:
    """O que fica de cada quadro: as colunas de ``posicoes`` (na ordem), de ``canais`` ao todo, e uma amostra a cada
    ``fator``, depois do filtro antialias. ``atrasos_s``: quanto cada canal que fica é amostrado depois do primeiro
    deles."""

    posicoes: tuple[int, ...]
    canais: int
    fator: int = 1
    atrasos_s: tuple[float, ...] = ()

    @property
    def nenhuma(self) -> bool:
        """Se os quadros ficam como estão."""
        return self.fator == 1 and self.posicoes == tuple(range(self.canais))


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
        texto = f"{self.operacao} de {self.inicio_s:.6g} a {self.fim_s:.6g} s de {self.origem}"
        if canais := self.detalhes.get("canais"):
            texto += f"; canais {', '.join(map(str, canais))}"
        if fator := self.detalhes.get("fator"):
            texto += f"; taxa / {fator}"
        return f"[{texto}]"


def juntar_edicoes(antes: Sequence[Mapping[str, Any]], nova: Edicao, limite: int | None = None) -> str:
    """As edições de ``antes`` e a ``nova``, em JSON. Com ``limite`` (bytes), as mais antigas saem até caber, menos a
    primeira, que aponta para a captura original."""
    lista = [dict(e) for e in antes] + [nova.para_dict()]

    def texto() -> str:
        return json.dumps(lista, ensure_ascii=False, separators=(",", ":"))

    def nao_cabe() -> bool:
        return limite is not None and len(texto().encode()) > limite

    while nao_cabe() and len(lista) > 2:
        del lista[1]
    if nao_cabe():
        lista = [{"operacao": nova.operacao, "inicio": nova.inicio, "fim": nova.fim, **nova.detalhes}]
    if nao_cabe():  # só o que muda a leitura das amostras
        lista = [{nome: valor for nome, valor in lista[0].items() if nome not in ("antes", "depois")}]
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

    def por(self, codigos: np.ndarray, saturadas: np.ndarray | None = None) -> None:
        """Mais um bloco de quadros inteiros (``uint16``, intercalados). ``saturadas``: as de cada canal, quando os
        códigos já não as mostram (a taxa reduzida)."""
        self.crc = zlib.crc32(codigos.tobytes(), self.crc)
        self.n += len(codigos) // self.canais
        for i in range(self.canais):
            c = codigos[i :: self.canais]
            self.minimos[i] = min(self.minimos[i], int(c.min()))
            self.maximos[i] = max(self.maximos[i], int(c.max()))
            self.saturadas[i] += int(np.count_nonzero((c == 0) | (c == 65535)) if saturadas is None else saturadas[i])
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
    reducao: Reducao,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Os quadros ``[edicao.inicio, edicao.fim)`` de ``amostras`` (os códigos intercalados de ``origem``) em
    ``destino``, com a ``reducao`` e o ``cabecalho`` refeito para o trecho. ``taxa_hz`` é a de cada canal, na origem.
    Levanta :class:`~supraharmonicos.erros.ErroSHAN` se o arquivo relido não traz os códigos copiados."""
    with open(origem, "rb") as f:
        bruto = f.read(cabecalho.tamanho_cabecalho)
    destino = Path(destino)
    parcial = destino.with_name(destino.name + ".parcial")
    medidor = _Medidor(len(reducao.posicoes))
    try:
        with open(parcial, "wb") as saida:
            saida.write(bruto)  # o lugar do cabeçalho; o certo sai no fim, com o CRC e a medida do sinal
            for bloco, saturadas in _blocos(amostras, edicao, reducao, progresso, cancelado, parte=0.8):
                codigos = bloco.astype("<u2", copy=False)
                medidor.por(codigos, saturadas)
                saida.write(codigos.tobytes())
            saida.seek(0)
            saida.write(_cabecalho_do_trecho(bruto, cabecalho, edicao, reducao, medidor.medida(), taxa_hz))
        _conferir(parcial, medidor.crc, progresso, cancelado)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    parcial.replace(destino)
    if progresso is not None:
        progresso(1.0)
    return destino


def copiar_bin_com_outros_dados(
    origem: Path,
    cabecalho: CabecalhoArquivo,
    amostras: np.ndarray,
    destino: Path,
    edicao: Edicao,
    fixa: Mapping[str, Any],
    extensao: Mapping[str, Any],
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """O ``.bin`` de ``origem`` inteiro em ``destino``, com outros valores em campos do cabeçalho (``fixa`` e ``extensao``,
    como no :func:`~supraharmonicos.cabecalho.refazer_cabecalho`). As amostras não mudam."""
    with open(origem, "rb") as f:
        bruto = f.read(cabecalho.tamanho_cabecalho)
    k = cabecalho.num_canais
    tudo = Reducao(tuple(range(k)), k)
    if cabecalho.versao_cabecalho >= 9:
        texto = juntar_edicoes(cabecalho.edicoes, edicao, shan.TAMANHO_DA_EDICAO - 1)
        novo = refazer_cabecalho(bruto, fixa=dict(fixa), extensao=dict(extensao), edicao={"edicoes": texto.encode()})
    else:
        novo = refazer_cabecalho(bruto, fixa=dict(fixa))
    parcial = Path(destino).with_name(Path(destino).name + ".parcial")
    crc = 0
    try:
        with open(parcial, "wb") as saida:
            saida.write(novo)
            for bloco, _ in _blocos(amostras, edicao, tudo, progresso, cancelado, parte=0.8):
                dados = bloco.astype("<u2", copy=False).tobytes()
                crc = zlib.crc32(dados, crc)
                saida.write(dados)
        _conferir(parcial, crc, progresso, cancelado)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    parcial.replace(destino)
    if progresso is not None:
        progresso(1.0)
    return Path(destino)


def recortar_hdf5(
    amostras: np.ndarray,
    destino: Path,
    edicao: Edicao,
    atributos: Mapping[str, Any],
    *,
    reducao: Reducao,
    cabecalho: CabecalhoArquivo | None = None,
    taxa_hz: float = 0.0,
    base: int = 0,
    edicoes_antes: Sequence[Mapping[str, Any]] = (),
    cabecalho_bruto: bytes | None = None,
    copiar_de: Path | None = None,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Os quadros ``[edicao.inicio, edicao.fim)``, com a ``reducao``, num ``.h5`` no leiaute do ``--export-hdf5``.
    ``atributos``: a calibração e a origem (os do :func:`~supraharmonicos.hdf5.exportar_hdf5`). ``copiar_de``: o ``.h5``
    de origem, de onde vêm os outros atributos e os perfis de sonda.

    O ``cabecalho_bruto`` vai como está quando os quadros são os da captura: os atributos dizem o trecho. Com uma redução,
    ele não vale mais (a taxa, os canais) e é refeito: pede o ``cabecalho`` interpretado, a ``taxa_hz`` de cada canal na
    origem e em que quadro da captura a origem começa (``base``)."""
    destino = Path(destino)
    parcial = destino.with_name(destino.name + ".parcial")
    canais = len(reducao.posicoes)
    refazer = cabecalho is not None and cabecalho_bruto is not None and not reducao.nenhuma
    medidor = _Medidor(canais)

    def blocos():
        for bloco, saturadas in _blocos(amostras, edicao, reducao, progresso, cancelado, parte=1.0):
            if refazer:
                medidor.por(bloco, saturadas)
            yield bloco

    try:
        escrever_codigos_hdf5(
            parcial,
            blocos(),
            quadros_reduzidos(edicao.fim - edicao.inicio, reducao.fator),
            canais,
            amostras.dtype,
            {**atributos, "edicoes": juntar_edicoes(edicoes_antes, edicao)},
            cabecalho_bruto=cabecalho_bruto,
            copiar_de=copiar_de,
            posicoes=None if reducao.nenhuma else reducao.posicoes,
        )
        if refazer:
            assert cabecalho is not None and cabecalho_bruto is not None
            novo = _cabecalho_do_trecho(
                cabecalho_bruto, cabecalho, edicao, reducao, medidor.medida(), taxa_hz, base=base
            )
            trocar_o_cabecalho_do_hdf5(parcial, novo)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    parcial.replace(destino)
    if progresso is not None:
        progresso(1.0)
    return destino


def _blocos(
    amostras: np.ndarray, edicao: Edicao, reducao: Reducao, progresso, cancelado, parte: float
) -> Iterator[tuple[np.ndarray, np.ndarray | None]]:
    """Os códigos do trecho, já reduzidos, em pedaços de quadros inteiros, e as saturadas de cada canal quando os códigos
    não as mostram. ``parte``: a fração do trabalho que esta passada é."""
    k = reducao.canais
    if reducao.fator > 1:
        quadros, colunas, feitos = amostras[: len(amostras) // k * k].reshape(-1, k), list(reducao.posicoes), 0
        total = quadros_reduzidos(edicao.fim - edicao.inicio, reducao.fator)
        for codigos, saturadas in reduzir_em_blocos(
            lambda a, b: np.asarray(quadros[a:b])[:, colunas],
            len(quadros),
            edicao.inicio,
            edicao.fim,
            reducao.fator,
            amostras.dtype,
        ):
            conferir_cancelamento(cancelado)
            yield codigos.reshape(-1), saturadas
            feitos += len(codigos)
            if progresso is not None:
                progresso(parte * feitos / total)
        return
    a, b = edicao.inicio * k, edicao.fim * k
    passo = max(1, BLOCO_DO_RECORTE // k) * k
    for i in range(a, b, passo):
        conferir_cancelamento(cancelado)
        j = min(b, i + passo)
        bloco = np.asarray(amostras[i:j])
        yield (bloco if reducao.nenhuma else bloco.reshape(-1, k)[:, list(reducao.posicoes)].reshape(-1)), None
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


def _campos_da_reducao(bruto: bytes, cab: CabecalhoArquivo, reducao: Reducao) -> tuple[dict, dict]:
    """Os campos do cabeçalho que mudam com menos canais ou outra taxa: ``(os da versão, os da extensão)``.

    A taxa nova é a de antes × canais que ficam ÷ (canais × fator), escrita exata: o período vira um múltiplo inteiro dos
    ciclos da PRU ou, quando não dá (3 canais para 2), o relógio é que é multiplicado."""
    posicoes, k = reducao.posicoes, cab.num_canais
    razao = Fraction(k * reducao.fator, len(posicoes))
    ticks = cab.sample_period_ticks * razao
    relogio = cab.pru_clock_hz * ticks.denominator
    leiaute = shan.leiaute(cab.versao_cabecalho)
    antes = shan.ler(leiaute, bruto)

    def so_os_que_ficam(valores: Sequence[Any], vazio: Any) -> list[Any]:
        return [valores[i] for i in posicoes] + [vazio] * (shan.N - len(posicoes))

    fixa = {
        "frequencia_hz": max(1, round(cab.frequencia_hz / razao)),
        "pru_clock_hz": relogio,
        "sample_period_ticks": ticks.numerator,
        "num_canais": len(posicoes),
        "lista_canais": so_os_que_ficam(antes["lista_canais"], 0xFF),
        "auto_seq_mask": sum(1 << cab.lista_canais[i] for i in posicoes),
    }
    for nome, vazio in (("grandeza_por_canal", 0xFF), ("sonda_id_por_canal", b""), ("faixa_adc_por_canal", 0xFF)):
        if nome in antes:
            fixa[nome] = so_os_que_ficam(antes[nome], vazio)
    if cab.taxa_medida_hz:
        fixa["taxa_medida_hz"] = float(cab.taxa_medida_hz / razao)
    if cab.versao_cabecalho < 9:
        return fixa, {}
    ganhos = shan.ler(shan.EXTENSAO_V9, bruto, shan.TAMANHO_DA_PARTE_FIXA)["ganho_por_canal"]
    return fixa, {"ganho_por_canal": so_os_que_ficam(ganhos, 0.0)}


def _cabecalho_do_trecho(
    bruto: bytes,
    cab: CabecalhoArquivo,
    edicao: Edicao,
    reducao: Reducao,
    medida: _Medida,
    taxa_hz: float,
    *,
    base: int = 0,
) -> bytes:
    """O cabeçalho de ``bruto`` para só o trecho da ``edicao``, com a ``reducao``. ``taxa_hz``: a de cada canal na
    origem; ``base``: o quadro da captura do cabeçalho em que a origem começa."""
    quadros = quadros_reduzidos(edicao.fim - edicao.inicio, reducao.fator)
    total = quadros * len(reducao.posicoes)
    atrasos = cab.atraso_de_amostragem_por_canal_s
    primeiro = atrasos[reducao.posicoes[0]] if atrasos else 0.0  # o arquivo começa na amostra do primeiro que fica
    depois = (base + edicao.inicio) / taxa_hz + primeiro
    inicio_ns = cab.timestamp_unix * 10**9 + (cab.timestamp_ns or 0) + round(depois * 1e9)
    da_reducao, da_extensao = ({}, {}) if reducao.nenhuma else _campos_da_reducao(bruto, cab, reducao)
    fixa: dict[str, Any] = {
        **da_reducao,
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
    duracao_s = (edicao.fim - edicao.inicio) / taxa_hz
    fim_ns = inicio_ns + round(duracao_s * 1e9)
    extensao = {
        **da_extensao,
        "crc32_amostras": medida.crc,
        "timestamp_fim_unix": fim_ns // 10**9,
        "timestamp_fim_ns": fim_ns % 10**9,
        "duracao_monotonica_s": duracao_s,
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
    if edicao.detalhes:
        semente += "|" + json.dumps(dict(edicao.detalhes), sort_keys=True)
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
