"""A ordem do Tab por regiões (UX-05 do ``docs/master-plan.md``). O Qt anda na ordem em que os controles foram criados, e a janela
cria os painéis antes do centro: o foco ia da árvore do projeto ao inspetor, voltava aos botões do projeto e só chegava ao
gráfico no fim. Aqui a janela diz as regiões na ordem em que se lê, e dentro de cada uma vale a do Qt.

A conta é feita a cada Tab (3 ms com a janela cheia), e nada roda fora dele: um painel ou uma vista que entra depois já
está no lugar certo.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QWidget


def _para(w: QWidget) -> bool:
    return (
        bool(w.focusPolicy() & Qt.FocusPolicy.TabFocus) and w.isVisible() and w.isEnabled() and w.focusProxy() is None
    )


def paradas(janela: QWidget, regioes: Sequence[QWidget | None]) -> list[QWidget]:
    """Os controles de ``janela`` em que o Tab para, pela ordem das ``regioes``. Uma região dentro de outra (o título de um painel)
    vale por si; o que não está em nenhuma fica no lugar do ``None``."""
    lugar = {id(r): i for i, r in enumerate(regioes) if r is not None}
    resto = next((i for i, r in enumerate(regioes) if r is None), len(regioes))

    def regiao(w: QWidget) -> int:
        no: QWidget | None = w
        while no is not None and no is not janela:
            if (i := lugar.get(id(no))) is not None:
                return i
            no = no.parentWidget()
        return resto

    achadas, w = [], janela.nextInFocusChain()
    while w is not None and w is not janela:
        if _para(w):
            achadas.append(w)
        w = w.nextInFocusChain()
    return sorted(achadas, key=regiao)


def andar(janela: QWidget, regioes: Sequence[QWidget | None], adiante: bool) -> bool:
    """Leva o foco à parada seguinte (ou à anterior); do fim, volta ao começo. ``False`` se não há para onde ir."""
    ordem = paradas(janela, regioes)
    if not ordem:
        return False
    atual = janela.focusWidget()
    while (
        atual is not None and atual is not janela and atual not in ordem
    ):  # o campo dentro de um número, uma célula em edição
        atual = atual.parentWidget()
    if atual in ordem:
        destino = ordem[(ordem.index(atual) + (1 if adiante else -1)) % len(ordem)]
    else:
        destino = ordem[0 if adiante else -1]
    destino.setFocus(Qt.FocusReason.TabFocusReason if adiante else Qt.FocusReason.BacktabFocusReason)
    no = destino.parentWidget()
    while no is not None and no is not janela:
        if isinstance(no, QScrollArea):
            no.ensureWidgetVisible(destino)
        no = no.parentWidget()
    return True
