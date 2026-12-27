"""A barra ao lado do que foi clicado na página das Figuras (docs/plan-v1.5.md, FIG-05): as edições mais usadas daquilo, num
gesto só. O resto fica nas propriedades, à direita, que mostram a mesma escolha.

O que cada escolha mostra: na **curva**, a cor, a espessura, o traço, o marcador, o preenchimento e o nome; nos números ou no
nome de um **eixo**, os limites, a escala, o nome, a unidade, o formato e a grade; na **legenda**, o lugar, as colunas, a
moldura e a ordem; num **texto**, a fonte, o tamanho, o negrito, o itálico, a cor e o alinhamento; numa **forma**, o traço, o
fundo, os cantos e a sombra; numa **imagem**, o corte, a opacidade, a moldura e a troca; na **página**, o tamanho, o fundo,
as margens e o estilo; em **vários itens**, o alinhamento.

A barra some durante um gesto, com o Esc e com a preferência desligada (a mesma da barra da curva, na Análise).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QToolButton, QWidget
from shiboken6 import isValid

from ... import idioma, preferencias
from ...dados import figura as fig
from ...dados.arrumar import letra_da_figura
from ...dados.figura import Figura, Painel
from ...dados.mapa_da_pagina import LINHAS, Elemento
from ...dados.objetos_da_pagina import ABERTOS, DE_TEXTO, FAMILIAS_DO_OBJETO, PONTAS, TRACOS_DO_OBJETO, Objeto
from ...tema.elevacao import Sombra
from ...tema.icones import IconeDoTema
from ..analise.aparencia_do_traco import icone_do_traco
from .campos import BotaoDeCor, CampoDaPagina, botao
from .editor_de_itens import ALINHAR, DISTRIBUIR
from .elementos import limites_escritos, prefixos_da_unidade
from .propriedades_do_objeto import COM_CANTOS, ICONES_DE_ALINHAR, ICONES_DE_DISTRIBUIR, ICONES_DO_TEXTO
from .secoes import CampoDeTexto, CampoDoLimite, campo_decimal

if TYPE_CHECKING:
    from .area import AreaDeFiguras

VAO = 12  # px entre a barra e o que foi clicado
PADROES = {"-": (), "--": (3.7, 1.6), ":": (1.0, 1.65), "-.": (6.4, 1.6, 1.0, 1.6)}


@dataclass(frozen=True)
class Alvo:
    """Para o que a barra é: o ``tipo`` dela e o que está escolhido."""

    tipo: str
    chave: tuple
    elemento: Elemento | None = None


class BarraDoEscolhido(QFrame):
    def __init__(self, area: AreaDeFiguras):
        super().__init__(area.pagina)
        self.setObjectName("barra_do_escolhido")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAccessibleName(self.tr("As edições do que está escolhido"))
        self.area, self.pagina, self.folha, self.itens = area, area.pagina, area.pagina.folha, area.itens
        self.linha = QHBoxLayout(self)
        self.linha.setContentsMargins(6, 4, 6, 4)
        self.linha.setSpacing(3)
        self.alvo: Alvo | None = None
        self.campos: dict[str, QWidget] = {}
        self._na_pagina = False  # o último clique foi no papel, sem nada embaixo
        self._dispensada: tuple | None = None  # o Esc: só outra escolha a traz de volta
        self._enchendo = False
        self._encher: list[Callable[[], None]] = []
        self._mostrada: tuple | None = None  # a figura e os traços que os campos mostram
        Sombra(self, 8)
        self.hide()
        self.folha.pintou.connect(self.acompanhar)
        self.folha.paginaClicada.connect(self._clicou_no_papel)
        self.folha.selecaoMudou.connect(self._outra_escolha)
        self.folha.elementoEscolhido.connect(self._outra_escolha)
        for barra in (self.pagina.rolagem.horizontalScrollBar(), self.pagina.rolagem.verticalScrollBar()):
            barra.valueChanged.connect(self.acompanhar)
        self.pagina.rolagem.viewport().installEventFilter(self)

    # ------------------------------------------------------------------ o que está escolhido

    @property
    def _figura(self) -> Figura:
        figura = self.area.figura
        assert figura is not None  # a barra só aparece com uma figura
        return figura

    @property
    def _painel(self) -> Painel:
        assert self.alvo is not None and self.alvo.elemento is not None
        id_ = self.alvo.elemento.painel
        return next(p for p in self._figura.paineis if p.id == id_)

    @property
    def _objeto(self) -> Objeto:
        assert self.alvo is not None
        objeto = self._figura.item(self.alvo.chave[1])
        assert isinstance(objeto, Objeto)
        return objeto

    def _clicou_no_papel(self) -> None:
        self._na_pagina, self._dispensada = True, None
        self.acompanhar()

    def _outra_escolha(self, escolha=None) -> None:
        if escolha:
            self._na_pagina, self._dispensada = False, None
        self.acompanhar()

    def _o_alvo(self) -> Alvo | None:
        figura, folha = self.area.figura, self.folha
        if figura is None or folha.pronta is None or not preferencias.barra_na_curva() or self._ocupada():
            return None
        ids, e = folha.selecao, folha.elemento
        itens = [i for id_ in ids if (i := figura.item(id_)) is not None]
        if len(itens) > 1:
            return Alvo("varios", ("varios", len(itens) > 2, any(i.grupo for i in itens)))
        if itens and isinstance(itens[0], Objeto):
            return Alvo(_tipo_do_objeto(itens[0]), ("objeto", itens[0].id))
        if e is not None and e.tipo not in LINHAS and figura.item(e.painel) is not None:
            tipo = {
                "curva": "curva",
                "entrada": "curva",
                "legenda": "legenda",
                "numeros_x": "eixo",
                "nome_x": "eixo",
                "numeros_y": "eixo",
                "nome_y": "eixo",
                "rotulo": "texto_do_painel",
                "titulo": "texto_do_painel",
                "eixo": "painel",
            }.get(e.tipo)
            return Alvo(tipo, e.identidade, e) if tipo is not None else None
        if self._na_pagina and not itens:
            return Alvo("pagina", ("pagina", figura.id))
        return None

    def _ocupada(self) -> bool:
        """Se há um gesto ou um texto sendo editado: a barra não fica no caminho."""
        folha, gesto = self.folha, self.folha.mao.gesto
        editando = folha.editor is not None and isValid(folha.editor)
        return bool(
            (gesto is not None and (gesto.andou or gesto.tipo == "pontos"))
            or folha.arrastando
            or folha.em_edicao
            or editando
            or folha.mao.ferramenta is not None
        )

    def acompanhar(self) -> None:
        """Mostra a barra do que está escolhido, ao lado dele, ou a esconde."""
        alvo = self._o_alvo()
        if alvo is None or alvo.chave == self._dispensada or not self.folha.isVisible():
            self.hide()
            return
        if self.alvo is None or (alvo.tipo, alvo.chave) != (self.alvo.tipo, self.alvo.chave):
            self._montar(alvo)
        self.alvo = alvo
        self.atualizar()
        onde = self._onde(alvo)
        if onde is None:
            self.hide()
            return
        if self.pos() != onde:
            self.move(onde)
        if self.isHidden():
            self.show()
            self.raise_()

    # ------------------------------------------------------------------ o lugar

    def _onde(self, alvo: Alvo) -> QPoint | None:
        """Em cima do escolhido; embaixo, se em cima não cabe; e sempre dentro da área da página."""
        r, area = self._caixa(alvo), QRectF(self.pagina.rolagem.geometry()).adjusted(4, 4, -4, -4)
        r.translate(QPointF(self.folha.mapTo(self.pagina, QPoint(0, 0))))
        if not r.adjusted(-1, -1, 1, 1).intersects(area):
            return None
        largura, altura = self.width(), self.height()
        x = min(max(r.center().x() - largura / 2, area.left()), max(area.right() - largura, area.left()))
        y = r.top() - VAO - altura
        if y < area.top():
            y = r.bottom() + VAO
        if y + altura > area.bottom():
            y = area.top()
        return QPoint(round(x), round(y))

    def _caixa(self, alvo: Alvo) -> QRectF:
        """O que a barra não cobre, em pixels da folha: as alças também, ou só o ponto do clique numa curva."""
        folha = self.folha
        if alvo.tipo in ("curva", "pagina") and folha.clique is not None:
            return QRectF(folha.clique, QSize(1, 1)).translated(-0.5, -0.5)
        if alvo.elemento is not None:
            return folha.retangulo(alvo.elemento)
        q = folha.mao.caixa_da_selecao()
        if q is None:
            return QRectF(folha.rect())
        x0, y0, x1, y1 = (v * folha.por_mm for v in q.limites)
        r = QRectF(x0, y0, x1 - x0, y1 - y0)
        for alca in folha.mao.alcas():
            r = r.united(QRectF(alca.onde.x() - 5, alca.onde.y() - 5, 10, 10))
        return r

    # ------------------------------------------------------------------ montar e encher

    def _montar(self, alvo: Alvo) -> None:
        while (item := self.linha.takeAt(0)) is not None:
            if (w := item.widget()) is not None:
                w.hide()
                w.deleteLater()
        self.alvo, self.campos, self._encher, self._mostrada = alvo, {}, [], None
        getattr(self, f"_montar_{alvo.tipo}")()

    def atualizar(self) -> None:
        """Os valores de agora nos campos (o que está sendo escrito fica)."""
        if self.alvo is None or self.area.figura is None:
            return
        agora = (self.area.figura, self.area.propriedades.eixos)
        if self._mostrada is not None and all(a is b for a, b in zip(agora, self._mostrada, strict=True)):
            return
        self._mostrada, self._enchendo = agora, True
        try:
            for encher in self._encher:
                encher()
        finally:
            self._enchendo = False
        self.adjustSize()

    def _por(self, nome: str, campo: QWidget, encher: Callable[[], None] | None = None) -> QWidget:
        campo.setObjectName(f"barra_{nome}")
        campo.setParent(self)
        self.campos[nome] = campo
        self.linha.addWidget(campo)
        if encher is not None:
            self._encher.append(encher)
        return campo

    def _so_da_mao(self, fazer: Callable) -> Callable:
        """``fazer`` só com a mão do usuário: encher o campo não é uma mudança."""
        return lambda *args: None if self._enchendo else fazer(*args)

    def _separar(self) -> None:
        traco = QWidget(self)
        traco.setObjectName("separador_da_barra")
        traco.setFixedSize(1, 18)
        self.linha.addSpacing(3)
        self.linha.addWidget(traco)
        self.linha.addSpacing(3)

    def _nome(self, texto: str) -> None:
        rotulo = QLabel(texto, self)
        rotulo.setObjectName("rotulo_da_propriedade")
        self.linha.addWidget(rotulo)

    def _cor(self, nome: str, dica: str, ler: Callable[[], str], mudar: Callable[[str], object], sem: str = "") -> None:
        b = BotaoDeCor(dica, sem)
        b.setFixedSize(QSize(34, 24))
        b.corMudou.connect(self._so_da_mao(mudar))
        self._por(nome, b, lambda: b.mostrar(ler()))

    def _numero(
        self,
        nome: str,
        dica: str,
        faixa: tuple[str, float, float, float],
        ler: Callable[[], float],
        mudar: Callable[[float], object],
        casas: int = 1,
    ) -> None:
        campo = campo_decimal(*faixa, casas)
        campo.setToolTip(dica)
        campo.setAccessibleName(dica)
        campo.setFixedWidth(82)
        campo.valueChanged.connect(self._so_da_mao(mudar))
        self._por(
            nome, campo, lambda: None if campo.hasFocus() and campo.lineEdit().isModified() else campo.setValue(ler())
        )

    def _liga(self, nome: str, dica: str, icone: str, ler: Callable[[], bool], mudar: Callable[[bool], object]) -> None:
        b = botao(dica, icone, lambda: mudar(b.isChecked()), liga=True)
        self._por(nome, b, lambda: b.setChecked(ler()))

    def _botao(self, nome: str, dica: str, icone: str, fazer: Callable[[], object]) -> None:
        self._por(nome, botao(dica, icone, fazer))

    def _menu(
        self,
        nome: str,
        dica: str,
        opcoes: Mapping,
        ler: Callable[[], object],
        mudar: Callable[[object], object],
        icone: str = "",
        desenho: Callable[[object], QIcon] | None = None,
    ) -> None:
        """Um botão com as ``opcoes`` num menu: com o ``icone`` fixo, o ``desenho`` da opção de agora ou o nome dela."""
        b = QToolButton()
        b.setToolTip(dica)
        b.setAccessibleName(dica)
        b.setAutoRaise(True)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        if icone:
            IconeDoTema(b, icone)
        elif desenho is not None:
            b.setIconSize(QSize(36, 12))
        menu = QMenu(b)
        menu.aboutToShow.connect(lambda: self._encher_o_menu(menu, opcoes, ler, mudar, desenho))
        b.setMenu(menu)

        def encher() -> None:
            if desenho is not None:
                b.setIcon(desenho(ler()))
            elif not icone:
                b.setText(idioma.t(str(opcoes.get(ler(), "…"))))

        self._por(nome, b, encher)

    @staticmethod
    def _encher_o_menu(menu: QMenu, opcoes: Mapping, ler, mudar, desenho) -> None:
        menu.clear()
        for valor, texto in opcoes.items():
            acao = menu.addAction(idioma.t(texto), lambda v=valor: mudar(v))
            acao.setCheckable(True)
            acao.setChecked(ler() == valor)
            if desenho is not None:
                acao.setIcon(desenho(valor))

    def _texto(self, nome: str, dica: str, largura: int, ler: Callable[[], tuple], mudar: Callable) -> None:
        """``ler()``: o valor (``None``: o automático) e o automático, que fica apagado."""
        campo = CampoDeTexto()
        campo.setAccessibleName(dica)
        campo.setFixedWidth(largura)
        campo.textoMudou.connect(self._so_da_mao(mudar))

        def encher() -> None:
            campo.definir(*ler())
            if not campo.toolTip():
                campo.setToolTip(dica)

        self._por(nome, campo, encher)

    # ------------------------------------------------------------------ mudar

    def _no_painel(self, texto: str, juntar: bool = False, **campos: Any) -> None:
        with suppress(fig.FiguraInvalida, ValueError):  # o campo volta ao que era
            nova = fig.trocar_painel(self._figura, replace(self._painel, **campos))
            self.area.propriedades.mudar.emit(nova, texto, juntar)
            return
        self._mostrada = None
        self.atualizar()

    def _na_figura(self, criar: Callable[[], Figura], texto: str, juntar: bool = False) -> None:
        with suppress(fig.FiguraInvalida, ValueError):
            nova = criar()
            if nova != self._figura:
                self.area.propriedades.mudar.emit(nova, texto, juntar)

    def _no_objeto(self, texto: str, juntar: bool = False, **campos: Any) -> None:
        self.itens.campos(texto, juntar, **campos)

    # ------------------------------------------------------------------ nos painéis

    def _montar_curva(self) -> None:
        def e() -> fig.EstiloDoTraco:
            return self._painel.estilo_do_traco(self._traco_escolhido())

        def mudar(texto: str, juntar: bool = False, **campos) -> None:
            painel, id_ = self._painel, self._traco_escolhido()
            novo = painel.com_estilo_do_traco(id_, replace(painel.estilo_do_traco(id_), **campos))
            self._no_painel(texto, juntar, tracos=novo.tracos)

        self._cor(
            "cor",
            self.tr("Cor"),
            lambda: e().cor or self._da_vista()[1],
            lambda c: mudar(self.tr("Mudar a cor do traço"), cor=c or None),
        )
        self._numero(
            "espessura",
            self.tr("Espessura"),
            ("pt", *fig.ESPESSURA_PT, 0.1),
            lambda: e().espessura_pt or self._figura.estilo.linha_pt,
            lambda v: mudar(self.tr("Mudar a espessura do traço"), True, espessura_pt=v),
            casas=2,
        )
        self._menu(
            "traco",
            self.tr("Traço"),
            {None: "como na vista", **fig.TRACEJADOS},
            lambda: e().tracejado,
            lambda v: mudar(self.tr("Mudar o tracejado"), tracejado=v),
            desenho=lambda v: icone_do_traco(PADROES[str(v or self._da_vista()[2])]),
        )
        self._menu(
            "marcador",
            self.tr("Marcador"),
            fig.MARCADORES,
            lambda: e().marcador,
            lambda v: mudar(self.tr("Mudar o marcador"), marcador=v),
            icone="marcas",
        )
        self._liga(
            "preencher",
            self.tr("Preencher a área embaixo da curva"),
            "preencher",
            lambda: self._da_vista()[3] if e().preencher is None else bool(e().preencher),
            lambda v: mudar(self.tr("Mudar o preenchimento"), preencher=v),
        )
        self._texto(
            "nome",
            self.tr("O nome na legenda"),
            110,
            lambda: (e().nome, self._da_vista()[0]),
            lambda v: mudar(self.tr("Mudar o nome do traço"), nome=v),
        )

    def _traco_escolhido(self) -> str:
        assert self.alvo is not None and self.alvo.elemento is not None
        return self.alvo.elemento.chave

    def _da_vista(self) -> tuple[str, str, str, bool]:
        """O nome, a cor, o tracejado e o preenchimento do traço como a vista os mostra."""
        id_ = self._traco_escolhido()
        for t in self.area.propriedades.secao_dos_tracos.tracos:
            if t.id == id_:
                return t.nome, t.cor, "--" if t.tracejado else "-", t.preenchido
        assert self.alvo is not None and self.alvo.elemento is not None
        return self.alvo.elemento.texto, "#1a1a1a", "-", False

    def _montar_eixo(self) -> None:
        assert self.alvo is not None and self.alvo.elemento is not None
        eixo = "x" if self.alvo.elemento.tipo.endswith("x") else "y"
        eixos = self.area.propriedades.eixos.get(self.alvo.elemento.painel)
        self._nome(self.tr("Eixo {}").format(eixo))
        if eixo == "x" or eixos is None or eixos.y is not None:  # com várias faixas, cada uma tem o y dela, automático
            self._montar_os_limites(eixo)
        if eixos is not None and eixos.tipo == "espectro":
            self._liga(
                "log",
                self.tr("Escala logarítmica"),
                "log",
                lambda: self.alvo is not None and self.alvo.elemento is not None and self._em_log(eixo),
                lambda v: self._no_painel(
                    self.tr("Mudar a escala do {}").format(eixo),
                    False,
                    **{f"escala_{eixo}": "log" if v else "linear" if eixo == "x" else ""},
                ),
            )
        if eixo == "y":
            self._menu(
                "formato",
                self.tr("O formato dos números"),
                fig.NUMEROS,
                lambda: self._painel.numeros_y,
                lambda v: self._no_painel(self.tr("Mudar o formato dos números"), numeros_y=v),
                icone="numeros",
            )
        self._montar_a_grade()

    def _em_log(self, eixo: str) -> bool:
        """A escala desenhada (a do painel ou, sem ela, a da vista)."""
        e = self.alvo.elemento.eixo if self.alvo is not None and self.alvo.elemento is not None else None
        return bool(e is not None and (e.log_x if eixo == "x" else e.log_y))

    def _montar_os_limites(self, eixo: str) -> None:
        def eixos():
            return self.area.propriedades.eixos.get(self._painel.id)

        minimo, maximo = CampoDoLimite(), CampoDoLimite()

        def automatico():
            return getattr(eixos(), eixo) if eixos() is not None else None

        def mudar(_valor=None) -> None:
            try:
                limites = limites_escritos(minimo.limite, maximo.limite, automatico())
            except ValueError:
                maximo.marcar_invalido(self.tr("O fim tem de ser maior que o começo"))
                return
            self._no_painel(self.tr("Mudar os limites do {}").format(eixo), False, **{f"limites_{eixo}": limites})

        def encher() -> None:
            limites, de_fabrica = getattr(self._painel, f"limites_{eixo}"), automatico()
            unidade = getattr(eixos(), f"unidade_{eixo}") if eixos() is not None else ""
            for k, campo in enumerate((minimo, maximo)):
                campo.unidade = unidade
                campo.definir_limite(
                    limites[k] if limites is not None else None, de_fabrica[k] if de_fabrica is not None else None
                )

        for nome, campo, dica in (
            ("minimo", minimo, self.tr("Do… (vazio: o automático)")),
            ("maximo", maximo, self.tr("Até… (vazio: o automático)")),
        ):
            campo.setFixedWidth(78)
            campo.setToolTip(dica)
            campo.setAccessibleName(dica)
            campo.limiteMudou.connect(self._so_da_mao(mudar))
            self._por(nome, campo, encher if nome == "minimo" else None)
        self._separar()
        self._texto(
            "nome",
            self.tr("O nome do eixo"),
            110,
            lambda: (
                getattr(self._painel, f"nome_{eixo}"),
                getattr(eixos(), f"nome_{eixo}") if eixos() is not None else "",
            ),
            lambda v: self._no_painel(self.tr("Mudar o nome do eixo {}").format(eixo), False, **{f"nome_{eixo}": v}),
        )
        unidade = getattr(eixos(), f"unidade_{eixo}") if eixos() is not None else ""
        self._menu(
            "unidade",
            self.tr("A unidade dos números"),
            prefixos_da_unidade(unidade),
            lambda: getattr(self._painel, f"prefixo_{eixo}"),
            lambda v: self._no_painel(
                self.tr("Mudar o prefixo do eixo {}").format(eixo), False, **{f"prefixo_{eixo}": v}
            ),
        )

    def _montar_a_grade(self) -> None:
        self._liga(
            "grade",
            self.tr("A grade, em todos os painéis da figura"),
            "grade",
            lambda: self._figura.estilo.grade,
            lambda v: self._na_figura(
                lambda: self._figura.com(estilo=replace(self._figura.estilo, grade=v)), self.tr("Mudar a grade")
            ),
        )

    def _montar_legenda(self) -> None:
        self._menu(
            "lugar",
            self.tr("O lugar da legenda"),
            fig.LEGENDAS,
            lambda: self._painel.legenda,
            lambda v: self._no_painel(self.tr("Mudar a legenda"), legenda=v),
        )
        self._numero(
            "colunas",
            self.tr("As colunas da legenda (0: automáticas)"),
            ("col", 0, fig.COLUNAS_DA_LEGENDA, 1),
            lambda: self._painel.legenda_colunas,
            lambda v: self._no_painel(self.tr("Mudar as colunas da legenda"), True, legenda_colunas=int(v)),
            casas=0,
        )
        self._menu(
            "moldura",
            self.tr("A moldura da legenda"),
            fig.MOLDURAS,
            lambda: self._painel.legenda_moldura,
            lambda v: self._no_painel(self.tr("Mudar a moldura da legenda"), legenda_moldura=v),
            icone="retangulo",
        )
        b = botao(self.tr("A ordem: o que sobe um lugar"), "ordenar", lambda: None)
        menu = QMenu(b)
        menu.aboutToShow.connect(lambda: self._encher_a_ordem(menu))
        b.setMenu(menu)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._por("ordem", b)

    def _encher_a_ordem(self, menu: QMenu) -> None:
        menu.clear()
        painel, tracos = self._painel, self.area.propriedades.secao_dos_tracos.tracos
        lugar = {t: k for k, t in enumerate(painel.legenda_ordem)}
        em_ordem = sorted(tracos, key=lambda t: lugar.get(t.id, len(lugar)))
        for k, t in enumerate(em_ordem):
            ids = [x.id for x in em_ordem]
            if k:
                ids[k - 1], ids[k] = ids[k], ids[k - 1]
            acao = menu.addAction(
                painel.estilo_do_traco(t.id).nome or t.nome,
                lambda ids=tuple(ids): self._no_painel(self.tr("Mudar a ordem da legenda"), legenda_ordem=ids),
            )
            acao.setEnabled(k > 0)

    def _montar_texto_do_painel(self) -> None:
        assert self.alvo is not None and self.alvo.elemento is not None
        nome = self.alvo.elemento.tipo
        elemento = self.alvo.elemento

        def mudar(tamanho: float | None = None, peso: str | None = None) -> None:
            atual = self._painel.estilo_do_texto(nome)
            novo = self._painel.com_estilo_do_texto(
                nome, atual[0] if tamanho is None else tamanho, atual[1] if peso is None else peso
            )
            texto = self.tr("Mudar o estilo de {}").format(idioma.t(fig.TEXTOS_COM_ESTILO[nome]))
            self._no_painel(texto, tamanho is not None, estilos_dos_textos=novo.estilos_dos_textos)

        estilo = self._figura.estilo
        da_figura = estilo.rotulo_do_painel_pt if nome == "rotulo" else estilo.texto_pt
        self._botao("editar", self.tr("Editar o texto (duplo clique)"), "caneta", lambda: self.folha.editar(elemento))
        self._numero(
            "tamanho",
            self.tr("Tamanho"),
            ("pt", 4.0, 72.0, 0.5),
            lambda: self._painel.estilo_do_texto(nome)[0] or da_figura,
            lambda v: mudar(tamanho=v),
        )
        self._liga(
            "negrito",
            self.tr("Negrito"),
            "negrito",
            lambda: self._painel.estilo_do_texto(nome)[1] == "negrito",
            lambda v: mudar(peso="negrito" if v else "normal"),
        )

    def _montar_painel(self) -> None:
        self._texto(
            "titulo",
            self.tr("O título do painel"),
            130,
            lambda: (self._painel.titulo or None, self.tr("sem título")),
            lambda v: self._no_painel(self.tr("Mudar o título do painel"), titulo=v or ""),
        )
        self._menu(
            "legenda",
            self.tr("A legenda"),
            fig.LEGENDAS,
            lambda: self._painel.legenda,
            lambda v: self._no_painel(self.tr("Mudar a legenda"), legenda=v),
            icone="legenda",
        )
        self._montar_a_grade()
        if self._figura.livre:
            self._botao(
                "dados",
                self.tr("Andar com os dados (duplo clique): arrastar muda os limites, e a roda com o Ctrl amplia"),
                "mao",
                lambda: self.folha.entrar_nos_dados(self._painel.id),
            )

    # ------------------------------------------------------------------ nos objetos

    def _montar_texto(self) -> None:
        o = self._objeto
        self._botao(
            "editar", self.tr("Editar o texto (duplo clique)"), "caneta", lambda: self.itens.editar_o_texto(o.id)
        )
        self._menu(
            "fonte",
            self.tr("Fonte"),
            {f: f or "a da figura" for f in FAMILIAS_DO_OBJETO},
            lambda: self._objeto.familia,
            lambda v: self._no_objeto(self.tr("Mudar a fonte"), familia=v),
        )
        self._o_tamanho_das_letras()
        for nome, dica in (("negrito", self.tr("Negrito")), ("italico", self.tr("Itálico"))):
            self._liga(
                nome,
                dica,
                nome,
                lambda n=nome: getattr(self._objeto, n),
                lambda v, n=nome: self.itens.estilo_do_texto(n, v),
            )
        self._cor(
            "cor_do_texto",
            self.tr("Cor do texto"),
            lambda: self._objeto.cor_do_texto,
            lambda c: self._no_objeto(self.tr("Mudar a cor do texto"), cor_do_texto=c),
        )
        for a, icone in ICONES_DO_TEXTO.items():
            self._liga(
                f"alinhar_{a}",
                self.tr("Alinhar o texto {}").format(
                    idioma.t({"esquerda": "à esquerda", "centro": "no meio", "direita": "à direita"}[a])
                ),
                icone,
                lambda a=a: self._objeto.alinhamento == a,
                lambda _v, a=a: self._no_objeto(self.tr("Alinhar o texto"), alinhamento=a),
            )
        if o.tipo in ("balao", "chamada"):
            self._separar()
            self._o_fundo()

    def _o_tamanho_das_letras(self) -> None:
        self._numero(
            "tamanho",
            self.tr("Tamanho"),
            ("pt", 1.0, 400.0, 1.0),
            lambda: self._objeto.tamanho_pt or letra_da_figura(self._figura, self._objeto),
            lambda v: self._no_objeto(self.tr("Mudar o tamanho do texto"), True, tamanho_pt=v),
        )

    def _o_fundo(self) -> None:
        self._cor(
            "fundo",
            self.tr("Cor do fundo"),
            lambda: self._objeto.fundo,
            lambda c: self._no_objeto(self.tr("Mudar o fundo"), fundo=c),
            self.tr("Sem fundo"),
        )

    def _o_traco(self) -> None:
        self._cor(
            "cor",
            self.tr("Cor do traço"),
            lambda: self._objeto.cor,
            lambda c: self._no_objeto(self.tr("Mudar a cor do traço"), cor=c),
        )
        self._numero(
            "espessura",
            self.tr("Espessura (0: sem traço)"),
            ("pt", 0.0, 100.0, 0.5),
            lambda: self._objeto.espessura_pt,
            lambda v: self._no_objeto(self.tr("Mudar a espessura"), True, espessura_pt=v),
        )
        self._menu(
            "traco",
            self.tr("Traço"),
            TRACOS_DO_OBJETO,
            lambda: self._objeto.tracejado,
            lambda v: self._no_objeto(self.tr("Mudar o tracejado"), tracejado=v),
            desenho=lambda v: icone_do_traco(PADROES[str(v)]),
        )

    def _a_sombra(self) -> None:
        self._liga(
            "sombra",
            self.tr("Sombra"),
            "camadas",
            lambda: self._objeto.sombra,
            lambda v: self._no_objeto(self.tr("Mudar a sombra"), sombra=v),
        )

    def _montar_forma(self) -> None:
        self._o_traco()
        self._separar()
        self._o_fundo()
        if self._objeto.tipo in COM_CANTOS:
            self._numero(
                "cantos",
                self.tr("Cantos redondos"),
                ("mm", 0.0, 500.0, 0.5),
                lambda: self._objeto.raio_mm,
                lambda v: self._no_objeto(self.tr("Mudar os cantos"), True, raio_mm=v),
            )
        self._a_sombra()

    def _montar_linha(self) -> None:
        self._o_traco()
        for campo, dica in (("ponta_inicio", self.tr("A ponta do começo")), ("ponta_fim", self.tr("A ponta do fim"))):
            self._menu(
                campo,
                dica,
                PONTAS,
                lambda c=campo: getattr(self._objeto, c),
                lambda v, c=campo: self._no_objeto(self.tr("Mudar a ponta"), False, **{c: v}),
            )

    def _montar_imagem(self) -> None:
        self._botao("trocar", self.tr("Trocar a imagem…"), "imagem", self.itens.trocar_a_imagem)
        self._botao(
            "cortar",
            self.tr("Cortar (os quatro lados, nas propriedades)"),
            "cortar",
            lambda: self.area.propriedades.mostrar_o_campo("cortar_a_imagem"),
        )
        self._numero(
            "opacidade",
            self.tr("Opacidade"),
            ("%", 0.0, 100.0, 5.0),
            lambda: 100 * self._objeto.opacidade,
            lambda v: self._no_objeto(self.tr("Mudar a opacidade"), True, opacidade=v / 100),
            casas=0,
        )
        self._separar()
        self._o_traco()
        self._a_sombra()

    def _montar_qr(self) -> None:
        o = self._objeto
        self._botao("editar", self.tr("O endereço (duplo clique)"), "caneta", lambda: self.itens.editar_o_texto(o.id))
        self._cor(
            "cor",
            self.tr("Cor do código"),
            lambda: self._objeto.cor,
            lambda c: self._no_objeto(self.tr("Mudar a cor do código"), cor=c),
        )
        self._o_fundo()

    def _montar_legenda_solta(self) -> None:
        self._numero(
            "colunas",
            self.tr("As colunas da legenda"),
            ("col", 1, 6, 1),
            lambda: self._objeto.colunas,
            lambda v: self._no_objeto(self.tr("Mudar as colunas da legenda"), True, colunas=int(v)),
            casas=0,
        )
        self._o_tamanho_das_letras()
        self._separar()
        self._o_traco()
        self._o_fundo()

    def _montar_varios(self) -> None:
        assert self.alvo is not None
        for como, icone in ICONES_DE_ALINHAR.items():
            self._botao(f"alinhar_{como}", idioma.t(ALINHAR[como]), icone, lambda c=como: self.itens.alinhar(c))
        if self.alvo.chave[1]:
            self._separar()
            for como, icone in ICONES_DE_DISTRIBUIR.items():
                self._botao(
                    f"distribuir_{como}", idioma.t(DISTRIBUIR[como]), icone, lambda c=como: self.itens.distribuir(c)
                )
        self._separar()
        if self.alvo.chave[2]:
            self._botao("desagrupar", self.tr("Desagrupar (Ctrl+Shift+G)"), "agrupar", self.itens.desagrupar)
        else:
            self._botao("agrupar", self.tr("Agrupar (Ctrl+G)"), "agrupar", self.itens.agrupar)

    # ------------------------------------------------------------------ na página

    def _montar_pagina(self) -> None:
        props = self.area.propriedades
        self._menu(
            "tamanho",
            self.tr("O tamanho da página"),
            {m.id: m.nome for m in fig.MODELOS},
            lambda: self._figura.modelo if self._figura.largura_propria_mm is None else None,
            lambda id_: self._na_figura(
                lambda: fig.trocar_modelo(self._figura, str(id_)),
                self.tr("Trocar a página para {}").format(fig.modelo(str(id_)).nome),
            ),
        )
        self._botao("virar", self.tr("Trocar a largura pela altura (retrato ou paisagem)"), "virar", props.virar.click)
        self._cor(
            "fundo",
            self.tr("Cor do fundo"),
            lambda: self._figura.fundo or "#ffffff",
            lambda c: self._na_figura(lambda: self._figura.com(fundo=c), self.tr("Mudar o fundo da página")),
            self.tr("Branco"),
        )
        margens = CampoDaPagina(self.tr("Margens"), 0.0, 500.0)
        margens.setFixedWidth(86)
        margens.mudouMm.connect(
            self._so_da_mao(
                lambda v: self._na_figura(
                    lambda: self._figura.com(margens_mm=(v,) * 4 if v else ()), self.tr("Mudar as margens"), True
                )
            )
        )
        self._nome(self.tr("Margens"))
        self._por(
            "margens",
            margens,
            lambda: margens.mostrar(
                self._figura.margens_mm[0] if self._figura.margens_mm else 0.0, self._figura.unidade
            ),
        )
        b = QToolButton()
        b.setText(self.tr("Estilo"))
        b.setToolTip(self.tr("As letras, as espessuras e as cores da figura inteira, de um modelo"))
        b.setAutoRaise(True)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(b)
        menu.aboutToShow.connect(lambda: self._encher_os_estilos(menu))
        b.setMenu(menu)
        self._por("estilo", b)

    def _encher_os_estilos(self, menu: QMenu) -> None:
        menu.clear()
        secao, pagina = self.area.propriedades.estilo, self._figura.pagina
        menu.addAction(
            self.tr("O da página ({})").format(pagina.nome), lambda: secao.aplicar_estilo(pagina.estilo, pagina.nome)
        )
        for m in preferencias.modelos_de_estilo():
            menu.addAction(m.nome, lambda m=m: secao.aplicar_estilo(m.estilo, m.nome))

    # ------------------------------------------------------------------ eventos

    def eventFilter(self, _objeto, evento) -> bool:
        if evento.type() == QEvent.Type.Resize and self.isVisible():
            self.acompanhar()
        return False

    def keyPressEvent(self, evento) -> None:
        if evento.key() == Qt.Key.Key_Escape and self.alvo is not None:
            self._dispensada = self.alvo.chave
            self.hide()
            self.folha.setFocus()
            return
        super().keyPressEvent(evento)

    def mousePressEvent(self, evento) -> None:
        evento.accept()  # o clique no vão entre os campos não é da página

    def contextMenuEvent(self, evento) -> None:
        evento.accept()


def _tipo_do_objeto(o: Objeto) -> str:
    if o.tipo in DE_TEXTO:
        return "texto"
    if o.tipo in ABERTOS or o.tipo == "chave":
        return "linha"
    return {"imagem": "imagem", "qr": "qr", "legenda": "legenda_solta"}.get(o.tipo, "forma")


__all__ = ["Alvo", "BarraDoEscolhido"]
