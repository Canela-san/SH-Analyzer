"""Os traços dos objetos livres: uma forma simples (o caminho, a cor, o tracejado, o fundo), a linha e as pontas dela. Parte
do desenho das figuras (as formas de cada objeto são ``dados/desenho/formas.py``)."""

from __future__ import annotations

import math

from ..objetos_da_pagina import Objeto
from .contornos import Traco, elipse, linhas
from .texto_da_pagina import MM_POR_PT

TRACEJADOS = {"--": (3.7, 1.6), ":": (1.0, 1.65), "-.": (6.4, 1.6, 1.0, 1.6)}
"""Os do Matplotlib, em espessuras da linha."""


def tamanho_da_ponta(espessura: float) -> float:
    """O comprimento da ponta de uma seta (mm)."""
    return (3.0 + 3.2 * espessura) * MM_POR_PT


def ponta(tipo: str, onde, de, espessura: float, cor: str, opacidade: float) -> tuple[list[dict], float]:
    """As formas da ponta em ``onde``, vinda de ``de``, e quanto a linha encurta (mm)."""
    d = math.dist(onde, de)
    if not tipo or d < 1e-9:
        return [], 0.0
    ux, uy = (onde[0] - de[0]) / d, (onde[1] - de[1]) / d
    c = tamanho_da_ponta(espessura)

    def em(ao_longo: float, de_lado: float) -> tuple[float, float]:
        return (onde[0] + ux * ao_longo - uy * de_lado, onde[1] + uy * ao_longo + ux * de_lado)

    if tipo == "seta":
        t = linhas([em(0, 0), em(-c, 0.36 * c), em(-0.82 * c, 0), em(-c, -0.36 * c)], fechado=True)
        return [forma(t, fundo=cor, opacidade=opacidade)], 0.8 * c
    if tipo == "aberta":
        t = linhas([em(-0.8 * c, 0.4 * c), em(0, 0), em(-0.8 * c, -0.4 * c)])
        return [forma(t, cor=cor, espessura=espessura, opacidade=opacidade)], 0.0
    if tipo == "circulo":
        r = 0.3 * c
        return [forma(elipse(onde[0] - r, onde[1] - r, 2 * r, 2 * r), fundo=cor, opacidade=opacidade)], 0.0
    t = linhas([em(0, 0.4 * c), em(0, -0.4 * c)])
    return [forma(t, cor=cor, espessura=espessura, opacidade=opacidade)], 0.0


def forma(
    t: Traco,
    *,
    cor: str = "",
    espessura: float = 0.0,
    tracejado: str = "-",
    fundo: str = "",
    fundo2: str = "",
    angulo: float = 0.0,
    opacidade: float = 1.0,
    canto: str = "miter",
) -> dict:
    forma: dict = {"tipo": "caminho", "pontos": [list(p) for p in t.pontos], "codigos": list(t.codigos)}
    if fundo:
        forma["fundo"] = fundo
        if fundo2:
            forma["fundo2"], forma["angulo"] = fundo2, angulo
    if cor and espessura > 0:
        forma["cor"], forma["espessura"] = cor, espessura
        if tracejado in TRACEJADOS:
            forma["tracejado"] = [round(v * espessura, 4) for v in TRACEJADOS[tracejado]]
    if opacidade < 1.0:
        forma["opacidade"] = opacidade
    if canto != "miter":
        forma["canto"] = canto
    return forma


def linha_com_pontas(pontos, o: Objeto) -> list[dict]:
    """Uma linha aberta pelos pontos (já no lugar), encurtada onde uma ponta a cobre."""
    pontos = [tuple(p) for p in pontos]
    esquerda, corta0 = ponta(o.ponta_inicio, pontos[0], pontos[1], o.espessura_pt, o.cor, o.opacidade)
    direita, corta1 = ponta(o.ponta_fim, pontos[-1], pontos[-2], o.espessura_pt, o.cor, o.opacidade)
    pontos[0] = encurtar(pontos[0], pontos[1], corta0)
    pontos[-1] = encurtar(pontos[-1], pontos[-2], corta1)
    t = linhas(pontos)
    corpo = forma(t, cor=o.cor, espessura=o.espessura_pt, tracejado=o.tracejado, opacidade=o.opacidade, canto="round")
    return [corpo, *esquerda, *direita]


def encurtar(de, para, quanto: float) -> tuple[float, float]:
    d = math.dist(de, para)
    f = min(quanto / d, 0.95) if d > 1e-9 else 0.0
    return (de[0] + (para[0] - de[0]) * f, de[1] + (para[1] - de[1]) * f)


__all__ = ["TRACEJADOS", "encurtar", "forma", "linha_com_pontas", "ponta", "tamanho_da_ponta"]
