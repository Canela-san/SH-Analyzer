"""As peças das seções das propriedades da figura (``propriedades.py``, ``estilo.py``, ``elementos.py``,
``anotacoes.py``): a seção com o título e as linhas de rótulo e campo, os campos de número com o separador decimal do
aplicativo, o campo de um limite que pode ficar automático e o campo de um texto da figura, que confere a matemática
antes de aceitá-lo.

Cada seção recebe ``tentar(criar, texto, juntar)`` das propriedades: ``criar()`` monta a figura nova, que vira um
passo de desfazer com ``texto`` (``juntar``: os passos seguidos do mesmo campo viram um só).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable

from PySide6.QtCore import QEvent, QLocale, QObject, Qt, Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...componentes.acessibilidade import rotular
from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import formatar_si, separador_decimal
from ...configuracao import gravar, ler_texto
from ...dados.desenho_da_figura import erro_no_texto
from ...dados.figura import Figura

Tentar = Callable[[Callable[[], Figura], str, bool], None]


def local() -> QLocale:
    """Os números dos campos com o separador decimal do aplicativo."""
    loc = (
        QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil)
        if separador_decimal() == ","
        else QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    )
    loc.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
    return loc


def campo_decimal(sufixo: str, minimo: float, maximo: float, passo: float, casas: int = 1) -> QDoubleSpinBox:
    campo = QDoubleSpinBox()
    campo.setLocale(local())
    campo.setDecimals(casas)
    campo.setRange(minimo, maximo)
    campo.setSingleStep(passo)
    campo.setSuffix(f" {sufixo}")
    campo.setKeyboardTracking(False)
    return campo


CHAVE_DAS_FECHADAS = "figuras/secoes_fechadas"


def secoes_fechadas() -> set[str]:
    """As seções das propriedades que o usuário fechou (lembradas entre as aberturas)."""
    try:
        dados = json.loads(ler_texto(CHAVE_DAS_FECHADAS) or "[]")
    except ValueError:
        return set()
    return {d for d in dados if isinstance(d, str)} if isinstance(dados, list) else set()


def lembrar_secao(chave: str, fechada: bool) -> None:
    fechadas = secoes_fechadas()
    (fechadas.add if fechada else fechadas.discard)(chave)
    gravar(CHAVE_DAS_FECHADAS, json.dumps(sorted(fechadas)))


class _CliqueNoTitulo(QObject):
    def __init__(self, ao_clicar, parent):
        super().__init__(parent)
        self._ao_clicar = ao_clicar

    def eventFilter(self, _obj, evento) -> bool:
        if evento.type() == QEvent.Type.MouseButtonPress and evento.button() == Qt.MouseButton.LeftButton:
            self._ao_clicar()
            return True
        return False


class SecaoDaFigura(QFrame):
    """O quadro de uma seção (:func:`secao`): ``aberta()`` e ``alternar()`` vêm do :func:`tornar_recolhivel`."""

    aberta: Callable[[], bool]
    alternar: Callable[[], None]
    corpo: QWidget
    rotulos: dict[int, QLabel]  # o rótulo de cada campo, pelo id dele (mostrar_linha)


def tornar_recolhivel(
    quadro: SecaoDaFigura, cabecalho: QHBoxLayout, titulo: QLabel, corpo: QWidget, chave: str
) -> None:
    """A seta e o clique no título abrem e fecham o ``corpo`` da seção; o estado fica lembrado por ``chave``."""
    seta = QToolButton()
    seta.setObjectName("seta_da_secao")
    seta.setAutoRaise(True)
    seta.setFixedSize(16, 16)
    cabecalho.insertWidget(0, seta)
    titulo.setCursor(Qt.CursorShape.PointingHandCursor)

    def mostrar(aberta: bool) -> None:
        corpo.setVisible(aberta)
        seta.setArrowType(Qt.ArrowType.DownArrow if aberta else Qt.ArrowType.RightArrow)
        seta.setToolTip(quadro.tr("Fechar a seção") if aberta else quadro.tr("Abrir a seção"))

    def alternar() -> None:
        aberta = not corpo.isVisibleTo(quadro)
        mostrar(aberta)
        lembrar_secao(chave, not aberta)

    seta.clicked.connect(alternar)
    titulo.installEventFilter(_CliqueNoTitulo(alternar, titulo))
    quadro.alternar = alternar
    quadro.aberta = lambda: corpo.isVisibleTo(quadro)
    mostrar(chave not in secoes_fechadas())


def secao(titulo: str | QLabel, linhas, chave: str | None = None, pai: QWidget | None = None) -> SecaoDaFigura:
    """A seção: o título e as linhas ``(rótulo, campo ou layout)``; um rótulo vazio deixa o campo sozinho. A seta (e o
    clique no título) fecha e abre a seção, lembrada por ``chave`` (o título, se ``None``). ``pai``: onde ela
    vai ficar; criar no lugar é mais barato que mudar de pai depois (o Qt refaz o estilo de tudo o que está dentro)."""
    quadro = SecaoDaFigura(pai)
    quadro.setObjectName("secao_da_figura")
    externa = QVBoxLayout(quadro)
    externa.setContentsMargins(0, 8, 0, 10)
    externa.setSpacing(6)
    rotulo_do_titulo = titulo if isinstance(titulo, QLabel) else QLabel(titulo)
    rotulo_do_titulo.setObjectName("titulo_da_secao_da_figura")
    cabecalho = QHBoxLayout()
    cabecalho.setSpacing(4)
    cabecalho.addWidget(rotulo_do_titulo, 1)
    externa.addLayout(cabecalho)
    corpo = QWidget(quadro)
    corpo.setObjectName("corpo_da_secao")
    grade = QGridLayout(corpo)
    grade.setContentsMargins(0, 0, 0, 0)
    grade.setHorizontalSpacing(10)
    grade.setVerticalSpacing(6)
    externa.addWidget(corpo)
    quadro.corpo = corpo
    quadro.rotulos = {}
    tornar_recolhivel(
        quadro, cabecalho, rotulo_do_titulo, corpo, chave or (titulo if isinstance(titulo, str) else "painel")
    )
    for i, (nome, campo) in enumerate(linhas):
        rotulo = QLabel(nome)
        rotulo.setObjectName("rotulo_da_propriedade")
        rotular(nome, campo)
        grade.addWidget(rotulo, i, 0)
        if isinstance(campo, QWidget):
            grade.addWidget(campo, i, 1)
            quadro.rotulos[id(campo)] = rotulo
        else:
            grade.addLayout(campo, i, 1)
    grade.setColumnStretch(1, 1)
    return quadro


def mostrar_linha(quadro: SecaoDaFigura, campo: QWidget, visivel: bool) -> None:
    """Mostra ou esconde a linha de ``campo`` na seção (o campo e o rótulo dele)."""
    campo.setVisible(visivel)
    rotulo = quadro.rotulos.get(id(campo))
    if rotulo is not None:
        rotulo.setVisible(visivel)


class CampoDoLimite(CampoComUnidade):
    """Um limite de eixo: um número com a unidade, ou vazio (o automático, que fica escrito apagado).
    ``limiteMudou(valor ou None)`` sai quando o usuário confirma um valor diferente."""

    limiteMudou = Signal(object)

    def __init__(self, unidade: str = "", parent: QWidget | None = None):
        super().__init__(unidade, parent=parent)
        self._limite: float | None = None
        self.valorMudou.connect(self._numero)
        self.definir_limite(None)

    @property
    def limite(self) -> float | None:
        return self._limite

    def definir_limite(self, valor: float | None, automatico: float | None = None) -> None:
        """O valor (``None``: o automático, com ``automatico`` escrito apagado). Um campo sendo editado fica."""
        if self.hasFocus() and self.isModified():
            return
        self._limite = valor
        if valor is None:
            self.definir_varios(
                formatar_si(automatico, self.unidade)
                if automatico is not None and math.isfinite(automatico)
                else self.tr("automático")
            )
        else:
            self.definir_valor(valor)

    def _confirmar(self) -> None:
        if not self.text().strip():  # apagado: volta ao automático
            if self._limite is not None:
                self._limite = None
                self.definir_varios(self.tr("automático"))
                self.limiteMudou.emit(None)
            return
        super()._confirmar()

    def _numero(self, valor: float) -> None:
        if valor != self._limite:
            self._limite = valor
            self.limiteMudou.emit(valor)


class CampoDeTexto(QLineEdit):
    """Um texto que vai para a figura (aceita a matemática do mathtext, ``$\\Delta t$``). ``textoMudou(texto ou
    None)`` sai ao confirmar um texto que se desenha (``None``: o campo vazio, o automático); um que o mathtext não
    entende fica marcado, com a razão na dica, e não sai."""

    textoMudou = Signal(object)

    def __init__(self, parent: QWidget | None = None, *, vazio_e_automatico: bool = True):
        super().__init__(parent)
        self.vazio_e_automatico = vazio_e_automatico
        self._valor: str | None = None
        self.editingFinished.connect(self._confirmar)

    def definir(self, valor: str | None, automatico: str = "") -> None:
        if self.hasFocus() and self.isModified():  # o usuário está escrevendo nele
            return
        self._valor = valor
        self.setText(valor or "")
        self.setPlaceholderText(automatico)
        self._marcar("")

    def _marcar(self, erro: str) -> None:
        self.setToolTip(erro)
        if bool(self.property("invalido")) != bool(erro):
            self.setProperty("invalido", bool(erro))
            self.style().unpolish(self)
            self.style().polish(self)

    def _confirmar(self) -> None:
        texto = self.text().strip()
        valor = (texto or None) if self.vazio_e_automatico else texto
        if (erro := erro_no_texto(texto)) is not None:
            self._marcar(self.tr("A matemática não se desenha: {}").format(erro))
            return
        self._marcar("")
        if valor != self._valor:
            self._valor = valor
            self.textoMudou.emit(valor)
