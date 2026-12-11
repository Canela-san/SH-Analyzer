"""Uma vista numa janela própria (docs/gui-melhorias.md, seção 1), para o segundo monitor: o gráfico num monitor e as
tabelas no outro.

A aba fica na barra (a ordem, o nome e o menu das vistas continuam os mesmos), e a célula da grade mostra um aviso com
o "Trazer de volta" (:class:`AvisoDaVistaSolta`). Fechar a janela traz a vista de volta para a aba; a vista que sai
do projeto (ou o projeto que troca) fecha a janela sem a trazer.
"""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ...componentes.basicos import Botao

TAMANHO_INICIAL = (1000, 640)


class JanelaDaVista(QWidget):
    """A janela com o widget da vista. ``fechada(widget)`` sai ao fechar (para a vista voltar à aba)."""

    fechada = Signal(object)

    def __init__(self, widget: QWidget, titulo: str, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setObjectName("janela_da_vista")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.widget = widget
        self._voltar = True
        self.definir_titulo(titulo)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(widget)
        widget.show()
        self.resize(*TAMANHO_INICIAL)

    def definir_titulo(self, titulo: str) -> None:
        self.setWindowTitle(self.tr("{} — SH-Analyzer").format(titulo))

    def tirar_o_widget(self) -> QWidget:
        """O widget sai da janela (quem chama o põe de volta na grade)."""
        cast(QVBoxLayout, self.layout()).removeWidget(self.widget)
        return self.widget

    def fechar_sem_voltar(self) -> None:
        """A vista saiu do projeto: a janela fecha, e o widget vai junto com ela."""
        self._voltar = False
        self.close()

    def closeEvent(self, evento) -> None:
        if self._voltar:
            self.fechada.emit(self.widget)
        super().closeEvent(evento)


class AvisoDaVistaSolta(QWidget):
    """O que a célula mostra no lugar da vista que está numa janela própria."""

    voltarPedido = Signal()

    def __init__(self, nome: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("aviso_da_vista_solta")
        texto = QLabel(self.tr("“{}” está numa janela própria.").format(nome))
        texto.setObjectName("texto_da_vista_solta")
        texto.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.voltar = Botao(self.tr("Trazer de volta"), "secundario")
        self.voltar.setObjectName("trazer_a_vista_de_volta")
        self.voltar.clicked.connect(self.voltarPedido)
        coluna = QVBoxLayout(self)
        coluna.addStretch(1)
        coluna.addWidget(texto)
        coluna.addWidget(self.voltar, 0, Qt.AlignmentFlag.AlignHCenter)
        coluna.addStretch(1)
