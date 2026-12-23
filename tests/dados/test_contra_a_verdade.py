"""Cada número de cada análise contra a verdade (GAR-01 do docs/plan-v1.5.md): um sinal de 60 Hz de resposta conhecida, a
tensão e a corrente de uma carga com harmônicos e um inversor, passa por todas as análises da ``api``, que são as das
vistas (``test_tres_portas.py`` cobra que as três portas dão o mesmo número).

A frequência não é redonda (60,0055 Hz) e não cai numa amostra inteira: é o caso da tomada, e o que os testes de tons
redondos não pegavam. Uma medida nova da ``api`` sem a verdade dela derruba o teste."""

import math

import numpy as np
import pytest
from capturas_sinteticas import FS_TOTAL_2CH, escrever_bin
from supraharmonicos import api

FS = FS_TOTAL_2CH / 2
F = 60.0055
CICLOS = 300
N = round(CICLOS * FS / F)
V1, V3, V5, VS = 8.0, 0.16, 0.24, 0.02  # os picos: a fundamental, o 3º, o 5º e os 16 kHz do inversor
I1, I3, IS = 3.0, 0.6, 0.03
FI = math.radians(30)  # a corrente atrasa
RUIDO = 1e-3
LSB = 20.48 / 65536


def _limpos():
    w = 2 * np.pi * F * np.arange(N) / FS
    inversor = 2 * np.pi * 16_000 * np.arange(N) / FS
    v = V1 * np.sin(w) + V3 * np.sin(3 * w + 0.4) + V5 * np.sin(5 * w + 2.1) + VS * np.sin(inversor)
    i = I1 * np.sin(w - FI) + I3 * np.sin(3 * w + 0.9) + IS * np.sin(inversor + 1.0)
    return v, i


@pytest.fixture(scope="module")
def captura(tmp_path_factory):
    v, i = _limpos()
    rng = np.random.default_rng(1)
    sinais = [s + rng.normal(0, RUIDO, N) for s in (v, i)]
    return api.abrir_captura(escrever_bin(tmp_path_factory.mktemp("verdade") / "rede.bin", sinais, versao=9))


def db(x):
    return 20 * math.log10(x)


v_limpo, _ = _limpos()
RMS_V = math.sqrt((V1**2 + V3**2 + V5**2 + VS**2) / 2)
RMS_I = math.sqrt((I1**2 + I3**2 + IS**2) / 2)
P = (V1 * I1 * math.cos(FI) + V3 * I3 * math.cos(0.4 - 0.9) + VS * IS * math.cos(1.0)) / 2
THD = math.hypot(V3, V5) / V1
NAO_HARMONICO = VS**2 / 2 + RUIDO**2 + LSB**2 / 12
SINAD = 10 * math.log10(V1**2 / 2 / ((V3**2 + V5**2) / 2 + NAO_HARMONICO))
PICO = float(np.max(np.abs(v_limpo)))
PERCENTIS = {f"p{q}": (float(np.percentile(v_limpo, q)), 3e-3) for q in (1, 5, 50, 95, 99)}


def _tres(nome, valor, tolerancia):
    return {f"{nome}_{e}": (valor, tolerancia) for e in ("media", "p95", "maximo")}


VERDADE = {
    "tempo": {
        "media": (0.0, 1e-3),
        "rms": (RMS_V, 1e-4),
        "rms_ca": (RMS_V, 1e-4),
        "minimo": (-PICO, 8e-3),
        "maximo": (PICO, 8e-3),
        "pico_a_pico": (2 * PICO, 16e-3),
        "fundamental": (F, 1e-4),
    },
    "espectro": {
        "maior": (F, 2e-3),
        "maior_nivel": (db(V1), 0.01),
        "pico_1": (16_000.0, 0.01),
        "pico_1_nivel": (db(VS), 0.1),
    },
    "bandas": {"banda_maior": (15_900.0, 0.0), "banda_maior_p95": (VS / math.sqrt(2), 1e-4)},
    "espectrograma": {"maior_nivel": (db(V1), 0.2), "maior_nivel_frequencia": (60.0, 5.0)},
    "harmonicos": {
        "fundamental": (F, 1e-4),
        "rms_da_fundamental": (V1 / math.sqrt(2), 1e-4),
        "thd": (100 * THD, 1e-3),
        "thdg": (100 * THD, 2e-3),
        "thds": (100 * THD, 2e-3),
    },
    "xy": {
        "potencia_ativa": (P, 1e-4),
        "potencia_aparente": (RMS_V * RMS_I, 1e-4),
        "fator_de_potencia": (P / (RMS_V * RMS_I), 1e-5),
        "potencia_reativa_fundamental": (V1 * I1 * math.sin(FI) / 2, 1e-4),
        "cos_fi": (math.cos(FI), 1e-5),
        "defasagem": (30.0, 2e-3),
        "v_rms": (RMS_V, 1e-4),
        "i_rms": (RMS_I, 1e-4),
        "thd_v": (100 * math.sqrt(V3**2 + V5**2 + VS**2) / V1, 1e-3),
        "thd_i": (100 * math.sqrt(I3**2 + IS**2) / I1, 2e-3),
        "fundamental": (F, 1e-4),
    },
    "histograma": {
        "media": (0.0, 1e-3),
        "rms": (RMS_V, 1e-4),
        "desvio": (RMS_V, 1e-4),
        "assimetria": (float(np.mean(v_limpo**3)) / RMS_V**3, 1e-3),
        "curtose": (float(np.mean(v_limpo**4)) / RMS_V**4 - 3, 1e-3),
        **PERCENTIS,
    },
    "eventos": dict.fromkeys(
        (
            "eventos",
            "afundamento",
            "elevacao",
            "interrupcao",
            "supraharmonicos",
            "saturacao",
            "descontinuidade",
            "cabecalho",
        ),
        (0.0, 0.0),
    ),
    "qualidade": {
        "janelas_marcadas": (0.0, 0.0),
        **_tres("frequencia", F, 2e-4),
        **_tres("rms", RMS_V, 2e-4),
        **_tres("thd", THD, 1e-5),
        **_tres("crista", PICO / RMS_V, 2e-3),
        **_tres("supra_9_150k", VS / math.sqrt(2), 1e-4),
    },
    "transferencia": {
        "frequencia_mais_forte": (60.0, 2.5),
        "ganho_na_mais_forte": (db(I1 / V1), 0.01),
        "fase_na_mais_forte": (-30.0, 0.1),
        "coerencia_na_mais_forte": (1.0, 1e-3),
    },
    "metricas": {
        "media": (0.0, 1e-3),
        "rms_ca": (RMS_V, 2e-4),
        "rms_ca_lsb": (RMS_V / LSB, 1.0),
        "saturacao": (0.0, 0.0),
        "tom": (F, 2e-3),
        "thd": (db(THD), 0.01),
        "sinad": (SINAD, 0.02),
        "snr": (10 * math.log10(V1**2 / 2 / NAO_HARMONICO), 0.05),
        "enob": ((SINAD - 1.76) / 6.02 + db(10.24 / V1) / 6.02, 0.01),
        "sfdr": (db(V1 / V5), 0.01),
    },
    "instrumento": {
        "periodo": (1 / F, 1e-8),
        "desvio_do_periodo": (0.0, 2e-5),
        "rms": (math.sqrt((V1**2 + V3**2 + V5**2) / 2), 2e-4),  # o inversor não é síncrono: o ciclo médio o tira
        "pico_a_pico": (2 * PICO, 0.06),
    },
}
"""``{análise: {medida: (o valor certo, a tolerância)}}``, da tensão (a ``xy`` e a ``transferencia``, com a corrente)."""
CONTAGENS = {"janelas", "medias", "ciclos", "maior_nivel_instante"}
"""O que não tem uma verdade no sinal: quantas janelas a conta usou, e onde o maior de um tom constante caiu."""
FORA_DA_VERDADE = {
    "qualidade": (
        "fator_k",
        "forma",
        "supra_2_9k",
    ),  # o K e a forma saem dos mesmos harmônicos; de 2 a 9 kHz só há ruído
}
PARAMETROS = {
    "espectro": {"metodo": "fft"},  # o de Welch tem bins de 200 Hz: não separa os 60 Hz do 3º harmônico
    "espectrograma": {"resolucao_hz": 10.0},
    "transferencia": {"resolucao_hz": 5.0},
}
SEM_SINAL = {"sonda"}  # mostra um perfil gravado, e não uma conta sobre o sinal


def test_toda_analise_tem_a_sua_verdade():
    assert set(VERDADE) | SEM_SINAL == set(api.ANALISES)


@pytest.mark.parametrize("tipo", list(VERDADE))
def test_cada_numero_contra_a_verdade(captura, tipo):
    entrada = api.entrada_do_canal(captura, 0, segundo=1 if tipo in ("xy", "transferencia") else None)
    medidas = api.analisar(tipo, entrada, **PARAMETROS.get(tipo, {})).medidas
    errados = [
        f"{nome}: {medidas[nome][0]:.7g} {medidas[nome][1]}, e o certo é {certo:.7g} ± {tolerancia:.1g}"
        for nome, (certo, tolerancia) in VERDADE[tipo].items()
        if not abs(medidas[nome][0] - certo) <= tolerancia
    ]
    assert not errados, "\n".join(errados)
    sem = [m for m in medidas if m not in VERDADE[tipo] and m not in CONTAGENS]
    sem = [m for m in sem if not m.startswith(FORA_DA_VERDADE.get(tipo, ("\0",)))]
    assert not sem, f"medidas novas sem a verdade delas: {sem}"
