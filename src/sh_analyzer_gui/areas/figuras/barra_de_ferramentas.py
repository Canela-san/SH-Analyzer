"""As ferramentas de desenhar, em cima da página das Figuras (docs/plan-v1.5.md, FIG-03 e FIG-06): o ponteiro, as formas mais
usadas e o arranjo. As outras formas estão no painel de inserir. As letras são as da barra de anotação da Análise."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QToolButton, QWidget

from ... import idioma
from ...dados.formas_prontas import pronta
from ...idioma import N_
from ...tema.icones import IconeDoTema
from .editor_de_itens import ALINHAR, DISTRIBUIR, IGUALAR
from .propriedades_do_objeto import ICONES_DE_ALINHAR, ICONES_DE_DISTRIBUIR, ICONES_DE_IGUALAR

if TYPE_CHECKING:
    from .editor_de_itens import EditorDeItens
    from .mao import Ferramenta
    from .pagina import PaginaDaFigura

FERRAMENTAS = (
    ("texto", N_("Texto"), "texto", "T"),
    ("seta", N_("Seta"), "seta", "S"),
    ("linha", N_("Linha"), "linha", "L"),
    ("polilinha", N_("Linha quebrada: um clique em cada ponto, e o duplo clique acaba"), "quebrada", "B"),
    ("retangulo", N_("Retângulo"), "retangulo", "R"),
    ("elipse", N_("Elipse"), "elipse", "O"),
    ("balao", N_("Balão"), "balao", "C"),
    ("chamada", N_("Número de chamada: arraste do que ele aponta até o lugar dele"), "chamada", "N"),
)


class BarraDeFerramentas(QFrame):
    """Em cima da página, com o que o próximo gesto cria marcado."""

    def __init__(self, itens: EditorDeItens, pagina: PaginaDaFigura):
        super().__init__(pagina)
        self.setObjectName("barra_de_ferramentas")
        self.itens = itens
        linha = QHBoxLayout(self)
        linha.setContentsMargins(4, 3, 4, 3)
        linha.setSpacing(1)
        self.acoes: dict[str, QAction] = {}
        self.ponteiro = self._acao("ponteiro", self.tr("Escolher e mover"), "ponteiro", "V", pagina)
        self.ponteiro.triggered.connect(lambda: itens.folha.mao.usar(None))
        linha.addWidget(self._botao(self.ponteiro))
        for id_, nome, icone, tecla in FERRAMENTAS:
            acao = self._acao(id_, idioma.t(nome), icone, tecla, pagina)
            acao.triggered.connect(lambda _=False, i=id_: self._usar(i))
            linha.addWidget(self._botao(acao))
        imagem = self._acao("imagem", self.tr("Imagem…"), "imagem", "", pagina)
        imagem.setCheckable(False)
        imagem.triggered.connect(lambda: itens.pedir_uma_imagem())
        linha.addWidget(self._botao(imagem))
        separador = QWidget()
        separador.setObjectName("separador_da_barra")
        separador.setFixedSize(1, 18)
        linha.addSpacing(4)
        linha.addWidget(separador)
        linha.addSpacing(4)
        self.arrumar = QToolButton()
        self.arrumar.setObjectName("arrumar_os_itens")
        self.arrumar.setToolTip(self.tr("Alinhar, distribuir e igualar os itens escolhidos"))
        self.arrumar.setAccessibleName(self.arrumar.toolTip())
        self.arrumar.setAutoRaise(True)
        self.arrumar.setFixedSize(QSize(38, 28))
        self.arrumar.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        IconeDoTema(self.arrumar, "alinhar_centro")
        self.arrumar.setMenu(self._menu_de_arrumar())
        linha.addWidget(self.arrumar)
        itens.folha.ferramentaMudou.connect(self.marcar)
        itens.folha.selecaoMudou.connect(lambda ids: self._escolha_mudou(len(ids)))
        self.marcar(None)
        self._escolha_mudou(0)

    def _acao(self, id_: str, nome: str, icone: str, tecla: str, pagina: QWidget) -> QAction:
        acao = QAction(nome, self)
        acao.setObjectName(f"ferramenta_{id_}")
        acao.setCheckable(True)
        if tecla:
            acao.setShortcut(QKeySequence(tecla))
            acao.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            pagina.addAction(acao)
        acao.setToolTip(f"{nome} ({tecla})" if tecla else nome)
        IconeDoTema(acao, icone, papel_ligado="acento")
        self.acoes[id_] = acao
        return acao

    @staticmethod
    def _botao(acao: QAction) -> QToolButton:
        b = QToolButton()
        b.setObjectName("botao_da_ferramenta")
        b.setDefaultAction(acao)
        b.setAutoRaise(True)
        b.setIconSize(QSize(16, 16))
        b.setFixedSize(QSize(28, 28))
        return b

    def _menu_de_arrumar(self) -> QMenu:
        menu = QMenu(self)
        self._varios: list[tuple[QAction, int]] = []
        for nomes, icones, fazer, minimo in (
            (ALINHAR, ICONES_DE_ALINHAR, self.itens.alinhar, 1),
            (DISTRIBUIR, ICONES_DE_DISTRIBUIR, self.itens.distribuir, 3),
            (IGUALAR, ICONES_DE_IGUALAR, self.itens.igualar, 2),
        ):
            for como, nome in nomes.items():
                acao = menu.addAction(idioma.t(nome))
                IconeDoTema(acao, icones[como])
                acao.triggered.connect(lambda _=False, f=fazer, c=como: f(c))
                self._varios.append((acao, minimo))
            menu.addSeparator()
        return menu

    def _usar(self, id_: str) -> None:
        self.itens.usar_a_forma(pronta(id_))
        self.marcar(self.itens.folha.mao.ferramenta)

    def _escolha_mudou(self, n: int) -> None:
        self.arrumar.setEnabled(n > 0)
        for acao, minimo in self._varios:
            acao.setEnabled(n >= minimo)

    def marcar(self, ferramenta: Ferramenta | None) -> None:
        """A ferramenta de agora marcada; uma do painel de inserir com campos próprios não marca nenhuma daqui."""
        atual = "ponteiro"
        if ferramenta is not None:
            atual = ferramenta.tipo if not ferramenta.campos else ""
        for id_, acao in self.acoes.items():
            if acao.isCheckable():
                acao.setChecked(id_ == atual)


__all__ = ["FERRAMENTAS", "BarraDeFerramentas"]
