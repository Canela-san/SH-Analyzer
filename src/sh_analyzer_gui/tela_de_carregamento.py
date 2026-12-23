"""A tela de carregamento (o pedido de 03/12/2026): uma animação enquanto o aplicativo termina de carregar, e a janela
abre já pronta, com tudo funcionando. Sem barra de progresso nem estimativa de tempo: só a marca, a versão e o desenho.

**Os estilos** (:data:`ESTILOS`, escolhidos nas Configurações, em Aparência, junto do tema, com um "Ver" para cada):

* **Espectro** (o padrão, desde a v1.1.3): um espectro vivo, com os harmônicos, uma emissão em dois picos e o piso de
  ruído, e o cursor que passa por ele;
* **Ciclo**: o ciclo da marca, o de 60 Hz com a ondulação dos supraharmônicos na metade negativa, varrido pelo feixe
  de um osciloscópio, com o rastro de fósforo que esmaece;
* **Lissajous**: a figura de X-Y de um osciloscópio (3:2), com a fase andando devagar;
* **Aleatória**: um dos três, sorteado a cada partida (e a cada "Ver");
* **Nenhuma**: sem a tela (a janela aparece na hora, e termina de carregar já na tela, como antes da v1.1.2).

As cores são as do tema escolhido (o claro, o escuro, o acento e o alto contraste); com o movimento reduzido (o das
Configurações, ou o do sistema), o desenho fica parado e a tela aparece e some sem esmaecer.

**Num processo à parte:** montar a janela e as áreas é trabalho da thread da interface (o Qt só cria widgets nela), e
uma animação no mesmo processo pararia a cada pedaço dele (até 1,5 s, medidos em 03/12/2026). A tela roda noutro
processo, o mesmo executável com :data:`OPCAO` (:mod:`inicio` a lança antes de importar o resto), e o aplicativo a
fecha pela entrada padrão quando a janela fica pronta (:class:`Carregamento`). Se o aplicativo cai, a entrada fecha, e
a tela some junto; e ela nunca passa de :data:`MAXIMO_S`.

Leve de propósito: só o PySide6, a configuração e os tokens do tema (nada do motor nem do PyQtGraph).
"""

from __future__ import annotations

import math
import os
import random
import subprocess
import sys
import threading
from pathlib import Path
from typing import cast

from PySide6.QtCore import QCoreApplication, QElapsedTimer, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

from .configuracao import ler_texto
from .tema.tokens import FONTE_INTERFACE, FONTE_MONO, Tema

OPCAO = "--tela-de-carregamento"
"""A opção do executável que roda só a tela (o processo à parte)."""
CHAVE = "aparencia/tela_de_carregamento"
ESTILOS = ("espectro", "ciclo", "lissajous", "aleatoria", "nenhuma")
PADRAO = "espectro"


def N_(texto: str) -> str:
    """Marca um nome para a tradução (a varredura do ``idioma`` o acha; quem mostra o passa pelo ``tr``)."""
    return texto


NOMES = {
    "espectro": N_("Espectro"),
    "ciclo": N_("Ciclo"),
    "lissajous": "Lissajous",
    "aleatoria": N_("Aleatória"),
    "nenhuma": N_("Nenhuma"),
}
VARIAVEL_PARA_DESLIGAR = "SH_ANALYZER_SEM_TELA_DE_CARREGAMENTO"
"""Com ela no ambiente, a partida não lança a tela (quem roda o aplicativo por script, ou depura a partida)."""
MAXIMO_S = 90.0
"""A tela some sozinha depois disso, mesmo sem o aviso do aplicativo."""
VARIAVEL_DO_RELATORIO = "SH_ANALYZER_TELA_RELATORIO"
"""Com ela, o processo da tela escreve na saída de erros quantos quadros pintou e em quanto tempo (a conferência do
pacote e os testes: a animação andou enquanto o aplicativo carregava)."""

SO_DO_APLICATIVO = ("SHAN_COMO_PYTHON", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID")
"""As variáveis do ambiente que o processo da tela não herda."""

LARGURA, ALTURA = 520, 320  # o cartão, em pixels lógicos
SOMBRA = 18  # a margem da sombra em volta dele
RAIO = 18
QUADRO_MS = 16  # ~60 quadros por segundo
ENTRADA_S = 0.35  # o esmaecer da entrada
SAIDA_S = 0.28  # e o da saída


def estilo_salvo() -> str:
    """O estilo gravado nas Configurações (:data:`PADRAO` sem um válido)."""
    estilo = ler_texto(CHAVE, PADRAO)
    return estilo if estilo in ESTILOS else PADRAO


def sortear(estilo: str) -> str:
    """O desenho de ``estilo``: o da "aleatoria" é um dos desenhos, sorteado (nunca a "nenhuma")."""
    return random.choice(tuple(DESENHOS)) if estilo == "aleatoria" else estilo


# ---------------------------------------------------------------------------
# As cores e as contas comuns
# ---------------------------------------------------------------------------


def _cor(hexa: str, alfa: float = 1.0) -> QColor:
    c = QColor(hexa)
    c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


def _misturar(a: str, b: str, f: float, alfa: float = 1.0) -> QColor:
    """A cor entre ``a`` e ``b`` (``f`` de 0 a 1), com ``alfa``."""
    ca, cb = QColor(a), QColor(b)
    f = max(0.0, min(1.0, f))
    c = QColor.fromRgbF(
        ca.redF() + (cb.redF() - ca.redF()) * f,
        ca.greenF() + (cb.greenF() - ca.greenF()) * f,
        ca.blueF() + (cb.blueF() - ca.blueF()) * f,
    )
    c.setAlphaF(max(0.0, min(1.0, alfa)))
    return c


def _suave(x: float) -> float:
    """A curva de saída cúbica (rápida no começo, macia no fim)."""
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def onda_da_marca(x: float) -> float:
    """O ciclo do ícone (``x`` de 0 a 1): o seno de 60 Hz e, na metade negativa, a ondulação dos supraharmônicos,
    que cresce e some com o vale."""
    y = math.sin(2.0 * math.pi * x)
    if x > 0.5:
        u = (x - 0.5) / 0.5
        y += 0.32 * math.sin(math.pi * u) ** 1.5 * math.sin(2.0 * math.pi * 6.0 * u)
    return y


_PONTOS_DA_ONDA = 360
_PARADAS = 96  # as paradas do degradê do ciclo (a cor e o rastro)
_ONDA = [(i / (_PONTOS_DA_ONDA - 1), onda_da_marca(i / (_PONTOS_DA_ONDA - 1))) for i in range(_PONTOS_DA_ONDA)]


def _cor_da_onda(t: Tema, x: float, alfa: float) -> QColor:
    """O azul do acento na metade positiva e o âmbar na ondulação, como o degradê do ícone."""
    return _misturar(t.acento, t.destaque, (x - 0.47) / 0.12, alfa)


def _grade(p: QPainter, area: QRectF, t: Tema) -> None:
    p.save()
    p.setPen(QPen(_cor(t.grade), 1.0))
    for k in range(1, 8):
        x = area.left() + area.width() * k / 8
        p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
    for k in (1, 3):
        y = area.top() + area.height() * k / 4
        p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
    p.setPen(QPen(_cor(t.grade_forte), 1.0))
    meio = area.center().y()
    p.drawLine(QPointF(area.left(), meio), QPointF(area.right(), meio))
    p.restore()


def _brilho(p: QPainter, centro: QPointF, raio: float, cor: QColor, intensidade: float) -> None:
    """Um ponto de luz: o halo radial e o miolo claro."""
    g = QRadialGradient(centro, raio)
    halo = QColor(cor)
    halo.setAlphaF(0.55 * intensidade)
    g.setColorAt(0.0, halo)
    halo.setAlphaF(0.0)
    g.setColorAt(1.0, halo)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(centro, raio, raio)
    miolo = _misturar(cor.name(), "#ffffff", 0.55, intensidade)
    p.setBrush(miolo)
    p.drawEllipse(centro, 2.6, 2.6)


# ---------------------------------------------------------------------------
# Os desenhos: cada um pinta ``area`` no instante ``tempo`` (s); ``parado``, o quadro do movimento reduzido
# ---------------------------------------------------------------------------


def desenhar_ciclo(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """O feixe varre o ciclo da marca da esquerda para a direita, a cada 2,4 s; o que ele acabou de passar brilha, e o
    rastro esmaece como o fósforo (um fantasma do ciclo inteiro fica sempre à vista)."""
    _grade(p, area, t)
    topo, base = 1.18, -1.42
    margem = area.width() * 0.06

    def ponto(x: float, y: float) -> QPointF:
        return QPointF(
            area.left() + margem + x * (area.width() - 2 * margem),
            area.top() + (topo - y) / (topo - base) * area.height(),
        )

    cabeca = None if parado else (tempo / 2.4) % 1.0
    linha = QPolygonF([ponto(x, y) for x, y in _ONDA])
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    # O x só cresce ao longo do ciclo: a cor e o rastro cabem num degradê horizontal, e o ciclo é uma linha só (sem
    # as emendas de segmentos semitransparentes, que deixavam contas ao longo do traço).
    for largura, fator in ((9.0, 0.14 if t.escuro else 0.09), (2.6, 1.0)):  # o halo, depois o traço
        degrade = QLinearGradient(ponto(0.0, 0.0), ponto(1.0, 0.0))
        for k in range(_PARADAS + 1):
            x = k / _PARADAS
            intensidade = 1.0 if cabeca is None else math.exp(-((cabeca - x) % 1.0) / 0.30)
            degrade.setColorAt(x, _cor_da_onda(t, x, (0.10 + 0.90 * intensidade) * fator))
        if cabeca is not None:  # a borda exata do feixe (o salto do rastro)
            degrade.setColorAt(cabeca, _cor_da_onda(t, cabeca, fator))
            degrade.setColorAt(
                min(1.0, cabeca + 1e-3), _cor_da_onda(t, cabeca, (0.10 + 0.90 * math.exp(-1 / 0.30)) * fator)
            )
        caneta = QPen(QBrush(degrade), largura)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(caneta)
        p.drawPolyline(linha)
    if cabeca is not None:
        _brilho(p, ponto(cabeca, onda_da_marca(cabeca)), 16.0, _cor_da_onda(t, cabeca, 1.0), 1.0)
    p.restore()


_BINS = 240
_FASES = [tuple(random.Random(7 + i).uniform(0, 2 * math.pi) for _ in range(3)) for i in range(_BINS)]


def nivel_do_espectro(i: int, tempo: float) -> float:
    """O nível (de 0 a 1) do bin ``i`` no instante ``tempo``: o piso de ruído que ondula, os harmônicos da
    fundamental, uma emissão em dois picos (como a de um conversor) que respira e um tom estreito."""
    f = i / (_BINS - 1)
    a, b, c = _FASES[i]
    nivel = (
        0.11
        + 0.035 * (math.sin(1.7 * tempo + a) + 0.6 * math.sin(2.9 * tempo + b) + 0.8 * math.sin(0.8 * tempo + c)) / 2.4
    )
    for k in range(1, 8):
        nivel += 0.78 / k**0.8 * math.exp(-(((f - 0.02 * k) / 0.0045) ** 2))
    respira = 1.0 + 0.18 * math.sin(0.9 * tempo)
    nivel += 0.42 * respira * (math.exp(-(((f - 0.30) / 0.009) ** 2)) + math.exp(-(((f - 0.327) / 0.009) ** 2)))
    nivel += 0.5 * (1.0 + 0.1 * math.sin(1.3 * tempo + 1.0)) * math.exp(-(((f - 0.56) / 0.005) ** 2))
    nivel += 0.12 * math.exp(-(((f - 0.78) / 0.05) ** 2))
    return min(nivel, 0.95)


def desenhar_espectro(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """O espectro preenchido com o degradê do acento, os picos acima do piso em âmbar e o cursor que varre a faixa a
    cada 3,2 s (sem ele, no movimento reduzido)."""
    _grade(p, area, t)
    instante = 0.0 if parado else tempo
    base = area.bottom() - 6
    altura = area.height() - 14
    xs = [area.left() + 4 + (area.width() - 8) * i / (_BINS - 1) for i in range(_BINS)]
    niveis = [nivel_do_espectro(i, instante) for i in range(_BINS)]
    linha = QPainterPath(QPointF(xs[0], base - niveis[0] * altura))
    for x, n in zip(xs[1:], niveis[1:], strict=True):
        linha.lineTo(x, base - n * altura)
    cheio = QPainterPath(linha)
    cheio.lineTo(xs[-1], base)
    cheio.lineTo(xs[0], base)
    cheio.closeSubpath()
    p.save()
    degrade = QLinearGradient(0, area.top(), 0, base)
    degrade.setColorAt(0.0, _cor(t.acento, 0.42))
    degrade.setColorAt(1.0, _cor(t.acento, 0.03))
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(cheio, degrade)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_cor(t.acento, 0.95), 1.6))
    p.drawPath(linha)
    piso = base - 0.11 * altura
    tracejada = QPen(_cor(t.mudo, 0.8), 1.0, Qt.PenStyle.DashLine)
    p.setPen(tracejada)
    p.drawLine(QPointF(area.left(), piso), QPointF(area.right(), piso))
    if not parado:
        xc = area.left() + area.width() * ((tempo / 3.2) % 1.0)
        faixa = QLinearGradient(xc - 34, 0, xc + 34, 0)
        faixa.setColorAt(0.0, _cor(t.acento, 0.0))
        faixa.setColorAt(0.5, _cor(t.acento, 0.16))
        faixa.setColorAt(1.0, _cor(t.acento, 0.0))
        p.fillRect(QRectF(xc - 34, area.top(), 68, area.height()), faixa)
        p.setPen(QPen(_cor(t.acento, 0.55), 1.0))
        p.drawLine(QPointF(xc, area.top()), QPointF(xc, area.bottom()))
    for i in range(1, _BINS - 1):  # os picos acima do piso
        if niveis[i] > 0.34 and niveis[i] >= niveis[i - 1] and niveis[i] >= niveis[i + 1]:
            _brilho(p, QPointF(xs[i], base - niveis[i] * altura), 9.0, QColor(t.destaque), 0.9)
    p.restore()


def desenhar_lissajous(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """A figura de Lissajous 3:2 do modo X-Y, com a fase andando devagar, o feixe correndo por ela e o rastro que
    esmaece; as cores vão do acento ao âmbar ao longo da volta."""
    lado = min(area.width(), area.height()) - 20
    quadro = QRectF(0, 0, lado * 1.45, lado)
    quadro.moveCenter(area.center())
    p.save()
    p.setPen(QPen(_cor(t.grade), 1.0))
    p.drawLine(QPointF(area.left(), area.center().y()), QPointF(area.right(), area.center().y()))
    p.drawLine(QPointF(area.center().x(), area.top()), QPointF(area.center().x(), area.bottom()))
    fase = 0.7 if parado else 0.42 * tempo
    cabeca = None if parado else (tempo * 1.15) % (2 * math.pi)
    n = 540
    pontos, cores = [], []
    for i in range(n + 1):
        th = 2 * math.pi * i / n
        x = math.sin(3 * th + fase)
        y = math.sin(2 * th)
        pontos.append(
            QPointF(quadro.center().x() + x * quadro.width() / 2, quadro.center().y() - y * quadro.height() / 2)
        )
        if cabeca is None:
            intensidade = 1.0
        else:
            intensidade = math.exp(-(((cabeca - th) % (2 * math.pi)) / (2 * math.pi)) / 0.26)
        cores.append(((math.sin(th) + 1) / 2, intensidade))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for largura, fator in ((8.0, 0.13 if t.escuro else 0.08), (2.2, 1.0)):
        for i in range(n):
            mistura, intensidade = cores[i]
            caneta = QPen(_misturar(t.acento, t.destaque, mistura, (0.16 + 0.84 * intensidade) * fator), largura)
            caneta.setCapStyle(Qt.PenCapStyle.FlatCap)  # sem as contas das pontas sobrepostas
            p.setPen(caneta)
            p.drawLine(pontos[i], pontos[i + 1])
    if cabeca is not None:
        x = math.sin(3 * cabeca + fase)
        y = math.sin(2 * cabeca)
        centro = QPointF(quadro.center().x() + x * quadro.width() / 2, quadro.center().y() - y * quadro.height() / 2)
        _brilho(p, centro, 15.0, _misturar(t.acento, t.destaque, (math.sin(cabeca) + 1) / 2), 1.0)
    p.restore()


DESENHOS = {"ciclo": desenhar_ciclo, "espectro": desenhar_espectro, "lissajous": desenhar_lissajous}


# ---------------------------------------------------------------------------
# O cartão
# ---------------------------------------------------------------------------


def pintar(p: QPainter, cartao: QRectF, t: Tema, estilo: str, tempo: float, versao: str, parado: bool = False) -> None:
    """O cartão inteiro em ``cartao``: a sombra, o fundo, o desenho do ``estilo`` e a marca com a versão."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    for k in range(SOMBRA, 0, -1):  # a sombra macia, um pouco para baixo
        p.setBrush(QColor(0, 0, 0, 3 if t.escuro else 2))
        p.drawRoundedRect(cartao.adjusted(-k, -k + 5, k, k + 5), RAIO + k, RAIO + k)
    fundo = QLinearGradient(cartao.topLeft(), cartao.bottomRight())
    fundo.setColorAt(0.0, QColor(t.superficie))
    fundo.setColorAt(1.0, QColor(t.fundo))
    p.setBrush(fundo)
    p.setPen(QPen(_cor(t.borda_forte if t.escuro else t.borda), 1.0))
    p.drawRoundedRect(cartao.adjusted(0.5, 0.5, -0.5, -0.5), RAIO, RAIO)
    area = cartao.adjusted(28, 28, -28, -96)
    moldura = QPainterPath()
    moldura.addRoundedRect(area, 12, 12)
    p.fillPath(moldura, QColor(t.afundada))
    p.setClipPath(moldura)
    desenho = DESENHOS.get(estilo, desenhar_ciclo)
    desenho(p, area, t, tempo, parado)
    p.setClipping(False)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_cor(t.borda), 1.0))
    p.drawRoundedRect(area, 12, 12)
    nome = QFont(FONTE_INTERFACE)
    nome.setPixelSize(23)
    nome.setWeight(QFont.Weight.DemiBold)
    nome.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 102)
    p.setFont(nome)
    p.setPen(QColor(t.texto))
    p.drawText(
        QRectF(cartao.left(), area.bottom() + 18, cartao.width(), 32), Qt.AlignmentFlag.AlignCenter, "SH-Analyzer"
    )
    if versao:
        pequena = QFont(FONTE_MONO)
        pequena.setPixelSize(11)
        p.setFont(pequena)
        p.setPen(QColor(t.mudo))
        texto = versao if versao == "dev" or versao.startswith("v") else f"v{versao}"
        p.drawText(QRectF(cartao.left(), area.bottom() + 50, cartao.width(), 20), Qt.AlignmentFlag.AlignCenter, texto)
    p.restore()


class TelaDeCarregamento(QWidget):
    """A janela da tela: sem moldura, com o fundo transparente em volta do cartão arredondado. :meth:`mostrar` a
    centraliza e começa a animação; :meth:`terminar` esmaece e fecha (``terminou``). ``previa``: a das Configurações,
    que um clique fecha."""

    terminou = Signal()

    def __init__(
        self,
        estilo: str,
        tema: Tema,
        versao: str = "",
        *,
        parado: bool = False,
        previa: bool = False,
        parent: QWidget | None = None,
    ):
        # Sem o foco: o compositor não a marca como a janela ativa (o contorno colorido que o COSMIC e outros desenham
        # em volta da janela inteira, a margem da sombra junto). A prévia é uma dica presa à janela das Configurações
        # (no Wayland, um popup dela, que não é uma janela à parte); no X11, nenhuma das duas passa pelo gerenciador.
        tipo = Qt.WindowType.ToolTip if previa else Qt.WindowType.SplashScreen
        flags = tipo | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus
        if QGuiApplication.platformName() == "xcb":
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        super().__init__(parent, flags)
        self.setObjectName("tela_de_carregamento")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, previa)
        self.setAccessibleName("SH-Analyzer")
        self.estilo = estilo if estilo in DESENHOS else PADRAO
        self.tema, self.versao, self.parado, self.previa = tema, versao, parado, previa
        self.setFixedSize(LARGURA + 2 * SOMBRA, ALTURA + 2 * SOMBRA)
        self._relogio = QElapsedTimer()
        self._saindo_desde: float | None = None
        self._quadros = QTimer(self)
        self._quadros.setTimerType(Qt.TimerType.PreciseTimer)
        self._quadros.setInterval(QUADRO_MS)
        self._quadros.timeout.connect(self._quadro)
        self.quadros_pintados = 0

    @property
    def tempo(self) -> float:
        return self._relogio.elapsed() / 1000.0 if self._relogio.isValid() else 0.0

    def mostrar(self, sobre: QRectF | None = None) -> None:
        """Centraliza (no retângulo ``sobre``, no monitor do mouse, ou no principal) e começa."""
        if sobre is None:
            tela = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            sobre = QRectF(tela.geometry()) if tela is not None else None
        if sobre is not None:
            self.move(int(sobre.center().x() - self.width() / 2), int(sobre.center().y() - self.height() / 2))
        self._relogio.start()
        if not self.parado:
            self._quadros.start()
        self.show()
        self.raise_()

    def terminar(self) -> None:
        """Esmaece e fecha; no movimento reduzido, fecha na hora."""
        if self._saindo_desde is not None:
            return
        if self.parado or not self.isVisible():
            self._fechar()
            return
        self._saindo_desde = self.tempo
        if not self._quadros.isActive():
            self._quadros.start()

    def _fechar(self) -> None:
        self._quadros.stop()
        self.hide()
        self.terminou.emit()
        if self.previa:
            self.close()

    def opacidade(self) -> float:
        if self.parado:
            return 1.0
        entrada = _suave(self.tempo / ENTRADA_S)
        if self._saindo_desde is None:
            return entrada
        return entrada * (1.0 - _suave((self.tempo - self._saindo_desde) / SAIDA_S))

    def _quadro(self) -> None:
        if self._saindo_desde is not None and self.tempo - self._saindo_desde >= SAIDA_S:
            self._fechar()
            return
        self.update()

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        p.setOpacity(self.opacidade())
        pintar(p, QRectF(SOMBRA, SOMBRA, LARGURA, ALTURA), self.tema, self.estilo, self.tempo, self.versao, self.parado)
        p.end()
        self.quadros_pintados += 1

    def mousePressEvent(self, evento) -> None:
        if self.previa:
            self.terminar()
        super().mousePressEvent(evento)


def mostrar_previa(estilo: str, janela: QWidget | None = None, segundos: float = 3.5) -> TelaDeCarregamento | None:
    """A prévia das Configurações: a tela de ``estilo`` sobre a janela, por ``segundos`` (um clique a fecha antes),
    no tema e no movimento de agora. None para "nenhuma"."""
    estilo = sortear(estilo)
    if estilo not in DESENHOS:
        return None
    from .app import versao
    from .tema.aplicar import aparencia

    tela = TelaDeCarregamento(
        estilo, aparencia().tema, versao(), parado=aparencia().movimento_reduzido, previa=True, parent=janela
    )
    sobre = QRectF(janela.frameGeometry()) if janela is not None and janela.isVisible() else None
    tela.mostrar(sobre)
    QTimer.singleShot(int(segundos * 1000), tela, tela.terminar)
    return tela


# ---------------------------------------------------------------------------
# O processo da tela e o aplicativo que a lança
# ---------------------------------------------------------------------------


def _tema_salvo(modo: str = "") -> tuple[Tema, bool]:
    """O tema das Configurações (ou o ``modo`` do ``--tema`` de quem abriu o aplicativo), resolvido (o do sistema, o
    acento, o contraste), e se o movimento é reduzido. Precisa da ``QApplication`` (o claro ou o escuro do sistema vem
    dela)."""
    from .tema.aplicar import alto_contraste_do_sistema, movimento_reduzido_do_sistema, tema_do_sistema
    from .tema.tokens import ACENTOS, TEMAS, variante

    modo = modo or ler_texto("aparencia/tema", "sistema")
    base = TEMAS[modo] if modo in TEMAS else tema_do_sistema()
    acento = ler_texto("aparencia/acento", "ceu")
    contraste = ler_texto("aparencia/contraste", "sistema")
    alto = contraste == "alto" or (contraste == "sistema" and alto_contraste_do_sistema())
    movimento = ler_texto("aparencia/movimento", "sistema")
    parado = movimento == "reduzido" or (movimento == "sistema" and movimento_reduzido_do_sistema())
    return variante(base, acento if acento in ACENTOS else "ceu", alto), parado


def _onde_a_janela_abre() -> QRectF | None:
    """O monitor onde a janela principal vai abrir (pela geometria gravada), para a tela aparecer no centro dele; None sem
    uma gravada. O monitor, e não a janela: fechada maximizada, a geometria que o Qt devolve é a de antes de maximizar,
    e o centro dela não é o da tela."""
    from PySide6.QtCore import QByteArray

    from .configuracao import configuracoes

    gravada = configuracoes().value("janela/geometria")
    if not isinstance(gravada, QByteArray) or gravada.isEmpty():
        return None
    medida = QWidget()
    if not medida.restoreGeometry(gravada):
        return None
    tela = QGuiApplication.screenAt(medida.geometry().center())
    return QRectF(tela.geometry()) if tela is not None else None


def _pelo_xwayland() -> bool:
    """Numa sessão Wayland com o XWayland, a tela vai pelo X11 (antes da ``QApplication``), como uma janela que o
    compositor não gerencia: sem o contorno da janela ativa, e no centro da tela (no Wayland, quem a posiciona é o
    compositor). Sem o XWayland, fica como está.

    O ``QT_QPA_PLATFORM`` vale quando ele não deixa escolha (``wayland``, ``offscreen``). O de uma sessão é uma lista dos
    que servem (o COSMIC põe ``wayland;xcb`` para tudo o que abre): com o ``xcb`` nela, ele só passa para a frente."""
    if not sys.platform.startswith("linux"):
        return False
    if not (os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY")):
        return False
    aceitos = [p for p in os.environ.get("QT_QPA_PLATFORM", "xcb;wayland").split(";") if p] or ["xcb", "wayland"]
    if "xcb" not in aceitos:
        return False
    os.environ["QT_QPA_PLATFORM"] = ";".join(
        ["xcb", *(p for p in aceitos if p != "xcb")]
    )  # os outros, se o X11 não subir
    return True


def _escala_salva() -> None:
    """A escala da interface das Configurações no ``QT_SCALE_FACTOR``, antes da ``QApplication``: o cartão do mesmo
    tamanho da janela que abre depois (a conta de ``preferencias.aplicar_escala_salva``, sem importar o motor: com a
    correção do Windows, ``escala_da_tela``)."""
    from .escala_da_tela import fator_do_qt, por_no_ambiente, posta_por_fora

    try:
        escala = int(ler_texto("aparencia/escala", "100"))
    except ValueError:
        escala = 100
    if not 50 <= escala <= 300 or posta_por_fora():
        return
    por_no_ambiente(fator_do_qt(escala, ler_texto("aparencia/seguir_a_escala_do_sistema", "nao") == "sim"))


def _sem_icone_no_dock() -> None:
    """No macOS, o processo da tela não ganha um segundo ícone no Dock (a política "acessório" do NSApplication; depois
    da ``QApplication``, que cria o NSApplication)."""
    if sys.platform != "darwin":
        return
    try:
        import ctypes
        import ctypes.util

        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        envio = objc.objc_msgSend
        envio.restype = ctypes.c_void_p
        envio.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        app = envio(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
        envio.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long]
        envio(app, objc.sel_registerName(b"setActivationPolicy:"), 1)  # NSApplicationActivationPolicyAccessory
    except Exception:  # noqa: BLE001 (sem o ajuste, só aparece o ícone)
        import logging

        logging.getLogger(__name__).debug("o ajuste do Dock falhou", exc_info=True)


class _Aviso(QObject):
    fim = Signal()


def _ouvir_a_entrada(aviso: _Aviso) -> None:
    """Numa thread: espera o "fim" (ou o fim da entrada, se o aplicativo caiu) e avisa a tela. Lê direto do descritor:
    presa num ``readline``, ela segura a trava do leitor, e o Python aborta (sinal 6) quando a tela termina sozinha, pelo
    limite de tempo."""
    resto = b""
    try:
        entrada = sys.stdin.fileno() if sys.stdin is not None else None
        while entrada is not None and (lido := os.read(entrada, 64)):
            *linhas, resto = (resto + lido).split(b"\n")
            if b"fim" in (linha.strip() for linha in linhas):
                break
    except (OSError, ValueError):
        pass
    aviso.fim.emit()


def rodar(argv: list[str]) -> int:
    """O processo da tela: ``OPCAO ESTILO [--versao V] [--tema MODO] [--por SEGUNDOS]``. Termina com o "fim" na
    entrada, com o fim dela, depois de ``--por`` (a conferência do pacote) ou de :data:`MAXIMO_S`."""

    def valor(opcao: str, padrao: str = "") -> str:
        return argv[argv.index(opcao) + 1] if opcao in argv[:-1] else padrao

    estilo = sortear(valor(OPCAO, PADRAO))
    _escala_salva()
    pelo_x11 = _pelo_xwayland()
    if sys.platform == "darwin":
        QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_PluginApplication, True)  # sem a barra de menus
    app = cast("QApplication | None", QApplication.instance()) or QApplication([argv[0] if argv else "sh-analyzer-gui"])
    app.setApplicationName("SH-Analyzer")
    app.setDesktopFileName("sh-analyzer")  # o app_id do Wayland: o mesmo .desktop e o mesmo ícone (atalho.py)
    _sem_icone_no_dock()
    from .tema.fontes import registrar_fontes

    registrar_fontes()
    tema, parado = _tema_salvo(valor("--tema"))
    tela = TelaDeCarregamento(estilo, tema, valor("--versao"), parado=parado)
    tela.terminou.connect(app.quit)
    aviso = _Aviso()
    aviso.fim.connect(tela.terminar)
    threading.Thread(target=_ouvir_a_entrada, args=(aviso,), daemon=True).start()
    por = float(valor("--por", "0") or 0)
    QTimer.singleShot(int((por if por > 0 else MAXIMO_S) * 1000), tela.terminar)
    # Pelo XWayland, a geometria gravada não tem a posição (o Wayland não a conta): no monitor do mouse, ou no principal.
    tela.mostrar(None if pelo_x11 and app.platformName() == "xcb" else _onde_a_janela_abre())
    codigo = app.exec()
    if os.environ.get(VARIAVEL_DO_RELATORIO):
        sys.stderr.write(f"quadros={tela.quadros_pintados} segundos={tela.tempo:.3f}\n")
        sys.stderr.flush()
    return codigo


class Carregamento:
    """A tela lançada pelo aplicativo (:func:`iniciar`): :meth:`terminar` a fecha (ela esmaece sozinha)."""

    def __init__(self, processo: subprocess.Popen):
        self.processo = processo

    def terminar(self) -> None:
        entrada = self.processo.stdin
        if entrada is None or entrada.closed:
            return
        try:
            entrada.write(b"fim\n")
            entrada.flush()
            entrada.close()
        except (OSError, ValueError):
            pass
        threading.Thread(target=self.processo.wait, daemon=True).start()  # recolhe o processo quando sair


def comando(estilo: str, versao: str, tema: str = "") -> list[str]:
    """O comando do processo da tela: o próprio executável no pacote; fora dele, o Python com este pacote. O ``tema``
    é o ``--tema`` de quem abriu o aplicativo (vazio: o das Configurações)."""
    opcoes = [OPCAO, estilo, "--versao", versao] + (["--tema", tema] if tema else [])
    if getattr(sys, "frozen", False):
        return [sys.executable, *opcoes]
    pasta = str(Path(__file__).resolve().parents[1])
    codigo = (
        f"import sys; sys.path.insert(0, {pasta!r}); from sh_analyzer_gui.inicio import main; raise SystemExit(main())"
    )
    return [sys.executable, "-c", codigo, *opcoes]


def iniciar(versao: str = "", tema: str = "") -> Carregamento | None:
    """Lança a tela no estilo das Configurações (None com "nenhuma", com :data:`VARIAVEL_PARA_DESLIGAR`, ou se o
    processo não sobe: o aplicativo abre como antes)."""
    estilo = estilo_salvo()
    if estilo == "nenhuma" or os.environ.get(VARIAVEL_PARA_DESLIGAR):
        return None
    # O pedido de ativação de quem abriu (o lançador) fica para a janela do aplicativo, não para a tela.
    ambiente = {k: v for k, v in os.environ.items() if k not in SO_DO_APLICATIVO}
    erros = None if os.environ.get(VARIAVEL_DO_RELATORIO) else subprocess.DEVNULL
    # No Windows, o python.exe de fora do pacote abriria um console junto (o pacote não tem console).
    sem_console = getattr(subprocess, "CREATE_NO_WINDOW", 0) if not getattr(sys, "frozen", False) else 0
    try:
        processo = subprocess.Popen(
            comando(sortear(estilo), versao, tema),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=erros,
            env=ambiente,
            close_fds=True,
            creationflags=sem_console,
        )
    except OSError:
        return None
    return Carregamento(processo)
