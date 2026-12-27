"""As propriedades do que está escolhido na página das Figuras (à direita; docs/plan-v1.5.md, FIG-05), sem abas: sem nada
escolhido, a **página** (o tamanho, o fundo, as margens, o estilo, a grade); num painel, o **painel** (a vista, os eixos, os
traços, a legenda, o inset, as anotações); num objeto livre, o **objeto** (``propriedades_do_objeto.py``). A **exportação**
abre no lugar delas pelo botão Exportar e fecha pelo x. Cada seção fecha pela seta do título e fica lembrada
(``secoes.secao``).

Cada mudança sai como a figura nova (``mudar``), que a área empilha como um passo de desfazer (``MudarFigura``); os números
girados juntam os passos seguidos. Congelar pede a cópia da vista à área (``congelarPedido``): ela é que conhece o projeto e
o que a vista mostra.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ... import idioma
from ...areas.figuras.secoes import SecaoDaFigura
from ...componentes.basicos import Botao, RolagemVertical, Segmentado
from ...dados import figura as fig
from ...dados.arrumar import quadro_do_painel
from ...dados.desenho_da_figura import EixosDoPainel
from ...dados.figura import Figura, FiguraInvalida, Painel
from ...tema.aplicar import aparencia
from .anotacoes import SecaoDasAnotacoes, SecaoDoInset
from .campos import BotaoDeCor, CampoDaPagina, LugarETamanho, botao, escolha, fileira
from .elementos import SecaoDosEixos, SecaoDosTracos, TracoDoPainel
from .estilo import SecaoDoEstilo
from .exportacao import SecaoDeExportacao
from .painel_de_inserir import tamanho_da_pagina
from .propriedades_do_objeto import Arranjo, PropriedadesDoObjeto, titulo_dos_itens
from .secoes import campo_decimal, secao
from .textos_e_legenda import SecaoDaLegenda, SecaoDosTextos

IDIOMAS = ("pt-BR", "en")
TIPOS = {
    "tempo": "tempo",
    "espectro": "espectro",
    "bandas": "bandas",
    "espectrograma": "espectrograma",
    "harmonicos": "harmônicos",
}


ABAS = ("figura", "painel", "objeto", "exportar")
"""As páginas da coluna, uma por tipo de escolha."""
DENTRO_DO_PAINEL = {"elemento": "inset_ligado"}
"""O que já foi uma aba e agora é um pedaço da página do painel."""


OPACIDADE_DO_VEU = 0.55
"""O véu da coluna sem figura: quanto da cor do fundo cobre o que está embaixo (tudo fica mais claro, por igual)."""


class _Veu(QWidget):
    """A cor do fundo, meio transparente, por cima da coluna inteira (as abas, os campos, os títulos): o apagado de
    quando não há figura, junto do cinza do ``:disabled`` do tema, que sozinho mal se vê nos títulos e nos campos.

    Um widget por cima, e não um ``QGraphicsOpacityEffect`` na coluna: com o efeito, o campo que o mouse fazia
    redesenhar saía sem ele (e ficava assim), e a coluna meio transparente deixava ver o que estava antes ali (o
    painel da Análise). O véu é composto como qualquer widget: o que se redesenha embaixo passa por ele.
    """

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("veu_sem_figura")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _evento) -> None:
        cor = QColor(aparencia().tema.superficie)
        cor.setAlphaF(OPACIDADE_DO_VEU)
        QPainter(self).fillRect(self.rect(), cor)


class Coluna(QWidget):
    """Uma página da coluna: o que está escolhido, em cima, e as seções dele numa rolagem."""

    def __init__(self, chave: str, titulo: str, parent: QWidget):
        super().__init__(parent)
        self.titulo = QLabel(titulo)
        self.titulo.setObjectName("titulo_das_propriedades")
        self.detalhe = QLabel()
        self.detalhe.setObjectName("detalhe_das_propriedades")
        nomes = QVBoxLayout()
        nomes.setSpacing(0)
        nomes.addWidget(self.titulo)
        nomes.addWidget(self.detalhe)
        cabeca = QWidget(self)
        cabeca.setObjectName("cabeca_das_propriedades")
        self.cabeca = QHBoxLayout(cabeca)
        self.cabeca.setContentsMargins(16, 10, 10, 8)
        self.cabeca.addLayout(nomes, 1)
        self.rolagem = RolagemVertical(self)
        self.rolagem.setObjectName(f"aba_{chave}_da_figura")
        self.rolagem.setAccessibleName(titulo)
        conteudo = QWidget(self.rolagem)
        conteudo.setObjectName("conteudo_das_propriedades")
        self.coluna = QVBoxLayout(conteudo)
        self.coluna.setContentsMargins(16, 0, 16, 16)
        self.coluna.setSpacing(6)
        self.rolagem.setWidget(conteudo)
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.setSpacing(0)
        fora.addWidget(cabeca)
        fora.addWidget(self.rolagem, 1)

    def nomear(self, titulo: str, detalhe: str = "") -> None:
        # O nome longo (um texto, um arquivo) não alarga a coluna.
        self.titulo.setText(self.titulo.fontMetrics().elidedText(titulo, Qt.TextElideMode.ElideRight, 200))
        self.titulo.setToolTip(titulo)
        self.detalhe.setText(detalhe)
        self.detalhe.setVisible(bool(detalhe))


class PropriedadesDaFigura(QStackedWidget):
    mudar = Signal(object, str, bool)  # a figura nova, o texto do passo, se junta com o anterior
    congelarPedido = Signal(str, bool)  # o painel, congelar (ou religar)
    acrescentarPedido = Signal()
    apagarPedido = Signal()
    estiloParaTodasPedido = Signal()  # o estilo desta figura em todas as do projeto
    salvarModeloPedido = Signal()  # a figura (a grade, o estilo, a página) como modelo de figura
    imagemPedida = Signal(str, bool)  # o painel, pôr (pergunta o arquivo) ou tirar a imagem
    imagemDeFundoPedida = Signal()
    pranchetaPedida = Signal(bool)  # a composição livre ligada (cada painel onde está) ou a grade
    paginaPedida = Signal()  # largar a escolha: as propriedades da página

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("propriedades_da_figura")
        self._veu = _Veu(self)
        self.figura: Figura | None = None
        self.painel: Painel | None = None
        self.itens: list = []  # os itens escolhidos com a mão
        self._vistas: list[tuple[str, str, str]] = []
        self._enchendo = False
        self.eixos: dict[str, EixosDoPainel] = {}  # os do último desenho, por painel
        self.tracos_de: Callable[[Painel], list[TracoDoPainel]] = lambda _p: []

        nomes = (self.tr("Página"), self.tr("Painel"), self.tr("Objeto"), self.tr("Exportar"))
        self.paginas = {chave: Coluna(chave, nome, self) for chave, nome in zip(ABAS, nomes, strict=True)}
        self._colunas = {chave: pagina.coluna for chave, pagina in self.paginas.items()}
        for pagina in self.paginas.values():
            self.addWidget(pagina)
        for chave in ("painel", "objeto"):
            volta = Botao(self.tr("Página"), "fantasma", "pagina")
            volta.setObjectName("voltar_a_pagina")
            volta.setToolTip(self.tr("As propriedades da página inteira (ou clique fora dos itens dela)"))
            volta.clicked.connect(self.paginaPedida)
            self.paginas[chave].cabeca.addWidget(volta, 0, Qt.AlignmentFlag.AlignTop)
        self.fechar_exportacao = botao(self.tr("Fechar"), "x", self.mostrar_o_escolhido)
        self.fechar_exportacao.setObjectName("fechar_a_exportacao")
        self.paginas["exportar"].cabeca.addWidget(self.fechar_exportacao, 0, Qt.AlignmentFlag.AlignTop)
        self.coluna = self._colunas["figura"]

        # A página
        self.nome = QLineEdit()
        self.nome.setObjectName("nome_da_figura")
        self.nome.editingFinished.connect(self._nome)
        self.modelo = QComboBox()
        self.modelo.setObjectName("modelo_da_figura")
        for m in fig.MODELOS:
            self.modelo.addItem(idioma.t(m.nome), m.id)
        self.modelo.activated.connect(self._modelo)
        self.largura = CampoDaPagina(self.tr("Largura da página"), *fig.LARGURA_MM)
        self.largura.setObjectName("largura_da_figura")
        self.largura.mudouMm.connect(lambda v: self._tamanho(v, self._aberta.altura_mm))
        self.altura = CampoDaPagina(self.tr("Altura da página"), fig.ALTURA_MINIMA_MM, fig.LARGURA_MM[1])
        self.altura.setObjectName("altura_da_figura")
        self.altura.mudouMm.connect(lambda v: self._tamanho(self._aberta.largura_mm, v))
        self.unidade = escolha(self.tr("Unidade"), {u: u for u in fig.UNIDADES_DA_PAGINA}, self._unidade)
        self.unidade.setObjectName("unidade_da_figura")
        self.unidade.setMinimumContentsLength(3)
        self.virar = botao(self.tr("Trocar a largura pela altura (retrato ou paisagem)"), "virar", self._virar)
        self.virar.setObjectName("virar_a_pagina")
        self.fundo = BotaoDeCor(self.tr("Cor do fundo"), self.tr("Branco"))
        self.fundo.setObjectName("fundo_da_pagina")
        self.fundo.corMudou.connect(
            lambda c: self._tentar(lambda: self._aberta.com(fundo=c), self.tr("Mudar o fundo da página"))
        )
        self.imagem_de_fundo = Botao(self.tr("Imagem…"), "secundario", "imagem")
        self.imagem_de_fundo.setObjectName("imagem_de_fundo")
        self.imagem_de_fundo.clicked.connect(self.imagemDeFundoPedida)
        self.sem_imagem_de_fundo = botao(
            self.tr("Tirar a imagem de fundo"),
            "x",
            lambda: self._tentar(lambda: self._aberta.com(imagem_de_fundo=""), self.tr("Tirar a imagem de fundo")),
        )
        self.margens = CampoDaPagina(self.tr("Margens"), 0.0, 500.0)
        self.margens.setObjectName("margens_da_pagina")
        self.margens.setToolTip(
            self.tr("As linhas de guia em volta da página: os objetos grudam nelas; não se imprimem")
        )
        self.margens.mudouMm.connect(
            lambda v: self._tentar(
                lambda: self._aberta.com(margens_mm=(v,) * 4 if v else ()), self.tr("Mudar as margens"), juntar=True
            )
        )
        self.sangria = CampoDaPagina(self.tr("Sangria"), *fig.SANGRIA_MM)
        self.sangria.setObjectName("sangria_da_pagina")
        self.sangria.setToolTip(
            self.tr(
                "Quanto o fundo passa da borda, para a gráfica cortar sem deixar um fio branco (o comum são 3 mm). "
                "Ela só sai no arquivo com a opção Com a sangria, na exportação"
            )
        )
        self.sangria.mudouMm.connect(
            lambda v: self._tentar(lambda: self._aberta.com(sangria_mm=v), self.tr("Mudar a sangria"), juntar=True)
        )
        self.idioma = Segmentado([self.tr("1,5 (pt-BR)"), self.tr("1.5 (en)")])
        self.idioma.setObjectName("idioma_da_figura")
        self.idioma.escolhaMudou.connect(self._idioma)
        tamanho = QVBoxLayout()
        tamanho.setSpacing(4)
        lados = QHBoxLayout()
        lados.setSpacing(6)
        lados.addWidget(self.largura, 1)
        lados.addWidget(QLabel("×"))
        lados.addWidget(self.altura, 1)
        tamanho.addLayout(lados)
        tamanho.addLayout(fileira(self.unidade, self.virar))
        self._secao(
            self.tr("Página"),
            [
                (self.tr("Nome"), self.nome),
                (self.tr("Modelo"), self.modelo),
                (self.tr("Tamanho"), tamanho),
                (self.tr("Fundo"), fileira(self.fundo, self.imagem_de_fundo, self.sem_imagem_de_fundo)),
                (self.tr("Margens"), self.margens),
                (self.tr("Sangria"), self.sangria),
                (self.tr("Números"), self.idioma),
            ],
        )

        # O estilo da figura inteira
        self.estilo = SecaoDoEstilo(self._tentar, self.coluna.parentWidget())
        self.familia, self.texto_pt = self.estilo.familia, self.estilo.tamanhos["texto_pt"]
        self.coluna.addWidget(self.estilo)
        # Reaproveitar: o estilo em todas as figuras, e a figura (sem os dados) como modelo para a próxima.
        self.para_todas = Botao(self.tr("Aplicar o estilo a todas as figuras"), "secundario", "paleta")
        self.para_todas.setObjectName("estilo_para_todas")
        self.para_todas.setToolTip(
            self.tr(
                "O estilo desta figura (a família, os tamanhos, as espessuras, a paleta) nas "
                "outras figuras do projeto, num passo de desfazer"
            )
        )
        self.para_todas.clicked.connect(self.estiloParaTodasPedido)
        self.salvar_modelo = Botao(self.tr("Salvar como modelo de figura…"), "fantasma", "disco")
        self.salvar_modelo.setObjectName("salvar_modelo_de_figura")
        self.salvar_modelo.setToolTip(
            self.tr(
                "A página, a grade, o estilo, os textos e a legenda desta figura com um "
                "nome: o + das figuras começa a próxima igual"
            )
        )
        self.salvar_modelo.clicked.connect(self.salvarModeloPedido)
        reaproveitar = QVBoxLayout()  # um embaixo do outro: lado a lado, não cabiam na lateral
        reaproveitar.setSpacing(4)
        reaproveitar.addWidget(self.para_todas, 0, Qt.AlignmentFlag.AlignLeft)
        reaproveitar.addWidget(self.salvar_modelo, 0, Qt.AlignmentFlag.AlignLeft)
        self.coluna.addLayout(reaproveitar)

        # A grade
        self.linhas, self.colunas = QSpinBox(), QSpinBox()
        for nome, campo, texto in (
            ("linhas_da_grade", self.linhas, self.tr("Linhas")),
            ("colunas_da_grade", self.colunas, self.tr("Colunas")),
        ):
            campo.setObjectName(nome)
            campo.setAccessibleName(texto)
            campo.setRange(1, fig.GRADE_MAXIMA)
            campo.setFixedWidth(56)
            campo.setKeyboardTracking(False)
            campo.valueChanged.connect(self._grade)
        self.eixo_x = QCheckBox(self.tr("x na coluna"))
        self.eixo_x.setObjectName("eixo_x_compartilhado")
        self.eixo_y = QCheckBox(self.tr("y na linha"))
        self.eixo_y.setObjectName("eixo_y_compartilhado")
        for caixa in (self.eixo_x, self.eixo_y):
            caixa.toggled.connect(self._eixos)
        self.acrescentar = Botao(self.tr("Pôr um painel"), "secundario", "mais")
        self.acrescentar.setObjectName("por_um_painel")
        self.acrescentar.clicked.connect(self.acrescentarPedido)
        grade = QHBoxLayout()
        grade.setSpacing(6)
        grade.addWidget(self.linhas)
        grade.addWidget(QLabel("×"))
        grade.addWidget(self.colunas)
        grade.addStretch(1)
        eixos = QHBoxLayout()
        eixos.addWidget(self.eixo_x)
        eixos.addWidget(self.eixo_y)
        eixos.addStretch(1)
        self.vao = campo_decimal("mm", 0.0, fig.VAO_MM[1], 0.5)
        self.vao.setObjectName("vao_da_grade")
        self.vao.setSpecialValueText(self.tr("o padrão"))
        self.vao.setToolTip(
            self.tr(
                "O vão entre os painéis (o padrão: ~2 % da página). A célula sem painel fica "
                "vazia de propósito: a página a mostra tracejada, e uma vista solta nela vira "
                "painel."
            )
        )
        self.vao.valueChanged.connect(
            lambda v: self._tentar(
                lambda: self._aberta.com(vao_mm=v or None), self.tr("Mudar o vão entre os painéis"), juntar=True
            )
        )
        self.prancheta = QCheckBox(self.tr("Composição livre"))
        self.prancheta.setObjectName("composicao_livre")
        self.prancheta.setToolTip(
            self.tr(
                "Solta os painéis da grade: cada um vai a qualquer lugar da página, arrastado, e muda de tamanho pelas "
                "alças, com as guias. O duplo clique entra nos dados dele. Desligada, a grade volta"
            )
        )
        self.prancheta.toggled.connect(lambda v: None if self._enchendo else self.pranchetaPedida.emit(v))
        self.legenda_unica = QCheckBox(self.tr("Uma só, embaixo da figura"))
        self.legenda_unica.setObjectName("legenda_unica")
        self.legenda_unica.setToolTip(
            self.tr("Os traços de todos os painéis numa legenda só, fora deles (um nome que se repete entra uma vez)")
        )
        self.legenda_unica.toggled.connect(
            lambda v: self._tentar(lambda: self._aberta.com(legenda_unica=v), self.tr("Mudar a legenda única"))
        )
        self._secao(
            self.tr("Grade"),
            [
                (self.tr("Linhas"), grade),
                (self.tr("Eixos juntos"), eixos),
                (self.tr("Vão"), self.vao),
                (self.tr("Legenda"), self.legenda_unica),
                ("", self.prancheta),
                ("", self.acrescentar),
            ],
        )

        # O painel escolhido
        self.vista = QComboBox()
        self.vista.setObjectName("vista_do_painel")
        self.vista.activated.connect(self._vista)
        self.estado = Segmentado([self.tr("Ligado"), self.tr("Congelado")], icones=["link", "cadeado"])
        self.estado.setToolTip(self.tr("Ligado: acompanha a vista. Congelado: guarda a vista e a janela de agora."))
        self.estado.setObjectName("estado_do_painel")
        self.estado.escolhaMudou.connect(
            lambda i: self.painel is not None and self.congelarPedido.emit(self.painel.id, i == 1)
        )
        self.rotulo = QLineEdit()
        self.rotulo.setObjectName("rotulo_do_painel")
        self.rotulo.editingFinished.connect(self._rotulo)
        self.sem_rotulo = QCheckBox(self.tr("Sem rótulo"))
        self.sem_rotulo.setObjectName("sem_rotulo")
        self.sem_rotulo.toggled.connect(self._rotulo)
        rotulo = QVBoxLayout()
        rotulo.setSpacing(4)
        rotulo.addWidget(self.rotulo)
        rotulo.addWidget(self.sem_rotulo)
        self.imagem = Botao(self.tr("Imagem…"), "secundario", "imagem")
        self.imagem.setObjectName("imagem_do_painel")
        self.imagem.setToolTip(
            self.tr(
                "Uma foto da bancada ou o esquema do circuito como o painel, ao lado dos "
                "gráficos (o pacote reproduzível ainda não leva a imagem)"
            )
        )
        self.imagem.clicked.connect(lambda: self.painel is not None and self.imagemPedida.emit(self.painel.id, True))
        self.sem_imagem = Botao(self.tr("Tirar a imagem"), "fantasma", "x")
        self.sem_imagem.setObjectName("tirar_a_imagem")
        self.sem_imagem.clicked.connect(
            lambda: self.painel is not None and self.imagemPedida.emit(self.painel.id, False)
        )
        imagem = QHBoxLayout()
        imagem.addWidget(self.imagem)
        imagem.addWidget(self.sem_imagem)
        imagem.addStretch(1)
        self.tirar = Botao(self.tr("Tirar o painel"), "fantasma", "x")
        self.tirar.setObjectName("tirar_o_painel")
        self.tirar.clicked.connect(self._tirar)
        self.sem_painel = QLabel(
            self.tr(
                "Escolha um painel na página (o clique nele) para ver os eixos, os traços, o inset e as anotações dele."
            )
        )
        self.sem_painel.setObjectName("rotulo_da_propriedade")
        self.sem_painel.setWordWrap(True)
        self._colunas["painel"].addWidget(self.sem_painel)
        self.coluna = self._colunas["painel"]
        self.lugar = LugarETamanho()
        self.soltar_da_grade = Botao(self.tr("Soltar da grade"), "secundario", "mao")
        self.soltar_da_grade.setObjectName("soltar_da_grade")
        self.soltar_da_grade.setToolTip(self.prancheta.toolTip())
        self.soltar_da_grade.clicked.connect(lambda: self.pranchetaPedida.emit(True))
        self.arranjo = Arranjo()
        lugar = QVBoxLayout()
        lugar.setSpacing(8)
        for w in (self.lugar, self.arranjo):
            lugar.addWidget(w)
        lugar.addWidget(self.soltar_da_grade, 0, Qt.AlignmentFlag.AlignLeft)
        self.secao_do_painel = self._secao(
            self.tr("Conteúdo"),
            [
                (self.tr("Vista"), self.vista),
                (self.tr("Estado"), self.estado),
                (self.tr("Rótulo"), rotulo),
                (self.tr("Imagem"), imagem),
                ("", self.tirar),
            ],
        )
        self.secao_do_lugar = secao(
            self.tr("Posição e tamanho"), [("", lugar)], chave="painel_lugar", pai=self.coluna.parentWidget()
        )
        self.coluna.addWidget(self.secao_do_lugar)
        self.secao_dos_textos = SecaoDosTextos(self._tentar, self.coluna.parentWidget())
        self.secao_dos_eixos = SecaoDosEixos(self._tentar, self.coluna.parentWidget())
        self.secao_da_legenda = SecaoDaLegenda(self._tentar, self.coluna.parentWidget())
        self.secao_dos_tracos = SecaoDosTracos(self._tentar, self.coluna.parentWidget())
        self.secao_do_inset = SecaoDoInset(self._tentar, self.coluna.parentWidget())
        self.secao_das_anotacoes = SecaoDasAnotacoes(self._tentar, self.coluna.parentWidget())
        for secao_do_painel in (
            self.secao_dos_textos,
            self.secao_dos_eixos,
            self.secao_dos_tracos,
            self.secao_da_legenda,
            self.secao_do_inset,
            self.secao_das_anotacoes,
        ):
            self._colunas["painel"].addWidget(secao_do_painel)
        self.objeto = PropriedadesDoObjeto()
        self._colunas["objeto"].addWidget(self.objeto)

        for caixa in (self.modelo, self.familia, self.vista):  # os nomes longos não alargam o painel
            caixa.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            caixa.setMinimumContentsLength(10)

        self.exportacao = SecaoDeExportacao()
        self._colunas["exportar"].addWidget(self.exportacao)

        self.apagar = Botao(self.tr("Apagar a figura"), "fantasma", "x")
        self.apagar.setObjectName("apagar_a_figura")
        self.apagar.clicked.connect(self.apagarPedido)
        self._colunas["figura"].addSpacing(8)
        self._colunas["figura"].addWidget(self.apagar, 0, Qt.AlignmentFlag.AlignLeft)
        for coluna in self._colunas.values():
            coluna.addStretch(1)
        self.coluna = self._colunas["figura"]

    @property
    def _aberta(self) -> Figura:
        """A figura mostrada, para as mudanças nela (:meth:`_tentar` não as faz sem uma)."""
        assert self.figura is not None
        return self.figura

    def abrir_aba(self, chave: str) -> None:
        """Mostra a página ``chave`` (``"figura"``, ``"painel"``, ``"objeto"``, ``"exportar"``), ou o pedaço dela que já foi
        uma aba (``"elemento"``)."""
        if chave in DENTRO_DO_PAINEL:
            self.mostrar_o_campo(DENTRO_DO_PAINEL[chave])
            return
        self.setCurrentWidget(self.paginas[chave])

    def aba(self, chave: str) -> QScrollArea:
        return self.paginas[chave].rolagem

    def mostrar_o_escolhido(self) -> None:
        """A página do que está escolhido: os itens da mão, o painel ou, sem nada, a da figura."""
        if any(not isinstance(i, Painel) for i in self.itens) or len(self.itens) > 1:
            self.abrir_aba("objeto")
        elif self.itens:
            self.abrir_aba("painel")
        else:
            self.abrir_aba("figura")

    def mostrar_os_itens(self, itens: list, quadro) -> None:
        """Os itens escolhidos com a mão (``quadro``: a caixa deles): as propriedades são as deles."""
        self.itens = itens
        if self.figura is None:
            return
        if any(not isinstance(i, Painel) for i in itens) or len(itens) > 1:
            self.objeto.mostrar(self.figura, itens, quadro)
            self.paginas["objeto"].nomear(*titulo_dos_itens(itens))

    def mostrar_o_campo(self, nome: str) -> None:
        """Leva ao campo ``nome`` (o objectName): a página dele, as seções em volta abertas e a rolagem até ele."""
        campo = self.findChild(QWidget, nome)
        if campo is None:
            return
        chave = next((c for c in ABAS if self.aba(c).isAncestorOf(campo)), "")
        if not chave:
            return
        self.setCurrentWidget(self.paginas[chave])
        pai = campo.parentWidget()
        while pai is not None and pai is not self:
            if isinstance(pai, SecaoDaFigura) and not pai.aberta():
                pai.alternar()
            pai = pai.parentWidget()
        self.aba(chave).ensureWidgetVisible(campo)

    def _secao(self, titulo: str | QLabel, linhas) -> QFrame:
        quadro = secao(titulo, linhas, pai=self.coluna.parentWidget())
        self.coluna.addWidget(quadro)
        return quadro

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._veu.setGeometry(self.rect())

    # ------------------------------------------------------------------ mostrar

    def mostrar(self, figura: Figura | None, painel: str | None, vistas: list[tuple[str, str, str]]) -> None:
        """A figura (``None``: nada escolhido), o painel escolhido e as vistas do projeto (id, nome, tipo)."""
        self.figura, self._vistas = figura, vistas
        self.painel = next((p for p in figura.paineis if p.id == painel), None) if figura is not None else None
        # Sem figura, tudo desativado e apagado pelo véu: fica claro que nada aqui vale ainda, e não parece travado.
        for pagina in self.paginas.values():
            pagina.setEnabled(figura is not None)
        self._veu.setGeometry(self.rect())
        self._veu.setVisible(figura is None)
        self._veu.raise_()
        self.sem_painel.setVisible(self.painel is None)
        self.exportacao.mostrar(figura)
        if figura is None:
            self.itens = []
            self.abrir_aba("figura")
            return
        self.paginas["figura"].nomear(figura.nome, tamanho_da_pagina(figura.largura_mm, figura.altura_mm))
        self.paginas["exportar"].nomear(self.tr("Exportar"), figura.nome)
        self._enchendo = True
        try:
            self.nome.setText(figura.nome)
            self.modelo.setCurrentIndex(self.modelo.findData(figura.modelo))
            self.largura.mostrar(figura.largura_mm, figura.unidade)
            self.altura.mostrar(figura.altura_mm, figura.unidade)
            self.unidade.setCurrentIndex(self.unidade.findData(figura.unidade))
            self.fundo.mostrar(figura.fundo or "#ffffff")
            self.imagem_de_fundo.setToolTip(
                figura.imagem_de_fundo or self.tr("Uma imagem que cobre a página inteira, atrás de tudo")
            )
            self.sem_imagem_de_fundo.setVisible(bool(figura.imagem_de_fundo))
            self.margens.mostrar(figura.margens_mm[0] if figura.margens_mm else 0.0, figura.unidade)
            self.sangria.mostrar(figura.sangria_mm, "mm")
            self.idioma.escolher(IDIOMAS.index(figura.idioma))
            menor = fig.menor_grade(figura)
            self.linhas.setMinimum(menor[0])
            self.colunas.setMinimum(menor[1])
            self.linhas.setValue(figura.linhas)
            self.colunas.setValue(figura.colunas)
            self.eixo_x.setChecked(figura.eixos_x_compartilhados)
            self.eixo_y.setChecked(figura.eixos_y_compartilhados)
            self.vao.setValue(figura.vao_mm or 0.0)
            self.prancheta.setChecked(figura.livre)
            self.legenda_unica.setChecked(figura.legenda_unica)
            for campo in (self.vao, self.eixo_x, self.eixo_y):  # a prancheta não tem vão nem eixos juntos
                campo.setEnabled(not figura.livre)
            self._mostrar_o_painel(figura)
        finally:
            self._enchendo = False
        self.estilo.mostrar(figura)

    @property
    def _secoes_do_painel(self):
        return (
            self.secao_dos_textos,
            self.secao_dos_eixos,
            self.secao_da_legenda,
            self.secao_dos_tracos,
            self.secao_do_inset,
            self.secao_das_anotacoes,
        )

    def definir_eixos(self, eixos: dict[str, EixosDoPainel]) -> None:
        """Os eixos do último desenho: os limites e os nomes automáticos que os campos vazios mostram, e de onde o
        inset e as anotações novas partem."""
        self.eixos = dict(eixos)
        if self.figura is not None and self.painel is not None and not self.painel.vazio:
            e = self.eixos.get(self.painel.id)
            for secao_do_painel in (self.secao_dos_eixos, self.secao_do_inset, self.secao_das_anotacoes):
                secao_do_painel.mostrar(self.figura, self.painel, e)

    def _mostrar_o_painel(self, figura: Figura) -> None:
        p = self.painel
        self.secao_do_painel.setVisible(p is not None)
        self.secao_do_lugar.setVisible(p is not None)
        for secao_do_painel in self._secoes_do_painel:
            secao_do_painel.setVisible(p is not None and not p.vazio)
        if p is None:
            self.paginas["painel"].nomear(self.tr("Painel"))
            return
        self.lugar.setVisible(figura.livre)
        self.arranjo.setVisible(figura.livre)
        self.soltar_da_grade.setVisible(not figura.livre)
        if figura.livre:
            self.lugar.mostrar(quadro_do_painel(figura, p), figura.unidade, com_giro=False)
            self.arranjo.mostrar([p])
        if not p.vazio:
            e = self.eixos.get(p.id)
            self.secao_dos_textos.mostrar(figura, p)
            self.secao_dos_eixos.mostrar(figura, p, e)
            tracos = self.tracos_de(p)
            self.secao_da_legenda.mostrar(figura, p, tracos)
            self.secao_dos_tracos.mostrar(figura, p, tracos)
            self.secao_do_inset.mostrar(figura, p, e)
            self.secao_das_anotacoes.mostrar(figura, p, e)
        automatico = figura.rotulos()[p.id] if p.rotulo is None else ""
        nome = (
            p.congelado.nome if p.congelado is not None else next((v[1] for v in self._vistas if v[0] == p.vista), "")
        )
        self.paginas["painel"].nomear(
            self.tr("Painel {}").format(figura.rotulos()[p.id] or "").strip(), p.titulo or nome
        )
        self.vista.clear()
        self.vista.addItem(self.tr("(nenhuma)"), None)
        for id_, nome, tipo in self._vistas:
            self.vista.addItem(f"{nome} · {TIPOS.get(tipo, tipo)}", id_)
        if p.congelado is not None:
            if self.vista.findData(p.vista) < 0:
                self.vista.addItem(self.tr("{} (fechada)").format(p.congelado.nome), p.vista)
        self.vista.setCurrentIndex(max(0, self.vista.findData(p.vista)))
        self.estado.escolher(1 if p.congelado is not None else 0)
        ligada_existe = p.vista in {v[0] for v in self._vistas}
        self.estado.habilitar(0, ligada_existe or p.congelado is None, self.tr("A vista de onde ele veio foi fechada"))
        tipo = next((v[2] for v in self._vistas if v[0] == p.vista), None)
        self.estado.habilitar(
            1,
            p.congelado is not None or (p.vista is not None and tipo == "tempo"),
            self.tr("Congelar chega primeiro à vista de tempo")
            if p.vista is not None
            else self.tr("Escolha a vista antes"),
        )
        self.rotulo.setText(p.rotulo or "")
        self.rotulo.setPlaceholderText(automatico or self.tr("automático"))
        self.rotulo.setEnabled(p.rotulo != "")
        self.sem_rotulo.setChecked(p.rotulo == "")
        self.tirar.setEnabled(len(figura.paineis) > 1)
        self.sem_imagem.setVisible(bool(p.imagem))
        self.imagem.setToolTip(p.imagem or self.imagem.toolTip())

    # ------------------------------------------------------------------ mudar

    def _emitir(self, nova: Figura, texto: str, juntar: bool = False) -> None:
        if not self._enchendo and self.figura is not None and nova != self.figura:
            self.mudar.emit(nova, texto, juntar)

    def _tentar(self, criar, texto: str, juntar: bool = False) -> None:
        """Monta a figura nova; uma que não vale (a grade pequena demais) volta os campos ao que era."""
        if self._enchendo or self.figura is None:
            return
        try:
            nova = criar()
        except FiguraInvalida as erro:
            self.setToolTip(str(erro))
            self.mostrar(self.figura, self.painel.id if self.painel else None, self._vistas)
            return
        self._emitir(nova, texto, juntar)

    def _nome(self) -> None:
        nome = self.nome.text().strip()
        if nome and self.figura is not None and nome != self.figura.nome:
            self._tentar(lambda: self._aberta.com(nome=nome), self.tr("Renomear a figura"))

    def _modelo(self, _indice: int) -> None:
        id_ = self.modelo.currentData()
        self._tentar(
            lambda: fig.trocar_modelo(self._aberta, id_),
            self.tr("Trocar a página para {}").format(self.modelo.currentText()),
        )

    def _tamanho(self, largura_mm: float, altura_mm: float) -> None:
        self._tentar(
            lambda: fig.com_o_tamanho(self._aberta, largura_mm, altura_mm),
            self.tr("Mudar o tamanho da página"),
            juntar=True,
        )

    def _virar(self) -> None:
        self._tentar(
            lambda: fig.com_o_tamanho(self._aberta, self._aberta.altura_mm, self._aberta.largura_mm),
            self.tr("Virar a página"),
        )

    def _unidade(self, unidade: str) -> None:
        self._tentar(lambda: self._aberta.com(unidade=unidade), self.tr("Mudar a unidade da página"))

    def _idioma(self, indice: int) -> None:
        self._tentar(lambda: self._aberta.com(idioma=IDIOMAS[indice]), self.tr("Mudar os números"))

    def _grade(self, _valor: int) -> None:
        self._tentar(
            lambda: self._aberta.com(linhas=self.linhas.value(), colunas=self.colunas.value()), self.tr("Mudar a grade")
        )

    def _eixos(self, _marcado: bool) -> None:
        self._tentar(
            lambda: self._aberta.com(
                eixos_x_compartilhados=self.eixo_x.isChecked(), eixos_y_compartilhados=self.eixo_y.isChecked()
            ),
            self.tr("Mudar os eixos juntos"),
        )

    def _vista(self, _indice: int) -> None:
        if self.painel is None:
            return
        id_ = self.vista.currentData()
        if id_ == self.painel.vista and self.painel.congelado is None:
            return
        painel = replace(self.painel, vista=id_, congelado=None, limites_x=None, imagem="")
        self._tentar(
            lambda: fig.trocar_painel(self._aberta, painel),
            self.tr("Ligar o painel a {}").format(self.vista.currentText()) if id_ else self.tr("Esvaziar o painel"),
        )

    def _rotulo(self, *_a) -> None:
        if self.painel is None or self._enchendo:
            return
        rotulo = "" if self.sem_rotulo.isChecked() else (self.rotulo.text().strip() or None)
        self.rotulo.setEnabled(not self.sem_rotulo.isChecked())
        if rotulo != self.painel.rotulo:
            painel = replace(self.painel, rotulo=rotulo)
            self._tentar(lambda: fig.trocar_painel(self._aberta, painel), self.tr("Mudar o rótulo do painel"))

    def _tirar(self) -> None:
        if self.painel is not None:
            id_ = self.painel.id
            self._tentar(lambda: fig.tirar_painel(self._aberta, id_), self.tr("Tirar um painel"))
