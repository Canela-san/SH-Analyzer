"""Cabeçalho binário do ``.bin`` (formato "SHAN").

Interpreta e valida o cabeçalho fixo de 1024 bytes gravado por
``firmware/ler_adc.c`` (``struct cabecalho_arquivo``): magic, versão (v1 a v9),
CRC-32, metadados da captura, grandeza, id de sonda e faixa de entrada do ADC
por canal; desde a v8, o sistema, a placa e o disco da BeagleBone; e, desde a
v9 (cabeçalho de 4096 bytes), a extensão: o CRC-32 das amostras
(``conferir_crc_das_amostras``), o fim da captura, o identificador, a máquina,
a linha de comando, o ganho declarado e o sinal medido em cada canal.

Depende de: ``constantes``, ``erros``. Quem o consome: ``contexto``,
``hdf5``, ``modos``, ``calibracao_sonda``, ``cli_medir_captura``."""

import logging
import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from .constantes import (
    ADS8688_MAX_CANAIS,
    FAIXAS_ADC_TOTAL_V,
    FORMATOS_NUMPY,
    GRANDEZA_PADRAO,
    NOMES_GRANDEZA,
)
from .erros import ErroSHAN

log = logging.getLogger(__name__)


def _o_mesmo(texto: str) -> str:
    """A tradução padrão das descrições: nenhuma (a linha de comando fala português). A interface passa a dela, que
    acha cada frase pelo texto em português, com os ``{}`` no lugar dos números."""
    return texto


# ---------------------------------------------------------------------------
# 0. Cabeçalho binário do '.bin' (formato "SHAN")
# ---------------------------------------------------------------------------
# A partir da versão do firmware que passou a gravar um cabeçalho fixo de
# 1024 bytes no início de cada captura (ver firmware/ler_adc.c, struct
# cabecalho_arquivo), todo '.bin' NOVO tem essa estrutura antes das amostras
# brutas. Arquivos mais antigos (sem cabeçalho) continuam suportados -- ver
# ler_cabecalho(), que detecta a ausência do magic number e retorna None
# nesse caso, deixando o chamador (main()) cair de volta no comportamento
# pré-cabeçalho.

CABECALHO_MAGIC = b"SHAN"
# O tamanho do cabeçalho até a v8 e, desde a v9, o da parte fixa (os campos da v8, que não mudaram de lugar). As
# amostras começam em CabecalhoArquivo.tamanho_cabecalho: 1024 até a v8, CABECALHO_TAMANHO_V9 desde a v9.
CABECALHO_TAMANHO_TOTAL = 1024
CABECALHO_TAMANHO_V9 = 4096      # CABECALHO_TAMANHO_TOTAL em firmware/ler_adc.c
CABECALHO_ID_TAMANHO = 16        # [v9] os mesmos nomes em firmware/ler_adc.c
CABECALHO_HOSTNAME_TAMANHO = 32
CABECALHO_COMANDO_TAMANHO = 512
CABECALHO_VERSAO_SUPORTADA = 9  # versão mais recente do FORMATO do cabeçalho que este script sabe interpretar

# [SONDA/GRANDEZA] Tamanho fixo (bytes, incluindo terminador nulo) do id de
# sonda por canal na v2 do cabeçalho -- precisa bater com
# CABECALHO_SONDA_ID_TAMANHO em firmware/ler_adc.c (mesma situação de
# ADS8688_MAX_CANAIS: sincronia manual, sem arquivo de constantes
# compartilhado entre C e Python).
CABECALHO_SONDA_ID_TAMANHO = 32
CABECALHO_VERSAO_FIRMWARE_TAMANHO = 32   # [v5] CABECALHO_VERSAO_FIRMWARE_TAMANHO em firmware/ler_adc.c
# [v8] Os mesmos nomes em firmware/ler_adc.c. Até a v7, o título tinha 64 bytes e a descrição 256.
CABECALHO_TITULO_TAMANHO = 128
CABECALHO_DESCRICAO_TAMANHO = 272
CABECALHO_KERNEL_TAMANHO = 32
CABECALHO_SISTEMA_TAMANHO = 64
CABECALHO_PLACA_TAMANHO = 32
VALOR_DESCONHECIDO = 0xFFFFFFFF   # [v8] num campo numérico do sistema: o ler_adc não conseguiu ler
# As esperas do CS (setup, hold, alto) que o firmware usa sem --atraso-cs, desde 21/10/2026: ATRASO_CS_*_PADRAO em
# firmware/memoria_pru.h (tests/test_contrato_firmware.py confere). Até então eram 200/100/100.
ATRASOS_CS_PADRAO = (3, 1, 3)

# Format strings para struct.unpack, campo a campo -- espelham EXATAMENTE
# 'struct cabecalho_arquivo_campos' em firmware/ler_adc.c (packed, sem
# padding de alinhamento entre campos), em cada versão do formato. O
# prefixo '<' (little-endian) é o que garante a correspondência com
# __attribute__((packed)) do lado C: os prefixos de byte-order explícitos
# do módulo struct ('<', '>', '=', '!') desligam o padding "nativo" que
# '@'/nenhum prefixo aplicariam -- '<' também é o byte-order real da
# plataforma (BeagleBone: ARM Cortex-A8, little-endian).
#
# v1 (campos originais, sem grandeza/sonda):
#   4s   magic                        (4 bytes, ASCII "SHAN", NÃO terminado em nulo)
#   I    versao_cabecalho             (uint32_t)
#   I    tamanho_cabecalho            (uint32_t)
#   Q    timestamp_unix               (uint64_t, epoch Unix UTC)
#   I    frequencia_hz                (uint32_t)
#   I    auto_seq_mask                (uint32_t)
#   I    num_canais                   (uint32_t)
#   8B   lista_canais                 (8x uint8_t -- slots não usados = 0xFF)
#   I    samples_per_buffer           (uint32_t)
#   I    bytes_por_amostra            (uint32_t)
#   I    pru_clock_hz                 (uint32_t)
#   I    sample_period_ticks          (uint32_t)
#   I    primeira_amostra_descartada  (uint32_t, 0/1 como booleano)
#   d    duracao_pedida_segundos      (double, 8 bytes)
#   Q    blocos_gravados              (uint64_t)
#   Q    total_amostras_gravadas      (uint64_t)
#   64s  titulo                       (64 bytes, UTF-8, terminado em nulo + zero-padding)
#   256s descricao                    (256 bytes, UTF-8, terminado em nulo + zero-padding)
#   I    header_crc32                 (uint32_t, CRC-32/ISO-HDLC dos 1024 bytes com este campo zerado)
#
# v2 (mesmos campos acima, mais grandeza_por_canal/sonda_id_por_canal
# inseridos ENTRE descricao e header_crc32 -- ver docs/probe-correction-design.md):
#   8B   grandeza_por_canal           (8x uint8_t -- GRANDEZA_TENSAO/CORRENTE/TEMPERATURA/NAO_USADA)
#   32s * 8  sonda_id_por_canal       (8 strings de 32 bytes, uma por canal, terminadas em nulo)
#   I    header_crc32
#
# v3 (mesmos campos da v2, mais faixa_adc_por_canal inserido ENTRE
# sonda_id_por_canal e header_crc32):
#   8B   faixa_adc_por_canal          (8x uint8_t -- código de faixa do ADS8688 que cada canal usou:
#                                      0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V; slot não usado = 0xFF.
#                                      Mesma indexação de lista_canais.)
#   I    header_crc32
#
# v4 (mesmos campos da v3, mais a integridade da captura ENTRE
# faixa_adc_por_canal e header_crc32 -- ver memoria_pru.h):
#   I    amostras_atrasadas           (a PRU não acompanhou a taxa pedida nessas amostras)
#   I    buffers_sobrescritos         (o ARM não copiou o buffer a tempo: amostras perdidas)
#   I    quadros_preambulo_ruim       (ruído na linha SDO durante o comando)
#   3I   atraso_cs_iteracoes          (setup, hold, alto do laço da PRU, em iterações de 10 ns)
#   I    header_crc32
#
# v5 (mesmos campos da v4, mais ENTRE atraso_cs_iteracoes e header_crc32):
#   32s  versao_firmware              (git describe do build do ler_adc, terminado em nulo)
#   d    taxa_medida_hz               (taxa total medida pelo relógio do ARM; 0 = não medida, < 2 blocos)
#   I    buffers_ping_pong            (quantos buffers de samples_per_buffer a PRU alterna na DDR; hoje 2)
#   I    header_crc32
#
# v6 (mesmos campos da v5, mais a grade de tempo publicada pela PRU ENTRE buffers_ping_pong e header_crc32 -- ver
# memoria_pru.h):
#   I    folga_minima_ciclos          (menor folga da captura, ciclos de 5 ns; > 0 = toda amostra no ciclo da grade)
#   I    atraso_maximo_ciclos         (maior atraso das amostras atrasadas, ciclos; 0 se nenhuma)
#   I    ciclos_rebase                (ciclos entre as duas leituras do contador no rebase, medidos pela PRU)
#   I    versao_protocolo_pru         (VERSAO_PROTOCOLO_PRU que a PRU escreveu; 2 desde 22/10/2026, 3 com o SPI rápido, 4 com o início sem corrida, 23/10, 5 com a espera de acomodação do ADC, 11/11)
#   I    header_crc32
#
# v7 (mesmos campos da v6, mais o SPI ENTRE versao_protocolo_pru e header_crc32 -- ver memoria_pru.h):
#   I    modo_spi                     (0 = lento, ~10,7 MHz; 1, 2, 3 = rápido, ~15,4 MHz, gravando a fase A, B ou C)
#   I    divergencias_fase_a          (quadros do SPI rápido em que a leitura a 60 ns discordou da de 75 ns)
#   I    divergencias_fase_c          (idem, a de 90 ns)
#   I    header_crc32
#
# v8 (03/11/2026): o título vai de 64 para 128 bytes e a descrição de 256 para 272, e entram o sistema, a placa e o
# disco. Os campos do byte 404 ao 771 (grandeza ... divergencias_fase_c) ficam onde estavam na v7, porque o
# coletar.sh sonda os lê por offset: a descrição e parte do sistema vão para o lugar do título e da descrição antigos
# (bytes 84 a 403), e o título e o resto para o do padding (772 a 1019). Não sobra padding; o CRC fica no byte 1020.
#   (os campos da v1 até total_amostras_gravadas, bytes 0 a 83)
#   272s descricao                    (bytes 84 a 355)
#   32s  kernel                       (uname -r)
#   I    timestamp_ns                 (a fração de segundo do início da captura)
#   I    relogio_sincronizado         (1 = NTP sincronizado; 0 = não, e a data pode estar errada)
#   I    uptime_s                     (há quanto tempo a placa estava ligada)
#   I    carga_1min_milesimos         (a carga média do ARM no último minuto, x 1000)
#   (grandeza_por_canal ... divergencias_fase_c, como na v7: bytes 404 a 771)
#   128s titulo                       (bytes 772 a 899)
#   64s  sistema_operacional          (/etc/dogtag da BeagleBone, ou o PRETTY_NAME do /etc/os-release)
#   32s  placa                        (EEPROM: modelo, revisão e nº de série, ex. "A335BNLT 00C0 3714BBBK1234")
#   I    disco_saida_total_kib        (o sistema de arquivos do .bin, como o df)
#   I    disco_saida_livre_kib        (livre no início)
#   I    disco_saida_livre_fim_kib    (livre no fim; regravado com o cabeçalho final)
#   I    disco_programa_total_kib     (o sistema de arquivos do próprio ler_adc)
#   I    disco_programa_livre_kib
#   I    memoria_disponivel_kib       (MemAvailable do /proc/meminfo)
#   I    header_crc32                 (byte 1020)
# Nos campos numéricos do sistema, VALOR_DESCONHECIDO = não lido.
#
# v9 (11/11/2026): o cabeçalho passa a 4096 bytes. Os 1024 primeiros são os da v8, campo a campo (nada saiu nem mudou
# de lugar; o header_crc32 continua no byte 1020 e passa a cobrir os 4096 bytes). Do byte 1024 em diante vem a extensão
# (struct cabecalho_extensao_campos em ler_adc.c), e o resto é reserva, zerada, para os próximos campos:
#   I    crc32_amostras               ([final] CRC-32 (zlib) de todas as amostras gravadas, na ordem do arquivo)
#   Q    timestamp_fim_unix           ([final] o último bloco visto pronto; s, UTC)
#   I    timestamp_fim_ns             ([final])
#   I    pior_bloco_ms                ([final] o bloco que mais demorou no ARM: cópia, CRC e gravação)
#   d    duracao_monotonica_s         ([final] de soltar a PRU ao último bloco visto pronto, pelo relógio monotônico)
#   16s  id_captura                   (16 bytes aleatórios: identifica a captura mesmo com o arquivo renomeado)
#   32s  hostname                     (uname -n: em qual BeagleBone)
#   512s linha_de_comando             (os argumentos do ler_adc, como digitados)
#   8d   ganho_por_canal              (ler_adc --ganho: unidades físicas por volt no pino; 0 = não declarado)
#   8H   codigo_minimo                ([final] o sinal de cada canal em TODAS as amostras, em códigos do ADC)
#   8H   codigo_maximo                ([final])
#   8Q   amostras_saturadas           ([final] códigos 0 ou 65535)
#   8d   media_codigos                ([final])
#   8d   desvio_codigos               ([final] desvio padrão = RMS sem o DC, em LSB)
# Os campos [final] só valem com blocos gravados (o cabeçalho final foi reescrito).
_FORMATO_EXTENSAO_V9 = (f"<IQIId{CABECALHO_ID_TAMANHO}s{CABECALHO_HOSTNAME_TAMANHO}s{CABECALHO_COMANDO_TAMANHO}s"
                        + f"{ADS8688_MAX_CANAIS}d" + f"{ADS8688_MAX_CANAIS}H" * 2 + f"{ADS8688_MAX_CANAIS}Q"
                        + f"{ADS8688_MAX_CANAIS}d" * 2)
_CONTAGENS_EXTENSAO_V9 = [1] * 8 + [ADS8688_MAX_CANAIS] * 6
# [v9, 16/11/2026] O começo da reserva (struct cabecalho_reserva_campos em ler_adc.c), logo depois da extensão: os campos
# que entram sem mudar a versão (um leitor que não os conhece os vê zerados, e zero é o que o ler_adc grava).
#   I    fim_pelo_computador          (1: a saída contínua, -o -, caiu, e o computador fechou a captura com o que chegou:
#                                      os campos [final] são dele, supraharmonicos/saida_continua.py)
_FORMATO_RESERVA_V9 = "<I"
_OFFSET_RESERVA_V9 = CABECALHO_TAMANHO_TOTAL + struct.calcsize(_FORMATO_EXTENSAO_V9)   # 1900
_FORMATO_CABECALHO_V1 = "<4sIIQIII8BIIIIIdQQ64s256sI"
_FORMATO_CABECALHO_V2 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * ADS8688_MAX_CANAIS + "I"
_FORMATO_CABECALHO_V3 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * ADS8688_MAX_CANAIS + "8BI"
_FORMATO_CABECALHO_V4 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * ADS8688_MAX_CANAIS + "8BIII3II"
_FORMATO_CABECALHO_V5 = ("<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * ADS8688_MAX_CANAIS + "8BIII3I"
                         + f"{CABECALHO_VERSAO_FIRMWARE_TAMANHO}sdII")
_FORMATO_CABECALHO_V6 = _FORMATO_CABECALHO_V5[:-1] + "IIII" + "I"
_FORMATO_CABECALHO_V7 = _FORMATO_CABECALHO_V6[:-1] + "III" + "I"
_FORMATO_CABECALHO_V8 = ("<4sIIQIII8BIIIIIdQQ"
                         + f"{CABECALHO_DESCRICAO_TAMANHO}s{CABECALHO_KERNEL_TAMANHO}sIIII"
                         + "8B" + "32s" * ADS8688_MAX_CANAIS + "8BIII3I" + f"{CABECALHO_VERSAO_FIRMWARE_TAMANHO}sdI"
                         + "IIII" + "III"
                         + f"{CABECALHO_TITULO_TAMANHO}s{CABECALHO_SISTEMA_TAMANHO}s{CABECALHO_PLACA_TAMANHO}sIIIIII"
                         + "I")

# Contagens de valores por campo, na mesma ordem do format string -- usadas
# por _consumir() para dividir a tupla plana devolvida por struct.unpack.
# Cada entrada é 1 (campo escalar) ou N (campo com N valores, ex.: 8 para
# lista_canais/grandeza_por_canal, que vêm de "8B"). Isso evita ter que
# escrever a atribuição por desempacotamento de tupla do jeito usual
# (ex.: "a, *b, c = tupla") -- que só permite UM '*' por atribuição, e este
# cabeçalho tem TRÊS campos que são, cada um, vários valores dentro do
# mesmo unpack (lista_canais, e agora também grandeza_por_canal e
# sonda_id_por_canal).
_CONTAGENS_CABECALHO_V1 = [1, 1, 1, 1, 1, 1, 1, 8, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
_CONTAGENS_CABECALHO_V2 = _CONTAGENS_CABECALHO_V1[:-1] + [8, ADS8688_MAX_CANAIS, 1]  # ...antes do header_crc32: +8 (grandeza) +8 (sonda) +1 (crc)
_CONTAGENS_CABECALHO_V3 = _CONTAGENS_CABECALHO_V2[:-1] + [8, 1]  # v2 + 8 bytes de faixa_adc_por_canal antes do crc
_CONTAGENS_CABECALHO_V4 = _CONTAGENS_CABECALHO_V3[:-1] + [1, 1, 1, 3, 1]  # v3 + 3 contadores + 3 atrasos antes do crc
_CONTAGENS_CABECALHO_V5 = _CONTAGENS_CABECALHO_V4[:-1] + [1, 1, 1, 1]  # v4 + versão, taxa medida e nº de buffers antes do crc
_CONTAGENS_CABECALHO_V6 = _CONTAGENS_CABECALHO_V5[:-1] + [1, 1, 1, 1, 1]  # v5 + os 4 campos da grade de tempo antes do crc
_CONTAGENS_CABECALHO_V7 = _CONTAGENS_CABECALHO_V6[:-1] + [1, 1, 1, 1]  # v6 + modo do SPI e as 2 divergências antes do crc
# v8: os 16 campos da v1 até total_amostras_gravadas, a descrição e 5 do sistema, os 17 da v7 de grandeza_por_canal a
# divergencias_fase_c, o título e 8 do sistema, e o crc.
_CONTAGENS_CABECALHO_V8 = (_CONTAGENS_CABECALHO_V1[:16] + [1] * 6 + _CONTAGENS_CABECALHO_V7[18:-1] + [1] * 9 + [1])

_TAMANHO_CAMPOS_V1 = struct.calcsize(_FORMATO_CABECALHO_V1)  # 408 bytes
_TAMANHO_CAMPOS_V2 = struct.calcsize(_FORMATO_CABECALHO_V2)  # 408 + 8 + 8*32 = 672 bytes
_TAMANHO_CAMPOS_V3 = struct.calcsize(_FORMATO_CABECALHO_V3)  # 672 + 8 = 680 bytes
_TAMANHO_CAMPOS_V4 = struct.calcsize(_FORMATO_CABECALHO_V4)  # 680 + 24 = 704 bytes
_TAMANHO_CAMPOS_V5 = struct.calcsize(_FORMATO_CABECALHO_V5)  # 704 + 32 + 8 + 4 = 748 bytes
_TAMANHO_CAMPOS_V6 = struct.calcsize(_FORMATO_CABECALHO_V6)  # 748 + 16 = 764 bytes
_TAMANHO_CAMPOS_V7 = struct.calcsize(_FORMATO_CABECALHO_V7)  # 764 + 12 = 776 bytes
_TAMANHO_CAMPOS_V8 = struct.calcsize(_FORMATO_CABECALHO_V8)  # 1024 bytes: sem padding
_OFFSET_HEADER_CRC32_V1 = _TAMANHO_CAMPOS_V1 - struct.calcsize("I")  # 404
_OFFSET_HEADER_CRC32_V2 = _TAMANHO_CAMPOS_V2 - struct.calcsize("I")  # 668
_OFFSET_HEADER_CRC32_V3 = _TAMANHO_CAMPOS_V3 - struct.calcsize("I")  # 676
_OFFSET_HEADER_CRC32_V4 = _TAMANHO_CAMPOS_V4 - struct.calcsize("I")  # 700
_OFFSET_HEADER_CRC32_V5 = _TAMANHO_CAMPOS_V5 - struct.calcsize("I")  # 744
_OFFSET_HEADER_CRC32_V6 = _TAMANHO_CAMPOS_V6 - struct.calcsize("I")  # 760
_OFFSET_HEADER_CRC32_V7 = _TAMANHO_CAMPOS_V7 - struct.calcsize("I")  # 772
_OFFSET_HEADER_CRC32_V8 = _TAMANHO_CAMPOS_V8 - struct.calcsize("I")  # 1020

# [16/11/2026] Os nomes dos campos da v8 e da extensão da v9, na ordem dos formatos (os da struct do ler_adc.c), com as
# contagens de cima: para reescrever campos de um cabeçalho (reescrever_campos), como faz o computador que fecha uma
# captura da saída contínua (saida_continua.py).
_NOMES_CABECALHO_V8 = (
    "magic", "versao_cabecalho", "tamanho_cabecalho", "timestamp_unix", "frequencia_hz", "auto_seq_mask", "num_canais",
    "lista_canais", "samples_per_buffer", "bytes_por_amostra", "pru_clock_hz", "sample_period_ticks",
    "primeira_amostra_descartada", "duracao_pedida_segundos", "blocos_gravados", "total_amostras_gravadas",
    "descricao", "kernel", "timestamp_ns", "relogio_sincronizado", "uptime_s", "carga_1min_milesimos",
    "grandeza_por_canal", "sonda_id_por_canal", "faixa_adc_por_canal", "amostras_atrasadas", "buffers_sobrescritos",
    "quadros_preambulo_ruim", "atraso_cs_iteracoes", "versao_firmware", "taxa_medida_hz", "buffers_ping_pong",
    "folga_minima_ciclos", "atraso_maximo_ciclos", "ciclos_rebase", "versao_protocolo_pru", "modo_spi",
    "divergencias_fase_a", "divergencias_fase_c", "titulo", "sistema_operacional", "placa", "disco_saida_total_kib",
    "disco_saida_livre_kib", "disco_saida_livre_fim_kib", "disco_programa_total_kib", "disco_programa_livre_kib",
    "memoria_disponivel_kib", "header_crc32")
_NOMES_EXTENSAO_V9 = (
    "crc32_amostras", "timestamp_fim_unix", "timestamp_fim_ns", "pior_bloco_ms", "duracao_monotonica_s", "id_captura",
    "hostname", "linha_de_comando", "ganho_por_canal", "codigo_minimo", "codigo_maximo", "amostras_saturadas",
    "media_codigos", "desvio_codigos")
_NOMES_RESERVA_V9 = ("fim_pelo_computador",)
assert len(_NOMES_CABECALHO_V8) == len(_CONTAGENS_CABECALHO_V8)
assert len(_NOMES_EXTENSAO_V9) == len(_CONTAGENS_EXTENSAO_V9)


def _consumir(campos_tupla: tuple, contagens: list[int]) -> list:
    """Divide 'campos_tupla' (a tupla plana devolvida por struct.unpack) em
    blocos, nos tamanhos dados por 'contagens' -- 1 devolve um valor
    escalar, N > 1 devolve uma tupla de N valores. Existe só para contornar
    a limitação do Python de aceitar no máximo um '*' por atribuição de
    tupla (ver comentário em _CONTAGENS_CABECALHO_V1, acima). O assert é o
    equivalente, em tempo de execução, à verificação de tamanho em tempo de
    COMPILAÇÃO que o lado C faz para o cabeçalho (verificacao_cabecalho_1024_bytes
    em ler_adc.c) -- pega uma dessincronização entre o format string e a
    lista de contagens antes que ela vire um bug silencioso mais adiante."""
    partes = []
    i = 0
    for n in contagens:
        partes.append(campos_tupla[i] if n == 1 else campos_tupla[i:i + n])
        i += n
    assert i == len(campos_tupla), (
        f"soma das contagens ({i}) não bate com o tamanho da tupla "
        f"({len(campos_tupla)}) -- format string do cabeçalho e lista de "
        f"contagens ficaram dessincronizados"
    )
    return partes


@dataclass(frozen=True)
class CabecalhoArquivo:
    """Metadados extraídos do cabeçalho de 1024 bytes de um '.bin' novo --
    ver ler_cabecalho() para como é construído a partir dos bytes brutos."""
    versao_cabecalho: int
    tamanho_cabecalho: int
    timestamp_unix: int
    frequencia_hz: int
    auto_seq_mask: int
    num_canais: int
    lista_canais: tuple[int, ...]
    samples_per_buffer: int
    bytes_por_amostra: int
    pru_clock_hz: int
    sample_period_ticks: int
    primeira_amostra_descartada: bool
    duracao_pedida_segundos: float
    blocos_gravados: int
    total_amostras_gravadas: int
    titulo: str
    descricao: str
    header_crc32: int
    crc32_valido: bool  # calculado por este script ao ler -- não é, em si, um campo do cabeçalho
    # [SONDA/GRANDEZA, v2] Ambos SEMPRE presentes (mesmo tamanho de
    # lista_canais), independente da versão do cabeçalho de origem: para um
    # '.bin' v1 (sem estes campos), ler_cabecalho() os preenche com o
    # padrão histórico -- GRANDEZA_PADRAO (tensão) em todo canal habilitado
    # e string vazia (nenhuma sonda) -- em vez de deixar quem usa esta
    # classe ter que checar a versão a cada acesso. Mesma indexação de
    # lista_canais: posição i descreve o canal lista_canais[i].
    grandeza_por_canal: tuple[int, ...]
    sonda_id_por_canal: tuple[str, ...]
    # [FAIXA DE ENTRADA, v3] Código de faixa (RANGE_SELn do ADS8688) com que
    # o ADC converteu cada canal -- mesma indexação de lista_canais. Em um
    # '.bin' v1/v2 (anterior ao registro da faixa) fica VAZIO: a faixa real
    # é desconhecida e quem usa deve cair no padrão histórico (ver
    # canais.resolver_faixas). Use faixa_adc_total_v_por_canal para os Volts.
    faixa_adc_codigo_por_canal: tuple[int, ...] = ()
    # [INTEGRIDADE, v4] Contados pela PRU durante a captura (ver memoria_pru.h). None em v1-v3: o firmware antigo não
    # media -- desconhecido, não "zero".
    amostras_atrasadas: int | None = None
    buffers_sobrescritos: int | None = None
    quadros_preambulo_ruim: int | None = None
    atraso_cs_iteracoes: tuple[int, ...] = ()       # (setup, hold, alto), iterações de 10 ns; () antes da v4
    # [v5] Qual build do ler_adc gravou ("" antes da v5: desconhecido) e a taxa total medida pelo relógio do ARM
    # (None antes da v5 ou se a captura teve menos de 2 blocos).
    versao_firmware: str = ""
    taxa_medida_hz: float | None = None
    buffers_ping_pong: int | None = None             # [v5] None antes: desconhecido (o firmware sempre usou 2)
    # [GRADE, v6] Publicados pela PRU (ver memoria_pru.h). None antes da v6: o firmware não media.
    folga_minima_ciclos: int | None = None
    atraso_maximo_ciclos: int | None = None
    ciclos_rebase: int | None = None
    versao_protocolo_pru: int | None = None
    # [SPI, v7] None antes da v7: o SPI era sempre o padrão.
    modo_spi: int | None = None
    divergencias_fase_a: int | None = None
    divergencias_fase_c: int | None = None
    # [SISTEMA, v8] A BeagleBone no início da captura (ler_sistema em ler_adc.c). "" e None antes da v8, ou quando o
    # ler_adc não conseguiu ler o campo.
    # [v9] A extensão. Os campos [final] (CRC, fim, pior bloco, duração e o sinal por canal) são None ou () antes da
    # v9 e numa captura que não chegou ao cabeçalho final (0 blocos).
    crc32_amostras: int | None = None                 # CRC-32 (zlib) das amostras: conferir_crc_das_amostras()
    timestamp_fim_unix: int | None = None             # o último bloco visto pronto (s, UTC)
    timestamp_fim_ns: int | None = None
    pior_bloco_ms: int | None = None                  # o bloco que mais demorou no ARM (cópia, CRC e gravação)
    duracao_monotonica_s: float | None = None         # de soltar a PRU ao último bloco, pelo relógio monotônico do ARM
    id_captura: str = ""                              # 32 dígitos hexadecimais; "" antes da v9
    hostname: str = ""
    linha_de_comando: str = ""
    ganho_por_canal: tuple[float | None, ...] = ()    # ler_adc --ganho, por posição de lista_canais; None = não declarado
    codigo_minimo_por_canal: tuple[int, ...] = ()     # o sinal de cada canal em todas as amostras, em códigos do ADC
    codigo_maximo_por_canal: tuple[int, ...] = ()
    amostras_saturadas_por_canal: tuple[int, ...] = ()
    media_codigos_por_canal: tuple[float, ...] = ()
    desvio_codigos_por_canal: tuple[float, ...] = ()
    # [v9, 16/11/2026, a reserva] A saída contínua que caiu: o fim (os campos [final]) foi escrito pelo computador, com
    # o que chegou; os contadores da PRU são os da última linha de progresso recebida.
    fim_pelo_computador: bool = False
    kernel: str = ""
    sistema_operacional: str = ""
    placa: str = ""
    timestamp_ns: int | None = None
    relogio_sincronizado: bool | None = None
    uptime_s: int | None = None
    carga_1min: float | None = None
    memoria_disponivel_kib: int | None = None
    disco_saida_total_kib: int | None = None
    disco_saida_livre_kib: int | None = None
    disco_saida_livre_fim_kib: int | None = None
    disco_programa_total_kib: int | None = None
    disco_programa_livre_kib: int | None = None

    @property
    def _folga_publicada(self) -> bool:
        """A v6 (firmware do T7f) só tinha a folga com a troca a partir de 2 blocos; desde a v7, a PRU a publica 5
        amostras depois de cada troca, e 1 bloco já a tem (com a troca). Antes de publicada, ela vale o período."""
        if self.folga_minima_ciclos is None:
            return False
        if self.versao_cabecalho < 7 and self.blocos_gravados < 2:
            return False
        return self.amostras_atrasadas != 0 or self.folga_minima_ciclos < self.sample_period_ticks

    @property
    def grade_exata(self) -> bool | None:
        """True quando a PRU garante que TODA amostra saiu no ciclo exato da grade (firmware de 22/10/2026 em diante:
        espera de precisão, nenhuma amostra atrasada e folga publicada). None quando não dá para saber: cabeçalho
        anterior à v6, ou a folga ainda não publicada (v6 com 1 bloco só)."""
        folga = self.folga_minima_ciclos
        if folga is None or not self._folga_publicada:
            return None
        return bool(self.amostras_atrasadas == 0 and folga < self.sample_period_ticks)

    @property
    def spi_rapido(self) -> bool:
        return bool(self.modo_spi)

    def descrever_spi(self, traduzir: Callable[[str], str] = _o_mesmo) -> str | None:
        """Uma frase sobre o SPI da captura (v7); None antes da v7."""
        if self.modo_spi is None:
            return None
        if self.modo_spi == 0:
            return traduzir("lento (~10,7 MHz; o padrão até 22/10/2026)")
        fase = ({1: "A (60 ns)", 2: "B (75 ns)", 3: "C (90 ns)"}.get(self.modo_spi)
                or traduzir("desconhecida ({})").format(self.modo_spi))
        return traduzir("rápido (~15,4 MHz), leitura da fase {} gravada; {} quadro(s) com a fase A diferente da B e {} "
                        "com a C").format(fase, self.divergencias_fase_a, self.divergencias_fase_c)

    @property
    def problemas_integridade(self) -> list[str]:
        """Frases (sem prefixo) para o que a PRU contou de errado nesta captura; vazio = nada (ou v1-v3)."""
        return self.descrever_problemas()

    def descrever_problemas(self, traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
        """O :attr:`problemas_integridade`, com a tradução de cada frase."""
        problemas = []
        if self.buffers_sobrescritos:
            problemas.append(traduzir("{} buffer(s) sobrescrito(s) antes de gravados: a captura tem amostras PERDIDAS "
                                      "(descontinuidade a cada um) -- refaça a captura").format(self.buffers_sobrescritos))
        if self.amostras_atrasadas:
            total = max(self.total_amostras_gravadas, 1)
            problemas.append(traduzir("{} amostra(s) ({} %) saíram depois do instante previsto: a PRU não acompanhou a "
                                      "taxa pedida e a taxa real é MENOR que os {} Hz do cabeçalho").format(
                self.amostras_atrasadas, f"{100 * self.amostras_atrasadas / total:.2g}", self.frequencia_hz))
        if self.quadros_preambulo_ruim:
            problemas.append(traduzir("{} quadro(s) SPI com ruído na linha SDO: essas amostras são suspeitas -- confira "
                                      "a ligação ADC <-> BeagleBone").format(self.quadros_preambulo_ruim))
        return problemas

    @property
    def faixa_adc_total_v_por_canal(self) -> tuple[float | None, ...]:
        """Fundo de escala TOTAL (V, pico a pico) de cada canal, na ordem de
        lista_canais -- o valor de ``--faixa`` com ``--formato uint16``.
        None onde a faixa é desconhecida (cabeçalho v1/v2, ou código fora da
        tabela de FAIXAS_ADC_TOTAL_V)."""
        if not self.faixa_adc_codigo_por_canal:
            return tuple(None for _ in self.lista_canais)
        return tuple(FAIXAS_ADC_TOTAL_V.get(codigo) for codigo in self.faixa_adc_codigo_por_canal)

    def faixa_total_v(self, posicao: int) -> float | None:
        """A faixa total (V) do canal na ``posicao`` de lista_canais, ou None (desconhecida, ou fora da lista)."""
        faixas = self.faixa_adc_total_v_por_canal
        faixa = faixas[posicao] if 0 <= posicao < len(faixas) else None
        return float(faixa) if faixa is not None else None

    @property
    def timestamp_iso_utc(self) -> str:
        """Representação legível de timestamp_unix. ⚠️ Reflete o relógio da
        BeagleBone no instante da captura -- a maioria das BeagleBones não
        tem RTC com bateria, então sem sincronização de rede (NTP) no
        momento da captura este valor pode estar incorreto (ex.: próximo
        de 1970). Um valor impossível (cabeçalho corrompido) vira um texto, não uma exceção."""
        try:
            return datetime.fromtimestamp(self.timestamp_unix, tz=timezone.utc).isoformat()
        except (OverflowError, OSError, ValueError):
            return f"inválido ({self.timestamp_unix})"

    @property
    def frequencia_pru_hz(self) -> float | None:
        """A taxa TOTAL que a PRU de fato gera: ``pru_clock_hz ÷ sample_period_ticks``. O ``ler_adc`` arredonda os
        ticks para inteiro, então ela difere da pedida quando 200 MHz ÷ taxa não é inteiro (102.400 Hz pedidos viram
        102.406,55 Hz, +64 ppm); confirmado em bancada a 0,02 ppm (T4, 19/10/2026). None sem os dois campos."""
        if self.pru_clock_hz <= 0 or self.sample_period_ticks <= 0:
            return None
        return self.pru_clock_hz / self.sample_period_ticks

    @property
    def atraso_de_amostragem_por_canal_s(self) -> tuple[float, ...]:
        """Quanto depois do primeiro canal cada canal é amostrado, em segundos, por posição de ``lista_canais``. O
        ADS8688 converte um canal por quadro, em sequência: o canal da posição k sai k ÷ (taxa total) depois do
        primeiro (2,5 µs por posição a 400 kS/s; 9,954 µs medidos contra 10,000 a 100 kS/s, T6b). Para comparar a fase
        de dois canais num componente de frequência f, desconte 360°·f·(diferença dos atrasos): em 50 kHz, 2,5 µs são
        45°. () sem a taxa no cabeçalho."""
        fs_total = self.frequencia_pru_hz or (float(self.frequencia_hz) if self.frequencia_hz > 0 else None)
        if fs_total is None:
            return ()
        return tuple(k / fs_total for k in range(self.num_canais))

    @property
    def duracao_real_segundos(self) -> float | None:
        """total_amostras_gravadas / frequencia_hz -- duração de fato
        capturada, para comparar com duracao_pedida_segundos (só preenchida
        quando --duracao foi usado no firmware). None se frequencia_hz == 0
        (não deveria acontecer na prática, mas evita divisão por zero)."""
        if self.frequencia_hz == 0:
            return None
        return self.total_amostras_gravadas / self.frequencia_hz

    def para_attrs_hdf5(self) -> dict[str, object]:
        """Achata os campos para um dict pronto para virar atributos HDF5 na
        raiz do arquivo -- h5py aceita escalares (int/float/str/bool) e
        arrays numpy diretamente como valor de atributo; só lista_canais
        precisa virar um array explícito (h5py não aceita tuplas Python)."""
        attrs = {
            "cabecalho_versao": self.versao_cabecalho,
            "cabecalho_tamanho_bytes": self.tamanho_cabecalho,
            "timestamp_unix": self.timestamp_unix,
            "timestamp_iso_utc": self.timestamp_iso_utc,
            "frequencia_hz": self.frequencia_hz,
            "auto_seq_mask": self.auto_seq_mask,
            "num_canais": self.num_canais,
            "lista_canais": np.array(self.lista_canais, dtype=np.uint8),
            "samples_per_buffer": self.samples_per_buffer,
            "bytes_por_amostra": self.bytes_por_amostra,
            "pru_clock_hz": self.pru_clock_hz,
            "sample_period_ticks": self.sample_period_ticks,
            "primeira_amostra_descartada": self.primeira_amostra_descartada,
            "duracao_pedida_segundos": self.duracao_pedida_segundos,
            "duracao_real_segundos": (
                self.duracao_real_segundos if self.duracao_real_segundos is not None else -1.0
            ),
            "blocos_gravados": self.blocos_gravados,
            "total_amostras_gravadas": self.total_amostras_gravadas,
            "titulo": self.titulo,
            "descricao": self.descricao,
            "header_crc32": self.header_crc32,
            "header_crc32_valido": self.crc32_valido,
            "grandeza_por_canal": np.array(self.grandeza_por_canal, dtype=np.uint8),
            "sonda_id_por_canal": np.array(self.sonda_id_por_canal, dtype="S32"),
        }
        if self.faixa_adc_codigo_por_canal:  # só v3+: a faixa de v1/v2 é desconhecida, não vale gravar um valor inventado
            attrs["faixa_adc_codigo_por_canal"] = np.array(self.faixa_adc_codigo_por_canal, dtype=np.uint8)
        if self.amostras_atrasadas is not None:  # só v4+: idem
            attrs["amostras_atrasadas"] = self.amostras_atrasadas
            attrs["buffers_sobrescritos"] = self.buffers_sobrescritos
            attrs["quadros_preambulo_ruim"] = self.quadros_preambulo_ruim
            attrs["atraso_cs_iteracoes"] = np.array(self.atraso_cs_iteracoes, dtype=np.uint32)
        if self.versao_cabecalho >= 5:  # só v5+
            attrs["versao_firmware"] = self.versao_firmware
            attrs["taxa_medida_hz"] = self.taxa_medida_hz if self.taxa_medida_hz is not None else -1.0
            attrs["buffers_ping_pong"] = self.buffers_ping_pong
        if self.folga_minima_ciclos is not None:  # só v6+
            attrs["folga_minima_ciclos"] = self.folga_minima_ciclos
            attrs["atraso_maximo_ciclos"] = self.atraso_maximo_ciclos
            attrs["ciclos_rebase"] = self.ciclos_rebase
            attrs["versao_protocolo_pru"] = self.versao_protocolo_pru
        if self.modo_spi is not None:  # só v7+
            attrs["modo_spi"] = self.modo_spi
            attrs["divergencias_fase_a"] = self.divergencias_fase_a
            attrs["divergencias_fase_c"] = self.divergencias_fase_c
        if self.atraso_de_amostragem_por_canal_s:      # os canais saem em sequência, não ao mesmo tempo
            attrs["atraso_de_amostragem_por_canal_s"] = np.array(self.atraso_de_amostragem_por_canal_s)
        if self.versao_cabecalho >= 9:  # só v9+; -1 = não gravado (a captura não chegou ao cabeçalho final)
            attrs["id_captura"] = self.id_captura
            attrs["hostname"] = self.hostname
            attrs["linha_de_comando"] = self.linha_de_comando
            # (o 'ganho_por_canal' do HDF5 é o ganho USADO na exportação; este é o declarado no ler_adc; 0 = não)
            attrs["ganho_declarado_por_canal"] = np.array([g if g is not None else 0.0 for g in self.ganho_por_canal])
            attrs["crc32_amostras"] = -1 if self.crc32_amostras is None else self.crc32_amostras
            attrs["timestamp_fim_unix"] = -1 if self.timestamp_fim_unix is None else self.timestamp_fim_unix
            attrs["timestamp_fim_ns"] = -1 if self.timestamp_fim_ns is None else self.timestamp_fim_ns
            attrs["pior_bloco_ms"] = -1 if self.pior_bloco_ms is None else self.pior_bloco_ms
            attrs["duracao_monotonica_s"] = -1.0 if self.duracao_monotonica_s is None else self.duracao_monotonica_s
            attrs["fim_pelo_computador"] = self.fim_pelo_computador
            if self.amostras_saturadas_por_canal:
                attrs["codigo_minimo_por_canal"] = np.array(self.codigo_minimo_por_canal, dtype=np.uint16)
                attrs["codigo_maximo_por_canal"] = np.array(self.codigo_maximo_por_canal, dtype=np.uint16)
                attrs["amostras_saturadas_por_canal"] = np.array(self.amostras_saturadas_por_canal, dtype=np.uint64)
                attrs["media_codigos_por_canal"] = np.array(self.media_codigos_por_canal)
                attrs["desvio_codigos_por_canal"] = np.array(self.desvio_codigos_por_canal)
        if self.versao_cabecalho >= 8:  # só v8+; -1 = o ler_adc não conseguiu ler
            attrs["kernel"] = self.kernel
            attrs["sistema_operacional"] = self.sistema_operacional
            attrs["placa"] = self.placa
            attrs["timestamp_ns"] = self.timestamp_ns
            attrs["relogio_sincronizado"] = -1 if self.relogio_sincronizado is None else int(self.relogio_sincronizado)
            attrs["carga_1min"] = -1.0 if self.carga_1min is None else self.carga_1min
            for nome in ("uptime_s", "memoria_disponivel_kib", "disco_saida_total_kib", "disco_saida_livre_kib",
                         "disco_saida_livre_fim_kib", "disco_programa_total_kib", "disco_programa_livre_kib"):
                valor = getattr(self, nome)
                attrs[nome] = -1 if valor is None else valor
        return attrs

    def descrever_sistema(self, traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
        """Linhas (sem prefixo) sobre a placa, o sistema, o relógio e o disco no início da captura (v8); vazio antes."""
        if self.versao_cabecalho < 8:
            return []

        def gib(kib: int | None) -> str:
            return "?" if kib is None else f"{kib / 2**20:.2f}"

        linhas = [traduzir("placa {} | {} | kernel {}").format(
            self.placa or "?", self.sistema_operacional or traduzir("sistema ?"), self.kernel or "?")]
        relogio = {True: traduzir("sincronizado (NTP)"), False: traduzir("NÃO sincronizado: a data pode estar errada"),
                   None: "?"}[self.relogio_sincronizado]
        ligada = "?" if self.uptime_s is None else f"{self.uptime_s // 3600} h {self.uptime_s % 3600 // 60:02d} min"
        carga = "?" if self.carga_1min is None else f"{self.carga_1min:.2f}"
        memoria = "?" if self.memoria_disponivel_kib is None else f"{self.memoria_disponivel_kib / 1024:.0f} MiB"
        linhas.append(traduzir("relógio {}; ligada há {}; carga do ARM {}; memória disponível {}").format(
            relogio, ligada, carga, memoria))
        fim = ("" if self.disco_saida_livre_fim_kib is None
               else traduzir(", {} no fim").format(gib(self.disco_saida_livre_fim_kib)))
        linhas.append(traduzir("disco da captura: {} de {} GiB livres no início{}; disco do ler_adc: {} de {} GiB "
                               "livres").format(gib(self.disco_saida_livre_kib), gib(self.disco_saida_total_kib), fim,
                                                gib(self.disco_programa_livre_kib), gib(self.disco_programa_total_kib)))
        return linhas

    def descrever_sinal_por_canal(self, traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
        """[v9] Uma linha por canal com o que o ler_adc mediu em todas as amostras, em volts no pino do ADC (e na
        grandeza física, se o ganho foi declarado na captura). Vazia antes da v9 ou sem o cabeçalho final."""
        linhas = []
        faixas = self.faixa_adc_total_v_por_canal
        for i, canal in enumerate(self.lista_canais[:len(self.amostras_saturadas_por_canal)]):
            faixa = faixas[i] if i < len(faixas) else None
            if faixa is None:
                continue
            lsb = faixa / 65536.0
            minimo = (self.codigo_minimo_por_canal[i] - 32768) * lsb
            maximo = (self.codigo_maximo_por_canal[i] - 32768) * lsb
            ganho = self.ganho_por_canal[i] if i < len(self.ganho_por_canal) else None
            fisico = (traduzir(" = {} pico a pico com o ganho {}").format(f"{(maximo - minimo) * ganho:.5g}",
                                                                           f"{ganho:g}") if ganho else "")
            linhas.append(traduzir("canal {}: de {} a {} V no pino ({} Vpp{}), média {} mV, {} mV rms sem o DC, {} "
                                   "saturada(s)").format(
                canal, f"{minimo:+.4f}", f"{maximo:+.4f}", f"{maximo - minimo:.4f}", fisico,
                f"{1e3 * (self.media_codigos_por_canal[i] - 32768) * lsb:+.2f}",
                f"{1e3 * self.desvio_codigos_por_canal[i] * lsb:.3f}", self.amostras_saturadas_por_canal[i]))
        return linhas

    def descrever_grade(self, traduzir: Callable[[str], str] = _o_mesmo) -> str | None:
        """Uma frase sobre o período entre amostras, do que a PRU publicou (v6); None antes da v6."""
        if self.folga_minima_ciclos is None:
            return None
        if not self._folga_publicada:
            return traduzir("folga não publicada (firmware do T7f: só a partir de 2 blocos)")
        if self.grade_exata:
            ticks = self.sample_period_ticks
            teto = (traduzir("; período constante até ~{} kS/s").format(
                f"{self.pru_clock_hz / (ticks - self.folga_minima_ciclos) / 1e3:.1f}") if self.pru_clock_hz > 0 else "")
            return traduzir("exata -- toda amostra no ciclo da grade, folga mínima {} ciclos ({} ns){}").format(
                self.folga_minima_ciclos, 5 * self.folga_minima_ciclos, teto)
        return traduzir("{} amostra(s) fora da grade, a pior {} ciclos ({} ns) atrasada").format(
            self.amostras_atrasadas, self.atraso_maximo_ciclos, 5 * (self.atraso_maximo_ciclos or 0))


def ler_cabecalho(caminho: Path) -> CabecalhoArquivo | None:
    """Lê e valida os primeiros 1024 bytes de 'caminho'.

    Retorna None quando o arquivo não parece ter esse cabeçalho -- menor
    que 1024 bytes, ou os 4 primeiros bytes não são o magic number "SHAN"
    (formato antigo do firmware, sem cabeçalho, ou não é um '.bin' do
    SH-Analyzer). None aqui NÃO é um erro: é o sinal para quem chama cair de
    volta no comportamento pré-cabeçalho (offset=0 no memmap, -f/--canais
    voltam a ser obrigatórios).

    Quando o magic bate mas o CRC-32 gravado não confere com o CRC
    recalculado sobre os 1024 bytes (mesma convenção do firmware: campo do
    CRC zerado antes de calcular -- ver ler_adc.c), o cabeçalho AINDA é
    retornado, com crc32_valido=False -- os campos podem estar parcialmente
    certos (só um byte pode ter sido corrompido), e cabe a quem usa decidir
    se confia ou prefere passar -f/--canais manualmente.

    [SONDA/GRANDEZA] A versão do formato (campo versao_cabecalho, os 4
    bytes logo após o magic) é lida ANTES do resto -- só ela decide qual
    format string de struct.unpack usar para o restante dos bytes. v1 (sem
    grandeza_por_canal/sonda_id_por_canal), v2 (com esses campos), v3 (mais
    faixa_adc_por_canal) e v4 (mais os contadores de integridade e os atrasos
    de CS) têm layouts diferentes a partir do byte 404 (v1 x v2), 668 (v2 x
    v3) e 676 (v3 x v4); tentar sempre desempacotar com o formato mais novo
    quebraria a leitura de um '.bin' antigo (o header_crc32 apareceria no
    lugar errado, entre muitas outras coisas). A v5 acrescenta a versão do
    firmware e a taxa medida pelo ARM no lugar do CRC da v4 (byte 700); a v6
    e a v7 seguem acrescentando antes do CRC. A v8 aumenta o título e a
    descrição e muda os dois de lugar (ver o comentário dos formatos). Uma
    versão maior que a suportada (formato futuro que este script ainda não
    conhece) é lida como a mais nova -- mais provável de funcionar
    parcialmente do que assumir uma versão antiga -- mas com aviso.
    """
    try:
        with open(caminho, "rb") as f:
            bruto = f.read(CABECALHO_TAMANHO_TOTAL)
            tamanho_total = _tamanho_total(bruto, caminho)
            bruto += f.read(tamanho_total - CABECALHO_TAMANHO_TOTAL)
    except FileNotFoundError:
        return None  # deixa o erro "arquivo não encontrado" aparecer mais tarde, no carregamento de verdade (carregar_amostras)
    return _interpretar(bruto, tamanho_total, caminho)


def interpretar_cabecalho(bruto: bytes, origem: object) -> CabecalhoArquivo | None:
    """O que :func:`ler_cabecalho` faz, sobre os bytes do cabeçalho já lidos: os do começo de um ``.bin``, ou o
    ``/cabecalho_bruto`` de um ``.h5`` do ``--export-hdf5``. ``origem`` só entra nas mensagens."""
    return _interpretar(bytes(bruto), _tamanho_total(bruto[:CABECALHO_TAMANHO_TOTAL], origem), origem)


def _tamanho_total(parte_fixa: bytes, origem: object) -> int:
    """O tamanho do cabeçalho inteiro pelos primeiros 1024 bytes: na v9 ele é maior que a parte fixa, e o tamanho está
    no próprio cabeçalho (byte 8); um valor que não é plausível vira o da v9, com aviso."""
    if len(parte_fixa) < CABECALHO_TAMANHO_TOTAL or parte_fixa[:4] != CABECALHO_MAGIC \
            or struct.unpack_from("<I", parte_fixa, 4)[0] < 9:
        return CABECALHO_TAMANHO_TOTAL
    (tamanho_total,) = struct.unpack_from("<I", parte_fixa, 8)
    if not (CABECALHO_TAMANHO_TOTAL + struct.calcsize(_FORMATO_EXTENSAO_V9) <= tamanho_total <= 1 << 20) \
            or tamanho_total % 2:
        log.warning(f"cabeçalho de '{origem}': tamanho {tamanho_total} bytes não é plausível para a "
                    f"versão 9; assumindo {CABECALHO_TAMANHO_V9}.")
        return CABECALHO_TAMANHO_V9
    return tamanho_total


def _interpretar(bruto: bytes, tamanho_total: int, caminho: object) -> CabecalhoArquivo | None:
    if len(bruto) < CABECALHO_TAMANHO_TOTAL:
        return None  # arquivo menor que 1 cabeçalho inteiro -- não pode ser o formato novo
    if bruto[:4] != CABECALHO_MAGIC:
        return None  # sem magic number -- arquivo legado (pré-cabeçalho) ou não é um '.bin' do SH-Analyzer

    # Peek: só magic (4 bytes) + versao_cabecalho (uint32 logo em seguida) --
    # o suficiente para decidir qual format string usar no restante.
    (versao_cabecalho,) = struct.unpack_from("<I", bruto, 4)

    if versao_cabecalho <= 1:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V1, _CONTAGENS_CABECALHO_V1, _OFFSET_HEADER_CRC32_V1
        tem_grandeza_sonda = False
        tem_faixa_adc = False
    elif versao_cabecalho == 2:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V2, _CONTAGENS_CABECALHO_V2, _OFFSET_HEADER_CRC32_V2
        tem_grandeza_sonda = True
        tem_faixa_adc = False
    elif versao_cabecalho == 3:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V3, _CONTAGENS_CABECALHO_V3, _OFFSET_HEADER_CRC32_V3
        tem_grandeza_sonda = True
        tem_faixa_adc = True
    elif versao_cabecalho == 4:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V4, _CONTAGENS_CABECALHO_V4, _OFFSET_HEADER_CRC32_V4
        tem_grandeza_sonda = True
        tem_faixa_adc = True
    elif versao_cabecalho == 5:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V5, _CONTAGENS_CABECALHO_V5, _OFFSET_HEADER_CRC32_V5
        tem_grandeza_sonda = True
        tem_faixa_adc = True
    elif versao_cabecalho == 6:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V6, _CONTAGENS_CABECALHO_V6, _OFFSET_HEADER_CRC32_V6
        tem_grandeza_sonda = True
        tem_faixa_adc = True
    elif versao_cabecalho == 7:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V7, _CONTAGENS_CABECALHO_V7, _OFFSET_HEADER_CRC32_V7
        tem_grandeza_sonda = True
        tem_faixa_adc = True
    else:
        formato, contagens, offset_crc = _FORMATO_CABECALHO_V8, _CONTAGENS_CABECALHO_V8, _OFFSET_HEADER_CRC32_V8
        tem_grandeza_sonda = True
        tem_faixa_adc = True
    tem_integridade = versao_cabecalho >= 4
    tem_versao_firmware = versao_cabecalho >= 5
    tem_grade = versao_cabecalho >= 6
    tem_spi = versao_cabecalho >= 7

    # Só versões MAIS NOVAS que a suportada são suspeitas: v1 e v2 são formatos
    # conhecidos (lidos acima) e não merecem aviso.
    if versao_cabecalho > CABECALHO_VERSAO_SUPORTADA:
        log.warning(
            f"cabeçalho de '{caminho}' está na versão "
            f"{versao_cabecalho}, mas este script só conhece até a "
            f"versão {CABECALHO_VERSAO_SUPORTADA}. Os campos abaixo podem "
            f"estar incompletos ou incorretos se o formato mudou."
        )

    tamanho_campos = struct.calcsize(formato)
    campos = struct.unpack(formato, bruto[:tamanho_campos])
    partes = _consumir(campos, contagens)

    # [v8] A descrição e o título trocaram de lugar com parte do sistema: volta à ordem da v7 (o título, a descrição e
    # os campos da v7) e separa o sistema, para os campos da v7 seguirem pelo mesmo caminho abaixo.
    sistema = None
    if versao_cabecalho >= 8:
        prefixo, regiao_a, meio, regiao_b, crc = partes[:16], partes[16:22], partes[22:39], partes[39:48], partes[48]
        (descricao_v8, *sistema_a), (titulo_v8, *sistema_b) = regiao_a, regiao_b
        partes = [*prefixo, titulo_v8, descricao_v8, *meio, crc]
        sistema = (*sistema_a, *sistema_b)

    faixa_adc_bytes = None
    integridade = (None, None, None, ())
    versao_firmware, taxa_medida_hz, buffers_ping_pong = "", None, None
    grade = (None, None, None, None)
    spi = (None, None, None)
    if tem_spi:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto,
            grandeza_bytes, sonda_id_bytes_lista, faixa_adc_bytes,
            atrasadas, sobrescritos, preambulo, atrasos_cs, versao_bruta, taxa_medida, buffers_ping_pong,
            folga, atraso_max, ciclos_rebase, protocolo, modo_spi, div_a, div_c, header_crc32,
        ) = partes
        integridade = (atrasadas, sobrescritos, preambulo, tuple(atrasos_cs))
        versao_firmware = versao_bruta.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        taxa_medida_hz = float(taxa_medida) if taxa_medida > 0 else None
        grade = (folga, atraso_max, ciclos_rebase, protocolo)
        spi = (modo_spi, div_a, div_c)
    elif tem_grade:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto,
            grandeza_bytes, sonda_id_bytes_lista, faixa_adc_bytes,
            atrasadas, sobrescritos, preambulo, atrasos_cs, versao_bruta, taxa_medida, buffers_ping_pong,
            folga, atraso_max, ciclos_rebase, protocolo, header_crc32,
        ) = partes
        integridade = (atrasadas, sobrescritos, preambulo, tuple(atrasos_cs))
        versao_firmware = versao_bruta.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        taxa_medida_hz = float(taxa_medida) if taxa_medida > 0 else None
        grade = (folga, atraso_max, ciclos_rebase, protocolo)
    elif tem_versao_firmware:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto,
            grandeza_bytes, sonda_id_bytes_lista, faixa_adc_bytes,
            atrasadas, sobrescritos, preambulo, atrasos_cs, versao_bruta, taxa_medida, buffers_ping_pong, header_crc32,
        ) = partes
        integridade = (atrasadas, sobrescritos, preambulo, tuple(atrasos_cs))
        versao_firmware = versao_bruta.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        taxa_medida_hz = float(taxa_medida) if taxa_medida > 0 else None
    elif tem_integridade:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto,
            grandeza_bytes, sonda_id_bytes_lista, faixa_adc_bytes,
            atrasadas, sobrescritos, preambulo, atrasos_cs, header_crc32,
        ) = partes
        integridade = (atrasadas, sobrescritos, preambulo, tuple(atrasos_cs))
    elif tem_faixa_adc:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto,
            grandeza_bytes, sonda_id_bytes_lista, faixa_adc_bytes, header_crc32,
        ) = partes
    elif tem_grandeza_sonda:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto,
            grandeza_bytes, sonda_id_bytes_lista, header_crc32,
        ) = partes
    else:
        (
            _magic, _versao, tamanho_cabecalho, timestamp_unix, frequencia_hz,
            auto_seq_mask, num_canais, lista_canais_bytes, samples_per_buffer,
            bytes_por_amostra, pru_clock_hz, sample_period_ticks,
            primeira_amostra_descartada, duracao_pedida_segundos, blocos_gravados,
            total_amostras_gravadas, titulo_bruto, descricao_bruto, header_crc32,
        ) = partes
        grandeza_bytes = None
        sonda_id_bytes_lista = None

    # CRC-32 recalculado sobre os 1024 bytes com o campo header_crc32 (no
    # offset correto PARA ESTA VERSÃO do formato) zerado -- mesmo algoritmo
    # (CRC-32/ISO-HDLC, polinômio 0xEDB88320) implementado bit a bit em
    # ler_adc.c; zlib.crc32 já é exatamente esse CRC, então não há motivo
    # para reimplementar manualmente aqui como foi feito em C (lá, a
    # reimplementação evitava puxar uma lib externa só para isso).
    bruto_para_crc = bytearray(bruto)
    bruto_para_crc[offset_crc:offset_crc + 4] = b"\x00\x00\x00\x00"
    crc_recalculado = zlib.crc32(bruto_para_crc)
    crc32_valido = (crc_recalculado == header_crc32)

    # titulo/descricao são strings estilo C dentro de um buffer de tamanho
    # fixo: o conteúdo de verdade termina no primeiro '\0', o resto é
    # zero-padding (nunca lixo -- o firmware sempre zera a struct inteira
    # antes de preencher os campos, ver ler_adc.c). errors="replace" em vez
    # de deixar estourar: um decode UTF-8 inválido aqui só afetaria texto
    # descritivo não-crítico, não os campos numéricos que definem como as
    # AMOSTRAS devem ser interpretadas -- não vale abortar o programa
    # inteiro por causa do título.
    titulo = titulo_bruto.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
    descricao = descricao_bruto.split(b"\x00", 1)[0].decode("utf-8", errors="replace")

    lista_canais = tuple(lista_canais_bytes[:num_canais])

    # [SONDA/GRANDEZA] v1 não tem estes campos -- preenche com o padrão
    # histórico (todo canal habilitado = tensão, nenhuma sonda) em vez de
    # None, para quem usa CabecalhoArquivo não precisar checar a versão a
    # cada acesso (ver docstring do dataclass). v2 usa os bytes lidos de
    # verdade, na mesma indexação por posição de lista_canais.
    if tem_grandeza_sonda:
        assert grandeza_bytes is not None and sonda_id_bytes_lista is not None   # v2 em diante: lidos acima
        grandeza_por_canal = tuple(grandeza_bytes[:num_canais])
        sonda_id_por_canal = tuple(
            bruto_id.split(b"\x00", 1)[0].decode("ascii", errors="replace")
            for bruto_id in sonda_id_bytes_lista[:num_canais]
        )
    else:
        grandeza_por_canal = tuple(GRANDEZA_PADRAO for _ in range(num_canais))
        sonda_id_por_canal = tuple("" for _ in range(num_canais))

    # [FAIXA DE ENTRADA, v3] v1/v2 não registram a faixa: tupla vazia =
    # "desconhecida" (inventar um código aqui faria o Python afirmar uma faixa
    # que ninguém garantiu).
    faixa_adc_codigo_por_canal = (tuple(faixa_adc_bytes[:num_canais])
                                  if tem_faixa_adc and faixa_adc_bytes is not None else ())

    campos_sistema = _campos_do_sistema(sistema) if sistema is not None else {}
    # [v9] A extensão, do byte 1024 em diante (se o arquivo foi cortado dentro do cabeçalho, fica sem ela e o CRC acusa).
    campos_extensao: dict[str, Any] = {}
    if versao_cabecalho >= 9 and len(bruto) >= CABECALHO_TAMANHO_TOTAL + struct.calcsize(_FORMATO_EXTENSAO_V9):
        campos_extensao = _campos_da_extensao(
            _consumir(struct.unpack_from(_FORMATO_EXTENSAO_V9, bruto, CABECALHO_TAMANHO_TOTAL), _CONTAGENS_EXTENSAO_V9),
            num_canais, blocos_gravados > 0)
    if versao_cabecalho >= 9 and len(bruto) >= _OFFSET_RESERVA_V9 + struct.calcsize(_FORMATO_RESERVA_V9):
        (fim_pelo_computador,) = struct.unpack_from(_FORMATO_RESERVA_V9, bruto, _OFFSET_RESERVA_V9)
        campos_extensao["fim_pelo_computador"] = fim_pelo_computador == 1
    # O deslocamento das amostras: até a v8 o cabeçalho tem sempre 1024 bytes (um campo corrompido não pode mudar isso).
    tamanho_cabecalho = tamanho_total if versao_cabecalho >= 9 else CABECALHO_TAMANHO_TOTAL

    return CabecalhoArquivo(
        versao_cabecalho=versao_cabecalho,
        tamanho_cabecalho=tamanho_cabecalho,
        timestamp_unix=timestamp_unix,
        frequencia_hz=frequencia_hz,
        auto_seq_mask=auto_seq_mask,
        num_canais=num_canais,
        lista_canais=lista_canais,
        samples_per_buffer=samples_per_buffer,
        bytes_por_amostra=bytes_por_amostra,
        pru_clock_hz=pru_clock_hz,
        sample_period_ticks=sample_period_ticks,
        primeira_amostra_descartada=bool(primeira_amostra_descartada),
        duracao_pedida_segundos=duracao_pedida_segundos,
        blocos_gravados=blocos_gravados,
        total_amostras_gravadas=total_amostras_gravadas,
        titulo=titulo,
        descricao=descricao,
        header_crc32=header_crc32,
        crc32_valido=crc32_valido,
        grandeza_por_canal=grandeza_por_canal,
        sonda_id_por_canal=sonda_id_por_canal,
        faixa_adc_codigo_por_canal=faixa_adc_codigo_por_canal,
        amostras_atrasadas=integridade[0],
        buffers_sobrescritos=integridade[1],
        quadros_preambulo_ruim=integridade[2],
        atraso_cs_iteracoes=integridade[3],
        versao_firmware=versao_firmware,
        taxa_medida_hz=taxa_medida_hz,
        buffers_ping_pong=buffers_ping_pong,
        folga_minima_ciclos=grade[0],
        atraso_maximo_ciclos=grade[1],
        ciclos_rebase=grade[2],
        versao_protocolo_pru=grade[3],
        modo_spi=spi[0],
        divergencias_fase_a=spi[1],
        divergencias_fase_c=spi[2],
        **campos_extensao,
        **campos_sistema,
    )


def reescrever_campos(bruto: bytes, *, fixa: dict | None = None, extensao: dict | None = None,
                     reserva: dict | None = None) -> bytes:
    """Os bytes de um cabeçalho v9 com campos trocados e o CRC do cabeçalho refeito (o campo zerado no cálculo, como no
    ler_adc). Os campos têm os nomes da struct do ``ler_adc.c`` (``_NOMES_CABECALHO_V8``, ``_NOMES_EXTENSAO_V9``,
    ``_NOMES_RESERVA_V9``); um de vários valores (os por canal) recebe uma sequência, e o que faltar até o tamanho dele
    fica zerado, como o ``ler_adc`` deixa os canais que não usa. ``ValueError`` num cabeçalho que não é v9 ou num nome
    que não existe."""
    novo = bytearray(bruto)
    if len(novo) < CABECALHO_TAMANHO_V9 or novo[:4] != CABECALHO_MAGIC or struct.unpack_from("<I", novo, 4)[0] < 9:
        raise ValueError("reescrever_campos: o cabeçalho não é v9 (4096 bytes, magic SHAN)")
    tamanho = struct.unpack_from("<I", novo, 8)[0]
    partes = ((fixa, _FORMATO_CABECALHO_V8, _NOMES_CABECALHO_V8, _CONTAGENS_CABECALHO_V8, 0),
              (extensao, _FORMATO_EXTENSAO_V9, _NOMES_EXTENSAO_V9, _CONTAGENS_EXTENSAO_V9, CABECALHO_TAMANHO_TOTAL),
              (reserva, _FORMATO_RESERVA_V9, _NOMES_RESERVA_V9, [1], _OFFSET_RESERVA_V9))
    for novos, formato, nomes, contagens, offset in partes:
        if not novos:
            continue
        valores = list(struct.unpack_from(formato, novo, offset))
        posicao, inicio = {}, 0
        for nome, n in zip(nomes, contagens):
            posicao[nome], inicio = (inicio, n), inicio + n
        for nome, valor in novos.items():
            if nome not in posicao:
                raise ValueError(f"reescrever_campos: campo desconhecido '{nome}'")
            i, n = posicao[nome]
            if n == 1:
                valores[i] = valor
            else:
                valor = list(valor)
                if len(valor) > n:
                    raise ValueError(f"reescrever_campos: '{nome}' tem {n} valores, e vieram {len(valor)}")
                valores[i:i + n] = valor + [type(valores[i])(0)] * (n - len(valor))
        struct.pack_into(formato, novo, offset, *valores)
    struct.pack_into("<I", novo, _OFFSET_HEADER_CRC32_V8, 0)
    struct.pack_into("<I", novo, _OFFSET_HEADER_CRC32_V8, zlib.crc32(bytes(novo[:tamanho])))
    return bytes(novo)


def _campos_da_extensao(partes: list, num_canais: int, tem_final: bool) -> dict[str, Any]:
    """Os campos da extensão da v9 (na ordem do arquivo) para o CabecalhoArquivo. ``tem_final``: o cabeçalho final foi
    reescrito (há blocos gravados); sem ele, os campos [final] estão zerados e viram None ou ()."""
    (crc, fim_s, fim_ns, pior_ms, duracao, id_captura, hostname, comando,
     ganhos, minimos, maximos, saturadas, medias, desvios) = partes

    def texto(bruto: bytes) -> str:
        return bruto.split(b"\x00", 1)[0].decode("utf-8", errors="replace")

    campos: dict[str, object] = {
        "id_captura": id_captura.hex(),
        "hostname": texto(hostname),
        "linha_de_comando": texto(comando),
        "ganho_por_canal": tuple(float(g) if g > 0 else None for g in ganhos[:num_canais]),
    }
    if tem_final:
        campos.update(
            crc32_amostras=crc, timestamp_fim_unix=fim_s, timestamp_fim_ns=fim_ns, pior_bloco_ms=pior_ms,
            duracao_monotonica_s=float(duracao),
            codigo_minimo_por_canal=tuple(minimos[:num_canais]), codigo_maximo_por_canal=tuple(maximos[:num_canais]),
            amostras_saturadas_por_canal=tuple(saturadas[:num_canais]),
            media_codigos_por_canal=tuple(float(m) for m in medias[:num_canais]),
            desvio_codigos_por_canal=tuple(float(d) for d in desvios[:num_canais]),
        )
    return campos


def conferir_crc_das_amostras(caminho: Path, cabecalho: CabecalhoArquivo, *,
                              progresso: Callable[[float], None] | None = None,
                              cancelado: Callable[[], bool] | None = None) -> bool | None:
    """True se as amostras de 'caminho' têm o CRC-32 gravado no cabeçalho (v9), False se não têm (o arquivo foi
    corrompido, truncado ou editado depois da captura) e None se o cabeçalho não traz o CRC (até a v8, ou uma captura
    que não chegou ao cabeçalho final). Lê o arquivo em blocos: memória constante, ~1 s por GiB.

    Para quem mostra o andamento (a interface): ``progresso(fração)`` é chamado a cada bloco de 16 MiB, e um
    ``cancelado()`` verdadeiro interrompe a leitura, devolvendo None (quem cancelou sabe que cancelou)."""
    if cabecalho.crc32_amostras is None:
        return None
    total = restam = cabecalho.total_amostras_gravadas * max(cabecalho.bytes_por_amostra, 1)
    crc = 0
    with open(caminho, "rb") as f:
        f.seek(cabecalho.tamanho_cabecalho)
        while restam > 0:
            if cancelado is not None and cancelado():
                return None
            bloco = f.read(min(restam, 1 << 24))
            if not bloco:
                return False                        # menos amostras que as do cabeçalho
            crc = zlib.crc32(bloco, crc)
            restam -= len(bloco)
            if progresso is not None:
                progresso(1.0 - restam / total)
    return crc == cabecalho.crc32_amostras


def _campos_do_sistema(sistema: tuple) -> dict[str, Any]:
    """Os campos do sistema da v8 (na ordem do arquivo) para o CabecalhoArquivo; VALOR_DESCONHECIDO vira None."""
    (kernel, ns, relogio, uptime, carga,                          # depois da descrição
     sistema_operacional, placa, saida_total, saida_livre, saida_livre_fim,  # depois do título
     programa_total, programa_livre, memoria) = sistema

    def texto(bruto: bytes) -> str:
        return bruto.split(b"\x00", 1)[0].decode("ascii", errors="replace")

    def numero(valor: int) -> int | None:
        return None if valor == VALOR_DESCONHECIDO else valor

    return {
        "kernel": texto(kernel),
        "sistema_operacional": texto(sistema_operacional),
        "placa": texto(placa),
        "timestamp_ns": ns,
        "relogio_sincronizado": None if relogio == VALOR_DESCONHECIDO else bool(relogio),
        "uptime_s": numero(uptime),
        "carga_1min": None if carga == VALOR_DESCONHECIDO else carga / 1000.0,
        "memoria_disponivel_kib": numero(memoria),
        "disco_saida_total_kib": numero(saida_total),
        "disco_saida_livre_kib": numero(saida_livre),
        "disco_saida_livre_fim_kib": numero(saida_livre_fim),
        "disco_programa_total_kib": numero(programa_total),
        "disco_programa_livre_kib": numero(programa_livre),
    }


def imprimir_resumo_cabecalho(cabecalho: CabecalhoArquivo) -> None:
    """Bloco de resumo impresso no console quando um cabeçalho válido é
    encontrado -- visão rápida de proveniência/integridade antes de entrar
    na análise em si."""
    log.info(f"Versão de cabeçalho: {cabecalho.versao_cabecalho}")
    if not cabecalho.crc32_valido:
        log.warning(
            "CRC-32 do cabeçalho NÃO confere -- os campos abaixo podem "
            "estar corrompidos/incompletos. Considere passar -f/--canais "
            "manualmente se algum valor parecer estranho."
        )
    if cabecalho.versao_firmware:
        log.info(f"  Firmware: {cabecalho.versao_firmware}")
    for linha in cabecalho.descrever_sistema():
        log.info(f"  BeagleBone: {linha}")
    if cabecalho.id_captura:
        log.info(f"  Captura {cabecalho.id_captura[:8]}-{cabecalho.id_captura[8:]}"
                 + (f" em '{cabecalho.hostname}'" if cabecalho.hostname else "")
                 + (f": ler_adc {cabecalho.linha_de_comando}" if cabecalho.linha_de_comando else ""))
    if cabecalho.fim_pelo_computador:
        log.info("  Fim escrito pelo computador: a saída contínua caiu, e a captura vai até o último bloco que chegou "
                 "inteiro (os contadores da PRU são os da última linha de progresso recebida)")
    if cabecalho.titulo:
        log.info(f"  Título: {cabecalho.titulo}")
    if cabecalho.descricao:
        log.info(f"  Descrição: {cabecalho.descricao}")
    log.info(
        f"  Capturado em: {cabecalho.timestamp_iso_utc} "
        f"(epoch {cabecalho.timestamp_unix})"
    )
    fs_pru = cabecalho.frequencia_pru_hz
    gerada = ""
    if fs_pru is not None and cabecalho.frequencia_hz > 0 and fs_pru != cabecalho.frequencia_hz:
        gerada = (f" (a PRU gera {fs_pru:.2f} Hz = {cabecalho.sample_period_ticks} ticks, "
                  f"{(fs_pru / cabecalho.frequencia_hz - 1) * 1e6:+.1f} ppm)")
    log.info(f"  Frequência: {cabecalho.frequencia_hz} Hz total{gerada} | canais: {list(cabecalho.lista_canais)}")
    atrasos = cabecalho.atraso_de_amostragem_por_canal_s
    if len(atrasos) > 1:
        log.info("  Canais amostrados em sequência, não ao mesmo tempo: "
                 + ", ".join(f"canal {c} a +{1e6 * a:.3f} µs" for c, a in zip(cabecalho.lista_canais, atrasos))
                 + " (desconte 360°·f·Δt ao comparar fases entre canais)")
    if cabecalho.samples_per_buffer > 0 and cabecalho.num_canais > 0:
        n_buf = cabecalho.buffers_ping_pong
        por_bloco = (f"; cada bloco dura {cabecalho.samples_per_buffer / (fs_pru or cabecalho.frequencia_hz):.3f} s"
                     if (fs_pru or cabecalho.frequencia_hz) else "")
        log.info(f"  Ping-pong: {n_buf if n_buf is not None else 2} buffers de {cabecalho.samples_per_buffer} amostras "
                 f"brutas ({cabecalho.samples_per_buffer * max(cabecalho.bytes_por_amostra, 1) / 2**20:.1f} MiB cada; "
                 f"{cabecalho.samples_per_buffer // cabecalho.num_canais} por canal{por_bloco})"
                 + ("" if n_buf is not None else " -- o nº de buffers só é gravado desde a v5; o firmware sempre usou 2"))
    if cabecalho.taxa_medida_hz is not None and fs_pru:
        log.info(f"  Taxa medida pelo ARM: {cabecalho.taxa_medida_hz:.0f} Hz "
                 f"({(cabecalho.taxa_medida_hz / fs_pru - 1) * 100:+.3f} % da que a PRU gera; o relógio do ARM tem "
                 f"até 2 ms de atraso em cada ponta)")
    grade = cabecalho.descrever_grade()
    if grade:
        log.info(f"  Grade de tempo (PRU): {grade}")
    if cabecalho.modo_spi is not None:
        log.info(f"  SPI: {cabecalho.descrever_spi()}")
    if cabecalho.versao_cabecalho >= 2:
        partes = []
        for canal, grandeza, sonda_id in zip(
            cabecalho.lista_canais, cabecalho.grandeza_por_canal, cabecalho.sonda_id_por_canal
        ):
            nome = NOMES_GRANDEZA.get(grandeza, f"desconhecida ({grandeza})")
            partes.append(f"canal {canal}: {nome}" + (f" (sonda: {sonda_id})" if sonda_id else ""))
        log.info("  Grandeza/sonda por canal: " + " | ".join(partes))
    if cabecalho.faixa_adc_codigo_por_canal:
        partes = []
        for canal, codigo, total_v in zip(
            cabecalho.lista_canais, cabecalho.faixa_adc_codigo_por_canal, cabecalho.faixa_adc_total_v_por_canal
        ):
            partes.append(f"canal {canal}: ±{total_v / 2:g} V" if total_v is not None
                          else f"canal {canal}: código {codigo} (desconhecido)")
        log.info("  Faixa de entrada do ADC por canal: " + " | ".join(partes))
    if cabecalho.atraso_cs_iteracoes and tuple(cabecalho.atraso_cs_iteracoes) != ATRASOS_CS_PADRAO:
        log.info("  Esperas do CS na PRU: " + "/".join(str(a) for a in cabecalho.atraso_cs_iteracoes)
                 + " iterações de 10 ns (o padrão do firmware é "
                 + "/".join(str(a) for a in ATRASOS_CS_PADRAO) + ", o mínimo do datasheet, desde 21/10/2026)")
    for problema in cabecalho.problemas_integridade:
        log.warning(f"integridade da captura: {problema}.")
    # [v9] O sinal de cada canal, medido pelo ler_adc em TODAS as amostras, e a saturação.
    for linha in cabecalho.descrever_sinal_por_canal():
        log.info(f"  Sinal do {linha}")
    for canal, saturadas in zip(cabecalho.lista_canais, cabecalho.amostras_saturadas_por_canal):
        if saturadas:
            log.warning(f"o canal {canal} SATUROU em {saturadas} amostra(s) (códigos 0 ou 65535): o que passa do fundo "
                        f"de escala foi cortado, e o espectro ganha harmônicos que não existem no sinal.")
    if cabecalho.duracao_monotonica_s is not None and cabecalho.pior_bloco_ms is not None:
        log.info(f"  ARM: {cabecalho.duracao_monotonica_s:.3f} s da largada ao último bloco; o bloco mais lento levou "
                 f"{cabecalho.pior_bloco_ms} ms (cópia, CRC e gravação)")
    if cabecalho.total_amostras_gravadas > 0:
        duracao_real = cabecalho.duracao_real_segundos
        texto_duracao = f"{duracao_real:.3f} s reais" if duracao_real is not None else "duração real desconhecida"
        texto_pedida = (
            f" (pedida: {cabecalho.duracao_pedida_segundos:.3f} s)"
            if cabecalho.duracao_pedida_segundos > 0 else ""
        )
        log.info(
            f"  {cabecalho.blocos_gravados} bloco(s), "
            f"{cabecalho.total_amostras_gravadas} amostra(s) brutas -- {texto_duracao}{texto_pedida}"
        )
    else:
        log.info(
            "  blocos_gravados/total_amostras_gravadas = 0 -- captura "
            "provavelmente interrompida antes da atualização final do "
            "cabeçalho (os dados de amostra em si não são afetados por isso)."
        )


def contar_amostras_arquivo_bin(caminho: Path, formato: str, offset: int) -> int:
    """Conta quantas amostras cabem no arquivo depois de 'offset' bytes, só
    pelo tamanho em disco (sem abrir memmap) -- usado nas checagens de
    consistência contra o cabeçalho, antes de efetivamente carregar os
    dados."""
    tamanho_bytes = caminho.stat().st_size
    itemsize = FORMATOS_NUMPY[formato].itemsize
    return max(0, tamanho_bytes - offset) // itemsize


def conferir_consistencia_cabecalho(cabecalho: CabecalhoArquivo, canais: list[int],
                                     canais_veio_do_cabecalho: bool,
                                     n_amostras_no_arquivo: int, formato: str) -> None:
    """Confere os metadados do cabeçalho contra o que foi de fato
    fornecido/carregado. A checagem de --canais só roda quando --canais foi
    informado explicitamente (comparar o cabeçalho contra ele mesmo seria
    tautológico); as outras duas (total de amostras, bytes por amostra)
    sempre rodam."""
    if not canais_veio_do_cabecalho:
        if len(canais) != cabecalho.num_canais:
            raise ErroSHAN(
                f"--canais tem {len(canais)} canal(is) ({canais}), mas "
                f"o cabeçalho da captura registra {cabecalho.num_canais} "
                f"canal(is) ({list(cabecalho.lista_canais)}). Isso não é só "
                f"um rótulo errado -- a CONTAGEM de canais define o passo da "
                f"desintercalação; usar a contagem errada embaralha todos os "
                f"canais entre si. Ajuste --canais para ter "
                f"{cabecalho.num_canais} entrada(s), ou omita a flag para "
                f"usar os canais do cabeçalho automaticamente."
            )
        if tuple(canais) != cabecalho.lista_canais:
            log.warning(
                f"--canais {canais} tem a mesma quantidade de canais "
                f"do cabeçalho, mas números diferentes de "
                f"{list(cabecalho.lista_canais)} -- a desintercalação em si "
                f"fica correta (mesma contagem), mas os RÓTULOS de canal no "
                f"gráfico/CSV/HDF5 vão descrever fisicamente canais "
                f"diferentes dos usados na captura."
            )

    if cabecalho.total_amostras_gravadas > 0 and n_amostras_no_arquivo != cabecalho.total_amostras_gravadas:
        log.warning(
            f"o cabeçalho registra {cabecalho.total_amostras_gravadas} "
            f"amostra(s) brutas gravadas, mas o arquivo tem "
            f"{n_amostras_no_arquivo} amostra(s) após o cabeçalho -- pode "
            f"estar truncado, concatenado com outro arquivo, ou algo além do "
            f"esperado."
        )

    bytes_formato = FORMATOS_NUMPY[formato].itemsize
    if cabecalho.bytes_por_amostra != 0 and cabecalho.bytes_por_amostra != bytes_formato:
        log.warning(
            f"o cabeçalho registra {cabecalho.bytes_por_amostra} "
            f"byte(s) por amostra, mas --formato {formato} interpreta cada "
            f"amostra como {bytes_formato} byte(s) -- os dados podem ser "
            f"lidos incorretamente."
        )
