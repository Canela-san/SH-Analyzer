"""O ``TracoLOD``: o item de gráfico que desenha um canal de qualquer tamanho, em qualquer zoom, a 60 quadros por
segundo (docs/gui-plan.md, seção 6.4).

Ele vive dentro de um ``PlotItem`` do PyQtGraph (que cuida dos eixos, da grade, do zoom e do pan) e, a cada mudança da
vista, pede à camada de dados (``dados.consulta``) só o que cabe nas colunas de pixel visíveis:

* **de longe**, a envoltória mín/máx de cada coluna, desenhada como **uma linha vertical de 1 px por coluna de
  pixel**, do mínimo ao máximo dela (o desenho dos osciloscópios digitais). Cada coluna pinta exatamente o seu pixel:
  um pico de uma amostra aparece inteiro, na coluna dele, e nada vaza para as vizinhas. Medido no protótipo
  (``prototipos/navegar.py``, 2 traços, 1 400 x 790 px): p95 de 9 ms por quadro em qualquer zoom. O polígono
  preenchido, que o benchmark mostrava rápido na banda uniforme (a captura inteira), passa de 150 ms no zoom
  intermediário, em que a banda de 60 Hz oscila de coluna para coluna e vira centenas de arestas longas;
* **de perto** (até 2 amostras por coluna), a linha que passa pelas amostras, com 1 px e antialiasing, e os pontos
  das amostras a partir de :data:`PIXELS_POR_AMOSTRA_PONTOS` pixels por amostra.

**De perto, o desenho é em pixels da tela:** a linha e os pontos das amostras passam para pixels aqui (a conta é do
NumPy) e vão ao QPainter sem a transformação da vista. Bem de perto, a escala do tempo passa de um milhão de pixels
por segundo, e o QPainter, com a caneta larga dos pontos nessa escala, pintava um bloco cheio entre as amostras em
vez dos pontos (o "retângulo" que aparecia de um passo da roda para o outro, com 8 pixels por amostra ou mais).

**A linha de fábrica tem 1 px na tela** (caneta cosmética). Uma espessura maior, o tracejado, os marcadores e o resto da
aparência própria (docs/plan-v1.5.md, TRA-01) são do ``graficos/pincel_do_traco.py``: a linha grossa do QPainter, com
antialiasing, custaria até 100 ms por quadro. As colunas são de pixel do
dispositivo (em tela com escala de 200 %, o dobro das lógicas), e a caneta tem 1 pixel do dispositivo.

**Um cálculo por quadro:** a mudança da vista só pede o recálculo (``antes_da_pintura.py``); várias mudanças no
mesmo ciclo de eventos (x e y, ou várias rodadas do mouse) viram uma consulta só.

**O retângulo do item acompanha a vista na hora** (:func:`retangulo_da_vista`): ele é o dos dados cortado na faixa
visível, refeito a cada mudança dela, antes da próxima pintura. A cena do Qt só pinta o item onde esse retângulo
aparece; um retângulo velho fazia o traço sumir inteiro fora dele (ver o ``boundingRect``).

Os valores chegam à tela pela conversão afim do traço (``escala`` e ``deslocamento``: códigos -> volts, ganho, offset,
inversão), aplicada à consulta e não aos dados.

**A escala própria do traço** (``graficos/escalas.py``) é a transformação do item na caixa (``setTransform``, no tempo
e no Y): a consulta, os limites, os tempos e os valores ficam na unidade do traço; a janela consultada é a visível
levada para o tempo dele, e o desenho (e a distância do clique) passa pela transformação.
"""

from __future__ import annotations

import math
import time
import weakref

import numpy as np
import pyqtgraph as pg
from pyqtgraph import functions as fn
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from shiboken6 import isValid

from ..dados.aparencia_do_traco import AparenciaDoTraco
from ..dados.consulta import (
    Amostras,
    Envoltoria,
    aplicar_afim,
    colunas_do_ciclo,
    consultar,
    envoltoria_de_ciclos,
)
from ..dados.piramide import Piramide
from .antes_da_pintura import consultar_antes_de_pintar
from .clique import distancia_a_colunas, distancia_a_linha
from .colunas import pintar_as_colunas
from .diagnostico import anotar_faixa
from .pincel_do_traco import ORCAMENTO_MS, PincelDoTraco

OPACIDADE_DOS_CICLOS = 0.3
"""A da faixa atrás das colunas: a envoltória de um ciclo inteiro."""
FRACAO_EXPOSTA = 0.5
"""Um pedaço exposto mais estreito que isso do traço desenha só as colunas dele."""
AREA_PEQUENA = 40_000
"""Em pixels: com menos do que isto a pintar, uma linha por coluna sai mais barata que escolher outro jeito."""
ESPERA_DE_PARAR_MS = 120
PIXELS_POR_AMOSTRA_PONTOS = 8.0
"""A partir de quantos pixels por amostra os pontos das amostras aparecem."""


def altura_do_traco(receita, selecionado: bool) -> float:
    """O z do item: o selecionado na frente, e, entre os outros, a ordem escolhida na aparência."""
    return 2.0 * receita.aparencia.ordem + (10.0 if selecionado else 0.0)


def retangulo_da_vista(item: pg.GraphicsObject) -> QRectF | None:
    """A faixa visível da caixa do ``item``, nas coordenadas dele (com a escala própria), sempre a de agora.

    O ``viewRect()`` do PyQtGraph guarda a resposta até o ``viewTransformChanged`` da classe base a apagar: um item
    que sobrescreve esse método sem chamar a base (o ``TracoLOD`` fazia isso) fica com a faixa da primeira vez para
    sempre. E, mesmo com a base, o ``viewRangeChanged`` chega antes dela (a caixa muda a faixa, avisa e só refaz a
    matriz na pintura), com a faixa velha. Aqui a conta vem direto da faixa da caixa."""
    vb = item.getViewBox()
    if vb is None or not hasattr(vb, "viewRect"):
        return None
    retangulo = item.mapRectFromView(vb.viewRect())
    return None if retangulo is None else retangulo.normalized()


def _poligono(x: np.ndarray, y: np.ndarray) -> QPolygonF:
    """Um ``QPolygonF`` a partir de dois vetores, escrevendo direto na memória dele (sem um laço em Python)."""
    poligono = fn.create_qpolygonf(len(x))
    pontos = fn.ndarray_from_qpolygonf(poligono)
    pontos[:, 0] = x
    pontos[:, 1] = y
    return poligono


def _trechos_finitos(valores: np.ndarray, *outros: np.ndarray) -> list[tuple[int, int]]:
    """Os trechos ``[a, b)`` em que ``valores`` (e os ``outros``) são finitos: um ``NaN`` interrompe o desenho em vez
    de virar um vértice inválido."""
    finitos = np.isfinite(valores)
    for o in outros:
        finitos &= np.isfinite(o)
    if finitos.all():
        return [(0, len(valores))]
    bordas = np.flatnonzero(np.diff(np.concatenate([[False], finitos, [False]]).astype(np.int8)))
    return list(zip(bordas[0::2].tolist(), bordas[1::2].tolist()))


def _colunas_ligadas(minimos: np.ndarray, maximos: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """O trecho de cada coluna esticado até a anterior quando não encosta nela (ver :func:`_segmentos_de_coluna`)."""
    mn, mx = minimos.copy(), maximos.copy()
    sobe = minimos[1:] > maximos[:-1]  # a coluna está toda acima da anterior
    desce = maximos[1:] < minimos[:-1]  # toda abaixo
    mn[1:][sobe] = maximos[:-1][sobe]
    mx[1:][desce] = minimos[:-1][desce]
    return mn, mx


def _segmentos_de_coluna(
    centros_x: np.ndarray, minimos: np.ndarray, maximos: np.ndarray, altura_pixel: float = 0.0
) -> tuple[np.ndarray, np.ndarray]:
    """Os pontos (aos pares) das linhas verticais da envoltória: a coluna ``c`` vai de ``minimos[c]`` a
    ``maximos[c]`` em ``centros_x[c]``. Colunas com ``NaN`` ficam de fora (um buraco no desenho).

    **A ligação entre colunas:** se o trecho de uma coluna não encosta no da anterior (um degrau rápido do sinal),
    ele é esticado até ela -- é o pedaço vertical que a linha de todos os pontos desenharia ali, e fica dentro do
    que as duas colunas já têm (nada é inventado).

    **A altura mínima:** uma coluna mais baixa que ``altura_pixel`` (um sinal quase constante) cresce para os dois
    lados até ela -- o QPainter não desenha uma linha de comprimento zero, e a coluna sumiria."""
    mn, mx = _colunas_ligadas(minimos, maximos)
    if altura_pixel > 0:
        baixa = (mx - mn) < altura_pixel
        meio = (mx[baixa] + mn[baixa]) / 2
        mn[baixa], mx[baixa] = meio - altura_pixel / 2, meio + altura_pixel / 2
    finitas = np.isfinite(mn) & np.isfinite(mx)
    x = np.repeat(centros_x[finitas], 2)
    y = np.empty(len(x))
    y[0::2], y[1::2] = mn[finitas], mx[finitas]
    return x, y


def _contorno(x: np.ndarray, baixo: np.ndarray, alto: np.ndarray) -> QPainterPath:
    """A faixa entre ``baixo`` e ``alto`` num polígono. Os trechos retos, que são quase tudo, ficam só com as pontas."""

    def pontos(y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        muda = y[1:] != y[:-1]
        fica = np.ones(len(y), bool)
        np.logical_or(muda[1:], muda[:-1], out=fica[1:-1])
        return x[fica], y[fica]

    (x0, y0), (x1, y1) = pontos(baixo), pontos(alto)
    return fn.arrayToQPath(np.append(x0, x1[::-1]), np.append(y0, y1[::-1]), connect="all", finiteCheck=False)


_TRACOS: weakref.WeakSet[TracoLOD] = weakref.WeakSet()
"""Todos os traços: o orçamento do quadro é dos que estão juntos numa tela."""
ESCALA_DAS_COLUNAS_LARGAS = 1.5
"""A escala da tela a partir da qual as colunas de um pixel e meio (lógico), enquanto a janela anda, não se notam."""


class TracoLOD(pg.GraphicsObject):
    """Um canal desenhado pela pirâmide.

    ``amostras`` é o vetor do canal (a visão com passo dentro do memmap da captura) e ``piramide`` a dele. O eixo x é
    o tempo em segundos: a amostra ``i`` fica em ``t0 + i / taxa_hz``. O eixo y é ``valor * escala + deslocamento``.

    **Os dados podem ser só um pedaço do canal** (:meth:`definir_dados`): a prévia da janela visível de um traço com
    transformações, ou o começo já materializado dele. ``inicio`` diz qual amostra do canal é a primeira dos dados, e
    ``n_total`` o tamanho do canal inteiro: os limites do tempo (o "ajustar tudo") são sempre os do canal.
    """

    def __init__(
        self,
        piramide: Piramide,
        amostras: np.ndarray,
        taxa_hz: float,
        *,
        t0: float = 0.0,
        escala: float = 1.0,
        deslocamento: float = 0.0,
        cor: str | QColor = "#7dd3fc",
        nome: str = "",
        inicio: int = 0,
        n_total: int | None = None,
        faixa_translucida: float | None = None,
        aparencia: AparenciaDoTraco | None = None,
        fundo: str | QColor = "#000000",
    ):
        super().__init__()
        if taxa_hz <= 0:
            raise ValueError(f"taxa_hz deve ser > 0 (recebido {taxa_hz}).")
        self._piramide = piramide
        self._amostras = amostras
        self._inicio = int(inicio)
        self._n_total = piramide.n_amostras if n_total is None else int(n_total)
        self._taxa = float(taxa_hz)
        self._t0 = float(t0)
        self._escala = float(escala)
        self._deslocamento = float(deslocamento)
        self.nome = nome
        self._cor = QColor(cor)
        self._consulta: Amostras | Envoltoria | None = None
        # O espectro (VIS-02): a faixa mín/máx com esta opacidade e, por cima, a linha dos máximos de cada coluna, em
        # cor cheia. Sem ela (o tempo), as colunas em cor cheia.
        self.faixa_translucida = faixa_translucida
        self._topo: QPainterPath | None = None
        # Os pontos dos dois, para desenhar só as colunas de um pedaço da tela (ver o _expostas).
        self._pares: tuple[np.ndarray, np.ndarray] | None = None
        self._pontos_do_topo: tuple[np.ndarray, np.ndarray] | None = None
        # De longe, no tempo: a envoltória de um ciclo inteiro (o x, o mínimo, o máximo e a opacidade), atrás das colunas.
        self.ciclos: tuple[np.ndarray, np.ndarray, np.ndarray, float] | None = None
        self.setFlag(self.GraphicsItemFlag.ItemUsesExtendedStyleOption)  # o retângulo exposto chega exato ao paint
        # A linha das amostras, um trecho (x, y) por pedaço finito, nas unidades da vista: vai para pixels ao pintar.
        self._linhas: list[tuple[np.ndarray, np.ndarray]] = []
        self._pontos = False  # os pontos das amostras também
        self._dpr = 1.0
        self._sujo = False  # escondido quando a vista mudou: consulta ao aparecer
        self.recalculos = 0  # quantas consultas foram feitas (para os testes e o medidor de quadros)
        self.pinturas = 0  # quantas vezes foi pintado (o medidor de quadros por segundo)
        self._limites = self._calcular_limites()
        self._na_vista: QRectF | None = None  # o retângulo do item cortado na vista (ver o boundingRect)
        self._contorno_dos_ciclos: QPainterPath | None = None  # a mesma faixa num polígono (sem buracos nos dados)
        # A aparência própria (graficos/pincel_do_traco.py); None: o traço de fábrica, desenhado direto.
        self._aparencia, self._fundo = aparencia or AparenciaDoTraco(), QColor(fundo)
        self._pincel: PincelDoTraco | None = None
        self._andando = False  # a janela mudou há pouco: um traço caro sai fino até ela parar
        self._parou: QTimer | None = None
        self._passo = 1  # a largura de cada coluna, em pixels do dispositivo
        self._custo_ms = 0.0
        _TRACOS.add(self)
        self._trocar_o_pincel()

    # ------------------------------------------------------------------ propriedades

    @property
    def cor(self) -> QColor:
        return QColor(self._cor)

    def definir_cor(self, cor: str | QColor) -> None:
        self._cor = QColor(cor)
        self._trocar_o_pincel()
        self.update()

    @property
    def aparencia(self) -> AparenciaDoTraco:
        return self._aparencia

    def definir_aparencia(self, aparencia: AparenciaDoTraco, fundo: str | QColor | None = None) -> None:
        """A aparência própria do traço. ``fundo``: a cor do fundo do gráfico (a do contorno)."""
        self._aparencia = aparencia
        if fundo is not None:
            self._fundo = QColor(fundo)
        self._trocar_o_pincel()
        self._cortar_na_vista()
        self.update()

    def _trocar_o_pincel(self) -> None:
        simples = self._aparencia.simples
        self._pincel = None if simples else PincelDoTraco(self._aparencia, self._cor, self._fundo)

    @property
    def custo_ms(self) -> float:
        """O tempo do último desenho inteiro dele (o fino e o de colunas largas não contam)."""
        return self._custo_ms if self._pincel is None else self._pincel.custo_ms

    def _passa_do_orcamento(self) -> bool:
        """Se os traços desta tela, somados, custam mais do que cabe num quadro."""
        cena = self.scene()
        daqui = (t for t in _TRACOS if isValid(t) and t.scene() is cena and t.isVisible())
        return sum(t.custo_ms for t in daqui) > ORCAMENTO_MS

    def _afinar_enquanto_anda(self) -> None:
        """A janela mudou: se os traços da tela não cabem no quadro, o próximo sai mais simples (fino, e com as colunas
        mais largas numa tela com escala), e o desenho inteiro volta 120 ms depois da última mudança."""
        if self._pincel is None and self._dpr < ESCALA_DAS_COLUNAS_LARGAS:
            return
        if self._parou is None:
            self._parou = QTimer(self)
            self._parou.setSingleShot(True)
            self._parou.setInterval(ESPERA_DE_PARAR_MS)
            self._parou.timeout.connect(self._voltou_a_parar)
        self._andando = True
        self._parou.start()

    def _voltou_a_parar(self) -> None:
        self._andando = False
        if self._passo > 1:
            self.recalcular()
        self.update()

    def definir_afim(self, escala: float, deslocamento: float) -> None:
        """Muda a conversão do eixo y (ganho, offset, inversão): instantâneo em qualquer tamanho de captura."""
        self.prepareGeometryChange()
        self._escala, self._deslocamento = float(escala), float(deslocamento)
        self._limites = self._calcular_limites()
        self.informViewBoundsChanged()
        self.recalcular()

    @property
    def _origem(self) -> float:
        """O tempo da primeira amostra dos dados."""
        return self._t0 + self._inicio / self._taxa

    @property
    def dados(self) -> tuple[Piramide, np.ndarray, int]:
        """A pirâmide, as amostras e o início (no canal) dos dados desenhados agora."""
        return self._piramide, self._amostras, self._inicio

    def definir_dados(
        self,
        piramide: Piramide,
        amostras: np.ndarray,
        inicio: int = 0,
        *,
        taxa_hz: float | None = None,
        t0: float | None = None,
        n_total: int | None = None,
    ) -> None:
        """Troca os dados desenhados (a prévia, o começo materializado, o traço pronto) sem recriar o item: a cor, a
        conversão e a posição na faixa ficam. Dados com outra grade (o espectro de um trecho de outro tamanho tem outro
        espaçamento entre os bins, e outro número deles) trazem ``taxa_hz``, ``t0`` e ``n_total`` novos: sem eles, o
        eixo x ficaria na grade dos dados de antes."""
        if taxa_hz is not None and taxa_hz <= 0:
            raise ValueError(f"taxa_hz deve ser > 0 (recebido {taxa_hz}).")
        self.prepareGeometryChange()
        self._piramide, self._amostras, self._inicio = piramide, amostras, int(inicio)
        if taxa_hz is not None:
            self._taxa = float(taxa_hz)
        if t0 is not None:
            self._t0 = float(t0)
        if n_total is not None:
            self._n_total = int(n_total)
        self._limites = self._calcular_limites()
        self.informViewBoundsChanged()
        self.recalcular()

    def definir_t0(self, t0: float) -> None:
        """Anda o traço no tempo (o deslocamento da receita): a amostra 0 passa a ficar em ``t0``."""
        self.prepareGeometryChange()
        self._t0 = float(t0)
        self._limites = self._calcular_limites()
        self.informViewBoundsChanged()
        self.recalcular()

    @property
    def consulta(self) -> Amostras | Envoltoria | None:
        """O resultado da última consulta, já na unidade do eixo y (para as medidas e os testes)."""
        return self._consulta

    def tempo_da_amostra(self, indice: float) -> float:
        return self._origem + indice / self._taxa

    def inteira(self, colunas: int) -> tuple[float, float, Amostras | Envoltoria]:
        """O começo e o fim (s) e a captura inteira em ``colunas`` colunas, na unidade do eixo y (a miniatura)."""
        n = self._piramide.n_amostras
        consulta = consultar(self._piramide, self._amostras, 0, n, colunas)
        return (
            self._origem,
            self._origem + n / self._taxa,
            aplicar_afim(consulta, self._escala, self._deslocamento),
        )

    def limites_y_em(self, x0: float, x1: float) -> tuple[float, float] | None:
        """O mínimo e o máximo do traço (na unidade do eixo y) entre os tempos ``x0`` e ``x1``, ou None se os dados
        não têm amostra ali (a prévia de outra janela, o começo materializado que ainda não chegou). Uma consulta de
        uma coluna só à pirâmide: barata em qualquer tamanho."""
        inicio, fim = (x0 - self._origem) * self._taxa, (x1 - self._origem) * self._taxa + 1
        if fim <= 0 or inicio >= self._piramide.n_amostras:
            return None
        c = aplicar_afim(consultar(self._piramide, self._amostras, inicio, fim, 1), self._escala, self._deslocamento)
        valores = np.concatenate([c.minimos, c.maximos]) if isinstance(c, Envoltoria) else np.asarray(c.valores)
        valores = valores[np.isfinite(valores)]
        return (float(valores.min()), float(valores.max())) if len(valores) else None

    # ------------------------------------------------------------------ os limites (autoRange e boundingRect)

    def _calcular_limites(self) -> tuple[float, float, float, float]:
        x0, x1 = self._t0, self._t0 + max(self._n_total - 1, 0) / self._taxa
        if not self._piramide.niveis:
            return x0, x1, 0.0, 0.0
        topo = self._piramide.niveis[-1]
        mn = topo.minimos.astype(np.float64) * self._escala + self._deslocamento
        mx = topo.maximos.astype(np.float64) * self._escala + self._deslocamento
        y0, y1 = float(np.nanmin(np.minimum(mn, mx))), float(np.nanmax(np.maximum(mn, mx)))
        return x0, x1, y0, y1

    # Os nomes em inglês abaixo são os que o PyQtGraph chama.
    def dataBounds(self, ax, frac=1.0, orthoRange=None):
        x0, x1, y0, y1 = self._limites
        return (x0, x1) if ax == 0 else (y0, y1)

    def pixelPadding(self):
        return 0

    def _retangulo_dos_dados(self) -> QRectF:
        x0, x1, y0, y1 = self._limites
        return QRectF(x0, y0, max(x1 - x0, 1e-12), max(y1 - y0, 1e-12))

    def boundingRect(self):
        """O retângulo dos dados cortado na vista (com uma vista de folga de cada lado). O dos dados inteiros, bem de
        perto, passa de 2³¹ pixels: a cena do Qt o leva a inteiros, o número dá a volta e ela acha que o item está
        fora da tela (não o pinta). Era o traço que sumia a partir de um zoom, e voltava em outro.

        O corte é refeito a cada mudança da vista (:meth:`_cortar_na_vista`). Até a v1.0.1 ele usava a faixa guardada
        pelo PyQtGraph, que nunca era renovada: o retângulo ficava o da primeira vista (com o Y de 0 a 1 da caixa
        nova), e o traço sumia inteiro sempre que essa faixa saía da tela (o relato de 02/12/2026: ajustar o Y, pôr
        um período no X e mexer no Y de novo)."""
        return self._retangulo_dos_dados() if self._na_vista is None else self._na_vista

    def _cortar_na_vista(self) -> None:
        vista = retangulo_da_vista(self)
        cortado = None
        if vista is not None and vista.isValid():
            w, h = vista.width(), vista.height()
            cortado = self._retangulo_dos_dados().intersected(vista.adjusted(-w, -h, w, h))
            if self._pincel is not None and (vb := self.getViewBox()) is not None:
                margem = self._pincel.margem_px  # a linha grossa e os marcadores passam dos dados
                dx, dy = margem * w / max(vb.width(), 1.0), margem * h / max(vb.height(), 1.0)
                cortado.adjust(-dx, -dy, dx, dy)
        if cortado != self._na_vista:
            self.prepareGeometryChange()
            self._na_vista = cortado

    # ------------------------------------------------------------------ a vista mudou: agenda uma consulta

    def viewChanged(self, view, oldView):
        consultar_antes_de_pintar(self)  # entrou numa ViewBox: a primeira consulta

    def viewRangeChanged(self):
        self._cortar_na_vista()  # o retângulo na hora (barato); a consulta, antes da pintura
        self._afinar_enquanto_anda()
        consultar_antes_de_pintar(self)
        vb = self.getViewBox()
        if vb is not None:
            anotar_faixa(vb)  # para o "Registrar o estado dos gráficos" (graficos/diagnostico.py)

    def viewTransformChanged(self):
        super().viewTransformChanged()  # apaga a faixa guardada pelo PyQtGraph (o viewRect de quem a usa)
        self._cortar_na_vista()
        consultar_antes_de_pintar(self)

    def _colunas_visiveis(self) -> int:
        """Uma coluna por pixel do dispositivo (em tela com escala de 200 %, o dobro das lógicas)."""
        vb = self.getViewBox()
        largura = vb.width() if vb is not None else 0
        cena = self.scene()
        vistas = cena.views() if cena is not None else ()
        self._dpr = (vistas[0].devicePixelRatioF() or 1.0) if vistas else 1.0
        return max(1, int(math.ceil(largura * self._dpr)))

    def itemChange(self, mudanca, valor):
        # Um traço escondido não consulta nada (recalcular só desenharia para ninguém); ao aparecer, consulta.
        resultado = super().itemChange(mudanca, valor)
        if mudanca == self.GraphicsItemChange.ItemVisibleHasChanged and valor and self._sujo:
            consultar_antes_de_pintar(self)
        elif mudanca == self.GraphicsItemChange.ItemTransformHasChanged:
            self._cortar_na_vista()  # a escala própria mudou: a faixa visível no traço também
            consultar_antes_de_pintar(self)  # e a altura de um pixel, nos valores
        return resultado

    def _escala_propria(self) -> tuple[float, float, float, float]:
        """(kx, cx, ky, cy) da escala própria: na vista, x = kx·t + cx e y = ky·valor + cy."""
        t = self.transform()
        return t.m11() or 1.0, t.dx(), t.m22() or 1.0, t.dy()

    def janela_do_traco(self, x0: float, x1: float) -> tuple[float, float]:
        """Os tempos ``x0`` e ``x1`` da vista no tempo do traço (o mesmo, sem tempo próprio)."""
        kx, cx, _, _ = self._escala_propria()
        return (x0 - cx) / kx, (x1 - cx) / kx

    def recalcular(self) -> None:
        """Consulta a janela visível e monta os polígonos do próximo quadro."""
        vb = self.getViewBox()
        if vb is None:
            return
        if not self.isVisible():
            self._sujo = True
            return
        self._sujo = False
        self._cortar_na_vista()
        (x0, x1), (y0, y1) = vb.viewRange()
        _, _, ky, _ = self._escala_propria()
        x0, x1 = self.janela_do_traco(x0, x1)  # a janela visível no tempo do traço
        colunas = self._colunas_visiveis()
        larga = self._andando and self._dpr >= ESCALA_DAS_COLUNAS_LARGAS and self._passa_do_orcamento()
        self._passo = round(1.5 * self._dpr) if larga else 1
        inicio = (x0 - self._origem) * self._taxa
        fim = (x1 - self._origem) * self._taxa + 1
        consulta = aplicar_afim(
            consultar(self._piramide, self._amostras, inicio, fim, math.ceil(colunas / self._passo)),
            self._escala,
            self._deslocamento,
        )
        self.recalculos += 1
        self._consulta = consulta
        self._topo, self._linhas, self._pontos = None, [], False
        self._pares = self._pontos_do_topo = self.ciclos = self._contorno_dos_ciclos = None
        if isinstance(consulta, Envoltoria) and len(consulta):
            centros = self._origem + (consulta.bordas[:-1] + consulta.bordas[1:] - 1) / (2 * self._taxa)
            # 1 pixel do dispositivo, em unidades de y. Direto da faixa visível e da altura da caixa: o
            # viewPixelSize do PyQtGraph mapeia pontos pela matriz em Python e custava 0,23 ms por traço e quadro.
            altura_pixel = abs(y1 - y0) / max(vb.height(), 1.0) / self._dpr / abs(ky)
            x, y = _segmentos_de_coluna(centros, consulta.minimos, consulta.maximos, altura_pixel)
            self._pares = (x, y) if len(x) else None
            self._achar_os_ciclos(consulta, centros)
            if self.faixa_translucida is not None and len(x):
                # O máximo de cada coluna, ligado ao da seguinte (as colunas vazias cortam a linha).
                self._topo = fn.arrayToQPath(centros, consulta.maximos, connect="finite")
                self._pontos_do_topo = (centros, consulta.maximos)
        elif isinstance(consulta, Amostras) and len(consulta):
            self._custo_ms = 0.0  # poucos pontos: não pesa no quadro
            x = self._origem + consulta.indices / self._taxa
            self._linhas = [(x[a:b], consulta.valores[a:b]) for a, b in _trechos_finitos(consulta.valores)]
            pixels_por_amostra = colunas / max((x1 - x0) * self._taxa, 1e-12)
            self._pontos = pixels_por_amostra >= PIXELS_POR_AMOSTRA_PONTOS
        self.update()

    def _achar_os_ciclos(self, consulta: Envoltoria, centros: np.ndarray) -> None:
        """A envoltória de verdade (GRA-01), quando cada coluna cobre só um pedaço do ciclo da rede: sem ela, a captura
        inteira parece modulada."""
        if self.faixa_translucida is not None:
            return
        duracao = float(consulta.bordas[-1] - consulta.bordas[0]) / len(consulta) / self._taxa
        colunas = colunas_do_ciclo(duracao)[0]
        forca = colunas_do_ciclo(duracao / self._passo)[1]  # a mesma com a coluna larga: a faixa não pisca no arrasto
        if forca <= 0:
            return
        minimos, maximos = envoltoria_de_ciclos(consulta.minimos, consulta.maximos, colunas)
        falta = ~(np.isfinite(consulta.minimos) & np.isfinite(consulta.maximos))
        if falta.any():  # um buraco nos dados continua um buraco
            minimos, maximos = np.where(falta, np.nan, minimos), np.where(falta, np.nan, maximos)
        else:
            self._contorno_dos_ciclos = _contorno(centros, minimos, maximos)
        self.ciclos = (centros, minimos, maximos, OPACIDADE_DOS_CICLOS * forca)

    # ------------------------------------------------------------------ o desenho

    def _expostas(self, exposto: QRectF | None) -> tuple[np.ndarray, np.ndarray, QPainterPath | None]:
        """As colunas (aos pares) e o topo que caem em ``exposto``: um cursor, a mira ou a borda da seleção que anda repinta
        uma tira estreita, e não vale percorrer o traço inteiro por ela. Numa tira larga, tudo."""
        assert self._pares is not None
        x, y = self._pares
        if exposto is None or exposto.width() > FRACAO_EXPOSTA * (x[-1] - x[0]):
            return x, y, self._topo
        folga = 3 * (x[-1] - x[0]) / len(x) * 2  # três colunas de cada lado: a caneta e a ligação com a vizinha
        limites = (exposto.left() - folga, exposto.right() + folga)
        a, b = np.searchsorted(x, limites)
        a, b = a - a % 2, b + b % 2
        topo = self._topo
        if topo is not None and self._pontos_do_topo is not None:
            centros, maximos = self._pontos_do_topo
            c, d = np.searchsorted(centros, limites)
            topo = fn.arrayToQPath(centros[c:d], maximos[c:d], connect="finite") if d > c else QPainterPath()
        return x[a:b], y[a:b], topo

    @staticmethod
    def _uma_linha_por_coluna(p: QPainter, caneta: QPen, x: np.ndarray, y: np.ndarray) -> None:
        """Os segmentos já saem sem NaN (as colunas vazias ficam de fora): sem a conferência de finitos."""
        p.setPen(caneta)
        if len(x):
            p.drawPath(fn.arrayToQPath(x, y, connect="pairs", finiteCheck=False))

    def paint(self, p: QPainter, opcao=None, *args) -> None:
        self.pinturas += 1
        if self._pares is None and not self._linhas:
            return
        if (pincel := self._pincel) is not None:
            if self._passo == 1 and not (self._andando and self._passa_do_orcamento()):
                pincel.pintar(p, self)
                if self._aparencia.nome_na_curva:
                    pincel.pintar_o_nome(p, self, self.ponta_visivel())
                return
            p.setOpacity(p.opacity() * self._aparencia.opacidade)
        caneta = QPen(self._cor, 1.0)  # a cosmética já é em pixels do dispositivo: 1, em qualquer escala da tela
        caneta.setCosmetic(True)
        if self._pares is not None:
            self._pintar_a_envoltoria(p, caneta, opcao.exposedRect if opcao is not None else None)
            return
        # A linha e os pontos em pixels da tela (ver o começo do arquivo): a transformação da vista vai para o NumPy,
        # e o QPainter desenha sem ela. O recorte da caixa continua valendo (ele é da tela, não da transformação).
        t = p.transform()
        poligonos = [
            _poligono(x * t.m11() + y * t.m21() + t.dx(), x * t.m12() + y * t.m22() + t.dy()) for x, y in self._linhas
        ]
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(caneta)
        for poligono in poligonos:
            p.drawPolyline(poligono)
        if self._pontos:
            ponto = QPen(self._cor, 4.0 * self._dpr)
            ponto.setCosmetic(True)
            ponto.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(ponto)
            for poligono in poligonos:
                p.drawPoints(poligono)
        p.restore()

    def _pintar_a_envoltoria(self, p: QPainter, caneta: QPen, exposto: QRectF | None) -> None:
        comeco = time.perf_counter()
        x, y, topo = self._expostas(exposto)
        # Sem antialiasing: cada linha cai no centro de um pixel e o pinta inteiro, sem borrar as vizinhas.
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        caneta.setCapStyle(Qt.PenCapStyle.SquareCap)
        if topo is not None and self.faixa_translucida is not None:
            faixa = QColor(self._cor)
            faixa.setAlphaF(self.faixa_translucida)
            if not self._pintar_as_colunas(p, x[0::2], y[0::2], y[1::2], faixa):
                caneta.setColor(faixa)
                self._uma_linha_por_coluna(p, caneta, x, y)
                caneta.setColor(self._cor)
            p.setPen(caneta)
            p.drawPath(topo)
        else:
            if self.ciclos is not None:
                centros, minimos, maximos, opacidade = self.ciclos
                faixa = QColor(self._cor)
                faixa.setAlphaF(opacidade)
                if self._contorno_dos_ciclos is not None:
                    p.fillPath(self._contorno_dos_ciclos, faixa)
                elif not self._pintar_as_colunas(p, centros, minimos, maximos, faixa):
                    ha = np.isfinite(minimos) & np.isfinite(maximos)
                    caneta.setColor(faixa)
                    pares = np.column_stack([minimos[ha], maximos[ha]]).ravel()
                    self._uma_linha_por_coluna(p, caneta, np.repeat(centros[ha], 2), pares)
                    caneta.setColor(self._cor)
            if not self._pintar_as_colunas(p, x[0::2], y[0::2], y[1::2], self._cor):
                self._uma_linha_por_coluna(p, caneta, x, y)
        if self._passo == 1 and self._pares is not None and len(x) == len(self._pares[0]):
            self._custo_ms = (time.perf_counter() - comeco) * 1e3

    def _pintar_as_colunas(self, p: QPainter, x: np.ndarray, um: np.ndarray, outro: np.ndarray, cor: QColor) -> bool:
        """As colunas em ``x``, de ``um`` a ``outro`` (``colunas.pintar_as_colunas``). ``False``: nada foi pintado."""
        t = p.transform()
        if t.m12() or t.m21():
            return False
        # Poucas colunas opacas saem mais rápido como linhas. As translúcidas, nunca: duas no mesmo pixel somariam a
        # transparência, e o pedaço que um cursor repinta ficaria mais claro que o resto.
        if cor.alpha() == 255 and p.opacity() >= 1:
            area = abs(t.m22() * float((outro - um).sum())) * self._dpr * self._passo
            if area < AREA_PEQUENA:
                return False
        um, outro = (um * t.m22() + t.dy()) * self._dpr, (outro * t.m22() + t.dy()) * self._dpr
        x = (x * t.m11() + t.dx()) * self._dpr
        p.save()
        p.resetTransform()
        p.scale(1.0 / self._dpr, 1.0 / self._dpr)
        pintou = pintar_as_colunas(p, x, np.minimum(um, outro), np.maximum(um, outro), cor, self._passo)
        p.restore()
        return pintou

    def ponto_mais_proximo(self, x: float) -> QPointF | None:
        """O ponto desenhado mais perto do tempo ``x`` (para a dica de valor): o centro da coluna ou a amostra."""
        c = self._consulta
        if c is None or not len(c):
            return None
        if isinstance(c, Amostras):
            i = int(np.clip(np.searchsorted(c.indices, (x - self._origem) * self._taxa), 0, len(c) - 1))
            return QPointF(self.tempo_da_amostra(c.indices[i]), float(c.valores[i]))
        col = int(np.clip(np.searchsorted(c.bordas, (x - self._origem) * self._taxa, side="right") - 1, 0, len(c) - 1))
        return QPointF(self.tempo_da_amostra((c.bordas[col] + c.bordas[col + 1] - 1) / 2), float(c.maximos[col]))

    def valor_em(self, x: float) -> tuple[float, float, float] | None:
        """O que o "Valores" mostra no tempo ``x`` da caixa: ``(tempo, mínimo, máximo)`` do desenho de agora. De perto
        (as amostras), a amostra mais perto (o mínimo e o máximo são ela); de longe, o mínimo e o máximo da coluna de
        pixel. None sem desenho ou numa coluna vazia. O tempo e os valores são do traço (sem a escala própria)."""
        c = self._consulta
        if c is None or not len(c):
            return None
        kx, cx, _, _ = self._escala_propria()
        posicao = ((x - cx) / kx - self._origem) * self._taxa
        if isinstance(c, Amostras):
            i = int(np.clip(np.searchsorted(c.indices, posicao), 0, len(c) - 1))
            if i > 0 and abs(c.indices[i - 1] - posicao) < abs(c.indices[i] - posicao):
                i -= 1
            valor = float(c.valores[i])
            return (self.tempo_da_amostra(c.indices[i]), valor, valor) if math.isfinite(valor) else None
        col = int(np.clip(np.searchsorted(c.bordas, posicao, side="right") - 1, 0, len(c) - 1))
        minimo, maximo = float(c.minimos[col]), float(c.maximos[col])
        if not (math.isfinite(minimo) and math.isfinite(maximo)):
            return None
        return self.tempo_da_amostra((c.bordas[col] + c.bordas[col + 1] - 1) / 2), minimo, maximo

    def candidatos(self, x0: float, x1: float) -> tuple[np.ndarray, np.ndarray]:
        """Os pontos desenhados entre ``x0`` e ``x1`` (nas unidades da caixa, com a escala própria), onde uma anotação
        pode grudar: de perto, as amostras; de longe, o mínimo e o máximo de cada coluna."""
        c = self._consulta
        if c is None or not len(c):
            return np.empty(0), np.empty(0)
        kx, cx, ky, cy = self._escala_propria()
        if isinstance(c, Amostras):
            t, v = self._origem + c.indices / self._taxa, np.asarray(c.valores, dtype=float)
        else:
            centros = self._origem + (c.bordas[:-1] + c.bordas[1:] - 1) / (2 * self._taxa)
            t = np.concatenate([centros, centros])
            v = np.concatenate([np.asarray(c.minimos, dtype=float), np.asarray(c.maximos, dtype=float)])
        xs = kx * t + cx
        dentro = (xs >= min(x0, x1)) & (xs <= max(x0, x1)) & np.isfinite(v)
        return xs[dentro], ky * v[dentro] + cy

    def de_tantas_em_tantas(self, passo: int) -> tuple[np.ndarray, np.ndarray]:
        """O tempo e o valor (no traço) das amostras visíveis cujo número no canal é múltiplo de ``passo``."""
        c = self._consulta
        if c is None or not len(c):
            return np.empty(0), np.empty(0)
        i0, i1 = (
            (int(c.indices[0]), int(c.indices[-1]) + 1)
            if isinstance(c, Amostras)
            else (int(c.bordas[0]), int(c.bordas[-1]))
        )
        i0, i1 = max(i0, 0), min(i1, self._piramide.n_amostras)
        primeira = -(-(i0 + self._inicio) // passo) * passo - self._inicio
        indices = np.arange(primeira, i1, passo)
        valores = np.asarray(self._amostras[primeira:i1:passo], dtype=np.float64) * self._escala + self._deslocamento
        finitos = np.isfinite(valores)
        return self._origem + indices[finitos] / self._taxa, valores[finitos]

    def colunas_ligadas(self) -> tuple[np.ndarray, np.ndarray]:
        """O mínimo e o máximo de cada coluna visível, como desenhados (cada uma encosta na anterior)."""
        assert isinstance(self._consulta, Envoltoria)
        return _colunas_ligadas(self._consulta.minimos, self._consulta.maximos)

    def ponta_visivel(self) -> QPointF | None:
        """O último ponto visível do traço (o meio da última coluna), no tempo e na unidade dele."""
        c = self._consulta
        if c is None or not len(c):
            return None
        if isinstance(c, Amostras):
            finitos = np.flatnonzero(np.isfinite(c.valores))
            if not len(finitos):
                return None
            i = int(finitos[-1])
            return QPointF(self.tempo_da_amostra(c.indices[i]), float(c.valores[i]))
        finitos = np.flatnonzero(np.isfinite(c.maximos))
        if not len(finitos):
            return None
        i = int(finitos[-1])
        return QPointF(self.tempo_da_amostra(c.bordas[i + 1] - 1), float(max(c.maximos[i], c.minimos[i])))

    def amostras_em(self, x0: float, x1: float, maximo: int = 1 << 16) -> tuple[np.ndarray, np.ndarray]:
        """As amostras entre ``x0`` e ``x1`` (nas unidades da caixa), direto dos dados e não do desenho; com mais de
        ``maximo``, os :meth:`candidatos` (os extremos de cada coluna)."""
        a, b = sorted(self.janela_do_traco(x0, x1))
        i0 = max(0, math.ceil((a - self._origem) * self._taxa))
        i1 = min(self._piramide.n_amostras, math.floor((b - self._origem) * self._taxa) + 1)
        if i1 <= i0:
            return np.empty(0), np.empty(0)
        if i1 - i0 > maximo:
            x, y = self.candidatos(x0, x1)
            ordem = np.argsort(x, kind="stable")
            return x[ordem], y[ordem]
        kx, cx, ky, cy = self._escala_propria()
        v = np.asarray(self._amostras[i0:i1], dtype=np.float64) * self._escala + self._deslocamento
        t = self._origem + np.arange(i0, i1) / self._taxa
        finitos = np.isfinite(v)
        return kx * t[finitos] + cx, ky * v[finitos] + cy

    def distancia_em_pixels(self, x: float, y: float) -> float:
        """Quantos pixels da tela separam o ponto ``(x, y)`` (nas unidades da vista) do desenho do traço: de perto,
        da linha entre as amostras; de longe, das linhas verticais das colunas em volta do ponto, como desenhadas.
        ``inf`` sem desenho. Serve para selecionar o traço clicando perto dele (``graficos/clique.py``)."""
        c, vb = self._consulta, self.getViewBox()
        if c is None or not len(c) or vb is None:
            return math.inf
        largura_px, altura_px = vb.viewPixelSize()
        kx, cx, ky, cy = self._escala_propria()  # o ponto e o pixel no tempo e na unidade do traço
        x, y = (x - cx) / kx, (y - cy) / ky
        largura_px, altura_px = largura_px / abs(kx), altura_px / abs(ky)
        if isinstance(c, Amostras):
            return distancia_a_linha(x, y, self._origem + c.indices / self._taxa, c.valores, largura_px, altura_px)
        centros = self._origem + (c.bordas[:-1] + c.bordas[1:] - 1) / (2 * self._taxa)
        mn, mx = _colunas_ligadas(c.minimos, c.maximos)
        return distancia_a_colunas(x, y, centros, mn, mx, largura_px, altura_px)
