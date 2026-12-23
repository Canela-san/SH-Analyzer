"""Acha na janela os textos cortados, os painéis um sobre o outro (GAR-02 do docs/plan-v1.5.md) e os números escritos fora do
padrão (DEF-12)."""

from __future__ import annotations

import re

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDockWidget,
    QLabel,
    QListView,
    QMainWindow,
    QPushButton,
    QRadioButton,
    QTableView,
    QToolButton,
    QWidget,
)

SE_AJUSTAM = {"campo_paleta", "botao_projeto"}
"""Os botões que trocam o próprio texto conforme a largura."""
COMANDOS = {"texto_mono", "ajuda_da_opcao"}
"""Onde a tela mostra um comando do terminal, com os números como ele os espera."""
FOLGA = 2


def _nome(widget: QWidget | None) -> str:
    partes: list[str] = []
    while widget is not None and len(partes) < 3:
        if widget.objectName():
            partes.append(widget.objectName())
        widget = widget.parentWidget()
    return " < ".join(partes)


def na_tabela(tabela: QTableView) -> list[str]:
    """As células e os cabeçalhos que não cabem. Um texto pode sair abreviado só com ele inteiro na dica, e um número,
    nunca."""
    modelo, cabecalho = tabela.model(), tabela.horizontalHeader()
    achados = []
    for c in range(modelo.columnCount()):
        if tabela.isColumnHidden(c):
            continue
        titulo = str(modelo.headerData(c, Qt.Orientation.Horizontal) or "")
        if cabecalho.isVisible() and cabecalho.sectionSizeHint(c) > tabela.columnWidth(c):
            achados.append(f"o título da coluna {titulo!r}")
        for linha in range(min(modelo.rowCount(), 40)):
            indice = modelo.index(linha, c)
            texto = str(indice.data() or "")
            if not texto:
                continue
            largura = tabela.columnWidth(c) - 6
            quadro = tabela.fontMetrics().boundingRect(
                QRect(0, 0, largura, 10_000), int(Qt.TextFlag.TextWordWrap), texto
            )
            if quadro.width() <= largura + FOLGA and quadro.height() + 2 <= tabela.rowHeight(linha):
                continue
            na_dica = texto in str(indice.data(Qt.ItemDataRole.ToolTipRole) or "")
            if texto[0] in "0123456789−-+" or not na_dica:
                achados.append(f"a célula {texto[:40]!r} ({tabela.columnWidth(c)} px)")
    return achados


def cortados(raiz: QWidget) -> list[str]:
    """Cada texto visível de ``raiz`` que não cabe no lugar dele: ``o que (onde)``."""
    achados = []
    for w in raiz.findChildren(QWidget):
        if not w.isVisible() or w.visibleRegion().isEmpty() or w.objectName() in SE_AJUSTAM:
            continue
        texto = ""
        if isinstance(w, QLabel):
            if not w.text() or not w.pixmap().isNull() or "…" in w.text():
                continue
            falta = (
                w.heightForWidth(w.width()) > w.height() + FOLGA
                if w.wordWrap()
                else w.sizeHint().width() > w.width() + FOLGA
            )
            texto = w.text() if falta else ""
        elif isinstance(w, (QPushButton, QToolButton, QCheckBox, QRadioButton)):
            so_icone = isinstance(w, QToolButton) and w.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
            if w.text() and not so_icone and w.sizeHint().width() > w.width() + FOLGA + 1:
                texto = w.text()
        elif isinstance(w, QListView) and w.model() is not None:
            if not w.wordWrap() and w.sizeHintForColumn(0) > w.viewport().width() + FOLGA:
                texto = str(w.model().index(0, w.modelColumn()).data() or "")
        elif isinstance(w, QTableView) and w.model() is not None:
            achados += [f"{t} ({_nome(w)})" for t in na_tabela(w)]
        if texto:
            achados.append(f"{texto[:50]!r}: {w.width()} de {w.sizeHint().width()} px ({_nome(w)})")
    return achados


def paineis_cobertos(janela: QMainWindow) -> list[str]:
    """Os pares de painéis encaixados que ocupam o mesmo lugar."""
    paineis = [
        d
        for d in janela.findChildren(QDockWidget)
        if d.isVisible() and not d.isFloating() and d.parentWidget() is not None
    ]
    achados = []
    for i, a in enumerate(paineis):
        for b in paineis[i + 1 :]:
            if a.parentWidget() is b.parentWidget() and not a.visibleRegion().isEmpty():
                comum = a.geometry() & b.geometry()
                if comum.width() > 0 and comum.height() > 0:
                    achados.append(f"{a.objectName()} sobre {b.objectName()}: {comum.width()} px")
    return achados


_HIFEN_DE_MENOS = re.compile(r"(?:^|[\s(±·→:])-\d")
_ZERO_NEGATIVO = re.compile(r"(?<![\w-])[-−]0(?:[.,]0+)?(?![.,]?\w)")
_SINGULAR = re.compile(r"(?:^|[^\d.,])1 (?!s\b|ms\b)[a-zà-ú]{3,}s\b")
_SEM_MILHAR = re.compile(r"(?<!ler_adc )(?<![\w.,-])\d{6,}(?![\w.,-])")
_COM_PONTO = re.compile(r"(?<![\w.])\d+\.\d+(?![\w.]*\.\d)(?!\d)(?=\s*[a-zA-Zµ°%Ω×]|$)")


def _textos(raiz: QWidget):
    for w in raiz.findChildren(QWidget):
        if not w.isVisible() or w.visibleRegion().isEmpty() or w.objectName() in COMANDOS:
            continue
        if isinstance(w, (QLabel, QPushButton, QToolButton, QCheckBox, QRadioButton)):
            yield re.sub(r"<[^>]*>", " ", w.text()), _nome(w)
        elif isinstance(w, QAbstractItemView) and w.model() is not None:
            modelo, raiz_do_modelo = w.model(), w.rootIndex()
            # O columnCount de um modelo de lista é privado no Qt.
            colunas = [w.modelColumn()] if isinstance(w, QListView) else range(modelo.columnCount(raiz_do_modelo))
            for linha in range(min(modelo.rowCount(raiz_do_modelo), 60)):
                for c in colunas:
                    yield str(modelo.index(linha, c, raiz_do_modelo).data() or ""), _nome(w)


def numeros_mal_escritos(raiz: QWidget, com_virgula: bool = True) -> list[str]:
    """Os textos à vista com um hífen no lugar do menos, um zero negativo, um plural de 1, um número de seis algarismos sem
    os milhares ou (``com_virgula``) um ponto decimal."""
    achados = []
    for texto, onde in _textos(raiz):
        for padrao, o_que in (
            (_HIFEN_DE_MENOS, "o hífen no lugar do menos"),
            (_ZERO_NEGATIVO, "o zero negativo"),
            (_SINGULAR, "o plural de 1"),
            (_SEM_MILHAR, "sem os milhares"),
            *(((_COM_PONTO, "o ponto decimal"),) if com_virgula else ()),
        ):
            if m := padrao.search(texto):
                achados.append(f"{o_que}: {texto[max(0, m.start() - 20) : m.end() + 20]!r} ({onde})")
    return achados
