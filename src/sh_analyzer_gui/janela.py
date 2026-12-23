"""A janela do aplicativo (docs/gui-plan.md, 9.1): a barra superior, as áreas e a barra de status.

* a **barra superior** (``componentes.barra_superior``), no lugar da barra de menus, com as áreas e o chip da placa
  (um clique nele leva à Aquisição);
* **as áreas**, uma página cada (``self.paginas``; :meth:`mostrar_area`):

  * a **Análise**, o Estúdio (o mockup A1 em ``docs/gui-mockups/a1-estudio.html``), numa ``QMainWindow`` própria
    (``self.estudio``) com os painéis dela: o **Projeto** à esquerda e o **Inspetor** à direita, docks de altura
    inteira; as **vistas** no centro, em abas (sem vista aberta, o estado vazio diz como começar); o **painel de
    baixo** (medidas, tarefas, avisos), só embaixo das vistas. Os painéis são da Análise: as outras áreas ocupam a
    janela inteira, e voltar à Análise os traz como estavam;
  * a **Aquisição** (``areas/aquisicao``, o B1), com a placa conectada (``self.conexao_da_placa``);
  * as **Figuras** (``areas/figuras``, o F1): as figuras do projeto, a página no tamanho real e as propriedades; o
    botão de imagem ao lado das abas da Análise faz da vista aberta uma figura (``figura_da_vista_ativa``);

* a **barra de status**: a parte de cada área (a fonte e a integridade na Análise; a figura escolhida nas Figuras; a
  conexão e o enlace na Aquisição), a tarefa em andamento e a versão.

**Os atalhos de uma área valem só com ela à vista:** as ações da Análise (as vistas, os painéis, remover traços com
Delete) moram no Estúdio, e o Qt só as dispara com ele visível; a paleta também só as oferece ali. Abrir uma captura ou
um projeto, de qualquer área, leva à Análise.

**As ações** (``self.acoes``, pelo nome) são o ponto único de cada comando: o botão, o atalho e, depois, a paleta de
comandos (F1.8) disparam a mesma ``QAction``.

**O projeto** (``self.projeto``, ``modelo.objetos.Projeto``) tem a sua pilha de desfazer; a janela a liga a um
``QUndoGroup``, e o desfazer da barra segue o projeto aberto (:meth:`trocar_projeto`). A seleção
(``self.selecao``) é da janela e segue o projeto.

**O layout** (o tamanho da janela e dos painéis, e quais estão abertos) é salvo ao fechar e restaurado ao abrir
(``configuracao.py``). Ctrl+B, Ctrl+I e Ctrl+J recolhem o Projeto, o Inspetor e o painel de baixo; a seta de cada
painel também, e o painel recolhido deixa a aba dele na borda da área central, para abri-lo de novo
(``componentes.painel.TrilhoDoPainel``).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QGuiApplication,
    QShowEvent,
    QUndoGroup,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QMenu,
    QStackedWidget,
    QToolButton,
    QWidget,
)
from shiboken6 import isValid

from . import preferencias
from .areas.analise.area import AreaDeAnalise
from .areas.sobre import url_das_notas, versao
from .componentes.atalhos import GerenteDeAtalhos
from .componentes.barra_superior import BarraSuperior
from .componentes.dialogo_de_erro import DialogoDeErro
from .componentes.novidades import CartaoDeNovidades, deve_mostrar, texto_das_novidades
from .componentes.primeiros_passos import PrimeirosPassos
from .componentes.primeiros_passos import ja_vistos as primeiros_passos_vistos
from .componentes.versao_nova import CartaoDeVersaoNova
from .controle_do_projeto import ControleDoProjeto
from .dados.cache import CacheDePiramides
from .dados.materializacao import CacheDeMaterializacoes
from .dados.pacotes import CacheDePacotes
from .modelo.objetos import Projeto
from .modelo.selecao import Selecao
from .partes_da_janela.acoes import AcoesDaJanela
from .partes_da_janela.ajuda import AjudaDaJanela
from .partes_da_janela.areas import AreasDaJanela
from .partes_da_janela.barra_de_status import BarraDeStatusDaJanela
from .partes_da_janela.caderno import CadernoDaJanela
from .partes_da_janela.centro import CentroDaJanela
from .partes_da_janela.console import ConsoleDaJanela
from .partes_da_janela.constantes import (  # noqa: F401 (reexportadas)
    ABA_ANOTACOES,
    ABA_AVISOS,
    ABA_CONSOLE,
    ABA_MEDIDAS,
    ABA_TAREFAS,
    ALTURA_DO_PAINEL_INFERIOR,
    ANALISES_DO_MENU,
    AREA_ANALISE,
    AREA_AQUISICAO,
    AREA_FIGURAS,
    ATRASO_DA_CONSULTA_DE_VERSAO_MS,
    CHAVE_DA_GEOMETRIA,
    CHAVE_DO_ESTADO,
    CHAVE_DO_PAINEL_DE_BAIXO,
    ESPERA_PARA_MONTAR_MS,
    LADO_DA_MARCA,
    LARGURA_DO_CADERNO,
    LARGURA_DO_INSPETOR,
    LARGURA_DO_PROJETO,
    LARGURA_MINIMA_DO_PROJETO,
    TAMANHO_INICIAL,
    TAMANHO_MINIMO,
    VERSAO_DO_LAYOUT,
    _dica_com_atalho,
    log,
)
from .partes_da_janela.disposicoes import DisposicoesDaJanela
from .partes_da_janela.extensoes import ExtensoesDaJanela
from .partes_da_janela.paineis import PaineisDaJanela
from .partes_da_janela.paleta import PaletaDaJanela
from .partes_da_janela.primeiros_passos import PrimeirosPassosDaJanela
from .partes_da_janela.projeto import ProjetoDaJanela
from .partes_da_janela.versao_nova import VersaoNovaDaJanela
from .servicos import versao_nova
from .servicos.conexao_da_placa import ConexaoDaPlaca
from .servicos.erros import relator
from .servicos.fontes import ServicoDeFontes
from .servicos.materializar import ServicoDeMaterializacao
from .servicos.memoria import MemoriaDosResultados
from .servicos.pacotes import ServicoDePacotes
from .servicos.placa import ServicoDaPlaca
from .servicos.saude_da_placa import SaudeDaPlaca
from .servicos.tarefas import GerenciadorDeTarefas
from .servicos.transferencias import TransferenciasDaPlaca
from .tema.aplicar import aparencia

if TYPE_CHECKING:  # as duas áreas só se importam no primeiro uso
    from .areas.aquisicao.area import AreaDeAquisicao
    from .areas.figuras.area import AreaDeFiguras
    from .graficos.medidor_de_quadros import MedidorDeQuadros


class JanelaPrincipal(
    AcoesDaJanela,
    PaletaDaJanela,
    AreasDaJanela,
    CentroDaJanela,
    PaineisDaJanela,
    DisposicoesDaJanela,
    CadernoDaJanela,
    ConsoleDaJanela,
    ExtensoesDaJanela,
    AjudaDaJanela,
    PrimeirosPassosDaJanela,
    BarraDeStatusDaJanela,
    VersaoNovaDaJanela,
    ProjetoDaJanela,
    QMainWindow,
):
    """A janela do aplicativo. As regiões ficam em atributos (``barra``, ``dock_projeto``, ``dock_inspetor``,
    ``dock_inferior``, ``vistas``, ``painel_inferior``) para as fases seguintes as preencherem."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(QApplication.applicationName() or "SH-Analyzer")
        self.resize(*TAMANHO_INICIAL)
        self.setMinimumSize(*TAMANHO_MINIMO)
        # A Análise numa QMainWindow própria, com os painéis dela: as outras áreas ocupam a janela inteira.
        self.estudio = QMainWindow()
        self.estudio.setObjectName("estudio")
        self.estudio.setWindowFlags(Qt.WindowType.Widget)
        self.estudio.setDockNestingEnabled(False)
        # O Projeto e o Inspetor ocupam a altura inteira; o painel de baixo fica só embaixo das vistas.
        self.estudio.setCorner(Qt.Corner.BottomLeftCorner, Qt.DockWidgetArea.LeftDockWidgetArea)
        self.estudio.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)

        self.grupo_desfazer = QUndoGroup(self)
        # Três threads: a pirâmide de uma captura, a materialização de um traço e as medidas não esperam uma pela
        # outra (a prévia dos traços transformados tem a sua, no serviço de materialização).
        self.tarefas = GerenciadorDeTarefas(threads=3, parent=self)
        self.memoria = MemoriaDosResultados(preferencias.limite("resultados"), parent=self)  # DES-04
        # Os caches nas pastas e nos limites das configurações (a tela de configurações os troca na hora).
        self.servico_de_fontes = ServicoDeFontes(
            self.tarefas,
            parent=self,
            cache=CacheDePiramides(preferencias.pasta_do_cache("piramides"), preferencias.limite("piramides")),
            capturando=lambda: self._aquisicao is not None and self._aquisicao.captura.rodando,
        )
        self.materializacoes = ServicoDeMaterializacao(
            self.tarefas,
            parent=self,
            cache=CacheDeMaterializacoes(
                preferencias.pasta_do_cache("materializacoes"), preferencias.limite("materializacoes")
            ),
        )
        self.pacotes = ServicoDePacotes(
            self.tarefas,
            parent=self,
            abertas=self._capturas_abertas,
            cache=CacheDePacotes(preferencias.pasta_do_cache("pacotes"), preferencias.limite("pacotes")),
        )
        # A placa: as chamadas no laço asyncio da thread própria, que nasce na primeira chamada (a Aquisição).
        self.placa = ServicoDaPlaca(parent=self)
        self.conexao_da_placa = ConexaoDaPlaca(self.placa, parent=self)
        self.saude_da_placa = SaudeDaPlaca(self.conexao_da_placa, parent=self)
        self.transferencias_da_placa = TransferenciasDaPlaca(self.conexao_da_placa, self.saude_da_placa, parent=self)
        # None só até a janela trocar o projeto, ainda na montagem: daí em diante há sempre um.
        self.projeto: Projeto = None  # pyright: ignore[reportAttributeAccessIssue]
        self.selecao: Selecao | None = None
        self.acoes: dict[str, QAction] = {}
        self.controle = ControleDoProjeto(self)
        self._criar_acoes()
        self._criar_caderno()

        self.barra = BarraSuperior(self.acoes["paleta"].shortcut())
        self.setMenuWidget(self.barra)
        self.barra.campo_paleta.clicked.connect(self.acoes["paleta"].trigger)
        self.barra.botao_desfazer.setDefaultAction(self.acoes["desfazer"])
        self.barra.botao_refazer.setDefaultAction(self.acoes["refazer"])
        # O histórico do desfazer: segurar o botão (ou o clique direito) mostra os passos.
        self.menu_do_historico = QMenu(self)
        self.menu_do_historico.setObjectName("menu_do_historico")
        self.menu_do_historico.aboutToShow.connect(self._montar_o_historico)
        for botao in (self.barra.botao_desfazer, self.barra.botao_refazer):
            botao.setMenu(self.menu_do_historico)
            botao.setPopupMode(QToolButton.ToolButtonPopupMode.DelayedPopup)
            botao.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            botao.customContextMenuRequested.connect(
                lambda pos, b=botao: self.menu_do_historico.popup(b.mapToGlobal(pos))
            )
        self.barra.botao_tema.setDefaultAction(self.acoes["alternar_tema"])
        self.barra.botao_ajuda.setDefaultAction(self.acoes["ajuda"])
        self.barra.botao_ajustes.setDefaultAction(self.acoes["configuracoes"])
        self.barra.botao_caderno.setDefaultAction(self.acoes["caderno"])
        self.barra.definir_menu_do_projeto(self._menu_do_projeto())
        self.barra.areaMudou.connect(self.mostrar_area)
        self.barra.chip_placa.clicked.connect(lambda: self.mostrar_area(AREA_AQUISICAO))

        self.estudio.setCentralWidget(self._criar_centro())
        self.dock_projeto = self._criar_dock(
            "projeto", self.tr("Projeto"), self._criar_projeto(), Qt.DockWidgetArea.LeftDockWidgetArea, "painel_projeto"
        )
        # VIS-03: o painel não encolhe abaixo de 220 px (a 1 280 px, as abas de mais vistas o apertavam e os nomes
        # saíam cortados); a largura escolhida fica no estado salvo de cada disposição.
        self.dock_projeto.widget().setMinimumWidth(LARGURA_MINIMA_DO_PROJETO)
        self.dock_projeto.titulo.adicionar_botao(self.acoes["abrir"])
        self.dock_projeto.titulo.adicionar_ajuda("projeto")
        self.dock_inspetor = self._criar_dock(
            "inspetor",
            self.tr("Inspetor"),
            self._criar_inspetor(),
            Qt.DockWidgetArea.RightDockWidgetArea,
            "painel_inspetor",
        )
        self.dock_inspetor.titulo.adicionar_ajuda("inspetor")
        self.painel_inferior = self._criar_painel_inferior()
        self.dock_inferior = self._criar_dock(
            "inferior",
            self.tr("Painel de baixo"),
            self.painel_inferior,
            Qt.DockWidgetArea.BottomDockWidgetArea,
            "painel_inferior",
            com_titulo=False,
        )
        self._criar_alfinetes()
        self._criar_recolher_e_trilhos()
        self._criar_barra_de_status()
        self.area = AreaDeAnalise(
            self,
            self.painel_projeto,
            self.inspetor,
            self.avisos,
            self.status_fonte,
            self.status_integridade,
            self.vistas,
            self.tabela_de_medidas,
        )
        # As Figuras e a Aquisição montam depois da primeira pintura (ou no primeiro uso): juntas, ~1,5 s da partida,
        # com o Matplotlib que só as figuras usam. Até lá, a página delas é um lugar vazio na pilha.
        self._aquisicao: AreaDeAquisicao | None = None
        self.medidor_de_quadros: MedidorDeQuadros | None = None  # DES-06: nasce quando é ligado
        self._figuras: AreaDeFiguras | None = None
        self.paginas = QStackedWidget()
        self.paginas.setObjectName("paginas_das_areas")
        self._paginas_das_areas = {AREA_ANALISE: self.estudio, AREA_FIGURAS: QWidget(), AREA_AQUISICAO: QWidget()}
        for pagina in self._paginas_das_areas.values():
            self.paginas.addWidget(pagina)
        self.setCentralWidget(self.paginas)
        aparencia().adormecidas.acompanhar(self.paginas)  # as áreas escondidas fora da troca de tema
        self._criar_alfinete_do_caderno()
        self.conexao_da_placa.mudou.connect(self._placa_mudou)
        self.saude_da_placa.mudou.connect(self._placa_mudou)
        self._placa_mudou()
        self.setAcceptDrops(True)

        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)
        self.trocar_projeto(Projeto())
        self._visitou_a_aquisicao = False
        # VIS-01: o cartão no pé do painel do projeto (nunca por cima dos dados) e a pílula na barra de status.
        self.primeiros_passos = PrimeirosPassos(
            self._passos_iniciais(),
            self.pilula_dos_passos,
            self.vistas,
            self._abrir_os_primeiros_passos,
            ao_pedir_o_tour=self._fazer_o_tour,
        )
        self.painel_projeto.adicionar_no_pe(self.primeiros_passos)
        if not primeiros_passos_vistos():
            QTimer.singleShot(0, self.primeiros_passos.mostrar)
        self.acompanhar_as_extensoes()
        QTimer.singleShot(0, self.conferir_as_bibliotecas)  # o que falta neste Python vira aviso, não silêncio
        # O aviso de versão nova (servicos/versao_nova.py): consultado depois de a janela abrir.
        self.versao_nova = CartaoDeVersaoNova(self._centro_com_trilhos)
        self.versao_nova.atualizarPedido.connect(self._atualizar_o_aplicativo)
        self.versao_nova.pularPedido.connect(self._pular_versao)
        self.modo_de_instalacao = versao_nova.como_foi_instalado()
        self.instalador_ao_fechar: Path | None = None
        # E o botão amarelo da barra, que fica enquanto houver uma versão nova (a guardada da última consulta).
        self.barra.botao_atualizacao.clicked.connect(self.mostrar_a_versao_nova)
        self._mostrar_o_aviso_de_versao()
        # Voltar ao aplicativo depois de o atualizar por fora (o apt no terminal): ele oferece reabrir.
        cast(QGuiApplication, QGuiApplication.instance()).applicationStateChanged.connect(self.conferir_o_programa)
        self._layout_restaurado = self.restaurar_layout()
        self._recolher_o_painel_de_baixo_vazio()
        for painel in self.paineis.values():  # os soltos saem do layout (o modo de cada um é das preferências)
            painel.aplicar()
        self._primeira_exibicao = True
        # Os erros inesperados de qualquer thread (servicos/erros.py). Pela fila sempre: um erro num paintEvent não
        # abre uma janela no meio da pintura.
        self.dialogo_de_erro: DialogoDeErro | None = None
        relator().erroInesperado.connect(self._erro_inesperado, Qt.ConnectionType.QueuedConnection)
        # Os atalhos que o usuário mudou (componentes/atalhos.py), depois de todas as ações criadas.
        self.gerente_de_atalhos = GerenteDeAtalhos(self.acoes, self)
        self.gerente_de_atalhos.aplicar_salvos()
        self.inspetor.da_vista.citacoes = self._citacoes_da_vista  # o caderno e o inspetor já existem
        self.inspetor.da_vista.paginaPedida.connect(self.ir_para_a_pagina)
        # O "O que há de novo" na primeira abertura depois de uma atualização.
        self.cartao_de_novidades = CartaoDeNovidades(self._centro_com_trilhos)
        QTimer.singleShot(0, self._novidades_da_atualizacao)

    def _novidades_da_atualizacao(self) -> None:
        if not isValid(self):
            return
        atual = versao()
        if deve_mostrar(atual, preferencias.trocar_a_versao_aberta(atual)):
            self.mostrar_as_novidades()

    def mostrar_as_novidades(self) -> bool:
        texto = texto_das_novidades()
        if not texto:
            return False
        atual = versao()
        self.cartao_de_novidades.mostrar(atual, texto, url_das_notas(atual))
        return True

    def showEvent(self, evento: QShowEvent) -> None:
        super().showEvent(evento)
        if self._primeira_exibicao:
            self._primeira_exibicao = False
            if not self._layout_restaurado:
                self.layout_padrao()
            self.montar_as_areas()
            QTimer.singleShot(ATRASO_DA_CONSULTA_DE_VERSAO_MS, self.consultar_versao_nova)

    def closeEvent(self, evento: QCloseEvent) -> None:
        if (self._aquisicao is not None and not self._aquisicao.pode_fechar()) or not self.controle.pode_descartar():
            evento.ignore()
            return
        self.caderno.gravar()
        self.salvar_layout()
        self.encerrar_o_console()
        self.tarefas.encerrar()  # nenhuma thread rodando depois da janela
        self.materializacoes.encerrar()
        self.conexao_da_placa.encerrar()  # a conexão fechada (e a pasta do simulador apagada) antes do laço parar
        self.placa.encerrar()  # nem a thread do laço da placa
        if self.instalador_ao_fechar is not None:
            self.instalar_a_versao_baixada()
        super().closeEvent(evento)

    # ------------------------------------------------------------------ o aviso de versão nova

    def _versao_local(self) -> str:
        return QApplication.applicationVersion() or "0"

    def sizeHint(self) -> QSize:
        return QSize(*TAMANHO_INICIAL)
