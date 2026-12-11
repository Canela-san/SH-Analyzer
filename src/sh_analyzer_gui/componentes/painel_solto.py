"""Os painéis lado a lado ou por cima (docs/gui-melhorias.md, seção 1): o alfinete no título de cada painel.

**Fixo** (o padrão, menos o do Caderno): o painel é um ``QDockWidget`` da janela, ao lado das vistas, e aumentar um
diminui o gráfico. **Solto:** o mesmo dock sai do layout e vai para uma moldura (:class:`MolduraSolta`), um widget
filho da janela, por cima da área central e ancorado num lado; o gráfico ocupa o espaço inteiro por baixo. Não é o
dock flutuante do Qt: ele vira uma janela à parte, que o Wayland não deixa posicionar e que some atrás da principal.

O dock muda de pai e continua o mesmo: a ação de mostrar e recolher (a ``toggleViewAction``, com o atalho do painel),
os sinais e o estado dos widgets de dentro. A moldura segue a visibilidade dele (os eventos ``ShowToParent`` e
``HideToParent``, que chegam mesmo com a moldura escondida).

**Os modos** (:data:`MODOS`): ``fixo``; ``por_cima`` (aberto até fechar); ``recolhe`` (por cima, e recolhe ao clicar
fora, como o "auto-hide" das IDEs). O clique no alfinete alterna entre o fixo e o último modo por cima; o clique
direito no título (ou no alfinete) mostra os modos e os lados. Solto, o painel muda de tamanho pela borda de dentro,
vai para outro lado arrastando o título, volta a fixar com o duplo clique no título e fecha com o Esc.

**A memória:** o modo, o lado e o tamanho solto de cada painel ficam nas preferências (``paineis/<nome>``).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QLinearGradient, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QBoxLayout,
    QDockWidget,
    QFrame,
    QGraphicsOpacityEffect,
    QMainWindow,
    QMenu,
    QWidget,
)
from shiboken6 import isValid

from ..configuracao import gravar, ler_texto
from ..tema.aplicar import aparencia
from ..tema.icones import IconeDoTema
from ..utilidades_do_qt import aplicacao

MODOS = ("fixo", "por_cima", "recolhe")
LADOS = ("esquerda", "direita", "baixo")
OPACIDADES = (100, 95, 90, 85)
"""A opacidade do painel solto, em %: abaixo de 100, o gráfico aparece por trás."""
MENOS_NO_GRAFICO = 0.3  # com o mouse no gráfico, o painel translúcido fica 30 pontos mais transparente
SOMBRA = 10  # px: a sombra pintada na borda de dentro (e a alça do tamanho, por cima dela)
TAMANHO_MINIMO = 180  # px: o menor painel solto
FOLGA_DO_GRAFICO = 160  # px: o que sobra, no mínimo, da área por baixo de um painel solto
ARRASTO_MINIMO = 8  # px: o arrasto do título que muda o lado (menos que isso é um clique)
_AREAS = {
    "esquerda": Qt.DockWidgetArea.LeftDockWidgetArea,
    "direita": Qt.DockWidgetArea.RightDockWidgetArea,
    "baixo": Qt.DockWidgetArea.BottomDockWidgetArea,
}


@dataclass(frozen=True)
class EstadoDoPainel:
    """O que fica guardado de um painel: o modo, o lado de quando está solto e o tamanho solto (a largura nos
    lados, a altura embaixo; 0 = o tamanho que ele tinha fixo)."""

    modo: str = "fixo"
    lado: str = ""
    tamanho: int = 0
    opacidade: int = 100

    @classmethod
    def de_dict(cls, d: object, padrao: EstadoDoPainel) -> EstadoDoPainel:
        if not isinstance(d, dict):
            return padrao
        modo, lado = d.get("modo"), d.get("lado")
        modo = modo if modo is not None and modo in MODOS else padrao.modo
        lado = lado if lado is not None and lado in LADOS else padrao.lado
        tamanho = d.get("tamanho")
        tamanho = int(tamanho) if isinstance(tamanho, int | float) and 0 <= tamanho < 100_000 else padrao.tamanho
        opacidade = d.get("opacidade")
        opacidade = opacidade if opacidade in OPACIDADES else padrao.opacidade
        return cls(modo, lado, tamanho, opacidade)


class _AlcaDoTamanho(QWidget):
    """A faixa da borda de dentro da moldura: arrastar muda o tamanho do painel solto."""

    def __init__(self, painel: PainelFixavel, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("alca_do_painel_solto")
        self._painel = painel
        self._inicio: QPoint | None = None
        self._tamanho_no_inicio = 0

    def ajustar_cursor(self, lado: str) -> None:
        self.setCursor(Qt.CursorShape.SizeVerCursor if lado == "baixo" else Qt.CursorShape.SizeHorCursor)

    def mousePressEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self._inicio = evento.globalPosition().toPoint()
            self._tamanho_no_inicio = self._painel.tamanho_solto()
            evento.accept()

    def mouseMoveEvent(self, evento) -> None:
        if self._inicio is None:
            return
        d = evento.globalPosition().toPoint() - self._inicio
        lado = self._painel.lado
        # A borda de dentro: puxar para o centro aumenta o painel.
        delta = {"direita": -d.x(), "esquerda": d.x(), "baixo": -d.y()}[lado]
        self._painel.mudar_tamanho(self._tamanho_no_inicio + delta, gravar_agora=False)

    def mouseReleaseEvent(self, evento) -> None:
        if self._inicio is not None:
            self._inicio = None
            self._painel.mudar_tamanho(self._painel.tamanho_solto())


class MolduraSolta(QFrame):
    """A moldura de um painel solto: a sombra e a borda do lado de dentro, o fundo do painel, a alça do tamanho; o
    dock vai dentro. O Esc fecha o painel (o que os widgets de dentro não usam sobe até aqui)."""

    def __init__(self, painel: PainelFixavel, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("moldura_solta")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._painel = painel
        self.caixa = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self.caixa.setSpacing(0)
        self.alca = _AlcaDoTamanho(painel, self)
        aparencia().mudou.connect(self.update)
        self.hide()

    def ajustar_ao_lado(self, lado: str) -> None:
        m = SOMBRA
        self.caixa.setContentsMargins(
            m if lado == "direita" else 0, m if lado == "baixo" else 0, m if lado == "esquerda" else 0, 0
        )
        self.alca.ajustar_cursor(lado)
        self.setProperty("lado", lado)
        self._posicionar_alca()

    def _posicionar_alca(self) -> None:
        r, lado = self.rect(), self._painel.lado
        faixa = SOMBRA + 3  # a alça pega a sombra e o começo do painel
        geometria = {
            "direita": QRect(0, 0, faixa, r.height()),
            "esquerda": QRect(r.width() - faixa, 0, faixa, r.height()),
            "baixo": QRect(0, 0, r.width(), faixa),
        }[lado]
        self.alca.setGeometry(geometria)
        self.alca.raise_()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._posicionar_alca()

    def area_do_painel(self) -> QRect:
        m = self.caixa.contentsMargins()
        return self.rect().adjusted(m.left(), m.top(), -m.right(), -m.bottom())

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        dentro = self.area_do_painel()
        lado = self._painel.lado
        # A sombra: um degradê do transparente ao escuro, colado na borda de dentro.
        if lado == "direita":
            faixa, de, ate = QRect(0, 0, SOMBRA, self.height()), QPoint(0, 0), QPoint(SOMBRA, 0)
        elif lado == "esquerda":
            faixa = QRect(dentro.right() + 1, 0, SOMBRA, self.height())
            de, ate = QPoint(self.width(), 0), QPoint(dentro.right() + 1, 0)
        else:
            faixa, de, ate = QRect(0, 0, self.width(), SOMBRA), QPoint(0, 0), QPoint(0, SOMBRA)
        degrade = QLinearGradient(de, ate)
        escura = QColor(0, 0, 0, 90 if t.escuro else 45)
        degrade.setColorAt(0.0, QColor(0, 0, 0, 0))
        degrade.setColorAt(1.0, escura)
        p.fillRect(faixa, degrade)
        p.fillRect(dentro, QColor(t.superficie))
        p.setPen(QColor(t.borda_forte))
        if lado == "direita":
            p.drawLine(dentro.topLeft(), dentro.bottomLeft())
        elif lado == "esquerda":
            p.drawLine(dentro.topRight(), dentro.bottomRight())
        else:
            p.drawLine(dentro.topLeft(), dentro.topRight())

    def keyPressEvent(self, evento) -> None:
        if evento.key() == Qt.Key.Key_Escape:
            self._painel.dock.hide()
            evento.accept()
            return
        super().keyPressEvent(evento)


class PainelFixavel(QObject):
    """O alfinete de um dock de ``janela``: fixo no layout dela ou solto por cima da área central (o
    ``centralWidget`` da janela). ``casa`` é o lado do dock fixo; ``lados``, os lados em que ele pode ficar solto.

    ``acao_fixar`` (checável: marcada = fixo) vai no título do painel; ``menu`` tem os modos e os lados. ``mudou``:
    o modo, o lado ou o tamanho mudou (já gravado nas preferências)."""

    mudou = Signal()

    def __init__(
        self,
        dock: QDockWidget,
        janela: QMainWindow,
        casa: str,
        *,
        lados: tuple[str, ...] | None = None,
        padrao: EstadoDoPainel | None = None,
        tamanho_fixo: Callable[[], int] | None = None,
        titulo: QWidget | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent or dock)
        self.dock, self.janela, self.casa = dock, janela, casa
        self.lados = lados or (casa,)
        self.padrao = padrao or EstadoDoPainel(lado=casa)
        if self.padrao.lado not in self.lados:
            self.padrao = replace(self.padrao, lado=casa)
        self._tamanho_fixo_padrao = tamanho_fixo
        self.chave = f"paineis/{dock.objectName()}"
        self._estado = self._ler()
        self._ultimo_por_cima = self._estado.modo if self._estado.modo != "fixo" else "por_cima"
        self._solto = False
        self._tamanho_quando_fixo = 0
        self.moldura = MolduraSolta(self, janela)
        self._titulo = titulo
        self._arrasto: QPoint | None = None
        self._guia: QFrame | None = None
        self._ouvindo_cliques = False

        nome = dock.windowTitle()
        self.acao_fixar = QAction(self.tr("Fixar o painel ao lado: {}").format(nome), dock)
        self.acao_fixar.setObjectName(f"fixar_{dock.objectName()}")
        self.acao_fixar.setCheckable(True)
        self.acao_fixar.triggered.connect(self._alfinete_clicado)
        self._icone = IconeDoTema(self.acao_fixar, "alfinete")
        self.menu = QMenu(dock)
        self.menu.setObjectName(f"menu_do_alfinete_{dock.objectName()}")
        grupo = QActionGroup(self.menu)
        self.acoes_dos_modos: dict[str, QAction] = {}
        for modo, texto in (
            ("fixo", self.tr("Fixo ao lado (divide o espaço)")),
            ("por_cima", self.tr("Por cima, aberto até fechar")),
            ("recolhe", self.tr("Por cima, recolhe ao clicar fora")),
        ):
            a = self.menu.addAction(texto)
            a.setCheckable(True)
            a.setActionGroup(grupo)
            a.triggered.connect(lambda _=False, m=modo: self.definir_modo(m))
            self.acoes_dos_modos[modo] = a
        self.acoes_dos_lados: dict[str, QAction] = {}
        if len(self.lados) > 1:
            self.menu.addSeparator()
            nomes = {
                "esquerda": self.tr("Solto à esquerda"),
                "direita": self.tr("Solto à direita"),
                "baixo": self.tr("Solto embaixo"),
            }
            grupo_dos_lados = QActionGroup(self.menu)
            for lado in self.lados:
                a = self.menu.addAction(nomes[lado])
                a.setCheckable(True)
                a.setActionGroup(grupo_dos_lados)
                a.triggered.connect(lambda _=False, lado=lado: self.definir_lado(lado))
                self.acoes_dos_lados[lado] = a
        self.menu.addSeparator()
        submenu = self.menu.addMenu(self.tr("Transparência quando solto"))
        submenu.setObjectName(f"transparencia_{dock.objectName()}")
        grupo_das_opacidades = QActionGroup(submenu)
        self.acoes_das_opacidades: dict[int, QAction] = {}
        for opacidade in OPACIDADES:
            texto = (
                self.tr("Opaco") if opacidade == 100 else self.tr("{} % (o gráfico aparece atrás)").format(opacidade)
            )
            a = submenu.addAction(texto)
            a.setCheckable(True)
            a.setActionGroup(grupo_das_opacidades)
            a.triggered.connect(lambda _=False, o=opacidade: self.definir_opacidade(o))
            self.acoes_das_opacidades[opacidade] = a
        self._no_grafico = False
        dock.installEventFilter(self)
        if titulo is not None:
            titulo.installEventFilter(self)
            titulo.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            titulo.customContextMenuRequested.connect(lambda pos: self.menu.popup(titulo.mapToGlobal(pos)))
        self._central = janela.centralWidget()
        if self._central is not None:
            self._central.installEventFilter(self)
        self._mostrar_estado()

    # ------------------------------------------------------------------ o estado

    @property
    def modo(self) -> str:
        return self._estado.modo

    @property
    def lado(self) -> str:
        return self._estado.lado or self.casa

    @property
    def solto(self) -> bool:
        return self._solto

    def estado(self) -> EstadoDoPainel:
        return self._estado

    def _ler(self) -> EstadoDoPainel:
        try:
            dados = json.loads(ler_texto(self.chave) or "null")
        except ValueError:
            dados = None
        estado = EstadoDoPainel.de_dict(dados, self.padrao)
        return estado if estado.lado in self.lados else replace(estado, lado=self.padrao.lado)

    def _gravar(self) -> None:
        gravar(self.chave, json.dumps(asdict(self._estado)))
        self.mudou.emit()

    def aplicar(self, estado: EstadoDoPainel | None = None) -> None:
        """Põe o painel no ``estado`` (o guardado, se ``None``): o fixo volta ao layout, o solto sai dele."""
        if estado is not None:
            if estado.lado not in self.lados:
                estado = replace(estado, lado=self.padrao.lado)
            self._estado = estado
            if estado.modo != "fixo":
                self._ultimo_por_cima = estado.modo
            self._gravar()
        if self._estado.modo == "fixo":
            self._fixar()
        else:
            self._soltar()
        self._mostrar_estado()

    def voltar_ao_padrao(self) -> None:
        self.aplicar(self.padrao)

    def definir_modo(self, modo: str) -> None:
        if modo not in MODOS:
            raise ValueError(modo)
        self.aplicar(replace(self._estado, modo=modo))

    def definir_lado(self, lado: str) -> None:
        if lado not in self.lados:
            raise ValueError(lado)
        modo = self._estado.modo if self._estado.modo != "fixo" else self._ultimo_por_cima
        self.aplicar(replace(self._estado, modo=modo, lado=lado))

    def _alfinete_clicado(self, marcado: bool) -> None:
        self.definir_modo("fixo" if marcado else self._ultimo_por_cima)

    def _mostrar_estado(self) -> None:
        fixo = self._estado.modo == "fixo"
        self.acao_fixar.setChecked(fixo)
        nome = self.dock.windowTitle()
        if fixo:
            self.acao_fixar.setText(self.tr("Soltar o painel por cima: {}").format(nome))
            dica = self.tr("Soltar o painel por cima do gráfico (o clique direito mostra os modos)")
        else:
            self.acao_fixar.setText(self.tr("Fixar o painel ao lado: {}").format(nome))
            dica = self.tr(
                "Fixar o painel ao lado do gráfico (o clique direito mostra os modos; o duplo clique no "
                "título também fixa)"
            )
        self.acao_fixar.setToolTip(dica)
        self._icone.trocar("alfinete" if fixo else "alfinete_solto", "texto2" if fixo else "acento")
        self.acoes_dos_modos[self._estado.modo].setChecked(True)
        if self.lado in self.acoes_dos_lados:
            self.acoes_dos_lados[self.lado].setChecked(True)
        self.acoes_das_opacidades[self._estado.opacidade].setChecked(True)
        self._ouvir_cliques_fora()
        self._aplicar_a_opacidade()

    # ------------------------------------------------------------------ a transparência

    def definir_opacidade(self, opacidade: int) -> None:
        """A opacidade do painel solto (:data:`OPACIDADES`), guardada com o estado dele."""
        if opacidade in OPACIDADES and opacidade != self._estado.opacidade:
            self._estado = replace(self._estado, opacidade=opacidade)
            self._gravar()
            self._mostrar_estado()

    def opacidade_agora(self) -> float:
        """A opacidade em que o painel aparece agora (1: opaco): a escolhida, e menos com o mouse no gráfico."""
        if not self._solto or self._estado.opacidade >= 100:
            return 1.0
        base = self._estado.opacidade / 100
        return round(base - MENOS_NO_GRAFICO, 3) if self._no_grafico else base

    def _aplicar_a_opacidade(self) -> None:
        opacidade = self.opacidade_agora()
        efeito = self.moldura.graphicsEffect()
        if opacidade >= 1.0:
            if efeito is not None:
                self.moldura.setGraphicsEffect(None)  # pyright: ignore[reportArgumentType]  # o Qt aceita o nulo
            return
        if not isinstance(efeito, QGraphicsOpacityEffect):
            efeito = QGraphicsOpacityEffect(self.moldura)
            self.moldura.setGraphicsEffect(efeito)
        efeito.setOpacity(opacidade)

    # ------------------------------------------------------------------ fixar e soltar

    def _orientacao(self, lado: str) -> Qt.Orientation:
        return Qt.Orientation.Vertical if lado == "baixo" else Qt.Orientation.Horizontal

    def tamanho_solto(self) -> int:
        return self._limitar(self._estado.tamanho or self._tamanho_quando_fixo or self._tamanho_padrao())

    def _tamanho_padrao(self) -> int:
        if self._tamanho_fixo_padrao is not None:
            return self._tamanho_fixo_padrao()
        return 320

    def _limitar(self, tamanho: int) -> int:
        area = self._area()
        extensao = area.height() if self.lado == "baixo" else area.width()
        teto = max(TAMANHO_MINIMO, extensao - FOLGA_DO_GRAFICO - SOMBRA) if extensao > 0 else 100_000
        return int(max(TAMANHO_MINIMO, min(tamanho, teto)))

    def _soltar(self) -> None:
        if not self._solto:
            visivel = not self.dock.isHidden()
            if (
                self.dock.parentWidget() is self.janela
                and self.janela.dockWidgetArea(self.dock) != Qt.DockWidgetArea.NoDockWidgetArea
            ):
                medida = self.dock.height() if self.casa == "baixo" else self.dock.width()
                if visivel and medida > 0:
                    self._tamanho_quando_fixo = medida
                self.janela.removeDockWidget(self.dock)
            self._solto = True
            self.moldura.caixa.addWidget(self.dock)
            self.dock.setVisible(visivel)
        self.moldura.ajustar_ao_lado(self.lado)
        self.posicionar()

    def _fixar(self) -> None:
        if not self._solto:
            return
        visivel = not self.dock.isHidden()
        self._solto = False
        self.moldura.caixa.removeWidget(self.dock)
        self.moldura.hide()
        self.dock.setParent(self.janela)
        self.janela.addDockWidget(_AREAS[self.casa], self.dock)
        self.dock.setVisible(visivel)
        tamanho = self._tamanho_quando_fixo or self._tamanho_padrao()
        self.janela.resizeDocks([self.dock], [tamanho], self._orientacao(self.casa))

    def fixar_por_um_instante(self) -> bool:
        """Volta o dock ao layout sem mudar o modo guardado (antes de um ``restoreState``, que só conhece os docks
        dele); :meth:`aplicar` o solta de novo. ``True`` se ele estava solto."""
        if not self._solto:
            return False
        self._fixar()
        return True

    def _area(self) -> QRect:
        return self._central.geometry() if self._central is not None else self.janela.rect()

    def posicionar(self) -> None:
        """A moldura no lado dela, por cima da área central, com o tamanho guardado."""
        if not self._solto or not isValid(self.moldura):
            return
        area, tamanho = self._area(), self.tamanho_solto() + SOMBRA
        if self.lado == "direita":
            geometria = QRect(area.right() + 1 - tamanho, area.top(), tamanho, area.height())
        elif self.lado == "esquerda":
            geometria = QRect(area.left(), area.top(), tamanho, area.height())
        else:
            geometria = QRect(area.left(), area.bottom() + 1 - tamanho, area.width(), tamanho)
        self.moldura.setGeometry(geometria)
        if self.moldura.isVisible():
            self.moldura.raise_()

    def mudar_tamanho(self, tamanho: int, *, gravar_agora: bool = True) -> None:
        self._estado = replace(self._estado, tamanho=self._limitar(tamanho))
        self.posicionar()
        if gravar_agora:
            self._gravar()

    # ------------------------------------------------------------------ os eventos

    def eventFilter(self, obj: QObject, evento: QEvent) -> bool:
        tipo = evento.type()
        if obj is self.dock and self._solto:
            if tipo == QEvent.Type.ShowToParent:
                self.posicionar()
                self.moldura.show()
                self.moldura.raise_()
                self._ouvir_cliques_fora()
            elif tipo == QEvent.Type.HideToParent:
                self.moldura.hide()
                self._ouvir_cliques_fora()
        elif obj is self._titulo and self._solto:
            return self._evento_do_titulo(evento)
        elif obj is self._central and tipo in (QEvent.Type.Resize, QEvent.Type.Move):
            if self._solto:
                QTimer.singleShot(0, self.posicionar)
        elif obj is self._central and tipo in (QEvent.Type.Enter, QEvent.Type.Leave):
            self._no_grafico = tipo == QEvent.Type.Enter
            if self._solto and self._estado.opacidade < 100:
                self._aplicar_a_opacidade()
        elif tipo == QEvent.Type.MouseButtonPress and self._ouvindo_cliques:
            self._clique_fora(obj)
        return False

    def _evento_do_titulo(self, evento: QEvent) -> bool:
        tipo = evento.type()
        if not isinstance(evento, QMouseEvent):
            return False
        if tipo == QEvent.Type.MouseButtonDblClick and evento.button() == Qt.MouseButton.LeftButton:
            self.definir_modo("fixo")
            return True
        if len(self.lados) < 2:
            return False
        if tipo == QEvent.Type.MouseButtonPress and evento.button() == Qt.MouseButton.LeftButton:
            self._arrasto = evento.globalPosition().toPoint()
        elif tipo == QEvent.Type.MouseMove and self._arrasto is not None:
            pos = evento.globalPosition().toPoint()
            if self._guia is None and (pos - self._arrasto).manhattanLength() < ARRASTO_MINIMO:
                return False
            self._mostrar_guia(self.lado_sob(pos))
            return True
        elif tipo == QEvent.Type.MouseButtonRelease and self._arrasto is not None:
            return self._soltar_o_titulo(evento.globalPosition().toPoint())
        return False

    def _soltar_o_titulo(self, pos: QPoint) -> bool:
        """O fim do arrasto do título: o painel vai para o lado sob o mouse (``False`` num clique, sem a guia)."""
        self._arrasto = None
        if self._guia is None:
            return False
        self._guia.deleteLater()
        self._guia = None
        lado = self.lado_sob(pos)
        if lado != self.lado:
            self.definir_lado(lado)
        return True

    def lado_sob(self, pos_global: QPoint) -> str:
        """O lado da área central mais perto de ``pos_global``, entre os permitidos."""
        area = self._area()
        local = self.janela.mapFromGlobal(pos_global) - area.topLeft()
        w, h = max(area.width(), 1), max(area.height(), 1)
        distancias = {"esquerda": local.x() / w, "direita": 1 - local.x() / w, "baixo": 1 - local.y() / h}
        return min(self.lados, key=lambda lado: distancias[lado])

    def _mostrar_guia(self, lado: str) -> None:
        if self._guia is None:
            self._guia = QFrame(self.janela)
            self._guia.setObjectName("guia_do_painel_solto")
            self._guia.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            self._guia.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        area, tamanho = self._area(), self.tamanho_solto()
        geometria = {
            "direita": QRect(area.right() + 1 - tamanho, area.top(), tamanho, area.height()),
            "esquerda": QRect(area.left(), area.top(), tamanho, area.height()),
            "baixo": QRect(area.left(), area.bottom() + 1 - tamanho, area.width(), tamanho),
        }[lado]
        self._guia.setGeometry(geometria)
        self._guia.show()
        self._guia.raise_()

    def _ouvir_cliques_fora(self) -> None:
        """No modo ``recolhe``, com o painel aberto, os cliques do aplicativo passam por aqui."""
        app = aplicacao()
        ouvir = self._solto and self._estado.modo == "recolhe" and not self.dock.isHidden()
        if ouvir and not self._ouvindo_cliques:
            app.installEventFilter(self)
        elif not ouvir and self._ouvindo_cliques:
            app.removeEventFilter(self)
        self._ouvindo_cliques = ouvir

    def _clique_fora(self, obj: QObject) -> None:
        if not isinstance(obj, QWidget) or not self.moldura.isVisible():
            return
        if obj.window() is not self.moldura.window():
            return  # um menu, uma caixa de escolha aberta, um diálogo
        if obj is self.moldura or self.moldura.isAncestorOf(obj):
            return
        alternar = self.dock.toggleViewAction()
        if isinstance(obj, QAbstractButton) and getattr(obj, "defaultAction", lambda: None)() is alternar:
            return  # o botão do próprio painel: ele mesmo fecha
        self.dock.hide()
