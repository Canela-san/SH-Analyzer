"""A tela de carregamento num servidor X11 de verdade (GAR-03 do docs/plan-v1.5.md), com as variáveis que o COSMIC dá à
sessão: ela sobe pelo X11, fora do gerenciador de janelas (é ele que desenha o contorno da janela ativa) e no centro do
monitor. O resto dos testes roda sem tela, e a regra do ambiente sozinha não diria se o Qt a põe onde se pediu.

Precisa do Xvfb e do xwininfo: a CI os instala, e lá a falta deles (com o ``EXIGIR_O_X11``) é uma falha; na máquina de
quem desenvolve, o teste é pulado."""

import os
import re
import shutil
import subprocess
import time

import pytest

pytest.importorskip("PySide6")

from sh_analyzer_gui import tela_de_carregamento as tc  # noqa: E402

LARGURA_DO_MONITOR, ALTURA_DO_MONITOR = 1366, 768

pytestmark = pytest.mark.skipif(
    not os.environ.get("EXIGIR_O_X11") and not (shutil.which("Xvfb") and shutil.which("xwininfo")),
    reason="precisa do Xvfb e do xwininfo",
)


@pytest.fixture
def x11(tmp_path):
    """Um servidor X11 só deste teste; ele escolhe o número livre e o escreve no descritor do ``-displayfd``."""
    ler, escrever = os.pipe()
    servidor = subprocess.Popen(
        [
            "Xvfb",
            "-displayfd",
            str(escrever),
            "-screen",
            "0",
            f"{LARGURA_DO_MONITOR}x{ALTURA_DO_MONITOR}x24",
            "-nolisten",
            "tcp",
        ],
        pass_fds=(escrever,),
        stderr=subprocess.DEVNULL,
    )
    os.close(escrever)
    with os.fdopen(ler) as numero:
        tela = f":{numero.readline().strip()}"
    yield tela
    servidor.terminate()
    servidor.wait(20)


def _xwininfo(tela: str, *argumentos: str) -> str:
    return subprocess.run(
        ["xwininfo", "-display", tela, *argumentos], capture_output=True, text=True, timeout=20, check=False
    ).stdout


def test_no_centro_e_fora_do_gerenciador_com_o_ambiente_do_cosmic(x11, tmp_path):
    ambiente = {
        **os.environ,
        "QT_QPA_PLATFORM": "wayland;xcb",
        "WAYLAND_DISPLAY": "nao-existe",
        "DISPLAY": x11,
        "SH_ANALYZER_CONFIG": str(tmp_path),
    }
    processo = subprocess.Popen(
        [*tc.comando("espectro", "1.4.8"), "--por", "30"],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        env=ambiente,
    )
    largura, altura = tc.LARGURA + 2 * tc.SOMBRA, tc.ALTURA + 2 * tc.SOMBRA
    da_tela = re.compile(rf"(0x[0-9a-f]+) .*\b{largura}x{altura}\+\S+\s+\+(\d+)\+(\d+)")
    try:
        prazo = time.monotonic() + 25
        while (achada := da_tela.search(arvore := _xwininfo(x11, "-root", "-tree"))) is None:
            assert time.monotonic() < prazo and processo.poll() is None, arvore
            time.sleep(0.1)
        numero, x, y = achada[1], int(achada[2]), int(achada[3])
        assert abs(x - (LARGURA_DO_MONITOR - largura) / 2) <= 1 and abs(y - (ALTURA_DO_MONITOR - altura) / 2) <= 1
        assert "Override Redirect State: yes" in _xwininfo(x11, "-id", numero)
    finally:
        processo.stdin.close()
        assert processo.wait(20) == 0
