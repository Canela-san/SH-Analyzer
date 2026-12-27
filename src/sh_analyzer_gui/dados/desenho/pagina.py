"""A página desenhada (os pixels, o PDF, os eixos de cada painel) e o estilo em que o Matplotlib desenha. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, cast

import numpy as np

from .base import _FORA_DA_PARTIDA

if TYPE_CHECKING:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure as FiguraDoMatplotlib

    from .objetos import ObjetoDesenhado


TRAVA_DO_MATPLOTLIB = threading.RLock()
"""Um desenho com o Matplotlib por vez, no processo inteiro: o ``rcParams`` é global, e o ``rc_context`` de uma
tarefa (o pacote reproduzível) mudava o estilo da outra no meio (a prévia da área Figuras): a figura refeita saía
com 1,8 % dos pixels diferentes numa CI carregada (20/11/2026). Reentrante: um desenho dentro de outro (o pacote
desenha e lê as marcas no mesmo estilo) não se tranca."""


@contextmanager
def no_estilo(rc: Mapping):
    """O ``rc_context(rc)`` com a :data:`TRAVA_DO_MATPLOTLIB`: use no lugar dele em todo desenho. O estilo parte do
    ``rcParams`` com que o Matplotlib abriu (:func:`estilo_de_partida`), e não do que o processo mudou depois: o script
    do pacote reproduzível refaz a figura num processo limpo, e o ``supraharmonicos/plotagem.py``, importado, muda o
    ``agg.path.chunksize`` do processo inteiro."""
    from matplotlib import rc_context  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    with TRAVA_DO_MATPLOTLIB, rc_context({**estilo_de_partida(), **rc}):
        yield


@lru_cache(maxsize=1)
def estilo_de_partida() -> dict:
    """O ``rcParams`` com que o Matplotlib abriu (o ``matplotlibrc``), sem o que é do processo e não do desenho (o
    backend, a janela, a pasta do último arquivo)."""
    from matplotlib import rcParamsOrig

    return {k: v for k, v in rcParamsOrig.items() if not k.startswith(_FORA_DA_PARTIDA)}


@dataclass(frozen=True)
class EixosDoPainel:
    """O que o desenho achou para os eixos de um painel, nas unidades sem prefixo (s, Hz, V): os limites, as unidades
    e os nomes automáticos (a área Figuras os mostra nos campos vazios e parte deles para o inset e as anotações).
    ``y`` é ``None`` num painel com várias faixas (cada uma tem o seu); ``faixas`` conta os eixos de tempo, e
    ``por_faixa`` dá o de cada um, de cima para baixo: ``(o número da faixa, os limites do y, a unidade, o nome)``."""

    tipo: str
    x: tuple[float, float]
    unidade_x: str
    nome_x: str
    y: tuple[float, float] | None
    unidade_y: str
    nome_y: str
    faixas: int = 1
    log: bool = False
    por_faixa: tuple[tuple[int, tuple[float, float], str, str], ...] = ()


@dataclass(eq=False)
class PaginaDesenhada:
    """A página do Matplotlib e o estilo dela (a rasterização roda dentro dele), e onde cada painel ficou: ``paineis``
    leva o id à caixa ``(x0, y0, x1, y1)`` em pixels da página, de cima para baixo (os eixos, os números, os rótulos
    e o título): a área Figuras escolhe o painel clicado por ela."""

    mpl: FiguraDoMatplotlib
    rc: dict = field(default_factory=dict)
    paineis: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)
    curvas: list = field(default_factory=list)  # as linhas dos dados (rasterizá-las, na exportação)
    eixos: dict[str, EixosDoPainel] = field(default_factory=dict)
    grupos: dict[str, list] = field(default_factory=dict)  # os eixos do Matplotlib de cada painel
    celulas: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)  # (linha, coluna, linhas, colunas)
    grade: tuple[int, int] = (1, 1)
    objetos: dict[str, ObjetoDesenhado] = field(default_factory=dict)  # os objetos livres, pelo id
    fundo: list = field(default_factory=list)  # os artistas da cor e da imagem da página
    aviso_do_latex: str = ""  # o LaTeX de verdade pedido e não usado: por quê (a figura saiu pelo mathtext)

    def elementos(self) -> list:
        """O mapa da página (``dados/mapa_da_pagina.py``): o que o mouse escolhe, arrasta e edita, depois de
        :meth:`pixels` (os textos só têm lugar depois de desenhados)."""
        from ..mapa_da_pagina import mapear

        with no_estilo(self.rc):
            return mapear(self.mpl, self.grupos, self.celulas, self.grade, self.paineis)

    def pixels(self) -> np.ndarray:
        """A página rasterizada (RGBA, ``altura × largura × 4``) no dpi dela: a prévia e o teste de fidelidade."""
        with no_estilo(self.rc):
            self.mpl.canvas.draw()
            return np.asarray(cast("FigureCanvasAgg", self.mpl.canvas).buffer_rgba()).copy()
