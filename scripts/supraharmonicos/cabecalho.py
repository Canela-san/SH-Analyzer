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

import json
import logging
import struct
import zlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from . import formato_shan as shan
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
CABECALHO_TAMANHO_V9 = 4096  # CABECALHO_TAMANHO_TOTAL em firmware/ler_adc.c
CABECALHO_ID_TAMANHO = 16  # [v9] os mesmos nomes em firmware/ler_adc.c
CABECALHO_HOSTNAME_TAMANHO = 32
CABECALHO_COMANDO_TAMANHO = 512
CABECALHO_VERSAO_SUPORTADA = 9  # versão mais recente do FORMATO do cabeçalho que este script sabe interpretar

# [SONDA/GRANDEZA] Tamanho fixo (bytes, incluindo terminador nulo) do id de
# sonda por canal na v2 do cabeçalho -- precisa bater com
# CABECALHO_SONDA_ID_TAMANHO em firmware/ler_adc.c (mesma situação de
# ADS8688_MAX_CANAIS: sincronia manual, sem arquivo de constantes
# compartilhado entre C e Python).
CABECALHO_SONDA_ID_TAMANHO = 32
CABECALHO_VERSAO_FIRMWARE_TAMANHO = 32  # [v5] CABECALHO_VERSAO_FIRMWARE_TAMANHO em firmware/ler_adc.c
# [v8] Os mesmos nomes em firmware/ler_adc.c. Até a v7, o título tinha 64 bytes e a descrição 256.
CABECALHO_TITULO_TAMANHO = 128
CABECALHO_DESCRICAO_TAMANHO = 272
CABECALHO_KERNEL_TAMANHO = 32
CABECALHO_SISTEMA_TAMANHO = 64
CABECALHO_PLACA_TAMANHO = 32
VALOR_DESCONHECIDO = 0xFFFFFFFF  # [v8] num campo numérico do sistema: o ler_adc não conseguiu ler
# As esperas do CS (setup, hold, alto) que o firmware usa sem --atraso-cs, desde 21/10/2026: ATRASO_CS_*_PADRAO em
# firmware/memoria_pru.h (tests/firmware/test_contrato_firmware.py confere). Até então eram 200/100/100.
ATRASOS_CS_PADRAO = (3, 1, 3)

# Os formatos de cada versão saem da tabela de campos (formato_shan.py, EST-05): os nomes abaixo são os de antes da
# tabela, que os testes do contrato com o firmware (tests/firmware/test_contrato_firmware.py) e o agente da placa conferem.
(
    _FORMATO_CABECALHO_V1,
    _FORMATO_CABECALHO_V2,
    _FORMATO_CABECALHO_V3,
    _FORMATO_CABECALHO_V4,
    _FORMATO_CABECALHO_V5,
    _FORMATO_CABECALHO_V6,
    _FORMATO_CABECALHO_V7,
    _FORMATO_CABECALHO_V8,
) = (shan.formato(shan.LEIAUTES[v]) for v in range(1, 9))
(
    _CONTAGENS_CABECALHO_V1,
    _CONTAGENS_CABECALHO_V2,
    _CONTAGENS_CABECALHO_V3,
    _CONTAGENS_CABECALHO_V4,
    _CONTAGENS_CABECALHO_V5,
    _CONTAGENS_CABECALHO_V6,
    _CONTAGENS_CABECALHO_V7,
    _CONTAGENS_CABECALHO_V8,
) = (shan.contagens(shan.LEIAUTES[v]) for v in range(1, 9))
(
    _TAMANHO_CAMPOS_V1,
    _TAMANHO_CAMPOS_V2,
    _TAMANHO_CAMPOS_V3,
    _TAMANHO_CAMPOS_V4,
    _TAMANHO_CAMPOS_V5,
    _TAMANHO_CAMPOS_V6,
    _TAMANHO_CAMPOS_V7,
    _TAMANHO_CAMPOS_V8,
) = (shan.tamanho(shan.LEIAUTES[v]) for v in range(1, 9))
# O CRC é sempre o último campo da parte fixa: 404, 668, 676, 700, 744, 760, 772 e 1020.
(
    _OFFSET_HEADER_CRC32_V1,
    _OFFSET_HEADER_CRC32_V2,
    _OFFSET_HEADER_CRC32_V3,
    _OFFSET_HEADER_CRC32_V4,
    _OFFSET_HEADER_CRC32_V5,
    _OFFSET_HEADER_CRC32_V6,
    _OFFSET_HEADER_CRC32_V7,
    _OFFSET_HEADER_CRC32_V8,
) = (shan.posicao(shan.LEIAUTES[v], "header_crc32") for v in range(1, 9))
_FORMATO_EXTENSAO_V9 = shan.formato(shan.EXTENSAO_V9)
_CONTAGENS_EXTENSAO_V9 = shan.contagens(shan.EXTENSAO_V9)
_FORMATO_RESERVA_V9 = shan.formato(shan.RESERVA_V9)
_OFFSET_RESERVA_V9 = CABECALHO_TAMANHO_TOTAL + struct.calcsize(_FORMATO_EXTENSAO_V9)  # 1900
_NOMES_CABECALHO_V8 = tuple(c.nome for c in shan.LEIAUTES[8])
_NOMES_EXTENSAO_V9 = tuple(c.nome for c in shan.EXTENSAO_V9)
_NOMES_RESERVA_V9 = tuple(c.nome for c in shan.RESERVA_V9)
assert shan.N == ADS8688_MAX_CANAIS, "a tabela do formato e as constantes discordam do número de canais"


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
    atraso_cs_iteracoes: tuple[int, ...] = ()  # (setup, hold, alto), iterações de 10 ns; () antes da v4
    # [v5] Qual build do ler_adc gravou ("" antes da v5: desconhecido) e a taxa total medida pelo relógio do ARM
    # (None antes da v5 ou se a captura teve menos de 2 blocos).
    versao_firmware: str = ""
    taxa_medida_hz: float | None = None
    buffers_ping_pong: int | None = None  # [v5] None antes: desconhecido (o firmware sempre usou 2)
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
    crc32_amostras: int | None = None  # CRC-32 (zlib) das amostras: conferir_crc_das_amostras()
    timestamp_fim_unix: int | None = None  # o último bloco visto pronto (s, UTC)
    timestamp_fim_ns: int | None = None
    pior_bloco_ms: int | None = None  # o bloco que mais demorou no ARM (cópia, CRC e gravação)
    duracao_monotonica_s: float | None = None  # de soltar a PRU ao último bloco, pelo relógio monotônico do ARM
    id_captura: str = ""  # 32 dígitos hexadecimais; "" antes da v9
    hostname: str = ""
    linha_de_comando: str = ""
    ganho_por_canal: tuple[float | None, ...] = ()  # ler_adc --ganho, por posição de lista_canais; None = não declarado
    codigo_minimo_por_canal: tuple[int, ...] = ()  # o sinal de cada canal em todas as amostras, em códigos do ADC
    codigo_maximo_por_canal: tuple[int, ...] = ()
    amostras_saturadas_por_canal: tuple[int, ...] = ()
    media_codigos_por_canal: tuple[float, ...] = ()
    desvio_codigos_por_canal: tuple[float, ...] = ()
    # [v9, 16/11/2026, a reserva] A saída contínua que caiu: o fim (os campos [final]) foi escrito pelo computador, com
    # o que chegou; os contadores da PRU são os da última linha de progresso recebida.
    fim_pelo_computador: bool = False
    # [v9, 10/12/2026, a reserva] O que o computador fez para este arquivo sair de outro (o recorte), em JSON; "" numa
    # captura como o ler_adc a gravou. Ver a propriedade edicoes.
    edicoes_json: str = ""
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
    def edicoes(self) -> tuple[dict[str, Any], ...]:
        """As edições do arquivo, da mais antiga à mais nova (``recorte.Edicao``); vazia numa captura original."""
        try:
            lidas = json.loads(self.edicoes_json or "[]")
        except ValueError:
            return ()
        return tuple(e for e in lidas if isinstance(e, dict)) if isinstance(lidas, list) else ()

    @property
    def spi_rapido(self) -> bool:
        return bool(self.modo_spi)

    def descrever_spi(self, traduzir: Callable[[str], str] = _o_mesmo) -> str | None:
        """Uma frase sobre o SPI da captura (v7); None antes da v7."""
        if self.modo_spi is None:
            return None
        if self.modo_spi == 0:
            return traduzir("lento (~10,7 MHz; o padrão até 22/10/2026)")
        fase = {1: "A (60 ns)", 2: "B (75 ns)", 3: "C (90 ns)"}.get(self.modo_spi) or traduzir(
            "desconhecida ({})"
        ).format(self.modo_spi)
        return traduzir(
            "rápido (~15,4 MHz), leitura da fase {} gravada; {} quadro(s) com a fase A diferente da B e {} com a C"
        ).format(fase, self.divergencias_fase_a, self.divergencias_fase_c)

    @property
    def problemas_integridade(self) -> list[str]:
        """Frases (sem prefixo) para o que a PRU contou de errado nesta captura; vazio = nada (ou v1-v3)."""
        return self.descrever_problemas()

    def descrever_problemas(self, traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
        """O :attr:`problemas_integridade`, com a tradução de cada frase."""
        problemas = []
        if self.buffers_sobrescritos:
            problemas.append(
                traduzir(
                    "{} buffer(s) sobrescrito(s) antes de gravados: a captura tem amostras PERDIDAS "
                    "(descontinuidade a cada um) -- refaça a captura"
                ).format(self.buffers_sobrescritos)
            )
        if self.amostras_atrasadas:
            total = max(self.total_amostras_gravadas, 1)
            problemas.append(
                traduzir(
                    "{} amostra(s) ({} %) saíram depois do instante previsto: a PRU não acompanhou a "
                    "taxa pedida e a taxa real é MENOR que os {} Hz do cabeçalho"
                ).format(self.amostras_atrasadas, f"{100 * self.amostras_atrasadas / total:.2g}", self.frequencia_hz)
            )
        if self.quadros_preambulo_ruim:
            problemas.append(
                traduzir(
                    "{} quadro(s) SPI com ruído na linha SDO: essas amostras são suspeitas -- confira "
                    "a ligação ADC <-> BeagleBone"
                ).format(self.quadros_preambulo_ruim)
            )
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
            return datetime.fromtimestamp(self.timestamp_unix, tz=UTC).isoformat()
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
        45°. () sem a taxa no cabeçalho. Numa captura com menos canais ou com a taxa reduzida (``recorte.Reducao``), a
        varredura não é mais esta: valem os atrasos que a edição guardou."""
        for edicao in reversed(self.edicoes):
            guardados = edicao.get("atrasos_s")
            if isinstance(guardados, list) and len(guardados) == self.num_canais:
                return tuple(float(a) for a in guardados)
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

    def _attrs_da_v9(self, attrs: dict[str, object]) -> None:
        """Os campos da v9 (-1 = não gravado: a captura não chegou ao cabeçalho final)."""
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
        if self.edicoes_json:
            attrs["edicoes"] = self.edicoes_json
        if self.amostras_saturadas_por_canal:
            attrs["codigo_minimo_por_canal"] = np.array(self.codigo_minimo_por_canal, dtype=np.uint16)
            attrs["codigo_maximo_por_canal"] = np.array(self.codigo_maximo_por_canal, dtype=np.uint16)
            attrs["amostras_saturadas_por_canal"] = np.array(self.amostras_saturadas_por_canal, dtype=np.uint64)
            attrs["media_codigos_por_canal"] = np.array(self.media_codigos_por_canal)
            attrs["desvio_codigos_por_canal"] = np.array(self.desvio_codigos_por_canal)

    def _attrs_da_v8(self, attrs: dict[str, object]) -> None:
        """Os campos da v8 (-1 = o ler_adc não conseguiu ler)."""
        attrs["kernel"] = self.kernel
        attrs["sistema_operacional"] = self.sistema_operacional
        attrs["placa"] = self.placa
        attrs["timestamp_ns"] = self.timestamp_ns
        attrs["relogio_sincronizado"] = -1 if self.relogio_sincronizado is None else int(self.relogio_sincronizado)
        attrs["carga_1min"] = -1.0 if self.carga_1min is None else self.carga_1min
        for nome in (
            "uptime_s",
            "memoria_disponivel_kib",
            "disco_saida_total_kib",
            "disco_saida_livre_kib",
            "disco_saida_livre_fim_kib",
            "disco_programa_total_kib",
            "disco_programa_livre_kib",
        ):
            valor = getattr(self, nome)
            attrs[nome] = -1 if valor is None else valor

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
            "duracao_real_segundos": (self.duracao_real_segundos if self.duracao_real_segundos is not None else -1.0),
            "blocos_gravados": self.blocos_gravados,
            "total_amostras_gravadas": self.total_amostras_gravadas,
            "titulo": self.titulo,
            "descricao": self.descricao,
            "header_crc32": self.header_crc32,
            "header_crc32_valido": self.crc32_valido,
            "grandeza_por_canal": np.array(self.grandeza_por_canal, dtype=np.uint8),
            "sonda_id_por_canal": np.array(self.sonda_id_por_canal, dtype="S32"),
        }
        if (
            self.faixa_adc_codigo_por_canal
        ):  # só v3+: a faixa de v1/v2 é desconhecida, não vale gravar um valor inventado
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
        if self.atraso_de_amostragem_por_canal_s:  # os canais saem em sequência, não ao mesmo tempo
            attrs["atraso_de_amostragem_por_canal_s"] = np.array(self.atraso_de_amostragem_por_canal_s)
        if self.versao_cabecalho >= 9:  # só v9+; -1 = não gravado (a captura não chegou ao cabeçalho final)
            self._attrs_da_v9(attrs)
        if self.versao_cabecalho >= 8:  # só v8+; -1 = o ler_adc não conseguiu ler
            self._attrs_da_v8(attrs)
        return attrs

    def descrever_sistema(self, traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
        """Linhas (sem prefixo) sobre a placa, o sistema, o relógio e o disco no início da captura (v8); vazio antes."""
        if self.versao_cabecalho < 8:
            return []

        def gib(kib: int | None) -> str:
            return "?" if kib is None else f"{kib / 2**20:.2f}"

        linhas = [
            traduzir("placa {} | {} | kernel {}").format(
                self.placa or "?", self.sistema_operacional or traduzir("sistema ?"), self.kernel or "?"
            )
        ]
        relogio = {
            True: traduzir("sincronizado (NTP)"),
            False: traduzir("NÃO sincronizado: a data pode estar errada"),
            None: "?",
        }[self.relogio_sincronizado]
        ligada = "?" if self.uptime_s is None else f"{self.uptime_s // 3600} h {self.uptime_s % 3600 // 60:02d} min"
        carga = "?" if self.carga_1min is None else f"{self.carga_1min:.2f}"
        memoria = "?" if self.memoria_disponivel_kib is None else f"{self.memoria_disponivel_kib / 1024:.0f} MiB"
        linhas.append(
            traduzir("relógio {}; ligada há {}; carga do ARM {}; memória disponível {}").format(
                relogio, ligada, carga, memoria
            )
        )
        fim = (
            ""
            if self.disco_saida_livre_fim_kib is None
            else traduzir(", {} no fim").format(gib(self.disco_saida_livre_fim_kib))
        )
        linhas.append(
            traduzir("disco da captura: {} de {} GiB livres no início{}; disco do ler_adc: {} de {} GiB livres").format(
                gib(self.disco_saida_livre_kib),
                gib(self.disco_saida_total_kib),
                fim,
                gib(self.disco_programa_livre_kib),
                gib(self.disco_programa_total_kib),
            )
        )
        return linhas

    def descrever_sinal_por_canal(self, traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
        """[v9] Uma linha por canal com o que o ler_adc mediu em todas as amostras, em volts no pino do ADC (e na
        grandeza física, se o ganho foi declarado na captura). Vazia antes da v9 ou sem o cabeçalho final."""
        linhas = []
        faixas = self.faixa_adc_total_v_por_canal
        for i, canal in enumerate(self.lista_canais[: len(self.amostras_saturadas_por_canal)]):
            faixa = faixas[i] if i < len(faixas) else None
            if faixa is None:
                continue
            lsb = faixa / 65536.0
            minimo = (self.codigo_minimo_por_canal[i] - 32768) * lsb
            maximo = (self.codigo_maximo_por_canal[i] - 32768) * lsb
            ganho = self.ganho_por_canal[i] if i < len(self.ganho_por_canal) else None
            fisico = (
                traduzir(" = {} pico a pico com o ganho {}").format(f"{(maximo - minimo) * ganho:.5g}", f"{ganho:g}")
                if ganho
                else ""
            )
            linhas.append(
                traduzir(
                    "canal {}: de {} a {} V no pino ({} Vpp{}), média {} mV, {} mV rms sem o DC, {} saturada(s)"
                ).format(
                    canal,
                    f"{minimo:+.4f}",
                    f"{maximo:+.4f}",
                    f"{maximo - minimo:.4f}",
                    fisico,
                    f"{1e3 * (self.media_codigos_por_canal[i] - 32768) * lsb:+.2f}",
                    f"{1e3 * self.desvio_codigos_por_canal[i] * lsb:.3f}",
                    self.amostras_saturadas_por_canal[i],
                )
            )
        return linhas

    def descrever_grade(self, traduzir: Callable[[str], str] = _o_mesmo) -> str | None:
        """Uma frase sobre o período entre amostras, do que a PRU publicou (v6); None antes da v6."""
        if self.folga_minima_ciclos is None:
            return None
        if not self._folga_publicada:
            return traduzir("folga não publicada (firmware do T7f: só a partir de 2 blocos)")
        if self.grade_exata:
            ticks = self.sample_period_ticks
            teto = (
                traduzir("; período constante até ~{} kS/s").format(
                    f"{self.pru_clock_hz / (ticks - self.folga_minima_ciclos) / 1e3:.1f}"
                )
                if self.pru_clock_hz > 0 and not self.edicoes  # a taxa de uma captura reduzida não é a da PRU
                else ""
            )
            return traduzir("exata -- toda amostra no ciclo da grade, folga mínima {} ciclos ({} ns){}").format(
                self.folga_minima_ciclos, 5 * self.folga_minima_ciclos, teto
            )
        return traduzir("{} amostra(s) fora da grade, a pior {} ciclos ({} ns) atrasada").format(
            self.amostras_atrasadas, self.atraso_maximo_ciclos, 5 * (self.atraso_maximo_ciclos or 0)
        )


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
    """O que :func:`ler_cabecalho` faz, sobre os bytes do cabeçalho já lidos (os que sobram não contam): os do começo de um ``.bin``, ou o
    ``/cabecalho_bruto`` de um ``.h5`` do ``--export-hdf5``. ``origem`` só entra nas mensagens."""
    tamanho = _tamanho_total(bruto[:CABECALHO_TAMANHO_TOTAL], origem)
    return _interpretar(bytes(bruto[:tamanho]), tamanho, origem)  # só o cabeçalho entra no CRC dele


def _tamanho_total(parte_fixa: bytes, origem: object) -> int:
    """O tamanho do cabeçalho inteiro pelos primeiros 1024 bytes: na v9 ele é maior que a parte fixa, e o tamanho está
    no próprio cabeçalho (byte 8); um valor que não é plausível vira o da v9, com aviso."""
    if (
        len(parte_fixa) < CABECALHO_TAMANHO_TOTAL
        or parte_fixa[:4] != CABECALHO_MAGIC
        or struct.unpack_from("<I", parte_fixa, 4)[0] < 9
    ):
        return CABECALHO_TAMANHO_TOTAL
    (tamanho_total,) = struct.unpack_from("<I", parte_fixa, 8)
    if (
        not (CABECALHO_TAMANHO_TOTAL + struct.calcsize(_FORMATO_EXTENSAO_V9) <= tamanho_total <= 1 << 20)
        or tamanho_total % 2
    ):
        log.warning(
            f"cabeçalho de '{origem}': tamanho {tamanho_total} bytes não é plausível para a "
            f"versão 9; assumindo {CABECALHO_TAMANHO_V9}."
        )
        return CABECALHO_TAMANHO_V9
    return tamanho_total


def _interpretar(bruto: bytes, tamanho_total: int, caminho: object) -> CabecalhoArquivo | None:
    """O cabeçalho de ``bruto``. A versão (os 4 bytes depois do magic) é lida antes do resto: só ela decide os campos
    (formato_shan.LEIAUTES; cada versão acrescentou campos antes do CRC, e a v8 mudou o título e a descrição de lugar).
    Uma versão maior que a suportada é lida como a mais nova, com aviso: mais provável de funcionar em parte do que
    assumir uma antiga."""
    if len(bruto) < CABECALHO_TAMANHO_TOTAL or bruto[:4] != CABECALHO_MAGIC:
        return (
            None  # menor que um cabeçalho, ou sem o magic: um arquivo de antes do cabeçalho, ou não é um '.bin' nosso
        )
    (versao,) = struct.unpack_from("<I", bruto, 4)
    if versao > CABECALHO_VERSAO_SUPORTADA:
        log.warning(
            f"cabeçalho de '{caminho}' está na versão "
            f"{versao}, mas este script só conhece até a "
            f"versão {CABECALHO_VERSAO_SUPORTADA}. Os campos abaixo podem "
            f"estar incompletos ou incorretos se o formato mudou."
        )
    campos = shan.leiaute(versao)
    v = shan.ler(campos, bruto)
    # O CRC-32 recalculado com o próprio campo zerado (na posição DESTA versão), como o ler_adc.c o calcula; o
    # zlib.crc32 é o mesmo CRC-32/ISO-HDLC que lá foi escrito bit a bit.
    offset_crc = shan.posicao(campos, "header_crc32")
    para_o_crc = bytearray(bruto)
    para_o_crc[offset_crc : offset_crc + 4] = bytes(4)
    k = v["num_canais"]
    return CabecalhoArquivo(
        versao_cabecalho=versao,
        # O deslocamento das amostras: até a v8 o cabeçalho tem sempre 1024 bytes (um campo corrompido não muda isso).
        tamanho_cabecalho=tamanho_total if versao >= 9 else CABECALHO_TAMANHO_TOTAL,
        timestamp_unix=v["timestamp_unix"],
        frequencia_hz=v["frequencia_hz"],
        auto_seq_mask=v["auto_seq_mask"],
        num_canais=k,
        lista_canais=tuple(v["lista_canais"][:k]),
        samples_per_buffer=v["samples_per_buffer"],
        bytes_por_amostra=v["bytes_por_amostra"],
        pru_clock_hz=v["pru_clock_hz"],
        sample_period_ticks=v["sample_period_ticks"],
        primeira_amostra_descartada=bool(v["primeira_amostra_descartada"]),
        duracao_pedida_segundos=v["duracao_pedida_segundos"],
        blocos_gravados=v["blocos_gravados"],
        total_amostras_gravadas=v["total_amostras_gravadas"],
        # Textos do C num espaço fixo: terminam no primeiro nulo, e o resto é zero (o ler_adc zera a struct antes).
        # Um UTF-8 inválido vira o caractere de troca: é texto descritivo, e não vale parar a leitura por ele.
        titulo=_texto(v["titulo"]),
        descricao=_texto(v["descricao"]),
        header_crc32=v["header_crc32"],
        crc32_valido=zlib.crc32(para_o_crc) == v["header_crc32"],
        **_campos_por_canal(v, k),
        **_campos_da_pru(v),
        **(_campos_do_sistema(v) if versao >= 8 else {}),
        **(_campos_da_v9(bruto, k, v["blocos_gravados"]) if versao >= 9 else {}),
    )


def _texto(bruto: bytes, codificacao: str = "utf-8") -> str:
    return bruto.split(b"\x00", 1)[0].decode(codificacao, errors="replace")


def _campos_por_canal(v: dict[str, Any], k: int) -> dict[str, Any]:
    """A grandeza, a sonda (v2) e a faixa (v3) de cada canal, na indexação de lista_canais. A v1 não tem as duas
    primeiras: vale o padrão histórico (tensão, nenhuma sonda), para ninguém ter de conferir a versão a cada acesso.
    Sem a faixa (v1, v2), fica vazia = desconhecida: inventar um código afirmaria uma faixa que ninguém garantiu."""
    if "grandeza_por_canal" in v:
        grandezas = tuple(v["grandeza_por_canal"][:k])
        sondas = tuple(_texto(b, "ascii") for b in v["sonda_id_por_canal"][:k])
    else:  # um por canal da lista (no máximo 8, mesmo com o num_canais
        n = len(v["lista_canais"][:k])  # corrompido: range(num_canais) travava a leitura)
        grandezas = tuple(GRANDEZA_PADRAO for _ in range(n))
        sondas = tuple("" for _ in range(n))
    faixas = tuple(v["faixa_adc_por_canal"][:k]) if "faixa_adc_por_canal" in v else ()
    return {"grandeza_por_canal": grandezas, "sonda_id_por_canal": sondas, "faixa_adc_codigo_por_canal": faixas}


_DA_PRU = (
    "amostras_atrasadas",
    "buffers_sobrescritos",
    "quadros_preambulo_ruim",
    "buffers_ping_pong",
    "folga_minima_ciclos",
    "atraso_maximo_ciclos",
    "ciclos_rebase",
    "versao_protocolo_pru",
    "modo_spi",
    "divergencias_fase_a",
    "divergencias_fase_c",
)


def _campos_da_pru(v: dict[str, Any]) -> dict[str, Any]:
    """O que a PRU e o ler_adc contaram (v4 a v7): o que a versão não tem fica no padrão do CabecalhoArquivo (None,
    desconhecido, e não zero)."""
    campos = {nome: v[nome] for nome in _DA_PRU if nome in v}
    if "atraso_cs_iteracoes" in v:
        campos["atraso_cs_iteracoes"] = tuple(v["atraso_cs_iteracoes"])
    if "versao_firmware" in v:
        campos["versao_firmware"] = _texto(v["versao_firmware"], "ascii")
        campos["taxa_medida_hz"] = float(v["taxa_medida_hz"]) if v["taxa_medida_hz"] > 0 else None
    return campos


def _campos_da_v9(bruto: bytes, k: int, blocos_gravados: int) -> dict[str, Any]:
    """A extensão e a reserva da v9, do byte 1024 em diante (um arquivo cortado dentro do cabeçalho fica sem elas, e
    o CRC acusa)."""
    campos: dict[str, Any] = {}
    if len(bruto) >= CABECALHO_TAMANHO_TOTAL + struct.calcsize(_FORMATO_EXTENSAO_V9):
        campos = _campos_da_extensao(shan.ler(shan.EXTENSAO_V9, bruto, CABECALHO_TAMANHO_TOTAL), k, blocos_gravados > 0)
    if len(bruto) >= _OFFSET_RESERVA_V9 + struct.calcsize(_FORMATO_RESERVA_V9):
        campos["fim_pelo_computador"] = shan.ler(shan.RESERVA_V9, bruto, _OFFSET_RESERVA_V9)["fim_pelo_computador"] == 1
    if len(bruto) >= shan.POSICAO_DA_EDICAO + shan.TAMANHO_DA_EDICAO:
        campos["edicoes_json"] = _texto(shan.ler(shan.EDICAO_V9, bruto, shan.POSICAO_DA_EDICAO)["edicoes"])
    return campos


def reescrever_campos(
    bruto: bytes, *, fixa: dict | None = None, extensao: dict | None = None, reserva: dict | None = None
) -> bytes:
    """:func:`refazer_cabecalho` de um cabeçalho v9; ``ValueError`` num de outra versão."""
    if len(bruto) < CABECALHO_TAMANHO_V9 or bruto[:4] != CABECALHO_MAGIC or struct.unpack_from("<I", bruto, 4)[0] < 9:
        raise ValueError("reescrever_campos: o cabeçalho não é v9 (4096 bytes, magic SHAN)")
    return refazer_cabecalho(bruto, fixa=fixa, extensao=extensao, reserva=reserva)


def refazer_cabecalho(
    bruto: bytes,
    *,
    fixa: dict | None = None,
    extensao: dict | None = None,
    reserva: dict | None = None,
    edicao: dict | None = None,
) -> bytes:
    """Os bytes de um cabeçalho (de qualquer versão) com campos trocados e o CRC do cabeçalho refeito (o campo zerado no
    cálculo, como no ler_adc). Os campos têm os nomes da struct do ``ler_adc.c`` (formato_shan: os da versão, a extensão,
    a reserva e a edição); um de vários valores (os por canal) recebe uma sequência, e o que faltar até o tamanho dele
    fica zerado, como o ``ler_adc`` deixa os canais que não usa. ``ValueError`` num nome que não existe, e nos campos da
    v9 de um cabeçalho de antes dela."""
    novo = bytearray(bruto)
    (versao,) = struct.unpack_from("<I", novo, 4)
    tamanho = struct.unpack_from("<I", novo, 8)[0] if versao >= 9 else CABECALHO_TAMANHO_TOTAL
    leiaute = shan.leiaute(versao)
    partes = (
        (fixa, leiaute, 0),
        (extensao, shan.EXTENSAO_V9, CABECALHO_TAMANHO_TOTAL),
        (reserva, shan.RESERVA_V9, _OFFSET_RESERVA_V9),
        (edicao, shan.EDICAO_V9, shan.POSICAO_DA_EDICAO),
    )
    for novos, campos, inicio in partes:
        if not novos:
            continue
        if inicio and versao < 9:
            raise ValueError(f"reescrever_campos: a v{versao} não tem a extensão")
        valores = shan.ler(campos, novo, inicio)
        for nome, valor in novos.items():
            if nome not in valores:
                raise ValueError(f"reescrever_campos: campo desconhecido '{nome}'")
            valores[nome] = valor
        try:
            planos = shan.achatar(campos, valores)
        except ValueError as erro:
            raise ValueError(f"reescrever_campos: {erro}") from None
        struct.pack_into(shan.formato(campos), novo, inicio, *planos)
    posicao_do_crc = shan.posicao(leiaute, "header_crc32")
    struct.pack_into("<I", novo, posicao_do_crc, 0)
    struct.pack_into("<I", novo, posicao_do_crc, zlib.crc32(bytes(novo[:tamanho])))
    return bytes(novo)


def _campos_da_extensao(x: dict[str, Any], num_canais: int, tem_final: bool) -> dict[str, Any]:
    """Os campos da extensão da v9 para o CabecalhoArquivo. ``tem_final``: o cabeçalho final foi reescrito (há blocos
    gravados); sem ele, os campos [final] estão zerados e viram None ou ()."""
    k = num_canais
    campos: dict[str, object] = {
        "id_captura": x["id_captura"].hex(),
        "hostname": _texto(x["hostname"]),
        "linha_de_comando": _texto(x["linha_de_comando"]),
        "ganho_por_canal": tuple(float(g) if g > 0 else None for g in x["ganho_por_canal"][:k]),
    }
    if tem_final:
        campos.update(
            crc32_amostras=x["crc32_amostras"],
            timestamp_fim_unix=x["timestamp_fim_unix"],
            timestamp_fim_ns=x["timestamp_fim_ns"],
            pior_bloco_ms=x["pior_bloco_ms"],
            duracao_monotonica_s=float(x["duracao_monotonica_s"]),
            codigo_minimo_por_canal=tuple(x["codigo_minimo"][:k]),
            codigo_maximo_por_canal=tuple(x["codigo_maximo"][:k]),
            amostras_saturadas_por_canal=tuple(x["amostras_saturadas"][:k]),
            media_codigos_por_canal=tuple(float(m) for m in x["media_codigos"][:k]),
            desvio_codigos_por_canal=tuple(float(d) for d in x["desvio_codigos"][:k]),
        )
    return campos


def conferir_crc_das_amostras(
    caminho: Path,
    cabecalho: CabecalhoArquivo,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> bool | None:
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
                return False  # menos amostras que as do cabeçalho
            crc = zlib.crc32(bloco, crc)
            restam -= len(bloco)
            if progresso is not None:
                progresso(1.0 - restam / total)
    return crc == cabecalho.crc32_amostras


def _campos_do_sistema(v: dict[str, Any]) -> dict[str, Any]:
    """Os campos do sistema da v8 para o CabecalhoArquivo; VALOR_DESCONHECIDO vira None."""

    def numero(nome: str) -> int | None:
        return None if v[nome] == VALOR_DESCONHECIDO else v[nome]

    return {
        "kernel": _texto(v["kernel"], "ascii"),
        "sistema_operacional": _texto(v["sistema_operacional"], "ascii"),
        "placa": _texto(v["placa"], "ascii"),
        "timestamp_ns": v["timestamp_ns"],
        "relogio_sincronizado": None
        if v["relogio_sincronizado"] == VALOR_DESCONHECIDO
        else bool(v["relogio_sincronizado"]),
        "uptime_s": numero("uptime_s"),
        "carga_1min": None if v["carga_1min_milesimos"] == VALOR_DESCONHECIDO else v["carga_1min_milesimos"] / 1000.0,
        **{
            nome: numero(nome)
            for nome in (
                "memoria_disponivel_kib",
                "disco_saida_total_kib",
                "disco_saida_livre_kib",
                "disco_saida_livre_fim_kib",
                "disco_programa_total_kib",
                "disco_programa_livre_kib",
            )
        },
    }


def atrasos_dos_canais(cab: CabecalhoArquivo | None, frequencia_total: float, n_canais: int) -> list[float]:
    """Quanto cada canal é amostrado depois do primeiro (s): a posição na varredura ÷ a taxa total, ou o que a edição de
    uma captura reduzida guardou."""
    atrasos = cab.atraso_de_amostragem_por_canal_s if cab is not None and cab.edicoes else ()
    return list(atrasos) if len(atrasos) == n_canais else [k / frequencia_total for k in range(n_canais)]


def _os_valores_de_antes(antes: Mapping[str, Any], traduzir: Callable[[str], str]) -> list[str]:
    """O que uma correção trocou: ``título "Tomada"``, ``canal 4: corrente, sem sonda, ganho 20``..."""
    partes = []
    for nome, texto in (("titulo", traduzir("título “{}”")), ("descricao", traduzir("descrição “{}”"))):
        if nome in antes:
            partes.append(texto.format(antes[nome]))
    for numero, dele in antes.get("canais", {}).items():
        do_canal = []
        if "grandeza" in dele:
            do_canal.append(traduzir(NOMES_GRANDEZA.get(dele["grandeza"], "?")))
        if "sonda_id" in dele:
            do_canal.append(
                traduzir("sonda {}").format(dele["sonda_id"]) if dele["sonda_id"] else traduzir("sem sonda")
            )
        if "ganho" in dele:
            do_canal.append(
                traduzir("ganho {}").format(f"{dele['ganho']:g}") if dele["ganho"] else traduzir("ganho não declarado")
            )
        partes.append(traduzir("canal {}: {}").format(numero, ", ".join(do_canal)))
    return partes


def descrever_edicoes(edicoes: Sequence[Mapping[str, Any]], traduzir: Callable[[str], str] = _o_mesmo) -> list[str]:
    """Uma frase para cada edição de uma captura que saiu de outra; vazia numa original."""
    frases = []
    for e in edicoes:
        if e.get("operacao") == "recorte":
            frase = traduzir("Recorte de {}: de {} a {} s. Os contadores da PRU são os da captura inteira.").format(
                e.get("origem", "?"), f"{e.get('inicio_s', 0):.9g}", f"{e.get('fim_s', 0):.9g}"
            )
            if canais := e.get("canais"):
                frase += " " + traduzir("Só com os canais {}.").format(", ".join(map(str, canais)))
            if fator := e.get("fator"):
                frase += " " + traduzir(
                    "Com a taxa reduzida por {}: o espectro vale até {} Hz por canal, e daí para cima foi filtrado."
                ).format(fator, f"{e.get('faixa_util_hz', 0):.9g}")
            frases.append(frase)
        elif e.get("operacao") == "correcao":
            frases.append(
                traduzir("Cópia de {} com os dados corrigidos; antes: {}").format(
                    e.get("origem", "?"), "; ".join(_os_valores_de_antes(e.get("antes", {}), traduzir)) or "?"
                )
            )
        else:
            frases.append(str(e.get("operacao", "?")))
    return frases


_INFO, _AVISO = logging.INFO, logging.WARNING
_Linhas = list[tuple[int, str]]


def _resumo_da_origem(c: CabecalhoArquivo) -> _Linhas:
    linhas = [(_INFO, f"Versão de cabeçalho: {c.versao_cabecalho}")]
    if not c.crc32_valido:
        linhas.append(
            (
                _AVISO,
                "CRC-32 do cabeçalho NÃO confere -- os campos abaixo podem estar corrompidos/incompletos. "
                "Considere passar -f/--canais manualmente se algum valor parecer estranho.",
            )
        )
    if c.versao_firmware:
        linhas.append((_INFO, f"  Firmware: {c.versao_firmware}"))
    linhas += [(_INFO, f"  BeagleBone: {linha}") for linha in c.descrever_sistema()]
    if c.id_captura:
        linhas.append(
            (
                _INFO,
                f"  Captura {c.id_captura[:8]}-{c.id_captura[8:]}"
                + (f" em '{c.hostname}'" if c.hostname else "")
                + (f": ler_adc {c.linha_de_comando}" if c.linha_de_comando else ""),
            )
        )
    if c.fim_pelo_computador:
        linhas.append(
            (
                _INFO,
                "  Fim escrito pelo computador: a saída contínua caiu, e a captura vai até o último bloco "
                "que chegou inteiro (os contadores da PRU são os da última linha de progresso recebida)",
            )
        )
    linhas += [(_INFO, f"  {linha}") for linha in descrever_edicoes(c.edicoes)]
    if c.titulo:
        linhas.append((_INFO, f"  Título: {c.titulo}"))
    if c.descricao:
        linhas.append((_INFO, f"  Descrição: {c.descricao}"))
    linhas.append((_INFO, f"  Capturado em: {c.timestamp_iso_utc} (epoch {c.timestamp_unix})"))
    return linhas


def _resumo_da_taxa(c: CabecalhoArquivo) -> _Linhas:
    fs_pru = c.frequencia_pru_hz
    gerada = ""
    if fs_pru is not None and c.frequencia_hz > 0 and fs_pru != c.frequencia_hz:
        gerada = (
            f" (a PRU gera {fs_pru:.2f} Hz = {c.sample_period_ticks} ticks, "
            f"{(fs_pru / c.frequencia_hz - 1) * 1e6:+.1f} ppm)"
        )
    linhas = [(_INFO, f"  Frequência: {c.frequencia_hz} Hz total{gerada} | canais: {list(c.lista_canais)}")]
    atrasos = c.atraso_de_amostragem_por_canal_s
    if len(atrasos) > 1:
        linhas.append(
            (
                _INFO,
                "  Canais amostrados em sequência, não ao mesmo tempo: "
                + ", ".join(f"canal {canal} a +{1e6 * a:.3f} µs" for canal, a in zip(c.lista_canais, atrasos))
                + " (desconte 360°·f·Δt ao comparar fases entre canais)",
            )
        )
    return linhas


def _resumo_dos_blocos(c: CabecalhoArquivo) -> _Linhas:
    if not (c.samples_per_buffer > 0 and c.num_canais > 0):
        return []
    fs = c.frequencia_pru_hz or c.frequencia_hz
    n_buf = c.buffers_ping_pong
    por_bloco = f"; cada bloco dura {c.samples_per_buffer / fs:.3f} s" if fs else ""
    return [
        (
            _INFO,
            f"  Ping-pong: {n_buf if n_buf is not None else 2} buffers de {c.samples_per_buffer} amostras "
            f"brutas ({c.samples_per_buffer * max(c.bytes_por_amostra, 1) / 2**20:.1f} MiB cada; "
            f"{c.samples_per_buffer // c.num_canais} por canal{por_bloco})"
            + ("" if n_buf is not None else " -- o nº de buffers só é gravado desde a v5; o firmware sempre usou 2"),
        )
    ]


def _resumo_da_pru(c: CabecalhoArquivo) -> _Linhas:
    linhas = []
    fs_pru = c.frequencia_pru_hz
    if c.taxa_medida_hz is not None and fs_pru:
        linhas.append(
            (
                _INFO,
                f"  Taxa medida pelo ARM: {c.taxa_medida_hz:.0f} Hz "
                f"({(c.taxa_medida_hz / fs_pru - 1) * 100:+.3f} % da que a PRU gera; o relógio do ARM tem "
                f"até 2 ms de atraso em cada ponta)",
            )
        )
    grade = c.descrever_grade()
    if grade:
        linhas.append((_INFO, f"  Grade de tempo (PRU): {grade}"))
    if c.modo_spi is not None:
        linhas.append((_INFO, f"  SPI: {c.descrever_spi()}"))
    return linhas


def _resumo_dos_canais(c: CabecalhoArquivo) -> _Linhas:
    linhas = []
    if c.versao_cabecalho >= 2:
        partes = [
            f"canal {canal}: {NOMES_GRANDEZA.get(grandeza, f'desconhecida ({grandeza})')}"
            + (f" (sonda: {sonda})" if sonda else "")
            for canal, grandeza, sonda in zip(c.lista_canais, c.grandeza_por_canal, c.sonda_id_por_canal)
        ]
        linhas.append((_INFO, "  Grandeza/sonda por canal: " + " | ".join(partes)))
    if c.faixa_adc_codigo_por_canal:
        partes = [
            f"canal {canal}: ±{total_v / 2:g} V"
            if total_v is not None
            else f"canal {canal}: código {codigo} (desconhecido)"
            for canal, codigo, total_v in zip(
                c.lista_canais, c.faixa_adc_codigo_por_canal, c.faixa_adc_total_v_por_canal
            )
        ]
        linhas.append((_INFO, "  Faixa de entrada do ADC por canal: " + " | ".join(partes)))
    if c.atraso_cs_iteracoes and tuple(c.atraso_cs_iteracoes) != ATRASOS_CS_PADRAO:
        linhas.append(
            (
                _INFO,
                "  Esperas do CS na PRU: "
                + "/".join(str(a) for a in c.atraso_cs_iteracoes)
                + " iterações de 10 ns (o padrão do firmware é "
                + "/".join(str(a) for a in ATRASOS_CS_PADRAO)
                + ", o mínimo do datasheet, desde 21/10/2026)",
            )
        )
    return linhas


def _resumo_do_sinal(c: CabecalhoArquivo) -> _Linhas:
    linhas = [(_AVISO, f"integridade da captura: {problema}.") for problema in c.problemas_integridade]
    # [v9] O sinal de cada canal, medido pelo ler_adc em TODAS as amostras, e a saturação.
    linhas += [(_INFO, f"  Sinal do {linha}") for linha in c.descrever_sinal_por_canal()]
    linhas += [
        (
            _AVISO,
            f"o canal {canal} SATUROU em {saturadas} amostra(s) (códigos 0 ou 65535): o que passa do fundo "
            f"de escala foi cortado, e o espectro ganha harmônicos que não existem no sinal.",
        )
        for canal, saturadas in zip(c.lista_canais, c.amostras_saturadas_por_canal)
        if saturadas
    ]
    if c.duracao_monotonica_s is not None and c.pior_bloco_ms is not None:
        linhas.append(
            (
                _INFO,
                f"  ARM: {c.duracao_monotonica_s:.3f} s da largada ao último bloco; o bloco mais lento "
                f"levou {c.pior_bloco_ms} ms (cópia, CRC e gravação)",
            )
        )
    return linhas


def _resumo_da_duracao(c: CabecalhoArquivo) -> _Linhas:
    if c.total_amostras_gravadas <= 0:
        return [
            (
                _INFO,
                "  blocos_gravados/total_amostras_gravadas = 0 -- captura provavelmente interrompida antes da "
                "atualização final do cabeçalho (os dados de amostra em si não são afetados por isso).",
            )
        ]
    duracao_real = c.duracao_real_segundos
    texto_duracao = f"{duracao_real:.3f} s reais" if duracao_real is not None else "duração real desconhecida"
    texto_pedida = f" (pedida: {c.duracao_pedida_segundos:.3f} s)" if c.duracao_pedida_segundos > 0 else ""
    return [
        (
            _INFO,
            f"  {c.blocos_gravados} bloco(s), {c.total_amostras_gravadas} amostra(s) brutas -- "
            f"{texto_duracao}{texto_pedida}",
        )
    ]


RESUMO = (
    _resumo_da_origem,
    _resumo_da_taxa,
    _resumo_dos_blocos,
    _resumo_da_pru,
    _resumo_dos_canais,
    _resumo_do_sinal,
    _resumo_da_duracao,
)
"""As partes do resumo, na ordem: cada uma devolve as linhas dela, com o nível do log (uma parte nova é uma função a
mais aqui)."""


def linhas_do_resumo(cabecalho: CabecalhoArquivo) -> _Linhas:
    """As linhas de :func:`imprimir_resumo_cabecalho`, com o nível de cada uma (``logging.INFO`` ou ``WARNING``)."""
    return [linha for parte in RESUMO for linha in parte(cabecalho)]


def imprimir_resumo_cabecalho(cabecalho: CabecalhoArquivo) -> None:
    """Bloco de resumo impresso no console quando um cabeçalho válido é
    encontrado -- visão rápida de proveniência/integridade antes de entrar
    na análise em si."""
    for nivel, texto in linhas_do_resumo(cabecalho):
        log.log(nivel, texto)


def contar_amostras_arquivo_bin(caminho: Path, formato: str, offset: int) -> int:
    """Conta quantas amostras cabem no arquivo depois de 'offset' bytes, só
    pelo tamanho em disco (sem abrir memmap) -- usado nas checagens de
    consistência contra o cabeçalho, antes de efetivamente carregar os
    dados."""
    tamanho_bytes = caminho.stat().st_size
    itemsize = FORMATOS_NUMPY[formato].itemsize
    return max(0, tamanho_bytes - offset) // itemsize


def conferir_consistencia_cabecalho(
    cabecalho: CabecalhoArquivo,
    canais: list[int],
    canais_veio_do_cabecalho: bool,
    n_amostras_no_arquivo: int,
    formato: str,
) -> None:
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
