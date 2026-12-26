"""As chaves do ímã e do ângulo no rodapé da Análise (docs/plan-v1.5.md, IMA-04 e ANG-01): um clique (ou F3 e F10) liga e
desliga; a seta abre as opções, sobre a própria chave.

* **O ímã:** o que ele pega na vista da frente (os pontos da onda e de quem eles são, os pontos dos desenhos) e o raio.
* **O ângulo:** o passo, e se ele conta da horizontal ou da linha anterior. A roda do mouse sobre a chave troca o passo.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QRadioButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ... import idioma
from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import decimal
from ...graficos.ajustes_do_ima import DA_ONDA, NOMES_DOS_DESENHOS, PASSOS, TIPOS_DE_REFERENCIA, ajustes
from ...graficos.ima import RAIO_MAXIMO, RAIO_MINIMO


def texto_do_passo(passo: float) -> str:
    return decimal(f"{passo:g}°")


class _Folha(QFrame):
    """As opções de uma chave: uma folha que abre para cima dela e fecha com um clique fora."""

    def __init__(self, titulo: str, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("folha_do_rodape")
        self.coluna = QVBoxLayout(self)
        self.coluna.setContentsMargins(14, 12, 14, 12)
        self.coluna.setSpacing(8)
        rotulo = QLabel(titulo)
        rotulo.setObjectName("titulo_da_folha")
        self.coluna.addWidget(rotulo)

    def abrir_sobre(self, botao: QWidget) -> None:
        self.adjustSize()
        canto = botao.mapToGlobal(QPoint(botao.width() - self.width(), -self.height() - 6))
        tela = botao.screen().availableGeometry()
        self.move(max(tela.left() + 4, canto.x()), max(tela.top() + 4, canto.y()))
        self.show()

    def nota(self, texto: str) -> QLabel:
        rotulo = QLabel(texto)
        rotulo.setProperty("papel", "sub")
        rotulo.setWordWrap(True)
        return rotulo


class FolhaDoIma(_Folha):
    """O que o ímã pega na vista ``vista`` (o widget da aba da frente)."""

    def __init__(self, vista: QWidget | None, parent: QWidget | None = None):
        super().__init__(idioma.t("O que o ímã pega"), parent)
        tipo = getattr(getattr(vista, "vista", None), "tipo", "")
        self.tipo = tipo if tipo in DA_ONDA else ""
        self.caixas: dict[str, QCheckBox] = {}
        if not self.tipo:
            self.coluna.addWidget(
                self.nota(idioma.t("Nesta vista o ímã não tem pontos: ele vale no tempo e no espectro."))
            )
            return
        ajuste = ajustes().da_vista(self.tipo)
        grade = QGridLayout()
        grade.setHorizontalSpacing(22)
        grade.setVerticalSpacing(5)
        titulo_da_onda = idioma.t("Da onda") if self.tipo == "tempo" else idioma.t("Do espectro")
        for coluna, (titulo, nomes) in enumerate(
            ((titulo_da_onda, DA_ONDA[self.tipo]), (idioma.t("Dos desenhos"), NOMES_DOS_DESENHOS))
        ):
            rotulo = QLabel(titulo)
            rotulo.setProperty("papel", "sub")
            grade.addWidget(rotulo, 0, coluna)
            for linha, (ponto, nome) in enumerate(nomes.items(), start=1):
                caixa = QCheckBox(idioma.t(nome))
                caixa.setObjectName(f"ima_{ponto}")
                caixa.setChecked(ponto in ajuste.pontos)
                caixa.toggled.connect(lambda ligado, p=ponto: ajustes().ligar_o_ponto(self.tipo, p, ligado))
                self.caixas[ponto] = caixa
                grade.addWidget(caixa, linha, coluna)
        self.coluna.addLayout(grade)
        if self.tipo == "tempo":
            self._montar_a_referencia()
            pontos = getattr(vista, "pontos_do_ima", None)
            motivo = pontos.motivo() if pontos is not None else ""
            self.motivo = self.nota(idioma.t("Sem os zeros e os picos agora: {}").format(motivo) if motivo else "")
            self.motivo.setVisible(bool(motivo))
            self.coluna.addWidget(self.motivo)
        self._montar_o_raio()
        self.coluna.addWidget(
            self.nota(idioma.t("Durante um gesto, o Ctrl inverte o ímã e o Tab passa ao próximo ponto."))
        )

    def _montar_a_referencia(self) -> None:
        r = ajustes().da_vista("tempo").referencia
        linha = QHBoxLayout()
        linha.addWidget(QLabel(idioma.t("Zeros e picos de")))
        self.referencia = QComboBox()
        self.referencia.setObjectName("referencia_do_ima")
        for chave, nome in TIPOS_DE_REFERENCIA.items():
            self.referencia.addItem(idioma.t(nome), chave)
        self.referencia.setCurrentIndex(self.referencia.findData(r.tipo))
        self.ordem = CampoComUnidade("", float(r.ordem), minimo=2, maximo=50, digitos=2)
        self.ordem.setToolTip(idioma.t("A ordem do harmônico"))
        self.corte = CampoComUnidade("Hz", r.corte_hz, minimo=10.0, maximo=1e6, digitos=5)
        self.corte.setToolTip(idioma.t("Até que frequência o sinal filtrado vai"))
        for campo in (self.ordem, self.corte):
            campo.setMaximumWidth(92)
            campo.valorMudou.connect(self._mudar_a_referencia)
        self.referencia.activated.connect(self._mudar_a_referencia)
        for w in (self.referencia, self.ordem, self.corte):
            linha.addWidget(w)
        linha.addStretch(1)
        self.coluna.addLayout(linha)
        linha = QHBoxLayout()
        self.rotulo_do_passo = QLabel(idioma.t("Ângulos da onda a cada"))
        self.passo_da_onda = CampoComUnidade(
            "°", ajustes().da_vista("tempo").passo_da_onda, minimo=1, maximo=180, digitos=4
        )
        self.passo_da_onda.setObjectName("passo_da_onda")
        self.passo_da_onda.setMaximumWidth(92)
        self.passo_da_onda.valorMudou.connect(lambda v: ajustes().mudar_a_vista("tempo", passo_da_onda=float(v)))
        for w in (self.rotulo_do_passo, self.passo_da_onda):
            linha.addWidget(w)
        linha.addStretch(1)
        self.coluna.addLayout(linha)
        self.caixas["angulos"].toggled.connect(lambda _: self._mostrar_os_campos())
        self._mostrar_os_campos()

    def _mostrar_os_campos(self) -> None:
        tipo = self.referencia.currentData()
        self.ordem.setVisible(tipo == "harmonico")
        self.corte.setVisible(tipo == "filtrado")
        for w in (self.rotulo_do_passo, self.passo_da_onda):
            w.setVisible(self.caixas["angulos"].isChecked())
        if self.isVisible():
            self.adjustSize()

    def _mudar_a_referencia(self, *_) -> None:
        from ...dados.pontos_da_onda import Referencia

        self._mostrar_os_campos()
        nova = Referencia(self.referencia.currentData(), round(self.ordem.valor), float(self.corte.valor))
        ajustes().mudar_a_vista("tempo", referencia=nova)

    def _montar_o_raio(self) -> None:
        linha = QHBoxLayout()
        linha.addWidget(QLabel(idioma.t("Raio do ímã")))
        self.raio = QSlider(Qt.Orientation.Horizontal)
        self.raio.setObjectName("raio_do_ima")
        self.raio.setRange(RAIO_MINIMO, RAIO_MAXIMO)
        self.raio.setValue(ajustes().raio)
        valor = QLabel(f"{ajustes().raio} px")
        valor.setMinimumWidth(40)

        def mudou(v: int) -> None:
            valor.setText(f"{v} px")
            ajustes().definir_raio(v)

        self.raio.valueChanged.connect(mudou)
        linha.addWidget(self.raio, 1)
        linha.addWidget(valor)
        self.coluna.addLayout(linha)


class FolhaDoAngulo(_Folha):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(idioma.t("O passo do ângulo"), parent)
        a = ajustes()
        grade = QGridLayout()
        grade.setHorizontalSpacing(18)
        self.grupo = QButtonGroup(self)
        self.opcoes: dict[float, QRadioButton] = {}
        for i, passo in enumerate(PASSOS):
            opcao = QRadioButton(texto_do_passo(passo))
            opcao.setChecked(a.passo == passo)
            opcao.toggled.connect(lambda ligado, p=passo: a.definir_passo(p) if ligado else None)
            self.grupo.addButton(opcao)
            self.opcoes[passo] = opcao
            grade.addWidget(opcao, i // 4, i % 4)
        self.coluna.addLayout(grade)
        linha = QHBoxLayout()
        linha.addWidget(QLabel(idioma.t("Outro")))
        self.outro = CampoComUnidade("°", a.passo, minimo=1.0, maximo=90.0, digitos=4)
        self.outro.setObjectName("outro_passo_do_angulo")
        self.outro.setMaximumWidth(92)
        self.outro.valorMudou.connect(self._outro_passo)
        linha.addWidget(self.outro)
        linha.addStretch(1)
        self.coluna.addLayout(linha)
        self.do_anterior = QCheckBox(idioma.t("Contar da linha anterior, e não da horizontal"))
        self.do_anterior.setChecked(a.do_anterior)
        self.do_anterior.toggled.connect(a.contar_do_anterior)
        self.coluna.addWidget(self.do_anterior)
        self.coluna.addWidget(
            self.nota(
                idioma.t(
                    "O Shift prende na horizontal e na vertical. O ângulo é o da tela: uma linha a 30° muda de "
                    "inclinação quando o zoom muda."
                )
            )
        )

    def _outro_passo(self, valor: float) -> None:
        ajustes().definir_passo(valor)
        self.grupo.setExclusive(False)
        for passo, opcao in self.opcoes.items():
            opcao.blockSignals(True)
            opcao.setChecked(passo == valor)
            opcao.blockSignals(False)
        self.grupo.setExclusive(True)


class _Chave(QToolButton):
    """Uma chave do rodapé: a ação (o nome, o ícone, a tecla), a seta das opções e a roda do mouse."""

    def __init__(self, acao: QAction, abrir: Callable[[], None], rodar: Callable[[int], None] | None = None):
        super().__init__()
        self.setObjectName(f"chave_{acao.objectName()}")
        self.setProperty("variante", "fantasma")
        self.setDefaultAction(acao)
        self.setIconSize(QSize(14, 14))
        self.setAutoRaise(True)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self._abrir, self._rodar = abrir, rodar

    def showMenu(self) -> None:
        self._abrir()

    def mousePressEvent(self, evento) -> None:
        # Sem um QMenu, o Qt não abre nada na seta: o último pedaço do botão abre a folha.
        if evento.button() == Qt.MouseButton.LeftButton and evento.position().x() >= self.width() - 16:
            self._abrir()
            evento.accept()
            return
        super().mousePressEvent(evento)

    def contextMenuEvent(self, evento) -> None:
        self._abrir()
        evento.accept()

    def wheelEvent(self, evento) -> None:
        if self._rodar is None:
            super().wheelEvent(evento)
            return
        self._rodar(1 if evento.angleDelta().y() > 0 else -1)
        evento.accept()


class ChavesDoRodape(QWidget):
    """As duas chaves. ``vista()``: a vista da Análise à frente."""

    def __init__(self, acao_do_ima: QAction, acao_do_angulo: QAction, vista: Callable[[], QWidget | None]):
        super().__init__()
        self.setObjectName("chaves_do_rodape")
        self._vista = vista
        self.acao_do_ima, self.acao_do_angulo = acao_do_ima, acao_do_angulo
        self.folha: _Folha | None = None
        for acao in (acao_do_ima, acao_do_angulo):
            acao.setCheckable(True)
        self.ima = _Chave(acao_do_ima, self.abrir_o_ima)
        self.angulo = _Chave(acao_do_angulo, self.abrir_o_angulo, ajustes().outro_passo)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 6, 0)
        linha.setSpacing(2)
        linha.addWidget(self.ima)
        linha.addWidget(self.angulo)
        acao_do_ima.toggled.connect(ajustes().ligar)
        acao_do_angulo.toggled.connect(ajustes().ligar_o_angulo)
        ajustes().mudou.connect(self._mudou)
        for acao in (acao_do_ima, acao_do_angulo):
            acao.changed.connect(self._mudou)  # a tecla dela pode mudar (os atalhos são editáveis)
        self._mudou()

    def _mudou(self) -> None:
        a = ajustes()
        self.acao_do_ima.setChecked(a.ligado)
        self.acao_do_angulo.setChecked(a.angulo_ligado)
        nomes = {self.ima: self.acao_do_ima.text(), self.angulo: idioma.t("Ângulo {}").format(texto_do_passo(a.passo))}
        for botao, nome in nomes.items():
            tecla = botao.defaultAction().shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            botao.setText(f" {nome}  {tecla}".rstrip())

    def abrir_o_ima(self) -> None:
        self._abrir(FolhaDoIma(self._vista(), self), self.ima)

    def abrir_o_angulo(self) -> None:
        self._abrir(FolhaDoAngulo(self), self.angulo)

    def _abrir(self, folha: _Folha, botao: QWidget) -> None:
        if self.folha is not None:
            self.folha.deleteLater()
        self.folha = folha
        folha.abrir_sobre(botao)


__all__ = ["ChavesDoRodape", "FolhaDoAngulo", "FolhaDoIma"]
