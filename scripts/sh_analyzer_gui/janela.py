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

import base64
import logging
import os
import time
from dataclasses import asdict
from datetime import datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QKeySequence,
    QShortcut,
    QShowEvent,
    QUndoGroup,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QStackedWidget,
    QToolButton,
    QWidget,
)
from shiboken6 import isValid

from . import preferencias
from .ajuda import SECAO_DO_TIPO, abrir_ajuda, botao_de_ajuda
from .areas.analise.area import AreaDeAnalise
from .areas.analise.arvore import PainelDoProjeto
from .areas.analise.inspetor import Inspetor
from .areas.analise.lista_de_anotacoes import ListaDeAnotacoes
from .areas.analise.medidas import TabelaDeMedidas
from .areas.aquisicao.barra_de_status import StatusDaPlaca
from .areas.aquisicao.textos import resumo
from .areas.configuracoes import DialogoDeConfiguracoes
from .areas.sobre import url_das_notas, versao
from .componentes import disposicoes
from .componentes.atalhos import GerenteDeAtalhos
from .componentes.avisos import ListaDeAvisos
from .componentes.barra_da_vista import BarraDaVista, acao_dos_nomes
from .componentes.barra_superior import BarraSuperior
from .componentes.basicos import Botao
from .componentes.caderno_de_notas import CadernoDeNotas
from .componentes.dialogo_de_erro import DialogoDeErro
from .componentes.grade_de_vistas import DISPOSICOES, AbasEmGrade, nome_da_disposicao
from .componentes.novidades import CartaoDeNovidades, deve_mostrar, texto_das_novidades
from .componentes.painel import EstadoVazio, PainelComAbas, TituloDoPainel, TrilhoDoPainel, botao_de_icone
from .componentes.painel_solto import EstadoDoPainel, PainelFixavel
from .componentes.paleta import DialogoDeAtalhos, PaletaDeComandos
from .componentes.primeiros_passos import NOME_DO_EXEMPLO, Passo, PrimeirosPassos, gerar_exemplo
from .componentes.primeiros_passos import ja_vistos as primeiros_passos_vistos
from .componentes.tarefas import AnelDeProgresso, ListaDeTarefas
from .componentes.toast import Toast
from .componentes.tour import EtapaDoTour, Tour
from .componentes.versao_nova import CartaoDeVersaoNova
from .configuracao import gravar, ler_bytes, ler_texto
from .controle_do_projeto import ControleDoProjeto
from .dados.cache import CacheDePiramides
from .dados.materializacao import CacheDeMaterializacoes
from .dados.notas import Referencia
from .dados.pacotes import CacheDePacotes
from .dados.piramide import Cancelado
from .graficos import diagnostico
from .modelo.objetos import Projeto, Vista
from .modelo.selecao import Selecao
from .registro import caminho_do_log
from .servicos import versao_nova
from .servicos.conexao_da_placa import ConexaoDaPlaca
from .servicos.erros import ErroInesperado, relator
from .servicos.fontes import ServicoDeFontes
from .servicos.materializar import ServicoDeMaterializacao
from .servicos.notas import central
from .servicos.pacotes import ServicoDePacotes
from .servicos.placa import ServicoDaPlaca
from .servicos.saude_da_placa import SaudeDaPlaca
from .servicos.tarefas import GerenciadorDeTarefas
from .servicos.transferencias import TransferenciasDaPlaca
from .tema import movimento
from .tema.aplicar import aparencia
from .tema.icones import IconeDoTema
from .tema.tokens import Tema

ANALISES_DO_MENU = (("espectro", "bandas", "espectrograma", "harmonicos"),
                    ("xy", "histograma", "eventos", "qualidade", "transferencia", "metricas", "instrumento"),
                    ("perfis_de_sonda", "aliasing", "alinhar"))
"""O menu "Análises" do canto das abas, em grupos (a frequência; as análises da Fase 7; as ferramentas)."""

log = logging.getLogger(__name__)

TAMANHO_INICIAL = (1440, 900)
ATRASO_DA_CONSULTA_DE_VERSAO_MS = 4000
"""A consulta de versão nova espera a janela assentar: a partida fica só com o que o usuário pediu."""
ESPERA_PARA_MONTAR_MS = 150
"""Depois da primeira pintura, as Figuras e (o dobro) a Aquisição montam: a janela aparece antes delas."""
TAMANHO_MINIMO = (960, 600)
LADO_DA_MARCA = 72              # px da marca no estado vazio
LARGURA_DO_PROJETO = 264
LARGURA_MINIMA_DO_PROJETO = 220
CHAVE_DO_PAINEL_DE_BAIXO = "interface/painel_de_baixo"   # "automatico" (VIS-05) ou "do_usuario"
LARGURA_DO_INSPETOR = 380
ALTURA_DO_PAINEL_INFERIOR = 200
LARGURA_DO_CADERNO = 420      # o caderno solto, por cima, à direita (o padrão dele)

VERSAO_DO_LAYOUT = 2      # 2: o inspetor mais largo (um layout salvo da 1 tinha ele estreito demais)
"""Sobe quando os docks mudam: um layout salvo por outra versão é ignorado (o padrão vale), em vez de deixar um
painel novo escondido ou fora do lugar."""
CHAVE_DA_GEOMETRIA = "janela/geometria"
CHAVE_DO_ESTADO = "janela/estado"

ABA_MEDIDAS, ABA_TAREFAS, ABA_AVISOS, ABA_ANOTACOES = range(4)
AREA_ANALISE, AREA_FIGURAS, AREA_AQUISICAO = range(3)


def _dica_com_atalho(acao: QAction) -> None:
    """A dica = o texto da ação + o atalho. Confere se a ação ainda existe: ao destruir a janela, a pilha se limpa e
    muda o texto do desfazer quando a ação já pode ter sido apagada."""
    if isValid(acao):
        atalho = acao.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        dica = f"{acao.text()} ({atalho})" if atalho else acao.text()
        if acao.toolTip() != dica:
            acao.setToolTip(dica)


class JanelaPrincipal(QMainWindow):
    """A janela do aplicativo. As regiões ficam em atributos (``barra``, ``dock_projeto``, ``dock_inspetor``,
    ``dock_inferior``, ``vistas``, ``painel_inferior``) para as fases seguintes as preencherem."""

    def __init__(self) -> None:
        super().__init__()
        app = QApplication.instance()
        self.setWindowTitle(app.applicationName() or "SH-Analyzer")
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
        # Os caches nas pastas e nos limites das configurações (a tela de configurações os troca na hora).
        self.servico_de_fontes = ServicoDeFontes(self.tarefas, parent=self, cache=CacheDePiramides(
            preferencias.pasta_do_cache("piramides"), preferencias.limite("piramides")))
        self.materializacoes = ServicoDeMaterializacao(self.tarefas, parent=self, cache=CacheDeMaterializacoes(
            preferencias.pasta_do_cache("materializacoes"), preferencias.limite("materializacoes")))
        self.pacotes = ServicoDePacotes(self.tarefas, parent=self, abertas=self._capturas_abertas,
                                        cache=CacheDePacotes(preferencias.pasta_do_cache("pacotes"),
                                                             preferencias.limite("pacotes")))
        # A placa: as chamadas no laço asyncio da thread própria, que nasce na primeira chamada (a Aquisição).
        self.placa = ServicoDaPlaca(parent=self)
        self.conexao_da_placa = ConexaoDaPlaca(self.placa, parent=self)
        self.saude_da_placa = SaudeDaPlaca(self.conexao_da_placa, parent=self)
        self.transferencias_da_placa = TransferenciasDaPlaca(self.conexao_da_placa, self.saude_da_placa, parent=self)
        self.projeto: Projeto | None = None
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
                lambda pos, b=botao: self.menu_do_historico.popup(b.mapToGlobal(pos)))
        self.barra.botao_tema.setDefaultAction(self.acoes["alternar_tema"])
        self.barra.botao_ajuda.setDefaultAction(self.acoes["ajuda"])
        self.barra.botao_ajustes.setDefaultAction(self.acoes["configuracoes"])
        self.barra.botao_caderno.setDefaultAction(self.acoes["caderno"])
        self.barra.definir_menu_do_projeto(self._menu_do_projeto())
        self.barra.areaMudou.connect(self.mostrar_area)
        self.barra.chip_placa.clicked.connect(lambda: self.mostrar_area(AREA_AQUISICAO))

        self.estudio.setCentralWidget(self._criar_centro())
        self.dock_projeto = self._criar_dock("projeto", self.tr("Projeto"), self._criar_projeto(),
                                             Qt.DockWidgetArea.LeftDockWidgetArea, "painel_projeto")
        # VIS-03: o painel não encolhe abaixo de 220 px (a 1 280 px, as abas de mais vistas o apertavam e os nomes
        # saíam cortados); a largura escolhida fica no estado salvo de cada disposição.
        self.dock_projeto.widget().setMinimumWidth(LARGURA_MINIMA_DO_PROJETO)
        self.dock_projeto.titulo.adicionar_botao(self.acoes["abrir"])
        self.dock_projeto.titulo.adicionar_ajuda("projeto")
        self.dock_inspetor = self._criar_dock("inspetor", self.tr("Inspetor"), self._criar_inspetor(),
                                              Qt.DockWidgetArea.RightDockWidgetArea, "painel_inspetor")
        self.dock_inspetor.titulo.adicionar_ajuda("inspetor")
        self.painel_inferior = self._criar_painel_inferior()
        self.dock_inferior = self._criar_dock("inferior", self.tr("Painel de baixo"), self.painel_inferior,
                                              Qt.DockWidgetArea.BottomDockWidgetArea, "painel_inferior",
                                              com_titulo=False)
        self._criar_alfinetes()
        self._criar_recolher_e_trilhos()
        self._criar_barra_de_status()
        self.area = AreaDeAnalise(self, self.painel_projeto, self.inspetor, self.avisos, self.status_fonte,
                                  self.status_integridade, self.vistas, self.tabela_de_medidas)
        # As Figuras e a Aquisição montam depois da primeira pintura (ou no primeiro uso): juntas, ~1,5 s da partida,
        # com o Matplotlib que só as figuras usam. Até lá, a página delas é um lugar vazio na pilha.
        self._aquisicao = self._figuras = None
        self.paginas = QStackedWidget()
        self.paginas.setObjectName("paginas_das_areas")
        self._paginas_das_areas = {AREA_ANALISE: self.estudio, AREA_FIGURAS: QWidget(), AREA_AQUISICAO: QWidget()}
        for pagina in self._paginas_das_areas.values():
            self.paginas.addWidget(pagina)
        self.setCentralWidget(self.paginas)
        aparencia().adormecidas.acompanhar(self.paginas)      # as áreas escondidas fora da troca de tema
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
        self.primeiros_passos = PrimeirosPassos(self._passos_iniciais(), self.pilula_dos_passos, self.vistas,
                                                self._abrir_os_primeiros_passos,
                                                ao_pedir_o_tour=lambda: self.iniciar_tour())
        self.painel_projeto.adicionar_no_pe(self.primeiros_passos)
        if not primeiros_passos_vistos():
            QTimer.singleShot(0, self.primeiros_passos.mostrar)
        QTimer.singleShot(0, self.conferir_as_bibliotecas)     # o que falta neste Python vira aviso, não silêncio
        # O aviso de versão nova (servicos/versao_nova.py): consultado depois de a janela abrir.
        self.versao_nova = CartaoDeVersaoNova(self._centro_com_trilhos)
        self.versao_nova.atualizarPedido.connect(self._atualizar_o_aplicativo)
        self.versao_nova.pularPedido.connect(self._pular_versao)
        self.modo_de_instalacao = versao_nova.como_foi_instalado()
        self.instalador_ao_fechar: Path | None = None
        # E o botão amarelo da barra, que fica enquanto houver uma versão nova (a guardada da última consulta).
        self.barra.botao_atualizacao.clicked.connect(self.mostrar_a_versao_nova)
        self._mostrar_o_aviso_de_versao()
        self._layout_restaurado = self.restaurar_layout()
        self._recolher_o_painel_de_baixo_vazio()
        for painel in self.paineis.values():          # os soltos saem do layout (o modo de cada um é das preferências)
            painel.aplicar()
        self._primeira_exibicao = True
        # Os erros inesperados de qualquer thread (servicos/erros.py). Pela fila sempre: um erro num paintEvent não
        # abre uma janela no meio da pintura.
        self.dialogo_de_erro: DialogoDeErro | None = None
        relator().erroInesperado.connect(self._erro_inesperado, Qt.ConnectionType.QueuedConnection)
        # Os atalhos que o usuário mudou (componentes/atalhos.py), depois de todas as ações criadas.
        self.gerente_de_atalhos = GerenteDeAtalhos(self.acoes, self)
        self.gerente_de_atalhos.aplicar_salvos()
        self.inspetor.da_vista.citacoes = self._citacoes_da_vista       # o caderno e o inspetor já existem
        self.inspetor.da_vista.paginaPedida.connect(self.ir_para_a_pagina)
        # O "O que há de novo" na primeira abertura depois de uma atualização.
        self.cartao_de_novidades = CartaoDeNovidades(self._centro_com_trilhos)
        QTimer.singleShot(0, self._novidades_da_atualizacao)

    # ------------------------------------------------------------------ ações

    def _acao(self, nome: str, texto: str, *, atalho: QKeySequence | str | None = None, icone: str | None = None,
              dica: str | None = None, acao: QAction | None = None, da_analise: bool = False) -> QAction:
        """Registra uma ação pelo nome (``self.acoes``) e a liga à janela, para o atalho valer em qualquer região.
        ``da_analise``: a ação mora no Estúdio, e o atalho vale só com a Análise à vista (o Qt não dispara o atalho de
        uma ação cujos widgets estão escondidos)."""
        a = acao or QAction(texto, self)
        a.setObjectName(nome)
        if atalho is not None:
            a.setShortcut(QKeySequence(atalho))
        if icone is not None:
            IconeDoTema(a, icone)
        rotulo = dica or texto
        a.setProperty("dica_sem_atalho", rotulo)        # os atalhos editáveis refazem a dica com o atalho novo
        if not a.shortcut().isEmpty():
            rotulo += f" ({a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)})"
        a.setToolTip(rotulo)
        (self.estudio if da_analise else self).addAction(a)
        if da_analise:
            self._acoes_da_analise.add(nome)
        self.acoes[nome] = a
        return a

    # ------------------------------------------------------------------ o diagnóstico dos gráficos

    def redesenhar_graficos(self) -> int:
        """Refaz e repinta inteiros os gráficos abertos (``graficos/diagnostico.py``)."""
        n = diagnostico.redesenhar()
        Toast.mostrar(self, self.tr("{} gráficos redesenhados").format(n) if n != 1
                      else self.tr("1 gráfico redesenhado"))
        return n

    def registrar_estado_dos_graficos(self) -> Path | None:
        """Grava o estado dos gráficos abertos na pasta do log e diz onde (``graficos/diagnostico.py``)."""
        caminho = diagnostico.registrar()
        if caminho is None:
            Toast.mostrar(self, self.tr("Não deu para gravar o estado dos gráficos na pasta do log."), "erro")
        else:
            log.info("o estado dos gráficos foi gravado em %s", caminho)
            Toast.mostrar(self, self.tr("O estado dos gráficos foi gravado em {}").format(caminho), "sucesso")
        return caminho

    def relatar_problema(self, destino: Path | None = None) -> Path | None:
        """O relato de um problema (``servicos/relato.py``) num ``.zip`` onde o usuário escolher."""
        from .servicos.relato import montar_relato

        if destino is None:
            sugestao = f"relato-sh-analyzer-{datetime.now():%Y-%m-%d-%H%M}.zip"
            destino = self.controle.dialogos.salvar_arquivo(self.tr("Relatar um problema"),
                                                            self.tr("Arquivo zip (*.zip)"), sugestao)
            if destino is None:
                return None
        try:
            caminho = montar_relato(Path(destino))
        except OSError as erro:
            Toast.mostrar(self, self.tr("Não deu para gravar o relato: {}").format(erro), "erro")
            return None
        log.info("o relato de um problema foi gravado em %s", caminho)
        Toast.mostrar(self, self.tr("O relato foi gravado em {}: mande-o com o que você fazia.").format(caminho),
                      "sucesso")
        return caminho

    # ------------------------------------------------------------------ o histórico do desfazer

    PASSOS_NO_HISTORICO = 25

    def _montar_o_historico(self) -> None:
        """Os passos da pilha do projeto: os feitos (do mais novo ao mais velho; o clique desfaz até ele, ele
        incluído) e os desfeitos (o clique refaz até ele)."""
        menu = self.menu_do_historico
        menu.clear()
        pilha = self.grupo_desfazer.activeStack()
        if pilha is None or pilha.count() == 0:
            menu.addAction(self.tr("Nenhum passo ainda")).setEnabled(False)
            return
        atual = pilha.index()
        if atual > 0:
            menu.addSection(self.tr("Desfazer até"))
            for k in range(atual - 1, max(-1, atual - 1 - self.PASSOS_NO_HISTORICO), -1):
                a = menu.addAction(pilha.text(k))
                a.setObjectName(f"desfazer_ate_{k}")
                a.triggered.connect(lambda _=False, k=k: pilha.setIndex(k))
        if atual < pilha.count():
            menu.addSection(self.tr("Refazer até"))
            for k in range(atual, min(pilha.count(), atual + self.PASSOS_NO_HISTORICO)):
                a = menu.addAction(pilha.text(k))
                a.setObjectName(f"refazer_ate_{k}")
                a.triggered.connect(lambda _=False, k=k: pilha.setIndex(k + 1))

    def mostrar_o_historico(self) -> None:
        botao = self.barra.botao_desfazer
        self.menu_do_historico.popup(botao.mapToGlobal(botao.rect().bottomLeft()))

    def _criar_acoes(self) -> None:
        self._acoes_da_analise: set[str] = set()
        self._acao("desfazer", self.tr("Desfazer"), atalho=QKeySequence.StandardKey.Undo, icone="desfazer",
                   acao=self.grupo_desfazer.createUndoAction(self, self.tr("Desfazer")))
        self._acao("refazer", self.tr("Refazer"), atalho=QKeySequence.StandardKey.Redo, icone="refazer",
                   acao=self.grupo_desfazer.createRedoAction(self, self.tr("Refazer")))
        # A dica do desfazer diz o que vai ser desfeito ("Desfazer Remover o traço (Ctrl+Z)").
        for nome in ("desfazer", "refazer"):
            self.acoes[nome].changed.connect(partial(_dica_com_atalho, self.acoes[nome]))
        self._acao("historico", self.tr("Histórico do desfazer"), atalho="Ctrl+Alt+Z",
                   dica=self.tr("Os passos do projeto: voltar ou refazer vários de uma vez")).triggered.connect(
            self.mostrar_o_historico)
        # Só com algum passo na pilha (como o desfazer e o refazer).
        self.acoes["historico"].setEnabled(False)
        for sinal in (self.grupo_desfazer.indexChanged, self.grupo_desfazer.activeStackChanged):
            sinal.connect(lambda *_: self.acoes["historico"].setEnabled(
                self.grupo_desfazer.activeStack() is not None and self.grupo_desfazer.activeStack().count() > 0))
        self._acao("paleta", self.tr("Paleta de comandos"), atalho="Ctrl+K").triggered.connect(self.abrir_paleta)
        self._acao("novidades", self.tr("O que há de novo"),
                   dica=self.tr("As novidades desta versão")).triggered.connect(self.mostrar_as_novidades)
        self._acao("atalhos", self.tr("Atalhos do teclado e do mouse"), atalho="Ctrl+/",
                   icone="livro").triggered.connect(self.mostrar_atalhos)
        self._acao("ajuda", self.tr("Guia do SH-Analyzer"), atalho="F1", icone="livro",
                   dica=self.tr("O guia: o que cada painel e cada vista faz, e como ler os números (a seção da vista "
                                "à frente)")).triggered.connect(self.abrir_ajuda)
        self._acao("redesenhar_graficos", self.tr("Redesenhar os gráficos"), atalho="Ctrl+Shift+F5",
                   dica=self.tr("Refaz e repinta inteiros todos os gráficos abertos (se um traço sumiu ou ficou "
                                "estranho)")).triggered.connect(self.redesenhar_graficos)
        self._acao("estado_dos_graficos", self.tr("Registrar o estado dos gráficos"), atalho="Ctrl+Alt+Shift+G",
                   dica=self.tr("Grava num arquivo, na pasta do log, o estado de cada gráfico aberto: use antes de "
                                "fechar uma vista que está desenhando errado, e mande o arquivo")).triggered.connect(
                       self.registrar_estado_dos_graficos)
        self._acao("relatar_problema", self.tr("Relatar um problema…"), icone="alerta",
                   dica=self.tr("Junta num .zip o registro do aplicativo, o estado dos gráficos e as versões, para "
                                "mandar a quem cuida do programa (as capturas e os projetos ficam de fora)")
                   ).triggered.connect(lambda: self.relatar_problema())
        self._acao("primeiros_passos", self.tr("Primeiros passos"),
                   dica=self.tr("Do nada à primeira medida, com uma captura de exemplo")).triggered.connect(
                       lambda: self.primeiros_passos.mostrar())
        self._acao("tour", self.tr("Tour guiado"),
                   dica=self.tr("Cinco marcas sobre a interface: abrir, plotar, o espectro, os cursores e "
                                "exportar")).triggered.connect(lambda: self.iniciar_tour())
        self._acao("alternar_tema", self.tr("Alternar o tema claro e escuro"),
                   icone="sol").triggered.connect(preferencias.alternar_tema)
        self._acao("configuracoes", self.tr("Configurações…"), atalho="Ctrl+,",
                   icone="ajustes").triggered.connect(lambda: self.abrir_configuracoes())
        self._acao("sobre", self.tr("Sobre o SH-Analyzer"), icone="info",
                   dica=self.tr("A versão, os créditos, o repositório e a licença")).triggered.connect(
            lambda: self.abrir_configuracoes("sobre"))
        self._acao("layout_padrao", self.tr("Voltar ao layout padrão"), icone="disposicao",
                   dica=self.tr("Os painéis abertos, nos tamanhos de partida, todos fixos ao lado (menos o Caderno, "
                                "que fica por cima)")).triggered.connect(lambda: self.layout_padrao(com_os_modos=True))
        self._acao("salvar_disposicao", self.tr("Salvar a disposição da janela…"), icone="disposicao",
                   dica=self.tr("Guarda com um nome os painéis abertos, os tamanhos, os soltos e a grade das vistas")
                   ).triggered.connect(lambda: self.salvar_disposicao())
        self._acao("aumentar_escala", self.tr("Aumentar a interface"), atalho="Ctrl+=",
                   dica=self.tr("A interface maior (até 150 %), ao reabrir")).triggered.connect(
            lambda: self.mudar_a_escala(+1))
        self.acoes["aumentar_escala"].setShortcuts([QKeySequence("Ctrl+="), QKeySequence("Ctrl++")])
        self._acao("diminuir_escala", self.tr("Diminuir a interface"), atalho="Ctrl+-",
                   dica=self.tr("A interface menor (até 90 %), ao reabrir")).triggered.connect(
            lambda: self.mudar_a_escala(-1))
        self._acao("vista_em_janela", self.tr("Abrir a vista numa janela própria"), da_analise=True,
                   dica=self.tr("A vista à frente numa janela à parte (para o segundo monitor); fechar a janela a "
                                "traz de volta. Arrastar a aba para fora da barra faz o mesmo.")).triggered.connect(
            lambda: self.area.abrir_em_janela(self.area.vista_ativa()))
        self._acao("restaurar_de_fabrica", self.tr("Restaurar as configurações de fábrica…"), icone="desfazer",
                   dica=self.tr("Todas as opções voltam ao padrão (Configurações → Redefinir)")).triggered.connect(
            lambda: self.abrir_configuracoes("redefinir"))
        self._acao("apagar_os_dados", self.tr("Apagar os dados do aplicativo neste computador…"), icone="lixeira",
                   dica=self.tr("Para desinstalar sem deixar restos, ou reinstalar do zero (Configurações → "
                                "Redefinir)")).triggered.connect(lambda: self.abrir_configuracoes("redefinir"))
        self._acao("reabrir", self.tr("Reabrir o aplicativo"),
                   dica=self.tr("Fecha (perguntando pelo projeto não salvo) e abre de novo: a escala da interface "
                                "muda assim")).triggered.connect(self.reabrir)
        foco = self._acao("modo_foco", self.tr("Modo foco"), atalho="F11", icone="expandir",
                          dica=self.tr("Só o gráfico na tela: esconde a barra de cima, os painéis e a barra de status "
                                       "(F11 ou Esc volta)"))
        foco.setCheckable(True)
        foco.triggered.connect(lambda ligar: self.alternar_modo_foco(ligar))
        self.em_foco = False
        self._sair_do_foco = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._sair_do_foco.setEnabled(False)
        self._sair_do_foco.activated.connect(lambda: self.alternar_modo_foco(False))
        controle = self.controle
        self._acao("abrir", self.tr("Abrir captura…"), atalho=QKeySequence.StandardKey.Open,
                   icone="pasta").triggered.connect(lambda: self._na_analise(controle.abrir_arquivos()))
        self._acao("importar", self.tr("Importar dados de fora…"), atalho="Ctrl+Shift+I", icone="baixar",
                   dica=self.tr("Um registro de osciloscópio, um CSV qualquer, um WAV ou um COMTRADE como captura "
                                "do projeto")).triggered.connect(lambda: self.importar_dados())
        self._acao("novo_projeto", self.tr("Novo projeto"), atalho=QKeySequence.StandardKey.New,
                   icone="arquivo").triggered.connect(controle.novo)
        self._acao("abrir_projeto", self.tr("Abrir projeto…"), atalho="Ctrl+Shift+O",
                   icone="pasta").triggered.connect(lambda: self._na_analise(controle.abrir()))
        self._acao("salvar", self.tr("Salvar o projeto"), atalho=QKeySequence.StandardKey.Save,
                   icone="baixar").triggered.connect(controle.salvar)
        self._acao("salvar_como", self.tr("Salvar o projeto como…"),
                   atalho="Ctrl+Shift+S").triggered.connect(lambda: controle.salvar_como())
        self._acao("nova_vista", self.tr("Nova vista"), icone="mais",
                   da_analise=True).triggered.connect(lambda: self.area.nova_vista())
        self._acao("figura_da_vista", self.tr("Fazer uma figura com a vista"), icone="imagem",
                   dica=self.tr("Fazer uma figura com a vista (a área Figuras)"),
                   da_analise=True).triggered.connect(self.figura_da_vista_ativa)
        self._acao("exportar_dados", self.tr("Exportar os dados da vista…"), icone="baixar",
                   dica=self.tr("Exportar os dados da vista (CSV, HDF5, MAT, NPZ, WAV, COMTRADE ou uma captura derivada)"),
                   da_analise=True).triggered.connect(lambda: self.area.exportar_dados())
        self._acao("relatorio", self.tr("Relatório da captura…"), atalho="Ctrl+Shift+R", icone="pagina",
                   dica=self.tr("Um relatório (HTML ou PDF) dos traços da vista de tempo: o cabeçalho, a integridade, "
                                "os índices de qualidade, as bandas, os eventos e as figuras"),
                   da_analise=True).triggered.connect(lambda: self.area.gerar_relatorio())
        self._acao("lote", self.tr("Análise em lote…"), icone="camadas",
                   dica=self.tr("Os mesmos índices em cada captura de uma pasta: a tabela, a tendência no tempo e o "
                                "CSV")).triggered.connect(lambda: self.analise_em_lote())
        self._acao("fechar_vista", self.tr("Fechar a vista"), atalho="Ctrl+W", icone="x",
                   da_analise=True).triggered.connect(lambda: self.area.fechar_vista_ativa())
        self._acao("espectro", self.tr("Abrir o espectro da vista"), atalho="Ctrl+E", icone="espectro",
                   da_analise=True).triggered.connect(lambda: self.area.abrir_espectro())
        self._acao("bandas", self.tr("Abrir as bandas IEC da vista"), atalho="Ctrl+Shift+B", icone="grade",
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("bandas"))
        self._acao("espectrograma", self.tr("Abrir o espectrograma da vista"), atalho="Ctrl+Shift+E",
                   icone="camadas", da_analise=True).triggered.connect(lambda: self.area.abrir_analise("espectrograma"))
        self._acao("harmonicos", self.tr("Abrir os harmônicos da vista"), atalho="Ctrl+Shift+H", icone="pulso",
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("harmonicos"))
        self._acao("xy", self.tr("Abrir o XY e a potência da vista"), icone="mira",
                   dica=self.tr("Um traço contra outro (o laço V × I) e a potência pela IEEE 1459"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("xy"))
        self._acao("histograma", self.tr("Abrir o histograma e as estatísticas da vista"), icone="regua",
                   dica=self.tr("A distribuição do traço, a saturação do ADC e as estatísticas do trecho"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("histograma"))
        self._acao("eventos", self.tr("Abrir os eventos da vista"), icone="alerta",
                   dica=self.tr("Os afundamentos, as elevações e as interrupções da tensão, os picos de "
                                "supraharmônicos, a saturação do ADC e os saltos; um clique mostra o evento no tempo"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("eventos"))
        self._acao("qualidade", self.tr("Abrir a qualidade de energia da vista"), icone="raio",
                   dica=self.tr("A frequência, o RMS, o THD, o fator K, os fatores de crista e de forma e os "
                                "supraharmônicos em janelas de 10/12 ciclos (IEC 61000-4-30), com as estatísticas"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("qualidade"))
        self._acao("transferencia", self.tr("Abrir a transferência entre dois traços"), icone="link",
                   dica=self.tr("A função de transferência H₁ de um traço para outro (o ganho e a fase com o "
                                "intervalo de confiança) e a coerência"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("transferencia"))
        self._acao("metricas", self.tr("Abrir as métricas de bancada da vista"), icone="chip",
                   dica=self.tr("O tom, o THD, o SINAD, o SNR, o ENOB, o SFDR, o ruído, o jitter e os saltos de fase: "
                                "as contas do medir_captura (ME-05)"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("metricas"))
        self._acao("instrumento", self.tr("Abrir o Instrumento da vista"), icone="onda",
                   dica=self.tr("Os traços sobrepostos no disparo de um deles, como num osciloscópio: a escala por "
                                "divisão, a persistência e o ciclo médio"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_analise("instrumento"))
        self._acao("aliasing", self.tr("Assistente de aliasing…"), icone="espectro",
                   dica=self.tr("Separa os picos reais das imagens com duas a quatro capturas em taxas diferentes "
                                "(ES-06)"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_aliasing())
        self._acao("perfis_de_sonda", self.tr("Abrir os perfis de sonda"), icone="sonda",
                   dica=self.tr("Os perfis de sonda: o Bode de cada um e qual perfil cada canal usa (ES-07)"),
                   da_analise=True).triggered.connect(lambda: self.area.abrir_perfis())
        self._acao("alinhar", self.tr("Alinhar o traço selecionado a outro…"), icone="relogio",
                   dica=self.tr("O deslocamento no tempo que alinha o traço a outro da vista (TR-07)"),
                   da_analise=True).triggered.connect(lambda: self.area.alinhar())
        # A grade das vistas (AN-09): as disposições, uma de cada vez, e os eixos ligados entre as células.
        self.grupo_das_disposicoes = QActionGroup(self)
        for d in DISPOSICOES:
            a = self._acao(f"disposicao_{d}", self.tr("Vistas: {}").format(nome_da_disposicao(d).lower()),
                           icone="disposicao", da_analise=True)
            a.setCheckable(True)
            a.setChecked(d == "uma")
            self.grupo_das_disposicoes.addAction(a)
            a.triggered.connect(lambda _=False, d=d: self.area.definir_disposicao(d))
        a = self._acao("ligar_eixos", self.tr("Ligar os eixos das vistas da grade"), icone="link",
                       dica=self.tr("As vistas de tempo da grade andam juntas no tempo, e as de espectro na "
                                    "frequência"), da_analise=True)
        a.setCheckable(True)
        a.setChecked(True)
        a.toggled.connect(lambda ligar: self.area.ligar_os_eixos(ligar))
        a = self._acao("remover_selecionados", self.tr("Remover os traços selecionados"),
                       atalho=QKeySequence.StandardKey.Delete, da_analise=True)
        a.triggered.connect(lambda: self.area.remover_selecionados())

    # ------------------------------------------------------------------ projeto

    @property
    def pilha(self) -> QUndoStack:
        """A pilha de desfazer do projeto aberto."""
        return self.projeto.pilha

    def trocar_projeto(self, projeto: Projeto) -> None:
        """Passa a mostrar ``projeto``: o desfazer, o nome na barra e no título, e uma seleção nova."""
        anterior = self.projeto
        if anterior is not None:
            anterior.modificadoMudou.disconnect(self._projeto_mudou)
            anterior.nomeMudou.disconnect(self._projeto_mudou)
            anterior.nomeMudou.disconnect(self._caderno_do_projeto)
            self.grupo_desfazer.removeStack(anterior.pilha)
        self.projeto = projeto
        if self.selecao is not None:
            self.selecao.deleteLater()
        self.selecao = Selecao(projeto, self)
        self.grupo_desfazer.addStack(projeto.pilha)
        self.grupo_desfazer.setActiveStack(projeto.pilha)
        projeto.modificadoMudou.connect(self._projeto_mudou)
        projeto.nomeMudou.connect(self._projeto_mudou)
        projeto.nomeMudou.connect(self._caderno_do_projeto)
        self._projeto_mudou()
        self._caderno_do_projeto()
        self.servico_de_fontes.acompanhar(projeto)
        self.area.acompanhar(projeto)
        for montada in (self._aquisicao, self._figuras):
            if montada is not None:
                montada.acompanhar(projeto)

    def _caderno_do_projeto(self, *_args) -> None:
        """As notas do projeto no caderno seguem o projeto aberto (e o arquivo dele, depois do "Salvar como")."""
        caderno = getattr(self, "caderno", None)
        if caderno is not None:
            caderno.trocou_de_projeto()

    def _citacoes_da_vista(self, vista) -> list:
        """As páginas do caderno (e as notas do projeto) que citam ``vista``: o Inspetor da vista."""
        from .dados import notas

        return notas.citacoes(self.caderno.todas_as_paginas(), vista.id, self.projeto.caminho)

    # ------------------------------------------------------------------ as áreas montadas depois

    @property
    def aquisicao(self):
        """A área Aquisição (montada no primeiro uso, ou logo depois da primeira pintura)."""
        if self._aquisicao is None:
            from .areas.aquisicao.area import AreaDeAquisicao

            area = AreaDeAquisicao(
                self.conexao_da_placa, self.saude_da_placa, lambda: self.controle.dialogos,
                self.transferencias_da_placa,
                abrir_na_analise=lambda caminhos: self._na_analise(self.controle.abrir_capturas(caminhos)),
                abrir_no_projeto=lambda caminhos: self.controle.abrir_capturas(caminhos),
                mostrar_na_analise=self._mostrar_na_analise)
            area.caderno.mudou.connect(self.area.cadernos_mudaram)
            self._aquisicao = area
            self._trocar_a_pagina(AREA_AQUISICAO, area)
            area.acompanhar(self.projeto)
        return self._aquisicao

    @property
    def figuras(self):
        """A área Figuras (montada no primeiro uso, ou logo depois da primeira pintura)."""
        if self._figuras is None:
            from .areas.figuras.area import AreaDeFiguras

            area = AreaDeFiguras(self.area, self.tarefas, self.materializacoes, vista_ativa=self.vista_ativa,
                                 dialogos_de=lambda: self.controle.dialogos)
            area.resumoMudou.connect(self.status_da_figura.setText)
            area.vistaPedida.connect(self._ir_da_figura)
            area.analisePedida.connect(lambda: self.mostrar_area(AREA_ANALISE))
            self._figuras = area
            self._trocar_a_pagina(AREA_FIGURAS, area)
            area.acompanhar(self.projeto)
        return self._figuras

    def _trocar_a_pagina(self, indice: int, pagina: QWidget) -> None:
        vazia = self._paginas_das_areas[indice]
        posicao = self.paginas.indexOf(vazia)
        atual = self.paginas.currentWidget() is vazia
        self.paginas.insertWidget(posicao, pagina)
        self.paginas.removeWidget(vazia)
        vazia.deleteLater()
        self._paginas_das_areas[indice] = pagina
        if atual:
            self.paginas.setCurrentWidget(pagina)

    def montar_antes_de_abrir(self) -> None:
        """As duas áreas montadas já, com a janela ainda escondida (a tela de carregamento à vista: a janela abre
        pronta). Com ``SH_ANALYZER_AREAS_SO_NO_USO``, como nos testes, só no primeiro uso."""
        if os.environ.get("SH_ANALYZER_AREAS_SO_NO_USO"):
            return
        for area in (lambda: self.figuras, lambda: self.aquisicao):     # as propriedades montam na primeira leitura
            area()

    def montar_as_areas(self) -> None:
        """As duas áreas que faltam, uma por vez, com a janela já na tela (com ``SH_ANALYZER_AREAS_SO_NO_USO``, como
        nos testes, só no primeiro uso)."""
        if os.environ.get("SH_ANALYZER_AREAS_SO_NO_USO"):
            return
        QTimer.singleShot(ESPERA_PARA_MONTAR_MS, lambda: isValid(self) and self.figuras)
        QTimer.singleShot(2 * ESPERA_PARA_MONTAR_MS, lambda: isValid(self) and self.aquisicao)

    def vista_ativa(self) -> Vista | None:
        """A vista da aba aberta: onde um canal novo é plotado."""
        return self.area.vista_ativa()

    def _projeto_mudou(self, *_) -> None:
        """O nome do projeto e o ponto das mudanças não salvas, na barra e no título da janela."""
        if not isValid(self) or self.projeto is None:
            return
        nome, modificado = self.projeto.nome, self.projeto.modificado
        self.barra.definir_projeto(nome, modificado)
        app = QApplication.instance()
        self.setWindowTitle(f"{nome}[*] — {app.applicationName() or 'SH-Analyzer'}")
        self.setWindowModified(modificado)

    def acoes_da_paleta(self) -> list[QAction]:
        """As ações que a paleta busca: as da janela, as da vista aberta (ajustar, voltar, cursores) e, com um traço no
        inspetor, as de adicionar uma etapa à cadeia dele."""
        acoes = [a for nome, a in self.acoes.items()
                 if nome not in self._acoes_da_analise or self.area_atual == AREA_ANALISE]
        acoes += self._acoes_das_disposicoes()
        if self.area_atual != AREA_ANALISE:
            return acoes
        vista = self.vistas.currentWidget()
        if vista is not None:
            acoes += [a for a in vista.actions() if a.text()]
        if self.inspetor.currentWidget() is self.inspetor.do_traco:
            acoes += self.inspetor.do_traco.processamento.acoes      # "Adicionar etapa: passa-altas"...
        ativa = self.inspetor.vista_ativa
        if ativa is not None and ativa.tipo == "espectro":
            acoes += self.inspetor.da_vista.espectro.acoes           # "Aplicar o preset IEC 61000-4-7"
        return acoes

    def abrir_paleta(self) -> None:
        if not hasattr(self, "paleta"):
            self.paleta = PaletaDeComandos(self)
        self.paleta.abrir(self.acoes_da_paleta(), self.itens_da_paleta())

    def itens_da_paleta(self) -> list[QAction]:
        """O que a paleta busca além dos comandos: as vistas, os traços, as anotações do projeto e as páginas do
        caderno, cada um como uma ação que leva até ele (refeitas a cada abertura)."""
        from .dados.anotacoes import rotulo

        for antiga in getattr(self, "_itens_da_paleta", []):
            antiga.deleteLater()
        itens: list[QAction] = []

        def item(texto: str, ir) -> None:
            a = QAction(texto, self)
            a.triggered.connect(ir)
            itens.append(a)

        projeto = self.projeto
        for vista in (projeto.vistas if projeto is not None else ()):
            item(self.tr("Vista: {}").format(vista.nome), partial(self.ir_para_a_vista, vista))
            for traco in vista.tracos:
                item(self.tr("Traço: {} ({})").format(traco.nome, vista.nome), partial(self.ir_para_o_traco, vista,
                                                                                      traco))
            for a in vista.anotacoes:
                texto = a.texto or rotulo(a, frequencia=vista.tipo != "tempo")
                item(self.tr("Anotação: {} ({})").format(texto, vista.nome), partial(self.ir_para_a_anotacao, vista,
                                                                                   a.id))
        for pagina in self.caderno.todas_as_paginas():
            item(self.tr("Página do caderno: {}").format(pagina.titulo), partial(self.ir_para_a_pagina,
                                                                                 pagina.caminho))
        self._itens_da_paleta = itens
        return itens

    def ir_para_a_vista(self, vista: Vista, *_a) -> bool:
        self.mostrar_area(AREA_ANALISE)
        return self.area.ativar_vista(vista)

    def _ir_da_figura(self, id_da_vista: str, trecho) -> None:
        """O "Ir para a vista" de um painel: a vista na Análise, no trecho do painel (se ele tem os limites)."""
        vista = next((v for v in self.projeto.vistas if v.id == id_da_vista), None)
        if vista is None:
            return
        if trecho is None:
            self.ir_para_a_vista(vista)
            return
        self.ir_para_referencia(Referencia(vista.id, float(trecho[0]), float(trecho[1]), nome=vista.nome,
                                           dominio="f" if vista.tipo == "espectro" else "t"))

    def ir_para_o_traco(self, vista: Vista, traco, *_a) -> None:
        if self.ir_para_a_vista(vista) and self.selecao is not None:
            self.selecao.definir([traco])

    def ir_para_a_anotacao(self, vista: Vista, id_: str, *_a) -> None:
        if not self.ir_para_a_vista(vista):
            return
        a = next((x for x in vista.anotacoes if x.id == id_), None)
        if a is not None:
            self.lista_de_anotacoes.mostrar(self.vistas.currentWidget())
            self.lista_de_anotacoes.ir_para(a)

    def ir_para_a_pagina(self, caminho, *_a) -> None:
        if self.dock_caderno.isHidden():
            self.acoes["caderno"].trigger()
        self.caderno.abrir(caminho)

    def abrir_configuracoes(self, secao: str | None = None) -> DialogoDeConfiguracoes:
        """A tela de configurações (uma só por janela, não modal), na ``secao`` pedida (ou onde estava)."""
        dialogo = getattr(self, "dialogo_de_configuracoes", None)
        if dialogo is None or not isValid(dialogo):
            dialogo = self.dialogo_de_configuracoes = DialogoDeConfiguracoes(self)
        if secao is not None:
            dialogo.mostrar_secao(secao)
        dialogo.show()
        dialogo.raise_()
        dialogo.activateWindow()
        return dialogo

    def aplicar_cache(self) -> None:
        """A pasta e os limites do cache das configurações, nos três serviços (o limite menor apaga na hora os
        menos usados, nunca o que está aberto)."""
        self.servico_de_fontes.definir_cache(preferencias.pasta_do_cache("piramides"), preferencias.limite("piramides"))
        self.materializacoes.definir_cache(preferencias.pasta_do_cache("materializacoes"),
                                           preferencias.limite("materializacoes"))
        self.pacotes.definir_cache(preferencias.pasta_do_cache("pacotes"), preferencias.limite("pacotes"))

    def _capturas_abertas(self) -> set[Path]:
        """Os arquivos das capturas abertas no projeto (o cache dos pacotes não apaga as pastas deles)."""
        if self.projeto is None:
            return set()
        return {f.caminho for f in self.projeto.fontes if not f.esta_ausente}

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

    def mostrar_atalhos(self) -> DialogoDeAtalhos:
        self.dialogo_de_atalhos = DialogoDeAtalhos(self.acoes_da_paleta(), self)
        self.dialogo_de_atalhos.mudarPedido.connect(lambda: self.abrir_configuracoes("atalhos"))
        self.dialogo_de_atalhos.show()
        return self.dialogo_de_atalhos

    def _menu_do_projeto(self) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("menu_projeto")
        menu.addAction(self.acoes["novo_projeto"])
        menu.addAction(self.acoes["abrir_projeto"])
        menu.addAction(self.acoes["importar"])
        menu.addAction(self.acoes["relatorio"])
        menu.addAction(self.acoes["lote"])
        self.menu_recentes = menu.addMenu(self.tr("Abrir recente"))
        self.menu_capturas_recentes = menu.addMenu(self.tr("Capturas recentes"))
        menu.addSeparator()
        menu.addAction(self.acoes["salvar"])
        menu.addAction(self.acoes["salvar_como"])
        menu.aboutToShow.connect(self._preencher_recentes)
        return menu

    def _preencher_recentes(self) -> None:
        """Os projetos e as capturas recentes que ainda existem; um menu sem nenhum fica desabilitado."""
        for menu, recentes, abrir, nome in (
                (self.menu_recentes, self.controle.recentes(), self.controle.abrir, lambda c: c.stem),
                (self.menu_capturas_recentes, self.controle.recentes_capturas(),
                 lambda c: self.controle.abrir_arquivos([c]), lambda c: c.name)):
            menu.clear()
            existentes = [c for c in recentes if c.is_file()]
            for caminho in existentes:
                a = menu.addAction(nome(caminho))
                a.setToolTip(str(caminho))
                a.triggered.connect(lambda _=False, c=caminho, f=abrir: self._na_analise(f(c)))
            menu.setEnabled(bool(existentes))

    # ------------------------------------------------------------------ regiões

    def _criar_centro(self) -> QWidget:
        """As abas das vistas e, sem nenhuma, o estado vazio no lugar delas."""
        self.vistas = AbasEmGrade()
        self.vistas.setObjectName("vistas")
        self.vistas.setDocumentMode(True)
        self.vistas.setTabsClosable(False)    # o botão de fechar de cada aba é nosso (areas.analise.area)
        self.vistas.setMovable(True)          # arrastar uma aba muda a ordem das vistas no projeto (um passo)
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
        menu.addAction(acao_dos_nomes(menu))         # os nomes ao lado dos ícones das ferramentas das vistas
        self.botao_disposicao.setMenu(menu)
        botoes_do_canto.addWidget(self.botao_disposicao)
        self.botao_analises = QToolButton()
        self.botao_analises.setObjectName("analises_da_vista")
        self.botao_analises.setProperty("variante", "fantasma")
        self.botao_analises.setAutoRaise(True)
        self.botao_analises.setIconSize(QSize(16, 16))
        self.botao_analises.setFixedSize(QSize(28, 28))
        self.botao_analises.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.botao_analises.setToolTip(self.tr("As análises da vista de tempo: o espectro, as bandas, os harmônicos, "
                                               "o XY, o histograma…"))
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
        self.vistas.celulasMudaram.connect(
            lambda: self.acoes[f"disposicao_{self.vistas.disposicao}"].setChecked(True))
        self.vistas.setCornerWidget(canto, Qt.Corner.TopRightCorner)
        self.vistas.currentChanged.connect(self._acoes_da_vista)
        self.acoes["figura_da_vista"].setEnabled(False)
        self.acoes["exportar_dados"].setEnabled(False)

        abrir = Botao(self.tr("Abrir captura…"), "primario", "pasta")
        abrir.setObjectName("botao_abrir_central")
        abrir.clicked.connect(self.acoes["abrir"].trigger)
        abrir.setEnabled(self.acoes["abrir"].isEnabled())
        self.acoes["abrir"].enabledChanged.connect(abrir.setEnabled)
        exemplo = Botao(self.tr("Abrir o exemplo"), "secundario")
        exemplo.setObjectName("botao_exemplo_central")
        exemplo.setToolTip(self.tr("Uma captura da placa simulada: a rede de 60 Hz com supraharmônicos de 16, 40 e "
                                   "72 kHz (gerada na pasta do cache)"))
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
            self.tr("Escolha uma captura (.bin, ou o .csv e o .h5 do adc_tool) ou um pacote .zpaq.tar, ou arraste-os "
                    "para esta janela. As capturas abertas aparecem no painel do projeto, com os canais prontos para "
                    "plotar. Primeira vez? Abra o exemplo, e o F1 abre o guia."),
            imagem=app.windowIcon().pixmap(LADO_DA_MARCA, LADO_DA_MARCA), botao=botoes, largura_do_texto=440)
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

    def _criar_alfinetes(self) -> None:
        """O alfinete de cada painel da Análise (componentes/painel_solto.py): fixo ao lado das vistas (o padrão) ou
        solto por cima delas. O do Caderno nasce depois da área central da janela (:meth:`_criar_alfinete_do_caderno`).
        As ações de fixar e soltar vão para a paleta."""
        self.paineis: dict[str, PainelFixavel] = {
            "projeto": PainelFixavel(self.dock_projeto, self.estudio, "esquerda", lados=("esquerda", "direita"),
                                     tamanho_fixo=lambda: LARGURA_DO_PROJETO, titulo=self.dock_projeto.titulo),
            "inspetor": PainelFixavel(self.dock_inspetor, self.estudio, "direita", lados=("direita", "esquerda"),
                                      tamanho_fixo=lambda: LARGURA_DO_INSPETOR, titulo=self.dock_inspetor.titulo),
            "inferior": PainelFixavel(self.dock_inferior, self.estudio, "baixo",
                                      tamanho_fixo=lambda: ALTURA_DO_PAINEL_INFERIOR),
        }
        for nome, painel in self.paineis.items():
            self.acoes[f"fixar_{nome}"] = painel.acao_fixar
            self._acoes_da_analise.add(f"fixar_{nome}")

    def _criar_alfinete_do_caderno(self) -> None:
        """O Caderno nasce solto, por cima, à direita: a nota rápida não empurra o gráfico (quem quiser, fixa)."""
        caderno = self.paineis["caderno"] = PainelFixavel(
            self.dock_caderno, self, "direita", lados=("direita", "esquerda"),
            padrao=EstadoDoPainel("por_cima", "direita", LARGURA_DO_CADERNO), tamanho_fixo=lambda: LARGURA_DO_CADERNO,
            titulo=self.dock_caderno.titulo)
        self.dock_caderno.titulo.adicionar_botao(caderno.acao_fixar)
        fechar = QAction(self.tr("Fechar o caderno"), self.dock_caderno)
        fechar.setObjectName("fechar_caderno")
        fechar.setToolTip(self.tr("Fechar o caderno ({})").format(
            self.acoes["caderno"].shortcut().toString(QKeySequence.SequenceFormat.NativeText)))
        fechar.triggered.connect(self.dock_caderno.hide)
        IconeDoTema(fechar, "x")
        self.dock_caderno.titulo.adicionar_botao(fechar)
        self.acoes["fixar_caderno"] = caderno.acao_fixar

    def _criar_recolher_e_trilhos(self) -> None:
        """Recolher e abrir os painéis (componentes/painel.py): a seta de cada um e o trilho que ele deixa na borda da
        área central quando recolhido. Tudo passa pela ação de mostrar ou recolher do painel (Ctrl+B, Ctrl+I, Ctrl+J),
        e o trilho aparece e some com ela (também quando o layout salvo é restaurado)."""
        self.trilhos: dict[str, TrilhoDoPainel] = {}
        for dock, lado, recolhe, abre in ((self.dock_projeto, "esquerda", "esquerda", "direita"),
                                          (self.dock_inspetor, "direita", "direita", "esquerda")):
            dock.titulo.adicionar_botao(self.paineis[dock.objectName()].acao_fixar)
            alternar = dock.toggleViewAction()
            atalho = alternar.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            recolher = QAction(self.tr("Recolher o painel"), dock)
            recolher.setObjectName(f"recolher_{dock.objectName()}")
            recolher.setToolTip(self.tr("Recolher o painel ({})").format(atalho))
            recolher.triggered.connect(dock.hide)
            IconeDoTema(recolher, recolhe)
            dock.titulo.adicionar_botao(recolher)
            trilho = TrilhoDoPainel(lado)
            trilho.adicionar_aba_vertical(dock.windowTitle(), abre, dock.show,
                                          self.tr("Abrir o painel: {} ({})").format(dock.windowTitle(), atalho))
            self.trilhos[lado] = trilho
        painel, dock = self.painel_inferior, self.dock_inferior
        atalho = dock.toggleViewAction().shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        recolher = QAction(self.tr("Recolher o painel de baixo"), painel)
        recolher.setObjectName("recolher_inferior")
        recolher.setToolTip(self.tr("Recolher o painel de baixo ({})").format(atalho))
        recolher.triggered.connect(self._painel_de_baixo_escolhido)
        recolher.triggered.connect(dock.hide)
        dock.toggleViewAction().triggered.connect(self._painel_de_baixo_escolhido)       # o Ctrl+J
        canto = QWidget()
        linha_do_canto = QHBoxLayout(canto)
        linha_do_canto.setContentsMargins(0, 0, 0, 0)
        linha_do_canto.setSpacing(0)
        linha_do_canto.addWidget(botao_de_ajuda("medidas", qual=lambda: ("medidas", "janela", "janela", "anotacoes")[
            min(max(painel.currentIndex(), 0), 3)]))
        alfinete = self.paineis["inferior"]
        botao_do_alfinete = botao_de_icone(alfinete.acao_fixar)
        botao_do_alfinete.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        botao_do_alfinete.customContextMenuRequested.connect(
            lambda pos: alfinete.menu.popup(botao_do_alfinete.mapToGlobal(pos)))
        linha_do_canto.addWidget(botao_do_alfinete)
        linha_do_canto.addWidget(botao_de_icone(recolher, "baixo"))
        painel.setCornerWidget(canto, Qt.Corner.TopRightCorner)
        trilho = TrilhoDoPainel("baixo")
        for i in range(painel.count()):
            trilho.adicionar_aba(painel.tabText(i), lambda _=False, i=i: (self._painel_de_baixo_escolhido(),
                                                                           self.abrir_painel_de_baixo(i)),
                                 self.tr("Abrir o painel de baixo em {}").format(painel.tabText(i)))
            n, nivel = painel.contagens.get(i, (0, "neutro"))
            trilho.definir_contagem(i, n, nivel)
        painel.contagemMudou.connect(trilho.definir_contagem)
        abrir = QAction(self.tr("Abrir o painel de baixo"), trilho)
        abrir.setToolTip(self.tr("Abrir o painel de baixo ({})").format(atalho))
        abrir.triggered.connect(dock.show)
        trilho.adicionar_botao(abrir, "cima")
        self.trilhos["baixo"] = trilho
        self._grade_central.addWidget(self.trilhos["esquerda"], 0, 0, 2, 1)
        self._grade_central.addWidget(self.trilhos["direita"], 0, 2, 2, 1)
        self._grade_central.addWidget(self.trilhos["baixo"], 1, 1)
        for dock, lado in ((self.dock_projeto, "esquerda"), (self.dock_inspetor, "direita"),
                           (self.dock_inferior, "baixo")):
            alternar = dock.toggleViewAction()
            self.trilhos[lado].setVisible(not alternar.isChecked())
            alternar.toggled.connect(lambda aberto, t=self.trilhos[lado]: t.setVisible(not aberto))

    def abrir_painel_de_baixo(self, indice: int) -> None:
        """Abre o painel de baixo na página ``indice`` (a aba do trilho)."""
        self.dock_inferior.show()
        self.painel_inferior.setCurrentIndex(indice)

    # VIS-05: sem medida nem tarefa, o painel de baixo começa recolhido (só as abas, no trilho) e abre sozinho na
    # primeira; depois que o usuário o abre ou recolhe, a escolha é dele e fica gravada.

    def _painel_de_baixo_automatico(self) -> bool:
        return ler_texto(CHAVE_DO_PAINEL_DE_BAIXO, "automatico") == "automatico"

    def _painel_de_baixo_escolhido(self, *_a) -> None:
        gravar(CHAVE_DO_PAINEL_DE_BAIXO, "do_usuario")

    def _recolher_o_painel_de_baixo_vazio(self) -> None:
        sem_nada = not self.tabela_de_medidas.medidas and not self.tarefas.visiveis
        if self._painel_de_baixo_automatico() and sem_nada:
            self.dock_inferior.hide()

    def _abrir_o_painel_de_baixo_sozinho(self, n: int) -> None:
        if n > 0 and self._painel_de_baixo_automatico() and self.dock_inferior.isHidden() \
                and not self.paineis["inferior"].solto:
            self.dock_inferior.show()

    def _acoes_da_vista(self, _indice: int = -1) -> None:
        """A figura e a exportação dos dados valem para as vistas de dados (a dos perfis de sonda não tem os dois)."""
        from .areas.figuras.area import TIPOS_COM_FIGURA

        vista = self.vista_ativa() if getattr(self, "area", None) is not None else None
        self.acoes["figura_da_vista"].setEnabled(vista is not None and vista.tipo in TIPOS_COM_FIGURA)
        self.acoes["exportar_dados"].setEnabled(vista is not None and vista.tipo != "sonda")

    def _atualizar_centro(self, _indice: int = -1) -> None:
        """As abas, ou o estado vazio sem nenhuma (também chamado ao fechar a janela, quando as abas saem)."""
        if isValid(self.centro) and isValid(self.vistas):
            self.centro.setCurrentWidget(self.vistas if self.vistas.count() else self.vazio_central)

    def _criar_projeto(self) -> QWidget:
        self.painel_projeto = PainelDoProjeto(self.acoes["abrir"])
        self.filtro_do_projeto = self.painel_projeto.filtro
        return self.painel_projeto

    def _criar_inspetor(self) -> QWidget:
        self.inspetor = Inspetor()
        self.inspetor.da_vista.ajudaPedida.connect(lambda: self.abrir_ajuda())
        self.inspetor.do_traco.processamento.dialogos_de = lambda: self.controle.dialogos
        return self.inspetor

    def _criar_painel_inferior(self) -> PainelComAbas:
        painel = PainelComAbas("painel_inferior")
        self.tabela_de_medidas = TabelaDeMedidas()
        self.tabela_de_medidas.medidasMostradas.connect(self._abrir_o_painel_de_baixo_sozinho)
        painel.addTab(self.tabela_de_medidas, self.tr("Medidas"))
        self.lista_de_tarefas = ListaDeTarefas(self.tarefas)
        painel.addTab(self.lista_de_tarefas, self.tr("Tarefas"))
        self.lista_de_tarefas.contagemMudou.connect(self._contagem_de_tarefas)
        self.avisos = ListaDeAvisos()
        painel.addTab(self.avisos, self.tr("Avisos"))
        self.avisos.contagemMudou.connect(self._contagem_de_avisos)
        self.lista_de_anotacoes = ListaDeAnotacoes()
        painel.addTab(self.lista_de_anotacoes, self.tr("Anotações"))
        self.vistas.currentChanged.connect(lambda _i: self.lista_de_anotacoes.mostrar(self.vistas.currentWidget()))
        return painel

    def _contagem_de_tarefas(self, n: int) -> None:
        self._abrir_o_painel_de_baixo_sozinho(n)
        if isValid(self.painel_inferior):
            self.painel_inferior.definir_contagem(ABA_TAREFAS, n, "acento")
            ativas = self.tarefas.visiveis
            self.status_tarefa.setText(ativas[0].nome + (f" (+{len(ativas) - 1})" if len(ativas) > 1 else "")
                                       if ativas else "")

    def _contagem_de_avisos(self, n: int, nivel: str) -> None:
        if isValid(self.painel_inferior):
            self.painel_inferior.definir_contagem(ABA_AVISOS, n, {"info": "acento"}.get(nivel, nivel))

    def _criar_dock(self, nome: str, titulo: str, corpo: QWidget, area: Qt.DockWidgetArea, nome_da_acao: str,
                    *, com_titulo: bool = True) -> QDockWidget:
        """Um painel fixo no seu lado: não flutua nem muda de lugar (o layout fica previsível), mas recolhe e muda
        de tamanho. A ação de recolher entra em ``self.acoes``."""
        dock = QDockWidget(titulo, self.estudio)
        dock.setObjectName(nome)             # o saveState identifica os docks pelo nome
        # Só "fechável" (a ação de recolher fica desabilitada sem isso); o botão de fechar não aparece, porque o
        # título é nosso.
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        dock.setAllowedAreas(area)
        if com_titulo:
            dock.titulo = TituloDoPainel(titulo)
            dock.setTitleBarWidget(dock.titulo)
        else:
            dock.setTitleBarWidget(QWidget())     # sem barra de título: as abas são o topo
        dock.setWidget(corpo)
        self.estudio.addDockWidget(area, dock)
        atalhos = {"painel_projeto": "Ctrl+B", "painel_inspetor": "Ctrl+I", "painel_inferior": "Ctrl+J"}
        acao = self._acao(nome_da_acao, self.tr("Mostrar ou recolher o painel: {}").format(titulo),
                          atalho=atalhos[nome_da_acao], acao=dock.toggleViewAction(), da_analise=True)
        acao.setText(self.tr("Mostrar ou recolher o painel: {}").format(titulo))
        return dock

    def _criar_barra_de_status(self) -> None:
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
        self.status_da_placa = StatusDaPlaca(self.conexao_da_placa)
        self.status_por_area = QStackedWidget()
        self.status_por_area.setObjectName("status_por_area")
        self.status_da_figura = QLabel()
        self.status_da_figura.setObjectName("status_da_figura")
        self.status_por_area.addWidget(da_analise)
        self.status_por_area.addWidget(self.status_da_placa)
        self.status_por_area.addWidget(self.status_da_figura)
        barra.addWidget(self.status_por_area, 1)
        self.anel_das_tarefas = AnelDeProgresso(self.tarefas)      # MOV-07
        barra.addPermanentWidget(self.anel_das_tarefas)
        self.status_tarefa = QLabel()
        self.status_tarefa.setObjectName("status_tarefa")
        barra.addPermanentWidget(self.status_tarefa)
        self.pilula_dos_passos = QToolButton()          # os primeiros passos, recolhidos (componentes/primeiros_passos.py)
        barra.addPermanentWidget(self.pilula_dos_passos)
        app = QApplication.instance()
        # A versão no canto: o clique abre o "Sobre" (os créditos, o repositório, as notas da versão).
        self.botao_versao = QToolButton()
        self.botao_versao.setObjectName("versao")
        self.botao_versao.setAutoRaise(True)
        self.botao_versao.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_versao.setText(self.tr("versão {}").format(app.applicationVersion() or "dev"))
        self.botao_versao.setToolTip(self.tr("Sobre o SH-Analyzer: a versão, os créditos e o repositório"))
        self.botao_versao.clicked.connect(self.acoes["sobre"].trigger)
        barra.addPermanentWidget(self.botao_versao)

    def _tema_mudou(self, tema: Tema) -> None:
        """O botão do tema mostra para onde ele leva: o sol no escuro, a lua no claro."""
        acao = self.acoes["alternar_tema"]
        acao.findChild(IconeDoTema).trocar("sol" if tema.escuro else "lua")
        acao.setToolTip(self.tr("Tema claro") if tema.escuro else self.tr("Tema escuro"))

    # ------------------------------------------------------------------ layout

    def estado(self) -> QByteArray:
        """O estado dos painéis da Análise (quais abertos, os tamanhos), para guardar no projeto."""
        return self.estudio.saveState(VERSAO_DO_LAYOUT)

    def _paineis_da_analise(self) -> list[PainelFixavel]:
        return [p for nome, p in getattr(self, "paineis", {}).items() if nome != "caderno"]

    def restaurar_estado(self, estado: QByteArray) -> bool:
        """O layout guardado (no projeto, nas preferências): os painéis soltos voltam ao layout por um instante (o
        ``restoreState`` só conhece os docks dele) e saem de novo depois."""
        soltos = [p for p in self._paineis_da_analise() if p.fixar_por_um_instante()]
        try:
            return self.estudio.restoreState(estado, VERSAO_DO_LAYOUT)
        finally:
            for painel in soltos:
                painel.aplicar()

    def salvar_layout(self) -> None:
        """Ao fechar: os soltos entram no estado como fixos (o aberto ou o recolhido de cada um fica guardado)."""
        for painel in self._paineis_da_analise():
            painel.fixar_por_um_instante()
        gravar(CHAVE_DA_GEOMETRIA, self.saveGeometry())
        gravar(CHAVE_DO_ESTADO, self.estudio.saveState(VERSAO_DO_LAYOUT))

    def restaurar_layout(self) -> bool:
        """Restaura o layout salvo; ``False`` (e o padrão) se não houver um, ou se for de outra versão ou inválido."""
        geometria, estado = ler_bytes(CHAVE_DA_GEOMETRIA), ler_bytes(CHAVE_DO_ESTADO)
        if geometria is not None:
            self.restoreGeometry(geometria)
        return estado is not None and self.restaurar_estado(estado)

    def layout_padrao(self, *, com_os_modos: bool = False) -> None:
        """Os três painéis da Análise abertos, nas larguras do mockup. ``com_os_modos``: o alfinete de cada painel
        também volta ao padrão (todos fixos, menos o Caderno, solto à direita)."""
        if com_os_modos:
            for painel in self.paineis.values():
                painel.voltar_ao_padrao()
        for dock in (self.dock_projeto, self.dock_inspetor, self.dock_inferior):
            dock.show()
        fixos = {p.dock for p in self._paineis_da_analise() if not p.solto}
        lados = [(d, m) for d, m in ((self.dock_projeto, LARGURA_DO_PROJETO), (self.dock_inspetor, LARGURA_DO_INSPETOR))
                 if d in fixos]
        if lados:
            self.estudio.resizeDocks([d for d, _ in lados], [m for _, m in lados], Qt.Orientation.Horizontal)
        if self.dock_inferior in fixos:
            self.estudio.resizeDocks([self.dock_inferior], [ALTURA_DO_PAINEL_INFERIOR], Qt.Orientation.Vertical)
        self._recolher_o_painel_de_baixo_vazio()

    # ------------------------------------------------------------------ as disposições e o modo foco

    def disposicao_atual(self, nome: str) -> disposicoes.Disposicao:
        """A janela de agora com um nome: os painéis (abertos, tamanhos, alfinetes) e a grade das vistas."""
        estado = base64.b64encode(bytes(self.estado())).decode("ascii")
        paineis = {n: {**asdict(p.estado()), "aberto": not p.dock.isHidden()} for n, p in self.paineis.items()}
        if self.em_foco:                       # o modo foco esconde tudo: guarda o de antes dele
            for n, aberto in self._antes_do_foco[0].items():
                paineis[n]["aberto"] = aberto
        return disposicoes.Disposicao(nome, estado, paineis, self.vistas.disposicao)

    def aplicar_disposicao(self, disposicao: disposicoes.Disposicao) -> None:
        """Os alfinetes primeiro (o solto sai do layout), depois os docks fixos e os abertos, e a grade das vistas."""
        if self.em_foco:
            self.alternar_modo_foco(False)
        for nome, dados in disposicao.paineis.items():
            if nome in self.paineis:
                painel = self.paineis[nome]
                painel.aplicar(EstadoDoPainel.de_dict(dados, painel.padrao))
        if disposicao.estado:
            try:
                self.restaurar_estado(QByteArray(base64.b64decode(disposicao.estado, validate=True)))
            except ValueError:
                pass                           # o layout é conforto: estragado, ficam os alfinetes
        for nome, dados in disposicao.paineis.items():
            if nome in self.paineis and isinstance(dados.get("aberto"), bool):
                self.paineis[nome].dock.setVisible(dados["aberto"])
        if disposicao.vistas in DISPOSICOES and self.projeto is not None:
            self.area.definir_disposicao(disposicao.vistas)
            self.acoes[f"disposicao_{disposicao.vistas}"].setChecked(True)
        Toast.mostrar(self, self.tr("Disposição: {}").format(disposicao.nome))

    def salvar_disposicao(self, nome: str | None = None) -> disposicoes.Disposicao | None:
        """Guarda a janela de agora com ``nome`` (pergunta, se ``None``; o mesmo nome troca a guardada)."""
        if nome is None:
            nome = self.controle.dialogos.pedir_texto(
                self.tr("Salvar a disposição da janela"),
                self.tr("O nome (o mesmo nome troca a guardada): por exemplo, Medição, Análise ou Apresentação"))
        if not nome:
            return None
        disposicao = self.disposicao_atual(nome)
        disposicoes.guardar(disposicao)
        Toast.mostrar(self, self.tr("Disposição guardada: {}").format(nome), "sucesso")
        return disposicao

    def _montar_menu_das_disposicoes(self) -> None:
        menu = self.menu_das_disposicoes
        menu.clear()
        guardadas = disposicoes.ler()
        for d in guardadas:
            menu.addAction(d.nome).triggered.connect(lambda _=False, d=d: self.aplicar_disposicao(d))
        if guardadas:
            menu.addSeparator()
        menu.addAction(self.acoes["salvar_disposicao"])
        menu.addAction(self.acoes["layout_padrao"])
        if guardadas:
            apagar = menu.addMenu(self.tr("Apagar uma disposição"))
            for d in guardadas:
                apagar.addAction(d.nome).triggered.connect(lambda _=False, n=d.nome: disposicoes.apagar(n))

    def _acoes_das_disposicoes(self) -> list[QAction]:
        """As guardadas, para a paleta ("Disposição: Medição"): ações novas a cada abertura dela."""
        for antiga in getattr(self, "_acoes_da_paleta_de_disposicoes", []):
            antiga.deleteLater()
        acoes = []
        for d in disposicoes.ler():
            a = QAction(self.tr("Disposição da janela: {}").format(d.nome), self)
            a.setToolTip(self.tr("Os painéis, os alfinetes e a grade das vistas guardados com esse nome"))
            a.triggered.connect(lambda _=False, d=d: self.aplicar_disposicao(d))
            acoes.append(a)
        self._acoes_da_paleta_de_disposicoes = acoes
        return acoes

    def alternar_modo_foco(self, ligar: bool | None = None) -> None:
        """O modo foco (F11): esconde a barra de cima, os painéis (e os trilhos deles) e a barra de status, em tela
        cheia; F11 ou Esc volta tudo como estava. O atalho de cada painel ainda o abre por cima do foco."""
        ligar = not self.em_foco if ligar is None else ligar
        if ligar == self.em_foco:
            self.acoes["modo_foco"].setChecked(ligar)
            return
        if ligar:
            self._antes_do_foco = ({n: not p.dock.isHidden() for n, p in self.paineis.items()}, self.windowState())
            for painel in self.paineis.values():
                painel.dock.hide()
            for trilho in self.trilhos.values():
                trilho.hide()
            self.barra.hide()
            self.statusBar().hide()
            self.setWindowState(self.windowState() | Qt.WindowState.WindowFullScreen)
            Toast.mostrar(self, self.tr("Modo foco: F11 ou Esc volta"))
        else:
            abertos, estado = self._antes_do_foco
            self.barra.show()
            self.statusBar().show()
            for nome, painel in self.paineis.items():
                painel.dock.setVisible(abertos.get(nome, True))
            for lado, dock in (("esquerda", self.dock_projeto), ("direita", self.dock_inspetor),
                               ("baixo", self.dock_inferior)):
                self.trilhos[lado].setVisible(dock.isHidden())
            self.setWindowState(estado)
        self.em_foco = ligar
        self.acoes["modo_foco"].setChecked(ligar)
        self._sair_do_foco.setEnabled(ligar)

    # ------------------------------------------------------------------ as áreas

    @property
    def area_atual(self) -> int:
        pagina = self.paginas.currentWidget()
        return next(i for i, p in self._paginas_das_areas.items() if p is pagina)

    def mostrar_area(self, indice: int) -> None:
        """Mostra a área ``indice`` (``AREA_ANALISE``, ``AREA_FIGURAS``, ``AREA_AQUISICAO``): a página dela, a parte
        dela na barra de status e o seletor da barra superior."""
        if indice == AREA_FIGURAS:
            self.figuras                       # noqa: B018 -- monta, se ainda não montou
        elif indice == AREA_AQUISICAO:
            self.aquisicao                     # noqa: B018
        pagina = self._paginas_das_areas.get(indice)
        if pagina is None:
            return
        if self.barra.areas.escolhida != indice:
            self.barra.areas.blockSignals(True)
            self.barra.areas.escolher(indice)
            self.barra.areas.blockSignals(False)
        movimento.trocar_pagina(self.paginas, pagina, direcao=indice - self.area_atual)     # MOV-02
        self.status_por_area.setCurrentIndex({AREA_ANALISE: 0, AREA_AQUISICAO: 1, AREA_FIGURAS: 2}[indice])
        if indice == AREA_AQUISICAO:
            self._visitou_a_aquisicao = True

    # ------------------------------------------------------------------ a ajuda e os primeiros passos

    def secao_da_ajuda(self) -> str:
        """A seção do guia do que está à frente: a da área, ou a da vista aberta na Análise."""
        area = self.area_atual
        if area == AREA_FIGURAS:
            return "figuras"
        if area == AREA_AQUISICAO:
            return "aquisicao"
        vista = self.vista_ativa()
        if vista is not None:
            return SECAO_DO_TIPO.get(vista.tipo, "janela")
        return "primeiros-passos" if self.projeto is None or not self.projeto.fontes else "janela"

    def abrir_ajuda(self, secao: str | None = None):
        """O guia (F1) na seção pedida, ou na do que está à frente."""
        return abrir_ajuda(self, secao or self.secao_da_ajuda())

    def importar_dados(self, caminho: Path | None = None):
        """O diálogo "Importar dados de fora" (não bloqueia a janela); com ``caminho``, já lendo o arquivo. A
        captura gravada entra no projeto. Devolve o diálogo."""
        from .areas.analise.importar import DialogoDeImportacao

        self.mostrar_area(AREA_ANALISE)
        dialogo = DialogoDeImportacao(self.tarefas, preferencias.pasta("dados"), self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.importadaPronta.connect(lambda destino: self.controle.abrir_capturas([destino]))
        dialogo.show()
        if caminho is not None:
            dialogo.carregar(Path(caminho))
        self.dialogo_de_importacao = dialogo
        return dialogo

    def analise_em_lote(self, pasta: Path | None = None):
        """O diálogo da análise em lote (não bloqueia a janela); o duplo clique numa linha abre a captura aqui.
        Devolve o diálogo."""
        from .areas.analise.lote import DialogoDoLote

        dialogo = DialogoDoLote(self.tarefas, self.controle.dialogos, self,
                                pasta=pasta or preferencias.pasta("dados"))
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.abrirCaptura.connect(lambda caminho: self._na_analise(self.controle.abrir_capturas([caminho])))
        dialogo.show()
        self.dialogo_do_lote = dialogo
        return dialogo

    def abrir_o_exemplo(self) -> None:
        """A captura de exemplo (gerada uma vez na pasta do cache) no projeto, na Análise."""
        self.mostrar_area(AREA_ANALISE)
        self.controle.abrir_capturas([gerar_exemplo(preferencias.pasta("cache"))])

    def _passos_iniciais(self) -> list[Passo]:
        """Os passos do cartão, com o estado e as ações desta janela."""

        def tempo_ativo():
            vista = self.vista_ativa()
            if vista is None or vista.tipo != "tempo":
                vista = next((v for v in self.projeto.vistas if v.tipo == "tempo" and v.tracos), None)
            return self.area.widget_da_vista(vista) if vista is not None else None

        def plotar():
            self.mostrar_area(AREA_ANALISE)
            fontes = [f for f in self.projeto.fontes if not f.esta_ausente]
            if not fontes:
                return
            fonte = next((f for f in fontes if f.nome == NOME_DO_EXEMPLO), fontes[0])
            numeros = [c.numero for c in fonte.canais]
            self.area.plotar_canal(fonte, 1 if 1 in numeros else numeros[0])

        def ligar_os_cursores():
            widget = tempo_ativo()
            if widget is not None:
                self.area.ativar_vista(widget.vista)
                widget.acao_cursores.setChecked(True)

        def cursores_ligados() -> bool:
            widget = tempo_ativo()
            return widget is not None and getattr(widget, "cursores", None) is not None

        return [
            Passo("abrir", self.tr("Abrir uma captura"),
                  self.tr("A de exemplo é a bancada do projeto: a rede de 60 Hz com supraharmônicos."),
                  self.tr("Abrir o exemplo"), lambda: bool(self.projeto.fontes), self.abrir_o_exemplo),
            Passo("plotar", self.tr("Plotar um canal"),
                  self.tr("Duplo clique num canal do painel do projeto, ou o botão."),
                  self.tr("Plotar a tensão"),
                  lambda: any(v.tipo == "tempo" and v.tracos for v in self.projeto.vistas), plotar),
            Passo("medir", self.tr("Medir com os cursores"),
                  self.tr("C liga os cursores; a tabela de Medidas, embaixo, traz o RMS e a frequência."),
                  self.tr("Ligar os cursores"), cursores_ligados, ligar_os_cursores),
            Passo("espectro", self.tr("Ver o espectro"),
                  self.tr("Ctrl+E: os supraharmônicos de 16, 40 e 72 kHz do exemplo."),
                  self.tr("Abrir o espectro"), lambda: any(v.tipo == "espectro" for v in self.projeto.vistas),
                  lambda: self.acoes["espectro"].trigger()),
            Passo("aquisicao", self.tr("Experimentar a aquisição"),
                  self.tr("Na área Aquisição, conecte a placa simulada e faça uma captura."),
                  self.tr("Ir para a Aquisição"), lambda: self._visitou_a_aquisicao,
                  lambda: self.mostrar_area(AREA_AQUISICAO), opcional=True),
        ]

    # UX-02: o tour guiado (componentes/tour.py), com os passos do cartão dos primeiros passos.

    def iniciar_tour(self) -> Tour:
        if getattr(self, "tour", None) is None:
            self.tour = Tour(self, self._etapas_do_tour(), self._preparar_o_tour)
        if not self.tour.ativo:
            self.tour.iniciar()
        return self.tour

    def _preparar_o_tour(self) -> None:
        if self.em_foco:
            self.alternar_modo_foco(False)
        self.mostrar_area(AREA_ANALISE)
        self.dock_projeto.show()

    def _etapas_do_tour(self) -> list[EtapaDoTour]:
        passos = {p.id: p for p in self.primeiros_passos.passos}

        def etapa(passo: Passo, alvo, preparar=None) -> EtapaDoTour:
            return EtapaDoTour(passo.id, passo.titulo, passo.texto, alvo, passo.feito, passo.fazer, passo.botao,
                               preparar)

        return [
            etapa(passos["abrir"], self._alvo_de_abrir),
            etapa(passos["plotar"], lambda: self.painel_projeto.arvore),
            etapa(passos["espectro"], lambda: self.vistas if self.vistas.count() else None),
            etapa(passos["medir"], self._alvo_dos_cursores, self._tempo_a_frente),
            EtapaDoTour("exportar", self.tr("Exportar"),
                        self.tr("Este botão leva os dados da vista para CSV, HDF5, MAT, NPZ, WAV ou COMTRADE; a "
                                "figura para o relatório sai pela área Figuras."),
                        lambda: self.botao_exportar_dados),
        ]

    def _alvo_de_abrir(self) -> QWidget | None:
        central = self.findChild(QWidget, "botao_exemplo_central")
        if central is not None and central.isVisible():
            return central
        return next((b for b in self.dock_projeto.findChildren(QToolButton)
                     if b.defaultAction() is self.acoes["abrir"] and b.isVisible()), None) or self.painel_projeto

    def _vista_de_tempo_do_tour(self):
        vista = next((v for v in self.projeto.vistas if v.tipo == "tempo" and v.tracos), None)
        return self.area.widget_da_vista(vista) if vista is not None else None

    def _tempo_a_frente(self) -> None:
        widget = self._vista_de_tempo_do_tour()
        if widget is not None:
            self.area.ativar_vista(widget.vista)

    def _alvo_dos_cursores(self) -> QWidget | None:
        """O botão dos cursores da vista do tempo; no "Mais" (a barra estreita), o "Mais"."""
        widget = self._vista_de_tempo_do_tour()
        if widget is None:
            return None
        botao = widget.findChild(QToolButton, "botao_cursores")
        if botao is not None and not botao.isHidden():
            return botao
        barra = widget.findChild(BarraDaVista)
        return barra.mais if barra is not None and not barra.mais.isHidden() else widget

    def conferir_as_bibliotecas(self, existe=None) -> list:
        """As bibliotecas da placa que faltam neste Python (o código-fonte sem a parte ``placa``): um aviso no painel
        de Avisos, que fica, e um toast. Ver servicos/dependencias.py. Devolve as que faltam."""
        from .servicos import dependencias

        faltas = dependencias.faltando() if existe is None else dependencias.faltando(existe)
        self.avisos.remover_origem(dependencias.ORIGEM)
        aviso = dependencias.aviso_das_faltas(faltas)
        if aviso is not None:
            self.avisos.adicionar([aviso], dependencias.ORIGEM, self.tr("Bibliotecas"))
            Toast.mostrar(self, dependencias.resumo_das_faltas(faltas), aviso.nivel, duracao_ms=8000)
        return faltas

    def _abrir_os_primeiros_passos(self) -> None:
        """Antes de o cartão aparecer: a Análise à frente e o painel do projeto aberto (o cartão mora nele)."""
        self.mostrar_area(AREA_ANALISE)
        if not self.em_foco:
            self.dock_projeto.show()

    def figura_da_vista_ativa(self) -> bool:
        """FG-01: a vista aberta na Análise vira uma figura, e a janela vai para as Figuras com ela escolhida."""
        from .areas.figuras.area import TIPOS_COM_FIGURA

        vista = self.vista_ativa()
        if vista is None or vista.tipo not in TIPOS_COM_FIGURA:
            return False
        self.figuras.figura_da_vista(vista)
        self.mostrar_area(AREA_FIGURAS)
        return True

    def _mostrar_na_analise(self, caminhos) -> None:
        """As capturas na Análise: as que ainda não estão no projeto entram, e a área troca."""
        no_projeto = {f.caminho.resolve() for f in self.projeto.fontes if not f.esta_ausente}
        faltam = [c for c in map(Path, caminhos) if c.resolve() not in no_projeto]
        if faltam:
            self.controle.abrir_capturas(faltam)
        self.mostrar_area(AREA_ANALISE)

    def _na_analise(self, abriu: object) -> None:
        """Depois de abrir uma captura ou um projeto (de qualquer área), a Análise, onde ele aparece."""
        if abriu:
            self.mostrar_area(AREA_ANALISE)

    def _placa_mudou(self) -> None:
        """O chip da barra superior: o estado da placa, sempre à vista. Conectada e não pronta para capturar (um erro
        no diagnóstico), ele fica em atenção, com o motivo na dica."""
        r = resumo(self.conexao_da_placa)
        nivel, detalhe = r.nivel, r.detalhe
        if self.conexao_da_placa.estado != "desconectada" and self._aquisicao is None:
            self.aquisicao                     # noqa: B018 -- a placa em uso: a área (o caderno, a conferência) já ouve
        saude = self.saude_da_placa.saude
        if nivel == "conectada" and saude is not None and saude.tem_diagnostico:
            erros = [p for p in saude.diagnostico(self.saude_da_placa.firmware_do_aplicativo) if p.nivel == "erro"]
            if erros:
                nivel = "atencao"
                detalhe = self.tr("{} Não está pronta para capturar: {}").format(detalhe, erros[0].texto)
        self.barra.chip_placa.definir(nivel, r.titulo, detalhe)

    def showEvent(self, evento: QShowEvent) -> None:
        super().showEvent(evento)
        if self._primeira_exibicao:
            self._primeira_exibicao = False
            if not self._layout_restaurado:
                self.layout_padrao()
            self.montar_as_areas()
            QTimer.singleShot(ATRASO_DA_CONSULTA_DE_VERSAO_MS, self.consultar_versao_nova)

    # ------------------------------------------------------------------ o erro inesperado

    def _erro_inesperado(self, erro: ErroInesperado) -> None:
        """O diálogo, sem parar o trabalho (não é modal); com ele aberto, o erro entra na lista dele. Um erro aqui
        dentro vai só para o log: voltar ao relator faria um laço."""
        try:
            if self.dialogo_de_erro is None:
                self.dialogo_de_erro = DialogoDeErro(caminho_do_log(), self)
                self.dialogo_de_erro.finished.connect(self._dialogo_de_erro_fechou)
            self.dialogo_de_erro.adicionar(erro)
            if not self.dialogo_de_erro.isVisible():
                self.dialogo_de_erro.show()
        except Exception:
            log.exception("o diálogo de erro inesperado falhou")

    def _dialogo_de_erro_fechou(self, _resultado: int) -> None:
        if self.dialogo_de_erro is not None:
            self.dialogo_de_erro.deleteLater()
            self.dialogo_de_erro = None

    # ------------------------------------------------------------------ a escala da interface

    def mudar_a_escala(self, passos: int) -> int:
        """Um degrau da escala da interface (90 a 150 %), gravado: o Qt só a aplica ao reabrir."""
        escala = preferencias.passo_da_escala(passos)
        if escala == preferencias.escala_em_uso():
            Toast.mostrar(self, self.tr("A interface em {} %").format(escala))
        else:
            Toast.mostrar(self, self.tr("A interface em {} % ao reabrir (\"Reabrir o aplicativo\", na paleta ou nas "
                                        "Configurações)").format(escala))
        return escala

    def reabrir(self) -> bool:
        """Fecha a janela (o projeto não salvo pergunta antes) e abre o aplicativo de novo, com o mesmo comando."""
        if not self.close():
            return False
        comando = preferencias.comando_para_reabrir()
        self.iniciar_processo(comando[0], comando[1:])
        return True

    @staticmethod
    def iniciar_processo(programa: str, argumentos: list[str]) -> None:
        from PySide6.QtCore import QProcess

        QProcess.startDetached(programa, argumentos)

    def closeEvent(self, evento: QCloseEvent) -> None:
        if (self._aquisicao is not None and not self._aquisicao.pode_fechar()) or not self.controle.pode_descartar():
            evento.ignore()
            return
        self.caderno.gravar()
        self.salvar_layout()
        self.tarefas.encerrar()          # nenhuma thread rodando depois da janela
        self.materializacoes.encerrar()
        self.conexao_da_placa.encerrar()  # a conexão fechada (e a pasta do simulador apagada) antes do laço parar
        self.placa.encerrar()            # nem a thread do laço da placa
        if self.instalador_ao_fechar is not None:
            # A atualização pedida no aviso: o instalador calado fecha o que restar e reabre o aplicativo.
            versao_nova.iniciar_instalador(self.instalador_ao_fechar)
        super().closeEvent(evento)

    # ------------------------------------------------------------------ o caderno de notas

    def _criar_caderno(self) -> None:
        """O caderno de notas (``componentes/caderno_de_notas.py``) no lado direito da janela, por cima de qualquer
        área: Ctrl+Shift+N (ou o botão da barra) o mostra e o recolhe."""
        self.caderno = CadernoDeNotas(lambda: preferencias.pasta_do_caderno())      # lida a cada vez
        self.caderno.referencia_da_vista = self._referencia_da_vista_ativa
        self.caderno.imagem_da_vista = self._imagem_da_vista_ativa
        self.caderno.projeto = lambda: ((self.projeto.caminho, self.projeto.nome) if self.projeto is not None
                                        else (None, ""))
        self.caderno.gravado.connect(lambda _p: self.area.citacoes_mudaram())
        self.dock_caderno = QDockWidget(self.tr("Caderno"), self)
        self.dock_caderno.setObjectName("caderno")
        self.dock_caderno.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.dock_caderno.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self.dock_caderno.titulo = TituloDoPainel(self.tr("Caderno"))
        self.dock_caderno.setTitleBarWidget(self.dock_caderno.titulo)
        self.dock_caderno.setWidget(self.caderno)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_caderno)
        self.dock_caderno.hide()
        acao = self._acao("caderno", self.tr("Caderno de notas"), atalho="Ctrl+Shift+N", icone="caderno",
                          dica=self.tr("O caderno de notas: páginas em Markdown, com referências aos gráficos"),
                          acao=self.dock_caderno.toggleViewAction())
        acao.setText(self.tr("Caderno de notas"))
        self.dock_caderno.titulo.adicionar_ajuda("caderno")
        self.dock_caderno.visibilityChanged.connect(self._caderno_visivel)
        central().referenciaPedida.connect(self._referencia_pedida)
        central().irPedido.connect(self.ir_para_referencia)

    def _caderno_visivel(self, visivel: bool) -> None:
        if visivel:
            self.caderno.editor.setFocus()
        else:
            self.caderno.gravar()

    def mostrar_caderno(self) -> None:
        self.dock_caderno.show()
        self.dock_caderno.raise_()

    def _referencia_pedida(self, referencia: Referencia) -> None:
        self.mostrar_caderno()
        self.caderno.inserir_referencia(referencia)

    def _widget_ativo(self):
        vista = self.area.vista_ativa() if self.projeto is not None else None
        return (vista, self.area.widget_da_vista(vista)) if vista is not None else (None, None)

    def _referencia_da_vista_ativa(self) -> Referencia | None:
        """A referência ao que a vista à frente da Análise mostra (o tempo ou a frequência)."""
        vista, w = self._widget_ativo()
        anotacoes = getattr(w, "anotacoes", None)
        if anotacoes is None:
            return None
        caixas = anotacoes.caixas()
        if not caixas:
            return None
        faixa, caixa = caixas[0]
        v0, v1 = caixa.viewRange()[0]
        caminho = self.projeto.caminho
        return Referencia(vista=vista.id, nome=vista.nome, x0=anotacoes.do_eixo(v0), x1=anotacoes.do_eixo(v1),
                          faixa=faixa, dominio="f" if anotacoes.frequencia else "t",
                          projeto=str(caminho) if caminho else "")

    def _imagem_da_vista_ativa(self):
        vista, w = self._widget_ativo()
        if w is None:
            return None
        grafico = getattr(w, "grafico", w)
        return grafico.grab(), f"{vista.nome}, {time.strftime('%H:%M')}"

    def ir_para_referencia(self, referencia: Referencia) -> bool:
        """Leva a Análise até a referência: abre o projeto dela (perguntando), a vista e o trecho (com uma folga), e
        destaca o ponto ou o trecho por um instante."""
        if referencia.projeto and (self.projeto.caminho is None
                                   or Path(referencia.projeto) != Path(self.projeto.caminho)):
            caminho = Path(referencia.projeto)
            if not caminho.exists():
                Toast.mostrar(self, self.tr("A referência é do projeto {}, que não está mais lá.").format(caminho.name),
                              "aviso")
                return False
            resposta = self.controle.dialogos.perguntar(
                self.tr("Ir à referência"),
                self.tr("A referência é do projeto “{}”. Abrir esse projeto?").format(caminho.stem),
                {"abrir": self.tr("Abrir o projeto")}, "abrir")
            if resposta != "abrir" or not self.controle.abrir(caminho):
                return False
        vista = next((v for v in self.projeto.vistas if v.id == referencia.vista), None)
        if vista is None:
            Toast.mostrar(self, self.tr("A vista da referência não está neste projeto."), "aviso")
            return False
        self.mostrar_area(AREA_ANALISE)
        self.area.ativar_vista(vista)
        w = self.area.widget_da_vista(vista)
        if w is None:
            return False
        x0, x1 = referencia.x0, referencia.x1
        if referencia.tipo == "intervalo" or x1 <= x0:
            largura = (x1 - x0) or abs(x0) * 0.1 or 1e-3
            x0, x1 = x0 - 0.15 * largura, x1 + 0.15 * largura
        if referencia.dominio == "f" and hasattr(w, "mostrar_frequencias"):
            w.mostrar_frequencias(x0, x1, animar=True)
        elif hasattr(w, "mostrar_tempo"):
            w.mostrar_tempo(x0, x1, animar=True)
        anotacoes = getattr(w, "anotacoes", None)
        if anotacoes is not None:
            caixa = anotacoes.caixa_da_faixa(referencia.faixa)
            if caixa is None and anotacoes.caixas():
                caixa = anotacoes.caixas()[0][1]
            if referencia.tipo == "ponto":
                QTimer.singleShot(60, lambda: anotacoes.destacar(caixa, referencia.px, y=referencia.py))
            else:
                QTimer.singleShot(60, lambda: anotacoes.destacar(caixa, referencia.x0, referencia.x1))
        return True

    # ------------------------------------------------------------------ o aviso de versão nova

    def _versao_local(self) -> str:
        return QApplication.applicationVersion() or "0"

    def consultar_versao_nova(self, *, forcar: bool = False):
        """Procura uma versão nova numa tarefa sem painel (uma vez por dia, se ligado nas configurações e fora do
        código; ``forcar``: agora, pelo botão das configurações, avisando também quando não há). Devolve a tarefa, ou
        ``None`` se não procurou."""
        if not forcar and (self.modo_de_instalacao == "dev" or not preferencias.procurar_versoes_novas()
                           or not versao_nova.deve_consultar(preferencias.ultima_consulta(), time.time())):
            return None
        preferencias.marcar_consulta(time.time())
        local = self._versao_local()

        def consultar(_progresso, _cancelado):
            try:
                return versao_nova.consultar(local)
            except Exception as erro:         # sem rede, o GitHub fora, uma resposta estranha: fica para amanhã
                log.info("a consulta de versão nova falhou: %s", erro)
                return erro

        return self.tarefas.iniciar(self.tr("Procurar versão nova"), consultar, "versao_nova", mostrar=False,
                                    ao_terminar=partial(self._versao_consultada, forcar))

    def _versao_consultada(self, forcar: bool, tarefa) -> None:
        if not isValid(self) or tarefa.estado != "concluida":
            return
        resultado = tarefa.resultado
        if not isinstance(resultado, Exception):                  # sem rede, fica o que se sabia
            preferencias.guardar_versao_disponivel(resultado)
            self._mostrar_o_aviso_de_versao()
        if isinstance(resultado, versao_nova.Lancamento):
            if forcar or resultado.versao != preferencias.versao_pulada():
                self.versao_nova.mostrar(resultado, self._versao_local(), self.modo_de_instalacao)
        elif forcar:
            texto = (self.tr("Não deu para procurar agora (sem internet?).") if isinstance(resultado, Exception)
                     else self.tr("Você já tem a versão mais nova ({0}).").format(self._versao_local()))
            Toast.mostrar(self, texto)

    def _pular_versao(self) -> None:
        if self.versao_nova.lancamento is not None:
            preferencias.pular_versao(self.versao_nova.lancamento.versao)
        self._mostrar_o_aviso_de_versao()

    def versao_disponivel(self) -> versao_nova.Lancamento | None:
        """A versão nova que o botão amarelo anuncia: a guardada da última consulta, se for mais nova que esta e não
        tiver sido pulada (fora do código: no desenvolvimento, nunca)."""
        guardada = preferencias.versao_disponivel()
        if (self.modo_de_instalacao == "dev" or guardada is None
                or not versao_nova.mais_nova(guardada.versao, self._versao_local())
                or guardada.versao == preferencias.versao_pulada()):
            return None
        return guardada

    def _mostrar_o_aviso_de_versao(self) -> None:
        disponivel = self.versao_disponivel()
        self.barra.mostrar_atualizacao(disponivel.versao if disponivel is not None else None)

    def mostrar_a_versao_nova(self) -> None:
        """O clique no botão amarelo: o cartão da versão nova de novo (o mesmo do aviso do dia), com o que cabe à
        instalação. Com o download andando ou o instalador já baixado, o cartão volta como estava."""
        disponivel = self.versao_disponivel()
        if disponivel is None:
            return
        if not (self.versao_nova.isVisible() or self.instalador_ao_fechar is not None):
            self.versao_nova.mostrar(disponivel, self._versao_local(), self.modo_de_instalacao)
        elif self.instalador_ao_fechar is not None:
            self.versao_nova.esperando_fechar()
        self.versao_nova.show()
        self.versao_nova.raise_()

    def _atualizar_o_aplicativo(self) -> None:
        """O Atualizar agora (só no Windows): baixa e confere o instalador numa tarefa do painel; no fim, fecha a
        janela (que oferece salvar o projeto) e o instalador roda no closeEvent."""
        if self.instalador_ao_fechar is not None:       # já baixado; o fechar tinha sido cancelado
            self._fechar_para_instalar()
            return
        lancamento, local = self.versao_nova.lancamento, self._versao_local()
        if lancamento is None:
            return

        def baixar(progresso, cancelado):
            try:
                return versao_nova.baixar_instalador(lancamento, local, progresso, cancelado)
            except InterruptedError:
                raise Cancelado from None
            except (versao_nova.ErroDeAtualizacao, OSError, ValueError) as erro:
                return erro

        self.versao_nova.baixando(0.0)
        self.tarefas.iniciar(self.tr("Baixar o SH-Analyzer {0}").format(lancamento.versao), baixar, "versao_nova",
                             ao_progredir=lambda _t, fracao: self.versao_nova.baixando(fracao),
                             ao_terminar=self._instalador_baixado)

    def _instalador_baixado(self, tarefa) -> None:
        if not isValid(self):
            return
        if tarefa.estado == "cancelada":
            self.versao_nova.falhou(self.tr("o download foi cancelado"))
            return
        if tarefa.estado != "concluida" or not isinstance(tarefa.resultado, Path):
            motivo = tarefa.erro if tarefa.estado == "falhou" else tarefa.resultado
            self.versao_nova.falhou(str(motivo))
            return
        self.instalador_ao_fechar = tarefa.resultado
        self._fechar_para_instalar()

    def _fechar_para_instalar(self) -> None:
        if not self.close():                            # o usuário cancelou (o projeto não salvo)
            self.versao_nova.esperando_fechar()

    # ------------------------------------------------------------------ arrastar e soltar

    @staticmethod
    def _arquivos_soltos(evento) -> list[Path]:
        dados = evento.mimeData()
        if not dados.hasUrls():
            return []
        return [Path(u.toLocalFile()) for u in dados.urls() if u.isLocalFile()]

    def dragEnterEvent(self, evento: QDragEnterEvent) -> None:
        if self._arquivos_soltos(evento):
            evento.acceptProposedAction()

    def dropEvent(self, evento: QDropEvent) -> None:
        caminhos = self._arquivos_soltos(evento)
        if caminhos:
            evento.acceptProposedAction()
            self._na_analise(self.controle.abrir_arquivos(caminhos))

    def sizeHint(self) -> QSize:
        return QSize(*TAMANHO_INICIAL)
