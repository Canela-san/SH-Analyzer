"""As ações da janela (``self.acoes``, pelo nome): o ponto único de cada comando — o botão, o atalho e a paleta disparam a mesma ``QAction``.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QKeySequence,
    QShortcut,
)

from .. import preferencias
from ..componentes.grade_de_vistas import DISPOSICOES, nome_da_disposicao
from ..tema.icones import IconeDoTema
from .constantes import (
    _dica_com_atalho,
)


class AcoesDaJanela:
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
