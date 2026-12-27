"""O painel de inserir, à esquerda da página das Figuras (docs/plan-v1.5.md, FIG-06): as figuras do projeto, as vistas (com
a miniatura), as formas, os modelos de página e as imagens, cada um numa aba, com a busca em cima.

Tudo se arrasta até a página. Um clique numa forma a deixa na mão, para desenhar com o mouse; o duplo clique (ou o Enter) a
põe no meio do que se vê.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QMimeData, QModelIndex, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ... import idioma
from ...componentes.arrastar_vista import dados_da_vista, dados_do_objeto
from ...componentes.basicos import Botao, RolagemVertical
from ...componentes.painel import EstadoVazio
from ...componentes.paleta import normalizar
from ...configuracao import gravar, lembrar, ler_lista, ler_texto
from ...dados import figura as fig
from ...dados import tipos_de_vista
from ...dados.formas_prontas import GRUPOS, PRONTAS, FormaPronta, pronta
from ...idioma import N_
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema, icone
from .amostras import LADO, icone_da_amostra

ABAS = {
    "figuras": (N_("Figuras"), "pagina"),
    "vistas": (N_("Vistas"), "onda"),
    "formas": (N_("Formas"), "retangulo"),
    "modelos": (N_("Modelos"), "disposicao"),
    "imagens": (N_("Imagens"), "imagem"),
}
PROCURAR = {
    "figuras": N_("Procurar uma figura"),
    "vistas": N_("Procurar uma vista"),
    "formas": N_("Procurar uma forma"),
    "modelos": N_("Procurar um modelo"),
    "imagens": N_("Procurar uma imagem"),
}
CHAVE_DA_ABA = "figuras/aba_de_inserir"
CHAVE_DAS_IMAGENS = "figuras/imagens_recentes"
PAPEL_ID = int(Qt.ItemDataRole.UserRole)
PAPEL_BUSCA = PAPEL_ID + 1
VAO = 6


class Azulejo(NamedTuple):
    """Um item que se põe na página: o ícone, o nome embaixo e o que a busca acha."""

    id: str
    nome: str
    icone: QIcon | None = None
    dica: str = ""
    busca: str = ""


class _DesenhoDoAzulejo(QStyledItemDelegate):
    """A amostra em cima do nome, num quadro que se acende com o mouse e com a escolha."""

    def __init__(self, tamanho: QSize, amostra: QSize, parent: QWidget):
        super().__init__(parent)
        self.tamanho, self.amostra = tamanho, amostra

    def sizeHint(self, _opcao, _indice) -> QSize:
        return self.tamanho

    def paint(self, p: QPainter, opcao: QStyleOptionViewItem, indice: QModelIndex) -> None:
        t = aparencia().tema
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        quadro = QRectF(opcao.rect).adjusted(0.5, 0.5, -0.5, -0.5)
        escolhido = bool(opcao.state & QStyle.StateFlag.State_Selected)
        em_cima = bool(opcao.state & QStyle.StateFlag.State_MouseOver)
        com_foco = bool(opcao.state & QStyle.StateFlag.State_HasFocus)
        fundo = QColor(t.acento if escolhido else t.elevada if em_cima else t.afundada)
        fundo.setAlphaF(0.16 if escolhido else 1.0)
        p.setBrush(fundo)
        p.setPen(QPen(QColor(t.acento if escolhido or com_foco else t.borda_forte if em_cima else t.borda), 1.0))
        p.drawRoundedRect(quadro, 6, 6)
        imagem = indice.data(Qt.ItemDataRole.DecorationRole)
        onde = QRectF(quadro.left(), quadro.top() + 5, quadro.width(), self.amostra.height())
        if isinstance(imagem, QIcon):
            imagem.paint(p, onde.toRect(), Qt.AlignmentFlag.AlignCenter)
        fonte = QFont(opcao.font)
        fonte.setPixelSize(11)
        p.setFont(fonte)
        p.setPen(QColor(t.texto if escolhido or em_cima else t.texto2))
        embaixo = QRectF(quadro.left() + 1, onde.bottom() + 1, quadro.width() - 2, quadro.bottom() - onde.bottom() - 2)
        nome = str(indice.data(Qt.ItemDataRole.DisplayRole) or "")
        texto = QFontMetrics(fonte).elidedText(nome, Qt.TextElideMode.ElideRight, int(embaixo.width()))
        p.drawText(embaixo, Qt.AlignmentFlag.AlignCenter, texto)
        p.restore()


class Azulejos(QListWidget):
    """Uma grade de azulejos do tamanho do que há nela (quem rola é a aba)."""

    escolhido = Signal(str)  # o clique
    posto = Signal(str)  # o duplo clique ou o Enter

    def __init__(self, por_linha: int = 3, altura: int = 62, amostra: int = LADO, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("azulejos")
        self.por_linha, self.altura = por_linha, altura
        self.dados_de: Callable[[str], QMimeData | None] = lambda _id: None
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSpacing(0)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._amostra = QSize(round(amostra * 4 / 3), amostra)
        self.setIconSize(self._amostra)
        self.setItemDelegate(_DesenhoDoAzulejo(QSize(70, altura), self._amostra, self))
        self.itemClicked.connect(lambda i: self.escolhido.emit(i.data(PAPEL_ID)))
        self.itemDoubleClicked.connect(lambda i: self.posto.emit(i.data(PAPEL_ID)))

    def encher(self, itens: Sequence[Azulejo]) -> None:
        self.clear()
        for a in itens:
            item = QListWidgetItem(a.nome)
            item.setData(PAPEL_ID, a.id)
            item.setData(PAPEL_BUSCA, normalizar(f"{a.nome} {a.busca}"))
            item.setToolTip(a.dica or a.nome)
            if a.icone is not None:
                item.setIcon(a.icone)
            self.addItem(item)
        self._na_medida()

    def por_o_icone(self, id_: str, icone: QIcon) -> None:
        for k in range(self.count()):
            if self.item(k).data(PAPEL_ID) == id_:
                self.item(k).setIcon(icone)

    def filtrar(self, busca: str) -> int:
        """Esconde o que não tem as palavras da ``busca``; devolve quantos ficam."""
        palavras, ficam = normalizar(busca).split(), 0
        for k in range(self.count()):
            item = self.item(k)
            vale = all(p in item.data(PAPEL_BUSCA) for p in palavras)
            item.setHidden(not vale)
            ficam += vale
        self._na_medida()
        return ficam

    def visiveis(self) -> list[str]:
        return [self.item(k).data(PAPEL_ID) for k in range(self.count()) if not self.item(k).isHidden()]

    def _na_medida(self) -> None:
        n = len(self.visiveis())
        linhas = -(-n // self.por_linha)
        self.setFixedHeight(max(linhas * (self.altura + VAO), 1))

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        lado = max((self.viewport().width() - 2) // self.por_linha, 20)  # na medida justa, o Qt quebra a linha antes
        self.setGridSize(QSize(lado, self.altura + VAO))
        delegado = self.itemDelegate()
        if isinstance(delegado, _DesenhoDoAzulejo):
            delegado.tamanho = QSize(lado - VAO, self.altura)

    def keyPressEvent(self, evento) -> None:
        item = self.currentItem()
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and item is not None:
            self.posto.emit(item.data(PAPEL_ID))
            return
        super().keyPressEvent(evento)

    def mimeData(self, itens):
        return self.dados_de(itens[0].data(PAPEL_ID)) if itens else None

    def supportedDropActions(self) -> Qt.DropAction:
        return Qt.DropAction.CopyAction


class Pagina(QWidget):
    """Uma aba do painel: grupos de azulejos com o nome em cima, numa rolagem só."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.grupos: list[tuple[QLabel, Azulejos]] = []
        self.rolagem = RolagemVertical(self)
        self.rolagem.setObjectName("rolagem_de_inserir")
        dentro = QWidget(self.rolagem)
        dentro.setObjectName("conteudo_de_inserir")
        self.coluna = QVBoxLayout(dentro)
        self.coluna.setContentsMargins(10, 2, 4, 8)
        self.coluna.setSpacing(4)
        self.coluna.addStretch(1)
        self.rolagem.setWidget(dentro)
        self.nada = QLabel(self.tr("Nada com esse nome"), self)
        self.nada.setObjectName("nada_na_busca")
        self.nada.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nada.hide()
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.addWidget(self.nada)
        fora.addWidget(self.rolagem, 1)

    def grupo(self, nome: str, **modo) -> Azulejos:
        titulo = QLabel(nome)
        titulo.setObjectName("grupo_de_inserir")
        azulejos = Azulejos(**modo)
        azulejos.setAccessibleName(nome)
        fim = self.coluna.count() - 1
        self.coluna.insertWidget(fim, titulo)
        self.coluna.insertWidget(fim + 1, azulejos)
        self.grupos.append((titulo, azulejos))
        azulejos.escolhido.connect(lambda _id, a=azulejos: self._so_neste(a))
        return azulejos

    def _so_neste(self, escolhido: Azulejos) -> None:
        for _titulo, a in self.grupos:
            if a is not escolhido:
                a.clearSelection()

    def soltar(self) -> None:
        for _titulo, a in self.grupos:
            a.clearSelection()

    def filtrar(self, busca: str) -> None:
        achados = 0
        for titulo, a in self.grupos:
            n = a.filtrar(busca)
            achados += n
            titulo.setVisible(n > 0)
            a.setVisible(n > 0)
        self.nada.setVisible(bool(busca.strip()) and not achados)


class PaginaDasFormas(Pagina):
    formaEscolhida = Signal(object)  # a FormaPronta que fica na mão
    formaPosta = Signal(object)  # a que vai para o meio da página

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._cor = ""
        for g in GRUPOS:
            azulejos = self.grupo(idioma.t(g))
            azulejos.escolhido.connect(lambda i: self.formaEscolhida.emit(pronta(i)))
            azulejos.posto.connect(lambda i: self.formaPosta.emit(pronta(i)))
            azulejos.dados_de = lambda i: dados_do_objeto(i)
            azulejos.encher([self._azulejo(f) for f in PRONTAS if f.grupo == g])
        aparencia().mudou.connect(self._pintar)

    def _azulejo(self, f: FormaPronta) -> Azulejo:
        nome = idioma.t(f.nome)
        dica = self.tr("{}: um clique e desenhe na página, ou arraste até ela (o duplo clique põe no meio)").format(
            nome
        )
        return Azulejo(f.id, nome, None, dica, f.palavras)

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self._pintar(aparencia().tema)

    def _pintar(self, tema) -> None:
        """As amostras só quando a aba aparece, e de novo quando o tema muda."""
        if not self.isVisible() or self._cor == tema.texto:
            return
        self._cor, razao = tema.texto, self.devicePixelRatioF()
        for _titulo, a in self.grupos:
            for k in range(a.count()):
                a.item(k).setIcon(icone_da_amostra(a.item(k).data(PAPEL_ID), tema.texto, razao))


class PaginaDosModelos(Pagina):
    """As receitas, as páginas prontas e os modelos salvos: um clique faz uma figura nova com ele."""

    paginaPedida = Signal(str)
    receitaPedida = Signal(str)
    modeloPedido = Signal(str)

    def __init__(self, miniatura: Callable[[float, float, int], QIcon], parent: QWidget | None = None):
        super().__init__(parent)
        self._miniatura = miniatura
        receitas = self.grupo(self.tr("Com as suas vistas"), por_linha=2)
        receitas.encher(
            [
                Azulejo("tempo_e_espectro", self.tr("Tempo e espectro"), miniatura(88, 120, 32)),
                Azulejo("vistas", self.tr("Todas as vistas"), miniatura(120, 88, 32)),
            ]
        )
        self.paginas = self.grupo(self.tr("Páginas"), por_linha=2)
        self.meus = self.grupo(self.tr("Os meus modelos"), por_linha=2)
        receitas.escolhido.connect(self.receitaPedida)
        self.paginas.escolhido.connect(self.paginaPedida)
        self.meus.escolhido.connect(self.modeloPedido)
        self.mostrar([])

    def mostrar(self, meus: Sequence[tuple[str, fig.Figura]]) -> None:
        self.paginas.encher(
            [
                Azulejo(
                    m.id,
                    idioma.t(m.nome),
                    self._miniatura(m.largura_mm, m.altura_mm, 32),
                    self.tr("Uma figura nova: {}, {}").format(
                        idioma.t(m.nome), tamanho_da_pagina(m.largura_mm, m.altura_mm)
                    ),
                )
                for m in fig.MODELOS
            ]
        )
        self.meus.encher([Azulejo(n, n, self._miniatura(f.largura_mm, f.altura_mm, 32)) for n, f in meus])
        self.filtrar("")


class PaginaDasImagens(Pagina):
    """As imagens das figuras do projeto e as usadas há pouco, e o botão de abrir outra."""

    imagemPosta = Signal(object)  # o caminho
    abrirPedido = Signal()

    def __init__(self, tarefas, parent: QWidget | None = None):
        super().__init__(parent)
        self.tarefas = tarefas
        self._feitas: dict[str, QIcon] = {}
        self.abrir = Botao(self.tr("Abrir uma imagem…"), "secundario", "pasta")
        self.abrir.setObjectName("abrir_uma_imagem")
        self.abrir.clicked.connect(self.abrirPedido)
        self.coluna.insertWidget(0, self.abrir)
        self.lista = self.grupo(self.tr("Usadas há pouco"), por_linha=2, altura=84, amostra=56)
        self.lista.posto.connect(lambda c: self.imagemPosta.emit(Path(c)))
        self.lista.dados_de = self._dados
        self.dica = QLabel(self.tr("Dá para soltar arquivos de imagem direto na página, ou colar com Ctrl+V."))
        self.dica.setObjectName("rotulo_da_propriedade")
        self.dica.setWordWrap(True)
        self.coluna.insertWidget(self.coluna.count() - 1, self.dica)

    @staticmethod
    def _dados(caminho: str) -> QMimeData:
        dados = QMimeData()
        dados.setUrls([QUrl.fromLocalFile(caminho)])
        return dados

    def mostrar(self, das_figuras: Sequence[str]) -> None:
        caminhos = [c for c in dict.fromkeys([*das_figuras, *ler_lista(CHAVE_DAS_IMAGENS)]) if Path(c).is_file()]
        if caminhos == [self.lista.item(k).data(PAPEL_ID) for k in range(self.lista.count())]:
            return
        self.lista.encher([Azulejo(c, Path(c).name, self._feitas.get(c), c) for c in caminhos])
        self.filtrar("")
        novas = [c for c in caminhos if c not in self._feitas]
        if novas:
            lado = self.lista.iconSize()
            self.tarefas.iniciar(
                self.tr("Ler as imagens"),
                lambda _p, _parou: [(c, _miniatura_do_arquivo(c, lado)) for c in novas],
                "figuras",
                mostrar=False,
                ao_terminar=self._leu,
            )

    def _leu(self, tarefa) -> None:
        for caminho, imagem in tarefa.resultado or ():
            if imagem is not None:
                self._feitas[caminho] = imagem_em_icone(imagem)
                self.lista.por_o_icone(caminho, self._feitas[caminho])

    @staticmethod
    def lembrar(caminho: Path) -> None:
        lembrar(CHAVE_DAS_IMAGENS, str(caminho), 12)


def _miniatura_do_arquivo(caminho: str, lado: QSize):
    """A imagem do arquivo no tamanho do azulejo, lida fora da thread da interface."""
    from PySide6.QtGui import QImageReader

    leitor = QImageReader(caminho)
    leitor.setAutoTransform(True)
    if leitor.size().isValid():
        leitor.setScaledSize(leitor.size().scaled(lado * 2, Qt.AspectRatioMode.KeepAspectRatio))
    imagem = leitor.read()
    return None if imagem.isNull() else imagem


def imagem_em_icone(imagem) -> QIcon:
    from PySide6.QtGui import QPixmap

    return QIcon(QPixmap.fromImage(imagem))


def tamanho_da_pagina(largura_mm: float, altura_mm: float) -> str:
    """ "88 × 66 mm" ou, nas grandes, "90 × 120 cm"."""
    from ...componentes.numeros import formatar_campo

    if min(largura_mm, altura_mm) >= 400:
        return f"{formatar_campo(largura_mm / 10, 'g')} × {formatar_campo(altura_mm / 10, 'g')} cm"
    return f"{formatar_campo(largura_mm, 'g')} × {formatar_campo(altura_mm, 'g')} mm"


class PaginaDasVistas(Pagina):
    vistaPosta = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.lista = self.grupo(self.tr("As vistas do projeto"), por_linha=2, altura=84, amostra=56)
        self.lista.setObjectName("vistas_para_a_figura")
        self.lista.posto.connect(self.vistaPosta)
        self.lista.dados_de = dados_da_vista
        self.vazio = EstadoVazio(
            self.tr("Nenhuma vista"),
            self.tr("As vistas da Análise aparecem aqui, para arrastar até a página."),
            icone_nome="onda",
            compacto=True,
        )
        self.vazio.setObjectName("sem_vistas")
        self.coluna.insertWidget(0, self.vazio)
        self.mostrar([], {})

    def mostrar(self, vistas, miniaturas: dict[str, QIcon]) -> None:
        """As ``vistas`` do projeto; sem miniatura, o ícone do tipo."""
        cor = aparencia().tema.texto2
        self.lista.encher(
            [
                Azulejo(
                    v.id,
                    v.nome,
                    miniaturas.get(v.id) or icone(tipos_de_vista.ICONES.get(v.tipo, "onda"), cor, 28),
                    self.tr("{}: arraste até a página. Num painel, troca a vista dele").format(v.nome),
                    v.tipo,
                )
                for v in vistas
            ]
        )
        self.filtrar("")
        self.vazio.setVisible(not vistas)
        self.nada.hide()


class PainelDeInserir(QWidget):
    """As abas com a busca em cima. ``figuras``: a página pronta com a lista das figuras do projeto."""

    abaMudou = Signal(str)

    def __init__(self, figuras: QWidget, tarefas, miniatura_da_pagina, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("painel_de_inserir")
        self.vistas = PaginaDasVistas()
        self.formas = PaginaDasFormas()
        self.modelos = PaginaDosModelos(miniatura_da_pagina)
        self.imagens = PaginaDasImagens(tarefas)
        self.figuras = figuras
        paginas = {
            "figuras": figuras,
            "vistas": self.vistas,
            "formas": self.formas,
            "modelos": self.modelos,
            "imagens": self.imagens,
        }
        self.pilha = QStackedWidget()
        self.botoes: dict[str, QToolButton] = {}
        self._buscas: dict[str, str] = {}
        grupo = QButtonGroup(self)
        abas = QHBoxLayout()
        abas.setContentsMargins(4, 6, 4, 2)
        abas.setSpacing(0)
        for chave, (nome, nome_do_icone) in ABAS.items():
            b = QToolButton()
            b.setObjectName("aba_de_inserir")
            b.setText(idioma.t(nome))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(18, 18))
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Fixed)
            IconeDoTema(b, nome_do_icone, papel_ligado="acento")
            b.clicked.connect(lambda _=False, c=chave: self.abrir(c))
            grupo.addButton(b)
            self.botoes[chave] = b
            abas.addWidget(b, 1)
            self.pilha.addWidget(paginas[chave])
        self.paginas = paginas
        self.busca = QLineEdit()
        self.busca.setObjectName("busca_de_inserir")
        self.busca.setClearButtonEnabled(True)
        self.busca.textChanged.connect(self._filtrar)
        linha = QHBoxLayout()
        linha.setContentsMargins(10, 4, 10, 6)
        linha.addWidget(self.busca)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addLayout(abas)
        coluna.addLayout(linha)
        coluna.addWidget(self.pilha, 1)
        salva = ler_texto(CHAVE_DA_ABA, "figuras")
        self.aba = ""
        self.abrir(salva if salva in ABAS else "figuras")

    def abrir(self, chave: str) -> None:
        if chave == self.aba:
            return
        self._buscas[self.aba] = self.busca.text()
        self.aba = chave
        self.botoes[chave].setChecked(True)
        self.pilha.setCurrentWidget(self.paginas[chave])
        self.busca.setPlaceholderText(idioma.t(PROCURAR[chave]))
        self.busca.setAccessibleName(idioma.t(PROCURAR[chave]))
        self.busca.setText(self._buscas.get(chave, ""))
        gravar(CHAVE_DA_ABA, chave)
        self.abaMudou.emit(chave)

    def _filtrar(self, texto: str) -> None:
        pagina = self.paginas[self.aba]
        filtrar = getattr(pagina, "filtrar", None)
        if filtrar is not None:
            filtrar(texto)


__all__ = ["ABAS", "Azulejo", "Azulejos", "PainelDeInserir", "tamanho_da_pagina"]
