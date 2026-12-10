"""A linha de informação de uma vista (docs/master-plan.md, VIS-06; docs/gui-melhorias.md, 10.2): uma linha só, no
mesmo formato em todas (as partes separadas por " · "). O que não cabe na largura é cortado com reticências, e o texto
inteiro vai para a dica. Ela não pede largura: a vista estreita não fica mais larga por causa dela."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget


class LinhaDeInformacao(QLabel):
    """Um ``QLabel`` de uma linha: :meth:`setText` guarda o texto inteiro (que :meth:`text` devolve) e mostra o que
    cabe."""

    def __init__(self, nome: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName(nome)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._texto = ""

    def setText(self, texto: str) -> None:  # noqa: N802 -- o nome do Qt
        self._texto = texto or ""
        self._cortar()

    def text(self) -> str:
        return self._texto

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._cortar()

    def _cortar(self) -> None:
        largura = self.contentsRect().width()
        cortado = (
            self.fontMetrics().elidedText(self._texto, Qt.TextElideMode.ElideRight, largura)
            if largura > 0
            else self._texto
        )
        super().setText(cortado)
        self.setToolTip(self._texto if cortado != self._texto else "")


__all__ = ["LinhaDeInformacao"]
