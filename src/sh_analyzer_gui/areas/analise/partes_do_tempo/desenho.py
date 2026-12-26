"""O desenho da vista de tempo: as faixas e os traços, as escalas, o eixo Y, o minimapa, a janela de tempo e o tema.

Um mixin da ``VistaDeTempo`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

import pyqtgraph as pg
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsItem
from shiboken6 import isValid

from .... import idioma
from ....dados import unidades
from ....dados.miniatura import COLUNAS, Miniatura, montar
from ....graficos.escalas import Afim, EscalasDaCaixa
from ....graficos.faixa import LARGURA_DO_EIXO_Y, CaixaDaFaixa, EixoDoTema, GradeDoTema
from ....graficos.saltos import saltar
from ....graficos.traco_lod import TracoLOD, altura_do_traco
from ....modelo.objetos import Traco
from ....servicos.materializar import EstadoDaMaterializacao
from ....tema.aplicar import aparencia
from ....tema.tokens import Tema, cor_da_receita
from ..acoes_da_escala import atualizar_acoes_da_escala, estado_do_chip

if TYPE_CHECKING:
    from ..vista_tempo import VistaDeTempo


class FaixaDoTempo(pg.PlotItem):
    """Uma faixa da vista de tempo: o ``PlotItem`` com o que a vista guarda nele."""

    grade: GradeDoTema
    escalas: EscalasDaCaixa
    ligada_a: pg.PlotItem | None = None  # a faixa de que o tempo desta é cópia (a principal não copia ninguém)
    rotulo_x: object = None  # o que está escrito em cada eixo: reescrever o mesmo refaria o HTML
    rotulo_y: object = None

    if TYPE_CHECKING:  # o PlotItem os cria ao carregar, da caixa dele
        vb: CaixaDaFaixa

        def getViewBox(self) -> CaixaDaFaixa: ...
        def setXLink(self, view: pg.PlotItem | None) -> None: ...


class DesenhoDaVistaDeTempo:
    def reconstruir(self: VistaDeTempo, ajustar: bool = False) -> None:
        """Põe a vista em dia com o modelo (um traço entrou, saiu ou mudou de faixa; uma pirâmide ficou pronta),
        **mexendo só no que mudou**: as faixas que sobram e os traços que já estão desenhados ficam. Refazer tudo
        custava ~50 ms por faixa a cada duplo clique (medido: plotar 8 traços travava a tela por 0,8 s). A janela de
        tempo fica; com ``ajustar``, a captura inteira entra."""
        principal_antes = self._faixa_principal()
        janela_de_tempo = None if ajustar or principal_antes is None else principal_antes.getViewBox().viewRange()[0]
        tracos = self.vista.tracos
        self._por_os_tracos_nas_faixas(tracos, principal_antes)
        self._ligar_o_tempo(principal_antes)
        for numero, faixa in self.faixas.items():
            dela = [t for t in tracos if self.faixa_de(t) == numero]
            faixa.escalas.definir_itens({t: self.itens[t] for t in dela if t in self.itens}, dela)
        self._rotular_faixas()
        self._converter_o_tempo()

        self._refazer_legenda()
        self._refazer_minimapa()
        tem = bool(tracos)
        self.grafico.setVisible(tem)
        self.vazio.setVisible(not tem)
        principal = self._faixa_principal()
        if principal is not None:
            if self._janela_pedida is not None and self.itens:
                principal.getViewBox().setXRange(*self._janela_pedida, padding=0)
                self._janela_pedida = None
                # O Y também: o tempo é o do projeto, mas a caixa nova ainda está no 0 a 1 do PyQtGraph (o projeto
                # reaberto com uma captura grande mostrava a rede de ±180 V num Y de 0 a 1 V; 02/12/2026).
                for numero in self.faixas:
                    self._ajustar_y(numero)
            elif janela_de_tempo is not None:
                principal.getViewBox().setXRange(*janela_de_tempo, padding=0)
            elif ajustar or principal_antes is None:
                self.ajustar()
        self._espera_das_divisoes.start()
        self._selecao_mudou(self.selecao.tracos)
        self._por_cursores()
        self.ferramentas.atualizar()  # a grade e os valores nas faixas novas
        self.anotacoes.refazer()
        self._espera_da_medida.start()

    def _por_os_tracos_nas_faixas(self: VistaDeTempo, tracos, principal_antes: FaixaDoTempo | None) -> None:
        """As faixas que os traços pedem, na ordem, e cada traço na sua: o que já está no lugar fica como está."""
        desejadas = sorted({self.faixa_de(t) for t in tracos})
        # 1. Os traços que saíram (ou cuja captura sumiu) deixam a sua faixa.
        for traco in [t for t in self.itens if t not in tracos]:
            self._tirar_item(self.itens.pop(traco))
        for traco in [t for t in self._acompanhados if t not in tracos]:
            self._largar(traco)
        # 2. As faixas que sobraram saem (os traços delas já foram tirados ou serão movidos abaixo).
        sairam = [n for n in self.faixas if n not in desejadas]
        for numero in sairam:
            self._tirar_a_faixa(numero, principal_antes)
        # 3. As que faltam entram; a ordem das linhas segue o número da faixa.
        ordem_antes = list(self.faixas)
        for numero in desejadas:
            if numero not in self.faixas:
                self.faixas[numero] = self._nova_faixa()
        self.faixas = {n: self.faixas[n] for n in desejadas}
        if list(self.faixas) != ordem_antes or sairam:
            self._ordenar_linhas(ordem_antes, compactar=bool(sairam))
        # 4. Cada traço na sua faixa: os novos são criados; os que mudaram de faixa, movidos.
        for traco in tracos:
            faixa = self.faixas[self.faixa_de(traco)]
            item = self.itens.get(traco)
            if item is None:
                self._desenhar(traco)
            elif item.getViewBox() is not faixa.getViewBox():
                self._tirar_item(item)
                faixa.addItem(item)

    def _tirar_a_faixa(self: VistaDeTempo, numero: int, principal_antes: FaixaDoTempo | None) -> None:
        faixa = self.faixas.pop(numero)
        for item in list(self.itens.values()):
            if item.getViewBox() is faixa.getViewBox():
                self._tirar_item(item)  # volta na faixa nova
        if faixa is principal_antes:
            faixa.getViewBox().sigXRangeChanged.disconnect(self._tempo_mudou)
        self.grafico.removeItem(faixa)
        faixa.ligada_a = None
        faixa.deleteLater()  # fora da cena, ela não teria quem a apagasse

    def _ligar_o_tempo(self: VistaDeTempo, principal_antes: FaixaDoTempo | None) -> None:
        """O tempo de todas é o da faixa principal (a de menor número), e o eixo dele fica só na última."""
        principal = self._faixa_principal()
        if principal is not principal_antes:
            if principal_antes is not None and isValid(principal_antes) and principal_antes in self.faixas.values():
                principal_antes.getViewBox().sigXRangeChanged.disconnect(self._tempo_mudou)
            if principal is not None:
                principal.getViewBox().sigXRangeChanged.connect(self._tempo_mudou)
        for faixa in self.faixas.values():
            if faixa is not principal and getattr(faixa, "ligada_a", None) is not principal:
                faixa.setXLink(principal)
                faixa.ligada_a = principal
            elif faixa is principal and getattr(faixa, "ligada_a", None) is not None:
                faixa.setXLink(None)
                faixa.ligada_a = None
        ultima = list(self.faixas.values())[-1] if self.faixas else None
        for faixa in self.faixas.values():
            if faixa is ultima:
                faixa.showAxis("bottom")
            else:
                faixa.hideAxis("bottom")
                faixa.rotulo_x = None

    @staticmethod
    def _tirar_item(item: TracoLOD) -> None:
        """Tira o item da faixa dele pelo ``PlotItem`` (que guarda a lista dos seus itens), e não só pela caixa: senão
        a faixa ainda o teria na lista, e o traço que voltasse a ela (desfazer a mudança de faixa) seria recusado
        ("Item already added") e sumiria do gráfico."""
        caixa = item.getViewBox() if isValid(item) else None
        if caixa is None:
            return
        faixa = caixa.parentItem()
        if isinstance(faixa, pg.PlotItem):
            faixa.removeItem(item)
        else:
            caixa.removeItem(item)

    def _ordenar_linhas(self: VistaDeTempo, ordem_antes: list[int], compactar: bool = False) -> None:
        """As faixas nas linhas do layout, na ordem do número. O caso comum (faixas novas depois das que já existem,
        nenhuma saiu) só acrescenta linhas; senão, tira e põe todas de volta, nas linhas 0, 1, 2... (as que ficam
        guardam a linha antiga, e uma nova cairia em cima de uma ocupada)."""
        ordem = list(self.faixas)
        layout = self.grafico.ci
        if not compactar and ordem[: len(ordem_antes)] == ordem_antes:
            for linha in range(len(ordem_antes), len(ordem)):
                layout.addItem(self.faixas[ordem[linha]], row=linha, col=0)
            return
        for faixa in self.faixas.values():
            if faixa in layout.items:
                layout.removeItem(faixa)
        for linha, faixa in enumerate(self.faixas.values()):
            layout.addItem(faixa, row=linha, col=0)

    def _nova_faixa(self: VistaDeTempo) -> FaixaDoTempo:
        eixo_x, eixo_y = EixoDoTema("bottom", expoente_maximo=0), EixoDoTema("left")
        caixa = CaixaDaFaixa()
        # O tempo é o da faixa principal (a ligação) ou o do ajuste, sem folga: com o ajuste automático do PyQtGraph
        # ligado, a faixa nova se ajustava aos dados com a folga padrão (3,7 %), e a ligação levava o −0,195 s para
        # a principal.
        caixa.enableAutoRange(x=False)
        faixa = FaixaDoTempo(viewBox=caixa, axisItems={"bottom": eixo_x, "left": eixo_y})
        faixa.hideButtons()
        faixa.setMenuEnabled(False)
        # Os eixos de cima e da direita (escondidos) vêm com o prefixo SI automático, que refaz o HTML do rótulo a
        # cada mudança do tempo: 8 por quadro com 8 faixas, para nada.
        for lado in ("top", "right"):
            faixa.getAxis(lado).enableAutoSIPrefix(False)
        eixo_y.setWidth(LARGURA_DO_EIXO_Y)
        # O Y não muda no zoom do tempo: o eixo Y vira um pixmap e é só copiado a cada quadro (antes, 8 eixos
        # repintavam a mesma figura). Uma mudança do Y invalida o cache sozinha (o eixo chama update()).
        eixo_y.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        faixa.hideAxis("bottom")
        grade = GradeDoTema(eixo_x, eixo_y)
        caixa.addItem(grade, ignoreBounds=True)
        faixa.grade = grade
        caixa.clicada.connect(self._clicou)
        caixa.sigYRangeChanged.connect(self._pedir_divisoes)  # a escala por divisão do Y
        caixa.sigResized.connect(self._pedir_divisoes)
        caixa.centroPedido.connect(self._centro_pedido)
        caixa.arrastoComAlt.connect(lambda x0, y0, x, fase, c=caixa: self._arrastar_no_tempo(c, x0, y0, x, fase))
        caixa.caixaUsada.connect(lambda: self.acao_caixa.setChecked(False))
        caixa.menuPedido.connect(lambda x, y, posicao, c=caixa: self._menu(c, x, y, posicao))
        caixa.armar_zoom_em_caixa(self.acao_caixa.isChecked())
        caixa.aplicar_tema(aparencia().tema)
        faixa.escalas = EscalasDaCaixa(caixa, eixo_y, parent=faixa, com_tempo=True)
        faixa.escalas.referenciaMudou.connect(self._rotular_faixas)
        faixa.escalas.cadeadoMudou.connect(self._escalas_mudaram)
        faixa.escalas.mudou.connect(self._escala_mudou)
        faixa.escalas.definir_selecao(self.selecao.tracos)
        return faixa

    def _rotular_faixas(self: VistaDeTempo) -> None:
        """O rótulo do eixo Y de cada faixa: a grandeza e a unidade do traço que o eixo mostra (graficos/escalas.py).
        Com traços de unidades ou de escalas diferentes na faixa, o rótulo fica na cor desse traço."""
        if not isValid(self):
            return
        tema = aparencia().tema
        for numero, faixa in self.faixas.items():
            escalas = faixa.escalas
            dela = escalas.tracos or [t for t in self.vista.tracos if self.faixa_de(t) == numero]
            traco = escalas.referencia or (dela[0] if dela else None)
            if traco is None or self._canal_do(traco) is None:
                continue
            grandeza, unidade = self.grandeza_e_unidade(traco)
            mistura = len({self.grandeza_e_unidade(t)[1] for t in dela if self._canal_do(t) is not None}) > 1 or any(
                not escalas.escala(t).comum for t in dela
            )
            cor = cor_da_receita(traco.receita, tema) if mistura else None
            rotulo = (idioma.t(grandeza) if grandeza else self.tr("valor"), unidade, cor)
            if faixa.rotulo_y != rotulo:
                faixa.rotulo_y = rotulo
                faixa.getAxis("left").definir_rotulo(*rotulo)

    # ------------------------------------------------------------------ as anotações

    def _caixa_da_faixa(self: VistaDeTempo, numero: int):
        """A caixa em que ficam as anotações da faixa ``numero`` (sobrepondo, a única)."""
        faixa = self.faixas.get(0 if self.sobrepor else numero)
        return faixa.getViewBox() if faixa is not None else None

    def _unidade_da_faixa(self: VistaDeTempo, numero: int) -> str:
        traco = next((t for t in self.vista.tracos if t.receita.faixa == numero), None)
        return self.grandeza_e_unidade(traco)[1] if traco is not None else ""

    def _tracos_da_faixa(self: VistaDeTempo, numero: int) -> list[Traco]:
        """Os traços visíveis que uma anotação da faixa ``numero`` mede (sobrepondo, todos)."""
        return [t for t in self.vista.tracos if t.receita.visivel and (self.sobrepor or t.receita.faixa == numero)]

    def _faixa_principal(self: VistaDeTempo) -> FaixaDoTempo | None:
        return self.faixas[min(self.faixas)] if self.faixas else None

    def faixa_de(self: VistaDeTempo, traco: Traco) -> int:
        """A faixa em que o traço aparece: a dele (``receita.faixa``) ou, sobrepondo, a única (a 0)."""
        return 0 if self.sobrepor else traco.receita.faixa

    def _canal_do(self: VistaDeTempo, traco: Traco):
        fonte = self._fonte_do(traco)
        return fonte.canal(traco.receita.canal) if fonte is not None and not fonte.esta_ausente else None

    def grandeza_e_unidade(self: VistaDeTempo, traco: Traco) -> tuple[str, str]:
        """A grandeza e a unidade dos valores do traço (a dele, ou a do canal: ``dados/unidades.py``)."""
        canal = self._canal_do(traco)
        if canal is None:
            return "", traco.receita.unidade
        return unidades.do_traco(traco.receita.unidade, canal.unidade, canal.nome_grandeza)

    def igualar_escalas(self: VistaDeTempo) -> None:
        """ "Mesma escala": os selecionados (sem seleção, todos os traços) voltam à escala comum da faixa."""
        tracos = self._tracos_selecionados_aqui() or list(self.itens)
        for faixa in self.faixas.values():
            faixa.escalas.igualar(tracos)
        self._escalas_mudaram()

    def escala_de(self: VistaDeTempo, traco: Traco):
        """(escala, travado) do traço na faixa dele."""
        faixa = self.faixas.get(self.faixa_de(traco))
        if faixa is None:
            return None
        return faixa.escalas.escala(traco), faixa.escalas.travado(traco)

    def _travado_e_comum(self: VistaDeTempo, traco: Traco) -> tuple[bool, bool]:
        estado = self.escala_de(traco)
        return (True, True) if estado is None else (estado[1], estado[0].comum)

    def _escala_mudou(self: VistaDeTempo, traco: Traco) -> None:
        """A escala de um traço mudou (um gesto, o ajuste). Se o tempo dele mudou, o trecho dele na tela também: as
        medidas e a prévia, o eixo do tempo e o minimapa (se ele é o traço deles). Se ela passou da comum para a
        própria (ou voltou), o chip, os botões e os rótulos. A cada passo de um gesto, nada mais."""
        if not isValid(self):
            return
        x = self._tempo_de(traco)
        if x != self._tempos_proprios.get(traco, Afim()):
            self._tempos_proprios[traco] = x
            self._espera_da_medida.start()
            if traco in self._acompanhados:
                self._espera_da_previa.start()
            if traco is self._referencia_do_tempo():
                self._converter_o_tempo()
                self._espera_das_divisoes.start()
            if self._modelo_do_minimapa is not None and self.itens.get(traco) is self._modelo_do_minimapa:
                self._acompanhar_no_minimapa()
        if self._estados_da_escala.get(traco) != self._travado_e_comum(traco):
            self._escalas_mudaram()

    def _escalas_mudaram(self: VistaDeTempo) -> None:
        """Um traço foi destravado, travado ou igualado: os chips, os botões e os rótulos."""
        if not isValid(self):
            return
        self._estados_da_escala = {t: self._travado_e_comum(t) for t in self.itens}
        self._tempos_proprios = {t: self._tempo_de(t) for t in self.itens}
        for traco, chip in self.chips.items():
            chip.definir(escala=estado_do_chip(*self._travado_e_comum(traco)))
        selecionados = self._tracos_selecionados_aqui()
        atualizar_acoes_da_escala(
            self.acao_destravar,
            self.acao_igualar,
            [self._travado_e_comum(t) for t in selecionados],
            [self._travado_e_comum(t) for t in (selecionados or list(self.itens))],
            com_tempo=True,
        )
        self._rotular_faixas()
        self._converter_o_tempo()
        self._espera_das_divisoes.start()

    def _desenhar(self: VistaDeTempo, traco: Traco) -> None:
        fonte = self._fonte_do(traco)
        faixa = self.faixas.get(self.faixa_de(traco))
        if fonte is None or fonte.esta_ausente or faixa is None:
            return
        if fonte not in self._fontes_ouvidas:
            # O estado da fonte (a pirâmide andando, a integridade conferida) muda o chip dos traços dela.
            self._fontes_ouvidas.add(fonte)
            fonte.estadoMudou.connect(self._estado_da_fonte)
        if fonte.piramides is None:
            if fonte not in self._fontes_esperadas:
                self._fontes_esperadas.add(fonte)
                fonte.piramidesProntas.connect(self._piramide_chegou)
            return
        r = traco.receita
        canal = fonte.canal(r.canal)
        estado = self._acompanhar(traco)
        piramide, amostras, inicio = self._dados(traco, estado)
        escala, deslocamento = self._afim(traco)
        item = TracoLOD(
            piramide,
            amostras,
            canal.taxa_hz,
            t0=r.deslocamento_s,
            escala=escala,
            deslocamento=deslocamento,
            cor=cor_da_receita(r, aparencia().tema),
            nome=r.nome,
            inicio=inicio,
            n_total=len(canal.amostras),
            aparencia=r.aparencia,
            fundo=aparencia().tema.afundada,
        )
        item.setVisible(r.visivel)
        item.setZValue(altura_do_traco(r, traco in self.selecao.tracos))
        com_dados = self._faixa_com_dados(faixa)
        faixa.addItem(item)
        self.itens[traco] = item
        if estado is not None and estado.pronta is None:
            # Os dados chegam depois: numa faixa nova, o Y se ajusta a eles; numa que já mostra outros traços, a vista
            # que o usuário escolheu fica.
            (self._conferir_y_de if com_dados else self._ajustar_y_de).add(traco)
            self._espera_da_previa.start()

    # ------------------------------------------------------------------ os traços com transformações

    def _acompanhar(self: VistaDeTempo, traco: Traco) -> EstadoDaMaterializacao | None:
        """O estado da materialização do traço (None sem cadeia), acompanhado pelo serviço."""
        fonte, r = self._fonte_do(traco), traco.receita
        assert fonte is not None
        estado = self.materializacoes.acompanhar(traco, fonte, r.canal, r.cadeia)
        if estado is None:
            self._acompanhados.discard(traco)
        else:
            self._acompanhados.add(traco)
        return estado

    def _largar(self: VistaDeTempo, traco: Traco) -> None:
        self.materializacoes.largar(traco)
        self._acompanhados.discard(traco)
        self._previas.pop(traco, None)
        self._ajustar_y_de.discard(traco)
        self._conferir_y_de.discard(traco)

    def soltar(self: VistaDeTempo) -> None:
        """A vista vai sair: as materializações e as prévias que só ela usava são canceladas."""
        for traco in list(self._acompanhados):
            self._largar(traco)

    def _conferir_y(self: VistaDeTempo, traco: Traco, item: TracoLOD) -> None:
        """Os dados novos do traço (outra cadeia) chegaram: o Y da faixa fica, a não ser que o traço tenha saído
        inteiro da vista (``manter_o_y``). Sem dados no tempo visível ainda (o começo materializado de outra parte da
        captura), espera os próximos."""
        caixa = item.getViewBox()
        if caixa is None:
            self._conferir_y_de.discard(traco)
            return
        limites = item.limites_y_em(*item.janela_do_traco(*caixa.viewRange()[0]))
        faixa = self.faixas.get(self.faixa_de(traco))
        if limites is not None and faixa is not None:
            self._conferir_y_de.discard(traco)
            faixa.escalas.manter({traco: limites})

    def _ajustar_y(self: VistaDeTempo, numero_da_faixa: int) -> None:
        """O Y da faixa ajustado aos traços dela (o traço inteiro, ou o que dele já existe)."""
        faixa = self.faixas.get(numero_da_faixa)
        if faixa is None:
            return
        escalas = faixa.escalas
        limites = [
            escalas.limites_na_vista(traco, item.dataBounds(1))
            for traco, item in self.itens.items()
            if self.faixa_de(traco) == numero_da_faixa and item.dados[0].n_amostras and escalas.travado(traco)
        ]
        if limites:
            y0, y1 = min(a for a, _ in limites), max(b for _, b in limites)
            faixa.getViewBox().setYRange(y0, y1 if y1 > y0 else y0 + 1e-12, padding=0.05)
            pedido = self._ys_pedidos.pop(numero_da_faixa, None)
            if pedido is not None:  # o Y que o projeto guardou fica no lugar do ajuste
                faixa.getViewBox().setYRange(*pedido, padding=0)

    def ys_das_faixas(self: VistaDeTempo) -> tuple[tuple[int, float, float], ...]:
        """O Y de cada faixa (o número dela e a faixa visível), para o projeto."""
        visiveis = ((n, f.getViewBox().viewRange()[1]) for n, f in sorted(self.faixas.items()))
        return tuple((n, float(y0), float(y1)) for n, (y0, y1) in visiveis)

    def mostrar_ys(self: VistaDeTempo, ys) -> None:
        """O Y de cada faixa ``(número, y0, y1)``: agora, nas faixas que já têm dados; nas outras, quando eles
        chegarem (no lugar do ajuste)."""
        for numero, y0, y1 in ys:
            if not y1 > y0:
                continue
            faixa = self.faixas.get(int(numero))
            tem_dados = faixa is not None and any(
                self.faixa_de(t) == numero and i.dados[0].n_amostras for t, i in self.itens.items()
            )
            if faixa is not None and tem_dados:
                faixa.getViewBox().setYRange(y0, y1, padding=0)
            else:
                self._ys_pedidos[int(numero)] = (float(y0), float(y1))

    # ------------------------------------------------------------------ o minimapa

    def _refazer_minimapa(self: VistaDeTempo) -> None:
        """O fundo do minimapa: o primeiro traço visível, da captura inteira."""
        modelo = next((self.itens[t] for t in self.vista.tracos if t in self.itens and t.receita.visivel), None)
        self._modelo_do_minimapa = modelo
        self.minimapa.setVisible(modelo is not None)
        if modelo is None:
            self.minimapa.definir_traco(None)
            return
        self.minimapa.definir_traco(
            modelo._piramide,
            modelo._amostras,
            modelo._taxa,
            t0=modelo._origem,
            escala=modelo._escala,
            deslocamento=modelo._deslocamento,
        )
        self._acompanhar_no_minimapa()

    def miniatura(self: VistaDeTempo) -> Miniatura | None:
        """Os traços visíveis, da captura inteira, em poucas colunas: o cartão do projeto na tela inicial (VIS-10)."""
        visiveis = [(t, self.itens[t]) for t in self.vista.tracos if t in self.itens and t.receita.visivel]
        return montar((self.faixa_de(t), t.receita.tinta, *item.inteira(COLUNAS)) for t, item in visiveis)

    def _janela_no_minimapa(self: VistaDeTempo) -> tuple[float, float] | None:
        """A janela visível no tempo do traço do minimapa (que pode ter o seu)."""
        janela = self.janela_de_tempo()
        modelo = self._modelo_do_minimapa
        if janela is None or modelo is None or not isValid(modelo):
            return janela
        return modelo.janela_do_traco(*janela)

    def _janela_do_minimapa(self: VistaDeTempo, inicio: float, fim: float) -> None:
        """Arrastar a janela no minimapa (no tempo do traço dele): a janela da vista vai junto, ou, com o traço
        destravado, só o tempo dele (:meth:`EscalasDaCaixa.mostrar_no_tempo`)."""
        modelo = self._modelo_do_minimapa
        traco = next((t for t, item in self.itens.items() if item is modelo), None) if modelo is not None else None
        faixa = self.faixas.get(self.faixa_de(traco)) if traco is not None else None
        if faixa is not None:
            faixa.escalas.mostrar_no_tempo(traco, inicio, fim)
            return
        principal = self._faixa_principal()
        if principal is not None:
            principal.getViewBox().setXRange(inicio, fim, padding=0)

    # ------------------------------------------------------------------ navegar

    def janela_de_tempo(self: VistaDeTempo) -> tuple[float, float] | None:
        principal = self._faixa_principal()
        return tuple(principal.getViewBox().viewRange()[0]) if principal is not None else None

    def ajustar(self: VistaDeTempo) -> None:
        """A captura inteira no tempo, e cada faixa ajustada no Y (os traços de escala própria, cada um na altura
        inteira da faixa)."""
        faixas = list(self.faixas.values())
        saltar([f.escalas.caixa for f in faixas], lambda: [f.escalas.ajustar(0.02) for f in faixas])  # MOV-06

    def mostrar_tempo(self: VistaDeTempo, inicio: float, fim: float, animar: bool = False) -> None:
        """Mostra ``[inicio, fim]`` (s) no tempo, sem mexer no Y (os eixos ligados da grade, a janela do projeto).
        Sem nada desenhado ainda, fica pedida: vale quando os dados chegarem, no lugar do ajuste do tempo à captura
        (o Y, então, se ajusta aos traços). ``animar``: um salto programado ("ir para o evento", "ir para a
        anotação", MOV-06); os eixos ligados e a janela do projeto vão na hora."""
        if not fim > inicio:
            return
        principal = self._faixa_principal()
        if principal is None or not self.itens:
            self._janela_pedida = (inicio, fim)
            return
        self._janela_pedida = None
        vb = principal.getViewBox()
        if animar:
            saltar([vb], lambda: vb.setXRange(inicio, fim, padding=0))
        else:
            vb.setXRange(inicio, fim, padding=0)

    def _tempo_mudou(self: VistaDeTempo, *_) -> None:
        if not isValid(self):
            return
        self.barra_do_traco.hide()
        janela = self.janela_de_tempo()
        if janela is not None:
            self.tempoMudou.emit(*janela)
        self._espera_das_divisoes.start()
        if self.minimapa.isVisible() and not self._minimapa_atrasado.isActive():
            self._minimapa_atrasado.start()
        self._parada.start()
        if self._acompanhados:
            self._espera_da_previa.start()
        if self.cursores is None:
            self._espera_da_medida.start()
        if self.cursores is not None or self.anotacoes.ferramenta != "selecionar":
            self.pontos_do_ima.preparar()  # o ímã vai ser usado aqui

    def _acompanhar_no_minimapa(self: VistaDeTempo) -> None:
        janela = self._janela_no_minimapa() if isValid(self) else None
        if janela is not None:
            self.minimapa.definir_janela(*janela)

    def _tema_mudou(self: VistaDeTempo, t: Tema) -> None:
        self.grafico.setBackground(QColor(t.afundada))
        self.mira.aplicar_tema(t)
        for faixa in self.faixas.values():
            faixa.getViewBox().aplicar_tema(t)
            faixa.grade.aplicar_tema(t)
            for lado in ("left", "bottom"):
                faixa.getAxis(lado).aplicar_tema(t)
        for traco, item in self.itens.items():
            item.definir_aparencia(traco.receita.aparencia, t.afundada)
            item.definir_cor(cor_da_receita(traco.receita, t))
        self._cursores.aplicar_tema(t)
        self.anotacoes.refazer()
        for faixa in self.faixas.values():
            faixa.rotulo_y = faixa.rotulo_x = None  # a cor do rótulo segue a do traço, que muda com o tema
        self._rotular_faixas()
        self._converter_o_tempo()
        # Os números escritos (o separador decimal pode ter mudado): a informação e o resumo dos chips.
        self._espera_das_divisoes.start()
        for traco, chip in self.chips.items():
            chip.definir(resumo=self._resumo(traco))
