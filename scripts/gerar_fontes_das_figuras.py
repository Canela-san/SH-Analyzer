#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "matplotlib>=3.10.9",
# ]
# ///
"""Gera o negrito e o itálico da Inter que as Figuras usam, a partir da Inter variável do aplicativo.

O Matplotlib só lê o peso de fábrica de uma fonte variável: sem estes arquivos, o negrito e o itálico da Inter sairiam
como o texto comum. O negrito é a própria Inter no peso 700. O itálico é a reta inclinada (a Inter itálica de verdade é
outro arquivo, que o aplicativo não leva). A OFL permite as duas coisas, e a licença ao lado (``Inter-OFL.txt``) vale para
elas.

Uso (o fontTools vem com o Matplotlib)::

    scripts/gerar_fontes_das_figuras.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

PASTA = Path(__file__).resolve().parents[1] / "src" / "sh_analyzer_gui" / "recursos" / "fontes"
ORIGEM = "Inter-VariableFont.ttf"
INCLINACAO = 9.4
"""Graus: a inclinação da Inter itálica."""
SAIDAS = (("Inter-Bold.ttf", 700, False), ("Inter-Italic.ttf", 400, True), ("Inter-BoldItalic.ttf", 700, True))


def inclinar(fonte: TTFont) -> None:
    """Cada letra inclinada em torno da linha de base, sem as compostas (que se inclinariam duas vezes)."""
    glifos, tabela = fonte.getGlyphSet(), fonte["glyf"]
    matriz = (1, 0, math.tan(math.radians(INCLINACAO)), 1, 0, 0)
    novas = {}
    for nome in fonte.getGlyphOrder():
        caneta = TTGlyphPen(None)
        _sem_compostas(glifos, nome, TransformPen(caneta, matriz))
        novas[nome] = caneta.glyph()
    for nome, letra in novas.items():
        tabela[nome] = letra
        letra.recalcBounds(tabela)
        avanco, _ = fonte["hmtx"][nome]
        fonte["hmtx"][nome] = (avanco, getattr(letra, "xMin", 0) or 0)
    inclinacao: Any = fonte["post"]
    inclinacao.italicAngle = -INCLINACAO


def _sem_compostas(glifos, nome: str, caneta) -> None:
    from fontTools.pens.recordingPen import DecomposingRecordingPen

    gravada = DecomposingRecordingPen(glifos)
    glifos[nome].draw(gravada)
    gravada.replay(caneta)


def nomear(fonte: TTFont, negrito: bool, italico: bool) -> None:
    estilo = " ".join(n for n, tem in (("Bold", negrito), ("Italic", italico)) if tem)
    nomes = fonte["name"]
    for codigo in (16, 17, 21, 22, 25):
        nomes.removeNames(nameID=codigo)
    novos = {1: "Inter", 2: estilo, 3: f"SH-Analyzer: Inter {estilo}", 4: f"Inter {estilo}", 6: f"Inter-{estilo.replace(' ', '')}"}  # fmt: skip
    for codigo, texto in novos.items():
        nomes.removeNames(nameID=codigo)
        nomes.setName(texto, codigo, 3, 1, 0x409)
    os2: Any = fonte["OS/2"]
    cabeca: Any = fonte["head"]
    os2.usWeightClass = 700 if negrito else 400
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | (0b100000 if negrito else 0) | (0b1 if italico else 0)
    cabeca.macStyle = (1 if negrito else 0) | (2 if italico else 0)


def gerar(saida: str, peso: int, italico: bool) -> Path:
    fonte = instantiateVariableFont(TTFont(PASTA / ORIGEM, recalcTimestamp=False), {"wght": peso, "opsz": 14})
    opcoes: Any = Options()
    opcoes.layout_features = ["kern", "mark", "mkmk", "ccmp", "locl"]
    opcoes.name_IDs = ["*"]
    opcoes.notdef_outline = True
    opcoes.hinting = False
    corte = Subsetter(opcoes)
    corte.populate(unicodes=list(fonte.getBestCmap()))
    corte.subset(fonte)
    if italico:
        inclinar(fonte)
    if "STAT" in fonte:
        del fonte["STAT"]
    nomear(fonte, peso >= 700, italico)
    destino = PASTA / saida
    fonte.save(destino)
    return destino


if __name__ == "__main__":
    for saida, peso, italico in SAIDAS:
        arquivo = gerar(saida, peso, italico)
        sys.stdout.write(f"{arquivo.name}: {arquivo.stat().st_size // 1024} KiB\n")
