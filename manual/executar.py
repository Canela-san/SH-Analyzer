"""Roda as receitas (``examples/recipes/*.py``) e grava cada uma como uma página do manual e como um notebook com as saídas
(DOC-03). Uma receita é um ``.py`` comum com as células marcadas por ``# %%`` (o formato do VS Code, do Spyder e do
Jupytext): roda também sozinha, com ``uv run python examples/recipes/…``.

* ``# %% [markdown]``: o texto, com ``# `` na frente de cada linha;
* ``# %%``: o código. A página mostra o código, o que ele imprime, o valor da última linha e as figuras do Matplotlib.

Cada receita roda numa pasta vazia, e um erro em qualquer célula derruba a construção: uma receita no site é uma receita que
funciona nesta versão.
"""

from __future__ import annotations

import ast
import base64
import contextlib
import io
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

LARGURA_DA_FIGURA = 720


@dataclass
class Celula:
    texto: str
    markdown: bool = False
    saida: str = ""
    figuras: list[bytes] = field(default_factory=list)  # em PNG


def ler_celulas(fonte: str) -> list[Celula]:
    celulas: list[Celula] = []
    for parte in re.split(r"^# %%", fonte, flags=re.MULTILINE)[1:]:
        cabeca, _, corpo = parte.partition("\n")
        corpo = corpo.strip("\n")
        if "[markdown]" in cabeca:
            corpo = "\n".join(linha.removeprefix("#").removeprefix(" ") for linha in corpo.splitlines())
            celulas.append(Celula(corpo, markdown=True))
        elif corpo:
            celulas.append(Celula(corpo))
    return celulas


def executar(celulas: list[Celula], nome: str) -> None:
    """Roda as células de código, em ordem, no mesmo espaço de nomes e numa pasta vazia."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcdefaults()
    plt.rcParams.update({"figure.figsize": (7.2, 3.6), "figure.dpi": 100, "savefig.dpi": 160, "axes.grid": True})
    ambiente: dict = {"__name__": "__main__"}
    antes = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="receita-") as pasta:
        os.chdir(pasta)
        try:
            for i, celula in enumerate(c for c in celulas if not c.markdown):
                _rodar_uma(celula, ambiente, f"{nome}, célula {i + 1}")
                for numero in plt.get_fignums():
                    imagem = io.BytesIO()
                    plt.figure(numero).savefig(imagem, format="png", bbox_inches="tight")
                    celula.figuras.append(imagem.getvalue())
                plt.close("all")
        finally:
            os.chdir(antes)


def _rodar_uma(celula: Celula, ambiente: dict, onde: str) -> None:
    arvore = ast.parse(celula.texto, filename=onde)
    ultima = arvore.body.pop() if arvore.body and isinstance(arvore.body[-1], ast.Expr) else None
    impresso = io.StringIO()
    with contextlib.redirect_stdout(impresso):
        exec(compile(arvore, onde, "exec"), ambiente)
        if isinstance(ultima, ast.Expr):
            valor = eval(compile(ast.Expression(ultima.value), onde, "eval"), ambiente)
            if not _silencioso(valor):
                impresso.write(f"{valor}\n" if isinstance(valor, str) else f"{valor!r}\n")
    celula.saida = impresso.getvalue().rstrip("\n")


def _silencioso(valor: object) -> bool:
    """O que a última linha devolve sem que interesse: None, um caminho gravado, ou os objetos do Matplotlib."""
    um = valor[0] if isinstance(valor, list) and valor else valor
    return um is None or isinstance(um, Path) or type(um).__module__.startswith("matplotlib")


def para_markdown(celulas: list[Celula], nome: str, destino: Path) -> str:
    """A página, com as figuras gravadas em ``destino``."""
    partes = []
    n = 0
    for c in celulas:
        if c.markdown:
            partes.append(c.texto)
            continue
        partes.append(f"```python\n{c.texto}\n```")
        if c.saida:
            partes.append(f"```text\n{c.saida}\n```")
        for figura in c.figuras:
            n += 1
            (destino / f"{nome}-{n}.png").write_bytes(figura)
            partes.append(f"![Figura {n}]({nome}-{n}.png){{ width={LARGURA_DA_FIGURA} }}")
    return "\n\n".join(partes) + "\n"


def para_notebook(celulas: list[Celula]) -> str:
    """O ``.ipynb`` com as saídas, para abrir no Jupyter."""
    saida = []
    contagem = 0
    for c in celulas:
        linhas = c.texto.splitlines(keepends=True)
        if c.markdown:
            saida.append({"cell_type": "markdown", "metadata": {}, "source": linhas})
            continue
        contagem += 1
        saidas: list[dict] = []
        if c.saida:
            saidas.append({"output_type": "stream", "name": "stdout", "text": c.saida.splitlines(keepends=True)})
        for figura in c.figuras:
            dados = {"image/png": base64.b64encode(figura).decode("ascii")}
            saidas.append({"output_type": "display_data", "metadata": {}, "data": dados})
        saida.append(
            {
                "cell_type": "code",
                "execution_count": contagem,
                "metadata": {},
                "outputs": saidas,
                "source": linhas,
            }
        )
    caderno = {
        "cells": saida,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
        "nbformat": 4,
        "nbformat_minor": 4,
    }
    return json.dumps(caderno, ensure_ascii=False, indent=1) + "\n"
