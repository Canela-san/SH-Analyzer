"""O que o mouse acerta e o que ele cria na página das Figuras (docs/plan-v1.5.md, FIG-04 e FIG-06), sem Qt e em
milímetros. As contas de arrumar estão em ``arrumar.py``, e a mão que as usa, em ``areas/figuras/mao.py``."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from . import arrumar
from .arrumar import Quadro
from .figura import Figura, Painel
from .objetos_da_pagina import ABERTOS, DO_TAMANHO_DO_CONTEUDO, FiguraInvalida, Objeto, novo

Ponto = tuple[float, float]
SO_O_CONTORNO = ("retangulo", "elipse", "poligono")
"""Os que, sem fundo, deixam o clique no meio passar para o que está embaixo."""
QUADRADOS = ("qr", "chamada")
LETRA_DO_ARTIGO_PT = 8.0
COMPRIMENTO_DE_FABRICA_MM = 30.0


def _ate_o_segmento(p: Ponto, a: Ponto, b: Ponto) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n, 0.0), 1.0) if n else 0.0
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _ate_a_linha(p: Ponto, pontos: Sequence[Ponto]) -> float:
    return min((_ate_o_segmento(p, a, b) for a, b in zip(pontos, pontos[1:], strict=False)), default=math.inf)


def _dentro_do_poligono(p: Ponto, pontos: Sequence[Ponto]) -> bool:
    dentro = False
    for (x0, y0), (x1, y1) in zip(pontos, [*pontos[1:], pontos[0]], strict=True):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            dentro = not dentro
    return dentro


def _contorno(o: Objeto, q: Quadro) -> list[Ponto]:
    if o.tipo == "poligono":
        return arrumar.pontos_na_pagina(o)
    if o.tipo == "elipse":
        voltas = [2 * math.pi * k / 48 for k in range(48)]
        return [_na_pagina(q, math.cos(v), math.sin(v)) for v in voltas]
    return q.cantos


def _na_pagina(q: Quadro, a: float, b: float) -> Ponto:
    """O ponto a ``a`` e ``b`` meios-lados do centro, com o giro."""
    (cx, cy), g = q.centro, math.radians(q.giro)
    dx, dy = a * q.largura / 2, b * q.altura / 2
    return cx + dx * math.cos(g) + dy * math.sin(g), cy - dx * math.sin(g) + dy * math.cos(g)


def acerta(o: Objeto, q: Quadro, x: float, y: float, folga: float, *, no_meio: bool = False) -> bool:
    """Se o ponto está no objeto, a até ``folga`` mm. ``no_meio``: o miolo de uma forma sem fundo também vale."""
    folga = max(folga, 0.0)
    if o.tipo in ABERTOS:
        return _ate_a_linha((x, y), arrumar.pontos_na_pagina(o)) <= folga + o.espessura_pt * 25.4 / 144
    if not q.contem(x, y, folga):
        return False
    if o.tipo not in SO_O_CONTORNO:
        return True
    contorno = _contorno(o, q)
    if _ate_a_linha((x, y), [*contorno, contorno[0]]) <= folga + o.espessura_pt * 25.4 / 144:
        return True
    return (bool(o.fundo) or no_meio) and _dentro_do_poligono((x, y), contorno)


def item_em(figura: Figura, quadros: Mapping[str, Quadro], x: float, y: float, folga: float) -> str:
    """O item de cima no ponto (``""``: nenhum): um objeto ou, na composição livre, um painel. Os ocultos e os travados
    não contam."""
    for no_meio in (False, True):
        for id_ in reversed(figura.em_camadas()):
            item = figura.item(id_)
            if item is None or item.oculto or item.travado:
                continue
            if isinstance(item, Painel):
                if figura.livre and quadros[id_].contem(x, y):
                    return id_
            elif acerta(item, quadros[id_], x, y, folga, no_meio=no_meio):
                return id_
    return ""


def no_laco(figura: Figura, quadros: Mapping[str, Quadro], a: Ponto, b: Ponto) -> list[str]:
    """Os itens inteiros dentro do laço de ``a`` a ``b``, com os companheiros de grupo, na ordem das camadas."""
    x0, x1 = sorted((a[0], b[0]))
    y0, y1 = sorted((a[1], b[1]))
    dentro = set()
    for item in (*figura.paineis, *figura.objetos):
        if item.oculto or item.travado or (isinstance(item, Painel) and not figura.livre):
            continue
        c = quadros[item.id].limites
        if c[0] >= x0 and c[1] >= y0 and c[2] <= x1 and c[3] <= y1:
            dentro.add(item.id)
    dentro = arrumar.com_o_grupo(figura, dentro)
    return [i for i in figura.em_camadas() if i in dentro]


# ------------------------------------------------------------------ criar


def _caixa(a: Ponto, b: Ponto, quadrado: bool, do_centro: bool) -> tuple[float, float, float, float]:
    dx, dy = b[0] - a[0], b[1] - a[1]
    if quadrado:
        lado = max(abs(dx), abs(dy))
        dx, dy = math.copysign(lado, dx), math.copysign(lado, dy)
    if do_centro:
        a, dx, dy = (a[0] - dx, a[1] - dy), 2 * dx, 2 * dy
    return min(a[0], a[0] + dx), min(a[1], a[1] + dy), abs(dx), abs(dy)


def escala_da(figura: Figura) -> float:
    """Quantas vezes a letra da figura é a de um artigo: o que nasce nela cresce junto."""
    return max(1.0, figura.estilo.texto_pt / LETRA_DO_ARTIGO_PT)


def _na_escala(tipo: str, escala: float, campos: dict, com_o_tamanho: bool) -> dict:
    """Os ``campos`` com o traço, os cantos e a margem de fábrica na ``escala``; ``com_o_tamanho``: a caixa também, se
    quem pediu não a disse."""
    if escala == 1.0:
        return campos
    fabrica, saida = novo(tipo, "fabrica", 0.0, 0.0, **campos), dict(campos)
    for nome in ("espessura_pt", "raio_mm", "margem_mm"):
        if valor := getattr(fabrica, nome):
            saida[nome] = round(valor * escala, 3)
    if (com_o_tamanho or tipo == "chamada") and "largura" not in campos:
        saida |= {nome: round(getattr(fabrica, nome) * escala, 3) for nome in ("largura", "altura")}
    return saida


def do_arrasto(
    tipo: str,
    id_: str,
    a: Ponto,
    b: Ponto,
    *,
    quadrado: bool = False,
    do_centro: bool = False,
    escala: float = 1.0,
    **campos,
) -> Objeto:
    """O objeto desenhado com o mouse de ``a`` a ``b``: a caixa, as duas pontas de uma linha ou, na chamada, do que ela
    aponta até o número. ``escala``: a :func:`escala_da` figura."""
    campos = _na_escala(tipo, escala, campos, False)
    if tipo in ("linha", "seta"):
        return novo(tipo, id_, 0.0, 0.0, **campos).com_os_pontos([a, b])
    if tipo == "chamada":
        o = novo(tipo, id_, 0.0, 0.0, **campos)
        return o.com(x=b[0] - o.largura / 2, y=b[1] - o.altura / 2, alvo=a)
    x, y, largura, altura = _caixa(a, b, quadrado or tipo in QUADRADOS, do_centro)
    largura, altura = max(largura, arrumar.LADO_MINIMO_MM), max(altura, arrumar.LADO_MINIMO_MM)
    if tipo == "balao":
        campos.setdefault("alvo", (x + largura * 0.2, y + altura + max(altura * 0.6, 6.0)))
        return novo(tipo, id_, x, y, **campos).com(largura=largura, altura=altura)
    if tipo in DO_TAMANHO_DO_CONTEUDO:  # a altura é a do texto na largura arrastada; a equação e a legenda não quebram
        return novo(tipo, id_, x, y, **campos).com(largura=largura if tipo == "texto" else 0.0)
    return novo(tipo, id_, x, y, **campos).com(largura=largura, altura=altura)


def do_clique(tipo: str, id_: str, onde: Ponto, *, escala: float = 1.0, **campos) -> Objeto:
    """O objeto do tamanho de fábrica, na ``escala``, com o meio em ``onde`` (um texto começa ali)."""
    campos = _na_escala(tipo, escala, campos, True)
    o = novo(tipo, id_, *onde, **campos)
    if tipo in ("linha", "seta"):
        meio = COMPRIMENTO_DE_FABRICA_MM * escala / 2
        return o.com_os_pontos([(onde[0] - meio, onde[1]), (onde[0] + meio, onde[1])])
    if o.tipo == "balao":
        return o.com(alvo=(onde[0] + 3.0 * escala, onde[1] + 16.0 * escala))
    if o.automatico:
        return o
    altura = o.altura or (o.largura if tipo in QUADRADOS else 0.0)
    return o.com(x=onde[0] - o.largura / 2, y=onde[1] - altura / 2)


def dos_pontos(tipo: str, id_: str, pontos: Sequence[Ponto], *, escala: float = 1.0, **campos) -> Objeto | None:
    """A polilinha ou o polígono dos cliques; ``None``: pontos de menos."""
    campos = _na_escala(tipo, escala, campos, False)
    unicos: list[Ponto] = []
    for p in pontos:
        if not unicos or math.dist(p, unicos[-1]) > 1e-6:
            unicos.append((float(p[0]), float(p[1])))
    if len(unicos) < (3 if tipo == "poligono" else 2):
        return None
    try:
        return novo(tipo, id_, 0.0, 0.0, **campos).com_os_pontos(unicos)
    except FiguraInvalida:
        return None


__all__ = ["acerta", "do_arrasto", "do_clique", "dos_pontos", "item_em", "no_laco"]
