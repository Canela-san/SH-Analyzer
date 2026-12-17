#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""O resumo dos testes de mutação (QLD-05 do docs/master-plan.md): lê o que o ``mutmut run`` deixou em ``.mutantes/`` (o
``scripts/ci.sh mutacao``) e escreve a tabela dos mutantes de cada módulo, com a taxa dos mortos, e um arquivo com a
diferença de cada sobrevivente. No GitHub, a tabela vai também para o resumo do job (``GITHUB_STEP_SUMMARY``).

Um mutante é o código com uma operação trocada (um ``<`` por ``<=``, um ``1`` por ``2``). **Morto**: algum teste falhou
com ele, ou a conta não terminou no prazo. **Sobrevivente**: todos passaram, e a troca não fez diferença para nenhum teste
(ou falta um teste, ou a troca não muda o resultado). **Sem teste**: nenhum teste chama a função.

    python scripts/mutantes.py .mutantes --sobreviventes .mutantes/sobreviventes.txt --minimo 80

O código de saída é 1 quando a taxa dos mortos, no conjunto, fica abaixo do ``--minimo``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

MORTOS = {1, 3, 24, -24, 36, 152, 255, -9, -11}
"""Os códigos de saída que o ``mutmut`` guarda: o teste que falhou (1 e 3), o prazo (o ``SIGXCPU`` e os dele) e o processo
que caiu."""
SEM_TESTE = {5, 33}


def _situacao(codigo: int | None) -> str:
    if codigo is None:
        return "por rodar"
    if codigo in MORTOS:
        return "mortos"
    if codigo in SEM_TESTE:
        return "sem teste"
    return "sobreviventes" if codigo == 0 else "outros"


def ler(pasta: Path) -> dict[str, dict[str, int | None]]:
    """O código de saída de cada mutante, por arquivo do projeto (os ``*.meta`` do mutmut)."""
    saida = {}
    for meta in sorted(pasta.rglob("*.py.meta")):
        codigos = json.loads(meta.read_text(encoding="utf-8")).get("exit_code_by_key", {})
        if codigos:
            saida[str(meta.relative_to(pasta))[: -len(".meta")]] = codigos
    return saida


def taxa(contagem: Counter) -> float:
    """A porcentagem dos mortos entre os que rodaram (os sem teste contam como vivos)."""
    rodados = sum(n for situacao, n in contagem.items() if situacao != "por rodar")
    return 100.0 * contagem["mortos"] / rodados if rodados else 0.0


def tabela(por_arquivo: dict[str, dict[str, int | None]]) -> tuple[str, float]:
    """A tabela em Markdown e a taxa do conjunto."""
    linhas = [
        "| Módulo | Mutantes | Mortos | Sobreviventes | Sem teste | Taxa |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    total: Counter = Counter()
    for arquivo, codigos in por_arquivo.items():
        c = Counter(_situacao(v) for v in codigos.values())
        total += c
        linhas.append(_linha(f"`{Path(arquivo).name}`", c))
    linhas.append(_linha("**O conjunto**", total))
    if total["por rodar"]:
        linhas.append(f"\n{total['por rodar']} mutantes não rodaram (a rodada parou antes do fim).")
    return "\n".join(linhas), taxa(total)


def _linha(nome: str, c: Counter) -> str:
    vivos = c["sobreviventes"] + c["outros"]
    return f"| {nome} | {c.total()} | {c['mortos']} | {vivos} | {c['sem teste']} | {taxa(c):.1f} % |"


def diferencas(por_arquivo: dict[str, dict[str, int | None]]) -> str:
    """A diferença de cada mutante vivo, do ``mutmut`` (que roda na pasta do projeto)."""
    from mutmut.mutation.diff_apply import get_diff_for_mutant  # pyright: ignore[reportMissingImports]

    partes = []
    for arquivo, codigos in por_arquivo.items():
        for nome, codigo in codigos.items():
            if (situacao := _situacao(codigo)) not in ("mortos", "por rodar"):
                partes.append(f"# {nome}: {situacao}\n{get_diff_for_mutant(nome, path=arquivo)}\n")
    return "\n".join(partes)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("pasta", type=Path, help="a pasta do mutmut (o mutants_dir do pyproject.toml)")
    p.add_argument("--sobreviventes", type=Path, help="onde gravar a diferença de cada mutante vivo")
    p.add_argument("--minimo", type=float, default=0.0, help="a menor taxa de mortos aceita, em %% (padrão: 0)")
    args = p.parse_args(argv)
    por_arquivo = ler(args.pasta)
    if not por_arquivo:
        sys.stderr.write(f"Nenhum resultado em {args.pasta}: rode 'scripts/ci.sh mutacao' antes.\n")
        return 2
    texto, do_conjunto = tabela(por_arquivo)
    sys.stdout.write(texto + "\n")
    if resumo := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"## Os testes de mutação\n\n{texto}\n")
    if args.sobreviventes is not None:
        args.sobreviventes.write_text(diferencas(por_arquivo), encoding="utf-8")
    if do_conjunto < args.minimo:
        sys.stderr.write(f"A taxa dos mortos, {do_conjunto:.1f} %, está abaixo de {args.minimo:g} %.\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
