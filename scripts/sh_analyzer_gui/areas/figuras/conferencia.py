"""A conferência da figura (docs/gui-melhorias.md, 5.6): os avisos do verificador (``dados/verificador.py``) embaixo
da página, cada um com o "Corrigir" (o que tem conserto) ou o "Mostrar" (escolhe o painel do aviso). A barra fecha
pela seta; o número de avisos fica nela."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from ...componentes.basicos import Botao
from ...dados.verificador import Aviso
from ...tema.icones import IconeDoTema

MAXIMO_NA_LISTA = 8
"""Os avisos mostrados de uma vez (os primeiros; a barra conta todos)."""


class ConferenciaDaFigura(QFrame):
    corrigirPedido = Signal(object)          # o Aviso
    mostrarPedido = Signal(str)              # o painel do aviso

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("conferencia_da_figura")
        self.avisos: list[Aviso] = []
        self.cabeca = QToolButton()
        self.cabeca.setObjectName("abrir_a_conferencia")
        self.cabeca.setCheckable(True)
        self.cabeca.setChecked(True)
        self.cabeca.setAutoRaise(True)
        self.cabeca.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.cabeca.setToolTip(self.tr("O que a revista recusa ou o leitor não enxerga: a letra pequena, a linha fina, "
                                       "o raster baixo, as cores que se confundem, os textos sobrepostos e o eixo sem "
                                       "a unidade"))
        self._icone = IconeDoTema(self.cabeca, "ok")
        self.cabeca.toggled.connect(self._abrir)
        self.corpo = QWidget()
        self.linhas = QVBoxLayout(self.corpo)
        self.linhas.setContentsMargins(12, 0, 12, 6)
        self.linhas.setSpacing(2)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(4, 2, 4, 2)
        coluna.setSpacing(0)
        coluna.addWidget(self.cabeca, 0, Qt.AlignmentFlag.AlignLeft)
        coluna.addWidget(self.corpo)
        self.mostrar([])

    def mostrar(self, avisos: list[Aviso]) -> None:
        self.avisos = list(avisos)
        while self.linhas.count():
            item = self.linhas.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        n = len(self.avisos)
        self.cabeca.setText(self.tr("Conferência: nada a acusar") if not n else
                            self.tr("Conferência: 1 aviso") if n == 1 else
                            self.tr("Conferência: {} avisos").format(n))
        self._icone.trocar("alerta" if n else "ok")
        for aviso in self.avisos[:MAXIMO_NA_LISTA]:
            self.linhas.addWidget(self._linha(aviso))
        if n > MAXIMO_NA_LISTA:
            resto = QLabel(self.tr("… e mais {}: corrija os de cima e a lista anda").format(n - MAXIMO_NA_LISTA))
            resto.setProperty("papel", "secundario")
            self.linhas.addWidget(resto)
        self.cabeca.setEnabled(bool(n))
        self.corpo.setVisible(bool(n) and self.cabeca.isChecked())

    def _linha(self, aviso: Aviso) -> QWidget:
        linha = QWidget()
        linha.setObjectName(f"aviso_{aviso.tipo}")
        caixa = QHBoxLayout(linha)
        caixa.setContentsMargins(0, 0, 0, 0)
        texto = QLabel(aviso.texto)
        texto.setWordWrap(True)
        caixa.addWidget(texto, 1)
        if aviso.conserto:
            botao = Botao(self.tr("Corrigir"), "secundario")
            botao.setObjectName("corrigir")
            botao.clicked.connect(lambda _=False, a=aviso: self.corrigirPedido.emit(a))
            caixa.addWidget(botao)
        elif aviso.painel:
            botao = Botao(self.tr("Mostrar"), "fantasma")
            botao.setObjectName("mostrar")
            botao.clicked.connect(lambda _=False, p=aviso.painel: self.mostrarPedido.emit(p))
            caixa.addWidget(botao)
        return linha

    def _abrir(self, aberta: bool) -> None:
        self.corpo.setVisible(aberta and bool(self.avisos))
