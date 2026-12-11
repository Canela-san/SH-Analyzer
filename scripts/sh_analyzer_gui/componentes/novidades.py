"""O "O que há de novo" (docs/gui-melhorias.md, seção 2): na primeira abertura depois de uma atualização, um cartão
no canto com as novidades da versão e as das anteriores, para quem pulou alguma (``recursos/novidades.md``). A
release traz só as da versão nova, a primeira daqui: o ``tests/gui/test_gui_janela_p2.py`` confere contra a seção "O que
há de novo" do ``empacotamento/notas-da-versao.md``.

Na primeira abertura de todas (sem versão anterior guardada), quem aparece são os primeiros passos, e não as
novidades. A paleta reabre o cartão a qualquer hora ("O que há de novo").
"""

from __future__ import annotations

import re
from importlib import resources

from PySide6.QtCore import QEvent, QObject, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QTextBrowser, QVBoxLayout, QWidget

from .. import idioma
from ..tema.aplicar import aparencia
from ..tema.elevacao import Sombra
from .basicos import Botao

MARGEM = 16
ALTURA_DO_TEXTO = 300


def texto_das_novidades() -> str:
    """O Markdown das novidades desta versão, no idioma da interface (o ``novidades.en.md`` no inglês, quando há; vazio
    se o arquivo não veio com o aplicativo)."""
    recursos = resources.files("sh_analyzer_gui") / "recursos"
    nomes = ("novidades.en.md", "novidades.md") if idioma.idioma_atual() == "en" else ("novidades.md",)
    for nome in nomes:
        try:
            return (recursos / nome).read_text(encoding="utf-8")
        except (FileNotFoundError, OSError):
            continue
    return ""


def _numeros(versao: str) -> tuple[int, ...] | None:
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", versao.strip().lstrip("v"))
    return tuple(int(g or 0) for g in m.groups()) if m else None


def deve_mostrar(atual: str, anterior: str) -> bool:
    """Se a versão ``atual`` é mais nova que a ``anterior`` (a da última abertura). Sem anterior (a primeira
    abertura) ou fora de uma versão publicada ("dev"), não."""
    a, b = _numeros(atual), _numeros(anterior)
    return a is not None and b is not None and a > b


class CartaoDeNovidades(QFrame):
    """O cartão no canto de cima, à direita: o título, as novidades (o Markdown) e os botões."""

    def __init__(self, parent: QWidget, abrir_url=QDesktopServices.openUrl):
        super().__init__(parent)
        self.setObjectName("novidades")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        Sombra(self)
        self.abrir_url = abrir_url
        self.url_das_notas: str | None = None
        self.titulo = QLabel()
        self.titulo.setObjectName("titulo_novidades")
        self.texto = QTextBrowser()
        self.texto.setObjectName("texto_novidades")
        self.texto.setAccessibleName(self.tr("Novidades"))
        self.texto.setOpenExternalLinks(True)
        self.texto.setMaximumHeight(ALTURA_DO_TEXTO)
        self.notas = Botao(self.tr("As notas completas"), "fantasma", "link")
        self.notas.setObjectName("notas_completas")
        self.notas.clicked.connect(lambda: self.url_das_notas and self.abrir_url(QUrl(self.url_das_notas)))
        self.fechar = Botao(self.tr("Fechar"), "primario")
        self.fechar.setObjectName("fechar_novidades")
        self.fechar.clicked.connect(self.hide)
        botoes = QHBoxLayout()
        botoes.addWidget(self.notas)
        botoes.addStretch(1)
        botoes.addWidget(self.fechar)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(14, 10, 14, 12)
        coluna.setSpacing(8)
        coluna.addWidget(self.titulo)
        coluna.addWidget(self.texto)
        coluna.addLayout(botoes)
        self.setFixedWidth(440)
        parent.installEventFilter(self)
        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)
        self.hide()

    def _tema_mudou(self, t) -> None:
        self.setStyleSheet(
            f"#novidades {{ background: {t.elevada}; border: 1px solid {t.borda_forte}; "
            f"border-radius: 8px; }} #novidades QLabel {{ background: transparent; }}"
        )

    def mostrar(self, versao: str, markdown: str, url_das_notas: str | None = None) -> None:
        self.titulo.setText(self.tr("<b>O que há de novo na v{}</b>").format(versao))
        self.texto.setMarkdown(markdown)
        self.url_das_notas = url_das_notas
        self.notas.setVisible(url_das_notas is not None)
        self.adjustSize()
        self._posicionar()
        self.show()
        self.raise_()

    def _posicionar(self) -> None:
        pai = self.parentWidget()
        if pai is not None:
            self.move(max(MARGEM, pai.width() - self.width() - MARGEM), MARGEM)

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if objeto is self.parentWidget() and evento.type() == QEvent.Type.Resize and self.isVisible():
            self._posicionar()
        return False
