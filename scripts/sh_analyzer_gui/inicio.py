"""A partida do ``sh-analyzer-gui`` (o ``pyproject.toml``, o ``python -m sh_analyzer_gui`` e o pacote): lança a tela de
carregamento antes de importar o aplicativo (~1,2 s de módulos: o PyQtGraph, o motor, as áreas), para ela aparecer
logo, e então abre o aplicativo, que a fecha quando a janela fica pronta (``tela_de_carregamento``).

Com a :data:`~sh_analyzer_gui.tela_de_carregamento.OPCAO`, o processo é a própria tela. As opções que só escrevem e
saem (``--versao``, ``--help``, os atalhos) não a lançam; o ``--sair-ao-abrir`` (a conferência dos instaladores),
sim: a partida inteira, com ela.
"""

from __future__ import annotations

import sys
from importlib import metadata

from .tela_de_carregamento import OPCAO, iniciar, rodar

SEM_A_TELA = ("--versao", "--help", "-h", "--instalar-atalho", "--remover-atalho")


def versao() -> str:
    """A versão instalada (a mesma conta do ``app.versao``, sem importar o aplicativo)."""
    try:
        return metadata.version("sh-analyzer")
    except metadata.PackageNotFoundError:
        return "dev"


def tema_pedido(argv: list[str]) -> str:
    """O ``--tema`` da linha de comando (``--tema claro`` ou ``--tema=claro``), para a tela abrir no mesmo; vazio sem
    ele."""
    for i, a in enumerate(argv[1:], start=1):
        if a.startswith("--tema="):
            return a.partition("=")[2]
        if a == "--tema" and i + 1 < len(argv):
            return argv[i + 1]
    return ""


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if OPCAO in argv:
        return rodar(argv)
    so_escreve = any(a in SEM_A_TELA for a in argv[1:])
    carregamento = None if so_escreve else iniciar(versao(), tema_pedido(argv))
    from .app import main as abrir

    try:
        return abrir(argv, carregamento=carregamento)
    finally:
        if carregamento is not None:
            carregamento.terminar()           # um erro antes da janela: a tela não fica sozinha
