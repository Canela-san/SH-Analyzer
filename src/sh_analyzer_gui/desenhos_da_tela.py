"""Os desenhos da tela de carregamento e o cartão em volta deles (``tela_de_carregamento.py`` cuida da janela e do
processo; as Configurações mostram as miniaturas, ``componentes/miniaturas_da_tela.py``).

Cada desenho pinta ``area`` no instante ``tempo`` (s), só com o PySide6: o processo da tela abre antes de tudo, e o NumPy
custaria a ele 80 ms. Cada quadro fica abaixo de 8 ms: o que não muda (o cartão, a sombra, a placa) é pintado uma vez, e as
linhas do espectrograma e do relevo são guardadas.
"""

from __future__ import annotations

import itertools
import math
import random
from collections import OrderedDict
from collections.abc import Callable, Iterable
from functools import lru_cache

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
    QTransform,
)

from .tema.tokens import FONTE_INTERFACE, FONTE_MONO, Tema

SOMBRA = 18  # a margem da sombra em volta do cartão
RAIO = 18
LADO_DO_VAO, TOPO_DO_VAO, BASE_DO_VAO, RAIO_DO_VAO = 28, 28, 96, 12  # o vão do desenho, dentro do cartão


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


def suave(x: float) -> float:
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


_PONTOS_DA_ONDA = 240
_PARADAS = 48  # as paradas do degradê do ciclo (a cor e o rastro)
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


def _linha(pontos: Iterable[tuple[float, float]]) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in pontos])


def _tracar(p: QPainter, linha: QPolygonF, cor: QColor, largura: float) -> None:
    """A linha opaca, segmento a segmento: o motor de desenho do Qt tem um caminho rápido para eles (até 10 vezes o de uma
    linha só, que vira um contorno inteiro). Com transparência, as emendas apareceriam: use o ``drawPolyline``."""
    caneta = QPen(cor, largura)
    caneta.setCapStyle(Qt.PenCapStyle.SquareCap)
    p.setPen(caneta)
    pontos = linha.toList()
    p.drawLines([QLineF(a, b) for a, b in itertools.pairwise(pontos)])


def _com_halo(p: QPainter, linha: QPolygonF, cor: str, largura: float, halo: float) -> None:
    """A linha com um brilho largo por baixo."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    for quanto, alfa in ((halo, 0.13), (largura, 1.0)):
        caneta = QPen(_cor(cor, alfa), quanto)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(caneta)
        p.drawPolyline(linha)


def _que_some(cor: str, x0: float, x1: float, fim: float) -> QLinearGradient:
    """A ``cor`` cheia em ``x0`` que chega a ``x1`` com o alfa ``fim``."""
    degrade = QLinearGradient(x0, 0, x1, 0)
    degrade.setColorAt(0.0, _cor(cor))
    degrade.setColorAt(1.0, _cor(cor, fim))
    return degrade


def _escala_de(p: QPainter) -> float:
    """Quantos pixels do dispositivo vale uma unidade do desenho (a tela com escala, a miniatura reduzida)."""
    dispositivo = p.device()
    dpr = dispositivo.devicePixelRatioF() if dispositivo is not None else 1.0
    return max(0.05, dpr * abs(p.transform().m11()))


_CAMADAS: OrderedDict[tuple, QImage] = OrderedDict()
CAMADAS_GUARDADAS = 24


def _camada(p: QPainter, area: QRectF, chave: tuple, pintar_nela: Callable[[QPainter, QRectF], None]) -> None:
    """O que não muda de um quadro para o outro: pintado uma vez numa imagem do tamanho de ``area``, e daí em diante só
    copiado."""
    escala = _escala_de(p)
    chave = (*chave, area.width(), area.height(), escala)
    imagem = _CAMADAS.get(chave)
    if imagem is None:
        imagem = QImage(
            math.ceil(area.width() * escala),
            math.ceil(area.height() * escala),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        imagem.setDevicePixelRatio(escala)
        imagem.fill(Qt.GlobalColor.transparent)
        q = QPainter(imagem)
        pintar_nela(q, QRectF(0, 0, area.width(), area.height()))
        q.end()
        _CAMADAS[chave] = imagem
        while len(_CAMADAS) > CAMADAS_GUARDADAS:
            _CAMADAS.popitem(last=False)
    _CAMADAS.move_to_end(chave)
    p.drawImage(area.topLeft(), imagem)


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
_FASES = [random.Random(7 + i).uniform(0, 2 * math.pi) for i in range(_BINS)]


def _sino(i: int, centro: float, largura: float) -> float:
    return math.exp(-(((i / (_BINS - 1) - centro) / largura) ** 2))


# O que não muda com o tempo: o piso, os harmônicos da fundamental e a banda larga; e as formas dos picos que respiram.
_PARADO = [
    0.11 + sum(0.78 / k**0.8 * _sino(i, 0.02 * k, 0.0045) for k in range(1, 8)) + 0.12 * _sino(i, 0.78, 0.05)
    for i in range(_BINS)
]
_EMISSAO = [0.42 * (_sino(i, 0.30, 0.009) + _sino(i, 0.327, 0.009)) for i in range(_BINS)]
_TOM = [0.5 * _sino(i, 0.56, 0.005) for i in range(_BINS)]


def niveis_do_espectro(tempo: float) -> list[float]:
    """O nível (de 0 a 1) de cada bin no instante ``tempo``: o piso de ruído que ondula, os harmônicos da fundamental, uma
    emissão em dois picos (como a de um conversor) que respira e um tom estreito."""
    respira, tom = 1.0 + 0.18 * math.sin(0.9 * tempo), 1.0 + 0.1 * math.sin(1.3 * tempo + 1.0)
    a, b, c, seno = 1.7 * tempo, 2.9 * tempo, 0.8 * tempo, math.sin
    return [
        min(
            0.95,
            _PARADO[i]
            + 0.035 * (seno(a + fase) + 0.6 * seno(b + fase) + 0.8 * seno(c + fase)) / 2.4
            + respira * _EMISSAO[i]
            + tom * _TOM[i],
        )
        for i, fase in enumerate(_FASES)
    ]


def desenhar_espectro(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """O espectro preenchido com o degradê do acento, os picos acima do piso em âmbar e o cursor que varre a faixa a
    cada 3,2 s (sem ele, no movimento reduzido)."""
    _grade(p, area, t)
    instante = 0.0 if parado else tempo
    base = area.bottom() - 6
    altura = area.height() - 14
    xs = [area.left() + 4 + (area.width() - 8) * i / (_BINS - 1) for i in range(_BINS)]
    niveis = niveis_do_espectro(instante)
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
    _tracar(p, _linha((x, base - n * altura) for x, n in zip(xs, niveis, strict=True)), QColor(t.acento), 1.6)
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
    n, por_trecho = 360, 6
    pontos = [
        QPointF(
            quadro.center().x() + math.sin(6 * math.pi * i / n + fase) * quadro.width() / 2,
            quadro.center().y() - math.sin(4 * math.pi * i / n) * quadro.height() / 2,
        )
        for i in range(n + 1)
    ]
    trechos = []  # a linha, a mistura das cores e o brilho do rastro no meio dela
    for i in range(0, n, por_trecho):
        th = 2 * math.pi * (i + por_trecho / 2) / n
        rastro = 1.0 if cabeca is None else math.exp(-(((cabeca - th) % (2 * math.pi)) / (2 * math.pi)) / 0.26)
        trechos.append((QPolygonF(pontos[i : i + por_trecho + 1]), (math.sin(th) + 1) / 2, 0.16 + 0.84 * rastro))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for largura, fator in ((8.0, 0.13 if t.escuro else 0.08), (2.2, 1.0)):
        for linha, mistura, brilho in trechos:
            caneta = QPen(_misturar(t.acento, t.destaque, mistura, brilho * fator), largura)
            caneta.setCapStyle(Qt.PenCapStyle.FlatCap)  # sem as contas das pontas sobrepostas
            caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(caneta)
            p.drawPolyline(linha)
    if cabeca is not None:
        x = math.sin(3 * cabeca + fase)
        y = math.sin(2 * cabeca)
        centro = QPointF(quadro.center().x() + x * quadro.width() / 2, quadro.center().y() - y * quadro.height() / 2)
        _brilho(p, centro, 15.0, _misturar(t.acento, t.destaque, (math.sin(cabeca) + 1) / 2), 1.0)
    p.restore()


# ---------------------------------------------------------------------------
# Os oito da v1.4.9 (docs/plan-v1.5.md, TEL-02). O que não muda de um quadro para o outro é pintado uma vez só.
# ---------------------------------------------------------------------------

_FASORES = ((1, 1.0, 0.0), (3, 0.33, 0.2), (5, 0.2, 0.5), (7, 0.12, 0.3))  # a ordem, o módulo e a fase
_GIRO = 2 * math.pi * 0.34


def desenhar_fasores(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """A soma de Fourier: os fasores giram, um na ponta do outro, e a ponta do último desenha a onda."""
    tempo = INSTANTES["fasores"] if parado else tempo
    raio = area.height() * 0.27
    centro = QPointF(area.left() + area.width() * 0.21, area.center().y())
    x0 = area.left() + area.width() * 0.44
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_cor(t.grade_forte), 1.0))
    p.drawLine(QPointF(area.left(), centro.y()), QPointF(area.right(), centro.y()))
    ponta = QPointF(centro)
    for k, (n, modulo, fase) in enumerate(_FASORES):
        cor, r = _misturar(t.acento, t.destaque, k / 3), raio * modulo
        p.setPen(QPen(_cor(cor.name(), 0.30), 1.0))
        p.drawEllipse(ponta, r, r)
        angulo = n * _GIRO * tempo + fase
        proxima = QPointF(ponta.x() + r * math.cos(angulo), ponta.y() - r * math.sin(angulo))
        p.setPen(QPen(cor, 2.0))
        p.drawLine(ponta, proxima)
        ponta = proxima
    largura, n_pontos = area.right() - x0 - 6, 180
    onda = []
    for i in range(n_pontos + 1):
        a = _GIRO * (tempo - i / n_pontos * 4.4)
        soma = sum(modulo * math.sin(n * a + fase) for n, modulo, fase in _FASORES)
        onda.append((x0 + largura * i / n_pontos, centro.y() - raio * soma))
    p.setPen(QPen(_cor(t.mudo, 0.6), 1.0, Qt.PenStyle.DashLine))
    p.drawLine(ponta, QPointF(x0, ponta.y()))
    p.setPen(QPen(QBrush(_que_some(t.acento, x0, x0 + largura, 0.08)), 2.2))
    p.drawPolyline(_linha(onda))
    _brilho(p, QPointF(*onda[0]), 13.0, QColor(t.destaque), 1.0)
    p.restore()


_CASCATA_BINS, _CASCATA_LINHAS, _CASCATA_PASSO = 152, 56, 0.07
_CASCATA_FIXA = [
    0.10 + sum(0.8 / k * math.exp(-(((i / (_CASCATA_BINS - 1) - 0.03 * k) / 0.009) ** 2)) for k in range(1, 6))
    for i in range(_CASCATA_BINS)
]


@lru_cache(maxsize=4 * _CASCATA_LINHAS)
def _linha_da_cascata(indice: int) -> bytes:
    """Os níveis (0 a 255) da linha ``indice``: os harmônicos, a emissão em dois picos que respira e o tom que liga e
    desliga."""
    tt = indice * _CASCATA_PASSO
    centro, forca = 0.42 + 0.05 * math.sin(0.7 * tt), 0.55 * (1 + 0.3 * math.sin(1.3 * tt))
    tom = 0.4 if math.sin(1.9 * tt) > -0.2 else 0.0
    niveis = bytearray(_CASCATA_BINS)
    for i, fixo in enumerate(_CASCATA_FIXA):
        f = i / (_CASCATA_BINS - 1)
        v = fixo + 0.05 * math.sin(37.1 * i + 5 * tt) * math.sin(11.3 * i - 3.1 * tt)
        if abs(f - centro - 0.0225) < 0.08:
            v += forca * (math.exp(-(((f - centro) / 0.014) ** 2)) + math.exp(-(((f - centro - 0.045) / 0.014) ** 2)))
        elif tom and abs(f - 0.76) < 0.04:
            v += tom * math.exp(-(((f - 0.76) / 0.009) ** 2))
        niveis[i] = max(0, min(255, int(v * 255)))
    return bytes(niveis)


@lru_cache(maxsize=8)
def _cores_da_cascata(fundo: str, acento: str, destaque: str, escuro: bool) -> list[int]:
    """As 256 cores: do fundo ao acento, e daí ao destaque e ao clarão (no tema claro, ao tom mais fechado)."""
    fim = _misturar(destaque, "#ffffff" if escuro else "#000000", 0.6 if escuro else 0.35).name()
    marcas = (
        (0.0, fundo),
        (0.12, fundo),
        (0.42, _misturar(fundo, acento, 0.5).name()),
        (0.66, acento),
        (0.86, destaque),
    )
    marcas = (*marcas, (1.0, fim))
    cores = []
    for i in range(256):
        v = i / 255
        k = next(k for k in range(len(marcas) - 1) if v <= marcas[k + 1][0])
        (a, cor_a), (b, cor_b) = marcas[k], marcas[k + 1]
        cores.append(_misturar(cor_a, cor_b, (v - a) / (b - a)).rgb())
    return cores


def desenhar_cascata(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """O espectrograma descendo: a linha mais nova entra em cima."""
    passos = (INSTANTES["cascata"] if parado else tempo) / _CASCATA_PASSO
    agora = math.floor(passos)
    # Os bytes ficam nesta variável enquanto a imagem os usa: o QImage não os copia.
    niveis = b"".join(_linha_da_cascata(agora - k) for k in range(_CASCATA_LINHAS + 1))
    imagem = QImage(niveis, _CASCATA_BINS, _CASCATA_LINHAS + 1, _CASCATA_BINS, QImage.Format.Format_Indexed8)
    imagem.setColorTable(_cores_da_cascata(t.afundada, t.acento, t.destaque, t.escuro))
    altura = area.height() / _CASCATA_LINHAS
    topo = area.top() - altura + (passos - agora) * altura
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(area.left(), topo, area.width(), altura * (_CASCATA_LINHAS + 1)), imagem)
    p.restore()


_RELEVO_PONTOS, _RELEVO_FILEIRAS, _RELEVO_PASSO = 84, 14, 0.24


@lru_cache(maxsize=4 * _RELEVO_FILEIRAS)
def _fileira_do_relevo(indice: int) -> tuple[QPolygonF, QPolygonF]:
    """O espectro de um instante, em x de -1/2 a 1/2 e y de 0 a -1: o contorno e o cheio dele até a base."""
    tt, n = indice * _RELEVO_PASSO, _RELEVO_PONTOS
    anda = 0.04 * math.sin(0.8 * tt)
    picos = [(0.18, 0.018, 0.75), (0.30, 0.015, 0.45), (0.52 + anda, 0.02, 0.9), (0.60 + anda, 0.02, 0.7)]
    picos.append((0.82, 0.014, 0.55 * max(0.0, math.sin(1.5 * tt)) ** 0.5))
    pontos = []
    for i in range(n):
        f = i / (n - 1)
        v = 0.05 * abs(math.sin(5.1 * i + 3 * tt) * math.sin(1.7 * i - 2 * tt))
        v += sum(g * math.exp(-(((f - c) / s) ** 2)) for c, s, g in picos if abs(f - c) < 4 * s)
        pontos.append((f - 0.5, -v * math.sin(math.pi * f)))
    return _linha(pontos), _linha([(-0.5, 0.0), *pontos, (0.5, 0.0)])


def desenhar_relevo(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """Os espectros um atrás do outro, em relevo: o de agora entra na frente, e os outros recuam."""
    passos = (INSTANTES["relevo"] if parado else tempo) / _RELEVO_PASSO
    agora = math.floor(passos)
    fundo = QColor(t.afundada)
    p.save()
    por_fora = p.transform()
    opacidade = p.opacity()
    for k in range(_RELEVO_FILEIRAS - 1, -1, -1):  # de trás para a frente
        idade = passos - (agora - k)  # em fileiras: de 0 (a que entra) ao fundo
        perto = 1.0 - idade / _RELEVO_FILEIRAS
        contorno, cheio = _fileira_do_relevo(agora - k)
        escala = QTransform()
        escala.translate(area.center().x(), area.top() + area.height() * (0.28 + 0.66 * perto))
        escala.scale((area.width() - 52) * (0.82 + 0.18 * perto), area.height() * 0.29)
        p.setOpacity(opacidade * min(1.0, 4 * idade, 4 * (_RELEVO_FILEIRAS - idade)))
        # O cheio esconde as fileiras de trás. Sem o antisserrilhado, que custa o triplo: a linha cobre a borda dele.
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fundo)
        p.drawPolygon(escala.map(cheio))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cor = _misturar(t.borda_forte, t.acento, perto**1.4)
        if idade < 1.6:
            cor = _misturar(t.destaque, cor.name(), idade - 0.6)
        p.setTransform(por_fora)
        _tracar(p, escala.map(contorno), cor, 1.1 + 0.7 * perto)
    p.restore()


_PORTADORA = 17  # os dentes da portadora na largura do desenho
_REFERENCIA = 2 * math.pi * 1.25


def _cruzamento(a: float, b: float) -> float:
    """Onde a senoide cruza a portadora no meio dente de ``a`` a ``b`` (a portadora é uma reta de um extremo ao outro)."""
    sobe = round(2 * _PORTADORA * a) % 2 == 1  # do vale (-1) ao topo (1)
    x = (a + b) / 2
    for _ in range(4):
        alvo = 0.86 * math.sin(_REFERENCIA * x)
        x = a + (b - a) * ((alvo + 1) / 2 if sobe else (1 - alvo) / 2)
    return x


def desenhar_pwm(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """A portadora triangular contra a senoide, e os pulsos do inversor que saem da comparação."""
    u0 = (INSTANTES["pwm"] if parado else tempo) * 0.16
    eixo, alto = area.top() + area.height() * 0.33, area.height() * 0.22
    ligado, desligado = area.top() + area.height() * 0.68, area.top() + area.height() * 0.90

    def x_de(u: float) -> float:
        return area.left() + area.width() * (u - u0)

    primeiro = math.floor(u0 * 2 * _PORTADORA)
    dentes, pulsos = [], [(x_de(primeiro / (2 * _PORTADORA)), ligado if primeiro % 2 else desligado)]
    for k in range(primeiro, primeiro + 2 * _PORTADORA + 3):
        a = k / (2 * _PORTADORA)
        dentes.append((x_de(a), eixo + alto if k % 2 else eixo - alto))
        x = x_de(_cruzamento(a, a + 1 / (2 * _PORTADORA)))
        # No meio dente que desce, a senoide passa a ficar por cima: o pulso liga; no que sobe, desliga.
        de, para = (ligado, desligado) if k % 2 else (desligado, ligado)
        pulsos += [(x, de), (x, para)]
    senoide = [
        (area.left() + area.width() * i / 90, eixo - alto * 0.86 * math.sin(_REFERENCIA * (u0 + i / 90)))
        for i in range(91)
    ]
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    _tracar(p, _linha(dentes), _misturar(t.afundada, t.mudo, 0.75), 1.1)
    _com_halo(p, _linha(senoide), t.acento, 2.2, 8.0)
    # Os pulsos são retângulos: sem o antisserrilhado, cada borda cai num pixel inteiro.
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    traco, cor = 1.7, QColor(t.destaque)
    for (xa, ya), (xb, yb) in zip(pulsos, pulsos[1:], strict=False):
        if ya == ligado and yb == ligado and xb > xa:
            p.fillRect(QRectF(xa, ligado, xb - xa, desligado - ligado), _cor(t.destaque, 0.16))
        p.fillRect(QRectF(min(xa, xb), min(ya, yb), abs(xb - xa) + traco, abs(yb - ya) + traco), cor)
    p.restore()


def desenhar_trifasica(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """As três fases, e os três vetores que giram e as desenham."""
    tempo = INSTANTES["trifasica"] if parado else tempo
    w, raio = 2 * math.pi * 0.30, area.height() * 0.36
    centro = QPointF(area.left() + area.width() * 0.20, area.center().y())
    x0 = area.left() + area.width() * 0.40
    largura = area.right() - x0
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_cor(t.grade_forte), 1.0))
    p.drawEllipse(centro, raio, raio)
    p.drawLine(QPointF(x0, centro.y()), QPointF(area.right(), centro.y()))
    for k, cor in enumerate((t.acento, t.destaque, t.tracos[2])):
        fase = -2 * math.pi * k / 3
        onda = [
            (x0 + largura * i / 120, centro.y() - raio * math.sin(w * (tempo - i / 120 * 5.2) + fase))
            for i in range(121)
        ]
        p.setPen(QPen(QBrush(_que_some(cor, x0, x0 + largura, 0.12)), 2.0))
        p.drawPolyline(_linha(onda))
        ponta = QPointF(centro.x() + raio * math.cos(w * tempo + fase), centro.y() - raio * math.sin(w * tempo + fase))
        p.setPen(QPen(QColor(cor), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(centro, ponta)
        p.setPen(QPen(_cor(cor, 0.35), 1.0, Qt.PenStyle.DotLine))
        p.drawLine(ponta, QPointF(x0, ponta.y()))
        _brilho(p, ponta, 9.0, QColor(cor), 0.9)
    p.restore()


_FOSFORO_PONTOS, _FOSFORO_PASSO, _FOSFORO_GUARDA = 110, 0.08, 9
_FOSFORO_BASE = [
    math.sin(4 * math.pi * i / (_FOSFORO_PONTOS - 1)) + 0.18 * math.sin(12 * math.pi * i / (_FOSFORO_PONTOS - 1) + 0.4)
    for i in range(_FOSFORO_PONTOS)
]


@lru_cache(maxsize=1)
def _ruido() -> list[float]:
    sorteio = random.Random(11)
    return [sorteio.gauss(0.0, 0.045) for _ in range(4099)]


def _passada_do_fosforo(area: QRectF, k: int) -> QPolygonF:
    """A onda da passada ``k``: a mesma base, com outro ruído e a ondulação do conversor na metade positiva."""
    n, pontos = _FOSFORO_PONTOS, []
    ruido = _ruido()
    comeco, ciclos = (k * 157) % (len(ruido) - n), 23 + (k % 16) * 0.31
    for i, base in enumerate(_FOSFORO_BASE):
        u = 4 * math.pi * i / (n - 1)
        v = base + ruido[comeco + i]
        if (seno := math.sin(u)) > 0:
            v += 0.07 * seno * math.sin(ciclos * u + 1.7 * k)
        pontos.append((area.left() + area.width() * i / (n - 1), area.center().y() - v * area.height() * 0.33))
    return _linha(pontos)


class _Persistencia:
    """A tela de fósforo: cada passada nova entra por cima, e as velhas perdem o brilho."""

    def __init__(self) -> None:
        self.imagem = QImage()
        self.passo = -1

    def ate(self, passo: int, area: QRectF, escala: float, cor: QColor) -> QImage:
        largura, altura = math.ceil(area.width() * escala), math.ceil(area.height() * escala)
        if self.imagem.isNull() or not 0 <= passo - self.passo <= _FOSFORO_GUARDA:
            self.imagem = QImage(largura, altura, QImage.Format.Format_ARGB32_Premultiplied)
            self.imagem.fill(Qt.GlobalColor.transparent)
            self.passo = passo - _FOSFORO_GUARDA
        onde = QRectF(0, 0, area.width(), area.height())
        while self.passo < passo:
            self.passo += 1
            q = QPainter(self.imagem)
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            q.fillRect(self.imagem.rect(), QColor(0, 0, 0, 212))
            q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.scale(escala, escala)
            q.setPen(QPen(cor, 1.6))
            for k in (2 * self.passo, 2 * self.passo + 1):
                q.drawPolyline(_passada_do_fosforo(onde, k))
            q.end()
        return self.imagem


@lru_cache(maxsize=4)
def _persistencia(_largura: float, _altura: float, _escala: float, _cor_dela: str) -> _Persistencia:
    return _Persistencia()


def desenhar_fosforo(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """A persistência do osciloscópio digital: os ciclos se acumulam, e o ruído vira um brilho em volta da onda."""
    _grade(p, area, t)
    passo = int((INSTANTES["fosforo"] if parado else tempo) / _FOSFORO_PASSO)
    escala = _escala_de(p)
    tela = _persistencia(area.width(), area.height(), escala, t.acento)
    imagem = tela.ate(passo, area, escala, _cor(t.acento, 0.36))
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    p.drawImage(QRectF(area.left(), area.top(), imagem.width() / escala, imagem.height() / escala), imagem)
    n = _FOSFORO_PONTOS
    limpa = [
        (area.left() + area.width() * i / (n - 1), area.center().y() - v * area.height() * 0.33)
        for i, v in enumerate(_FOSFORO_BASE)
    ]
    p.setPen(QPen(_misturar(t.acento, "#ffffff" if t.escuro else "#000000", 0.5 if t.escuro else 0.3, 0.9), 1.2))
    p.drawPolyline(_linha(limpa))
    p.setPen(QPen(QColor(t.destaque), 1.0, Qt.PenStyle.DashLine))
    p.drawLine(QPointF(area.left(), area.center().y()), QPointF(area.right(), area.center().y()))
    p.restore()


_HARMONICOS_PONTOS, _HARMONICOS = 240, (1, 3, 5, 7, 9, 11)


@lru_cache(maxsize=len(_HARMONICOS))
def _seno_do_harmonico(ordem: int) -> list[float]:
    n = _HARMONICOS_PONTOS
    return [math.sin(2 * math.pi * 1.5 * ordem * i / (n - 1)) for i in range(n)]


def desenhar_harmonicos(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """Os harmônicos entram um a um, e a senoide vai virando a onda quadrada."""
    entraram = min(6.0, 1 + ((INSTANTES["harmonicos"] if parado else tempo) % 7.0) / 0.95)
    modulos = [suave(entraram - k) / ordem for k, ordem in enumerate(_HARMONICOS)]
    meio, alto = area.center().y(), area.height() * 0.30
    n, x0, largura = _HARMONICOS_PONTOS, area.left() + area.width() * 0.36, area.width() * 0.61
    soma = [0.0] * n
    for ordem, modulo in zip(_HARMONICOS, modulos, strict=True):
        if modulo > 0:
            soma = [s + modulo * seno for s, seno in zip(soma, _seno_do_harmonico(ordem), strict=True)]
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_cor(t.mudo, 0.35), 1.0, Qt.PenStyle.DashLine))
    quadrada, cima, baixo = [], meio - alto * 0.785, meio + alto * 0.785
    for k in range(3):  # três meios ciclos
        y = baixo if k % 2 else cima
        quadrada += [(x0 + largura * k / 3, y), (x0 + largura * (k + 1) / 3, y)]
    p.drawPolyline(_linha(quadrada))
    _com_halo(
        p, _linha([(x0 + largura * i / (n - 1), meio - alto * s) for i, s in enumerate(soma)]), t.acento, 2.3, 9.0
    )
    esquerda, passo, base = (
        area.left() + area.width() * 0.05,
        area.width() * 0.26 / 6,
        area.bottom() - area.height() * 0.16,
    )
    p.setPen(Qt.PenStyle.NoPen)
    for k, modulo in enumerate(modulos):
        altura = modulo * area.height() * 0.62
        p.setBrush(_cor(t.destaque if k == min(5, int(entraram - 1)) else t.acento, 0.9))
        p.drawRoundedRect(QRectF(esquerda + k * passo + 2, base - altura, passo - 6, altura), 2, 2)
    p.setPen(QPen(_cor(t.grade_forte), 1.0))
    p.drawLine(QPointF(esquerda, base), QPointF(esquerda + 6 * passo, base))
    p.restore()


def _as_trilhas() -> list[list[tuple[float, float]]]:
    """As nove trilhas da placa, em frações do desenho: saem da borda, dobram a 45 graus e chegam ao conversor."""
    sorteio, trilhas = random.Random(4), []
    for k in range(9):
        y, chegada, x = 0.12 + 0.095 * k, 0.29 + 0.053 * k, 0.10 + sorteio.random() * 0.13
        trilhas.append([(0.0, y), (x, y), (x + abs(chegada - y) * 0.62, chegada), (0.415, chegada)])
    return trilhas


_TRILHAS = _as_trilhas()


def _pintar_a_placa(p: QPainter, area: QRectF, t: Tema) -> None:
    """O que não se mexe: o cobre, os furos e o conversor."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cobre = QPen(QColor(t.borda_forte), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    for trilha in _TRILHAS:
        pontos = _na_area(area, trilha)
        p.setPen(cobre)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolyline(QPolygonF(pontos))
        p.setPen(QPen(QColor(t.borda_forte), 2.0))
        p.setBrush(QColor(t.afundada))
        p.drawEllipse(pontos[1], 3.2, 3.2)


def _pintar_o_conversor(p: QPainter, area: QRectF, t: Tema) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    chip = QRectF(*_canto_e_tamanho(area))
    p.setPen(QPen(QColor(t.acento), 1.4))
    p.setBrush(QColor(t.elevada))
    p.drawRoundedRect(chip, 5, 5)
    p.setPen(QPen(QColor(t.mudo), 2.0))
    for i in range(1, 8):
        y = chip.top() + chip.height() * i / 8
        p.drawLine(QPointF(chip.right(), y), QPointF(chip.right() + 6, y))
    fonte = QFont(FONTE_MONO)
    fonte.setPixelSize(12)
    p.setFont(fonte)
    p.setPen(QColor(t.texto2))
    p.drawText(chip, Qt.AlignmentFlag.AlignCenter, "ADC")


def _canto_e_tamanho(area: QRectF) -> tuple[float, float, float, float]:
    return (
        area.left() + 0.415 * area.width(),
        area.top() + 0.24 * area.height(),
        0.17 * area.width(),
        0.54 * area.height(),
    )


def _na_area(area: QRectF, pontos: list[tuple[float, float]]) -> list[QPointF]:
    return [QPointF(area.left() + x * area.width(), area.top() + y * area.height()) for x, y in pontos]


def desenhar_trilhas(p: QPainter, area: QRectF, t: Tema, tempo: float, parado: bool = False) -> None:
    """As trilhas da placa levam os pulsos até o conversor, e a onda sai dele."""
    tempo = INSTANTES["trilhas"] if parado else tempo
    p.save()
    _camada(p, area, ("placa", t), lambda q, onde: _pintar_a_placa(q, onde, t))
    for k, trilha in enumerate(_TRILHAS):
        pontos = _na_area(area, trilha)
        trechos = [QLineF(a, b) for a, b in zip(pontos, pontos[1:], strict=False)]
        medidas = [trecho.length() for trecho in trechos]
        total = sum(medidas)
        andou = ((tempo * 0.55 + k * 0.37) % 1.25) * total
        cor = QColor(t.destaque if k % 3 == 1 else t.acento)
        for atras, brilho in ((0, 1.0), (7, 0.5), (14, 0.22)):
            onde = andou - atras
            if not 0 < onde < total:
                continue
            i = 0
            while onde > medidas[i]:
                onde -= medidas[i]
                i += 1
            _brilho(p, trechos[i].pointAt(onde / medidas[i]), 9 - atras * 0.3, cor, brilho)
    _camada(p, area, ("conversor", t), lambda q, onde: _pintar_o_conversor(q, onde, t))
    x, _, largura, _ = _canto_e_tamanho(area)
    x0, n = x + largura + 10, 110
    onda = [
        (
            x0 + (area.right() - x0) * i / n,
            area.center().y()
            - area.height()
            * 0.27
            * (
                math.sin(2 * math.pi * (1.4 * i / n - tempo * 0.45))
                + 0.12 * math.sin(2 * math.pi * (17 * i / n - tempo * 2))
            ),
        )
        for i in range(n + 1)
    ]
    _com_halo(p, _linha(onda), t.acento, 2.1, 8.0)
    p.restore()


DESENHOS = {
    "espectro": desenhar_espectro,
    "ciclo": desenhar_ciclo,
    "lissajous": desenhar_lissajous,
    "fasores": desenhar_fasores,
    "cascata": desenhar_cascata,
    "relevo": desenhar_relevo,
    "pwm": desenhar_pwm,
    "trifasica": desenhar_trifasica,
    "fosforo": desenhar_fosforo,
    "harmonicos": desenhar_harmonicos,
    "trilhas": desenhar_trilhas,
}
INSTANTES = {
    "espectro": 1.6,
    "ciclo": 1.6,
    "lissajous": 1.6,
    "fasores": 2.3,
    "cascata": 6.0,
    "relevo": 6.4,
    "pwm": 1.4,
    "trifasica": 1.3,
    "fosforo": 2.0,
    "harmonicos": 3.6,
    "trilhas": 1.1,
}
"""O instante que mostra bem cada desenho: o quadro do movimento reduzido e o da miniatura parada."""


# ---------------------------------------------------------------------------
# O cartão
# ---------------------------------------------------------------------------


def _pintar_o_cartao(p: QPainter, inteiro: QRectF, t: Tema, versao: str) -> None:
    """O que não se mexe: a sombra, o fundo, o vão do desenho e a marca com a versão."""
    cartao = inteiro.adjusted(SOMBRA, SOMBRA, -SOMBRA, -SOMBRA)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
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
    area = area_do_desenho(cartao)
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


def _pintar_os_cantos(p: QPainter, inteiro: QRectF, t: Tema, versao: str) -> None:
    """O cartão em volta do vão arredondado: por cima do desenho, no lugar de um recorte, que é caro."""
    cartao = inteiro.adjusted(-LADO_DO_VAO, -TOPO_DO_VAO, LADO_DO_VAO, BASE_DO_VAO)
    _pintar_o_cartao(p, cartao.adjusted(-SOMBRA, -SOMBRA, SOMBRA, SOMBRA), t, versao)
    vao = QPainterPath()
    vao.addRoundedRect(inteiro, RAIO_DO_VAO, RAIO_DO_VAO)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    p.fillPath(vao, Qt.GlobalColor.black)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_cor(t.borda), 1.0))
    p.drawRoundedRect(inteiro, RAIO_DO_VAO, RAIO_DO_VAO)


def area_do_desenho(cartao: QRectF) -> QRectF:
    return cartao.adjusted(LADO_DO_VAO, TOPO_DO_VAO, -LADO_DO_VAO, -BASE_DO_VAO)


def pintar_o_desenho(p: QPainter, area: QRectF, t: Tema, estilo: str, tempo: float, parado: bool = False) -> None:
    """Só o desenho do ``estilo``, no fundo dele."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setClipRect(area)
    p.fillRect(area, QColor(t.afundada))
    DESENHOS.get(estilo, desenhar_ciclo)(p, area, t, tempo, parado)
    p.restore()


def pintar(p: QPainter, cartao: QRectF, t: Tema, estilo: str, tempo: float, versao: str, parado: bool = False) -> None:
    """O cartão inteiro em ``cartao``: a sombra, o fundo, o desenho do ``estilo`` e a marca com a versão."""
    area = area_do_desenho(cartao)
    p.save()
    inteiro = cartao.adjusted(-SOMBRA, -SOMBRA, SOMBRA, SOMBRA)
    _camada(p, inteiro, ("cartao", t, versao), lambda q, onde: _pintar_o_cartao(q, onde, t, versao))
    pintar_o_desenho(p, area, t, estilo, tempo, parado)
    _camada(p, area, ("cantos", t), lambda q, onde: _pintar_os_cantos(q, onde, t, versao))
    p.restore()


__all__ = [
    "DESENHOS",
    "INSTANTES",
    "SOMBRA",
    "area_do_desenho",
    "niveis_do_espectro",
    "onda_da_marca",
    "pintar",
    "pintar_o_desenho",
    "suave",
]
