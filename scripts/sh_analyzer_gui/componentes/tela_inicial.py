"""A tela inicial (docs/master-plan.md, VIS-10): o que a janela mostra sem um projeto aberto. As ações de começar, os
projetos recentes como cartões com a miniatura deles, o exemplo e as novidades. Um clique num cartão abre o projeto.

Os recentes são lidos (a data e a miniatura de cada um) numa tarefa, quando a tela aparece: uma pasta de rede fora do ar
não segura a janela, e quem abre direto num projeto não paga nada."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..dados.miniatura import ALTURA, Miniatura, ler
from ..idioma import t
from ..tema.aplicar import aparencia
from ..tema.icones import icone
from ..tema.tokens import TAMANHOS, cor_do_traco
from .basicos import Botao
from .fluxo import LayoutDeFluxo

MAXIMO_DE_CARTOES = 6
CARTAO = QSize(212, 136)
ALTURA_DA_MINIATURA = 76
LARGURA_DA_COLUNA = 3 * CARTAO.width() + 2 * 12


@dataclass(frozen=True)
class ProjetoRecente:
    caminho: Path
    modificado: datetime.datetime
    miniatura: Miniatura | None


def ler_recentes(caminhos: list[Path], pasta_do_cache: Path, cancelado=lambda: False) -> list[ProjetoRecente]:
    """Os que ainda existem, na ordem da lista, com a data e a miniatura (roda fora da thread da interface)."""
    achados: list[ProjetoRecente] = []
    for caminho in caminhos:
        if cancelado() or len(achados) == MAXIMO_DE_CARTOES:
            break
        try:
            segundos = caminho.stat().st_mtime
        except OSError:
            continue
        achados.append(ProjetoRecente(caminho, datetime.datetime.fromtimestamp(segundos), ler(pasta_do_cache, caminho)))
    return achados


def quando(instante: datetime.datetime, hoje: datetime.date | None = None) -> str:
    """ "hoje, 14:03", "ontem, 14:03" ou "10/12/2026"."""
    dias = ((hoje or datetime.date.today()) - instante.date()).days
    if dias in (0, 1):
        return (t("hoje, {}") if dias == 0 else t("ontem, {}")).format(f"{instante:%H:%M}")
    return f"{instante:%d/%m/%Y}"


def pintar_miniatura(p: QPainter, area: QRectF, miniatura: Miniatura) -> None:
    """As envoltórias, cada faixa na sua parte da altura, com as cores dos traços no tema de agora."""
    tema, altura = aparencia().tema, area.height() / miniatura.faixas
    for traco in miniatura.tracos:
        base, util = area.top() + altura * (traco.faixa + 1) - 4, altura - 8
        n = len(traco.minimos)
        x0, largura = area.left() + traco.x0 * area.width(), (traco.x1 - traco.x0) * area.width()
        passo = largura / n
        alto = [QPointF(x0 + passo * (k + 0.5), base - util * v / ALTURA) for k, v in enumerate(traco.maximos)]
        baixo = [QPointF(x0 + passo * (k + 0.5), base - util * v / ALTURA) for k, v in enumerate(traco.minimos)]
        cor = QColor(cor_do_traco(traco.cor, tema)[0])
        p.setPen(QPen(cor, 1.0))
        p.setBrush(cor)
        p.drawPolygon(QPolygonF([*alto, *reversed(baixo)]))


class CartaoDeProjeto(QAbstractButton):
    """Um projeto recente: a miniatura da primeira vista, o nome, a pasta e a data. Um botão: o Tab chega nele, e o Enter
    ou o espaço o abrem."""

    def __init__(self, recente: ProjetoRecente, parent: QWidget | None = None):
        super().__init__(parent)
        self.recente = recente
        self.setObjectName("cartao_de_projeto")
        self.setFixedSize(CARTAO)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setText(recente.caminho.stem)
        self.setToolTip(str(recente.caminho))
        self.setAccessibleName(self.tr("Abrir o projeto {}, de {}").format(self.text(), quando(recente.modificado)))
        aparencia().mudou.connect(self.update)

    def sizeHint(self) -> QSize:
        return CARTAO

    def keyPressEvent(self, evento) -> None:
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(evento)

    def paintEvent(self, _evento) -> None:
        tema = aparencia().tema
        ativo = self.underMouse() or self.hasFocus()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        corpo = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        forma = QPainterPath()
        forma.addRoundedRect(corpo, 10, 10)
        p.fillPath(forma, QColor(tema.elevada if ativo else tema.superficie))
        desenho = QRectF(corpo.left(), corpo.top(), corpo.width(), ALTURA_DA_MINIATURA)
        p.save()
        p.setClipPath(forma)
        p.fillRect(desenho, QColor(tema.afundada))
        if self.recente.miniatura is not None:
            pintar_miniatura(p, desenho.adjusted(8, 6, -8, -6), self.recente.miniatura)
        else:
            lado = 28
            canto = desenho.center() - QPointF(lado / 2, lado / 2)
            icone("onda", tema.mudo).paint(p, QRectF(canto, QSize(lado, lado)).toRect())
        p.restore()
        p.setPen(QPen(QColor(tema.acento if ativo else tema.borda), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(forma)
        self._escrever(p, tema, corpo)

    def _escrever(self, p: QPainter, tema, corpo: QRectF) -> None:
        nome, detalhe = QFont(self.font()), QFont(self.font())
        nome.setPixelSize(TAMANHOS["corpo"])
        nome.setWeight(QFont.Weight.DemiBold)
        detalhe.setPixelSize(TAMANHOS["legenda"])
        largura, topo = corpo.width() - 24, ALTURA_DA_MINIATURA + 8
        pasta = self.recente.caminho.parent.name
        linhas = (
            (nome, tema.texto, self.text(), Qt.TextElideMode.ElideMiddle),
            (detalhe, tema.texto2, " · ".join(x for x in (quando(self.recente.modificado), pasta) if x), None),
        )
        for k, (fonte, cor, texto, corte) in enumerate(linhas):
            p.setFont(fonte)
            p.setPen(QColor(cor))
            cabe = p.fontMetrics().elidedText(texto, corte or Qt.TextElideMode.ElideRight, int(largura))
            p.drawText(QRectF(12, topo + 22 * k, largura, 20), Qt.AlignmentFlag.AlignVCenter, cabe)


class TelaInicial(QScrollArea):
    """``novoPedido``, ``abrirPedido``, ``exemploPedido`` e ``novidadesPedidas``: os botões; ``projetoPedido(caminho)``:
    o cartão. ``recentesPedidos``: a tela apareceu, e quem a usa lê os recentes e chama :meth:`mostrar_recentes`."""

    novoPedido = Signal()
    abrirPedido = Signal()
    exemploPedido = Signal()
    novidadesPedidas = Signal()
    projetoPedido = Signal(object)
    recentesPedidos = Signal()

    def __init__(self, marca: QPixmap, versao: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("tela_inicial")
        self.setAccessibleName(self.tr("Tela inicial"))
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.cartoes: list[CartaoDeProjeto] = []
        self._recentes: list[ProjetoRecente] | None = None

        self.simbolo = QLabel()
        self.simbolo.setObjectName("marca")
        self.simbolo.setPixmap(marca)
        titulo = self._rotulo("SH-Analyzer", "tela", "titulo_da_tela_inicial", negrito=True)
        resumo = self._rotulo(
            self.tr("Aquisição e análise de supraharmônicos, de 2 a 150 kHz"), "secundario", "texto_vazio"
        )
        nomes = QVBoxLayout()
        nomes.setSpacing(2)
        nomes.addWidget(titulo)
        nomes.addWidget(resumo)
        cabecalho = QHBoxLayout()
        cabecalho.setSpacing(14)
        cabecalho.addWidget(self.simbolo)
        cabecalho.addLayout(nomes, 1)

        self.abrir = self._botao(self.tr("Abrir uma captura…"), "primario", "pasta", self.abrirPedido)
        self.abrir.setObjectName("botao_abrir_central")
        novo = self._botao(self.tr("Novo projeto…"), "secundario", "mais", self.novoPedido)
        novo.setObjectName("botao_novo_central")
        novo.setToolTip(self.tr("Escolhe onde guardar o projeto e começa com ele vazio"))
        exemplo = self._botao(self.tr("Abrir o exemplo"), "secundario", "onda", self.exemploPedido)
        exemplo.setObjectName("botao_exemplo_central")
        exemplo.setToolTip(
            self.tr(
                "Uma captura da placa simulada: a rede de 60 Hz com supraharmônicos de 16, 40 e "
                "72 kHz (gerada na pasta do cache)"
            )
        )
        botoes = LayoutDeFluxo(espaco=8)
        for botao in (self.abrir, novo, exemplo):
            botoes.addWidget(botao)

        self.titulo_dos_recentes = self._rotulo(
            self.tr("Projetos recentes"), "corpo", "titulo_dos_recentes", negrito=True
        )
        self.grade = QWidget()
        self._fluxo = LayoutDeFluxo(self.grade, espaco=12)
        self._fluxo.setContentsMargins(0, 0, 0, 0)
        politica = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        politica.setHeightForWidth(True)
        self.grade.setSizePolicy(politica)
        self.primeira_vez = self._rotulo(
            self.tr(
                "Escolha uma captura (.bin, ou o .csv e o .h5 do adc_tool) ou um pacote .zpaq.tar, ou arraste-os "
                "para esta janela. As capturas abertas aparecem no painel do projeto, com os canais prontos para "
                "plotar. Primeira vez? Abra o exemplo, e o F1 abre o guia."
            ),
            "secundario",
            "texto_vazio",
        )
        self.primeira_vez.setWordWrap(True)
        self.novidades = self._botao(
            self.tr("O que há de novo na versão {}").format(versao), "fantasma", "info", self.novidadesPedidas
        )
        self.novidades.setObjectName("novidades_da_tela_inicial")

        coluna = QWidget()
        coluna.setObjectName("coluna_da_tela_inicial")
        coluna.setMaximumWidth(LARGURA_DA_COLUNA)
        linhas = QVBoxLayout(coluna)
        linhas.setContentsMargins(0, 0, 0, 0)
        linhas.setSpacing(18)
        linhas.addStretch(1)
        linhas.addLayout(cabecalho)
        linhas.addLayout(botoes)
        linhas.addWidget(self.primeira_vez)
        linhas.addWidget(self.titulo_dos_recentes)
        linhas.addWidget(self.grade)
        linhas.addWidget(self.novidades, 0, Qt.AlignmentFlag.AlignLeft)
        linhas.addStretch(2)
        fora = QWidget()
        fora.setObjectName("fundo_da_tela_inicial")
        centro = QHBoxLayout(fora)
        centro.setContentsMargins(32, 24, 32, 24)
        centro.addStretch(1)
        centro.addWidget(coluna, 100)
        centro.addStretch(1)
        self.setWidget(fora)
        self.mostrar_recentes([])

    def _rotulo(self, texto: str, tamanho: str, nome: str, *, negrito: bool = False) -> QLabel:
        rotulo = QLabel(texto)
        rotulo.setObjectName(nome)
        fonte = QFont()
        fonte.setPixelSize(TAMANHOS[tamanho])
        if negrito:
            fonte.setWeight(QFont.Weight.DemiBold)
        rotulo.setFont(fonte)
        return rotulo

    def _botao(self, texto: str, variante: str, nome_do_icone: str, pedido) -> Botao:
        botao = Botao(texto, variante, nome_do_icone)
        botao.clicked.connect(lambda: pedido.emit())
        return botao

    def mostrar_recentes(self, recentes: list[ProjetoRecente]) -> None:
        """Os cartões, ou o texto da primeira vez sem nenhum."""
        if recentes == self._recentes:
            return
        self._recentes = list(recentes)
        self._fluxo.limpar()
        self.cartoes = []
        for recente in recentes:
            cartao = CartaoDeProjeto(recente)
            cartao.clicked.connect(lambda _=False, c=recente.caminho: self.projetoPedido.emit(c))
            self._fluxo.addWidget(cartao)
            self.cartoes.append(cartao)
        self.primeira_vez.setVisible(not recentes)
        self.titulo_dos_recentes.setVisible(bool(recentes))
        self.grade.setVisible(bool(recentes))

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self.recentesPedidos.emit()
