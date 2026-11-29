"""Os atalhos do teclado editáveis (docs/gui-melhorias.md, seção 2): cada ação da janela com o atalho que o usuário
escolheu, guardado nas preferências (``atalhos/<nome da ação>``), e o padrão de volta a um clique.

**O conflito:** um atalho que já é de outra ação não entra calado. :meth:`GerenteDeAtalhos.conflito` diz de quem ele
é, e quem pede escolhe entre desistir e trocar (a outra fica sem atalho).
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QKeySequence

from ..configuracao import configuracoes, gravar, ler_texto

PREFIXO = "atalhos/"
SEM_ATALHO = "-"          # o guardado quando o usuário tira o atalho (vazio seria "o padrão")


def _apagar(chave: str) -> None:
    c = configuracoes()
    c.remove(chave)
    c.sync()


def _texto(sequencia: QKeySequence) -> str:
    return sequencia.toString(QKeySequence.SequenceFormat.PortableText)


class GerenteDeAtalhos(QObject):
    """Os atalhos das ``acoes`` (pelo nome): os padrões (os de quando foram criadas) e os do usuário."""

    mudou = Signal(str)       # o nome da ação

    def __init__(self, acoes: dict[str, QAction], parent: QObject | None = None):
        super().__init__(parent)
        self.acoes = acoes
        self.padroes = {nome: list(a.shortcuts()) for nome, a in acoes.items()}

    def aplicar_salvos(self) -> None:
        for nome in self.acoes:
            salvo = ler_texto(PREFIXO + nome, "")
            if salvo:
                self._por(nome, [] if salvo == SEM_ATALHO else [QKeySequence(salvo)])

    def atalho(self, nome: str) -> QKeySequence:
        return self.acoes[nome].shortcut()

    def proprio(self, nome: str) -> bool:
        """Se o usuário mudou o atalho desta ação."""
        return bool(ler_texto(PREFIXO + nome, ""))

    def conflito(self, nome: str, sequencia: QKeySequence) -> str | None:
        """A outra ação que já usa ``sequencia`` (``None``: nenhuma)."""
        if sequencia.isEmpty():
            return None
        alvo = _texto(sequencia)
        for outro, acao in self.acoes.items():
            if outro != nome and any(_texto(s) == alvo for s in acao.shortcuts()):
                return outro
        return None

    def definir(self, nome: str, sequencia: QKeySequence | None, *, trocar: bool = False) -> str | None:
        """Põe ``sequencia`` em ``nome`` (``None``: o padrão; vazia: sem atalho). Com conflito, não muda nada e
        devolve a outra ação, a menos que ``trocar``: então a outra fica sem atalho."""
        nova = list(self.padroes[nome]) if sequencia is None else ([] if sequencia.isEmpty() else [sequencia])
        for s in nova:
            outro = self.conflito(nome, s)
            if outro is not None:
                if not trocar:
                    return outro
                self._guardar(outro, [])
        self._guardar(nome, nova, padrao=sequencia is None)
        return None

    def voltar_todos(self) -> None:
        for nome in self.acoes:
            if self.proprio(nome):
                _apagar(PREFIXO + nome)
                self._por(nome, list(self.padroes[nome]))

    def _guardar(self, nome: str, sequencias: list[QKeySequence], padrao: bool = False) -> None:
        if padrao:
            _apagar(PREFIXO + nome)
        else:
            gravar(PREFIXO + nome, _texto(sequencias[0]) if sequencias else SEM_ATALHO)
        self._por(nome, sequencias)

    def _por(self, nome: str, sequencias: list[QKeySequence]) -> None:
        acao = self.acoes[nome]
        acao.setShortcuts(sequencias)
        dica = acao.property("dica_sem_atalho") or acao.text()
        if sequencias:
            dica += f" ({sequencias[0].toString(QKeySequence.SequenceFormat.NativeText)})"
        acao.setToolTip(dica)
        self.mudou.emit(nome)
