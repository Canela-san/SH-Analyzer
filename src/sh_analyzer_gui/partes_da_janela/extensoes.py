"""As extensões na janela (EST-07): a carga na partida (só com a opção ligada), o menu "Extensões" das análises e as ações
da paleta.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from shiboken6 import isValid

from .. import preferencias
from ..dados.captura import Aviso
from ..dados.extensoes import das_extensoes
from ..servicos.extensoes import servico

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class ExtensoesDaJanela:
    def acompanhar_as_extensoes(self: JanelaPrincipal) -> None:
        """Na partida: liga o menu ao serviço e, com a opção ligada, carrega as extensões depois da primeira pintura."""
        servico().mudou.connect(self._extensoes_mudaram)
        if das_extensoes():  # já carregadas por outra janela desta sessão
            self._extensoes_mudaram()
        elif preferencias.extensoes_ligadas():
            QTimer.singleShot(0, lambda: isValid(self) and self.carregar_extensoes())

    def carregar_extensoes(self: JanelaPrincipal) -> None:
        servico().carregar(self.tarefas, self.tr("Carregar as extensões"))

    def ligar_extensoes(self: JanelaPrincipal, ligar: bool) -> bool:
        """Liga (perguntando antes) ou desliga as extensões. Devolve como ficou."""
        if ligar and not preferencias.extensoes_ligadas():
            resposta = self.controle.dialogos.perguntar(
                self.tr("Ligar as extensões"),
                self.tr(
                    "Uma extensão é um programa: ela roda com as suas permissões e pode ler, mudar e apagar os seus "
                    "arquivos, ou usar a rede. O SH-Analyzer não confere o que ela faz.\n\nLigue só se você escreveu as "
                    "extensões da pasta, ou se confia em quem as escreveu."
                ),
                {"ligar": self.tr("Ligar as extensões")},
                "",
            )
            ligar = resposta == "ligar"
        preferencias.mudar_extensoes_ligadas(ligar)
        if ligar:
            self.carregar_extensoes()
        else:
            servico().descarregar()
        return ligar

    def _extensoes_mudaram(self: JanelaPrincipal) -> None:
        if not isValid(self):
            return
        for nome in [n for n in self.acoes if n.startswith("extensao_")]:
            acao = self.acoes.pop(nome)
            self._acoes_da_analise.discard(nome)
            self.estudio.removeAction(acao)
            acao.deleteLater()
        self.menu_das_extensoes.clear()
        for a in das_extensoes():
            acao = self._acao(
                f"extensao_{a.id}",
                a.nome,
                icone="pacote",
                dica=self.tr("{} (da extensão {})").format(a.nome, Path(a.origem).name),
                da_analise=True,
            )
            acao.triggered.connect(partial(self._abrir_a_extensao, a.id))
            self.menu_das_extensoes.addAction(acao)
        self.menu_das_extensoes.menuAction().setVisible(bool(das_extensoes()))
        self.avisos.remover_origem("extensoes")
        self.avisos.adicionar(
            [
                Aviso("aviso", self.tr("a extensão {} não carregou: {}").format(e.nome, e.erro))
                for e in servico().carregadas
                if e.erro
            ],
            "extensoes",
        )

    def _abrir_a_extensao(self: JanelaPrincipal, tipo: str, *_a) -> None:
        self.area.abrir_analise(tipo)
