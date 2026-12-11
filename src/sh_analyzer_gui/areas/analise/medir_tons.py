"""Medir os tons de uma faixa (CIE-04; ``dados/tons.py``): a frequência, o RMS e a fase de cada um, sem o erro de um tom que
cai entre dois bins, com a incerteza (CIE-02). Abre da vista de espectro: o trecho e os traços são os dela, e a faixa começa
na que está à vista.

A conta roda numa tarefa, a cada mudança. Os métodos: a DFT interpolada (o padrão), o Goertzel nas frequências dadas, e o
ESPRIT e o MUSIC para tons próximos."""

from __future__ import annotations

import numpy as np
import supraharmonicos.api as api
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ... import idioma
from ...ajuda import botao_de_ajuda
from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import (
    NumeroInvalido,
    decimal,
    formatar_com_incerteza,
    formatar_duracao,
    formatar_si,
    ler_numero,
)
from ...dados.espectros import AguardandoMaterializacao
from ...dados.incerteza import cadeia_de_medida
from ...dados.tons import TonsDoTrecho, medir
from ...idioma import N_
from ...tema.fontes import com_algarismos_tabulares
from ...tema.movimento import AparecerEsmaecendo

ESPERA_MS = 200
METODOS = (
    ("interpolada", N_("DFT interpolada"), N_("O pico da FFT corrigido pelos vizinhos: o padrão, para tons separados")),
    ("goertzel", N_("Goertzel"), N_("Mede só as frequências que você der")),
    ("esprit", N_("ESPRIT"), N_("Separa tons mais próximos que a FFT, numa faixa estreita")),
    ("music", N_("MUSIC"), N_("Como o ESPRIT, pelos picos de um pseudoespectro")),
)


class DialogoDosTons(AparecerEsmaecendo, QDialog):
    """``trechos()`` dá ``(os pedidos, a nota)`` da vista de espectro (um por traço: o traço, a identidade, a unidade e o
    ``TrechoDoTraco``); ``faixa_hz``, a que está à vista."""

    def __init__(self, trechos, faixa_hz: tuple[float, float], tarefas, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dialogo_dos_tons")
        self.setWindowTitle(self.tr("Medir os tons"))
        self.resize(620, 480)
        self._trechos, self.tarefas = trechos, tarefas
        self._tarefa = None
        self.resultado: TonsDoTrecho | None = None
        self._unidade = "V"
        self._espera = QTimer(self, singleShot=True, interval=ESPERA_MS)
        self._espera.timeout.connect(self.medir)

        self.traco = QComboBox()
        self.traco.setObjectName("traco_dos_tons")
        self.metodo = QComboBox()
        self.metodo.setObjectName("metodo_dos_tons")
        for chave, nome, dica in METODOS:
            self.metodo.addItem(idioma.t(nome), chave)
            self.metodo.setItemData(self.metodo.count() - 1, idioma.t(dica), Qt.ItemDataRole.ToolTipRole)
        self.de = CampoComUnidade("Hz", faixa_hz[0], minimo=0.0, digitos=7)
        self.ate = CampoComUnidade("Hz", faixa_hz[1], minimo=0.0, digitos=7)
        self.de.setAccessibleName(self.tr("Começo da faixa"))
        self.ate.setAccessibleName(self.tr("Fim da faixa"))
        self.faixa = QWidget()
        linha = QHBoxLayout(self.faixa)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addWidget(self.de, 1)
        linha.addWidget(QLabel(self.tr("até")))
        linha.addWidget(self.ate, 1)
        self.quantos = QSpinBox()
        self.quantos.setObjectName("quantos_tons")
        self.quantos.setRange(0, api.tons.TONS_NO_MAXIMO)
        self.quantos.setSpecialValueText(self.tr("automático"))  # o 0: o método decide pelo ruído
        self.quantos.setToolTip(self.tr("Automático: os que passam do ruído da faixa"))
        self.frequencias = QLineEdit()
        self.frequencias.setObjectName("frequencias_dos_tons")
        self.frequencias.setPlaceholderText(self.tr("ex.: 16k; 32k; 41,3k"))
        self.forma = QFormLayout()
        self.forma.addRow(self.tr("Traço"), self.traco)
        self.forma.addRow(self.tr("Método"), self.metodo)
        self.forma.addRow(self.tr("Faixa"), self.faixa)
        self.forma.addRow(self.tr("Quantos"), self.quantos)
        self.forma.addRow(self.tr("Frequências"), self.frequencias)

        self.tabela = QTableWidget(0, 4)
        self.tabela.setObjectName("tabela_dos_tons")
        self.tabela.setAccessibleName(self.tr("Tons"))
        self.tabela.setFont(com_algarismos_tabulares(self.tabela.font()))
        self.tabela.setHorizontalHeaderLabels(
            [self.tr("frequência"), self.tr("RMS"), self.tr("nível (dB)"), self.tr("fase (°)")]
        )
        self.tabela.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.tabela.verticalHeader().hide()
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.estado = QLabel()
        self.estado.setObjectName("estado_dos_tons")
        self.estado.setWordWrap(True)
        botoes = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.copiar_botao = botoes.addButton(self.tr("Copiar"), QDialogButtonBox.ButtonRole.ActionRole)
        self.copiar_botao.setToolTip(self.tr("A tabela, para colar numa planilha"))
        self.copiar_botao.clicked.connect(self.copiar)
        botoes.addButton(botao_de_ajuda("tons"), QDialogButtonBox.ButtonRole.HelpRole)
        botoes.rejected.connect(self.reject)
        coluna = QVBoxLayout(self)
        coluna.addLayout(self.forma)
        coluna.addWidget(self.tabela, 1)
        coluna.addWidget(self.estado)
        coluna.addWidget(botoes)

        self.traco.currentIndexChanged.connect(self.pedir)
        self.metodo.currentIndexChanged.connect(self._metodo_mudou)
        self.de.valorMudou.connect(self.pedir)
        self.ate.valorMudou.connect(self.pedir)
        self.quantos.valueChanged.connect(self.pedir)
        self.frequencias.editingFinished.connect(self.pedir)
        self.finished.connect(lambda _r: self._cancelar())
        self._metodo_mudou()
        self.medir()

    # ------------------------------------------------------------------ o pedido

    def _metodo_mudou(self, _i: int = 0) -> None:
        goertzel = self.metodo.currentData() == "goertzel"
        for campo, vale in ((self.faixa, not goertzel), (self.quantos, not goertzel), (self.frequencias, goertzel)):
            self.forma.setRowVisible(campo, vale)
        self.pedir()

    def pedir(self, *_sem_uso) -> None:
        """Uma mudança no diálogo ou no trecho da vista: mede de novo daqui a pouco."""
        if isValid(self):
            self._espera.start()

    def parametros(self) -> api.ParametrosDosTons:
        """Levanta ``NumeroInvalido`` com uma frequência que não se lê."""
        metodo = self.metodo.currentData()
        if metodo == "goertzel":
            textos = [x for x in self.frequencias.text().replace("\n", ";").split(";") if x.strip()]
            return api.ParametrosDosTons(metodo, frequencias_hz=tuple(ler_numero(x, "Hz") for x in textos))
        return api.ParametrosDosTons(metodo, (self.de.valor, self.ate.valor), self.quantos.value() or None)

    def _atualizar_os_tracos(self, pedidos) -> None:
        nomes = [p[0].receita.nome for p in pedidos]
        if nomes != [self.traco.itemText(i) for i in range(self.traco.count())]:
            escolhido = max(self.traco.currentIndex(), 0)
            self.traco.blockSignals(True)
            self.traco.clear()
            self.traco.addItems(nomes)
            self.traco.setCurrentIndex(min(escolhido, len(nomes) - 1))
            self.traco.blockSignals(False)

    def medir(self):
        """Mede numa tarefa (devolvida), com o trecho de agora da vista."""
        self._espera.stop()
        self._cancelar()
        pedidos, _nota = self._trechos()
        self._atualizar_os_tracos(pedidos)
        if not pedidos:
            self._mostrar(None, self.tr("Nenhum traço no espectro para medir."))
            return None
        _traco, _identidade, self._unidade, trecho = pedidos[self.traco.currentIndex()]
        try:
            p = self.parametros()
        except NumeroInvalido as e:
            self._mostrar(None, str(e))
            return None

        def trabalho(progresso, cancelado):
            try:
                feito = medir(trecho, p, progresso=progresso, cancelado=cancelado)
            except api.ErroSHAN as e:
                return None, str(e), None
            except AguardandoMaterializacao:
                return None, None, None
            return (
                feito,
                "",
                cadeia_de_medida(trecho.captura, trecho.numero, trecho.cadeia, trecho.contexto, trecho.ganho)[0],
            )

        self.estado.setText(self.tr("Medindo…"))
        self._tarefa = self.tarefas.iniciar(
            self.tr("Medir os tons"), trabalho, "medir_tons", mostrar=False, ao_terminar=self._terminou
        )
        return self._tarefa

    def _cancelar(self) -> None:
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        self._tarefa = None

    def _terminou(self, tarefa) -> None:
        if tarefa is not self._tarefa or not isValid(self):
            return  # uma medida antiga: a mais recente vale
        self._tarefa = None
        if tarefa.estado == "concluida":
            feito, erro, medida = tarefa.resultado
            if erro is None:
                erro = self.tr("As transformações do traço ainda estão sendo aplicadas: tente de novo em instantes.")
            self._mostrar(feito, erro, medida)
        elif tarefa.estado != "cancelada":
            self._mostrar(None, tarefa.erro or self.tr("a medida não terminou"))

    # ------------------------------------------------------------------ o resultado

    def _mostrar(self, feito: TonsDoTrecho | None, erro: str, medida=None) -> None:
        self.resultado = feito
        self.tabela.setRowCount(0)
        self.copiar_botao.setEnabled(feito is not None and bool(feito.medidos.tons))
        if feito is None:
            self.estado.setText(erro[:1].upper() + erro[1:])
            return
        m = feito.medidos
        self.tabela.setRowCount(len(m.tons))
        for i in range(len(m.tons)):
            for j, texto in enumerate(self._celulas(feito, i, medida)):
                item = QTableWidgetItem(texto)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if j == 3:
                    item.setToolTip(self.tr("No referencial seno, no começo do trecho"))
                self.tabela.setItem(i, j, item)
        partes = [
            self.tr("{} tom(ns) em {} de trecho").format(len(m.tons), formatar_duracao(feito.duracao_s))
            if m.tons
            else self.tr("Nenhum tom acima do ruído nesta faixa")
        ]
        if feito.parte:
            partes.append(self.tr("só a maior parte sem os trechos ruins"))
        if medida is not None and m.tons:
            partes.append(self.tr("± com 95 % de confiança, com o relógio da placa"))
        self.estado.setText("; ".join(partes) + ".")

    def _celulas(self, feito: TonsDoTrecho, i: int, medida) -> tuple[str, str, str, str]:
        m, tom = feito.medidos, feito.medidos.tons[i]
        frequencia, rms = formatar_si(tom.frequencia_hz, "Hz", 8), formatar_si(tom.rms, self._unidade, 5)
        if medida is not None:
            u_f, u_rms = medida.do_tom_ajustado(
                tom.frequencia_hz, tom.rms, feito.duracao_s, m.pisos_rms[i] if m.pisos_rms else 0.0, m.maior
            )
            if m.parametros.metodo == "interpolada":  # nos tons próximos, a da frequência depende do quanto estão perto
                frequencia = formatar_com_incerteza(tom.frequencia_hz, u_f.expandida, "Hz")
            rms = formatar_com_incerteza(tom.rms, u_rms.expandida, self._unidade)
        db = 20 * np.log10(max(tom.rms * 2**0.5, 1e-12))
        return frequencia, rms, _com_menos(f"{db:.2f}"), _com_menos(f"{tom.fase_graus:.2f}")

    def copiar(self) -> None:
        """A tabela separada por tabulações, com os números inteiros e sem prefixo (a unidade, no título)."""
        if self.resultado is None:
            return
        linhas = ["\t".join((self.tr("frequência (Hz)"), f"RMS ({self._unidade})", self.tr("fase (°)")))]
        for t in self.resultado.medidos.tons:
            linhas.append("\t".join(decimal(f"{x:.9g}") for x in (t.frequencia_hz, t.rms, t.fase_graus)))
        QGuiApplication.clipboard().setText("\n".join(linhas) + "\n")


def _com_menos(numero: str) -> str:
    return decimal(numero).replace("-", "−")
