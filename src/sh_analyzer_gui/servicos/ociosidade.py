"""O trabalho que espera o programa parar (FIG-08 do docs/plan-v1.5.md): o que pode ser adiantado (importar o Matplotlib) é
feito em partes curtas, uma por vez, e só quando ninguém está usando a janela: com o mouse parado e nenhuma tarefa andando.
Um filtro de todos os eventos do aplicativo saberia melhor, mas passaria cada um deles pelo Python; aqui, um relógio olha a
cada 0,7 s, e só até o trabalho acabar."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QPoint, QTimer
from PySide6.QtGui import QCursor, QGuiApplication

INTERVALO_MS = 700


class QuandoParado(QObject):
    """Chama ``parte()`` a cada ``intervalo_ms`` em que :attr:`esta_parado` diz que sim, até ela devolver ``False`` (não falta
    mais nada). ``esta_parado``: sem um, o mouse no mesmo lugar desde a última olhada e nenhum botão apertado."""

    def __init__(
        self,
        parte: Callable[[], bool],
        *,
        esta_parado: Callable[[], bool] | None = None,
        intervalo_ms: int = INTERVALO_MS,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self._parte = parte
        self.esta_parado = esta_parado or self._mouse_parado
        self._mouse_em = QPoint()
        self._relogio = QTimer(self)
        self._relogio.setInterval(intervalo_ms)
        self._relogio.timeout.connect(self._olhar)

    @property
    def ligado(self) -> bool:
        return self._relogio.isActive()

    def comecar(self) -> None:
        self._relogio.start()

    def parar(self) -> None:
        self._relogio.stop()

    def _mouse_parado(self) -> bool:
        antes, self._mouse_em = self._mouse_em, QCursor.pos()
        return antes == self._mouse_em and not QGuiApplication.mouseButtons()

    def _olhar(self) -> None:
        if self.esta_parado() and not self._parte():
            self.parar()
