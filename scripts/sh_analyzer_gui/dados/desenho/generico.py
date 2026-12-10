"""O desenhista genérico: as análises (as bandas, o espectrograma, os harmônicos, o histograma, a qualidade...) pelo gráfico que a vista mostra (dados/grafico_generico.py). Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ..figura import Figura, cor_da_paleta
from .base import _Plano
from .eixos import _extremos
from .estilo import _numeros, _numeros_do_log, _NumerosDoIdioma, _prefixo, _rc_da_linha, _rotulo, _seguro
from .legendas import _legenda

if TYPE_CHECKING:
    pass


def _desenhar_o_generico(eixos: list, plano: _Plano, figura: Figura) -> None:
    """O gráfico de uma vista de análise (``grafico_generico``) com o estilo da figura: as unidades com o prefixo
    (o fixo do painel, num eixo só), a paleta nas linhas, os nomes e os limites do painel, os números do idioma."""
    from matplotlib.colors import ListedColormap
    from matplotlib.ticker import NullFormatter  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    from ..grafico_generico import Barras, BarrasDeErro, Imagem, Linha, Preenchimento, Regiao, Reta, Texto

    painel, separador, g = plano.painel, figura.separador_decimal, plano.generico
    um = len(g.eixos) == 1
    linhas_da_paleta = [a for e in g.eixos for a in e.artistas if isinstance(a, Linha)]
    paleta = (
        {id(a): cor_da_paleta(figura.estilo.paleta, k, len(linhas_da_paleta)) for k, a in enumerate(linhas_da_paleta)}
        if figura.estilo.paleta
        else {}
    )
    largura = _rc_da_linha()
    for k, (eixo, e) in enumerate(zip(eixos, g.eixos, strict=True)):
        ultimo = k == len(g.eixos) - 1
        lx = (painel.limites_x if um else None) or e.limites_x or _extremos(e, "x")
        ly = (painel.limites_y if um else None) or e.limites_y or _extremos(e, "y")
        fx, px = (1.0, "") if e.log_x else _prefixo(e.unidade_x, max(map(abs, lx)) if lx else 1.0, painel.prefixo_x)
        fy, py = (
            (1.0, "")
            if e.log_y
            else _prefixo(e.unidade_y, max(map(abs, ly)) if ly else 1.0, painel.prefixo_y if um else None)
        )
        linhas = []
        for a in e.artistas:
            if isinstance(a, Linha):
                x, y = _ralear(np.asarray(a.x, dtype=float), np.asarray(a.y, dtype=float))
                cor, tracejado = a.cor, a.tracejado
                if id(a) in paleta:
                    cor, outro = paleta[id(a)]
                    tracejado = outro or tracejado if tracejado else tracejado
                estilo = {
                    "color": cor,
                    "linestyle": tracejado or "none",
                    "linewidth": largura * (1.6 if a.grossa else 1),
                    "label": _seguro(a.nome) if a.nome else "_sem_nome",
                }
                if a.marcador:
                    estilo.update(
                        marker=a.marcador,
                        markersize=min(8.0, max(2.0, 0.6 * (a.tamanho_do_marcador or 5))),
                        markerfacecolor=a.cor_do_marcador or cor,
                        markeredgewidth=0,
                    )
                (linha,) = eixo.plot(x * fx, y * fy, **estilo)
                if a.nome:
                    linhas.append(linha)
                if a.preencher_ate is not None:
                    eixo.fill_between(
                        x * fx,
                        y * fy,
                        a.preencher_ate * fy,
                        color=a.cor_do_preenchimento or cor,
                        alpha=a.alfa_do_preenchimento,
                        linewidth=0,
                    )
            elif isinstance(a, Barras):
                cores = list(a.cores) if len(a.cores) > 1 else a.cores[0]
                if a.horizontais:
                    eixo.barh(
                        a.x0 * fy,
                        a.altura * fx,
                        height=a.largura * fy,
                        left=a.base * fx,
                        align="edge",
                        color=cores,
                        linewidth=0,
                        label=_seguro(a.nome) if a.nome else "_sem_nome",
                    )
                else:
                    eixo.bar(
                        a.x0 * fx,
                        a.altura * fy,
                        width=a.largura * fx,
                        bottom=a.base * fy,
                        align="edge",
                        color=cores,
                        linewidth=0,
                        label=_seguro(a.nome) if a.nome else "_sem_nome",
                    )
            elif isinstance(a, Imagem):
                mapa = ListedColormap(list(a.cores)) if a.cores else "viridis"
                vmin, vmax = a.niveis if a.niveis is not None else (None, None)
                ny, nx = a.valores.shape
                if a.log_x:
                    bx = 10.0 ** np.linspace(a.bordas_x[0], a.bordas_x[1], nx + 1)
                    by = np.linspace(a.bordas_y[0], a.bordas_y[1], ny + 1) * fy
                    imagem = eixo.pcolormesh(
                        bx, by, a.valores, cmap=mapa, vmin=vmin, vmax=vmax, shading="flat", rasterized=True
                    )
                else:
                    imagem = eixo.imshow(
                        a.valores,
                        extent=(a.bordas_x[0] * fx, a.bordas_x[1] * fx, a.bordas_y[0] * fy, a.bordas_y[1] * fy),
                        origin="lower",
                        aspect="auto",
                        cmap=mapa,
                        vmin=vmin,
                        vmax=vmax,
                        interpolation="nearest",
                    )
                if a.rotulo_da_barra is not None:
                    barra = eixo.figure.colorbar(imagem, ax=eixo, pad=0.02, fraction=0.05)
                    barra.set_label(_seguro(a.rotulo_da_barra))
                    barra.ax.yaxis.set_major_formatter(_NumerosDoIdioma(separador))
            elif isinstance(a, Reta):
                (
                    eixo.axvline(a.valor * fx, color=a.cor, linestyle=a.tracejado, linewidth=largura)
                    if a.vertical
                    else eixo.axhline(a.valor * fy, color=a.cor, linestyle=a.tracejado, linewidth=largura)
                )
            elif isinstance(a, Regiao):
                eixo.axvspan(a.x0 * fx, a.x1 * fx, color=a.cor, alpha=a.alfa, linewidth=0)
            elif isinstance(a, Texto):
                eixo.text(a.x * fx, a.y * fy, _seguro(a.texto), color=a.cor)
            elif isinstance(a, Preenchimento):
                eixo.fill_between(
                    np.asarray(a.x) * fx,
                    np.asarray(a.y_baixo) * fy,
                    np.asarray(a.y_alto) * fy,
                    color=a.cor,
                    alpha=a.alfa,
                    linewidth=0,
                )
            elif isinstance(a, BarrasDeErro):
                desenhar_barras_de_erro(eixo, a, fx, fy, largura)
        if e.log_x:
            eixo.set_xscale("log")
        if e.log_y or (um and painel.escala_y == "log"):
            eixo.set_yscale("log")
        if lx is not None and lx[0] < lx[1] and not (e.log_x and lx[0] <= 0):
            eixo.set_xlim(lx[0] * fx, lx[1] * fx)
        if ly is not None and ly[0] < ly[1] and not (e.log_y and ly[0] <= 0):
            eixo.set_ylim(ly[0] * fy, ly[1] * fy)
        _numeros(eixo, separador, painel.numeros_y)
        if e.log_x:
            eixo.xaxis.set_major_formatter(_numeros_do_log(separador))
            eixo.xaxis.set_minor_formatter(NullFormatter())
        if e.log_y:
            eixo.yaxis.set_major_formatter(_numeros_do_log(separador))
            eixo.yaxis.set_minor_formatter(NullFormatter())
        nome_x = painel.nome_x if ultimo else None
        eixo.set_xlabel(
            _rotulo(_seguro(e.nome_x), nome_x, f"{px}{e.unidade_x}" if e.unidade_x else "") if ultimo else ""
        )
        if not ultimo:
            eixo.tick_params(labelbottom=False)
        eixo.set_ylabel(
            _rotulo(_seguro(e.nome_y), painel.nome_y if um else None, f"{py}{e.unidade_y}" if e.unidade_y else "")
        )
        _legenda(eixo, painel, linhas)


def desenhar_barras_de_erro(eixo, a, fx: float, fy: float, largura: float):
    """As barras de erro como uma linha só, com um NaN entre as barras (e não o ``errorbar`` do Matplotlib, uma
    coleção que o pacote reproduzível não descreve)."""
    x, y = np.asarray(a.x, dtype=float) * fx, np.asarray(a.y, dtype=float) * fy
    baixo, alto = y - np.asarray(a.abaixo, dtype=float) * fy, y + np.asarray(a.acima, dtype=float) * fy
    finitos = np.isfinite(x) & np.isfinite(baixo) & np.isfinite(alto)
    n = int(finitos.sum())
    if not n:
        return None
    xs = np.column_stack([x[finitos], x[finitos], np.full(n, np.nan)]).ravel()
    ys = np.column_stack([baixo[finitos], alto[finitos], np.full(n, np.nan)]).ravel()
    (linha,) = eixo.plot(xs, ys, color=a.cor, linestyle="-", linewidth=largura * 0.8, label="_barras_de_erro")
    return linha


def _ralear(x: np.ndarray, y: np.ndarray, maximo: int = 40_000) -> tuple[np.ndarray, np.ndarray]:
    """Uma curva longa demais para o vetorial, de passo em passo (a do gráfico genérico não passa pela redução M4)."""
    if len(x) <= maximo:
        return x, y
    passo = int(np.ceil(len(x) / maximo))
    return x[::passo], y[::passo]
