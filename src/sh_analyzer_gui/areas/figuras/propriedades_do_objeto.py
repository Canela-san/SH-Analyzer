"""As propriedades dos objetos escolhidos na página das Figuras (docs/plan-v1.5.md, FIG-03 e FIG-05): o lugar e o tamanho, o
arranjo, o texto, o traço, o fundo e o que é de cada tipo. Com vários escolhidos, cada campo mostra o valor comum, e
mudar vale para todos.

Quem muda a figura é o ``EditorDeItens``: cada campo é um passo de desfazer, e um número girado junta os seguidos.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ... import idioma
from ...componentes.basicos import Botao
from ...dados.arrumar import Quadro, letra_da_figura
from ...dados.figura import Figura, Painel
from ...dados.objetos_da_pagina import (
    ABERTOS,
    ALINHAMENTOS,
    DE_TEXTO,
    FAMILIAS_DO_OBJETO,
    FORMAS_DO_BALAO,
    LIGACOES,
    PONTAS,
    TIPOS,
    TRACOS_DO_OBJETO,
    VERTICAIS,
    Objeto,
)
from .campos import BotaoDeCor, LugarETamanho, botao, escolha, fileira, mostrar_a_escolha
from .editor_de_itens import ALINHAR, DISTRIBUIR, IGUALAR, ORDENAR
from .secoes import SecaoDaFigura, campo_decimal, mostrar_linha, secao

if TYPE_CHECKING:
    from .editor_de_itens import EditorDeItens

COM_FUNDO = ("retangulo", "elipse", "poligono", "texto", "balao", "chamada", "legenda", "imagem", "qr", "equacao")
COM_CANTOS = ("retangulo", "texto", "balao", "imagem", "legenda", "equacao")
SEM_TRACO = ("texto", "equacao", "qr")
COM_LETRAS = (*DE_TEXTO, "legenda")
COM_CAIXA_DE_TEXTO = ("texto", "balao", "chamada", "legenda", "equacao")
ICONES_DE_ALINHAR = {
    "esquerda": "alinhar_esquerda",
    "centro": "alinhar_centro",
    "direita": "alinhar_direita",
    "cima": "alinhar_cima",
    "meio": "alinhar_meio",
    "baixo": "alinhar_baixo",
}
ICONES_DE_DISTRIBUIR = {"x": "distribuir_x", "y": "distribuir_y"}
ICONES_DE_IGUALAR = {"largura": "mesma_largura", "altura": "mesma_altura", "ambos": "mesmo_tamanho"}
ICONES_DA_ORDEM = {"frente": "frente", "avancar": "cima", "recuar": "baixo", "tras": "tras"}
ICONES_DO_TEXTO = {"esquerda": "texto_a_esquerda", "centro": "texto_no_meio", "direita": "texto_a_direita"}


class Arranjo(QWidget):
    """Alinhar, distribuir, igualar e a ordem, em botões. Um item só se alinha na página."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.itens: EditorDeItens | None = None
        self.alinhar = {
            c: botao(idioma.t(ALINHAR[c]), i, lambda c=c: self._pedir("alinhar", c))
            for c, i in ICONES_DE_ALINHAR.items()
        }
        self.distribuir = {
            c: botao(idioma.t(DISTRIBUIR[c]), i, lambda c=c: self._pedir("distribuir", c))
            for c, i in ICONES_DE_DISTRIBUIR.items()
        }
        self.igualar = {
            c: botao(idioma.t(IGUALAR[c]), i, lambda c=c: self._pedir("igualar", c))
            for c, i in ICONES_DE_IGUALAR.items()
        }
        self.ordem = {
            c: botao(idioma.t(ORDENAR[c]), i, lambda c=c: self._pedir("na_ordem", c))
            for c, i in ICONES_DA_ORDEM.items()
        }
        self.travar = botao(self.tr("Travar (Ctrl+L)"), "cadeado", lambda: self._pedir("travar"), liga=True)
        self.agrupar = botao(self.tr("Agrupar (Ctrl+G)"), "agrupar", self._agrupar, liga=True)
        self.dica = QLabel()
        self.dica.setObjectName("rotulo_da_propriedade")
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(4)
        coluna.addWidget(self.dica)
        coluna.addLayout(fileira(*self.alinhar.values(), vao=2))
        coluna.addLayout(fileira(*self.distribuir.values(), *self.igualar.values(), vao=2))
        coluna.addLayout(fileira(*self.ordem.values(), self.agrupar, self.travar, vao=2))

    def _pedir(self, metodo: str, *args) -> None:
        if self.itens is not None:
            getattr(self.itens, metodo)(*args)

    def _agrupar(self) -> None:
        self._pedir("agrupar" if self.agrupar.isChecked() else "desagrupar")

    def mostrar(self, itens: list[Painel | Objeto]) -> None:
        n = len(itens)
        self.dica.setText(self.tr("Um pelo outro") if n > 1 else self.tr("Na página"))
        for b in self.igualar.values():
            b.setEnabled(n > 1)
        for b in self.distribuir.values():
            b.setEnabled(n > 2)
        grupos = {i.grupo for i in itens}
        self.agrupar.setChecked(n > 0 and len(grupos) == 1 and "" not in grupos)
        self.agrupar.setEnabled(n > 1 or self.agrupar.isChecked())
        self.travar.setChecked(n > 0 and all(i.travado for i in itens))


class PropriedadesDoObjeto(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("propriedades_do_objeto")
        self.itens: EditorDeItens | None = None
        self.figura: Figura | None = None
        self.escolhidos: list[Objeto] = []
        self._mostrados: tuple[Figura, list[Painel | Objeto], Quadro | None] | None = None
        self._enchendo = False
        self.secoes: dict[str, SecaoDaFigura] = {}
        self.coluna = QVBoxLayout(self)
        self.coluna.setContentsMargins(0, 0, 0, 0)
        self.coluna.setSpacing(6)
        self._criar_o_lugar()
        self._criar_o_texto()
        self._criar_o_que_e_do_tipo()
        self._criar_o_traco()
        self._criar_o_fundo()

    # ------------------------------------------------------------------ criar

    def _por(self, chave: str, titulo: str, linhas) -> SecaoDaFigura:
        quadro = secao(titulo, linhas, chave=f"objeto_{chave}", pai=self)
        self.secoes[chave] = quadro
        self.coluna.addWidget(quadro)
        return quadro

    def _numero(self, campo: str, sufixo: str, minimo: float, maximo: float, passo: float, texto: str, casas: int = 1):
        n = campo_decimal(sufixo, minimo, maximo, passo, casas)
        n.setObjectName(f"objeto_{campo}")
        n.valueChanged.connect(lambda v: self._mudar(texto, True, **{campo: v}))
        return n

    def _cor(self, campo: str, nome: str, texto: str, sem_cor: str = "") -> BotaoDeCor:
        b = BotaoDeCor(nome, sem_cor)
        b.setObjectName(f"objeto_{campo}")
        b.corMudou.connect(lambda c: self._mudar(texto, **{campo: c}))
        return b

    def _criar_o_lugar(self) -> None:
        self.lugar = LugarETamanho()
        self.lugar.valorMudou.connect(self._no_lugar)
        self.arranjo = Arranjo()
        coluna = QVBoxLayout()
        coluna.setSpacing(8)
        coluna.addWidget(self.lugar)
        coluna.addWidget(self.arranjo)
        self._por("lugar", self.tr("Posição e tamanho"), [("", coluna)])

    def _criar_o_texto(self) -> None:
        self.editar = Botao(self.tr("Editar o texto"), "secundario", "caneta")
        self.editar.setObjectName("editar_o_texto_do_objeto")
        self.editar.setToolTip(self.tr("O duplo clique no objeto, na página, faz o mesmo"))
        self.editar.clicked.connect(self._editar)
        self.familia = escolha(
            self.tr("Fonte"),
            {f: f or idioma.t("a da figura") for f in FAMILIAS_DO_OBJETO},
            lambda v: self._mudar(self.tr("Mudar a fonte"), familia=v),
        )
        self.familia.setObjectName("objeto_familia")
        self.tamanho = self._numero("tamanho_pt", "pt", 1.0, 400.0, 1.0, self.tr("Mudar o tamanho do texto"))
        self.cor_do_texto = self._cor("cor_do_texto", self.tr("Cor do texto"), self.tr("Mudar a cor do texto"))
        self.negrito = botao(self.tr("Negrito (Ctrl+B)"), "negrito", lambda: self._estilo("negrito"), liga=True)
        self.italico = botao(self.tr("Itálico (Ctrl+I)"), "italico", lambda: self._estilo("italico"), liga=True)
        self.alinhamentos = {
            a: botao(idioma.t(ALINHAMENTOS[a]), i, lambda a=a: self._alinhar_o_texto(a), liga=True)
            for a, i in ICONES_DO_TEXTO.items()
        }
        self.vertical = escolha(
            self.tr("Na altura"), VERTICAIS, lambda v: self._mudar(self.tr("Mudar o lugar do texto"), vertical=v)
        )
        self.entrelinha = self._numero("entrelinha", "×", 0.5, 4.0, 0.05, self.tr("Mudar a entrelinha"), 2)
        self.margem = self._numero("margem_mm", "mm", 0.0, 200.0, 0.5, self.tr("Mudar a margem do texto"))
        self.sem_caixa = QCheckBox(self.tr("Do tamanho do texto"))
        self.sem_caixa.setObjectName("objeto_automatico")
        self.sem_caixa.setToolTip(self.tr("A caixa acompanha o texto; desligado, ele quebra a linha na largura dela"))
        self.sem_caixa.clicked.connect(self._automatico)
        self._por(
            "texto",
            self.tr("Texto"),
            [
                ("", self.editar),
                (self.tr("Fonte"), self.familia),
                (self.tr("Tamanho"), fileira(self.tamanho, self.cor_do_texto)),
                (self.tr("Estilo"), fileira(self.negrito, self.italico, *self.alinhamentos.values(), vao=2)),
                (self.tr("Na altura"), self.vertical),
                (self.tr("Entrelinha"), self.entrelinha),
                (self.tr("Margem"), self.margem),
                (self.tr("Caixa"), self.sem_caixa),
            ],
        )

    def _criar_o_que_e_do_tipo(self) -> None:
        self.forma = escolha(
            self.tr("Forma"), FORMAS_DO_BALAO, lambda v: self._mudar(self.tr("Mudar a forma do balão"), forma=v)
        )
        self.ligacao = escolha(
            self.tr("Aponta com"), LIGACOES, lambda v: self._mudar(self.tr("Mudar como ele aponta"), ligacao=v)
        )
        self._por("balao", self.tr("Balão"), [(self.tr("Forma"), self.forma), (self.tr("Aponta com"), self.ligacao)])

        self.arquivo = QLabel()
        self.arquivo.setObjectName("rotulo_da_propriedade")
        self.arquivo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.trocar = Botao(self.tr("Trocar…"), "secundario", "imagem")
        self.trocar.setObjectName("trocar_a_imagem")
        self.trocar.clicked.connect(lambda: self.itens is not None and self.itens.trocar_a_imagem())
        self.na_proporcao = Botao(self.tr("Na proporção"), "fantasma")
        self.na_proporcao.setObjectName("imagem_na_proporcao")
        self.na_proporcao.setToolTip(self.tr("Volta à proporção do arquivo, sem mudar a largura"))
        self.na_proporcao.clicked.connect(lambda: self.itens is not None and self.itens.imagem_na_proporcao())
        self.corte: list[QDoubleSpinBox] = []
        for nome in (self.tr("Esquerda"), self.tr("Cima"), self.tr("Direita"), self.tr("Baixo")):
            campo = campo_decimal("%", 0.0, 95.0, 1.0)
            campo.setToolTip(self.tr("Cortar: {}").format(nome.lower()))
            campo.setAccessibleName(campo.toolTip())
            campo.setObjectName("cortar_a_imagem" if not self.corte else f"cortar_a_imagem_{len(self.corte)}")
            campo.valueChanged.connect(self._cortar)
            self.corte.append(campo)
        cortes = QVBoxLayout()
        cortes.addLayout(fileira(*self.corte[:2]))
        cortes.addLayout(fileira(*self.corte[2:]))
        self._por(
            "imagem",
            self.tr("Imagem"),
            [
                (self.tr("Arquivo"), self.arquivo),
                ("", fileira(self.trocar, self.na_proporcao)),
                (self.tr("Cortar"), cortes),
            ],
        )

        self.paineis_da_legenda = QListWidget()
        self.paineis_da_legenda.setObjectName("paineis_da_legenda")
        self.paineis_da_legenda.setMaximumHeight(96)
        self.paineis_da_legenda.itemChanged.connect(self._mudou_os_paineis)
        self.colunas = QSpinBox()
        self.colunas.setObjectName("objeto_colunas")
        self.colunas.setRange(1, 6)
        self.colunas.setKeyboardTracking(False)
        self.colunas.valueChanged.connect(
            lambda v: self._mudar(self.tr("Mudar as colunas da legenda"), True, colunas=v)
        )
        self._por(
            "legenda",
            self.tr("Legenda"),
            [(self.tr("Traços de"), self.paineis_da_legenda), (self.tr("Colunas"), self.colunas)],
        )

    def _criar_o_traco(self) -> None:
        self.cor = self._cor("cor", self.tr("Cor do traço"), self.tr("Mudar a cor do traço"))
        self.espessura = self._numero("espessura_pt", "pt", 0.0, 100.0, 0.5, self.tr("Mudar a espessura"))
        self.espessura.setSpecialValueText(self.tr("sem traço"))
        self.tracejado = escolha(
            self.tr("Traço"), TRACOS_DO_OBJETO, lambda v: self._mudar(self.tr("Mudar o tracejado"), tracejado=v)
        )
        self.ponta_inicio = escolha(
            self.tr("No começo"), PONTAS, lambda v: self._mudar(self.tr("Mudar a ponta"), ponta_inicio=v)
        )
        self.ponta_fim = escolha(
            self.tr("No fim"), PONTAS, lambda v: self._mudar(self.tr("Mudar a ponta"), ponta_fim=v)
        )
        self.traco = self._por(
            "traco",
            self.tr("Traço"),
            [
                (self.tr("Espessura"), fileira(self.espessura, self.cor)),
                (self.tr("Tipo"), self.tracejado),
                (self.tr("No começo"), self.ponta_inicio),
                (self.tr("No fim"), self.ponta_fim),
            ],
        )

    def _criar_o_fundo(self) -> None:
        self.fundo = self._cor("fundo", self.tr("Cor do fundo"), self.tr("Mudar o fundo"), self.tr("Sem fundo"))
        self.fundo2 = self._cor(
            "fundo2", self.tr("A segunda cor do degradê"), self.tr("Mudar o degradê"), self.tr("Sem degradê")
        )
        self.angulo = self._numero("angulo_do_fundo", "°", -180.0, 180.0, 15.0, self.tr("Girar o degradê"), 0)
        self.cantos = self._numero("raio_mm", "mm", 0.0, 500.0, 0.5, self.tr("Mudar os cantos"))
        self.sombra = QCheckBox(self.tr("Sombra"))
        self.sombra.setObjectName("objeto_sombra")
        self.sombra.clicked.connect(lambda v: self._mudar(self.tr("Mudar a sombra"), sombra=v))
        self.opacidade = campo_decimal("%", 0.0, 100.0, 5.0, 0)
        self.opacidade.setObjectName("objeto_opacidade")
        self.opacidade.valueChanged.connect(
            lambda v: self._mudar(self.tr("Mudar a opacidade"), True, opacidade=v / 100)
        )
        self.aparencia = self._por(
            "fundo",
            self.tr("Fundo e efeitos"),
            [
                (self.tr("Fundo"), fileira(self.fundo, self.fundo2, self.angulo)),
                (self.tr("Cantos"), self.cantos),
                (self.tr("Opacidade"), self.opacidade),
                ("", self.sombra),
            ],
        )

    # ------------------------------------------------------------------ mostrar

    def mostrar(self, figura: Figura, itens: list[Painel | Objeto], quadro: Quadro | None) -> None:
        """Os itens escolhidos; ``quadro``: a caixa do único ou a de todos."""
        agora = (figura.com(objetos=()), itens, quadro)
        self.figura = figura
        if agora == self._mostrados:  # mudou outra coisa da figura: aqui está tudo como era
            return
        self._mostrados = agora
        self.escolhidos = objetos = [i for i in itens if isinstance(i, Objeto)]
        tipos = {o.tipo for o in objetos}
        self._enchendo = True
        try:
            um = len(itens) == 1
            self.lugar.setVisible(um and quadro is not None)
            if um and quadro is not None:
                so = itens[0]
                automatico = isinstance(so, Objeto) and (so.automatico or so.tipo in ABERTOS or so.tipo == "texto")
                self.lugar.mostrar(quadro, figura.unidade, isinstance(so, Objeto), automatico)
            self.arranjo.mostrar(itens)
            self._mostrar_as_secoes(objetos, tipos)
            if objetos:
                self._mostrar_o_texto(figura, objetos)
                self._mostrar_o_resto(figura, objetos)
        finally:
            self._enchendo = False

    def _mostrar_as_secoes(self, objetos: list[Objeto], tipos: set[str]) -> None:
        so_objetos = bool(objetos)
        self.secoes["texto"].setVisible(so_objetos and tipos <= set(COM_LETRAS))
        self.secoes["balao"].setVisible(so_objetos and tipos <= {"balao", "chamada"})
        self.secoes["imagem"].setVisible(tipos == {"imagem"} and len(objetos) == 1)
        self.secoes["legenda"].setVisible(tipos == {"legenda"} and len(objetos) == 1)
        self.secoes["traco"].setVisible(so_objetos and not tipos & set(SEM_TRACO))
        self.secoes["fundo"].setVisible(so_objetos)

    def _mostrar_o_texto(self, figura: Figura, objetos: list[Objeto]) -> None:
        tipos = {o.tipo for o in objetos}
        quadro, um = self.secoes["texto"], len(objetos) == 1
        qr = tipos == {"qr"} and um
        if qr:  # o que o código leva: só o botão
            self.secoes["texto"].show()
        com_letras = tipos <= set(COM_LETRAS)
        self.editar.setVisible(um and not tipos & {"legenda"})
        for campo in (self.familia, self.vertical, self.entrelinha, self.margem, self.sem_caixa):
            mostrar_linha(quadro, campo, com_letras)
        for campo in (self.tamanho, self.cor_do_texto, self.negrito, self.italico, *self.alinhamentos.values()):
            campo.setVisible(com_letras)
        mostrar_linha(quadro, self.sem_caixa, tipos == {"texto"})
        mostrar_linha(quadro, self.vertical, tipos <= {"balao", "chamada"})
        mostrar_a_escolha(self.familia, [o.familia for o in objetos])
        self.tamanho.setValue(objetos[0].tamanho_pt or letra_da_figura(figura, objetos[0]))
        self._cor_comum(self.cor_do_texto, [o.cor_do_texto for o in objetos])
        self.negrito.setChecked(all(o.negrito for o in objetos))
        self.italico.setChecked(all(o.italico for o in objetos))
        for a, b in self.alinhamentos.items():
            b.setChecked(all(o.alinhamento == a for o in objetos))
        mostrar_a_escolha(self.vertical, [o.vertical for o in objetos])
        self.entrelinha.setValue(objetos[0].entrelinha)
        self.margem.setValue(objetos[0].margem_mm)
        self.sem_caixa.setChecked(all(o.automatico for o in objetos))

    def _mostrar_o_resto(self, figura: Figura, objetos: list[Objeto]) -> None:
        o, tipos = objetos[0], {x.tipo for x in objetos}
        mostrar_a_escolha(self.forma, [x.forma for x in objetos])
        mostrar_a_escolha(self.ligacao, [x.ligacao for x in objetos])
        self._cor_comum(self.cor, [x.cor for x in objetos])
        self.espessura.setValue(o.espessura_pt)
        mostrar_a_escolha(self.tracejado, [x.tracejado for x in objetos])
        for campo, nome in ((self.ponta_inicio, "ponta_inicio"), (self.ponta_fim, "ponta_fim")):
            mostrar_a_escolha(campo, [getattr(x, nome) for x in objetos])
            mostrar_linha(self.traco, campo, tipos <= set(ABERTOS))
        com_fundo = tipos <= set(COM_FUNDO)
        self._cor_comum(self.fundo, [x.fundo for x in objetos])
        self._cor_comum(self.fundo2, [x.fundo2 for x in objetos])
        self.angulo.setValue(o.angulo_do_fundo)
        for campo in (self.fundo, self.fundo2, self.angulo):
            campo.setVisible(com_fundo)
        self.fundo2.setEnabled(bool(o.fundo))
        self.angulo.setEnabled(bool(o.fundo2))
        self.cantos.setValue(o.raio_mm)
        mostrar_linha(self.aparencia, self.cantos, tipos <= set(COM_CANTOS))
        self.sombra.setChecked(all(x.sombra for x in objetos))
        self.opacidade.setValue(round(100 * o.opacidade))
        if tipos == {"imagem"}:
            self._mostrar_a_imagem(o)
        elif tipos == {"legenda"}:
            self._mostrar_a_legenda(figura, o)

    def _mostrar_a_imagem(self, o: Objeto) -> None:
        nome = o.arquivo.replace("\\", "/").rsplit("/", 1)[-1]
        self.arquivo.setText(self.arquivo.fontMetrics().elidedText(nome, Qt.TextElideMode.ElideMiddle, 200))
        self.arquivo.setToolTip(o.arquivo)
        for campo, parte in zip(self.corte, o.corte, strict=True):
            campo.setValue(100 * parte)

    def _mostrar_a_legenda(self, figura: Figura, o: Objeto) -> None:
        rotulos = figura.rotulos()
        self.paineis_da_legenda.clear()
        for k, p in enumerate(figura.em_ordem()):
            item = QListWidgetItem(self.tr("Painel {}").format(rotulos[p.id] or k + 1))
            item.setData(Qt.ItemDataRole.UserRole, p.id)
            marcado = not o.paineis or p.id in o.paineis
            item.setCheckState(Qt.CheckState.Checked if marcado else Qt.CheckState.Unchecked)
            self.paineis_da_legenda.addItem(item)
        self.colunas.setValue(o.colunas)

    @staticmethod
    def _cor_comum(b: BotaoDeCor, cores: list[str]) -> None:
        b.mostrar(cores[0], varias=any(c != cores[0] for c in cores))

    # ------------------------------------------------------------------ mudar

    def _mudar(self, texto: str, juntar: bool = False, **campos) -> None:
        if not self._enchendo and self.itens is not None:
            self.itens.campos(texto, juntar, **campos)

    def _no_lugar(self, nome: str, valor: float) -> None:
        if not self._enchendo and self.itens is not None:
            texto = (
                self.tr("Girar") if nome == "giro" else self.tr("Mover") if nome in "xy" else self.tr("Mudar o tamanho")
            )
            campos: dict[str, Any] = {nome: valor}
            self.itens.quadro(texto, True, **campos)

    def _editar(self) -> None:
        if self.itens is not None and self.escolhidos:
            self.itens.editar_o_texto(self.escolhidos[0].id)

    def _estilo(self, nome: str) -> None:
        """O negrito e o itálico do objeto inteiro: os trechos que diferem dele voltam ao dele."""
        b: QWidget = getattr(self, nome)
        ligado = b.isChecked()  # pyright: ignore[reportAttributeAccessIssue]
        if self.itens is not None:
            self.itens.estilo_do_texto(nome, ligado)

    def _alinhar_o_texto(self, como: str) -> None:
        self._mudar(self.tr("Alinhar o texto"), alinhamento=como)

    def _automatico(self, ligado: bool) -> None:
        if self.itens is not None:
            self.itens.caixa_do_texto(automatica=ligado)

    def _cortar(self, _valor: float) -> None:
        self._mudar(self.tr("Cortar a imagem"), True, corte=tuple(round(c.value() / 100, 4) for c in self.corte))

    def _mudou_os_paineis(self, _item) -> None:
        lista = self.paineis_da_legenda
        itens = [lista.item(k) for k in range(lista.count())]
        marcados = tuple(i.data(Qt.ItemDataRole.UserRole) for i in itens if i.checkState() == Qt.CheckState.Checked)
        if marcados:
            todos = len(marcados) == len(itens)
            self._mudar(self.tr("Mudar os traços da legenda"), paineis=() if todos else marcados)


def titulo_dos_itens(itens: list[Painel | Objeto]) -> tuple[str, str]:
    """O nome e o tipo do que está escolhido: ("Medido com o…", "Texto") ou ("3 itens", "escolhidos")."""
    if len(itens) == 1 and isinstance(itens[0], Objeto):
        o = itens[0]
        tipo = idioma.t(TIPOS[o.tipo])
        nome = idioma.t(o.rotulo)
        return nome, "" if nome == tipo else tipo
    return idioma.t("{} itens").format(len(itens)), idioma.t("escolhidos")


__all__ = ["Arranjo", "PropriedadesDoObjeto", "titulo_dos_itens"]
