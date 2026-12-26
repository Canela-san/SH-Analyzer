"""A vista de espectro (docs/gui-plan.md, 9.5; ES-01 e ES-02): FFT e Welch dos traços de uma vista de tempo.

* **Os traços** são os visíveis da vista de tempo ligada (``OpcoesDoEspectro.vista_de_tempo``; sem ela, a primeira do
  projeto), cada um com a sua cadeia: mudar a cadeia, o ganho ou a visibilidade lá muda o espectro aqui. Os números
  são os da ``api`` (``dados/espectros.py``).
* **As anotações** (F5.8; ``anotacoes.py``): o clique direito no gráfico põe um texto, uma seta, uma região ou uma
  cota de Δf (entre os cursores, se ligados), e muda ou tira a que está perto.
* **O trecho:** a região dos cursores da vista de tempo (o padrão; sem eles, a janela visível), a janela visível ou
  a captura inteira. A conta refaz a cada parada do zoom ou dos cursores de lá, se o trecho mudou.
* **A escala:** dB (a amplitude de pico, a convenção do ``adc_tool``: dBV na tensão), o valor RMS de cada tom ou dBc
  (relativa à fundamental, ou ao bin mais alto); a frequência linear ou logarítmica. A faixa válida do perfil de cada
  traço corrigido pela sonda fica sombreada, na cor do traço (o "Exibir" a esconde: ela cobre as bordas da faixa).
* **As marcas:** os picos mais altos acima do piso + 10 dB (o número da frequência só nos do primeiro traço), o piso de
  ruído (tracejado) e, com a FFT sincronizada, os harmônicos de f₁.
* **A FFT é o método padrão** (o Welch, a média de segmentos, fica como segundo). Sem a fundamental para sincronizar,
  a FFT é do trecho inteiro, com um aviso.
* **Os botões da barra** (todos desligados ao abrir): **Picos** marca os mais altos de cada traço (acima do piso + 20
  dB e com 10 dB de proeminência: o ruído não conta); **Valores** mostra, sob o mouse, a frequência e o nível do bin
  mais alto da coluna de pixel de cada traço; **Cursores** (C) liga os cursores C1 e C2, os mesmos da vista de tempo
  (``graficos/cursores.py``): as setas andam um bin (Shift: 10), e as medidas (a frequência de cada um, o nível de cada
  traço em C1 e em C2, Δf e Δ nível) vão para a tabela de Medidas do painel de baixo.
* **A escala de cada traço** (``graficos/escalas.py``): os traços dividem o eixo Y; o cadeado da barra destrava o
  selecionado (o zoom e o pan do Y passam a ser só dele, e as marcas dele o acompanham) e "Mesma escala" o devolve à
  escala comum. O eixo Y mostra os números e a unidade do traço selecionado (sem seleção, do primeiro travado); com
  unidades ou escalas diferentes, o rótulo fica na cor dele. Mudar o que o Y mede (dB, RMS, dBc) volta todos à escala
  comum.
* **As contas em segundo plano:** cada pedido cancela o anterior, e vale o mais recente. Um trecho grande de um traço
  com cadeia espera a materialização (o chip mostra o progresso), e a conta refaz quando ela fica pronta.
* **Sem custo por quadro** (uma FFT de 60 s tem 6 milhões de bins): o espectro de um trecho já calculado não é
  refeito (mover os cursores com o trecho na janela, trocar a escala); os níveis na escala, a pirâmide e as marcas
  são preparados na thread de trabalho (``esp.preparar_desenho``); na frequência linear, o traço é desenhado pela
  pirâmide, como a vista de tempo (``TracoLOD``: a consulta de cada quadro lê só a pirâmide, e um pico de um bin
  aparece em qualquer zoom); na log, pela envoltória por coluna de pixel, refeita quando o zoom para; o cursor lê o
  bin pela grade uniforme, sem procurar. O zoom do usuário fica quando um resultado novo chega (o ``F``, ou o botão
  da barra, ajusta; o duplo clique não mexe no zoom).

Cada mudança das opções é um comando de desfazer (``MudarOpcoesDaVista``) e vai para o projeto.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QWidget
from shiboken6 import isValid

from ...componentes.chip import ChipDeTraco
from ...componentes.esqueleto import EsqueletoAdiado
from ...dados import espectros as esp
from ...graficos.curva_com_pincel import CurvaComPincel
from ...graficos.traco_lod import TracoLOD
from ...modelo.objetos import Projeto, Traco, Vista
from ...modelo.selecao import Selecao
from ...servicos.memoria import MemoriaDosResultados
from ...tema.aplicar import aparencia
from .aparencia_do_traco import BarraDoTraco
from .partes_do_espectro.barra import BarraDaVistaDeEspectro
from .partes_do_espectro.comuns import (  # noqa: F401 (reexportados)
    AMOSTRAS_PARA_MOSTRAR_A_TAREFA,
    ESCALAS,
    ESPERA_DA_ENVOLTORIA_MS,
    ESPERA_MS,
    METODOS,
    OPACIDADE_DA_FAIXA,
    OPCOES_DA_UNIDADE_DO_Y,
    TRECHOS,
    LinhasVerticais,
    ResultadoDoTraco,
)
from .partes_do_espectro.desenho import DesenhoDaVistaDeEspectro
from .partes_do_espectro.interacao import InteracaoDaVistaDeEspectro
from .partes_do_espectro.pedidos import PedidosDaVistaDeEspectro
from .vista_base import VistaBase

if TYPE_CHECKING:
    from .vista_tempo import VistaDeTempo


class VistaDeEspectro(
    BarraDaVistaDeEspectro,
    InteracaoDaVistaDeEspectro,
    PedidosDaVistaDeEspectro,
    DesenhoDaVistaDeEspectro,
    VistaBase,
    QWidget,
):
    tracoClicado = Signal(object, object)
    regiaoMudou = Signal(float, float, bool)  # a vista de espectro não é medida pela tabela
    semRegiao = Signal()
    calculado = Signal()  # um resultado novo chegou (os testes esperam por ele)
    medidasMudaram = Signal(object)  # MedidasDaVista dos cursores (ou None): a tabela de Medidas
    frequenciaMudou = Signal(float, float)  # a faixa de frequência visível (Hz), a cada passo (a grade)

    def __init__(
        self,
        vista: Vista,
        projeto: Projeto,
        selecao: Selecao,
        *,
        tarefas,
        materializacoes,
        vista_de_tempo: Callable[[str | None], VistaDeTempo | None],
        memoria: MemoriaDosResultados | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("vista_espectro")
        self.vista, self.projeto, self.selecao = vista, projeto, selecao
        self.tarefas, self.materializacoes, self._achar_vista_de_tempo = tarefas, materializacoes, vista_de_tempo
        self.resultados: list[ResultadoDoTraco] = []
        self.opcoes_calculadas: esp.OpcoesDoEspectro | None = None  # as opções que deram os resultados mostrados
        self.curvas: dict[Traco, CurvaComPincel | TracoLOD] = {}
        self.chips: dict[Traco, ChipDeTraco] = {}
        self._fontes_ouvidas: set = set()
        self._tempo: VistaDeTempo | None = None
        self._tarefa = None
        self._esqueleto: EsqueletoAdiado | None = None  # MOV-07: o esqueleto do gráfico, no primeiro espectro
        self._marcas_desenhadas: list = []
        self._prontos_desenhados: list[ResultadoDoTraco] = []  # os que têm curva (para refazer as marcas)
        # A conta de cada trecho e o desenho de cada escala, para não refazer (servicos/memoria.py).
        self.memoria = memoria if memoria is not None else MemoriaDosResultados(parent=self)
        self._itens: list = []
        self._ajustar = True  # o próximo desenho ajusta a vista (o primeiro)
        self._ajustar_y = False  # só o Y (a unidade dele mudou)
        self._log_desenhado: bool | None = None  # a escala da frequência do último desenho
        self._opcoes_vistas = vista.opcoes  # as da última mudança vista (para saber o que mudou)
        self._faixa_pedida: tuple[float, float] | None = None
        self._y_pedido: tuple[float, float] | None = None  # o Y do projeto (vale no primeiro desenho)
        self._montar()
        self.barra_do_traco = BarraDoTraco(self, com_desenho=False)  # ao lado do clique numa curva (TRA-02)
        self._espera_da_envoltoria = QTimer(self)
        self._espera_da_envoltoria.setSingleShot(True)
        self._espera_da_envoltoria.setInterval(ESPERA_DA_ENVOLTORIA_MS)
        self._espera_da_envoltoria.timeout.connect(self._atualizar_envoltorias)
        self._espera_das_marcas = QTimer(self)  # as marcas seguem a escala de um traço (um gesto: várias)
        self._espera_das_marcas.setSingleShot(True)
        self._espera_das_marcas.setInterval(0)
        self._espera_das_marcas.timeout.connect(self._redesenhar_marcas)
        self.grafico.getViewBox().sigXRangeChanged.connect(self._zoom_mudou)
        self.grafico.scene().sigMouseClicked.connect(self._clique_no_grafico)
        selecao.mudou.connect(self._selecao_mudou)
        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(ESPERA_MS)
        self._espera.timeout.connect(self._calcular)
        vista.mudou.connect(self._vista_mudou)
        projeto.vistaEntrou.connect(self._vistas_do_projeto)  # a vista de tempo ligada pode chegar depois
        projeto.vistaSaiu.connect(self._vistas_do_projeto)
        materializacoes.mudou.connect(self._materializacao_mudou)
        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)
        self._mostrar_opcoes()
        self._pedir()

    def _vista_mudou(self, _vista, campos) -> None:
        if "opcoes" in campos and isValid(self):
            antes, self._opcoes_vistas = self._opcoes_vistas, self.opcoes
            if antes is None:
                self._ajustar = True
            elif any(getattr(antes, n) != getattr(self.opcoes, n) for n in OPCOES_DA_UNIDADE_DO_Y):
                self._ajustar_y = True
            self._mostrar_opcoes()
            self._pedir()
