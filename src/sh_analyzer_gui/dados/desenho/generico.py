"""O desenhista genérico: as análises (as bandas, o espectrograma, os harmônicos, o histograma, a qualidade...) pelo gráfico que a vista mostra (dados/grafico_generico.py). Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, TypeGuard

import numpy as np

from ..figura import Figura, cor_da_paleta
from ..grafico_generico import Barras, BarrasDeErro, Imagem, Linha, Preenchimento, Regiao, Reta, Texto
from .base import _Plano
from .eixos import _extremos
from .estilo import _numeros, _numeros_do_log, _NumerosDoIdioma, _prefixo, _rc_da_linha, _rotulo, _seguro
from .legendas import _legenda

if TYPE_CHECKING:
    from ..figura import Painel
    from ..grafico_generico import EixoGenerico


def _desenhar_o_generico(eixos: list, plano: _Plano, figura: Figura) -> None:
    """O gráfico de uma vista de análise (``grafico_generico``) com o estilo da figura: as unidades com o prefixo
    (o fixo do painel, num eixo só), a paleta nas linhas, os nomes e os limites do painel, os números do idioma."""
    g = plano.generico
    assert g is not None  # o plano "generico" tem um
    linhas_da_paleta = [a for e in g.eixos for a in e.artistas if isinstance(a, Linha)]
    n = len(linhas_da_paleta) if figura.estilo.paleta else 0
    cores = ((id(a), cor_da_paleta(figura.estilo.paleta, k, n)) for k, a in enumerate(linhas_da_paleta[:n]))
    paleta = {a: cor for a, cor in cores if cor is not None}
    largura = _rc_da_linha()
    um = len(g.eixos) == 1
    for k, (eixo, e) in enumerate(zip(eixos, g.eixos, strict=True)):
        _desenhar_um_eixo(eixo, e, plano.painel, figura, paleta, largura, um=um, ultimo=k == len(g.eixos) - 1)


def _desenhar_um_eixo(
    eixo, e: EixoGenerico, painel: Painel, figura: Figura, paleta: dict, largura: float, *, um: bool, ultimo: bool
) -> None:
    from matplotlib.ticker import NullFormatter  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    separador = figura.separador_decimal
    lx = (painel.limites_x if um else None) or e.limites_x or _extremos(e, "x")
    ly = (painel.limites_y if um else None) or e.limites_y or _extremos(e, "y")
    fx, px = _o_prefixo(e.log_x, e.unidade_x, lx, painel.prefixo_x)
    fy, py = _o_prefixo(e.log_y, e.unidade_y, ly, painel.prefixo_y if um else None)
    na_tela = _NaTela(eixo, fx, fy, largura, paleta, separador)
    for a in e.artistas:
        na_tela.por(a)
    if e.log_x:
        eixo.set_xscale("log")
    if e.log_y or (um and painel.escala_y == "log"):
        eixo.set_yscale("log")
    if _limites_que_valem(lx, e.log_x):
        eixo.set_xlim(lx[0] * fx, lx[1] * fx)
    if _limites_que_valem(ly, e.log_y):
        eixo.set_ylim(ly[0] * fy, ly[1] * fy)
    _numeros(eixo, separador, painel.numeros_y)
    for do_eixo, em_log in ((eixo.xaxis, e.log_x), (eixo.yaxis, e.log_y)):
        if em_log:
            do_eixo.set_major_formatter(_numeros_do_log(separador))
            do_eixo.set_minor_formatter(NullFormatter())
    if ultimo:
        eixo.set_xlabel(_rotulo(_seguro(e.nome_x), painel.nome_x, f"{px}{e.unidade_x}" if e.unidade_x else ""))
    else:
        eixo.set_xlabel("")
        eixo.tick_params(labelbottom=False)
    unidade_y = f"{py}{e.unidade_y}" if e.unidade_y else ""
    eixo.set_ylabel(_rotulo(_seguro(e.nome_y), painel.nome_y if um else None, unidade_y))
    _legenda(eixo, painel, na_tela.com_nome)


def _o_prefixo(em_log: bool, unidade: str, limites: Sequence[float] | None, fixo: int | None) -> tuple[float, str]:
    """O fator e o prefixo de um eixo (nenhum no logarítmico, que mostra as potências)."""
    return (1.0, "") if em_log else _prefixo(unidade, max(map(abs, limites)) if limites else 1.0, fixo)


def _limites_que_valem(limites: Sequence[float] | None, em_log: bool) -> TypeGuard[Sequence[float]]:
    return limites is not None and limites[0] < limites[1] and not (em_log and limites[0] <= 0)


class _NaTela:
    """Cada artista do gráfico genérico num eixo do Matplotlib, com os fatores das unidades. ``com_nome``: as linhas
    que vão para a legenda."""

    def __init__(self, eixo, fx: float, fy: float, largura: float, paleta: dict, separador: str):
        self.eixo, self.fx, self.fy, self.largura = eixo, fx, fy, largura
        self.paleta, self.separador = paleta, separador
        self.com_nome: list = []

    def por(self, a) -> None:
        _COMO_DESENHAR[type(a)](self, a)

    def _linha(self, a: Linha) -> None:
        x, y = _ralear(np.asarray(a.x, dtype=float), np.asarray(a.y, dtype=float))
        x, y = x * self.fx, y * self.fy
        cor, tracejado = a.cor, a.tracejado
        if id(a) in self.paleta:
            cor, outro = self.paleta[id(a)]
            tracejado = outro or tracejado if tracejado else tracejado
        estilo = {
            "color": cor,
            "linestyle": tracejado or "none",
            "linewidth": self.largura * (1.6 if a.grossa else 1),
            "label": _seguro(a.nome) if a.nome else "_sem_nome",
        }
        if a.marcador:
            estilo.update(
                marker=a.marcador,
                markersize=min(8.0, max(2.0, 0.6 * (a.tamanho_do_marcador or 5))),
                markerfacecolor=a.cor_do_marcador or cor,
                markeredgewidth=0,
            )
        (linha,) = self.eixo.plot(x, y, **estilo)
        if a.nome:
            self.com_nome.append(linha)
        if a.preencher_ate is not None:
            cor_de_dentro = a.cor_do_preenchimento or cor
            base = a.preencher_ate * self.fy
            self.eixo.fill_between(x, y, base, color=cor_de_dentro, alpha=a.alfa_do_preenchimento, linewidth=0)

    def _barras(self, a: Barras) -> None:
        comum = {
            "align": "edge",
            "color": list(a.cores) if len(a.cores) > 1 else next(iter(a.cores)),
            "linewidth": 0,
            "label": _seguro(a.nome) if a.nome else "_sem_nome",
        }
        fx, fy = self.fx, self.fy
        if a.horizontais:
            self.eixo.barh(a.x0 * fy, a.altura * fx, height=a.largura * fy, left=a.base * fx, **comum)
        else:
            self.eixo.bar(a.x0 * fx, a.altura * fy, width=a.largura * fx, bottom=a.base * fy, **comum)

    def _imagem(self, a: Imagem) -> None:
        from matplotlib.colors import ListedColormap

        mapa = ListedColormap(list(a.cores)) if a.cores else "viridis"
        vmin, vmax = a.niveis if a.niveis is not None else (None, None)
        (x0, x1), (y0, y1) = a.bordas_x, a.bordas_y
        if a.log_x:
            ny, nx = a.valores.shape
            bordas = 10.0 ** np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1) * self.fy
            imagem = self.eixo.pcolormesh(
                *bordas, a.valores, cmap=mapa, vmin=vmin, vmax=vmax, shading="flat", rasterized=True
            )
        else:
            imagem = self.eixo.imshow(
                a.valores,
                extent=(x0 * self.fx, x1 * self.fx, y0 * self.fy, y1 * self.fy),
                origin="lower",
                aspect="auto",
                cmap=mapa,
                vmin=vmin,
                vmax=vmax,
                interpolation="nearest",
            )
        if a.rotulo_da_barra is not None:
            barra = self.eixo.figure.colorbar(imagem, ax=self.eixo, pad=0.02, fraction=0.05)
            barra.set_label(_seguro(a.rotulo_da_barra))
            barra.ax.yaxis.set_major_formatter(_NumerosDoIdioma(self.separador))

    def _reta(self, a: Reta) -> None:
        estilo = {"color": a.cor, "linestyle": a.tracejado, "linewidth": self.largura}
        if a.vertical:
            self.eixo.axvline(a.valor * self.fx, **estilo)
        else:
            self.eixo.axhline(a.valor * self.fy, **estilo)

    def _regiao(self, a: Regiao) -> None:
        self.eixo.axvspan(a.x0 * self.fx, a.x1 * self.fx, color=a.cor, alpha=a.alfa, linewidth=0)

    def _texto(self, a: Texto) -> None:
        self.eixo.text(a.x * self.fx, a.y * self.fy, _seguro(a.texto), color=a.cor)

    def _preenchimento(self, a: Preenchimento) -> None:
        x, baixo, alto = (np.asarray(v) for v in (a.x, a.y_baixo, a.y_alto))
        self.eixo.fill_between(x * self.fx, baixo * self.fy, alto * self.fy, color=a.cor, alpha=a.alfa, linewidth=0)

    def _barras_de_erro(self, a: BarrasDeErro) -> None:
        desenhar_barras_de_erro(self.eixo, a, self.fx, self.fy, self.largura)


_COMO_DESENHAR: dict[type, Callable[[_NaTela, Any], None]] = {
    Linha: _NaTela._linha,
    Barras: _NaTela._barras,
    Imagem: _NaTela._imagem,
    Reta: _NaTela._reta,
    Regiao: _NaTela._regiao,
    Texto: _NaTela._texto,
    Preenchimento: _NaTela._preenchimento,
    BarrasDeErro: _NaTela._barras_de_erro,
}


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
