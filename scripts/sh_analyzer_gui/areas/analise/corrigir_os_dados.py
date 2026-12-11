"""Corrigir os dados sobre a captura (DAD-02): o título, a descrição e, de cada canal, a grandeza, a sonda e o ganho, quando
a captura foi feita com eles errados ou em branco.

A correção vai para uma cópia (``api.corrigir_captura``), que toma o lugar da captura no projeto: as amostras são as mesmas,
o original não muda, e os valores de antes ficam guardados na cópia. Os traços passam para ela com tudo o que tinham."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import supraharmonicos.api as api
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ... import idioma, preferencias
from ...componentes.acessibilidade import rotular
from ...componentes.numeros import NumeroInvalido, formatar_campo, ler_numero
from ...componentes.toast import Toast
from ...dados.perfis_de_sonda import perfis_da_pasta
from ...dados.recorte import TrechoRecortado, nome_livre
from ...modelo.comandos import Recortar
from ...modelo.objetos import FonteDoProjeto
from ...tema.movimento import AparecerEsmaecendo
from .gravar_edicoes import captura_da, gravar, pasta_do_novo
from .recortar import duracao_da


@dataclass(frozen=True)
class PedidoDeCorrecao:
    fonte: FonteDoProjeto
    correcoes: api.Correcoes
    destino: Path  # sem a extensão certa: a gravação a põe

    @property
    def canais(self) -> tuple[int, ...]:
        return tuple(c.numero for c in self.fonte.canais)

    def escrever(self, captura: api.Captura, **opcoes) -> Path:
        return api.corrigir_captura(captura, self.correcoes, self.destino, **opcoes)


class LinhaDoCanal:
    """Os três campos de um canal na grade do diálogo."""

    def __init__(
        self, dialogo: DialogoDeCorrigir, grade: QGridLayout, linha: int, canal: api.CanalDaCaptura, sondas: list[str]
    ):
        self.canal, n = canal, canal.numero
        self.grandeza = QComboBox()
        self.grandeza.setObjectName(f"grandeza_do_canal_{n}")
        for codigo, nome in api.NOMES_GRANDEZA.items():
            self.grandeza.addItem(idioma.t(nome), codigo)
        if self.grandeza.findData(canal.grandeza) < 0:
            self.grandeza.addItem(idioma.t(canal.nome_grandeza), canal.grandeza)
        self.grandeza.setCurrentIndex(self.grandeza.findData(canal.grandeza))
        self.sonda = QComboBox()
        self.sonda.setObjectName(f"sonda_do_canal_{n}")
        self.sonda.setEditable(True)
        self.sonda.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.sonda.addItems(["", *sondas])
        self.sonda.setEditText(canal.sonda_id)
        if campo := self.sonda.lineEdit():
            campo.setPlaceholderText(dialogo.tr("sem sonda"))
        self.ganho = QLineEdit(formatar_campo(canal.ganho, "g") if canal.ganho_declarado else "")
        self.ganho.setObjectName(f"ganho_do_canal_{n}")
        self.ganho.setPlaceholderText(dialogo.tr("não declarado"))
        self.ganho.setToolTip(dialogo.tr("As unidades da grandeza por volt no conector. Vazio: os valores em volts"))
        rotulo = QLabel(dialogo.tr("Canal {}").format(n))
        rotular(dialogo.tr("Grandeza do canal {}").format(n), self.grandeza)
        rotular(dialogo.tr("Sonda do canal {}").format(n), self.sonda)
        rotular(dialogo.tr("Ganho do canal {}").format(n), self.ganho)
        for coluna, campo in enumerate((rotulo, self.grandeza, self.sonda, self.ganho)):
            grade.addWidget(campo, linha, coluna)
        self.grandeza.currentIndexChanged.connect(lambda _i: dialogo._conferir())
        self.sonda.currentTextChanged.connect(lambda _t: dialogo._conferir())
        self.ganho.textChanged.connect(lambda _t: dialogo._conferir())

    def correcao(self) -> api.CorrecaoDoCanal:
        """Levanta :class:`NumeroInvalido` com um ganho que não é um número."""
        texto = self.ganho.text().strip()
        ganho = ler_numero(texto) if texto else 0.0
        if texto and ganho == 0:
            raise NumeroInvalido("0")
        return api.CorrecaoDoCanal(self.grandeza.currentData(), self.sonda.currentText().strip(), ganho)


class DialogoDeCorrigir(AparecerEsmaecendo, QDialog):
    """Os campos da captura, com os valores de agora. ``correcoes`` diz o que eles são depois do ``accepted``."""

    def __init__(self, fonte: FonteDoProjeto, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dialogo_corrigir")
        self.setWindowTitle(self.tr("Corrigir os dados de {}").format(fonte.nome))
        self.fonte, captura = fonte, captura_da(fonte)
        self.correcoes: api.Correcoes | None = None
        pode, cab = api.o_que_se_corrige(captura), captura.cabecalho

        explicacao = QLabel(
            self.tr(
                "A correção vai para uma cópia da captura, que toma o lugar desta no projeto. As amostras são as "
                "mesmas, o original não muda, e a cópia guarda os valores de antes."
            )
        )
        explicacao.setWordWrap(True)
        explicacao.setObjectName("rotulo_da_propriedade")
        self.titulo = QLineEdit(cab.titulo if cab is not None else "")
        self.titulo.setObjectName("titulo_da_captura")
        self.descricao = QPlainTextEdit(cab.descricao if cab is not None else "")
        self.descricao.setObjectName("descricao_da_captura")
        self.descricao.setTabChangesFocus(True)
        self.descricao.setFixedHeight(self.fontMetrics().height() * 4)
        textos = QGridLayout()
        textos.setHorizontalSpacing(10)
        textos.setVerticalSpacing(8)
        for linha, (texto, campo) in enumerate(
            ((self.tr("Título"), self.titulo), (self.tr("Descrição"), self.descricao))
        ):
            textos.addWidget(QLabel(texto), linha, 0, Qt.AlignmentFlag.AlignTop)
            textos.addWidget(campo, linha, 1)
            campo.setAccessibleName(texto)
            campo.setEnabled("titulo" in pode)
            if "titulo" not in pode:
                campo.setToolTip(self.tr("Esta captura não tem um cabeçalho com o título e a descrição"))
            campo.textChanged.connect(lambda *_a: self._conferir())

        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(8)
        for coluna, texto in enumerate((self.tr("Grandeza"), self.tr("Sonda"), self.tr("Ganho")), 1):
            titulo = QLabel(texto)
            titulo.setObjectName("rotulo_da_propriedade")
            grade.addWidget(titulo, 0, coluna)
        sondas = [p.stem for p in perfis_da_pasta(preferencias.pasta("sondas"))]
        self.canais = [LinhaDoCanal(self, grade, i, c, sondas) for i, c in enumerate(fonte.canais, 1)]
        for linha in self.canais:
            linha.sonda.setEnabled("sonda" in pode)
        grade.setColumnStretch(2, 1)

        self.aviso = QLabel()
        self.aviso.setObjectName("aviso_da_exportacao")
        self.aviso.setWordWrap(True)
        self.aviso.setProperty("nivel", "erro")
        botoes = QDialogButtonBox()
        self.gravar = botoes.addButton(self.tr("Corrigir"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.gravar.setObjectName("corrigir")
        self.gravar.setDefault(True)
        botoes.addButton(self.tr("Cancelar"), QDialogButtonBox.ButtonRole.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(16, 16, 16, 16)
        coluna.setSpacing(12)
        for parte in (explicacao, textos, grade, self.aviso, botoes):
            coluna.addWidget(parte) if isinstance(parte, QWidget) else coluna.addLayout(parte)
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * 78)
        self._conferir()

    def _conferir(self) -> None:
        """Lê os campos e confere as correções com as regras da gravação."""
        self.correcoes, erro = None, ""
        try:
            correcoes = api.Correcoes(
                self.titulo.text().strip() if self.titulo.isEnabled() else None,
                self.descricao.toPlainText().strip() if self.descricao.isEnabled() else None,
                {linha.canal.numero: linha.correcao() for linha in self.canais},
            )
            if api.o_que_muda(captura_da(self.fonte), correcoes):
                self.correcoes = correcoes
        except NumeroInvalido as e:
            erro = self.tr("O ganho é um número diferente de zero, ou vazio: {}").format(e)
        except api.ErroSHAN as e:
            erro = str(e)[:1].upper() + str(e)[1:]
        self.aviso.setText(erro)
        self.aviso.setVisible(bool(erro))
        self.gravar.setEnabled(self.correcoes is not None)


def abrir_o_dialogo(area, fonte: FonteDoProjeto) -> DialogoDeCorrigir | None:
    """O diálogo da correção, sem bloquear; ``None``, com o porquê, numa captura que não dá para corrigir."""
    if fonte.esta_ausente or not api.o_que_se_corrige(captura_da(fonte)):
        texto = (
            area.tr("A captura está ausente: localize o arquivo primeiro")
            if fonte.esta_ausente
            else area.tr("O cabeçalho da captura está estragado, e corrigir os dados dela esconderia isso")
        )
        Toast.mostrar(area.janela, texto, "aviso")
        return None
    dialogo = DialogoDeCorrigir(fonte, area.janela)

    def fechou(resultado: int) -> None:
        correcoes = dialogo.correcoes if resultado == QDialog.DialogCode.Accepted else None
        dialogo.deleteLater()
        if correcoes is not None:
            corrigir(area, fonte, correcoes)

    dialogo.finished.connect(fechou)
    dialogo.open()
    return dialogo


def corrigir(area, fonte: FonteDoProjeto, correcoes: api.Correcoes):
    """Grava a cópia corrigida numa tarefa e a põe no lugar da captura, num passo de desfazer. Devolve a tarefa."""
    projeto = area.projeto
    destino = nome_livre(pasta_do_novo(area, fonte) / f"{fonte.caminho.stem} {area.tr('corrigida')}", (".bin", ".h5"))
    pedido = PedidoDeCorrecao(fonte, correcoes, destino)

    def pronto(tarefa) -> None:
        if tarefa.estado == "falhou":
            Toast.mostrar(area.janela, area.tr("A correção não foi gravada: {}").format(tarefa.erro), "erro")
        if tarefa.estado != "concluida":
            return
        (pronta,) = tarefa.resultado
        if area.projeto is not projeto or fonte not in projeto.fontes:
            onde = pronta.fonte.caminho
            Toast.mostrar(area.janela, area.tr("A captura corrigida está em {}").format(onde), "info")
            return
        nova = pronta.no_projeto(area)
        inteira = TrechoRecortado(fonte.id, nova.id, 0.0, duracao_da(fonte))
        texto = area.tr("Corrigir os dados de {}").format(fonte.nome)
        projeto.pilha.push(Recortar(projeto, fonte, nova, inteira, texto=texto))
        Toast.mostrar(
            area.janela,
            area.tr("Os dados corrigidos estão em {}. O Ctrl+Z volta à captura de antes").format(nova.nome),
            "sucesso",
            8000,
        )

    return gravar(area, area.tr("Corrigir os dados de {}").format(fonte.nome), [pedido], pronto)


__all__ = ["DialogoDeCorrigir", "PedidoDeCorrecao", "abrir_o_dialogo", "corrigir"]
