"""O tempo de cada quadro, à vista (DES-06): **Ctrl+Alt+Shift+Q**, "Mostrar o tempo dos quadros".

Um quadro aqui é uma volta do laço de eventos com uma pintura de gráfico: do momento em que a interface acorda (um
movimento do mouse, uma conta que terminou) até ela não ter mais nada a fazer. É o que se sente num arrasto: acima de
16 ms, a tela de 60 Hz perde um quadro. A etiqueta mostra a mediana, o percentil 95 e o pior dos últimos 240, e o
"Registrar o estado dos gráficos" os leva no arquivo. Serve para comparar as máquinas e o OpenGL ligado e desligado, que
sem tela não dá para medir.

Desligado (o normal), nada disto existe: nenhum sinal ligado, nenhum custo.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QAbstractEventDispatcher, Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

from ..componentes.numeros import decimal

QUADROS_GUARDADOS = 240
_preparar_original = pg.GraphicsScene.prepareForPaint


@dataclass(frozen=True)
class ResumoDosQuadros:
    quadros: int
    mediana_ms: float
    p95_ms: float
    pior_ms: float

    def __str__(self) -> str:
        return (
            f"{self.quadros} quadros: mediana {self.mediana_ms:.1f} ms, p95 {self.p95_ms:.1f} ms, "
            f"pior {self.pior_ms:.1f} ms"
        )


def resumir(tempos_ms) -> ResumoDosQuadros | None:
    if not len(tempos_ms):
        return None
    mediana, p95 = np.percentile(tempos_ms, [50, 95])
    return ResumoDosQuadros(len(tempos_ms), float(mediana), float(p95), float(max(tempos_ms)))


class MedidorDeQuadros(QLabel):
    """A etiqueta no canto de cima da janela, por cima de tudo e sem receber o mouse."""

    MARGEM = 12

    def __init__(self, janela: QWidget):
        super().__init__(janela)
        self.setObjectName("medidor_de_quadros")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet(
            "background: rgba(0, 0, 0, 190); color: #e5e7eb; padding: 4px 8px; border-radius: 4px; font-family: monospace;"
        )
        self.tempos_ms: deque[float] = deque(maxlen=QUADROS_GUARDADOS)
        self._acordou: float | None = None
        self._pintou = False
        self._relogio = QTimer(self)  # a etiqueta é escrita aos poucos: escrever a cada quadro entraria na medida
        self._relogio.setInterval(500)
        self._relogio.timeout.connect(self._escrever)
        self._despachante: QAbstractEventDispatcher | None = None
        self.hide()

    def ligar(self, ligado: bool) -> None:
        if ligado == (self._despachante is not None):
            return
        if ligado:
            self._despachante = QAbstractEventDispatcher.instance()
            self._despachante.awake.connect(self._acordar)
            self._despachante.aboutToBlock.connect(self._dormir)
            setattr(pg.GraphicsScene, "prepareForPaint", self._preparar)  # noqa: B010
            self.tempos_ms.clear()
            self._relogio.start()
            self._escrever()
            self.show()
            self.raise_()
        else:
            assert self._despachante is not None
            self._despachante.awake.disconnect(self._acordar)
            self._despachante.aboutToBlock.disconnect(self._dormir)
            self._despachante = None
            setattr(pg.GraphicsScene, "prepareForPaint", _preparar_original)  # noqa: B010
            self._relogio.stop()
            self.hide()

    @property
    def resumo(self) -> ResumoDosQuadros | None:
        return resumir(self.tempos_ms)

    @property
    def _preparar(self):
        """No lugar do ``prepareForPaint`` das cenas, que o PyQtGraph chama no começo de cada pintura: diz que esta volta
        do laço pintou um gráfico. (Um filtro de eventos no aplicativo passaria cada evento pelo Python e entraria na
        medida.)"""

        def preparar(cena) -> None:
            self._pintou = True
            _preparar_original(cena)

        return preparar

    def _acordar(self) -> None:
        if self._acordou is None:
            self._acordou = time.perf_counter()

    def _dormir(self) -> None:
        if self._acordou is not None and self._pintou:
            self.tempos_ms.append((time.perf_counter() - self._acordou) * 1e3)
        self._acordou, self._pintou = None, False

    def _escrever(self) -> None:
        r = self.resumo
        if r is None:
            self.setText(self.tr("quadros: mexa num gráfico"))
        else:
            numeros = (decimal(f"{v:.1f}") for v in (r.mediana_ms, r.p95_ms, r.pior_ms))
            self.setText(self.tr("quadro: {} ms · p95 {} ms · pior {} ms").format(*numeros))
        self.adjustSize()
        janela = self.parentWidget()
        if janela is not None:
            self.move(janela.width() - self.width() - self.MARGEM, 56)
