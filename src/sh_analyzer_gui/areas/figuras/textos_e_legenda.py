"""Os textos e a legenda nas propriedades da figura (docs/gui-melhorias.md, 5.4):

* **no painel** (:class:`SecaoDosTextos`): o título do painel (no meio, em cima; o rótulo continua à esquerda) e o
  estilo de um texto só: o tamanho e o peso do rótulo, do título e do nome de cada eixo, por cima do estilo da figura;
* **a legenda do painel** (:class:`SecaoDaLegenda`): as colunas, a moldura, o fundo e as entradas, numa lista que se
  arrasta para mudar a ordem e se desmarca para esconder uma;
* **na figura** (:class:`SecaoDosTextosLivres`): a legenda única (embaixo, fora dos painéis) e os textos livres, fora
  dos eixos (a nota de rodapé; com a seta, a que liga dois painéis). Eles também se arrastam e se editam na página.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QWidget,
)

from ...dados import figura as fig
from ...dados.figura import Figura, FiguraInvalida, Painel
from .elementos import TracoDoPainel, _Painel
from .secoes import Tentar, campo_decimal, secao

PASSO_DA_POSICAO = 0.5  # % da página


class SecaoDosTextos(_Painel):
    def __init__(self, tentar: Tentar, parent: QWidget | None = None):
        super().__init__(tentar, parent)
        self.titulo = QLineEdit()
        self.titulo.setObjectName("campo_do_titulo")
        self.titulo.setPlaceholderText(self.tr("sem título"))
        self.titulo.setToolTip(
            self.tr("O título do painel, no meio, em cima (o rótulo (a) fica à esquerda). Aceita a matemática entre $.")
        )
        self.titulo.editingFinished.connect(
            lambda: self._trocar(self.tr("Mudar o título do painel"), titulo=self.titulo.text().strip())
        )
        linhas: list[tuple[str, QWidget | QHBoxLayout]] = [(self.tr("Título"), self.titulo)]
        self.tamanhos: dict[str, QDoubleSpinBox] = {}
        self.pesos: dict[str, QComboBox] = {}
        # Os rótulos curtos (sem o artigo das descrições): a linha cabe na lateral.
        rotulos = {
            "rotulo": self.tr("Rótulo"),
            "titulo": self.tr("Título"),
            "nome_x": self.tr("Nome do x"),
            "nome_y": self.tr("Nome do y"),
        }
        for nome, descricao in fig.TEXTOS_COM_ESTILO.items():
            tamanho = campo_decimal("pt", 0.0, 72.0, 0.5)
            tamanho.setObjectName(f"tamanho_do_{nome}")
            tamanho.setSpecialValueText(self.tr("o da figura"))
            tamanho.setToolTip(self.tr("O tamanho de {} (o da figura: 0)").format(self.tr(descricao)))
            tamanho.valueChanged.connect(lambda _v, n=nome: self._estilo(n))
            peso = QComboBox()
            peso.setObjectName(f"peso_do_{nome}")
            for id_, rotulo in fig.PESOS.items():
                peso.addItem(self.tr(rotulo), id_)
            peso.activated.connect(lambda _i, n=nome: self._estilo(n))
            peso.setMinimumWidth(90)  # "o da figura" não alarga a lateral (a caixa cresce se cabe)
            linha = QHBoxLayout()
            linha.setSpacing(6)
            linha.addWidget(tamanho, 1)
            linha.addWidget(peso, 1)
            self.tamanhos[nome], self.pesos[nome] = tamanho, peso
            linhas.append((rotulos[nome], linha))
        self.quadro = secao(self.tr("Textos do painel"), linhas, chave="textos_do_painel")
        self._coluna(self.quadro)

    def mostrar(self, figura: Figura, painel: Painel) -> None:
        self.figura, self.painel = figura, painel
        self._enchendo = True
        try:
            self.titulo.setText(painel.titulo)
            for nome in fig.TEXTOS_COM_ESTILO:
                tamanho, peso = painel.estilo_do_texto(nome)
                self.tamanhos[nome].setValue(tamanho)
                self.pesos[nome].setCurrentIndex(max(0, self.pesos[nome].findData(peso)))
        finally:
            self._enchendo = False

    def _estilo(self, nome: str) -> None:
        if self._enchendo or self.painel is None:
            return
        tamanho = self.tamanhos[nome].value()
        if 0 < tamanho < 4.0:
            tamanho = 4.0
        novo = self.painel.com_estilo_do_texto(nome, tamanho, self.pesos[nome].currentData())
        self._trocar(
            self.tr("Mudar o estilo de {}").format(self.tr(fig.TEXTOS_COM_ESTILO[nome])),
            True,
            estilos_dos_textos=novo.estilos_dos_textos,
        )


class SecaoDaLegenda(_Painel):
    def __init__(self, tentar: Tentar, parent: QWidget | None = None):
        super().__init__(tentar, parent)
        self.tracos: list[TracoDoPainel] = []
        self.colunas = QSpinBox()
        self.colunas.setObjectName("colunas_da_legenda")
        self.colunas.setRange(0, fig.COLUNAS_DA_LEGENDA)
        self.colunas.setSpecialValueText(self.tr("automáticas"))
        self.colunas.setKeyboardTracking(False)
        self.colunas.valueChanged.connect(
            lambda v: self._trocar(self.tr("Mudar as colunas da legenda"), legenda_colunas=v)
        )
        self.moldura = QComboBox()
        self.moldura.setObjectName("moldura_da_legenda")
        for id_, nome in fig.MOLDURAS.items():
            self.moldura.addItem(self.tr(nome), id_)
        self.moldura.activated.connect(
            lambda _i: self._trocar(self.tr("Mudar a moldura da legenda"), legenda_moldura=self.moldura.currentData())
        )
        self.fundo = QLineEdit()
        self.fundo.setObjectName("fundo_da_legenda")
        self.fundo.setPlaceholderText(self.tr("#rrggbb (vazio: o de sempre)"))
        self.fundo.editingFinished.connect(self._fundo)
        self.entradas = QListWidget()
        self.entradas.setObjectName("entradas_da_legenda")
        self.entradas.setToolTip(self.tr("Arraste para mudar a ordem; desmarque para tirar da legenda"))
        self.entradas.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.entradas.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.entradas.setMaximumHeight(120)
        self.entradas.setWordWrap(True)  # o nome de uma captura é comprido
        self.entradas.setResizeMode(QListView.ResizeMode.Adjust)
        self.entradas.itemChanged.connect(lambda _i: self._entradas())
        self.entradas.model().rowsMoved.connect(lambda *_a: self._entradas())
        self.quadro = secao(
            self.tr("Legenda"),
            [
                (self.tr("Colunas"), self.colunas),
                (self.tr("Moldura"), self.moldura),
                (self.tr("Fundo"), self.fundo),
                (self.tr("Entradas"), self.entradas),
            ],
            chave="legenda_do_painel_secao",
        )
        self._coluna(self.quadro)

    def mostrar(self, figura: Figura, painel: Painel, tracos: list[TracoDoPainel]) -> None:
        self.figura, self.painel, self.tracos = figura, painel, list(tracos)
        self._enchendo = True
        try:
            self.colunas.setValue(painel.legenda_colunas)
            self.moldura.setCurrentIndex(max(0, self.moldura.findData(painel.legenda_moldura)))
            self.fundo.setText(painel.legenda_fundo)
            ordem = {t: k for k, t in enumerate(painel.legenda_ordem)}
            self.entradas.clear()
            for t in sorted(self.tracos, key=lambda t: ordem.get(t.id, len(ordem))):
                nome = painel.estilo_do_traco(t.id).nome or t.nome
                item = QListWidgetItem(nome)
                item.setData(Qt.ItemDataRole.UserRole, t.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled)
                item.setCheckState(
                    Qt.CheckState.Unchecked if t.id in painel.legenda_escondidas else Qt.CheckState.Checked
                )
                self.entradas.addItem(item)
        finally:
            self._enchendo = False

    def _fundo(self) -> None:
        texto = self.fundo.text().strip()
        try:
            self._trocar(self.tr("Mudar o fundo da legenda"), legenda_fundo=texto)
        except FiguraInvalida:
            self.fundo.setText(self.painel.legenda_fundo if self.painel is not None else "")

    def _entradas(self) -> None:
        if self._enchendo or self.painel is None:
            return
        ids = [self.entradas.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.entradas.count())]
        escondidas = tuple(
            self.entradas.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.entradas.count())
            if self.entradas.item(i).checkState() != Qt.CheckState.Checked
        )
        natural = [t.id for t in self.tracos]
        self._trocar(
            self.tr("Mudar as entradas da legenda"),
            legenda_ordem=tuple(ids) if ids != natural else (),
            legenda_escondidas=escondidas,
        )
