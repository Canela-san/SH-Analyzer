"""O texto dos objetos livres: a quebra das linhas, o alinhamento e os estilos misturados (docs/plan-v1.5.md, FIG-02). Parte
do desenho das figuras (a página é ``dados/desenho_da_figura.py``).

A conta é sempre a mesma, com as medidas da letra sem o ajuste à tela: as linhas quebram no mesmo lugar na prévia, no PDF e
no PNG de qualquer resolução. Um pedaço de matemática (entre ``$``) não se quebra.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

from ..objetos_da_pagina import Objeto, Trecho
from .base import FAMILIAS_DO_MATPLOTLIB

MM_POR_PT = 25.4 / 72.0
MENOR = 0.65
"""O tamanho do sobrescrito e do subscrito, perto do da linha."""
SOBE, DESCE = 0.38, -0.16
"""Quanto a base deles sobe ou desce, em tamanhos da linha."""
_PEDACOS = re.compile(r"\n|(?<!\\)\$(?:\\.|[^$\n])+\$|[ \t]+|(?:\\.|[^\s$])+|\$")


@dataclass(frozen=True)
class Letra:
    """O estilo com que um pedaço se escreve (o tamanho já é o do sobrescrito)."""

    familia: str
    tamanho: float
    negrito: bool
    italico: bool
    cor: str
    sobe: float = 0.0  # pt


@dataclass
class Pedaco:
    texto: str
    letra: Letra
    x: float = 0.0  # pt, do começo da linha
    largura: float = 0.0


@dataclass
class Linha:
    pedacos: list[Pedaco] = field(default_factory=list)
    largura: float = 0.0  # pt
    altura: float = 0.0
    base: float = 0.0  # do alto da linha até a linha de base


@dataclass
class Bloco:
    """O texto arrumado em linhas (pt)."""

    linhas: list[Linha]
    largura: float
    altura: float


def no_latex(texto: str, negrito: bool, italico: bool) -> str:
    """O pedaço com o negrito e o itálico escritos nos comandos do LaTeX (o Matplotlib não os leva até ele)."""
    if negrito:
        texto = f"\\textbf{{{texto}}}"
    return f"\\textit{{{texto}}}" if italico else texto


@lru_cache(maxsize=8192)
def medir(texto: str, familia: str, tamanho: float, negrito: bool, italico: bool, latex: bool) -> tuple[float, ...]:
    """A largura, a altura acima da linha de base e abaixo dela (pt)."""
    from matplotlib.cbook import is_math_text
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import text_to_path

    letra, matematica = FAMILIAS_DO_MATPLOTLIB[familia]
    propriedades = FontProperties(
        family=letra, size=tamanho, weight="bold" if negrito else "normal", style="italic" if italico else "normal"
    )
    propriedades.set_math_fontfamily(matematica)
    ismath = "TeX" if latex else is_math_text(texto)
    if latex:
        texto = no_latex(texto, negrito, italico)
    elif not ismath:
        texto = texto.replace(r"\$", "$")
    largura, altura, desce = text_to_path.get_text_width_height_descent(texto, propriedades, ismath)
    return float(largura), float(altura - desce), float(desce)


def _letra(o: Objeto, t: Trecho, familia: str, tamanho: float) -> Letra:
    base = t.tamanho_pt or tamanho
    return Letra(
        familia,
        base * (MENOR if t.posicao else 1.0),
        o.negrito if t.negrito is None else t.negrito,
        o.italico if t.italico is None else t.italico,
        t.cor or o.cor_do_texto,
        base * {"sobre": SOBE, "sub": DESCE}.get(t.posicao, 0.0),
    )


def _paragrafos(trechos) -> list[list[list[tuple[str, Letra]]]]:
    """Os parágrafos, cada um uma lista de palavras; a palavra é uma lista de pedaços de estilos vizinhos, e um espaço é
    uma palavra só dele."""
    paragrafos: list[list[list[tuple[str, Letra]]]] = [[]]
    colada = False  # se o próximo pedaço continua a palavra
    for texto, letra in trechos:
        for m in _PEDACOS.finditer(texto):
            pedaco = m.group()
            if pedaco == "\n":
                paragrafos.append([])
                colada = False
            elif pedaco.isspace():
                paragrafos[-1].append([(pedaco.replace("\t", "    "), letra)])
                colada = False
            elif colada:
                paragrafos[-1][-1].append((pedaco, letra))
            else:
                paragrafos[-1].append([(pedaco, letra)])
                colada = True
    return paragrafos


class _Arrumador:
    def __init__(self, latex: bool):
        self.latex = latex

    def largura(self, texto: str, letra: Letra) -> float:
        return medir(texto, letra.familia, letra.tamanho, letra.negrito, letra.italico, self.latex)[0]

    def da_palavra(self, palavra: list[tuple[str, Letra]]) -> float:
        return sum(self.largura(t, letra) for t, letra in palavra)

    def partir(self, palavra: list[tuple[str, Letra]], limite: float) -> list[list[tuple[str, Letra]]]:
        """Uma palavra mais larga que a caixa (um endereço), partida onde couber; a matemática fica inteira."""
        partes: list[list[tuple[str, Letra]]] = [[]]
        usada = 0.0
        for texto, letra in palavra:
            if texto.startswith("$") or self.latex:
                partes[-1].append((texto, letra))
                usada += self.largura(texto, letra)
                continue
            atual = ""
            for c in texto:
                if (atual or partes[-1]) and usada + self.largura(atual + c, letra) > limite:
                    if atual:
                        partes[-1].append((atual, letra))
                    partes.append([])
                    atual, usada = "", 0.0
                atual += c
            if atual:
                partes[-1].append((atual, letra))
                usada += self.largura(atual, letra)
        return partes

    def quebrar(self, paragrafo: list[list[tuple[str, Letra]]], limite: float | None) -> list[list[tuple[str, Letra]]]:
        """As linhas de um parágrafo, cada uma a lista dos pedaços dela."""
        if limite is None:
            return [[p for palavra in paragrafo for p in palavra]]
        linhas: list[list[tuple[str, Letra]]] = [[]]
        usada, espaco = 0.0, []
        for palavra in paragrafo:
            if palavra[0][0].isspace():
                espaco += palavra
                continue
            largura = self.da_palavra(palavra)
            vao = self.da_palavra(espaco)
            if linhas[-1] and usada + vao + largura > limite + 1e-6:
                linhas.append([])  # o espaço do fim da linha some
                usada, vao, espaco = 0.0, 0.0, []
            linhas[-1] += espaco
            usada, espaco = usada + vao, []
            if largura > limite:
                partes = self.partir(palavra, limite)
                linhas[-1] += partes[0]
                linhas += partes[1:]
                usada = self.da_palavra(linhas[-1])
            else:
                linhas[-1] += palavra
                usada += largura
        return linhas

    def arrumar(self, pedacos: list[tuple[str, Letra]], letra_vazia: Letra, entrelinha: float) -> Linha:
        """A linha com cada pedaço no lugar: os vizinhos do mesmo estilo se escrevem de uma vez."""
        juntos: list[tuple[str, Letra]] = []
        for texto, letra in pedacos:
            if juntos and juntos[-1][1] == letra:
                juntos[-1] = (juntos[-1][0] + texto, letra)
            else:
                juntos.append((texto, letra))
        linha = Linha()
        sobe = desce = maior = 0.0
        for texto, letra in juntos or [("", letra_vazia)]:
            _l, a, d = medir("lp", letra.familia, letra.tamanho, letra.negrito, letra.italico, self.latex)
            largura = 0.0
            if texto:
                largura, alto, baixo = medir(
                    texto, letra.familia, letra.tamanho, letra.negrito, letra.italico, self.latex
                )
                if "$" in texto:
                    a, d = max(a, alto), max(d, baixo)
                linha.pedacos.append(Pedaco(texto, letra, linha.largura, largura))
            linha.largura += largura
            sobe, desce = max(sobe, a + letra.sobe), max(desce, d - letra.sobe)
            maior = max(maior, letra.tamanho)
        linha.altura = max(maior * entrelinha, sobe + desce)
        linha.base = (linha.altura - (sobe + desce)) / 2 + sobe
        return linha


def arrumar_o_texto(
    o: Objeto,
    familia: str,
    tamanho_da_figura: float,
    limite_pt: float | None,
    *,
    latex: bool = False,
    seguro: Callable[[str], str] = str,
) -> Bloco:
    """O texto de ``o`` em linhas de até ``limite_pt`` (``None``: só quebra onde está escrito). ``seguro``: o que deixa um
    pedaço pronto para o Matplotlib."""
    familia = o.familia or familia
    tamanho = o.tamanho_pt or tamanho_da_figura
    arrumador = _Arrumador(latex)
    vazia = _letra(o, Trecho(""), familia, tamanho)
    trechos = [(seguro(t.texto), _letra(o, t, familia, tamanho)) for t in o.trechos]
    linhas = [
        arrumador.arrumar(linha, vazia, o.entrelinha)
        for paragrafo in _paragrafos(trechos)
        for linha in arrumador.quebrar(paragrafo, limite_pt)
    ]
    return Bloco(linhas, max(linha.largura for linha in linhas), sum(linha.altura for linha in linhas))


__all__ = ["MM_POR_PT", "Bloco", "Letra", "Linha", "Pedaco", "arrumar_o_texto", "medir", "no_latex"]
