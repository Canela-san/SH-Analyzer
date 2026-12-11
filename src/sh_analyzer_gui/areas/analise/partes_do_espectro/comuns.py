"""As medidas e as classes auxiliares da vista de espectro (reexportadas por ``vista_espectro.py``)."""

from __future__ import annotations

import math
from functools import cached_property

import numpy as np
import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import QLineF, QPointF, QRectF
from PySide6.QtGui import QColor, QFontMetricsF, QPen

from ....dados import espectros as esp
from ....dados.incerteza import NIVEL_DE_DENSIDADE, cadeia_de_medida
from ....graficos.traco_lod import retangulo_da_vista
from ....modelo.objetos import Traco
from ....tema.fontes import fonte_mono
from ....tema.tokens import TAMANHOS

ESPERA_MS = 40
METODOS, ESCALAS, TRECHOS = (
    ("fft", "welch", "multitaper", "zoom"),
    ("db", "rms", "dbc"),
    ("janela", "cursores", "captura"),
)
AMOSTRAS_PARA_MOSTRAR_A_TAREFA = 20_000_000
ESPERA_DA_ENVOLTORIA_MS = 30
OPCOES_DA_UNIDADE_DO_Y = ("escala", "modo", "diferenca")
"""As opções que mudam o que o eixo Y mede (dB, valor RMS, dBc; amplitude ou densidade): com elas, o Y se ajusta de
novo. As outras (o método, o trecho, a janela, a resolução, os ciclos) deixam a vista onde o usuário a pôs."""


#: A opacidade da faixa mín/máx do espectro (VIS-02): o "tapete" de ~1 M bins fica ao fundo, e a linha dos máximos,
#: em cor cheia, mostra os tons inteiros (a regra M4).
OPACIDADE_DA_FAIXA = 0.3


class LinhasVerticais(pg.GraphicsObject):
    """Várias linhas verticais (os harmônicos de f₁) num item só, de cima a baixo da vista: uma ``InfiniteLine`` por
    harmônico recalculava a sua caixa a cada quadro (49 delas pesavam mais que o próprio espectro). Com ``rotulos``,
    a ordem de cada uma no alto da vista, só onde há espaço para o número (de longe, uma a cada tantas)."""

    def __init__(self, posicoes, caneta: QPen, rotulos: list[str] | None = None, cor_do_texto: str | None = None):
        super().__init__()
        self._posicoes = np.asarray(posicoes, dtype=float)
        self._caneta = QPen(caneta)
        self._caneta.setCosmetic(True)
        self._rotulos = list(rotulos) if rotulos is not None else None
        self._cor_do_texto = QColor(cor_do_texto) if cor_do_texto else QColor(caneta.color())
        self._fonte = fonte_mono(TAMANHOS["legenda"])
        self._metricas = QFontMetricsF(self._fonte)  # uma vez: o paint roda a cada quadro do zoom
        self._passo = self._metricas.horizontalAdvance("00") + 6

    def viewRangeChanged(self) -> None:
        self.prepareGeometryChange()
        self.update()

    def boundingRect(self) -> QRectF:
        r = retangulo_da_vista(self)  # a faixa de agora (o viewRect do PyQtGraph chega velho aqui)
        return QRectF() if r is None else r

    def paint(self, p, *args) -> None:
        r = retangulo_da_vista(self)
        if r is None or not len(self._posicoes):
            return
        dentro = (self._posicoes >= r.left()) & (self._posicoes <= r.right())
        xs = self._posicoes[dentro]
        p.setPen(self._caneta)
        p.drawLines([QLineF(float(x), r.top(), float(x), r.bottom()) for x in xs])
        if not self._rotulos or not len(xs):
            return
        # Os números em pixels (a vista pode estar esticada): um a cada espaço que caiba o maior deles.
        transformacao = p.transform()
        topo = transformacao.mapRect(r).top()
        metricas, passo = self._metricas, self._passo
        rotulos = [self._rotulos[i] for i in np.flatnonzero(dentro)]
        p.save()
        p.resetTransform()
        p.setFont(self._fonte)
        p.setPen(self._cor_do_texto)
        ultimo = -math.inf
        for x, texto in zip(xs, rotulos):
            px = transformacao.map(QPointF(float(x), 0.0)).x()
            if px - ultimo >= passo:
                p.drawText(QPointF(px + 2, topo + metricas.ascent() + 2), texto)
                ultimo = px
        p.restore()


class ResultadoDoTraco:
    """O espectro de um traço (ou por que não há um)."""

    def __init__(
        self,
        traco: Traco,
        espectro: api.Espectro | None = None,
        desenho: esp.Desenho | None = None,
        erro: str = "",
        aguardando: bool = False,
        unidade: str = "V",
        trecho=None,
    ):
        self.traco, self.espectro, self.desenho = traco, espectro, desenho
        self.marcas = desenho.marcas if desenho is not None else None
        self.erro, self.aguardando, self.unidade = erro, aguardando, unidade
        self.trecho = trecho  # o TrechoDoTraco que deu este resultado (a cadeia, o ganho, as amostras)

    @property
    def curva(self) -> esp.Desenho:
        """O desenho de um resultado pronto (quem chama já separou os que deram erro e os que aguardam)."""
        assert self.desenho is not None
        return self.desenho

    @cached_property
    def incerteza(self) -> tuple[api.incerteza.NiveisDoEspectro | None, str]:
        """Os orçamentos dos níveis deste espectro (CIE-02), ou por que não há."""
        t, e = self.trecho, self.espectro
        if t is None or e is None:
            return None, ""
        if e.parametros.modo != "tom":
            return None, NIVEL_DE_DENSIDADE
        medida, motivo = cadeia_de_medida(t.captura, t.numero, t.cadeia, t.contexto, t.ganho)
        return (None, motivo) if medida is None else (api.incerteza.NiveisDoEspectro(medida, e), "")
