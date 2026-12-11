"""O gráfico que uma vista de análise mostra, lido do PyQtGraph dela (``dados/grafico_generico.py``): os eixos à
vista, de cima para baixo, e em cada um as curvas, os pontos, as barras, as imagens (com a barra de cores), as
linhas infinitas, as regiões, os textos e os preenchimentos, com os nomes e as unidades dos eixos e os limites que a
vista mostra.

* **Os eixos** são os ``PlotItem`` visíveis dentro da vista (num ``PlotWidget`` ou num ``GraphicsLayoutWidget``),
  pela posição na tela. A visibilidade é a relativa à vista (``isVisibleTo``): com a Análise escondida (a área Figuras
  à frente), a vista ainda diz o que mostraria.
* **O log:** o PyQtGraph guarda os dados lineares e desenha o log10 (``setLogMode``); a imagem fica no log10 da
  vista (as bordas dela vão em log, e o desenho as leva de volta).
* **As cores** do tema da tela viram as do tema claro (o traço 3 do escuro é o traço 3 do claro; o texto, o texto):
  a página é branca. As outras ficam.
"""

from __future__ import annotations

from typing import Any, cast

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from ...dados.grafico_generico import (
    Barras,
    BarrasDeErro,
    EixoGenerico,
    GraficoGenerico,
    Imagem,
    Linha,
    Preenchimento,
    Regiao,
    Reta,
    Texto,
)
from ...tema.aplicar import aparencia
from ...tema.tokens import CLARO, Tema

TRACEJADOS = {
    Qt.PenStyle.SolidLine: "-",
    Qt.PenStyle.DashLine: "--",
    Qt.PenStyle.DotLine: ":",
    Qt.PenStyle.DashDotLine: "-.",
    Qt.PenStyle.DashDotDotLine: "-.",
    Qt.PenStyle.CustomDashLine: "--",
    Qt.PenStyle.NoPen: "",
}
SIMBOLOS = {
    "o": "o",
    "s": "s",
    "t": "v",
    "t1": "^",
    "t2": ">",
    "t3": "<",
    "d": "D",
    "+": "+",
    "x": "x",
    "star": "*",
    "p": "p",
    "h": "h",
}


def _para_o_claro(tema: Tema) -> dict[str, str]:
    """A cor de cada papel do tema da tela -> a do tema claro (a página da figura é branca)."""
    if tema.nome == CLARO.nome:
        return {}
    mapa: dict[str, str] = {}
    for nome, valor in vars(tema).items():
        claro = getattr(CLARO, nome, None)
        if isinstance(valor, str) and isinstance(claro, str) and valor.startswith("#"):
            mapa.setdefault(valor.lower(), claro.lower())
        elif isinstance(valor, tuple) and isinstance(claro, tuple):
            for a, b in zip(valor, claro, strict=False):
                if isinstance(a, str) and a.startswith("#"):
                    mapa.setdefault(a.lower(), b.lower())
    return mapa


class _Cores:
    def __init__(self):
        self.mapa = _para_o_claro(aparencia().tema)

    def __call__(self, cor) -> str:
        if cor is None:
            return "#000000"
        q = cor if isinstance(cor, QColor) else pg.mkColor(cor)
        texto = q.name().lower()
        return self.mapa.get(texto, texto)

    def da_caneta(self, caneta) -> tuple[str, str]:
        """A cor e o tracejado de uma caneta do PyQtGraph (``None``: sem linha)."""
        if caneta is None:
            return "#000000", ""
        q = pg.mkPen(caneta)
        return self(q.color()), TRACEJADOS.get(q.style(), "-")

    def do_pincel(self, pincel) -> tuple[str, float]:
        if pincel is None:
            return "#000000", 1.0
        q = pg.mkBrush(pincel).color()
        return self(q), q.alphaF()


def _plots(widget: QWidget) -> list[pg.PlotItem]:
    """Os eixos à vista dentro de ``widget``, de cima para baixo (e da esquerda para a direita)."""
    achados: list[tuple[int, int, pg.PlotItem]] = []
    for w in widget.findChildren(pg.PlotWidget):
        if w.isVisibleTo(widget):
            canto = w.mapTo(widget, QPoint(0, 0))
            achados.append((canto.y(), canto.x(), cast(pg.PlotItem, w.getPlotItem())))
    for g in widget.findChildren(pg.GraphicsLayoutWidget):
        if not g.isVisibleTo(widget):
            continue
        for item in g.ci.items:
            if isinstance(item, pg.PlotItem) and item.isVisible():
                no_widget = g.mapFromScene(item.scenePos())
                canto = g.mapTo(widget, no_widget)
                achados.append((canto.y(), canto.x(), item))
    achados.sort(key=lambda t: (t[0], t[1]))
    return [p for _y, _x, p in achados]


def _rotulo(eixo: pg.AxisItem) -> tuple[str, str]:
    """O nome e a unidade (sem prefixo) do eixo como a vista os escreve."""
    texto = (eixo.labelText or "").strip()
    unidade = (eixo.labelUnits or "").strip()
    return texto, unidade


def _dados(item) -> tuple[np.ndarray | None, np.ndarray | None]:
    try:
        x, y = item.getOriginalDataset()
    except AttributeError:
        x, y = item.getData()
    if x is None or y is None:
        return None, None
    return np.asarray(x, dtype=float), np.asarray(y, dtype=float)


def _linha(item: pg.PlotDataItem, cores: _Cores) -> list:
    x, y = _dados(item)
    if x is None or y is None or not len(x):
        return []
    o = item.opts
    cor, tracejado = cores.da_caneta(o.get("pen"))
    if o.get("stepMode") in ("center", True) and len(x) == len(y) + 1:
        # O histograma (as bordas e as alturas): as barras, na cor do preenchimento (ou da linha).
        fundo = cores.do_pincel(o.get("fillBrush"))[0] if o.get("fillBrush") is not None else cor
        base = float(o.get("fillLevel") or 0.0)
        return [Barras(x[:-1], np.diff(x), np.full(len(y), base), y - base, (fundo,), item.name() or "")]
    simbolo = o.get("symbol")
    marcador = SIMBOLOS.get(simbolo, "o") if isinstance(simbolo, str) and simbolo else ""
    cor_do_marcador = cores.do_pincel(o.get("symbolBrush"))[0] if marcador else ""
    largura = pg.mkPen(o.get("pen")).widthF() if o.get("pen") is not None else 1.0
    preencher = o.get("fillLevel")
    cor_fundo, alfa = cores.do_pincel(o.get("fillBrush")) if preencher is not None else ("", 0.3)
    return [
        Linha(
            x,
            y,
            cor,
            tracejado,
            largura >= 2.0,
            item.name() or "",
            marcador,
            cor_do_marcador,
            float(o.get("symbolSize") or 0.0),
            float(preencher) if preencher is not None else None,
            cor_fundo,
            alfa,
        )
    ]


def _pontos(item: pg.ScatterPlotItem, cores: _Cores) -> list:
    x, y = item.getData()
    if x is None or not len(x):
        return []
    o = item.opts
    cor, _alfa = cores.do_pincel(o.get("brush"))
    simbolo = o.get("symbol")
    marcador = SIMBOLOS.get(simbolo, "o") if isinstance(simbolo, str) else "o"
    return [
        Linha(
            np.asarray(x, dtype=float),
            np.asarray(y, dtype=float),
            cor,
            "",
            False,
            item.name() or "",
            marcador,
            cor,
            float(o.get("size") or 6.0),
        )
    ]


def _barras_de_erro(item: pg.ErrorBarItem, log_x: bool, log_y: bool, cores: _Cores) -> list:
    """As barras verticais do ``ErrorBarItem`` (o ``height`` ou o ``top`` e o ``bottom``), nas unidades dos dados."""
    o = item.opts
    if o.get("x") is None or o.get("y") is None:
        return []
    x, y = np.asarray(o["x"], dtype=float), np.asarray(o["y"], dtype=float)
    if o.get("height") is not None:
        abaixo = acima = np.broadcast_to(np.asarray(o["height"], dtype=float) / 2, y.shape)
    elif o.get("top") is not None or o.get("bottom") is not None:
        acima = np.broadcast_to(np.asarray(o.get("top") if o.get("top") is not None else 0.0, dtype=float), y.shape)
        abaixo = np.broadcast_to(
            np.asarray(o.get("bottom") if o.get("bottom") is not None else 0.0, dtype=float), y.shape
        )
    else:
        return []
    if log_y:  # as pontas no log10: de volta aos valores
        y, abaixo, acima = 10.0**y, 10.0**y - 10.0 ** (y - abaixo), 10.0 ** (y + acima) - 10.0**y
    cor, _tracejado = cores.da_caneta(o.get("pen"))
    return [
        BarrasDeErro(10.0**x if log_x else x, y, np.asarray(abaixo, dtype=float), np.asarray(acima, dtype=float), cor)
    ]


def _barras(item: pg.BarGraphItem, cores: _Cores) -> list:
    o = item.opts

    def vetor(nome):
        v = o.get(nome)
        return None if v is None else np.asarray(v, dtype=float)

    x, x0, x1, largura = vetor("x"), vetor("x0"), vetor("x1"), vetor("width")
    y0, y1, altura, y = vetor("y0"), vetor("y1"), vetor("height"), vetor("y")
    if x0 is None:
        if x is None or largura is None:
            return []
        x0 = x - largura / 2
    if largura is None:
        largura = (x1 - x0) if x1 is not None else np.zeros_like(x0)
    if y0 is None:
        y0 = (y - altura / 2) if y is not None and altura is not None else np.zeros_like(x0)
    if altura is None:
        altura = (y1 - y0) if y1 is not None else np.zeros_like(x0)
    n = max(np.size(x0), np.size(altura))
    x0, largura, y0, altura = (np.broadcast_to(v, (n,)).astype(float) for v in (x0, largura, y0, altura))
    pinceis: Any = o.get("brushes")
    if pinceis is not None and len(pinceis) == n:
        lista = tuple(cores.do_pincel(b)[0] for b in pinceis)
    else:
        lista = (cores.do_pincel(o.get("brush"))[0],)
    return [Barras(x0, largura, y0, altura, lista, (item.name() if hasattr(item, "name") else None) or "")]


def _barra_de_cores(item: pg.ImageItem, plot: pg.PlotItem) -> pg.ColorBarItem | None:
    cena = plot.scene()
    if cena is None:
        return None
    for outro in cena.items():
        if isinstance(outro, pg.ColorBarItem):
            imagens = [ref() for ref in getattr(outro, "img_list", [])]
            if item in imagens:
                return outro
    return None


def _imagem(item: pg.ImageItem, plot: pg.PlotItem, log_x: bool, cores: _Cores) -> list:
    valores = item.image
    if valores is None or np.ndim(valores) != 2 or not np.size(valores):
        return []
    valores = np.asarray(valores, dtype=float)
    if item.axisOrder == "col-major":
        valores = valores.T  # [x, y] -> [y, x]
    caixa = plot.getViewBox().mapFromItemToView(item, item.boundingRect()).boundingRect()
    bordas_x, bordas_y = (caixa.left(), caixa.right()), (caixa.top(), caixa.bottom())
    if bordas_y[0] > bordas_y[1]:
        bordas_y = bordas_y[::-1]
    barra = _barra_de_cores(item, plot)
    mapa = barra.colorMap() if barra is not None else item.getColorMap() if hasattr(item, "getColorMap") else None
    tabela: tuple[str, ...] = ()
    if mapa is not None:
        amostras: Any = mapa.getLookupTable(nPts=64, alpha=False)  # os bytes RGB (sem o modo QColor)
        tabela = tuple(cores(QColor(*c)) for c in amostras)
    elif isinstance(item.lut, np.ndarray) and item.lut.ndim == 2:
        passo = max(1, len(item.lut) // 64)
        tabela = tuple("#{:02x}{:02x}{:02x}".format(*map(int, c[:3])) for c in item.lut[::passo])
    niveis = item.getLevels()
    niveis = (float(niveis[0]), float(niveis[1])) if niveis is not None and np.ndim(niveis) == 1 else None
    rotulo = None
    if barra is not None:
        texto, unidade = _rotulo(barra.axis)
        rotulo = f"{texto} ({unidade})" if unidade else texto
    return [Imagem(valores, bordas_x, bordas_y, tabela, niveis, rotulo, log_x)]


def _eixo(plot: pg.PlotItem, cores: _Cores) -> EixoGenerico:
    eixo_x, eixo_y = plot.getAxis("bottom"), plot.getAxis("left")
    log_x, log_y = bool(eixo_x.logMode), bool(eixo_y.logMode)
    artistas: list = []
    for item in plot.items:
        if not item.isVisible() or getattr(item, "so_na_tela", False):  # os valores sob o mouse, a grade
            continue
        if isinstance(item, pg.ErrorBarItem):
            artistas += _barras_de_erro(item, log_x, log_y, cores)
        elif isinstance(item, pg.PlotDataItem):
            artistas += _linha(item, cores)
        elif isinstance(item, pg.ScatterPlotItem):
            artistas += _pontos(item, cores)
        elif isinstance(item, pg.BarGraphItem):
            artistas += _barras(item, cores)
        elif isinstance(item, pg.ImageItem):
            artistas += _imagem(item, plot, log_x, cores)
        elif isinstance(item, pg.InfiniteLine):
            valor: Any = item.value()
            vertical = abs(item.angle % 180 - 90) < 1
            if not np.isscalar(valor):  # uma reta inclinada: os dois números
                valor = valor[0] if vertical else valor[1]
            valor = float(cast(Any, valor))
            if vertical and log_x or not vertical and log_y:
                valor = 10.0**valor
            cor, tracejado = cores.da_caneta(item.pen)
            artistas.append(Reta(valor, vertical, cor, tracejado or "--"))
        elif isinstance(item, pg.LinearRegionItem):
            x0, x1 = (float(v) for v in cast(Any, item.getRegion()))
            if log_x:
                x0, x1 = 10.0**x0, 10.0**x1
            cor, alfa = cores.do_pincel(item.brush)
            artistas.append(Regiao(float(x0), float(x1), cor, max(0.08, min(alfa, 0.4))))
        elif isinstance(item, pg.TextItem):
            texto = item.textItem.toPlainText().strip()
            if texto:
                p = item.pos()
                x, y = p.x(), p.y()
                artistas.append(Texto(10.0**x if log_x else x, 10.0**y if log_y else y, texto, cores(item.color)))
        elif isinstance(item, pg.FillBetweenItem):
            curvas = [c for c in (getattr(item, "curves", None) or ()) if c is not None]
            if len(curvas) == 2:
                (xa, ya), (_xb, yb) = (_dados(c) for c in curvas)
                if xa is not None and ya is not None and yb is not None and len(xa) == len(yb):
                    cor, alfa = cores.do_pincel(getattr(item, "opts", {}).get("brush"))
                    artistas.append(Preenchimento(xa, ya, yb, cor, max(0.1, min(alfa, 0.5))))
    (vx0, vx1), (vy0, vy1) = plot.getViewBox().viewRange()
    limites_x = (10.0**vx0, 10.0**vx1) if log_x else (vx0, vx1)
    limites_y = (10.0**vy0, 10.0**vy1) if log_y else (vy0, vy1)
    nome_x, unidade_x = _rotulo(eixo_x)
    nome_y, unidade_y = _rotulo(eixo_y)
    return EixoGenerico(tuple(artistas), nome_x, unidade_x, nome_y, unidade_y, limites_x, limites_y, log_x, log_y)


def grafico_da_vista(widget: QWidget | None) -> GraficoGenerico | None:
    """O gráfico que a vista (o widget dela na Análise) mostra; ``None`` sem nenhum eixo com dados."""
    if widget is None:
        return None
    cores = _Cores()
    eixos = tuple(e for e in (_eixo(p, cores) for p in _plots(widget)) if e.artistas)
    grafico = GraficoGenerico(eixos)
    return None if grafico.vazio else grafico
