"""O movimento da interface (docs/master-plan.md, MOV-01; as regras na seção 2.3): as durações, as curvas e as
funções que toda animação usa, para nenhuma reinventar as regras.

* **Só o "cromo" anima:** as trocas de página, os painéis, os menus, as seleções, os saltos programados do gráfico e o
  progresso. Nunca os dados medidos nem o que está sob a mão do usuário (a roda, o pan, o arrasto de cursor).
* **O "reduzir movimento"** (o do sistema ou o das configurações, :attr:`Aparencia.movimento_reduzido`) e a chave dos
  testes (:data:`desligado`, o ``SH_ANALYZER_SEM_MOVIMENTO=1`` que o ``tests/conftest.py`` põe) trocam tudo por
  mudanças instantâneas: o valor final e o ``ao_terminar`` no mesmo passo.
* **Uma animação por (objeto, propriedade):** a nova cancela a anterior, que não chama o ``ao_terminar`` dela.
* **Nada que custe quadros:** nenhum ``QGraphicsEffect`` sobre widgets com filhos. O :class:`Instantaneo` pinta a
  imagem do widget (o ``grab()``) por cima e a esmaece com o ``QPainter``: o widget de baixo já mudou e recebe o
  clique, quem some é a imagem.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QEvent,
    QObject,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget

from .aplicar import aparencia

#: As durações, em ms (docs/gui-plan.md, 12.7): de 100 a 250, nada mais longo.
DURACOES = {"micro": 100, "curto": 150, "medio": 200, "longo": 250}
#: A entrada (o que aparece) desacelera; a saída (o que some) acelera.
ENTRADA = QEasingCurve.Type.OutCubic
SAIDA = QEasingCurve.Type.InCubic
#: A troca de página: esmaece e desliza 8 px (MOV-02). 130 ms com a curva de entrada: o que se vê é a página nova
#: chegando, e ela fica legível em ~30 ms (com 180 ms e a curva de saída, a imagem da antiga ficava quase opaca até
#: ~140 ms, e a troca parecia lenta).
TROCA_MS = 130
CURVA_DA_TROCA = ENTRADA
DESLOCAMENTO_DA_TROCA = 8

#: Os popups, a paleta e os diálogos: esmaecem em 120 ms pela opacidade da janela (MOV-05).
POPUP_MS = 120
#: As plataformas em que a opacidade da janela funciona: as outras (o Wayland, o ``offscreen``) avisam no terminal a
#: cada mudança, e nelas a janela aparece na hora.
PLATAFORMAS_COM_OPACIDADE = frozenset({"xcb", "windows", "cocoa"})

#: A chave global dos testes: sem animação nenhuma (``SH_ANALYZER_SEM_MOVIMENTO=1``).
desligado = os.environ.get("SH_ANALYZER_SEM_MOVIMENTO") == "1"

_PREFIXO = "movimento:"


def enfase() -> QEasingCurve:
    """A ênfase: um OutBack leve, só para elementos pequenos (um chip que chega, a pílula que assenta)."""
    curva = QEasingCurve(QEasingCurve.Type.OutBack)
    curva.setOvershoot(0.8)
    return curva


def sem_animacao() -> bool:
    """As mudanças são instantâneas: o "reduzir movimento" ou a chave dos testes."""
    return desligado or aparencia().movimento_reduzido


def _ms(duracao: str | int) -> int:
    return DURACOES[duracao] if isinstance(duracao, str) else int(duracao)


def _cancelar(dono: QObject, nome: str) -> None:
    anterior = dono.findChild(QAbstractAnimation, _PREFIXO + nome, Qt.FindChildOption.FindDirectChildrenOnly)
    if anterior is not None:
        anterior.stop()
        anterior.setObjectName("")                      # a próxima busca não a acha mais
        anterior.deleteLater()


def em_andamento(dono: QObject, nome: str) -> QAbstractAnimation | None:
    """A animação de ``nome`` que corre em ``dono`` (o nome da propriedade, ou o de :func:`variar`), se houver."""
    animacao = dono.findChild(QAbstractAnimation, _PREFIXO + nome, Qt.FindChildOption.FindDirectChildrenOnly)
    if animacao is not None and animacao.state() == QAbstractAnimation.State.Running:
        return animacao
    return None


def _comecar(animacao: QVariantAnimation, nome: str, de: Any, para: Any, duracao: str | int,
             curva: QEasingCurve.Type | QEasingCurve, ao_terminar: Callable[[], None] | None) -> QVariantAnimation:
    animacao.setObjectName(_PREFIXO + nome)
    animacao.setDuration(_ms(duracao))
    animacao.setStartValue(de)
    animacao.setEndValue(para)
    animacao.setEasingCurve(curva)
    if ao_terminar is not None:
        animacao.finished.connect(ao_terminar)
    animacao.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return animacao


def animar(obj: QObject, propriedade: str, de: Any, para: Any, duracao: str | int = "medio",
           curva: QEasingCurve.Type | QEasingCurve = ENTRADA,
           ao_terminar: Callable[[], None] | None = None) -> QPropertyAnimation | None:
    """Leva a propriedade Qt ``propriedade`` de ``obj`` de ``de`` a ``para``. Sem animação (:func:`sem_animacao`),
    aplica ``para`` e chama ``ao_terminar`` na hora, e devolve ``None``. ``de=None`` parte do valor atual."""
    _cancelar(obj, propriedade)
    if sem_animacao():
        obj.setProperty(propriedade, para)
        if ao_terminar is not None:
            ao_terminar()
        return None
    animacao = QPropertyAnimation(obj, propriedade.encode(), obj)
    return _comecar(animacao, propriedade, obj.property(propriedade) if de is None else de, para, duracao, curva,
                    ao_terminar)


def variar(dono: QObject, nome: str, de: Any, para: Any, ao_mudar: Callable[[Any], None],
           duracao: str | int = "medio", curva: QEasingCurve.Type | QEasingCurve = ENTRADA,
           ao_terminar: Callable[[], None] | None = None) -> QVariantAnimation | None:
    """Como :func:`animar`, para o que não é uma propriedade Qt: ``ao_mudar(valor)`` a cada quadro (o intervalo de uma
    ``ViewBox``, a imagem do :class:`Instantaneo`). Sem animação, ``ao_mudar(para)`` e ``ao_terminar`` na hora."""
    _cancelar(dono, nome)
    if sem_animacao():
        ao_mudar(para)
        if ao_terminar is not None:
            ao_terminar()
        return None
    animacao = QVariantAnimation(dono)
    animacao.valueChanged.connect(ao_mudar)
    return _comecar(animacao, nome, de, para, duracao, curva, ao_terminar)


def parar(dono: QObject, nome: str) -> None:
    """Interrompe a animação de ``nome`` em ``dono`` onde ela está (sem o ``ao_terminar``)."""
    _cancelar(dono, nome)


def imagem_de(widget: QWidget) -> QPixmap:
    """A imagem do widget como está na tela. Copiada do backing store da janela quando ele é uma ``QImage`` (~1 ms a
    1 920 px; o ``grab()`` pinta o widget de novo, ~30 ms numa página com gráficos); senão, o ``grab()``: no macOS (o
    backing store dele troca de buffer depois de cada quadro) e com o OpenGL nos gráficos (o que a placa de vídeo
    pinta não passa pelo backing store)."""
    janela = widget.window()
    if QGuiApplication.platformName() != "cocoa" and janela.isVisible() and not _tem_opengl(janela):
        loja = janela.backingStore()
        tela = loja.paintDevice() if loja is not None else None
        if isinstance(tela, QImage) and not tela.isNull():
            dpr = tela.devicePixelRatio()
            canto = widget.mapTo(janela, QPoint(0, 0))
            recorte = QRect(round(canto.x() * dpr), round(canto.y() * dpr), round(widget.width() * dpr),
                            round(widget.height() * dpr))
            if tela.rect().contains(recorte):
                copia = QPixmap.fromImage(tela.copy(recorte))
                copia.setDevicePixelRatio(dpr)
                return copia
    return widget.grab()


def _tem_opengl(janela: QWidget) -> bool:
    gl = sys.modules.get("PySide6.QtOpenGLWidgets")           # sem o módulo carregado, nenhum widget é de OpenGL
    return gl is not None and janela.findChild(gl.QOpenGLWidget) is not None


def aparecer(janela: QWidget) -> None:
    """A janela de topo que acabou de abrir esmaece de 0 a 1 em 120 ms, pela opacidade da janela (sem efeito gráfico:
    o compositor do sistema faz a mistura). O teclado chega na hora: a janela já está aberta e com o foco."""
    if sem_animacao() or not janela.isWindow() or QGuiApplication.platformName() not in PLATAFORMAS_COM_OPACIDADE:
        return
    animar(janela, "windowOpacity", 0.0, 1.0, POPUP_MS, ENTRADA)


class AparecerEsmaecendo:
    """Mistura para as janelas de topo próprias (os diálogos, a paleta, o "Exibir ▾"): ``class D(AparecerEsmaecendo,
    QDialog)``. O ``showEvent`` chega antes de a janela ser mapeada, então ela nunca aparece opaca antes do esmaecer."""

    def showEvent(self, evento) -> None:
        super().showEvent(evento)                       # type: ignore[misc]
        aparecer(self)                                  # type: ignore[arg-type]


class Instantaneo(QWidget):
    """A imagem de um widget pintada por cima dele, que esmaece e desliza enquanto some. O widget de baixo já pode
    mudar (a página nova está viva) e recebe o clique desde o primeiro quadro: a imagem é transparente ao mouse, e o
    primeiro clique, tecla ou giro da roda a apaga na hora.

    Com ``fundo`` (a imagem do que fica embaixo), a pintura é opaca: cada quadro são dois ``drawPixmap`` (~2 ms a
    1 920 px) e o widget de baixo não se repinta. Sem ele, o de baixo se repinta a cada quadro (~27 ms numa página com
    gráficos): só para widgets pequenos. Sem ``QGraphicsEffect`` nos dois casos."""

    def __init__(self, alvo: QWidget, pai: QWidget | None = None, imagem: QPixmap | None = None,
                 fundo: QPixmap | None = None):
        pai = pai or alvo.parentWidget()
        super().__init__(pai)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent if fundo is not None
                          else Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.imagem = imagem if imagem is not None else imagem_de(alvo)
        self.fundo = fundo
        origem = alvo.pos() if pai is alvo.parentWidget() else alvo.mapTo(pai, QPoint(0, 0))
        self.setGeometry(QRect(origem, alvo.size()))
        self.opacidade = 1.0
        self.deslocamento = QPointF()
        QApplication.instance().installEventFilter(self)
        self.show()
        self.raise_()

    def sumir(self, deslocar: QPointF | None = None, duracao: str | int = TROCA_MS,
              curva: QEasingCurve.Type | QEasingCurve = CURVA_DA_TROCA) -> None:
        """Esmaece até sumir, deslizando ``deslocar`` px, e se apaga."""
        alvo = QPointF() if deslocar is None else deslocar

        def passo(t: float) -> None:
            self.opacidade = 1.0 - t
            self.deslocamento = alvo * t
            self.update()

        variar(self, "sumir", 0.0, 1.0, passo, duracao, curva, ao_terminar=self.terminar)

    def terminar(self) -> None:
        """Some na hora (o fim da animação, ou o usuário que já agiu na página nova)."""
        QApplication.instance().removeEventFilter(self)
        parar(self, "sumir")
        self.hide()
        self.deleteLater()

    def eventFilter(self, _obj, evento) -> bool:
        if evento.type() in _ACOES_DO_USUARIO:
            self.terminar()
        return False

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        if self.fundo is not None:
            p.drawPixmap(0, 0, self.fundo)
        if self.opacidade > 0.0:
            p.setOpacity(self.opacidade)
            p.drawPixmap(self.deslocamento, self.imagem)


_ACOES_DO_USUARIO = (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel)


def trocar_pagina(pilha: QStackedWidget, nova: QWidget, direcao: int = 0) -> Instantaneo | None:
    """Mostra ``nova`` na ``pilha`` na hora; a imagem da página que sai esmaece por cima e desliza 8 px (para a esquerda
    quando ``direcao`` > 0, para a direita quando < 0, para baixo quando 0). Sem animação, com a pilha escondida ou sem
    página de antes, só troca."""
    antiga = pilha.currentWidget()
    if antiga is None or antiga is nova or sem_animacao() or not pilha.isVisible() or not antiga.isVisible():
        pilha.setCurrentWidget(nova)
        return None
    for anterior in pilha.findChildren(Instantaneo, options=Qt.FindChildOption.FindDirectChildrenOnly):
        anterior.terminar()                     # uma troca no meio da outra: a de antes some
    imagem = imagem_de(antiga)
    pilha.setCurrentWidget(nova)
    return esmaecer_a_que_saiu(imagem, nova, direcao)


def esmaecer_a_que_saiu(imagem: QPixmap, nova: QWidget, direcao: int = 0) -> Instantaneo:
    """``imagem`` (a do que estava no lugar de ``nova``, tirada antes da troca) por cima de ``nova``, esmaecendo e
    deslizando 8 px (o sentido como em :func:`trocar_pagina`). A pintura é opaca: ``nova`` é pintada uma vez numa
    imagem (o ``grab()``) e não se repinta durante a animação."""
    pai = nova.parentWidget()
    if pai is not None and pai.layout() is not None:
        pai.layout().activate()                     # a geometria final de ``nova`` antes da imagem dela
    cobertura = Instantaneo(nova, pai, imagem=imagem, fundo=nova.grab())
    passo = float(DESLOCAMENTO_DA_TROCA)
    cobertura.sumir(QPointF(-passo if direcao > 0 else passo if direcao < 0 else 0.0, 0.0 if direcao else passo))
    return cobertura
