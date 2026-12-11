"""CLI de ``adc_tool.py lote``: as mesmas análises em várias capturas, por uma receita TOML (``api.ler_receita``).

Depende de: ``api``, ``erros``, ``registro``."""

from __future__ import annotations

import argparse
import dataclasses
import importlib.metadata
import logging
from pathlib import Path

from . import api
from .erros import ErroSHAN
from .registro import configurar_logging_cli

log = logging.getLogger(__name__)


def montar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="adc_tool.py lote",
        description="Roda as análises de uma receita TOML em várias capturas e grava o resumo.csv, a tabela de cada "
        "análise e a receita usada. As contas são as da interface.",
        epilog="O guia explica a receita: docs/user-guide.md, seção 'O lote por uma receita'.",
    )
    p.add_argument("receita", type=Path, nargs="?", help="O arquivo .toml com as capturas e as análises.")
    p.add_argument(
        "--saida", type=Path, metavar="PASTA", help="Onde gravar (padrão: a pasta da receita, 'resultados')."
    )
    p.add_argument("--sem-tabelas", action="store_true", help="Grava só o resumo.csv e a receita.")
    p.add_argument("--listar", action="store_true", help="Mostra as análises que existem e os parâmetros de cada uma.")
    p.add_argument(
        "--extensoes",
        type=Path,
        metavar="PASTA",
        help="Carrega as análises dos .py desta pasta e as dos pacotes instalados. O código deles roda com as suas "
        "permissões: use só o que você confia.",
    )
    return p


def _listar() -> None:
    for a in api.ANALISES.values():
        dois = " (dois canais: canais e segundo)" if a.sinais == 2 else ""
        log.info(f"{a.id}: {a.nome}{dois}")
        for nome, padrao in a.parametros.items():
            log.info(f"    {nome} = {'(automático)' if padrao is None else repr(padrao)}")


def _versao() -> str:
    try:
        return importlib.metadata.version("sh-analyzer")
    except importlib.metadata.PackageNotFoundError:  # rodando do repositório, sem instalar
        return ""


def _mostrar(captura: Path, linhas: list[api.LinhaDoResumo]) -> None:
    erros = [x for x in linhas if x.erro]
    log.info(f"{captura.name}: {len(linhas) - len(erros)} medida(s)" + (f", {len(erros)} erro(s)" if erros else ""))
    for x in erros:
        log.warning(f"  canal {x.canal}, {x.analise}: {x.erro}" if x.analise else f"  {x.erro}")


def main(argv: list[str] | None = None) -> int:
    configurar_logging_cli()
    p = montar_parser()
    args = p.parse_args(argv)
    try:
        if args.extensoes is not None:
            if not args.extensoes.is_dir():
                raise ErroSHAN(f"a pasta das extensões não existe: {args.extensoes}")
            for e in api.carregar_extensoes(args.extensoes):
                if e.erro:
                    log.warning(f"a extensão {e.nome} não carregou: {e.erro}")
        if args.listar:
            _listar()
            return 0
        if args.receita is None:
            p.error("diga qual receita rodar (ou --listar, para ver as análises)")
        receita = api.ler_receita(args.receita)
        if args.saida is not None:
            receita = dataclasses.replace(receita, saida=args.saida)
        if args.sem_tabelas:
            receita = dataclasses.replace(receita, tabelas=False)
        linhas = api.gravar_lote(receita, _versao(), ao_terminar=_mostrar)
    except ErroSHAN as e:
        log.error(f"Erro: {e}")
        return 1
    log.info(f"resultados em {receita.saida}")
    return 1 if linhas and all(x.erro for x in linhas) else 0
