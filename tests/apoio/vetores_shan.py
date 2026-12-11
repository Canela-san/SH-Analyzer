#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "numpy>=1.20",
# ]
# ///
"""Os vetores de teste do formato SHAN (DOC-08): ``docs/shan-vectors/vN.bin``, uma captura mínima de cada versão (2 canais, 8
amostras por canal), e ``valores.json``, com o que um leitor deve achar em cada uma. Servem a quem escreve um leitor noutra
linguagem. Montados com o ``struct`` (``capturas_sinteticas.py``), sem a tabela do motor.

    uv run tests/apoio/vetores_shan.py     # grava de novo
"""

import json
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2] / "src")]

from capturas_sinteticas import montar_cabecalho  # noqa: E402

PASTA = Path(__file__).resolve().parents[2] / "docs" / "shan-vectors"
VERSOES = range(1, 10)
CANAIS, TAXA_HZ, FAIXAS = [0, 3], 400_000, [0, 1]
CODIGOS = np.array([32768, 40000, 33768, 39000, 34768, 38000, 35768, 37000, 65535, 0, 1, 2, 3, 4, 5, 6], dtype="<u2")


def bytes_da(versao: int) -> bytes:
    amostras = CODIGOS.tobytes()
    cabecalho = montar_cabecalho(
        len(CODIGOS) // 2,
        CANAIS,
        [0, 1],
        ["", "srs-01"],
        TAXA_HZ,
        versao=versao,
        titulo="vetor de teste",
        descricao=f"a versão {versao}",
        codigos_faixa_adc=FAIXAS,
        crc_amostras=zlib.crc32(amostras),
        extensao={"ganhos": [1.0, 100.0]},
    )
    return cabecalho + amostras


def esperado(versao: int) -> dict:
    """O que um leitor deve achar: os campos que existem na versão, e a tensão das 4 primeiras amostras de cada canal."""
    totais = [{0: 20.48, 1: 10.24, 2: 5.12}[f] if versao >= 3 else 20.48 for f in FAIXAS]
    volts = [((CODIGOS[k::2][:4].astype(float) - 32768) * totais[k] / 65536).round(9).tolist() for k in range(2)]
    valores = {
        "versao_cabecalho": versao,
        "tamanho_cabecalho": 4096 if versao >= 9 else 1024,
        "timestamp_unix": 1_700_000_000,
        "num_canais": 2,
        "lista_canais": [*CANAIS, *[255] * 6],
        "taxa_por_canal_hz": TAXA_HZ / 2,
        "titulo": "vetor de teste",
        "descricao": f"a versão {versao}",
        "codigos": CODIGOS.tolist(),
        "tensao_no_pino_v": volts,
    }
    if versao >= 2:
        valores["grandeza_por_canal"] = [0, 1, *[255] * 6]
        valores["sonda_id_por_canal"] = ["", "srs-01", *[""] * 6]
    if versao >= 3:
        valores["faixa_adc_por_canal"] = [*FAIXAS, *[255] * 6]
    if versao >= 9:
        valores["extensao"] = {
            "crc32_amostras": zlib.crc32(CODIGOS.tobytes()),
            "hostname": "beaglebone",
            "ganho_por_canal": [1.0, 100.0, *[0.0] * 6],
        }
    return valores


def gravar() -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    for versao in VERSOES:
        (PASTA / f"v{versao}.bin").write_bytes(bytes_da(versao))
    texto = json.dumps({f"v{v}.bin": esperado(v) for v in VERSOES}, ensure_ascii=False, indent=1)
    (PASTA / "valores.json").write_text(texto + "\n", encoding="utf-8")


if __name__ == "__main__":
    gravar()
