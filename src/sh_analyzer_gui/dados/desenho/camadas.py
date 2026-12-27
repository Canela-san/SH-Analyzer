"""Cada painel e cada objeto da página desenhado sozinho, sobre o transparente (docs/plan-v1.5.md, FIG-01): a tela soma as
camadas, e a que mudou é a única que se refaz. Parte do desenho das figuras (quem as guarda é ``dados/pagina_viva.py``)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import numpy as np

from ..figura import Figura
from .objetos import ObjetoDesenhado, eixos_da_camada, por_o_fundo
from .texto_da_pagina import MM_POR_PT

if TYPE_CHECKING:
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    from .pagina import PaginaDesenhada


@dataclass(frozen=True, eq=False)
class Camada:
    """Os pixels de um item da página (RGBA, a cor sem multiplicar pela opacidade) e onde fica o canto de cima e da
    esquerda deles, em pixels da página."""

    x: int
    y: int
    pixels: np.ndarray

    @property
    def caixa(self) -> tuple[int, int, int, int]:
        altura, largura = self.pixels.shape[:2]
        return self.x, self.y, self.x + largura, self.y + altura


def camada_do_painel(pagina: PaginaDesenhada, id_: str) -> Camada | None:
    """O painel com os gêmeos, os insets e a legenda dele (chame dentro do estilo da página)."""
    eixos = eixos_da_camada(pagina.grupos.get(id_, []))
    if not eixos:
        return None
    renderizador = cast("FigureCanvasAgg", pagina.mpl.canvas).get_renderer()
    renderizador.clear()
    for ax in eixos:
        ax.draw(renderizador)
    pixels = np.asarray(renderizador.buffer_rgba())
    opaco = pixels[..., 3] != 0
    linhas, colunas = np.flatnonzero(opaco.any(axis=1)), np.flatnonzero(opaco.any(axis=0))
    if not len(linhas):
        return None
    y0, y1, x0, x1 = linhas[0], linhas[-1] + 1, colunas[0], colunas[-1] + 1
    return Camada(int(x0), int(y0), pixels[y0:y1, x0:x1].copy())


def limites_das_formas(formas: list[dict]) -> tuple[float, float, float, float] | None:
    """Tudo o que as formas pintam (mm): os traços com a espessura e as quinas, e as letras com folga."""
    x0 = y0 = math.inf
    x1 = y1 = -math.inf
    for forma in formas:
        if forma["tipo"] == "caminho":
            pontos = np.asarray(forma["pontos"], dtype=float)
            folga = forma.get("espessura", 0.0) * MM_POR_PT * (0.5 if forma.get("canto") == "round" else 2.5)
        elif forma["tipo"] == "texto":
            alto = forma["tamanho"] * MM_POR_PT
            c, s = math.cos(math.radians(forma.get("giro", 0.0))), math.sin(math.radians(forma.get("giro", 0.0)))
            fim = (forma["x"] + forma["largura"] * c, forma["y"] - forma["largura"] * s)
            pontos, folga = np.array([(forma["x"], forma["y"]), fim]), 1.3 * alto
            if "$" in forma["texto"]:
                folga *= 2.5  # uma fração, uma raiz: mais altas que a letra
        else:
            lado = math.hypot(forma["largura"], forma["altura"]) / 2 if forma.get("giro") else 0.0
            meio = (forma["x"] + forma["largura"] / 2, forma["y"] + forma["altura"] / 2)
            meia = (lado, lado) if lado else (forma["largura"] / 2, forma["altura"] / 2)
            pontos, folga = np.array([np.subtract(meio, meia), np.add(meio, meia)]), 0.0
        if not len(pontos):
            continue
        x0, y0 = min(x0, pontos[:, 0].min() - folga), min(y0, pontos[:, 1].min() - folga)
        x1, y1 = max(x1, pontos[:, 0].max() + folga), max(y1, pontos[:, 1].max() + folga)
    return None if x1 < x0 else (float(x0), float(y0), float(x1), float(y1))


def camada_do_objeto(pagina: PaginaDesenhada, desenhado: ObjetoDesenhado) -> Camada | None:
    """O objeto numa tela do tamanho dele (chame dentro do estilo da página): um texto não custa a página inteira."""
    from matplotlib.backends.backend_agg import RendererAgg
    from matplotlib.transforms import Bbox

    limites = limites_das_formas(desenhado.resolvido.formas)
    if limites is None or not desenhado.artistas:
        return None
    mpl = pagina.mpl
    dpi, largura, altura = mpl.dpi, int(mpl.bbox.width), int(mpl.bbox.height)
    k = dpi / 25.4
    x0, y0 = (max(math.floor(v * k) - 2, -lado) for v, lado in zip(limites[:2], (largura, altura), strict=True))
    x1, y1 = (min(math.ceil(v * k) + 2, 2 * lado) for v, lado in zip(limites[2:], (largura, altura), strict=True))
    if x1 <= x0 or y1 <= y0:
        return None
    renderizador = RendererAgg(x1 - x0, y1 - y0, dpi)
    desenhado.deslocamento.clear().translate(-x0, y1 - altura)  # a tela do Matplotlib tem a altura inteira
    tela = Bbox.from_bounds(0, 0, x1 - x0, y1 - y0)
    try:
        for artista in desenhado.artistas:
            _desenhar_na_tela(artista, renderizador, tela)
    finally:
        desenhado.deslocamento.clear()
    return Camada(x0, y0, np.asarray(renderizador.buffer_rgba()).copy())


def _desenhar_na_tela(artista, renderizador, tela) -> None:
    """Uma imagem se corta pela página do Matplotlib, que não é a tela da camada: o corte passa a ser o dela."""
    from matplotlib.image import AxesImage

    if not isinstance(artista, AxesImage):
        artista.draw(renderizador)
        return
    cortava = artista.get_clip_on()
    artista.set_clip_on(True)
    artista.set_clip_box(tela)
    try:
        artista.draw(renderizador)
    finally:
        artista.set_clip_box(None)
        artista.set_clip_on(cortava)


def camada_do_fundo(pagina: PaginaDesenhada, figura: Figura) -> Camada | None:
    """A cor e a imagem da página; ``None`` numa página de uma cor só (quem soma as camadas a pinta)."""
    for artista in pagina.fundo:
        artista.remove()
    pagina.fundo = por_o_fundo(pagina.mpl, figura)
    if not figura.imagem_de_fundo or not pagina.fundo:
        return None
    renderizador = cast("FigureCanvasAgg", pagina.mpl.canvas).get_renderer()
    renderizador.clear()
    for artista in pagina.fundo:
        artista.draw(renderizador)
    return Camada(0, 0, np.asarray(renderizador.buffer_rgba()).copy())


def somar(papel: np.ndarray, camada: Camada) -> None:
    """A ``camada`` por cima do ``papel`` (RGBA opaco, float), no lugar dela."""
    altura, largura = papel.shape[:2]
    x0, y0, x1, y1 = camada.caixa
    a, b, c, d = max(x0, 0), max(y0, 0), min(x1, largura), min(y1, altura)
    if c <= a or d <= b:
        return
    cima = camada.pixels[b - y0 : d - y0, a - x0 : c - x0].astype(float)
    alfa = cima[..., 3:] / 255.0
    parte = papel[b:d, a:c, :3]
    parte += (cima[..., :3] - parte) * alfa


__all__ = [
    "Camada",
    "camada_do_fundo",
    "camada_do_objeto",
    "camada_do_painel",
    "limites_das_formas",
    "somar",
]
