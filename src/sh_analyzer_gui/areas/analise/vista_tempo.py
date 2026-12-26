"""A vista de tempo (docs/gui-plan.md, 9.2 e 9.5; o mockup A1): os traços de uma ``Vista`` em faixas, com o tempo
ligado entre elas.

* **As faixas:** uma por valor de ``receita.faixa`` (o plotar põe os canais da mesma unidade na mesma faixa). O eixo
  Y de cada uma ajusta ao traço inteiro e fica parado no zoom do tempo (como num osciloscópio); Ctrl + roda o muda.
  **Sobrepor** (AN-03; as opções da vista, ``OpcoesDoTempo``, um passo de desfazer) põe todos os traços numa faixa
  só (:meth:`VistaDeTempo.faixa_de`); a faixa de cada um fica guardada e volta quando ela deixa de sobrepor. Os da
  mesma unidade dividem o Y; o cadeado dá a um traço a escala dele.
* **A escala de cada traço** (``graficos/escalas.py``): os traços de uma faixa dividem o Y, e todos dividem o tempo;
  o cadeado da barra destrava o selecionado (o zoom e o pan do Y **e do tempo** passam a ser só dele) e "Mesma
  escala" o devolve à escala comum. O eixo Y mostra os números e a unidade do traço selecionado na faixa (sem
  seleção, do primeiro travado); o eixo do tempo, o tempo do último selecionado, se ele tem o seu. Com unidades,
  escalas ou tempos diferentes, o rótulo fica na cor do traço que o eixo mostra.
* **O tempo próprio de um traço** vale em tudo o que se mede nele: as medidas da região (os cursores, a janela) e o
  trecho do espectro são o trecho dele que aparece ali na tela (:meth:`VistaDeTempo.regiao_do_traco`), e a prévia
  de um traço transformado é a da janela dele.
* **Os traços** são ``TracoLOD`` sobre a pirâmide de cada canal: chegam quando a pirâmide fica pronta. A cor, o
  ganho, o offset, o deslocamento no tempo e a visibilidade mudam no lugar; só a mudança de faixa refaz as faixas.
* **Um traço com transformações** (a cadeia da receita) é desenhado da sua materialização
  (``servicos/materializar.py``). Enquanto ela roda, o traço mostra a prévia da janela visível (até 1 M amostras:
  calculada em ~0,1 s a cada parada do zoom ou do pan) ou o começo já materializado, que se preenche da esquerda para
  a direita; o chip mostra o progresso. Nunca o canal cru no lugar do transformado.
* **A legenda** são os chips dos traços (clicar seleciona; o selecionado fica à frente das outras linhas).
* **O histórico do zoom:** cada parada do zoom ou do pan (400 ms sem mexer) entra no histórico; Backspace volta.
  ``F`` (ou o botão) ajusta a captura inteira; o duplo clique não mexe no zoom. **O zoom em caixa** (``Z``, ou o botão): o próximo arrasto
  desenha a caixa numa faixa, e ela passa a mostrar o tempo e o Y da caixa (o tempo, em todas); Esc desarma.
* **O minimapa** mostra a captura inteira do primeiro traço e a janela visível; arrastar a janela anda no tempo.
* **O botão do meio:** arrastar move a vista nas duas direções, sem mudar as escalas, em cima de um traço ou não
  (os traços não mudam). Um clique rápido põe o 0 do eixo Y no meio da faixa e tira o deslocamento em Y do traço
  clicado (ou dos selecionados nela).
* **As anotações** (F5.8; ``anotacoes.py``): o clique direito numa faixa põe ali um texto, uma seta, uma região ou
  uma cota de Δt (a região e a cota entre os cursores, se ligados), e muda ou tira a que está perto; elas ficam na
  faixa em que foram postas e vão para a figura com a vista.
* **Os cursores** (``C``): duas linhas verticais, as mesmas em todas as faixas; arrastar uma a move, e as setas
  movem a última mexida amostra a amostra (Shift: 10 amostras). A região a medir (``regiaoMudou``) é a dos cursores
  ou, sem eles, a janela visível; ela sai 250 ms depois da última mudança.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from ...componentes.basicos import Botao
from ...componentes.chip import ChipDeTraco
from ...componentes.fluxo import LayoutDeFluxo
from ...componentes.numeros import separador_decimal
from ...componentes.painel import EstadoVazio
from ...graficos.cursores import CursoresDaVista
from ...graficos.escalas import Afim
from ...graficos.grafico import ConjuntoDeGraficos
from ...graficos.ima_da_vista import ImaDaVista
from ...graficos.minimapa import Minimapa
from ...graficos.mira import Mira
from ...graficos.traco_lod import TracoLOD
from ...graficos.trechos_ruins import SombrasDosRuins
from ...modelo.objetos import FonteDoProjeto, Projeto, Traco, Vista
from ...modelo.selecao import Selecao
from ...servicos.materializar import Previa, ServicoDeMaterializacao
from ...servicos.tarefas import GerenciadorDeTarefas
from ...tema.aplicar import aparencia
from .anotacoes import AnotacoesDaVista
from .aparencia_do_traco import BarraDoTraco
from .barra_de_anotacao import BarraDeAnotacao
from .edicao_dos_dados import EdicaoDosDados
from .partes_do_tempo.barra import BarraDaVistaDeTempo
from .partes_do_tempo.comuns import (  # noqa: F401 (reexportados)
    ESPERA_DA_MEDIDA_MS,
    ESPERA_DA_PREVIA_MS,
    ESPERA_DAS_DIVISOES_MS,
    FOLGA_DA_PREVIA,
    INTERVALO_DO_MINIMAPA_MS,
    MAXIMO_DO_HISTORICO,
    PARADA_DO_HISTORICO_MS,
)
from .partes_do_tempo.desenho import DesenhoDaVistaDeTempo, FaixaDoTempo
from .partes_do_tempo.interacao import InteracaoDaVistaDeTempo
from .partes_do_tempo.pedidos import PedidosDaVistaDeTempo
from .pontos_do_tempo import PontosDoTempo
from .vista_base import VistaBase


class VistaDeTempo(
    BarraDaVistaDeTempo, InteracaoDaVistaDeTempo, PedidosDaVistaDeTempo, DesenhoDaVistaDeTempo, VistaBase, QWidget
):
    """O conteúdo de uma aba de vista de tempo. ``tracoClicado(traco | None, modificadores)``: um clique no
    gráfico (perto de um traço, ou no vazio) ou num chip."""

    tracoClicado = Signal(object, object)
    regiaoMudou = Signal(float, float, bool)  # início, fim (s), se é a dos cursores
    semRegiao = Signal()  # nenhum traço desenhado: nada a medir
    tempoMudou = Signal(float, float)  # a janela de tempo (s), a cada passo do zoom e do pan (a grade)
    abrirCapturaPedida = Signal()  # o botão do estado vazio
    miraMudou = Signal(float)  # o instante sob o mouse (s; NaN: o mouse saiu): a mira ligada
    divisoesMudaram = Signal(str)  # a escala por divisão ("50 ms/div · 100 V/div"): a das Medidas

    def __init__(
        self,
        vista: Vista,
        projeto: Projeto,
        selecao: Selecao,
        parent: QWidget | None = None,
        materializacoes: ServicoDeMaterializacao | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("vista_tempo")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.vista, self.projeto, self.selecao = vista, projeto, selecao
        self.faixas: dict[int, FaixaDoTempo] = {}
        self.itens: dict[Traco, TracoLOD] = {}
        self.chips: dict[Traco, ChipDeTraco] = {}
        self.historico: list[tuple[float, float]] = []
        self._navegando = False
        self._fontes_esperadas: set[FonteDoProjeto] = set()
        self._fontes_ouvidas: set[FonteDoProjeto] = set()
        self._cursores = CursoresDaVista(parent=self)  # os de todas as vistas (graficos/cursores.py)
        self._cursores.mudou.connect(self._cursores_mudaram)
        if materializacoes is None:  # sem a janela (os testes): um serviço só desta vista
            materializacoes = ServicoDeMaterializacao(GerenciadorDeTarefas(parent=self), parent=self)
        self.materializacoes = materializacoes
        self._previas: dict[Traco, Previa] = {}
        self._ajustar_y_de: set[Traco] = set()  # traços cuja faixa ajusta o Y quando os dados novos chegarem
        self._conferir_y_de: set[Traco] = set()  # e os que só conferem se ainda aparecem (graficos.escalas.manter)
        self._estados_da_escala: dict[Traco, tuple[bool, bool]] = {}  # (travado, na comum) mostrado de cada traço
        self._tempos_proprios: dict[Traco, Afim] = {}  # o tempo de cada traço, da última vez
        self._modelo_do_minimapa: TracoLOD | None = None
        self._acompanhados: set[Traco] = set()
        materializacoes.mudou.connect(self._materializacao_mudou)
        acompanhados, servico = self._acompanhados, materializacoes
        self.destroyed.connect(lambda *_: [servico.largar(t) for t in list(acompanhados)])

        self._criar_barra()
        self._legenda = QWidget()
        self._legenda.setObjectName("legenda")
        self._legenda.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        politica = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        politica.setHeightForWidth(True)
        self._legenda.setSizePolicy(politica)
        self._fluxo_da_legenda = LayoutDeFluxo(self._legenda)
        self._fluxo_da_legenda.setContentsMargins(10, 6, 10, 4)
        self.grafico = ConjuntoDeGraficos()
        self.grafico.setObjectName("grafico")
        self.grafico.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # com o Tab, o foco para na vista, e uma vez só
        self.grafico.ci.setSpacing(0)
        self.grafico.ci.setContentsMargins(0, 4, 8, 0)
        self.minimapa = Minimapa()
        self.minimapa.janelaPedida.connect(self._janela_do_minimapa)
        # A mira ligada (docs/gui-melhorias.md, 10.1): o instante do mouse nas outras faixas e nas vistas ligadas.
        self.mira = Mira(self)
        self.grafico.scene().sigMouseMoved.connect(self._mira_movida)
        self.grafico.viewport().installEventFilter(self)
        # O estado vazio com a ação que resolve (docs/gui-melhorias.md, 10.1): abrir uma captura.
        abrir = Botao(self.tr("Abrir uma captura…"), "secundario", "pasta")
        abrir.setObjectName("abrir_captura_da_vista")
        abrir.clicked.connect(self.abrirCapturaPedida)
        self.vazio = EstadoVazio(
            self.tr("Nenhum traço nesta vista"),
            self.tr(
                "Dê um duplo clique num canal do painel do projeto, ou abra uma captura (Ctrl+O; "
                "também dá para arrastar o arquivo para a janela)."
            ),
            icone_nome="onda",
            botao=abrir,
            largura_do_texto=360,
        )
        self.vazio.setObjectName("vazio_vista")

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self._barra)
        coluna.addWidget(self._legenda)
        coluna.addWidget(self.grafico, 1)
        coluna.addWidget(self.vazio, 1)
        coluna.addWidget(self.minimapa)

        self._arrasto: tuple | None = None  # Alt + arrastar: o traço, o deslocamento no começo e a marca do gesto
        self._janela_pedida: tuple[float, float] | None = None  # a do projeto, antes de haver o que desenhar
        self._ys_pedidos: dict[int, tuple[float, float]] = {}  # o Y de cada faixa no projeto (vale no ajuste)
        self._parada = QTimer(self)
        self._parada.setSingleShot(True)
        self._parada.setInterval(PARADA_DO_HISTORICO_MS)
        self._parada.timeout.connect(self._registrar_no_historico)
        self._minimapa_atrasado = QTimer(self)
        self._minimapa_atrasado.setSingleShot(True)
        self._minimapa_atrasado.setInterval(INTERVALO_DO_MINIMAPA_MS)
        self._minimapa_atrasado.timeout.connect(self._acompanhar_no_minimapa)
        self._espera_da_medida = QTimer(self)
        self._espera_da_medida.setSingleShot(True)
        self._espera_da_medida.setInterval(ESPERA_DA_MEDIDA_MS)
        self._espera_da_medida.timeout.connect(self.emitir_regiao)
        self.escala_por_divisao = ""
        self._espera_das_divisoes = QTimer(self)
        self._espera_das_divisoes.setSingleShot(True)
        self._espera_das_divisoes.setInterval(ESPERA_DAS_DIVISOES_MS)
        self._espera_das_divisoes.timeout.connect(self._atualizar_divisoes)
        self._espera_da_previa = QTimer(self)
        self._espera_da_previa.setSingleShot(True)
        self._espera_da_previa.setInterval(ESPERA_DA_PREVIA_MS)
        self._espera_da_previa.timeout.connect(self._pedir_previas)

        self.anotacoes = AnotacoesDaVista(
            vista,
            projeto,
            self._caixa_da_faixa,
            separador=separador_decimal,
            caixas=self._caixas_das_anotacoes,
            unidade_da_faixa=self._unidade_da_faixa,
            parent=self,
        )
        self.pontos_do_ima = PontosDoTempo(self)
        self.ima = ImaDaVista("tempo", self.pontos_do_ima, self.anotacoes.camada_da_caixa, parent=self)
        self.ima.vigiar(self, self.grafico)
        self.anotacoes.ima = self._cursores.ima = self.ima
        self._cursores.sobre_o_par = self._ciclos_entre
        self.pontos_do_ima.prontos.connect(self._cursores_mudaram)  # as Medidas dizem os ciclos que eles têm
        self.anotacoes.medir = self._medir_anotacao
        self.anotacoes.tracos_da_faixa = self._tracos_da_faixa
        self._medidas_das_anotacoes: dict = {}
        self.barra_de_anotacao = BarraDeAnotacao(self.anotacoes, self)
        self.barra_de_anotacao.hide()
        coluna.insertWidget(1, self.barra_de_anotacao)
        self.barra_do_traco = BarraDoTraco(self)  # ao lado do clique numa curva (TRA-02)
        self.edicao = EdicaoDosDados(self)  # o botão "Editar os dados": a seleção do trecho e o recorte
        self.edicao.selecao.ima = self.ima
        coluna.insertWidget(1, self.edicao.barra)
        self.ruins = SombrasDosRuins(self._ruins_da_caixa)
        vista.tracoEntrou.connect(self._estrutura_mudou)
        vista.tracoSaiu.connect(self._estrutura_mudou)
        vista.tracoMudou.connect(self._traco_mudou)
        vista.mudou.connect(self._vista_mudou)
        projeto.tempoAndou.connect(self._tempo_andou)
        projeto.janelaPedida.connect(self._janela_pedida_pelo_projeto)
        selecao.mudou.connect(self._selecao_mudou)
        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)
        self.reconstruir(ajustar=True)

    def _vista_mudou(self, _vista: Vista, campos) -> None:
        if "opcoes" in campos:
            self.acao_sobrepor.setChecked(self.sobrepor)
            self.reconstruir()
            for numero in self.faixas:  # os traços mudaram de faixa: o Y de cada uma, nos dela
                self._ajustar_y(numero)

    def eventFilter(self, objeto, evento) -> bool:
        if evento.type() == QEvent.Type.Leave and objeto is self.grafico.viewport():
            self._mira_movida(None)  # o mouse saiu do gráfico: a mira some
        return super().eventFilter(objeto, evento)
