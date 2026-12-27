"""Os campos das propriedades das Figuras que mais de uma seção usa: o botão de cor, o botão de ícone que liga e desliga, os
números na unidade da página e o lugar e o tamanho de um item (docs/plan-v1.5.md, FIG-02 e FIG-05)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QToolButton, QWidget

from ... import idioma
from ...componentes.escolha_de_cor import EscolhaDeCor
from ...dados.figura import UNIDADES_DA_PAGINA
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema
from ...tema.tokens import cor_do_traco
from .secoes import campo_decimal

CASAS = {"mm": 1, "cm": 2, "pol": 3, "px": 0}
LARGURA_MINIMA = 84
PASSOS = {"mm": 1.0, "cm": 0.1, "pol": 0.05, "px": 5.0}


class BotaoDeCor(QToolButton):
    """A cor de agora num quadro, que abre a escolha de cor. ``sem_cor``: o nome da opção que a tira (vazio: não há)."""

    corMudou = Signal(str)  # ``#rrggbb``, ou vazio

    def __init__(self, nome: str, sem_cor: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("botao_de_cor")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(44, 26))
        self.setToolTip(nome)
        self.setAccessibleName(nome)
        self.cor, self.sem_cor, self.varias = "", sem_cor, False
        self.folha: EscolhaDeCor | None = None
        self.clicked.connect(self.abrir)

    def mostrar(self, cor: str, varias: bool = False) -> None:
        self.cor, self.varias = cor, varias
        self.update()

    def abrir(self) -> None:
        self.folha = folha = EscolhaDeCor(self.cor or None, self)
        folha.escolhida.connect(self._escolheu)
        if self.sem_cor:
            tirar = QToolButton()
            tirar.setText(self.sem_cor)
            tirar.setObjectName("sem_cor")
            IconeDoTema(tirar, "x")
            tirar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            tirar.clicked.connect(lambda: (folha.close(), self._escolheu("")))
            folha.coluna.addWidget(tirar)
        folha.abrir_junto(self)

    def _escolheu(self, cor) -> None:
        nova = cor_do_traco(cor, aparencia().tema)[0] if isinstance(cor, int) else cor
        self.mostrar(nova)
        self.corMudou.emit(nova)

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        aceso = self.underMouse() or self.hasFocus()
        quadro = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(t.acento if self.hasFocus() else t.borda_forte if aceso else t.borda), 1.0))
        p.setBrush(QColor(t.afundada))
        p.drawRoundedRect(quadro, 6, 6)
        dentro = quadro.adjusted(4, 4, -4, -4)
        p.setPen(QPen(QColor(t.borda_forte), 1.0))
        if self.varias or not self.cor:
            p.setBrush(QColor("#ffffff"))
            p.drawRoundedRect(dentro, 3, 3)
            p.setPen(QPen(QColor(t.erro if not self.varias else t.mudo), 1.6))
            if self.varias:
                p.drawText(dentro, Qt.AlignmentFlag.AlignCenter, "…")
            else:  # sem cor: o branco cortado
                p.drawLine(dentro.bottomLeft(), dentro.topRight())
        else:
            p.setBrush(QColor(self.cor))
            p.drawRoundedRect(dentro, 3, 3)
        p.end()


def botao(nome: str, icone: str, fazer: Callable[[], object], liga: bool = False, papel: str = "texto2") -> QToolButton:
    """Um botão de ícone das propriedades; ``liga``: fica marcado."""
    b = QToolButton()
    b.setObjectName("botao_da_propriedade")
    b.setAutoRaise(True)
    b.setFixedSize(QSize(28, 26))
    b.setIconSize(QSize(16, 16))
    b.setToolTip(nome)
    b.setAccessibleName(nome)
    b.setCheckable(liga)
    IconeDoTema(b, icone, papel, papel_ligado="acento" if liga else None)
    b.clicked.connect(lambda _=False: fazer())
    return b


def fileira(*widgets: QWidget, vao: int = 4) -> QHBoxLayout:
    linha = QHBoxLayout()
    linha.setSpacing(vao)
    for w in widgets:
        linha.addWidget(w)
    linha.addStretch(1)
    return linha


def escolha(nome: str, opcoes: Mapping[str, str], ao_mudar: Callable[[str], object]) -> QComboBox:
    """Uma caixa com as ``opcoes`` (o valor e o nome dele); só a mão do usuário chama ``ao_mudar``."""
    caixa = QComboBox()
    caixa.setAccessibleName(nome)
    caixa.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    caixa.setMinimumContentsLength(8)
    for valor, texto in opcoes.items():
        caixa.addItem(idioma.t(texto), valor)
    caixa.activated.connect(lambda _i: ao_mudar(caixa.currentData()))
    return caixa


def mostrar_a_escolha(caixa: QComboBox, valores: Sequence[object]) -> None:
    """O valor comum aos itens escolhidos, ou nada, se diferem."""
    comum = valores[0] if valores and all(v == valores[0] for v in valores) else None
    caixa.setCurrentIndex(caixa.findData(comum) if comum is not None else -1)


class CampoDaPagina(QDoubleSpinBox):
    """Um número em milímetros, escrito na unidade da página (mm, cm, polegadas ou pixels)."""

    mudouMm = Signal(float)

    def __init__(self, nome: str, minimo_mm: float, maximo_mm: float, parent: QWidget | None = None):
        super().__init__(parent)
        modelo = campo_decimal("mm", minimo_mm, maximo_mm, 1.0)
        self.setLocale(modelo.locale())
        modelo.deleteLater()
        self.setKeyboardTracking(False)
        self.setToolTip(nome)
        self.setAccessibleName(nome)
        self.setMinimumWidth(
            LARGURA_MINIMA
        )  # a do Qt conta o maior número que cabe na faixa, e não a do que se escreve
        self.minimo_mm, self.maximo_mm, self.unidade, self.mm = minimo_mm, maximo_mm, "", 0.0
        self._mostrando = False
        self.na_unidade("mm")
        self.valueChanged.connect(self._mudou)

    def na_unidade(self, unidade: str) -> None:
        if unidade == self.unidade:
            return
        mostrando, self._mostrando = self._mostrando, True
        self.unidade, k = unidade, UNIDADES_DA_PAGINA[unidade]
        self.setDecimals(CASAS[unidade])
        self.setRange(self.minimo_mm / k, self.maximo_mm / k)
        self.setSingleStep(PASSOS[unidade])
        self.setSuffix(f" {unidade}")
        self.setValue(self.mm / k)
        self._mostrando = mostrando

    def entre(self, minimo_mm: float, maximo_mm: float) -> None:
        self.minimo_mm, self.maximo_mm = minimo_mm, maximo_mm
        k, self._mostrando = UNIDADES_DA_PAGINA[self.unidade], True
        self.setRange(minimo_mm / k, maximo_mm / k)
        self._mostrando = False

    def mostrar(self, mm: float, unidade: str) -> None:
        self._mostrando = True
        self.mm = mm
        self.na_unidade(unidade)
        self.setValue(mm / UNIDADES_DA_PAGINA[unidade])
        self._mostrando = False

    def _mudou(self, valor: float) -> None:
        if not self._mostrando:
            self.mm = valor * UNIDADES_DA_PAGINA[self.unidade]
            self.mudouMm.emit(self.mm)


class LugarETamanho(QWidget):
    """O x, o y, a largura, a altura e o giro de um item, dois a dois."""

    valorMudou = Signal(str, float)  # x, y, largura, altura (mm) ou giro (graus)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("lugar_e_tamanho")
        self.campos: dict[str, CampoDaPagina] = {}
        grade = QGridLayout(self)
        grade.setContentsMargins(0, 0, 0, 0)
        grade.setHorizontalSpacing(6)
        grade.setVerticalSpacing(6)
        nomes = (
            ("x", "x", self.tr("Da borda da esquerda")),
            ("y", "y", self.tr("Da borda de cima")),
            ("largura", self.tr("L"), self.tr("Largura")),
            ("altura", self.tr("A"), self.tr("Altura")),
        )
        for k, (nome, letra, dica) in enumerate(nomes):
            campo = CampoDaPagina(dica, -5000.0 if nome in "xy" else 0.1, 10000.0 if nome in "xy" else 5000.0)
            campo.setObjectName(f"item_{nome}")
            campo.mudouMm.connect(lambda v, n=nome: self.valorMudou.emit(n, v))
            self.campos[nome] = campo
            self._por(grade, letra, campo, k)
        self.giro = campo_decimal("°", -180.0, 180.0, 1.0)
        self.giro.setObjectName("item_giro")
        self.giro.setAccessibleName(self.tr("Giro"))
        self.giro.setToolTip(self.tr("Giro, em graus (positivo: no sentido contrário ao do relógio)"))
        self.giro.setWrapping(True)
        self.giro.valueChanged.connect(lambda v: None if self._mostrando else self.valorMudou.emit("giro", v))
        self.letra_do_giro = self._por(grade, "∠", self.giro, 4)
        for coluna in (1, 3):
            grade.setColumnStretch(coluna, 1)
        self._mostrando = False

    @staticmethod
    def _por(grade: QGridLayout, letra: str, campo: QWidget, k: int) -> QLabel:
        rotulo = QLabel(letra)
        rotulo.setObjectName("rotulo_da_propriedade")
        grade.addWidget(rotulo, k // 2, 2 * (k % 2))
        grade.addWidget(campo, k // 2, 2 * (k % 2) + 1)
        return rotulo

    def mostrar(self, quadro, unidade: str, com_giro: bool = True, do_conteudo: bool = False) -> None:
        """``do_conteudo``: o tamanho é o do que há dentro (um texto sem caixa), e não se escreve a altura."""
        self._mostrando = True
        for nome, campo in self.campos.items():
            campo.mostrar(getattr(quadro, nome), unidade)
        self.campos["altura"].setEnabled(not do_conteudo)
        self.giro.setValue(quadro.giro)
        self.giro.setVisible(com_giro)
        self.letra_do_giro.setVisible(com_giro)
        self._mostrando = False


__all__ = [
    "BotaoDeCor",
    "CampoDaPagina",
    "LugarETamanho",
    "botao",
    "escolha",
    "fileira",
    "mostrar_a_escolha",
]
