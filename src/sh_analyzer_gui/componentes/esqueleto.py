"""O esqueleto (docs/master-plan.md, MOV-07): uma conta que passa de 300 ms (o espectro de uma janela longa, a
qualidade, o espectrograma) mostra, onde o resultado vai aparecer, a forma de um gráfico vazio com um brilho que
varre em 1,2 s. Abaixo de 300 ms nada aparece: sem piscar.

O esqueleto é um widget por cima do alvo, fora do leiaute: quando o resultado chega ele some, e nada muda de lugar.
A pintura é opaca (o gráfico de baixo não se repinta a cada quadro do brilho). Com o "reduzir movimento", o esqueleto
aparece parado, sem o brilho.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from ..tema import movimento
from ..tema.aplicar import aparencia

ATRASO_MS = 300
VARREDURA_MS = 1200
#: A largura do brilho, em fração da largura do esqueleto.
LARGURA_DO_BRILHO = 0.35


class Esqueleto(QWidget):
    """A forma de um gráfico vazio (o eixo e umas faixas no lugar das curvas), com o brilho que varre da esquerda para
    a direita. Cobre o alvo inteiro e acompanha o tamanho dele."""

    def __init__(self, alvo: QWidget):
        super().__init__(alvo)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setObjectName("esqueleto")
        self.fase = 0.0
        self.setGeometry(alvo.rect())
        alvo.installEventFilter(self)
        self._varredura: QVariantAnimation | None = None
        if not movimento.sem_animacao():
            varredura = QVariantAnimation(self)
            varredura.setStartValue(0.0)
            varredura.setEndValue(1.0)
            varredura.setDuration(VARREDURA_MS)
            varredura.setLoopCount(-1)
            varredura.valueChanged.connect(self._mover)
            varredura.start()
            self._varredura = varredura
        self.show()
        self.raise_()

    def _mover(self, fase: float) -> None:
        self.fase = fase
        self.update()

    def eventFilter(self, obj, evento) -> bool:
        if obj is self.parentWidget() and evento.type() == QEvent.Type.Resize:
            self.setGeometry(obj.rect())
        return False

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.fillRect(r, QColor(t.afundada))  # o fundo da área dos dados
        margem = 16.0
        pintar_a_forma_de_um_grafico(p, r.adjusted(margem + 40, margem, -margem, -margem - 24), QColor(t.borda))
        if self._varredura is not None:
            pintar_o_brilho(p, r, self.fase, QColor(t.texto))


def pintar_a_forma_de_um_grafico(p: QPainter, area: QRectF, cor: QColor) -> None:
    """A forma de um gráfico vazio na ``area`` dos dados: o eixo do x embaixo dela e o do y à esquerda, e três faixas no lugar
    das curvas."""
    if area.width() <= 40 or area.height() <= 40:
        return
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(cor)
    p.drawRoundedRect(QRectF(area.left(), area.bottom() + 8, area.width(), 8), 4, 4)
    p.drawRoundedRect(QRectF(max(area.left() - 40, 2.0), area.top(), min(24.0, area.left() - 10), area.height()), 4, 4)
    for k, (altura, largura) in enumerate(((0.55, 0.9), (0.3, 0.75), (0.7, 0.6))):
        y = area.top() + area.height() * (0.2 + 0.25 * k)
        p.drawRoundedRect(QRectF(area.left(), y, area.width() * largura, area.height() * 0.06 + 2 * altura), 4, 4)


def pintar_o_brilho(p: QPainter, r: QRectF, fase: float, cor: QColor) -> None:
    """A faixa que varre ``r`` da esquerda para a direita (``fase``: de 0 a 1)."""
    largura = r.width() * LARGURA_DO_BRILHO
    x = -largura + (r.width() + largura) * fase
    brilho = QLinearGradient(QPointF(x, 0), QPointF(x + largura, 0))
    for onde, opacidade in ((0.0, 0.0), (0.5, 0.06), (1.0, 0.0)):
        cor.setAlphaF(opacidade)
        brilho.setColorAt(onde, cor)
    p.fillRect(QRectF(x, 0, largura, r.height()), brilho)


class EsqueletoAdiado(QObject):
    """O esqueleto de ``alvo`` que só aparece se a conta passar de 300 ms: :meth:`comecar` quando a conta começa,
    :meth:`terminar` quando o resultado chega (ou a conta é cancelada)."""

    def __init__(self, alvo: QWidget, atraso_ms: int = ATRASO_MS):
        super().__init__(alvo)
        self.alvo = alvo
        self.esqueleto: Esqueleto | None = None
        self._relogio = QTimer(self)
        self._relogio.setSingleShot(True)
        self._relogio.setInterval(atraso_ms)
        self._relogio.timeout.connect(self._mostrar)

    def comecar(self) -> None:
        if self.esqueleto is None and not self._relogio.isActive():
            self._relogio.start()

    def terminar(self) -> None:
        self._relogio.stop()
        if self.esqueleto is not None:
            self.alvo.removeEventFilter(self.esqueleto)
            self.esqueleto.hide()
            self.esqueleto.deleteLater()
            self.esqueleto = None

    def _mostrar(self) -> None:
        if self.alvo.isVisible():
            self.esqueleto = Esqueleto(self.alvo)


__all__ = ["ATRASO_MS", "Esqueleto", "EsqueletoAdiado"]
