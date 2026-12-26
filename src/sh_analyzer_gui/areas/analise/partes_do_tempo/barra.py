"""A barra da vista de tempo: o menu, sobrepor as faixas, o resumo e a legenda dos traços, os avisos e a escala por divisão.

Um mixin da ``VistaDeTempo`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QToolButton
from shiboken6 import isValid

from ....componentes.barra_da_vista import BarraDaVista
from ....componentes.basicos import texto_ao_lado
from ....componentes.chip import ChipDeTraco
from ....componentes.numeros import decimal, formatar_si
from ....graficos.faixa import divisao_do_eixo
from ....graficos.ferramentas import FerramentasDosGraficos
from ....modelo.comandos import MudarOpcoesDaVista
from ....modelo.objetos import Traco
from ....tema.icones import IconeDoTema
from ..acoes_da_escala import acoes_da_escala, estado_do_chip
from ..medir_ciclos import MedidorDeCiclos

if TYPE_CHECKING:
    from ..vista_tempo import VistaDeTempo


class BarraDaVistaDeTempo:
    def _menu(self: VistaDeTempo, caixa, x: float, y: float, posicao) -> None:
        regiao = self._cursores.regiao()
        da_vista = []
        if self.itens:
            aqui = QAction(self.tr("Dividir a captura aqui"), self.grafico)
            aqui.setObjectName("dividir_aqui")
            aqui.triggered.connect(lambda: self.edicao.divisaoPedida.emit(x, x))
            da_vista = [self.acao_editar, aqui]
            if ruim := next(((a, b) for a, b in self._ruins_da_caixa(caixa) if a <= x <= b), None):
                desmarcar = QAction(self.tr("Tirar a marca de trecho ruim"), self.grafico)
                desmarcar.setObjectName("tirar_a_marca_de_ruim")
                desmarcar.triggered.connect(lambda: self.edicao.marcaPedida.emit(*ruim, False))
                da_vista.append(desmarcar)
        self.anotacoes.menu(caixa, self.numero_da_caixa(caixa), x, y, regiao, posicao, da_vista)

    # ------------------------------------------------------------------ a barra da vista

    @property
    def barra(self: VistaDeTempo) -> BarraDaVista:
        """A barra da vista (o contrato das vistas, ``vista_base.py``)."""
        return self._barra

    def _criar_barra(self: VistaDeTempo) -> None:
        # A barra única das vistas (componentes/barra_da_vista.py): a escolha da vista à esquerda, a informação da
        # janela no meio e as ferramentas fixas à direita, na ordem de todas as vistas.
        self._barra = BarraDaVista()
        self.medidor_de_ciclos = MedidorDeCiclos(self)
        self.acao_ajustar = QAction(self.tr("Ajustar tudo"), self)
        self.acao_ajustar.setShortcut(QKeySequence("F"))
        self.acao_ajustar.setToolTip(self.tr("Ajustar tudo (F)"))
        self.acao_ajustar.triggered.connect(self.ajustar)
        self.acao_voltar = QAction(self.tr("Voltar o zoom"), self)
        self.acao_voltar.setShortcut(QKeySequence(Qt.Key.Key_Backspace))
        self.acao_voltar.setToolTip(self.tr("Voltar ao zoom anterior (Backspace)"))
        self.acao_voltar.triggered.connect(self.voltar)
        self.acao_sobrepor = QAction(self.tr("Sobrepor"), self)
        self.acao_sobrepor.setCheckable(True)
        self.acao_sobrepor.setChecked(self.sobrepor)
        self.acao_sobrepor.setToolTip(self.tr("Todos os traços numa faixa só (desligado: cada um na sua faixa)"))
        self.acao_sobrepor.toggled.connect(self.definir_sobrepor)
        self.acao_caixa = QAction(self.tr("Zoom em caixa"), self)
        self.acao_caixa.setCheckable(True)
        self.acao_caixa.setShortcut(QKeySequence("Z"))
        self.acao_caixa.setToolTip(self.tr("Zoom em caixa (Z e arrastar; Esc desarma)"))
        self.acao_caixa.toggled.connect(self.armar_zoom_em_caixa)
        desarmar = QAction(self)
        desarmar.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        desarmar.triggered.connect(self._esc)
        self.acao_cursores = QAction(self.tr("Cursores"), self)
        self.acao_cursores.setCheckable(True)
        self.acao_cursores.setShortcut(QKeySequence("C"))
        self.acao_cursores.setToolTip(self.tr("Ligar os cursores (C)"))
        self.acao_cursores.toggled.connect(self.ligar_cursores)
        self.acao_anotar = QAction(self.tr("Anotar"), self)
        self.acao_anotar.setCheckable(True)
        self.acao_anotar.setShortcut(QKeySequence("A"))
        self.acao_anotar.setToolTip(self.tr("Anotar no gráfico: as formas, os textos e a caneta (A)"))
        self.acao_anotar.toggled.connect(self.mostrar_anotacao)
        self.acao_editar = QAction(self.tr("Editar os dados"), self)
        self.acao_editar.setObjectName("editar_os_dados")
        self.acao_editar.setCheckable(True)
        self.acao_editar.setShortcut(QKeySequence("E"))
        self.acao_editar.setToolTip(
            self.tr("Editar os dados: selecionar um trecho no gráfico e ficar só com ele (E). O original não muda")
        )
        self.acao_editar.toggled.connect(self.editar_os_dados)
        for acao in (
            self.acao_ajustar,
            self.acao_voltar,
            self.acao_caixa,
            desarmar,
            self.acao_cursores,
            self.acao_anotar,
            self.acao_editar,
        ):
            acao.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.addAction(acao)
        IconeDoTema(self.acao_editar, "recortar", papel_ligado="acento")
        IconeDoTema(self.acao_ajustar, "expandir")
        IconeDoTema(self.acao_voltar, "desfazer")
        IconeDoTema(self.acao_caixa, "zoom", papel_ligado="acento")
        IconeDoTema(self.acao_sobrepor, "camadas", papel_ligado="acento")
        IconeDoTema(self.acao_cursores, "cursores", papel_ligado="acento")
        IconeDoTema(self.acao_anotar, "caneta", papel_ligado="acento")
        self.acao_destravar, self.acao_igualar = acoes_da_escala(
            self, self.destravar_selecionados, self.igualar_escalas, com_tempo=True
        )
        # A grade, os valores e as setas (graficos/ferramentas.py): o F, o Backspace e o Z são os desta vista.
        self.ferramentas = FerramentasDosGraficos(
            self,
            graficos=lambda: list(self.faixas.values()),
            andar=self._andar_escolhido,
            ler=self._valores_em,
            ao_proximo=self._cursores.ao_proximo,
            criar=("valores",),
        )
        self.acao_valores = self.ferramentas.acao_valores
        sobrepor = QToolButton()
        sobrepor.setObjectName("botao_sobrepor")
        sobrepor.setDefaultAction(self.acao_sobrepor)
        sobrepor.setIconSize(QSize(16, 16))
        texto_ao_lado(sobrepor)
        sobrepor.setAutoRaise(True)
        sobrepor.setProperty("variante", "fantasma")
        self._barra.adicionar_escolha(sobrepor)
        for acao, nome, menu in (
            (self.acao_voltar, "voltar", None),
            (self.acao_ajustar, "ajustar", None),
            (self.acao_caixa, "caixa", None),
            (self.ferramentas.acao_grade, "grade", self.ferramentas.menu_da_grade),
            (self.acao_valores, "valores", None),
            (self.acao_cursores, "cursores", self.medidor_de_ciclos.menu()),
            (self.acao_anotar, "anotar", None),
            (self.acao_editar, "editar", None),
        ):
            if acao is not None:
                self._barra.adicionar_ferramenta(acao, nome, menu=menu)
        for acao, nome in ((self.acao_destravar, "destravar"), (self.acao_igualar, "igualar")):
            self._barra.adicionar_ferramenta(acao, nome, com_texto=False)
        self._barra.adicionar_ajuda("tempo")

    @property
    def sobrepor(self: VistaDeTempo) -> bool:
        """Se os traços estão todos numa faixa só (as opções da vista)."""
        return self.vista.opcoes.sobrepor

    def definir_sobrepor(self: VistaDeTempo, sobrepor: bool = True) -> None:
        """Sobrepõe os traços numa faixa só, ou os separa nas faixas deles: um passo de desfazer."""
        if sobrepor == self.sobrepor:
            self.acao_sobrepor.setChecked(self.sobrepor)
            return
        texto = self.tr("Sobrepor os traços de {}") if sobrepor else self.tr("Separar os traços de {} em faixas")
        self.projeto.pilha.push(
            MudarOpcoesDaVista(
                self.vista, self.vista.opcoes.com(sobrepor=sobrepor), texto=texto.format(self.vista.nome)
            )
        )

    # ------------------------------------------------------------------ a legenda

    def _resumo(self: VistaDeTempo, traco: Traco) -> str:
        """O que o chip diz além do nome: ausente, a unidade própria, o ganho e o deslocamento no tempo."""
        r = traco.receita
        fonte = self._fonte_do(traco)
        resumo = []
        if fonte is not None and fonte.esta_ausente:
            resumo.append(self.tr("ausente"))
        canal = self._canal_do(traco)
        if r.unidade and (canal is None or r.unidade != canal.unidade):
            resumo.append(r.unidade)
        if r.ganho != 1:
            resumo.append(decimal(f"×{r.ganho:g}"))
        if r.deslocamento_s:
            resumo.append(f"{formatar_si(r.deslocamento_s, 's', 3)}")
        if not r.cadeia.vazia:
            resumo.append(r.cadeia.resumo())
            estado = self.materializacoes.estado_de(traco)
            if estado is not None and estado.erro:
                resumo.append(self.tr("erro na transformação"))
            elif estado is not None and estado.na_fila:
                resumo.append(self.tr("na fila"))
        return " · ".join(resumo)

    def _avisos(self: VistaDeTempo, traco: Traco, erro: str = "") -> tuple:
        return self.materializacoes.avisos(traco, self._fonte_do(traco), erro)

    def _refazer_legenda(self: VistaDeTempo) -> None:
        self._fluxo_da_legenda.limpar()
        self.chips = {}
        for traco in self.vista.tracos:
            r = traco.receita
            fonte = self._fonte_do(traco)
            chip = ChipDeTraco(r.nome, r.tinta, self._resumo(traco))
            estado = self.materializacoes.estado_de(traco)
            progresso = fonte.progresso_da_piramide if fonte is not None else None
            if progresso is None and estado is not None:
                progresso = estado.progresso
            chip.definir(
                visivel=r.visivel,
                selecionado=traco in self.selecao.tracos,
                progresso=progresso,
                avisos=self._avisos(traco),
                escala=estado_do_chip(*self._travado_e_comum(traco)),
            )
            chip.clicado.connect(lambda t=traco: self.tracoClicado.emit(t, Qt.KeyboardModifier.NoModifier))
            self._fluxo_da_legenda.addWidget(chip)
            self.chips[traco] = chip
        self._legenda.setVisible(bool(self.chips))
        self._legenda.updateGeometry()

    def texto_das_divisoes(self: VistaDeTempo) -> str:
        """A escala por divisão, como a de um osciloscópio: o tempo de uma divisão da grade (o eixo de baixo, no
        tempo do traço de referência) e a de cada faixa no Y, na unidade dela (cada uma uma vez): "50 ms/div ·
        100 V/div · 2 A/div". Vazio sem traços."""
        if not self.itens or not self.faixas:
            return ""
        faixas = [f for f in self.faixas.values() if isValid(f)]
        partes = []
        dt = divisao_do_eixo(faixas[-1].getAxis("bottom")) if faixas else None
        if dt:
            partes.append(f"{formatar_si(dt, 's', 3)}/div")
        for faixa in faixas:
            eixo = faixa.getAxis("left")
            dy = divisao_do_eixo(eixo)
            texto = f"{formatar_si(dy, eixo.labelUnits or '', 3)}/div" if dy else ""
            if texto and texto not in partes:
                partes.append(texto)
        return " · ".join(partes)

    def _pedir_divisoes(self: VistaDeTempo, *_) -> None:
        if isValid(self):
            self._espera_das_divisoes.start()

    def _atualizar_divisoes(self: VistaDeTempo) -> None:
        if not isValid(self):
            return
        texto = self.texto_das_divisoes()
        if texto != self.escala_por_divisao:
            self.escala_por_divisao = texto
            self.divisoesMudaram.emit(texto)
