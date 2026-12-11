"""As extensões carregadas nesta sessão (EST-07). Desligadas por padrão: só :meth:`ServicoDeExtensoes.carregar`, que a
janela chama com a opção ligada nas configurações, lê os arquivos da pasta. A leitura roda numa tarefa: um módulo que demora
a importar não segura a janela."""

from __future__ import annotations

import shutil
from pathlib import Path

import supraharmonicos.api as api
from PySide6.QtCore import QObject, Signal

from .. import preferencias
from ..dados import extensoes
from .tarefas import GerenciadorDeTarefas, Tarefa

EXEMPLO = Path(__file__).resolve().parents[1] / "recursos" / "extensao_de_exemplo.py"


class ServicoDeExtensoes(QObject):
    """``mudou()``: as análises carregadas são outras (ou foram descarregadas)."""

    mudou = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.carregadas: list[api.ExtensaoCarregada] = []
        self.versao = 0  # sobe a cada carga: um resultado da versão de antes do arquivo não vale mais
        self._tarefa: Tarefa | None = None

    @property
    def carregando(self) -> bool:
        return self._tarefa is not None and self._tarefa.ativa

    def carregar(self, tarefas: GerenciadorDeTarefas, nome: str) -> None:
        """Lê a pasta e os pacotes instalados, noutra thread. ``nome``: o da tarefa, no painel."""
        if self.carregando:
            return
        pasta = preferencias.pasta_das_extensoes()
        self._tarefa = tarefas.iniciar(nome, lambda _p, _c: api.carregar_extensoes(pasta))
        self._tarefa.terminou.connect(self._terminou)

    def _terminou(self, tarefa: Tarefa) -> None:
        self._mudaram(tarefa.resultado or [] if tarefa.estado == "concluida" else [])

    def descarregar(self) -> None:
        """Tira as análises de fora do registro (o código já importado fica na memória até o aplicativo fechar)."""
        api.esquecer_extensoes()
        self._mudaram([])

    def _mudaram(self, carregadas: list[api.ExtensaoCarregada]) -> None:
        self.carregadas = carregadas
        self.versao += 1
        for a in extensoes.das_extensoes():
            extensoes.registrar_a_vista(a.id, a.nome)
        self.mudou.emit()

    def criar_o_exemplo(self) -> Path:
        """Copia a extensão de exemplo para a pasta, sem trocar uma que já está lá. Devolve o caminho dela."""
        pasta = preferencias.pasta_das_extensoes()
        pasta.mkdir(parents=True, exist_ok=True)
        destino = pasta / "fator_de_crista_robusto.py"
        if not destino.exists():
            shutil.copyfile(EXEMPLO, destino)
        return destino


_servico: ServicoDeExtensoes | None = None


def servico() -> ServicoDeExtensoes:
    global _servico
    if _servico is None:
        _servico = ServicoDeExtensoes()
    return _servico
