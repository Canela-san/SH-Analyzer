"""As colunas da envoltória em pixels do dispositivo: uma por pixel, do mínimo ao máximo dela.

O motor de desenho do Qt trata cada pixel de uma linha vertical como um pedaço à parte, e a captura inteira numa tela a
200 % tem milhões deles. :func:`pintar_as_colunas` escolhe o jeito mais barato de pintar os mesmos pixels (medidos em
26/12/2026, com 2800 por 1400 pixels do dispositivo):

* **o polígono** (:func:`em_degraus`), um só, com o contorno em degraus de um pixel: o melhor com o contorno liso, porque
  ele custa pelos degraus;
* **a máscara** (:func:`_mascara`), uma imagem que o NumPy pinta comparando cada linha com o topo e a base das colunas:
  custa pela área, 6 ms na tela inteira, e as linhas chegam a 22;
* **as linhas**, uma por coluna: as melhores quando as colunas são curtas.
"""

from __future__ import annotations

import math

import numpy as np
from pyqtgraph import functions as fn
from pyqtgraph.Qt.internals import PrimitiveArray
from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPaintEngine, QPainter, QPainterPath, QPen

DEGRAUS_POR_PIXEL = 0.04
"""O polígono compensa enquanto o sobe e desce do contorno não passa disto da área das colunas."""
PREENCHIDO = 0.12
"""A máscara compensa quando as colunas pintam mais do que esta parte da área que ela cobre."""
PREENCHIDO_EM_RETANGULOS = 0.35
"""O mesmo para as colunas largas e opacas: os retângulos preenchem três vezes mais depressa que as linhas de um pixel (e
que os retângulos translúcidos)."""
FORA = 1 << 14
"""O que passa muito da tela é cortado: os números do rasterizador do Qt não vão além."""
LINHAS_POR_VEZ = 64
"""Quantas linhas da máscara por conta: cabem no cache do processador."""

_rascunho: QImage | None = None
"""A imagem da última máscara, para a próxima do mesmo tamanho: a memória nova custaria mais que a conta."""


def _entre(v: np.ndarray, menor: float, maior: float) -> np.ndarray:
    """O ``np.clip``, sem as conferências dele: são várias contas destas por traço e por quadro."""
    return np.minimum(np.maximum(v, menor), maior)


def _por_pixel(x, alto, baixo, passo: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """O pixel (o múltiplo de ``passo``) de cada coluna, a primeira linha dela e a seguinte à última. Duas colunas no mesmo
    pixel viram uma, de um extremo ao outro das duas."""
    coluna = np.floor(x / passo).astype(np.int64) * passo
    topo = np.floor(_entre(alto, -FORA, FORA))
    base = np.floor(_entre(baixo, -FORA, FORA)) + 1.0
    passos = coluna[1:] - coluna[:-1]
    if len(passos) and passos.min() <= 0:
        primeiras = np.flatnonzero(np.r_[True, passos > 0])
        topo, base = np.minimum.reduceat(topo, primeiras), np.maximum.reduceat(base, primeiras)
        coluna = coluna[primeiras]
    return coluna, topo, base


def _e_lisa(topo: np.ndarray, base: np.ndarray) -> bool:
    sobe_e_desce = float(np.abs(topo[1:] - topo[:-1]).sum() + np.abs(base[1:] - base[:-1]).sum())
    return sobe_e_desce <= DEGRAUS_POR_PIXEL * float((base - topo).sum())


def _degraus(coluna: np.ndarray, y: np.ndarray, fim: float) -> tuple[np.ndarray, np.ndarray]:
    muda = np.flatnonzero(y[1:] != y[:-1]) + 1
    x = np.empty(2 * len(muda) + 2)
    x[0], x[-1] = coluna[0], fim
    x[1:-1] = np.repeat(coluna[muda], 2)
    return x, np.repeat(np.concatenate([y[:1], y[muda]]), 2)


def em_degraus(coluna: np.ndarray, topo: np.ndarray, base: np.ndarray, passo: int = 1) -> QPainterPath:
    """O contorno das colunas (as do :func:`_por_pixel`) num polígono só, com pontos só onde ele muda de altura."""
    fim = float(coluna[-1] + passo)
    xs, ys = _degraus(coluna, topo, fim)
    volta_x, volta_y = _degraus(coluna, base, fim)
    xs, ys = np.concatenate([xs, volta_x[::-1]]), np.concatenate([ys, volta_y[::-1]])
    caminho = fn.arrayToQPath(xs, ys, connect="all", finiteCheck=False)
    caminho.closeSubpath()
    return caminho


def _imagem(largura: int, altura: int) -> QImage:
    global _rascunho
    if _rascunho is not None and (_rascunho.width(), _rascunho.height()) == (largura, altura):
        return _rascunho
    nova = QImage(largura, altura, QImage.Format.Format_ARGB32_Premultiplied)
    # Uma tira estreita (um cursor que passa) não tira a da tela inteira do lugar.
    if _rascunho is None or 4 * largura * altura > _rascunho.width() * _rascunho.height():
        _rascunho = nova
    return nova


def _linhas(p: QPainter, coluna, topo, base, cor: QColor, passo: int) -> None:
    if passo == 1:
        caneta = QPen(cor, 1.0)
        caneta.setCosmetic(True)
        caneta.setCapStyle(Qt.PenCapStyle.SquareCap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(caneta)
        ys = np.empty(2 * len(topo))
        ys[0::2], ys[1::2] = topo + 0.5, base - 0.5
        p.drawPath(fn.arrayToQPath(np.repeat(coluna + 0.5, 2), ys, connect="pairs", finiteCheck=False))
        return
    retangulos = PrimitiveArray(QRectF, 4)
    retangulos.resize(len(coluna))
    retangulos.ndarray()[:] = np.column_stack([coluna, topo, np.full(len(coluna), passo), base - topo])
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(cor)
    p.drawRects(*retangulos.drawargs())  # pyright: ignore[reportCallIssue, reportArgumentType] (o ponteiro do PyQtGraph)


def _mascara(p: QPainter, coluna, topo, base, cor: QColor, visivel: QRect, passo: int) -> None:
    x0, largura, altura = visivel.left(), visivel.width(), visivel.height()
    if passo > 1:
        coluna = (coluna[:, None] + np.arange(passo)).ravel()
        topo, base = np.repeat(topo, passo), np.repeat(base, passo)
    dentro = (coluna >= x0) & (coluna < x0 + largura)
    if not dentro.any():
        return
    # Sem coluna num pixel, o topo fica depois da base: nada a pintar nele.
    primeira, ultima = np.full(largura, altura, np.int16), np.full(largura, -1, np.int16)
    onde = coluna[dentro] - x0
    primeira[onde] = np.clip(topo[dentro] - visivel.top(), 0, altura)
    ultima[onde] = np.clip(base[dentro] - visivel.top() - 1, -1, altura - 1)
    de, ate = int(primeira.min()), int(ultima.max()) + 1
    if ate <= de:
        return
    alfa = cor.alpha()
    r, g, b = ((c * alfa + 127) // 255 for c in (cor.red(), cor.green(), cor.blue()))
    tinta = np.uint32(alfa << 24 | r << 16 | g << 8 | b)
    imagem = _imagem(largura, altura)
    pixels = np.frombuffer(imagem.bits(), np.uint32).reshape(altura, largura)
    abaixo, acima = np.empty((LINHAS_POR_VEZ, largura), bool), np.empty((LINHAS_POR_VEZ, largura), bool)
    for y in range(de, ate, LINHAS_POR_VEZ):
        n = min(LINHAS_POR_VEZ, ate - y)
        linhas = np.arange(y, y + n, dtype=np.int16)[:, None]
        np.greater_equal(linhas, primeira, out=abaixo[:n])
        np.less_equal(linhas, ultima, out=acima[:n])
        np.logical_and(abaixo[:n], acima[:n], out=abaixo[:n])
        np.multiply(abaixo[:n], tinta, out=pixels[y : y + n], dtype=np.uint32, casting="unsafe")
    p.drawImage(QPoint(x0, visivel.top() + de), imagem, QRect(0, de, largura, ate - de))


def _visivel(p: QPainter, coluna, topo, base, passo: int) -> QRect:
    """O que dá para ver das colunas: o recorte do ``p`` (ou o dispositivo inteiro), em pixels."""
    tudo = QRect(int(coluna[0]), int(topo.min()), int(coluna[-1] - coluna[0]) + passo, int(base.max() - topo.min()))
    if p.hasClipping():
        recorte = p.clipBoundingRect()
        x0, y0 = math.floor(recorte.left() + 1e-6), math.floor(recorte.top() + 1e-6)
        x1, y1 = math.ceil(recorte.right() - 1e-6), math.ceil(recorte.bottom() - 1e-6)
        return tudo.intersected(QRect(x0, y0, x1 - x0, y1 - y0))
    dispositivo = p.device()
    dpr = dispositivo.devicePixelRatioF()
    return tudo.intersected(QRect(0, 0, round(dispositivo.width() * dpr), round(dispositivo.height() * dpr)))


def pintar_as_colunas(
    p: QPainter, x: np.ndarray, alto: np.ndarray, baixo: np.ndarray, cor: QColor, passo: int = 1
) -> bool:
    """Pinta as colunas em ``x``, de ``alto`` a ``baixo`` (``alto <= baixo``: o y desce na tela) e de ``passo`` pixels de
    largura, com o ``p`` em pixels do dispositivo. ``False`` (e nada pintado) quando o desenho não vai para uma imagem na
    memória (o OpenGL, um PDF): lá, quem chama desenha uma linha por coluna."""
    motor = p.paintEngine()
    if motor is None or motor.type() != QPaintEngine.Type.Raster:
        return False
    ha = np.isfinite(alto) & np.isfinite(baixo)
    if not ha.all():
        x, alto, baixo = x[ha], alto[ha], baixo[ha]
    if not len(x):
        return True
    coluna, topo, base = _por_pixel(x, alto, baixo, passo)
    if coluna[-1] - coluna[0] == passo * (len(coluna) - 1) and ha.all() and _e_lisa(topo, base):
        p.fillPath(em_degraus(coluna, topo, base, passo), cor)
        return True
    visivel = _visivel(p, coluna, topo, base, passo)
    if visivel.isEmpty():
        return True
    de, ate = visivel.top(), visivel.bottom() + 1
    alturas = _entre(base, de, ate) - _entre(topo, de, ate)
    opaca = cor.alpha() == 255 and p.opacity() >= 1
    limite = PREENCHIDO_EM_RETANGULOS if passo > 1 and opaca else PREENCHIDO
    if alturas.sum() * passo > limite * visivel.width() * visivel.height():
        _mascara(p, coluna, topo, base, cor, visivel, passo)
    else:
        _linhas(p, coluna, topo, base, cor, passo)
    return True


__all__ = ["em_degraus", "pintar_as_colunas"]
