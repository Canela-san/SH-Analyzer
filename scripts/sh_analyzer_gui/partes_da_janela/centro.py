"""O centro da Análise: as abas das vistas, o estado vazio e as ações da vista.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QMenu,
    QStackedWidget,
    QToolButton,
    QWidget,
)
from shiboken6 import isValid

from ..componentes.barra_da_vista import acao_dos_nomes
from ..componentes.basicos import Botao
from ..componentes.grade_de_vistas import DISPOSICOES, AbasEmGrade
from ..componentes.painel import EstadoVazio, botao_de_icone
from ..tema.icones import IconeDoTema
from .constantes import (
    ANALISES_DO_MENU,
    LADO_DA_MARCA,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class CentroDaJanela:
    # ------------------------------------------------------------------ regiões

    def _criar_centro(self: JanelaPrincipal) -> QWidget:
        """As abas das vistas e, sem nenhuma, o estado vazio no lugar delas."""
        self.vistas = AbasEmGrade()
        self.vistas.setObjectName("vistas")
        self.vistas.setDocumentMode(True)
        self.vistas.setTabsClosable(False)  # o botão de fechar de cada aba é nosso (areas.analise.area)
        self.vistas.setMovable(True)  # arrastar uma aba muda a ordem das vistas no projeto (um passo)
        canto = QWidget()
        botoes_do_canto = QHBoxLayout(canto)
        botoes_do_canto.setContentsMargins(0, 0, 0, 0)
        botoes_do_canto.setSpacing(0)
        self.botao_figura_da_vista = botao_de_icone(self.acoes["figura_da_vista"])
        self.botao_figura_da_vista.setObjectName("figura_da_vista")
        botoes_do_canto.addWidget(self.botao_figura_da_vista)
        self.botao_exportar_dados = botao_de_icone(self.acoes["exportar_dados"])
        self.botao_exportar_dados.setObjectName("exportar_dados_da_vista")
        botoes_do_canto.addWidget(self.botao_exportar_dados)
        self.botao_disposicao = QToolButton()
        self.botao_disposicao.setObjectName("disposicao_das_vistas")
        self.botao_disposicao.setProperty("variante", "fantasma")
        self.botao_disposicao.setAutoRaise(True)
        self.botao_disposicao.setIconSize(QSize(16, 16))
        self.botao_disposicao.setFixedSize(QSize(28, 28))
        self.botao_disposicao.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.botao_disposicao.setToolTip(self.tr("A disposição das vistas: uma, duas, três ou quatro de cada vez"))
        IconeDoTema(self.botao_disposicao, "disposicao", "texto2")
        menu = QMenu(self.botao_disposicao)
        for d in DISPOSICOES:
            menu.addAction(self.acoes[f"disposicao_{d}"])
        menu.addSeparator()
        menu.addAction(self.acoes["ligar_eixos"])
        menu.addSeparator()
        self.menu_das_disposicoes = menu.addMenu(self.tr("Disposições da janela"))
        self.menu_das_disposicoes.setObjectName("menu_das_disposicoes")
        self.menu_das_disposicoes.aboutToShow.connect(self._montar_menu_das_disposicoes)
        menu.addAction(self.acoes["modo_foco"])
        menu.addSeparator()
        menu.addAction(acao_dos_nomes(menu))  # os nomes ao lado dos ícones das ferramentas das vistas
        self.botao_disposicao.setMenu(menu)
        botoes_do_canto.addWidget(self.botao_disposicao)
        self.botao_analises = QToolButton()
        self.botao_analises.setObjectName("analises_da_vista")
        self.botao_analises.setProperty("variante", "fantasma")
        self.botao_analises.setAutoRaise(True)
        self.botao_analises.setIconSize(QSize(16, 16))
        self.botao_analises.setFixedSize(QSize(28, 28))
        self.botao_analises.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.botao_analises.setToolTip(
            self.tr("As análises da vista de tempo: o espectro, as bandas, os harmônicos, o XY, o histograma…")
        )
        IconeDoTema(self.botao_analises, "pulso", "texto2")
        self.menu_de_analises = QMenu(self.botao_analises)
        for grupo in ANALISES_DO_MENU:
            for nome in grupo:
                if nome in self.acoes:
                    self.menu_de_analises.addAction(self.acoes[nome])
            self.menu_de_analises.addSeparator()
        self.botao_analises.setMenu(self.menu_de_analises)
        botoes_do_canto.addWidget(self.botao_analises)
        botoes_do_canto.addWidget(botao_de_icone(self.acoes["nova_vista"]))
        self.vistas.celulasMudaram.connect(lambda: self.acoes[f"disposicao_{self.vistas.disposicao}"].setChecked(True))
        self.vistas.setCornerWidget(canto, Qt.Corner.TopRightCorner)
        self.vistas.currentChanged.connect(self._acoes_da_vista)
        self.acoes["figura_da_vista"].setEnabled(False)
        self.acoes["exportar_dados"].setEnabled(False)
        self.acoes["recortar"].setEnabled(False)

        abrir = Botao(self.tr("Abrir captura…"), "primario", "pasta")
        abrir.setObjectName("botao_abrir_central")
        abrir.clicked.connect(self.acoes["abrir"].trigger)
        abrir.setEnabled(self.acoes["abrir"].isEnabled())
        self.acoes["abrir"].enabledChanged.connect(abrir.setEnabled)
        exemplo = Botao(self.tr("Abrir o exemplo"), "secundario")
        exemplo.setObjectName("botao_exemplo_central")
        exemplo.setToolTip(
            self.tr(
                "Uma captura da placa simulada: a rede de 60 Hz com supraharmônicos de 16, 40 e "
                "72 kHz (gerada na pasta do cache)"
            )
        )
        exemplo.clicked.connect(self.abrir_o_exemplo)
        botoes = QWidget()
        linha = QHBoxLayout(botoes)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addStretch(1)
        linha.addWidget(abrir)
        linha.addWidget(exemplo)
        linha.addStretch(1)
        app = QApplication.instance()
        self.vazio_central = EstadoVazio(
            self.tr("Abra uma captura para começar"),
            self.tr(
                "Escolha uma captura (.bin, ou o .csv e o .h5 do adc_tool) ou um pacote .zpaq.tar, ou arraste-os "
                "para esta janela. As capturas abertas aparecem no painel do projeto, com os canais prontos para "
                "plotar. Primeira vez? Abra o exemplo, e o F1 abre o guia."
            ),
            imagem=app.windowIcon().pixmap(LADO_DA_MARCA, LADO_DA_MARCA),
            botao=botoes,
            largura_do_texto=440,
        )
        self.vazio_central.simbolo.setObjectName("marca")

        self.centro = QStackedWidget()
        self.centro.setObjectName("area_central")
        self.centro.addWidget(self.vazio_central)
        self.centro.addWidget(self.vistas)
        self.vistas.currentChanged.connect(self._atualizar_centro)
        self._atualizar_centro()
        # Em volta, os trilhos dos painéis recolhidos (postos depois dos painéis: _criar_recolher_e_trilhos).
        conteiner = QWidget()
        self._centro_com_trilhos = conteiner
        conteiner.setObjectName("centro_com_trilhos")
        conteiner.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._grade_central = QGridLayout(conteiner)
        self._grade_central.setContentsMargins(0, 0, 0, 0)
        self._grade_central.setSpacing(0)
        self._grade_central.addWidget(self.centro, 0, 1)
        self._grade_central.setRowStretch(0, 1)
        self._grade_central.setColumnStretch(1, 1)
        return conteiner

    def _acoes_da_vista(self: JanelaPrincipal, _indice: int = -1) -> None:
        """A figura e a exportação dos dados valem para as vistas de dados (a dos perfis de sonda não tem os dois)."""
        from ..areas.figuras.area import TIPOS_COM_FIGURA

        vista = self.vista_ativa() if getattr(self, "area", None) is not None else None
        self.acoes["figura_da_vista"].setEnabled(vista is not None and vista.tipo in TIPOS_COM_FIGURA)
        self.acoes["exportar_dados"].setEnabled(vista is not None and vista.tipo != "sonda")
        self.acoes["recortar"].setEnabled(vista is not None and vista.tipo == "tempo")

    def _atualizar_centro(self: JanelaPrincipal, _indice: int = -1) -> None:
        """As abas, ou o estado vazio sem nenhuma (também chamado ao fechar a janela, quando as abas saem)."""
        if isValid(self.centro) and isValid(self.vistas):
            self.centro.setCurrentWidget(self.vistas if self.vistas.count() else self.vazio_central)
