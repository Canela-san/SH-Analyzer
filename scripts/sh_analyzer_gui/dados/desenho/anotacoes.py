"""As anotações da vista na figura: as cotas, os níveis, as regiões e o inset. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ..anotacoes import Anotacao, texto_da_cota, texto_do_nivel
from ..figura import Figura
from ..medida_da_anotacao import medir, texto_da_medida, valores_da_serie
from .base import (
    _ESTILOS_DO_TRACO,
    _MARCAS_DO_MARCADOR,
    _PONTAS_DA_SETA,
    COR_DAS_ANOTACOES,
    COR_DAS_LIGACOES,
    COR_DAS_REGIOES,
    MARCAS_DO_INSET,
    PT_POR_PX,
    _Faixa,
    _Plano,
)
from .estilo import _numeros, _numeros_do_log, _seguro

if TYPE_CHECKING:
    pass


def _rotulo_da_medida(a: Anotacao, plano: _Plano, faixa: _Faixa, figura: Figura) -> str:
    """O texto da anotação de medida, medido na série que o painel desenha (a do traço dela; sem ele, a primeira
    da faixa)."""
    todas = [s for f in plano.faixas for s in f.series]
    serie = next((s for s in todas if s.traco == a.do_traco), None) or (faixa.series[0] if faixa.series else None)
    resultado = None
    if serie is not None:
        valores, ruins = valores_da_serie(serie, a.x0, a.x1 or a.x0)
        resultado = medir(valores, serie.taxa_hz, a.medida, serie.unidade, ruins)
    return texto_da_medida(a, resultado, separador=figura.separador_decimal, matematica=True)


def _eixo_do_inset(eixo, dentro, inset, figura: Figura, limites_x, limites_y, log: bool = False) -> None:
    from matplotlib.ticker import (
        MaxNLocator,  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib
        NullFormatter,
    )

    if log:
        dentro.set_xscale("log")
    dentro.set_xlim(*limites_x)
    dentro.set_ylim(*limites_y)
    _numeros(dentro, figura.separador_decimal)
    for numeros in (dentro.yaxis,) if log else (dentro.xaxis, dentro.yaxis):
        numeros.set_major_locator(MaxNLocator(nbins=MARCAS_DO_INSET))  # o inset é pequeno: poucas marcas
    if log:
        dentro.xaxis.set_major_formatter(_numeros_do_log(figura.separador_decimal))
        dentro.xaxis.set_minor_formatter(NullFormatter())
    if inset.ligacoes:
        eixo.indicate_inset_zoom(dentro, edgecolor=COR_DAS_LIGACOES, linewidth=figura.estilo.eixo_pt, alpha=1.0)


def _anotar(
    eixo,
    a: Anotacao,
    fator_x: float,
    fator_y: float,
    figura: Figura,
    *,
    frequencia: bool,
    unidade_y: str = "",
    rotulo: str | None = None,
) -> None:
    """A anotação no eixo (:func:`_desenhar_a_anotacao`), com cada artista dela marcado pelo id: o mapa da página
    (``dados/mapa_da_pagina.py``) acha onde ela ficou."""
    antes = {id(artista) for artista in eixo.get_children()}
    _desenhar_a_anotacao(eixo, a, fator_x, fator_y, figura, frequencia=frequencia, unidade_y=unidade_y, rotulo=rotulo)
    for artista in eixo.get_children():
        if id(artista) not in antes:
            artista._sh_anotacao = a.id


def _desenhar_a_anotacao(
    eixo,
    a: Anotacao,
    fator_x: float,
    fator_y: float,
    figura: Figura,
    *,
    frequencia: bool,
    unidade_y: str = "",
    rotulo: str | None = None,
) -> None:
    """Uma anotação no eixo (as coordenadas dela nas unidades do eixo: o prefixo de cada um), com o estilo dela: a
    cor (vazia: o preto das anotações), a espessura (0: a da figura), o traço, a opacidade, o preenchimento e a
    fonte. Só com o que o pacote reproduzível descreve (``dados/pacote.py``): os ``annotate``, as linhas (com NaN
    entre os trechos), as regiões e os polígonos cheios."""
    from matplotlib.colors import to_rgba  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    x0, y0 = a.x0 * fator_x, a.y0 * fator_y
    texto = _seguro(a.texto)
    cor = a.cor or COR_DAS_ANOTACOES
    espessura = a.espessura * PT_POR_PX if a.espessura else figura.estilo.eixo_pt * 1.6
    tracado = _ESTILOS_DO_TRACO[a.traco]
    estilo = {
        "color": cor,
        "fontsize": a.fonte or figura.estilo.texto_pt,
        "alpha": a.opacidade,
        "fontweight": "bold" if a.negrito else "normal",
        "fontstyle": "italic" if a.italico else "normal",
    }
    if a.caixa:
        # A transparência na cor do fundo (não no quadro inteiro): é como o pacote reproduzível a guarda.
        estilo["bbox"] = {
            "boxstyle": "round,pad=0.25",
            "edgecolor": cor,
            "linewidth": 0.6,
            "facecolor": to_rgba(a.preenchimento or "#ffffff", a.opacidade_do_fundo if a.preenchimento else 0.9),
        }
    linha = {"color": cor, "linewidth": espessura, "linestyle": tracado, "alpha": a.opacidade}
    seta = {"color": cor, "linewidth": espessura, "shrinkA": 0.0, "shrinkB": 0.0, "alpha": a.opacidade}

    def no_meio(x, y, va="center"):
        if texto:
            eixo.annotate(texto, (x, y), ha="center", va=va, **estilo)

    if a.tipo == "texto":
        if texto:
            eixo.annotate(texto, (x0, y0), ha="left", va="bottom", **estilo)
    elif a.tipo == "seta":
        eixo.annotate(
            texto,
            (x0, y0),
            xytext=(a.x1 * fator_x, a.y1 * fator_y),
            ha="center",
            va="center",
            arrowprops={
                "arrowstyle": _PONTAS_DA_SETA[a.ponta],
                "mutation_scale": 0.9 * figura.estilo.texto_pt,
                **seta,
                "shrinkA": 2.0,
            },
            **estilo,
        )
        if a.ponta == "circulo":
            # Acima do texto (3): o pacote refaz as linhas antes dos textos, e a ordem não pode depender disso.
            eixo.plot(
                [x0],
                [y0],
                marker="o",
                markersize=2.5 + espessura,
                color=cor,
                alpha=a.opacidade,
                zorder=3.05,
                scalex=False,
                scaley=False,
            )
    elif a.tipo == "linha":
        x1, y1 = a.x1 * fator_x, a.y1 * fator_y
        eixo.plot([x0, x1], [y0, y1], solid_capstyle="round", scalex=False, scaley=False, **linha)
        no_meio((x0 + x1) / 2, (y0 + y1) / 2, va="bottom")
    elif a.tipo == "regiao":
        eixo.axvspan(
            x0,
            a.x1 * fator_x,
            facecolor=a.preenchimento or a.cor or COR_DAS_REGIOES,
            alpha=a.opacidade_do_fundo * 0.9,
            edgecolor="none",
            linewidth=0.0,
            zorder=0.9,
        )
        if texto:
            eixo.annotate(
                texto,
                (x0, 1.0),
                xycoords=("data", "axes fraction"),
                xytext=(2.0, -2.0),
                textcoords="offset points",
                ha="left",
                va="top",
                **estilo,
            )
    elif a.tipo in ("cota", "medida"):  # a medida: a cota com o valor do traço (``rotulo``)
        x1 = a.x1 * fator_x
        eixo.annotate(
            "",
            (x0, y0),
            xytext=(x1, y0),
            arrowprops={"arrowstyle": "<|-|>", "mutation_scale": 0.7 * figura.estilo.texto_pt, **seta},
        )
        if a.tipo == "cota" or rotulo is None:
            rotulo = texto_da_cota(
                a.com(tipo="cota", medida="", do_traco="") if a.tipo == "medida" else a,
                frequencia=frequencia,
                separador=figura.separador_decimal,
                matematica=True,
            )
        eixo.annotate(
            _seguro(rotulo),
            ((x0 + x1) / 2, y0),
            xytext=(0.0, 2.0),
            textcoords="offset points",
            ha="center",
            va="bottom",
            **estilo,
        )
    elif a.tipo in ("retangulo", "elipse"):
        x1, y1 = a.x1 * fator_x, a.y1 * fator_y
        if a.tipo == "retangulo":
            xs, ys = np.array([x0, x1, x1, x0, x0]), np.array([y0, y0, y1, y1, y0])
        else:
            angulos = np.linspace(0.0, 2.0 * np.pi, 129)
            xs = (x0 + x1) / 2 + (x1 - x0) / 2 * np.cos(angulos)
            ys = (y0 + y1) / 2 + (y1 - y0) / 2 * np.sin(angulos)
        if a.preenchimento:
            eixo.fill(
                xs,
                ys,
                facecolor=a.preenchimento,
                alpha=a.opacidade_do_fundo * a.opacidade,
                edgecolor="none",
                linewidth=0.0,
                zorder=1.5,
            )
        eixo.plot(xs, ys, scalex=False, scaley=False, solid_joinstyle="miter", **linha)
        no_meio((x0 + x1) / 2, (y0 + y1) / 2)
    elif a.tipo == "nivel":
        eixo.plot(eixo.get_xlim(), [y0, y0], scalex=False, scaley=False, **linha)
        rotulo = a.texto or texto_do_nivel(a, unidade_y, figura.separador_decimal)
        eixo.annotate(
            _seguro(rotulo), (x0, y0), xytext=(2.0, 2.0), textcoords="offset points", ha="left", va="bottom", **estilo
        )
    elif a.tipo == "marcador":
        cheio = a.preenchimento or cor
        eixo.plot(
            [x0],
            [y0],
            linestyle="none",
            marker=_MARCAS_DO_MARCADOR[a.forma],
            markersize=4.0 + (a.espessura or 2.0) * 1.2,
            color=cor,
            markerfacecolor=cheio,
            markeredgecolor=cor,
            alpha=a.opacidade,
            zorder=3,
            scalex=False,
            scaley=False,
        )
        if texto:
            eixo.annotate(
                texto, (x0, y0), xytext=(6.0, 0.0), textcoords="offset points", ha="left", va="center", **estilo
            )
    else:  # o desenho à mão livre
        pontos = np.asarray(a.pontos, dtype=float) * (fator_x, fator_y)
        redondo = {"solid_capstyle": "round", "solid_joinstyle": "round", "scalex": False, "scaley": False}
        if len(pontos) == 1:
            eixo.plot(
                pontos[:, 0],
                pontos[:, 1],
                marker="o",
                markersize=espessura,
                color=cor,
                alpha=a.opacidade,
                scalex=False,
                scaley=False,
            )
        elif a.pressoes:
            # A espessura pela pressão: os trechos em 6 grupos, cada grupo uma linha (com NaN entre os trechos).
            pressoes = np.asarray(a.pressoes, dtype=float)
            grupos = np.clip(np.round((0.25 + 1.5 * (pressoes[:-1] + pressoes[1:]) / 2) * 3), 0, 6).astype(int)
            for grupo in np.unique(grupos):
                i = np.flatnonzero(grupos == grupo)
                xs = np.column_stack([pontos[i, 0], pontos[i + 1, 0], np.full(len(i), np.nan)]).ravel()
                ys = np.column_stack([pontos[i, 1], pontos[i + 1, 1], np.full(len(i), np.nan)]).ravel()
                eixo.plot(xs, ys, color=cor, linewidth=max(0.3, espessura * grupo / 3), alpha=a.opacidade, **redondo)
        else:
            eixo.plot(pontos[:, 0], pontos[:, 1], **redondo, **linha)
