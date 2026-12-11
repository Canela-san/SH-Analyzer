"""A crista na vista do espectrograma (CIE-05): a linha de controles (a faixa, a largura, só o que se move), o caminho por cima
do mapa, e o botão que o transforma numa fonte do projeto.

Ligar a crista (Exibir ▾) usa a faixa de frequências à vista: basta dar zoom na emissão antes. A faixa aparece no mapa e se
arrasta pelas bordas. A conta roda em segundo plano, em cima do espectrograma já pronto, e não o refaz.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QWidget
from shiboken6 import isValid

from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import decimal, formatar_si
from ...dados import espectros as esp
from ...graficos.grafico import posicao_da_linha
from ...tema.aplicar import aparencia

if TYPE_CHECKING:
    from .vistas_de_mapa import VistaDeEspectrograma


class CristaNoMapa(QWidget):
    """A linha de controles, embaixo da barra da vista (só com a crista ligada), e o que ela desenha no mapa."""

    mudou = Signal()  # outra crista (ou nenhuma)

    def __init__(self, vista: VistaDeEspectrograma):
        super().__init__(vista)
        self.setObjectName("linha_da_crista")
        self.vista = vista
        self.crista: api.cristas.Crista | None = None
        self._chave: tuple | None = None
        self._tarefa = None
        self.de, self.ate = (CampoComUnidade("Hz", 0.0, minimo=0.0, digitos=5) for _ in range(2))
        self.largura = CampoComUnidade("Hz", 1.0, minimo=1e-3, digitos=3)
        for campo, nome, dica in (
            (self.de, "crista_de", self.tr("Onde começa a faixa em que a emissão é procurada")),
            (self.ate, "crista_ate", self.tr("Onde termina a faixa em que a emissão é procurada")),
            (
                self.largura,
                "crista_largura",
                self.tr(
                    "A largura da emissão: uns 4 bins para um tom, 1 a 3 kHz para um chaveamento modulado pela rede"
                ),
            ),
        ):
            campo.setObjectName(nome)
            campo.setToolTip(dica)
            campo.setMaximumWidth(96)
        self.de.valorMudou.connect(lambda v: self._mudar(faixa_hz=(v, self.ate.valor)))
        self.ate.valorMudou.connect(lambda v: self._mudar(faixa_hz=(self.de.valor, v)))
        self.largura.valorMudou.connect(lambda v: self._mudar(largura_hz=v))
        self.so_o_que_muda = QCheckBox(self.tr("Só o que se move"))
        self.so_o_que_muda.setObjectName("crista_so_o_que_muda")
        self.so_o_que_muda.setToolTip(
            self.tr(
                "Desconta o nível que cada frequência tem quase sempre, para as linhas fixas não prenderem o caminho. "
                "Uma emissão parada some junto"
            )
        )
        self.so_o_que_muda.toggled.connect(lambda v: self._mudar(so_o_que_muda=v))
        self.botao = QPushButton(self.tr("Virar uma fonte…"))
        self.botao.setObjectName("crista_vira_fonte")
        self.botao.setToolTip(
            self.tr("Grava a frequência e o RMS da emissão no tempo como uma captura, e a abre no projeto")
        )
        self.botao.clicked.connect(lambda: vista.cristaPedida.emit(vista))
        linha = QHBoxLayout(self)
        linha.setContentsMargins(10, 2, 10, 2)
        linha.setSpacing(6)
        for rotulo, w in (
            (self.tr("Crista de"), self.de),
            (self.tr("até"), self.ate),
            (self.tr("Largura"), self.largura),
        ):
            texto = QLabel(rotulo)
            texto.setBuddy(w)
            linha.addWidget(texto)
            linha.addWidget(w)
        linha.addWidget(self.so_o_que_muda)
        linha.addStretch(1)
        linha.addWidget(self.botao)
        self.caminho = pg.PlotDataItem(connect="finite")
        self.caminho.setZValue(20)
        self.regiao = pg.LinearRegionItem(orientation="horizontal", movable=True)
        self.regiao.setZValue(10)
        self.regiao.sigRegionChangeFinished.connect(self._regiao_arrastada)
        for item in (self.regiao, self.caminho):
            vista.grafico.getViewBox().addItem(item, ignoreBounds=True)
        self.mostrar()

    @property
    def opcoes(self) -> esp.OpcoesDaCrista | None:
        return self.vista.opcoes.crista

    def ligar(self, ligada: bool) -> None:
        """Liga com a faixa à vista no mapa (o zoom), ou desliga."""
        if ligada == (self.opcoes is not None):
            return
        e = self.vista.resultado
        crista = None
        if ligada and e is not None:
            de, ate = self.vista.grafico.getViewBox().viewRange()[1]
            passo = float(e.freqs_hz[1] - e.freqs_hz[0])
            de, ate = max(de, 0.0), min(ate, float(e.freqs_hz[-1]))
            if ate - de >= 8 * passo:
                crista = esp.OpcoesDaCrista((round(de / passo) * passo, round(ate / passo) * passo), 4 * passo)
        self.vista._mudar(crista=crista)
        self.mostrar()

    def _mudar(self, **mudancas) -> None:
        if self.opcoes is None:
            return
        try:
            nova = self.opcoes.com(**mudancas)
        except esp.OpcoesInvalidas as e:
            self.vista.info.setText(str(e))
            self.mostrar()
            return
        self.vista._mudar(crista=nova)

    def _regiao_arrastada(self) -> None:
        de, ate = (max(0.0, posicao_da_linha(linha)) for linha in self.regiao.lines)
        de, ate = min(de, ate), max(de, ate)
        if self.opcoes is not None and ate > de:
            self._mudar(faixa_hz=(float(f"{de:.5g}"), float(f"{ate:.5g}")))

    def mostrar(self) -> None:
        """Os controles e o desenho de acordo com as opções da vista e o espectrograma de agora."""
        o = self.opcoes
        self.setVisible(o is not None)
        self.regiao.setVisible(o is not None)
        t = aparencia().tema
        cor = QColor(t.erro)
        self.caminho.setPen(pg.mkPen(cor, width=2))
        self.regiao.setBrush(QColor(0, 0, 0, 0))
        self.regiao.setHoverBrush(QColor(255, 255, 255, 18))
        for borda in self.regiao.lines:
            borda.setPen(pg.mkPen(cor, width=1, style=Qt.PenStyle.DashLine))
        if o is not None:
            for campo, valor in ((self.de, o.faixa_hz[0]), (self.ate, o.faixa_hz[1]), (self.largura, o.largura_hz)):
                campo.definir_valor(valor)
            self.so_o_que_muda.blockSignals(True)
            self.so_o_que_muda.setChecked(o.so_o_que_muda)
            self.so_o_que_muda.blockSignals(False)
            self.regiao.blockSignals(True)
            self.regiao.setRegion(o.faixa_hz)
            self.regiao.blockSignals(False)
        self._pedir()

    def _pedir(self) -> None:
        e, o = self.vista.resultado, self.opcoes
        chave = None if e is None or o is None else (id(e), o)
        if chave == self._chave:
            self._desenhar()
            return
        self.soltar()
        self._chave = chave
        if e is None or o is None:
            self._chegou(None)
            return

        def terminou(tarefa) -> None:
            if tarefa is not self._tarefa or not isValid(self):
                return
            self._tarefa = None
            if tarefa.estado == "concluida":
                self._chegou(tarefa.resultado)
            elif tarefa.estado == "falhou":
                self._chegou(None)
                self.vista.info.setText(tarefa.erro)

        self._tarefa = self.vista.tarefas.iniciar(
            self.tr("Crista do espectrograma"),
            lambda _progresso, _cancelado: esp.crista_do_espectrograma(e, o),
            f"crista-{self.vista.vista.id}",
            mostrar=False,
            ao_terminar=terminou,
        )

    def _chegou(self, crista) -> None:
        self.crista = crista
        self._desenhar()
        self.vista._mostrar_info()
        self.mudou.emit()

    def _desenhar(self) -> None:
        c = self.crista
        self.botao.setEnabled(c is not None and bool(c.presente.any()))
        if c is None or self.opcoes is None:
            self.caminho.setData([], [])
            return
        y = np.where(c.presente, c.frequencia_hz, np.nan)
        self.caminho.setData(self.vista._tempo_do_trecho() + c.tempos_s, y)

    def no_instante(self, t: float) -> tuple[float, float] | None:
        """A frequência e o RMS da emissão no instante ``t`` do eixo do mapa (None: fora do trecho, ou sem ela ali)."""
        c = self.crista
        if c is None:
            return None
        t -= self.vista._tempo_do_trecho()
        k = int(np.argmin(np.abs(c.tempos_s - t)))
        if abs(c.tempos_s[k] - t) > 1.5 * float(c.tempos_s[1] - c.tempos_s[0]) or not c.presente[k]:
            return None
        return float(c.frequencia_hz[k]), float(c.rms[k])

    def descricao(self) -> list[str]:
        c = self.crista
        if c is None:
            return []
        if not c.presente.any():
            return [self.tr("crista: nenhuma emissão acima do ruído nesta faixa")]
        f = c.frequencia_hz[c.presente]
        return [
            self.tr("crista de {} a {}, {} RMS, em {} % do trecho").format(
                formatar_si(float(f.min()), "Hz", 5),
                formatar_si(float(f.max()), "Hz", 5),
                formatar_si(float(np.median(c.rms[c.presente])), self.vista.traco_unidade(), 3),
                decimal(f"{100 * c.fracao_presente:.0f}"),
            )
        ]

    def soltar(self) -> None:
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        self._tarefa = None
