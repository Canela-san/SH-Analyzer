"""Atalhos do Qt que o PySide6 tipa de menos: em execução são o mesmo, e o pyright passa a ver o tipo certo."""

from __future__ import annotations

from typing import Any, cast

from PySide6.QtWidgets import QApplication, QGraphicsItem, QTableWidgetItem, QWidget


def aplicacao() -> QApplication:
    """A aplicação em andamento (o ``instance`` do ``QApplication`` é tipado como o do ``QCoreApplication``)."""
    return cast(QApplication, QApplication.instance())


def texto_da_celula(item: QTableWidgetItem | None) -> str:
    """O texto de uma célula ou de um título de tabela ('' sem nada nela)."""
    return item.text() if item is not None else ""


def pai(widget: QWidget) -> QWidget:
    """O pai de um widget que sempre tem um."""
    dono = widget.parentWidget()
    assert dono is not None
    return dono


def so_na_tela(item: QGraphicsItem, *, sem_valores: bool = False) -> None:
    """Marca um item do gráfico como ajuda de leitura: a figura não o desenha (``areas/figuras/extrair.py``) e, com
    ``sem_valores``, os valores no mouse não o leem (``graficos/ferramentas.py``)."""
    marcado: Any = item
    marcado.so_na_tela = True
    if sem_valores:
        marcado.sem_valores = True
