#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "numpy>=1.20",
#     "scipy>=1.15.3",
#     "matplotlib>=3.10.9",
# ]
# ///
"""gerar_perfil_sonda.py -- constrói o perfil de calibração (.json) de uma sonda
de corrente a partir das capturas geradas pelo ./coletar.sh sonda.

Este arquivo é só a ENTRADA de linha de comando; a lógica mora no pacote
``supraharmonicos`` (em ``src/``): medição em ``calibracao_sonda``,
escrita do JSON em ``escrita_perfil``, flags em ``cli_gerar_perfil``. A
explicação de como a corrente real é conhecida, de como a frequência é medida
e do gotcha de unidades do ``--ganho`` está no docstring de
``supraharmonicos/calibracao_sonda.py``.

    uv run scripts/gerar_perfil_sonda.py capturas/fluke_i30_01 \\
        --resistencia-shunt 0.1 --ganho 1,10 \\
        --fabricante Fluke --modelo i30s --plot
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # os pacotes moram em src/

from supraharmonicos.cli_gerar_perfil import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
