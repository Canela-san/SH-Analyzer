"""As anotações da vista na figura: as cotas, os níveis, as regiões e o inset. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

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
    """A anotação no eixo (:class:`_AnotacaoNoEixo`), com cada artista dela marcado pelo id: o mapa da página
    (``dados/mapa_da_pagina.py``) acha onde ela ficou."""
    antes = {id(artista) for artista in eixo.get_children()}
    _AnotacaoNoEixo(eixo, a, fator_x, fator_y, figura).desenhar(frequencia, unidade_y, rotulo)
    for artista in eixo.get_children():
        if id(artista) not in antes:
            artista._sh_anotacao = a.id


def _girar_a_marca(linha, giro: float) -> None:
    from matplotlib.markers import MarkerStyle

    linha._sh_giro_da_marca = giro  # o pacote e o PGFPlots leem daqui
    linha.set_marker(MarkerStyle(linha.get_marker()).rotated(deg=giro))


def girar_as_formas(mpl) -> None:
    """O giro dos retângulos e das elipses, com o leiaute já pronto: o ângulo é o do papel, e ele depende do tamanho que o
    eixo ficou. Os pontos giram em volta do centro da forma e voltam às unidades do eixo."""
    for eixo in mpl.axes:
        for artista in (*eixo.lines, *eixo.patches):
            giro = getattr(artista, "_sh_giro", 0.0)
            if not giro:
                continue
            artista._sh_giro = 0.0
            e_linha = hasattr(artista, "get_xdata")
            pontos = np.column_stack(artista.get_data()) if e_linha else artista.get_xy()
            tela = eixo.transData.transform(pontos)
            centro = (tela.min(axis=0) + tela.max(axis=0)) / 2
            c, s = np.cos(np.radians(giro)), np.sin(np.radians(giro))
            girados = eixo.transData.inverted().transform((tela - centro) @ np.array([[c, s], [-s, c]]) + centro)
            if e_linha:
                artista.set_data(girados.T)
            else:
                artista.set_xy(girados)


class _AnotacaoNoEixo:
    """Uma anotação no eixo (as coordenadas dela nas unidades do eixo: o prefixo de cada um), com o estilo dela: a
    cor (vazia: o preto das anotações), a espessura (0: a da figura), o traço, a opacidade, o preenchimento e a
    fonte. Só com o que o pacote reproduzível descreve (``dados/pacote.py``): os ``annotate``, as linhas (com NaN
    entre os trechos), as regiões e os polígonos cheios. :meth:`desenhar` chama o método do tipo dela."""

    def __init__(self, eixo, a: Anotacao, fator_x: float, fator_y: float, figura: Figura):
        from matplotlib.colors import to_rgba  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

        self.eixo, self.a, self.figura = eixo, a, figura
        self.fator_x, self.fator_y = fator_x, fator_y
        self.x0, self.y0 = a.x0 * fator_x, a.y0 * fator_y
        self.texto = _seguro(a.texto)
        self.cor = a.cor or COR_DAS_ANOTACOES
        self.espessura = a.espessura * PT_POR_PX if a.espessura else figura.estilo.eixo_pt * 1.6
        self.estilo: dict[str, Any] = {
            "color": self.cor,
            "fontsize": a.fonte or figura.estilo.texto_pt,
            "alpha": a.opacidade,
            "fontweight": "bold" if a.negrito else "normal",
            "fontstyle": "italic" if a.italico else "normal",
        }
        if a.giro:
            self.estilo |= {"rotation": a.giro, "rotation_mode": "anchor"}
        if a.caixa:
            # A transparência na cor do fundo (não no quadro inteiro): é como o pacote reproduzível a guarda.
            self.estilo["bbox"] = {
                "boxstyle": "round,pad=0.25",
                "edgecolor": self.cor,
                "linewidth": 0.6,
                "facecolor": to_rgba(a.preenchimento or "#ffffff", a.opacidade_do_fundo if a.preenchimento else 0.9),
            }
        comum = {"color": self.cor, "linewidth": self.espessura, "alpha": a.opacidade}
        self.linha: dict[str, Any] = {**comum, "linestyle": _ESTILOS_DO_TRACO[a.traco]}
        self.ponta: dict[str, Any] = {**comum, "shrinkA": 0.0, "shrinkB": 0.0}

    def desenhar(self, frequencia: bool, unidade_y: str, rotulo: str | None) -> None:
        tipo = self.a.tipo
        if tipo in ("cota", "medida"):  # a medida: a cota com o valor do traço (``rotulo``)
            self._cota(frequencia, rotulo)
        elif tipo == "nivel":
            self._nivel(unidade_y)
        else:
            _COMO_ANOTAR[tipo](self)

    def _fim(self) -> tuple[float, float]:
        return self.a.fim_x * self.fator_x, self.a.fim_y * self.fator_y

    def _plot(self, x, y, **estilo) -> None:
        """Uma linha que não muda os limites do eixo."""
        self.eixo.plot(x, y, scalex=False, scaley=False, **estilo)

    def _ao_lado(self, texto: str, ponto: tuple[float, float], dx: float, dy: float, ha: str, va: str, **mais) -> None:
        """O texto a ``(dx, dy)`` pontos do lugar dele."""
        self.eixo.annotate(
            texto, ponto, xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, **mais, **self.estilo
        )

    def _no_meio(self, va: str = "center") -> None:
        if self.texto:
            x1, y1 = self._fim()
            meio = ((self.x0 + x1) / 2, (self.y0 + y1) / 2)
            self.eixo.annotate(self.texto, meio, ha="center", va=va, **self.estilo)

    def _so_o_texto(self) -> None:
        if self.texto:
            self.eixo.annotate(self.texto, (self.x0, self.y0), ha="left", va="bottom", **self.estilo)

    def _seta(self) -> None:
        a, ponto = self.a, (self.x0, self.y0)
        ponta = {
            "arrowstyle": _PONTAS_DA_SETA[a.ponta],
            "mutation_scale": 0.9 * self.figura.estilo.texto_pt,
            **self.ponta,
            "shrinkA": 2.0,
        }
        self.eixo.annotate(
            self.texto, ponto, xytext=self._fim(), ha="center", va="center", arrowprops=ponta, **self.estilo
        )
        if a.ponta == "circulo":
            # Acima do texto (3): o pacote refaz as linhas antes dos textos, e a ordem não pode depender disso.
            tamanho = 2.5 + self.espessura
            self._plot(
                [self.x0], [self.y0], marker="o", markersize=tamanho, color=self.cor, alpha=a.opacidade, zorder=3.05
            )

    def _linha(self) -> None:
        x1, y1 = self._fim()
        self._plot([self.x0, x1], [self.y0, y1], solid_capstyle="round", **self.linha)
        self._no_meio(va="bottom")

    def _regiao(self) -> None:
        a = self.a
        self.eixo.axvspan(
            self.x0,
            a.fim_x * self.fator_x,
            facecolor=a.preenchimento or a.cor or COR_DAS_REGIOES,
            alpha=a.opacidade_do_fundo * 0.9,
            edgecolor="none",
            linewidth=0.0,
            zorder=0.9,
        )
        if self.texto:
            no_alto = ("data", "axes fraction")
            self._ao_lado(self.texto, (self.x0, 1.0), 2.0, -2.0, "left", "top", xycoords=no_alto)

    def _cota(self, frequencia: bool, rotulo: str | None) -> None:
        a, x0, y0 = self.a, self.x0, self.y0
        x1 = a.fim_x * self.fator_x
        ponta = {"arrowstyle": "<|-|>", "mutation_scale": 0.7 * self.figura.estilo.texto_pt, **self.ponta}
        self.eixo.annotate("", (x0, y0), xytext=(x1, y0), arrowprops=ponta)
        if a.tipo == "cota" or rotulo is None:
            cota = a.com(tipo="cota", medida="", do_traco="") if a.tipo == "medida" else a
            separador = self.figura.separador_decimal
            rotulo = texto_da_cota(cota, frequencia=frequencia, separador=separador, matematica=True)
        self._ao_lado(_seguro(rotulo), ((x0 + x1) / 2, y0), 0.0, 2.0, "center", "bottom")

    def _forma(self) -> None:
        a, x0, y0 = self.a, self.x0, self.y0
        x1, y1 = self._fim()
        if a.tipo == "retangulo":
            xs, ys = np.array([x0, x1, x1, x0, x0]), np.array([y0, y0, y1, y1, y0])
        else:
            angulos = np.linspace(0.0, 2.0 * np.pi, 129)
            xs = (x0 + x1) / 2 + (x1 - x0) / 2 * np.cos(angulos)
            ys = (y0 + y1) / 2 + (y1 - y0) / 2 * np.sin(angulos)
        if a.preenchimento:
            alfa = a.opacidade_do_fundo * a.opacidade
            cheio = {"facecolor": a.preenchimento, "alpha": alfa, "edgecolor": "none", "linewidth": 0.0, "zorder": 1.5}
            for poligono in self.eixo.fill(xs, ys, **cheio):
                poligono._sh_giro = a.giro  # o girar_as_formas o usa, com o leiaute pronto
        self._plot(xs, ys, solid_joinstyle="miter", **self.linha)
        self.eixo.lines[-1]._sh_giro = a.giro
        self._no_meio()

    def _nivel(self, unidade_y: str) -> None:
        a = self.a
        self._plot(self.eixo.get_xlim(), [self.y0, self.y0], **self.linha)
        rotulo = a.texto or texto_do_nivel(a, unidade_y, self.figura.separador_decimal)
        self._ao_lado(_seguro(rotulo), (self.x0, self.y0), 2.0, 2.0, "left", "bottom")

    def _marcador(self) -> None:
        a = self.a
        self._plot(
            [self.x0],
            [self.y0],
            linestyle="none",
            marker=_MARCAS_DO_MARCADOR[a.forma],
            markersize=4.0 + (a.espessura or 2.0) * 1.2,
            color=self.cor,
            markerfacecolor=a.preenchimento or self.cor,
            markeredgecolor=self.cor,
            alpha=a.opacidade,
            zorder=3,
        )
        if a.giro:
            _girar_a_marca(self.eixo.lines[-1], a.giro)
        if self.texto:
            self._ao_lado(self.texto, (self.x0, self.y0), 6.0, 0.0, "left", "center")

    def _a_mao_livre(self) -> None:
        a = self.a
        pontos = np.asarray(a.pontos, dtype=float) * (self.fator_x, self.fator_y)
        xs, ys = pontos[:, 0], pontos[:, 1]
        redondo = {"solid_capstyle": "round", "solid_joinstyle": "round"}
        if len(pontos) == 1:
            self._plot(xs, ys, marker="o", markersize=self.espessura, color=self.cor, alpha=a.opacidade)
        elif not a.pressoes:
            self._plot(xs, ys, **redondo, **self.linha)
        else:
            # A espessura pela pressão: os trechos em 6 grupos, cada grupo uma linha (com NaN entre os trechos).
            pressoes = np.asarray(a.pressoes, dtype=float)
            grupos = np.clip(np.round((0.25 + 1.5 * (pressoes[:-1] + pressoes[1:]) / 2) * 3), 0, 6).astype(int)
            for grupo in np.unique(grupos):
                i = np.flatnonzero(grupos == grupo)
                vao = np.full(len(i), np.nan)
                do_grupo = (np.column_stack([v[i], v[i + 1], vao]).ravel() for v in (xs, ys))
                largura = max(0.3, self.espessura * grupo / 3)
                self._plot(*do_grupo, color=self.cor, linewidth=largura, alpha=a.opacidade, **redondo)


_COMO_ANOTAR: dict[str, Callable[[_AnotacaoNoEixo], None]] = {
    "texto": _AnotacaoNoEixo._so_o_texto,
    "seta": _AnotacaoNoEixo._seta,
    "linha": _AnotacaoNoEixo._linha,
    "regiao": _AnotacaoNoEixo._regiao,
    "retangulo": _AnotacaoNoEixo._forma,
    "elipse": _AnotacaoNoEixo._forma,
    "marcador": _AnotacaoNoEixo._marcador,
    "desenho": _AnotacaoNoEixo._a_mao_livre,
}
