"""O gerador de sinais (CIE-07; ``supraharmonicos.sinteticos`` pela ``api``): uma rede com valores conhecidos, para conferir
um método de análise ou para ensinar, gravada como captura e aberta no projeto.

À esquerda, a receita em abas (a rede e os harmônicos, os tons, o ruído, os eventos, o conversor), com modelos prontos; à
direita, a prévia da onda e do espectro, refeita a cada mudança. O que não serve (uma frequência acima da Nyquist, um número
que não se lê) aparece embaixo, e o botão fica desligado.
"""

from __future__ import annotations

import math
from functools import partial
from pathlib import Path

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from supraharmonicos.api import ErroSHAN
from supraharmonicos.api import sinteticos as sin

from ... import idioma
from ...componentes.basicos import CampoComUnidade, Segmentado
from ...componentes.numeros import NumeroInvalido, formatar_bytes, formatar_duracao, formatar_si
from ...componentes.tabela_de_numeros import ColunaDeNumero, TabelaDeNumeros
from ...graficos.faixa import EixoDoTema
from ...graficos.grafico import Grafico
from ...idioma import N_
from ...tema.aplicar import aparencia
from ...tema.movimento import AparecerEsmaecendo
from ...tema.tokens import cor_do_traco

ESPERA_DA_PREVIA_MS = 120
DURACAO_DA_ONDA_S = 0.05
DURACAO_DO_ESPECTRO_S = 0.2
DURACAO_MAXIMA_S = 600.0
MODELOS = {
    "A rede limpa": N_("A rede limpa"),
    "Um inversor e drivers de LED": N_("Um inversor e drivers de LED"),
    "Dois tons próximos": N_("Dois tons próximos"),
    "Uma frequência que varre": N_("Uma frequência que varre"),
    "Um afundamento e um transitório": N_("Um afundamento e um transitório"),
    "Só o ruído do conversor": N_("Só o ruído do conversor"),
}
GRANDEZAS = ((N_("Tensão"), "V", 19.357), (N_("Corrente"), "A", 10.0))  # e o ganho da bancada do projeto
FAIXAS_V = (20.48, 10.24, 5.12)


class DialogoDoGerador(AparecerEsmaecendo, QDialog):
    """``geradoPronto(Path)`` sai com a captura gravada (a janela a abre no projeto)."""

    geradoPronto = Signal(object)

    def __init__(self, tarefas, pasta: Path, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dialogo_do_gerador")
        self.setWindowTitle(self.tr("Gerar um sinal"))
        self.resize(1040, 640)
        self.tarefas, self.pasta = tarefas, Path(pasta)
        self.receita: sin.SinalSintetico | None = None
        self._preenchendo = False
        self._espera = QTimer(self, singleShot=True, interval=ESPERA_DA_PREVIA_MS)
        self._espera.timeout.connect(self._previa)

        topo = QHBoxLayout()
        esquerda = QVBoxLayout()
        esquerda.addLayout(self._montar_o_geral())
        self.abas = QTabWidget()
        self.abas.setObjectName("abas_do_gerador")
        for titulo, aba in (
            (self.tr("Harmônicos"), self._montar_os_harmonicos()),
            (self.tr("Tons"), self._montar_os_tons()),
            (self.tr("Ruído"), self._montar_o_ruido()),
            (self.tr("Eventos"), self._montar_os_eventos()),
            (self.tr("Conversor"), self._montar_o_conversor()),
        ):
            self.abas.addTab(aba, titulo)
        esquerda.addWidget(self.abas, 1)
        topo.addLayout(esquerda, 5)
        topo.addLayout(self._montar_a_previa(), 6)
        self.estado = QLabel()
        self.estado.setObjectName("estado_do_gerador")
        self.estado.setWordWrap(True)
        self.botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.gerar_botao = self.botoes.addButton(self.tr("Gerar"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.gerar_botao.setObjectName("gerar")
        self.gerar_botao.setProperty("variante", "primario")
        self.gerar_botao.clicked.connect(self.gerar)
        self.botoes.rejected.connect(self.reject)
        coluna = QVBoxLayout(self)
        coluna.addLayout(topo, 1)
        coluna.addWidget(self.estado)
        coluna.addWidget(self.botoes)
        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou()
        self.usar_modelo("Um inversor e drivers de LED")

    # ------------------------------------------------------------------ o formulário

    def _campo(
        self, unidade: str, nome: str, rotulo: str, *, minimo: float = 0.0, maximo: float = 1e12
    ) -> CampoComUnidade:
        campo = CampoComUnidade(unidade, 0.0, minimo=minimo, maximo=maximo, digitos=7)
        campo.setObjectName(nome)
        campo.setAccessibleName(rotulo)
        campo.valorMudou.connect(self._mudou)
        return campo

    def _montar_o_geral(self) -> QFormLayout:
        self.modelo = QComboBox()
        self.modelo.setObjectName("modelo_do_sinal")
        self.modelo.addItem(self.tr("Escolha um ponto de partida…"), None)
        for chave, texto in MODELOS.items():
            self.modelo.addItem(idioma.t(texto), chave)
        self.modelo.activated.connect(lambda _i: self.usar_modelo(self.modelo.currentData()))
        self.nome = QLineEdit()
        self.nome.setObjectName("nome_do_sinal")
        self.grandeza = QComboBox()
        self.grandeza.setObjectName("grandeza_do_sinal")
        for rotulo, unidade, _ganho in GRANDEZAS:
            self.grandeza.addItem(idioma.t(rotulo), unidade)
        self.grandeza.currentIndexChanged.connect(self._grandeza_mudou)
        self.duracao = self._campo("s", "duracao_do_sinal", self.tr("Duração"), maximo=DURACAO_MAXIMA_S)
        self.taxa = self._campo("S/s", "taxa_do_sinal", self.tr("Taxa"), maximo=10e6)
        self.rms = self._campo("V", "rms_do_sinal", self.tr("Fundamental (RMS)"))
        self.fundamental = self._campo("Hz", "fundamental_do_sinal", self.tr("Frequência da rede"))
        forma = QFormLayout()
        forma.addRow(self.tr("Modelo"), self.modelo)
        forma.addRow(self.tr("Nome"), self.nome)
        forma.addRow(self.tr("Grandeza"), self.grandeza)
        for rotulo, campo in (
            (self.tr("Duração"), self.duracao),
            (self.tr("Taxa"), self.taxa),
            (self.tr("Fundamental (RMS)"), self.rms),
            (self.tr("Frequência da rede"), self.fundamental),
        ):
            forma.addRow(rotulo, campo)
        return forma

    def _tabela(self, nome: str, mais: str, *colunas: ColunaDeNumero) -> TabelaDeNumeros:
        tabela = TabelaDeNumeros(colunas, nome, mais)
        tabela.mudou.connect(self._mudou)
        return tabela

    def _montar_os_harmonicos(self) -> QWidget:
        self.harmonicos = self._tabela(
            "harmonicos_do_sinal",
            self.tr("Harmônico"),
            ColunaDeNumero(self.tr("ordem"), "", 3.0),
            ColunaDeNumero(self.tr("% da fundamental"), "", 5.0),
            ColunaDeNumero(self.tr("fase (°)"), "", 0.0),
        )
        return self.harmonicos

    def _montar_os_tons(self) -> QWidget:
        self.tons = self._tabela(
            "tons_do_sinal",
            self.tr("Tom"),
            ColunaDeNumero(self.tr("frequência"), "Hz", 20_000.0),
            ColunaDeNumero(self.tr("RMS"), "V", 0.5),
            ColunaDeNumero(self.tr("varre até"), "Hz", None),
            ColunaDeNumero(self.tr("AM (Hz)"), "Hz", None),
            ColunaDeNumero(self.tr("AM (%)"), "", None),
        )
        self.tons.setToolTip(
            self.tr(
                "Varre até: a frequência anda em linha reta até esta no fim do sinal. AM: a modulação em amplitude, com a "
                "frequência e a profundidade dela (o RMS é o da portadora)."
            )
        )
        return self.tons

    def _montar_o_ruido(self) -> QWidget:
        self.ruido = self._campo("V", "ruido_do_sinal", self.tr("Ruído branco (RMS)"))
        self.bandas = self._tabela(
            "bandas_do_sinal",
            self.tr("Banda de ruído"),
            ColunaDeNumero(self.tr("de"), "Hz", 40_000.0),
            ColunaDeNumero(self.tr("até"), "Hz", 45_000.0),
            ColunaDeNumero(self.tr("RMS"), "V", 0.3),
        )
        self.semente = QSpinBox()
        self.semente.setObjectName("semente_do_sinal")
        self.semente.setRange(0, 999_999)
        self.semente.setToolTip(self.tr("A mesma semente dá sempre o mesmo ruído."))
        self.semente.valueChanged.connect(self._mudou)
        aba = QWidget()
        forma = QFormLayout()
        forma.addRow(self.tr("Ruído branco (RMS)"), self.ruido)
        forma.addRow(self.tr("Semente"), self.semente)
        coluna = QVBoxLayout(aba)
        coluna.setContentsMargins(0, 6, 0, 0)
        coluna.addLayout(forma)
        coluna.addWidget(self.bandas, 1)
        return aba

    def _montar_os_eventos(self) -> QWidget:
        self.afundamentos = self._tabela(
            "afundamentos_do_sinal",
            self.tr("Afundamento ou elevação"),
            ColunaDeNumero(self.tr("início"), "s", 0.1),
            ColunaDeNumero(self.tr("duração"), "s", 0.1),
            ColunaDeNumero(self.tr("nível (%)"), "", 70.0),
        )
        self.transitorios = self._tabela(
            "transitorios_do_sinal",
            self.tr("Transitório"),
            ColunaDeNumero(self.tr("início"), "s", 0.1),
            ColunaDeNumero(self.tr("duração"), "s", 0.001),
            ColunaDeNumero(self.tr("frequência"), "Hz", 5_000.0),
            ColunaDeNumero(self.tr("pico"), "V", 50.0),
        )
        aba = QWidget()
        coluna = QVBoxLayout(aba)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(self.afundamentos, 1)
        coluna.addWidget(self.transitorios, 1)
        return aba

    def _montar_o_conversor(self) -> QWidget:
        self.com_conversor = QCheckBox(self.tr("Passar pelo conversor da placa (ADS8688)"))
        self.com_conversor.setObjectName("com_conversor")
        self.com_conversor.setToolTip(
            self.tr("Soma o ruído do datasheet, satura no fim da faixa e arredonda para 16 bits, como a placa faria.")
        )
        self.com_conversor.toggled.connect(self._mudou)
        self.faixa = QComboBox()
        self.faixa.setObjectName("faixa_do_conversor")
        for v in FAIXAS_V:
            self.faixa.addItem(f"±{formatar_si(v / 2, 'V')}", v)
        self.faixa.currentIndexChanged.connect(self._mudou)
        self.ganho = self._campo("", "ganho_do_conversor", self.tr("Ganho"), minimo=1e-9)
        self.ganho.definir_valor(GRANDEZAS[0][2])
        self.ganho.setToolTip(self.tr("A unidade do sinal por volt no pino: 19,357 no divisor da bancada"))
        self.cabe = QLabel()
        self.cabe.setObjectName("subtitulo_inspetor")
        aba = QWidget()
        forma = QFormLayout(aba)
        forma.addRow(self.com_conversor)
        forma.addRow(self.tr("Faixa"), self.faixa)
        forma.addRow(self.tr("Ganho"), self.ganho)
        forma.addRow(self.cabe)
        return aba

    def _montar_a_previa(self) -> QVBoxLayout:
        self.o_que_mostrar = Segmentado([self.tr("Onda"), self.tr("Espectro")])
        self.o_que_mostrar.escolhaMudou.connect(lambda _i: self._previa())
        self.grafico = Grafico(axisItems={"bottom": EixoDoTema("bottom"), "left": EixoDoTema("left")})
        self.grafico.setObjectName("previa_do_sinal")
        self.grafico.setAccessibleName(self.tr("Prévia do sinal"))
        self.grafico.setMenuEnabled(False)
        self.grafico.hideButtons()
        self.grafico.setMouseEnabled(False, False)
        self.curva = self.grafico.plot([], [])
        coluna = QVBoxLayout()
        coluna.addWidget(self.o_que_mostrar, 0, Qt.AlignmentFlag.AlignLeft)
        coluna.addWidget(self.grafico, 1)
        return coluna

    def _tema_mudou(self, _tema=None) -> None:
        t = aparencia().tema
        self.grafico.setBackground(QColor(t.fundo))
        self.curva.setPen(pg.mkPen(QColor(cor_do_traco(0, t)[0]), width=1))

    # ------------------------------------------------------------------ a receita

    @property
    def unidade(self) -> str:
        return self.grandeza.currentData()

    def _grandeza_mudou(self, indice: int) -> None:
        unidade = self.unidade
        for campo in (self.rms, self.ruido):
            campo.unidade = unidade
            campo.definir_valor(campo.valor)
        for tabela, colunas in ((self.tons, (1,)), (self.bandas, (2,)), (self.transitorios, (3,))):
            linhas = self._linhas_que_se_leem(tabela)
            tabela.colunas = tuple(
                ColunaDeNumero(c.titulo, unidade if j in colunas else c.unidade, c.padrao)
                for j, c in enumerate(tabela.colunas)
            )
            tabela.definir(linhas)
        self.ganho.definir_valor(GRANDEZAS[indice][2])
        self._mudou()

    @staticmethod
    def _linhas_que_se_leem(tabela: TabelaDeNumeros) -> list:
        try:
            return tabela.linhas()
        except NumeroInvalido:
            return []

    def usar_modelo(self, chave: str | None) -> None:
        """Preenche o formulário com um dos modelos (na tensão ou na corrente em que ele está)."""
        if chave is None:
            return
        self.modelo.setCurrentIndex(self.modelo.findData(chave))
        self.nome.setText(idioma.t(MODELOS[chave]))
        self.com_conversor.setChecked(chave == "Só o ruído do conversor")
        self.mostrar_receita(sin.MODELOS[chave])

    def mostrar_receita(self, s: sin.SinalSintetico) -> None:
        self._preenchendo = True
        for campo, valor in (
            (self.duracao, s.duracao_s),
            (self.taxa, s.taxa_hz),
            (self.rms, s.rms),
            (self.fundamental, s.fundamental_hz),
            (self.ruido, s.ruido_rms),
        ):
            campo.definir_valor(valor)
        self.semente.setValue(s.semente)
        self.harmonicos.definir([(h.ordem, h.pct, h.fase_graus) for h in s.harmonicos])
        self.tons.definir([(t.frequencia_hz, t.rms, t.ate_hz, t.am_hz or None, t.am_pct or None) for t in s.tons])
        self.bandas.definir([(b.de_hz, b.ate_hz, b.rms) for b in s.bandas])
        self.afundamentos.definir([(a.inicio_s, a.duracao_s, a.nivel_pct) for a in s.afundamentos])
        self.transitorios.definir([(t.inicio_s, t.duracao_s, t.frequencia_hz, t.pico) for t in s.transitorios])
        self._preenchendo = False
        self._previa()

    def ler_receita(self) -> sin.SinalSintetico:
        """A receita do formulário; levanta ``NumeroInvalido`` ou ``ErroSHAN`` com o motivo."""
        tons = [
            sin.Tom(f or 0.0, rms or 0.0, ate_hz=ate, am_hz=am or 0.0, am_pct=pct or 0.0)
            for f, rms, ate, am, pct in self.tons.linhas()
        ]
        return sin.SinalSintetico(
            taxa_hz=self.taxa.valor,
            duracao_s=self.duracao.valor,
            fundamental_hz=self.fundamental.valor,
            rms=self.rms.valor,
            harmonicos=tuple(
                sin.Harmonico(round(n or 0), pct or 0.0, fase or 0.0) for n, pct, fase in self.harmonicos.linhas()
            ),
            tons=tuple(tons),
            bandas=tuple(sin.BandaDeRuido(de or 0.0, ate or 0.0, rms or 0.0) for de, ate, rms in self.bandas.linhas()),
            ruido_rms=self.ruido.valor,
            afundamentos=tuple(sin.Afundamento(i or 0.0, d or 0.0, n or 0.0) for i, d, n in self.afundamentos.linhas()),
            transitorios=tuple(
                sin.Transitorio(i or 0.0, d or 0.0, f or 0.0, p or 0.0) for i, d, f, p in self.transitorios.linhas()
            ),
            semente=self.semente.value(),
        )

    def conversor(self) -> sin.Conversor | None:
        if not self.com_conversor.isChecked():
            return None
        return sin.Conversor(self.faixa.currentData(), self.ganho.valor)

    # ------------------------------------------------------------------ a prévia

    def _mudou(self, *_sem_uso) -> None:
        if not self._preenchendo:
            self._espera.start()

    def _previa(self) -> None:
        """A receita conferida, e a onda ou o espectro de um pedaço dela (o do primeiro evento, se há um)."""
        self._espera.stop()
        try:
            self.receita = s = self.ler_receita()
            conversor = self.conversor()
        except (NumeroInvalido, ErroSHAN) as e:
            self.receita = None
            self.estado.setText(str(e))
            self.gerar_botao.setEnabled(False)
            return
        self.gerar_botao.setEnabled(True)
        eventos = [e.inicio_s for e in (*s.afundamentos, *s.transitorios) if e.inicio_s < s.duracao_s]
        espectro = self.o_que_mostrar.escolhida == 1
        duracao = DURACAO_DO_ESPECTRO_S if espectro else DURACAO_DA_ONDA_S
        a = 0 if espectro or not eventos else round(max(min(eventos) - duracao / 3, 0.0) * s.taxa_hz)
        b = min(len(s), a + max(round(duracao * s.taxa_hz), 16))
        y = s.valores(a, b)
        if conversor is not None:
            codigos = conversor.codigos(y, np.random.default_rng(s.semente).standard_normal(len(y)))
            y = codigos * (conversor.fim_da_faixa / 32768)
            passou = np.mean((codigos >= 32767) | (codigos <= -32768))
            self.cabe.setText(
                self.tr("A faixa vai até ±{}.").format(formatar_si(conversor.fim_da_faixa, self.unidade))
                + (" " + self.tr("O sinal passa dela e satura.") if passou else "")
            )
        else:
            self.cabe.setText("")
        self._desenhar(y, a / s.taxa_hz, s.taxa_hz, espectro)
        n, canais = len(s), 1
        self.estado.setText(
            self.tr("{} amostras, {}, {} no disco").format(
                n, formatar_duracao(n / s.taxa_hz), formatar_bytes(2 * n * canais)
            )
        )

    def _desenhar(self, y: np.ndarray, t0: float, taxa: float, espectro: bool) -> None:
        if espectro:
            # Só com o NumPy: o espectro do motor carregaria o SciPy na thread da interface.
            janela = np.blackman(len(y))
            rms = np.abs(np.fft.rfft(y * janela))[1:] * math.sqrt(2) / janela.sum()
            x, y = np.fft.rfftfreq(len(y), 1 / taxa)[1:], 20 * np.log10(np.maximum(rms, 1e-12))
            self.grafico.setLabel("bottom", self.tr("frequência"), units="Hz")
            self.grafico.setLabel("left", self.tr("nível ({})").format(f"dB{self.unidade}"))
        else:
            x = t0 + np.arange(len(y)) / taxa
            self.grafico.setLabel("bottom", self.tr("tempo"), units="s")
            self.grafico.setLabel("left", "", units=self.unidade)
        self.curva.setData(x, y)
        self.grafico.autoRange(padding=0.02)

    # ------------------------------------------------------------------ gerar

    def destino(self) -> Path:
        """``sinteticos/<nome>.h5`` na pasta dos dados; um nome que já existe ganha um número."""
        nome = "".join(c if c.isalnum() or c in " -_," else "_" for c in self.nome.text()).strip() or "sinal"
        pasta = self.pasta / "sinteticos"
        destino, n = pasta / f"{nome}.h5", 2
        while destino.exists():
            destino, n = pasta / f"{nome}-{n}.h5", n + 1
        return destino

    def gerar(self):
        """Grava o sinal numa tarefa e avisa ``geradoPronto``; devolve a tarefa (ou None)."""
        self._previa()
        if self.receita is None:
            return None
        from ...app import versao

        canal = sin.CanalSintetico(self.nome.text().strip() or "sinal", self.receita, self.unidade, self.conversor())
        destino = self.destino()
        gravar = partial(sin.gravar, [canal], destino, versao_codigo=f"SH-Analyzer {versao()}")

        def terminou(tarefa) -> None:
            if tarefa.estado == "concluida":
                self.geradoPronto.emit(tarefa.resultado)
                self.accept()
                return
            self.gerar_botao.setEnabled(True)
            self.estado.setText(self.tr("Não foi possível gravar {}: {}").format(destino.name, tarefa.erro))

        self.gerar_botao.setEnabled(False)
        self.estado.setText(self.tr("Gravando {}…").format(destino.name))
        return self.tarefas.iniciar(
            self.tr("Gerar {}").format(destino.name),
            lambda progresso, cancelado: gravar(progresso=progresso, cancelado=cancelado),
            "gerar_sinal",
            ao_terminar=terminou,
        )
