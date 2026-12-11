"""A conferência da figura (docs/gui-melhorias.md, 5.6): os avisos do verificador (``dados/verificador.py``) numa
linha embaixo da página, com o número deles; o clique abre a lista por cima, cada aviso com o "Corrigir" (o que tem
conserto) ou o "Mostrar" (escolhe o painel do aviso).

A linha tem sempre a mesma altura: a página, que cabe no espaço que sobra, não muda de tamanho quando os avisos
mudam (a lista é uma janela por cima, e não uma parte da área)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from ...componentes.basicos import Botao
from ...dados.verificador import Aviso
from ...tema.elevacao import Sombra
from ...tema.icones import IconeDoTema

MAXIMO_NA_LISTA = 8
"""Os avisos mostrados de uma vez (os primeiros; a linha conta todos)."""
LARGURA_DA_LISTA = 460


class ConferenciaDaFigura(QFrame):
    corrigirPedido = Signal(object)  # o Aviso
    mostrarPedido = Signal(str)  # o painel do aviso

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("conferencia_da_figura")
        self.avisos: list[Aviso] = []
        self.cabeca = QToolButton()
        self.cabeca.setObjectName("abrir_a_conferencia")
        self.cabeca.setAutoRaise(True)
        self.cabeca.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.cabeca.setToolTip(
            self.tr(
                "O que a revista recusa ou o leitor não enxerga: a letra pequena, a linha fina, "
                "o raster baixo, as cores que se confundem, os textos sobrepostos e o eixo sem "
                "a unidade. O clique abre a lista"
            )
        )
        self._icone = IconeDoTema(self.cabeca, "ok")
        self.cabeca.clicked.connect(self.abrir)
        # A lista: uma janela por cima (Qt.Popup), filha desta linha (fecha no clique fora, e some com ela).
        self.corpo = QFrame(self, Qt.WindowType.Popup)
        self.corpo.setObjectName("lista_da_conferencia")
        self.corpo.setFrameShape(QFrame.Shape.StyledPanel)
        Sombra(self.corpo, 0)
        self.corpo.setMinimumWidth(LARGURA_DA_LISTA)
        self.linhas = QVBoxLayout(self.corpo)
        self.linhas.setContentsMargins(10, 8, 10, 8)
        self.linhas.setSpacing(4)
        coluna = QHBoxLayout(self)
        coluna.setContentsMargins(4, 2, 4, 2)
        coluna.addWidget(self.cabeca)
        coluna.addStretch(1)
        self.mostrar([])

    def mostrar(self, avisos: list[Aviso]) -> None:
        self.avisos = list(avisos)
        while self.linhas.count():
            item = self.linhas.takeAt(0)
            if item is not None and (w := item.widget()) is not None:
                w.deleteLater()
        n = len(self.avisos)
        self.cabeca.setText(
            self.tr("Conferência: nada a acusar")
            if not n
            else self.tr("Conferência: 1 aviso")
            if n == 1
            else self.tr("Conferência: {} avisos").format(n)
        )
        self._icone.trocar("alerta" if n else "ok")
        for aviso in self.avisos[:MAXIMO_NA_LISTA]:
            self.linhas.addWidget(self._linha(aviso))
        if n > MAXIMO_NA_LISTA:
            resto = QLabel(self.tr("… e mais {}: corrija os de cima e a lista anda").format(n - MAXIMO_NA_LISTA))
            resto.setProperty("papel", "secundario")
            self.linhas.addWidget(resto)
        self.cabeca.setEnabled(bool(n))
        if not n:
            self.corpo.hide()
        elif self.corpo.isVisible():
            self._posicionar()

    def abrir(self) -> None:
        """A lista dos avisos por cima da página, logo acima desta linha."""
        if not self.avisos:
            return
        self._posicionar()
        self.corpo.show()

    def _posicionar(self) -> None:
        self.corpo.adjustSize()
        canto = self.cabeca.mapToGlobal(QPoint(0, 0))
        self.corpo.move(canto.x(), canto.y() - self.corpo.height() - 2)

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
            botao.clicked.connect(lambda _=False, a=aviso: self._pedir(self.corrigirPedido, a))
            caixa.addWidget(botao)
        elif aviso.painel:
            botao = Botao(self.tr("Mostrar"), "fantasma")
            botao.setObjectName("mostrar")
            botao.clicked.connect(lambda _=False, p=aviso.painel: self._pedir(self.mostrarPedido, p))
            caixa.addWidget(botao)
        return linha

    def _pedir(self, sinal, valor) -> None:
        self.corpo.hide()
        sinal.emit(valor)


__all__ = ["ConferenciaDaFigura"]
