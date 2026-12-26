"""Uma folha de opções: um painel pequeno que abre junto de um botão (para cima ou para baixo dele, onde couber) e fecha
com um clique fora ou o Esc."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

VAO = 6


class Folha(QFrame):
    def __init__(self, titulo: str = "", parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("folha")
        self.coluna = QVBoxLayout(self)
        self.coluna.setContentsMargins(14, 12, 14, 12)
        self.coluna.setSpacing(8)
        if titulo:
            rotulo = QLabel(titulo)
            rotulo.setObjectName("titulo_da_folha")
            self.coluna.addWidget(rotulo)

    def abrir_junto(self, botao: QWidget, para_cima: bool = False) -> None:
        """Encostada no ``botao``, inteira dentro da tela."""
        self.adjustSize()
        tela = botao.screen().availableGeometry()
        de = botao.mapToGlobal(QPoint(0, 0))
        acima, abaixo = de.y() - self.height() - VAO, de.y() + botao.height() + VAO
        cabe_acima, cabe_abaixo = acima >= tela.top(), abaixo + self.height() <= tela.bottom()
        y = acima if (para_cima and cabe_acima) or not cabe_abaixo else abaixo
        x = de.x() + botao.width() - self.width() if de.x() + self.width() > tela.right() else de.x()
        self.move(max(tela.left() + 4, x), max(tela.top() + 4, y))
        self.show()

    @staticmethod
    def nota(texto: str) -> QLabel:
        rotulo = QLabel(texto)
        rotulo.setProperty("papel", "sub")
        rotulo.setWordWrap(True)
        return rotulo


__all__ = ["Folha"]
