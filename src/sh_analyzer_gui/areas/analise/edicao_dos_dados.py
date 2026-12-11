"""A edição dos dados no gráfico do tempo (DAD-01): o botão "Editar os dados" abre a seleção de um trecho sobre os traços e
a barra dela, e o "Recortar" fica só com ele.

* **O trecho** é escolhido no gráfico: arrastar desenha um novo, e as bordas se arrastam; o que vai sair aparece apagado.
  O tempo de cada lado também se digita, em segundos ou na hora do relógio da placa.
* **O recorte** vale para as capturas da vista. O gráfico desliza até o trecho enquanto a captura nova é gravada, e ela
  entra já desenhada no lugar da antiga (``recortar.py``): para quem olha, o resto some. O original não muda, e o Desfazer
  o traz de volta, com a janela de antes.

* **O Tirar** e o menu ao lado dele são as outras edições (DAD-02, ``outras_edicoes.py``): ficar sem o trecho, dividir a
  captura nas bordas dele, um arquivo por região marcada, marcar o trecho como ruim e as opções do recorte."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QLabel, QMenu, QToolButton, QWidget

from ...ajuda import botao_de_ajuda
from ...componentes.basicos import Botao, repolir
from ...componentes.campo_de_tempo import CampoDeTempo
from ...componentes.fluxo import LayoutDeFluxo
from ...componentes.numeros import formatar_bytes
from ...componentes.relogio import escrever_tempo
from ...graficos.selecao_de_trecho import SelecaoDeTrecho
from ...tema.icones import IconeDoTema
from .recortar import extensao_dos_dados, o_que_fica_de_fora, planos_da_vista, relogio_da_vista, trecho_do_plano

if TYPE_CHECKING:
    from .vista_tempo import VistaDeTempo

MARGEM_INICIAL = 0.2
"""A seleção nova deixa esta fração da janela de cada lado: as duas bordas aparecem, prontas para arrastar."""


ESPERA_DO_AVISO_MS = 200


class BarraDeEdicao(QFrame):
    """Os tempos do trecho, o que ele tem e os botões."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("barra_de_edicao")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        fluxo = LayoutDeFluxo(self, espaco=8)
        fluxo.setContentsMargins(10, 4, 10, 4)
        self.de, self.ate = CampoDeTempo(), CampoDeTempo()
        for campo, nome in ((self.de, "de_da_edicao"), (self.ate, "ate_da_edicao")):
            campo.setObjectName(nome)
            campo.setFixedWidth(campo.fontMetrics().averageCharWidth() * 15)
        self.resumo = QLabel()
        self.resumo.setObjectName("resumo_da_edicao")
        self.recortar = Botao(self.tr("Recortar"), "primario", "recortar")
        self.recortar.setObjectName("recortar_o_trecho")
        self.recortar.setToolTip(self.tr("Ficar só com o trecho (Enter). O Ctrl+Z traz o resto de volta"))
        self.tirar = Botao(self.tr("Tirar"), "secundario")
        self.tirar.setObjectName("tirar_o_trecho")
        self.tirar.setToolTip(
            self.tr("Ficar sem o trecho: o que vem antes e o que vem depois viram duas capturas, cada uma na hora dela")
        )
        self.mais = QToolButton()
        self.mais.setObjectName("mais_do_recorte")
        self.mais.setProperty("variante", "fantasma")
        self.mais.setToolTip(self.tr("As outras edições"))
        self.mais.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.mais)
        menu.setToolTipsVisible(True)
        self.opcoes = menu.addAction(self.tr("Escolher os canais, a taxa e o arquivo…"))
        self.opcoes.setObjectName("opcoes_do_recorte")
        self.dividir = menu.addAction(self.tr("Dividir a captura nas bordas do trecho"))
        self.dividir.setObjectName("dividir_nas_bordas")
        self.regioes = menu.addAction(self.tr("Recortar as regiões marcadas, um arquivo para cada"))
        self.regioes.setObjectName("recortar_as_regioes")
        menu.addSeparator()
        self.ruim = menu.addAction(self.tr("Marcar o trecho como ruim"))
        self.ruim.setObjectName("marcar_como_ruim")
        self.ruim.setToolTip(self.tr("As contas e as estatísticas pulam o trecho; as amostras não mudam"))
        self.bom = menu.addAction(self.tr("Tirar a marca de ruim do trecho"))
        self.bom.setObjectName("desmarcar_o_ruim")
        self.mais.setMenu(menu)
        self.fechar = QToolButton()
        self.fechar.setObjectName("fechar_a_edicao")
        self.fechar.setProperty("variante", "fantasma")
        self.fechar.setToolTip(self.tr("Fechar a edição sem recortar (Esc)"))
        for botao, icone in ((self.mais, "ajustes"), (self.fechar, "x")):
            botao.setAutoRaise(True)
            botao.setIconSize(QSize(16, 16))
            IconeDoTema(botao, icone, "texto2")
        rotulos = QLabel(self.tr("De")), QLabel(self.tr("até"))
        for rotulo in (*rotulos, self.resumo):  # na altura dos campos: o fluxo alinha por cima
            rotulo.setMinimumHeight(self.de.sizeHint().height())
        for widget in (
            rotulos[0],
            self.de,
            rotulos[1],
            self.ate,
            self.recortar,
            self.tirar,
            self.mais,
            self.fechar,
            botao_de_ajuda("recortar"),
            self.resumo,  # por último: numa vista estreita, é só ele que desce para a linha de baixo
        ):
            fluxo.addWidget(widget)


class EdicaoDosDados(QObject):
    """A edição numa vista de tempo. ``recortePedido(a, b)``: o "Recortar", com o trecho no tempo da vista;
    ``opcoesPedidas(a, b)``: o diálogo dele; ``retiradaPedida(a, b)``: ficar sem o trecho; ``divisaoPedida(a, b)``: cortar
    nos dois tempos (ou num só, iguais); ``regioesPedidas()``: um arquivo por região das anotações;
    ``marcaPedida(a, b, ruim)``: marcar o trecho como ruim, ou tirar a marca."""

    recortePedido = Signal(float, float)
    opcoesPedidas = Signal(float, float)
    retiradaPedida = Signal(float, float)
    divisaoPedida = Signal(float, float)
    regioesPedidas = Signal()
    marcaPedida = Signal(float, float, bool)

    def __init__(self, vista: VistaDeTempo):
        super().__init__(vista)
        self.vista = vista
        self.selecao = SelecaoDeTrecho(self)
        self.barra = BarraDeEdicao(vista)
        self.barra.hide()
        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(ESPERA_DO_AVISO_MS)
        self._espera.timeout.connect(self._avisar_do_que_sai)
        self.selecao.mudou.connect(self._mostrar)
        self.barra.de.valorMudou.connect(lambda a: self._digitou(a, None))
        self.barra.ate.valorMudou.connect(lambda b: self._digitou(None, b))
        self.barra.recortar.clicked.connect(self.recortar)
        for acao, pedido in (
            (self.barra.tirar.clicked, self.retiradaPedida),
            (self.barra.opcoes.triggered, self.opcoesPedidas),
            (self.barra.dividir.triggered, self.divisaoPedida),
        ):
            acao.connect(lambda _=False, pedido=pedido: self._pedir(pedido))
        self.barra.regioes.triggered.connect(lambda: self.regioesPedidas.emit())
        self.barra.ruim.triggered.connect(lambda: self._pedir(self.marcaPedida, True))
        self.barra.bom.triggered.connect(lambda: self._pedir(self.marcaPedida, False))
        self.barra.fechar.clicked.connect(lambda: self.abrir(False))
        for campo in (self.barra.de, self.barra.ate):
            campo.returnPressed.connect(vista.grafico.setFocus)  # um segundo Enter recorta
        # O Enter vale com o foco no gráfico; num campo, ele confirma o que foi digitado.
        self._enter = QShortcut(QKeySequence(Qt.Key.Key_Return), vista.grafico)
        self._enter.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._enter.setEnabled(False)
        self._enter.activated.connect(self.recortar)

    @property
    def aberta(self) -> bool:
        return self.selecao.trecho is not None

    def abrir(self, abrir: bool = True) -> None:
        """Liga a seleção (nos cursores ligados, ou dentro da janela) e mostra a barra, ou fecha as duas."""
        v = self.vista
        limites = extensao_dos_dados(v) if abrir else None
        ligar = limites is not None
        if ligar and not self.aberta:
            self.barra.de.relogio = self.barra.ate.relogio = relogio_da_vista(v)
            self.selecao.ligar(self._trecho_inicial(limites), limites)
        elif not ligar:
            self.selecao.desligar()
        self.barra.setVisible(ligar)
        self._enter.setEnabled(ligar)
        if ligar:
            v.grafico.setFocus()
        if v.acao_editar.isChecked() != ligar:
            v.acao_editar.setChecked(ligar)

    def _trecho_inicial(self, limites: tuple[float, float]) -> tuple[float, float]:
        cursores = self.vista.cursores
        if cursores is not None and max(cursores) > limites[0] and min(cursores) < limites[1]:
            return min(cursores), max(cursores)
        a, b = self.vista.janela_de_tempo() or limites
        a, b = max(a, limites[0]), min(b, limites[1])
        if not b > a:
            a, b = limites
        folga = MARGEM_INICIAL * (b - a)
        return a + folga, b - folga

    def recortar(self) -> None:
        if self.selecao.trecho is not None and self.barra.recortar.isEnabled():
            self.recortePedido.emit(*self.selecao.trecho)

    def _pedir(self, pedido, *mais) -> None:
        if self.selecao.trecho is not None:
            pedido.emit(*self.selecao.trecho, *mais)

    # ------------------------------------------------------------------ a barra

    def _digitou(self, a: float | None, b: float | None) -> None:
        if self.selecao.trecho is not None:
            de, ate = self.selecao.trecho
            self.selecao.definir(de if a is None else a, ate if b is None else b)

    def _mostrar(self) -> None:
        if self.selecao.trecho is None:
            return
        a, b = self.selecao.trecho
        barra, relogio = self.barra, self.barra.de.relogio
        barra.de.definir_valor(a)
        barra.ate.definir_valor(b)
        for campo, valor in ((barra.de, a), (barra.ate, b)):
            campo.setToolTip(
                self.tr("O tempo deste lado: segundos (1 800,3), 300 ms ou 30 min")
                if relogio is None
                else self.tr("O tempo deste lado, em segundos ou na hora do relógio da placa: {}").format(
                    relogio.hora(valor, 6)
                )
            )
        planos, motivo = planos_da_vista(self.vista, a, b)
        partes = [escrever_tempo(b - a)]
        if relogio is not None:
            partes.append(f"{relogio.hora(a, 1)} – {relogio.hora(b, 1)}")
        if planos:
            partes.append(formatar_bytes(sum(plano.bytes for _f, plano in planos)))
        barra.resumo.setText(" · ".join(partes))
        barra.resumo.setToolTip(motivo)
        barra.recortar.setEnabled(bool(planos))
        self._espera.start()

    def _avisar_do_que_sai(self) -> None:
        """O que sai das vistas e das figuras com o recorte, na dica do resumo (percorre o projeto: espera a seleção parar)."""
        if self.selecao.trecho is None:
            return
        planos, _motivo = planos_da_vista(self.vista, *self.selecao.trecho)
        fora: list[str] = []
        for fonte, plano in planos:
            fora += o_que_fica_de_fora(self.vista.projeto, trecho_do_plano(fonte, plano))
        if fora:
            lista = "; ".join(dict.fromkeys(fora))
            self.barra.resumo.setToolTip(self.tr("Fica de fora do trecho, e volta com o Desfazer: {}.").format(lista))
        self.barra.resumo.setProperty("nivel", "aviso" if fora else "")
        repolir(self.barra.resumo)


__all__ = ["BarraDeEdicao", "EdicaoDosDados"]
