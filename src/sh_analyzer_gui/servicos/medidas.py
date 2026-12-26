"""As medidas da região (docs/gui-plan.md, 3.4 e 9.4): de cada traço visível de uma vista, entre os cursores ou na
janela de tempo, calculadas **das amostras** pela ``api`` (``medir_regiao``), nunca do desenho.

Num traço com transformações, as medidas são as do sinal transformado, o mesmo que a tela mostra: a cadeia roda na
região com a margem dela (``Cadeia.previa``), em ``float64`` a partir das amostras do ADC, e a ``api`` mede o
resultado (``medir_sinal``). Longe das bordas da captura, é o traço inteiro transformado (``dados/cadeia.py``).

Um traço com o tempo próprio (a escala destravada, ``graficos/escalas.py``) mede o trecho **dele** que aparece na
região da tela (``PedidoDeMedida.por_traco``), e a medida guarda esse trecho (``MedidaDoTraco.inicio_s``/``fim_s``).

Em segundo plano (uma região grande leva o filtro da fundamental): cada pedido cancela o anterior, e só o resultado
do mais recente chega (``prontas``). **Um traço transformado numa região maior que a prévia** (:data:`LIMITE_DA_PREVIA
<sh_analyzer_gui.servicos.materializar.LIMITE_DA_PREVIA>`) faz a conta do tamanho da materialização dele: o pedido
vai para a fila das pesadas (``GerenciadorDeTarefas``) e espera a vez, em vez de disputar o GIL com ela e com a
interface (o desenho engasgava). Até lá, a tabela fica com as medidas anteriores, e o resumo diz de que região são. Uma região com mais de :data:`LIMITE_DE_AMOSTRAS` amostras não é medida (a
conta leria tudo para a memória): a tabela diz para aproximar o zoom ou usar os cursores.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import supraharmonicos.api as api
from PySide6.QtCore import QObject, Signal
from supraharmonicos.api import ErroSHAN, MedidasDaRegiao, medir_sinal

from ..dados import incerteza as inc
from ..dados import materializacao as mat
from ..idioma import N_
from ..modelo.objetos import Projeto, Traco, Vista
from .materializar import LIMITE_DA_PREVIA
from .tarefas import GerenciadorDeTarefas, Tarefa

LIMITE_DE_AMOSTRAS = 20_000_000
LIMITE_DA_F1_NA_JANELA = 1_000_000
"""Sem os cursores (a janela visível, medida a cada parada do zoom), a f1 só até este tamanho: ela é a conta cara
(~1 s a cada 4 M amostras, segurando o GIL aos pedaços) e rodaria a cada zoom. Entre os cursores, vale o limite
geral."""
AVISO_DA_F1 = N_("f₁ calculada até 1 M amostras na janela visível: aproxime o zoom ou use os cursores")


@dataclass(frozen=True)
class MedidaDoTraco:
    traco: Traco
    inicio_s: float
    fim_s: float
    medidas: MedidasDaRegiao | None
    erro: str = ""
    delta_y: float | None = None  # o valor no cursor 2 menos o do cursor 1 (só com os cursores)
    unidade: str = ""
    ruins: int = 0  # quantos trechos marcados como ruins a região tem (as medidas são das outras amostras)
    incertezas: inc.Incertezas = inc.Incertezas()  # o orçamento de cada medida (CIE-02), ou por que não há


@dataclass(frozen=True)
class CiclosMedidos:
    """Os cursores em ``n`` ciclos da onda de ``traco``: a frequência que eles dão, a incerteza padrão do ruído dela
    (``None``: poucos ciclos para dizer) e a fase dos outros traços em relação a ele, em graus."""

    traco: Traco
    n: int
    f_hz: float
    u_hz: float | None = None
    fases: Mapping[Traco, float] = field(default_factory=dict)


@dataclass(frozen=True)
class PedidoDeMedida:
    """A região da vista (s) e, dos traços com o tempo próprio, a região de cada um no tempo dele."""

    vista: Vista
    inicio_s: float
    fim_s: float
    dos_cursores: bool
    por_traco: Mapping[Traco, tuple[float, float]] = field(default_factory=dict)
    ciclos: CiclosMedidos | None = None

    def regiao_de(self, traco: Traco) -> tuple[float, float]:
        return self.por_traco.get(traco, (self.inicio_s, self.fim_s))


def _indice(t: float, t0: float, taxa: float, n: int) -> int:
    return int(min(max(round((t - t0) * taxa), 0), n))


@dataclass(frozen=True)
class _Plano:
    """Uma região a medir num traço: as amostras ``[i0, i1)`` das ``n`` do canal dele. :meth:`medir` roda na thread de
    trabalho."""

    traco: Traco
    captura: Any
    regiao: tuple[float, float]
    i0: int
    i1: int
    n: int
    unidade: str
    contexto: Any
    ruins: Any
    dos_cursores: bool

    def medir(self) -> MedidaDoTraco:
        captura, r, ctx, i0, i1 = self.captura, self.traco.receita, self.contexto, self.i0, self.i1
        erro, medidas, delta = "", None, None
        if i1 - i0 > LIMITE_DE_AMOSTRAS:
            erro = f"região grande demais ({i1 - i0} amostras): aproxime o zoom ou use os cursores"
        else:
            com_f1 = self.dos_cursores or i1 - i0 <= LIMITE_DA_F1_NA_JANELA
            try:
                medidas = _medir_a_regiao(captura, r, i0, i1, ctx, self.ruins, com_f1)
            except ErroSHAN as e:
                erro = str(e)
        if self.dos_cursores and self.n > 0:
            pontos = medir_pontos(captura, r, (min(i0, self.n - 1), min(i1, self.n - 1)), ctx, self.n)
            delta = pontos[1] - pontos[0]
        ambito = (len(self.ruins), _incertezas(captura, r, ctx, medidas, delta))
        return MedidaDoTraco(self.traco, *self.regiao, medidas, erro, delta, self.unidade, *ambito)


class ServicoDeMedidas(QObject):
    """``prontas(pedido, medidas)``: as medidas do pedido mais recente, uma por traço visível."""

    prontas = Signal(object, object)

    def __init__(self, tarefas: GerenciadorDeTarefas, parent: QObject | None = None, materializacoes=None):
        super().__init__(parent)
        self.tarefas = tarefas
        self.materializacoes = materializacoes  # o contexto das cadeias (a média do canal), se houver
        self._atual: Tarefa | None = None
        self._pedido: PedidoDeMedida | None = None

    def esquecer(self) -> None:
        """O pedido em curso não vale mais: a aba dele não é a da frente, ou o projeto é outro."""
        if self._atual is not None:
            self._atual.cancelar()
            self._atual = None

    def _plano(self, projeto: Projeto, pedido: PedidoDeMedida, traco: Traco) -> _Plano | None:
        """O que medir no ``traco`` (``None``: escondido, ou sem a captura)."""
        r = traco.receita
        if not r.visivel:
            return None
        try:
            fonte = projeto.fonte(r.fonte)
        except KeyError:
            return None
        if fonte.esta_ausente:
            return None
        canal = fonte.canal(r.canal)
        n, regiao = len(canal.amostras), pedido.regiao_de(traco)
        i0, i1 = (_indice(t, r.deslocamento_s, canal.taxa_hz, n) for t in regiao)
        ruins = api.trechos_ruins.dentro(fonte.ruins_do_canal(r.canal), i0, i1)
        unidade, contexto = r.unidade_de(canal.unidade), self._contexto(fonte, r)
        return _Plano(traco, fonte.captura, regiao, i0, i1, n, unidade, contexto, ruins, pedido.dos_cursores)

    def medir(self, projeto: Projeto, pedido: PedidoDeMedida) -> Tarefa | None:
        self.esquecer()
        self._pedido = pedido
        planos = [p for t in pedido.vista.tracos if (p := self._plano(projeto, pedido, t)) is not None]
        if not planos:
            self._atual = None
            self.prontas.emit(pedido, [])
            return None

        def medir_todos(progresso, cancelado):
            resultados = []
            for k, plano in enumerate(planos):
                if cancelado():
                    return None
                resultados.append(plano.medir())
                progresso((k + 1) / len(planos))
            return resultados

        pesada = any(p.contexto is not None and p.i1 - p.i0 > LIMITE_DA_PREVIA for p in planos)
        tarefa = self.tarefas.iniciar(
            "Medidas", medir_todos, "medidas", mostrar=False, pesada=pesada, ao_terminar=self._terminou
        )
        self._atual = tarefa
        return tarefa

    def _contexto(self, fonte, receita):
        """O contexto da cadeia do traço, ou None sem cadeia (as medidas do canal como ele é)."""
        if receita.cadeia.vazia:
            return None
        if self.materializacoes is not None:
            return self.materializacoes.contexto(fonte, receita.canal)
        return mat.contexto_do_canal(fonte.canal(receita.canal), captura=fonte.captura)

    def _terminou(self, tarefa: Tarefa) -> None:
        if tarefa is not self._atual:
            return  # um pedido antigo: o mais recente vale
        self._atual = None
        if tarefa.estado == "concluida" and tarefa.resultado is not None:
            self.prontas.emit(self._pedido, tarefa.resultado)


def _incertezas(captura, receita, ctx, medidas: MedidasDaRegiao | None, delta: float | None) -> inc.Incertezas:
    if medidas is None:
        return inc.Incertezas()
    cadeia, motivo = inc.cadeia_de_medida(captura, receita.canal, receita.cadeia, ctx, receita.ganho, receita.offset)
    if cadeia is None:
        return inc.Incertezas(motivo=motivo)
    return replace(inc.das_medidas(cadeia, medidas, delta), relogio=cadeia.adc.relogio)


def _medir_a_regiao(captura, receita, i0: int, i1: int, ctx, ruins, com_f1: bool) -> MedidasDaRegiao:
    """As medidas do traço em ``[i0, i1)``. Sem os trechos marcados como ruins: de todas as amostras boas, e a f₁, que
    precisa de um sinal contínuo, da maior parte boa."""
    if ctx is None:
        taxa = captura.canal(receita.canal).taxa_hz
        sinal = api.sinal_do_canal(captura, receita.canal, i0, i1)
    else:
        taxa, n = ctx.taxa_hz, len(captura.canal(receita.canal).amostras)
        sinal = receita.cadeia.previa(mat.leitor_do_canal(captura, receita.canal), n, i0, i1, ctx).valores
    partes = [sinal[a - i0 : b - i0] * receita.ganho + receita.offset for a, b in api.trechos_ruins.fora(ruins, i0, i1)]
    if not partes:
        raise ErroSHAN("a região inteira está marcada como ruim")
    if len(partes) == 1:
        medidas = medir_sinal(partes[0], taxa, fundamental=com_f1)
    else:
        medidas = medir_sinal(np.concatenate(partes), taxa, fundamental=False)
        if com_f1:
            da_maior = medir_sinal(max(partes, key=len), taxa)
            medidas = replace(medidas, f1_hz=da_maior.f1_hz, problema_f1=da_maior.problema_f1)
    return medidas if com_f1 else replace(medidas, problema_f1=AVISO_DA_F1)


def medir_pontos(captura, receita, indices, contexto=None, n_amostras: int | None = None) -> list[float]:
    """O valor do traço (com a cadeia, o ganho e o offset) em cada amostra de ``indices``."""
    from supraharmonicos.api import sinal_do_canal

    def valor(i: int) -> float:
        if contexto is None:
            return float(sinal_do_canal(captura, receita.canal, i, i + 1)[0])
        return float(
            receita.cadeia.previa(mat.leitor_do_canal(captura, receita.canal), n_amostras, i, i + 1, contexto).valores[
                0
            ]
        )

    return [valor(i) * receita.ganho + receita.offset if i >= 0 else math.nan for i in indices]


def valores_no_trecho(fonte, receita, inicio: float, fim: float, contexto=None):
    """Os valores do traço (com a cadeia, o ganho e o offset) entre ``inicio`` e ``fim`` (s, no tempo da vista, com
    o deslocamento do traço), o tempo na vista da primeira amostra e a taxa: ``(valores, t0, taxa)``. ``contexto``:
    o da cadeia (``None`` sem cadeia). A primeira amostra é a que está em ``inicio`` ou logo depois, e a última a que
    está em ``fim`` ou logo antes; fora da captura, o trecho encolhe (pode ficar vazio)."""
    from supraharmonicos.api import sinal_do_canal

    canal = fonte.canal(receita.canal)
    n, taxa, deslocamento = len(canal.amostras), canal.taxa_hz, receita.deslocamento_s
    i0 = min(max(math.ceil((inicio - deslocamento) * taxa - 1e-9), 0), n)
    i1 = min(max(math.floor((fim - deslocamento) * taxa + 1e-9) + 1, i0), n)
    captura = fonte.captura
    if contexto is None or receita.cadeia.vazia:
        valores = sinal_do_canal(captura, receita.canal, i0, i1)
    else:
        valores = receita.cadeia.previa(mat.leitor_do_canal(captura, receita.canal), n, i0, i1, contexto).valores
    return valores * receita.ganho + receita.offset, deslocamento + i0 / taxa, taxa
