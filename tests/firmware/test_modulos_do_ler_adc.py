"""Os módulos do ``ler_adc`` (``firmware/modulos/``, AQ-02) no computador: cada um compila sozinho, os testes de host em C
(``tests/firmware/c/teste_*.c``) e os alvos dos fuzzers com as sementes e mudanças sorteadas delas, tudo com o
AddressSanitizer e o UndefinedBehaviorSanitizer. A busca longa (o libFuzzer, 10 min por alvo) é a da CI de toda noite."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import sementes_do_ler_adc as sementes
from compilar_ler_adc import FIRMWARE, MODULOS, SANITIZERS, gcc

pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="sem gcc no computador")

TESTES_EM_C = Path(__file__).parent / "c"
RODADAS_POR_SEMENTE = 3000


@pytest.fixture(scope="module")
def modulos(tmp_path_factory) -> list[Path]:
    """Os módulos compilados com os sanitizers, um objeto para cada."""
    pasta = tmp_path_factory.mktemp("modulos")
    for fonte in MODULOS:
        gcc("-O1", *SANITIZERS, "-c", fonte, "-o", pasta / f"{fonte.stem}.o")
    return sorted(pasta.glob("*.o"))


def test_o_makefile_compila_todos_os_modulos():
    """A lista do Makefile é escrita (um arquivo que sobrou na pasta da placa não entra): um módulo novo tem de ir nela."""
    texto = (FIRMWARE / "Makefile").read_text(encoding="utf-8").replace("\\\n", " ")
    lista = re.search(r"^MODULOS\s*=\s*(.*)$", texto, re.M).group(1).split()
    assert lista == [m.stem for m in MODULOS] and all(m.with_suffix(".h").is_file() for m in MODULOS)


def test_o_make_arm_otimiza_entre_os_modulos(tmp_path):
    """Com -flto, as funções do caminho da captura são embutidas de um módulo no outro, como no arquivo único de antes."""
    if shutil.which("make") is None:
        pytest.skip("sem make no computador")
    copia = tmp_path / "firmware"
    shutil.copytree(FIRMWARE, copia, ignore=shutil.ignore_patterns("ler_adc", "*.o", "*.out"))
    r = subprocess.run(["make", "arm"], cwd=copia, capture_output=True, text=True, check=False)
    assert r.returncode == 0 and "warning" not in r.stderr, r.stderr
    assert "-flto" in r.stdout and (copia / "ler_adc").is_file()


@pytest.mark.parametrize("cabecalho", sorted((FIRMWARE / "modulos").glob("*.h")), ids=lambda c: c.name)
def test_cada_h_se_basta(cabecalho, tmp_path):
    """Um .h que só compila depois de outro quebra na próxima vez que a ordem dos includes mudar."""
    fonte = tmp_path / "so_o_h.c"
    fonte.write_text(f'#include "modulos/{cabecalho.name}"\n')
    gcc("-fsyntax-only", fonte)


def test_os_modulos_nao_se_incluem_em_ciclo():
    """docs/software-architecture.md, 4.6: com um ciclo, dois módulos viram um só, partido em dois arquivos."""

    def incluidos(m: Path) -> set[str]:
        texto = m.read_text(encoding="utf-8") + m.with_suffix(".h").read_text(encoding="utf-8")
        return set(re.findall(r'^#include "(\w+)\.h"$', texto, re.M)) - {m.stem, "constantes"}

    falta = {m.stem: incluidos(m) for m in MODULOS}
    while livres := [m for m, deps in falta.items() if not deps & falta.keys()]:
        for m in livres:
            del falta[m]
    assert falta == {}


@pytest.mark.parametrize("teste", sorted(TESTES_EM_C.glob("teste_*.c")), ids=lambda t: t.stem)
def test_de_host(teste, modulos, tmp_path):
    gcc("-O1", *SANITIZERS, teste, *modulos, "-lm", "-pthread", "-o", tmp_path / "teste")
    r = subprocess.run([str(tmp_path / "teste")], capture_output=True, text=True, timeout=60, check=False)
    assert r.returncode == 0, r.stdout + r.stderr[-3000:]


@pytest.mark.parametrize("alvo", ["parsing", "resumo"])
def test_o_alvo_do_fuzzer_com_as_sementes(alvo, modulos, tmp_path):
    sementes.escrever(tmp_path)
    gcc(
        "-O1",
        *SANITIZERS,
        TESTES_EM_C / f"fuzz_{alvo}.c",
        TESTES_EM_C / "sem_libfuzzer.c",
        *modulos,
        "-lm",
        "-pthread",
        "-o",
        tmp_path / "fuzz",
    )
    entradas = sorted((tmp_path / alvo).iterdir())
    r = subprocess.run(
        [str(tmp_path / "fuzz"), str(RODADAS_POR_SEMENTE), *map(str, entradas)],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-3000:]
