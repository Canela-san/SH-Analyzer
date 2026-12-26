"""As vistas das bandas IEC e do espectrograma (docs/gui-plan.md, 9.5; ES-03 e ES-04): um traço da vista de tempo
ligada, no tempo.

* **O traço** é um dos traços da vista de tempo ligada (o seletor da barra), com a sua cadeia; **o trecho**, a captura
  inteira (o padrão), a janela visível ou a região dos cursores de lá.
* **O tempo ligado:** o eixo do tempo destas vistas é o mesmo da vista de tempo (``setXLink``): o zoom de uma leva a
  outra, e um afundamento visto na forma de onda está no mesmo lugar do mapa.
* **As bandas** (``VistaDeBandas``): o mapa de calor banda × tempo (o nível RMS de cada banda em cada janela de 200 ms,
  em dB re 1 unidade) e a tabela das estatísticas de cada banda (RMS, P95, máximo, mínimo), em ordem da estatística
  escolhida (a do ``adc_tool --bandas-iec`` é o P95). As janelas fixas de 200 ms ou as sincronizadas à fundamental.
* **O espectrograma** (``VistaDeEspectrograma``): o espectro ao longo do tempo, com o mapa de cores perceptual
  (viridis) e a faixa dinâmica escolhida abaixo do máximo.
* **Os harmônicos** (``VistaDeHarmonicos``, ES-05): as barras e a tabela das ordens da IEC 61000-4-7 (a componente, o
  grupo e o subgrupo, em % da fundamental ou em valor RMS), com o THD, o THDG e o THDS, da janela retangular
  sincronizada pelos cruzamentos por zero (o ``adc_tool --fft --harmonicos``). O trecho padrão é a janela visível.
* **As contas** são as da ``api`` (``dados/espectros.py``), em segundo plano, com o progresso no painel de tarefas numa
  captura longa; cada pedido cancela o anterior.
* **Os cursores C1 e C2** (o botão da barra, ou C): os mesmos da vista de tempo (``graficos/cursores.py``), com as
  setas andando um passo (uma janela, uma coluna, uma ordem); as medidas (os instantes, Δt e 1/Δt; nos harmônicos, as
  ordens e o valor das barras) vão para a tabela de Medidas do painel de baixo.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any

import numpy as np
import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHeaderView,
    QLabel,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ... import idioma, preferencias
from ...ajuda import SECAO_DO_TIPO
from ...componentes.barra_da_vista import BarraDaVista
from ...componentes.basicos import CampoComUnidade, Segmentado
from ...componentes.esqueleto import EsqueletoAdiado
from ...componentes.linha_de_informacao import LinhaDeInformacao
from ...componentes.numeros import (
    decimal,
    formatar_campo,
    formatar_com_incerteza,
    formatar_medida,
    formatar_si,
    quantos,
)
from ...configuracao import pasta_dos_limites
from ...dados import espectros as esp
from ...dados import incerteza as inc
from ...dados import limites as lim
from ...dados.mapeados import soltar_paginas
from ...graficos.cursores import CursoresDaVista
from ...graficos.faixa import EixoDoTema
from ...graficos.ferramentas import FerramentasDosGraficos
from ...graficos.grafico import Grafico
from ...graficos.mira import Mira
from ...modelo.comandos import MudarOpcoesDaVista
from ...modelo.objetos import Projeto, Traco, Vista
from ...modelo.selecao import Selecao
from ...servicos.memoria import MemoriaDosResultados
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema
from ...tema.tokens import Tema, cor_da_receita, cor_do_traco
from .crista import CristaNoMapa
from .medidas import LinhaDaTabela, MedidasDaVista, celula, dica_do_orcamento, numero_para_planilha
from .vista_base import VistaBase, nota_dos_ruins

if TYPE_CHECKING:
    from ...dados.espectros import TrechoDoTraco
    from .vista_tempo import VistaDeTempo

ESPERA_MS = 40
TRECHOS = ("captura", "janela", "cursores")
AMOSTRAS_PARA_MOSTRAR_A_TAREFA = 20_000_000
MAPA_DE_CORES = "viridis"


class VistaLigada(VistaBase, QWidget):
    """A base: a vista de tempo ligada, o traço, o trecho e a conta em segundo plano. As subclasses montam o
    conteúdo (``_montar_conteudo``), fazem a conta de um trecho (``_conta``) e desenham o resultado (``_desenhar``)."""

    tracoClicado = Signal(object, object)
    regiaoMudou = Signal(float, float, bool)
    semRegiao = Signal()
    calculado = Signal()
    medidasMudaram = Signal(object)  # MedidasDaVista dos cursores (ou None): a tabela de Medidas

    nome_da_conta = "Conta"
    grafico: Any  # o ``Grafico`` da vista (ou o conjunto deles), que a subclasse cria em ``_montar_conteudo``
    if TYPE_CHECKING:  # só na vista de bandas: o perfil de uma coluna, com o limite
        perfil: Grafico
        perfil_nivel: pg.PlotDataItem
        perfil_limite: pg.PlotDataItem
        perfil_acima: pg.ScatterPlotItem
    unidade_x = "s"  # a unidade do eixo x (o tempo; nos harmônicos, a ordem)
    opcoes_do_desenho: tuple[str, ...] = ()
    """Os campos das opções que só mudam o desenho: trocá-los redesenha o resultado, sem refazer a conta (a subclasse
    redesenha em ``_mostrar_opcoes_proprias``)."""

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
        self.vista, self.projeto, self.selecao = vista, projeto, selecao
        self.tarefas, self.materializacoes, self._achar_vista_de_tempo = tarefas, materializacoes, vista_de_tempo
        self.memoria = memoria if memoria is not None else MemoriaDosResultados(parent=self)
        self.resultado: Any = None  # cada vista tem o seu tipo
        self.opcoes_calculadas = None  # as opções que deram o resultado mostrado
        self._chave_calculada = None  # o traço, o trecho e as opções do resultado (para não refazer)
        self.traco: Traco | None = None
        self.trecho_atual: esp.TrechoDoTraco | None = None
        self.erro = ""
        self.aguardando = False
        self._tempo: VistaDeTempo | None = None
        self._tarefa = None
        self._esqueleto: EsqueletoAdiado | None = None  # MOV-07: o esqueleto do gráfico, na primeira conta
        self._caixa_ligada: pg.ViewBox | None = None
        self._caixa_daqui: pg.ViewBox | None = None
        self._mira: Mira | None = None
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        # A barra única das vistas (componentes/barra_da_vista.py): o traço, o trecho e as escolhas da vista à
        # esquerda; as ferramentas de todos os gráficos à direita (graficos/ferramentas.py).
        barra = self.barra = BarraDaVista()
        self.seletor = QComboBox()
        self.seletor.setObjectName("traco_da_vista")
        self.seletor.setToolTip(self.tr("O traço da vista de tempo"))
        self.seletor.activated.connect(lambda i: self._mudar(traco=int(self.seletor.itemData(i))))
        self.trecho = Segmentado([self.tr("Captura"), self.tr("Janela"), self.tr("Cursores")])
        self.trecho.setToolTip(
            self.tr("O trecho: a captura inteira, a janela visível da vista de tempo ou a região dos cursores dela")
        )
        self.trecho.escolhaMudou.connect(lambda i: self._mudar(trecho=TRECHOS[i]))
        barra.adicionar_escolha(self.seletor)
        barra.adicionar_escolha(self.trecho)
        coluna.addWidget(barra)
        self._montar_conteudo(coluna)
        self.acao_cursores = QAction(self.tr("Cursores"), self)
        self.acao_cursores.setCheckable(True)
        self.acao_cursores.setShortcut(QKeySequence("C"))
        self.acao_cursores.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.acao_cursores.setToolTip(self.tr("Os cursores C1 e C2, com a distância entre eles (C)"))
        IconeDoTema(self.acao_cursores, "cursores", papel_ligado="acento")
        self.addAction(self.acao_cursores)
        self.cursores = CursoresDaVista(parent=self)
        self.cursores.por_nas([self.grafico.getViewBox()])
        self.cursores.mudou.connect(self.emitir_regiao)
        self.acao_cursores.toggled.connect(self._ligar_cursores)
        self.ferramentas = FerramentasDosGraficos(self, andar=self._andar_escolhido)
        self.acao_valores = self.ferramentas.acao_valores
        esc = QAction(self)
        esc.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        esc.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        esc.triggered.connect(lambda _=False: self.ferramentas.esc() or self.cursores.soltar())
        self.addAction(esc)
        f = self.ferramentas
        for acao, nome, menu in (
            (f.acao_voltar, "voltar", None),
            (f.acao_ajustar, "ajustar", None),
            (f.acao_caixa, "caixa", None),
            (f.acao_grade, "grade", f.menu_da_grade),
            (f.acao_valores, "valores", None),
            (self.acao_cursores, "cursores", None),
        ):
            if acao is not None:
                barra.adicionar_ferramenta(acao, nome, menu=menu)
        barra.adicionar_ajuda(SECAO_DO_TIPO.get(vista.tipo, "janela"))
        self.info = LinhaDeInformacao("info_vista")  # VIS-06: uma linha, o resto na dica
        self.info.setContentsMargins(10, 2, 10, 4)
        coluna.addWidget(self.info)
        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(ESPERA_MS)
        self._espera.timeout.connect(self._calcular)
        vista.mudou.connect(self._vista_mudou)
        projeto.vistaEntrou.connect(self._vistas_do_projeto)
        projeto.vistaSaiu.connect(self._vistas_do_projeto)
        materializacoes.mudou.connect(self._materializacao_mudou)
        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)
        self._mostrar_opcoes()
        self._pedir()

    def _andar_escolhido(self, dx: int, _dy: int, grande: bool) -> bool:
        """As setas ← e → andam o cursor escolhido (um passo; Shift: 10); sem ele (ou depois do Esc), o gráfico."""
        return bool(dx) and self.cursores.andar(dx * (10 if grande else 1), self._passo_do_cursor())

    # ------------------------------------------------------------------ para as subclasses

    def _montar_conteudo(self, coluna: QVBoxLayout) -> None:
        raise NotImplementedError

    def _conta(self, trecho: esp.TrechoDoTraco, progresso, cancelado):
        raise NotImplementedError

    def _desenhar(self) -> None:
        raise NotImplementedError

    def _mostrar_opcoes_proprias(self) -> None:
        pass

    def _extras(self, tempo, tracos, traco, inicio: int, fim: int):
        """O que a conta precisa além do traço (o segundo traço do XY): ``(chave, dado)``; a chave entra na do
        resultado (mudou, refaz). Sem nada, ``(None, None)``."""
        return None, None

    def _conta_com(self, trecho: esp.TrechoDoTraco, extra, progresso, cancelado):
        return self._conta(trecho, progresso, cancelado)

    def _novo_grafico(self) -> Grafico:
        grafico = Grafico(axisItems={"bottom": EixoDoTema("bottom", expoente_maximo=0), "left": EixoDoTema("left")})
        grafico.setMenuEnabled(False)
        grafico.hideButtons()
        grafico.setLabel("bottom", self.tr("tempo"), units="s")
        return grafico

    # ------------------------------------------------------------------ as opções

    @property
    def opcoes(self) -> Any:
        return self.vista.opcoes

    def _mudar(self, **mudancas) -> bool:
        try:
            nova = self.opcoes.com(**mudancas)
        except esp.OpcoesInvalidas as e:
            self.info.setText(str(e))
            self._mostrar_opcoes()
            return False
        if nova == self.opcoes:
            return False
        self.projeto.pilha.push(
            MudarOpcoesDaVista(
                self.vista,
                nova,
                juntar=bool(set(mudancas) & {"resolucao_hz", "faixa_dinamica_db", "freq_min", "freq_max"}),
            )
        )
        return True

    def _mostrar_opcoes(self) -> None:
        self.trecho.blockSignals(True)
        self.trecho.escolher(TRECHOS.index(self.opcoes.trecho))
        self.trecho.blockSignals(False)
        self._mostrar_opcoes_proprias()

    def _vista_mudou(self, _vista, campos) -> None:
        if "opcoes" in campos and isValid(self):
            self._mostrar_opcoes()
            self._pedir()

    # ------------------------------------------------------------------ a vista de tempo ligada

    def vista_de_tempo(self) -> VistaDeTempo | None:
        widget = self._achar_vista_de_tempo(self.opcoes.vista_de_tempo)
        if widget is not self._tempo:
            if self._tempo is not None and isValid(self._tempo):
                for sinal, slot in self._ligacoes():
                    try:
                        sinal.disconnect(slot)
                    except (RuntimeError, TypeError):
                        pass
            self._tempo = widget
            if widget is not None:
                for sinal, slot in self._ligacoes():
                    sinal.connect(slot)
        return widget

    def _ligacoes(self):
        t = self._tempo
        assert t is not None  # quem chama acabou de o ver
        return (
            (t.regiaoMudou, self._regiao_de_la),
            (t.vista.tracoEntrou, self._tracos_de_la),
            (t.vista.tracoSaiu, self._tracos_de_la),
            (t.vista.tracoMudou, self._traco_de_la),
            (t.miraMudou, self._mira_de_la),
        )

    def _mira_de_la(self, x: float) -> None:
        """A mira ligada: o instante do mouse na vista de tempo, nas vistas com o tempo ligado ao dela."""
        if not isValid(self) or self._caixa_ligada is None:
            return
        if self._mira is None:
            self._mira = Mira(self)
        self._mira.mostrar(None if math.isnan(x) else x, None, [self.grafico.getViewBox()])

    def _ligar_o_tempo(self, caixa: pg.ViewBox) -> None:
        """O eixo do tempo desta vista segue o da faixa principal da vista de tempo, e o contrário: o mesmo intervalo
        de tempo nas duas (o ``setXLink`` do PyQtGraph alinha pela posição na tela, e as caixas têm larguras
        diferentes)."""
        tempo = self._tempo
        principal = tempo._faixa_principal() if tempo is not None and isValid(tempo) else None
        alvo = principal.getViewBox() if principal is not None else None
        if alvo is self._caixa_ligada:
            return
        if self._caixa_ligada is not None and isValid(self._caixa_ligada):
            try:
                self._caixa_ligada.sigXRangeChanged.disconnect(self._tempo_mudou_la)
            except (RuntimeError, TypeError):
                pass
        if self._caixa_ligada is None:
            caixa.sigXRangeChanged.connect(self._tempo_mudou_aqui)
        self._caixa_ligada, self._caixa_daqui = alvo, caixa
        if alvo is not None:
            alvo.sigXRangeChanged.connect(self._tempo_mudou_la)
            self._tempo_mudou_la(alvo, alvo.viewRange()[0])

    def _copiar_tempo(self, destino: pg.ViewBox | None, intervalo) -> None:
        if getattr(self, "_copiando", False) or destino is None or not isValid(destino):
            return
        self._copiando = True
        try:
            destino.setXRange(float(intervalo[0]), float(intervalo[1]), padding=0)
        finally:
            self._copiando = False

    def _tempo_mudou_la(self, _caixa, intervalo) -> None:
        if isValid(self):
            self._copiar_tempo(self._caixa_daqui, intervalo)

    def _tempo_mudou_aqui(self, _caixa, intervalo) -> None:
        if isValid(self):
            self._copiar_tempo(self._caixa_ligada, intervalo)

    def _vistas_do_projeto(self, *_):
        if isValid(self):
            QTimer.singleShot(0, self._pedir)

    def _regiao_de_la(self, *_):
        if isValid(self) and self.opcoes.trecho != "captura":
            self._pedir()

    def _tracos_de_la(self, *_):
        self._pedir()

    def _traco_de_la(self, traco, campos):
        if campos & {"cadeia", "ganho", "visivel", "nome", "deslocamento_s", "fonte", "ruins"}:
            self._pedir()
        elif "unidade" in campos and traco is self.traco and self.resultado is not None:
            self._desenhar()  # os mesmos números, com a unidade nova
            self._mostrar_info()
            self.emitir_regiao()

    def traco_unidade(self) -> str:
        """A unidade dos valores do traço calculado: a dele, ou a do canal."""
        t = self.trecho_atual
        if t is None:
            return ""
        do_canal = t.captura.canal(t.numero).unidade
        return self.traco.receita.unidade_de(do_canal) if self.traco is not None else do_canal

    def _materializacao_mudou(self, estado) -> None:
        if isValid(self) and self.aguardando and estado.pronta is not None:
            self._pedir()

    # ------------------------------------------------------------------ a conta

    def _pedir(self, *_) -> None:
        if isValid(self):
            self._espera.start()

    def _refazer_seletor(self, tracos) -> int:
        """O seletor com os traços da vista de tempo; devolve a posição do escolhido (ou do primeiro visível)."""
        self.seletor.blockSignals(True)
        self.seletor.clear()
        for i, t in enumerate(tracos):
            self.seletor.addItem(t.nome, i)
        escolhido = self.opcoes.traco if self.opcoes.traco < len(tracos) else 0
        self.seletor.setCurrentIndex(escolhido)
        self.seletor.blockSignals(False)
        return escolhido

    def _calcular(self) -> None:
        if not isValid(self):
            return
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        tempo = self.vista_de_tempo()
        tracos = tempo.vista.tracos if tempo is not None else ()
        if tempo is None or not tracos:
            self.erro, self.aguardando = "", False
            self.resultado, self.traco, self.trecho_atual = None, None, None
            self.info.setText(self.tr("Nenhum traço na vista de tempo ligada: plote um canal."))
            self._desenhar()
            return
        traco = tracos[self._refazer_seletor(tracos)]
        r = traco.receita
        try:
            fonte = self.projeto.fonte(r.fonte)
        except KeyError:
            return
        if fonte.esta_ausente:
            self.erro, self.aguardando = "", False
            self.info.setText(self.tr("A captura de {} está ausente.").format(traco.nome))
            return
        a, b, nota = self._o_trecho(tempo, traco, fonte.canal(r.canal))
        trecho = self.materializacoes.trecho(fonte, traco, a, b)
        self._nota = " · ".join(filter(None, (nota, nota_dos_ruins(len(trecho.ruins_dentro)))))
        opcoes = self.opcoes
        chave_extra, extra = self._extras(tempo, tracos, traco, a, b)
        da_conta = opcoes.com(**{c: getattr(type(opcoes)(), c) for c in self.opcoes_do_desenho})
        chave = (
            self.vista.tipo,
            self.materializacoes.identidade(fonte, r),
            a,
            b,
            trecho.ruins_dentro,
            da_conta,
            chave_extra,
        )
        if chave == self._chave_calculada and not self.aguardando and traco is self.traco:
            self._terminar_o_esqueleto()
            self.opcoes_calculadas = opcoes  # o mesmo trecho com as mesmas opções da conta: nada a refazer
            self._mostrar_info()  # com o erro da conta, se ela deu um
            return

        self.erro, self.aguardando = "", False
        mostrar = partial(self._mostrar_o_resultado, traco, trecho, opcoes, chave)
        guardado = self.memoria.obter(chave)
        if guardado is not None:  # já calculado antes, aqui ou noutra vista
            self._tarefa = None
            mostrar(guardado, "")
            return

        self._pedir_a_conta(traco, trecho, extra, chave, mostrar)

    def _o_trecho(self, tempo: VistaDeTempo, traco: Traco, canal) -> tuple[int, int, str]:
        """As amostras do canal que entram na conta (a captura inteira, a janela visível ou os cursores) e a nota de
        quando não são as pedidas."""
        n, nota = len(canal.amostras), ""
        if self.opcoes.trecho == "captura":
            return 0, n, nota
        regiao = tempo.janela_de_tempo()
        if self.opcoes.trecho == "cursores":
            if tempo.cursores is None:
                nota = self.tr("Sem os cursores na vista de tempo (C): a janela visível.")
            else:
                regiao = (min(tempo.cursores), max(tempo.cursores))
        if regiao is None:
            return 0, n, nota
        inicio, fim = tempo.regiao_do_traco(traco, *regiao)  # o trecho dele na tela (tempo próprio)
        deslocamento = traco.receita.deslocamento_s
        a, b = (int(min(max(round((t - deslocamento) * canal.taxa_hz), 0), n)) for t in (inicio, fim))
        return a, b, nota

    def _pedir_a_conta(
        self, traco: Traco, trecho: TrechoDoTraco, extra, chave: tuple, mostrar: Callable[[Any, str], None]
    ) -> None:
        """A conta na thread de trabalho; o resultado vai para a memória e para ``mostrar``, se ainda é o pedido."""
        grande = trecho.n_amostras > AMOSTRAS_PARA_MOSTRAR_A_TAREFA

        def calcular(progresso, cancelado):
            try:
                return self._conta_com(trecho, extra, progresso, cancelado), ""
            except esp.AguardandoMaterializacao:
                return None, "aguardando"
            except api.ErroSHAN as e:
                return None, str(e)
            finally:
                if grande:
                    soltar_paginas(trecho.captura.amostras)

        self._tarefa = self.tarefas.iniciar(
            self.tr("{} de {}").format(self.nome_da_conta, traco.nome),
            calcular,
            f"{self.vista.tipo}-{self.vista.id}",
            mostrar=grande,
            ao_terminar=partial(self._conta_terminou, chave, mostrar),
        )
        if self.resultado is None:
            self._comecar_o_esqueleto()

    def _conta_terminou(self, chave: tuple, mostrar: Callable[[Any, str], None], tarefa) -> None:
        if tarefa is not self._tarefa or not isValid(self):
            return
        self._tarefa = None
        if tarefa.estado != "concluida":
            self._terminar_o_esqueleto()
            if tarefa.estado == "falhou":
                self.info.setText(tarefa.erro)
            return
        resultado, erro = tarefa.resultado
        if resultado is not None and not erro:
            self.memoria.guardar(chave, resultado)
        mostrar(resultado, erro)

    def _mostrar_o_resultado(self, traco, trecho, opcoes, chave, resultado, erro: str) -> None:
        self._terminar_o_esqueleto()
        self.traco, self.trecho_atual, self.opcoes_calculadas = traco, trecho, opcoes
        self._chave_calculada = chave
        self.resultado = resultado
        self.memoria.usar(id(self), (chave,))
        self.aguardando = erro == "aguardando"
        self.erro = "" if self.aguardando else erro
        self._desenhar()
        self._mostrar_info()
        if self.cursores.ligados:
            self.emitir_regiao()  # os valores nos cursores mudaram com o resultado
        self.calculado.emit()

    def _comecar_o_esqueleto(self) -> None:
        """O esqueleto no lugar do gráfico, se a conta passar de 300 ms (MOV-07). Só na primeira conta: um recálculo
        (o zoom mudou o trecho) mantém o resultado de antes à vista até o novo chegar."""
        alvo = getattr(self, "grafico", None) or self
        if self._esqueleto is None or self._esqueleto.alvo is not alvo:
            self._esqueleto = EsqueletoAdiado(alvo)
        self._esqueleto.comecar()

    def _terminar_o_esqueleto(self) -> None:
        if self._esqueleto is not None:
            self._esqueleto.terminar()

    def _mostrar_info(self) -> None:
        partes = [self._nota] if getattr(self, "_nota", "") else []
        if self.aguardando:
            partes.append(
                self.tr("aguardando a transformação da captura inteira de {}").format(self.traco_da_conta.nome)
            )
        if self.erro:
            partes.append(self.erro)
        partes += self._descricao()
        self.info.setText(" · ".join(partes))

    def _descricao(self) -> list[str]:
        return []

    @property
    def traco_da_conta(self) -> Traco:
        """O traço do resultado mostrado (ou do que está sendo calculado): há sempre um, com um resultado."""
        assert self.traco is not None
        return self.traco

    def trechos_da_conta(self) -> list:
        return [] if self.traco is None or self.trecho_atual is None else [(self.traco, self.trecho_atual)]

    def _tempo_do_trecho(self) -> float:
        """O tempo (na vista de tempo) da primeira amostra do trecho."""
        t = self.trecho_atual
        assert t is not None  # só com um resultado
        return self.traco_da_conta.receita.deslocamento_s + t.inicio / t.captura.canal(t.numero).taxa_hz

    def _ligar_cursores(self, ligar: bool) -> None:
        if ligar:
            x0, x1 = self.grafico.getViewBox().viewRange()[0]
            self.cursores.ligar((x0, x1))
        else:
            self.cursores.desligar()

    def _passo_do_cursor(self) -> float:
        """Quanto as setas andam: no tempo, uma janela das bandas ou uma coluna do espectrograma."""
        return 0.0

    def _texto_x(self, valor: float) -> str:
        if self.unidade_x:
            return formatar_si(valor, self.unidade_x, 7)
        return decimal(f"{valor:.2f}")

    def medidas(self) -> MedidasDaVista | None:
        """As medidas dos cursores (para a tabela de Medidas): no tempo, os instantes, Δt e 1/Δt."""
        if self.cursores.posicoes is None:
            return None
        c1, c2 = self.cursores.posicoes
        dt = c2 - c1
        inverso = formatar_si(1.0 / abs(dt), "Hz", 5) if dt else "—"
        resumo = self.tr("Cursores: {} → {} · Δt {} · 1/Δt {}").format(
            self._texto_x(c1), self._texto_x(c2), self._texto_x(dt), inverso
        )
        planilha = (
            "\t".join(["C1 (s)", "C2 (s)", "Δt (s)"])
            + "\n"
            + "\t".join(numero_para_planilha(v) for v in (c1, c2, dt))
            + "\n"
        )
        return MedidasDaVista(resumo, planilha=planilha)

    def emitir_regiao(self) -> None:
        if isValid(self):
            self.medidasMudaram.emit(self.medidas())

    def soltar(self) -> None:
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        self._espera.stop()
        self.memoria.largar(id(self))

    def _tema_mudou(self, t: Tema) -> None:
        """O fundo do tema e os números escritos de novo (o separador decimal pode ter mudado): o desenho (as
        tabelas), a informação e as medidas dos cursores."""
        if not isValid(self) or not hasattr(self, "grafico"):
            return
        self.grafico.setBackground(QColor(t.afundada))
        if hasattr(self, "perfil"):  # a de bandas
            self.perfil.setBackground(QColor(t.afundada))
            self.perfil_nivel.setPen(pg.mkPen(cor_do_traco(0, t)[0], width=1.5))
            self.perfil_limite.setPen(pg.mkPen(t.aviso, width=2, style=Qt.PenStyle.DashLine))
            self.perfil_acima.setPen(pg.mkPen(t.erro, width=2))
            self.perfil_acima.setBrush(QColor(t.erro))
        if self.resultado is not None:
            self._desenhar()
        self._mostrar_info()
        self.emitir_regiao()


def _imagem_com_barra(grafico: Grafico, rotulo: str) -> tuple[pg.ImageItem, pg.ColorBarItem]:
    imagem = pg.ImageItem(axisOrder="col-major")
    imagem.setAutoDownsample(True)  # o mapa de 1 h de bandas tem 18 000 janelas × 490 bandas: reduzido à tela
    grafico.addItem(imagem)
    barra = pg.ColorBarItem(colorMap=pg.colormap.get(MAPA_DE_CORES), interactive=False, label=rotulo, width=14)
    barra.setImageItem(imagem, insert_in=grafico.getPlotItem())
    return imagem, barra


class VistaDeBandas(VistaLigada):
    nome_da_conta = "Bandas IEC"
    opcoes_do_desenho = ("estatistica", "limite")

    def _montar_conteudo(self, coluna: QVBoxLayout) -> None:
        self.setObjectName("vista_bandas")
        self.estatistica = Segmentado(["P95", "RMS", self.tr("Máximo"), self.tr("Mínimo")])
        self.estatistica.setToolTip(
            self.tr(
                "A ordem da tabela: as bandas de maior P95 primeiro (como no adc_tool), ou "
                "da estatística escolhida; com um limite, a margem é dela"
            )
        )
        self.estatistica.escolhaMudou.connect(lambda i: self._mudar(estatistica=("p95", "rms", "maximo", "minimo")[i]))
        self.sincronizar = QCheckBox(self.tr("Sincronizar"))
        self.sincronizar.setObjectName("sincronizar_bandas")
        self.sincronizar.setToolTip(
            self.tr(
                "Janelas de 10 ciclos (50 Hz) ou 12 (60 Hz) da fundamental medida, em vez "
                "de 200 ms fixos (IEC 61000-4-30)"
            )
        )
        self.sincronizar.clicked.connect(lambda marcado: self._mudar(sincronizar=bool(marcado)))
        self.limite = QComboBox()
        self.limite.setObjectName("limite_bandas")
        self.limite.setToolTip(
            self.tr(
                "Uma curva de limite (as suas, digitadas da norma): a margem de cada banda na "
                "tabela e o perfil com o limite"
            )
        )
        self.limite.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.limite.setMinimumContentsLength(22)
        self.limite.activated.connect(self._limite_escolhido)
        self.barra.adicionar_escolha(self.estatistica)
        self.barra.adicionar_escolha(self.sincronizar)
        self.barra.adicionar_escolha(self.limite)
        self.grafico = self._novo_grafico()
        self.grafico.setObjectName("mapa_bandas")
        self.grafico.setLabel("left", self.tr("banda"), units="Hz")
        self.imagem, self.barra_de_cores = _imagem_com_barra(self.grafico, self.tr("nível RMS da banda (dB)"))
        self.perfil = Grafico(axisItems={"bottom": EixoDoTema("bottom"), "left": EixoDoTema("left")})
        self.perfil.setObjectName("perfil_bandas")
        self.perfil.setMenuEnabled(False)
        self.perfil.hideButtons()
        self.perfil.setLabel("bottom", self.tr("banda"), units="Hz")
        self.perfil_nivel = self.perfil.plot([], [], name="nivel")
        self.perfil_limite = self.perfil.plot([], [], name="limite")
        self.perfil_acima = pg.ScatterPlotItem(size=7, symbol="x")
        self.perfil.addItem(self.perfil_acima)
        self.perfil.hide()
        self.tabela = QTableWidget(0, 5)
        self.tabela.setObjectName("tabela_bandas")
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.verticalHeader().hide()
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        divisor = QSplitter(Qt.Orientation.Vertical)
        divisor.addWidget(self.grafico)
        divisor.addWidget(self.perfil)
        divisor.addWidget(self.tabela)
        divisor.setSizes([360, 200, 220])
        coluna.addWidget(divisor, 1)
        self._refazer_limites()

    # ------------------------------------------------------------------ o limite

    def _refazer_limites(self) -> None:
        """As curvas da pasta, a do projeto (se não estiver lá) e o editor."""
        escolhida = self.opcoes.limite
        self.limite.blockSignals(True)
        self.limite.clear()
        self.limite.addItem(self.tr("Sem limite"), None)
        achou = False
        for _caminho, curva in lim.curvas(pasta_dos_limites()):
            self.limite.addItem(curva.nome, curva)
            if curva == escolhida:
                self.limite.setCurrentIndex(self.limite.count() - 1)
                achou = True
        if escolhida is not None and not achou:
            self.limite.addItem(self.tr("{} (do projeto)").format(escolhida.nome), escolhida)
            self.limite.setCurrentIndex(self.limite.count() - 1)
        self.limite.insertSeparator(self.limite.count())
        self.limite.addItem(self.tr("Editar as curvas…"), "editar")
        self.limite.blockSignals(False)

    def _limite_escolhido(self, indice: int) -> None:
        dado = self.limite.itemData(indice)
        if dado == "editar":
            self._refazer_limites()  # volta a mostrar a escolhida enquanto o editor abre
            self.editar_limites()
            return
        self._mudar(limite=dado)

    def editar_limites(self):
        from .limites import DialogoDosLimites

        dialogo = DialogoDosLimites(pasta_dos_limites(), self, escolhida=self.opcoes.limite)
        dialogo.curvasMudaram.connect(self._refazer_limites)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def limite_aplicavel(self) -> lim.CurvaLimite | None:
        """A curva escolhida, se compara com o traço (a de tensão com volts, a de corrente com ampères)."""
        curva = self.opcoes.limite
        return curva if curva is not None and lim.serve_para(curva, self.traco_unidade()) else None

    def margens(self) -> np.ndarray | None:
        """A margem de cada banda (na ordem do resultado), da estatística escolhida, em dB; None sem limite."""
        curva = self.limite_aplicavel()
        if curva is None or self.resultado is None:
            return None
        b = self.resultado.bandas
        return lim.margens(curva, b.centros_hz, b.estatisticas()[self.opcoes.estatistica])

    def _mostrar_opcoes_proprias(self) -> None:
        self.estatistica.blockSignals(True)
        self.estatistica.escolher(("p95", "rms", "maximo", "minimo").index(self.opcoes.estatistica))
        self.estatistica.blockSignals(False)
        self.sincronizar.setChecked(self.opcoes.sincronizar)
        self._refazer_limites()
        if self.resultado is not None:
            self._preencher_tabela()
            self._desenhar_o_perfil()

    def _conta(self, trecho, progresso, cancelado):
        return esp.bandas_do_trecho(trecho, self.opcoes.parametros, progresso=progresso, cancelado=cancelado)

    def _passo_do_cursor(self) -> float:
        return self.resultado.bandas.duracao_janela_s if self.resultado is not None else 0.0

    def linhas(self) -> list[tuple[float, dict[str, float]]]:
        """As bandas na ordem da tabela: (centro, estatísticas), da maior para a menor na estatística escolhida."""
        b = self.resultado.bandas
        est = b.estatisticas()
        ordem = np.argsort(est[self.opcoes.estatistica])[::-1]
        return [(float(b.centros_hz[i]), {k: float(v[i]) for k, v in est.items()}) for i in ordem]

    def orcamentos(self) -> dict[float, api.incerteza.Orcamento]:
        """O orçamento do RMS de cada banda (CIE-02), pelo centro dela; vazio num traço sem um."""
        t = self.trecho_atual
        if t is None or self.resultado is None:
            return {}
        medida, _motivo = inc.cadeia_de_medida(t.captura, t.numero, t.cadeia, t.contexto, t.ganho)
        if medida is None:
            return {}
        b = self.resultado.bandas
        return dict(zip(b.centros_hz.tolist(), inc.das_bandas(medida, b), strict=True))

    def incerteza_mudou(self) -> None:
        if self.resultado is not None:
            self._preencher_tabela()

    def _preencher_tabela(self) -> None:
        unidade = self.traco_unidade()
        curva = self.limite_aplicavel()
        cabecalho = [self.tr("banda"), "P95", "RMS", self.tr("máximo"), self.tr("mínimo")]
        orcamentos = self.orcamentos() if preferencias.incerteza_nas_medidas() else {}
        if curva is not None:
            nome = {"p95": "P95", "rms": "RMS", "maximo": self.tr("máximo"), "minimo": self.tr("mínimo")}
            cabecalho += [
                self.tr("limite ({})").format(curva.unidade),
                self.tr("margem do {} (dB)").format(nome[self.opcoes.estatistica]),
            ]
        self.tabela.setColumnCount(len(cabecalho))
        self.tabela.setHorizontalHeaderLabels(cabecalho)
        linhas = self.linhas()
        self.tabela.setRowCount(len(linhas))
        limites = margens = np.full(len(linhas), np.nan)
        if curva is not None:
            centros = np.array([c for c, _ in linhas])
            limites = curva.em(centros)
            margens = limites - lim.em_db([est[self.opcoes.estatistica] for _, est in linhas])
        fundo_acima = QColor(aparencia().tema.erro)
        fundo_acima.setAlpha(46)
        for k, (centro, est) in enumerate(linhas):
            valores = [formatar_si(centro, "Hz", 5)] + [
                formatar_si(est[nome], unidade, 4) for nome in ("p95", "rms", "maximo", "minimo")
            ]
            if curva is not None:
                valores += [
                    "—" if not np.isfinite(limites[k]) else decimal(f"{limites[k]:.1f}"),
                    "—" if not np.isfinite(margens[k]) else decimal(f"{margens[k]:+.1f}"),
                ]
            acima = curva is not None and np.isfinite(margens[k]) and margens[k] < 0
            for c, texto in enumerate(valores):
                item = celula(texto)
                if c == 2 and centro in orcamentos:
                    o = orcamentos[centro]
                    item.setText(formatar_com_incerteza(o.valor, o.expandida, unidade))
                    item.setToolTip(dica_do_orcamento(o, unidade))
                if acima:
                    item.setBackground(fundo_acima)
                self.tabela.setItem(k, c, item)

    def _desenhar_o_perfil(self) -> None:
        """O perfil da estatística escolhida por banda, em dB acima de 1 µV (ou µA), com o limite e as que passam."""
        curva = self.opcoes.limite
        if curva is None or self.resultado is None:
            self.perfil.hide()
            return
        self.perfil.show()
        b = self.resultado.bandas
        niveis = lim.em_db(b.estatisticas()[self.opcoes.estatistica])
        unidade = "dBµA" if self.traco_unidade() == "A" else ("dBµV" if self.traco_unidade() == "V" else "dB")
        nome = {"p95": "P95", "rms": "RMS", "maximo": self.tr("máximo"), "minimo": self.tr("mínimo")}
        self.perfil.setLabel("left", f"{nome[self.opcoes.estatistica]} ({unidade})")
        finitos = np.isfinite(niveis)
        self.perfil_nivel.setData(b.centros_hz[finitos], niveis[finitos])
        aplicavel = self.limite_aplicavel()
        if aplicavel is None:
            self.perfil_limite.setData([], [])
            self.perfil_acima.setData([], [])
            return
        f0, f1 = aplicavel.faixa_hz
        f = np.linspace(max(f0, float(b.centros_hz[0])), min(f1, float(b.centros_hz[-1])), 400)
        if f[-1] > f[0]:
            self.perfil_limite.setData(f, aplicavel.em(f))
        else:
            self.perfil_limite.setData([], [])
        m = aplicavel.em(b.centros_hz) - niveis
        acima = np.isfinite(m) & (m < 0)
        self.perfil_acima.setData(b.centros_hz[acima], niveis[acima])

    def _desenhar(self) -> None:
        if self.resultado is None:
            self.imagem.clear()
            self.tabela.setRowCount(0)
            return
        b = self.resultado.bandas
        niveis_db = 20.0 * np.log10(np.maximum(b.niveis, 1e-12))
        self.imagem.setImage(niveis_db, autoLevels=False)
        finitos = niveis_db[np.isfinite(niveis_db)]
        topo = float(np.max(finitos)) if len(finitos) else 0.0
        self.barra_de_cores.setLevels((max(float(np.min(finitos)), topo - 80.0) if len(finitos) else -1.0, topo))
        t0 = self._tempo_do_trecho()
        largura = (b.tempos_s[-1] + b.duracao_janela_s) if len(b.tempos_s) else b.duracao_janela_s
        f0 = float(b.centros_hz[0] - b.largura_hz / 2)
        self.imagem.setRect(QRectF(t0, f0, float(largura), float(len(b.centros_hz) * b.largura_hz)))
        self._preencher_tabela()
        self._desenhar_o_perfil()
        self._ligar_o_tempo(self.grafico.getViewBox())

    def _descricao(self) -> list[str]:
        if self.resultado is None:
            return []
        b = self.resultado.bandas
        partes = [
            self.tr("{} bandas de {} ({} a {}), {}").format(
                len(b.centros_hz),
                formatar_si(b.largura_hz, "Hz", 3),
                formatar_si(b.centros_hz[0], "Hz", 4),
                formatar_si(b.centros_hz[-1], "Hz", 4),
                b.descricao_janelas(),
            )
        ]
        partes += self._descricao_do_limite()
        partes += [a.texto for a in self.resultado.avisos]
        return partes

    def _descricao_do_limite(self) -> list[str]:
        curva = self.opcoes.limite
        if curva is None:
            return []
        if self.limite_aplicavel() is None:
            return [
                self.tr("o limite {} é de {} ({}); o traço está em {}").format(
                    curva.nome,
                    self.tr("tensão") if curva.grandeza == "tensao" else self.tr("corrente"),
                    curva.unidade,
                    self.traco_unidade() or self.tr("sem unidade"),
                )
            ]
        m = self.margens()
        assert m is not None  # o limite vale para o traço, e a conta está pronta
        avaliadas = int(np.count_nonzero(np.isfinite(m)))
        if not avaliadas:
            return [self.tr("o limite {} não cobre as bandas desta faixa").format(curva.nome)]
        pior = int(np.nanargmin(m))
        texto = self.tr("{}: {} de {} acima do limite, a pior margem {} dB em {}").format(
            curva.nome,
            lim.passam(m),
            quantos(avaliadas, self.tr("{} banda"), self.tr("{} bandas")),
            decimal(f"{m[pior]:+.1f}"),
            formatar_si(self.resultado.bandas.centros_hz[pior], "Hz", 5),
        )
        if not curva.fonte:
            texto += self.tr(" (a curva não diz a fonte dos valores)")
        return [texto]


class VistaDeEspectrograma(VistaLigada):
    nome_da_conta = "Espectrograma"
    opcoes_do_desenho = ("crista",)  # a crista sai do espectrograma pronto

    cristaPedida = Signal(object)  # esta vista: a crista vira uma fonte do projeto

    def _montar_conteudo(self, coluna: QVBoxLayout) -> None:
        self.setObjectName("vista_espectrograma")
        self.resolucao = CampoComUnidade("Hz", 200.0, minimo=1e-3, digitos=4)
        self.resolucao.setObjectName("resolucao_espectrograma")
        self.resolucao.setToolTip(self.tr("A resolução em frequência de cada segmento"))
        self.resolucao.setMaximumWidth(90)
        self.resolucao.valorMudou.connect(lambda v: self._mudar(resolucao_hz=v))
        self.faixa = CampoComUnidade("dB", 80.0, minimo=1.0, digitos=3)
        self.faixa.setObjectName("faixa_dinamica")
        self.faixa.setToolTip(self.tr("A faixa dinâmica do mapa de cores, abaixo do nível mais alto à vista"))
        self.faixa.setMaximumWidth(80)
        self.faixa.valorMudou.connect(lambda v: self._mudar(faixa_dinamica_db=v))
        self.barra.adicionar_escolha(QLabel(self.tr("Resolução")))
        self.barra.adicionar_escolha(self.resolucao)
        self.barra.adicionar_escolha(QLabel(self.tr("Faixa")))
        self.barra.adicionar_escolha(self.faixa)
        self.grafico = self._novo_grafico()
        self.grafico.setObjectName("mapa_espectrograma")
        self.grafico.setLabel("left", self.tr("frequência"), units="Hz")
        self.imagem, self.barra_de_cores = _imagem_com_barra(self.grafico, "dB")
        self._topos: np.ndarray | None = None  # o nível mais alto de cada frequência
        self.grafico.getViewBox().sigYRangeChanged.connect(self._por_as_cores)
        self.crista = CristaNoMapa(self)
        self.crista.mudou.connect(self._crista_mudou)
        self.acao_crista = self.barra.opcao_exibir(
            self.tr("Seguir a crista"),
            "exibir_crista",
            self.tr(
                "O caminho da emissão mais forte no tempo, na faixa de frequências à vista: dê zoom na emissão antes de ligar"
            ),
        )
        self.acao_crista.toggled.connect(self.crista.ligar)
        coluna.addWidget(self.crista)
        coluna.addWidget(self.grafico, 1)

    def _mostrar_opcoes_proprias(self) -> None:
        self.resolucao.definir_valor(self.opcoes.resolucao_hz)
        self.faixa.definir_valor(self.opcoes.faixa_dinamica_db)
        self.acao_crista.blockSignals(True)
        self.acao_crista.setChecked(self.opcoes.crista is not None)
        self.acao_crista.blockSignals(False)
        self.crista.mostrar()
        if self.resultado is not None:
            self._desenhar()

    def _conta(self, trecho, progresso, cancelado):
        return esp.espectrograma_do_trecho(trecho, self.opcoes.parametros, progresso=progresso, cancelado=cancelado)

    def _passo_do_cursor(self) -> float:
        e = self.resultado
        return float(e.tempos_s[1] - e.tempos_s[0]) if e is not None and len(e.tempos_s) > 1 else 0.0

    def _crista_mudou(self) -> None:
        if self.cursores.ligados:
            self.emitir_regiao()

    def soltar(self) -> None:
        self.crista.soltar()
        super().soltar()

    def medidas(self) -> MedidasDaVista | None:
        """Os instantes dos cursores e, com a crista ligada, a frequência e o RMS da emissão em cada um."""
        base = super().medidas()
        if base is None or self.cursores.posicoes is None:
            return base
        um, outro = (self.crista.no_instante(t) for t in self.cursores.posicoes)
        if um is None or outro is None:
            return base
        (f1, v1), (f2, v2) = um, outro
        unidade = self.traco_unidade()
        linhas = tuple(
            LinhaDaTabela(self.traco, (formatar_si(a, u, 5), formatar_si(b, u, 5), formatar_si(b - a, u, 5)))
            for a, b, u in ((f1, f2, "Hz"), (v1, v2, unidade))
        )
        planilha = base.planilha + "".join(
            "\t".join([nome, *(numero_para_planilha(v) for v in (a, b, b - a))]) + "\n"
            for nome, a, b in (("f (Hz)", f1, f2), (f"RMS ({unidade})", v1, v2))
        )
        return MedidasDaVista(base.resumo, ("C1", "C2", self.tr("Δ")), linhas, planilha)

    def _desenhar(self) -> None:
        e = self.resultado
        if e is None:
            self.imagem.clear()
            self.crista.mostrar()
            return
        self.imagem.setImage(e.db, autoLevels=False)
        self._topos = np.fmax.reduce(e.db, axis=0)  # um trecho marcado como ruim é um vazio (NaN)
        self._por_as_cores()
        passo = float(e.tempos_s[1] - e.tempos_s[0]) if len(e.tempos_s) > 1 else 1.0 / e.taxa_hz
        resolucao = float(e.freqs_hz[1] - e.freqs_hz[0]) if len(e.freqs_hz) > 1 else 1.0
        t0 = self._tempo_do_trecho() + float(e.tempos_s[0]) - passo / 2
        self.imagem.setRect(QRectF(t0, -resolucao / 2, passo * len(e.tempos_s), resolucao * len(e.freqs_hz)))
        self._ligar_o_tempo(self.grafico.getViewBox())
        self.crista.mostrar()

    def _por_as_cores(self, *_) -> None:
        """As cores vão do nível mais alto **à vista** para baixo: com zoom numa emissão, a rede (60 dB acima dela) não a deixa
        toda da cor do fundo."""
        e = self.resultado
        if e is None or self._topos is None or len(self._topos) != len(e.freqs_hz):
            return
        a, b = np.searchsorted(e.freqs_hz, self.grafico.getViewBox().viewRange()[1])
        a = max(0, min(int(a) - 1, len(self._topos) - 1))
        topo = float(np.nanmax(self._topos[a : max(int(b), a + 1)]))
        self.barra_de_cores.setLevels((topo - float(self.opcoes.faixa_dinamica_db), topo))

    def _descricao(self) -> list[str]:
        e = self.resultado
        if e is None:
            return []
        passo = e.tempos_s[1] - e.tempos_s[0] if len(e.tempos_s) > 1 else math.nan
        return [
            self.tr("{} colunas de {} × {} frequências (resolução {}, janela {})").format(
                formatar_campo(len(e.tempos_s), "d"),
                formatar_si(passo, "s", 3),
                formatar_campo(len(e.freqs_hz), "d"),
                formatar_si(e.freqs_hz[1] - e.freqs_hz[0], "Hz", 3),
                idioma.t(e.rotulo_janela),
            ),
            *self.crista.descricao(),
        ]


class VistaDeHarmonicos(VistaLigada):
    nome_da_conta = "Harmônicos"
    unidade_x = ""  # a ordem harmônica
    GRANDEZAS = ("subgrupo", "grupo", "componente")

    def _montar_conteudo(self, coluna: QVBoxLayout) -> None:
        self.setObjectName("vista_harmonicos")
        self.grandeza = Segmentado([self.tr("Subgrupo"), self.tr("Grupo"), self.tr("Componente")])
        self.grandeza.setToolTip(
            self.tr(
                "Subgrupo: o harmônico e os bins a até 5 Hz dele (a IEC 61000-4-30 classe A). "
                "Grupo: também o conteúdo entre harmônicos. Componente: só o bin"
            )
        )
        self.grandeza.escolhaMudou.connect(lambda i: self._mudar(grandeza=self.GRANDEZAS[i]))
        self.escala = Segmentado(["% h1", "RMS"])
        self.escala.escolhaMudou.connect(lambda i: self._mudar(escala=("pct", "rms")[i]))
        self.ordem = QSpinBox()
        self.ordem.setObjectName("ordem_maxima")
        self.ordem.setRange(2, 200)
        self.ordem.setKeyboardTracking(False)
        self.ordem.setToolTip(self.tr("A última ordem calculada (a IEC 61000-4-7 define o THD até a 40ª)"))
        self.ordem.valueChanged.connect(lambda v: self._mudar(ordem_maxima=int(v)))
        for w in (self.grandeza, self.escala, QLabel(self.tr("Até a ordem")), self.ordem):
            self.barra.adicionar_escolha(w)
        self.grafico = self._novo_grafico()
        self.grafico.setObjectName("barras_harmonicos")
        self.grafico.setLabel("bottom", self.tr("ordem"))
        self.grafico.showGrid(x=False, y=True, alpha=0.15)
        self.barras = pg.BarGraphItem(x=[], height=[], width=0.7)
        self._rotulo_desenhado: str | None = None  # o do eixo Y no último desenho (outro: a vista se ajusta)
        self.grafico.addItem(self.barras)
        self.tabela = QTableWidget(0, 7)
        self.tabela.setObjectName("tabela_harmonicos")
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.verticalHeader().hide()
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        divisor = QSplitter(Qt.Orientation.Vertical)
        divisor.addWidget(self.grafico)
        divisor.addWidget(self.tabela)
        divisor.setSizes([360, 260])
        coluna.addWidget(divisor, 1)

    def _mostrar_opcoes_proprias(self) -> None:
        o = self.opcoes
        for seg, indice in (
            (self.grandeza, self.GRANDEZAS.index(o.grandeza)),
            (self.escala, ("pct", "rms").index(o.escala)),
        ):
            seg.blockSignals(True)
            seg.escolher(indice)
            seg.blockSignals(False)
        self.ordem.blockSignals(True)
        self.ordem.setValue(o.ordem_maxima)
        self.ordem.blockSignals(False)
        if self.resultado is not None:
            self._desenhar()

    def _conta(self, trecho, progresso, cancelado):
        return esp.harmonicos_do_trecho(trecho, self.opcoes.parametros)

    def _passo_do_cursor(self) -> float:
        return 1.0  # uma ordem

    def medidas(self) -> MedidasDaVista | None:
        """As ordens de C1 e de C2 (a barra mais perto de cada um) e o valor das barras, na grandeza e na escala da
        vista."""
        if self.cursores.posicoes is None or self.resultado is None:
            return None
        ordens, alturas = self.valores()
        if not len(ordens):
            return None
        indices = [int(np.argmin(np.abs(ordens - c))) for c in self.cursores.posicoes]
        h1, h2 = (int(ordens[i]) for i in indices)
        v1, v2 = (float(alturas[i]) for i in indices)
        unidade = "%" if self.opcoes.escala == "pct" else self.traco_unidade()

        def texto(v):
            return decimal(f"{v:.4f} %") if unidade == "%" else formatar_si(v, unidade, 5)

        resumo = self.tr("Cursores: ordem {} → ordem {} · Δ {} ordens").format(h1, h2, h2 - h1)
        colunas = (self.tr("Ordem {}").format(h1), self.tr("Ordem {}").format(h2), self.tr("Δ"))
        linha = LinhaDaTabela(self.traco, (texto(v1), texto(v2), texto(v2 - v1)))
        planilha = (
            "\t".join(["Traço", "Unidade", "Ordem C1", "Ordem C2", "Valor C1", "Valor C2", "Δ"])
            + "\n"
            + "\t".join(
                [
                    self.traco_da_conta.nome,
                    unidade,
                    str(h1),
                    str(h2),
                    numero_para_planilha(v1),
                    numero_para_planilha(v2),
                    numero_para_planilha(v2 - v1),
                ]
            )
            + "\n"
        )
        return MedidasDaVista(resumo, colunas, (linha,), planilha)

    def valores(self) -> tuple[np.ndarray, np.ndarray]:
        """As ordens 2 em diante e a altura das barras, na grandeza e na escala escolhidas."""
        tab = self.resultado.tabela
        campo = {"subgrupo": "rms_subgrupo", "grupo": "rms_grupo", "componente": "rms"}[self.opcoes.grandeza]
        base = getattr(tab.harmonicos[0], campo)
        ordens = np.array([h.ordem for h in tab.harmonicos[1:]], dtype=float)
        rms = np.array([getattr(h, campo) for h in tab.harmonicos[1:]])
        return ordens, (100.0 * rms / base if self.opcoes.escala == "pct" else rms)

    def _desenhar(self) -> None:
        if self.resultado is None:
            self.barras.setOpts(x=[], height=[])
            self.tabela.setRowCount(0)
            return
        t = aparencia().tema
        cor = QColor(cor_da_receita(self.traco_da_conta.receita, t))
        ordens, alturas = self.valores()
        self.barras.setOpts(x=ordens, height=alturas, width=0.7, brush=cor, pen=pg.mkPen(None))
        unidade = self.traco_unidade()
        rotulo = (
            self.tr("% da fundamental") if self.opcoes.escala == "pct" else self.tr("valor RMS ({})").format(unidade)
        )
        # A vista fica onde o usuário a pôs (outra grandeza, outra ordem máxima, outro trecho); ela se ajusta só no
        # primeiro desenho e quando o eixo Y passa a medir outra coisa (% ou o valor RMS).
        ajustar = rotulo != self._rotulo_desenhado
        self._rotulo_desenhado = rotulo
        self.grafico.setLabel("left", rotulo)
        tab = self.resultado.tabela
        self.tabela.setHorizontalHeaderLabels(
            ["h", "f", "RMS", self.tr("subgrupo"), self.tr("grupo"), "% h1", self.tr("fase (°)")]
        )
        self.tabela.setRowCount(len(tab.harmonicos))
        for k, h in enumerate(tab.harmonicos):
            textos = [
                str(h.ordem),
                formatar_medida(h.frequencia_hz, "Hz", 6),
                formatar_medida(h.rms, unidade, 5),
                formatar_medida(h.rms_subgrupo, unidade, 5),
                formatar_medida(h.rms_grupo, unidade, 5),
                decimal(f"{h.pct_fundamental:.4f}"),
                decimal(f"{h.fase_graus:.2f}"),
            ]
            for c, texto in enumerate(textos):
                self.tabela.setItem(k, c, celula(texto))
        if ajustar:
            self.grafico.getViewBox().autoRange(padding=0.02)

    def _descricao(self) -> list[str]:
        if self.resultado is None:
            return []
        tab = self.resultado.tabela
        poucos = [self.tr("⚠ poucos ciclos: a f₁ e os harmônicos ficam imprecisos; mostre pelo menos 200 ms")]
        return [
            *(poucos if tab.n_ciclos < api.CICLOS_CONFIAVEIS else ()),
            f"f₁ = {formatar_si(tab.f0_hz, 'Hz', 7)}",
            quantos(tab.n_ciclos, self.tr("{} ciclo"), self.tr("{} ciclos")) + self.tr(" (janela retangular síncrona)"),
            self.tr("THDS {} % · THDG {} % · THD {} % (até a ordem {})").format(
                decimal(f"{tab.thds_pct:.4f}"),
                decimal(f"{tab.thdg_pct:.4f}"),
                decimal(f"{tab.thd_pct:.4f}"),
                tab.harmonicos[-1].ordem,
            ),
        ]
