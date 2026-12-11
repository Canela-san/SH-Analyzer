"""O toast: uma mensagem curta que aparece embaixo, no centro da janela, e some sozinha (docs/gui-plan.md, 12.7:
entra em 200 ms, fica 4 s). Anima pelo ``tema.movimento``: com o movimento reduzido, aparece e some sem animação.

O esmaecer é o ``QGraphicsOpacityEffect``, a única exceção à regra da seção 2.3 do plano mestre: o toast é pequeno e
os filhos dele (o ícone e o texto) não se redesenham."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget

from ..tema import movimento
from ..tema.aplicar import aparencia
from ..tema.elevacao import Sombra
from ..tema.icones import icone

DURACAO_MS = 4000
MARGEM_INFERIOR = 56  # acima do trilho do painel de baixo recolhido (VIS-05), que tem o contador dos Avisos
NIVEIS = {"info": ("ok", "acento"), "sucesso": ("ok", "ok"), "aviso": ("alerta", "aviso"), "erro": ("alerta", "erro")}


class Toast(QFrame):
    """Use :meth:`mostrar`: ``Toast.mostrar(janela, "Figura exportada", "sucesso")``."""

    def __init__(self, pai: QWidget, texto: str, nivel: str = "info", duracao_ms: int = DURACAO_MS):
        super().__init__(pai)
        if nivel not in NIVEIS:
            raise ValueError(f"nível desconhecido: {nivel!r} (use {', '.join(NIVEIS)})")
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.nivel = nivel
        nome_icone, papel = NIVEIS[nivel]
        simbolo = QLabel()
        simbolo.setPixmap(icone(nome_icone, getattr(aparencia().tema, papel)).pixmap(16, 16))
        self.rotulo = QLabel(texto)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(12, 8, 14, 8)
        linha.setSpacing(8)
        linha.addWidget(simbolo)
        linha.addWidget(self.rotulo)
        self._opacidade = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacidade)
        self.sombra = Sombra(self)
        self._opacidade.opacityChanged.connect(self.sombra.definir_opacidade)
        self._relogio = QTimer(self)
        self._relogio.setSingleShot(True)
        self._relogio.setInterval(duracao_ms)
        self._relogio.timeout.connect(self.esconder)

    @classmethod
    def mostrar(cls, pai: QWidget, texto: str, nivel: str = "info", duracao_ms: int = DURACAO_MS) -> Toast:
        toast = cls(pai, texto, nivel, duracao_ms)
        toast.adjustSize()
        toast.move((pai.width() - toast.width()) // 2, pai.height() - toast.height() - MARGEM_INFERIOR)
        toast.show()
        toast.raise_()
        movimento.animar(toast._opacidade, "opacity", 0.0, 1.0, "medio", movimento.ENTRADA)
        toast._relogio.start()
        return toast

    def esconder(self) -> None:
        movimento.animar(self._opacidade, "opacity", None, 0.0, "medio", movimento.SAIDA, ao_terminar=self.deleteLater)
