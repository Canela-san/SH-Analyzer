"""O toast: uma mensagem curta que aparece embaixo, no centro da janela, e some sozinha (docs/gui-plan.md, 12.7:
entra em 200 ms, fica 4 s). Anima pelo ``tema.movimento``: com o movimento reduzido, aparece e some sem animação.

**Vários ao mesmo tempo** se empilham (MOV-10): o novo entra embaixo e os outros sobem; com mais de :data:`MAXIMO`, o mais
antigo sai. O ponteiro em cima de um segura o tempo dele, para dar para ler e clicar. **A ação** é um botão no próprio toast
("Abrir a pasta", "Desfazer", "Ver no guia"): o clique faz e fecha.

O esmaecer é o ``QGraphicsOpacityEffect``, a única exceção à regra da seção 2.3 do plano mestre: o toast é pequeno e
os filhos dele (o ícone e o texto) não se redesenham."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QUndoStack
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QWidget
from shiboken6 import isValid

from ..tema import movimento
from ..tema.aplicar import aparencia
from ..tema.elevacao import Sombra
from ..tema.icones import icone

DURACAO_MS = 4000
DURACAO_COM_ACAO_MS = 8000  # dá tempo de ler e decidir
MARGEM_INFERIOR = 56  # acima do trilho do painel de baixo recolhido (VIS-05), que tem o contador dos Avisos
MAXIMO = 4
"""Quantos toasts uma janela mostra ao mesmo tempo."""
ESPACO = 8
LARGURA_DO_TEXTO = 560
"""Um texto mais largo que isto quebra em linhas."""
NIVEIS = {"info": ("ok", "acento"), "sucesso": ("ok", "ok"), "aviso": ("alerta", "aviso"), "erro": ("alerta", "erro")}


type Acao = tuple[str, Callable[[], object]]


def abrir_a_pasta(caminho: Path) -> Acao:
    """A ação que abre, no gerenciador de arquivos, a pasta de um arquivo gravado."""

    def abrir() -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(caminho).resolve().parent)))

    return QCoreApplication.translate("Toast", "Abrir a pasta"), abrir


def desfazer(pilha: QUndoStack) -> Acao:
    """A ação que desfaz o passo que acabou de acontecer. Com outro passo depois dele, ela não faz nada: desfaria o
    errado."""
    feito = pilha.index()

    def voltar() -> None:
        if isValid(pilha) and pilha.index() == feito:
            pilha.undo()

    return QCoreApplication.translate("Toast", "Desfazer"), voltar


def _ver_no_guia(pai: QWidget, secao: str) -> Acao | None:
    """A ação que abre a seção do guia, na janela do aplicativo a que ``pai`` pertence."""
    janela: QWidget | None = pai
    while janela is not None and not hasattr(janela, "abrir_ajuda"):
        janela = janela.parentWidget()
    if janela is None:
        return None
    return QCoreApplication.translate("Toast", "Ver no guia"), partial(janela.abrir_ajuda, secao)  # type: ignore[attr-defined]


class Toast(QFrame):
    """Use :meth:`mostrar`: ``Toast.mostrar(janela, "Figura exportada", "sucesso")``."""

    def __init__(
        self,
        pai: QWidget,
        texto: str,
        nivel: str = "info",
        duracao_ms: int | None = None,
        acao: Acao | None = None,
    ):
        super().__init__(pai)
        if nivel not in NIVEIS:
            raise ValueError(f"nível desconhecido: {nivel!r} (use {', '.join(NIVEIS)})")
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.nivel = nivel
        self.saindo = False
        nome_icone, papel = NIVEIS[nivel]
        simbolo = QLabel()
        simbolo.setPixmap(icone(nome_icone, getattr(aparencia().tema, papel)).pixmap(16, 16))
        self.rotulo = QLabel(texto)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(12, 8, 14, 8)
        linha.setSpacing(8)
        linha.addWidget(simbolo, 0, Qt.AlignmentFlag.AlignTop)
        linha.addWidget(self.rotulo)
        self.ensurePolished()
        if self.rotulo.sizeHint().width() > LARGURA_DO_TEXTO:
            self.rotulo.setWordWrap(True)
            self.rotulo.setFixedWidth(LARGURA_DO_TEXTO)
        self.botao: QPushButton | None = None
        if acao is not None:
            rotulo, fazer = acao
            self.botao = QPushButton(rotulo)
            self.botao.setObjectName("acao_do_toast")
            self.botao.setProperty("variante", "fantasma")
            self.botao.setCursor(Qt.CursorShape.PointingHandCursor)
            self.botao.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            self.botao.clicked.connect(lambda: (self.esconder(), fazer()))
            linha.addWidget(self.botao, 0, Qt.AlignmentFlag.AlignVCenter)
        self._opacidade = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacidade)
        self.sombra = Sombra(self)
        self._opacidade.opacityChanged.connect(self.sombra.definir_opacidade)
        self._relogio = QTimer(self)
        self._relogio.setSingleShot(True)
        self._relogio.setInterval(duracao_ms or (DURACAO_MS if acao is None else DURACAO_COM_ACAO_MS))
        self._relogio.timeout.connect(self.esconder)

    @classmethod
    def mostrar(
        cls,
        pai: QWidget,
        texto: str,
        nivel: str = "info",
        duracao_ms: int | None = None,
        acao: Acao | None = None,
        ajuda: str = "",
    ) -> Toast:
        """Mostra ``texto`` em ``pai``. ``acao``: o rótulo de um botão e o que ele faz (:func:`abrir_a_pasta`,
        :func:`desfazer`). ``ajuda``: a seção do guia que explica o erro, aberta pelo botão quando não há outra ação."""
        if acao is None and ajuda:
            acao = _ver_no_guia(pai, ajuda)
        toast = cls(pai, texto, nivel, duracao_ms, acao)
        toast.adjustSize()
        pilha = _pilha(pai)
        pilha.por(toast)
        toast.show()
        toast.raise_()
        movimento.animar(toast._opacidade, "opacity", 0.0, 1.0, "medio", movimento.ENTRADA)
        toast._relogio.start()
        return toast

    def esconder(self) -> None:
        if self.saindo:
            return
        self.saindo = True
        self._relogio.stop()
        pai = self.parentWidget()
        if pai is not None:
            _pilha(pai).tirar(self)
        movimento.animar(self._opacidade, "opacity", None, 0.0, "medio", movimento.SAIDA, ao_terminar=self.deleteLater)

    def enterEvent(self, evento) -> None:
        self._relogio.stop()  # o ponteiro em cima segura o toast
        super().enterEvent(evento)

    def leaveEvent(self, evento) -> None:
        if not self.saindo:
            self._relogio.start()
        super().leaveEvent(evento)


class _Pilha(QObject):
    """Os toasts de uma janela, do mais antigo (em cima) ao mais novo (embaixo), no lugar também quando ela muda de
    tamanho."""

    def __init__(self, pai: QWidget):
        super().__init__(pai)
        self.setObjectName("pilha_de_toasts")
        self.toasts: list[Toast] = []
        pai.installEventFilter(self)

    def por(self, toast: Toast) -> None:
        self.toasts.append(toast)
        for antigo in self.toasts[:-MAXIMO]:
            antigo.esconder()  # sai da lista
        self._arrumar(parado=toast)

    def tirar(self, toast: Toast) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
            self._arrumar()

    def _lugares(self) -> list[tuple[Toast, QPoint]]:
        pai = self.parent()
        assert isinstance(pai, QWidget)
        base, lugares = pai.height() - MARGEM_INFERIOR, []
        for toast in reversed(self.toasts):
            base -= toast.height()
            lugares.append((toast, QPoint((pai.width() - toast.width()) // 2, base)))
            base -= ESPACO
        return lugares

    def _arrumar(self, parado: Toast | None = None, animar: bool = True) -> None:
        self.toasts = [t for t in self.toasts if isValid(t)]
        for toast, lugar in self._lugares():
            if toast is parado or not animar:
                movimento.parar(toast, "pos")
                toast.move(lugar)
            elif toast.pos() != lugar:
                movimento.animar(toast, "pos", None, lugar, "medio", movimento.ENTRADA)

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() == QEvent.Type.Resize:
            self._arrumar(animar=False)
        return False


def _pilha(pai: QWidget) -> _Pilha:
    for filho in pai.children():
        if isinstance(filho, _Pilha):
            return filho
    return _Pilha(pai)
