"""A escolha da tela de carregamento (docs/plan-v1.5.md, TEL-02): uma grade com a miniatura de cada desenho, que se move
quando o mouse ou o foco chega nela. Na "Aleatória", cada desenho ganha uma caixa que diz se ele entra no sorteio.

Parada, a miniatura é uma imagem pintada uma vez, fora da montagem da página; só a que está sob o mouse gasta quadros.
"""

from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QCheckBox, QGridLayout, QWidget

from .. import idioma
from .. import tela_de_carregamento as carregamento
from ..desenhos_da_tela import DESENHOS, INSTANTES, pintar_o_desenho
from ..tema.aplicar import aparencia
from ..tema.icones import icone
from ..tema.tokens import TAMANHOS

COLUNAS = 4
DESENHO = QRectF(0, 0, 464, 196)  # o tamanho em que o desenho é feito: a miniatura é ele reduzido
LARGURA_MINIMA, ALTURA_DO_NOME, RAIO, VAO = 128, 24, 8, 8
QUADRO_MS = 33
NO_MOSAICO = ("espectro", "fasores", "cascata", "pwm")


class CaixaDoSorteio(QCheckBox):
    """A caixa no canto da miniatura: com fundo próprio, para aparecer em cima de qualquer desenho."""

    LADO = 20

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedSize(self.LADO, self.LADO)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, _onde) -> bool:
        return True

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        marcada = self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        forte = marcada or self.hasFocus() or self.underMouse()
        p.setPen(QPen(QColor(t.acento if forte else t.borda_forte), 2.0 if self.hasFocus() else 1.0))
        p.setBrush(QColor(t.acento if marcada else t.superficie))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5), 5, 5)
        if marcada:
            caneta = QPen(QColor(t.acento_texto), 2.0)
            caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
            caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(caneta)
            p.drawPolyline([QPointF(6, 10.4), QPointF(8.9, 13.2), QPointF(14, 7.2)])


class MiniaturaDaTela(QAbstractButton):
    """Uma opção: o desenho e o nome dele. ``sorteio``: a caixa que o põe no sorteio da "Aleatória"."""

    def __init__(self, estilo: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.estilo = estilo
        self.setObjectName(f"miniatura_{estilo}")
        self.setText(idioma.t(carregamento.NOMES[estilo]))
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.quadros = 0  # os pintados em movimento (os testes)
        self._parada: QPixmap | None = None
        self._pedida = False
        self._relogio = QElapsedTimer()
        self._animacao = QTimer(self)
        self._animacao.setInterval(QUADRO_MS)
        self._animacao.timeout.connect(self.update)
        self.sorteio: QCheckBox | None = None
        if estilo in DESENHOS:
            self.sorteio = CaixaDoSorteio(self)
            self.sorteio.setObjectName(f"sorteia_{estilo}")
            self.sorteio.setToolTip(idioma.t("Entra no sorteio da Aleatória"))
            self.sorteio.setAccessibleName(idioma.t("{}: entra no sorteio").format(self.text()))
            self.sorteio.hide()
        aparencia().mudou.connect(self._tema_mudou)

    # ------------------------------------------------------------------ o tamanho

    def _altura_do_desenho(self, largura: int) -> int:
        return 2 * round(
            largura * DESENHO.height() / DESENHO.width() / 2
        )  # par: os nomes de uma fileira na mesma altura

    def sizeHint(self) -> QSize:
        return QSize(LARGURA_MINIMA, self._altura_do_desenho(LARGURA_MINIMA) + ALTURA_DO_NOME)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def resizeEvent(self, evento) -> None:
        self.setFixedHeight(self._altura_do_desenho(self.width()) + ALTURA_DO_NOME)
        self._parada = None
        if self.sorteio is not None:
            self.sorteio.move(self.width() - self.sorteio.width() - 6, 6)
        super().resizeEvent(evento)

    # ------------------------------------------------------------------ o movimento

    @property
    def andando(self) -> bool:
        return self._animacao.isActive()

    def _andar(self, anda: bool) -> None:
        if anda and self.estilo in DESENHOS and not aparencia().movimento_reduzido and not self.andando:
            self._relogio.start()
            self._animacao.start()
        elif not anda:
            self._animacao.stop()
        self.update()

    def enterEvent(self, evento) -> None:
        self._andar(True)
        super().enterEvent(evento)

    def leaveEvent(self, evento) -> None:
        self._andar(self.hasFocus())
        super().leaveEvent(evento)

    def focusInEvent(self, evento) -> None:
        self._andar(True)
        super().focusInEvent(evento)

    def focusOutEvent(self, evento) -> None:
        self._andar(self.underMouse())
        super().focusOutEvent(evento)

    def hideEvent(self, evento) -> None:
        self._andar(False)
        super().hideEvent(evento)

    def _tema_mudou(self, _tema) -> None:
        self._parada = None
        self.update()

    # ------------------------------------------------------------------ o desenho

    def _pintar_a_parada(self) -> None:
        self._pedida = False
        dpr = self.devicePixelRatioF()
        largura, altura = self.width(), self.height() - ALTURA_DO_NOME
        imagem = QPixmap(QSize(round(largura * dpr), round(altura * dpr)))
        imagem.setDevicePixelRatio(dpr)
        t = aparencia().tema
        imagem.fill(QColor(t.afundada))
        p = QPainter(imagem)
        if self.estilo in DESENHOS:
            p.scale(largura / DESENHO.width(), altura / DESENHO.height())
            pintar_o_desenho(p, DESENHO, t, self.estilo, INSTANTES[self.estilo])
        elif self.estilo == "aleatoria":  # um pouco de quatro deles
            for k, estilo in enumerate(NO_MOSAICO):
                p.save()
                p.translate(k % 2 * largura / 2, k // 2 * altura / 2)
                p.scale(largura / DESENHO.width() / 2, altura / DESENHO.height() / 2)
                pintar_o_desenho(p, DESENHO, t, estilo, INSTANTES[estilo])
                p.restore()
        else:  # a "nenhuma"
            icone("x", t.mudo, 20).paint(p, (largura - 20) // 2, (altura - 20) // 2, 20, 20)
        p.end()
        self._parada = imagem
        self.update()

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        vao = QRectF(0, 0, self.width(), self.height() - ALTURA_DO_NOME).adjusted(1, 1, -1, -1)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        moldura = QPainterPath()
        moldura.addRoundedRect(vao, RAIO, RAIO)
        p.fillPath(moldura, QColor(t.afundada))
        p.save()
        p.setClipPath(moldura)
        if self.andando:
            p.scale(self.width() / DESENHO.width(), (self.height() - ALTURA_DO_NOME) / DESENHO.height())
            pintar_o_desenho(p, DESENHO, t, self.estilo, INSTANTES[self.estilo] + self._relogio.elapsed() / 1000)
            self.quadros += 1
        elif self._parada is not None:
            p.drawPixmap(0, 0, self._parada)
        elif not self._pedida:
            self._pedida = True
            QTimer.singleShot(0, self, self._pintar_a_parada)
        p.restore()
        forte = self.isChecked() or self.hasFocus()
        cor = t.acento if forte else t.borda_forte if self.underMouse() else t.borda
        p.setPen(QPen(QColor(cor), 2.0 if self.isChecked() else 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(vao, RAIO, RAIO)
        fonte = QFont(self.font())
        fonte.setPixelSize(TAMANHOS["secundario"])
        fonte.setWeight(QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Normal)
        p.setFont(fonte)
        p.setPen(QColor(t.texto if self.isChecked() else t.texto2))
        p.drawText(
            QRectF(0, self.height() - ALTURA_DO_NOME, self.width(), ALTURA_DO_NOME),
            Qt.AlignmentFlag.AlignCenter,
            self.text(),
        )


class GradeDasTelas(QWidget):
    """``escolhida(estilo)``: um clique numa miniatura. ``sorteioMudou(estilos)``: os marcados para a "Aleatória"."""

    escolhida = Signal(str)
    sorteioMudou = Signal(object)

    def __init__(self, estilo: str, sorteadas: tuple[str, ...], parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("tela_de_carregamento")
        grade = QGridLayout(self)
        grade.setContentsMargins(0, 0, 0, 0)
        grade.setHorizontalSpacing(VAO)
        grade.setVerticalSpacing(VAO)
        self._grupo = QButtonGroup(self)
        self.miniaturas: dict[str, MiniaturaDaTela] = {}
        for k, nome in enumerate(carregamento.ESTILOS):
            miniatura = self.miniaturas[nome] = MiniaturaDaTela(nome)
            self._grupo.addButton(miniatura)
            grade.addWidget(miniatura, k // COLUNAS, k % COLUNAS)
            miniatura.clicked.connect(lambda _=False, nome=nome: self._clicada(nome))
            if miniatura.sorteio is not None:
                miniatura.sorteio.setChecked(nome in sorteadas)
                miniatura.sorteio.clicked.connect(lambda _=False, nome=nome: self._sorteio(nome))
        for coluna in range(COLUNAS):
            grade.setColumnStretch(coluna, 1)
        self.definir(estilo)

    @property
    def estilo(self) -> str:
        return next(nome for nome, m in self.miniaturas.items() if m.isChecked())

    @property
    def sorteadas(self) -> tuple[str, ...]:
        return tuple(n for n, m in self.miniaturas.items() if m.sorteio is not None and m.sorteio.isChecked())

    def definir(self, estilo: str) -> None:
        self.miniaturas[estilo].setChecked(True)
        for miniatura in self.miniaturas.values():
            if miniatura.sorteio is not None:
                miniatura.sorteio.setVisible(estilo == "aleatoria")

    def _clicada(self, estilo: str) -> None:
        self.definir(estilo)
        self.escolhida.emit(estilo)

    def _sorteio(self, estilo: str) -> None:
        if not self.sorteadas:  # o último marcado: o sorteio precisa de um
            caixa = self.miniaturas[estilo].sorteio
            assert caixa is not None
            caixa.setChecked(True)
            return
        self.sorteioMudou.emit(self.sorteadas)


__all__ = ["GradeDasTelas", "MiniaturaDaTela"]
