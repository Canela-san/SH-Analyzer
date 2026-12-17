"""O ``ler_adc resumo`` (``firmware/ler_adc.c``): o sinal de cada canal de um ``.bin``, sem a placa, com os mesmos
números do ``medir_sinal`` e do ``estatisticas_do_canal`` do ``firmware/coleta/comum.sh`` (o ``od`` e o ``awk``), que
passam a usá-lo quando o têm. O ``ler_adc`` de verdade, compilado no computador."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from pru_falsa import compilar_ler_adc, tem_gcc
from test_conferencia import _sinais

RAIZ = Path(__file__).resolve().parents[2]
COMUM = RAIZ / "firmware" / "coleta" / "comum.sh"
FS_TOTAL, N_TOTAL = 200_000, 262_144

pytestmark = [
    pytest.mark.skipif(not tem_gcc(), reason="sem gcc no computador"),
    pytest.mark.skipif(shutil.which("bash") is None or shutil.which("od") is None, reason="sem bash/od"),
]


@pytest.fixture(scope="module")
def ler_adc(tmp_path_factory):
    return compilar_ler_adc(tmp_path_factory.mktemp("ler_adc_resumo"))


def _resumo(ler_adc: Path, *args) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(ler_adc), "resumo", *map(str, args)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "LC_ALL": "C", "NO_COLOR": "1"},
        check=False,
    )


def _comum(comando: str, resumo: Path | None) -> list[str]:
    """O ``comando`` do ``comum.sh`` pelo awk (``resumo`` None) ou pelo ``ler_adc resumo``."""
    env = {
        **os.environ,
        "LC_ALL": "C",
        "NO_COLOR": "1",
        "SH_LER_ADC": "/bin/false",
        "SH_RESUMO_ADC": str(resumo) if resumo else "",
    }
    r = subprocess.run(
        ["bash", "-c", f'source "{COMUM}"; {comando}'],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    return r.stdout.split()


def _iguais(c: list[str], awk: list[str]) -> None:
    assert len(c) == len(awk)
    for x, y in zip(c, awk, strict=True):
        if "nan" in (x, y):
            assert x == y
        else:
            assert float(x) == pytest.approx(float(y), abs=2e-6, rel=1e-6)


@pytest.mark.parametrize("nome", ["rede", "quadrada", "ruido", "parado", "satura"])
@pytest.mark.parametrize("faixa", [20.48, 5.12])
def test_o_resumo_e_o_do_awk(ler_adc, tmp_path, nome, faixa):
    sinais = _sinais(N_TOTAL // 2, FS_TOTAL / 2)
    outro = "rede" if nome != "rede" else "quadrada"
    arquivo = escrever_bin(
        tmp_path / "c.bin",
        [sinais[outro], sinais[nome]],
        canais=(0, 3),
        grandezas=(0, 0),
        sondas=("", ""),
        fs_total=FS_TOTAL,
        faixas_adc_total_v=[faixa, faixa],
    )
    pelo_c = _comum(f'resumo_pelo_ler_adc "{arquivo}" 1 {faixa} {FS_TOTAL} {N_TOTAL}', ler_adc)
    assert len(pelo_c) == 8  # o caminho em C, e não o awk de reserva
    for pos in (0, 1):
        medir = f'medir_sinal "{arquivo}" 2 {pos} {faixa} {FS_TOTAL} {N_TOTAL}'
        _iguais(_comum(medir, ler_adc), _comum(medir, None))
        estatisticas = f'estatisticas_do_canal "{arquivo}" 2 {pos} {faixa} {N_TOTAL}'
        _iguais(_comum(estatisticas, ler_adc), _comum(estatisticas, None))


def test_as_linhas_os_canais_e_o_cabecalho(ler_adc, tmp_path):
    n = 50_000
    t = np.arange(n) / 100_000
    rede, parado = 1.5 * np.sin(2 * np.pi * 60 * t) + 0.1, np.full(n, 0.25)
    v9 = escrever_bin(
        tmp_path / "v9.bin",
        [rede, parado],
        canais=(1, 4),
        grandezas=(0, 0),
        sondas=("", ""),
        fs_total=200_000,
        faixas_adc_total_v=[10.24, 5.12],
        versao=9,
    )
    r = _resumo(ler_adc, v9, "--amostras", 0)
    assert r.returncode == 0, r.stderr
    (um, quatro) = [linha.split() for linha in r.stdout.splitlines()]
    assert (um[0], quatro[0]) == ("1", "4") and len(um) == len(quatro) == 9
    assert float(um[2]) == pytest.approx(1.6, abs=2e-3) and float(um[3]) == pytest.approx(0.1, abs=2e-3)
    assert float(um[8]) == pytest.approx(60.0, rel=1e-3)  # a faixa e a taxa do cabeçalho
    assert quatro[7] == "1" and quatro[8] == "nan"  # o canal parado: o ADC mudo
    assert float(quatro[3]) == pytest.approx(0.25, abs=1e-4)
    (so,) = _resumo(ler_adc, v9, "--canal", 4).stdout.splitlines()
    assert so.split() == quatro
    # O cabeçalho antigo (v2, 1024 bytes, sem a faixa): a de reset, 20,48 V.
    v2 = escrever_bin(tmp_path / "v2.bin", [rede], canais=(1,), grandezas=(0,), sondas=("",), fs_total=100_000)
    (linha,) = _resumo(ler_adc, v2).stdout.splitlines()
    assert float(linha.split()[2]) == pytest.approx(1.6, abs=2e-3)


@pytest.mark.parametrize(
    ("args", "codigo", "trecho"),
    [
        ([], 2, "falta o .bin"),
        (["{nao}"], 1, "não deu para abrir"),
        (["{texto}"], 1, "não é um .bin"),
        (["{bin}", "--canal", "6"], 2, "não está na captura"),
        (["{bin}", "--canal", "9"], 2, "--canal"),
        (["{bin}", "--amostras", "-3"], 2, "--amostras"),
        (["{bin}", "--faixa", "0"], 2, "--faixa"),
        (["{bin}", "--zoom"], 2, "opção desconhecida"),
        (["{bin}", "{bin}"], 2, "argumento a mais"),
    ],
)
def test_os_erros(ler_adc, tmp_path, args, codigo, trecho):
    caminhos = {
        "nao": tmp_path / "sumiu.bin",
        "texto": tmp_path / "nota.txt",
        "bin": escrever_bin(tmp_path / "c.bin", [np.zeros(1000)], canais=(1,), grandezas=(0,), sondas=("",)),
    }
    caminhos["texto"].write_text("isto não é uma captura\n")
    r = _resumo(ler_adc, *(a.format(**caminhos) for a in args))
    assert r.returncode == codigo and trecho in r.stderr and not r.stdout


def test_a_ajuda(ler_adc):
    r = _resumo(ler_adc, "--help")
    assert r.returncode == 0 and "resumo ARQUIVO.bin" in r.stdout and "--amostras" in r.stdout
    geral = subprocess.run([str(ler_adc), "--help"], capture_output=True, text=True, timeout=30, check=False)
    assert "resumo ARQ.bin" in geral.stdout
