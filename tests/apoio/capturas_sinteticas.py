"""Gerador de capturas sintéticas (``.bin`` com cabeçalho "SHAN") para os testes.

Não precisa de hardware: monta o ``.bin`` exatamente como ``firmware/ler_adc.c``
gravaria (cabeçalho de 1024 B v1, v2 ou v3 + amostras intercaladas), a partir de
sinais em Volts no pino do ADC. Também sintetiza uma "sonda" de resposta em
frequência CONHECIDA (passa-baixa de 1ª ordem, fc = 30 kHz) para os testes de
calibração/correção.

Convenção do ADC (a mesma de ``adc_tool``): ``uint16`` com offset = faixa/2.

Faixa do ADC: por padrão o cabeçalho é v2 (que não registra a faixa) e as amostras são codificadas com
``FAIXA`` = 20.48 V totais -- a faixa de reset do ADC, que as ferramentas assumem sem cabeçalho v3. Com ``faixas_adc_total_v=(...)`` (um valor
por canal: 20.48, 10.24 ou 5.12) o cabeçalho sai v3, com o código de faixa de cada canal, e cada canal é
codificado com a SUA faixa, como o ADS8688 faria.
"""

from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from supraharmonicos.cabecalho import CabecalhoArquivo

FAIXA = 20.48  # V (ADS8688 +-FAIXA/2 em uint16): a faixa de reset, a que as ferramentas assumem sem cabeçalho v3
FS_TOTAL_2CH = 400_000  # Hz, total -> 200 kHz por canal com 2 canais
R_SHUNT = 0.1  # ohm
SENS_NOMINAL = 0.1  # V/A (sonda 100 mV/A -> --ganho 10)

# 19 pontos ~log-espaçados: com poucos pontos o erro de INTERPOLAÇÃO (PCHIP)
# domina -- medido na auditoria para esta sonda de 1 polo: 7 pts -> 1,9 %,
# 12 -> 0,6 %, 18 -> 0,17 %, 25 -> 0,06 % (docs/probe-profile-audit.md).
FREQS_CAL = [
    100,
    150,
    220,
    330,
    470,
    680,
    1000,
    1500,
    2200,
    3300,
    4700,
    6800,
    10000,
    15000,
    22000,
    33000,
    47000,
    68000,
    80000,
]
TONS_PRODUCAO = [(50.0, 10.0), (2500.0, 0.2), (9000.0, 0.1), (20000.0, 0.1), (40000.0, 0.1)]

FMT_V1 = "<4sIIQIII8BIIIIIdQQ64s256sI"
FMT_V2 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * 8 + "I"
FMT_V3 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * 8 + "8BI"
FMT_V4 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * 8 + "8BIII3II"
FMT_V5 = "<4sIIQIII8BIIIIIdQQ64s256s8B" + "32s" * 8 + "8BIII3I32sdII"
FMT_V6 = FMT_V5[:-1] + "IIIII"
FMT_V7 = FMT_V6[:-1] + "IIII"
# v8: a descrição (272) e parte do sistema no lugar do título e da descrição antigos; o título (128) e o resto do
# sistema no lugar do padding; do byte 404 ao 771, como na v7; o CRC no byte 1020.
FMT_V8 = (
    "<4sIIQIII8BIIIIIdQQ"
    + "272s32sIIII"
    + "8B"
    + "32s" * 8
    + "8BIII3I32sdI"
    + "IIII"
    + "III"
    + "128s64s32sIIIIII"
    + "I"
)
SISTEMA_PADRAO = {
    "kernel": "5.10.168-ti-r72",
    "ns": 123456789,
    "relogio": 1,
    "uptime": 3600,
    "carga": 250,
    "sistema": "BeagleBoard.org Debian Bullseye IoT Image 2023-09-02",
    "placa": "A335BNLT 00C0 3714BBBK1234",
    "saida": (3_500_000, 2_000_000, 1_900_000),
    "programa": (3_500_000, 2_000_000),
    "memoria": 300_000,
}
CODIGO_DA_FAIXA = {20.48: 0, 10.24: 1, 5.12: 2}  # fundo de escala total (V) -> código RANGE_SELn


def planta_h(f, fc_lp: float = 30e3, fc_hp: float = 5.0):
    """Magnitude 'verdadeira' (linear) da sonda simulada."""
    f = np.asarray(f, dtype=np.float64)
    return 1.0 / np.sqrt(1.0 + (f / fc_lp) ** 2) / np.sqrt(1.0 + (fc_hp / np.maximum(f, 1e-9)) ** 2)


def escrever_perfil_sonda(pasta: Path, nome: str = "sonda_teste") -> Path:
    """O perfil da sonda simulada (``planta_h`` nos ``FREQS_CAL``) em ``pasta/nome.json``, como o ``gerar_perfil``
    o gravaria; ``pasta`` é a pasta das sondas (``--sondas-dir``)."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    perfil = {
        "id": nome,
        "tipo": "resposta_frequencia",
        "pontos": [{"freq_hz": float(f), "ganho": float(planta_h(f))} for f in FREQS_CAL],
    }
    caminho = pasta / f"{nome}.json"
    caminho.write_text(json.dumps(perfil), encoding="utf-8")
    return caminho


def volts_para_codigos(v: np.ndarray, formato: str = "uint16", faixa: float = FAIXA) -> np.ndarray:
    if formato == "uint16":
        return np.clip(np.round((v + faixa / 2) / faixa * 65536), 0, 65535).astype("<u2")
    return np.clip(np.round(v / faixa * 32768), -32768, 32767).astype("<i2")


# v9: os 1024 bytes da v8 e, do byte 1024 em diante, a extensão (o resto dos 4096 bytes é reserva, zerada).
FMT_EXTENSAO_V9 = "<IQIId16s32s512s8d8H8H8Q8d8d"
EXTENSAO_PADRAO = {
    "fim": (1_700_000_010, 500_000_000),
    "pior_bloco_ms": 160,
    "duracao": 10.5,
    "id": "00112233445566778899aabbccddeeff",
    "hostname": "beaglebone",
    "comando": "400000 1 --blocos 4 -o teste.bin",
    "ganhos": [],
    "minimos": [],
    "maximos": [],
    "saturadas": [],
    "medias": [],
    "desvios": [],
}


def montar_cabecalho(
    n_por_canal: int,
    canais,
    grandezas,
    sondas,
    fs_total: int,
    versao: int = 2,
    titulo: str = "teste",
    descricao: str = "sintetico",
    crc_valido: bool = True,
    total_amostras: int | None = None,
    codigos_faixa_adc=None,
    integridade=(0, 0, 0),
    atrasos_cs=(200, 100, 100),
    amostras_por_buffer: int = 1048576,
    versao_firmware: str = "v0.0-teste",
    taxa_medida_hz: float = 0.0,
    grade=(20, 0, 2, 2),
    blocos: int = 1,
    spi=(0, 0, 0),
    sistema: dict | None = None,
    crc_amostras: int = 0,
    extensao: dict | None = None,
    timestamp_unix: int = 1_700_000_000,
) -> bytes:
    """Cabeçalho de 1024 bytes (v1 a v8) com CRC-32 correto (ou propositalmente errado).

    ``codigos_faixa_adc`` (v3+): um código de faixa por canal (padrão: 0 = ±10,24 V em todos).
    ``integridade`` (v4): (amostras_atrasadas, buffers_sobrescritos, quadros_preambulo_ruim); ``atrasos_cs`` (v4):
    as iterações de setup/hold/alto do CS. ``amostras_por_buffer``: o tamanho do bloco da PRU (o do firmware é
    1.048.576; menor, para um teste ter trocas de buffer numa captura curta). ``versao_firmware`` e
    ``taxa_medida_hz`` (v5): o git describe do build e a taxa medida pelo ARM (0 = não medida). ``grade`` (v6):
    (folga_minima_ciclos, atraso_maximo_ciclos, ciclos_rebase, versao_protocolo_pru). ``blocos``: blocos_gravados (a
    PRU só publica a folga na troca de buffer: com 1 bloco ela não vale, na v6). ``spi`` (v7): (modo_spi,
    divergencias_fase_a, divergencias_fase_c). ``sistema`` (v8): as chaves de ``SISTEMA_PADRAO`` que mudam.
    ``crc_amostras`` e ``extensao`` (v9, cabeçalho de 4096 bytes): o CRC-32 das amostras e as chaves de
    ``EXTENSAO_PADRAO`` que mudam (o identificador, a máquina, o comando, o ganho e o sinal de cada canal)."""
    k = len(canais)
    lista = list(canais) + [0xFF] * (8 - k)
    mascara = sum(1 << c for c in canais)
    total = k * n_por_canal if total_amostras is None else total_amostras
    comuns = [
        b"SHAN",
        versao,
        1024,
        int(timestamp_unix),
        int(fs_total),
        mascara,
        k,
        *lista,
        amostras_por_buffer,
        2,
        200_000_000,
        200_000_000 // int(fs_total),
        0,
        n_por_canal / (fs_total / k),
        blocos,
        total,
        titulo.encode("utf-8"),
        descricao.encode("utf-8"),
    ]
    if versao >= 3:
        gr = list(grandezas) + [0xFF] * (8 - k)
        ids = [s.encode("ascii") for s in sondas] + [b""] * (8 - k)
        codigos = list(codigos_faixa_adc if codigos_faixa_adc is not None else [0] * k) + [0xFF] * (8 - k)
        if versao >= 8:
            s = {**SISTEMA_PADRAO, **(sistema or {})}
            prefixo, (titulo_b, descricao_b) = comuns[:-2], comuns[-2:]
            fmt, vals = (
                FMT_V8,
                [
                    *prefixo,
                    descricao_b,
                    s["kernel"].encode(),
                    s["ns"],
                    s["relogio"],
                    s["uptime"],
                    s["carga"],
                    *gr,
                    *ids,
                    *codigos,
                    *integridade,
                    *atrasos_cs,
                    versao_firmware.encode("ascii"),
                    float(taxa_medida_hz),
                    2,
                    *grade,
                    *spi,
                    titulo_b,
                    s["sistema"].encode(),
                    s["placa"].encode(),
                    *s["saida"],
                    *s["programa"],
                    s["memoria"],
                    0,
                ],
            )
        elif versao >= 7:
            fmt, vals = (
                FMT_V7,
                [
                    *comuns,
                    *gr,
                    *ids,
                    *codigos,
                    *integridade,
                    *atrasos_cs,
                    versao_firmware.encode("ascii"),
                    float(taxa_medida_hz),
                    2,
                    *grade,
                    *spi,
                    0,
                ],
            )
        elif versao >= 6:
            fmt, vals = (
                FMT_V6,
                [
                    *comuns,
                    *gr,
                    *ids,
                    *codigos,
                    *integridade,
                    *atrasos_cs,
                    versao_firmware.encode("ascii"),
                    float(taxa_medida_hz),
                    2,
                    *grade,
                    0,
                ],
            )
        elif versao >= 5:
            fmt, vals = (
                FMT_V5,
                [
                    *comuns,
                    *gr,
                    *ids,
                    *codigos,
                    *integridade,
                    *atrasos_cs,
                    versao_firmware.encode("ascii"),
                    float(taxa_medida_hz),
                    2,
                    0,
                ],
            )
        elif versao >= 4:
            fmt, vals = FMT_V4, [*comuns, *gr, *ids, *codigos, *integridade, *atrasos_cs, 0]
        else:
            fmt, vals = FMT_V3, [*comuns, *gr, *ids, *codigos, 0]
    elif versao >= 2:
        gr = list(grandezas) + [0xFF] * (8 - k)
        ids = [s.encode("ascii") for s in sondas] + [b""] * (8 - k)
        fmt, vals = FMT_V2, [*comuns, *gr, *ids, 0]
    else:
        fmt, vals = FMT_V1, [*comuns, 0]
    bruto = bytearray(struct.pack(fmt, *vals))
    deslocamento_crc = struct.calcsize(fmt) - 4
    bruto += b"\x00" * (1024 - len(bruto))
    if versao >= 9:  # os 1024 bytes da v8 e a extensão, até 4096 bytes
        x = {**EXTENSAO_PADRAO, **(extensao or {})}

        def oito(valores, vazio: float = 0):
            return [*valores, *[vazio] * (8 - len(valores))]

        struct.pack_into("<I", bruto, 8, 4096)
        bruto += struct.pack(
            FMT_EXTENSAO_V9,
            crc_amostras,
            *x["fim"],
            x["pior_bloco_ms"],
            x["duracao"],
            bytes.fromhex(x["id"]),
            x["hostname"].encode(),
            x["comando"].encode(),
            *oito(x["ganhos"], 0.0),
            *oito(x["minimos"]),
            *oito(x["maximos"]),
            *oito(x["saturadas"]),
            *oito(x["medias"], 0.0),
            *oito(x["desvios"], 0.0),
        )
        bruto += b"\x00" * (4096 - len(bruto))
    crc = zlib.crc32(bytes(bruto))
    if not crc_valido:
        crc ^= 0xDEADBEEF
    struct.pack_into("<I", bruto, deslocamento_crc, crc)
    return bytes(bruto)


def regravar_crc(caminho: Path) -> None:
    """Recalcula o CRC-32 do cabeçalho depois de um teste editar um campo dele (título, descrição...), para que
    o teste confira só o efeito da edição -- e não o de um CRC quebrado."""
    bruto = bytearray(Path(caminho).read_bytes())
    versao = struct.unpack_from("<I", bruto, 4)[0]
    fmt = (
        FMT_V8
        if versao >= 8
        else FMT_V7
        if versao == 7
        else FMT_V6
        if versao == 6
        else FMT_V5
        if versao == 5
        else FMT_V4
        if versao == 4
        else FMT_V3
        if versao == 3
        else FMT_V2
        if versao == 2
        else FMT_V1
    )
    deslocamento_crc = struct.calcsize(fmt) - 4
    struct.pack_into("<I", bruto, deslocamento_crc, 0)
    tamanho = struct.unpack_from("<I", bruto, 8)[0] if versao >= 9 else 1024
    struct.pack_into("<I", bruto, deslocamento_crc, zlib.crc32(bytes(bruto[:tamanho])))
    Path(caminho).write_bytes(bytes(bruto))


def cabecalho_de(caminho: Path) -> CabecalhoArquivo:
    """O cabeçalho de uma captura que o tem: o ler_cabecalho devolve None sem ele, e o teste quer o cabeçalho."""
    from supraharmonicos.cabecalho import ler_cabecalho

    cabecalho = ler_cabecalho(caminho)
    assert cabecalho is not None, f"{caminho} não tem o cabeçalho SHAN"
    return cabecalho


def escrever_bin(
    caminho: Path,
    canais_v,
    canais=(0, 1),
    grandezas=(0, 1),
    sondas=("", ""),
    fs_total: int = FS_TOTAL_2CH,
    formato: str = "uint16",
    com_cabecalho: bool = True,
    faixas_adc_total_v=None,
    **kw_cabecalho,
) -> Path:
    """Grava um '.bin'. ``canais_v``: um array de Volts por canal, na ordem de ``canais``.

    ``faixas_adc_total_v``: fundo de escala total (V) de cada canal -- 20.48, 10.24 ou 5.12 (um valor por canal,
    ou um só para todos). Dá cabeçalho v3 e codifica cada canal com a sua faixa."""
    caminho = Path(caminho)
    k = len(canais)
    n = min(len(c) for c in canais_v)
    if faixas_adc_total_v is not None:
        faixas = [
            float(f)
            for f in (faixas_adc_total_v if hasattr(faixas_adc_total_v, "__len__") else [faixas_adc_total_v] * k)
        ]
        kw_cabecalho.setdefault("versao", 3)
        kw_cabecalho.setdefault("codigos_faixa_adc", [CODIGO_DA_FAIXA[f] for f in faixas])
    else:
        faixas = [FAIXA] * k
    codigos = np.empty(k * n, dtype="<u2" if formato == "uint16" else "<i2")
    for i, c in enumerate(canais_v):
        codigos[i::k] = volts_para_codigos(np.asarray(c[:n], dtype=np.float64), formato, faixas[i])
    with open(caminho, "wb") as f:
        if com_cabecalho:
            if (
                kw_cabecalho.get("versao", 2) >= 9
            ):  # o que o ler_adc mede e grava na extensão: o CRC e o sinal por canal
                kw_cabecalho.setdefault("crc_amostras", zlib.crc32(codigos.tobytes()))
                por_canal = [codigos[i::k].astype(np.float64) for i in range(k)]
                medido = {
                    "minimos": [int(c.min()) for c in por_canal],
                    "maximos": [int(c.max()) for c in por_canal],
                    "saturadas": [int(np.count_nonzero((c == 0) | (c == 65535))) for c in por_canal],
                    "medias": [float(c.mean()) for c in por_canal],
                    "desvios": [float(c.std()) for c in por_canal],
                }
                kw_cabecalho["extensao"] = {**medido, **kw_cabecalho.get("extensao", {})}
            f.write(montar_cabecalho(n, canais, grandezas, sondas, fs_total, **kw_cabecalho))
        f.write(codigos.tobytes())
    return caminho


def captura_calibracao(freq_hz: float, seed: int, dur_s: float = 0.5, fs_canal: float = 200_000.0):
    """(v_ref, v_sonda) no pino do ADC: tom de 1 A; ref = R*I (shunt), sonda = SENS*H(f)*I; ruído de 0,5 mV."""
    rng = np.random.default_rng(seed)
    n = int(dur_s * fs_canal)
    i = np.sin(2 * np.pi * freq_hz * np.arange(n) / fs_canal + rng.uniform(0, 2 * np.pi))
    return R_SHUNT * i + rng.normal(0, 5e-4, n), SENS_NOMINAL * planta_h(freq_hz) * i + rng.normal(0, 5e-4, n)


def criar_pasta_calibracao(pasta: Path, freqs=FREQS_CAL, reps: int = 2, nome_sonda: str = "sonda_teste") -> Path:
    """Pasta no formato de ``./coletar.sh sonda``: ``calibracao_<F>Hz_rep<N>.bin``."""
    pasta.mkdir(parents=True, exist_ok=True)
    rng, k = np.random.default_rng(1), 0
    for f in freqs:
        for r in range(1, reps + 1):
            vr, vs = captura_calibracao(f * (1 + rng.uniform(-0.01, 0.01)), seed=1000 + k)
            escrever_bin(pasta / f"calibracao_{f}Hz_rep{r}.bin", [vr, vs], (0, 1), (0, 1), ("", nome_sonda))
            k += 1
    return pasta


def captura_producao(
    caminho: Path, sonda_id: str = "sonda_teste", grandeza_canal1: int = 1, dur_s: float = 1.0
) -> Path:
    """Canal 0 = tensão (50 Hz); canal 1 = saída da sonda para a corrente ``TONS_PRODUCAO``."""
    fs, rng = 200_000.0, np.random.default_rng(5)
    n = int(dur_s * fs)
    t = np.arange(n) / fs
    v_sonda = sum(
        SENS_NOMINAL * planta_h(f) * a * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) for f, a in TONS_PRODUCAO
    )
    v_sonda = v_sonda + rng.normal(0, 5e-4, n)
    v_tensao = 3.25 * np.sin(2 * np.pi * 50 * t) + rng.normal(0, 5e-4, n)
    return escrever_bin(caminho, [v_tensao, v_sonda], (0, 1), (0, grandeza_canal1), ("", sonda_id))


def criar_pasta_calibracao_1canal(
    pasta: Path,
    freqs=FREQS_CAL,
    canal: int = 3,
    corrente_a: float = 1.0,
    nome_sonda: str = "sonda_teste",
    com_referencia_externa: bool = True,
    fs_total: int = 200_000,
    faixa_adc_total_v: float | None = None,
) -> Path:
    """Pasta no formato de ``coletar.sh sonda`` com UM canal só (a sonda) e, opcionalmente, o
    ``referencia_externa.csv`` com a tensão RMS lida "no osciloscópio" sobre o shunt (``R_SHUNT``).
    ``faixa_adc_total_v``: grava a faixa do ADC no cabeçalho (v3+), como o ``ler_adc --faixa-adc``."""
    pasta.mkdir(parents=True, exist_ok=True)
    linhas = ["arquivo,v_shunt_rms_V"]
    for k, f in enumerate(freqs):
        _, v_sonda = captura_calibracao(f, seed=2000 + k, fs_canal=float(fs_total))
        nome = f"calibracao_{f}Hz_rep1.bin"
        escrever_bin(
            pasta / nome,
            [v_sonda * corrente_a],
            (canal,),
            (1,),
            (nome_sonda,),
            fs_total=fs_total,
            faixas_adc_total_v=faixa_adc_total_v,
        )
        linhas.append(f"{nome},{R_SHUNT * corrente_a / np.sqrt(2):.6f}")
    if com_referencia_externa:
        (pasta / "referencia_externa.csv").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return pasta


def passa_baixa_2a_ordem(f, fc: float = 15e3):
    """Magnitude (linear) de um Butterworth de 2ª ordem -- o filtro interno do ADS8688 (~15 kHz, datasheet 8.3.5)."""
    return 1.0 / np.sqrt(1.0 + (np.asarray(f, dtype=np.float64) / fc) ** 4)


def escrever_m_osciloscopio(caminho: Path, valores: np.ndarray, fs: float) -> Path:
    """``.m`` no estilo de um osciloscópio: escalares do tempo + um vetor ``Y``."""
    corpo = " ".join(f"{x:.9g}" for x in valores)
    Path(caminho).write_text(
        f"% forma de onda sintetica\nTinterval = {1.0 / fs:.12g};\nTstart = 0;\nY = [{corpo}];\n", encoding="utf-8"
    )
    return Path(caminho)


def criar_pasta_amplitude_conhecida(
    pasta: Path,
    freqs=FREQS_CAL,
    canal: int = 3,
    amplitudes=lambda f: "500mVpp",
    fc: float = 15e3,
    fs_total: int = 200_000,
    dur_s: float = 0.5,
    nome_sonda: str = "sonda_teste",
    metadados: bool = True,
    erro_gerador: float = 1.0,
    nomes_livres: bool = False,
    osciloscopio: bool = False,
    ganho_nominal: float = 1.0,
) -> Path:
    """Pasta de calibração com 1 canal, injetando uma senoide de amplitude CONHECIDA e medindo o conjunto
    (passa-baixa de 2ª ordem em ``fc``). ``amplitudes(f)`` dá o texto ajustado no gerador (vai para ``ref: amp=``);
    o que o gerador de fato entrega é ``erro_gerador`` vezes isso (o ADC e o osciloscópio veem o valor real, o
    metadado guarda o valor do mostrador). ``osciloscopio`` grava ao lado de cada ``.bin`` um ``.m`` com o sinal real.
    ``ganho_nominal``: o ADC mede ``V_real * H(f)`` e é isso que ``--ganho`` converte em grandeza física."""
    from supraharmonicos.referencia import analisar_amplitude, formatar_referencia

    pasta.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    n = int(dur_s * fs_total)
    for k, f in enumerate(freqs):
        texto = amplitudes(f)
        pico_real = analisar_amplitude(texto).pico * erro_gerador
        f_real = f * (1 + rng.uniform(-0.004, 0.004))  # o gerador nunca acerta a frequência do mostrador
        fase = rng.uniform(0, 2 * np.pi)
        t = np.arange(n) / fs_total
        v_adc = pico_real * float(passa_baixa_2a_ordem(f_real, fc)) * np.sin(
            2 * np.pi * f_real * t + fase
        ) + rng.normal(0, 5e-4, n)
        nome = f"medicao_{k:02d}.bin" if nomes_livres else f"calibracao_{f}Hz_rep1.bin"
        descricao = formatar_referencia(f, texto) if metadados else "sem metadados"
        escrever_bin(pasta / nome, [v_adc], (canal,), (1,), (nome_sonda,), fs_total=fs_total, descricao=descricao)
        if osciloscopio:
            fs_osc = 200.0 * f_real  # 20 ciclos, 200 amostras por ciclo
            v_osc = pico_real * np.sin(2 * np.pi * f_real * np.arange(4000) / fs_osc + fase) + rng.normal(0, 2e-3, 4000)
            escrever_m_osciloscopio(pasta / (Path(nome).stem + ".m"), v_osc, fs_osc)
    return pasta


def serie_harmonica(coeficientes, f1: float, t0: float, fs: float, n: int, bloco: int = 2048) -> np.ndarray:
    """Σₖ Re(cₖ·e^{j2π·k·f1·tₘ}), k = 1..K (``coeficientes[k-1]``, complexos), nos instantes tₘ = t0 + m/fs,
    m = 0..n-1: a soma de |cₖ|·cos(2π·k·f1·tₘ + ∠cₖ), de uma vez por bloco de amostras.

    Dentro de um bloco, a soma é a transformada chirp-z dos cₖ, com a fase do começo do bloco já neles. Os blocos são
    curtos porque a fase do chirp cresce com o quadrado do índice: num bloco de 2 048, ela fica longe de onde o
    float64 perde a precisão, e a diferença para a soma termo a termo fica em ~1e-6 LSB. Termo a termo, a quadrada de
    256 Hz até 700 kHz (2 734 harmônicos) custava ~6 s por canal de 60 mil amostras."""
    from scipy.signal import czt

    c = np.asarray(coeficientes, dtype=complex)
    k = np.arange(1, len(c) + 1)
    giro = 2 * np.pi * f1 / fs  # a fase do 1º harmônico de uma amostra para a outra
    x = np.empty(n)
    for m0 in range(0, n, bloco):
        b = min(bloco, n - m0)
        a = c * np.exp(2j * np.pi * k * f1 * (t0 + m0 / fs))
        j = np.arange(b)
        # czt(a, b, w)[j] = Σᵢ aᵢ₊₁·w^{i·j}, com w = e^{j·giro}; o e^{j·giro·j} leva o índice i ao harmônico i + 1.
        x[m0 : m0 + b] = np.real(np.exp(1j * giro * j) * czt(a, b, np.exp(1j * giro)))
    return x


def quadrada_pela_cadeia(
    fs: float,
    f1: float,
    dur_s: float,
    duty: float = 0.5,
    f0: float = 24165.0,
    q: float = 0.5288,
    atraso_s: float = 3e-6,
    ppm: float = 43.0,
    amplitude_lsb: float = 6600.0,
    ruido_lsb: float = 0.79,
    ate_hz: float = 7e5,
    seed: int = 0,
    polo_hz: float | None = None,
    inl_lsb: float = 0.0,
    offset_lsb: float = 0.0,
    passa_alta_hz: float | None = None,
) -> np.ndarray:
    """Códigos uint16 de uma quadrada (±``amplitude_lsb``, duty ``duty``) vista pelo ADC depois de um passa-baixa de
    2ª ordem (f0, Q) e de um atraso puro, com o relógio do gerador ``ppm`` acima do da PRU, o aliasing dos harmônicos
    até ``ate_hz``, o ruído e a quantização. É o que o ``medir_fase.py`` recebe da bancada (S2). ``polo_hz``: um polo
    real a mais (a cadeia deixa de ser um 2ª ordem). ``inl_lsb``: a não linearidade integral do ADC (uma curva suave
    de amplitude ``inl_lsb`` sobre o código), o que faz espúrios nos harmônicos fracos. ``offset_lsb``: o nível DC
    (o offset do gerador): as bordas atravessam outros códigos. ``passa_alta_hz``: um passa-alta de 1ª ordem a mais
    (o de um TC em baixa frequência)."""
    rng = np.random.default_rng(seed)
    f1 = f1 * (1 + ppm * 1e-6)
    n = int(dur_s * fs)
    t0 = rng.uniform(0, 1 / f1)
    k = np.arange(1, int(ate_hz / f1) + 1)
    c = 4 * amplitude_lsb / (np.pi * k) * np.sin(np.pi * k * duty)
    c[np.abs(c) < 1e-9] = 0.0  # os harmônicos que o duty anula
    s = 1j * k * f1 / f0
    h = 1 / (s * s + s / q + 1)
    if polo_hz is not None:
        h /= 1 + 1j * k * f1 / polo_hz
    if passa_alta_hz is not None:
        h /= 1 - 1j * passa_alta_hz / (k * f1)
    codigo = 32768 + offset_lsb + serie_harmonica(c * h, f1, t0 - atraso_s, fs, n)
    if inl_lsb:
        codigo = codigo + inl_lsb * (
            0.7 * np.sin(2 * np.pi * codigo / 4096 + 0.3) + 0.3 * np.sin(2 * np.pi * codigo / 977)
        )
    return np.clip(np.round(codigo + rng.normal(0, ruido_lsb, n)), 0, 65535).astype("<u2")


def quadrada_em_dois_canais(
    fs_total: float,
    f1: float,
    dur_s: float,
    h_a,
    h_b,
    amplitude_a_lsb: float = 40.0,
    amplitude_b_lsb: float = 1500.0,
    duty: float = 0.5,
    borda_hz: float | None = None,
    ppm: float = 43.0,
    ruido_lsb: float = 0.75,
    ate_hz: float = 7e5,
    seed: int = 0,
    vazamento=None,
) -> tuple[np.ndarray, np.ndarray]:
    """Códigos uint16 de dois canais da varredura do ADS8688 (o a primeiro, o b 1/``fs_total`` depois; cada um a
    ``fs_total``/2), com a MESMA onda quadrada (``duty``; a borda arredondada por um polo em ``borda_hz``) passando
    por duas cadeias, ``h_a(f)`` e ``h_b(f)`` (complexas). ``vazamento(f)``: a fração do sinal do canal b que vaza no
    a (a diafonia). É o que o ``medir_fase.py --canal-referencia`` recebe da bancada: o TC no a, o resistor no b."""
    rng = np.random.default_rng(seed)
    f1 = f1 * (1 + ppm * 1e-6)
    fs = fs_total / 2
    n = int(dur_s * fs)
    t0_a = rng.uniform(0, 1 / f1)
    k = np.arange(1, int(ate_hz / f1) + 1)
    c = 4 / (np.pi * k) * np.sin(np.pi * k * duty)
    c[np.abs(c) < 1e-9] = 0.0  # os harmônicos que o duty anula
    f = k * f1
    borda = 1 / (1 + 1j * f / borda_hz) if borda_hz else np.ones(len(k))
    ha = np.array([complex(h_a(fi)) for fi in f]) * borda
    hb = np.array([complex(h_b(fi)) for fi in f]) * borda
    coef_a = amplitude_a_lsb * c * ha
    if vazamento is not None:
        coef_a = coef_a + c * np.array([complex(vazamento(fi)) for fi in f]) * hb * amplitude_b_lsb
    xa = serie_harmonica(coef_a, f1, t0_a, fs, n)
    xb = serie_harmonica(amplitude_b_lsb * c * hb, f1, t0_a + 1 / fs_total, fs, n)
    codigos = [np.clip(np.round(32768 + x + rng.normal(0, ruido_lsb, n)), 0, 65535).astype("<u2") for x in (xa, xb)]
    return codigos[0], codigos[1]
