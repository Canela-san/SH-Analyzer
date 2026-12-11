"""Os pedidos da vista de tempo à cadeia: os dados de cada traço na janela, as prévias, as pirâmides, a materialização e o tempo próprio de cada traço.

Um mixin da ``VistaDeTempo`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pyqtgraph as pg
from shiboken6 import isValid

from ....dados.piramide import Piramide
from ....graficos.escalas import Afim
from ....modelo.objetos import FonteDoProjeto, Traco
from ....servicos.materializar import LIMITE_DA_PREVIA, EstadoDaMaterializacao, Previa
from ....tema.aplicar import aparencia
from ....tema.tokens import cor_do_traco
from .comuns import FOLGA_DA_PREVIA

if TYPE_CHECKING:
    from ..vista_tempo import VistaDeTempo


class PedidosDaVistaDeTempo:
    def _dados(
        self: VistaDeTempo, traco: Traco, estado: EstadoDaMaterializacao | None
    ) -> tuple[Piramide, np.ndarray, int]:
        """O que desenhar do traço: o canal, a materialização pronta, o começo já feito ou a prévia (a que cobre a
        janela visível primeiro); nada, se ainda não há nada (nunca o canal cru no lugar do transformado)."""
        fonte, r = self._fonte_do(traco), traco.receita
        assert fonte is not None  # um traço desenhado tem a captura aberta
        if estado is None:
            assert fonte.piramides is not None
            return fonte.piramides[fonte.posicao_do_canal(r.canal)], fonte.canal(r.canal).amostras, 0
        if estado.pronta is not None:
            return estado.pronta.piramide, estado.pronta.amostras, 0
        janela = self._janela_do_traco(traco)
        previa = self._previas.get(traco)
        parcial = None
        if estado.parcial is not None:
            amostras, piramide = estado.parcial
            parcial = (piramide, amostras[: piramide.n_amostras], 0)
        cobre_parcial = parcial is not None and janela is not None and parcial[0].n_amostras >= janela[1]
        cobre_previa = (
            previa is not None and janela is not None and previa.inicio <= janela[0] and previa.fim >= janela[1]
        )
        if cobre_parcial and parcial is not None:
            return parcial
        if cobre_previa and previa is not None:
            return previa.piramide, previa.amostras, previa.inicio
        if parcial is not None:
            return parcial
        if previa is not None:
            return previa.piramide, previa.amostras, previa.inicio
        return Piramide(0, np.dtype(np.float64), ()), np.empty(0, np.float64), 0

    def _atualizar_dados(self: VistaDeTempo, traco: Traco) -> None:
        item = self.itens.get(traco)
        if item is None or not isValid(item):
            return
        dados = self._dados(traco, self.materializacoes.estado_de(traco))
        if dados[0] is not item.dados[0]:
            item.definir_dados(*dados)
            if traco in self._ajustar_y_de and dados[0].n_amostras:
                self._ajustar_y_de.discard(traco)
                self._ajustar_y(self.faixa_de(traco))
            elif traco in self._conferir_y_de:
                self._conferir_y(traco, item)

    def _faixa_com_dados(self: VistaDeTempo, faixa: pg.PlotItem) -> bool:
        caixa = faixa.getViewBox()
        return any(i.getViewBox() is caixa and i.dados[0].n_amostras for i in self.itens.values())

    def _pedir_previas(self: VistaDeTempo) -> None:
        """A prévia da janela visível (com folga) de cada traço que ainda não ficou pronto e que a prévia atual e o
        começo materializado não cobrem."""
        if not isValid(self):
            return
        for traco in list(self.itens):
            estado = self.materializacoes.estado_de(traco)
            janela = self._janela_do_traco(traco)
            if estado is None or estado.pronta is not None or janela is None or estado.erro:
                continue
            previa = self._previas.get(traco)
            if previa is not None and previa.inicio <= janela[0] and previa.fim >= janela[1]:
                continue
            if estado.parcial is not None and estado.parcial[1].n_amostras >= janela[1]:
                continue
            largura = janela[1] - janela[0]
            if largura > LIMITE_DA_PREVIA:
                continue
            folga = int(min(FOLGA_DA_PREVIA * largura, (LIMITE_DA_PREVIA - largura) / 2))
            r, fonte = traco.receita, self._fonte_do(traco)
            assert fonte is not None
            self.materializacoes.previa(
                traco,
                fonte,
                r.canal,
                r.cadeia,
                janela[0] - folga,
                janela[1] + folga,
                lambda p, erro, t=traco: self._previa_chegou(t, p, erro),
            )

    def _previa_chegou(self: VistaDeTempo, traco: Traco, previa: Previa | None, erro: str) -> None:
        if not isValid(self) or traco not in self.itens:
            return
        estado = self.materializacoes.estado_de(traco)
        if estado is None or estado.pronta is not None:
            return
        if previa is None:
            chip = self.chips.get(traco)
            if chip is not None:
                chip.definir(avisos=self._avisos(traco, erro))
            return
        self._previas[traco] = previa
        self._atualizar_dados(traco)

    def _materializacao_mudou(self: VistaDeTempo, estado: EstadoDaMaterializacao) -> None:
        if not isValid(self):
            return
        if estado.pronta is not None:
            self.anotacoes.refazer_as_medidas()  # a média do canal pode ter chegado
        for traco in [t for t in self.itens if self.materializacoes.estado_de(t) is estado]:
            if estado.pronta is not None:
                self._previas.pop(traco, None)
            self._atualizar_dados(traco)
            chip = self.chips.get(traco)
            if chip is not None:
                chip.definir(progresso=estado.progresso, resumo=self._resumo(traco), avisos=self._avisos(traco))
            if estado.pronta is not None and traco is next(iter(self.vista.tracos), None):
                self._refazer_minimapa()

    def _piramide_chegou(self: VistaDeTempo, fonte: FonteDoProjeto) -> None:
        if isValid(self):
            self.reconstruir(ajustar=not self.itens)

    def _estado_da_fonte(self: VistaDeTempo, fonte: FonteDoProjeto) -> None:
        """A pirâmide andou, ou a integridade foi conferida."""
        if not isValid(self):
            return
        for traco, chip in self.chips.items():
            if traco.receita.fonte == fonte.id:
                progresso = fonte.progresso_da_piramide
                if progresso is None:
                    estado = self.materializacoes.estado_de(traco)
                    progresso = estado.progresso if estado is not None else None
                chip.definir(progresso=progresso, avisos=self._avisos(traco))

    # ------------------------------------------------------------------ o modelo mudou

    def _estrutura_mudou(self: VistaDeTempo, *_) -> None:
        self.reconstruir(ajustar=not self.itens)

    def _janela_do_traco(self: VistaDeTempo, traco: Traco) -> tuple[int, int] | None:
        """A janela visível em amostras do canal do traço."""
        janela = self.janela_de_tempo()
        fonte = self._fonte_do(traco)
        if janela is None or fonte is None:
            return None
        r = traco.receita
        canal = fonte.canal(r.canal)
        n = len(canal.amostras)
        inicio, fim = self.regiao_do_traco(traco, *janela)
        i0 = int(max(0, (inicio - r.deslocamento_s) * canal.taxa_hz))
        i1 = int(min(n, (fim - r.deslocamento_s) * canal.taxa_hz + 2))
        return (i0, max(i0, i1))

    def _afim(self: VistaDeTempo, traco: Traco) -> tuple[float, float]:
        """A conversão do eixo y: do código do ADC (o canal cru) ou da unidade física (o traço materializado)."""
        r = traco.receita
        if self.materializacoes.estado_de(traco) is not None:
            return r.afim(1.0, 0.0)
        fonte = self._fonte_do(traco)
        assert fonte is not None
        canal = fonte.canal(r.canal)
        return r.afim(canal.escala, canal.deslocamento)

    def _tempo_de(self: VistaDeTempo, traco: Traco | None) -> Afim:
        estado = self.escala_de(traco) if traco is not None else None
        return estado[0].x if estado is not None else Afim()

    def tem_tempo_proprio(self: VistaDeTempo, traco: Traco) -> bool:
        return not self._tempo_de(traco).comum

    def regiao_do_traco(self: VistaDeTempo, traco: Traco, inicio: float, fim: float) -> tuple[float, float]:
        """A região ``[inicio, fim]`` da vista (s) no tempo do traço: a mesma, sem tempo próprio; com ele, o trecho do
        traço que aparece entre ``inicio`` e ``fim`` na tela (o que as medidas e o espectro dele usam)."""
        x = self._tempo_de(traco)
        if x.comum:
            return inicio, fim
        a, b = x.no_traco(inicio), x.no_traco(fim)
        return min(a, b), max(a, b)

    def regioes_proprias(self: VistaDeTempo, inicio: float, fim: float) -> dict[Traco, tuple[float, float]]:
        """A região de cada traço de tempo próprio (os outros medem a da vista)."""
        return {t: self.regiao_do_traco(t, inicio, fim) for t in self.vista.tracos if self.tem_tempo_proprio(t)}

    def _referencia_do_tempo(self: VistaDeTempo) -> Traco | None:
        """O traço que o eixo do tempo mostra: o último selecionado nesta vista."""
        selecionados = self._tracos_selecionados_aqui()
        return selecionados[-1] if selecionados else None

    def _converter_o_tempo(self: VistaDeTempo) -> None:
        """O eixo do tempo (e a grade de cada faixa) nos tempos do traço de referência, se ele tem o seu; o rótulo
        então na cor dele."""
        if not isValid(self) or not self.faixas:
            return
        referencia = self._referencia_do_tempo()
        x = self._tempo_de(referencia)
        for faixa in self.faixas.values():
            faixa.getAxis("bottom").definir_conversao(x.k, x.c)
        ultima = self.faixas[max(self.faixas)]
        cor = None if x.comum or referencia is None else cor_do_traco(referencia.receita.cor, aparencia().tema)[0]
        rotulo = (self.tr("tempo"), "s", cor)
        if ultima.rotulo_x != rotulo:
            ultima.rotulo_x = rotulo
            ultima.getAxis("bottom").definir_rotulo(*rotulo)

    @property
    def tem_dados(self: VistaDeTempo) -> bool:
        return bool(self.itens)
