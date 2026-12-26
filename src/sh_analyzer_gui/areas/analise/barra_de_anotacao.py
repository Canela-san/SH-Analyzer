"""A barra de anotação de uma vista (o gráfico como caderno): as ferramentas, o estilo e as ações das anotações.

Ela aparece pelo botão "Anotar" da barra da vista (ou a tecla ``A``) e some do mesmo jeito; fechada, a ferramenta
volta a ser a de escolher, e o gráfico se comporta como sempre (ninguém rabisca sem querer). Aberta:

* **as ferramentas** (cada uma com a sua tecla): escolher (V), texto (T), seta (S), linha (L), retângulo (R),
  elipse (O), região (G), cota (D), nível (H), marcador (M), caneta (P), marca-texto (K) e borracha (E);
* **o estilo:** a cor, o preenchimento, a espessura, o traço, a opacidade, a fonte (o tamanho, o negrito, o itálico e
  o quadro do texto), a ponta da seta e a forma do marcador. Com anotações escolhidas, muda as escolhidas (um passo
  de desfazer); sempre, fica para as próximas;
* **os carimbos** (``carimbos.py``): o estilo salvo com nome, e aplicado às escolhidas e às próximas num clique;
* **as ações:** duplicar (Ctrl+D), trazer para a frente (Ctrl+]), mandar para trás (Ctrl+[), travar, tirar (Del) e
  pôr a referência no caderno de notas (das escolhidas, ou da janela visível).
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QMenu, QToolButton, QWidget
from shiboken6 import isValid

from ...ajuda import botao_de_ajuda
from ...componentes.fluxo import LayoutDeFluxo
from ...componentes.numeros import decimal
from ...dados.anotacoes import MARCAS, PONTAS, TRACOS
from ...graficos.ajustes_do_ima import ajustes
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema, icone
from . import carimbos
from .anotacoes import CORES_RAPIDAS, ESPESSURAS, FONTES, OPACIDADES, AnotacoesDaVista

FERRAMENTAS_DA_BARRA = (
    ("selecionar", "ponteiro", "Escolher e mover", "V"),
    ("texto", "texto", "Texto", "T"),
    ("seta", "seta", "Seta (do alvo para o texto)", "S"),
    ("linha", "linha", "Linha", "L"),
    ("retangulo", "retangulo", "Retângulo (Shift: quadrado)", "R"),
    ("elipse", "elipse", "Elipse (Shift: círculo)", "O"),
    ("regiao", "regiao", "Região", "G"),
    ("cota", "regua", "Cota (Δt ou Δf)", "D"),
    ("nivel", "nivel", "Nível (uma linha horizontal: um limiar)", "H"),
    ("marcador", "marcador", "Marcador", "M"),
    (None, None, None, None),
    ("caneta", "caneta", "Caneta: desenhar à mão livre (o mouse ou a mesa digitalizadora)", "P"),
    ("marca_texto", "marca_texto", "Marca-texto", "K"),
    ("borracha", "borracha", "Borracha (apaga os desenhos que toca)", "E"),
)


def amostra_de_cor(cor: str, tema_texto: str, tamanho: int = 16) -> QIcon:
    """O ícone de uma cor: um círculo cheio; a do tema (vazia), o círculo cortado."""
    mapa = QPixmap(tamanho * 2, tamanho * 2)
    mapa.setDevicePixelRatio(2)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(tema_texto), 1.0))
    if cor:
        p.setBrush(QColor(cor))
        p.drawEllipse(2, 2, tamanho - 4, tamanho - 4)
    else:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(2, 2, tamanho - 4, tamanho - 4)
        p.drawLine(4, tamanho - 4, tamanho - 4, 4)
    p.end()
    return QIcon(mapa)


def _quadro_do_icone() -> tuple[QPixmap, QPainter]:
    """Um quadro transparente de 16 px, em dobro (nítido numa tela de alta densidade), e o pintor dele."""
    mapa = QPixmap(32, 32)
    mapa.setDevicePixelRatio(2)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    return mapa, p


def icone_da_cor(cor: str, cor_do_icone: str) -> QIcon:
    """O botão da cor da linha: a caneta e, embaixo, a barra com ela; a do tema (vazia), só o contorno da barra."""
    mapa, p = _quadro_do_icone()
    icone("caneta", cor_do_icone, 12).paint(p, QRect(2, 0, 12, 12))
    barra = QRectF(1.0, 12.5, 14.0, 3.0)
    if cor:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(cor))
        p.drawRoundedRect(barra, 1.0, 1.0)
    else:
        p.setPen(QPen(QColor(cor_do_icone), 0.8))
        p.drawRoundedRect(barra.adjusted(0.4, 0.4, -0.4, -0.4), 1.0, 1.0)
    p.end()
    return QIcon(mapa)


def icone_do_fundo(cor: str, cor_do_icone: str) -> QIcon:
    """O botão do preenchimento: um quadrado cheio com a cor dele; sem preenchimento, vazio e cortado na diagonal."""
    mapa, p = _quadro_do_icone()
    quadrado = QRectF(2.5, 2.5, 11.0, 11.0)
    p.setPen(QPen(QColor(cor_do_icone), 1.2))
    if cor:
        p.setBrush(QColor(cor))
    else:
        p.drawLine(QPointF(3.4, 12.6), QPointF(12.6, 3.4))
    p.drawRoundedRect(quadrado, 2.0, 2.0)
    p.end()
    return QIcon(mapa)


def icone_das_espessuras(cor: str) -> QIcon:
    """O botão da espessura: três linhas, da fina à grossa (o do traço é uma linha só, com o traço dela)."""
    mapa, p = _quadro_do_icone()
    for y, altura in ((2.5, 1.0), (6.5, 2.0), (11.5, 3.5)):
        p.fillRect(QRectF(1.0, y, 14.0, altura), QColor(cor))
    p.end()
    return QIcon(mapa)


def amostra_de_linha(espessura: float, estilo: Qt.PenStyle, cor: str, tamanho: int = 16) -> QIcon:
    mapa = QPixmap(tamanho * 4, tamanho * 2)
    mapa.setDevicePixelRatio(2)
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(cor), min(espessura, tamanho - 2), estilo, Qt.PenCapStyle.FlatCap))
    p.drawLine(2, tamanho // 2, tamanho * 2 - 2, tamanho // 2)
    p.end()
    return QIcon(mapa)


_ESTILOS_DO_QT = {
    "solido": Qt.PenStyle.SolidLine,
    "tracejado": Qt.PenStyle.DashLine,
    "pontilhado": Qt.PenStyle.DotLine,
    "traco_ponto": Qt.PenStyle.DashDotLine,
}


class BarraDeAnotacao(QFrame):
    """A barra das anotações de ``anotacoes`` (``AnotacoesDaVista``). ``dono``: o widget da vista, onde valem as
    teclas das ferramentas (só com a barra aberta)."""

    def __init__(self, anotacoes: AnotacoesDaVista, dono: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("barra_de_anotacao")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.anotacoes = anotacoes
        self._enchendo = False
        self._primeira, self._sujo = True, False
        fluxo = LayoutDeFluxo(self)
        fluxo.setContentsMargins(10, 3, 10, 3)
        self.grupo = QActionGroup(self)
        self.grupo.setExclusive(True)
        self.acoes_das_ferramentas: dict[str, QAction] = {}
        self._atalhos: list[QAction] = []
        for nome, desenho, dica, tecla in FERRAMENTAS_DA_BARRA:
            if nome is None or desenho is None or dica is None or tecla is None:
                fluxo.addWidget(self._separador())
                continue
            a = QAction(self.tr(dica.split(" (")[0].split(":")[0]), self)
            a.setObjectName(f"ferramenta_{nome}")
            a.setCheckable(True)
            a.setShortcut(QKeySequence(tecla))
            a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            a.setToolTip(f"{self.tr(dica)} ({tecla})")
            a.triggered.connect(lambda _=False, n=nome: self.anotacoes.definir_ferramenta(n))
            IconeDoTema(a, desenho, papel_ligado="acento")
            self.grupo.addAction(a)
            dono.addAction(a)
            self._atalhos.append(a)
            self.acoes_das_ferramentas[nome] = a
            fluxo.addWidget(self._botao(a))
        self.acoes_das_ferramentas["selecionar"].setChecked(True)
        fluxo.addWidget(self._separador())

        self.cor = self._botao_de_menu("cor_da_anotacao", self.tr("A cor"))
        self.fundo = self._botao_de_menu(
            "preenchimento_da_anotacao", self.tr("O preenchimento (o fundo das formas e do quadro do texto)")
        )
        self.espessura = self._botao_de_menu("espessura_da_anotacao", self.tr("A espessura"))
        self.traco = self._botao_de_menu("traco_da_anotacao", self.tr("O traço"))
        self.opacidade = self._botao_de_menu("opacidade_da_anotacao", self.tr("A opacidade"), texto="100 %")
        self.fonte = self._botao_de_menu("fonte_da_anotacao", self.tr("A fonte do texto"), texto="Aa")
        self.ponta = self._botao_de_menu("ponta_da_seta", self.tr("A ponta da seta"), texto="→")
        self.forma = self._botao_de_menu("forma_do_marcador", self.tr("A forma do marcador"), texto="●")
        self.carimbos = self._botao_de_menu(
            "carimbos_da_anotacao",
            self.tr("Os carimbos: um estilo salvo com nome, aplicado às escolhidas e às próximas"),
            texto=self.tr("Carimbos"),
        )
        self.carimbos.menu().aboutToShow.connect(self._encher_os_carimbos)
        for botao in (
            self.cor,
            self.fundo,
            self.espessura,
            self.traco,
            self.opacidade,
            self.fonte,
            self.ponta,
            self.forma,
            self.carimbos,
        ):
            fluxo.addWidget(botao)
        fluxo.addWidget(self._separador())

        def acao(nome, texto, desenho, funcao, tecla=None) -> QAction:
            a = QAction(texto, self)
            a.setObjectName(nome)
            a.setToolTip(texto + (f" ({tecla})" if tecla else ""))
            IconeDoTema(a, desenho)
            a.triggered.connect(funcao)
            fluxo.addWidget(self._botao(a))
            return a

        self.acao_duplicar = acao("duplicar_anotacao", self.tr("Duplicar"), "copiar", self.anotacoes.duplicar, "Ctrl+D")
        self.acao_frente = acao(
            "anotacao_para_frente",
            self.tr("Trazer para a frente"),
            "frente",
            lambda: self.anotacoes.ordenar(True),
            "Ctrl+]",
        )
        self.acao_tras = acao(
            "anotacao_para_tras", self.tr("Mandar para trás"), "tras", lambda: self.anotacoes.ordenar(False), "Ctrl+["
        )
        self.acao_travar = acao(
            "travar_anotacao",
            self.tr("Travar (não se move nem muda pelo mouse)"),
            "cadeado",
            lambda: self.anotacoes.travar(),
        )
        self.acao_travar.setCheckable(True)
        self.acao_tirar = acao("tirar_anotacao", self.tr("Tirar"), "lixeira", self.anotacoes.tirar_escolhidas, "Del")
        fluxo.addWidget(self._separador())
        self.acao_grudar = acao(
            "ima_das_anotacoes",
            self.tr(
                "O ímã (F3): as pontas e os cantos se prendem nos zeros e nos picos da onda e nos outros desenhos; o "
                "Ctrl inverte num gesto. O que ele pega se escolhe no rodapé"
            ),
            "ima",
            lambda: None,
        )
        self.acao_grudar.setCheckable(True)
        self.acao_grudar.setChecked(ajustes().ligado)
        self.acao_grudar.toggled.connect(ajustes().ligar)
        ajustes().mudou.connect(self._ima_mudou)
        self.acao_caderno = acao(
            "anotacao_ao_caderno",
            self.tr("Referenciar no caderno de notas (as escolhidas ou a janela visível)"),
            "caderno",
            self._ao_caderno,
        )
        fluxo.addWidget(botao_de_ajuda("anotacoes"))

        # Por métodos (não lambdas): o Qt desliga sozinho quando a barra some com a vista.
        anotacoes.ferramentaMudou.connect(self._ferramenta_mudou)
        anotacoes.selecaoMudou.connect(self.atualizar)
        anotacoes.estiloMudou.connect(self.atualizar)
        anotacoes.vista.mudou.connect(self._vista_mudou)
        aparencia().mudou.connect(self._tema_mudou)
        self.atalhos_ligados(False)
        self.atualizar()

    # ------------------------------------------------------------------ as peças

    def _botao(self, acao: QAction) -> QToolButton:
        b = QToolButton()
        b.setProperty("variante", "fantasma")
        b.setDefaultAction(acao)
        b.setIconSize(QSize(16, 16))
        b.setAutoRaise(True)
        return b

    def _botao_de_menu(self, nome: str, dica: str, texto: str = "") -> QToolButton:
        b = QToolButton()
        b.setObjectName(nome)
        b.setProperty("variante", "fantasma")
        b.setToolTip(dica)
        b.setAutoRaise(True)
        b.setIconSize(QSize(16, 16))
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        if texto:
            b.setText(texto)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        b.setMenu(QMenu(b))
        return b

    def _separador(self) -> QWidget:
        linha = QFrame()
        linha.setObjectName("separador_da_barra")
        linha.setFixedSize(1, 18)
        return linha

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        if self._sujo:
            self._sujo = False
            self.atualizar()

    def atalhos_ligados(self, ligados: bool) -> None:
        """As teclas das ferramentas valem só com a barra aberta (a ``C`` dos cursores e a ``Z`` do zoom continuam
        valendo sempre)."""
        for a in self._atalhos:
            a.setEnabled(ligados)

    # ------------------------------------------------------------------ em dia com a escolha

    def _ima_mudou(self) -> None:
        self.acao_grudar.setChecked(ajustes().ligado)

    def _ferramenta_mudou(self, _nome: str) -> None:
        self.atualizar()

    def _vista_mudou(self, _vista, campos) -> None:
        if "anotacoes" in campos:
            self.atualizar()

    def _tema_mudou(self, _tema) -> None:
        self.atualizar()

    def atualizar(self) -> None:
        if not isValid(self) or not self.isVisible() and not self._primeira:
            self._sujo = True
            return
        self._primeira = False
        self._enchendo = True
        try:
            self._atualizar()
        finally:
            self._enchendo = False

    def _atualizar(self) -> None:
        t = aparencia().tema
        a = self.anotacoes
        ferramenta = self.acoes_das_ferramentas.get(a.ferramenta)
        if ferramenta is not None and not ferramenta.isChecked():
            ferramenta.setChecked(True)
        estilo = a.estilo_mostrado()
        escolhidas = a.escolhidas()
        tipos = {b.tipo for b in escolhidas} or {a.ferramenta}
        self.cor.setIcon(icone_da_cor(estilo["cor"], t.texto2))
        self.fundo.setIcon(icone_do_fundo(estilo["preenchimento"], t.texto2))
        self.espessura.setIcon(icone_das_espessuras(t.texto2))
        escolhida = f"{estilo['espessura']:g} px" if estilo["espessura"] else self.tr("A do tipo")
        self.espessura.setToolTip(self.tr("A espessura: {}").format(decimal(escolhida)))
        self.traco.setIcon(amostra_de_linha(1.6, _ESTILOS_DO_QT[estilo["traco"]], t.texto2))
        self.opacidade.setText(f"{round(estilo['opacidade'] * 100)} %")
        self.fonte.setText(decimal(f"{estilo['fonte']:g} pt") if estilo["fonte"] else "Aa")
        self.ponta.setVisible(bool(tipos & {"seta"}))
        self.forma.setVisible(bool(tipos & {"marcador"}))
        self.fundo.setVisible(
            bool(tipos & {"retangulo", "elipse", "regiao", "marcador", "texto", "seta", "linha", "selecionar"})
        )
        self._encher_os_menus(estilo, t.texto)
        tem = bool(escolhidas)
        for acao in (self.acao_duplicar, self.acao_frente, self.acao_tras, self.acao_travar, self.acao_tirar):
            acao.setEnabled(tem)
        self.acao_travar.setChecked(tem and all(b.travada for b in escolhidas))

    def _encher_os_menus(self, estilo: dict, cor_do_texto: str) -> None:
        def opcao(menu: QMenu, texto: str, marcada: bool, muda: dict, icone: QIcon | None = None) -> None:
            """Uma opção marcável do menu, com os campos do estilo que ela muda."""
            a = menu.addAction(texto, lambda: self.anotacoes.aplicar_estilo(**muda))
            if icone is not None:
                a.setIcon(icone)
            a.setCheckable(True)
            a.setChecked(marcada)

        self._encher_a_paleta(opcao, self.cor.menu(), "cor", self.tr("A do tema"), estilo, cor_do_texto)
        menu = self.fundo.menu()
        self._encher_a_paleta(opcao, menu, "preenchimento", self.tr("Sem preenchimento"), estilo, cor_do_texto)
        menu.addSeparator()
        for o in (0.1, 0.2, 0.35, 0.5, 0.75, 1.0):
            marcada = abs(estilo["opacidade_do_fundo"] - o) < 1e-9
            opcao(menu, self.tr("Fundo a {} %").format(round(o * 100)), marcada, {"opacidade_do_fundo": o})
        menu = self.espessura.menu()
        menu.clear()
        opcao(menu, self.tr("A do tipo"), estilo["espessura"] == 0, {"espessura": 0.0})
        for e in ESPESSURAS:
            amostra = amostra_de_linha(e, Qt.PenStyle.SolidLine, cor_do_texto)
            opcao(menu, decimal(f"{e:g} px"), estilo["espessura"] == e, {"espessura": e}, amostra)
        menu = self.traco.menu()
        menu.clear()
        for chave, nome in TRACOS.items():
            amostra = amostra_de_linha(1.6, _ESTILOS_DO_QT[chave], cor_do_texto)
            opcao(menu, self.tr(nome), estilo["traco"] == chave, {"traco": chave}, amostra)
        menu = self.opacidade.menu()
        menu.clear()
        for o in OPACIDADES:
            opcao(menu, f"{round(o * 100)} %", abs(estilo["opacidade"] - o) < 1e-9, {"opacidade": o})
        self._encher_a_fonte(opcao, self.fonte.menu(), estilo)
        for botao, campo, nomes in ((self.ponta, "ponta", PONTAS), (self.forma, "forma", MARCAS)):
            menu = botao.menu()
            menu.clear()
            for chave, nome in nomes.items():
                opcao(menu, self.tr(nome), estilo[campo] == chave, {campo: chave})

    def _encher_a_fonte(self, opcao, menu: QMenu, estilo: dict) -> None:
        menu.clear()
        opcao(menu, self.tr("A do tema"), estilo["fonte"] == 0, {"fonte": 0.0})
        for f in FONTES:
            opcao(menu, decimal(f"{f:g} pt"), estilo["fonte"] == f, {"fonte": f})
        menu.addSeparator()
        for campo, nome in (
            ("negrito", self.tr("Negrito")),
            ("italico", self.tr("Itálico")),
            ("caixa", self.tr("Texto num quadro")),
        ):
            opcao(menu, nome, bool(estilo[campo]), {campo: not estilo[campo]})

    def _encher_a_paleta(self, opcao, menu: QMenu, campo: str, vazio: str, estilo: dict, cor_do_texto: str) -> None:
        menu.clear()
        opcao(menu, vazio, estilo[campo] == "", {campo: ""}, amostra_de_cor("", cor_do_texto))
        for cor, nome in CORES_RAPIDAS.items():
            opcao(menu, self.tr(nome), estilo[campo] == cor, {campo: cor}, amostra_de_cor(cor, cor_do_texto))
        menu.addSeparator()
        menu.addAction(self.tr("Outra cor…"), lambda: self._outra_cor(campo, estilo[campo]))

    def _encher_os_carimbos(self) -> None:
        menu = self.carimbos.menu()
        menu.clear()
        salvos = carimbos.carimbos()
        for nome, estilo in salvos:
            a = menu.addAction(nome, lambda _=False, e=estilo: self.anotacoes.aplicar_estilo(**e))
            a.setIcon(amostra_de_cor(estilo.get("cor", ""), aparencia().tema.texto))
        if not salvos:
            vazio = menu.addAction(self.tr("Nenhum carimbo salvo"))
            vazio.setEnabled(False)
        menu.addSeparator()
        menu.addAction(self.tr("Salvar o estilo como carimbo…"), self.salvar_carimbo)
        if salvos:
            apagar = menu.addMenu(self.tr("Apagar um carimbo"))
            for nome, _estilo in salvos:
                apagar.addAction(nome, lambda _=False, n=nome: carimbos.apagar(n))

    def salvar_carimbo(self) -> str | None:
        """Pede o nome e guarda o estilo mostrado (o da primeira escolhida, ou o das próximas)."""
        nome = self.anotacoes.pedir_texto(self.tr("Salvar o carimbo"), self.tr("O nome do carimbo:"), "")
        if nome is None or not nome.strip():
            return None
        carimbos.salvar(nome, self.anotacoes.estilo_mostrado())
        return nome.strip()

    def _outra_cor(self, campo: str, atual: str) -> None:
        cor = self.anotacoes.pedir_cor(atual or aparencia().tema.texto)
        if cor:
            self.anotacoes.aplicar_estilo(**{campo: cor})

    def _ao_caderno(self) -> None:
        a = self.anotacoes
        escolhidas = a.escolhidas()
        if escolhidas:
            for b in escolhidas:
                a.referenciar_anotacao(b)
            return
        for faixa, caixa in a.caixas():
            if caixa is not None:
                v0, v1 = caixa.viewRange()[0]
                a.referenciar(a.do_eixo(v0), a.do_eixo(v1), faixa=faixa)
                return


__all__ = ["BarraDeAnotacao", "amostra_de_cor"]
