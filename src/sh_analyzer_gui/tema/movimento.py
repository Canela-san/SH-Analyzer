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

import math
import os
import sys
from collections.abc import Callable, Sequence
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
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QMainWindow, QStackedWidget, QWidget

from ..utilidades_do_qt import aplicacao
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
        anterior.setObjectName("")  # a próxima busca não a acha mais
        anterior.deleteLater()


def em_andamento(dono: QObject, nome: str) -> QAbstractAnimation | None:
    """A animação de ``nome`` que corre em ``dono`` (o nome da propriedade, ou o de :func:`variar`), se houver."""
    animacao = dono.findChild(QAbstractAnimation, _PREFIXO + nome, Qt.FindChildOption.FindDirectChildrenOnly)
    if animacao is not None and animacao.state() == QAbstractAnimation.State.Running:
        return animacao
    return None


_por_soltar: list[Callable[..., None]] = []


def _soltar_depois(animacao: QAbstractAnimation, *funcoes: Callable[..., None] | None) -> None:
    """As funções da animação costumam guardar o dono (``lambda v: self...``). Quando só elas o seguram, soltá-las com a
    animação o destruiria no meio da destruição dela, e ele a apagaria pela segunda vez: o processo caía. Elas passam para
    uma lista enquanto a animação se desfaz, e saem na volta seguinte do laço. Um método do dono não o segura (o Qt guarda os
    dois à parte), e não precisa disto."""
    guardadas = [f for f in funcoes if f is not None and getattr(f, "__self__", None) is None]
    if not guardadas:
        return

    def guardar() -> None:
        _por_soltar.extend(guardadas)
        QTimer.singleShot(0, _por_soltar.clear)

    animacao.destroyed.connect(guardar)


def _comecar(
    animacao: QVariantAnimation,
    nome: str,
    de: Any,
    para: Any,
    duracao: str | int,
    curva: QEasingCurve.Type | QEasingCurve,
    ao_terminar: Callable[[], None] | None,
    ao_mudar: Callable[[Any], None] | None = None,
) -> QVariantAnimation:
    animacao.setObjectName(_PREFIXO + nome)
    animacao.setDuration(_ms(duracao))
    animacao.setStartValue(de)
    animacao.setEndValue(para)
    animacao.setEasingCurve(curva)
    if ao_terminar is not None:
        animacao.finished.connect(ao_terminar)
    _soltar_depois(animacao, ao_mudar, ao_terminar)
    animacao.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return animacao


def animar(
    obj: QObject,
    propriedade: str,
    de: Any,
    para: Any,
    duracao: str | int = "medio",
    curva: QEasingCurve.Type | QEasingCurve = ENTRADA,
    ao_terminar: Callable[[], None] | None = None,
) -> QVariantAnimation | None:
    """Leva a propriedade Qt ``propriedade`` de ``obj`` de ``de`` a ``para``. Sem animação (:func:`sem_animacao`),
    aplica ``para`` e chama ``ao_terminar`` na hora, e devolve ``None``. ``de=None`` parte do valor atual."""
    _cancelar(obj, propriedade)
    if sem_animacao():
        obj.setProperty(propriedade, para)
        if ao_terminar is not None:
            ao_terminar()
        return None
    animacao = QPropertyAnimation(obj, propriedade.encode(), obj)
    return _comecar(
        animacao, propriedade, obj.property(propriedade) if de is None else de, para, duracao, curva, ao_terminar
    )


def variar(
    dono: QObject,
    nome: str,
    de: Any,
    para: Any,
    ao_mudar: Callable[[Any], None],
    duracao: str | int = "medio",
    curva: QEasingCurve.Type | QEasingCurve = ENTRADA,
    ao_terminar: Callable[[], None] | None = None,
) -> QVariantAnimation | None:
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
    return _comecar(animacao, nome, de, para, duracao, curva, ao_terminar, ao_mudar)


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
            recorte = QRect(
                round(canto.x() * dpr),
                round(canto.y() * dpr),
                round(widget.width() * dpr),
                round(widget.height() * dpr),
            )
            if tela.rect().contains(recorte):
                copia = QPixmap.fromImage(tela.copy(recorte))
                copia.setDevicePixelRatio(dpr)
                return copia
    return widget.grab()


def _tem_opengl(janela: QWidget) -> bool:
    gl = sys.modules.get("PySide6.QtOpenGLWidgets")  # sem o módulo carregado, nenhum widget é de OpenGL
    return gl is not None and janela.findChild(gl.QOpenGLWidget) is not None


def aparecer(janela: QWidget) -> None:
    """A janela de topo que acabou de abrir esmaece de 0 a 1 em 120 ms, pela opacidade da janela (sem efeito gráfico:
    o compositor do sistema faz a mistura). O teclado chega na hora: a janela já está aberta e com o foco."""
    if sem_animacao() or not janela.isWindow() or QGuiApplication.platformName() not in PLATAFORMAS_COM_OPACIDADE:
        return
    animar(janela, "windowOpacity", 0.0, 1.0, POPUP_MS, ENTRADA)


#: A respiração: um vai e vem de :data:`RESPIRACAO_MS`, em passos de :data:`PASSO_DA_RESPIRACAO_MS` (a mudança é lenta: 12
#: quadros por segundo bastam, e o widget que respira repinta só ele).
RESPIRACAO_MS = 2400
PASSO_DA_RESPIRACAO_MS = 80


class Respiracao(QObject):
    """Um valor que vai de 0 a 1 e volta, enquanto :meth:`ligar` estiver ligado (MOV-08): o estado vivo, como a placa que
    captura. Com o movimento reduzido, ou com o dono fora da tela, fica em 0."""

    def __init__(self, dono: QWidget):
        super().__init__(dono)
        self.valor = 0.0
        self._fase = 0.0
        self._relogio = QTimer(self)
        self._relogio.setInterval(PASSO_DA_RESPIRACAO_MS)
        self._relogio.timeout.connect(self._passo)

    @property
    def ligada(self) -> bool:
        return self._relogio.isActive()

    def ligar(self, ligada: bool) -> None:
        ligada = ligada and not sem_animacao()
        if ligada == self._relogio.isActive():
            return
        self._fase = 0.0
        if ligada:
            self._relogio.start()
        else:
            self._relogio.stop()
            self._por(0.0)

    def _passo(self) -> None:
        if sem_animacao():  # ligado no meio
            self.ligar(False)
            return
        self._fase = (self._fase + PASSO_DA_RESPIRACAO_MS / RESPIRACAO_MS) % 1.0
        self._por((1.0 - math.cos(2.0 * math.pi * self._fase)) / 2.0)

    def _por(self, valor: float) -> None:
        self.valor = valor
        dono = self.parent()
        if isinstance(dono, QWidget) and dono.isVisible():
            dono.update()


class Realce(QObject):
    """O ponteiro e o foco num componente de **pintura própria** (MOV-09): :attr:`ponteiro` e :attr:`foco` vão de 0 a 1 em
    100 ms, e o ``paintEvent`` dele mistura as cores com eles. Os widgets do Qt com a aparência do QSS ficam como são."""

    def __init__(self, dono: QWidget):
        super().__init__(dono)
        self.ponteiro = self.foco = 0.0
        dono.installEventFilter(self)

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        tipo = evento.type()
        if tipo in (QEvent.Type.Enter, QEvent.Type.Leave):
            self._levar("ponteiro", 1.0 if tipo == QEvent.Type.Enter else 0.0)
        elif tipo in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self._levar("foco", 1.0 if tipo == QEvent.Type.FocusIn else 0.0)
        return False

    def _levar(self, nome: str, para: float) -> None:
        def por(valor: float) -> None:
            setattr(self, nome, float(valor))
            dono = self.parent()
            if isinstance(dono, QWidget):
                dono.update()

        variar(self, nome, getattr(self, nome), para, por, "micro")


def misturar(a: QColor, b: QColor, quanto: float) -> QColor:
    """A cor a ``quanto`` (0 a 1) do caminho de ``a`` a ``b``."""
    k = min(1.0, max(0.0, quanto))

    def meio(x: float, y: float) -> float:
        return x + (y - x) * k

    return QColor.fromRgbF(
        meio(a.redF(), b.redF()),
        meio(a.greenF(), b.greenF()),
        meio(a.blueF(), b.blueF()),
        meio(a.alphaF(), b.alphaF()),
    )


class AparecerEsmaecendo:
    """Mistura para as janelas de topo próprias (os diálogos, a paleta, o "Exibir ▾"): ``class D(AparecerEsmaecendo,
    QDialog)``. O ``showEvent`` chega antes de a janela ser mapeada, então ela nunca aparece opaca antes do esmaecer."""

    def showEvent(self, evento) -> None:
        super().showEvent(evento)  # type: ignore[misc]
        aparecer(self)  # type: ignore[arg-type]


class Instantaneo(QWidget):
    """A imagem de um widget pintada por cima dele, que esmaece e desliza enquanto some. O widget de baixo já pode
    mudar (a página nova está viva) e recebe o clique desde o primeiro quadro: a imagem é transparente ao mouse, e o
    primeiro clique, tecla ou giro da roda a apaga na hora.

    Com ``fundo`` (a imagem do que fica embaixo), a pintura é opaca: cada quadro são dois ``drawPixmap`` (~2 ms a
    1 920 px) e o widget de baixo não se repinta. Sem ele, o de baixo se repinta a cada quadro (~27 ms numa página com
    gráficos): só para widgets pequenos. Sem ``QGraphicsEffect`` nos dois casos.

    Sinal: ``terminada()``, quando some."""

    terminada = Signal()

    def __init__(
        self, alvo: QWidget, pai: QWidget | None = None, imagem: QPixmap | None = None, fundo: QPixmap | None = None
    ):
        pai = pai or alvo.parentWidget()
        super().__init__(pai)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(
            Qt.WidgetAttribute.WA_OpaquePaintEvent if fundo is not None else Qt.WidgetAttribute.WA_NoSystemBackground,
            True,
        )
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.imagem = imagem if imagem is not None else imagem_de(alvo)
        self.fundo = fundo
        origem = alvo.pos() if pai is None or pai is alvo.parentWidget() else alvo.mapTo(pai, QPoint(0, 0))
        self.setGeometry(QRect(origem, alvo.size()))
        self.opacidade = 1.0
        self.deslocamento = QPointF()
        aplicacao().installEventFilter(self)
        self.show()
        self.raise_()

    def sumir(
        self,
        deslocar: QPointF | None = None,
        duracao: str | int = TROCA_MS,
        curva: QEasingCurve.Type | QEasingCurve = CURVA_DA_TROCA,
    ) -> None:
        """Esmaece até sumir, deslizando ``deslocar`` px, e se apaga."""
        alvo = QPointF() if deslocar is None else deslocar

        def passo(t: float) -> None:
            self.opacidade = 1.0 - t
            self.deslocamento = alvo * t
            self.update()

        variar(self, "sumir", 0.0, 1.0, passo, duracao, curva, ao_terminar=self.terminar)

    def deslizar(self, de: QPointF, para: QPointF, duracao: str | int = "medio") -> None:
        """Leva a imagem, opaca, de um deslocamento a outro e se apaga."""

        def passo(t: float) -> None:
            self.deslocamento = de + (para - de) * t
            self.update()

        passo(0.0)
        variar(self, "sumir", 0.0, 1.0, passo, duracao, ENTRADA, ao_terminar=self.terminar)

    def terminar(self) -> None:
        """Some na hora (o fim da animação, ou o usuário que já agiu na página nova)."""
        aplicacao().removeEventFilter(self)
        parar(self, "sumir")
        if not self.isHidden():
            self.hide()
            self.terminada.emit()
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


def deslizar_paineis(
    paineis: Sequence[QWidget],
    base: QWidget,
    mudar: Callable[[], None],
    ao_terminar: Callable[[], None] | None = None,
) -> list[Instantaneo]:
    """``mudar()`` mostra ou esconde os ``paineis``, que estão no layout de ``base`` (MOV-04). A geometria final é aplicada
    na hora, uma vez só, e por cima do lugar de cada um desliza a imagem dele: chega da borda mais perto quando o painel
    abre, e vai até ela quando ele fecha. Cada quadro são dois ``drawPixmap``, e o que está embaixo não se repinta."""

    def lugar(painel: QWidget) -> QRect:
        return QRect(painel.mapTo(base, QPoint(0, 0)), painel.size())

    coberturas: list[Instantaneo] = []
    if sem_animacao() or not base.isVisible():
        mudar()
    else:
        for anterior in base.findChildren(Instantaneo, options=Qt.FindChildOption.FindDirectChildrenOnly):
            anterior.terminar()
        antes, estavam = imagem_de(base), {p: lugar(p) for p in paineis if p.isVisible()}
        mudar()
        mudaram = [p for p in paineis if p.isVisible() != (p in estavam)]
        if mudaram:
            _aplicar_os_layouts(base)
        depois = base.grab() if any(p in estavam for p in mudaram) else None
        for painel in mudaram:
            if fechou := painel in estavam:
                onde = estavam[painel]
                imagem, fundo = _pedaco(antes, onde), _pedaco(depois, onde)
            else:
                onde = lugar(painel)
                imagem, fundo = painel.grab(), _pedaco(antes, onde)
            cobertura = Instantaneo(painel, base, imagem=imagem, fundo=fundo)
            cobertura.setGeometry(onde)
            fora = _ate_a_borda(onde, base)
            cobertura.deslizar(*((QPointF(), fora) if fechou else (fora, QPointF())))
            coberturas.append(cobertura)
    if ao_terminar is not None:
        if coberturas:
            coberturas[-1].terminada.connect(ao_terminar)
        else:
            ao_terminar()
    return coberturas


def _ate_a_borda(onde: QRect, base: QWidget) -> QPointF:
    """Quanto o painel anda para sair pela borda dele: o de baixo é mais largo que alto, e os dos lados, o contrário."""
    if onde.width() > onde.height():
        return QPointF(0.0, float(onde.height()))
    return QPointF(float(onde.width()) * (-1 if onde.center().x() < base.width() / 2 else 1), 0.0)


def _aplicar_os_layouts(base: QWidget) -> None:
    """A geometria de agora, sem esperar o laço de eventos: a de ``base`` e a da área central dela."""
    centro = base.centralWidget() if isinstance(base, QMainWindow) else None
    for widget in (base, centro, base):  # o trilho que aparece ou some no centro muda o mínimo dele, e de novo a base
        layout = widget.layout() if widget is not None else None
        if layout is not None:
            layout.activate()


def _pedaco(imagem: QPixmap | None, onde: QRect) -> QPixmap:
    """O recorte ``onde`` (em px da interface) da imagem, que pode ter mais de um ponto por px."""
    if imagem is None:
        return QPixmap()
    r = imagem.devicePixelRatio()
    return imagem.copy(round(onde.x() * r), round(onde.y() * r), round(onde.width() * r), round(onde.height() * r))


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
        anterior.terminar()  # uma troca no meio da outra: a de antes some
    imagem = imagem_de(antiga)
    pilha.setCurrentWidget(nova)
    return esmaecer_a_que_saiu(imagem, nova, direcao)


def esmaecer_a_que_saiu(imagem: QPixmap, nova: QWidget, direcao: int = 0) -> Instantaneo:
    """``imagem`` (a do que estava no lugar de ``nova``, tirada antes da troca) por cima de ``nova``, esmaecendo e
    deslizando 8 px (o sentido como em :func:`trocar_pagina`). A pintura é opaca: ``nova`` é pintada uma vez numa
    imagem (o ``grab()``) e não se repinta durante a animação."""
    pai = nova.parentWidget()
    if pai is not None and (layout := pai.layout()) is not None:
        layout.activate()  # a geometria final de ``nova`` antes da imagem dela
    cobertura = Instantaneo(nova, pai, imagem=imagem, fundo=nova.grab())
    passo = float(DESLOCAMENTO_DA_TROCA)
    cobertura.sumir(QPointF(-passo if direcao > 0 else passo if direcao < 0 else 0.0, 0.0 if direcao else passo))
    return cobertura
