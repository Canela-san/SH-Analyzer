"""O console Python do painel de baixo (CIE-09): a saída em cima, a linha de comando embaixo.

O Enter roda um comando inteiro e abre uma linha nova num bloco (``for``, ``def``); o Shift+Enter sempre abre a linha. As
setas para cima e para baixo percorrem os comandos de antes, o Tab completa o nome, e o Ctrl+C sem nada selecionado para o
que está rodando. O interpretador (``servicos/console.py``) roda noutra thread; o ``ambiente`` (os dados do projeto) é pedido
de novo a cada comando.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeyEvent, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from ..servicos.console import Interpretador, esta_completo
from ..tema.aplicar import aparencia
from ..tema.fontes import fonte_mono
from ..tema.icones import IconeDoTema
from .painel import botao_de_icone

INTERVALO_DA_SAIDA_MS = 40
LINHAS_DA_SAIDA = 5000
LINHAS_DA_ENTRADA = 8
COMANDOS_LEMBRADOS = 500
_NOME_NO_FIM = re.compile(r"[A-Za-z_][\w.]*$")


class LinhaDeComando(QPlainTextEdit):
    """Onde se escreve: cresce até oito linhas. ``comando(texto)``: o Enter num comando inteiro."""

    comando = Signal(str)
    parar = Signal()
    completar = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("linha_do_console")
        self.setFont(fonte_mono())
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabChangesFocus(False)
        self.historico: list[str] = []
        self._no_historico = 0
        self._rascunho = ""
        self.textChanged.connect(self._ajustar)
        self._ajustar()

    def _ajustar(self) -> None:
        linhas = min(max(self.blockCount(), 1), LINHAS_DA_ENTRADA)
        margem = 2 * int(self.document().documentMargin()) + 2 * self.frameWidth()
        self.setFixedHeight(linhas * self.fontMetrics().lineSpacing() + margem + 2)

    def por(self, texto: str) -> None:
        self.setPlainText(texto)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def enviar(self) -> None:
        texto = self.toPlainText()
        if texto.strip() and (not self.historico or self.historico[-1] != texto):
            self.historico = [*self.historico, texto][-COMANDOS_LEMBRADOS:]
        self._no_historico, self._rascunho = len(self.historico), ""
        self.clear()
        self.comando.emit(texto)

    def _do_historico(self, passo: int) -> bool:
        """Anda nos comandos de antes, com o cursor na ponta certa do texto; o que estava sendo escrito volta no fim."""
        linha = self.textCursor().blockNumber()
        if linha != (0 if passo < 0 else self.blockCount() - 1) or not self.historico:
            return False
        destino = min(max(self._no_historico + passo, 0), len(self.historico))
        if destino == self._no_historico:
            return True
        if self._no_historico == len(self.historico):
            self._rascunho = self.toPlainText()
        self._no_historico = destino
        self.por(self.historico[destino] if destino < len(self.historico) else self._rascunho)
        return True

    def _linha_nova(self) -> None:
        cursor = self.textCursor()
        antes = cursor.block().text()[: cursor.positionInBlock()]
        recuo = antes[: len(antes) - len(antes.lstrip())] + ("    " if antes.rstrip().endswith(":") else "")
        cursor.insertText("\n" + recuo)
        self.ensureCursorVisible()

    def event(self, e: QEvent) -> bool:
        # O Tab completa no meio de um nome; com a linha vazia, sai do campo (quem navega pelo teclado não fica preso).
        if e.type() == QEvent.Type.KeyPress and isinstance(e, QKeyEvent) and e.key() == Qt.Key.Key_Tab:
            if not self.toPlainText().strip():
                return QWidget.event(self, e) if self.focusNextPrevChild(True) else True
            cursor = self.textCursor()
            if cursor.block().text()[: cursor.positionInBlock()].strip():
                self.completar.emit()
            else:
                cursor.insertText("    ")
            return True
        return super().event(e)

    def keyPressEvent(self, e: QKeyEvent) -> None:
        tecla, com = e.key(), e.modifiers()
        if tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            no_fim = not self.toPlainText()[self.textCursor().position() :].strip()
            ctrl = bool(com & Qt.KeyboardModifier.ControlModifier)
            shift = bool(com & Qt.KeyboardModifier.ShiftModifier)
            if ctrl or (not shift and no_fim and esta_completo(self.toPlainText())):
                self.enviar()
            else:
                self._linha_nova()
            return
        if tecla in (Qt.Key.Key_Up, Qt.Key.Key_Down) and not com & ~Qt.KeyboardModifier.KeypadModifier:
            if self._do_historico(-1 if tecla == Qt.Key.Key_Up else 1):
                return
        if (
            tecla == Qt.Key.Key_C
            and com == Qt.KeyboardModifier.ControlModifier
            and not self.textCursor().hasSelection()
        ):
            self.parar.emit()
            return
        super().keyPressEvent(e)


class ConsolePython(QWidget):
    """O console. ``ambiente()``: os nomes que o código enxerga, pedidos na thread da interface antes de cada comando."""

    def __init__(
        self,
        ambiente: Callable[[], Mapping[str, Any]],
        saudacao: str = "",
        acoes: tuple[QAction, ...] = (),
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("console_python")
        self._ambiente = ambiente
        self.interpretador = Interpretador(self)
        self.saida = QPlainTextEdit()
        self.saida.setObjectName("saida_do_console")
        self.saida.setAccessibleName(self.tr("Saída do console"))
        self.saida.setReadOnly(True)
        self.saida.setUndoRedoEnabled(False)
        self.saida.setFont(fonte_mono())
        self.saida.setMaximumBlockCount(LINHAS_DA_SAIDA)
        self.saida.setFrameShape(QPlainTextEdit.Shape.NoFrame)
        self.saida.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.linha = LinhaDeComando()
        self.linha.setAccessibleName(self.tr("Comando Python"))
        self.linha.setPlaceholderText(self.tr("Um comando Python (Enter roda, Tab completa, ↑ traz o anterior)"))
        self.sinal = QLabel(">>>")
        self.sinal.setFont(fonte_mono())
        self.sinal.setObjectName("sinal_do_console")
        self.sinal.setProperty("papel", "secundario")

        self.acao_parar = QAction(self.tr("Parar o comando"), self)
        self.acao_parar.setObjectName("parar_o_console")
        self.acao_parar.setToolTip(self.tr("Parar o comando que está rodando (Ctrl+C na linha de comando)"))
        self.acao_parar.setEnabled(False)
        self.acao_parar.triggered.connect(self.parar)
        self.acao_limpar = QAction(self.tr("Limpar a saída"), self)
        self.acao_limpar.setObjectName("limpar_o_console")
        self.acao_limpar.triggered.connect(self.saida.clear)
        IconeDoTema(self.acao_parar, "stop")
        IconeDoTema(self.acao_limpar, "lixeira")

        embaixo = QHBoxLayout()
        embaixo.setContentsMargins(12, 4, 8, 6)
        embaixo.setSpacing(6)
        embaixo.addWidget(self.sinal, 0, Qt.AlignmentFlag.AlignTop)
        embaixo.addWidget(self.linha, 1)
        for acao in (*acoes, self.acao_parar, self.acao_limpar):
            embaixo.addWidget(botao_de_icone(acao), 0, Qt.AlignmentFlag.AlignBottom)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self.saida, 1)
        coluna.addLayout(embaixo)
        self.setFocusProxy(self.linha)

        self.linha.comando.connect(self.rodar)
        self.linha.parar.connect(self.parar)
        self.linha.completar.connect(self.completar)
        self._esvaziar = QTimer(self)
        self._esvaziar.setSingleShot(True)
        self._esvaziar.setInterval(INTERVALO_DA_SAIDA_MS)
        self._esvaziar.timeout.connect(self._mostrar_a_saida)
        self.interpretador.temSaida.connect(self._esvaziar.start)
        self.interpretador.terminou.connect(self._terminou)
        if saudacao:
            self.escrever(saudacao.rstrip("\n") + "\n", "nota")

    # ------------------------------------------------------------------ os comandos

    def rodar(self, texto: str) -> bool:
        """Mostra o comando na saída e o roda. Com outro rodando, devolve o texto à linha."""
        if self.interpretador.rodando:
            self.linha.por(texto)
            return False
        linhas = texto.split("\n")
        self.escrever("".join(f"{'>>>' if k == 0 else '...'} {linha}\n" for k, linha in enumerate(linhas)), "comando")
        if not texto.strip():
            return False
        self.acao_parar.setEnabled(True)
        return self.interpretador.rodar(texto, self._ambiente())

    def parar(self) -> None:
        if not self.interpretador.interromper() and self.linha.toPlainText():
            self.linha.clear()

    def completar(self) -> None:
        cursor = self.linha.textCursor()
        achado = _NOME_NO_FIM.search(cursor.block().text()[: cursor.positionInBlock()])
        if achado is None:
            return
        self.interpretador.ambiente.update(self._ambiente() if not self.interpretador.rodando else {})
        nome = achado.group()
        opcoes = self.interpretador.completar(nome)
        comum = _comeco_comum(opcoes)
        if len(comum) > len(nome):
            cursor.insertText(comum[len(nome) :])
        elif len(opcoes) > 1:
            self.escrever("  ".join(o.rsplit(".", 1)[-1] for o in opcoes[:120]) + "\n", "nota")

    def encerrar(self) -> None:
        self.interpretador.encerrar()

    # ------------------------------------------------------------------ a saída

    def escrever(self, texto: str, tipo: str = "saida") -> None:
        """Acrescenta ``texto`` no fim da saída, com a cor do ``tipo`` ("saida", "erro", "comando" ou "nota")."""
        formato = QTextCharFormat()
        tema = aparencia().tema
        papel = {"erro": tema.erro, "comando": tema.acento, "nota": tema.texto2}.get(tipo, tema.texto)
        formato.setForeground(QColor(papel))
        barra = self.saida.verticalScrollBar()
        no_fim = barra.value() >= barra.maximum() - 2
        cursor = QTextCursor(self.saida.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(texto, formato)
        if no_fim:  # quem rolou para ler não é puxado de volta
            barra.setValue(barra.maximum())

    def _mostrar_a_saida(self) -> None:
        for texto, tipo in _juntar(self.interpretador.tirar_a_saida()):
            self.escrever(texto, tipo)

    def _terminou(self) -> None:
        self._esvaziar.stop()
        self._mostrar_a_saida()
        self.acao_parar.setEnabled(self.interpretador.rodando)


def _juntar(pedacos: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Os pedaços seguidos do mesmo tipo, num só: um ``print`` por linha não vira uma inserção por linha. Só as últimas
    linhas que cabem na saída."""
    juntos: list[tuple[list[str], str]] = []
    for texto, tipo in pedacos:
        if juntos and juntos[-1][1] == tipo:
            juntos[-1][0].append(texto)
        else:
            juntos.append(([texto], tipo))
    saida = []
    for textos, tipo in juntos:
        texto = "".join(textos)
        if texto.count("\n") > LINHAS_DA_SAIDA:
            texto = "\n".join(texto.split("\n")[-LINHAS_DA_SAIDA:])
        saida.append((texto, tipo))
    return saida


def _comeco_comum(opcoes: list[str]) -> str:
    if not opcoes:
        return ""
    menor, maior = min(opcoes), max(opcoes)
    n = next((k for k, (a, b) in enumerate(zip(menor, maior, strict=False)) if a != b), min(len(menor), len(maior)))
    return menor[:n]
