"""A elevação (docs/master-plan.md, VIS-09): a sombra suave embaixo do que flutua (o toast, os cartões de aviso, o do tour,
a paleta e a lista da Conferência).

* **Sem efeito gráfico.** O ``QGraphicsDropShadowEffect`` pinta o widget e os filhos fora da tela a cada quadro. Aqui a
  sombra é uma imagem pequena, feita uma vez por tema, canto e escala da tela, e esticada em nove partes: cada pintura são
  oito ``drawPixmap``, em qualquer tamanho.
* **Um irmão por baixo.** A :class:`Sombra` é um widget transparente ao mouse, logo abaixo do elevado e um pouco maior que
  ele; acompanha o lugar, o tamanho, a ordem e o aparecer dele. A de um popup (uma janela à parte) é pintada na janela que
  ele cobre: funciona em qualquer compositor, sem janela translúcida. No Windows e no macOS o sistema já põe a dele.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from .aplicar import aparencia

DESFOQUE = 16
DESCIDA = 5
MARGEM = DESFOQUE + DESCIDA
"""Quanto a sombra passa do widget, de cada lado (px)."""
FORCA = {"escuro": 0.55, "claro": 0.20}
"""A opacidade dela encostada no widget: no tema escuro, uma fraca não aparece."""
COM_SOMBRA_DO_SISTEMA = frozenset({"windows", "cocoa"})


@lru_cache(maxsize=32)
def imagem_da_sombra(raio: int, forca: float, escala: float) -> QPixmap:
    """A sombra de um retângulo de cantos ``raio``, no menor tamanho que os cantos e uma fatia do meio pedem."""
    canto = _canto(raio)
    lado = 2 * canto + 1
    mapa = QPixmap(round(lado * escala), round(lado * escala))
    mapa.setDevicePixelRatio(escala)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    corpo = QRectF(MARGEM, MARGEM + DESCIDA, lado - 2 * MARGEM, lado - 2 * MARGEM)
    # De fora para dentro, cada camada troca a de baixo (somadas, as mais fracas arredondariam para nada): a força cai com
    # o quadrado da distância.
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    for k in range(DESFOQUE, -1, -1):
        p.setBrush(QColor(0, 0, 0, round(255 * forca * (1 - k / (DESFOQUE + 1)) ** 2)))
        p.drawRoundedRect(corpo.adjusted(-k, -k, k, k), raio + k, raio + k)
    p.end()
    return mapa


def _canto(raio: int) -> int:
    return MARGEM + raio + DESCIDA


def pintar_sombra(p: QPainter, area: QRect, raio: int, forca: float) -> None:
    """A sombra em ``area`` (a do widget, mais a :data:`MARGEM` de cada lado). O meio, que o widget cobre, não é pintado."""
    escala = p.device().devicePixelRatioF()
    mapa, c = imagem_da_sombra(raio, forca, escala), _canto(raio)
    cx, cy = min(c, area.width() // 2), min(c, area.height() // 2)
    colunas = ((area.left(), cx, 0, cx), (area.left() + cx, area.width() - 2 * cx, c, 1))
    colunas += ((area.right() + 1 - cx, cx, 2 * c + 1 - cx, cx),)
    linhas = ((area.top(), cy, 0, cy), (area.top() + cy, area.height() - 2 * cy, c, 1))
    linhas += ((area.bottom() + 1 - cy, cy, 2 * c + 1 - cy, cy),)
    for i, (x, w, de_x, de_w) in enumerate(colunas):
        for j, (y, h, de_y, de_h) in enumerate(linhas):
            if (i, j) != (1, 1) and w > 0 and h > 0:
                de = QRectF(de_x * escala, de_y * escala, de_w * escala, de_h * escala)
                p.drawPixmap(QRectF(x, y, w, h), mapa, de)


class Sombra(QWidget):
    """A sombra do ``alvo``, que a acompanha sozinha: basta criá-la. ``raio``: o dos cantos dele."""

    def __init__(self, alvo: QWidget, raio: int = 10):
        pai = alvo.parentWidget()
        assert pai is not None  # o que flutua flutua sobre algo
        super().__init__(pai.window() if alvo.isWindow() else pai)
        self.setObjectName("sombra")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.alvo, self.raio, self.opacidade = alvo, raio, 1.0
        self.hide()
        alvo.installEventFilter(self)
        alvo.destroyed.connect(self._sem_alvo)
        if alvo.isVisible():
            self._acompanhar()

    def _sem_alvo(self) -> None:
        if isValid(self):
            self.hide()
            self.deleteLater()

    def definir_opacidade(self, opacidade: float) -> None:
        """A do elevado, quando ele esmaece."""
        self.opacidade = opacidade
        self.update()

    def _acompanhar(self) -> None:
        alvo, base = self.alvo, self.parentWidget()
        if base is None:
            return
        if alvo.isWindow() and QGuiApplication.platformName() in COM_SOMBRA_DO_SISTEMA:
            return
        canto = base.mapFromGlobal(alvo.mapToGlobal(QPoint(0, 0))) if alvo.isWindow() else alvo.pos()
        self.setGeometry(QRect(canto, alvo.size()).adjusted(-MARGEM, -MARGEM, MARGEM, MARGEM))
        self.show()
        if alvo.isWindow():
            self.raise_()
        else:
            self.stackUnder(alvo)

    def eventFilter(self, _obj: QObject, evento: QEvent) -> bool:
        tipo = evento.type()
        if tipo == QEvent.Type.Hide:
            self.hide()
        elif tipo == QEvent.Type.Show or (tipo in _MUDANCAS and self.alvo.isVisible()):
            self._acompanhar()
        return False

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        p.setOpacity(self.opacidade)
        pintar_sombra(p, self.rect(), self.raio, FORCA["escuro" if aparencia().tema.escuro else "claro"])


_MUDANCAS = (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.ZOrderChange)
