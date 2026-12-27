"""Os objetos livres, o fundo e a ordem das camadas na página do Matplotlib (docs/plan-v1.5.md, FIG-01 a FIG-03). Parte do
desenho das figuras (a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from typing import Any

import numpy as np

from ...recursos.formas_da_figura import desenhar_as_formas
from ..figura import Figura
from ..objetos_da_pagina import Objeto
from .base import TEXTOS
from .contornos import retangulo
from .estilo import _seguro, para_o_latex
from .formas import Contexto, EntradaDaLegenda, Resolvido, resolver

ZORDER_DO_FUNDO = -1000.0


@dataclass(eq=False)
class ObjetoDesenhado:
    """Um objeto na página: do que ele é feito e os artistas do Matplotlib."""

    objeto: Objeto
    resolvido: Resolvido
    artistas: list = field(default_factory=list)
    deslocamento: Any = None  # a transformação a mais (pixels): a camada dele tem outra origem


def eixos_da_camada(eixos: Iterable) -> list:
    """Os eixos do painel com os gêmeos (o y da direita do espectro), na ordem em que se desenham."""
    saida: list = []
    for ax in eixos:
        for irmao in sorted(ax._twinned_axes.get_siblings(ax), key=ax.figure.axes.index):
            if irmao not in saida:
                saida.append(irmao)
    return saida


def entradas_da_legenda(o: Objeto, figura: Figura, grupos: dict[str, list]) -> list[EntradaDaLegenda]:
    """Os traços dos painéis que a legenda solta mostra: cada nome uma vez, como a curva está desenhada."""
    saida: dict[str, EntradaDaLegenda] = {}
    paineis = {p.id: p for p in figura.paineis}
    for id_ in o.paineis or [p.id for p in figura.em_ordem()]:
        escondidas = paineis[id_].legenda_escondidas if id_ in paineis else ()
        for ax in eixos_da_camada(grupos.get(id_, [])):
            for linha in ax.lines:
                nome, traco = str(linha.get_label()), getattr(linha, "_sh_traco", None)
                if not traco or not nome or nome.startswith("_") or nome in saida or traco in escondidas:
                    continue
                saida[nome] = _entrada(linha, nome)
    return list(saida.values())


def _entrada(linha, nome: str) -> EntradaDaLegenda:
    from matplotlib.colors import to_hex

    from .tracos_das_formas import TRACEJADOS

    estilo, proprio = str(linha.get_linestyle()), getattr(linha, "_sh_tracejado", None)
    tracejado = () if estilo in ("None", "none", " ", "") else tuple(proprio) if proprio else TRACEJADOS.get(estilo)
    marcador = linha.get_marker()
    return EntradaDaLegenda(
        nome,
        to_hex(linha.get_color()),
        float(linha.get_linewidth()),
        tracejado,
        marcador if isinstance(marcador, str) and marcador not in ("None", "none", " ") else "",
    )


def contexto_da_figura(figura: Figura, grupos: dict[str, list], latex: bool) -> Contexto:
    return Contexto(
        figura.estilo,
        latex,
        lambda o: entradas_da_legenda(o, figura, grupos),
        TEXTOS[figura.idioma]["sem_imagem"],
        para_o_latex if latex else _seguro,
    )


def por_os_objetos(mpl, figura: Figura, ctx: Contexto, ids: Iterable[str] | None = None) -> dict[str, ObjetoDesenhado]:
    """Desenha em ``mpl`` os objetos ``ids`` (``None``: todos) que aparecem."""
    from matplotlib.transforms import Affine2D

    alturas = {i: k for k, i in enumerate(figura.em_camadas())}
    quais = None if ids is None else set(ids)
    saida = {}
    for o in figura.objetos:
        if o.oculto or (quais is not None and o.id not in quais):
            continue
        resolvido = resolver(o, ctx)
        extra = Affine2D()
        artistas = desenhar_as_formas(
            mpl, resolvido.formas, (figura.largura_mm, figura.altura_mm), 10.0 * alturas[o.id], extra
        )
        for a in artistas:
            a._sh_objeto = o.id
        saida[o.id] = ObjetoDesenhado(o, resolvido, artistas, extra)
    return saida


def formas_do_fundo(figura: Figura) -> list[dict]:
    """A cor e a imagem da página, que passam dela pela sangria. Nada numa página branca."""
    s = figura.sangria_mm
    caixa = (-s, -s, figura.largura_mm + 2 * s, figura.altura_mm + 2 * s)
    formas: list[dict] = []
    if figura.fundo:
        t = retangulo(*caixa)
        formas.append({"tipo": "caminho", "pontos": t.pontos, "codigos": t.codigos, "fundo": figura.fundo})
    if figura.imagem_de_fundo:
        formas += _imagem_que_cobre(figura.imagem_de_fundo, caixa)
    return formas


def _imagem_que_cobre(arquivo: str, caixa) -> list[dict]:
    """A imagem na proporção dela, cobrindo a caixa inteira (o que sobra dos lados é cortado); nada, sem o arquivo."""
    from pathlib import Path

    from .eixos import _ler_a_imagem

    try:
        dados = _ler_a_imagem(arquivo, Path(arquivo).stat().st_mtime)
    except (OSError, ValueError, SyntaxError):
        return []
    n_y, n_x = dados.shape[:2]
    proporcao = caixa[2] / caixa[3]
    sobra_x = max(0.0, 1.0 - proporcao * n_y / n_x) / 2
    sobra_y = max(0.0, 1.0 - n_x / n_y / proporcao) / 2
    corte = [round(v, 6) for v in (sobra_x, sobra_y, sobra_x, sobra_y)]
    dados = dados[round(sobra_y * n_y) : round((1 - sobra_y) * n_y), round(sobra_x * n_x) : round((1 - sobra_x) * n_x)]
    x, y, largura, altura = caixa
    return [
        {
            "tipo": "imagem",
            "dados": dados,
            "arquivo": arquivo,
            "corte": corte,
            "x": x,
            "y": y,
            "largura": largura,
            "altura": altura,
        }  # fmt: skip
    ]


def por_o_fundo(mpl, figura: Figura) -> list:
    artistas = desenhar_as_formas(mpl, formas_do_fundo(figura), (figura.largura_mm, figura.altura_mm), ZORDER_DO_FUNDO)
    for a in artistas:
        a._sh_fundo = True
    return artistas


def ordenar_as_camadas(figura: Figura, grupos: dict[str, list], objetos: dict[str, ObjetoDesenhado]) -> None:
    """Cada painel e cada objeto na altura dele: o Matplotlib desenha do ``zorder`` menor para o maior."""
    for k, id_ in enumerate(figura.em_camadas()):
        for ax in eixos_da_camada(grupos.get(id_, [])):
            ax.set_zorder(10.0 * k)
        for a in objetos[id_].artistas if id_ in objetos else ():
            a.set_zorder(10.0 * k)


@contextmanager
def sem_transparencia(pagina, figura: Figura):
    """O EPS não tem transparência: as cores dos objetos misturadas à da página, e a sombra do anel de fora para o de
    dentro, enquanto se grava. A página volta como era."""
    from matplotlib.colors import to_rgb
    from matplotlib.image import AxesImage
    from matplotlib.text import Text

    papel = np.asarray(to_rgb(figura.fundo or "white"))
    voltar: list[Callable[[], None]] = []

    def misturar(cor) -> tuple[float, ...]:
        r = np.asarray(cor, dtype=float)
        return (*(r[:3] * r[3] + papel * (1 - r[3])), 1.0) if r[3] else tuple(r)

    for desenhado in pagina.objetos.values():
        sombra = [a for a in desenhado.artistas if getattr(a, "_sh_sombra", False)]
        larguras = [a.get_linewidth() for a in sombra]
        opacidade = sombra[0].get_facecolor()[3] if sombra else 0.0
        for k, a in enumerate(sombra):
            _trocar(a, voltar, linewidth=larguras[-1 - k])
            _trocar(a, voltar, **dict.fromkeys(("facecolor", "edgecolor"), misturar((0, 0, 0, 1 - (1 - opacidade) ** (k + 1)))))  # fmt: skip
        for a in desenhado.artistas:
            if a in sombra:
                continue
            if isinstance(a, AxesImage):
                _misturar_a_imagem(a, papel, voltar)
            elif isinstance(a, Text):
                if (alfa := a.get_alpha()) is not None and alfa < 1:
                    _trocar(a, voltar, color=misturar((*to_rgb(a.get_color()), alfa)), alpha=1.0)
            else:
                _trocar(a, voltar, facecolor=misturar(a.get_facecolor()), edgecolor=misturar(a.get_edgecolor()))
    try:
        yield
    finally:
        for desfazer in reversed(voltar):
            desfazer()


def _misturar_a_imagem(a, papel: np.ndarray, voltar: list) -> None:
    """A imagem com a transparência dela já misturada à cor da página."""
    from matplotlib.path import Path

    if not a.get_clip_on():  # os cantos em volta de uma imagem girada também são transparência
        x0, x1, y0, y1 = a.get_extent()
        a.set_clip_on(True)
        a.set_clip_path(Path([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]), a.get_transform())
        voltar.append(partial(_sem_recorte, a))
    dados, alfa = np.asarray(a.get_array()), a.get_alpha() or 1.0
    if dados.ndim == 3 and (dados.shape[2] == 4 or alfa < 1):
        escala = 255.0 if dados.dtype == np.uint8 else 1.0
        cores = dados[..., :3] / escala
        a_ = (dados[..., 3:] / escala if dados.shape[2] == 4 else 1.0) * alfa
        voltar.append(partial(a.set_data, dados))
        a.set_data(cores * a_ + papel * (1 - a_))
        _trocar(a, voltar, alpha=1.0)


def _sem_recorte(artista) -> None:
    artista.set_clip_path(None)
    artista.set_clip_on(False)


def _trocar(artista, voltar: list, **campos) -> None:
    antes = {nome: getattr(artista, f"get_{nome}")() for nome in campos}
    voltar.append(lambda: artista.set(**antes))
    artista.set(**campos)


__all__ = [
    "ObjetoDesenhado",
    "contexto_da_figura",
    "eixos_da_camada",
    "entradas_da_legenda",
    "formas_do_fundo",
    "ordenar_as_camadas",
    "por_o_fundo",
    "por_os_objetos",
    "sem_transparencia",
]
