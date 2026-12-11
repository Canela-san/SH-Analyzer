"""O formato do cabeçalho SHAN numa tabela (EST-05 do docs/master-plan.md): cada campo com o nome da struct do
``firmware/ler_adc.c``, o tipo do ``struct`` do Python, quantos valores, a versão em que entrou e o que é.

Dela saem o formato de cada versão, a leitura e a escrita dos campos (:func:`ler`, :func:`escrever`), o resumo
(``cabecalho.imprimir_resumo_cabecalho``) e a especificação do formato. Uma versão nova (a v10, AQ-03) é uma lista a
mais aqui, e não um formato montado à mão.

As versões só acrescentam campos antes do CRC, menos a v8, que aumentou o título e a descrição e os mudou de lugar: os
campos do byte 404 ao 771 ficaram onde estavam na v7, porque o ``coletar.sh`` sonda os lê por posição. A v9 mantém os
1024 bytes da v8 e acrescenta a extensão (do byte 1024) e a reserva (logo depois dela), num cabeçalho de 4096 bytes.

Os tipos são os do ``struct`` com o prefixo ``<`` (little-endian, sem alinhamento: o ``__attribute__((packed))`` do
C, e o byte-order da BeagleBone). Um campo de texto (``Ns``) de vários valores repete o tipo (``32s`` × 8); um campo
numérico de vários valores leva a contagem na frente (``8B``).
"""

from __future__ import annotations

import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

# Os campos por canal têm uma posição para cada canal do ADC: o ADS8688_MAX_CANAIS do C e da constantes.py. A tabela é
# uma fundação (camada 0, sem importar nada do pacote): o cabecalho.py confere que os dois são o mesmo número.
N = 8
TAMANHO_DA_PARTE_FIXA = 1024  # até a v8, o cabeçalho inteiro; desde a v9, os campos da v8
VERSAO_MAIS_NOVA = 9
TAMANHO_DA_V9 = 4096
POSICAO_DA_EDICAO = 2048
TAMANHO_DA_EDICAO = 2048


@dataclass(frozen=True)
class Campo:
    nome: str  # o da struct do ler_adc.c
    tipo: str  # o do struct do Python: "I", "Q", "d", "B", "H", "32s"...
    rotulo: str  # o que é (o resumo e a especificação)
    contagem: int = 1  # quantos valores (os por canal: N)
    desde: int = 1  # a versão do cabeçalho em que entrou

    @property
    def formato(self) -> str:
        if self.contagem == 1:
            return self.tipo
        return self.tipo * self.contagem if self.tipo.endswith("s") else f"{self.contagem}{self.tipo}"

    @property
    def texto(self) -> bool:
        return self.tipo.endswith("s")


# ---------------------------------------------------------------------------------------------------- os campos
_INICIO = (
    Campo("magic", "4s", '"SHAN", sem o nulo do fim'),
    Campo("versao_cabecalho", "I", "a versão do formato (1 a 9)"),
    Campo("tamanho_cabecalho", "I", "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"),
    Campo("timestamp_unix", "Q", "o início da captura (s, UTC, pelo relógio da placa)"),
    Campo("frequencia_hz", "I", "a taxa total pedida (S/s, todos os canais)"),
    Campo("auto_seq_mask", "I", "a máscara dos canais na varredura automática do ADS8688"),
    Campo("num_canais", "I", "quantos canais"),
    Campo("lista_canais", "B", "os canais, em ordem crescente (os que sobram: 0xFF)", N),
    Campo("samples_per_buffer", "I", "as amostras de cada bloco (o buffer da PRU, de todos os canais)"),
    Campo("bytes_por_amostra", "I", "os bytes de cada amostra (2)"),
    Campo("pru_clock_hz", "I", "o relógio da PRU (200 MHz)"),
    Campo("sample_period_ticks", "I", "o período entre amostras em ciclos da PRU"),
    Campo("primeira_amostra_descartada", "I", "1: a primeira conversão, de antes da varredura, foi descartada"),
    Campo("duracao_pedida_segundos", "d", "a duração pedida (--duracao; 0 sem ela)"),
    Campo("blocos_gravados", "Q", "os blocos gravados (0: a captura não chegou ao cabeçalho final)"),
    Campo("total_amostras_gravadas", "Q", "as amostras gravadas, de todos os canais"),
)
_TITULO_V1 = Campo("titulo", "64s", "o título (UTF-8, terminado em nulo)")
_DESCRICAO_V1 = Campo("descricao", "256s", "a descrição (UTF-8, terminada em nulo)")
_CRC = Campo("header_crc32", "I", "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado")
_V2 = (
    Campo(
        "grandeza_por_canal", "B", "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso", N, 2
    ),
    Campo("sonda_id_por_canal", "32s", "o id da sonda de cada canal (ASCII; vazio = nenhuma)", N, 2),
)
_V3 = (Campo("faixa_adc_por_canal", "B", "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V", N, 3),)
_V4 = (
    Campo("amostras_atrasadas", "I", "as amostras que a PRU não tirou no instante previsto", desde=4),
    Campo("buffers_sobrescritos", "I", "os buffers que o ARM não copiou a tempo: amostras perdidas", desde=4),
    Campo("quadros_preambulo_ruim", "I", "os quadros do SPI com ruído na linha SDO", desde=4),
    Campo("atraso_cs_iteracoes", "I", "as esperas do CS (setup, hold, alto), em iterações de 10 ns", 3, 4),
)
_V5 = (
    Campo("versao_firmware", "32s", "o git describe do ler_adc que gravou", desde=5),
    Campo("taxa_medida_hz", "d", "a taxa total medida pelo relógio do ARM (0: não medida)", desde=5),
    Campo("buffers_ping_pong", "I", "quantos buffers a PRU alterna na memória (2)", desde=5),
)
_V6 = (
    Campo("folga_minima_ciclos", "I", "a menor folga da captura, em ciclos de 5 ns", desde=6),
    Campo("atraso_maximo_ciclos", "I", "o maior atraso das amostras atrasadas, em ciclos", desde=6),
    Campo("ciclos_rebase", "I", "os ciclos entre as duas leituras do contador no rebase", desde=6),
    Campo("versao_protocolo_pru", "I", "a versão do protocolo que a PRU escreveu", desde=6),
)
_V7 = (
    Campo("modo_spi", "I", "o SPI: 0 lento; 1, 2, 3 rápido, gravando a fase A, B ou C", desde=7),
    Campo("divergencias_fase_a", "I", "os quadros em que a leitura a 60 ns discordou da de 75 ns", desde=7),
    Campo("divergencias_fase_c", "I", "idem, a de 90 ns", desde=7),
)
_SISTEMA_A = (
    Campo("descricao", "272s", "a descrição (UTF-8, terminada em nulo)", desde=8),
    Campo("kernel", "32s", "o uname -r da placa", desde=8),
    Campo("timestamp_ns", "I", "a fração de segundo do início", desde=8),
    Campo("relogio_sincronizado", "I", "1: o relógio estava sincronizado (NTP)", desde=8),
    Campo("uptime_s", "I", "há quanto tempo a placa estava ligada", desde=8),
    Campo("carga_1min_milesimos", "I", "a carga do ARM no último minuto, × 1000", desde=8),
)
_SISTEMA_B = (
    Campo("titulo", "128s", "o título (UTF-8, terminado em nulo)", desde=8),
    Campo("sistema_operacional", "64s", "o /etc/dogtag da placa (ou o PRETTY_NAME)", desde=8),
    Campo("placa", "32s", "a EEPROM da placa: modelo, revisão e número de série", desde=8),
    Campo("disco_saida_total_kib", "I", "o disco da captura (KiB)", desde=8),
    Campo("disco_saida_livre_kib", "I", "livre no início (KiB)", desde=8),
    Campo("disco_saida_livre_fim_kib", "I", "livre no fim (KiB)", desde=8),
    Campo("disco_programa_total_kib", "I", "o disco do ler_adc (KiB)", desde=8),
    Campo("disco_programa_livre_kib", "I", "livre (KiB)", desde=8),
    Campo("memoria_disponivel_kib", "I", "o MemAvailable da placa (KiB)", desde=8),
)

_ATE_A_V7 = _INICIO + (_TITULO_V1, _DESCRICAO_V1) + _V2 + _V3 + _V4 + _V5 + _V6 + _V7
LEIAUTES: dict[int, tuple[Campo, ...]] = {
    1: _INICIO + (_TITULO_V1, _DESCRICAO_V1, _CRC),
    **{v: tuple(c for c in _ATE_A_V7 if c.desde <= v) + (_CRC,) for v in range(2, 8)},
    8: _INICIO + _SISTEMA_A + _V2 + _V3 + _V4 + _V5 + _V6 + _V7 + _SISTEMA_B + (_CRC,),
}
"""Os campos dos primeiros 1024 bytes de cada versão, na ordem do arquivo (a v9 usa os da v8)."""

EXTENSAO_V9 = (
    Campo("crc32_amostras", "I", "[final] o CRC-32 (zlib) das amostras, na ordem do arquivo", desde=9),
    Campo("timestamp_fim_unix", "Q", "[final] o último bloco visto pronto (s, UTC)", desde=9),
    Campo("timestamp_fim_ns", "I", "[final] a fração de segundo do fim", desde=9),
    Campo("pior_bloco_ms", "I", "[final] o bloco que mais demorou no ARM: cópia, CRC e gravação", desde=9),
    Campo("duracao_monotonica_s", "d", "[final] de soltar a PRU ao último bloco, pelo relógio monotônico", desde=9),
    Campo("id_captura", "16s", "16 bytes aleatórios: a captura, mesmo com o arquivo renomeado", desde=9),
    Campo("hostname", "32s", "o uname -n: em qual placa", desde=9),
    Campo("linha_de_comando", "512s", "os argumentos do ler_adc, como digitados", desde=9),
    Campo("ganho_por_canal", "d", "o --ganho de cada canal (unidades por volt no pino; 0 = não declarado)", N, 9),
    Campo("codigo_minimo", "H", "[final] o menor código de cada canal", N, 9),
    Campo("codigo_maximo", "H", "[final] o maior código de cada canal", N, 9),
    Campo("amostras_saturadas", "Q", "[final] as amostras de cada canal nos códigos 0 ou 65535", N, 9),
    Campo("media_codigos", "d", "[final] a média dos códigos de cada canal", N, 9),
    Campo("desvio_codigos", "d", "[final] o desvio padrão (RMS sem o DC) de cada canal, em LSB", N, 9),
)
"""A extensão da v9, do byte 1024 em diante. Os campos [final] só valem com blocos gravados."""

RESERVA_V9 = (
    Campo(
        "fim_pelo_computador",
        "I",
        "1: a saída contínua caiu, e o computador fechou a captura com o que chegou",
        desde=9,
    ),
)
"""O começo da reserva da v9, logo depois da extensão: campos que entram sem mudar a versão (um leitor que não os
conhece os vê zerados, e zero é o que o ler_adc grava)."""

EDICAO_V9 = (
    Campo("edicoes", f"{TAMANHO_DA_EDICAO}s", "o que o computador fez com a captura (o recorte), em JSON", desde=9),
)
"""O resto da reserva, do byte 2048 ao fim. O ``ler_adc`` o deixa zerado: só o computador escreve aqui, num arquivo que
saiu de outro (``recorte.py``)."""


# ---------------------------------------------------------------------------------------------------- o formato
def formato(campos: Sequence[Campo]) -> str:
    """O formato do ``struct`` dos campos, com o ``<``."""
    return "<" + "".join(c.formato for c in campos)


def contagens(campos: Sequence[Campo]) -> list[int]:
    """Quantos valores cada campo devolve no ``struct.unpack``, na ordem."""
    return [c.contagem for c in campos]


def tamanho(campos: Sequence[Campo]) -> int:
    return struct.calcsize(formato(campos))


def posicao(campos: Sequence[Campo], nome: str) -> int:
    """O byte em que o campo ``nome`` começa."""
    inicio = 0
    for c in campos:
        if c.nome == nome:
            return inicio
        inicio += struct.calcsize("<" + c.formato)
    raise KeyError(nome)


def leiaute(versao: int) -> tuple[Campo, ...]:
    """Os campos da parte fixa de ``versao``: a v1 para 0 e 1; a da v8 da v8 em diante (uma versão futura é lida como
    a mais nova conhecida)."""
    return LEIAUTES[min(max(versao, 1), 8)]


def ler(campos: Sequence[Campo], bruto: bytes | bytearray, inicio: int = 0) -> dict[str, Any]:
    """Os valores dos campos lidos de ``bruto`` a partir de ``inicio``: um valor, ou uma tupla nos de vários."""
    valores = struct.unpack_from(formato(campos), bruto, inicio)
    lidos, i = {}, 0
    for c in campos:
        lidos[c.nome] = valores[i] if c.contagem == 1 else tuple(valores[i : i + c.contagem])
        i += c.contagem
    return lidos


def achatar(campos: Sequence[Campo], valores: Mapping[str, Any]) -> list:
    """Os valores na ordem do ``struct.pack``; um campo de vários valores com menos que a contagem é completado com
    zeros, como o ``ler_adc`` deixa os canais que não usa."""
    planos: list = []
    for c in campos:
        valor = valores[c.nome]
        if c.contagem == 1:
            planos.append(valor)
            continue
        valor = list(valor)
        if len(valor) > c.contagem:
            raise ValueError(f"'{c.nome}' tem {c.contagem} valores, e vieram {len(valor)}")
        zero = b"" if c.texto else (0.0 if c.tipo in "fd" else 0)
        planos += valor + [zero] * (c.contagem - len(valor))
    return planos


def escrever(campos: Sequence[Campo], valores: Mapping[str, Any]) -> bytes:
    """Os bytes dos campos (a volta de :func:`ler`)."""
    return struct.pack(formato(campos), *achatar(campos, valores))


__all__ = [
    "EDICAO_V9",
    "EXTENSAO_V9",
    "LEIAUTES",
    "N",
    "POSICAO_DA_EDICAO",
    "RESERVA_V9",
    "TAMANHO_DA_EDICAO",
    "TAMANHO_DA_PARTE_FIXA",
    "TAMANHO_DA_V9",
    "VERSAO_MAIS_NOVA",
    "Campo",
    "achatar",
    "contagens",
    "escrever",
    "formato",
    "leiaute",
    "ler",
    "posicao",
    "tamanho",
]
