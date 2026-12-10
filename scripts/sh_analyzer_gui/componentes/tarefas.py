"""A lista de tarefas do painel de baixo: cada tarefa em segundo plano com o nome, o progresso (ou "na fila", enquanto
espera a vez: as pesadas rodam uma de cada vez) e o botão de cancelar. Some da lista quando termina."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..servicos.memoria import MemoriaDosResultados
from ..servicos.tarefas import GerenciadorDeTarefas, Tarefa
from ..tema import movimento
from ..tema.aplicar import aparencia
from ..tema.icones import IconeDoTema
from .numeros import formatar_bytes
from .painel import EstadoVazio


class AnelDeProgresso(QWidget):
    """O anel de progresso da barra de status (MOV-07), ao lado do nome da tarefa: a fração da primeira tarefa à vista;
    sem fração ainda, um arco que gira (parado com o "reduzir movimento"). Some sem tarefa."""

    LADO = 14
    GIRO_MS = 1200

    def __init__(self, tarefas: GerenciadorDeTarefas, parent: QWidget | None = None):
        super().__init__(parent)
        self.tarefas = tarefas
        self.setFixedSize(self.LADO + 4, self.LADO + 4)
        self.setObjectName("anel_das_tarefas")
        self.fracao = 0.0
        self.giro = 0.0
        self._giro: QVariantAnimation | None = None
        tarefas.tarefaEntrou.connect(self._entrou)
        tarefas.tarefaSaiu.connect(lambda _t: self._atualizar())
        self.hide()

    def _entrou(self, tarefa: Tarefa) -> None:
        tarefa.progressoMudou.connect(self._progresso)
        self._atualizar()

    def _progresso(self, tarefa: Tarefa, fracao: float) -> None:
        ativas = self.tarefas.visiveis
        if ativas and tarefa is ativas[0]:
            self.fracao = fracao
            self._girar(fracao <= 0.0)
            self.update()

    def _atualizar(self) -> None:
        ativas = self.tarefas.visiveis
        self.setVisible(bool(ativas))
        self.fracao = ativas[0].progresso if ativas else 0.0
        self._girar(bool(ativas) and self.fracao <= 0.0)
        self.update()

    def _girar(self, girando: bool) -> None:
        if girando and self._giro is None and not movimento.sem_animacao():
            giro = QVariantAnimation(self)
            giro.setStartValue(0.0)
            giro.setEndValue(360.0)
            giro.setDuration(self.GIRO_MS)
            giro.setLoopCount(-1)
            giro.valueChanged.connect(self._virar)
            giro.start()
            self._giro = giro
        elif not girando and self._giro is not None:
            self._giro.stop()
            self._giro.deleteLater()
            self._giro = None

    def _virar(self, graus: float) -> None:
        self.giro = graus
        self.update()

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(2.0, 2.0, self.LADO, self.LADO)
        p.setPen(QPen(QColor(t.borda), 2.0))
        p.drawEllipse(r)
        caneta = QPen(QColor(t.acento), 2.0)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(caneta)
        if self.fracao > 0.0:
            p.drawArc(r, 90 * 16, -round(360 * 16 * min(self.fracao, 1.0)))
        else:
            p.drawArc(r, round((90 - self.giro) * 16), -90 * 16)


class _LinhaDaTarefa(QWidget):
    def __init__(self, tarefa: Tarefa):
        super().__init__()
        self.tarefa = tarefa
        self.nome = QLabel(tarefa.nome)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(6)
        self.barra.setMaximumWidth(220)
        self.na_fila = QLabel(self.tr("na fila"))
        self.na_fila.setObjectName("tarefa_na_fila")
        self.na_fila.setToolTip(
            self.tr("Espera a vez: as contas pesadas rodam uma de cada vez, para a interface não engasgar.")
        )
        self.cancelar = QToolButton()
        self.cancelar.setProperty("variante", "fantasma")
        self.cancelar.setToolTip(self.tr("Cancelar"))
        self.cancelar.setIconSize(QSize(14, 14))
        IconeDoTema(self.cancelar, "x", tamanho=14)
        self.cancelar.clicked.connect(tarefa.cancelar)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(12, 4, 8, 4)
        linha.addWidget(self.nome, 1)
        linha.addWidget(self.barra, 1)
        linha.addWidget(self.na_fila, 1)
        linha.addWidget(self.cancelar)
        self.mostrar_o_estado()

    def mostrar_o_estado(self) -> None:
        esperando = self.tarefa.estado == "esperando"
        self.barra.setVisible(not esperando)
        self.na_fila.setVisible(esperando)


class ListaDeTarefas(QStackedWidget):
    """``contagemMudou(n)``: quantas tarefas estão rodando (o contador da aba)."""

    contagemMudou = Signal(int)

    def __init__(self, tarefas: GerenciadorDeTarefas, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("lista_de_tarefas")
        self.vazio = EstadoVazio(
            self.tr("Nenhuma tarefa em andamento"),
            self.tr("As contas longas (pirâmides, conferências, espectros) aparecem aqui, com o progresso."),
            icone_nome="relogio",
            compacto=True,
        )
        self._conteudo = QWidget()
        self._coluna = QVBoxLayout(self._conteudo)
        self._coluna.setContentsMargins(0, 4, 0, 4)
        self._coluna.setSpacing(0)
        self._coluna.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self._conteudo)
        self.addWidget(self.vazio)
        self.addWidget(rolagem)
        self._linhas: dict[Tarefa, _LinhaDaTarefa] = {}
        tarefas.tarefaEntrou.connect(self._entrou)
        tarefas.tarefaSaiu.connect(self._saiu)

    @property
    def linhas(self) -> tuple[_LinhaDaTarefa, ...]:
        return tuple(self._linhas.values())

    def _entrou(self, tarefa: Tarefa) -> None:
        linha = _LinhaDaTarefa(tarefa)
        tarefa.comecou.connect(self._comecou)
        tarefa.progressoMudou.connect(self._progresso)
        self._linhas[tarefa] = linha
        self._coluna.insertWidget(self._coluna.count() - 1, linha)
        self._atualizar()

    def _saiu(self, tarefa: Tarefa) -> None:
        linha = self._linhas.pop(tarefa, None)
        if linha is not None:
            linha.deleteLater()
        self._atualizar()

    def _comecou(self, tarefa: Tarefa) -> None:
        linha = self._linhas.get(tarefa)
        if linha is not None:
            linha.mostrar_o_estado()

    def _progresso(self, tarefa: Tarefa, fracao: float) -> None:
        linha = self._linhas.get(tarefa)
        if linha is not None:
            linha.barra.setValue(int(100 * fracao))

    def _atualizar(self) -> None:
        self.setCurrentIndex(1 if self._linhas else 0)
        self.contagemMudou.emit(len(self._linhas))


class UsoDaMemoria(QLabel):
    """A linha embaixo das tarefas: quanto os resultados guardados ocupam, do teto (``servicos/memoria.py``)."""

    def __init__(self, memoria: MemoriaDosResultados, parent: QWidget | None = None):
        super().__init__(parent)
        self.memoria = memoria
        self.setObjectName("uso_da_memoria")
        self.setContentsMargins(12, 4, 12, 6)
        self.setToolTip(
            self.tr(
                "Os espectros e as análises já calculados ficam na memória para voltar na hora. Passando do teto, sai o "
                "que há mais tempo não é visto. O teto fica em Configurações > Cache."
            )
        )
        memoria.mudou.connect(self._escrever)
        self._escrever()

    def _escrever(self) -> None:
        self.setText(
            self.tr("Resultados na memória: {} de {}").format(
                formatar_bytes(self.memoria.ocupado), formatar_bytes(self.memoria.orcamento)
            )
        )


class PainelDeTarefas(QWidget):
    """A aba Tarefas: a lista e, embaixo, o uso da memória."""

    def __init__(self, tarefas: GerenciadorDeTarefas, memoria: MemoriaDosResultados, parent: QWidget | None = None):
        super().__init__(parent)
        self.lista = ListaDeTarefas(tarefas, self)
        self.uso = UsoDaMemoria(memoria, self)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self.lista, 1)
        coluna.addWidget(self.uso)
