"""As vistas da janela nos testes, com o tipo que o teste espera: ``area.widget_da_vista`` devolve uma vista qualquer
(ou None), e o teste da vista do tempo quer a do tempo. Se não é, o teste falha na hora, com o tipo que achou."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sh_analyzer_gui.janela import JanelaPrincipal
    from sh_analyzer_gui.modelo.objetos import Vista


def widget_da_vista[W](janela: JanelaPrincipal, tipo: type[W], vista: Vista | None = None) -> W:
    """O widget de ``vista`` (por padrão, a vista ativa) na Análise, do ``tipo`` que o teste espera."""
    if vista is None:
        vista = janela.vista_ativa()
    assert vista is not None, "a janela não tem uma vista ativa"
    widget = janela.area.widget_da_vista(vista)
    assert isinstance(widget, tipo), f"a vista é um {type(widget).__name__}, e não um {tipo.__name__}"
    return widget
