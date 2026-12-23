"""O Matplotlib preparado antes da primeira figura (FIG-08 do docs/plan-v1.5.md): importá-lo, registrar as fontes e fazer um
desenho qualquer leva de 0,7 a 1,5 s, que a primeira figura pagava com a página vazia. Em partes curtas, para o programa as
fazer quando ninguém o usa (``servicos/ociosidade.py``); quem abre as Figuras antes disso faz as que faltam ao desenhar
(:func:`garantir`). Duas threads importando ao mesmo tempo podem cair no deadlock das travas de importação do Python: aqui,
uma por vez."""

from __future__ import annotations

import threading
from importlib import import_module

_trava = threading.RLock()
_feitas = 0


def _registrar_as_fontes() -> None:
    from .estilo import registrar_as_fontes

    registrar_as_fontes()


def _um_desenho() -> None:
    """Uma página pequena com um texto e uma fórmula: as fontes e o mathtext ficam lidos."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from ..figura import Estilo
    from .estilo import parametros_do_estilo
    from .pagina import no_estilo

    with no_estilo(parametros_do_estilo(Estilo(), latex=False)):
        figura = Figure(figsize=(1, 1), dpi=50, layout="constrained")
        eixo = figura.add_subplot()
        eixo.plot([0, 1], [0, 1])
        eixo.set_xlabel("$f_1$ (Hz)")
        FigureCanvasAgg(figura).draw()


_IMPORTACOES = (
    "matplotlib",
    "matplotlib.font_manager",
    "matplotlib.artist",
    "matplotlib.axis",
    "matplotlib.axes",
    "matplotlib.figure",
    "matplotlib.backends.backend_agg",
)
_PARTES = (*(lambda nome=nome: import_module(nome) for nome in _IMPORTACOES), _registrar_as_fontes, _um_desenho)
_NECESSARIAS = len(_PARTES) - 1
"""As que um desenho de verdade precisa: o de aquecimento, não."""


def proxima_parte() -> bool:
    """Faz a próxima parte; devolve se ainda falta alguma. De qualquer thread. Uma parte só conta como feita ao terminar: até
    lá, quem desenha espera por ela. A que falha também conta, e o desenho de verdade mostra o erro."""
    global _feitas
    with _trava:
        if _feitas < len(_PARTES):
            try:
                _PARTES[_feitas]()
            finally:
                _feitas += 1
        return _feitas < len(_PARTES)


def pronto() -> bool:
    return _feitas >= len(_PARTES)


def garantir() -> None:
    """Tudo o que um desenho precisa, já importado: chamado no começo de cada um. Depois da primeira vez, custa nada."""
    if _feitas < _NECESSARIAS:
        with _trava:  # espera a que estiver andando antes de ver o que ainda falta
            while _feitas < _NECESSARIAS:
                proxima_parte()
