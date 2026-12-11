"""A tabela em que se digitam números com unidade (os tons, as bandas e os eventos do gerador de sinais): cada linha é um
item, cada coluna uma grandeza, e a célula aceita "16k", "2,5 kHz" ou "300m", como os campos (``componentes.numeros``).

Uma célula que não é um número fica marcada, e :meth:`TabelaDeNumeros.linhas` levanta ``NumeroInvalido`` com a coluna; uma
coluna opcional (``padrao`` None) pode ficar vazia.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..tema.aplicar import aparencia
from .basicos import Botao
from .numeros import NumeroInvalido, formatar_si, ler_numero


@dataclass(frozen=True)
class ColunaDeNumero:
    titulo: str
    unidade: str = ""
    padrao: float | None = 0.0  # o de uma linha nova; None: a coluna é opcional


class TabelaDeNumeros(QWidget):
    """``mudou`` sai a cada célula editada e a cada linha que entra ou sai. ``texto_do_mais``: o botão que acrescenta uma linha
    ("Harmônico"), que é também o nome da tabela para o leitor de tela."""

    mudou = Signal()

    def __init__(
        self, colunas: tuple[ColunaDeNumero, ...], nome: str, texto_do_mais: str, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.colunas = colunas
        self.tabela = QTableWidget(0, len(colunas))
        self.tabela.setObjectName(nome)
        self.tabela.setAccessibleName(texto_do_mais)
        self.tabela.setHorizontalHeaderLabels([c.titulo for c in colunas])
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabela.verticalHeader().hide()
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabela.itemChanged.connect(self._editada)
        self.mais = Botao(texto_do_mais, "fantasma", "mais")
        self.mais.clicked.connect(lambda: self.acrescentar(editar=True))
        self.menos = Botao(self.tr("Tirar"), "fantasma")
        self.menos.setToolTip(self.tr("Tira as linhas selecionadas"))
        self.menos.clicked.connect(self.tirar)
        botoes = QHBoxLayout()
        botoes.addWidget(self.mais)
        botoes.addWidget(self.menos)
        botoes.addStretch(1)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(self.tabela, 1)
        coluna.addLayout(botoes)

    def _por(self, linha: int, valores) -> None:
        for j, (coluna, valor) in enumerate(zip(self.colunas, valores, strict=True)):
            item = QTableWidgetItem("" if valor is None else formatar_si(valor, coluna.unidade, 7))
            item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tabela.setItem(linha, j, item)

    def acrescentar(self, valores=None, *, editar: bool = False) -> None:
        """Uma linha no fim: a de ``valores``, ou a dos padrões."""
        linha = self.tabela.rowCount()
        self.tabela.blockSignals(True)
        self.tabela.insertRow(linha)
        self._por(linha, valores if valores is not None else [c.padrao for c in self.colunas])
        self.tabela.blockSignals(False)
        self.tabela.setCurrentCell(linha, 0)
        if editar and (primeira := self.tabela.item(linha, 0)) is not None:
            self.tabela.editItem(primeira)
        self.mudou.emit()

    def tirar(self) -> None:
        linhas = {i.row() for i in self.tabela.selectedIndexes()}
        for linha in sorted(linhas, reverse=True):
            self.tabela.removeRow(linha)
        if linhas:
            self.mudou.emit()

    def definir(self, linhas) -> None:
        self.tabela.blockSignals(True)
        self.tabela.setRowCount(0)
        for k, valores in enumerate(linhas):
            self.tabela.insertRow(k)
            self._por(k, valores)
        self.tabela.blockSignals(False)
        self.mudou.emit()

    def _valor(self, linha: int, j: int) -> float | None:
        coluna, item = self.colunas[j], self.tabela.item(linha, j)
        texto = item.text().strip() if item is not None else ""
        if not texto and coluna.padrao is None:
            return None
        try:
            return ler_numero(texto, coluna.unidade)
        except NumeroInvalido as e:
            raise NumeroInvalido(f"{coluna.titulo}: {e}") from e

    def linhas(self) -> list[tuple[float | None, ...]]:
        """Os valores de cada linha; levanta ``NumeroInvalido`` com a coluna que não se lê."""
        n = self.tabela.rowCount()
        return [tuple(self._valor(i, j) for j in range(len(self.colunas))) for i in range(n)]

    def _editada(self, item: QTableWidgetItem) -> None:
        self.tabela.blockSignals(True)
        try:
            valor = self._valor(item.row(), item.column())
        except NumeroInvalido:
            item.setForeground(QColor(aparencia().tema.erro))
        else:
            item.setData(Qt.ItemDataRole.ForegroundRole, None)
            if valor is not None:
                item.setText(formatar_si(valor, self.colunas[item.column()].unidade, 7))
        self.tabela.blockSignals(False)
        self.mudou.emit()
