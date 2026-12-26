"""A montagem e a barra da vista de espectro: as opções, os harmônicos, o rótulo do Y, a legenda, o progresso e a informação do cálculo.

Um mixin da ``VistaDeEspectro`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import math
from typing import TYPE_CHECKING, cast

import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QGraphicsItem, QVBoxLayout, QWidget
from shiboken6 import isValid

from .... import idioma
from ....componentes.barra_da_vista import BarraDaVista
from ....componentes.basicos import Botao, CampoComUnidade, Segmentado, Suspenso
from ....componentes.chip import ChipDeTraco
from ....componentes.fluxo import LayoutDeFluxo
from ....componentes.linha_de_informacao import LinhaDeInformacao
from ....componentes.numeros import decimal, formatar_si, separador_decimal
from ....componentes.toast import Toast
from ....dados import espectros as esp
from ....dados.bancada import limite_das_imagens_hz
from ....dados.qualidade import intervalo_do_multitaper, intervalo_do_welch
from ....graficos.cursores import CursoresDaVista
from ....graficos.escalas import CaixaComEscalas, EscalasDaCaixa
from ....graficos.faixa import EixoDoTema, GradeDoTema
from ....graficos.ferramentas import FerramentasDosGraficos
from ....graficos.grafico import Grafico
from ....graficos.ima_da_vista import ImaDaVista
from ....graficos.saltos import saltar
from ....modelo.comandos import MudarOpcoesDaVista
from ....modelo.objetos import Traco
from ....tema.aplicar import aparencia
from ....tema.icones import IconeDoTema
from ....tema.tokens import cor_da_receita
from ....utilidades_do_qt import so_na_tela
from ..acoes_da_escala import acoes_da_escala, estado_do_chip
from ..anotacoes import AnotacoesDaVista
from ..barra_de_anotacao import BarraDeAnotacao
from ..pontos_do_espectro import PontosDoEspectro
from .comuns import ESCALAS, METODOS, TRECHOS

if TYPE_CHECKING:
    from ..vista_espectro import VistaDeEspectro


class BarraDaVistaDeEspectro:
    # ------------------------------------------------------------------ montar

    def _montar(self: VistaDeEspectro) -> None:
        # A barra única das vistas (componentes/barra_da_vista.py): as escolhas à esquerda (quebram para a segunda
        # linha quando não cabem), as ferramentas fixas à direita e as opções menos usadas no "Exibir".
        barra = self.barra = BarraDaVista()
        self.metodo = Suspenso(
            ["FFT", "Welch", "Multitaper", "Zoom"],
            [
                self.tr(
                    "Um segmento só, sincronizado aos ciclos da fundamental (sem ela, o trecho inteiro com a janela Hann)"
                ),
                self.tr("A média de segmentos: o ruído e os supraharmônicos"),
                self.tr("A média de várias janelas do mesmo segmento: o ruído num trecho curto"),
                self.tr("A faixa à vista numa grade fina: a frequência e o nível de um tom"),
            ],
        )
        self.metodo.setObjectName("metodo_do_espectro")
        self.metodo.setAccessibleName(self.tr("Método"))
        self.metodo.setToolTip(self.tr("O método do espectro (o guia diz quando usar cada um)"))
        self.metodo.escolhaMudou.connect(lambda i: self._escolher_o_metodo(METODOS[i]))
        self.faixa_do_zoom = Botao("", "fantasma", "refazer")
        self.faixa_do_zoom.setObjectName("faixa_do_zoom")
        self.faixa_do_zoom.setToolTip(self.tr("A faixa do zoom. Clique para usar a que está à vista"))
        self.faixa_do_zoom.clicked.connect(lambda: self._escolher_o_metodo("zoom"))
        self.resolucao = CampoComUnidade("Hz", 200.0, minimo=1e-3, digitos=4)
        self.resolucao.setObjectName("resolucao_welch")
        self.resolucao.setToolTip(self.tr("A resolução do Welch e do multitaper (a largura de cada bin)"))
        self.resolucao.setMaximumWidth(90)
        self.resolucao.valorMudou.connect(lambda v: self._mudar(resolucao_hz=v))
        self.escala = Segmentado(["dB", "RMS", "dBc"])
        self.escala.setToolTip(
            self.tr(
                "dB: a amplitude de pico (dBV na tensão, como no adc_tool). RMS: o valor RMS "
                "de cada tom. dBc: relativa à fundamental"
            )
        )
        self.escala.escolhaMudou.connect(lambda i: self._mudar(escala=ESCALAS[i]))
        self.trecho = Segmentado([self.tr("Janela"), self.tr("Cursores"), self.tr("Captura")])
        self.trecho.setToolTip(
            self.tr(
                "O trecho de cada traço: a janela visível da vista de tempo, a região dos "
                "cursores dela (sem eles, a janela visível) ou a captura inteira"
            )
        )
        self.trecho.escolhaMudou.connect(lambda i: self._mudar(trecho=TRECHOS[i]))
        for w in (self.metodo, self.resolucao, self.faixa_do_zoom, self.escala, self.trecho):
            barra.adicionar_escolha(w)
        # O "Exibir": o que o gráfico mostra além das curvas (continua também no inspetor).
        self.log = barra.opcao_exibir(
            self.tr("Frequência log"), "frequencia_log", self.tr("O eixo da frequência em escala logarítmica")
        )
        self.log.triggered.connect(lambda marcado: self._mudar(frequencia_log=bool(marcado)))
        self.harmonicos = barra.opcao_exibir(
            self.tr("Harmônicos"), "harmonicos", self.tr("Marca os harmônicos de f₁ (com a FFT sincronizada)")
        )
        self.harmonicos.triggered.connect(self._ligar_os_harmonicos)
        self.diferenca = barra.opcao_exibir(
            self.tr("Diferença"),
            "diferenca",
            self.tr(
                "Os outros traços menos o primeiro, em dB, bin a bin: ponha na vista de tempo o mesmo canal de "
                "duas capturas (antes e depois de ligar uma carga, dois dias) e veja o que mudou"
            ),
        )
        self.diferenca.triggered.connect(lambda marcado: self._mudar(diferenca=bool(marcado)))
        self.cenelec = barra.opcao_exibir(
            self.tr("Faixas CENELEC"),
            "faixas_cenelec",
            self.tr(
                "Marca as faixas A (3 a 95 kHz), B (95 a 125 kHz), C (125 a 140 kHz) e D (140 a 148,5 kHz) da "
                "comunicação pela rede elétrica (EN 50065-1)"
            ),
        )
        self.cenelec.triggered.connect(lambda marcado: self._mudar(faixas_cenelec=bool(marcado)))
        self.faixa_da_sonda = barra.opcao_exibir(
            self.tr("Faixa da sonda"),
            "faixa_da_sonda",
            self.tr(
                "Sombreia a faixa válida do perfil de cada traço corrigido pela sonda (desligue para ver as "
                "bordas dela sem o sombreado)"
            ),
            ligada_por_padrao=True,
        )
        self.faixa_da_sonda.triggered.connect(lambda marcado: self._mudar(faixa_da_sonda=bool(marcado)))
        self.acao_ajustar = QAction(self.tr("Ajustar tudo"), self)
        self.acao_ajustar.setShortcut(QKeySequence("F"))
        self.acao_ajustar.setToolTip(self.tr("Ajustar tudo (F)"))
        self.acao_ajustar.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.acao_ajustar.triggered.connect(  # MOV-06
            lambda: saltar([self.escalas.caixa], lambda: self.escalas.ajustar(0.02))
        )
        self.addAction(self.acao_ajustar)
        IconeDoTema(self.acao_ajustar, "expandir")
        # Os botões das ajudas de leitura: desligados ao abrir (cada um custa algo a cada resultado ou movimento).
        self.acao_picos = QAction(self.tr("Picos"), self)
        self.acao_picos.setToolTip(
            self.tr("Marcar os picos de cada traço (acima do piso + 20 dB, com 10 dB de proeminência)")
        )
        self.acao_valores = QAction(self.tr("Valores"), self)
        self.acao_valores.setShortcut(QKeySequence("V"))
        self.acao_valores.setToolTip(self.tr("Mostrar a frequência e o nível sob o mouse (V)"))
        self.acao_cursores = QAction(self.tr("Cursores"), self)
        self.acao_cursores.setShortcut(QKeySequence("C"))
        self.acao_cursores.setToolTip(self.tr("Os cursores C1 e C2, com a distância entre eles (C)"))
        for acao, icone in (
            (self.acao_picos, "marcador"),
            (self.acao_valores, "mira"),
            (self.acao_cursores, "cursores"),
        ):
            acao.setCheckable(True)
            acao.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            IconeDoTema(acao, icone, papel_ligado="acento")
            self.addAction(acao)
        self.acao_destravar, self.acao_igualar = acoes_da_escala(
            self, self.destravar_selecionados, self.igualar_escalas
        )
        self.acao_picos.toggled.connect(lambda _: self._pedir())
        self.acao_anotar = QAction(self.tr("Anotar"), self)
        self.acao_anotar.setObjectName("acao_anotar")
        self.acao_anotar.setCheckable(True)
        self.acao_anotar.setShortcut(QKeySequence("A"))
        self.acao_anotar.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.acao_anotar.setToolTip(self.tr("Anotar no gráfico: as formas, os textos e a caneta (A)"))
        self.acao_anotar.toggled.connect(self.mostrar_anotacao)
        self.addAction(self.acao_anotar)
        IconeDoTema(self.acao_anotar, "caneta", papel_ligado="acento")
        esc = QAction(self)
        esc.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        esc.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.triggered.connect(self._esc)
        self.addAction(esc)
        self.acao_valores.toggled.connect(self._ligar_valores)
        self.acao_cursores.toggled.connect(self._ligar_cursores)

        self._legenda = QWidget()
        self._fluxo = LayoutDeFluxo(self._legenda)
        self._fluxo.setContentsMargins(10, 4, 10, 2)
        self.info = LinhaDeInformacao("info_espectro")  # VIS-06: uma linha, o resto na dica
        self.info.setContentsMargins(10, 0, 10, 4)

        self.eixo_x, self.eixo_y = EixoDoTema("bottom"), EixoDoTema("left")
        caixa = CaixaComEscalas()
        self.grafico = Grafico(viewBox=caixa, axisItems={"bottom": self.eixo_x, "left": self.eixo_y})
        self.escalas = EscalasDaCaixa(caixa, self.eixo_y, parent=self)
        self.escalas.referenciaMudou.connect(self._rotular_y)
        self.escalas.cadeadoMudou.connect(self._escalas_mudaram)
        self.escalas.mudou.connect(self._escala_mudou)
        self._rotulo_desenhado: tuple | None = None
        self._estados_da_escala: dict[Traco, tuple[bool, bool]] = {}  # (travado, na comum) mostrado de cada traço
        self.grafico.setObjectName("grafico_espectro")
        self.grafico.setMenuEnabled(False)
        self.grafico.hideButtons()
        # Como na vista de tempo: a grade do tema (o showGrid fazia cada eixo redesenhar as linhas pela vista inteira a
        # cada quadro, metade do custo do pan), o eixo Y em cache (o pan da frequência não muda o Y) e os eixos
        # escondidos sem o prefixo SI automático (que refaz o HTML do rótulo a cada mudança).
        self.grade = GradeDoTema(self.eixo_x, self.eixo_y)
        self.grafico.getViewBox().addItem(self.grade, ignoreBounds=True)
        self.eixo_y.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        for lado in ("top", "right"):
            self.grafico.getPlotItem().getAxis(lado).enableAutoSIPrefix(False)
        self.grafico.setLabel("bottom", self.tr("frequência"), units="Hz")
        self.cursores = CursoresDaVista(para_eixo=self._x, do_eixo=self._f, parent=self)
        self.cursores.por_nas([self.grafico.getViewBox()])
        self.cursores.mudou.connect(self.emitir_regiao)
        caixa = cast(CaixaComEscalas, self.grafico.getViewBox())
        self.anotacoes = AnotacoesDaVista(
            self.vista,
            self.projeto,
            lambda _numero: caixa,
            frequencia=True,
            para_eixo=self._x,
            do_eixo=self._f,
            log=lambda: self.opcoes.frequencia_log,
            separador=separador_decimal,
            parent=self,
        )
        self.ima = ImaDaVista("espectro", PontosDoEspectro(self), self.anotacoes.camada_da_caixa, parent=self)
        self.ima.vigiar(self, self.grafico)
        self.anotacoes.ima = self.cursores.ima = self.ima
        self.barra_de_anotacao = BarraDeAnotacao(self.anotacoes, self)
        self.barra_de_anotacao.hide()
        caixa.menuPedido.connect(
            lambda x, y, posicao: self.anotacoes.menu(caixa, 0, self._f(x), y, self.cursores.regiao(), posicao)
        )
        self.valor_no_mouse = pg.TextItem(anchor=(0, 1))
        self.valor_no_mouse.setZValue(50)
        self.ponto_no_mouse = pg.ScatterPlotItem(size=7, pen=pg.mkPen(None))
        self.ponto_no_mouse.setZValue(49)
        for item in (self.valor_no_mouse, self.ponto_no_mouse):
            item.hide()
            so_na_tela(item)  # a figura da vista não os desenha
            self.grafico.addItem(item, ignoreBounds=True)
        self.grafico.scene().sigMouseMoved.connect(self._mouse_movido)
        self.ferramentas = FerramentasDosGraficos(
            self,
            graficos=lambda: [self.grafico.getPlotItem()],
            andar=self._andar_escolhido,
            ao_proximo=self.cursores.ao_proximo,
            criar=("voltar", "caixa"),
        )
        self.botoes_de_leitura = {}
        for acao, nome, menu in (
            (self.ferramentas.acao_voltar, "voltar", None),
            (self.acao_ajustar, "ajustar", None),
            (self.ferramentas.acao_caixa, "caixa", None),
            (self.ferramentas.acao_grade, "grade", self.ferramentas.menu_da_grade),
            (self.acao_picos, "picos", None),
            (self.acao_valores, "valores", None),
            (self.acao_cursores, "cursores", None),
            (self.acao_anotar, "anotar", None),
        ):
            if acao is not None:
                self.botoes_de_leitura[nome] = barra.adicionar_ferramenta(acao, nome, menu=menu)
        for acao, nome in ((self.acao_destravar, "destravar"), (self.acao_igualar, "igualar")):
            self.botoes_de_leitura[nome] = barra.adicionar_ferramenta(acao, nome, com_texto=False)
        barra.adicionar_ajuda("espectro")

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(barra)
        coluna.addWidget(self.barra_de_anotacao)
        coluna.addWidget(self._legenda)
        coluna.addWidget(self.grafico, 1)
        coluna.addWidget(self.info)

    # ------------------------------------------------------------------ as opções

    @property
    def opcoes(self: VistaDeEspectro) -> esp.OpcoesDoEspectro:
        return self.vista.opcoes

    def _mudar(self: VistaDeEspectro, **mudancas) -> bool:
        try:
            nova = self.opcoes.com(**mudancas)
        except esp.OpcoesInvalidas as e:
            self.info.setText(str(e))
            self._mostrar_opcoes()
            return False
        if nova == self.opcoes:
            return False
        self.projeto.pilha.push(MudarOpcoesDaVista(self.vista, nova, juntar="resolucao_hz" in mudancas))
        return True

    def _escolher_o_metodo(self: VistaDeEspectro, metodo: str) -> None:
        """O método da barra; o zoom leva junto a faixa de frequência que está à vista."""
        if metodo != "zoom":
            self._mudar(metodo=metodo)
            return
        self._mudar(metodo="zoom", zoom_hz=self.faixa_a_vista())

    def faixa_a_vista(self: VistaDeEspectro) -> tuple[float, float]:
        """A faixa de frequência na tela, entre 0 e a Nyquist."""
        (x0, x1), _ = self.grafico.getViewBox().viewRange()
        taxas = [r.espectro.taxa_hz for r in self.resultados if r.espectro is not None]
        return round(max(self._f(x0), 0.0), 3), round(min(self._f(x1), max(taxas, default=math.inf) / 2), 3)

    def _ligar_os_harmonicos(self: VistaDeEspectro, marcado: bool) -> None:
        if self._mudar(harmonicos=bool(marcado)) and marcado:
            self._ir_aos_harmonicos()

    def _ir_aos_harmonicos(self: VistaDeEspectro) -> None:
        """Ligados com a faixa larga (0 a 100 kHz), os harmônicos (até o 50º: 3 kHz numa rede de 60 Hz) ficariam
        espremidos no canto do eixo: a vista vai até eles (o Voltar desfaz). Sem f₁ (o Welch, um trecho sem a
        fundamental), um aviso diz por que nada aparece."""
        espectros = [r.espectro for r in self.resultados if r.espectro is not None]
        f0 = next((e.f0_hz for e in espectros if e.f0_hz), None)
        if not f0:
            Toast.mostrar(
                self.window(),
                self.tr(
                    "Os harmônicos são os da fundamental (f₁), que a FFT sincronizada "
                    "acha: sem ela neste trecho (no Welch, por exemplo), não há o que "
                    "marcar"
                ),
                "aviso",
            )
            return
        fim = min(50.5 * f0, max(float(e.freqs_hz[-1]) for e in espectros))
        caixa = self.grafico.getViewBox()
        (x0, x1), _ = caixa.viewRange()
        if self._f(x1) > 3 * fim or self._f(x0) > fim:
            caixa.setXRange(self._x(f0 / 2) if self.opcoes.frequencia_log else 0.0, self._x(fim), padding=0)

    def _mostrar_opcoes(self: VistaDeEspectro) -> None:
        o = self.opcoes
        for seg, valor, valores in (
            (self.metodo, o.metodo, METODOS),
            (self.escala, o.escala, ESCALAS),
            (self.trecho, o.trecho, TRECHOS),
        ):
            seg.blockSignals(True)
            seg.escolher(valores.index(valor))
            seg.blockSignals(False)
        self.escala.habilitar(1, o.modo == "tom", self.tr("O valor RMS por bin só existe no modo tom"))
        self.resolucao.definir_valor(o.resolucao_hz)
        self.resolucao.setVisible(o.metodo in ("welch", "multitaper"))
        self.faixa_do_zoom.setVisible(o.metodo == "zoom")
        if o.zoom_hz is not None:
            self.faixa_do_zoom.setText(" – ".join(formatar_si(f, "Hz", 5) for f in o.zoom_hz))
        self.log.setChecked(o.frequencia_log)
        self.harmonicos.setChecked(o.harmonicos)
        self.diferenca.setChecked(o.diferenca)
        self.diferenca.setEnabled(o.escala != "rms")
        self.cenelec.setChecked(o.faixas_cenelec)
        self.faixa_da_sonda.setChecked(o.faixa_da_sonda)
        if self._log_desenhado is not None:
            self._desenhar_faixas()

    def _rotulo_y(self: VistaDeEspectro) -> str:
        r = self._resultado_da_referencia()
        unidade = r.unidade if r is not None else "V"
        escala = self.opcoes.escala
        if escala == "rms":
            return self.tr("valor RMS ({})").format(unidade)
        if self._em_diferenca():
            primeiro = next((x for x in self.resultados if x.desenho is not None), None)
            return self.tr("diferença para {} (dB)").format(primeiro.traco.receita.nome if primeiro else "")
        if escala == "dbc":
            return "dBc"
        return r.espectro.rotulo(unidade) if r is not None and r.espectro is not None else ""

    def _em_diferenca(self: VistaDeEspectro) -> bool:
        o = self.opcoes_calculadas or self.opcoes
        return o.diferenca and o.escala != "rms" and sum(r.desenho is not None for r in self.resultados) > 1

    def _rotular_y(self: VistaDeEspectro) -> None:
        """O rótulo do eixo Y: o do traço de referência; com unidades ou escalas diferentes entre os traços, na cor
        dele."""
        if not isValid(self):
            return
        r = self._resultado_da_referencia()
        com_espectro = [x for x in self.resultados if x.espectro is not None]
        mistura = (len({x.unidade for x in com_espectro}) > 1 and self.opcoes.escala != "dbc") or any(
            not self.escalas.escala(x.traco).comum for x in com_espectro
        )
        cor = cor_da_receita(r.traco.receita, aparencia().tema) if r is not None and mistura else None
        rotulo = (self._rotulo_y(), cor)
        if rotulo != self._rotulo_desenhado:
            self._rotulo_desenhado = rotulo
            self.eixo_y.definir_rotulo(rotulo[0], "", cor)

    def _refazer_legenda(self: VistaDeEspectro) -> None:
        self._fluxo.limpar()
        self.chips = {}
        for r in self.resultados:
            receita = r.traco.receita
            resumo = receita.cadeia.resumo()
            if r.erro:
                resumo = (resumo + " · " if resumo else "") + self.tr("erro")
            chip = ChipDeTraco(receita.nome, receita.tinta, resumo)
            try:
                fonte = self.projeto.fonte(receita.fonte)
            except KeyError:
                fonte = None
            if fonte is not None and fonte not in self._fontes_ouvidas:
                self._fontes_ouvidas.add(fonte)  # a integridade conferida muda o aviso do chip
                fonte.estadoMudou.connect(self._estado_da_fonte)
            chip.definir(
                selecionado=r.traco in self.selecao.tracos,
                avisos=self.materializacoes.avisos(r.traco, fonte, r.erro),
                escala=estado_do_chip(*self._travado_e_comum(r.traco)),
            )
            chip.clicado.connect(lambda t=r.traco: self.tracoClicado.emit(t, Qt.KeyboardModifier.NoModifier))
            self._fluxo.addWidget(chip)
            self.chips[r.traco] = chip
        self._mostrar_progresso()

    def _estado_da_fonte(self: VistaDeEspectro, fonte) -> None:
        if not isValid(self):
            return
        for r in self.resultados:
            chip = self.chips.get(r.traco)
            if chip is not None and r.traco.receita.fonte == fonte.id:
                chip.definir(avisos=self.materializacoes.avisos(r.traco, fonte, r.erro))

    def _mostrar_progresso(self: VistaDeEspectro) -> None:
        for r in self.resultados:
            chip = self.chips.get(r.traco)
            if chip is None or not r.aguardando:
                continue
            estado = self.materializacoes.estado_de(r.traco)
            chip.definir(progresso=estado.progresso if estado is not None else None)

    def _sobre_o_metodo(self: VistaDeEspectro, e: api.Espectro) -> list[str]:
        """O começo da linha de informação do multitaper e do zoom."""
        if e.parametros.metodo == "zoom":
            return [
                self.tr("Zoom · {} · o trecho separa tons a {} um do outro · pontos a cada {}").format(
                    idioma.t(e.rotulo_janela),
                    formatar_si(2 * e.enbw_bins * e.taxa_hz / e.n_amostras, "Hz", 3),
                    formatar_si(e.resolucao_hz, "Hz", 3),
                )
            ]
        baixo, alto = intervalo_do_multitaper(e)
        return [
            self.tr("Multitaper · {} janelas · {} · patamar de ±{} · {} segmento(s) · IC 95 %: {} / +{} dB").format(
                api.quantos_tapers(e.parametros.nw),
                formatar_si(e.resolucao_hz, "Hz", 3),
                formatar_si(e.parametros.nw * e.resolucao_hz, "Hz", 3),
                e.n_segmentos,
                decimal(f"{baixo:.2f}"),
                decimal(f"{alto:.2f}"),
            )
        ]

    def _mostrar_info(self: VistaDeEspectro) -> None:
        partes = [self._nota] if getattr(self, "_nota", "") else []
        prontos = [r for r in self.resultados if r.espectro is not None]
        e = prontos[0].espectro if prontos else None
        if e is not None:
            if e.parametros.metodo in ("multitaper", "zoom"):
                partes += self._sobre_o_metodo(e)
            elif e.parametros.metodo == "welch":
                baixo, alto = intervalo_do_welch(e)
                partes.append(
                    self.tr("Welch · {} · {} · {} segmentos · IC 95 % de cada bin: {} / +{} dB").format(
                        idioma.t(e.rotulo_janela),
                        formatar_si(e.resolucao_hz, "Hz", 3),
                        e.n_segmentos,
                        decimal(f"{baixo:.2f}"),
                        decimal(f"{alto:.2f}"),
                    )
                )
            else:
                ciclos = self.tr(" · f₁ = {} · {} ciclo") if e.n_ciclos == 1 else self.tr(" · f₁ = {} · {} ciclos")
                sinc = ciclos.format(formatar_si(e.f0_hz, "Hz", 6), e.n_ciclos) if e.f0_hz else ""
                partes.append(
                    self.tr("FFT · {} · {}{}").format(
                        idioma.t(e.rotulo_janela), formatar_si(e.resolucao_hz, "Hz", 3), sinc
                    )
                )
            partes.append(self.tr("{} de trecho").format(formatar_si(e.n_amostras / e.taxa_hz, "s", 4)))
            partes += [a.texto for a in e.avisos if "sincronizar" in a.texto]
            limite = limite_das_imagens_hz(e.taxa_hz)
            suspeitos = {
                round(p.frequencia_hz)
                for r in prontos
                if r.marcas is not None
                for p in r.marcas.picos
                if p.frequencia_hz >= limite
            }
            if suspeitos:
                partes.append(
                    self.tr(
                        "⚠ {} pico(s) acima de {} podem ser imagens: uma entrada em fs − f chega menos "
                        "de 20 dB abaixo, pelo filtro do ADC (o assistente de aliasing separa)"
                    ).format(len(suspeitos), formatar_si(limite, "Hz", 3))
                )
        if any(r.aguardando for r in self.resultados):
            partes.append(self.tr("aguardando a transformação da captura inteira"))
        partes += [f"{r.traco.nome}: {r.erro}" for r in self.resultados if r.erro]
        self.info.setText(" · ".join(partes))
