"""O tour do primeiro uso (docs/master-plan.md, UX-02): cinco marcas guiadas sobre a interface de verdade (abrir,
plotar, o espectro, os cursores e exportar), com os passos dos primeiros passos (VIS-01).

* **O véu** escurece a janela e deixa um buraco no alvo da etapa. O buraco é a máscara do véu, não pintura: o clique
  e a roda passam para o widget de verdade, e fora dele o véu segura o clique (a etapa é o foco). Ele é estático:
  pinta quando a etapa muda ou a janela muda de tamanho, nunca a cada quadro (o MOV-11 mede: um widget translúcido
  animado por cima dos gráficos custa 27 ms por quadro). Sem animação.
* **O cartão** fica ao lado do buraco (embaixo, em cima ou do lado, onde couber): "2 de 5", o título, o texto, o
  botão que faz a etapa pelo usuário, o Próximo e o Pular. Esc pula.
* **A etapa anda sozinha** quando o usuário faz o que ela pede (o estado da janela, conferido a cada
  :data:`INTERVALO_MS`, como nos primeiros passos); a que já estava feita espera o Próximo.
* **Pulado ou concluído**, o tour fica marcado como visto (:data:`CHAVE_DO_TOUR`); a Ajuda, a paleta e o cartão dos
  primeiros passos o reabrem.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QRegion, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from ..configuracao import gravar, ler_texto
from ..tema.aplicar import aparencia

CHAVE_DO_TOUR = "ajuda/tour"
VISTO = "visto"
INTERVALO_MS = 400
FOLGA = 6              # px entre o alvo e a borda do buraco
LARGURA_DO_CARTAO = 320


def tour_visto() -> bool:
    return ler_texto(CHAVE_DO_TOUR, "") == VISTO


@dataclass
class EtapaDoTour:
    id: str
    titulo: str
    texto: str
    alvo: Callable[[], QWidget | None]          # o que o buraco mostra (sem alvo à vista: o cartão no meio)
    feito: Callable[[], bool] = lambda: False
    fazer: Callable[[], None] | None = None
    botao: str = ""                             # o texto do botão que faz a etapa pelo usuário
    preparar: Callable[[], None] | None = None  # antes de mostrar a etapa (trazer a vista do alvo à frente)


class VeuDoTour(QWidget):
    """A janela escurecida, com o buraco no alvo (ver o começo do arquivo)."""

    def __init__(self, janela: QWidget):
        super().__init__(janela)
        self.setObjectName("veu_do_tour")
        self.buraco = QRect()
        self.hide()

    def definir_buraco(self, buraco: QRect) -> None:
        geometria = self.parentWidget().rect()
        if buraco == self.buraco and self.geometry() == geometria:
            return
        self.buraco = buraco
        self.setGeometry(geometria)
        regiao = QRegion(self.rect())
        if not buraco.isNull():
            regiao = regiao.subtracted(QRegion(buraco))
        self.setMask(regiao)
        self.update()

    def paintEvent(self, evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.fillRect(evento.rect(), QColor(0, 0, 0, 120 if t.escuro else 90))
        if not self.buraco.isNull():
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(t.acento), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.buraco).adjusted(-1.5, -1.5, 1.5, 1.5), 6, 6)

    # O véu segura o que cai fora do buraco.
    def mousePressEvent(self, evento) -> None:
        evento.accept()

    def mouseReleaseEvent(self, evento) -> None:
        evento.accept()

    def mouseDoubleClickEvent(self, evento) -> None:
        evento.accept()

    def wheelEvent(self, evento) -> None:
        evento.accept()


class CartaoDoTour(QFrame):
    def __init__(self, janela: QWidget):
        super().__init__(janela)
        self.setObjectName("cartao_do_tour")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(LARGURA_DO_CARTAO)
        self.contador = QLabel()
        self.contador.setObjectName("contador_do_tour")
        self.titulo = QLabel()
        self.titulo.setObjectName("titulo_do_tour")
        self.titulo.setWordWrap(True)
        self.texto = QLabel()
        self.texto.setObjectName("texto_do_tour")
        self.texto.setWordWrap(True)
        self.pular = QPushButton(self.tr("Pular o tour"))
        self.pular.setObjectName("pular_o_tour")
        self.pular.setFlat(True)
        self.fazer = QPushButton()
        self.fazer.setObjectName("fazer_a_etapa")
        self.proximo = QPushButton()
        self.proximo.setObjectName("proxima_etapa")
        self.proximo.setDefault(True)
        botoes = QHBoxLayout()                    # o botão da etapa tem a linha dele: o texto cabe inteiro
        botoes.setSpacing(6)
        botoes.addWidget(self.pular)
        botoes.addStretch(1)
        botoes.addWidget(self.proximo)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(14, 12, 14, 12)
        coluna.setSpacing(6)
        coluna.addWidget(self.contador)
        coluna.addWidget(self.titulo)
        coluna.addWidget(self.texto)
        coluna.addWidget(self.fazer, 0, Qt.AlignmentFlag.AlignLeft)
        coluna.addSpacing(2)
        coluna.addLayout(botoes)
        self._tema()
        aparencia().mudou.connect(self._tema)
        self.hide()

    def _tema(self, *_a) -> None:
        t = aparencia().tema
        self.setStyleSheet(
            f"QFrame#cartao_do_tour {{ background: {t.elevada}; border: 1px solid {t.borda_forte}; "
            f"border-radius: 10px; }}"
            f"QLabel#contador_do_tour {{ color: {t.mudo}; }}"
            f"QLabel#titulo_do_tour {{ font-weight: 600; }}"
            f"QLabel#texto_do_tour {{ color: {t.texto2}; }}")


class Tour(QObject):
    """O tour sobre ``janela``: :meth:`iniciar` mostra a primeira etapa; :attr:`terminou` diz se foi concluído
    (``True``) ou pulado."""

    terminou = Signal(bool)

    def __init__(self, janela: QWidget, etapas: list[EtapaDoTour], ao_iniciar: Callable[[], None] | None = None):
        super().__init__(janela)
        self.janela = janela
        self.etapas = etapas
        self._ao_iniciar = ao_iniciar or (lambda: None)
        self.veu = VeuDoTour(janela)
        self.cartao = CartaoDoTour(janela)
        self.cartao.pular.clicked.connect(lambda: self.encerrar(False))
        self.cartao.proximo.clicked.connect(self.proximo)
        self.cartao.fazer.clicked.connect(self._fazer)
        self.indice = -1
        self._feita_no_comeco = False
        self._relogio = QTimer(self)
        self._relogio.setInterval(INTERVALO_MS)
        self._relogio.timeout.connect(self._conferir)
        self._esc: QShortcut | None = None

    @property
    def ativo(self) -> bool:
        return self.indice >= 0

    @property
    def etapa(self) -> EtapaDoTour | None:
        return self.etapas[self.indice] if self.ativo else None

    def iniciar(self) -> None:
        self._ao_iniciar()
        esc = self._esc
        if esc is None:
            esc = self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self.janela)
            esc.activated.connect(lambda: self.encerrar(False))
        esc.setEnabled(True)
        self.janela.installEventFilter(self)
        self.veu.show()
        self.cartao.show()
        self._relogio.start()
        self._ir(0)

    def proximo(self) -> None:
        if not self.ativo:
            return
        if self.indice + 1 < len(self.etapas):
            self._ir(self.indice + 1)
        else:
            self.encerrar(True)

    def encerrar(self, concluido: bool) -> None:
        if not self.ativo:
            return
        self.indice = -1
        self._relogio.stop()
        if self._esc is not None:
            self._esc.setEnabled(False)
        self.janela.removeEventFilter(self)
        self.veu.hide()
        self.cartao.hide()
        gravar(CHAVE_DO_TOUR, VISTO)
        self.terminou.emit(concluido)

    def _ir(self, indice: int) -> None:
        self.indice = indice
        etapa = self.etapas[indice]
        if etapa.preparar is not None:
            etapa.preparar()
        self._feita_no_comeco = self._feita(etapa)
        c = self.cartao
        c.contador.setText(self.tr("{} de {}").format(indice + 1, len(self.etapas)))
        c.titulo.setText(etapa.titulo)
        c.texto.setText(etapa.texto)
        c.fazer.setText(etapa.botao)
        c.fazer.setVisible(etapa.fazer is not None and bool(etapa.botao))
        ultima = indice + 1 == len(self.etapas)
        c.proximo.setText(self.tr("Concluir") if ultima else self.tr("Próximo"))
        c.pular.setVisible(not ultima)
        c.adjustSize()
        self._posicionar()

    def _fazer(self) -> None:
        etapa = self.etapa
        if etapa is not None and etapa.fazer is not None:
            etapa.fazer()
            self._conferir()

    @staticmethod
    def _feita(etapa: EtapaDoTour) -> bool:
        try:
            return bool(etapa.feito())
        except RuntimeError:              # um widget da janela que já se foi
            return False

    def _conferir(self) -> None:
        etapa = self.etapa
        if etapa is None:
            return
        if not self._feita_no_comeco and self._feita(etapa):
            self.proximo()                # o usuário fez o que a etapa pedia
            return
        self._posicionar()

    def _alvo(self) -> QRect:
        etapa = self.etapa
        try:
            alvo = etapa.alvo() if etapa is not None else None
        except RuntimeError:
            alvo = None
        if alvo is None or not isValid(alvo) or not alvo.isVisible() or alvo.window() is not self.janela:
            return QRect()
        r = QRect(alvo.mapTo(self.janela, QPoint(0, 0)), alvo.size())
        return r.adjusted(-FOLGA, -FOLGA, FOLGA, FOLGA).intersected(self.janela.rect())

    def _posicionar(self) -> None:
        buraco = self._alvo()
        self.veu.definir_buraco(buraco)
        self.veu.raise_()
        c = self.cartao
        tamanho = c.sizeHint().expandedTo(c.minimumSizeHint())
        janela = self.janela.rect().adjusted(8, 8, -8, -8)
        if buraco.isNull():
            pos = janela.center() - QPoint(tamanho.width() // 2, tamanho.height() // 2)
        elif janela.bottom() - buraco.bottom() >= tamanho.height() + 8:          # embaixo
            pos = QPoint(buraco.left(), buraco.bottom() + 8)
        elif buraco.top() - janela.top() >= tamanho.height() + 8:                # em cima
            pos = QPoint(buraco.left(), buraco.top() - 8 - tamanho.height())
        elif janela.right() - buraco.right() >= tamanho.width() + 8:             # à direita
            pos = QPoint(buraco.right() + 8, buraco.top())
        else:                                                                    # à esquerda (ou por cima, no fim)
            pos = QPoint(buraco.left() - 8 - tamanho.width(), buraco.top())
        pos.setX(max(janela.left(), min(pos.x(), janela.right() - tamanho.width())))
        pos.setY(max(janela.top(), min(pos.y(), janela.bottom() - tamanho.height())))
        geometria = QRect(pos, tamanho)
        if c.geometry() != geometria:
            c.setGeometry(geometria)
        c.raise_()

    def eventFilter(self, objeto, evento) -> bool:
        if objeto is self.janela and evento.type() == QEvent.Type.Resize and self.ativo:
            QTimer.singleShot(0, self._posicionar)        # depois de o layout da janela se acomodar
        return False


__all__ = ["CHAVE_DO_TOUR", "CartaoDoTour", "EtapaDoTour", "Tour", "VeuDoTour", "tour_visto"]
