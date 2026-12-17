"""O gcc deste computador no ``ler_adc``: o programa (``firmware/ler_adc.c`` e os ``firmware/modulos/``) ou um harness
ligado aos módulos. Um harness que testa uma função ``static`` inclui o ``.c`` dela (``#include "modulos/pru.c"``), e
esse módulo fica de fora da ligação."""

import re
import subprocess
from pathlib import Path

FIRMWARE = Path(__file__).resolve().parents[2] / "firmware"
MODULOS = sorted((FIRMWARE / "modulos").glob("*.c"))
OPCOES = ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-D_FILE_OFFSET_BITS=64", f"-I{FIRMWARE}"]
SANITIZERS = ["-g", "-fsanitize=address,undefined,float-cast-overflow", "-fno-sanitize-recover=all"]


def gcc(*argumentos) -> None:
    r = subprocess.run(["gcc", *OPCOES, *map(str, argumentos)], capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr


def compilar(pasta: Path, fonte: Path | str, *extras: str) -> Path:
    """O programa de ``fonte`` (um arquivo, ou o texto de um harness) com os módulos do ``ler_adc``, em ``pasta``."""
    if isinstance(fonte, str):
        (pasta / "harness.c").write_text(fonte, encoding="utf-8")
        fonte = pasta / "harness.c"
    incluidos = set(re.findall(r'^#include "modulos/(\w+)\.c"$', fonte.read_text(encoding="utf-8"), re.M))
    binario = pasta / fonte.stem
    gcc(*extras, fonte, *(m for m in MODULOS if m.stem not in incluidos), "-o", binario, "-lm", "-pthread")
    return binario
