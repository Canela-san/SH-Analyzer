"""O diagnóstico dos gráficos (docs/gui-plano-v1.1.md, A.3): para quando um gráfico mostra algo estranho na máquina do
usuário (o traço que some, o desenho que troca por onde o mouse passa) e não se sabe reproduzir.

* :func:`redesenhar` (**Ctrl+Shift+F5**, "Redesenhar os gráficos"): refaz o corte e a consulta de cada traço e
  repinta cada gráfico inteiro. Se ele conserta, o problema era de pintura velha (o retângulo de um item, a tela
  que não foi repintada); se não, é de estado ou de dados.
* :func:`registrar` (**Ctrl+Alt+Shift+G**, "Registrar o estado dos gráficos"): grava, na pasta do log do aplicativo,
  um arquivo com o estado de cada gráfico aberto (os itens de cada cena, os retângulos, a faixa de cada caixa, a
  identidade dos dados, o OpenGL, as versões) e as últimas mudanças de faixa de cada caixa (:func:`anotar_faixa`, um
  anel de 200, sempre ligado e barato). O guia diz para usar **antes** de fechar a vista, e mandar o arquivo.

Nada de amostras, de textos do projeto ou de caminhos além do log: só a geometria e os nomes dos traços.
"""

from __future__ import annotations

import math
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import pyqtgraph as pg
from PySide6.QtWidgets import QApplication, QWidget

MUDANCAS_GUARDADAS = 200
_faixas: deque[tuple[float, int, tuple[float, float], tuple[float, float]]] = deque(maxlen=MUDANCAS_GUARDADAS)
_ultima_de: dict[int, tuple] = {}


def anotar_faixa(caixa) -> None:
    """Guarda a faixa nova de uma caixa (chamado pelo ``TracoLOD`` a cada mudança da vista; uma caixa com vários
    traços entra uma vez só)."""
    try:
        (x0, x1), (y0, y1) = caixa.viewRange()
    except (AttributeError, RuntimeError):
        return
    chave, faixa = id(caixa), ((x0, x1), (y0, y1))
    if _ultima_de.get(chave) == faixa:
        return
    if len(_ultima_de) > 64:
        _ultima_de.clear()
    _ultima_de[chave] = faixa
    _faixas.append((time.monotonic(), chave & 0xFFFF, faixa[0], faixa[1]))


def _graficos(raiz: QWidget | None) -> list[pg.GraphicsView]:
    """Os gráficos visíveis em ``raiz`` (sem ela, em todas as janelas do aplicativo: as vistas soltas também)."""
    if isinstance(raiz, pg.GraphicsView):
        return [raiz]
    raizes = [raiz] if raiz is not None else [w for w in QApplication.topLevelWidgets() if w.isVisible()]
    return [g for r in raizes for g in r.findChildren(pg.GraphicsView) if g.isVisible()]


def redesenhar(raiz: QWidget | None = None) -> int:
    """Refaz o corte e a consulta de cada traço dos gráficos visíveis em ``raiz`` (sem ela, em todas as janelas) e os
    repinta inteiros. Devolve quantos gráficos foram repintados."""
    from .traco_lod import TracoLOD

    graficos = _graficos(raiz)
    for grafico in graficos:
        for item in grafico.scene().items():
            if isinstance(item, TracoLOD):
                item._cortar_na_vista()
                item.recalcular()
            elif isinstance(item, pg.GraphicsObject):
                item.update()
        grafico.viewport().update()
    return len(graficos)


def _numero(v: float) -> str:
    return f"{v:.9g}" if isinstance(v, float) and math.isfinite(v) else str(v)


def _retangulo(r) -> str:
    return "(" + ", ".join(_numero(float(v)) for v in (r.left(), r.top(), r.width(), r.height())) + ")"


def _item(item) -> str:
    from .traco_lod import TracoLOD

    partes = [
        type(item).__name__,
        "visível" if item.isVisible() else "escondido",
        f"z={_numero(item.zValue())}",
        f"retângulo={_retangulo(item.boundingRect())}",
        f"na cena={_retangulo(item.sceneBoundingRect())}",
    ]
    if isinstance(item, TracoLOD):
        piramide, _amostras, inicio = item.dados
        t = item.transform()
        partes += [
            f"nome={item.nome!r}",
            f"limites={tuple(_numero(v) for v in item._limites)}",
            f"corte={'—' if item._na_vista is None else _retangulo(item._na_vista)}",
            f"dados=#{id(piramide) & 0xFFFF:04x} n={piramide.n_amostras} início={inicio} "
            f"taxa={_numero(item._taxa)} t0={_numero(item._t0)}",
            f"escala própria=({_numero(t.m11())}, {_numero(t.dx())}, {_numero(t.m22())}, {_numero(t.dy())})",
            f"consultas={item.recalculos} pinturas={item.pinturas}",
        ]
    elif isinstance(item, (pg.PlotDataItem, pg.PlotCurveItem)):
        xs, _ys = item.getData()
        partes.append(f"pontos={0 if xs is None else len(xs)}")
    return " ".join(partes)


def estado(raiz: QWidget | None = None) -> str:
    """O texto com o estado dos gráficos visíveis em ``raiz`` (sem ela, em todas as janelas; ver o começo do
    arquivo)."""
    from PySide6 import __version__ as versao_do_pyside
    from PySide6.QtCore import qVersion

    from .opengl import opengl_ligado

    linhas = [
        f"SH-Analyzer: o estado dos gráficos em {datetime.now().isoformat(timespec='seconds')}",
        f"Qt {qVersion()} · PySide6 {versao_do_pyside} · PyQtGraph {pg.__version__} · "
        f"OpenGL {'ligado' if opengl_ligado() else 'desligado'}",
        "",
    ]
    for n, grafico in enumerate(_graficos(raiz)):
        cena = grafico.scene()
        linhas.append(
            f"gráfico {n}: {grafico.objectName() or type(grafico).__name__} "
            f"{grafico.width()}×{grafico.height()} viewport={type(grafico.viewport()).__name__} "
            f"repintura={grafico.viewportUpdateMode().name} índice={cena.itemIndexMethod().name}"
        )
        caixas = [i for i in cena.items() if isinstance(i, pg.ViewBox)]
        for caixa in caixas:
            (x0, x1), (y0, y1) = caixa.viewRange()
            linhas.append(
                f"  caixa #{id(caixa) & 0xFFFF:04x}: x=({_numero(x0)}, {_numero(x1)}) "
                f"y=({_numero(y0)}, {_numero(y1)}) {caixa.width():.0f}×{caixa.height():.0f}"
            )
            for item in caixa.addedItems:
                linhas.append("    " + _item(item))
        linhas.append("")
    linhas.append(f"as últimas {len(_faixas)} faixas (segundos atrás, caixa, x, y):")
    agora = time.monotonic()
    for quando, caixa, x, y in _faixas:
        linhas.append(
            f"  -{agora - quando:8.2f} s #{caixa:04x} x=({_numero(x[0])}, {_numero(x[1])}) "
            f"y=({_numero(y[0])}, {_numero(y[1])})"
        )
    return "\n".join(linhas) + "\n"


def registrar(raiz: QWidget | None = None, pasta: Path | None = None, quadros: str = "") -> Path | None:
    """Grava :func:`estado` num arquivo novo na pasta do log (ou em ``pasta``), com o resumo dos ``quadros`` medidos, se
    houver (``medidor_de_quadros.py``); devolve o caminho, ou None se não deu para gravar."""
    from ..registro import pasta_do_log

    pasta = pasta or pasta_do_log()
    caminho = pasta / f"graficos-{datetime.now():%Y-%m-%d-%H%M%S}.txt"
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        caminho.write_text(estado(raiz) + (f"\n{quadros}\n" if quadros else ""), encoding="utf-8")
    except OSError:
        return None
    return caminho


__all__ = ["anotar_faixa", "estado", "redesenhar", "registrar"]
