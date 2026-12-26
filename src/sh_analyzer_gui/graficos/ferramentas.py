"""As ferramentas comuns a todos os gráficos de uma vista (docs/gui-plano-v1.1.md, B.4, B.6 e B.7).

:class:`FerramentasDosGraficos` liga, nos gráficos de uma vista (um ``PlotItem`` por caixa; a vista de tempo tem
vários), as funções que só mexem na caixa e por isso valem em qualquer gráfico, com a mesma tecla em todos:

* **Grade (G):** a grade de leitura (``grafico/grade_de_leitura.py``): desligada, as linhas horizontais, e as
  verticais também.
  O G passa pelos três estados; o menu do botão escolhe um. Vai para o projeto com a vista.
* **Valores (V):** o número sob o mouse, em cada curva da caixa (a mais perto na coluna do mouse), na imagem (o valor
  da célula) e nas barras (a altura da barra). A vista pode dar a sua leitura (``ler``): a de tempo dá o mínimo e o
  máximo da coluna e, de perto, a amostra.
* **Ajustar (F), Voltar o zoom (Backspace) e Zoom em caixa (Z),** para as vistas que não têm os seus.
* **As setas andam o gráfico** (10 % da faixa; com Shift, 50 %), como o arrasto com o botão do meio, para quem não
  tem esse botão (os notebooks). Antes, a vista anda o que estiver escolhido (``andar``: um cursor, uma anotação); o
  Esc solta, e as setas voltam a andar o gráfico. **+ e −** aproximam e afastam o x no centro; com Alt, só o Y.

Andam e aproximam a caixa em que o mouse passou por último (sem nenhuma, a primeira). As teclas valem com o foco na
vista (o clique no gráfico dá o foco).
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QKeyCombination, QObject, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence
from PySide6.QtWidgets import QMenu, QWidget
from shiboken6 import isValid

from ..componentes.numeros import decimal, formatar_si
from ..graficos.escalas import CaixaComEscalas
from ..tema.aplicar import aparencia
from ..tema.icones import IconeDoTema
from ..tema.tokens import Tema
from ..utilidades_do_qt import so_na_tela
from .grade_de_leitura import COMPLETA, DESLIGADA, HORIZONTAIS, MODOS, GradeDeLeitura
from .saltos import saltar
from .traco_lod import TracoLOD

PASSO, PASSO_DO_CTRL, PASSO_GRANDE = 0.05, 0.1, 0.5
"""O quanto as setas andam o gráfico, em frações da faixa visível: a seta sozinha, com o Ctrl e com o Shift."""
FATOR_DO_ZOOM = 0.8
PARADA_DO_HISTORICO_MS = 400
MAXIMO_DO_HISTORICO = 50
ALCANCE_DOS_VALORES_PX = 40  # um ponto solto (o XY, a dispersão) só é lido se estiver perto do mouse


@dataclass(frozen=True)
class Leitura:
    """Um valor lido sob o mouse: onde marcar (nas unidades da caixa), o texto e a cor (a da curva)."""

    x: float
    y: float
    texto: str
    cor: QColor | None = None


def unidade_do_eixo(eixo: pg.AxisItem) -> str:
    return str(getattr(eixo, "labelUnits", "") or "")


def valor_no_eixo(eixo: pg.AxisItem, v: float) -> float:
    """O número que o eixo escreve para a posição ``v`` da caixa (o log desfeito, a escala própria desfeita)."""
    if getattr(eixo, "logMode", False):
        return 10.0**v
    k, c = getattr(eixo, "conversao", (1.0, 0.0))
    return (v - c) / k


def texto_no_eixo(eixo: pg.AxisItem, v: float) -> str:
    return formatar_si(valor_no_eixo(eixo, v), unidade_do_eixo(eixo))


def _cor_do_item(item) -> QColor | None:
    """A cor da caneta da curva (ou do pincel dos pontos), para o ponto marcado nela."""
    opcoes = getattr(item, "opts", None) or {}
    for chave, fazer in (("pen", pg.mkPen), ("symbolBrush", pg.mkBrush), ("brush", pg.mkBrush)):
        valor = opcoes.get(chave)
        if valor is None:
            continue
        try:
            return QColor(fazer(valor).color())
        except Exception:  # o PyQtGraph aceita muita coisa; o que ele não aceita, passa para a próxima chave
            logging.getLogger(__name__).debug("a cor %r (%s) não serve", valor, chave, exc_info=True)
            continue
    return None


def _na_curva(xs: np.ndarray, ys: np.ndarray, x: float, y: float, px: float, py: float) -> int | None:
    """O índice do ponto da curva a ler: na coluna do mouse se o x cresce (uma curva no tempo, um espectro), ou o mais
    perto na tela (o XY), só se estiver a menos de :data:`ALCANCE_DOS_VALORES_PX`."""
    n = len(xs)
    if n == 0:
        return None
    if n > 1 and xs[0] <= xs[-1] and (n < 3 or xs[n // 2] <= xs[-1]) and np.all(np.diff(xs[:: max(1, n // 64)]) >= 0):
        i = int(np.clip(np.searchsorted(xs, x), 0, n - 1))
        if i > 0 and abs(xs[i - 1] - x) < abs(xs[i] - x):
            i -= 1
        return i if math.isfinite(ys[i]) else None
    d = np.hypot((xs - x) / max(px, 1e-300), (ys - y) / max(py, 1e-300))
    d[~np.isfinite(d)] = np.inf
    i = int(np.argmin(d))
    return i if d[i] <= ALCANCE_DOS_VALORES_PX else None


def leituras_padrao(plot: pg.PlotItem, x: float, y: float) -> list[Leitura]:
    """O que :class:`FerramentasDosGraficos` lê sob o mouse sem a leitura da vista (ver o começo do arquivo)."""
    vb = plot.getViewBox()
    eixo_x, eixo_y = plot.getAxis("bottom"), plot.getAxis("left")
    px, py = vb.viewPixelSize()
    saida: list[Leitura] = []
    for item in list(vb.addedItems):
        if not item.isVisible() or getattr(item, "sem_valores", False):
            continue
        if isinstance(item, TracoLOD):
            leitura = leitura_do_traco(item, x, eixo_x, eixo_y)
        elif isinstance(item, (pg.PlotDataItem, pg.PlotCurveItem, pg.ScatterPlotItem)):
            leitura = _leitura_da_curva(item, x, y, px, py, eixo_x, eixo_y)
        elif isinstance(item, pg.BarGraphItem):
            leitura = _leitura_da_barra(item, x, eixo_x, eixo_y)
        elif isinstance(item, pg.ImageItem) and item.image is not None:
            leitura = leitura_da_imagem(item, x, y, eixo_x, eixo_y)
        else:
            continue
        if leitura is not None:
            saida.append(leitura)
    return saida


def _leitura_da_curva(item, x: float, y: float, px: float, py: float, eixo_x, eixo_y) -> Leitura | None:
    xs, ys = item.getData()
    if xs is None or ys is None or not len(xs):
        return None
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    i = _na_curva(xs, ys, x, y, px, py)
    if i is None:
        return None
    nome = item.name() if hasattr(item, "name") and item.name() else ""
    texto = f"{texto_no_eixo(eixo_x, xs[i])}  {texto_no_eixo(eixo_y, ys[i])}"
    return Leitura(float(xs[i]), float(ys[i]), f"{nome}: {texto}" if nome else texto, _cor_do_item(item))


def _leitura_da_barra(item: pg.BarGraphItem, x: float, eixo_x, eixo_y) -> Leitura | None:
    """A barra de cima de ``x``."""
    o = item.opts
    xs = np.atleast_1d(np.asarray(o.get("x") if o.get("x") is not None else o.get("x0"), dtype=float))
    alturas = np.atleast_1d(np.asarray(o.get("height", 0.0), dtype=float))
    larguras = np.broadcast_to(np.asarray(o.get("width", 1.0), dtype=float), xs.shape)
    dentro = np.nonzero(np.abs(xs - x) <= larguras / 2)[0]
    if not len(dentro):
        return None
    i = int(dentro[0])
    altura = float(np.broadcast_to(alturas, xs.shape)[i])
    return Leitura(float(xs[i]), altura, f"{texto_no_eixo(eixo_x, xs[i])}  {texto_no_eixo(eixo_y, altura)}")


def leitura_do_traco(
    item: TracoLOD, x: float, eixo_x, eixo_y, nome: str = "", unidade: str | None = None
) -> Leitura | None:
    """O valor de um traço na coluna do mouse: de perto, a amostra; de longe, o mínimo e o máximo da coluna."""
    valor = item.valor_em(x)
    if valor is None:
        return None
    t, minimo, maximo = valor
    ponto = item.mapToParent(QPointF(t, maximo))
    unidade = unidade_do_eixo(eixo_y) if unidade is None else unidade
    if minimo == maximo:
        numero = formatar_si(minimo, unidade)
    else:
        numero = f"{formatar_si(minimo, unidade)} … {formatar_si(maximo, unidade)}"
    rotulo = f"{nome}: " if nome else ""
    return Leitura(ponto.x(), ponto.y(), f"{rotulo}{numero}  ({formatar_si(t, 's')})", QColor(item.cor))


def leitura_da_imagem(item: pg.ImageItem, x: float, y: float, eixo_x, eixo_y) -> Leitura | None:
    imagem = np.asarray(item.image)
    if imagem.ndim != 2:  # uma imagem em cores (a persistência do instrumento) não tem um valor só
        return None
    r = item.mapRectToParent(item.boundingRect())
    if r.width() <= 0 or r.height() <= 0 or not r.contains(QPointF(x, y)):
        return None
    linha_maior = pg.getConfigOption("imageAxisOrder") == "row-major"
    colunas, linhas = (imagem.shape[1], imagem.shape[0]) if linha_maior else (imagem.shape[0], imagem.shape[1])
    i = min(int((x - r.left()) / r.width() * colunas), colunas - 1)
    j = min(int((y - r.top()) / r.height() * linhas), linhas - 1)
    valor = float(imagem[j, i] if linha_maior else imagem[i, j])
    if not math.isfinite(valor):
        return None
    unidade = str(getattr(item, "unidade_do_valor", ""))
    return Leitura(
        x,
        y,
        f"{texto_no_eixo(eixo_x, x)}  {texto_no_eixo(eixo_y, y)}  →  "
        f"{formatar_si(valor, unidade) if unidade != 'dB' else decimal(f'{valor:.1f} dB')}",
    )


class _Marcas:
    """O texto e os pontos dos valores numa caixa."""

    def __init__(self, plot: pg.PlotItem):
        self.texto = pg.TextItem(anchor=(0, 1))
        self.texto.setZValue(60)
        self.pontos = pg.ScatterPlotItem(size=7, pen=pg.mkPen(None))
        self.pontos.setZValue(59)
        for item in (self.texto, self.pontos):
            so_na_tela(item, sem_valores=True)
        for item in (self.texto, self.pontos):
            item.hide()
            plot.addItem(item, ignoreBounds=True)

    def esconder(self) -> None:
        for item in (self.texto, self.pontos):
            if isValid(item):
                item.hide()


class FerramentasDosGraficos(QObject):
    """Ver o começo do arquivo. ``graficos()`` dá os ``PlotItem`` de agora (sem ela, todos os da vista);
    ``andar(dx, dy, grande) -> bool`` anda o que a vista tiver escolhido (True: andou, o gráfico fica);
    ``ao_proximo(sentido)`` leva o cursor ao ponto do ímã seguinte (Alt e as setas);
    ``ler(plot, x, y)`` dá as leituras da vista (None: as de :func:`leituras_padrao`). ``criar``: as ações que a
    vista não tem e quer daqui ("ajustar", "voltar", "caixa", "valores")."""

    gradeMudou = Signal(int)

    def __init__(
        self,
        dono: QWidget,
        *,
        graficos: Callable[[], Iterable[pg.PlotItem]] | None = None,
        andar: Callable[[int, int, bool], bool] | None = None,
        ler: Callable[[pg.PlotItem, float, float], list[Leitura] | None] | None = None,
        ao_proximo: Callable[[int], object] | None = None,
        criar: Iterable[str] = ("ajustar", "voltar", "caixa", "valores"),
        parent: QObject | None = None,
    ):
        super().__init__(parent or dono)
        self.dono = dono
        self._graficos = graficos
        self._andar = andar
        self._ler = ler
        self.modo_da_grade = DESLIGADA
        self.grades: dict[pg.PlotItem, GradeDeLeitura] = {}
        self._marcas: dict[pg.PlotItem, _Marcas] = {}
        self._cenas: list = []
        self._caixa_em_foco: pg.ViewBox | None = None
        self._caixas_armadas: list[pg.ViewBox] = []
        self.historico: list[dict] = []
        self._caixas_ouvidas: list[pg.ViewBox] = []
        self._parada = QTimer(self)
        self._parada.setSingleShot(True)
        self._parada.setInterval(PARADA_DO_HISTORICO_MS)
        self._parada.timeout.connect(self._registrar)
        self._teclas_cedidas: dict[QAction, list[QKeySequence]] = {}
        criar = set(criar)

        self.acao_grade = self._acao(
            self.tr("Grade"),
            "G",
            marcavel=True,
            icone="grade",
            dica=self.tr("A grade de leitura (G): as linhas horizontais, depois também as verticais, depois desligada"),
        )
        self.acao_grade.triggered.connect(lambda _=False: self.ciclar_grade())
        self.menu_da_grade = QMenu(dono)
        grupo = QActionGroup(self.menu_da_grade)
        self.acoes_da_grade: dict[int, QAction] = {}
        for modo, texto in (
            (DESLIGADA, self.tr("Sem a grade")),
            (HORIZONTAIS, self.tr("Linhas horizontais")),
            (COMPLETA, self.tr("Horizontais e verticais")),
        ):
            a = self.menu_da_grade.addAction(texto)
            a.setCheckable(True)
            a.setChecked(modo == DESLIGADA)
            grupo.addAction(a)
            a.triggered.connect(lambda _=False, m=modo: self.definir_grade(m))
            self.acoes_da_grade[modo] = a

        self.acao_valores = None
        if "valores" in criar:
            self.acao_valores = self._acao(
                self.tr("Valores"), "V", marcavel=True, icone="mira", dica=self.tr("Mostrar os valores sob o mouse (V)")
            )
            self.acao_valores.toggled.connect(self.ligar_valores)
        self.acao_ajustar = None
        if "ajustar" in criar:
            self.acao_ajustar = self._acao(
                self.tr("Ajustar tudo"), "F", icone="expandir", dica=self.tr("Ajustar tudo (F)")
            )
            self.acao_ajustar.triggered.connect(lambda _=False: self.ajustar())
        self.acao_voltar = None
        if "voltar" in criar:
            self.acao_voltar = self._acao(
                self.tr("Voltar o zoom"),
                Qt.Key.Key_Backspace,
                icone="desfazer",
                dica=self.tr("Voltar ao zoom anterior (Backspace)"),
            )
            self.acao_voltar.triggered.connect(lambda _=False: self.voltar())
        self.acao_caixa = None
        if "caixa" in criar:
            self.acao_caixa = self._acao(
                self.tr("Zoom em caixa"),
                "Z",
                marcavel=True,
                icone="zoom",
                dica=self.tr("Zoom em caixa (Z e arrastar; Esc desarma)"),
            )
            self.acao_caixa.toggled.connect(self.armar_caixa)

        self.acoes_das_setas: list[QAction] = []
        for seta, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, 1), ("Down", 0, -1)):
            for prefixo, grande, ctrl in (("", False, False), ("Shift+", True, False), ("Ctrl+", False, True)):
                a = self._acao("", prefixo + seta)
                a.triggered.connect(lambda _=False, x=dx, y=dy, g=grande, c=ctrl: self.seta(x, y, g, ctrl=c))
                self.acoes_das_setas.append(a)
        if ao_proximo is not None:
            self._setas_do_ima(ao_proximo)
        mais = [
            QKeySequence(Qt.Key.Key_Plus),
            QKeySequence(Qt.Key.Key_Equal),
            QKeySequence(QKeyCombination(Qt.KeyboardModifier.KeypadModifier, Qt.Key.Key_Plus)),
        ]
        menos = [
            QKeySequence(Qt.Key.Key_Minus),
            QKeySequence(QKeyCombination(Qt.KeyboardModifier.KeypadModifier, Qt.Key.Key_Minus)),
        ]
        for teclas, fator, eixo in (
            (mais, FATOR_DO_ZOOM, "x"),
            (menos, 1 / FATOR_DO_ZOOM, "x"),
            (["Alt++", "Alt+=", "Alt+Shift+="], FATOR_DO_ZOOM, "y"),
            (["Alt+-"], 1 / FATOR_DO_ZOOM, "y"),
        ):
            a = self._acao("")
            a.setShortcuts([QKeySequence(t) if isinstance(t, str) else t for t in teclas])
            a.triggered.connect(lambda _=False, f=fator, e=eixo: self.zoom(f, e))
            self.acoes_das_setas.append(a)
        aparencia().mudou.connect(self._tema_mudou)
        QTimer.singleShot(0, self.atualizar)

    # ------------------------------------------------------------------ as ações

    def _setas_do_ima(self, ao_proximo: Callable[[int], object]) -> None:
        """Alt e as setas dos lados: o cursor ativo no ponto do ímã seguinte."""
        for seta, sentido in (("Left", -1), ("Right", 1)):
            a = self._acao("", "Alt+" + seta)
            a.triggered.connect(lambda _=False, s=sentido: ao_proximo(s))
            self.acoes_das_setas.append(a)

    def _acao(
        self, texto: str, tecla=None, *, marcavel: bool = False, icone: str | None = None, dica: str | None = None
    ) -> QAction:
        a = QAction(texto, self.dono)
        if tecla is not None:
            a.setShortcut(QKeySequence(tecla))
        a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        a.setCheckable(marcavel)
        if dica:
            a.setToolTip(dica)
        if icone:
            IconeDoTema(a, icone, papel_ligado="acento" if marcavel else None)
        self.dono.addAction(a)
        return a

    def ceder_teclas(self, acoes: Iterable[QAction | None], ceder: bool) -> None:
        """Tira (ou devolve) as teclas de ``acoes``: a barra de anotação aberta usa o V e o G para as ferramentas
        dela, e duas ações com a mesma tecla não disparam nenhuma."""
        for a in acoes:
            if a is None:
                continue
            if ceder and a not in self._teclas_cedidas:
                self._teclas_cedidas[a] = a.shortcuts()
                a.setShortcuts([])
            elif not ceder and a in self._teclas_cedidas:
                a.setShortcuts(self._teclas_cedidas.pop(a))

    # ------------------------------------------------------------------ os gráficos

    def graficos(self) -> list[pg.PlotItem]:
        if self._graficos is not None:
            return [p for p in self._graficos() if p is not None and isValid(p)]
        saida = []
        for vista in self.dono.findChildren(pg.GraphicsView):
            if not getattr(vista, "sem_ferramentas", False):
                saida += [i for i in vista.scene().items() if isinstance(i, pg.PlotItem)]
        return saida

    def atualizar(self) -> None:
        """Põe as ferramentas nos gráficos novos (a vista de tempo cria e tira faixas; chame depois)."""
        if not isValid(self) or not isValid(self.dono):
            return
        graficos = self.graficos()
        for plot in [p for p in self.grades if p not in graficos or not isValid(p)]:
            self.grades.pop(plot, None)
            self._marcas.pop(plot, None)
        t = aparencia().tema
        for plot in graficos:
            if plot not in self.grades:
                grade = GradeDeLeitura(plot.getAxis("bottom"), plot.getAxis("left"))
                grade.aplicar_tema(t)
                plot.getViewBox().addItem(grade, ignoreBounds=True)
                self.grades[plot] = grade
            grade = self.grades[plot]
            grade.por_cima(any(isinstance(i, pg.ImageItem) for i in plot.getViewBox().addedItems))
            if grade.modo != self.modo_da_grade:
                grade.definir_modo(self.modo_da_grade)
            cena = plot.scene()
            if cena is not None and cena not in self._cenas:
                self._cenas.append(cena)
                cena.sigMouseMoved.connect(self._mouse_movido)
            vb = plot.getViewBox()
            if vb not in self._caixas_ouvidas:
                self._caixas_ouvidas.append(vb)
                vb.sigRangeChanged.connect(self._faixa_mudou)
        self._caixas_ouvidas = [c for c in self._caixas_ouvidas if isValid(c)]
        if self._caixas_armadas:
            self.armar_caixa(True)

    def caixa_alvo(self) -> pg.ViewBox | None:
        """A caixa que as setas e o + e o − mexem: a última em que o mouse passou, ou a primeira."""
        caixas = [p.getViewBox() for p in self.graficos()]
        if self._caixa_em_foco is not None and isValid(self._caixa_em_foco) and self._caixa_em_foco in caixas:
            return self._caixa_em_foco
        return caixas[0] if caixas else None

    # ------------------------------------------------------------------ a grade

    def definir_grade(self, modo: int) -> None:
        if modo not in MODOS:
            raise ValueError(f"modo da grade inválido: {modo!r}")
        mudou = modo != self.modo_da_grade
        self.modo_da_grade = modo
        self.atualizar()
        for grade in self.grades.values():
            grade.definir_modo(modo)
        self.acao_grade.setChecked(modo != DESLIGADA)
        self.acoes_da_grade[modo].setChecked(True)
        if mudou:
            self.gradeMudou.emit(modo)

    def ciclar_grade(self) -> None:
        self.definir_grade((self.modo_da_grade + 1) % len(MODOS))

    # ------------------------------------------------------------------ os valores sob o mouse

    def ligar_valores(self, ligar: bool) -> None:
        if not ligar:
            for marcas in self._marcas.values():
                marcas.esconder()

    @property
    def valores_ligados(self) -> bool:
        return self.acao_valores is not None and self.acao_valores.isChecked()

    def _plot_em(self, posicao) -> pg.PlotItem | None:
        for plot in self.graficos():
            vb = plot.getViewBox()
            if vb.scene() is not None and vb.sceneBoundingRect().contains(posicao):
                return plot
        return None

    def _mouse_movido(self, posicao) -> None:
        if not isValid(self):
            return
        plot = self._plot_em(posicao)
        if plot is not None:
            self._caixa_em_foco = plot.getViewBox()
        if self.valores_ligados:
            self.mostrar_valores(plot, posicao)

    def mostrar_valores(self, plot: pg.PlotItem | None, posicao) -> list[Leitura]:
        """Os valores sob ``posicao`` (na cena) em ``plot``; as outras caixas apagam os delas."""
        for outro, marcas in self._marcas.items():
            if outro is not plot:
                marcas.esconder()
        if plot is None:
            return []
        ponto = plot.getViewBox().mapSceneToView(posicao)
        leituras = self._ler(plot, ponto.x(), ponto.y()) if self._ler is not None else None
        if leituras is None:
            leituras = leituras_padrao(plot, ponto.x(), ponto.y())
        marcas = self._marcas.get(plot)
        if marcas is None:
            marcas = self._marcas[plot] = _Marcas(plot)
            self._pintar(marcas, aparencia().tema)
        if not leituras:
            marcas.esconder()
            return []
        t = aparencia().tema
        marcas.pontos.setData(
            [lt.x for lt in leituras],
            [lt.y for lt in leituras],
            brush=[pg.mkBrush(lt.cor if lt.cor is not None else QColor(t.acento)) for lt in leituras],
        )
        marcas.texto.setText("\n".join(lt.texto for lt in leituras))
        (x0, x1), (y0, y1) = plot.getViewBox().viewRange()
        marcas.texto.setAnchor((1 if ponto.x() > (x0 + x1) / 2 else 0, 0 if ponto.y() > (y0 + y1) / 2 else 1))
        marcas.texto.setPos(ponto)
        marcas.texto.show()
        marcas.pontos.show()
        return leituras

    def _pintar(self, marcas: _Marcas, t: Tema) -> None:
        marcas.texto.setColor(QColor(t.texto))
        fundo = QColor(t.elevada)
        fundo.setAlphaF(0.88)
        marcas.texto.fill = pg.mkBrush(fundo)
        marcas.texto.border = pg.mkPen(QColor(t.borda))

    def _tema_mudou(self, t: Tema) -> None:
        if not isValid(self):
            return
        for grade in self.grades.values():
            if isValid(grade):
                grade.aplicar_tema(t)
        for marcas in self._marcas.values():
            if isValid(marcas.texto):
                self._pintar(marcas, t)

    # ------------------------------------------------------------------ ajustar, voltar, a caixa

    def ajustar(self) -> None:
        caixas = [plot.getViewBox() for plot in self.graficos()]
        saltar(caixas, lambda: [vb.autoRange(padding=0.02) for vb in caixas])  # MOV-06

    def _faixa_mudou(self, *_) -> None:
        if isValid(self):
            self._parada.start()

    def _estado(self) -> dict:
        return {vb: tuple(tuple(f) for f in vb.viewRange()) for vb in (p.getViewBox() for p in self.graficos())}

    def _registrar(self) -> None:
        estado = self._estado()
        if not estado or (self.historico and self.historico[-1] == estado):
            return
        self.historico.append(estado)
        del self.historico[:-MAXIMO_DO_HISTORICO]

    def voltar(self) -> bool:
        """Volta ao zoom anterior de todas as caixas da vista (Backspace)."""
        self._parada.stop()
        self._registrar()
        if len(self.historico) < 2:
            return False
        self.historico.pop()
        anterior = {vb: faixas for vb, faixas in self.historico[-1].items() if isValid(vb)}
        saltar(
            anterior,
            lambda: [
                vb.setRange(xRange=x, yRange=y, padding=0)  # MOV-06
                for vb, (x, y) in anterior.items()
            ],
        )
        self._parada.stop()
        return True

    def armar_caixa(self, armado: bool) -> None:
        """Arma o zoom em caixa nas caixas da vista (o próximo arrasto com o botão esquerdo desenha a caixa); um
        zoom feito desarma."""
        if self.acao_caixa is not None and self.acao_caixa.isChecked() != armado:
            self.acao_caixa.setChecked(armado)  # volta aqui pelo toggled
            return
        for vb in self._caixas_armadas:
            if not isValid(vb):
                continue
            if isinstance(vb, CaixaComEscalas):
                vb.armar_zoom_em_caixa(False)
                vb.caixaUsada.disconnect(self._caixa_usada)
            else:
                vb.setMouseMode(pg.ViewBox.PanMode)
                vb.sigRangeChangedManually.disconnect(self._caixa_usada)
        self._caixas_armadas = []
        if armado:
            for plot in self.graficos():
                vb = plot.getViewBox()
                if isinstance(vb, CaixaComEscalas):
                    vb.armar_zoom_em_caixa(True)
                    vb.caixaUsada.connect(self._caixa_usada)
                else:
                    vb.setMouseMode(pg.ViewBox.RectMode)
                    vb.sigRangeChangedManually.connect(self._caixa_usada)
                self._caixas_armadas.append(vb)
        for vista in {p.scene().views()[0] for p in self.graficos() if p.scene() is not None and p.scene().views()}:
            if armado:
                vista.setCursor(Qt.CursorShape.CrossCursor)
            else:
                vista.unsetCursor()

    def _caixa_usada(self, *_) -> None:
        QTimer.singleShot(0, lambda: isValid(self) and self.armar_caixa(False))

    def esc(self) -> bool:
        """O Esc: desarma o zoom em caixa e apaga os valores (True: havia o que desfazer)."""
        if self._caixas_armadas:
            self.armar_caixa(False)
            return True
        return False

    # ------------------------------------------------------------------ as setas e o + e o −

    def seta(self, dx: int, dy: int, grande: bool = False, *, ctrl: bool = False) -> None:
        """Anda o gráfico: :data:`PASSO` da faixa visível (5 %); com o Ctrl, :data:`PASSO_DO_CTRL` (10 %); com o Shift
        (``grande``), :data:`PASSO_GRANDE` (50 %). Antes, o cursor ou a anotação escolhida (o ``andar`` da vista)."""
        if self._andar is not None and self._andar(dx, dy, grande):
            return
        vb = self.caixa_alvo()
        if vb is None:
            return
        (x0, x1), (y0, y1) = vb.viewRange()
        passo = PASSO_GRANDE if grande else PASSO_DO_CTRL if ctrl else PASSO
        vb.translateBy(x=dx * (x1 - x0) * passo if dx else None, y=dy * (y1 - y0) * passo if dy else None)

    def zoom(self, fator: float, eixo: str = "x") -> None:
        vb = self.caixa_alvo()
        if vb is None:
            return
        (x0, x1), (y0, y1) = vb.viewRange()
        centro = pg.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if eixo == "x":
            saltar([vb], lambda: vb.scaleBy(x=fator, center=centro))  # MOV-06
        else:
            saltar([vb], lambda: vb.scaleBy(y=fator, center=centro))


__all__ = [
    "FerramentasDosGraficos",
    "Leitura",
    "leitura_da_imagem",
    "leitura_do_traco",
    "leituras_padrao",
    "texto_no_eixo",
    "valor_no_eixo",
]
