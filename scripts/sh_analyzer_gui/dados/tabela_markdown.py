"""As tabelas do Markdown no caderno de notas (docs/gui-melhorias.md, seção 4, P3), sem Qt: achar a tabela em volta
de uma linha, separar as células e alinhar as colunas (cada uma da largura da maior célula, com o alinhamento da
linha de separação: ``:---`` à esquerda, ``---:`` à direita, ``:---:`` no meio).

O editor (``componentes/caderno_de_notas.py``) usa estas contas no Tab (a próxima célula), no Shift+Tab (a anterior)
e no Enter (a linha nova): a tabela se alinha sozinha a cada um deles.
"""

from __future__ import annotations

import re

_LINHA_DE_TABELA = re.compile(r"^\s*\|")
_SEPARACAO = re.compile(r"^\s*:?-+:?\s*$")
LARGURA_MINIMA = 3
"""A menor coluna: a linha de separação precisa de três traços."""


def e_linha_de_tabela(linha: str) -> bool:
    return bool(_LINHA_DE_TABELA.match(linha))


def bloco_da_tabela(linhas: list[str], i: int) -> tuple[int, int] | None:
    """As linhas ``[inicio, fim)`` da tabela que contém a linha ``i`` (as linhas seguidas que começam com ``|``), ou
    ``None`` se ela não está numa tabela."""
    if not 0 <= i < len(linhas) or not e_linha_de_tabela(linhas[i]):
        return None
    inicio, fim = i, i + 1
    while inicio > 0 and e_linha_de_tabela(linhas[inicio - 1]):
        inicio -= 1
    while fim < len(linhas) and e_linha_de_tabela(linhas[fim]):
        fim += 1
    return inicio, fim


def separadores(linha: str) -> list[int]:
    """As posições dos ``|`` que separam as células (os escapados, ``\\|``, ficam no texto)."""
    return [i for i, c in enumerate(linha) if c == "|" and (i == 0 or linha[i - 1] != "\\")]


def celulas(linha: str) -> list[str]:
    """As células de uma linha, sem os espaços das pontas (a primeira e a última ``|`` são opcionais na direita)."""
    corpo = linha.strip()
    posicoes = separadores(corpo)
    if not posicoes or posicoes[0] != 0:
        posicoes = [-1, *posicoes]
    if posicoes[-1] != len(corpo) - 1:
        posicoes = [*posicoes, len(corpo)]
    return [corpo[a + 1 : b].strip() for a, b in zip(posicoes, posicoes[1:])]


def e_separacao(linha: str) -> bool:
    partes = celulas(linha)
    return bool(partes) and all(_SEPARACAO.match(p) for p in partes)


def _alinhamento(celula: str) -> str:
    esquerda, direita = celula.startswith(":"), celula.endswith(":")
    return "centro" if esquerda and direita else "direita" if direita else "esquerda" if esquerda else ""


def _celula_alinhada(celula: str, largura: int, modo: str, separacao: bool) -> str:
    """A célula na largura da coluna, alinhada pelo ``modo``; na linha de separação, os traços com os dois-pontos do
    alinhamento."""
    if separacao:
        traco = "-" * largura
        if modo in ("esquerda", "centro"):
            traco = ":" + traco[1:]
        if modo in ("direita", "centro"):
            traco = traco[:-1] + ":"
        return traco
    if modo == "direita":
        return celula.rjust(largura)
    if modo == "centro":
        return celula.center(largura)
    return celula.ljust(largura)


def alinhar(linhas: list[str]) -> list[str]:
    """A tabela com as colunas alinhadas: todas as linhas com o mesmo número de células (as que faltam, vazias), cada
    coluna da largura da maior célula e a linha de separação com os traços dessa largura. O recuo da primeira linha
    vale para todas."""
    if not linhas:
        return []
    recuo = linhas[0][: len(linhas[0]) - len(linhas[0].lstrip())]
    tabela = [celulas(linha) for linha in linhas]
    n = max(len(t) for t in tabela)
    tabela = [t + [""] * (n - len(t)) for t in tabela]
    separacao = [e_separacao(linha) for linha in linhas]
    alinhamentos = [""] * n
    for t, sep in zip(tabela, separacao):
        if sep:
            alinhamentos = [_alinhamento(c) for c in t]
            break
    larguras = [max([LARGURA_MINIMA] + [len(t[j]) for t, sep in zip(tabela, separacao) if not sep]) for j in range(n)]
    saida = []
    for t, sep in zip(tabela, separacao):
        partes = []
        for j, celula in enumerate(t):
            partes.append(_celula_alinhada(celula, larguras[j], alinhamentos[j], sep))
        saida.append(recuo + "| " + " | ".join(partes) + " |")
    return saida


def celula_na_posicao(linha: str, coluna: int) -> int:
    """Em que célula (0, 1, ...) está a posição ``coluna`` da linha."""
    posicoes = separadores(linha)
    antes = sum(1 for p in posicoes if p < coluna)
    primeira = bool(posicoes) and not linha[: posicoes[0]].strip()  # a linha começa com "|"
    return max(0, antes - 1 if primeira else antes)


def conteudo_da_celula(linha: str, indice: int) -> tuple[int, int]:
    """O começo e o fim do texto da célula ``indice`` numa linha alinhada (sem os espaços em volta; numa célula
    vazia, os dois no lugar do cursor, depois do espaço que segue o ``|``)."""
    posicoes = separadores(linha)
    a, b = posicoes[indice], posicoes[indice + 1]
    texto = linha[a + 1 : b]
    if not texto.strip():
        inicio = min(a + 2, b)
        return inicio, inicio
    inicio = a + 1 + len(texto) - len(texto.lstrip())
    return inicio, a + 1 + len(texto.rstrip())


def linha_vazia(linhas: list[str], n: int | None = None) -> str:
    """Uma linha de células vazias com o número de colunas da tabela (``linhas``), já no recuo dela."""
    n = n if n is not None else max(len(celulas(linha)) for linha in linhas)
    recuo = linhas[0][: len(linhas[0]) - len(linhas[0].lstrip())] if linhas else ""
    return recuo + "|" + "|".join([" "] * n) + "|"


__all__ = [
    "alinhar",
    "bloco_da_tabela",
    "celula_na_posicao",
    "celulas",
    "conteudo_da_celula",
    "e_linha_de_tabela",
    "e_separacao",
    "linha_vazia",
]
