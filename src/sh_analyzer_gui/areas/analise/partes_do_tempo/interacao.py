"""A interação da vista de tempo: os cursores, a régua, as anotações medidas, o teclado, o clique e o arrasto, a seleção e o histórico do zoom.

Um mixin da ``VistaDeTempo`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import math
from typing import TYPE_CHECKING, cast

import pyqtgraph as pg
from PySide6.QtCore import QPointF, Qt
from shiboken6 import isValid
from supraharmonicos.api import ErroSHAN, trechos_ruins

from ....componentes.numeros import formatar_si
from ....dados.medida_da_anotacao import LIMITE_DE_AMOSTRAS as LIMITE_DA_MEDIDA
from ....dados.medida_da_anotacao import ValorDaMedida, medir
from ....graficos.clique import mais_perto
from ....graficos.faixa import CaixaDaFaixa
from ....graficos.ferramentas import Leitura, leitura_do_traco
from ....graficos.traco_lod import altura_do_traco
from ....modelo.comandos import MudarTracos
from ....modelo.objetos import FonteDoProjeto, Traco
from ....servicos.medidas import valores_no_trecho
from ....tema.aplicar import aparencia
from ....tema.tokens import cor_da_receita
from ..medidas import texto_dos_ciclos
from .comuns import DA_COR, MAXIMO_DO_HISTORICO

if TYPE_CHECKING:
    from ....dados.recorte import TrechoRecortado
    from ..vista_tempo import VistaDeTempo


class InteracaoDaVistaDeTempo:
    def _esc(self: VistaDeTempo) -> None:
        """O Esc: desarma o zoom em caixa, fecha a edição dos dados, larga a anotação e, por último, solta o cursor (as setas voltam a andar o
        gráfico)."""
        if self.barra_do_traco.isVisible():
            self.barra_do_traco.hide()
            return
        if self.acao_caixa.isChecked():
            self.acao_caixa.setChecked(False)
            return
        if self.edicao.aberta:
            self.edicao.abrir(False)
            return
        if not self.anotacoes.esc():
            self._cursores.soltar()

    def numero_da_caixa(self: VistaDeTempo, caixa) -> int:
        """A faixa de uma caixa, como as anotações a guardam (sobrepondo, a primeira dos traços)."""
        if self.sobrepor:
            return min((t.receita.faixa for t in self.vista.tracos), default=0)
        return next((n for n, f in self.faixas.items() if f.getViewBox() is caixa), 0)

    def _andar_escolhido(self: VistaDeTempo, dx: int, dy: int, grande: bool) -> bool:
        """As setas andam primeiro as anotações escolhidas (1 px; Shift: 10) e o cursor escolhido (uma amostra;
        Shift: 10); sem nada escolhido (ou depois do Esc), o gráfico."""
        passos = 10 if grande else 1
        if self.anotacoes.empurrar(dx * passos, -dy * passos):
            return True
        return bool(dx) and self.mover_cursor(dx * passos)

    def _valores_em(self: VistaDeTempo, faixa: pg.PlotItem, x: float, _y: float) -> list[Leitura]:
        """O "Valores" da vista de tempo: em cada traço visível da faixa, o mínimo e o máximo da coluna do mouse (de
        perto, a amostra), com o nome e a unidade do traço."""
        saida = []
        caixa = faixa.getViewBox()
        for traco, item in self.itens.items():
            if item.getViewBox() is not caixa or not item.isVisible():
                continue
            leitura = leitura_do_traco(
                item, x, faixa.getAxis("bottom"), faixa.getAxis("left"), traco.nome, self.grandeza_e_unidade(traco)[1]
            )
            if leitura is not None:
                saida.append(leitura)
        return saida

    # ------------------------------------------------------------------ montar as faixas

    def _fonte_do(self: VistaDeTempo, traco: Traco) -> FonteDoProjeto | None:
        try:
            return self.projeto.fonte(traco.receita.fonte)
        except KeyError:
            return None

    def _caixas_das_anotacoes(self: VistaDeTempo) -> list:
        """As caixas à vista, com a faixa que uma anotação posta nelas leva."""
        return [(self.numero_da_caixa(f.getViewBox()), f.getViewBox()) for _n, f in sorted(self.faixas.items())]

    def _medir_anotacao(self: VistaDeTempo, a) -> ValorDaMedida:
        """O valor da anotação de medida ``a``, das amostras do traço dela com a cadeia (guardado pelo trecho, pela
        receita e pela média do canal: a tela pede a cada pintura)."""
        traco = next((t for t in self.vista.tracos if t.id == a.do_traco), None)
        if traco is None:
            return ValorDaMedida(None, "", self.tr("o traço da medida saiu da vista"))
        r = traco.receita
        try:
            fonte = self.projeto.fonte(r.fonte)
        except KeyError:
            return ValorDaMedida(None, "", self.tr("a fonte do traço saiu do projeto"))
        if fonte.esta_ausente:
            return ValorDaMedida(None, "", self.tr("a captura do traço não foi encontrada"))
        canal = fonte.canal(r.canal)
        ruins = fonte.ruins_do_canal(r.canal)
        chave = (a.x0, a.x1, a.medida, r, fonte.id, ruins, self.materializacoes.media_conhecida(fonte, r.canal))
        guardado = self._medidas_das_anotacoes.get(chave)
        if guardado is None:
            unidade = r.unidade_de(canal.unidade)
            if (a.x1 - a.x0) * canal.taxa_hz > LIMITE_DA_MEDIDA:
                guardado = ValorDaMedida(None, unidade, self.tr("trecho grande demais: encurte a medida"))
            else:
                contexto = None if r.cadeia.vazia else self.materializacoes.contexto(fonte, r.canal)
                try:
                    valores, t0, taxa = valores_no_trecho(fonte, r, a.x0, a.x1, contexto)
                except (ErroSHAN, OSError, ValueError) as erro:
                    guardado = ValorDaMedida(None, unidade, str(erro))
                else:
                    i0 = round((t0 - r.deslocamento_s) * taxa)
                    guardado = medir(valores, taxa, a.medida, unidade, [(x - i0, y - i0) for x, y in ruins])
            if len(self._medidas_das_anotacoes) > 256:
                self._medidas_das_anotacoes.clear()
            self._medidas_das_anotacoes[chave] = guardado
        return guardado

    def mostrar_anotacao(self: VistaDeTempo, aberta: bool = True) -> None:
        """Abre (ou fecha) a barra de anotação. Fechada, a ferramenta volta a ser a de escolher. Aberta, o V e o G
        são das ferramentas dela (escolher e a região), e o E, da borracha."""
        if aberta:
            self.edicao.abrir(False)  # as duas usam o arrasto no gráfico
        self.ferramentas.ceder_teclas((self.acao_valores, self.ferramentas.acao_grade, self.acao_editar), aberta)
        self.barra_de_anotacao.setVisible(aberta)
        self.barra_de_anotacao.atalhos_ligados(aberta)
        if not aberta:
            self.anotacoes.definir_ferramenta("selecionar")
        if self.acao_anotar.isChecked() != aberta:
            self.acao_anotar.setChecked(aberta)

    def editar_os_dados(self: VistaDeTempo, abrir: bool = True) -> None:
        """Liga (ou fecha) a edição dos dados: a seleção do trecho no gráfico e a barra dela (edicao_dos_dados.py)."""
        if abrir:
            self.mostrar_anotacao(False)
            self.armar_zoom_em_caixa(False)
        self.edicao.abrir(abrir)

    # ------------------------------------------------------------------ os cursores

    @property
    def cursores(self: VistaDeTempo) -> list[float] | None:
        """As posições de C1 e C2, em segundos (None: desligados)."""
        return self._cursores.posicoes

    @cursores.setter
    def cursores(self: VistaDeTempo, posicoes) -> None:
        self._cursores.posicoes = None if posicoes is None else [float(p) for p in posicoes]
        self._cursores.reposicionar()

    @property
    def _linhas_dos_cursores(self: VistaDeTempo) -> list[list[pg.InfiniteLine]]:
        return self._cursores.linhas

    def armar_zoom_em_caixa(self: VistaDeTempo, armado: bool = True) -> None:
        """Arma o zoom em caixa em todas as faixas (o próximo arrasto desenha a caixa) ou o desarma; a cruz no
        cursor do mouse diz que está armado. Um zoom feito desarma (o botão volta)."""
        if self.acao_caixa.isChecked() != armado:
            self.acao_caixa.setChecked(armado)  # o toggled chama de novo, com o botão já certo
            return
        for faixa in self.faixas.values():
            faixa.getViewBox().armar_zoom_em_caixa(armado)
        if armado:
            self.grafico.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.grafico.unsetCursor()

    def ligar_cursores(self: VistaDeTempo, ligar: bool = True) -> None:
        if self.acao_cursores.isChecked() != ligar:
            self.acao_cursores.setChecked(ligar)  # volta aqui pelo toggled
            return
        if ligar:
            self._cursores.ligar(self.janela_de_tempo() or (0.0, 1.0))
            self.pontos_do_ima.preparar()
        else:
            self._cursores.desligar()
        self._por_cursores()

    def _por_cursores(self: VistaDeTempo) -> None:
        """Os cursores e a seleção do trecho em cada faixa (as faixas mudaram)."""
        caixas = [faixa.getViewBox() for faixa in self.faixas.values()]
        self._cursores.por_nas(caixas)
        self.edicao.selecao.por_nas(caixas)
        self.ruins.por_nas(caixas)

    def _ruins_da_caixa(self: VistaDeTempo, caixa) -> list[tuple[float, float]]:
        """Os trechos marcados como ruins nas capturas dos traços de uma faixa, no tempo da vista."""
        trechos = []
        for traco in self._tracos_da_faixa(self.numero_da_caixa(caixa)):
            r = traco.receita
            fonte = next((f for f in self.projeto.fontes if f.id == r.fonte), None)
            if fonte is not None and fonte.ruins:
                x = self._tempo_de(traco)
                trechos += [tuple(x.na_vista(r.deslocamento_s + t) for t in trecho) for trecho in fonte.ruins]
        return list(trechos_ruins.juntar(trechos))

    def _cursores_mudaram(self: VistaDeTempo) -> None:
        if isValid(self):
            self._espera_da_medida.start()

    def _ciclos_entre(self: VistaDeTempo, este: float, outro: float) -> str:
        """Com os dois cursores em zeros (ou em picos) da mesma onda, quantos ciclos há entre eles e a frequência que
        dá: "1 ciclo · f = 60,0054 Hz" (a etiqueta do ímã)."""
        c = self.medidor_de_ciclos.entre(este, outro)
        return "" if c is None else f"{texto_dos_ciclos(c.n)} · f = {formatar_si(c.f_hz, 'Hz', 6)}"

    def mover_cursor(self: VistaDeTempo, passos: int) -> bool:
        """As setas: move o cursor ativo ``passos`` amostras (do primeiro traço)."""
        if self.cursores is None or not self.itens:
            return False
        taxa = next(iter(self.itens.values()))._taxa
        return self._cursores.andar(passos, 1.0 / taxa)

    def regiao(self: VistaDeTempo) -> tuple[float, float, bool] | None:
        """A região a medir: entre os cursores, ou a janela visível."""
        if self.cursores is not None:
            a, b = sorted(self.cursores)
            return a, b, True
        janela = self.janela_de_tempo()
        return (janela[0], janela[1], False) if janela is not None else None

    def trechos_da_conta(self: VistaDeTempo) -> list:
        regiao, trechos = self.regiao(), []
        if regiao is None:
            return trechos
        for traco in self.vista.tracos:
            fonte, r = self._fonte_do(traco), traco.receita
            if fonte is None or fonte.esta_ausente or not r.visivel:
                continue
            taxa, n = fonte.canal(r.canal).taxa_hz, len(fonte.canal(r.canal).amostras)
            inicio, fim = self.regiao_do_traco(traco, regiao[0], regiao[1])
            a, b = (int(min(max(round((t - r.deslocamento_s) * taxa), 0), n)) for t in (inicio, fim))
            if b > a:
                trechos.append((traco, self.materializacoes.trecho(fonte, traco, a, b)))
        return trechos

    def emitir_regiao(self: VistaDeTempo) -> None:
        if not isValid(self):
            return
        regiao = self.regiao()
        if regiao is not None and self.itens:
            self.regiaoMudou.emit(*regiao)
        else:
            self.semRegiao.emit()

    def _traco_mudou(self: VistaDeTempo, traco: Traco, campos) -> None:
        if campos & {"faixa", "fonte"}:  # outra faixa, ou os dados da fonte (a captura localizada, ou recortada)
            if "fonte" in campos and (item := self.itens.pop(traco, None)) is not None:
                self._tirar_item(item)  # é o desenho da outra captura
                self._largar(traco)
            self.reconstruir()
            return
        if campos & {"ruins", "deslocamento_s", "visivel"}:
            self.ruins.por_nas([faixa.getViewBox() for faixa in self.faixas.values()])
        if "ruins" in campos:
            self.anotacoes.refazer_as_medidas()  # elas pulam o trecho
            self._espera_da_medida.start()
            return
        if campos & {"unidade", *DA_COR}:
            # O rótulo da faixa não depende do desenho: com a captura ainda carregando (o traço sem o item), a
            # unidade nova também vale (antes, o eixo ficava com a de antes até outra mudança).
            self._rotular_faixas()
        item, chip, r = self.itens.get(traco), self.chips.get(traco), traco.receita
        if item is not None:
            caixa = item.getViewBox()
            if caixa is not None and campos & {"cadeia", "ganho", "offset", "deslocamento_s"}:
                # Uma mudança no traço não mexe na vista: numa faixa em que o usuário só mexeu no tempo, o PyQtGraph
                # ainda ajustaria o Y sozinho aos dados novos (e, sem zoom nenhum, o tempo também).
                caixa.disableAutoRange()
            if campos & DA_COR:
                item.definir_aparencia(r.aparencia)
                item.definir_cor(cor_da_receita(r, aparencia().tema))
                item.setZValue(altura_do_traco(r, traco in self.selecao.tracos))
            if "cadeia" in campos:
                antes = self.materializacoes.estado_de(traco)
                if self._acompanhar(traco) is not antes:
                    self._previas.pop(traco, None)
                    self._ajustar_y_de.discard(traco)
                    self._conferir_y_de.add(traco)
                    item.definir_afim(*self._afim(traco))
                    self._atualizar_dados(traco)
                    self._espera_da_previa.start()
                    self._refazer_minimapa()
            if campos & {"ganho", "offset"}:
                item.definir_afim(*self._afim(traco))
            self._espera_da_medida.start()
            if "deslocamento_s" in campos:
                item.definir_t0(r.deslocamento_s)
            if "visivel" in campos:
                item.setVisible(r.visivel)
        if chip is not None:
            if campos & {"nome", *DA_COR}:
                self._refazer_legenda()
            elif campos & {"ganho", "deslocamento_s", "visivel", "cadeia", "unidade"}:
                # Só o chip deste traço muda (arrastar o ganho ou o deslocamento no inspetor muda o traço a cada
                # passo: refazer a legenda inteira a cada um pesaria).
                estado = self.materializacoes.estado_de(traco)
                chip.definir(
                    resumo=self._resumo(traco),
                    visivel=r.visivel,
                    progresso=estado.progresso if estado is not None else None,
                    avisos=self._avisos(traco) if "cadeia" in campos else None,
                )
        if campos & {"visivel", *DA_COR}:
            self._refazer_minimapa()

    def _selecao_mudou(self: VistaDeTempo, selecionados) -> None:
        for traco, chip in self.chips.items():
            chip.definir(selecionado=traco in selecionados)
        for traco, item in self.itens.items():
            item.setZValue(altura_do_traco(traco.receita, traco in selecionados))
        for faixa in self.faixas.values():
            faixa.escalas.definir_selecao(selecionados)
        self._escalas_mudaram()

    # ------------------------------------------------------------------ as escalas dos traços

    def _tracos_selecionados_aqui(self: VistaDeTempo) -> list[Traco]:
        return [t for t in self.selecao.tracos if t in self.itens]

    def destravar_selecionados(self: VistaDeTempo, destravar: bool = True) -> None:
        """O cadeado: os traços selecionados nesta vista passam a ter a escala deles, no tempo e no Y (ou voltam a
        andar com os outros, na escala que ganharam)."""
        tracos = self._tracos_selecionados_aqui()
        for faixa in self.faixas.values():
            faixa.escalas.travar(tracos, travar=not destravar)
        self._escalas_mudaram()

    # ------------------------------------------------------------------ selecionar

    def traco_em(self: VistaDeTempo, caixa, x: float, y: float) -> Traco | None:
        """O traço visível desta faixa mais perto do ponto ``(x, y)`` (nas unidades da vista), dentro do alcance do
        clique; empatados, o desenhado por cima (``graficos/clique.py``)."""
        return mais_perto(
            (item.distancia_em_pixels(x, y), (item.zValue(), k), traco)
            for k, (traco, item) in enumerate(self.itens.items())
            if item.isVisible() and item.getViewBox() is caixa
        )

    def _clicou(self: VistaDeTempo, x: float, y: float, modificadores) -> None:
        caixa = cast("CaixaDaFaixa", self.sender())
        traco = self.traco_em(caixa, x, y)
        self.tracoClicado.emit(traco, modificadores)
        self.barra_do_traco.no_clique(
            self.projeto, traco, self.grafico, caixa.mapViewToScene(QPointF(x, y)), modificadores
        )

    # ------------------------------------------------------------------ Alt + arrastar (TR-07)

    def _arrastar_no_tempo(self: VistaDeTempo, caixa, x0: float, y0: float, x: float, fase: str) -> None:
        """Alt + arrastar anda no tempo o traço em que o arrasto começou: o deslocamento dele segue o mouse, e o gesto
        inteiro é um passo de desfazer. Começado fora de um traço, nada anda."""
        if fase == "inicio":
            traco = self.traco_em(caixa, x0, y0)
            self._arrasto = None
            if traco is not None and not self.tem_tempo_proprio(traco):
                self._arrasto = (traco, traco.receita.deslocamento_s, object())
        if self._arrasto is None:
            return
        traco, de, marca = self._arrasto
        if fase == "fim":
            self._arrasto = None
        if traco not in self.vista.tracos:
            return
        comando = MudarTracos(
            [traco],
            juntar=marca,
            texto=self.tr("Deslocar {} no tempo").format(traco.nome),
            deslocamento_s=de + (x - x0),
        )
        if comando.muda_algo:
            self.projeto.pilha.push(comando)

    # ------------------------------------------------------------------ o botão do meio

    def _centro_pedido(self: VistaDeTempo, x: float, y: float) -> None:
        """O clique rápido do meio: o traço clicado (ou os selecionados nesta faixa) perde o deslocamento em Y, e o 0
        do eixo Y vai para o meio da faixa. O tempo fica onde está."""
        caixa = cast(CaixaDaFaixa, self.sender())
        traco = self.traco_em(caixa, x, y)
        alvos = (
            [traco]
            if traco is not None
            else [t for t in self.selecao.tracos if t in self.itens and self.itens[t].getViewBox() is caixa]
        )
        alvos = [t for t in alvos if t.receita.offset != 0]
        if alvos:
            nome = alvos[0].nome if len(alvos) == 1 else self.tr("{} traços").format(len(alvos))
            self.projeto.pilha.push(MudarTracos(alvos, texto=self.tr("Centralizar {}").format(nome), offset=0.0))
        caixa.centralizar_no_zero()

    # ------------------------------------------------------------------ tema

    def _mira_movida(self: VistaDeTempo, posicao) -> None:
        if not isValid(self):
            return
        caixas = [f.getViewBox() for f in self.faixas.values()]
        sob = next((c for c in caixas if posicao is not None and c.sceneBoundingRect().contains(posicao)), None)
        x = float(sob.mapSceneToView(posicao).x()) if sob is not None else None
        self.mira.mostrar(x, sob, caixas)
        self.miraMudou.emit(math.nan if x is None else x)

    def _tempo_andou(self: VistaDeTempo, vista, andar: float, trecho: TrechoRecortado | None) -> None:
        """O recorte da captura (ou o Desfazer dele, sem o ``trecho``) andou ``andar`` segundos com o tempo da vista: a
        janela, os cursores e o histórico do zoom andam junto, e o Y fica."""
        if vista is not self.vista or not isValid(self):
            return
        janela, ys, cursores = self.janela_de_tempo(), self.ys_das_faixas(), self.cursores
        self.historico.clear()
        if cursores is not None:
            self.cursores = trecho.cursores(cursores, andar) if trecho is not None else [c + andar for c in cursores]
        if janela is not None:
            nova = trecho.janela(janela, andar) if trecho is not None else (janela[0] + andar, janela[1] + andar)
            principal, escalas = self._faixa_principal(), [f.escalas for f in self.faixas.values()]
            if principal is not None:  # já, mesmo sem os dados: a vista não mostra o tempo antigo enquanto eles chegam
                for e in escalas:
                    e.segurar_o_tempo(True)
                principal.getViewBox().setXRange(*nova, padding=0)
                for e in escalas:
                    e.segurar_o_tempo(False)
                    e.andar_no_tempo(andar)
            self.mostrar_tempo(*nova)
            self.mostrar_ys(ys)

    def _janela_pedida_pelo_projeto(self: VistaDeTempo, vista, inicio: float, fim: float) -> None:
        if vista is self.vista and isValid(self):
            self.mostrar_tempo(inicio, fim, animar=True)

    def _registrar_no_historico(self: VistaDeTempo) -> None:
        janela = self.janela_de_tempo()
        if janela is None or (self.historico and self.historico[-1] == janela):
            return
        self.historico.append(janela)
        del self.historico[:-MAXIMO_DO_HISTORICO]

    def voltar(self: VistaDeTempo) -> bool:
        """Volta ao zoom anterior do histórico (Backspace)."""
        self._parada.stop()
        self._registrar_no_historico()
        if len(self.historico) < 2:
            return False
        self.historico.pop()
        x0, x1 = self.historico[-1]
        if (principal := self._faixa_principal()) is not None:
            principal.getViewBox().setXRange(x0, x1, padding=0)
        self._parada.stop()  # a volta não entra no histórico
        return True
