"""Uma captura por vez (AQ-01 do docs/master-plan.md; a F16 do docs/improvement-proposals.md): o ``ler_adc`` de verdade
contra a placa falsa (``tests/apoio/pru_falsa.py``), com a trava na pasta do teste. Com a trava ocupada, ele espera sem
tocar na PRU (o remoteproc continua como estava); o ``--sem-fila`` sai na hora e o ``--esperar-no-maximo`` desiste,
os dois com o código 7; e dois ``ler_adc`` lançados juntos gravam um depois do outro, cada um com os seus blocos."""

import fcntl
import subprocess
import time

import numpy as np
import pytest
from pru_falsa import AMOSTRAS_POR_BLOCO, PlacaFalsa, TravaDeOutro, compilar_ler_adc, tem_gcc
from supraharmonicos import cabecalho as cab

pytestmark = pytest.mark.skipif(not tem_gcc() or not hasattr(fcntl, "flock"), reason="sem gcc ou sem flock")

SAIDA_OCUPADA = 7
CABECALHO = cab.CABECALHO_TAMANHO_V9


@pytest.fixture(scope="module")
def ler_adc(tmp_path_factory):
    return compilar_ler_adc(tmp_path_factory.mktemp("ler_adc_trava"))


@pytest.fixture
def placa(tmp_path):
    return PlacaFalsa(tmp_path)


def _estado_da_pru(placa: PlacaFalsa) -> str:
    return placa.remoteproc.read_text().strip()


def test_sem_fila_sai_na_hora_com_o_codigo_7_sem_tocar_na_pru(ler_adc, placa):
    trava = TravaDeOutro(placa)
    try:
        inicio = time.monotonic()
        r = subprocess.run(
            [str(ler_adc), "--blocos", "1", "--sem-fila", "-o", str(placa.pasta / "a.bin")],
            env=placa.ambiente,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    finally:
        trava.soltar()
    assert r.returncode == SAIDA_OCUPADA, r.stderr
    assert time.monotonic() - inicio < 5
    assert "pid 4242" in r.stderr and "X_aliasing_320000.bin" in r.stderr
    assert _estado_da_pru(placa) == "offline" and not (placa.pasta / "a.bin").exists()


def test_esperar_no_maximo_desiste_com_o_codigo_7(ler_adc, placa):
    trava = TravaDeOutro(placa)
    try:
        inicio = time.monotonic()
        r = subprocess.run(
            [
                str(ler_adc),
                "--blocos",
                "1",
                "--esperar-no-maximo",
                "0.6",
                "--progresso-json",
                "-o",
                str(placa.pasta / "a.bin"),
            ],
            env=placa.ambiente,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        espera = time.monotonic() - inicio
    finally:
        trava.soltar()
    assert r.returncode == SAIDA_OCUPADA, r.stderr
    assert 0.5 <= espera < 10
    assert '"evento":"fila"' in r.stderr and '"motivo":"ocupada"' in r.stderr
    assert _estado_da_pru(placa) == "offline"


def test_esperar_no_maximo_invalido_e_erro_de_uso(ler_adc, placa):
    r = subprocess.run(
        [str(ler_adc), "--esperar-no-maximo", "logo", "-o", str(placa.pasta / "a.bin")],
        env=placa.ambiente,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert r.returncode == 2 and "--esperar-no-maximo" in r.stderr


def test_a_fila_espera_sem_tocar_na_pru_e_captura_quando_a_trava_solta(ler_adc, placa):
    trava = TravaDeOutro(placa)
    saida = placa.pasta / "a.bin"
    pru = placa.pru()
    processo = subprocess.Popen(
        [str(ler_adc), "--blocos", "2", "-o", str(saida)],
        env=placa.ambiente,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        time.sleep(0.8)
        assert processo.poll() is None  # na fila
        assert _estado_da_pru(placa) == "offline" and not saida.exists()
        trava.soltar()
        _, erro = processo.communicate(timeout=60)
    finally:
        trava.soltar()
        if processo.poll() is None:
            processo.kill()
        pru.parar()
    assert processo.returncode == 0, erro
    assert "esperando ela terminar" in erro
    assert (saida.stat().st_size - CABECALHO) == 2 * 2 * AMOSTRAS_POR_BLOCO
    # Quem está com a trava (o ler_adc, enquanto capturava): o arquivo dela diz o pid e a captura.
    assert f"arquivo={saida}" in (placa.pasta / "ler_adc.lock").read_text()


def test_dois_ler_adc_juntos_gravam_um_depois_do_outro(ler_adc, placa):
    pru = placa.pru()
    saidas = [placa.pasta / "a.bin", placa.pasta / "b.bin"]
    try:
        processos = [
            subprocess.Popen(
                [str(ler_adc), "--blocos", "2", "-o", str(s)],
                env=placa.ambiente,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for s in saidas
        ]
        resultados = [p.communicate(timeout=120) for p in processos]
    finally:
        pru.parar()
    for p, (_, erro) in zip(processos, resultados):
        assert p.returncode == 0, erro
    assert sum("esperando ela terminar" in erro for _, erro in resultados) == 1  # o segundo esperou na fila
    for s in saidas:  # cada um com os seus 2 blocos
        dados = np.fromfile(s, dtype="<u2", offset=CABECALHO)
        assert len(dados) == 2 * AMOSTRAS_POR_BLOCO
        lido = cab.ler_cabecalho(s)
        assert lido is not None and lido.blocos_gravados == 2
