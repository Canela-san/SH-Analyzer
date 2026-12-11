#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "matplotlib>=3.10.9",
#     "numpy>=1.20",
#     "scipy>=1.15.3",
#     "PySide6>=6.8",
#     "h5py>=3.0",
#     "rich>=13.7",
# ]
# ///
"""adc_tool.py -- a ferramenta do SH-Analyzer para as capturas do ADS8688 (BeagleBone):
análise (forma de onda, FFT, Welch, harmônicos, bandas IEC, espectrograma, exportação para
CSV/JSON/MATLAB), conversão e HDF5, e os subcomandos info, medir, perfil e compactar.

Este arquivo é só a ENTRADA de linha de comando; a lógica mora no pacote
``supraharmonicos`` (em ``src/``). Rode com ``--help`` para os subcomandos e a
referência de flags, e consulte ``docs/software-architecture.md`` para o mapa do código.

    uv run scripts/adc_tool.py captura.bin --welch --filtro-passa-alta 2000
    uv run scripts/adc_tool.py info captura.bin --estatisticas
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # os pacotes moram em src/

from supraharmonicos.cli_principal import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
