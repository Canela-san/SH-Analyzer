"""Contrato C <-> Python: o que o firmware grava é o que o Python lê.

Não há arquivo de constantes compartilhado entre o firmware (C/Assembly) e o
pós-processamento (Python); estes testes leem ``firmware/ler_adc.c`` (e
``firmware/memoria_pru.h``, se existir) e comparam com ``supraharmonicos``. Se
você mudar o formato do cabeçalho de um lado, o pytest falha até o outro lado
acompanhar -- é o substituto automático do "precisa ficar em sincronia manual"
dos comentários.
"""

import re
import struct
from pathlib import Path

import pytest
from supraharmonicos import cabecalho as cab
from supraharmonicos import constantes as const

RAIZ = Path(__file__).resolve().parents[2]
FIRMWARE = RAIZ / "firmware"
LER_ADC_C = FIRMWARE / "ler_adc.c"
MEMORIA_PRU_H = FIRMWARE / "memoria_pru.h"


def test_os_fontes_do_firmware_estao_no_repositorio():
    """Estes testes leem os fontes C. Antes eles eram PULADOS sem o arquivo -- um renome em firmware/ fazia o
    contrato C <-> Python sumir da suíte em silêncio. Agora a falta é uma falha."""
    for arquivo in (LER_ADC_C, MEMORIA_PRU_H):
        assert arquivo.is_file(), f"{arquivo.relative_to(RAIZ)} sumiu: atualize os testes de contrato junto com o renome"


def sem_comentarios(texto: str) -> str:
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.S)
    return re.sub(r"//[^\n]*", "", texto)


@pytest.fixture(scope="module")
def fonte_c() -> str:
    return sem_comentarios(LER_ADC_C.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def defines(fonte_c) -> dict[str, str]:
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^\s*#define\s+(\w+)\s+(.+?)\s*$", fonte_c, re.M)}


def inteiro_c(texto: str) -> int:
    """'1024u' -> 1024, '0xFFu' -> 255."""
    return int(re.sub(r"[uUlL]+$", "", texto.strip()), 0)


def max_canais_c() -> int | None:
    m = re.search(r"#\s*define\s+ADS8688_MAX_CANAIS\s+\(?(\d+)", MEMORIA_PRU_H.read_text(encoding="utf-8"))
    return int(m.group(1)) if m else None


def test_constantes_numericas_do_cabecalho(defines):
    assert defines["CABECALHO_MAGIC"].strip('"').encode() == cab.CABECALHO_MAGIC
    assert inteiro_c(defines["CABECALHO_VERSAO"]) == cab.CABECALHO_VERSAO_SUPORTADA
    # [v9] O cabeçalho tem 4096 bytes; os 1024 primeiros são os da v8 (CABECALHO_TAMANHO_TOTAL no Python: a parte fixa).
    assert inteiro_c(defines["CABECALHO_TAMANHO_TOTAL"]) == cab.CABECALHO_TAMANHO_V9
    assert inteiro_c(defines["CABECALHO_TAMANHO_V8"]) == cab.CABECALHO_TAMANHO_TOTAL
    assert inteiro_c(defines["CABECALHO_SONDA_ID_TAMANHO"]) == cab.CABECALHO_SONDA_ID_TAMANHO


def test_codigos_de_grandeza(defines):
    assert inteiro_c(defines["GRANDEZA_TENSAO"]) == const.GRANDEZA_TENSAO
    assert inteiro_c(defines["GRANDEZA_CORRENTE"]) == const.GRANDEZA_CORRENTE
    assert inteiro_c(defines["GRANDEZA_TEMPERATURA"]) == const.GRANDEZA_TEMPERATURA
    assert inteiro_c(defines["GRANDEZA_NAO_USADA"]) == const.GRANDEZA_NAO_USADA
    assert defines["GRANDEZA_PADRAO"] == "GRANDEZA_TENSAO" and const.GRANDEZA_PADRAO == const.GRANDEZA_TENSAO


def test_max_canais_bate_com_memoria_pru_h():
    esperado = max_canais_c()
    assert esperado is not None, "#define ADS8688_MAX_CANAIS não encontrado em firmware/memoria_pru.h"
    assert const.ADS8688_MAX_CANAIS == esperado


def formato_struct_c(fonte_c: str, defines: dict[str, str]) -> list[tuple[str, int]]:
    """Lê 'struct cabecalho_arquivo_campos {...}' e devolve [(código struct, repetições)] SEM padding (packed)."""
    corpo = re.search(r"struct\s+cabecalho_arquivo_campos\s*\{(.*?)\}\s*__attribute__\(\(packed\)\)", fonte_c, re.S)
    assert corpo, "struct cabecalho_arquivo_campos (packed) não encontrada em ler_adc.c"
    max_canais = max_canais_c() or const.ADS8688_MAX_CANAIS

    def valor(expr: str) -> int:
        expr = expr.strip()
        if expr == "ADS8688_MAX_CANAIS":
            return max_canais
        return inteiro_c(defines[expr]) if expr in defines else inteiro_c(expr)

    return _campos_do_corpo(corpo.group(1), defines)


def _campos_do_corpo(corpo: str, defines: dict[str, str]) -> list[tuple[str, int]]:
    max_canais = max_canais_c() or const.ADS8688_MAX_CANAIS

    def valor(expr: str) -> int:
        expr = expr.strip()
        if expr == "ADS8688_MAX_CANAIS":
            return max_canais
        return inteiro_c(defines[expr]) if expr in defines else inteiro_c(expr)

    tipos = {"uint32_t": "I", "uint64_t": "Q", "double": "d", "uint8_t": "B", "char": "s", "uint16_t": "H"}
    campos: list[tuple[str, int]] = []
    for linha in corpo.split(";"):
        linha = linha.strip()
        if not linha:
            continue
        m = re.fullmatch(r"(\w+)\s+(\w+)((?:\[[^\]]+\])*)", linha)
        assert m, f"campo C não reconhecido: {linha!r}"
        tipo, _nome, dims = m.groups()
        dimensoes = [valor(d) for d in re.findall(r"\[([^\]]+)\]", dims)]
        codigo = tipos[tipo]
        if not dimensoes:
            campos.append((codigo, 1))
        elif len(dimensoes) == 1:
            campos.append((codigo, dimensoes[0]))          # char[N] -> 'Ns' ; uint8_t[N] -> 'NB'
        else:                                             # char[A][B] -> A campos 'Bs'
            assert codigo == "s" and len(dimensoes) == 2
            campos.extend([("s", dimensoes[1])] * dimensoes[0])
    return campos


def formato_struct_python(fmt: str) -> list[tuple[str, int]]:
    campos = []
    for m in re.finditer(r"(\d*)([A-Za-z])", fmt.lstrip("<>=@!")):
        n, codigo = int(m.group(1) or 1), m.group(2)
        campos.append((codigo, n))
    return campos


def normalizar(campos: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """Expande 'NB'/'NI'... em N campos unitários (só 's' mantém a contagem como tamanho do texto)."""
    saida: list[tuple[str, int]] = []
    for codigo, n in campos:
        saida.extend([(codigo, 1)] * n if codigo != "s" else [(codigo, n)])
    return saida


def test_layout_da_struct_v8_bate_com_o_formato_python(fonte_c, defines):
    c = normalizar(formato_struct_c(fonte_c, defines))
    py = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V8))
    assert c == py
    for nome in ("CABECALHO_VERSAO_FIRMWARE_TAMANHO", "CABECALHO_TITULO_TAMANHO", "CABECALHO_DESCRICAO_TAMANHO",
                 "CABECALHO_KERNEL_TAMANHO", "CABECALHO_SISTEMA_TAMANHO", "CABECALHO_PLACA_TAMANHO",
                 "VALOR_DESCONHECIDO"):
        assert inteiro_c(defines[nome]) == getattr(cab, nome), nome


def test_extensao_da_v9_bate_com_o_formato_python_e_cabe_nos_4096_bytes(fonte_c, defines):
    """Do byte 1024 em diante, a v9 tem a struct cabecalho_extensao_campos e a reserva; o Python lê a extensão com
    _FORMATO_EXTENSAO_V9. (O id_captura é uint8_t[16] no C e '16s' no Python: os mesmos 16 bytes.)"""
    import struct
    corpo = re.search(r"struct\s+cabecalho_extensao_campos\s*\{(.*?)\}\s*__attribute__\(\(packed\)\)", fonte_c, re.S)
    assert corpo, "struct cabecalho_extensao_campos (packed) não encontrada em ler_adc.c"
    c = normalizar(_campos_do_corpo(corpo.group(1), defines))
    py = normalizar(formato_struct_python(cab._FORMATO_EXTENSAO_V9))
    em_bytes = {"I": 4, "Q": 8, "d": 8, "B": 1, "H": 2}

    def tamanhos(campos):                              # só os tamanhos, na ordem: uint8_t[16] e '16s' são 16 bytes
        saida, pendente = [], 0
        for codigo, n in campos:
            if codigo == "B":
                pendente += 1
                continue
            if pendente:
                saida.append(pendente)
                pendente = 0
            saida.append(n if codigo == "s" else em_bytes[codigo])
        return saida + ([pendente] if pendente else [])
    assert tamanhos(c) == tamanhos(py)
    extensao = struct.calcsize(cab._FORMATO_EXTENSAO_V9)
    assert cab.CABECALHO_TAMANHO_TOTAL + extensao <= cab.CABECALHO_TAMANHO_V9      # o resto é reserva
    for nome in ("CABECALHO_ID_TAMANHO", "CABECALHO_HOSTNAME_TAMANHO", "CABECALHO_COMANDO_TAMANHO"):
        assert inteiro_c(defines[nome]) == getattr(cab, nome), nome
    # as esperas de CS padrão que o resumo do cabeçalho cita são as do firmware
    h = _memoria_pru_sem_comentarios()
    padrao = tuple(inteiro_c(re.search(rf"#\s*define\s+ATRASO_CS_{n}_PADRAO\s+(\w+)", h).group(1))
                   for n in ("SETUP", "HOLD", "ALTO"))
    assert padrao == cab.ATRASOS_CS_PADRAO


def test_a_reserva_da_v9_vem_logo_depois_da_extensao_e_bate_com_o_python(fonte_c, defines):
    """[16/11/2026] Os campos que entram na reserva sem mudar a versão (o fim escrito pelo computador, na saída contínua
    que caiu): a struct cabecalho_reserva_campos, logo depois da extensão na cabecalho_arquivo, e o _FORMATO_RESERVA_V9
    do Python, no byte 1024 + a extensão."""
    import struct
    corpo = re.search(r"struct\s+cabecalho_reserva_campos\s*\{(.*?)\}\s*__attribute__\(\(packed\)\)", fonte_c, re.S)
    assert corpo, "struct cabecalho_reserva_campos (packed) não encontrada em ler_adc.c"
    assert normalizar(_campos_do_corpo(corpo.group(1), defines)) == normalizar(
        formato_struct_python(cab._FORMATO_RESERVA_V9))
    arquivo = re.search(r"struct\s+cabecalho_arquivo\s*\{(.*?)\}\s*__attribute__\(\(packed\)\)", fonte_c, re.S)
    membros = re.findall(r"^\s*(struct\s+\w+|uint8_t)\s+(\w+)", arquivo.group(1), re.M)
    assert [nome for _, nome in membros] == ["campos", "extensao", "reserva", "reservado"]
    assert cab._OFFSET_RESERVA_V9 == cab.CABECALHO_TAMANHO_TOTAL + struct.calcsize(cab._FORMATO_EXTENSAO_V9)
    assert cab._OFFSET_RESERVA_V9 + struct.calcsize(cab._FORMATO_RESERVA_V9) <= cab.CABECALHO_TAMANHO_V9


def test_v8_ocupa_os_1024_bytes_e_mantem_os_campos_da_v7_do_byte_404_ao_771():
    """Os scripts leem grandeza, sonda, faixa e contadores por offset: a v8 não pode tê-los mudado de lugar."""
    v7 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V7))
    v8 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V8))
    assert cab._TAMANHO_CAMPOS_V8 == cab.CABECALHO_TAMANHO_TOTAL == 1024
    assert cab._OFFSET_HEADER_CRC32_V8 == 1020

    def offset(campos, i):
        return struct.calcsize("<" + "".join(f"{n}{c}" for c, n in campos[:i]))

    # v7: ... 64s titulo, 256s descricao, depois grandeza (8 B) até divergencias_fase_c, e o CRC
    i7 = next(i for i, campo in enumerate(v7) if campo == ("s", 256)) + 1
    i8 = next(i for i, campo in enumerate(v8) if campo == ("s", cab.CABECALHO_KERNEL_TAMANHO)) + 5
    assert offset(v7, i7) == offset(v8, i8) == 404
    meio = len(v7) - 1 - i7                                      # os campos da v7 entre a descrição e o CRC
    assert v8[i8:i8 + meio] == v7[i7:-1]
    assert offset(v8, i8 + meio) == 772 and v8[i8 + meio] == ("s", cab.CABECALHO_TITULO_TAMANHO)
    assert offset(v8, i8 - 6) == 84 and v8[i8 - 6] == ("s", cab.CABECALHO_DESCRICAO_TAMANHO)


def test_v4_e_o_prefixo_de_v5_sem_a_versao_do_firmware():
    v4 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V4))
    v5 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V5))
    assert v5[:-4] == v4[:-1]
    assert v5[-4:] == [("s", cab.CABECALHO_VERSAO_FIRMWARE_TAMANHO), ("d", 1), ("I", 1), ("I", 1)]   # + nº de buffers e o CRC


def test_v5_e_o_prefixo_de_v6_sem_a_grade_de_tempo():
    v5 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V5))
    v6 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V6))
    assert v6[:-5] == v5[:-1] and v6[-5:] == [("I", 1)] * 5      # folga, atraso, ciclos do rebase, protocolo e o CRC


def test_v6_e_o_prefixo_de_v7_sem_o_spi():
    v6 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V6))
    v7 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V7))
    assert v7[:-4] == v6[:-1] and v7[-4:] == [("I", 1)] * 4      # modo do SPI, as 2 divergências e o CRC


def test_buffers_ping_pong_do_cabecalho_e_o_que_o_ler_adc_mapeia(defines):
    """O nº de buffers gravado é o mesmo que o ler_adc usa para mapear a DDR (nenhum '* 2' solto)."""
    assert inteiro_c(defines["BUFFERS_PING_PONG"]) == 2
    fonte = LER_ADC_C.read_text(encoding="utf-8")
    assert "bytes_por_buffer * 2" not in fonte and fonte.count("bytes_por_buffer * BUFFERS_PING_PONG") >= 2


def test_o_makefile_passa_a_versao_do_firmware():
    """O ler_adc grava VERSAO_FIRMWARE no cabeçalho: sem o -D do Makefile, toda captura sairia 'desconhecida'."""
    makefile = (FIRMWARE / "Makefile").read_text(encoding="utf-8")
    assert "-DVERSAO_FIRMWARE=" in makefile and "git describe" in makefile and "VERSAO" in makefile


def test_tamanhos_derivados(fonte_c, defines):
    assert cab._TAMANHO_CAMPOS_V2 == struct.calcsize(cab._FORMATO_CABECALHO_V2) == 672
    assert cab._TAMANHO_CAMPOS_V3 == struct.calcsize(cab._FORMATO_CABECALHO_V3) == 680
    assert cab._TAMANHO_CAMPOS_V3 < inteiro_c(defines["CABECALHO_TAMANHO_TOTAL"])
    assert cab._OFFSET_HEADER_CRC32_V2 == cab._TAMANHO_CAMPOS_V2 - 4 == 668   # o CRC é o ÚLTIMO campo
    assert cab._OFFSET_HEADER_CRC32_V3 == cab._TAMANHO_CAMPOS_V3 - 4 == 676
    assert cab._TAMANHO_CAMPOS_V4 == struct.calcsize(cab._FORMATO_CABECALHO_V4) == 704
    assert cab._OFFSET_HEADER_CRC32_V4 == cab._TAMANHO_CAMPOS_V4 - 4 == 700
    assert cab._TAMANHO_CAMPOS_V5 == struct.calcsize(cab._FORMATO_CABECALHO_V5) == 748
    assert cab._OFFSET_HEADER_CRC32_V5 == cab._TAMANHO_CAMPOS_V5 - 4 == 744
    assert cab._TAMANHO_CAMPOS_V6 == struct.calcsize(cab._FORMATO_CABECALHO_V6) == 764
    assert cab._OFFSET_HEADER_CRC32_V6 == cab._TAMANHO_CAMPOS_V6 - 4 == 760
    assert cab._TAMANHO_CAMPOS_V7 == struct.calcsize(cab._FORMATO_CABECALHO_V7) == 776
    assert cab._OFFSET_HEADER_CRC32_V7 == cab._TAMANHO_CAMPOS_V7 - 4 == 772
    assert cab._TAMANHO_CAMPOS_V7 < inteiro_c(defines["CABECALHO_TAMANHO_TOTAL"])
    assert cab._TAMANHO_CAMPOS_V8 == struct.calcsize(cab._FORMATO_CABECALHO_V8) == 1024
    assert cab._OFFSET_HEADER_CRC32_V8 == cab._TAMANHO_CAMPOS_V8 - 4 == 1020
    for fmt, contagens in ((cab._FORMATO_CABECALHO_V3, cab._CONTAGENS_CABECALHO_V3),
                           (cab._FORMATO_CABECALHO_V4, cab._CONTAGENS_CABECALHO_V4),
                           (cab._FORMATO_CABECALHO_V5, cab._CONTAGENS_CABECALHO_V5),
                           (cab._FORMATO_CABECALHO_V6, cab._CONTAGENS_CABECALHO_V6),
                           (cab._FORMATO_CABECALHO_V7, cab._CONTAGENS_CABECALHO_V7),
                           (cab._FORMATO_CABECALHO_V8, cab._CONTAGENS_CABECALHO_V8)):
        assert sum(contagens) == len(struct.unpack(fmt, bytes(struct.calcsize(fmt))))


def test_v3_e_o_prefixo_de_v4_sem_a_integridade():
    v3 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V3))
    v4 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V4))
    assert v4[:-7] == v3[:-1] and v4[-7:] == [("I", 1)] * 7      # 3 contadores + 3 atrasos + o CRC


def test_offsets_do_cabecalho_usados_pelo_coletar_sonda():
    """O coletar.sh sonda (coleta/sonda.sh) lê o cabeçalho por offsets fixos (od); precisam bater com o layout v3."""
    sh = (FIRMWARE / "coleta" / "sonda.sh").read_text(encoding="utf-8")
    offs = {m.group(1): int(m.group(2)) for m in re.finditer(r"readonly (CAB_(?:OFF|TAM)_\w+)=(\d+)", sh)}
    off_faixa = cab._TAMANHO_CAMPOS_V2 - 4                                   # logo depois de sonda_id_por_canal, antes do CRC
    assert offs["CAB_OFF_CRC_V2"] == cab._OFFSET_HEADER_CRC32_V2
    assert offs["CAB_OFF_FAIXA_ADC"] == off_faixa
    assert offs["CAB_OFF_CRC_V3"] == cab._OFFSET_HEADER_CRC32_V3 == off_faixa + const.ADS8688_MAX_CANAIS
    # v4: contadores de integridade logo depois da faixa, onde ficava o CRC da v3
    assert offs["CAB_OFF_ATRASADAS"] == cab._OFFSET_HEADER_CRC32_V3
    assert offs["CAB_OFF_SOBRESCRITOS"] == offs["CAB_OFF_ATRASADAS"] + 4
    assert offs["CAB_OFF_PREAMBULO"] == offs["CAB_OFF_ATRASADAS"] + 8
    assert offs["CAB_OFF_CRC_V4"] == cab._OFFSET_HEADER_CRC32_V4
    assert offs["CAB_OFF_CRC_V5"] == cab._OFFSET_HEADER_CRC32_V5
    assert offs["CAB_OFF_CRC_V6"] == cab._OFFSET_HEADER_CRC32_V6
    assert offs["CAB_OFF_CRC_V7"] == cab._OFFSET_HEADER_CRC32_V7
    assert offs["CAB_OFF_CRC_V8"] == cab._OFFSET_HEADER_CRC32_V8
    assert offs["CAB_OFF_SONDA_ID"] + const.ADS8688_MAX_CANAIS * cab.CABECALHO_SONDA_ID_TAMANHO == off_faixa
    assert offs["CAB_OFF_GRANDEZA"] + const.ADS8688_MAX_CANAIS == offs["CAB_OFF_SONDA_ID"]
    assert offs["CAB_TAM_SONDA_ID"] == cab.CABECALHO_SONDA_ID_TAMANHO


def test_offsets_do_cabecalho_usados_pelo_coletar_conferir(fonte_c, defines):
    """O coletar.sh conferir (coleta/comum.sh) lê os campos do sistema do cabeçalho v8 por offsets fixos (od, dd): têm
    de ser os da struct do ler_adc.c."""
    corpo = re.search(r"struct\s+cabecalho_arquivo_campos\s*\{(.*?)\}\s*__attribute__\(\(packed\)\)", fonte_c, re.S).group(1)
    tamanhos = {"uint32_t": 4, "uint64_t": 8, "double": 8, "uint8_t": 1, "char": 1}
    offsets, posicao = {}, 0
    for linha in filter(None, (parte.strip() for parte in corpo.split(";"))):
        tipo, nome, dims = re.fullmatch(r"(\w+)\s+(\w+)((?:\[[^\]]+\])*)", linha).groups()
        offsets[nome] = posicao
        n = tamanhos[tipo]
        for d in re.findall(r"\[([^\]]+)\]", dims):
            d = d.strip()
            n *= max_canais_c() if d == "ADS8688_MAX_CANAIS" else inteiro_c(defines.get(d, d))
        posicao += n
    assert posicao == cab.CABECALHO_TAMANHO_TOTAL
    sh = (FIRMWARE / "coleta" / "comum.sh").read_text(encoding="utf-8")
    usados = {m.group(1): int(m.group(2)) for m in re.finditer(r"^(CAB_\w+)=(\d+)", sh, re.M)}
    assert usados == {"CAB_VERSAO": offsets["versao_cabecalho"], "CAB_TAMANHO": offsets["tamanho_cabecalho"],
                      "CAB_INSTANTE": offsets["timestamp_unix"],
                      "CAB_KERNEL": offsets["kernel"], "CAB_RELOGIO": offsets["relogio_sincronizado"],
                      "CAB_VERSAO_FIRMWARE": offsets["versao_firmware"],
                      "CAB_PROTOCOLO_PRU": offsets["versao_protocolo_pru"],
                      "CAB_SISTEMA": offsets["sistema_operacional"], "CAB_PLACA": offsets["placa"],
                      "CAB_DISCO_TOTAL": offsets["disco_saida_total_kib"],
                      "CAB_DISCO_LIVRE_FIM": offsets["disco_saida_livre_fim_kib"]}


def test_v2_e_o_prefixo_de_v3_sem_faixa_adc():
    v2 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V2))
    v3 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V3))
    assert v3[:-1 - const.ADS8688_MAX_CANAIS] == v2[:-1] and v3[-1] == v2[-1] == ("I", 1)
    assert v3[-1 - const.ADS8688_MAX_CANAIS:-1] == [("B", 1)] * const.ADS8688_MAX_CANAIS


def test_v1_e_o_prefixo_de_v2_sem_grandeza_e_sonda():
    v1 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V1))
    v2 = normalizar(formato_struct_python(cab._FORMATO_CABECALHO_V2))
    grandeza_e_sonda = [("B", 1)] * const.ADS8688_MAX_CANAIS + [("s", cab.CABECALHO_SONDA_ID_TAMANHO)] * const.ADS8688_MAX_CANAIS
    assert v2[:-1 - len(grandeza_e_sonda)] == v1[:-1] and v2[-1] == v1[-1] == ("I", 1)


def test_crc32_do_firmware_e_o_mesmo_polinomio_do_zlib(fonte_c):
    assert "0xEDB88320u" in fonte_c, "polinômio do CRC mudou no firmware -- o Python usa zlib.crc32 (0xEDB88320)"


# ---------------------------------------------------------------------------
# Faixa de entrada do ADC por canal (RANGE_SELn do ADS8688)
# ---------------------------------------------------------------------------

def _memoria_pru_sem_comentarios() -> str:
    return sem_comentarios(MEMORIA_PRU_H.read_text(encoding="utf-8"))


def test_codigos_de_faixa_do_adc(fonte_c, defines):
    assert inteiro_c(defines["FAIXA_ADC_NAO_USADA"]) == const.FAIXA_ADC_NAO_USADA
    m = re.search(r"FAIXA_ADC_ESPAN_V\[\]\s*=\s*\{([^}]*)\}", fonte_c)
    assert m, "tabela FAIXA_ADC_ESPAN_V não encontrada em ler_adc.c"
    espans_c = [float(v) for v in m.group(1).split(",")]
    assert espans_c == [const.FAIXAS_ADC_TOTAL_V[c] for c in range(len(espans_c))]
    assert inteiro_c(defines["FAIXA_ADC_NUM_CODIGOS"]) == len(const.FAIXAS_ADC_TOTAL_V) == len(espans_c)
    assert defines["FAIXA_ADC_PADRAO"] == "ADS8688_FAIXA_2_5_VREF" and const.FAIXAS_ADC_TOTAL_V[0] == 20.48   # padrão = reset do ADC


def test_faixas_do_adc_batem_com_a_definicao_do_ads8688():
    """Código c -> ±2,5·VREF/2^c com VREF = 4,096 V: o fundo de escala TOTAL é 5·VREF/2^c."""
    for codigo, total_v in const.FAIXAS_ADC_TOTAL_V.items():
        assert total_v == pytest.approx(5 * 4.096 / 2 ** codigo)


def test_codigos_de_faixa_em_memoria_pru_h():
    h = _memoria_pru_sem_comentarios()
    codigos = {m.group(1): inteiro_c(m.group(2)) for m in re.finditer(r"#\s*define\s+(ADS8688_FAIXA_\w+)\s+(\w+)", h)}
    assert codigos == {"ADS8688_FAIXA_2_5_VREF": 0, "ADS8688_FAIXA_1_25_VREF": 1, "ADS8688_FAIXA_0_625_VREF": 2}
    assert sorted(codigos.values()) == sorted(const.FAIXAS_ADC_TOTAL_V)


def test_offsets_da_memoria_compartilhada_pru():
    """spi_core.asm lê auto_seq_mask/range_sel por offset FIXO (LBBO); a struct tem de ter os campos lá."""
    h = _memoria_pru_sem_comentarios()
    corpo = re.search(r"struct\s+shared_control\s*\{(.*?)\}", h, re.S).group(1)
    nomes = re.findall(r"uint32_t\s+(\w+)\s*;", corpo)
    offsets = {nome: 4 * i for i, nome in enumerate(nomes)}
    assert offsets["config_ready"] == 24 and offsets["auto_seq_mask"] == 28 and offsets["range_sel"] == 32
    # integridade (PRU -> ARM) e atrasos de CS (ARM -> PRU): o assembly os lê/escreve em bloco de 12 bytes
    assert [offsets[n] for n in ("amostras_atrasadas", "buffers_sobrescritos", "quadros_preambulo_ruim")] == [36, 40, 44]
    assert [offsets[n] for n in ("atraso_cs_setup", "atraso_cs_hold", "atraso_cs_alto")] == [48, 52, 56]
    asm = sem_comentarios_asm((FIRMWARE / "spi_core.asm").read_text(encoding="utf-8"))
    assert "SBBO &r6, r14, 36, 12" in asm and "LBBO &r9, r14, 48, 12" in asm
    # grade de tempo (PRU -> ARM, 22/10/2026): folga e atraso num bloco de 8 bytes, depois ciclos do rebase e protocolo
    assert [offsets[n] for n in ("folga_minima_ciclos", "atraso_maximo_ciclos", "ciclos_rebase",
                                 "versao_protocolo_pru")] == [60, 64, 68, 72]
    assert "SBBO &r12, r14, 60, 8" in asm and "SBBO &r29, r14, 68, 4" in asm
    # SPI rápido (22/10/2026, protocolo 3): o modo (ARM -> PRU) e as divergências entre as fases (PRU -> ARM)
    assert [offsets[n] for n in ("modo_spi", "divergencias_fase_a", "divergencias_fase_c")] == [76, 80, 84]
    assert "LBBO &r2, r14, 76, 4" in asm and "SBBO &r0, r14, 80, 4" in asm and "SBBO &r3, r14, 84, 4" in asm


def test_modos_do_spi_no_c_no_assembly_e_no_python():
    """MODO_SPI_* de memoria_pru.h: o assembly testa 0 (o SPI lento), 1 (fase A) e 2 (fase B); o resto é a C."""
    h = _memoria_pru_sem_comentarios()
    modos = {m.group(1): inteiro_c(m.group(2)) for m in re.finditer(r"#\s*define\s+(MODO_SPI_\w+)\s+(\w+)", h)}
    assert modos == {"MODO_SPI_LENTO": 0, "MODO_SPI_RAPIDO_A": 1, "MODO_SPI_RAPIDO_B": 2, "MODO_SPI_RAPIDO_C": 3}
    asm = sem_comentarios_asm((FIRMWARE / "spi_core.asm").read_text(encoding="utf-8"))
    assert "QBNE salta_para_o_quadro_rapido, r2, 0" in asm
    assert "QBEQ fase_rapida_pronta, r2, 2" in asm and "QBEQ fase_rapida_a, r2, 1" in asm


def test_versao_do_protocolo_pru_e_a_mesma_no_c_e_no_assembly():
    """O ler_adc recusa a captura se a PRU não escreve VERSAO_PROTOCOLO_PRU: o assembly tem de escrever o mesmo número."""
    h = _memoria_pru_sem_comentarios()
    versao_c = inteiro_c(re.search(r"#\s*define\s+VERSAO_PROTOCOLO_PRU\s+(\w+)", h).group(1))
    asm = sem_comentarios_asm((FIRMWARE / "spi_core.asm").read_text(encoding="utf-8"))
    m = re.search(r"LDI r20, (\d+)\s+SBBO &r20, r14, 72, 4", asm)
    assert m, "o spi_core.asm não escreve a versão do protocolo (offset 72)"
    assert int(m.group(1)) == versao_c
    assert "VERSAO_PROTOCOLO_PRU" in LER_ADC_C.read_text(encoding="utf-8")


def sem_comentarios_asm(texto: str) -> str:
    return "\n".join(ln.split(";", 1)[0] for ln in texto.splitlines())


def test_amostras_por_buffer_sao_as_mesmas_no_c_no_assembly_e_nos_scripts():
    """SAMPLES_PER_BUFFER (o máximo, e o tamanho quando o ARM não pede outro) é sincronizado à mão: o assembly não
    enxerga o #define (o valor está escrito em dois LDI de 16 bits). Se um lado mudar sozinho, a PRU enche um buffer de
    um tamanho e o ARM grava blocos de outro. E o tamanho pedido vem do offset do amostras_por_buffer."""
    h = _memoria_pru_sem_comentarios()
    no_c = inteiro_c(re.search(r"#\s*define\s+SAMPLES_PER_BUFFER\s+(\w+)", h).group(1))
    asm = sem_comentarios_asm((FIRMWARE / "spi_core.asm").read_text(encoding="utf-8"))
    baixo = int(re.search(r"LDI\s+r4\.w0\s*,\s*(\w+)", asm).group(1), 0)
    alto = int(re.search(r"LDI\s+r4\.w2\s*,\s*(\w+)", asm).group(1), 0)
    assert (alto << 16) | baixo == no_c
    corpo = re.search(r"struct\s+shared_control\s*\{(.*?)\}", h, re.S).group(1)
    offsets = {nome: 4 * i for i, nome in enumerate(re.findall(r"uint32_t\s+(\w+)\s*;", corpo))}
    assert offsets["amostras_por_buffer"] == 88 and "LBBO &r4, r14, 88, 4" in asm
    minimo = inteiro_c(re.search(r"#\s*define\s+AMOSTRAS_POR_BUFFER_MIN\s+(\w+)", h).group(1))
    assert 7 < minimo < no_c         # a PRU precisa de mais de 7 (os eventos de cada troca)
    from sh_placa.pedido import AMOSTRAS_POR_BLOCO_MAXIMO, AMOSTRAS_POR_BLOCO_MINIMO
    assert (AMOSTRAS_POR_BLOCO_MINIMO, AMOSTRAS_POR_BLOCO_MAXIMO) == (minimo, no_c)
    comum = (FIRMWARE / "coleta" / "comum.sh").read_text(encoding="utf-8")
    assert int(re.search(r"^AMOSTRAS_POR_BLOCO=(\d+)", comum, re.M).group(1)) == no_c
    from pru_falsa import AMOSTRAS_POR_BLOCO, CAMPOS
    assert AMOSTRAS_POR_BLOCO == no_c
    # ... e os offsets que a PRU falsa dos testes usa são os da struct shared_control.
    campos = re.findall(r"volatile\s+uint32_t\s+(\w+)\s*;", h[h.index("struct shared_control"):])
    assert CAMPOS == {nome: 4 * k for k, nome in enumerate(campos)}


def test_atrasos_de_cs_padrao_do_c_e_do_assembly_sao_os_mesmos():
    """0 no campo = o padrão do assembly; o ler_adc grava o seu padrão: os dois têm de ser o mesmo (3/1/3, o mínimo do
    datasheet, desde 21/10/2026; era 200/100/100)."""
    h = _memoria_pru_sem_comentarios()
    padrao_c = [inteiro_c(re.search(rf"#\s*define\s+ATRASO_CS_{n}_PADRAO\s+(\w+)", h).group(1))
                for n in ("SETUP", "HOLD", "ALTO")]
    asm = sem_comentarios_asm((FIRMWARE / "spi_core.asm").read_text(encoding="utf-8"))
    padrao_asm = [int(re.search(rf"QBNE atraso_{n}_ok, r{r}, 0\s+LDI r{r}, (\d+)", asm).group(1))
                  for n, r in (("setup", 9), ("hold", 10), ("alto", 11))]
    assert padrao_c == padrao_asm == [3, 1, 3]


def test_taxa_padrao_do_ler_adc_divide_200_mhz_e_passa_de_300_ks(fonte_c):
    """Sem a frequência, o ler_adc usa FREQUENCIA_PADRAO_HZ: exata (o arredondamento dos ticks não a desloca) e acima
    de 300 kS/s (Nyquist acima de 150 kHz com 1 canal)."""
    padrao = inteiro_c(re.search(r"#\s*define\s+FREQUENCIA_PADRAO_HZ\s+(\w+)", fonte_c).group(1))
    assert 200_000_000 % padrao == 0 and padrao >= 300_000
