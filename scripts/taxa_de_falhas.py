#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""A taxa de falha de cada teste em várias rodadas (QLD-08 do docs/master-plan.md): lê os relatórios JUnit de cada
rodada (o ``--junitxml`` do pytest) e escreve a tabela dos testes que falharam alguma vez, com a quarentena de cada
um (o marcador ``instavel``). No GitHub, a tabela vai também para o resumo do job (``GITHUB_STEP_SUMMARY``).

O código de saída é 1 quando um teste fora da quarentena falhou em alguma rodada: um instável novo, que precisa da
causa achada ou do marcador com o motivo e a data. Os da quarentena só entram na tabela.

    python scripts/taxa_de_falhas.py .instaveis/rodada-*.xml
"""

from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def ler_rodada(caminho: Path) -> tuple[set[str], set[str], set[str]]:
    """``(rodados, falhos, em_quarentena)`` de um relatório: os nomes ``modulo::teste`` (o ``classname`` do JUnit:
    ``tests.test_x``, ou ``tests.test_x.Classe``)."""
    rodados, falhos, quarentena = set(), set(), set()
    for caso in ET.parse(caminho).getroot().iter("testcase"):
        nome = f"{caso.get('classname', '')}::{caso.get('name')}"
        pulado = caso.find("skipped")
        if pulado is not None:
            if "quarentena" in (pulado.get("message") or ""):
                quarentena.add(nome)
            continue
        rodados.add(nome)
        if caso.find("failure") is not None or caso.find("error") is not None:
            falhos.add(nome)
    return rodados, falhos, quarentena


def tabela(relatorios: list[Path]) -> tuple[str, bool]:
    """O texto em Markdown e se um teste fora da quarentena falhou."""
    rodadas, falhas, quarentena, todos = len(relatorios), Counter(), set(), set()
    marcados = _marcados_como_instaveis()
    for caminho in relatorios:
        rodados, falhos, em_quarentena = ler_rodada(caminho)
        todos |= rodados
        falhas.update(falhos)
        quarentena |= em_quarentena
    linhas = [f"## Os testes instáveis: {rodadas} rodada(s), {len(todos)} testes", ""]
    novo = False
    if not falhas:
        linhas.append("Nenhum teste falhou em nenhuma rodada.")
    else:
        linhas += ["| Teste | Falhou | Na quarentena |", "|---|---|---|"]
        for nome, n in sorted(falhas.items(), key=lambda x: (-x[1], x[0])):
            em_quarentena = _chave(nome) in marcados
            novo |= not em_quarentena
            linhas.append(
                f"| `{nome}` | {n} de {rodadas} ({100 * n / rodadas:.0f} %) | "
                f"{'sim' if em_quarentena else '**não: um instável novo**'} |"
            )
    if quarentena:
        linhas += ["", f"Em quarentena (rodam só aqui): {len(quarentena)}."]
    return "\n".join(linhas) + "\n", novo


def _chave(nome: str) -> tuple[str, str]:
    """``(o arquivo sem o .py, o teste sem os parâmetros)`` de um ``modulo::teste``."""
    modulo, teste = nome.split("::", 1)
    arquivo = next((p for p in modulo.split(".") if p.startswith("test_")), modulo)
    return arquivo, teste.split("[", 1)[0]


def _marcados_como_instaveis(pasta: Path | None = None) -> set[tuple[str, str]]:
    """Os testes com o marcador ``instavel``, procurados no código dos testes (as chaves de :func:`_chave`)."""
    marcados = set()
    pasta = pasta or Path(__file__).resolve().parents[1] / "tests"
    for arquivo in pasta.rglob("test_*.py"):  # as subpastas também (tests/gui/, tests/motor/...)
        linhas = arquivo.read_text(encoding="utf-8").splitlines()
        for i, linha in enumerate(linhas):
            if not linha.lstrip().startswith("@pytest.mark.instavel"):
                continue
            for seguinte in linhas[i + 1 :]:
                if seguinte.lstrip().startswith("def test_"):
                    nome = seguinte.split("def ", 1)[1].split("(", 1)[0]
                    marcados.add((arquivo.stem, nome))
                    break
    return marcados


def main(argv: list[str] | None = None) -> int:
    relatorios = [Path(a) for a in (sys.argv[1:] if argv is None else argv) if Path(a).exists()]
    if not relatorios:
        sys.stderr.write("nenhum relatório JUnit\n")
        return 2
    texto, novo = tabela(relatorios)
    sys.stdout.write(texto)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(texto)
    return 1 if novo else 0


if __name__ == "__main__":
    sys.exit(main())
