"""O medidor da faixa do ADC ao vivo (MOV-08): uma barra por canal, ao lado do gráfico dele, com quanto do fundo de escala o
último bloco usou. Verde até 90 %, laranja dali em diante e vermelho quando o código encosta no fim da faixa: o sinal está
cortado, e a captura precisa de uma faixa maior.

**A retenção de pico** é a dos instrumentos: a barra sobe na hora e desce em 300 ms, para dar para ler um pico curto. O traço
fino é o maior desde o começo da captura. Com a opção desligada (Configurações → Aparência), ou com o movimento reduzido, a
barra mostra o valor de cada bloco sem descer aos poucos. Nenhum número vem daqui: é só a barra.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QHelpEvent, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ... import preferencias
from ...componentes.numeros import decimal
from ...tema import movimento
from ...tema.aplicar import aparencia
from .textos import traduzir

LARGURA = 8
DESCIDA_MS = 300
QUASE_NO_FIM = 0.90
CORTADO = 0.9995
"""Uma fração da faixa acima desta é o código no fim dela (o 0 ou o 65 535 do ADC, com uma folga de 16 códigos)."""


class MedidorDaFaixa(QWidget):
    """``alturas()`` dá, para cada canal, o topo e a base da barra dele (os do gráfico)."""

    def __init__(self, alturas: Callable[[], dict[int, tuple[float, float]]], parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("medidor_da_faixa")
        self.setFixedWidth(LARGURA + 4)
        self._alturas = alturas
        self.niveis: dict[int, float] = {}
        self.maiores: dict[int, float] = {}
        aparencia().mudou.connect(self.update)

    def zerar(self) -> None:
        for canal in self.niveis:
            movimento.parar(self, f"nivel_{canal}")
        self.niveis, self.maiores = {}, {}
        self.update()

    def mostrar(self, canal: int, fracao: float) -> None:
        """``fracao`` (0 a 1) da faixa que o canal ``canal`` usou no último bloco."""
        self.maiores[canal] = max(self.maiores.get(canal, 0.0), fracao)
        atual = self.niveis.get(canal, 0.0)
        if fracao >= atual or not preferencias.retencao_de_pico():
            movimento.parar(self, f"nivel_{canal}")
            self._por(canal, fracao)
        else:
            movimento.variar(self, f"nivel_{canal}", atual, fracao, lambda v: self._por(canal, v), DESCIDA_MS)

    def _por(self, canal: int, fracao: float) -> None:
        self.niveis[canal] = float(fracao)
        self.update()

    def texto(self, canal: int) -> str:
        cento = decimal(f"{100 * self.niveis.get(canal, 0.0):.0f}")
        maior = decimal(f"{100 * self.maiores.get(canal, 0.0):.0f}")
        linhas = [
            traduzir("Canal {}: {} % da faixa do ADC no último bloco; {} % no maior até aqui").format(
                canal, cento, maior
            )
        ]
        if self.maiores.get(canal, 0.0) >= CORTADO:
            linhas.append(traduzir("O sinal encostou no fim da faixa e foi cortado: use uma faixa maior neste canal"))
        return "\n".join(linhas)

    def event(self, evento: QEvent) -> bool:
        if evento.type() == QEvent.Type.ToolTip and isinstance(evento, QHelpEvent):
            for canal, (topo, base) in self._alturas().items():
                if topo <= evento.pos().y() <= base and canal in self.niveis:
                    QToolTip.showText(evento.globalPos(), self.texto(canal), self)
                    return True
            QToolTip.hideText()
            return True
        return super().event(evento)

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for canal, (topo, base) in self._alturas().items():
            trilho = QRectF(2, topo, LARGURA, max(0.0, base - topo))
            p.setBrush(QColor(t.borda))
            p.drawRoundedRect(trilho, 2, 2)
            nivel, maior = self.niveis.get(canal, 0.0), self.maiores.get(canal, 0.0)
            if nivel > 0:
                altura = trilho.height() * min(1.0, nivel)
                p.setBrush(QColor(t.erro if nivel >= CORTADO else t.aviso if nivel >= QUASE_NO_FIM else t.ok))
                p.drawRoundedRect(QRectF(trilho.left(), trilho.bottom() - altura, LARGURA, altura), 2, 2)
            if maior > 0:
                y = trilho.bottom() - trilho.height() * min(1.0, maior)
                p.setPen(QPen(QColor(t.erro if maior >= CORTADO else t.texto), 1.5))
                p.drawLine(int(trilho.left()), round(y), int(trilho.right()), round(y))
                p.setPen(Qt.PenStyle.NoPen)
