"""A seção "Espectro" do inspetor: as opções de análise da vista de espectro ativa que não cabem na barra dela, e os
presets (``dados/espectros.py``: por enquanto, o da IEC 61000-4-7).

* **A janela** (a da ``api``: retangular, Hann, Blackman-Harris, flat-top, Kaiser, ou a padrão do método).
* **Os ciclos** da FFT sincronizada: os N primeiros ciclos inteiros do trecho, a partir do primeiro cruzamento por
  zero; "todos" usa o trecho inteiro. Nos outros métodos, não valem (o campo fica desligado).
* **O NW** do multitaper (o número de janelas e a largura do patamar).
* **Os presets**, um cartão cada: o nome, o que ele põe (com a fundamental medida no último espectro: 10 ou 12
  ciclos) e "Aplicar"; com as opções já as dele, o cartão diz "Aplicado".

As opções são da vista (todos os traços dela usam as mesmas). Cada mudança é um ``MudarOpcoesDaVista``: desfaz com
Ctrl+Z, como a barra da vista.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ... import idioma
from ...componentes.acessibilidade import rotular
from ...componentes.basicos import Botao
from ...componentes.numeros import decimal
from ...dados import espectros as esp
from ...modelo.comandos import MudarOpcoesDaVista
from ...modelo.objetos import Projeto, Vista
from ...tema.aplicar import aparencia
from ...tema.tokens import TAMANHOS


class CartaoDoPreset(QFrame):
    def __init__(self, preset: esp.PresetDoEspectro, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("cartao")
        self.preset = preset
        self.setToolTip(idioma.t(preset.dica))
        titulo = QLabel(preset.nome)
        titulo.setObjectName("titulo_preset")
        fonte = titulo.font()
        fonte.setBold(True)
        titulo.setFont(fonte)
        self.descricao = QLabel()
        self.descricao.setObjectName("rotulo")
        self.descricao.setWordWrap(True)
        self.aplicar = Botao(self.tr("Aplicar"))
        self.aplicar.setObjectName("aplicar_preset")
        topo = QHBoxLayout()
        topo.setSpacing(8)
        topo.addWidget(titulo, 1)
        topo.addWidget(self.aplicar)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(10, 8, 8, 8)
        coluna.setSpacing(4)
        coluna.addLayout(topo)
        coluna.addWidget(self.descricao)

    def mostrar(self, segue: bool, f1_hz: float | None) -> None:
        self.descricao.setText(self.preset.descricao(f1_hz, idioma.t))
        self.aplicar.setEnabled(not segue)
        self.aplicar.setText(self.tr("Aplicado") if segue else self.tr("Aplicar"))


class SecaoDoEspectro(QWidget):
    """``largura_do_rotulo``: a da coluna dos rótulos, para alinhar com as outras seções do inspetor."""

    def __init__(self, largura_do_rotulo: int = 0, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("secao_espectro")
        self.projeto: Projeto | None = None
        self.vista: Vista | None = None
        self._f1: Callable[[], float | None] = lambda: None

        self.janela = QComboBox()
        self.janela.setObjectName("janela_espectro")
        for nome, rotulo in esp.JANELAS.items():
            self.janela.addItem(decimal(idioma.t(rotulo)), nome)
        self.janela.setItemData(
            0,
            self.tr(
                "A retangular na FFT sincronizada (os harmônicos caem exatamente nos bins); "
                "a Hann no Welch e na FFT sem sincronizar"
            ),
            Qt.ItemDataRole.ToolTipRole,
        )
        self.janela.activated.connect(self._janela_escolhida)
        aparencia().mudou.connect(self._reescrever)
        self.ciclos = QSpinBox()
        self.ciclos.setObjectName("ciclos_espectro")
        self.ciclos.setRange(0, esp.MAXIMO_DE_CICLOS)
        self.ciclos.setSpecialValueText(self.tr("todos"))  # o 0: o trecho inteiro
        self.ciclos.setKeyboardTracking(False)
        self._dica_dos_ciclos = self.tr(
            "A FFT sincronizada só nos N primeiros ciclos inteiros do trecho, a partir do "
            "primeiro cruzamento por zero (o --fft N da CLI)"
        )
        self.ciclos.valueChanged.connect(self._ciclos_mudaram)
        campos = QGridLayout()
        campos.setContentsMargins(0, 0, 0, 0)
        campos.setHorizontalSpacing(8)
        campos.setVerticalSpacing(6)
        self.nw = QDoubleSpinBox()
        self.nw.setObjectName("nw_do_multitaper")
        self.nw.setRange(1.0, 32.0)
        self.nw.setSingleStep(0.5)
        self.nw.setDecimals(1)
        self.nw.setKeyboardTracking(False)
        self._dica_do_nw = self.tr(
            "O multitaper usa 2·NW − 1 janelas: mais delas, menos variância, e um patamar mais largo em volta de cada tom "
            "(±NW bins)"
        )
        self.nw.valueChanged.connect(self._nw_mudou)
        for linha, (rotulo, campo) in enumerate(
            ((self.tr("Janela"), self.janela), (self.tr("Ciclos"), self.ciclos), ("NW", self.nw))
        ):
            texto = QLabel(rotulo)
            texto.setObjectName("rotulo_campo")
            fonte = texto.font()
            fonte.setPixelSize(TAMANHOS["secundario"])
            texto.setFont(fonte)
            campos.addWidget(texto, linha, 0, Qt.AlignmentFlag.AlignVCenter)
            campos.addWidget(campo, linha, 1)
            rotular(rotulo, campo)
        campos.setColumnMinimumWidth(0, largura_do_rotulo)
        campos.setColumnStretch(1, 1)
        self.cartoes = [CartaoDoPreset(p) for p in esp.PRESETS_DO_ESPECTRO]
        self.acoes: list[QAction] = []  # para a paleta de comandos
        for cartao in self.cartoes:
            cartao.aplicar.clicked.connect(lambda _=False, p=cartao.preset: self.aplicar(p))
            acao = QAction(self.tr("Aplicar o preset {} ao espectro").format(cartao.preset.nome), self)
            acao.setToolTip(cartao.preset.dica)
            acao.triggered.connect(lambda _=False, p=cartao.preset: self.aplicar(p))
            self.acoes.append(acao)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(8)
        coluna.addLayout(campos)
        for cartao in self.cartoes:
            coluna.addWidget(cartao)

    # ------------------------------------------------------------------ a vista

    def mostrar(
        self, projeto: Projeto | None, vista: Vista | None, f1: Callable[[], float | None] | None = None
    ) -> None:
        """As opções de ``vista`` (de espectro); ``f1()`` dá a fundamental do último espectro dela (ou None)."""
        if self.vista is not vista:
            if self.vista is not None and isValid(self.vista):
                self.vista.mudou.disconnect(self._vista_mudou)
            if vista is not None:
                vista.mudou.connect(self._vista_mudou)
        self.projeto, self.vista = projeto, vista
        self._f1 = f1 or (lambda: None)
        self.atualizar()

    def _vista_mudou(self, _vista, campos) -> None:
        if "opcoes" in campos and isValid(self):
            self.atualizar()

    def atualizar(self) -> None:
        """Os campos e os cartões nas opções de agora (outra conta trouxe outra fundamental, um desfazer)."""
        o = self._opcoes()
        if o is None:
            return
        self.janela.setCurrentIndex(max(0, self.janela.findData(o.janela)))
        self.ciclos.blockSignals(True)
        self.ciclos.setValue(o.ciclos or 0)
        self.ciclos.blockSignals(False)
        fft = o.metodo == "fft"
        self.ciclos.setEnabled(fft)
        self.ciclos.setToolTip(self._dica_dos_ciclos if fft else self.tr("Os ciclos valem só na FFT sincronizada"))
        multitaper = o.metodo == "multitaper"
        self.janela.setEnabled(not multitaper)
        self.nw.blockSignals(True)
        self.nw.setValue(float(o.nw))
        self.nw.blockSignals(False)
        self.nw.setEnabled(multitaper)
        self.nw.setToolTip(self._dica_do_nw if multitaper else self.tr("O NW vale só no multitaper"))
        f1 = self._f1()
        for cartao in self.cartoes:
            cartao.mostrar(cartao.preset.segue(o, f1), f1)

    # ------------------------------------------------------------------ as mudanças

    def _opcoes(self) -> esp.OpcoesDoEspectro | None:
        opcoes = self.vista.opcoes if self.vista is not None else None
        return opcoes if isinstance(opcoes, esp.OpcoesDoEspectro) else None

    def _mudar(self, opcoes, texto: str) -> None:
        if self.vista is None or self.projeto is None or opcoes == self.vista.opcoes:
            return
        self.projeto.pilha.push(MudarOpcoesDaVista(self.vista, opcoes, texto=texto))

    def _reescrever(self, _tema=None) -> None:
        """Os nomes das janelas, com o separador decimal de agora (o β da Kaiser)."""
        for i in range(self.janela.count()):
            self.janela.setItemText(i, decimal(idioma.t(esp.JANELAS[self.janela.itemData(i)])))

    def _janela_escolhida(self, indice: int) -> None:
        if (o := self._opcoes()) is not None:
            self._mudar(
                o.com(janela=self.janela.itemData(indice)),
                self.tr("Janela {}").format(self.janela.itemText(indice)),
            )

    def _ciclos_mudaram(self, valor: int) -> None:
        if (o := self._opcoes()) is not None:
            self._mudar(
                o.com(ciclos=valor or None),
                self.tr("Ciclos da FFT: {}").format(valor or self.tr("todos")),
            )

    def _nw_mudou(self, valor: float) -> None:
        if (o := self._opcoes()) is not None:
            self._mudar(o.com(nw=valor), self.tr("NW do multitaper: {}").format(decimal(f"{valor:g}")))

    def aplicar(self, preset: esp.PresetDoEspectro) -> None:
        if (o := self._opcoes()) is not None:
            self._mudar(preset.aplicar(o, self._f1()), self.tr("Aplicar a {}").format(preset.nome))
