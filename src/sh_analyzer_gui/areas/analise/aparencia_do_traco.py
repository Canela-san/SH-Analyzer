"""Mudar a aparência dos traços (docs/plan-v1.5.md, TRA-01 e TRA-02): o editor inteiro, no inspetor, e a barra pequena que
aparece ao clicar numa curva, com o que mais se muda.

Tudo passa pela pilha do projeto (:func:`mudar_a_aparencia`): um arrasto de um controle é um passo só de desfazer.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable

from PySide6.QtCore import QEvent, QPoint, QPointF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ... import idioma, preferencias
from ...componentes.acessibilidade import rotular
from ...componentes.basicos import CampoComUnidade
from ...componentes.escolha_de_cor import AmostraDeCor, EscolhaDeCor
from ...componentes.numeros import decimal
from ...dados.aparencia_do_traco import (
    COM_MARCADORES,
    DESENHOS,
    ESPACAMENTO,
    ESPESSURA,
    MARCADORES,
    ORDENS,
    PADROES,
    TAMANHO,
    TRACOS,
    AparenciaDoTraco,
    AparenciaInvalida,
)
from ...graficos.pincel_do_traco import caminho_do_marcador
from ...modelo.comandos import MudarTracos
from ...modelo.objetos import Projeto, Traco
from ...tema.aplicar import aparencia
from ...tema.elevacao import Sombra
from ...tema.icones import IconeDoTema
from ...tema.tokens import NOMES_DOS_TRACOS, cor_do_traco

PASSOS_DA_ESPESSURA = (1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0)
OPACIDADES = (1.0, 0.75, 0.5, 0.25)
AFASTAMENTO = 14


def mudar_a_aparencia(
    projeto: Projeto, tracos: Iterable[Traco], *, juntar: object = False, tinta: int | str | None = None, **campos
) -> bool:
    """Muda ``campos`` da aparência de cada traço (o resto da de cada um fica), num passo de desfazer. ``tinta``: a cor, uma
    posição na paleta do tema ou ``#rrggbb``. Devolve se algo mudou."""
    if isinstance(tinta, str):
        campos["cor"] = tinta
    elif tinta is not None:
        campos["cor"] = ""
    mudancas = {}
    for t in tracos:
        mudancas[t] = {"aparencia": t.receita.aparencia.com(**campos)}
        if isinstance(tinta, int):
            mudancas[t]["cor"] = tinta
    if not mudancas:
        return False
    comando = MudarTracos(mudancas, juntar=juntar)
    if comando.muda_algo:
        projeto.pilha.push(comando)
    return comando.muda_algo


def icone_do_traco(padrao: tuple[float, ...], largura: float = 2.0) -> QIcon:
    """Um pedaço da linha, com o tracejado dela."""
    mapa = QPixmap(QSize(72, 24))
    mapa.setDevicePixelRatio(2.0)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    caneta = QPen(QColor(aparencia().tema.texto), largura)
    caneta.setCapStyle(Qt.PenCapStyle.FlatCap)
    if padrao:
        caneta.setDashPattern(list(padrao))
    p.setPen(caneta)
    p.drawLine(QPointF(1, 6), QPointF(35, 6))
    p.end()
    return QIcon(mapa)


def _icone_da_opcao(traco: str) -> QIcon:
    return icone_do_traco(PADROES.get(traco, (3.0, 1.0, 1.0, 1.0)))


def icone_do_marcador(forma: str) -> QIcon:
    mapa = QPixmap(QSize(32, 32))
    mapa.setDevicePixelRatio(2.0)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(8, 8)
    caminho, cheio = caminho_do_marcador(forma, 9)
    cor = QColor(aparencia().tema.texto)
    if cheio:
        p.fillPath(caminho, cor)
    else:
        p.strokePath(caminho, QPen(cor, 1.6))
    p.end()
    return QIcon(mapa)


def texto_do_padrao(padrao: Iterable[float]) -> str:
    return decimal("  ".join(f"{v:g}" for v in padrao))


def ler_o_padrao(texto: str) -> tuple[float, ...]:
    """Os números do padrão ("5 3 1 3"), separados por espaço ou ponto e vírgula. Levanta ``ValueError``."""
    return tuple(float(v.replace(",", ".")) for v in texto.replace(";", " ").split())


def _comum(valores):
    valores = list(valores)
    return valores[0] if valores and all(v == valores[0] for v in valores) else None


class _Deslizante(QWidget):
    """Um controle deslizante com o valor ao lado. ``mudou(valor, marca)``: a ``marca`` é a do gesto."""

    mudou = Signal(float, object)

    def __init__(self, nome: str, minimo: int, maximo: int, texto: Callable[[float], str], divisor: float = 1.0):
        super().__init__()
        self._texto, self._divisor, self._marca = texto, divisor, object()
        self.barra = QSlider(Qt.Orientation.Horizontal)
        self.barra.setObjectName(nome)
        self.barra.setRange(minimo, maximo)
        self.valor = QLabel()
        self.valor.setMinimumWidth(42)
        self.valor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addWidget(self.barra, 1)
        linha.addWidget(self.valor)
        self.barra.valueChanged.connect(self._mudou)
        self.barra.sliderPressed.connect(self._outro_gesto)

    def _outro_gesto(self) -> None:
        self._marca = object()

    def _mudou(self, v: int) -> None:
        self.valor.setText(self._texto(v / self._divisor))
        self.mudou.emit(v / self._divisor, self._marca if self.barra.isSliderDown() else object())

    def mostrar(self, valor: float | None) -> None:
        self.barra.blockSignals(True)
        self.barra.setValue(round((valor if valor is not None else 0.0) * self._divisor))
        self.barra.blockSignals(False)
        self.valor.setText("—" if valor is None else self._texto(valor))


class EditorDaAparencia(QWidget):
    """A aparência inteira dos traços selecionados. O que muda pouco fica atrás de "Mais opções"."""

    def __init__(self, largura_do_rotulo: int = 92, parent: QWidget | None = None):
        super().__init__(parent)
        self.projeto: Projeto | None = None
        self.tracos: tuple[Traco, ...] = ()
        self._largura = largura_do_rotulo
        self._rotulos: dict[QWidget, QLabel] = {}
        self._tema_dos_icones = aparencia().tema
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(6)
        self._criar_os_controles()
        coluna.addLayout(
            self._grade(
                [
                    (idioma.t("Cor"), self.cor),
                    (idioma.t("Espessura"), self.espessura),
                    (idioma.t("Traço"), self.traco),
                    ("", self.padrao),
                    (idioma.t("Opacidade"), self.opacidade),
                    (idioma.t("Desenho"), self.desenho),
                    (idioma.t("Marcador"), self.marcador),
                    (idioma.t("Tamanho"), self.dos_marcadores),
                ]
            )
        )
        self.mais = QToolButton()
        self.mais.setObjectName("mais_opcoes_do_traco")
        self.mais.setText(idioma.t("Mais opções"))
        self.mais.setCheckable(True)
        self.mais.setProperty("variante", "fantasma")
        self.mais.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._seta = IconeDoTema(self.mais, "direita")
        coluna.addWidget(self.mais, 0, Qt.AlignmentFlag.AlignLeft)
        self.resto = QWidget()
        abaixo = QVBoxLayout(self.resto)
        abaixo.setContentsMargins(0, 0, 0, 0)
        abaixo.setSpacing(6)
        abaixo.addWidget(self.com_limite)
        abaixo.addWidget(self.do_limite)
        abaixo.addWidget(self.contorno)
        abaixo.addWidget(self.nome_na_curva)
        abaixo.addLayout(self._grade([(idioma.t("Ordem"), self.ordem)]))
        abaixo.addWidget(self.de_fabrica, 0, Qt.AlignmentFlag.AlignLeft)
        self.resto.hide()
        coluna.addWidget(self.resto)
        self.mais.toggled.connect(self._abrir_o_resto)

    def _grade(self, linhas) -> QGridLayout:
        grade = QGridLayout()
        grade.setHorizontalSpacing(8)
        grade.setVerticalSpacing(6)
        grade.setColumnMinimumWidth(0, self._largura)
        grade.setColumnStretch(1, 1)
        for i, (nome, widget) in enumerate(linhas):
            rotulo = QLabel(nome)
            rotulo.setObjectName("rotulo_campo")
            grade.addWidget(rotulo, i, 0, Qt.AlignmentFlag.AlignVCenter)
            grade.addWidget(widget, i, 1)
            rotular(nome, widget)
            self._rotulos[widget] = rotulo
        return grade

    @staticmethod
    def _escolha(nome: str, opcoes: dict, icones: Callable | None = None) -> QComboBox:
        caixa = QComboBox()
        caixa.setObjectName(nome)
        if icones is not None:
            caixa.setIconSize(QSize(36, 12) if nome == "traco_da_curva" else QSize(16, 16))
        for chave, texto in opcoes.items():
            if icones is None:
                caixa.addItem(idioma.t(texto), chave)
            else:
                caixa.addItem(icones(chave), idioma.t(texto), chave)
        return caixa

    def _criar_os_controles(self) -> None:
        self.cor = QWidget()
        linha = QHBoxLayout(self.cor)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(6)
        self.amostras: list[AmostraDeCor] = []
        t = aparencia().tema
        for i in range(len(t.tracos)):
            amostra = AmostraDeCor(cor_do_traco(i, t)[0], idioma.t(NOMES_DOS_TRACOS[i]))
            amostra.clicked.connect(lambda _=False, i=i: self._mudar(tinta=i))
            self.amostras.append(amostra)
            linha.addWidget(amostra)
        self.outra_cor = QToolButton()
        self.outra_cor.setObjectName("outra_cor_do_traco")
        self.outra_cor.setToolTip(idioma.t("Outras cores: as paletas, as recentes, o código e o conta-gotas"))
        self.outra_cor.setAccessibleName(idioma.t("Outras cores"))
        IconeDoTema(self.outra_cor, "mais")
        self.outra_cor.clicked.connect(self._escolher_a_cor)
        linha.addWidget(self.outra_cor)
        linha.addStretch(1)

        self.espessura = _Deslizante(
            "espessura_do_traco", *(int(2 * v) for v in ESPESSURA), lambda v: decimal(f"{v:g} px"), 2.0
        )
        self.espessura.mudou.connect(lambda v, marca: self._mudar(espessura=v, juntar=marca))
        self.traco = self._escolha("traco_da_curva", TRACOS, _icone_da_opcao)
        self.traco.activated.connect(lambda _: self._mudar(traco=self.traco.currentData()))
        self.padrao = QLineEdit()
        self.padrao.setObjectName("padrao_do_traco")
        self.padrao.setAccessibleName(idioma.t("O padrão do traço"))
        self.padrao.setToolTip(idioma.t("O cheio e o vão, em espessuras da linha: 5 3 1 3"))
        self.padrao.editingFinished.connect(self._o_padrao)
        self.opacidade = _Deslizante("opacidade_do_traco", 10, 100, lambda v: f"{v * 100:.0f} %", 100.0)
        self.opacidade.mudou.connect(lambda v, marca: self._mudar(opacidade=v, juntar=marca))
        self.desenho = self._escolha("desenho_do_traco", DESENHOS)
        self.desenho.activated.connect(lambda _: self._mudar(desenho=self.desenho.currentData()))

        self.dos_marcadores = QWidget()
        linha = QHBoxLayout(self.dos_marcadores)
        linha.setContentsMargins(0, 0, 0, 0)
        self.marcador = self._escolha("marcador_do_traco", MARCADORES, icone_do_marcador)
        self.marcador.activated.connect(lambda _: self._mudar(marcador=self.marcador.currentData()))
        self.tamanho = CampoComUnidade("px", 5.0, minimo=TAMANHO[0], maximo=TAMANHO[1], digitos=3)
        self.tamanho.setToolTip(idioma.t("O tamanho do marcador"))
        self.tamanho.setAccessibleName(idioma.t("O tamanho do marcador"))
        self.tamanho.valorMudou.connect(lambda v: self._mudar(tamanho=float(v)))
        self.espacamento = CampoComUnidade("px", 0.0, minimo=ESPACAMENTO[0], maximo=ESPACAMENTO[1], digitos=3)
        self.espacamento.setToolTip(idioma.t("O espaço entre um marcador e outro (0: um em cada amostra que couber)"))
        self.espacamento.setAccessibleName(idioma.t("O espaço entre os marcadores"))
        self.espacamento.valorMudou.connect(lambda v: self._mudar(espacamento=round(v)))
        linha.addWidget(self.tamanho, 1)
        espaco = QLabel(idioma.t("Espaço"))
        espaco.setObjectName("rotulo_campo")
        linha.addWidget(espaco)
        linha.addWidget(self.espacamento, 1)

        self.com_limite = QCheckBox(idioma.t("Outra cor acima de um limite"))
        self.com_limite.setObjectName("com_limite")
        self.com_limite.clicked.connect(self._ligar_o_limite)
        self.do_limite = QWidget()
        linha = QHBoxLayout(self.do_limite)
        linha.setContentsMargins(20, 0, 0, 0)
        self.limite = CampoComUnidade("", 0.0, digitos=5)
        self.limite.setObjectName("limite_do_traco")
        self.limite.setAccessibleName(idioma.t("O limite"))
        self.limite.valorMudou.connect(lambda v: self._mudar(limite=float(v)))
        self.cor_do_limite = AmostraDeCor("#e11d48", idioma.t("A cor acima do limite"))
        self.cor_do_limite.clicked.connect(self._escolher_a_do_limite)
        self.dos_dois_lados = QCheckBox(idioma.t("também no negativo"))
        self.dos_dois_lados.setToolTip(idioma.t("A outra cor vale também abaixo do mesmo valor com o sinal trocado"))
        self.dos_dois_lados.clicked.connect(lambda v: self._mudar(dos_dois_lados=bool(v)))
        linha.addWidget(self.limite, 1)
        linha.addWidget(self.cor_do_limite)
        linha.addWidget(self.dos_dois_lados)

        self.contorno = QCheckBox(idioma.t("Contorno, para separar os traços sobrepostos"))
        self.contorno.setObjectName("contorno_do_traco")
        self.contorno.clicked.connect(lambda v: self._mudar(contorno=bool(v)))
        self.nome_na_curva = QCheckBox(idioma.t("O nome na ponta da curva"))
        self.nome_na_curva.setObjectName("nome_na_curva")
        self.nome_na_curva.clicked.connect(lambda v: self._mudar(nome_na_curva=bool(v)))
        self.ordem = self._escolha("ordem_do_traco", ORDENS)
        self.ordem.activated.connect(lambda _: self._mudar(ordem=self.ordem.currentData()))
        self.de_fabrica = QToolButton()
        self.de_fabrica.setObjectName("aparencia_de_fabrica")
        self.de_fabrica.setText(idioma.t("Voltar ao traço simples"))
        self.de_fabrica.clicked.connect(self._voltar)

    # ------------------------------------------------------------------ mostrar

    def mostrar(self, projeto: Projeto | None, tracos: Iterable[Traco], unidade: str = "") -> None:
        self.projeto, self.tracos = projeto, tuple(tracos)
        aparencias = [t.receita.aparencia for t in self.tracos]
        if not aparencias:
            return

        def comum(campo: str):
            return _comum(getattr(a, campo) for a in aparencias)

        tinta = _comum(t.receita.tinta for t in self.tracos)
        tema = aparencia().tema
        if tema is not self._tema_dos_icones:
            self._refazer_os_icones(tema)
        for i, amostra in enumerate(self.amostras):
            amostra.pintar(cor_do_traco(i, tema)[0])
            amostra.setChecked(i == tinta)
        self.espessura.mostrar(comum("espessura"))
        self.opacidade.mostrar(comum("opacidade"))
        for caixa, campo in (
            (self.traco, "traco"),
            (self.desenho, "desenho"),
            (self.marcador, "marcador"),
            (self.ordem, "ordem"),
        ):
            caixa.setCurrentIndex(caixa.findData(comum(campo)))
        self._na_grade(self.padrao, comum("traco") == "proprio")
        if (padrao := comum("padrao")) and not self.padrao.hasFocus():
            self.padrao.setText(texto_do_padrao(padrao))
        com_marcador = any(a.desenho in COM_MARCADORES for a in aparencias)
        self._na_grade(self.marcador, com_marcador)
        self._na_grade(self.dos_marcadores, com_marcador)
        for campo, valor in ((self.tamanho, comum("tamanho")), (self.espacamento, comum("espacamento"))):
            campo.definir_varios() if valor is None else campo.definir_valor(valor)
        limites = [a.limite for a in aparencias]
        self.com_limite.setChecked(all(v is not None for v in limites))
        self.do_limite.setVisible(any(v is not None for v in limites))
        self.limite.unidade = unidade
        limite = _comum(limites)
        self.limite.definir_varios() if limite is None else self.limite.definir_valor(limite)
        self.cor_do_limite.pintar(comum("cor_do_limite") or aparencias[0].cor_do_limite)
        for caixa, campo in (
            (self.dos_dois_lados, "dos_dois_lados"),
            (self.contorno, "contorno"),
            (self.nome_na_curva, "nome_na_curva"),
        ):
            caixa.setChecked(bool(comum(campo)))
        self.de_fabrica.setEnabled(any(a.com(cor="") != AparenciaDoTraco() for a in aparencias))

    def _na_grade(self, widget: QWidget, a_vista: bool) -> None:
        """Mostra ou esconde a linha inteira do ``widget``, com o rótulo dela."""
        widget.setVisible(a_vista)
        self._rotulos[widget].setVisible(a_vista)

    def _refazer_os_icones(self, tema) -> None:
        """Os desenhos das opções são da cor do texto: mudam com o tema."""
        self._tema_dos_icones = tema
        for caixa, icone in ((self.traco, _icone_da_opcao), (self.marcador, icone_do_marcador)):
            for i in range(caixa.count()):
                caixa.setItemIcon(i, icone(caixa.itemData(i)))

    def _abrir_o_resto(self, aberto: bool) -> None:
        self.resto.setVisible(aberto)
        self._seta.trocar("baixo" if aberto else "direita")

    # ------------------------------------------------------------------ mudar

    def _mudar(self, **campos) -> None:
        if self.projeto is not None and self.tracos:
            if not mudar_a_aparencia(self.projeto, self.tracos, **campos):
                self.mostrar(self.projeto, self.tracos, self.limite.unidade)  # o controle volta ao que vale

    def _o_padrao(self) -> None:
        try:
            self._mudar(traco="proprio", padrao=ler_o_padrao(self.padrao.text()))
            invalido = False
        except (ValueError, AparenciaInvalida):
            invalido = True
        self.padrao.setProperty("invalido", invalido)
        self.padrao.style().polish(self.padrao)

    def _ligar_o_limite(self, ligado: bool) -> None:
        self._mudar(limite=self.limite.valor if ligado else None)

    def _escolher_a_cor(self) -> None:
        folha = EscolhaDeCor(_comum(t.receita.tinta for t in self.tracos), self)
        folha.escolhida.connect(lambda cor: self._mudar(tinta=cor))
        folha.abrir_junto(self.outra_cor)

    def _escolher_a_do_limite(self) -> None:
        folha = EscolhaDeCor(self.cor_do_limite.cor, self)
        tema = aparencia().tema
        folha.escolhida.connect(lambda cor: self._mudar(cor_do_limite=cor_do_traco(cor, tema)[0]))
        folha.abrir_junto(self.cor_do_limite)

    def _voltar(self) -> None:
        """O traço de fábrica, com a cor que ele tem."""
        if self.projeto is not None and self.tracos:
            novas = {t: {"aparencia": AparenciaDoTraco(cor=t.receita.aparencia.cor)} for t in self.tracos}
            comando = MudarTracos(novas)
            if comando.muda_algo:
                self.projeto.pilha.push(comando)


# ---------------------------------------------------------------------- a barra na curva


class BarraDoTraco(QFrame):
    """A barra que aparece ao lado do clique numa curva: a cor, a espessura, o traço, o desenho e a opacidade. O "…" abre o
    inspetor. Some com um clique fora, o Esc, o zoom ou o arrasto."""

    inspetorPedido = Signal()

    def __init__(self, dentro: QWidget, com_desenho: bool = True):
        super().__init__(dentro)
        self.setObjectName("barra_do_traco")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.projeto: Projeto | None = None
        self.traco: Traco | None = None
        self._folha: EscolhaDeCor | None = None
        linha = QHBoxLayout(self)
        linha.setContentsMargins(6, 4, 6, 4)
        linha.setSpacing(4)
        self.cor = AmostraDeCor("#000000", idioma.t("Cor"))
        self.cor.setCheckable(False)
        self.cor.clicked.connect(self._escolher_a_cor)
        linha.addWidget(self.cor)
        self.espessura = self._com_menu("espessura_na_barra", idioma.t("Espessura"))
        self.tracejado = self._com_menu("traco_na_barra", idioma.t("Traço"))
        self.tracejado.setIconSize(QSize(36, 12))
        self.desenho = self._com_menu("desenho_na_barra", idioma.t("Desenho"))
        self.opacidade = self._com_menu("opacidade_na_barra", idioma.t("Opacidade"))
        self.mais = QToolButton()
        self.mais.setText("…")
        self.mais.setObjectName("mais_na_barra_do_traco")
        self.mais.setToolTip(idioma.t("Tudo da aparência, no inspetor"))
        self.mais.setAccessibleName(idioma.t("Tudo da aparência, no inspetor"))
        self.mais.setAutoRaise(True)
        self.mais.clicked.connect(self._pedir_o_inspetor)
        for w in (self.espessura, self.tracejado, self.desenho, self.opacidade, self.mais):
            linha.addWidget(w)
        self.desenho.setVisible(com_desenho)  # no espectro, o desenho é sempre a linha
        Sombra(self, 8)
        dentro.installEventFilter(self)
        self.hide()

    def _com_menu(self, nome: str, dica: str) -> QToolButton:
        botao = QToolButton()
        botao.setObjectName(nome)
        botao.setToolTip(dica)
        botao.setAccessibleName(dica)
        botao.setAutoRaise(True)
        botao.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(botao)
        menu.aboutToShow.connect(lambda: self._encher(nome, menu))
        botao.setMenu(menu)
        return botao

    def _encher(self, nome: str, menu: QMenu) -> None:
        if self.traco is None:
            return
        menu.clear()
        a = self.traco.receita.aparencia
        opcoes: list[tuple[str, dict, bool, QIcon | None]] = []
        if nome == "espessura_na_barra":
            for v in PASSOS_DA_ESPESSURA:
                opcoes.append((decimal(f"{v:g} px"), {"espessura": v}, a.espessura == v, icone_do_traco((), v)))
        elif nome == "traco_na_barra":
            for c, texto in TRACOS.items():
                if c != "proprio":
                    opcoes.append((idioma.t(texto), {"traco": c}, a.traco == c, icone_do_traco(PADROES[c])))
        elif nome == "desenho_na_barra":
            opcoes = [(idioma.t(texto), {"desenho": c}, a.desenho == c, None) for c, texto in DESENHOS.items()]
        else:
            opcoes = [(f"{v * 100:.0f} %", {"opacidade": v}, a.opacidade == v, None) for v in OPACIDADES]
        for texto, campos, marcada, icone in opcoes:
            acao = menu.addAction(texto, lambda c=campos: self._mudar(**c))
            acao.setCheckable(True)
            acao.setChecked(marcada)
            if icone is not None:
                acao.setIcon(icone)

    # ------------------------------------------------------------------ mostrar e esconder

    def mostrar(self, projeto: Projeto, traco: Traco, onde: QPoint) -> None:
        """Ao lado de ``onde`` (no widget que a contém), sem cobrir a curva clicada."""
        self.projeto, self.traco = projeto, traco
        self.atualizar()
        self.adjustSize()
        pai = self.parentWidget()
        assert pai is not None
        x = min(max(onde.x() + AFASTAMENTO, 4), pai.width() - self.width() - 4)
        acima = onde.y() - AFASTAMENTO - self.height()
        self.move(x, acima if acima >= 4 else min(onde.y() + AFASTAMENTO, pai.height() - self.height() - 4))
        self.show()
        self.raise_()

    def no_clique(self, projeto: Projeto, traco: Traco | None, grafico, na_cena: QPointF, modificadores) -> None:
        """O clique num gráfico: numa curva (sem tecla), a barra aparece ao lado dele; fora, some."""
        if traco is None or modificadores & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            self.hide()
        elif preferencias.barra_na_curva():
            pai = self.parentWidget()
            assert pai is not None
            self.mostrar(projeto, traco, grafico.viewport().mapTo(pai, grafico.mapFromScene(na_cena)))

    def atualizar(self) -> None:
        if self.traco is None:
            return
        r = self.traco.receita
        a = r.aparencia
        self.cor.pintar(cor_do_traco(r.tinta, aparencia().tema)[0])
        self.espessura.setText(decimal(f"{a.espessura:g} px"))
        self.tracejado.setIcon(icone_do_traco(a.tracejado))
        self.desenho.setText(idioma.t(DESENHOS[a.desenho]))
        self.opacidade.setText(f"{math.floor(a.opacidade * 100 + 0.5)} %")

    def eventFilter(self, _pai, evento) -> bool:
        if self.isVisible() and evento.type() in (QEvent.Type.Resize, QEvent.Type.Hide):
            self.hide()
        return False

    def keyPressEvent(self, evento) -> None:
        if evento.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(evento)

    # ------------------------------------------------------------------ mudar

    def _mudar(self, **campos) -> None:
        if self.projeto is not None and self.traco is not None:
            mudar_a_aparencia(self.projeto, [self.traco], **campos)
            self.atualizar()
            self.adjustSize()

    def _escolher_a_cor(self) -> None:
        if self.traco is None:
            return
        self._folha = EscolhaDeCor(self.traco.receita.tinta, self)
        self._folha.escolhida.connect(lambda cor: self._mudar(tinta=cor))
        self._folha.abrir_junto(self.cor)

    def _pedir_o_inspetor(self) -> None:
        self.hide()
        self.inspetorPedido.emit()


__all__ = ["BarraDoTraco", "EditorDaAparencia", "mudar_a_aparencia"]
