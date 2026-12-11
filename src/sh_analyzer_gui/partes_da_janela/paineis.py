"""Os painéis da Análise: os docks, os alfinetes, recolher e os trilhos, o Projeto, o Inspetor e o painel de baixo (que abre sozinho com o que mostrar, VIS-05).

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ..ajuda import botao_de_ajuda
from ..areas.analise.arvore import PainelDoProjeto
from ..areas.analise.inspetor import Inspetor
from ..areas.analise.lista_de_anotacoes import ListaDeAnotacoes
from ..areas.analise.medidas import TabelaDeMedidas
from ..componentes import ordem_do_tab
from ..componentes.avisos import ListaDeAvisos
from ..componentes.painel import PainelComAbas, PainelQueDesliza, TituloDoPainel, TrilhoDoPainel, botao_de_icone
from ..componentes.painel_solto import EstadoDoPainel, PainelFixavel
from ..componentes.tarefas import PainelDeTarefas
from ..configuracao import gravar, ler_texto
from ..tema.icones import IconeDoTema
from ..tema.movimento import sem_animacao
from .constantes import (
    ABA_AVISOS,
    ABA_TAREFAS,
    ALTURA_DO_PAINEL_INFERIOR,
    CHAVE_DO_PAINEL_DE_BAIXO,
    LARGURA_DO_CADERNO,
    LARGURA_DO_INSPETOR,
    LARGURA_DO_PROJETO,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class PaineisDaJanela:
    def focusNextPrevChild(self: JanelaPrincipal, proximo: bool) -> bool:
        """O Tab na ordem em que a janela se lê: a barra de cima, o projeto, as abas e as vistas (ou a outra área, inteira), o
        painel de baixo, o inspetor, o caderno e a barra de status (``componentes/ordem_do_tab.py``)."""
        return ordem_do_tab.andar(self, self._regioes_do_tab(), proximo)

    def _regioes_do_tab(self: JanelaPrincipal) -> list[QWidget | None]:
        projeto, inspetor = self.dock_projeto, self.dock_inspetor
        return [
            self.barra,
            projeto.titleBarWidget(),
            projeto,
            self.vistas.linha_de_cima,
            None,  # a vista, ou a página da outra área
            self.dock_inferior,
            inspetor.titleBarWidget(),
            inspetor,
            getattr(self, "dock_caderno", None),
            self.statusBar(),
        ]

    def _criar_alfinetes(self: JanelaPrincipal) -> None:
        """O alfinete de cada painel da Análise (componentes/painel_solto.py): fixo ao lado das vistas (o padrão) ou
        solto por cima delas. O do Caderno nasce depois da área central da janela (:meth:`_criar_alfinete_do_caderno`).
        As ações de fixar e soltar vão para a paleta."""
        self.paineis: dict[str, PainelFixavel] = {
            "projeto": PainelFixavel(
                self.dock_projeto,
                self.estudio,
                "esquerda",
                lados=("esquerda", "direita"),
                tamanho_fixo=lambda: LARGURA_DO_PROJETO,
                titulo=self.dock_projeto.titulo,
            ),
            "inspetor": PainelFixavel(
                self.dock_inspetor,
                self.estudio,
                "direita",
                lados=("direita", "esquerda"),
                tamanho_fixo=lambda: LARGURA_DO_INSPETOR,
                titulo=self.dock_inspetor.titulo,
            ),
            "inferior": PainelFixavel(
                self.dock_inferior, self.estudio, "baixo", tamanho_fixo=lambda: ALTURA_DO_PAINEL_INFERIOR
            ),
        }
        for nome, painel in self.paineis.items():
            self.acoes[f"fixar_{nome}"] = painel.acao_fixar
            self._acoes_da_analise.add(f"fixar_{nome}")

    def _criar_alfinete_do_caderno(self: JanelaPrincipal) -> None:
        """O Caderno nasce solto, por cima, à direita: a nota rápida não empurra o gráfico (quem quiser, fixa)."""
        caderno = self.paineis["caderno"] = PainelFixavel(
            self.dock_caderno,
            self,
            "direita",
            lados=("direita", "esquerda"),
            padrao=EstadoDoPainel("por_cima", "direita", LARGURA_DO_CADERNO),
            tamanho_fixo=lambda: LARGURA_DO_CADERNO,
            titulo=self.dock_caderno.titulo,
        )
        self.dock_caderno.titulo.adicionar_botao(caderno.acao_fixar)
        fechar = QAction(self.tr("Fechar o caderno"), self.dock_caderno)
        fechar.setObjectName("fechar_caderno")
        fechar.setToolTip(
            self.tr("Fechar o caderno ({})").format(
                self.acoes["caderno"].shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            )
        )
        fechar.triggered.connect(self.dock_caderno.hide)
        IconeDoTema(fechar, "x")
        self.dock_caderno.titulo.adicionar_botao(fechar)
        self.acoes["fixar_caderno"] = caderno.acao_fixar

    def _criar_recolher_e_trilhos(self: JanelaPrincipal) -> None:
        """Recolher e abrir os painéis (componentes/painel.py): a seta de cada um e o trilho que ele deixa na borda da
        área central quando recolhido. Tudo passa pela ação de mostrar ou recolher do painel (Ctrl+B, Ctrl+I, Ctrl+J),
        e o trilho aparece e some com ela (também quando o layout salvo é restaurado)."""
        self.trilhos: dict[str, TrilhoDoPainel] = {}
        for dock, lado, recolhe, abre in (
            (self.dock_projeto, "esquerda", "esquerda", "direita"),
            (self.dock_inspetor, "direita", "direita", "esquerda"),
        ):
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
            trilho.adicionar_aba_vertical(
                dock.windowTitle(),
                abre,
                dock.show,
                self.tr("Abrir o painel: {} ({})").format(dock.windowTitle(), atalho),
            )
            self.trilhos[lado] = trilho
        painel, dock = self.painel_inferior, self.dock_inferior
        atalho = dock.toggleViewAction().shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        recolher = QAction(self.tr("Recolher o painel de baixo"), painel)
        recolher.setObjectName("recolher_inferior")
        recolher.setToolTip(self.tr("Recolher o painel de baixo ({})").format(atalho))
        recolher.triggered.connect(self._painel_de_baixo_escolhido)
        recolher.triggered.connect(dock.hide)
        dock.toggleViewAction().triggered.connect(self._painel_de_baixo_escolhido)  # o Ctrl+J
        canto = QWidget()
        linha_do_canto = QHBoxLayout(canto)
        linha_do_canto.setContentsMargins(0, 0, 0, 0)
        linha_do_canto.setSpacing(0)
        linha_do_canto.addWidget(
            botao_de_ajuda(
                "medidas",
                qual=lambda: ("medidas", "janela", "janela", "anotacoes", "console")[
                    min(max(painel.currentIndex(), 0), 4)
                ],
            )
        )
        alfinete = self.paineis["inferior"]
        botao_do_alfinete = botao_de_icone(alfinete.acao_fixar)
        botao_do_alfinete.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        botao_do_alfinete.customContextMenuRequested.connect(
            lambda pos: alfinete.menu.popup(botao_do_alfinete.mapToGlobal(pos))
        )
        linha_do_canto.addWidget(botao_do_alfinete)
        linha_do_canto.addWidget(botao_de_icone(recolher, "baixo"))
        painel.setCornerWidget(canto, Qt.Corner.TopRightCorner)
        trilho = TrilhoDoPainel("baixo")
        for i in range(painel.count()):
            trilho.adicionar_aba(
                painel.tabText(i),
                lambda _=False, i=i: self._escolher_o_painel_de_baixo(i),
                self.tr("Abrir o painel de baixo em {}").format(painel.tabText(i)),
            )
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
        for dock, lado in (
            (self.dock_projeto, "esquerda"),
            (self.dock_inspetor, "direita"),
            (self.dock_inferior, "baixo"),
        ):
            alternar = dock.toggleViewAction()
            self.trilhos[lado].setVisible(not alternar.isChecked())
            alternar.toggled.connect(lambda aberto, t=self.trilhos[lado]: t.setVisible(not aberto))

    def abrir_painel_de_baixo(self: JanelaPrincipal, indice: int) -> None:
        """Abre o painel de baixo na página ``indice`` (a aba do trilho)."""
        self.dock_inferior.show()
        self.painel_inferior.setCurrentIndex(indice)

    # VIS-05: sem medida nem tarefa, o painel de baixo começa recolhido (só as abas, no trilho) e abre sozinho na
    # primeira; depois que o usuário o abre ou recolhe, a escolha é dele e fica gravada.

    def _painel_de_baixo_automatico(self: JanelaPrincipal) -> bool:
        return ler_texto(CHAVE_DO_PAINEL_DE_BAIXO, "automatico") == "automatico"

    def _escolher_o_painel_de_baixo(self: JanelaPrincipal, indice: int) -> None:
        self._painel_de_baixo_escolhido()
        self.abrir_painel_de_baixo(indice)

    def _painel_de_baixo_escolhido(self: JanelaPrincipal, *_a) -> None:
        gravar(CHAVE_DO_PAINEL_DE_BAIXO, "do_usuario")

    def _recolher_o_painel_de_baixo_vazio(self: JanelaPrincipal) -> None:
        sem_nada = not self.tabela_de_medidas.medidas and not self.tarefas.visiveis
        if self._painel_de_baixo_automatico() and sem_nada:
            with PainelQueDesliza.parados():  # ao abrir a janela ou voltar ao leiaute padrão: já sem ele
                self.dock_inferior.hide()

    def _abrir_o_painel_de_baixo_sozinho(self: JanelaPrincipal, n: int) -> None:
        def abrir() -> None:
            if (
                isValid(self.dock_inferior)
                and self._painel_de_baixo_automatico()
                and self.dock_inferior.isHidden()
                and not self.paineis["inferior"].solto
            ):
                self.dock_inferior.show()

        if n > 0 and sem_animacao():
            abrir()
        elif n > 0:  # depois do quadro de quem o abriu: a captura aparece antes, e o painel desliza em seguida
            QTimer.singleShot(0, abrir)

    def _criar_projeto(self: JanelaPrincipal) -> QWidget:
        self.painel_projeto = PainelDoProjeto(self.acoes["abrir"])
        self.filtro_do_projeto = self.painel_projeto.filtro
        return self.painel_projeto

    def _criar_inspetor(self: JanelaPrincipal) -> QWidget:
        self.inspetor = Inspetor()
        self.inspetor.da_vista.ajudaPedida.connect(lambda: self.abrir_ajuda())
        self.inspetor.do_traco.processamento.dialogos_de = lambda: self.controle.dialogos
        return self.inspetor

    def _criar_painel_inferior(self: JanelaPrincipal) -> PainelComAbas:
        painel = PainelComAbas("painel_inferior")
        self.tabela_de_medidas = TabelaDeMedidas()
        self.tabela_de_medidas.medidasMostradas.connect(self._abrir_o_painel_de_baixo_sozinho)
        painel.addTab(self.tabela_de_medidas, self.tr("Medidas"))
        tarefas = PainelDeTarefas(self.tarefas, self.memoria)
        self.lista_de_tarefas = tarefas.lista
        painel.addTab(tarefas, self.tr("Tarefas"))
        self.lista_de_tarefas.contagemMudou.connect(self._contagem_de_tarefas)
        self.avisos = ListaDeAvisos()
        painel.addTab(self.avisos, self.tr("Avisos"))
        self.avisos.contagemMudou.connect(self._contagem_de_avisos)
        self.lista_de_anotacoes = ListaDeAnotacoes()
        painel.addTab(self.lista_de_anotacoes, self.tr("Anotações"))
        painel.addTab(self._criar_pagina_do_console(), self.tr("Console"))
        self.vistas.currentChanged.connect(lambda _i: self.lista_de_anotacoes.mostrar(self.vistas.currentWidget()))
        return painel

    def _contagem_de_tarefas(self: JanelaPrincipal, n: int) -> None:
        self._abrir_o_painel_de_baixo_sozinho(n)
        if isValid(self.painel_inferior):
            self.painel_inferior.definir_contagem(ABA_TAREFAS, n, "acento")
            ativas = self.tarefas.visiveis
            self.status_tarefa.setText(
                ativas[0].nome + (f" (+{len(ativas) - 1})" if len(ativas) > 1 else "") if ativas else ""
            )

    def _contagem_de_avisos(self: JanelaPrincipal, n: int, nivel: str) -> None:
        if isValid(self.painel_inferior):
            self.painel_inferior.definir_contagem(ABA_AVISOS, n, {"info": "acento"}.get(nivel, nivel))

    def _criar_dock(
        self: JanelaPrincipal,
        nome: str,
        titulo: str,
        corpo: QWidget,
        area: Qt.DockWidgetArea,
        nome_da_acao: str,
        *,
        com_titulo: bool = True,
    ) -> PainelQueDesliza:
        """Um painel fixo no seu lado: não flutua nem muda de lugar (o layout fica previsível), mas recolhe e muda
        de tamanho. A ação de recolher entra em ``self.acoes``."""
        dock = PainelQueDesliza(titulo, self.estudio)
        dock.setObjectName(nome)  # o saveState identifica os docks pelo nome
        # Só "fechável" (a ação de recolher fica desabilitada sem isso); o botão de fechar não aparece, porque o
        # título é nosso.
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        dock.setAllowedAreas(area)
        if com_titulo:
            dock.titulo = TituloDoPainel(titulo)
            dock.setTitleBarWidget(dock.titulo)
        else:
            dock.setTitleBarWidget(QWidget())  # sem barra de título: as abas são o topo
        dock.setWidget(corpo)
        self.estudio.addDockWidget(area, dock)
        atalhos = {"painel_projeto": "Ctrl+B", "painel_inspetor": "Ctrl+I", "painel_inferior": "Ctrl+J"}
        acao = self._acao(
            nome_da_acao,
            self.tr("Mostrar ou recolher o painel: {}").format(titulo),
            atalho=atalhos[nome_da_acao],
            acao=dock.toggleViewAction(),
            da_analise=True,
        )
        acao.setText(self.tr("Mostrar ou recolher o painel: {}").format(titulo))
        return dock
