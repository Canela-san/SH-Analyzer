"""A seção Processamento do inspetor do traço (docs/gui-plan.md, 9.4 e 7.2): a cadeia de transformações.

Cada etapa é um cartão: a chave liga e desliga, o resumo (clicar nele abre os parâmetros), as setas para subir e
descer na ordem e o ×. "Adicionar etapa" abre o menu das etapas; as mesmas ações estão na paleta de comandos
(Ctrl+K: "Adicionar etapa: passa-altas"). **Cada mudança é um comando de desfazer** (``MudarTracos`` com a cadeia
nova). Com vários traços selecionados e a mesma cadeia, a mudança vale para todos; com cadeias diferentes, a seção
pede para selecionar um só.

**Os padrões pensam na precisão:** a correção de sonda entra no começo da cadeia (a sonda age sobre o sinal antes de
qualquer filtro, e é a ordem da CLI); o passa-altas começa em 2 kHz (o início da faixa dos supraharmônicos); o
passa-baixas, abaixo da Nyquist do canal. Um corte que não serve para o canal (acima da Nyquist) não entra: o campo
fica vermelho, com o motivo.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import supraharmonicos.api as api
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import formatar_si
from ...dados.cadeia import (
    Cadeia,
    CorrecaoSonda,
    Derivar,
    Envoltoria,
    Etapa,
    EtapaInvalida,
    Expressao,
    Filtro,
    FrequenciaInstantanea,
    Integrar,
    RemoverDC,
    RMSMovel,
)
from ...idioma import N_, t
from ...modelo.comandos import MudarTracos
from ...modelo.objetos import Projeto, Traco

if TYPE_CHECKING:
    from ...controle_do_projeto import Dialogos

NOMES_DOS_FILTROS = {
    "passa_altas": N_("Passa-altas"),
    "passa_baixas": N_("Passa-baixas"),
    "passa_faixa": N_("Passa-faixa"),
    "rejeita_faixa": N_("Rejeita-faixa"),
}
CORTE_DOS_SUPRAHARMONICOS = 2000.0
TETO_DOS_SUPRAHARMONICOS = 150_000.0


def _abaixo_da_nyquist(taxa_hz: float) -> float:
    """O corte superior padrão: 150 kHz (o fim da faixa dos supraharmônicos) ou 80 % da Nyquist, o menor, em kHz
    redondo (numa taxa baixa, a de uma crista seguida, em dois algarismos)."""
    teto = 0.4 * taxa_hz
    redondo = round(teto / 1000.0) * 1000.0 if teto >= 10_000.0 else float(f"{teto:.2g}")
    return float(min(TETO_DOS_SUPRAHARMONICOS, redondo))


def _corte_de_baixo(taxa_hz: float) -> float:
    """O corte inferior padrão: 2 kHz (o começo dos supraharmônicos) ou, numa taxa em que ele não cabe, um décimo do superior."""
    alto = _abaixo_da_nyquist(taxa_hz)
    return CORTE_DOS_SUPRAHARMONICOS if alto > CORTE_DOS_SUPRAHARMONICOS else alto / 10.0


def nova_etapa(chave: str, taxa_hz: float) -> Etapa:
    """A etapa nova de ``chave``, com os padrões para um canal a ``taxa_hz``."""
    if chave in EXPRESSOES_PRONTAS:
        return Expressao(EXPRESSOES_PRONTAS[chave][0])
    return _ETAPAS_NOVAS[chave](taxa_hz)


_ETAPAS_NOVAS: dict[str, Callable[[float], Etapa]] = {
    "passa_altas": lambda fs: Filtro("passa_altas", (_corte_de_baixo(fs),)),
    "passa_baixas": lambda fs: Filtro("passa_baixas", (_abaixo_da_nyquist(fs),)),
    "passa_faixa": lambda fs: Filtro("passa_faixa", (_corte_de_baixo(fs), _abaixo_da_nyquist(fs))),
    "rejeita_faixa": lambda _fs: Filtro("rejeita_faixa", (45.0, 65.0), 2),  # a fundamental da rede
    "correcao_sonda": lambda _fs: CorrecaoSonda(),
    "remover_dc": lambda _fs: RemoverDC(),
    "derivar": lambda _fs: Derivar(),
    "integrar": lambda fs: Integrar(max(1.0, min(5.0, fs / 4))),
    "rms_movel": lambda _fs: RMSMovel(),
    "envoltoria": lambda fs: Envoltoria(min(20.0, fs / 8)),
    "frequencia_instantanea": lambda _fs: FrequenciaInstantanea(60.0),
}
"""As etapas novas, pela taxa do canal em que entram (:func:`nova_etapa`)."""


EXPRESSOES_PRONTAS = {
    "expressao": ("a", N_("Expressão…")),
    "a_menos_b": ("a - c1", N_("A − B (a diferença)")),
    "a_vezes_b": ("a * c1", N_("A × B (a potência instantânea)")),
    "a_sobre_b": ("a / c1", N_("A ÷ B (a razão)")),
}
"""As expressões prontas do menu (a de c1; o canal muda no campo da etapa)."""

ETAPAS_NOVAS = (
    ("passa_altas", N_("Passa-altas")),
    ("passa_baixas", N_("Passa-baixas")),
    ("passa_faixa", N_("Passa-faixa")),
    ("rejeita_faixa", N_("Rejeita-faixa")),
    ("correcao_sonda", N_("Correção de sonda")),
    ("remover_dc", N_("Remover o DC")),
    ("derivar", N_("Derivar")),
    ("integrar", N_("Integrar")),
    ("rms_movel", N_("RMS móvel")),
    ("envoltoria", N_("Envoltória (Hilbert)")),
    ("frequencia_instantanea", N_("Frequência instantânea")),
    *((chave, nome) for chave, (_e, nome) in EXPRESSOES_PRONTAS.items()),
)

NOMES_DAS_ETAPAS = {
    Derivar: N_("Derivar"),
    Integrar: N_("Integrar"),
    RMSMovel: N_("RMS móvel"),
    Envoltoria: N_("Envoltória"),
    FrequenciaInstantanea: N_("Frequência instantânea"),
    Expressao: N_("Expressão"),
}
PARAMETROS_DAS_ETAPAS = {
    Integrar: (
        (
            "corte_hz",
            "Corte do passa-altas",
            "Hz",
            1.0,
            "Abaixo de ~10× o corte, a integral perde amplitude e "
            "fase (a 10×, 0,5 % e 5,7°); um corte baixo pede uma memória longa",
        ),
    ),
    RMSMovel: (
        (
            "janela_ms",
            "Janela",
            "s",
            1e-3,
            "A janela centrada do RMS; use ciclos inteiros da fundamental (16,667 ms a 60 Hz, 20 ms a 50 Hz)",
        ),
    ),
    Envoltoria: (
        (
            "freq_min_hz",
            "Frequência mínima",
            "Hz",
            1.0,
            "A menor frequência que a envoltória acompanha sem erro (o FIR de Hilbert tem 8 períodos dela)",
        ),
    ),
    FrequenciaInstantanea: (
        (
            "nominal_hz",
            "Frequência nominal",
            "Hz",
            1.0,
            "O passa-faixa em volta dela (de 0,5× a 2×) tira os harmônicos antes dos cruzamentos por zero",
        ),
    ),
}
"""Os parâmetros numéricos de cada etapa: o campo, o rótulo, a unidade do campo, o fator do campo para a etapa e a
dica."""
EXPLICACOES = {
    Derivar: "A derivada no tempo, pela diferença central (× a taxa). A unidade vira a do canal por segundo.",
    RemoverDC: "Tira a média do canal inteiro (calculada uma vez, das amostras), passada pelas etapas de antes. O "
    "traço não muda de altura a cada pan.",
}


def inserir(cadeia: Cadeia, etapa: Etapa) -> Cadeia:
    """A cadeia com ``etapa``: a correção de sonda no começo (antes de qualquer filtro, como a sonda age), as outras
    no fim."""
    if isinstance(etapa, CorrecaoSonda):
        return Cadeia((etapa, *cadeia.etapas))
    return Cadeia((*cadeia.etapas, etapa))


def nome_da_etapa(etapa: Etapa) -> str:
    if isinstance(etapa, Filtro):
        return t(NOMES_DOS_FILTROS[etapa.filtro])
    if isinstance(etapa, CorrecaoSonda):
        return t("Correção de sonda")
    return t(NOMES_DAS_ETAPAS.get(type(etapa), N_("Remover o DC")))


def frase_da_etapa(etapa: Etapa) -> str:
    """A etapa com os números dela, por extenso: "Passa-baixas de 2 kHz, ordem 4"."""
    if isinstance(etapa, Filtro):
        cortes = t(" a ").join(formatar_si(c, "Hz", 4) for c in etapa.cortes)
        return t("{} de {}, ordem {}").format(nome_da_etapa(etapa), cortes, etapa.ordem)
    if isinstance(etapa, (RemoverDC, Derivar)):
        return nome_da_etapa(etapa)
    return f"{nome_da_etapa(etapa)} ({etapa.resumo()})"


class CartaoDeEtapa(QFrame):
    """Um cartão da cadeia. ``etapaMudou(etapa_nova, texto)``: os parâmetros (ou a chave) mudaram; ``mover(passo)``,
    ``remover()`` e ``abrir()``: os botões."""

    etapaMudou = Signal(object, str)
    mover = Signal(int)
    remover = Signal()
    abrir = Signal()

    def __init__(
        self,
        etapa: Etapa,
        indice: int,
        total: int,
        aberto: bool,
        taxas: list[float],
        escolher_perfil: Callable[[], str | None],
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("cartao_etapa")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.etapa, self.taxas, self._escolher_perfil = etapa, taxas, escolher_perfil
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(8, 6, 6, 6)
        coluna.setSpacing(6)
        topo = QHBoxLayout()
        topo.setSpacing(4)
        self.chave = QCheckBox()
        self.chave.setObjectName("chave_etapa")
        self.chave.setChecked(etapa.ligada)
        self.chave.setToolTip(self.tr("Ligar ou desligar a etapa (desligada, ela fica na cadeia sem ser aplicada)"))
        self.chave.clicked.connect(
            lambda marcada: self.etapaMudou.emit(
                replace(etapa, ligada=bool(marcada)), self.tr("Ligar") if marcada else self.tr("Desligar")
            )
        )
        self.resumo = QToolButton()
        self.resumo.setObjectName("resumo_etapa")
        self.resumo.setText(
            f"{nome_da_etapa(etapa)} · {etapa.resumo()}"
            if not isinstance(etapa, (RemoverDC, Derivar))
            else nome_da_etapa(etapa)
        )
        self.resumo.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.resumo.setAutoRaise(True)
        self.resumo.setCheckable(True)
        self.resumo.setChecked(aberto)
        self.resumo.setToolTip(self.tr("Abrir os parâmetros"))
        self.resumo.clicked.connect(lambda _=False: self.abrir.emit())
        topo.addWidget(self.chave)
        topo.addWidget(self.resumo, 1)
        for texto, dica, passo, habilitado in (
            ("▲", self.tr("Subir na cadeia"), -1, indice > 0),
            ("▼", self.tr("Descer na cadeia"), 1, indice < total - 1),
        ):
            b = QToolButton()
            b.setObjectName("subir_etapa" if passo < 0 else "descer_etapa")
            b.setText(texto)
            b.setToolTip(dica)
            b.setAutoRaise(True)
            b.setEnabled(habilitado)
            b.clicked.connect(lambda _=False, p=passo: self.mover.emit(p))
            topo.addWidget(b)
        tirar = QToolButton()
        tirar.setObjectName("remover_etapa")
        tirar.setText("×")
        tirar.setToolTip(self.tr("Tirar a etapa da cadeia"))
        tirar.setAutoRaise(True)
        tirar.clicked.connect(lambda _=False: self.remover.emit())
        topo.addWidget(tirar)
        coluna.addLayout(topo)
        self.parametros = QWidget()
        self.parametros.setObjectName("parametros_etapa")
        self._montar_parametros()
        self.parametros.setVisible(aberto)
        coluna.addWidget(self.parametros)

    def so_os_parametros(self) -> None:
        """Sem a chave, o resumo e os botões da cadeia: a etapa sozinha num diálogo."""
        self.setObjectName("etapa_sozinha")
        self.setFrameShape(QFrame.Shape.NoFrame)
        for botao in self.findChildren(QAbstractButton, options=Qt.FindChildOption.FindDirectChildrenOnly):
            botao.hide()

    # ------------------------------------------------------------------ os parâmetros de cada tipo

    def _montar_parametros(self) -> None:
        grade = QGridLayout(self.parametros)
        grade.setContentsMargins(22, 0, 0, 0)
        grade.setHorizontalSpacing(8)
        grade.setVerticalSpacing(4)
        etapa = self.etapa
        if isinstance(etapa, Filtro):
            self.tipo = QComboBox()
            self.tipo.setObjectName("tipo_filtro")
            for chave, nome in NOMES_DOS_FILTROS.items():
                self.tipo.addItem(t(nome), chave)
            self.tipo.setCurrentIndex(list(NOMES_DOS_FILTROS).index(etapa.filtro))
            self.tipo.activated.connect(self._tipo_escolhido)
            grade.addWidget(QLabel(self.tr("Tipo")), 0, 0)
            grade.addWidget(self.tipo, 0, 1)
            self.cortes = []
            rotulos = (
                [self.tr("Corte")] if len(etapa.cortes) == 1 else [self.tr("Corte inferior"), self.tr("Corte superior")]
            )
            for i, (rotulo, corte) in enumerate(zip(rotulos, etapa.cortes)):
                campo = CampoComUnidade("Hz", corte, minimo=0.0, digitos=5)
                campo.setObjectName(f"corte_{i}")
                campo.valorMudou.connect(lambda v, k=i: self._corte_mudou(k, v))
                self.cortes.append(campo)
                grade.addWidget(QLabel(rotulo), 1 + i, 0)
                grade.addWidget(campo, 1 + i, 1)
            self.ordem = QSpinBox()
            self.ordem.setObjectName("ordem_filtro")
            self.ordem.setRange(1, api.ORDEM_MAXIMA_DO_FILTRO)
            self.ordem.setValue(etapa.ordem)
            self.ordem.setKeyboardTracking(False)
            self.ordem.setToolTip(
                self.tr(
                    "Butterworth de fase zero: o filtro passa duas vezes (ida e volta), e a "
                    "atenuação fora da banda é o dobro da desta ordem"
                )
            )
            self.ordem.valueChanged.connect(lambda v: self._propor(replace(etapa, ordem=int(v)), self.ordem))
            grade.addWidget(QLabel(self.tr("Ordem")), 1 + len(etapa.cortes), 0)
            grade.addWidget(self.ordem, 1 + len(etapa.cortes), 1)
        elif isinstance(etapa, CorrecaoSonda):
            self.perfil = QComboBox()
            self.perfil.setObjectName("perfil_sonda")
            self.perfil.addItem(self.tr("Automático (o da captura)"), None)
            if etapa.perfil is not None:
                self.perfil.addItem(etapa.perfil, etapa.perfil)
                self.perfil.setCurrentIndex(1)
            self.perfil.addItem(self.tr("Escolher um arquivo…"), "escolher")
            self.perfil.activated.connect(self._perfil_escolhido)
            grade.addWidget(QLabel(self.tr("Perfil")), 0, 0)
            grade.addWidget(self.perfil, 0, 1)
            self.problema = QLabel()
            self.problema.setObjectName("problema_etapa")
            self.problema.setWordWrap(True)
            self.problema.hide()
            grade.addWidget(self.problema, 1, 0, 1, 2)
        elif isinstance(etapa, Expressao):
            self.expressao = QLineEdit(etapa.expressao)
            self.expressao.setObjectName("expressao_etapa")
            self.expressao.setToolTip(
                self.tr(
                    "a é o traço; c0, c1… os canais da captura (na unidade física). Valem + − × ÷ ^, os parênteses, pi, e "
                    "e as funções abs, sqrt, exp, log, log10, sin, cos, tan, atan, sign, min, max, atan2 e hypot. Use o "
                    "ponto nos decimais."
                )
            )
            self.expressao.editingFinished.connect(self._expressao_mudou)
            self.unidade_da_saida = QLineEdit(etapa.unidade_da_saida)
            self.unidade_da_saida.setObjectName("unidade_da_expressao")
            self.unidade_da_saida.setPlaceholderText(self.tr("a da entrada"))
            self.unidade_da_saida.setToolTip(
                self.tr("A unidade do resultado (W para a × b com V e A); vazia, a da entrada")
            )
            self.unidade_da_saida.editingFinished.connect(self._expressao_mudou)
            grade.addWidget(QLabel(self.tr("Conta")), 0, 0)
            grade.addWidget(self.expressao, 0, 1)
            grade.addWidget(QLabel(self.tr("Unidade")), 1, 0)
            grade.addWidget(self.unidade_da_saida, 1, 1)
            self.problema = QLabel()
            self.problema.setObjectName("problema_etapa")
            self.problema.setWordWrap(True)
            self.problema.hide()
            grade.addWidget(self.problema, 2, 0, 1, 2)
        elif type(etapa) in PARAMETROS_DAS_ETAPAS:
            self.campos = {}
            for linha, (campo, rotulo, unidade, fator, dica) in enumerate(PARAMETROS_DAS_ETAPAS[type(etapa)]):
                editor = CampoComUnidade(unidade, getattr(etapa, campo) * fator, minimo=0.0, digitos=5)
                editor.setObjectName(f"parametro_{campo}")
                editor.setToolTip(self.tr(dica))
                editor.valorMudou.connect(lambda v, c=campo, f=fator: self._parametro_mudou(c, v / f))
                self.campos[campo] = editor
                grade.addWidget(QLabel(self.tr(rotulo)), linha, 0)
                grade.addWidget(editor, linha, 1)
        else:
            texto = QLabel(self.tr(EXPLICACOES.get(type(etapa), EXPLICACOES[RemoverDC])))
            texto.setWordWrap(True)
            grade.addWidget(texto, 0, 0, 1, 2)
        grade.setColumnStretch(1, 1)

    def _parametro_mudou(self, campo: str, valor: float) -> None:
        try:
            nova = replace(self.etapa, **{campo: valor})
        except EtapaInvalida as e:
            self.campos[campo].marcar_invalido(str(e))
            return
        self._propor(nova, self.campos[campo])

    def _expressao_mudou(self) -> None:
        try:
            nova = replace(
                self.etapa, expressao=self.expressao.text(), unidade_da_saida=self.unidade_da_saida.text().strip()
            )
        except EtapaInvalida as e:
            self.problema.setText(str(e))
            self.problema.show()
            return
        self.problema.hide()
        self._propor(nova, self.expressao)

    def _propor(self, etapa: Etapa, campo=None, texto: str = "") -> bool:
        """Manda a etapa nova se ela vale para todos os canais selecionados; senão, marca o campo."""
        try:
            if isinstance(etapa, Filtro):
                for taxa in self.taxas:
                    api.validar_filtro(etapa.filtro, etapa.cortes, etapa.ordem, taxa)
            elif type(etapa) in PARAMETROS_DAS_ETAPAS:
                from ...dados.cadeia import ContextoDaCadeia

                for taxa in self.taxas:
                    etapa.validar(ContextoDaCadeia(taxa))
        except api.ErroSHAN as e:
            if isinstance(campo, CampoComUnidade):
                campo.marcar_invalido(str(e))
            elif campo is not None:
                campo.setToolTip(str(e))
            return False
        if etapa != self.etapa:
            self.etapaMudou.emit(etapa, texto or self.tr("Mudar"))
        return True

    def _tipo_escolhido(self, _indice: int) -> None:
        etapa = cast(Filtro, self.etapa)  # o campo só existe no cartão de um filtro
        novo = self.tipo.currentData()
        if novo == etapa.filtro:
            return
        dois = novo in ("passa_faixa", "rejeita_faixa")
        if dois and len(etapa.cortes) == 1:
            cortes = (
                (etapa.cortes[0], _abaixo_da_nyquist(min(self.taxas)))
                if etapa.cortes[0] < _abaixo_da_nyquist(min(self.taxas))
                else (45.0, 65.0)
            )
        elif not dois and len(etapa.cortes) == 2:
            cortes = (etapa.cortes[0] if novo == "passa_altas" else etapa.cortes[1],)
        else:
            cortes = etapa.cortes
        try:
            nova = Filtro(novo, cortes, etapa.ordem, ligada=etapa.ligada)
        except EtapaInvalida as e:
            self.tipo.setToolTip(str(e))
            return
        if not self._propor(nova, self.tipo):
            self.tipo.setCurrentIndex(list(NOMES_DOS_FILTROS).index(etapa.filtro))

    def _corte_mudou(self, indice: int, valor: float) -> None:
        etapa = cast(Filtro, self.etapa)
        cortes = list(etapa.cortes)
        cortes[indice] = valor
        try:
            nova = replace(etapa, cortes=tuple(cortes))
        except EtapaInvalida as e:
            self.cortes[indice].marcar_invalido(str(e))
            return
        self._propor(nova, self.cortes[indice])

    def _perfil_escolhido(self, _indice: int) -> None:
        etapa = cast(CorrecaoSonda, self.etapa)
        dado = self.perfil.currentData()
        if dado == "escolher":
            caminho = self._escolher_perfil()
            if not caminho:
                self.perfil.setCurrentIndex(0 if etapa.perfil is None else 1)
                return
            try:
                api.carregar_perfil(caminho)
            except api.ErroSHAN as e:
                self.problema.setText(str(e))
                self.problema.show()
                self.perfil.setCurrentIndex(0 if etapa.perfil is None else 1)
                return
            dado = str(caminho)
        self._propor(replace(etapa, perfil=dado), self.perfil)


class SecaoDeProcessamento(QWidget):
    """A cadeia dos traços selecionados, editável (ver o começo do módulo)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("secao_processamento")
        self.projeto: Projeto | None = None
        self.tracos: tuple[Traco, ...] = ()
        self.taxas: list[float] = []
        self.cartoes: list[CartaoDeEtapa] = []
        self._aberta: int | None = None
        self._mostrada: tuple | None = None
        self.dialogos_de: Callable[[], Dialogos | None] | None = None  # a janela liga: os diálogos do controle
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(6)
        self.aviso = QLabel()
        self.aviso.setObjectName("aviso_processamento")
        self.aviso.setWordWrap(True)
        coluna.addWidget(self.aviso)
        self._lista = QVBoxLayout()
        self._lista.setSpacing(4)
        coluna.addLayout(self._lista)
        self.menu = QMenu(self)
        self.acoes: list[QAction] = []
        for chave, nome in ETAPAS_NOVAS:
            acao = QAction(self.tr("Adicionar etapa: {}").format(t(nome).lower()), self)
            acao.setData(chave)
            acao.triggered.connect(lambda _=False, c=chave: self.adicionar(c))
            self.acoes.append(acao)
            self.menu.addAction(acao)
            if chave in ("rejeita_faixa", "remover_dc", "frequencia_instantanea"):
                self.menu.addSeparator()  # os filtros · a sonda e o DC · as transformações · as contas
        self.botao_adicionar = QToolButton()
        self.botao_adicionar.setObjectName("adicionar_etapa")
        self.botao_adicionar.setText(self.tr("Adicionar etapa"))
        self.botao_adicionar.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.botao_adicionar.setMenu(self.menu)
        coluna.addWidget(self.botao_adicionar, 0, Qt.AlignmentFlag.AlignLeft)

    # ------------------------------------------------------------------ mostrar

    @property
    def cadeia(self) -> Cadeia | None:
        """A cadeia que a seção edita (a dos traços selecionados, se for a mesma); None se diferem."""
        cadeias = {t.receita.cadeia for t in self.tracos}
        return next(iter(cadeias)) if len(cadeias) == 1 else None

    def mostrar(self, projeto: Projeto, tracos, taxas: list[float]) -> None:
        """Mostra a cadeia dos traços. Só refaz os cartões se a seleção, a cadeia ou as taxas mudaram: arrastar o
        ganho no inspetor muda o traço a cada passo, e os cartões ficam como estão."""
        mudou_a_selecao = tuple(tracos) != self.tracos
        self.projeto, self.tracos, self.taxas = projeto, tuple(tracos), list(taxas) or [1.0]
        if mudou_a_selecao:
            self._aberta = None
        if (self.tracos, self.cadeia, tuple(self.taxas)) != self._mostrada:
            self.atualizar()

    def _guardar_o_mostrado(self) -> None:
        self._mostrada = (self.tracos, self.cadeia, tuple(self.taxas))

    def atualizar(self) -> None:
        self._guardar_o_mostrado()
        for cartao in self.cartoes:
            self._lista.removeWidget(cartao)
            cartao.hide()  # já: o deleteLater só apaga na volta do laço, e ele ficaria por cima
            cartao.deleteLater()
        self.cartoes = []
        cadeia = self.cadeia
        editavel = bool(self.tracos) and cadeia is not None
        for acao in self.acoes:
            acao.setEnabled(editavel)
        self.botao_adicionar.setEnabled(editavel)
        if not self.tracos:
            self._avisar("")
            return
        if cadeia is None:
            self._avisar(self.tr("Os traços selecionados têm cadeias diferentes: selecione um só para editar a dele."))
            return
        self._avisar("" if cadeia.etapas else self.tr("Nenhuma etapa: o traço é o canal como ele é."))
        if self._aberta is not None and self._aberta >= len(cadeia.etapas):
            self._aberta = None
        for i, etapa in enumerate(cadeia.etapas):
            cartao = CartaoDeEtapa(etapa, i, len(cadeia.etapas), i == self._aberta, self.taxas, self._escolher_perfil)
            cartao.etapaMudou.connect(lambda nova, texto, k=i: self._substituir(k, nova, texto))
            cartao.mover.connect(lambda passo, k=i: self.mover(k, passo))
            cartao.remover.connect(lambda k=i: self.remover(k))
            cartao.abrir.connect(lambda k=i: self._abrir(k))
            self._lista.addWidget(cartao)
            self.cartoes.append(cartao)

    def _avisar(self, texto: str) -> None:
        """O aviso de cima; vazio, ele some (e não deixa um espaço em branco acima dos cartões)."""
        self.aviso.setText(texto)
        self.aviso.setVisible(bool(texto))

    # ------------------------------------------------------------------ mudar (sempre pela pilha)

    def _trocar(self, nova: Cadeia, texto: str) -> bool:
        if not self.tracos or self.projeto is None or nova == self.cadeia:
            return False
        nomes = self.tracos[0].nome if len(self.tracos) == 1 else self.tr("{} traços").format(len(self.tracos))
        self.projeto.pilha.push(MudarTracos(self.tracos, cadeia=nova, texto=f"{texto} ({nomes})"))
        return True

    def adicionar(self, chave: str) -> bool:
        cadeia = self.cadeia
        if cadeia is None:
            return False
        etapa = nova_etapa(chave, min(self.taxas))
        nova = inserir(cadeia, etapa)
        self._aberta = nova.etapas.index(etapa) if not isinstance(etapa, RemoverDC) else None
        return self._trocar(nova, self.tr("Adicionar {}").format(nome_da_etapa(etapa).lower()))

    def remover(self, indice: int) -> bool:
        cadeia = self.cadeia
        if cadeia is None or not 0 <= indice < len(cadeia.etapas):
            return False
        etapas = list(cadeia.etapas)
        tirada = etapas.pop(indice)
        self._aberta = None
        return self._trocar(Cadeia(tuple(etapas)), self.tr("Tirar {}").format(nome_da_etapa(tirada).lower()))

    def mover(self, indice: int, passo: int) -> bool:
        cadeia = self.cadeia
        destino = indice + passo
        if cadeia is None or not (0 <= indice < len(cadeia.etapas) and 0 <= destino < len(cadeia.etapas)):
            return False
        etapas = list(cadeia.etapas)
        etapas[indice], etapas[destino] = etapas[destino], etapas[indice]
        if self._aberta == indice:
            self._aberta = destino
        return self._trocar(Cadeia(tuple(etapas)), self.tr("Reordenar a cadeia"))

    def _substituir(self, indice: int, etapa: Etapa, texto: str) -> None:
        cadeia = self.cadeia
        if cadeia is None:
            return
        etapas = list(cadeia.etapas)
        etapas[indice] = etapa
        self._trocar(Cadeia(tuple(etapas)), f"{texto}: {nome_da_etapa(etapa).lower()}")

    def _abrir(self, indice: int) -> None:
        self._aberta = None if self._aberta == indice else indice
        self.atualizar()

    def _escolher_perfil(self) -> str | None:
        dialogos = self.dialogos_de() if self.dialogos_de is not None else None
        if dialogos is None:
            return None
        caminho = dialogos.abrir_arquivo(self.tr("Escolher o perfil de sonda"), self.tr("Perfis de sonda (*.json)"))
        return str(caminho) if caminho else None
