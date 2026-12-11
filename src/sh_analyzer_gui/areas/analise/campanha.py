"""As abas da campanha no "Análise em lote…" (CIE-06): os percentis por banda, a curva de duração e o mapa hora × banda, das
bandas IEC de todas as capturas do lote (``api.campanhas``). Os percentis de uma campanha longa em intervalos curtos levam
segundos: as contas de cada escolha vão para uma tarefa, e aqui só se desenha.
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSpinBox, QTabWidget, QVBoxLayout, QWidget
from shiboken6 import isValid

from ... import idioma
from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import decimal, formatar_duracao
from ...dados.lote import PERCENTIS, ChaveDaCampanha
from ...graficos.faixa import EixoDoTema
from ...graficos.grafico import Grafico
from ...tema.aplicar import aparencia
from ...tema.tokens import cor_do_traco

ABAS = ("percentis", "duracao", "horas")


@dataclass(frozen=True, eq=False)
class NumerosDaCampanha:
    """O que as abas mostram de um canal, com a cobertura e a banda escolhidas."""

    chave: ChaveDaCampanha
    campanha: api.campanhas.Campanha  # só com os intervalos que têm a cobertura pedida
    por_banda: dict[str, np.ndarray]
    tempo_pct: np.ndarray
    duracao: np.ndarray
    por_hora: np.ndarray  # [hora, banda]


def calcular(
    chave: ChaveDaCampanha, campanha: api.campanhas.Campanha, cobertura: float, banda_hz: float | None
) -> NumerosDaCampanha | None:
    """None: nenhum intervalo tem a cobertura pedida."""
    c = campanha.com_cobertura(cobertura)
    if not len(c.niveis):
        return None
    por_banda = {"Máximo": c.maximo(), **{f"CP{p}": c.percentil(p) for p in PERCENTIS}}
    tempo, nivel = c.curva_de_duracao(banda_hz)
    return NumerosDaCampanha(chave, c, por_banda, tempo, nivel, c.mapa_por_hora())


class AbasDaCampanha(QWidget):
    """O canal e a cobertura mínima em cima; embaixo, uma aba por gráfico. A primeira aba é a que o diálogo já tinha (a
    tendência), que chega pronta."""

    mudou = Signal()

    def __init__(self, tendencia: QWidget, tarefas, parent: QWidget | None = None):
        super().__init__(parent)
        self.tarefas, self._tarefa = tarefas, None
        self.numeros: NumerosDaCampanha | None = None
        self.campanhas: Mapping[ChaveDaCampanha, api.campanhas.Campanha] = {}
        self.canal = QComboBox()
        self.canal.setObjectName("canal_da_campanha")
        self.cobertura = QSpinBox()
        self.cobertura.setObjectName("cobertura_da_campanha")
        self.cobertura.setRange(0, 100)
        self.cobertura.setSuffix(" %")
        self.cobertura.setToolTip(
            self.tr("Só entram os intervalos com pelo menos esta parte coberta por capturas (0 %: todos)")
        )
        self.banda = CampoComUnidade("Hz", 0.0, minimo=0.0, digitos=5)
        self.banda.setObjectName("banda_da_campanha")
        self.banda.setToolTip(self.tr("A banda da curva de duração (0: a soma quadrática de todas)"))
        self.banda.setMaximumWidth(110)
        self.resumo = QLabel()
        self.resumo.setObjectName("resumo_da_campanha")
        linha = QHBoxLayout()
        linha.setContentsMargins(0, 4, 0, 0)
        for texto, w in (
            (self.tr("Canal"), self.canal),
            (self.tr("Cobertura mínima"), self.cobertura),
            (self.tr("Banda"), self.banda),
        ):
            rotulo = QLabel(texto)
            rotulo.setBuddy(w)
            linha.addWidget(rotulo)
            linha.addWidget(w)
        linha.addWidget(self.resumo, 1)
        self.controles = QWidget()
        self.controles.setLayout(linha)

        self.percentis = self._grafico(self.tr("frequência"), "Hz")
        self.percentis.setObjectName("percentis_da_campanha")
        self.percentis.addLegend(offset=(-10, 10))
        self.duracao = self._grafico(self.tr("parte do tempo em que o nível é alcançado (%)"))
        self.duracao.setObjectName("duracao_da_campanha")
        self.horas = self._grafico(self.tr("hora do dia"))
        self.horas.setObjectName("horas_da_campanha")
        self.horas.setLabel("left", self.tr("frequência"), units="Hz")
        self.mapa = pg.ImageItem()
        self.horas.addItem(self.mapa)
        cores = pg.colormap.get("viridis")
        self.barra_de_cores = pg.ColorBarItem(colorMap=cores, interactive=False, width=14)
        self.barra_de_cores.setImageItem(self.mapa, insert_in=self.horas.getPlotItem())
        self.abas = QTabWidget()
        self.abas.setObjectName("abas_do_lote")
        self.abas.addTab(tendencia, self.tr("Tendência"))
        self.abas.addTab(self.percentis, self.tr("Percentis por banda"))
        self.abas.addTab(self.duracao, self.tr("Curva de duração"))
        self.abas.addTab(self.horas, self.tr("Hora × banda"))
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(self.abas, 1)
        coluna.addWidget(self.controles)
        self.canal.currentIndexChanged.connect(self.calcular)
        self.cobertura.valueChanged.connect(self.calcular)
        self.banda.valorMudou.connect(self.calcular)
        self.abas.currentChanged.connect(self._mostrar_os_controles)
        self._mostrar_os_controles()

    def _grafico(self, rotulo: str, unidade: str = "") -> Grafico:
        grafico = Grafico(axisItems={"bottom": EixoDoTema("bottom"), "left": EixoDoTema("left")})
        grafico.setMenuEnabled(False)
        grafico.hideButtons()
        grafico.setLabel("bottom", rotulo, units=unidade or None)
        return grafico

    def _mostrar_os_controles(self, *_) -> None:
        self.controles.setVisible(self.abas.currentIndex() > 0)
        self.banda.setEnabled(self.aba() == "duracao")

    def aba(self) -> str:
        i = self.abas.currentIndex()
        return ABAS[i - 1] if i > 0 else "tendencia"

    def mostrar(self, campanhas: Mapping[ChaveDaCampanha, api.campanhas.Campanha]) -> None:
        self.campanhas = campanhas
        self.canal.blockSignals(True)
        self.canal.clear()
        for chave in campanhas:
            self.canal.addItem(self.tr("canal {} ({})").format(chave.canal, idioma.t(chave.grandeza)), chave)
        self.canal.blockSignals(False)
        self.calcular()

    def calcular(self, *_) -> None:
        """Refaz as contas do canal, da cobertura e da banda escolhidos, em segundo plano."""
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        self._tarefa = None
        chave = self.canal.currentData()
        if chave is None or chave not in self.campanhas:
            self._chegaram(None, "")
            return
        campanha, cobertura, banda = self.campanhas[chave], self.cobertura.value() / 100, self.banda.valor or None

        def terminou(tarefa) -> None:
            if tarefa is not self._tarefa or not isValid(self):
                return
            self._tarefa = None
            if tarefa.estado == "concluida":
                self._chegaram(tarefa.resultado, self.tr("Nenhum intervalo com essa cobertura."))
            elif tarefa.estado == "falhou":
                self._chegaram(None, tarefa.erro)

        self._tarefa = self.tarefas.iniciar(
            self.tr("Estatística da campanha"),
            lambda _progresso, _cancelado: calcular(chave, campanha, cobertura, banda),
            "campanha",
            mostrar=False,
            leve=True,  # sem o SciPy
            ao_terminar=terminou,
        )

    def _chegaram(self, numeros: NumerosDaCampanha | None, sem_eles: str) -> None:
        self.numeros = numeros
        if numeros is None:
            self.resumo.setText(sem_eles)
        else:
            c = numeros.campanha
            self.resumo.setText(
                self.tr("{} intervalos de {}, cobertura média de {} %").format(
                    len(c.niveis), formatar_duracao(c.intervalo_s), decimal(f"{100 * float(np.mean(c.cobertura)):.3g}")
                )
            )
        self._desenhar()
        self.mudou.emit()

    def _desenhar(self) -> None:
        self.percentis.clear()
        self.duracao.clear()
        self.mapa.clear()
        n = self.numeros
        if n is None:
            return
        tema, c, unidade = aparencia().tema, n.campanha, n.chave.unidade
        for grafico in (self.percentis, self.duracao):
            grafico.setLabel("left", self.tr("valor RMS"), units=unidade)
        for k, (nome, nivel) in enumerate(n.por_banda.items()):
            caneta = pg.mkPen(QColor(cor_do_traco(k, tema)[0]), width=1.5)
            self.percentis.plot(c.centros_hz, nivel, name=self.tr(nome), pen=caneta, connect="finite")
        self.duracao.plot(n.tempo_pct, n.duracao, pen=pg.mkPen(QColor(cor_do_traco(0, tema)[0]), width=1.5))
        db = 20 * np.log10(np.maximum(n.por_hora, 1e-12))
        if np.isfinite(db).any():
            self.mapa.setImage(db, autoLevels=False)
            self.mapa.setRect(QRectF(0, c.centros_hz[0] - c.largura_hz / 2, 24, c.largura_hz * len(c.centros_hz)))
            self.barra_de_cores.setLevels(tuple(float(v) for v in np.nanpercentile(db, (2, 99.8))))
            self.barra_de_cores.setLabel("right", self.tr("CP95 (dB{}, RMS)").format(unidade))
            self.horas.getViewBox().setRange(xRange=(0, 24), yRange=(c.centros_hz[0], c.centros_hz[-1]), padding=0.01)

    def em_csv(self, *, separador: str, virgula: str) -> str | None:
        """Os números da aba aberta (None na tendência, que é a tabela do lote)."""
        n, aba = self.numeros, self.aba()
        if n is None or aba == "tendencia":
            return None
        unidade, centros = n.chave.unidade, n.campanha.centros_hz
        if aba == "percentis":
            cabecalho = ["banda_hz", *(f"{nome} ({unidade})" for nome in n.por_banda)]
            linhas = np.column_stack([centros, *n.por_banda.values()])
        elif aba == "duracao":
            cabecalho, linhas = ["tempo_pct", f"nivel ({unidade})"], np.column_stack([n.tempo_pct, n.duracao])
        else:
            cabecalho = ["banda_hz", *(f"{h:02d}h ({unidade})" for h in range(24))]
            linhas = np.column_stack([centros, n.por_hora.T])
        saida = io.StringIO()
        escritor = csv.writer(saida, delimiter=separador, lineterminator="\n")
        escritor.writerow(cabecalho)
        for linha in linhas:
            escritor.writerow(["" if math.isnan(v) else f"{v:.9g}".replace(".", virgula) for v in linha])
        return saida.getvalue()

    def por_o_tema(self, tema) -> None:
        for g in (self.percentis, self.duracao, self.horas):
            g.setBackground(QColor(tema.afundada))
        self._desenhar()
