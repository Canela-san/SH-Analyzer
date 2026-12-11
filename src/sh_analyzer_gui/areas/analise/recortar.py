"""Recortar a captura num trecho (DAD-01): o trecho da vista em cada captura, o diálogo, a gravação numa tarefa e a troca no
projeto.

O caminho de todo dia é a seleção no gráfico (``edicao_dos_dados.py``), que recorta as capturas da vista sem perguntar
nada. O diálogo é o das opções: uma captura, o trecho (a seleção, os cursores, a janela visível, dois tempos digitados ou
ela inteira), os canais que ficam, a taxa, o antes e o depois, o que fica de fora e o arquivo novo. A gravação é a da ``api.recortar_captura`` (os códigos copiados bit
a bit, relidos e conferidos), e a troca, um comando da pilha (``modelo/comandos.py``, ``Recortar``): o Desfazer volta à
captura inteira.

**O original não muda.** Mandá-lo para a lixeira é uma opção desmarcada, recusada quando outra captura do projeto usa o
mesmo arquivo ou quando ela veio de um pacote."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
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
from shiboken6 import isValid

from ...componentes.basicos import Botao, Segmentado
from ...componentes.campo_de_tempo import CampoDeTempo
from ...componentes.fluxo import LayoutDeFluxo
from ...componentes.numeros import formatar_bytes, formatar_si, separador_decimal
from ...componentes.primeiros_passos import e_o_exemplo
from ...componentes.relogio import RelogioDaCaptura, escrever_tempo
from ...componentes.toast import Toast, desfazer
from ...dados.anotacoes import TIPOS, rotulo
from ...dados.recorte import TrechoRecortado
from ...modelo.comandos import Recortar
from ...modelo.objetos import FonteDoProjeto, Projeto, Traco
from ...modelo.persistencia import descrever_fonte, descrever_vista
from ...tema.movimento import AparecerEsmaecendo
from .gravar_edicoes import PedidoDeRecorte, captura_da, destino_sugerido, gravar

CURSORES, JANELA, DIGITADOS, INTEIRA = range(4)
FATORES = (2, 4, 5, 10, 20, 40, 50, 100, 200, 400, 1000)
"""As reduções da taxa que o diálogo oferece."""
TAXA_MINIMA_HZ = 1_000.0
"""A menor taxa por canal oferecida: abaixo dela, nem os harmônicos da rede sobram."""
MAXIMO_DE_FORA = 6
"""Quantas anotações e painéis o diálogo lista pelo nome; o resto vira "e mais N"."""


def trecho_do_plano(fonte: FonteDoProjeto, plano: api.PlanoDoRecorte, para: str = "-") -> TrechoRecortado:
    """O trecho do plano no projeto: o que anda e o que sai das vistas. ``para``: o id da captura nova."""
    canais = None if len(plano.canais) == len(fonte.canais) else frozenset(plano.canais)
    return TrechoRecortado(fonte.id, para, plano.inicio_s, plano.duracao_s, canais)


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
    """Os traços e as anotações que saem das vistas com o recorte, e os painéis de figura que ficam sem dados, pelo
    nome."""
    t = QCoreApplication.translate
    fora, andares = [], {}
    for vista in projeto.vistas:
        fora += [t("Recortar", "{} ({})").format(x.nome, vista.nome) for x in vista.tracos if trecho.sai(x.receita)]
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


# ------------------------------------------------------------------ o trecho da vista em cada captura


def duracao_da(fonte: FonteDoProjeto) -> float:
    canal = fonte.canais[0]
    return len(canal.amostras) / canal.taxa_hz


def capturas_da_vista(widget) -> list[tuple[FonteDoProjeto, Traco]]:
    """As capturas abertas com traço na vista, cada uma com o traço que diz o tempo dela: um que segue o tempo da vista;
    o de tempo próprio, só se nenhum o segue."""
    saida = []
    for fonte in widget.projeto.fontes:
        dela = [t for t in widget.vista.tracos if t.receita.fonte == fonte.id]
        if dela and not fonte.esta_ausente:
            saida.append((fonte, min(dela, key=widget.tem_tempo_proprio)))
    return saida


def no_tempo_da_captura(widget, fonte: FonteDoProjeto, traco: Traco, a: float, b: float) -> tuple[float, float]:
    """O trecho ``[a, b]`` da vista no tempo da captura (o deslocamento do traço descontado), cortado nela."""
    duracao = duracao_da(fonte)
    de, ate = (min(duracao, max(0.0, x - traco.receita.deslocamento_s)) for x in widget.regiao_do_traco(traco, a, b))
    return de, ate


def extensao_dos_dados(widget) -> tuple[float, float] | None:
    """Do começo ao fim dos dados da vista, no tempo dela (s); ``None`` sem nenhuma captura aberta."""
    pontas = []
    for fonte, traco in capturas_da_vista(widget):
        t0 = traco.receita.deslocamento_s
        x = widget._tempo_de(traco)
        pontas += [x.na_vista(t0), x.na_vista(t0 + duracao_da(fonte))]
    return (min(pontas), max(pontas)) if pontas else None


def relogio_da_vista(widget) -> RelogioDaCaptura | None:
    """A hora do tempo 0 da vista, pelo relógio da placa; ``None`` sem a hora na captura, ou com capturas de horas
    diferentes lado a lado (o eixo não tem uma hora só)."""
    inicios = []
    for fonte, traco in capturas_da_vista(widget):
        instante = api.instante_da_primeira_amostra(captura_da(fonte))
        if instante is None or widget.tem_tempo_proprio(traco):
            return None
        inicios.append(instante.astimezone() - timedelta(seconds=traco.receita.deslocamento_s))
    if not inicios or max(inicios) - min(inicios) > timedelta(milliseconds=1):
        return None
    limites = extensao_dos_dados(widget)
    return RelogioDaCaptura(inicios[0], limites[1] if limites is not None else 0.0)


def planos_da_vista(widget, a: float, b: float) -> tuple[list[tuple[FonteDoProjeto, api.PlanoDoRecorte]], str]:
    """O recorte do trecho ``[a, b]`` da vista em cada captura que tem dados dentro e fora dele; sem nenhuma, o porquê."""
    planos, motivo = [], ""
    for fonte, traco in capturas_da_vista(widget):
        try:
            plano = api.planejar_recorte(captura_da(fonte), *no_tempo_da_captura(widget, fonte, traco, a, b))
        except api.ErroSHAN as erro:
            motivo = motivo or str(erro)[:1].upper() + str(erro)[1:]
            continue
        planos.append((fonte, plano))
    return planos, "" if planos else motivo


@dataclass(frozen=True)
class JanelaDoRecorte:
    """A janela de tempo de antes da edição, e como voltar a ela se o recorte não sair."""

    antes: dict[str, tuple[float, float]]
    voltar: Callable[[], None]


class DialogoDeRecortar(AparecerEsmaecendo, QDialog):
    """O pedido do recorte: o trecho, os canais que ficam e a taxa. ``pedido()`` depois do ``accepted``."""

    def __init__(
        self,
        area,
        widget,
        fontes: list[FonteDoProjeto],
        fonte: FonteDoProjeto,
        parent: QWidget | None = None,
        *,
        trecho: tuple[float, float] | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("dialogo_recortar")
        self.setWindowTitle(self.tr("Recortar neste trecho"))
        self.area, self.widget, self.projeto, self.fontes = area, widget, area.projeto, fontes
        self.plano: api.PlanoDoRecorte | None = None
        self._destino_escolhido: Path | None = None
        self.trecho = trecho  # o escolhido no gráfico, no tempo da vista

        self.escolha_da_fonte = QComboBox()
        self.escolha_da_fonte.setObjectName("fonte_do_recorte")
        for f in fontes:
            self.escolha_da_fonte.addItem(f.nome, f)
        self.escolha_da_fonte.setCurrentIndex(fontes.index(fonte))
        self.escolha_da_fonte.setEnabled(len(fontes) > 1)
        self.regiao = Segmentado(
            [self.tr("Cursores"), self.tr("Janela visível"), self.tr("Tempos digitados"), self.tr("Tudo")]
        )
        self.regiao.setObjectName("regiao_do_recorte")
        self.de, self.ate = CampoDeTempo(minimo=0.0), CampoDeTempo(minimo=0.0)
        self.de.setObjectName("recortar_de")
        self.de.setAccessibleName(self.tr("Começo do recorte"))
        self.ate.setObjectName("recortar_ate")
        self.ate.setAccessibleName(self.tr("Fim do recorte"))
        tempos = QHBoxLayout()
        tempos.setSpacing(8)
        tempos.addWidget(self.de, 1)
        tempos.addWidget(QLabel(self.tr("até")))
        tempos.addWidget(self.ate, 1)

        self.canais = QWidget()
        self.canais.setObjectName("canais_do_recorte")
        self._fluxo_dos_canais = LayoutDeFluxo(self.canais, espaco=12)
        self._fluxo_dos_canais.setContentsMargins(0, 0, 0, 0)
        self.caixas: dict[int, QCheckBox] = {}
        self.taxa = QComboBox()
        self.taxa.setObjectName("taxa_do_recorte")
        self.taxa.setToolTip(
            self.tr(
                "Menos amostras, com um filtro antialias antes: o que passava da nova metade da taxa sai, em vez de "
                "aparecer dobrado onde não existe"
            )
        )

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
                (self.tr("Canais"), self.canais),
                (self.tr("Taxa"), self.taxa),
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
                "O que for escolhido vai para uma captura nova, que toma o lugar desta no projeto. O original fica "
                "como está. Com a mesma taxa, as amostras são copiadas sem perda."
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
        self.regiao.escolher(DIGITADOS if trecho is not None else CURSORES if com_cursores else JANELA)
        self.regiao.escolhaMudou.connect(lambda _i: self._tempos_da_regiao())
        self.escolha_da_fonte.currentIndexChanged.connect(lambda _i: self._outra_fonte())
        self.taxa.currentIndexChanged.connect(lambda _i: self._atualizar())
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
        return destino_sugerido(self.area, self.fonte, self.plano)

    # ------------------------------------------------------------------ o trecho

    def _outra_fonte(self) -> None:
        motivo = por_que_fica(self.projeto, self.fonte)
        self.lixeira.setEnabled(not motivo)
        self.lixeira.setToolTip(self.tr("O original fica: {}").format(motivo) if motivo else "")
        if motivo:
            self.lixeira.setChecked(False)
        self._mostrar_os_canais_e_as_taxas()
        self._tempos_da_regiao()

    def _mostrar_os_canais_e_as_taxas(self) -> None:
        """Os canais e as taxas da captura escolhida, sem mexer em nada: todos eles, e a taxa dela."""
        for caixa in self.caixas.values():
            self._fluxo_dos_canais.removeWidget(caixa)
            caixa.deleteLater()
        self.caixas = {}
        for canal in self.fonte.canais:
            caixa = QCheckBox(self.tr("{} ({})").format(canal.numero, self.tr(canal.nome_grandeza)))
            caixa.setObjectName(f"canal_{canal.numero}_do_recorte")
            caixa.setChecked(True)
            caixa.toggled.connect(lambda _ligado: self._atualizar())
            self._fluxo_dos_canais.addWidget(caixa)
            self.caixas[canal.numero] = caixa
        taxa = self.fonte.canais[0].taxa_hz
        self.taxa.blockSignals(True)
        self.taxa.clear()
        self.taxa.addItem(self.tr("A da captura: {} por canal").format(formatar_si(taxa, "S/s")), 1)
        for fator in FATORES:
            if taxa / fator >= TAXA_MINIMA_HZ:
                self.taxa.addItem(
                    self.tr("{} por canal (÷ {}): o espectro até {}").format(
                        formatar_si(taxa / fator, "S/s"), fator, formatar_si(api.faixa_util_hz(taxa, fator), "Hz")
                    ),
                    fator,
                )
        self.taxa.blockSignals(False)

    def _tempos_da_regiao(self) -> None:
        """Os tempos dos cursores, da janela ou da seleção do gráfico, no tempo da captura."""
        regiao = None
        if self.regiao.escolhida == INTEIRA:
            for campo, valor in ((self.de, 0.0), (self.ate, duracao_da(self.fonte))):
                campo.definir_valor(valor)
        elif self.regiao.escolhida != DIGITADOS:
            cursores = self.widget.cursores if self.regiao.escolhida == CURSORES else None
            regiao = sorted(cursores) if cursores is not None else self.widget.janela_de_tempo()
        elif self.trecho is not None:
            regiao = self.trecho
        traco = dict(capturas_da_vista(self.widget)).get(self.fonte)
        if regiao is not None and traco is not None:
            tempos = no_tempo_da_captura(self.widget, self.fonte, traco, *regiao)
            for campo, valor in zip((self.de, self.ate), tempos, strict=True):
                campo.definir_valor(valor)
        self._atualizar()

    def _digitou(self) -> None:
        self.trecho = None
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
            self.plano = api.planejar_recorte(
                captura,
                self.de.valor,
                self.ate.valor,
                canais=[numero for numero, caixa in self.caixas.items() if caixa.isChecked()],
                fator=self.taxa.currentData(),
            )
        except api.ErroSHAN as erro:
            self.plano = None
            for _antes, depois in self.numeros.values():
                depois.setText("—")
            self._avisar(str(erro)[:1].upper() + str(erro)[1:], "erro")
            self.recortar.setEnabled(False)
            return
        p = self.plano
        for nome, antes, depois in (
            ("duracao", escrever_tempo(duracao_da(self.fonte)), escrever_tempo(p.duracao_s)),
            ("amostras", _milhares(len(canal.amostras)), _milhares(p.quadros)),
            ("tamanho", formatar_bytes(p.bytes_da_origem), formatar_bytes(p.bytes)),
        ):
            self.numeros[nome][0].setText(antes)
            self.numeros[nome][1].setText(depois)
        destino = self.destino()
        self.arquivo.setText(destino.name)
        self.arquivo.setToolTip(str(destino))
        fora = o_que_fica_de_fora(self.projeto, trecho_do_plano(self.fonte, p))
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


def abrir_o_dialogo(area, vista=None, trecho: tuple[float, float] | None = None) -> DialogoDeRecortar | None:
    """O diálogo do recorte para a vista de tempo (a ativa, sem ``vista``), sem bloquear; ``None``, com o porquê, quando
    não há o que recortar. ``trecho``: o escolhido no gráfico, no tempo da vista."""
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
    dialogo = DialogoDeRecortar(area, widget, fontes, fontes[0], area.janela, trecho=trecho)

    def fechou(resultado: int) -> None:
        if area.dialogo_de_recortar is dialogo:
            area.dialogo_de_recortar = None
        pedido = dialogo.pedido() if resultado == QDialog.DialogCode.Accepted else None
        dialogo.deleteLater()
        if pedido is not None:
            widget.edicao.abrir(False)
            recortar(area, [pedido])

    dialogo.finished.connect(fechou)
    area.dialogo_de_recortar = dialogo
    dialogo.open()
    return dialogo


def recortar(area, pedidos: Sequence[PedidoDeRecorte], janela: JanelaDoRecorte | None = None):
    """Grava os recortes numa tarefa e os põe no lugar das capturas, num passo só de desfazer. Cada captura nova chega com
    as pirâmides e os traços transformados já prontos: a troca na tela é num quadro só. Devolve a tarefa.

    ``janela``: a da vista de onde o recorte saiu, que o Desfazer mostra de novo."""
    projeto, pedidos = area.projeto, tuple(pedidos)
    nome = pedidos[0].fonte.nome if len(pedidos) == 1 else area.tr("{} capturas").format(len(pedidos))
    return gravar(
        area,
        area.tr("Recortar {}").format(nome),
        pedidos,
        lambda tarefa: _pronto(area, projeto, pedidos, janela, tarefa),
    )


def recortar_o_trecho(area, widget, a: float, b: float):
    """O "Recortar" da edição no gráfico: as capturas da vista ficam só com ``[a, b]``, sem perguntar nada. O gráfico
    desliza até o trecho enquanto o recorte é gravado. Devolve a tarefa (``None``, com o porquê, sem o que recortar)."""
    planos, motivo = planos_da_vista(widget, a, b)
    if not planos:
        Toast.mostrar(area.janela, motivo or area.tr("A vista não tem nenhuma captura para recortar"), "aviso")
        return None
    pedidos: list[PedidoDeRecorte] = []
    for fonte, plano in planos:
        destino = destino_sugerido(area, fonte, plano, {p.destino for p in pedidos})
        pedidos.append(PedidoDeRecorte(fonte, plano, destino))
    antes = widget.janela_de_tempo()
    widget.edicao.abrir(False)
    widget.mostrar_tempo(a, b, animar=True)

    def voltar() -> None:
        if antes is not None and isValid(widget):
            widget.mostrar_tempo(*antes, animar=True)

    janela = JanelaDoRecorte({widget.vista.id: antes} if antes is not None else {}, voltar)
    return recortar(area, pedidos, janela)


def _pronto(area, projeto: Projeto, pedidos: tuple[PedidoDeRecorte, ...], janela: JanelaDoRecorte | None, tarefa):
    if tarefa.estado == "falhou":
        Toast.mostrar(area.janela, area.tr("O recorte não foi gravado: {}").format(tarefa.erro), "erro")
    if tarefa.estado != "concluida":
        if janela is not None:
            janela.voltar()
        return
    if area.projeto is not projeto or any(p.fonte not in projeto.fontes for p in pedidos):
        # o projeto mudou enquanto gravava
        onde = ", ".join(str(p.destino) for p in pedidos)
        Toast.mostrar(area.janela, area.tr("O recorte está em {}").format(onde), "info")
        return
    comandos: list[Recortar] = []
    primeiro = pedidos[0]
    if len(pedidos) > 1:
        projeto.pilha.beginMacro(area.tr("Recortar {} capturas").format(len(pedidos)))
    try:
        for pedido, pronta in zip(pedidos, tarefa.resultado, strict=True):
            nova = pronta.no_projeto(area)
            trecho = trecho_do_plano(pedido.fonte, pedido.plano, nova.id)
            # O primeiro é o último a ser desfeito: é ele que devolve a janela.
            antes = janela.antes if janela is not None and not comandos else {}
            comandos.append(Recortar(projeto, pedido.fonte, nova, trecho, janelas=antes))
            projeto.pilha.push(comandos[-1])
    finally:
        if len(pedidos) > 1:
            projeto.pilha.endMacro()
    textos = [
        area.tr("Ficaram {} de {}").format(
            escrever_tempo(primeiro.plano.duracao_s), escrever_tempo(duracao_da(primeiro.fonte))
        )
    ]
    textos += [
        _descartar_o_original(area, projeto, comando, p.fonte)
        for comando, p in zip(comandos, pedidos, strict=True)
        if p.para_a_lixeira
    ]
    Toast.mostrar(area.janela, ". ".join(textos), "sucesso", acao=desfazer(projeto.pilha))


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
