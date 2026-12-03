"""Os limites de um eixo, digitados (o pedido de 03/12/2026: o zoom do mouse é fluido, mas não é preciso).

**O gesto:** o duplo clique nos números de um eixo abre dois campos nas pontas dele, onde os limites estão: no x, o
começo à esquerda e o fim à direita; no y, o fim em cima e o começo embaixo. Os campos vêm com os limites de agora,
na unidade que o eixo mostra (com o prefixo dele: "kHz", "mV"), e o foco vai para a ponta mais perto do clique. O Enter
aplica, o Tab passa de um ao outro, o Esc desiste, e o clique em outro lugar aplica o que estiver certo (como numa
planilha). Fora da edição, nada fica na tela.

**Os números:** um número sozinho está na unidade do eixo (num eixo em kHz, "0,1" é 100 Hz); com o prefixo ou com a
unidade, vale o que foi escrito ("100 Hz", "2k", "500 m"). No eixo logarítmico (a frequência do espectro), os números
são os da escala (Hz) e têm de ser positivos.

**A conta:** os números do eixo são os do traço de referência, pela escala dele (``na vista = k·u + c``:
``EixoDoTema.conversao``, ``graficos/escalas.py``). Os limites vão para a caixa, sem folga (``setXRange`` e
``setYRange``): ela passa a mostrar exatamente o que foi digitado, e é uma mudança da caixa, como o "Ajustar" (o
"Voltar" a desfaz).

Vale para todo gráfico com o ``EixoDoTema`` (as vistas da Análise, o ao vivo da Aquisição); as Figuras têm os
limites no painel de propriedades.
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QWidget

from ..componentes.numeros import NumeroInvalido, decimal, formatar_si, ler_numero
from ..idioma import N_, t
from ..tema.aplicar import aparencia
from ..tema.fontes import fonte_mono
from ..tema.tokens import RAIOS, TAMANHOS

_SO_O_NUMERO = re.compile(r"^[+-]?[0-9.,]*[0-9][0-9.,]*(?:[eE][+-]?[0-9]+)?$")
ALTURA = 24          # px: a de um campo compacto
FOLGA = 2            # px entre o campo e a borda do eixo


class LimitesInvalidos(ValueError):
    """Os dois textos não formam uma faixa que o eixo aceita (a mensagem diz por quê)."""


def _horizontal(eixo) -> bool:
    return eixo.orientation in ("bottom", "top")


def escala_mostrada(eixo) -> float:
    """O fator entre o valor do traço e o número escrito no eixo (o prefixo do SI: 1e-3 num eixo em kHz)."""
    return 1.0 if eixo.logMode else float(eixo.scale) * float(eixo.autoSIPrefixScale)


def unidade_mostrada(eixo) -> str:
    """A unidade como o rótulo do eixo a escreve ("kHz"); no logarítmico, sem o prefixo (as marcas o trazem)."""
    unidade = eixo.labelUnits or ""
    return unidade if eixo.logMode else f"{eixo.labelUnitPrefix or ''}{unidade}"


def limites_mostrados(eixo) -> tuple[float, float]:
    """Os limites do eixo agora, no valor do traço (sem o prefixo; no logarítmico, a frequência, e não o log10)."""
    a, b = sorted(float(v) for v in eixo.range)
    return (10.0 ** a, 10.0 ** b) if eixo.logMode else (a, b)


def texto_do_limite(eixo, valor: float) -> str:
    """O número como o campo o mostra: na unidade do eixo, com 6 algarismos (no logarítmico, com o prefixo: "100k")."""
    if eixo.logMode:
        return formatar_si(valor, "", 4).replace(" ", "")
    return decimal(f"{valor * escala_mostrada(eixo):.6g}").replace("-", "−")


def ler_limite(eixo, texto: str) -> float:
    """O valor do traço que ``texto`` pede (ver o começo do arquivo). Levanta :class:`NumeroInvalido`."""
    limpo = texto.strip().replace("−", "-")
    if _SO_O_NUMERO.match(limpo.replace(" ", "")):
        return ler_numero(limpo) / escala_mostrada(eixo)
    return ler_numero(limpo, eixo.labelUnits or "")


def faixa_na_vista(eixo, inicio: float, fim: float) -> tuple[float, float]:
    """Os limites ``inicio`` e ``fim`` (no valor do traço) na coordenada da caixa. Levanta :class:`LimitesInvalidos`."""
    if not (math.isfinite(inicio) and math.isfinite(fim)):
        raise LimitesInvalidos(N_("os limites têm de ser finitos"))
    if inicio >= fim:
        raise LimitesInvalidos(N_("o começo tem de ser menor que o fim"))
    if eixo.logMode:
        if inicio <= 0:
            raise LimitesInvalidos(N_("no eixo logarítmico, os limites são positivos"))
        return math.log10(inicio), math.log10(fim)
    k, c = eixo.conversao
    a, b = k * inicio + c, k * fim + c
    return (a, b) if a <= b else (b, a)


def aplicar_limites(eixo, inicio: float, fim: float) -> None:
    """A caixa do eixo mostrando de ``inicio`` a ``fim`` (no valor do traço), sem folga."""
    a, b = faixa_na_vista(eixo, inicio, fim)
    caixa = eixo.linkedView()
    if _horizontal(eixo):
        caixa.setXRange(a, b, padding=0)
    else:
        caixa.setYRange(a, b, padding=0)


class _Ponta(QFrame):
    """Um campo numa ponta do eixo: o número e a unidade."""

    def __init__(self, parent: QWidget, texto: str, unidade: str, dica: str):
        super().__init__(parent)
        self.setObjectName("ponta_do_eixo")
        t = aparencia().tema
        self.setStyleSheet(
            f"#ponta_do_eixo {{ background: {t.elevada}; border: 1px solid {t.acento}; "
            f"border-radius: {RAIOS['campo']}px; }}"
            f"#ponta_do_eixo[invalida=\"true\"] {{ border-color: {t.erro}; }}"
            f"#ponta_do_eixo QLineEdit {{ background: transparent; border: none; color: {t.texto}; padding: 0; }}"
            f"#ponta_do_eixo QLabel {{ background: transparent; color: {t.texto2}; }}")
        linha = QHBoxLayout(self)
        linha.setContentsMargins(6, 0, 6, 0)
        linha.setSpacing(3)
        self.campo = QLineEdit(texto)
        self.campo.setFont(fonte_mono(TAMANHOS["legenda"]))
        self.campo.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)   # junto da unidade
        self.campo.setToolTip(dica)
        self.campo.setAccessibleName(dica)
        medida = QFontMetrics(self.campo.font())
        self.campo.setFixedWidth(min(150, max(medida.horizontalAdvance(texto), medida.horizontalAdvance("−000,000")) + 8))
        linha.addWidget(self.campo)
        self.unidade = QLabel(unidade)
        self.unidade.setVisible(bool(unidade))
        linha.addWidget(self.unidade)
        self.setFixedHeight(ALTURA)
        self.adjustSize()

    def marcar(self, erro: str | None) -> None:
        self.setProperty("invalida", "true" if erro else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        if erro:
            self.campo.setToolTip(erro)


class EdicaoDosLimites(QObject):
    """Os dois campos sobre as pontas de um eixo, enquanto o usuário digita (ver o começo do arquivo). Fica em
    ``eixo.edicao`` até fechar."""

    def __init__(self, eixo, ponto=None):
        grafico = eixo.scene().views()[0]
        # Filho do viewport, e não do eixo: um QObject filho de um item do PyQtGraph, apagado com o deleteLater,
        # derrubava o processo quando o gráfico era apagado depois (o teardown dos testes).
        super().__init__(grafico.viewport())
        self.eixo = eixo
        self.area = grafico.viewport()
        inicio, fim = limites_mostrados(eixo)
        unidade = unidade_mostrada(eixo)
        self.inicio = _Ponta(self.area, texto_do_limite(eixo, inicio), unidade, self.tr("O começo do eixo"))
        self.fim = _Ponta(self.area, texto_do_limite(eixo, fim), unidade, self.tr("O fim do eixo"))
        self._originais = (self.inicio.campo.text(), self.fim.campo.text())
        self._posicionar(grafico)
        for ponta in (self.inicio, self.fim):
            ponta.campo.returnPressed.connect(self.aplicar)
            ponta.campo.installEventFilter(self)
            ponta.campo.textEdited.connect(lambda _t, p=ponta: p.marcar(None))
            ponta.show()
            ponta.raise_()
        self.area.installEventFilter(self)
        QApplication.instance().focusChanged.connect(self._foco_mudou)
        primeiro = self._mais_perto(ponto)
        primeiro.campo.setFocus(Qt.FocusReason.MouseFocusReason)
        primeiro.campo.selectAll()

    @property
    def campos(self) -> tuple[QLineEdit, QLineEdit]:
        return self.inicio.campo, self.fim.campo

    def _posicionar(self, grafico) -> None:
        r = grafico.mapFromScene(self.eixo.mapRectToScene(self.eixo.rect())).boundingRect()
        largura_da_area = self.area.width()
        altura_da_area = self.area.height()

        def por(ponta: _Ponta, x: int, y: int) -> None:
            x = max(0, min(x, largura_da_area - ponta.width()))
            y = max(0, min(y, altura_da_area - ponta.height()))
            ponta.move(QPoint(x, y))

        orientacao = self.eixo.orientation
        if orientacao == "bottom":
            por(self.inicio, r.left(), r.top() + FOLGA)
            por(self.fim, r.right() - self.fim.width(), r.top() + FOLGA)
        elif orientacao == "top":
            por(self.inicio, r.left(), r.bottom() - ALTURA - FOLGA)
            por(self.fim, r.right() - self.fim.width(), r.bottom() - ALTURA - FOLGA)
        elif orientacao == "left":
            por(self.fim, r.left(), r.top())
            por(self.inicio, r.left(), r.bottom() - ALTURA)
        else:
            por(self.fim, r.right() - self.fim.width(), r.top())
            por(self.inicio, r.right() - self.inicio.width(), r.bottom() - ALTURA)

    def _mais_perto(self, ponto) -> _Ponta:
        if ponto is None:
            return self.inicio
        if _horizontal(self.eixo):
            return self.inicio if ponto.x() < self.eixo.width() / 2 else self.fim
        return self.fim if ponto.y() < self.eixo.height() / 2 else self.inicio

    # ------------------------------------------------------------------ aplicar e fechar

    def _ler(self) -> tuple[float, float] | None:
        """Os dois limites, ou None (com a ponta errada marcada)."""
        valores = []
        for ponta in (self.inicio, self.fim):
            try:
                valores.append(ler_limite(self.eixo, ponta.campo.text()))
            except NumeroInvalido as e:
                ponta.marcar(str(e))
                return None
        try:
            faixa_na_vista(self.eixo, *valores)
        except LimitesInvalidos as e:
            self.inicio.marcar(t(str(e)))
            self.fim.marcar(t(str(e)))
            return None
        return valores[0], valores[1]

    def aplicar(self) -> bool:
        """Aplica os dois limites e fecha; com um deles errado, marca a ponta e fica aberta."""
        if (self.inicio.campo.text(), self.fim.campo.text()) == self._originais:
            self.fechar()
            return True
        valores = self._ler()
        if valores is None:
            return False
        self.fechar()
        aplicar_limites(self.eixo, *valores)
        return True

    def fechar(self) -> None:
        if getattr(self.eixo, "edicao", None) is self:
            self.eixo.edicao = None
        try:
            QApplication.instance().focusChanged.disconnect(self._foco_mudou)
        except (RuntimeError, TypeError):
            pass
        self.area.removeEventFilter(self)
        for ponta in (self.inicio, self.fim):
            ponta.hide()
            ponta.deleteLater()
        self.deleteLater()

    def _foco_mudou(self, _antes, depois) -> None:
        if depois is None or depois in self.campos:
            return                               # outra janela do sistema, ou o Tab entre os dois: continua
        if self._ler() is not None:
            self.aplicar()
        else:
            self.fechar()

    def eventFilter(self, objeto, evento) -> bool:
        tipo = evento.type()
        if objeto is self.area and tipo == QEvent.Type.Resize:
            self.fechar()                        # as pontas sairiam do lugar
        elif objeto in self.campos and tipo == QEvent.Type.KeyPress:
            if evento.key() == Qt.Key.Key_Escape:
                self.fechar()
                return True
            if evento.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                outro = self.fim if objeto is self.inicio.campo else self.inicio
                outro.campo.setFocus(Qt.FocusReason.TabFocusReason)
                outro.campo.selectAll()
                return True
        return False


def editar_os_limites(eixo, ponto=None) -> EdicaoDosLimites | None:
    """Abre os campos nas pontas de ``eixo`` (``ponto``: onde foi o clique, na coordenada do eixo), ou None se o
    eixo não está num gráfico."""
    if eixo.linkedView() is None or eixo.scene() is None or not eixo.scene().views():
        return None
    anterior = getattr(eixo, "edicao", None)
    if anterior is not None:
        anterior.fechar()
    eixo.edicao = EdicaoDosLimites(eixo, ponto)
    return eixo.edicao
