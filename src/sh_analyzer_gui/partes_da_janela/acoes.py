"""As ações da janela (``self.acoes``, pelo nome): o ponto único de cada comando — o botão, o atalho e a paleta disparam a mesma ``QAction``.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QKeySequence,
    QShortcut,
)

from .. import idioma, preferencias
from ..componentes.grade_de_vistas import DISPOSICOES, nome_da_disposicao
from ..dados import tipos_de_vista
from ..dados.demonstracoes import TITULOS as DEMONSTRACOES
from ..tema.icones import IconeDoTema
from .constantes import (
    _dica_com_atalho,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class AcoesDaJanela:
    # ------------------------------------------------------------------ ações

    def _acao(
        self: JanelaPrincipal,
        nome: str,
        texto: str,
        *,
        atalho: QKeySequence | QKeySequence.StandardKey | str | None = None,
        icone: str | None = None,
        dica: str | None = None,
        acao: QAction | None = None,
        da_analise: bool = False,
    ) -> QAction:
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
        a.setProperty("dica_sem_atalho", rotulo)  # os atalhos editáveis refazem a dica com o atalho novo
        if not a.shortcut().isEmpty():
            rotulo += f" ({a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)})"
        a.setToolTip(rotulo)
        (self.estudio if da_analise else self).addAction(a)
        if da_analise:
            self._acoes_da_analise.add(nome)
        self.acoes[nome] = a
        return a

    def _criar_acoes(self: JanelaPrincipal) -> None:
        self._acoes_da_analise: set[str] = set()
        self._acao(
            "desfazer",
            self.tr("Desfazer"),
            atalho=QKeySequence.StandardKey.Undo,
            icone="desfazer",
            acao=self.grupo_desfazer.createUndoAction(self, self.tr("Desfazer")),
        )
        self._acao(
            "refazer",
            self.tr("Refazer"),
            atalho=QKeySequence.StandardKey.Redo,
            icone="refazer",
            acao=self.grupo_desfazer.createRedoAction(self, self.tr("Refazer")),
        )
        # A dica do desfazer diz o que vai ser desfeito ("Desfazer Remover o traço (Ctrl+Z)").
        for nome in ("desfazer", "refazer"):
            self.acoes[nome].changed.connect(partial(_dica_com_atalho, self.acoes[nome]))
        self._acao(
            "historico",
            self.tr("Histórico do desfazer"),
            atalho="Ctrl+Alt+Z",
            dica=self.tr("Os passos do projeto: voltar ou refazer vários de uma vez"),
        ).triggered.connect(self.mostrar_o_historico)
        # Só com algum passo na pilha (como o desfazer e o refazer).
        self.acoes["historico"].setEnabled(False)
        for sinal in (self.grupo_desfazer.indexChanged, self.grupo_desfazer.activeStackChanged):
            sinal.connect(
                lambda *_: self.acoes["historico"].setEnabled(
                    self.grupo_desfazer.activeStack() is not None and self.grupo_desfazer.activeStack().count() > 0
                )
            )
        self._acao("paleta", self.tr("Paleta de comandos"), atalho="Ctrl+K").triggered.connect(self.abrir_paleta)
        self._acao(
            "novidades", self.tr("O que há de novo"), dica=self.tr("As novidades desta versão")
        ).triggered.connect(self.mostrar_as_novidades)
        self._acao(
            "atalhos", self.tr("Atalhos do teclado e do mouse"), atalho="Ctrl+/", icone="livro"
        ).triggered.connect(self.mostrar_atalhos)
        self._acao(
            "ajuda",
            self.tr("Guia do SH-Analyzer"),
            atalho="F1",
            icone="livro",
            dica=self.tr(
                "O guia: o que cada painel e cada vista faz, e como ler os números (a seção da vista à frente)"
            ),
        ).triggered.connect(self.abrir_ajuda)
        self._acao(
            "redesenhar_graficos",
            self.tr("Redesenhar os gráficos"),
            atalho="Ctrl+Shift+F5",
            dica=self.tr("Refaz e repinta inteiros todos os gráficos abertos (se um traço sumiu ou ficou estranho)"),
        ).triggered.connect(self.redesenhar_graficos)
        self._acao(
            "estado_dos_graficos",
            self.tr("Registrar o estado dos gráficos"),
            atalho="Ctrl+Alt+Shift+G",
            dica=self.tr(
                "Grava num arquivo, na pasta do log, o estado de cada gráfico aberto: use antes de "
                "fechar uma vista que está desenhando errado, e mande o arquivo"
            ),
        ).triggered.connect(self.registrar_estado_dos_graficos)
        quadros = self._acao(
            "tempo_dos_quadros",
            self.tr("Mostrar o tempo dos quadros"),
            atalho="Ctrl+Alt+Shift+Q",
            dica=self.tr("Quanto cada quadro dos gráficos demora ao arrastar e ao dar zoom (abaixo de 16 ms é fluido)"),
        )
        quadros.setCheckable(True)
        quadros.toggled.connect(self.mostrar_tempo_dos_quadros)
        self._acao(
            "relatar_problema",
            self.tr("Relatar um problema…"),
            icone="alerta",
            dica=self.tr(
                "Junta num .zip o registro do aplicativo, o estado dos gráficos e as versões, para "
                "mandar a quem cuida do programa (as capturas e os projetos ficam de fora)"
            ),
        ).triggered.connect(lambda: self.relatar_problema())
        self._acao(
            "primeiros_passos",
            self.tr("Primeiros passos"),
            dica=self.tr("Do nada à primeira medida, com uma captura de exemplo"),
        ).triggered.connect(lambda: self.primeiros_passos.mostrar())
        self._acao(
            "tour",
            self.tr("Tour guiado"),
            dica=self.tr("Cinco marcas sobre a interface: abrir, plotar, o espectro, os cursores e exportar"),
        ).triggered.connect(lambda: self.iniciar_tour())
        self._acao("alternar_tema", self.tr("Alternar o tema claro e escuro"), icone="sol").triggered.connect(
            preferencias.alternar_tema
        )
        self._acao("configuracoes", self.tr("Configurações…"), atalho="Ctrl+,", icone="ajustes").triggered.connect(
            lambda: self.abrir_configuracoes()
        )
        self._acao(
            "sobre",
            self.tr("Sobre o SH-Analyzer"),
            icone="info",
            dica=self.tr("A versão, os créditos, o repositório e a licença"),
        ).triggered.connect(lambda: self.abrir_configuracoes("sobre"))
        self._acao(
            "layout_padrao",
            self.tr("Voltar ao layout padrão"),
            icone="disposicao",
            dica=self.tr(
                "Os painéis abertos, nos tamanhos de partida, todos fixos ao lado (menos o Caderno, que fica por cima)"
            ),
        ).triggered.connect(lambda: self.layout_padrao(com_os_modos=True))
        self._acao(
            "salvar_disposicao",
            self.tr("Salvar a disposição da janela…"),
            icone="disposicao",
            dica=self.tr("Guarda com um nome os painéis abertos, os tamanhos, os soltos e a grade das vistas"),
        ).triggered.connect(lambda: self.salvar_disposicao())
        self._acao(
            "aumentar_escala",
            self.tr("Aumentar a interface"),
            atalho="Ctrl+=",
            dica=self.tr("A interface maior (até 150 %), ao reabrir"),
        ).triggered.connect(lambda: self.mudar_a_escala(+1))
        self.acoes["aumentar_escala"].setShortcuts([QKeySequence("Ctrl+="), QKeySequence("Ctrl++")])
        self._acao(
            "diminuir_escala",
            self.tr("Diminuir a interface"),
            atalho="Ctrl+-",
            dica=self.tr("A interface menor (até 90 %), ao reabrir"),
        ).triggered.connect(lambda: self.mudar_a_escala(-1))
        self._acao(
            "vista_em_janela",
            self.tr("Abrir a vista numa janela própria"),
            da_analise=True,
            dica=self.tr(
                "A vista à frente numa janela à parte (para o segundo monitor); fechar a janela a "
                "traz de volta. Arrastar a aba para fora da barra faz o mesmo."
            ),
        ).triggered.connect(lambda: self.area.abrir_em_janela(self.area.vista_ativa()))
        self._acao(
            "restaurar_de_fabrica",
            self.tr("Restaurar as configurações de fábrica…"),
            icone="desfazer",
            dica=self.tr("Todas as opções voltam ao padrão (Configurações → Redefinir)"),
        ).triggered.connect(lambda: self.abrir_configuracoes("redefinir"))
        self._acao(
            "apagar_os_dados",
            self.tr("Apagar os dados do aplicativo neste computador…"),
            icone="lixeira",
            dica=self.tr("Para desinstalar sem deixar restos, ou reinstalar do zero (Configurações → Redefinir)"),
        ).triggered.connect(lambda: self.abrir_configuracoes("redefinir"))
        self._acao(
            "reabrir",
            self.tr("Reabrir o aplicativo"),
            dica=self.tr("Fecha (perguntando pelo projeto não salvo) e abre de novo: a escala da interface muda assim"),
        ).triggered.connect(self.reabrir)
        foco = self._acao(
            "modo_foco",
            self.tr("Modo foco"),
            atalho="F11",
            icone="expandir",
            dica=self.tr(
                "Só o gráfico na tela: esconde a barra de cima, os painéis e a barra de status (F11 ou Esc volta)"
            ),
        )
        foco.setCheckable(True)
        foco.triggered.connect(lambda ligar: self.alternar_modo_foco(ligar))
        self.em_foco = False
        self._sair_do_foco = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._sair_do_foco.setEnabled(False)
        self._sair_do_foco.activated.connect(lambda: self.alternar_modo_foco(False))
        controle = self.controle
        self._acao(
            "abrir", self.tr("Abrir captura…"), atalho=QKeySequence.StandardKey.Open, icone="pasta"
        ).triggered.connect(lambda: self._na_analise(controle.abrir_arquivos()))
        self._acao(
            "importar",
            self.tr("Importar dados de fora…"),
            atalho="Ctrl+Shift+I",
            icone="baixar",
            dica=self.tr("Um registro de osciloscópio, um CSV qualquer, um WAV ou um COMTRADE como captura do projeto"),
        ).triggered.connect(lambda: self.importar_dados())
        self._acao(
            "gerar_sinal",
            self.tr("Gerar um sinal…"),
            icone="pulso",
            dica=self.tr(
                "Uma rede com harmônicos, tons, ruído e eventos de valor conhecido, para conferir um método ou ensinar"
            ),
        ).triggered.connect(lambda: self.gerar_sinal())
        for demo_id, titulo in DEMONSTRACOES.items():  # CIE-08: na paleta de comandos, e no guia pelo botão de cada uma
            self._acao(
                f"demonstracao_{demo_id}",
                self.tr("Demonstração: {}").format(idioma.t(titulo)),
                icone="pulso",
                dica=self.tr("Abre os sinais da lição, com as vistas arrumadas; o guia explica o que olhar"),
            ).triggered.connect(lambda _marcada=False, demo_id=demo_id: self.abrir_demonstracao(demo_id))
        self._acao(
            "novo_projeto", self.tr("Novo projeto"), atalho=QKeySequence.StandardKey.New, icone="arquivo"
        ).triggered.connect(controle.novo)
        self._acao("abrir_projeto", self.tr("Abrir projeto…"), atalho="Ctrl+Shift+O", icone="pasta").triggered.connect(
            lambda: self._na_analise(controle.abrir())
        )
        self._acao(
            "salvar", self.tr("Salvar o projeto"), atalho=QKeySequence.StandardKey.Save, icone="baixar"
        ).triggered.connect(controle.salvar)
        self._acao("salvar_como", self.tr("Salvar o projeto como…"), atalho="Ctrl+Shift+S").triggered.connect(
            lambda: controle.salvar_como()
        )
        self._acao("nova_vista", self.tr("Nova vista"), icone="mais", da_analise=True).triggered.connect(
            lambda: self.area.nova_vista()
        )
        self._acao(
            "figura_da_vista",
            self.tr("Fazer uma figura com a vista"),
            icone="imagem",
            dica=self.tr("Fazer uma figura com a vista (a área Figuras)"),
            da_analise=True,
        ).triggered.connect(self.figura_da_vista_ativa)
        self._acao(
            "exportar_dados",
            self.tr("Exportar os dados da vista…"),
            icone="baixar",
            dica=self.tr("Exportar os dados da vista (CSV, HDF5, MAT, NPZ, WAV, COMTRADE ou uma captura derivada)"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.exportar_dados())
        self._acao(
            "recortar",
            self.tr("Editar os dados (recortar um trecho)"),
            icone="recortar",
            dica=self.tr("Selecionar um trecho no gráfico do tempo e ficar só com ele. O original não muda"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.editar_os_dados())
        self._acao(
            "corrigir_dados",
            self.tr("Corrigir os dados da captura…"),
            icone="caneta",
            dica=self.tr("O título, a descrição, a grandeza, a sonda e o ganho, numa cópia. O original não muda"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.corrigir_os_dados())
        self._acao(
            "publicar",
            self.tr("Preparar para publicar…"),
            icone="pacote",
            dica=self.tr(
                "Uma pasta com os dados em HDF5, o projeto, a citação e os metadados (DataCite e RO-Crate), para um "
                "repositório como o Zenodo"
            ),
        ).triggered.connect(lambda: self.preparar_para_publicar())
        self._acao(
            "relatorio",
            self.tr("Relatório da captura…"),
            atalho="Ctrl+Shift+R",
            icone="pagina",
            dica=self.tr(
                "Um relatório (HTML ou PDF) dos traços da vista de tempo: o cabeçalho, a integridade, "
                "os índices de qualidade, as bandas, os eventos e as figuras"
            ),
            da_analise=True,
        ).triggered.connect(lambda: self.area.gerar_relatorio())
        self._acao(
            "lote",
            self.tr("Análise em lote…"),
            icone="camadas",
            dica=self.tr("Os mesmos índices em cada captura de uma pasta: a tabela, a tendência no tempo e o CSV"),
        ).triggered.connect(lambda: self.analise_em_lote())
        self._acao(
            "gravar_script",
            self.tr("Gravar as análises como um script Python…"),
            icone="arquivo",
            dica=self.tr(
                "Um arquivo .py que abre as mesmas capturas e refaz as análises das vistas, com os mesmos números, fora "
                "do aplicativo"
            ),
        ).triggered.connect(lambda: self.gravar_script())
        self._acao(
            "console",
            self.tr("Console Python"),
            atalho="Ctrl+Shift+K",
            icone="terminal",
            dica=self.tr("Escrever Python com o projeto e a vista à frente: no painel de baixo da Análise"),
        ).triggered.connect(lambda: self.abrir_console())
        self._acao(
            "fechar_vista", self.tr("Fechar a vista"), atalho="Ctrl+W", icone="x", da_analise=True
        ).triggered.connect(lambda: self.area.fechar_vista_ativa())
        for tipo in tipos_de_vista.tipos():  # as análises que abrem da vista de tempo (o registro)
            if tipo.acao:
                self._acao(
                    tipo.id,
                    self.tr(tipo.acao),
                    atalho=tipo.atalho or None,
                    icone=tipo.icone,
                    dica=self.tr(tipo.dica) if tipo.dica else None,
                    da_analise=True,
                ).triggered.connect(lambda _=False, t=tipo.id: self.area.abrir_analise(t))
        self._acao(
            "aliasing",
            self.tr("Assistente de aliasing…"),
            icone="espectro",
            dica=self.tr("Separa os picos reais das imagens com duas a quatro capturas em taxas diferentes (ES-06)"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.abrir_aliasing())
        self._acao(
            "perfis_de_sonda",
            self.tr("Abrir os perfis de sonda"),
            icone="sonda",
            dica=self.tr("Os perfis de sonda: o Bode de cada um e qual perfil cada canal usa (ES-07)"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.abrir_perfis())
        self._acao(
            "alinhar",
            self.tr("Alinhar o traço selecionado a outro…"),
            icone="relogio",
            dica=self.tr("O deslocamento no tempo que alinha o traço a outro da vista (TR-07)"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.alinhar())
        self._acao(
            "medir_tons",
            self.tr("Medir os tons…"),
            icone="espectro",
            dica=self.tr("A frequência, o RMS e a fase exatos dos tons da faixa à vista no espectro (CIE-04)"),
            da_analise=True,
        ).triggered.connect(lambda: self.area.medir_tons())
        # A grade das vistas (AN-09): as disposições, uma de cada vez, e os eixos ligados entre as células.
        self.grupo_das_disposicoes = QActionGroup(self)
        for d in DISPOSICOES:
            a = self._acao(
                f"disposicao_{d}",
                self.tr("Vistas: {}").format(nome_da_disposicao(d).lower()),
                icone="disposicao",
                da_analise=True,
            )
            a.setCheckable(True)
            a.setChecked(d == "uma")
            self.grupo_das_disposicoes.addAction(a)
            a.triggered.connect(lambda _=False, d=d: self.area.definir_disposicao(d))
        a = self._acao(
            "ligar_eixos",
            self.tr("Ligar os eixos das vistas da grade"),
            icone="link",
            dica=self.tr("As vistas de tempo da grade andam juntas no tempo, e as de espectro na frequência"),
            da_analise=True,
        )
        a.setCheckable(True)
        a.setChecked(True)
        a.toggled.connect(lambda ligar: self.area.ligar_os_eixos(ligar))
        for nome, texto, atalho, icone, dica in (
            (
                "ima",
                self.tr("Ímã"),
                "F3",
                "ima",
                self.tr("Prende os cursores e os desenhos nos zeros e nos picos da onda e nos pontos dos desenhos"),
            ),
            (
                "angulo",
                self.tr("Passos de ângulo"),
                "F10",
                "angulo",
                self.tr("As linhas, as setas e o giro das formas param nos múltiplos do passo"),
            ),
        ):
            a = self._acao(nome, texto, atalho=atalho, icone=icone, dica=dica, da_analise=True)
            a.setCheckable(True)
        a = self._acao(
            "remover_selecionados",
            self.tr("Remover os traços selecionados"),
            atalho=QKeySequence.StandardKey.Delete,
            da_analise=True,
        )
        a.triggered.connect(lambda: self.area.remover_selecionados())
