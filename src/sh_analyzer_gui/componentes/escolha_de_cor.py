"""Escolher a cor de um traço (docs/plan-v1.5.md, TRA-01): as do tema, três paletas prontas, as recentes, o código e o
conta-gotas.

As do tema saem como a posição na paleta (elas mudam com o tema claro e o escuro); as outras, como ``#rrggbb``.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget

from .. import idioma
from ..configuracao import lembrar, ler_lista
from ..dados.aparencia_do_traco import PALETAS
from ..tema.aplicar import aparencia
from ..tema.icones import IconeDoTema
from ..tema.tokens import NOMES_DOS_TRACOS, cor_do_traco
from .folha import Folha

CHAVE_DAS_RECENTES = "graficos/cores_recentes"
MAXIMO_DE_RECENTES = 8
LADO = 20
LUPA = 9  # pixels para cada lado, no conta-gotas
AUMENTO = 8


def cores_recentes() -> list[str]:
    return [c for c in ler_lista(CHAVE_DAS_RECENTES) if re.fullmatch("#[0-9a-f]{6}", c)][:MAXIMO_DE_RECENTES]


def lembrar_a_cor(cor: str) -> None:
    lembrar(CHAVE_DAS_RECENTES, cor, MAXIMO_DE_RECENTES)


class AmostraDeCor(QToolButton):
    """Um quadrado com a cor; marcado, com a borda forte."""

    def __init__(self, cor: str, nome: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("amostra_de_cor")
        self.setFixedSize(QSize(LADO, LADO))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(nome or cor)
        self.setAccessibleName(nome or cor)
        self.setCheckable(True)
        self.pintar(cor)

    def pintar(self, cor: str) -> None:
        self.cor = cor
        self.update()

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        marcada = self.isChecked() or self.hasFocus() or self.underMouse()
        p.setPen(QPen(QColor(t.texto if marcada else t.borda_forte), 2.0 if self.isChecked() else 1.0))
        p.setBrush(QColor(self.cor))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 5, 5)


class ContaGotas(QWidget):
    """A janela inteira parada numa foto, com uma lupa no mouse: o clique pega a cor do pixel; o Esc desiste."""

    escolhida = Signal(str)

    def __init__(self, janela: QWidget):
        super().__init__(janela)
        self.setObjectName("conta_gotas")
        self.foto = janela.grab()
        self._imagem = self.foto.toImage()
        self._onde = QPoint(-100, -100)
        self.setGeometry(janela.rect())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.show()
        self.raise_()
        self.setFocus()

    def cor_em(self, ponto: QPoint) -> QColor:
        escala = self.foto.devicePixelRatio()
        x, y = int(ponto.x() * escala), int(ponto.y() * escala)
        return self._imagem.pixelColor(x, y) if self._imagem.valid(x, y) else QColor("#000000")

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        p.drawPixmap(0, 0, self.foto)
        lado = (2 * LUPA + 1) * AUMENTO
        r = QRect(self._onde.x() + 18, self._onde.y() + 18, lado, lado)
        if r.right() > self.width():
            r.moveRight(self._onde.x() - 18)
        if r.bottom() + 24 > self.height():
            r.moveBottom(self._onde.y() - 42)
        escala = self.foto.devicePixelRatio()
        fonte = QRect(self._onde.x() - LUPA, self._onde.y() - LUPA, 2 * LUPA + 1, 2 * LUPA + 1)
        dela = QRect(
            int(fonte.x() * escala), int(fonte.y() * escala), *(int(v * escala) for v in fonte.size().toTuple())
        )
        p.drawImage(r, self._imagem, dela)
        t = aparencia().tema
        p.setPen(QPen(QColor(t.texto), 1))
        p.drawRect(r)
        p.drawRect(r.center().x() - AUMENTO // 2, r.center().y() - AUMENTO // 2, AUMENTO, AUMENTO)
        placa = QRect(r.left(), r.bottom() + 2, r.width(), 20)
        p.fillRect(placa, QColor(t.elevada))
        p.drawText(placa, int(Qt.AlignmentFlag.AlignCenter), self.cor_em(self._onde).name())

    def mouseMoveEvent(self, evento) -> None:
        self._onde = evento.position().toPoint()
        self.update()

    def mousePressEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self.escolhida.emit(self.cor_em(evento.position().toPoint()).name())
        self._fechar()

    def keyPressEvent(self, evento) -> None:
        if evento.key() == Qt.Key.Key_Escape:
            self._fechar()

    def _fechar(self) -> None:
        self.hide()
        self.deleteLater()


class EscolhaDeCor(Folha):
    """``escolhida(cor)``: a posição na paleta do tema (int) ou ``#rrggbb``. ``atual``: a de agora, marcada."""

    escolhida = Signal(object)

    def __init__(self, atual: int | str | None, parent: QWidget):
        super().__init__(idioma.t("Cor"), parent)
        self.atual = atual
        self.amostras: list[AmostraDeCor] = []
        t = aparencia().tema
        grade = QGridLayout()
        grade.setHorizontalSpacing(5)
        grade.setVerticalSpacing(7)
        do_tema = [(i, cor_do_traco(i, t)[0], idioma.t(NOMES_DOS_TRACOS[i])) for i in range(len(t.tracos))]
        fileiras = [(idioma.t("Do tema"), do_tema)]
        fileiras += [(idioma.t(nome), [(c, c, c) for c in cores]) for nome, cores in PALETAS.items()]
        if recentes := cores_recentes():
            fileiras.append((idioma.t("Recentes"), [(c, c, c) for c in recentes]))
        for linha, (nome, cores) in enumerate(fileiras):
            rotulo = self.nota(nome)
            rotulo.setWordWrap(False)
            grade.addWidget(rotulo, linha, 0)
            for coluna, (valor, cor, dica) in enumerate(cores, start=1):
                amostra = AmostraDeCor(cor, dica)
                amostra.setChecked(valor == atual)
                amostra.clicked.connect(lambda _=False, v=valor: self._escolher(v))
                self.amostras.append(amostra)
                grade.addWidget(amostra, linha, coluna)
        grade.setColumnMinimumWidth(0, 150)
        self.coluna.addLayout(grade)
        linha = QHBoxLayout()
        linha.addWidget(QLabel(idioma.t("Código")))
        self.codigo = QLineEdit(atual if isinstance(atual, str) else cor_do_traco(atual or 0, t)[0])
        self.codigo.setObjectName("codigo_da_cor")
        self.codigo.setAccessibleName(idioma.t("Código da cor"))
        self.codigo.setMaximumWidth(92)
        self.codigo.setMaxLength(7)
        self.codigo.returnPressed.connect(self._do_codigo)
        linha.addWidget(self.codigo)
        self.gotas = QToolButton()
        self.gotas.setText(idioma.t("Conta-gotas"))
        self.gotas.setToolTip(idioma.t("Pega a cor de um ponto da janela"))
        self.gotas.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        IconeDoTema(self.gotas, "conta_gotas")
        self.gotas.clicked.connect(self._pegar)
        linha.addWidget(self.gotas)
        linha.addStretch(1)
        self.coluna.addLayout(linha)

    def _escolher(self, valor: int | str) -> None:
        if isinstance(valor, str):
            lembrar_a_cor(valor)
        self.close()
        self.escolhida.emit(valor)

    def _do_codigo(self) -> None:
        texto = self.codigo.text().strip().lower()
        texto = texto if texto.startswith("#") else f"#{texto}"
        if re.fullmatch("#[0-9a-f]{3}", texto):
            texto = "#" + "".join(2 * c for c in texto[1:])
        if re.fullmatch("#[0-9a-f]{6}", texto):
            self._escolher(texto)
        else:
            self.codigo.setProperty("invalido", True)
            self.codigo.setToolTip(idioma.t("O código tem seis algarismos: #1e88e5"))
            self.codigo.style().polish(self.codigo)

    def _pegar(self) -> None:
        pai = self.parentWidget()
        assert pai is not None
        self.close()
        gotas = ContaGotas(pai.window())
        gotas.escolhida.connect(self._escolher)


__all__ = ["AmostraDeCor", "ContaGotas", "EscolhaDeCor", "cores_recentes", "lembrar_a_cor"]
