"""O pincel de um traço com aparência própria (docs/plan-v1.5.md, TRA-01 e TRA-03): a espessura, o tracejado, a opacidade,
os marcadores, a área, as hastes, a cor acima de um limite, o contorno e o nome na curva.

O traço de fábrica (1 px, contínuo) não passa por aqui: o ``TracoLOD`` o desenha direto, como sempre.

**A linha grossa sem o custo dela.** Uma polilinha de milhares de pontos com 3 px custa de 69 a 100 ms no QPainter. Aqui:

* **de perto,** a linha de 1 px, suavizada, vai para uma imagem, e a imagem é carimbada em volta (:func:`_engrossar`);
* **de longe,** cada coluna do mínimo ao máximo é alargada por um disco no NumPy (:func:`dilatar`) antes de pintar.

**O desenho fica guardado** numa imagem do tamanho da caixa: enquanto a janela não anda, repintar (o cursor, a mira, um
menu que fecha) é só copiar. Durante um arrasto, se o traço custa mais do que :data:`ORCAMENTO_MS`, o ``TracoLOD`` o
desenha fino e volta à aparência dele ao parar.

**Nenhum dado some por causa do estilo:** de longe, os vãos do tracejado ficam claros em vez de vazios, e "só pontos" pinta
a coluna inteira, que é o que os pontos fariam, uns por cima dos outros.
"""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING, NamedTuple

import numpy as np
from pyqtgraph import functions as fn
from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF, QTransform

from ..dados.aparencia_do_traco import (
    COM_MARCADORES,
    FOLGA_DO_CONTORNO,
    OPACIDADE_DA_AREA,
    AparenciaDoTraco,
    passo_dos_marcadores,
)
from ..dados.consulta import Amostras, Envoltoria
from ..tema.fontes import fonte_da_interface
from ..tema.tokens import TAMANHOS
from .colunas import pintar_as_colunas

if TYPE_CHECKING:
    from collections.abc import Callable

    import pyqtgraph as pg

    from .curva_com_pincel import CurvaComPincel
    from .traco_lod import TracoLOD

ORCAMENTO_MS = 7.0
"""Dos traços com pincel de um quadro, somados: com o resto dele (os eixos, a grade, os traços de fábrica), fica abaixo de
16 ms."""
PIXELS_POR_PONTO = 1000
"""Até um ponto para tantos pixels da imagem, o próprio QPainter engrossa a linha (6 µs por segmento, em pedaços); com mais,
sai mais barato carimbar a linha fina em volta de si mesma, que custa pela área da imagem."""
SEGMENTOS_POR_PEDACO = 8
INGREME = 4.0
"""Uma borda da envoltória que anda mais do que isto (px) de uma coluna para a outra é pintada em colunas: a suavização não
aparece numa linha tão em pé, e ela levava 140 ms na captura inteira a 200 %."""
OPACIDADE_DO_VAO = 0.3
FORMATO = QImage.Format.Format_ARGB32_Premultiplied


class Geometria(NamedTuple):
    """O traço em pixels do dispositivo, a partir do canto da imagem."""

    linhas: list[tuple[np.ndarray, np.ndarray]]  # de perto (ou o topo do espectro)
    colunas: tuple[np.ndarray, np.ndarray, np.ndarray] | None  # de longe: o x, o alto e o baixo de cada coluna
    zero: float  # o y do zero
    percorrido: float  # o comprimento da linha antes do primeiro ponto, para o tracejado não correr no arrasto
    origem: float  # o x do começo do sinal (o tracejado de longe anda com ele)


# ---------------------------------------------------------------------- as contas (sem o QPainter)


def dilatar(alto: np.ndarray, baixo: np.ndarray, raio: float) -> tuple[np.ndarray, np.ndarray]:
    """As colunas (do ``alto`` ao ``baixo``, com o y para baixo) alargadas por um disco de ``raio`` pixels. Uma coluna sem
    dados é um NaN, e só ganha o que as vizinhas espalham."""
    alto, baixo = np.where(np.isfinite(alto), alto, np.inf), np.where(np.isfinite(baixo), baixo, -np.inf)
    novo_alto, novo_baixo = alto - raio, baixo + raio
    for k in range(1, math.floor(raio) + 1):
        h = math.sqrt(raio * raio - k * k)
        if k >= len(alto):
            break
        np.minimum(novo_alto[k:], alto[:-k] - h, out=novo_alto[k:])
        np.minimum(novo_alto[:-k], alto[k:] - h, out=novo_alto[:-k])
        np.maximum(novo_baixo[k:], baixo[:-k] + h, out=novo_baixo[k:])
        np.maximum(novo_baixo[:-k], baixo[k:] + h, out=novo_baixo[:-k])
    return novo_alto, novo_baixo


def _borda_em_colunas(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """O alto e o baixo, em cada coluna, da linha que liga um ``y`` por coluna: até o meio do caminho para as vizinhas."""
    meios = (y[:-1] + y[1:]) / 2
    antes, depois = np.r_[y[0], meios], np.r_[meios, y[-1]]
    return np.fmin(np.fmin(antes, depois), y), np.fmax(np.fmax(antes, depois), y)


def no_cheio(x: np.ndarray, origem: float, padrao: list[float]) -> np.ndarray:
    """Quais ``x`` caem num trecho cheio do ``padrao`` (cheio, vão, cheio, vão..., em pixels), contado da ``origem``."""
    bordas = np.cumsum(padrao)
    fase = np.mod(x - origem, bordas[-1])
    return np.searchsorted(bordas, fase, side="right") % 2 == 0


def _degraus(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """O valor de cada amostra mantido até a seguinte (o que um conversor D/A daria)."""
    return np.repeat(x, 2)[1:], np.repeat(y, 2)[:-1]


# ---------------------------------------------------------------------- pintar


def _poligono(x: np.ndarray, y: np.ndarray) -> QPolygonF:
    poligono = fn.create_qpolygonf(len(x))
    pontos = fn.ndarray_from_qpolygonf(poligono)
    pontos[:, 0], pontos[:, 1] = x, y
    return poligono


def _aos_pedacos(q: QPainter, x: np.ndarray, y: np.ndarray) -> None:
    """A linha grossa e opaca em pedaços de poucos segmentos, que se encontram nas pontas redondas: a mesma imagem de uma
    linha só, de 3 a 9 vezes mais rápido (o motor de desenho do Qt cruza todos os segmentos de um contorno entre si)."""
    ha = np.isfinite(x) & np.isfinite(y)
    bordas = np.flatnonzero(np.diff(np.r_[False, ha, False]))
    for a, b in zip(bordas[::2], bordas[1::2], strict=True):  # um buraco nos dados corta a linha
        if b - a == 1:
            q.drawPoint(QPointF(float(x[a]), float(y[a])))
        for i in range(a, b - 1, SEGMENTOS_POR_PEDACO):
            fim = min(i + SEGMENTOS_POR_PEDACO + 1, b)
            q.drawPolyline(_poligono(x[i:fim], y[i:fim]))


def _caneta(cor: QColor, largura: float, redonda: bool = True) -> QPen:
    caneta = QPen(cor, largura)
    caneta.setCapStyle(Qt.PenCapStyle.RoundCap if redonda else Qt.PenCapStyle.FlatCap)
    caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return caneta


_RASCUNHOS: list[QImage] = []
"""As imagens já usadas, para as próximas: numa tela a 200 % cada uma tem 17 MB, e a primeira escrita em memória nova custa
10 ms (o sistema a entrega página por página); na já usada, 1 ms."""
RASCUNHOS_GUARDADOS = 3


def _imagem(tamanho: tuple[int, int]) -> QImage:
    imagem = next((i for i in _RASCUNHOS if (i.width(), i.height()) == tamanho), None)
    if imagem is None:
        imagem = QImage(*tamanho, FORMATO)
    else:
        _RASCUNHOS.remove(imagem)
        imagem.setDevicePixelRatio(1.0)
    imagem.fill(0)
    return imagem


def _devolver(imagem: QImage) -> None:
    """A imagem não serve mais a ninguém: fica para a próxima (as de outro tamanho saem)."""
    _RASCUNHOS[:] = [i for i in _RASCUNHOS if i.size() == imagem.size()][: RASCUNHOS_GUARDADOS - 1] + [imagem]


def _engrossar(imagem: QImage, largura: float) -> QImage:
    """A imagem de uma linha de 1 px com ``largura`` px: ela carimbada em volta de si mesma. Cada volta carimba a de antes
    já engrossada, com um raio que dobra: 9 cópias por volta, e não uma por pixel da borda."""
    tem = 1.0
    while largura - tem > 0.4:
        raio = min((largura - tem) / 2, max(tem / 1.4, 1.0))
        diagonal = raio * math.sqrt(0.5)
        lugares = [(0.0, 0.0), (raio, 0.0), (-raio, 0.0), (0.0, raio), (0.0, -raio)]
        if raio >= 1.4:
            lugares += [(a * diagonal, b * diagonal) for a in (-1, 1) for b in (-1, 1)]
        nova = _imagem((imagem.width(), imagem.height()))
        q = QPainter(nova)
        for dx, dy in lugares:
            q.drawImage(QPointF(round(dx), round(dy)) if raio >= 1 else QPointF(dx, dy), imagem)
        q.end()
        _devolver(imagem)
        imagem, tem = nova, tem + 2 * raio
    return imagem


def _tracejar(x: np.ndarray, y: np.ndarray, padrao: list[float], percorrido: float) -> QPainterPath:
    """A polilinha só nos trechos cheios do ``padrao``, medido ao longo dela a partir de ``percorrido`` pixels. O do
    QPainter não serve: na linha de 1 px ele mede pelo eixo maior de cada segmento, e o tracejado correria no arrasto."""
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))]) + percorrido
    bordas, periodo = np.cumsum(padrao), float(np.sum(padrao))
    voltas = np.arange(math.floor(s[0] / periodo), math.floor(s[-1] / periodo) + 1) * periodo
    cortes = (voltas[:, None] + bordas).ravel()
    todos = np.union1d(s, cortes[(cortes > s[0]) & (cortes < s[-1])])
    if len(todos) < 2:
        return QPainterPath()
    liga = np.zeros(len(todos), dtype=np.int32)
    liga[:-1] = no_cheio((todos[:-1] + todos[1:]) / 2, 0.0, padrao)
    return fn.arrayToQPath(np.interp(todos, s, x), np.interp(todos, s, y), connect=liga)  # pyright: ignore[reportArgumentType]


class PincelDoTraco:
    """Desenha um :class:`TracoLOD` com a ``aparencia``. ``fundo``: a cor do contorno."""

    def __init__(self, aparencia: AparenciaDoTraco, cor: QColor, fundo: QColor):
        self.aparencia, self.cor, self.fundo = aparencia, QColor(cor), QColor(fundo)
        self.custo_ms = 0.0  # o do último desenho inteiro
        self._guardada: tuple[tuple, QImage, QPointF] | None = None
        self._ancora: tuple | None = None  # (a escala, os índices, o comprimento até cada um) do último tracejado

    @property
    def margem_px(self) -> float:
        """Quanto o desenho passa dos dados, para cada lado."""
        a = self.aparencia
        marcador = a.tamanho / 2 + 1 if a.desenho in COM_MARCADORES else 0.0
        return max(a.espessura / 2 + (FOLGA_DO_CONTORNO if a.contorno else 0.0), marcador) + 1.0

    # ------------------------------------------------------------------ o quadro

    def pintar(self, p: QPainter, item: TracoLOD) -> None:
        """O traço (sem o nome), da imagem guardada ou desenhado agora."""
        self._pintar_guardando(p, item, item.recalculos, lambda *lugar: self._compor(item, *lugar))

    def pintar_a_curva(self, p: QPainter, item: pg.GraphicsObject, x, y, versao: int) -> None:
        """Uma polilinha dada, nas unidades do ``item`` (o espectro na frequência logarítmica); o tracejado segue o x."""

        def compor(t: QTransform, dpr: float, canto: tuple[int, int], tamanho: tuple[int, int]) -> QImage:
            origem = t.dx() * dpr - canto[0]
            px, py = np.asarray(x) * t.m11() * dpr + origem, np.asarray(y) * t.m22() * dpr + t.dy() * dpr - canto[1]
            imagem, a = _imagem(tamanho), self.aparencia
            if a.contorno:
                larga = (a.espessura + 2 * FOLGA_DO_CONTORNO) * dpr
                self._pintar_a_linha(imagem, px, py, self.fundo, larga, None, origem)
            self._pintar_a_linha(imagem, px, py, self.cor, a.espessura * dpr, None, origem)
            return imagem

        self._pintar_guardando(p, item, versao, compor)

    def _pintar_guardando(
        self, p: QPainter, item: pg.GraphicsObject, versao: int, compor: Callable[..., QImage]
    ) -> None:
        t, dispositivo = p.transform(), p.device()
        dpr = dispositivo.devicePixelRatioF() if dispositivo is not None else 1.0
        caixa = self._caixa(item, t)
        if caixa is None:
            return
        # O canto num pixel inteiro do dispositivo: a imagem é copiada pixel a pixel, sem borrar.
        x0, y0 = math.floor(caixa.left() * dpr), math.floor(caixa.top() * dpr)
        tamanho = (math.ceil(caixa.right() * dpr) - x0, math.ceil(caixa.bottom() * dpr) - y0)
        chave = (versao, t.m11(), t.m22(), t.dx(), t.dy(), x0, y0, tamanho, dpr)
        if self._guardada is None or self._guardada[0] != chave:
            comeco = time.perf_counter()
            if self._guardada is not None:
                _devolver(self._guardada[1])
                self._guardada = None
            imagem = compor(t, dpr, (x0, y0), tamanho)
            imagem.setDevicePixelRatio(dpr)
            self._guardada = (chave, imagem, QPointF(x0 / dpr, y0 / dpr))
            self.custo_ms = (time.perf_counter() - comeco) * 1e3
        _chave, imagem, canto = self._guardada
        p.save()
        p.resetTransform()
        p.setOpacity(p.opacity() * self.aparencia.opacidade)
        p.drawImage(canto, imagem)
        p.restore()

    @staticmethod
    def _caixa(item: pg.GraphicsObject, t: QTransform) -> QRectF | None:
        vb = item.getViewBox()
        if vb is None:
            return None
        visivel = item.mapRectFromView(vb.viewRect())
        if visivel is None:
            return None
        caixa = t.mapRect(visivel.normalized())
        return caixa if 1 <= caixa.width() < 1e5 and 1 <= caixa.height() < 1e5 else None

    def _compor(self, item: TracoLOD, t: QTransform, dpr: float, canto: tuple[int, int], tamanho) -> QImage:
        a = self.aparencia
        g = self._geometria(item, t, dpr, canto)
        imagem = _imagem(tamanho)
        if a.desenho == "area":
            self._pintar_a_area(imagem, g)
        elif item.ciclos is not None and a.desenho != "envoltoria" and not a.tracejado:
            x, um, outro, opacidade = item.ciclos
            x = x * t.m11() * dpr + t.dx() * dpr - canto[0]
            um, outro = ((v * t.m22() + t.dy()) * dpr - canto[1] for v in (um, outro))
            self._pintar_colunas(imagem, x, np.minimum(um, outro), np.maximum(um, outro), self.cor, opacidade)
        self._nucleo(imagem, g, self.cor, a.espessura * dpr)
        if a.desenho in COM_MARCADORES:
            self._pintar_os_marcadores(imagem, item, t, dpr, canto)
        elif item._pontos and a.desenho == "linha":  # bem de perto, as amostras, como no traço de fábrica
            q = QPainter(imagem)
            q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            q.setPen(_caneta(self.cor, (a.espessura + 3.0) * dpr))
            for x, y in g.linhas:
                q.drawPoints(_poligono(x, y))
            q.end()
        if a.limite is not None:
            self._recolorir(imagem, item, t, dpr, canto)
        if a.contorno:
            por_baixo = _imagem(tamanho)
            self._nucleo(por_baixo, g, self.fundo, (a.espessura + 2 * FOLGA_DO_CONTORNO) * dpr)
            q = QPainter(por_baixo)
            q.drawImage(0, 0, imagem)
            q.end()
            _devolver(imagem)
            return por_baixo
        return imagem

    # ------------------------------------------------------------------ a geometria, em pixels do dispositivo

    def _geometria(self, item: TracoLOD, t: QTransform, dpr: float, canto: tuple[int, int]) -> Geometria:
        c = item.consulta
        mx, cx, my, cy = t.m11() * dpr, t.dx() * dpr - canto[0], t.m22() * dpr, t.dy() * dpr - canto[1]
        zero, origem = cy, item._t0 * mx + cx
        if isinstance(c, Envoltoria):
            x = (item._origem + (c.bordas[:-1] + c.bordas[1:] - 1) / (2 * item._taxa)) * mx + cx
            minimos, maximos = item.colunas_ligadas()
            um, outro = minimos * my + cy, maximos * my + cy
            colunas = (x, np.minimum(um, outro), np.maximum(um, outro))
            topo = item.faixa_translucida is not None  # o espectro: a faixa e a linha dos máximos
            linhas = [(x, outro)] if topo else [(x, colunas[1]), (x, colunas[2])] if self._so_bordas else []
            return Geometria(linhas, colunas, zero, 0.0, origem)
        linhas, percorrido = [], 0.0
        if isinstance(c, Amostras):
            for xs, ys in item._linhas:
                x, y = xs * mx + cx, ys * my + cy
                linhas.append(_degraus(x, y) if self.aparencia.desenho == "degraus" else (x, y))
            if self.aparencia.tracejado and len(c):
                percorrido = self._ate_o_primeiro(c, my, mx / item._taxa)
        return Geometria(linhas, None, zero, percorrido, origem)

    @property
    def _so_bordas(self) -> bool:
        return self.aparencia.desenho == "envoltoria"

    def _ate_o_primeiro(self, c: Amostras, my: float, mx: float) -> float:
        """O comprimento da linha até a primeira amostra visível, contado de uma amostra fixa: no arrasto, cada traço do
        tracejado continua no lugar dele do sinal. ``mx``: os pixels de uma amostra à outra."""
        indices, valores = np.asarray(c.indices, dtype=np.int64), np.nan_to_num(np.asarray(c.valores, dtype=float))
        dx, dy = np.diff(indices) * mx, np.abs(np.diff(valores)) * abs(my)
        passos = dx + dy if self.aparencia.desenho == "degraus" else np.hypot(dx, dy)
        ate_aqui = np.concatenate([[0.0], np.cumsum(passos)])
        escala, antes = (mx, my), 0.0
        if self._ancora is not None and np.allclose(self._ancora[0], escala, rtol=1e-6, atol=0.0):
            _, outros, deles = self._ancora
            comum = max(int(indices[0]), int(outros[0]))
            if comum <= min(int(indices[-1]), int(outros[-1])):
                antes = float(deles[comum - outros[0]] - ate_aqui[comum - indices[0]])
        self._ancora = (escala, indices, ate_aqui + antes)
        return antes

    # ------------------------------------------------------------------ o desenho

    def _nucleo(self, imagem: QImage, g: Geometria, cor: QColor, largura: float) -> None:
        """A linha (ou as colunas) com a ``cor`` e a ``largura``, em pixels do dispositivo."""
        a = self.aparencia
        if g.colunas is not None:
            x, alto, baixo = g.colunas
            if g.linhas:  # o espectro e a envoltória: a faixa clara e as linhas das bordas
                self._pintar_colunas(imagem, x, alto, baixo, cor, OPACIDADE_DA_AREA)
                for xs, ys in g.linhas:
                    if len(ys) > 1 and not a.tracejado and np.nanmean(np.abs(np.diff(ys))) > INGREME:
                        em_colunas = dilatar(*_borda_em_colunas(ys), max((largura - 1) / 2, 0.5))
                        self._pintar_colunas(imagem, xs, *em_colunas, cor, 1.0)
                    else:
                        self._pintar_a_linha(imagem, xs, ys, cor, largura, None, g.origem)
                return
            if a.desenho == "hastes":
                alto, baixo = np.minimum(alto, g.zero), np.maximum(baixo, g.zero)
            larga = max(largura, a.tamanho * largura / a.espessura) if a.desenho == "pontos" else largura
            alto, baixo = dilatar(alto, baixo, max((larga - 1) / 2, 0.5))
            if padrao := self._padrao_em_px(largura):
                cheio = no_cheio(x, g.origem, padrao)
                vao = np.where(cheio, np.nan, alto)
                self._pintar_colunas(imagem, x, vao, baixo, cor, OPACIDADE_DO_VAO)
                alto = np.where(cheio, alto, np.nan)
            self._pintar_colunas(imagem, x, alto, baixo, cor, 1.0)
            return
        if a.desenho == "pontos":
            return
        for x, y in g.linhas:
            if a.desenho == "hastes":
                zeros = np.full(len(x), g.zero)
                self._pintar_colunas(imagem, x, np.minimum(y, zeros), np.maximum(y, zeros), cor, 1.0, largura)
            else:
                self._pintar_a_linha(imagem, x, y, cor, largura, g.percorrido)

    def _padrao_em_px(self, largura: float) -> list[float]:
        return [v * max(largura, 1.0) for v in self.aparencia.tracejado]

    @staticmethod
    def _pintar_colunas(imagem: QImage, x, alto, baixo, cor: QColor, opacidade: float, largura: float = 1.0) -> None:
        """Uma linha vertical por coluna, sem suavizar: cada uma pinta os pixels dela e não borra as vizinhas."""
        ha = np.isfinite(alto) & np.isfinite(baixo) & (baixo >= alto)
        if not ha.any():
            return
        if largura <= 1.0:
            tinta = QColor(cor)
            tinta.setAlphaF(cor.alphaF() * opacidade)
            q = QPainter(imagem)
            pintar_as_colunas(q, x[ha], alto[ha], baixo[ha], tinta)
            q.end()
            return
        y = np.empty(2 * int(ha.sum()))
        y[0::2], y[1::2] = alto[ha], np.maximum(baixo[ha], alto[ha] + 1.0)
        np.clip(y, -8.0, imagem.height() + 8.0, out=y)
        q = QPainter(imagem)
        q.setPen(_caneta(cor, largura, redonda=False))
        q.setOpacity(opacidade)
        q.drawPath(fn.arrayToQPath(np.repeat(x[ha], 2), y, connect="pairs", finiteCheck=False))
        q.end()

    def _pintar_a_linha(
        self, imagem: QImage, x, y, cor: QColor, largura: float, percorrido: float | None, origem: float = 0.0
    ) -> None:
        """A linha de ``largura`` px. ``percorrido``: o comprimento antes do primeiro ponto (o tracejado segue a linha);
        ``None``: o tracejado segue o x."""
        padrao = self._padrao_em_px(largura)
        if percorrido is None and padrao:
            y = np.where(no_cheio(np.asarray(x), origem, padrao), y, np.nan)
            padrao = []
        fina = largura <= 1.0 or len(x) * PIXELS_POR_PONTO > imagem.width() * imagem.height()
        carimbar = fina and largura > 1.0
        alvo = _imagem((imagem.width(), imagem.height())) if carimbar else imagem
        q = QPainter(alvo)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        q.setPen(_caneta(cor, 1.0 if fina else largura, redonda=not padrao))
        if padrao:
            engorda = largura - 1.0 if carimbar else 0.0  # o carimbo alarga também as pontas de cada traço
            padrao = [max(v + (engorda if k % 2 else -engorda), 0.5) for k, v in enumerate(padrao)]
            q.drawPath(_tracejar(np.asarray(x), np.asarray(y), padrao, (percorrido or 0.0) - engorda / 2))
        elif not fina and cor.alpha() == 255:
            _aos_pedacos(q, np.asarray(x), np.asarray(y))
        elif np.isfinite(y).all():
            q.drawPolyline(_poligono(x, y))
        else:
            q.drawPath(fn.arrayToQPath(np.asarray(x), np.asarray(y), connect="finite"))
        q.end()
        if carimbar:
            grossa = _engrossar(alvo, largura)
            q = QPainter(imagem)
            q.drawImage(0, 0, grossa)
            q.end()
            _devolver(grossa)

    def _pintar_a_area(self, imagem: QImage, g: Geometria) -> None:
        """Do traço ao zero, uma coluna por pixel."""
        if g.colunas is not None:
            x, alto, baixo = g.colunas
            alto, baixo = np.minimum(alto, g.zero), np.maximum(baixo, g.zero)
            self._pintar_colunas(imagem, x, alto, baixo, self.cor, OPACIDADE_DA_AREA)
            return
        for xs, ys in g.linhas:
            a, b = max(math.floor(xs[0]), 0), min(math.ceil(xs[-1]), imagem.width())
            if b <= a or len(xs) < 2:
                continue
            x = np.arange(a, b) + 0.5
            y = np.interp(x, xs, ys)
            self._pintar_colunas(imagem, x, np.minimum(y, g.zero), np.maximum(y, g.zero), self.cor, OPACIDADE_DA_AREA)

    def _pintar_os_marcadores(self, imagem: QImage, item: TracoLOD, t: QTransform, dpr: float, canto) -> None:
        a, c = self.aparencia, item.consulta
        por_amostra = abs(t.m11()) * dpr / item._taxa
        if a.desenho != "linha_e_pontos" and isinstance(c, Envoltoria):
            return  # de longe, as colunas já são os pontos (e as hastes) uns por cima dos outros
        espaco = a.espacamento * dpr
        if a.desenho == "linha_e_pontos":
            espaco = max(espaco, 2 * a.tamanho * dpr)
        elif a.desenho == "hastes":
            espaco = max(espaco, a.tamanho * dpr)
        passo = passo_dos_marcadores(por_amostra, espaco)
        x, y = item.de_tantas_em_tantas(passo)
        if not len(x):
            return
        x = x * t.m11() * dpr + t.dx() * dpr - canto[0]
        y = y * t.m22() * dpr + t.dy() * dpr - canto[1]
        q = QPainter(imagem)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lado = a.tamanho * dpr
        if a.marcador == "circulo":
            q.setPen(_caneta(self.cor, lado))
            q.drawPoints(_poligono(x, y))
        else:
            carimbo = _marcador(a.marcador, lado, self.cor)
            meio = carimbo.width() / 2
            for px, py in zip((x - meio).round().tolist(), (y - meio).round().tolist()):
                q.drawImage(QPointF(px, py), carimbo)
        q.end()

    def _recolorir(self, imagem: QImage, item: TracoLOD, t: QTransform, dpr: float, canto) -> None:
        """O que passa do limite troca de cor, sem outro desenho: a cor nova entra só onde já há tinta."""
        a = self.aparencia
        assert a.limite is not None

        def na_imagem(valor: float) -> float:
            return min(max(valor * t.m22() * dpr + t.dy() * dpr - canto[1], -1e6), 1e6)

        q = QPainter(imagem)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        faixas = [(na_imagem(a.limite), -1.0)]
        if a.dos_dois_lados:
            faixas.append((na_imagem(-a.limite), 1.0))
        cima = 1.0 if t.m22() < 0 else -1.0  # com o Y invertido, acima do limite é para baixo
        for y, lado in faixas:
            para_cima = lado * cima < 0
            alto, baixo = (0, round(y)) if para_cima else (round(y), imagem.height())
            q.fillRect(QRect(0, alto, imagem.width(), baixo - alto), QColor(a.cor_do_limite))
        q.end()

    # ------------------------------------------------------------------ o nome na curva

    def pintar_o_nome(self, p: QPainter, item: TracoLOD | CurvaComPincel, ponta: QPointF | None) -> None:
        """O nome do traço na ``ponta`` direita da curva, acima dela."""
        t = p.transform()
        caixa = self._caixa(item, t)
        if ponta is None or caixa is None or not item.nome:
            return
        onde = t.map(ponta)
        fonte = fonte_da_interface(TAMANHOS["secundario"])
        r = QFontMetricsF(fonte).boundingRect(item.nome)
        r = QRectF(0, 0, r.width() + 8, r.height() + 2)
        r.moveBottomRight(QPointF(min(onde.x(), caixa.right()) - 6, onde.y() - self.margem_px - 3))
        r.translate(max(0.0, caixa.left() + 4 - r.left()), max(0.0, caixa.top() + 4 - r.top()))
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        placa = QColor(self.fundo)
        placa.setAlphaF(0.8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(placa)
        p.drawRoundedRect(r, 3, 3)
        p.setFont(fonte)
        p.setPen(self.cor)
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), item.nome)
        p.restore()


def caminho_do_marcador(forma: str, lado: float) -> tuple[QPainterPath, bool]:
    """O marcador centrado no zero, e se ele é cheio (o x e o mais são só riscos)."""
    r, caminho = lado / 2, QPainterPath()
    if forma == "circulo":
        caminho.addEllipse(QPointF(0, 0), r, r)
    elif forma == "quadrado":
        caminho.addRect(QRectF(-r * 0.89, -r * 0.89, 1.78 * r, 1.78 * r))
    elif forma == "losango":
        caminho.addPolygon(QPolygonF([QPointF(0, -r), QPointF(r, 0), QPointF(0, r), QPointF(-r, 0)]))
        caminho.closeSubpath()
    elif forma == "triangulo":
        caminho.addPolygon(QPolygonF([QPointF(0, -r), QPointF(r, 0.8 * r), QPointF(-r, 0.8 * r)]))
        caminho.closeSubpath()
    else:
        d = r * 0.8
        riscos = [((-d, -d), (d, d)), ((-d, d), (d, -d))] if forma == "x" else [((-r, 0), (r, 0)), ((0, -r), (0, r))]
        for de, ate in riscos:
            caminho.moveTo(*de)
            caminho.lineTo(*ate)
        return caminho, False
    return caminho, True


def _marcador(forma: str, lado: float, cor: QColor) -> QImage:
    """O marcador numa imagem pequena, para carimbar."""
    n = 2 * math.ceil(lado / 2 + 1) + 1
    imagem = _imagem((n, n))
    q = QPainter(imagem)
    q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    q.translate(n / 2, n / 2)
    caminho, cheio = caminho_do_marcador(forma, lado)
    if cheio:
        q.fillPath(caminho, cor)
    else:
        q.strokePath(caminho, _caneta(cor, max(1.0, lado / 5)))
    q.end()
    return imagem


__all__ = ["ORCAMENTO_MS", "PincelDoTraco", "caminho_do_marcador", "dilatar", "no_cheio", "passo_dos_marcadores"]
