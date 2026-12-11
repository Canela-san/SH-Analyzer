#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""O ``CHANGELOG.md`` (Keep a Changelog), gerado das novidades que o aplicativo mostra (DOC-07).

    empacotamento/changelog.py              # grava o CHANGELOG.md
    empacotamento/changelog.py --conferir   # só confere se está em dia (código 1 se não está)

A fonte é uma só: o ``recursos/novidades.md``. A data da versão de hoje é o ``date-released`` do ``CITATION.cff``, e a
de cada uma das outras, a que o próprio ``CHANGELOG.md`` já guarda (a CI clona sem as tags)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
NOVIDADES = RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "novidades.md"
CITACAO = RAIZ / "CITATION.cff"
CHANGELOG = RAIZ / "CHANGELOG.md"
REPOSITORIO = "https://github.com/Canela-san/SH-Analyzer"
CABECALHO = f"""# Histórico de mudanças

O que mudou em cada versão, da mais nova para a mais velha, no formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Gerado das novidades do aplicativo por `empacotamento/changelog.py`: edite o `src/sh_analyzer_gui/recursos/novidades.md`, e não este arquivo.
As versões anteriores à v1.1.0 estão na [página das releases]({REPOSITORIO}/releases).
"""
TITULO = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", re.M)
VERSAO = re.compile(r"^A v(\d+\.\d+(?:\.\d+)?) ", re.M)


def versoes(novidades: str) -> list[tuple[str, str]]:
    """``[(versão, texto)]`` na ordem do arquivo. Cada versão começa numa linha "A vX.Y.Z ..."; a v1.1 é a 1.1.0."""
    inicios = [*VERSAO.finditer(novidades)]
    fins = [m.start() for m in inicios[1:]] + [len(novidades)]
    return [
        (m[1] if m[1].count(".") == 2 else f"{m[1]}.0", novidades[m.start() : fim].strip())
        for m, fim in zip(inicios, fins, strict=True)
    ]


def datas(citacao: str, changelog: str) -> dict[str, str]:
    """A data de cada versão: as que o changelog já tem e a da versão do ``CITATION.cff``."""
    achadas = {m[1]: m[2] for m in TITULO.finditer(changelog)}
    versao, data = re.search(r"^version: (\S+)$", citacao, re.M), re.search(r"^date-released: (\S+)$", citacao, re.M)
    if versao is None or data is None:
        raise SystemExit("o CITATION.cff não tem o version e o date-released")
    return {**achadas, versao[1]: data[1]}


def montar(novidades: str, citacao: str, changelog: str) -> str:
    as_datas = datas(citacao, changelog)
    lista = versoes(novidades)
    sem_data = [v for v, _ in lista if v not in as_datas]
    if sem_data:
        raise SystemExit(
            f"sem a data de {', '.join(sem_data)}: ponha o título '## [X.Y.Z] - AAAA-MM-DD' no CHANGELOG.md"
        )
    partes = [CABECALHO]
    partes += [f"## [{v}] - {as_datas[v]}\n\n{texto}\n" for v, texto in lista]
    links = [
        f"[{v}]: {REPOSITORIO}/compare/v{anterior}...v{v}"
        for (v, _), (anterior, _) in zip(lista, lista[1:], strict=False)
    ]
    links.append(f"[{lista[-1][0]}]: {REPOSITORIO}/releases/tag/v{lista[-1][0]}")
    return "\n".join(partes) + "\n" + "\n".join(links) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gera o CHANGELOG.md das novidades do aplicativo.")
    p.add_argument("--conferir", action="store_true", help="só confere se o CHANGELOG.md está em dia")
    args = p.parse_args(argv)
    antes = CHANGELOG.read_text(encoding="utf-8") if CHANGELOG.is_file() else ""
    texto = montar(NOVIDADES.read_text(encoding="utf-8"), CITACAO.read_text(encoding="utf-8"), antes)
    if args.conferir:
        if texto != antes:
            print("O CHANGELOG.md não está em dia: rode empacotamento/changelog.py", file=sys.stderr)
            return 1
        return 0
    CHANGELOG.write_text(texto, encoding="utf-8")
    print(f"{CHANGELOG.name}: {len(TITULO.findall(texto))} versões")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
