"""Recortar a captura num trecho (DAD-01): o diálogo, a gravação numa tarefa e a troca no projeto.

O trecho sai dos cursores, da janela visível ou de dois tempos digitados, sempre no tempo da captura. O diálogo mostra o
antes e o depois, o que fica de fora e o arquivo novo. A gravação é a da ``api.recortar_captura`` (os códigos copiados bit
a bit, relidos e conferidos), e a troca, um comando da pilha (``modelo/comandos.py``, ``Recortar``): o Desfazer volta à
captura inteira.

**O original não muda.** Mandá-lo para a lixeira é uma opção desmarcada, recusada quando outra captura do projeto usa o
mesmo arquivo ou quando ela veio de um pacote."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import supraharmonicos.api as api
from PySide6.QtCore import QCoreApplication, QFile, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ... import preferencias
from ...componentes.basicos import Botao, CampoComUnidade, Segmentado
from ...componentes.numeros import formatar_bytes, formatar_si, separador_decimal
from ...componentes.primeiros_passos import e_o_exemplo
from ...componentes.toast import Toast
from ...dados.anotacoes import TIPOS, rotulo
from ...dados.captura import abrir_fonte
from ...dados.recorte import TrechoRecortado, nome_do_recorte
from ...modelo.comandos import Recortar
from ...modelo.objetos import FonteDoProjeto, Projeto
from ...modelo.persistencia import descrever_fonte, descrever_vista
from ...tema.movimento import AparecerEsmaecendo

CURSORES, JANELA, DIGITADOS = range(3)
MAXIMO_DE_FORA = 6
"""Quantas anotações e painéis o diálogo lista pelo nome; o resto vira "e mais N"."""


@dataclass(frozen=True)
class PedidoDeRecorte:
    fonte: FonteDoProjeto
    plano: api.PlanoDoRecorte
    destino: Path
    para_a_lixeira: bool = False


def mandar_para_a_lixeira(caminho: Path) -> bool:
    return bool(QFile.moveToTrash(str(caminho)))


def por_que_fica(projeto: Projeto, fonte: FonteDoProjeto) -> str:
    """Por que o original não pode ir para a lixeira ('' se pode)."""
    if fonte.pacote is not None:
        return QCoreApplication.translate("Recortar", "a captura veio de um pacote, que continua sendo o original")
    if e_o_exemplo(fonte.caminho):
        return QCoreApplication.translate("Recortar", "a captura de exemplo é do aplicativo")
    if any(f is not fonte and not f.esta_ausente and f.caminho == fonte.caminho for f in projeto.fontes):
        return QCoreApplication.translate("Recortar", "outra captura do projeto usa o mesmo arquivo")
    return ""


def o_que_fica_de_fora(projeto: Projeto, trecho: TrechoRecortado) -> list[str]:
    """As anotações que saem das vistas com o recorte e os painéis de figura que ficam sem dados, pelo nome."""
    t = QCoreApplication.translate
    fora, andares = [], {}
    for vista in projeto.vistas:
        if vista.tipo != "tempo":
            continue
        andar = andares[vista.id] = trecho.andar(traco.receita.fonte for traco in vista.tracos)
        for a in trecho.de_fora(vista.anotacoes, andar):
            nome = rotulo(a, separador=separador_decimal()) or t("Recortar", TIPOS[a.tipo])
            fora.append(t("Recortar", "{} ({})").format(nome, vista.nome))
    salvas = {v.id: descrever_vista(v) for v in projeto.vistas}
    for figura in projeto.figuras:
        rotulos = figura.rotulos()
        for painel in figura.paineis:
            novo = trecho.painel(painel, salvas, andares)
            if novo is not painel and trecho.painel_de_fora(novo):
                fora.append(
                    t("Recortar", "o painel {} da figura {}").format(rotulos[painel.id] or painel.id, figura.nome)
                )
    return fora


class DialogoDeRecortar(AparecerEsmaecendo, QDialog):
    """O pedido do recorte. ``pedido()`` depois do ``accepted``."""

    def __init__(
        self, area, widget, fontes: list[FonteDoProjeto], fonte: FonteDoProjeto, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.setObjectName("dialogo_recortar")
        self.setWindowTitle(self.tr("Recortar neste trecho"))
        self.area, self.widget, self.projeto, self.fontes = area, widget, area.projeto, fontes
        self.plano: api.PlanoDoRecorte | None = None
        self._destino_escolhido: Path | None = None

        self.escolha_da_fonte = QComboBox()
        self.escolha_da_fonte.setObjectName("fonte_do_recorte")
        for f in fontes:
            self.escolha_da_fonte.addItem(f.nome, f)
        self.escolha_da_fonte.setCurrentIndex(fontes.index(fonte))
        self.escolha_da_fonte.setEnabled(len(fontes) > 1)
        self.regiao = Segmentado([self.tr("Cursores"), self.tr("Janela visível"), self.tr("Tempos digitados")])
        self.de = CampoComUnidade("s", 0.0, minimo=0.0, digitos=9)
        self.ate = CampoComUnidade("s", 0.0, minimo=0.0, digitos=9)
        self.de.setObjectName("recortar_de")
        self.ate.setObjectName("recortar_ate")
        tempos = QHBoxLayout()
        tempos.setSpacing(8)
        tempos.addWidget(self.de, 1)
        tempos.addWidget(QLabel(self.tr("até")))
        tempos.addWidget(self.ate, 1)

        self.numeros = {}
        tabela = QGridLayout()
        tabela.setHorizontalSpacing(18)
        tabela.setVerticalSpacing(4)
        for coluna, texto in ((1, self.tr("A captura")), (2, self.tr("O recorte"))):
            titulo = QLabel(texto)
            titulo.setObjectName("rotulo_da_propriedade")
            tabela.addWidget(titulo, 0, coluna, Qt.AlignmentFlag.AlignRight)
        for linha, (nome, texto) in enumerate(
            (
                ("duracao", self.tr("Duração")),
                ("amostras", self.tr("Amostras por canal")),
                ("tamanho", self.tr("Tamanho")),
            ),
            1,
        ):
            tabela.addWidget(QLabel(texto), linha, 0)
            self.numeros[nome] = (QLabel(), QLabel())
            for coluna, rotulo_ in enumerate(self.numeros[nome], 1):
                tabela.addWidget(rotulo_, linha, coluna, Qt.AlignmentFlag.AlignRight)
        tabela.setColumnStretch(0, 1)

        self.arquivo = QLabel()
        self.arquivo.setObjectName("arquivo_do_recorte")
        self.arquivo.setWordWrap(True)
        self.arquivo.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        escolher = Botao(self.tr("Mudar…"), "fantasma", "pasta")
        escolher.setObjectName("escolher_o_arquivo_do_recorte")
        escolher.clicked.connect(self._escolher_o_destino)
        linha_do_arquivo = QHBoxLayout()
        linha_do_arquivo.setSpacing(8)
        linha_do_arquivo.addWidget(self.arquivo, 1)
        linha_do_arquivo.addWidget(escolher)
        self.lixeira = QCheckBox(self.tr("Mandar o original para a lixeira depois de conferir o recorte"))
        self.lixeira.setObjectName("original_para_a_lixeira")

        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(8)
        for linha, (texto, campo) in enumerate(
            (
                (self.tr("Captura"), self.escolha_da_fonte),
                (self.tr("Trecho"), self.regiao),
                (self.tr("De"), tempos),
                (self.tr("Arquivo"), linha_do_arquivo),
            )
        ):
            grade.addWidget(QLabel(texto), linha, 0)
            if isinstance(campo, QWidget):
                grade.addWidget(campo, linha, 1)
            else:
                grade.addLayout(campo, linha, 1)
        grade.setColumnStretch(1, 1)
        explicacao = QLabel(
            self.tr(
                "As amostras do trecho vão para uma captura nova, sem perda, e ela toma o lugar desta no projeto. "
                "O original fica como está."
            )
        )
        explicacao.setWordWrap(True)
        explicacao.setObjectName("rotulo_da_propriedade")
        self.aviso = QLabel()
        self.aviso.setObjectName("aviso_da_exportacao")
        self.aviso.setWordWrap(True)
        botoes = QDialogButtonBox()
        # Botões próprios, e não os padrão: o Qt não traz a tradução deles para o português.
        self.recortar = botoes.addButton(self.tr("Recortar"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.recortar.setObjectName("recortar")
        self.recortar.setDefault(True)
        botoes.addButton(self.tr("Cancelar"), QDialogButtonBox.ButtonRole.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(16, 16, 16, 16)
        coluna.setSpacing(12)
        coluna.addWidget(explicacao)
        coluna.addLayout(grade)
        coluna.addLayout(tabela)
        coluna.addWidget(self.lixeira)
        coluna.addWidget(self.aviso)
        coluna.addWidget(botoes)
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * 78)

        com_cursores = widget.cursores is not None
        self.regiao.habilitar(CURSORES, com_cursores, self.tr("Os cursores estão desligados (C na vista liga)"))
        self.regiao.escolher(CURSORES if com_cursores else JANELA)
        self.regiao.escolhaMudou.connect(lambda _i: self._tempos_da_regiao())
        self.escolha_da_fonte.currentIndexChanged.connect(lambda _i: self._outra_fonte())
        for campo in (self.de, self.ate):
            campo.valorMudou.connect(lambda _v: self._digitou())
        self._outra_fonte()

    @property
    def fonte(self) -> FonteDoProjeto:
        return self.escolha_da_fonte.currentData()

    def pedido(self) -> PedidoDeRecorte:
        assert self.plano is not None  # o botão só liga com ele
        return PedidoDeRecorte(self.fonte, self.plano, self.destino(), self.lixeira.isChecked())

    def destino(self) -> Path:
        """O arquivo do recorte: o escolhido, ou o sugerido para o trecho de agora."""
        assert self.plano is not None
        if self._destino_escolhido is not None:
            return self._destino_escolhido.with_suffix(self.plano.extensao)
        original = self.fonte.caminho
        pasta = Path(self.fonte.pacote[0]).parent if self.fonte.pacote is not None else original.parent
        if e_o_exemplo(original) or not os.access(pasta, os.W_OK):
            pasta = Path(self.area.janela.controle._pasta_inicial())
        return nome_do_recorte(pasta / original.name, self.plano.inicio_s, self.plano.fim_s, self.plano.extensao)

    # ------------------------------------------------------------------ o trecho

    def _outra_fonte(self) -> None:
        motivo = por_que_fica(self.projeto, self.fonte)
        self.lixeira.setEnabled(not motivo)
        self.lixeira.setToolTip(self.tr("O original fica: {}").format(motivo) if motivo else "")
        if motivo:
            self.lixeira.setChecked(False)
        self._tempos_da_regiao()

    def _tempos_da_regiao(self) -> None:
        """Os tempos dos cursores ou da janela, no tempo da captura (o deslocamento do traço descontado)."""
        if self.regiao.escolhida != DIGITADOS:
            cursores = self.widget.cursores if self.regiao.escolhida == CURSORES else None
            regiao = sorted(cursores) if cursores is not None else self.widget.janela_de_tempo()
            dela = [t for t in self.widget.vista.tracos if t.receita.fonte == self.fonte.id]
            dela.sort(key=self.widget.tem_tempo_proprio)  # o tempo da vista; o próprio, só se nenhum o segue
            traco = dela[0] if dela else None
            if regiao is not None and traco is not None:
                a, b = self.widget.regiao_do_traco(traco, *regiao)
                canal = self.fonte.canais[0]
                duracao = len(canal.amostras) / canal.taxa_hz
                for campo, valor in ((self.de, a), (self.ate, b)):
                    campo.definir_valor(min(duracao, max(0.0, valor - traco.receita.deslocamento_s)))
        self._atualizar()

    def _digitou(self) -> None:
        if self.regiao.escolhida != DIGITADOS:
            self.regiao.escolher(DIGITADOS)
        self._atualizar()

    def _escolher_o_destino(self) -> None:
        if self.plano is None:
            return
        escolhido = self.area.janela.controle.dialogos.salvar_arquivo(
            self.tr("Gravar o recorte como"),
            self.tr("Captura (*{})").format(self.plano.extensao),
            str(self.destino()),
        )
        if escolhido:
            self._destino_escolhido = Path(escolhido)
            self._atualizar()

    def _atualizar(self) -> None:
        fonte = self.fonte.fonte
        assert fonte is not None  # só uma captura aberta está na escolha
        captura = fonte.captura
        canal = captura.canais[0]
        try:
            self.plano = api.planejar_recorte(captura, self.de.valor, self.ate.valor)
        except api.ErroSHAN as erro:
            self.plano = None
            for _antes, depois in self.numeros.values():
                depois.setText("—")
            self._avisar(str(erro)[:1].upper() + str(erro)[1:], "erro")
            self.recortar.setEnabled(False)
            return
        p = self.plano
        for nome, antes, depois in (
            ("duracao", formatar_si(len(canal.amostras) / canal.taxa_hz, "s", 6), formatar_si(p.duracao_s, "s", 6)),
            ("amostras", _milhares(len(canal.amostras)), _milhares(p.quadros)),
            ("tamanho", formatar_bytes(p.bytes_da_origem), formatar_bytes(p.bytes)),
        ):
            self.numeros[nome][0].setText(antes)
            self.numeros[nome][1].setText(depois)
        destino = self.destino()
        self.arquivo.setText(destino.name)
        self.arquivo.setToolTip(str(destino))
        fora = o_que_fica_de_fora(self.projeto, TrechoRecortado(self.fonte.id, "-", p.inicio_s, p.duracao_s))
        mais = len(fora) - MAXIMO_DE_FORA
        lista = "; ".join(fora[:MAXIMO_DE_FORA]) + (self.tr("; e mais {}").format(mais) if mais > 0 else "")
        self._avisar(
            self.tr("Fica de fora do trecho, e volta com o Desfazer: {}.").format(lista) if fora else "", "aviso"
        )
        self.recortar.setEnabled(True)

    def _avisar(self, texto: str, nivel: str) -> None:
        self.aviso.setText(texto)
        self.aviso.setVisible(bool(texto))
        self.aviso.setProperty("nivel", nivel)
        self.aviso.style().unpolish(self.aviso)
        self.aviso.style().polish(self.aviso)


def _milhares(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def abrir_o_dialogo(area, vista=None) -> DialogoDeRecortar | None:
    """O diálogo do recorte para a vista de tempo (a ativa, sem ``vista``), sem bloquear; ``None``, com o porquê, quando
    não há o que recortar."""
    vista = vista or area.vista_ativa()
    widget = area.widget_da_vista(vista) if vista is not None else None
    if vista is None or vista.tipo != "tempo" or widget is None:
        Toast.mostrar(area.janela, area.tr("O recorte sai de uma vista de tempo: abra uma"), "aviso")
        return None
    selecionados = [t for t in area.janela.selecao.tracos if t in vista.tracos]
    ids = list(dict.fromkeys(t.receita.fonte for t in (*selecionados, *vista.tracos)))
    fontes = [f for i in ids for f in area.projeto.fontes if f.id == i and not f.esta_ausente]
    if not fontes:
        Toast.mostrar(area.janela, area.tr("A vista não tem nenhuma captura para recortar"), "aviso")
        return None
    dialogo = DialogoDeRecortar(area, widget, fontes, fontes[0], area.janela)

    def fechou(resultado: int) -> None:
        if area.dialogo_de_recortar is dialogo:
            area.dialogo_de_recortar = None
        pedido = dialogo.pedido() if resultado == QDialog.DialogCode.Accepted else None
        dialogo.deleteLater()
        if pedido is not None:
            recortar(area, pedido)

    dialogo.finished.connect(fechou)
    area.dialogo_de_recortar = dialogo
    dialogo.open()
    return dialogo


def recortar(area, pedido: PedidoDeRecorte):
    """Grava o recorte numa tarefa e o põe no lugar da captura. Devolve a tarefa."""
    projeto, fonte = area.projeto, pedido.fonte
    captura, sondas = fonte.fonte.captura, preferencias.pasta("sondas")
    versao = QCoreApplication.applicationVersion() or "dev"

    def trabalho(progresso, cancelado):
        caminho = api.recortar_captura(
            captura, pedido.plano, pedido.destino, aplicativo=versao, progresso=progresso, cancelado=cancelado
        )
        return abrir_fonte(caminho, sondas_dir=sondas)

    return area.janela.tarefas.iniciar(
        area.tr("Recortar {}").format(fonte.nome),
        trabalho,
        "dados",
        pesada=True,
        ao_terminar=lambda tarefa: _pronto(area, projeto, pedido, tarefa),
    )


def _pronto(area, projeto: Projeto, pedido: PedidoDeRecorte, tarefa) -> None:
    if tarefa.estado == "falhou":
        Toast.mostrar(area.janela, area.tr("O recorte não foi gravado: {}").format(tarefa.erro), "erro")
    if tarefa.estado != "concluida":
        return
    if area.projeto is not projeto or pedido.fonte not in projeto.fontes:  # o projeto mudou enquanto gravava
        Toast.mostrar(area.janela, area.tr("O recorte está em {}").format(pedido.destino), "info")
        return
    nova = FonteDoProjeto(tarefa.resultado)
    trecho = TrechoRecortado(pedido.fonte.id, nova.id, pedido.plano.inicio_s, pedido.plano.duracao_s)
    comando = Recortar(projeto, pedido.fonte, nova, trecho)
    projeto.pilha.push(comando)
    texto = area.tr("{} no lugar de {} ({} de {})").format(
        nova.nome,
        pedido.fonte.nome,
        formatar_bytes(pedido.plano.bytes),
        formatar_bytes(pedido.plano.bytes_da_origem),
    )
    if pedido.para_a_lixeira:
        texto += ". " + _descartar_o_original(area, projeto, comando, pedido.fonte)
    Toast.mostrar(area.janela, texto, "sucesso", 8000)


def _descartar_o_original(area, projeto: Projeto, comando: Recortar, fonte: FonteDoProjeto) -> str:
    """Manda o original para a lixeira, com o recorte já conferido e no projeto; devolve o que dizer."""
    if motivo := por_que_fica(projeto, fonte):  # o projeto pode ter mudado enquanto o recorte era gravado
        return area.tr("O original ficou: {}").format(motivo)
    caminho = fonte.caminho
    ausente = FonteDoProjeto.ausente(descrever_fonte(fonte, caminho.parent))
    if not mandar_para_a_lixeira(caminho):
        return area.tr("O original ficou em {}: o sistema não o deixou ir para a lixeira").format(caminho.parent)
    comando.esquecer_o_original(ausente)
    return area.tr("O original está na lixeira")
