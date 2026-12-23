"""Os primeiros passos (F7.11, GE-07; docs/history/gui-progress.md, 4h): a lista que leva do nada à primeira medida
na primeira vez que o aplicativo abre (e quando o usuário a pede, pela paleta ou pelo guia).

Os passos: abrir a captura de exemplo (gerada na hora, na pasta do cache, pela placa simulada: a bancada do projeto
com os supraharmônicos de uma casa), plotar a tensão, medir com os cursores, abrir o espectro e, se quiser,
experimentar a aquisição com a placa simulada. Cada passo se marca sozinho quando o estado da janela mostra que foi
feito (com uma captura do usuário no lugar do exemplo também); o botão do próximo faz o passo por ele.

VIS-01 (docs/master-plan.md): o cartão nunca cobre os dados. Aberto, ele mora no pé do painel do projeto, ao lado das
vistas; recolhido, sobra só a pílula da barra de status ("Primeiros passos · 2 de 4"), que o abre de novo no clique.
Ele recolhe sozinho no primeiro clique ou giro da roda num gráfico: quem já mexe no gráfico não precisa da lista, e
o painel volta a ser todo da árvore. Nada disso muda o tamanho das vistas (o painel tem a largura dele), então o
gráfico não pula. Fechado (ou concluído), ele não volta sozinho: a configuração :data:`CHAVE_DOS_PRIMEIROS_PASSOS`
guarda que já foi visto.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ..configuracao import gravar, ler_texto
from ..dados import selo
from ..tema.aplicar import aparencia
from .painel import botao_de_icone

CHAVE_DOS_PRIMEIROS_PASSOS = "ajuda/primeiros_passos"
VISTOS = "vistos"
NOME_DO_EXEMPLO = "exemplo-rede-60Hz.bin"
INTERVALO_MS = 400
INTERACOES_COM_O_GRAFICO = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel)


def ja_vistos() -> bool:
    return ler_texto(CHAVE_DOS_PRIMEIROS_PASSOS, "") == VISTOS


def marcar_vistos() -> None:
    gravar(CHAVE_DOS_PRIMEIROS_PASSOS, VISTOS)


def e_o_exemplo(caminho: Path) -> bool:
    """Se ``caminho`` é a captura de exemplo (o nome dela, na pasta ``exemplos`` do cache)."""
    caminho = Path(caminho)
    return caminho.name == NOME_DO_EXEMPLO and caminho.parent.name == "exemplos"


def gerar_exemplo(pasta: Path) -> Path:
    """A captura de exemplo em ``pasta/exemplos`` (gerada uma vez por versão do programa; a janela passa a pasta do cache,
    que se refaz, e não a dos dados do laboratório): 2 blocos da placa simulada, a corrente no canal 0 e a tensão da
    tomada no canal 1."""
    from sh_placa.capturas_simuladas import Sistema, gravar_captura

    return selo.gerado(
        Path(pasta) / "exemplos" / NOME_DO_EXEMPLO,
        lambda caminho: gravar_captura(
            caminho,
            inicio=time.time() - 60,
            blocos=2,
            sistema=Sistema("", "", ""),
            titulo="Exemplo: a bancada do projeto",
            descricao="A rede de 60 Hz com os supraharmônicos de um inversor (16 kHz), de drivers de LED "
            "(~40 kHz) e de uma comunicação pela rede (72 kHz)",
        ),
    )


@dataclass
class Passo:
    id: str
    titulo: str
    texto: str
    botao: str
    feito: Callable[[], bool]
    fazer: Callable[[], None]
    opcional: bool = False


class PrimeirosPassos(QFrame):
    """O cartão, que a janela põe no pé do painel do projeto. ``passos`` dá a lista (a janela monta os passos com as
    ações dela); ``pilula``, o botão da barra de status que mostra o progresso e abre ou recolhe o cartão;
    ``graficos``, o widget das vistas (um clique ou a roda dentro dele recolhe o cartão); ``ao_abrir``, o que a
    janela faz antes de o cartão aparecer (ir para a Análise e mostrar o painel do projeto)."""

    def __init__(
        self,
        passos: list[Passo],
        pilula: QToolButton,
        graficos: QWidget,
        ao_abrir: Callable[[], None] | None = None,
        parent: QWidget | None = None,
        *,
        ao_pedir_o_tour: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("primeiros_passos")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.passos = passos
        self.graficos = graficos
        self._ao_abrir = ao_abrir or (lambda: None)
        self.pilula = pilula
        pilula.setObjectName("pilula_primeiros_passos")
        pilula.setAutoRaise(True)
        pilula.setCheckable(True)
        pilula.setCursor(Qt.CursorShape.PointingHandCursor)
        pilula.setToolTip(self.tr("Os primeiros passos: um clique mostra ou recolhe a lista, no painel do projeto"))
        pilula.clicked.connect(lambda: self.definir_recolhido(not self.recolhido))
        pilula.hide()

        self.titulo = QLabel(self.tr("<b>Primeiros passos</b>"))
        self.titulo.setObjectName("titulo_primeiros_passos")
        self.progresso = QLabel()
        self.progresso.setObjectName("progresso_primeiros_passos")
        recolher = QAction(self.tr("Recolher os primeiros passos"), self)
        recolher.setObjectName("recolher_primeiros_passos")
        recolher.setToolTip(self.tr("Recolher: a pílula da barra de status abre a lista de novo"))
        recolher.triggered.connect(lambda: self.definir_recolhido(True))
        fechar = QAction(self.tr("Fechar os primeiros passos"), self)
        fechar.setObjectName("fechar_primeiros_passos")
        fechar.setToolTip(self.tr("Fechar: a paleta (Ctrl+K) ou a Ajuda traz a lista de volta"))
        fechar.triggered.connect(self.encerrar)
        cabecalho = QHBoxLayout()
        cabecalho.setSpacing(4)
        cabecalho.addWidget(self.titulo)
        cabecalho.addWidget(self.progresso)
        cabecalho.addStretch(1)
        self._botoes_do_cabecalho = [botao_de_icone(recolher, "baixo"), botao_de_icone(fechar, "x")]
        for botao in self._botoes_do_cabecalho:
            cabecalho.addWidget(botao)
        self._cabecalho = cabecalho

        self.corpo = QWidget()
        grade = QGridLayout(self.corpo)
        grade.setContentsMargins(0, 2, 0, 0)
        grade.setHorizontalSpacing(8)
        grade.setVerticalSpacing(2)
        grade.setColumnStretch(1, 1)
        self.marcas: dict[str, QLabel] = {}
        self.nomes: dict[str, QLabel] = {}
        self.textos: dict[str, QLabel] = {}
        self.botoes: dict[str, QPushButton] = {}
        for i, passo in enumerate(passos):
            marca = QLabel("○")
            marca.setObjectName(f"marca_{passo.id}")
            nome = QLabel(passo.titulo + (self.tr(" (opcional)") if passo.opcional else ""))
            nome.setObjectName(f"nome_{passo.id}")
            nome.setWordWrap(True)
            texto = QLabel(passo.texto)
            texto.setObjectName(f"texto_{passo.id}")
            texto.setWordWrap(True)
            texto.setProperty("papel", "dica")
            botao = QPushButton(passo.botao)
            botao.setObjectName(f"passo_{passo.id}")
            botao.clicked.connect(passo.fazer)
            grade.addWidget(marca, 3 * i, 0, Qt.AlignmentFlag.AlignTop)
            grade.addWidget(nome, 3 * i, 1)
            grade.addWidget(texto, 3 * i + 1, 1)
            grade.addWidget(botao, 3 * i + 2, 1, Qt.AlignmentFlag.AlignLeft)
            self.marcas[passo.id], self.nomes[passo.id] = marca, nome
            self.textos[passo.id], self.botoes[passo.id] = texto, botao
        self.concluido = QLabel(
            self.tr(
                'Pronto: você abriu, plotou, mediu e viu o espectro. O "?" de cada painel '
                "e de cada vista abre a ajuda dele (F1: a da vista à frente)."
            )
        )
        self.concluido.setObjectName("primeiros_passos_concluidos")
        self.concluido.setWordWrap(True)
        self.concluido.hide()
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(10, 6, 6, 10)
        coluna.setSpacing(4)
        coluna.addLayout(cabecalho)
        coluna.addWidget(self.corpo)
        coluna.addWidget(self.concluido)
        if ao_pedir_o_tour is not None:  # UX-02: os mesmos passos, com as marcas sobre a interface
            self.botao_tour = QPushButton(self.tr("Tour guiado (5 marcas)"))
            self.botao_tour.setObjectName("tour_pelos_primeiros_passos")
            self.botao_tour.setFlat(True)
            self.botao_tour.clicked.connect(ao_pedir_o_tour)
            coluna.addWidget(self.botao_tour, 0, Qt.AlignmentFlag.AlignLeft)

        self.ativo = False  # entre o mostrar e o encerrar: a pílula à vista e o relógio andando
        self.recolhido = True
        self._estado: tuple | None = None  # o último estado desenhado (o relógio só redesenha a mudança)
        self._vigiando = False
        self._relogio = QTimer(self)
        self._relogio.setInterval(INTERVALO_MS)
        self._relogio.timeout.connect(self.conferir)
        self.hide()
        self._tema_pendente = True  # o estilo só é montado quando o cartão aparece (fechado, a troca de tema
        aparencia().mudou.connect(self._tema_mudou)  # não paga por ele)

    # O cartão no painel do projeto no mínimo (220 px): os textos quebram em mais linhas, e o layout do painel dá a
    # altura do sizeHint (a de uma largura qualquer). Ele pede a altura da largura que tem, e o "3 de 4" sai do
    # cabeçalho quando não cabe ao lado do título (a pílula da barra de status o mostra).

    def sizeHint(self) -> QSize:
        tamanho = super().sizeHint()
        altura = self.heightForWidth(self.width()) if self.width() > 0 else -1
        if altura > 0:
            tamanho.setHeight(altura)
        return tamanho

    def minimumSizeHint(self) -> QSize:
        tamanho = super().minimumSizeHint()
        altura = self.heightForWidth(self.width()) if self.width() > 0 else -1
        if altura > tamanho.height():
            tamanho.setHeight(altura)
        return tamanho

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        if evento.oldSize().width() != evento.size().width():
            self._acomodar_o_cabecalho()
            self.updateGeometry()

    def _acomodar_o_cabecalho(self) -> None:
        m = cast(QLayout, self.layout()).contentsMargins()
        livre = self.width() - m.left() - m.right()
        espaco = self._cabecalho.spacing()
        botoes = sum(b.sizeHint().width() + espaco for b in self._botoes_do_cabecalho)
        cabe = self.titulo.sizeHint().width() + espaco + self.progresso.sizeHint().width() + botoes <= livre
        if self.progresso.isHidden() == cabe:
            self.progresso.setVisible(cabe)

    def _tema_mudou(self, _tema=None) -> None:
        if not self.ativo:
            self._tema_pendente = True
            return
        self._aplicar_o_tema(aparencia().tema)

    def _aplicar_o_tema(self, t) -> None:
        """O fundo elevado e a borda do tema; o passo feito na cor de ok, o próximo no acento, os outros mudos."""
        self._tema_pendente = False
        self.setStyleSheet(
            f"#primeiros_passos {{ background: {t.elevada}; border: 1px solid {t.borda_forte}; border-radius: 8px; }}"
            f" #primeiros_passos QLabel {{ background: transparent; }}"
            f' #primeiros_passos QLabel[papel="dica"], #primeiros_passos QLabel[estado="futuro"]'
            f" {{ color: {t.mudo}; }}"
            f' #primeiros_passos QLabel[estado="feito"] {{ color: {t.ok}; }}'
            f' #primeiros_passos QLabel[estado="proximo"] {{ color: {t.acento}; font-weight: bold; }}'
            f" #progresso_primeiros_passos {{ color: {t.mudo}; }}"
        )
        self._estado = None
        if self.ativo:
            self.conferir()

    # ------------------------------------------------------------------ o estado

    def feitos(self) -> dict[str, bool]:
        estado = {}
        for p in self.passos:
            try:
                estado[p.id] = bool(p.feito())
            except Exception:  # um passo que não sabe responder agora (o projeto trocando) conta como não feito
                estado[p.id] = False
        return estado

    def proximo(self, estado: dict[str, bool] | None = None) -> str | None:
        """O id do primeiro passo obrigatório por fazer (``None``: os obrigatórios estão feitos)."""
        estado = self.feitos() if estado is None else estado
        return next((p.id for p in self.passos if not estado[p.id] and not p.opcional), None)

    def conferir(self) -> None:
        """Marca os passos feitos, abre o próximo (o texto e o botão dele) e põe o progresso no título e na pílula.
        O relógio chama a cada :data:`INTERVALO_MS`: sem mudança, não mexe em nada."""
        estado = self.feitos()
        proximo = self.proximo(estado)
        obrigatorios = [p for p in self.passos if not p.opcional]
        feitos = sum(estado[p.id] for p in obrigatorios)
        chave = (tuple(estado.values()), self.recolhido)
        if chave == self._estado:
            return
        self._estado = chave
        for p in self.passos:
            feito = estado[p.id]
            aberto = not feito and (p.id == proximo or (p.opcional and proximo is None))
            situacao = "feito" if feito else ("proximo" if aberto else "futuro")
            self.marcas[p.id].setText("✓" if feito else ("●" if aberto else "○"))
            for rotulo in (self.marcas[p.id], self.nomes[p.id]):
                if rotulo.property("estado") != situacao:
                    rotulo.setProperty("estado", situacao)
                    rotulo.style().unpolish(rotulo)
                    rotulo.style().polish(rotulo)
            self.textos[p.id].setVisible(aberto)
            self.botoes[p.id].setVisible(aberto)
            self.botoes[p.id].setEnabled(aberto)
        self.concluido.setVisible(proximo is None)
        progresso = self.tr("{0} de {1}").format(feitos, len(obrigatorios))
        self.progresso.setText(progresso)
        self.pilula.setText(self.tr("Primeiros passos · {}").format(progresso))
        self.pilula.setChecked(not self.recolhido)

    def definir_recolhido(self, recolhido: bool) -> None:
        """Recolhe o cartão (fica só a pílula da barra de status) ou o abre de novo, no pé do painel do projeto."""
        if not recolhido:
            self._ao_abrir()
        self.recolhido = recolhido
        self.setVisible(not recolhido)
        self._vigiar(not recolhido)
        self.conferir()

    def mostrar(self) -> None:
        """Abre a lista (a primeira vez que o aplicativo abre, ou pela paleta e pelo guia)."""
        self.ativo = True
        if self._tema_pendente:
            self._aplicar_o_tema(aparencia().tema)
        self.pilula.show()
        self._relogio.start()
        self.definir_recolhido(False)

    def encerrar(self) -> None:
        """Fecha o cartão e a pílula e lembra que foi visto (ele volta pela paleta ou pelo guia)."""
        marcar_vistos()
        self.ativo = False
        self._relogio.stop()
        self._vigiar(False)
        self.recolhido = True
        self.hide()
        self.pilula.hide()

    # ------------------------------------------------------------------ recolher ao mexer num gráfico

    def _vigiar(self, ligar: bool) -> None:
        """O filtro de eventos do aplicativo só enquanto o cartão está aberto: recolhido, nenhum evento passa por
        aqui (a fluidez do resto do aplicativo não paga pelo cartão)."""
        app = QCoreApplication.instance()
        if ligar == self._vigiando or app is None:
            return
        if ligar:
            app.installEventFilter(self)
        else:
            app.removeEventFilter(self)
        self._vigiando = ligar

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if (
            evento.type() in INTERACOES_COM_O_GRAFICO
            and isinstance(objeto, QWidget)
            and isValid(self.graficos)
            and self.graficos.isAncestorOf(objeto)
        ):
            self._vigiar(False)
            QTimer.singleShot(0, self, lambda: self.definir_recolhido(True))
        return False
