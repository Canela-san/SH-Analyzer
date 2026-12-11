"""Os textos e a legenda nas propriedades da figura (docs/gui-melhorias.md, 5.4):

* **no painel** (:class:`SecaoDosTextos`): o título do painel (no meio, em cima; o rótulo continua à esquerda) e o
  estilo de um texto só: o tamanho e o peso do rótulo, do título e do nome de cada eixo, por cima do estilo da figura;
* **a legenda do painel** (:class:`SecaoDaLegenda`): as colunas, a moldura, o fundo e as entradas, numa lista que se
  arrasta para mudar a ordem e se desmarca para esconder uma;
* **na figura** (:class:`SecaoDosTextosLivres`): a legenda única (embaixo, fora dos painéis) e os textos livres, fora
  dos eixos (a nota de rodapé; com a seta, a que liga dois painéis). Eles também se arrastam e se editam na página.
"""

from __future__ import annotations

from typing import cast

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...componentes.basicos import Botao
from ...dados import figura as fig
from ...dados.figura import Figura, FiguraInvalida, Painel, TextoLivre
from ...modelo.objetos import novo_id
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


class SecaoDosTextosLivres(QWidget):
    """A legenda única e os textos livres da figura (``tentar(criar, texto, juntar)``, como nas outras seções)."""

    def __init__(self, tentar: Tentar, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("textos_da_figura")
        self.tentar = tentar
        self.figura: Figura | None = None
        self._enchendo = False
        self.legenda_unica = QCheckBox(self.tr("Uma só, embaixo da figura"))
        self.legenda_unica.setObjectName("legenda_unica")
        self.legenda_unica.setToolTip(
            self.tr("Os traços de todos os painéis numa legenda só, fora deles (um nome que se repete entra uma vez)")
        )
        self.legenda_unica.toggled.connect(
            lambda v: self._mudar(lambda f: f.com(legenda_unica=v), self.tr("Mudar a legenda única"))
        )
        self.lista = QListWidget()
        self.lista.setObjectName("lista_dos_textos_livres")
        self.lista.setMaximumHeight(96)
        self.lista.currentRowChanged.connect(lambda _r: self._mostrar_o_texto())
        self.por = Botao(self.tr("Pôr um texto"), "secundario", "mais")
        self.por.setObjectName("por_um_texto_livre")
        self.por.clicked.connect(self.por_um_texto)
        self.tirar = Botao(self.tr("Tirar"), "fantasma", "x")
        self.tirar.setObjectName("tirar_o_texto_livre")
        self.tirar.clicked.connect(self._tirar)
        botoes = QHBoxLayout()
        botoes.addWidget(self.por)
        botoes.addWidget(self.tirar)
        botoes.addStretch(1)
        self.texto = QLineEdit()
        self.texto.setObjectName("texto_livre")
        self.texto.setToolTip(
            self.tr(
                "O texto (aceita a matemática entre $); ele também se edita com o duplo clique "
                "na página e anda com o arrasto"
            )
        )
        self.texto.editingFinished.connect(
            lambda: self._no_texto(self.tr("Mudar o texto livre"), texto=self.texto.text())
        )
        self.lugar_x, self.lugar_y = (campo_decimal("%", -20.0, 120.0, PASSO_DA_POSICAO) for _ in range(2))
        self.seta_x, self.seta_y = (campo_decimal("%", -20.0, 120.0, PASSO_DA_POSICAO) for _ in range(2))
        for nome, campo, texto in cast(  # o x e o y são também métodos do QWidget
            "tuple[tuple[str, QDoubleSpinBox, str], ...]",
            (
                ("x_do_texto_livre", self.lugar_x, self.tr("Lugar do texto, x")),
                ("y_do_texto_livre", self.lugar_y, self.tr("Lugar do texto, y")),
                ("x_da_seta", self.seta_x, self.tr("Ponta da seta, x")),
                ("y_da_seta", self.seta_y, self.tr("Ponta da seta, y")),
            ),
        ):
            campo.setObjectName(nome)
            campo.setAccessibleName(texto)
            campo.valueChanged.connect(lambda _v: self._posicao())
        self.tamanho = campo_decimal("pt", 0.0, 72.0, 0.5)
        self.tamanho.setObjectName("tamanho_do_texto_livre")
        self.tamanho.setSpecialValueText(self.tr("o da figura"))
        self.tamanho.valueChanged.connect(
            lambda v: self._no_texto(
                self.tr("Mudar o tamanho do texto"), True, tamanho_pt=v if v >= 4.0 or v == 0 else 4.0
            )
        )
        self.negrito = QCheckBox(self.tr("Negrito"))
        self.negrito.setObjectName("negrito_do_texto_livre")
        self.negrito.toggled.connect(lambda v: self._no_texto(self.tr("Mudar o texto livre"), negrito=v))
        self.com_seta = QCheckBox(self.tr("Com seta"))
        self.com_seta.setObjectName("seta_do_texto_livre")
        self.com_seta.toggled.connect(self._seta)
        lugar = QHBoxLayout()
        lugar.addWidget(self.lugar_x)
        lugar.addWidget(self.lugar_y)
        seta = QHBoxLayout()
        seta.addWidget(self.seta_x)
        seta.addWidget(self.seta_y)
        estilo = QHBoxLayout()
        estilo.addWidget(self.tamanho, 1)
        estilo.addWidget(self.negrito)
        self.quadro = secao(
            self.tr("Textos da figura"),
            [
                (self.tr("Legenda"), self.legenda_unica),
                (self.tr("Textos"), self.lista),
                ("", botoes),
                (self.tr("Texto"), self.texto),
                (self.tr("Lugar (x, y)"), lugar),
                (self.tr("Seta"), self.com_seta),
                (self.tr("Ponta (x, y)"), seta),
                (self.tr("Tamanho"), estilo),
            ],
            chave="textos_da_figura",
        )
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(self.quadro)

    @property
    def atual(self) -> TextoLivre | None:
        k = self.lista.currentRow()
        return self.figura.textos[k] if self.figura is not None and 0 <= k < len(self.figura.textos) else None

    def mostrar(self, figura: Figura | None) -> None:
        anterior = self.atual.id if self.atual is not None else None
        self.figura = figura
        self._enchendo = True
        try:
            self.legenda_unica.setChecked(bool(figura is not None and figura.legenda_unica))
            self.lista.clear()
            for t in figura.textos if figura is not None else ():
                self.lista.addItem(" ".join(t.texto.split()) or self.tr("(só a seta)"))
            ids = [t.id for t in figura.textos] if figura is not None else []
            self.lista.setCurrentRow(ids.index(anterior) if anterior in ids else (len(ids) - 1 if ids else -1))
        finally:
            self._enchendo = False
        self._mostrar_o_texto()

    def escolher(self, id_: str) -> None:
        ids = [t.id for t in self.figura.textos] if self.figura is not None else []
        if id_ in ids:
            self.lista.setCurrentRow(ids.index(id_))

    def _mostrar_o_texto(self) -> None:
        t = self.atual
        for campo in (self.texto, self.lugar_x, self.lugar_y, self.tamanho, self.negrito, self.com_seta, self.tirar):
            campo.setEnabled(t is not None)
        self._enchendo = True
        try:
            if t is not None:
                self.texto.setText(t.texto)
                self.lugar_x.setValue(100 * t.x)
                self.lugar_y.setValue(100 * t.y)
                self.tamanho.setValue(t.tamanho_pt)
                self.negrito.setChecked(t.negrito)
                self.com_seta.setChecked(t.seta is not None)
                if t.seta is not None:
                    self.seta_x.setValue(100 * t.seta[0])
                    self.seta_y.setValue(100 * t.seta[1])
            for campo in (self.seta_x, self.seta_y):
                campo.setEnabled(t is not None and t.seta is not None)
        finally:
            self._enchendo = False

    def _mudar(self, criar, texto: str, juntar: bool = False) -> None:
        if self._enchendo or self.figura is None:
            return
        figura = self.figura
        self.tentar(lambda: criar(figura), texto, juntar)

    def _no_texto(self, nome_do_passo: str, juntar: bool = False, **campos) -> None:
        t = self.atual
        if t is None or self._enchendo:
            return
        novo = t.com(**campos)
        if novo != t:
            self._mudar(
                lambda f: f.com(textos=tuple(novo if x.id == t.id else x for x in f.textos)), nome_do_passo, juntar
            )

    def _posicao(self) -> None:
        t = self.atual
        if t is None or self._enchendo:
            return
        seta = (self.seta_x.value() / 100, self.seta_y.value() / 100) if t.seta is not None else None
        self._no_texto(
            self.tr("Mover o texto livre"), True, x=self.lugar_x.value() / 100, y=self.lugar_y.value() / 100, seta=seta
        )

    def _seta(self, ligada: bool) -> None:
        t = self.atual
        if t is None or self._enchendo:
            return
        self._no_texto(
            self.tr("Mudar a seta do texto"), seta=(min(t.x + 0.1, 1.0), min(t.y + 0.15, 1.0)) if ligada else None
        )

    def por_um_texto(self) -> None:
        """Um texto novo, embaixo no meio da página (a nota de rodapé), escolhido para editar."""
        if self.figura is None:
            return
        novo = TextoLivre(novo_id(), self.tr("Nota"), 0.5, 0.03)
        self._mudar(lambda f: f.com(textos=f.textos + (novo,)), self.tr("Pôr um texto na figura"))

    def _tirar(self) -> None:
        t = self.atual
        if t is not None:
            self._mudar(
                lambda f: f.com(textos=tuple(x for x in f.textos if x.id != t.id)), self.tr("Tirar o texto da figura")
            )


__all__ = ["SecaoDaLegenda", "SecaoDosTextos", "SecaoDosTextosLivres"]
