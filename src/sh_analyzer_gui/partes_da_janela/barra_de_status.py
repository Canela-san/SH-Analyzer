"""A barra de status: a parte de cada área, a tarefa em andamento, a escala e a versão.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QToolButton,
    QWidget,
)

from .. import preferencias
from ..areas.analise.chaves_do_rodape import ChavesDoRodape
from ..areas.aquisicao.barra_de_status import StatusDaPlaca
from ..componentes.tarefas import AnelDeProgresso
from ..componentes.toast import Toast
from ..tema.icones import IconeDoTema
from ..tema.tokens import Tema

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class BarraDeStatusDaJanela:
    def _criar_barra_de_status(self: JanelaPrincipal) -> None:
        barra = self.statusBar()
        barra.setSizeGripEnabled(False)
        # A parte de cada área: a fonte e a integridade na Análise; a placa na Aquisição.
        self.status_fonte = QLabel(self.tr("Nenhuma captura aberta"))
        self.status_fonte.setObjectName("status_fonte")
        self.status_integridade = QLabel()
        self.status_integridade.setObjectName("status_integridade")
        da_analise = QWidget()
        linha = QHBoxLayout(da_analise)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(0)
        linha.addWidget(self.status_fonte)
        linha.addWidget(self.status_integridade, 1)
        self.chaves_do_rodape = ChavesDoRodape(
            self.acoes["ima"], self.acoes["angulo"], lambda: self.area.abas.currentWidget()
        )
        linha.addWidget(self.chaves_do_rodape)
        self.status_da_placa = StatusDaPlaca(self.conexao_da_placa)
        self.status_por_area = QStackedWidget()
        self.status_por_area.setObjectName("status_por_area")
        self.status_da_figura = QLabel()
        self.status_da_figura.setObjectName("status_da_figura")
        self.status_por_area.addWidget(da_analise)
        self.status_por_area.addWidget(self.status_da_placa)
        self.status_por_area.addWidget(self.status_da_figura)
        barra.addWidget(self.status_por_area, 1)
        self.anel_das_tarefas = AnelDeProgresso(self.tarefas)  # MOV-07
        barra.addPermanentWidget(self.anel_das_tarefas)
        self.status_tarefa = QLabel()
        self.status_tarefa.setObjectName("status_tarefa")
        barra.addPermanentWidget(self.status_tarefa)
        self.pilula_dos_passos = QToolButton()  # os primeiros passos, recolhidos (componentes/primeiros_passos.py)
        barra.addPermanentWidget(self.pilula_dos_passos)
        # A versão no canto: o clique abre o "Sobre" (os créditos, o repositório, as notas da versão).
        self.botao_versao = QToolButton()
        self.botao_versao.setObjectName("versao")
        self.botao_versao.setAutoRaise(True)
        self.botao_versao.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_versao.setText(self.tr("versão {}").format(QApplication.applicationVersion() or "dev"))
        self.botao_versao.setToolTip(self.tr("Sobre o SH-Analyzer: a versão, os créditos e o repositório"))
        self.botao_versao.clicked.connect(self.acoes["sobre"].trigger)
        barra.addPermanentWidget(self.botao_versao)

    def _tema_mudou(self: JanelaPrincipal, tema: Tema) -> None:
        """O botão do tema mostra para onde ele leva: o sol no escuro, a lua no claro."""
        acao = self.acoes["alternar_tema"]
        cast(IconeDoTema, acao.findChild(IconeDoTema)).trocar("sol" if tema.escuro else "lua")
        acao.setToolTip(self.tr("Tema claro") if tema.escuro else self.tr("Tema escuro"))

    # ------------------------------------------------------------------ a escala da interface

    def mudar_a_escala(self: JanelaPrincipal, passos: int) -> int:
        """Um degrau da escala da interface (90 a 150 %), gravado: o Qt só a aplica ao reabrir."""
        escala = preferencias.passo_da_escala(passos)
        if escala == preferencias.escala_em_uso():
            Toast.mostrar(self, self.tr("A interface em {} %").format(escala))
        else:
            Toast.mostrar(
                self,
                self.tr(
                    'A interface em {} % ao reabrir ("Reabrir o aplicativo", na paleta ou nas Configurações)'
                ).format(escala),
            )
        return escala
