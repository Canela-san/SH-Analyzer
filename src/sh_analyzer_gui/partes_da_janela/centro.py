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

from .. import preferencias
from ..componentes.barra_da_vista import acao_dos_nomes
from ..componentes.basicos import Botao
from ..componentes.grade_de_vistas import DISPOSICOES, AbasEmGrade
from ..componentes.painel import EstadoVazio, botao_de_icone
from ..componentes.tela_inicial import TelaInicial, ler_recentes
from ..componentes.toast import Toast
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
        self.menu_das_extensoes = self.menu_de_analises.addMenu(self.tr("Extensões"))
        self.menu_das_extensoes.menuAction().setVisible(False)  # aparece com alguma carregada
        self.botao_analises.setMenu(self.menu_de_analises)
        botoes_do_canto.addWidget(self.botao_analises)
        botoes_do_canto.addWidget(botao_de_icone(self.acoes["nova_vista"]))
        self.vistas.celulasMudaram.connect(lambda: self.acoes[f"disposicao_{self.vistas.disposicao}"].setChecked(True))
        self.vistas.setCornerWidget(canto, Qt.Corner.TopRightCorner)
        self.vistas.currentChanged.connect(self._acoes_da_vista)
        self.acoes["figura_da_vista"].setEnabled(False)
        self.acoes["exportar_dados"].setEnabled(False)
        self.acoes["recortar"].setEnabled(False)

        marca = QApplication.windowIcon().pixmap(LADO_DA_MARCA, LADO_DA_MARCA)
        self.tela_inicial = TelaInicial(marca, QApplication.applicationVersion(), self)
        self.tela_inicial.abrirPedido.connect(self.acoes["abrir"].trigger)
        self.tela_inicial.abrir.setEnabled(self.acoes["abrir"].isEnabled())
        self.acoes["abrir"].enabledChanged.connect(self.tela_inicial.abrir.setEnabled)
        self.tela_inicial.novoPedido.connect(self._comecar_um_projeto)
        self.tela_inicial.exemploPedido.connect(self.abrir_o_exemplo)
        self.tela_inicial.novidadesPedidas.connect(self.acoes["novidades"].trigger)
        self.tela_inicial.projetoPedido.connect(lambda caminho: self.controle.abrir(caminho))
        self.tela_inicial.recentesPedidos.connect(self._ler_os_recentes)
        # Com um projeto aberto e nenhuma vista: o que falta fazer.
        abrir = Botao(self.tr("Abrir captura…"), "primario", "pasta")
        abrir.setObjectName("botao_abrir_no_projeto")
        abrir.clicked.connect(self.acoes["abrir"].trigger)
        self.vazio_central = EstadoVazio(
            self.tr("Nenhuma vista aberta"),
            self.tr(
                "Um duplo clique num canal, no painel do projeto, abre a vista de tempo dele. Para pôr outra captura no "
                "projeto, abra-a ou arraste-a para esta janela."
            ),
            icone_nome="onda",
            botao=abrir,
            largura_do_texto=440,
        )

        self.centro = QStackedWidget()
        self.centro.setObjectName("area_central")
        self.centro.addWidget(self.tela_inicial)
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
        """As abas; sem nenhuma, a tela inicial (VIS-10), ou o estado vazio com um projeto já começado. Também chamado ao
        fechar a janela, quando as abas saem."""
        if not (getattr(self, "centro", None) is not None and isValid(self.centro) and isValid(self.vistas)):
            return
        p = self.projeto
        comecado = p is not None and (p.caminho is not None or bool(p.fontes) or bool(p.figuras))
        sem_abas = self.vazio_central if comecado else self.tela_inicial
        self.centro.setCurrentWidget(self.vistas if self.vistas.count() else sem_abas)

    def _ler_os_recentes(self: JanelaPrincipal) -> None:
        """Os cartões da tela inicial, lidos numa tarefa: uma pasta fora do ar não segura a janela."""
        caminhos, cache = self.controle.recentes(), preferencias.pasta("cache")

        def prontos(tarefa) -> None:
            if tarefa.estado == "concluida" and isValid(self) and isValid(self.tela_inicial):
                self.tela_inicial.mostrar_recentes(tarefa.resultado)

        self.tarefas.iniciar(
            "Projetos recentes",
            lambda _progresso, cancelado: ler_recentes(caminhos, cache, cancelado),
            "recentes",
            mostrar=False,
            leve=True,
            ao_terminar=prontos,
        )

    def _comecar_um_projeto(self: JanelaPrincipal) -> None:
        """O "Novo projeto…" da tela inicial: o arquivo primeiro, e o projeto vazio aberto nele."""
        if self.controle.salvar_como():
            Toast.mostrar(self, self.tr("Projeto criado: {}").format(self.projeto.nome), "sucesso")
