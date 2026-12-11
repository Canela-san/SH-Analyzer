"""``adc_tool.py validar``: mede os casos de um JSON pelas contas do aplicativo e os compara com a referência (CIE-12).

A tabela sai na tela e, com ``--saida``, entra no relatório em Markdown, no lugar da que estava entre as duas marcas
(``MARCA_DO_INICIO`` e ``MARCA_DO_FIM``); o texto em volta é de quem o escreve.

Depende de: ``validacao``, ``registro``, ``erros``."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from .erros import ErroSHAN
from .registro import configurar_logging_cli
from .validacao import Grupo, Resultado, ler_casos, medir, tabela

log = logging.getLogger(__name__)

MARCA_DO_INICIO = "<!-- as tabelas: adc_tool.py validar (início) -->"
MARCA_DO_FIM = "<!-- as tabelas: adc_tool.py validar (fim) -->"


def montar_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="adc_tool.py validar",
        description="Mede valores conhecidos (a média, o RMS, a frequência da rede, o nível de um tom) pelas contas do "
        "aplicativo e os compara com os de um instrumento de referência, com as incertezas dos dois. O erro normalizado En até "
        "1 quer dizer que os dois concordam. O formato dos casos: docs/validation-cases.json.",
        epilog="Ex.: uv run scripts/adc_tool.py validar docs/validation-cases.json --dados ~/Documents/sh-analyzer-data "
        "--saida docs/validation-report.md",
    )
    p.add_argument("casos", type=Path, help="O JSON dos casos.")
    p.add_argument("--dados", type=Path, default=Path("."), help="A pasta das capturas (padrão: a atual).")
    p.add_argument("--saida", type=Path, help="O relatório em Markdown: só o que está entre as duas marcas muda.")
    return p


def relatorio(medidos: list[tuple[Grupo, list[Resultado]]]) -> str:
    partes = [f"### {grupo.titulo}\n\n{grupo.texto}\n\n{tabela(resultados)}" for grupo, resultados in medidos]
    return "\n\n".join(partes)


def gravar(saida: Path, texto: str) -> None:
    """Troca o que está entre as duas marcas de ``saida``; um arquivo novo recebe só as tabelas."""
    bloco = f"{MARCA_DO_INICIO}\n\n{texto}\n\n{MARCA_DO_FIM}"
    if not saida.exists():
        saida.write_text(bloco + "\n", encoding="utf-8")
        return
    antes, inicio, resto = saida.read_text(encoding="utf-8").partition(MARCA_DO_INICIO)
    _tabelas, fim, depois = resto.partition(MARCA_DO_FIM)
    if not inicio or not fim:
        raise ErroSHAN(f"'{saida}' não tem as duas marcas das tabelas ({MARCA_DO_INICIO} e {MARCA_DO_FIM}).")
    saida.write_text(antes + bloco + depois, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = montar_parser().parse_args(argv)
    # O logging do console só depois de medir: os avisos de cada captura (o perfil fora da faixa, o ganho da calibração) se
    # repetiriam a cada caso, e não são dele.
    medidos, erro = [], None
    try:
        medidos = [(grupo, [medir(caso, args.dados) for caso in grupo.casos]) for grupo in ler_casos(args.casos)]
    except ErroSHAN as e:
        erro = e
    configurar_logging_cli()
    try:
        if erro is not None:
            raise erro
        texto = relatorio(medidos)
        log.info(texto)
        if args.saida is not None:
            gravar(args.saida, texto)
            log.info(f"\nGravado em {args.saida}.")
    except ErroSHAN as e:
        log.error(str(e))
        return 1
    fora = [r for _, resultados in medidos for r in resultados if r.en is not None and abs(r.en) > 1]
    if fora:
        log.warning(f"{len(fora)} caso(s) fora (|En| > 1): {'; '.join(r.caso.nome for r in fora)}.")
    return 0
