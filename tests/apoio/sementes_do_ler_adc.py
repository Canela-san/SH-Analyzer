#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""As entradas de partida dos fuzzers do ``ler_adc`` (``tests/firmware/c/fuzz_*.c``). Com uma pasta como argumento,
escreve nela ``parsing/`` (linhas de comando, um argumento por linha) e ``resumo/`` (``.bin`` pequenos, inteiros e
estragados). Só a biblioteca padrão: a CI o roda sem instalar nada."""

import struct
import sys
from pathlib import Path

LINHAS_DE_COMANDO = {
    "vazia": "",
    "canais": "400000\n0,1,3\n--blocos\n2\n-o\ncaptura.bin",
    "duracao": "20000\n1\n--duracao\n1.5h\n--amostras-por-bloco\nauto",
    "bloco": "200000\n0,1,2\n--amostras-por-bloco\n65537\n--blocos\n0\n-o\n-",
    "por_canal": "200000\n0,4\n--grandeza\n0:tensao,4:corrente\n--sonda\n4:fluke_80i_110s_sn1\n--faixa-adc\n0:5.12,4:20.48\n"
    "--ganho\n0:200,4:19.357",
    "spi": "400000\n1\n--spi\nrapido:c\n--atraso-cs\n3,1,3\n--forcar-taxa\n--sem-fila\n-v\n--progresso-json",
    "textos": "-t\nRede V + I\n-d\na tomada do laboratório\n--esperar-no-maximo\n30s\n-o\nx.bin",
}


def cabecalho(canais: tuple[int, ...], versao: int = 9, tamanho: int = 4096) -> bytes:
    """O começo da ``struct cabecalho_arquivo_campos`` (o que o resumo lê); o resto, zerado."""
    lista = bytes(canais) + b"\xff" * (8 - len(canais))
    campos = struct.pack(
        "<4sIIQIII8sIIII",
        b"SHAN",
        versao,
        tamanho,
        1_765_000_000,
        400_000,
        sum(1 << c for c in canais),
        len(canais),
        lista,
        4096,
        2,
        200_000_000,
        500,
    )
    return campos.ljust(tamanho if versao >= 9 else 1024, b"\0")


def capturas() -> dict[str, bytes]:
    onda = struct.pack("<512H", *(32768 + (12000 if i // 32 % 2 else -12000) for i in range(512)))
    return {
        "um_canal": cabecalho((1,)) + onda,
        "tres_canais": cabecalho((0, 1, 4)) + onda[:1022],
        "versao_8": cabecalho((1,), versao=8) + onda,
        "sem_amostras": cabecalho((1,)),
        "cortada": cabecalho((1,))[:700],
        "impar": cabecalho((1, 2)) + onda[:101],
        "outra_coisa": b"RIFF" + bytes(2048),
    }


def escrever(pasta: Path) -> None:
    for alvo, entradas in (("parsing", {n: t.encode() for n, t in LINHAS_DE_COMANDO.items()}), ("resumo", capturas())):
        (pasta / alvo).mkdir(parents=True, exist_ok=True)
        for nome, dados in entradas.items():
            (pasta / alvo / nome).write_bytes(dados)


if __name__ == "__main__":
    escrever(Path(sys.argv[1]))
