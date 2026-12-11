"""Os nomes acessíveis (docs/gui-plan.md, 4.4): um leitor de tela (o Orca, o NVDA) lê o nome de cada controle. Os
botões só com ícone (a barra de cada vista, as abas, a barra superior) não têm texto, e sem o nome ficavam mudos.

:class:`NomesAcessiveis`, instalado na aplicação (``app.criar_aplicacao``), dá a cada botão sem texto e sem nome o da
dica dele, quando ele é preparado para aparecer (o ``Polish``) e quando a dica muda; um nome dado à mão nunca é
trocado. Custa um teste por widget preparado, nada por quadro.

Os campos têm o nome do rótulo ao lado: :func:`rotular` o dá (a quem não passa pelo ``QFormLayout``, que já liga os dois).
``tests/gui/test_gui_acessibilidade.py`` pergunta ao Qt o nome de cada controle em que o Tab para, em todas as telas.
"""

from __future__ import annotations

import re
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QLayout, QWidget

_ATALHO = re.compile(r"\s*\((?:Ctrl|Alt|Shift|F\d)[^)]*\)\s*$")
_MARCACAO = re.compile(r"<[^>]+>")


def nome_da_dica(dica: str) -> str:
    """O nome curto que a dica dá: a primeira linha, sem marcação e sem o atalho no fim ("Copiar (Ctrl+C)" vira
    "Copiar"; o atalho o leitor lê pela ação)."""
    primeira = _MARCACAO.sub("", dica).strip().splitlines()[0] if dica.strip() else ""
    return _ATALHO.sub("", primeira).strip()


def nomear(botao: QAbstractButton) -> None:
    """Dá a ``botao`` o nome da dica, se ele não tem texto nem nome (ou se o nome é o que a dica antiga deu)."""
    if botao.text().strip():
        return
    nome = nome_da_dica(botao.toolTip())
    atual = botao.accessibleName()
    if nome and (not atual or botao.property("_nome_da_dica") == atual):
        botao.setAccessibleName(nome)
        botao.setProperty("_nome_da_dica", nome)


def nomear_os_botoes(raiz: QWidget) -> None:
    """Dá o nome da dica aos botões de ``raiz``: os preparados durante a :func:`em_pausa` não passam pelo filtro."""
    for botao in raiz.findChildren(QAbstractButton):
        nomear(botao)


def rotular(rotulo: str, campo: QWidget | QLayout) -> None:
    """Dá o nome ``rotulo`` a ``campo`` (num layout ou num widget que só junta outros, a cada controle dele) que não tem texto
    nem nome próprio. A caixa de escolha editável tem um campo dentro, e é nele que o foco para: os dois levam o nome."""
    if not rotulo:
        return
    layout = campo if isinstance(campo, QLayout) else None
    if isinstance(campo, QWidget) and campo.focusPolicy() == Qt.FocusPolicy.NoFocus:
        layout = campo.layout()
    if layout is not None:
        for item in filter(None, (layout.itemAt(i) for i in range(layout.count()))):
            if dentro := item.widget() or item.layout():
                rotular(rotulo, dentro)
        return
    if not isinstance(campo, QWidget):
        return
    if campo.accessibleName() or (isinstance(campo, QAbstractButton) and campo.text().strip()):
        return
    campo.setAccessibleName(rotulo)
    if isinstance(campo, QComboBox) and (editor := campo.lineEdit()) is not None:
        editor.setAccessibleName(rotulo)


class NomesAcessiveis(QObject):
    """O filtro de eventos da aplicação que nomeia os botões só com ícone (ver o começo do módulo)."""

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() in (QEvent.Type.Polish, QEvent.Type.ToolTipChange) and isinstance(objeto, QAbstractButton):
            nomear(objeto)
        return False


@contextmanager
def em_pausa() -> Generator[None]:
    """Sem o filtro enquanto uma área se monta: montar manda milhares de eventos (o estilo de cada widget, a cada pai
    novo), e nenhum interessa aqui. Quem monta chama :func:`nomear_os_botoes` no fim, porque medir um botão já o prepara."""
    app = QApplication.instance()
    filtro = getattr(app, "_nomes_acessiveis", None)
    if app is None or filtro is None:
        yield
        return
    app.removeEventFilter(filtro)
    try:
        yield
    finally:
        app.installEventFilter(filtro)


def instalar(app: QApplication) -> None:
    """Uma vez por aplicação."""
    dona: Any = app  # o filtro fica guardado nela (tema/aplicar.py o suspende na troca de tema)
    if getattr(app, "_nomes_acessiveis", None) is None:
        dona._nomes_acessiveis = NomesAcessiveis(app)
        app.installEventFilter(dona._nomes_acessiveis)
