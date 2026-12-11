"""A exportação dos dados de uma vista de tempo (a F5.5; FG-07): o diálogo e a coleta dos traços. A gravação é a de
``dados/exportar_dados.py`` (sem Qt), numa tarefa pesada da área (``AreaDeAnalise.exportar_dados``).

* **Os traços:** os visíveis da vista, cada um com a conversão dele (a calibração, o ganho e o offset). O padrão é
  **o dado original**, o canal como a captura o gravou. **Aplicar as transformações** e **Filtrar só nesta exportação**
  começam sempre desmarcados, e o diálogo diz o que cada traço leva: um arquivo filtrado sem querer é um dado perdido.
* **A conta** é feita ao gravar, em blocos (``dados/sinal_da_cadeia.py``), com a margem do filtro antes do trecho: as
  bordas são as da captura inteira filtrada, e nada espera pela materialização da tela.
* **A região:** a janela visível, entre os cursores (C1 e C2, ligados) ou a captura inteira. Um traço com tempo
  próprio (andado no tempo) entra com o trecho dele que aparece na região, como nas medidas.
* **O diálogo** mostra o tamanho do que vai sair (as linhas, o trecho, os bytes) e as recusas com a razão (as taxas
  diferentes, os crus de capturas de tipos diferentes, a materialização que ainda não ficou pronta), e lembra o que
  foi escolhido da última vez.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, cast

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)
from supraharmonicos.api import ErroSHAN

from ...componentes.basicos import Segmentado
from ...componentes.numeros import formatar_bytes, formatar_si
from ...dados import exportar_dados as ed
from ...dados import unidades
from ...dados.cadeia import Cadeia, Filtro
from ...dados.exportar_dados import ColunaDeDados, DadosInvalidos, OpcoesDosDados, TrechoDeDados
from ...dados.sinal_da_cadeia import SinalDaCadeia
from ...modelo.objetos import FonteDoProjeto, Projeto, Traco, Vista
from ...tema.movimento import AparecerEsmaecendo
from .processamento import CartaoDeEtapa, frase_da_etapa, nova_etapa

REGIOES = ("janela", "cursores", "inteira")
NOMES_DAS_REGIOES = {"janela": "janela", "cursores": "cursores", "inteira": "captura inteira"}
VALORES_NO_CSV_GRANDE = 20_000_000
"""Acima disso (linhas × colunas), o diálogo lembra que um CSV é lento de gravar e de abrir."""


@dataclass(frozen=True)
class PedidoDeDados:
    opcoes: OpcoesDosDados = field(default_factory=OpcoesDosDados)
    regiao: str = "janela"
    transformacoes: bool = False  # a cadeia de cada traço (os crus nunca a têm)
    filtro: Filtro | None = None  # só desta exportação, nos traços que saem sem transformação nenhuma

    def cadeia(self, traco: Traco) -> Cadeia:
        """O que é aplicado ao canal do traço."""
        if self.opcoes.crus:
            return Cadeia()
        if self.transformacoes and not traco.receita.cadeia.vazia:
            return traco.receita.cadeia
        return Cadeia((self.filtro,)) if self.filtro is not None else Cadeia()


class ColetaDaVista:
    """Os traços visíveis de uma vista de tempo como colunas. ``contexto(fonte, canal)``: o da cadeia (o serviço das
    materializações, que guarda as médias e os perfis já lidos)."""

    def __init__(self, vista: Vista, widget, projeto: Projeto, contexto: Callable[[FonteDoProjeto, int], Any]):
        self.vista, self.widget, self.projeto, self._contexto = vista, widget, projeto, contexto

    @property
    def tracos(self) -> list[Traco]:
        return [t for t in self.vista.tracos if t.receita.visivel]

    @property
    def tem_transformacoes(self) -> bool:
        return any(not t.receita.cadeia.vazia for t in self.tracos)

    @property
    def taxas(self) -> list[float]:
        """As taxas dos canais (o filtro escolhido precisa caber em todas)."""
        fontes = ((t, self._fonte(t)) for t in self.tracos)
        return sorted({f.canal(t.receita.canal).taxa_hz for t, f in fontes if f is not None}) or [1.0]

    def _fonte(self, traco: Traco) -> FonteDoProjeto | None:
        fonte = next((f for f in self.projeto.fontes if f.id == traco.receita.fonte), None)
        return None if fonte is None or fonte.esta_ausente else fonte

    # ------------------------------------------------------------------ as colunas e o trecho

    def colunas(self, pedido: PedidoDeDados) -> list[ColunaDeDados]:
        return [self._coluna(traco, pedido) for traco in self.tracos]

    def _coluna(self, traco: Traco, pedido: PedidoDeDados) -> ColunaDeDados:
        r, fonte, cadeia = traco.receita, self._fonte(traco), pedido.cadeia(traco)
        if fonte is None:
            raise DadosInvalidos(f"a captura de {r.nome} não está aberta (o arquivo não foi achado)")
        canal = fonte.canal(r.canal)
        grandeza, unidade = unidades.do_traco(
            r.unidade or cadeia.unidade_de(canal.unidade), canal.unidade, canal.nome_grandeza
        )
        receita = r.para_dict()
        if cadeia.vazia:
            amostras, (escala, deslocamento) = canal.amostras, r.afim(canal.escala, canal.deslocamento)
            if not r.cadeia.vazia:  # a cadeia fica na proveniência, como não aplicada
                receita = {**receita, "etapas": [], "etapas_nao_aplicadas": receita["etapas"]}
        else:
            try:
                amostras = SinalDaCadeia(fonte.fonte.captura, r.canal, cadeia, self._contexto(fonte, r.canal))
            except ErroSHAN as erro:
                raise DadosInvalidos(f"{r.nome}: {erro}") from None
            escala, deslocamento = r.afim(1.0, 0.0)
            if cadeia is not r.cadeia:
                receita = {**receita, "etapas": cadeia.para_lista(), "so_nesta_exportacao": True}
                if not r.cadeia.vazia:
                    receita["etapas_nao_aplicadas"] = r.cadeia.para_lista()
        return ColunaDeDados(
            r.nome,
            amostras,
            canal.taxa_hz,
            r.deslocamento_s,
            escala,
            deslocamento,
            unidade,
            grandeza,
            codigos=cadeia.vazia,
            fonte=fonte.id,
            receita=receita,
        )

    def o_que_sai(self, pedido: PedidoDeDados) -> list[tuple[str, list[str]]]:
        """O que é aplicado (por extenso; ``""``: nada) e os traços em que é, para o diálogo dizer."""
        grupos: dict[str, list[str]] = {}
        for traco in self.tracos:
            texto = " → ".join(frase_da_etapa(e) for e in pedido.cadeia(traco).ligadas)
            grupos.setdefault(texto, []).append(traco.receita.nome)
        return list(grupos.items())

    def regioes(self, regiao: str) -> list[tuple[float, float]] | None:
        """O trecho de cada traço (no tempo dele), ou ``None`` na captura inteira."""
        if regiao == "inteira":
            return None
        if regiao == "cursores":
            posicoes = self.widget.cursores
            if posicoes is None:
                raise DadosInvalidos("os cursores estão desligados")
            a, b = sorted(posicoes)
        else:
            janela = self.widget.janela_de_tempo()
            if janela is None:
                raise DadosInvalidos("a vista ainda não mostra nada")
            a, b = janela
        return [self.widget.regiao_do_traco(t, a, b) for t in self.tracos]

    def trecho(self, pedido: PedidoDeDados) -> TrechoDeDados:
        """O trecho do pedido, conferido (``DadosInvalidos`` com a razão)."""
        trecho = ed.recortar(self.colunas(pedido), self.regioes(pedido.regiao))
        ed.conferir(trecho, pedido.opcoes)
        return trecho

    def fontes_usadas(self, trecho: TrechoDeDados):
        ids = dict.fromkeys(c.fonte for c in trecho.colunas)
        return [f for f in self.projeto.fontes if f.id in ids]


def tamanho_estimado(trecho: TrechoDeDados, opcoes: OpcoesDosDados) -> int:
    """Os bytes do arquivo, mais ou menos: os binários pelo tipo; o CSV pelos algarismos (o tempo e ~18 caracteres
    por valor em unidades, ~6 por código)."""
    k = len(trecho.colunas)
    if opcoes.formato == "csv":
        return trecho.n * (18 + k * (7 if opcoes.crus else 19))
    item = trecho.colunas[0].amostras.dtype.itemsize if opcoes.crus else 8
    return trecho.n * k * item


def _milhares(n: int) -> str:
    return f"{n:,}".replace(",", " ")


class EscolhaDoFiltro(QWidget):
    """O filtro desta exportação: os mesmos campos e as mesmas recusas do cartão da seção Processamento."""

    mudou = Signal()

    def __init__(self, taxas: list[float], parent: QWidget | None = None):
        super().__init__(parent)
        self.taxas = taxas
        self.filtro = cast(Filtro, nova_etapa("passa_altas", min(taxas)))
        self._linha = QVBoxLayout(self)
        self._linha.setContentsMargins(0, 0, 0, 0)
        self._cartao: CartaoDeEtapa | None = None
        self._montar()

    def _montar(self) -> None:
        if self._cartao is not None:
            self._cartao.hide()
            self._cartao.deleteLater()
        self._cartao = CartaoDeEtapa(self.filtro, 0, 1, True, self.taxas, lambda: None)
        self._cartao.so_os_parametros()
        self._cartao.etapaMudou.connect(self._trocar)
        self._linha.addWidget(self._cartao)

    def _trocar(self, etapa: Filtro, _texto: str) -> None:
        self.filtro = etapa
        QTimer.singleShot(0, self._montar)  # o campo que mudou ainda está no próprio sinal
        self.mudou.emit()


class DialogoDeExportarDados(AparecerEsmaecendo, QDialog):
    """O pedido: o formato, a região, os valores e, no CSV, o separador e o decimal. ``pedido()`` depois do
    ``accepted``."""

    def __init__(self, coleta: ColetaDaVista, anterior: PedidoDeDados | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dialogo_exportar_dados")
        self.setWindowTitle(self.tr("Exportar os dados da vista"))
        self.coleta = coleta
        anterior = anterior or PedidoDeDados()

        n = len(coleta.tracos)
        cabeca = QLabel(self.tr("{} · {} traço(s) visível(is)").format(coleta.vista.nome, n))
        cabeca.setObjectName("titulo_exportar_dados")
        self.formato = Segmentado([ed.FORMATOS[f].nome for f in ed.FORMATOS])
        self.descricao = QLabel()
        self.descricao.setObjectName("rotulo_da_propriedade")
        self.descricao.setWordWrap(True)
        self.regiao = Segmentado([self.tr("Janela"), self.tr("Cursores"), self.tr("Captura inteira")])
        self.valores = Segmentado([self.tr("Na unidade do traço"), self.tr("Códigos do ADC")])
        self.valores.botao(1).setToolTip(
            self.tr(
                "Os códigos do ADC no tipo da captura, com a escala e o "
                "deslocamento de cada coluna para chegar à unidade"
            )
        )
        self.transformacoes = QCheckBox(self.tr("Aplicar as transformações dos traços"))
        self.transformacoes.setObjectName("aplicar_transformacoes")
        self.com_filtro = QCheckBox(self.tr("Filtrar só nesta exportação"))
        self.com_filtro.setObjectName("filtrar_na_exportacao")
        self.com_filtro.setToolTip(
            self.tr("Um filtro para os traços que saem sem transformação: a vista e o projeto não mudam")
        )
        self.filtro = EscolhaDoFiltro(coleta.taxas)
        self.filtro.hide()
        self.o_que_sai = QLabel()
        self.o_que_sai.setObjectName("rotulo_da_propriedade")
        self.o_que_sai.setWordWrap(True)
        self.separador = QComboBox()
        self.separador.setObjectName("separador_do_csv")
        for sep, nome in (
            (";", self.tr("ponto e vírgula (;)")),
            (",", self.tr("vírgula (,)")),
            ("\t", self.tr("tabulação")),
        ):
            self.separador.addItem(nome, sep)
        self.decimal = QComboBox()
        self.decimal.setObjectName("decimal_do_csv")
        self.decimal.addItem(self.tr("vírgula (1,5)"), ",")
        self.decimal.addItem(self.tr("ponto (1.5)"), ".")
        self.resumo = QLabel()
        self.resumo.setObjectName("resumo_dos_dados")
        self.resumo.setWordWrap(True)
        self.aviso = QLabel()
        self.aviso.setObjectName("aviso_da_exportacao")
        self.aviso.setWordWrap(True)

        botoes = QDialogButtonBox()
        # Botões próprios, e não os padrão: o Qt não traz a tradução deles para o português.
        self.exportar = botoes.addButton(self.tr("Exportar…"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.exportar.setObjectName("exportar_dados")
        self.exportar.setDefault(True)
        botoes.addButton(self.tr("Cancelar"), QDialogButtonBox.ButtonRole.RejectRole)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)

        grade = QGridLayout()
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(8)
        linhas = [
            (self.tr("Formato"), self.formato),
            (None, self.descricao),
            (self.tr("Região"), self.regiao),
            (self.tr("Valores"), self.valores),
            (None, self.transformacoes),
            (None, self.com_filtro),
            (None, self.filtro),
            (None, self.o_que_sai),
        ]
        self._rotulos_do_csv = []
        for i, (texto, campo) in enumerate(linhas):
            if texto:
                grade.addWidget(QLabel(texto), i, 0)
            grade.addWidget(campo, i, 1)
        for texto, campo in ((self.tr("Colunas separadas por"), self.separador), (self.tr("Decimal"), self.decimal)):
            rotulo = QLabel(texto)
            self._rotulos_do_csv.append(rotulo)
            linha = grade.rowCount()
            grade.addWidget(rotulo, linha, 0)
            grade.addWidget(campo, linha, 1)
        grade.setColumnStretch(1, 1)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(16, 16, 16, 16)
        coluna.setSpacing(12)
        coluna.addWidget(cabeca)
        coluna.addLayout(grade)
        coluna.addWidget(self.resumo)
        coluna.addWidget(self.aviso)
        coluna.addWidget(botoes)
        self.setMinimumWidth(self.fontMetrics().averageCharWidth() * 104)  # os 7 formatos sem cortar o nome

        if coleta.widget.cursores is None:
            self.regiao.habilitar(1, False, self.tr("Os cursores estão desligados (C na vista liga)"))
        self.formato.escolher(list(ed.FORMATOS).index(anterior.opcoes.formato))
        regiao = anterior.regiao if self.regiao.botao(REGIOES.index(anterior.regiao)).isEnabled() else "janela"
        self.regiao.escolher(REGIOES.index(regiao))
        self.valores.escolher(int(anterior.opcoes.crus))
        # As transformações e o filtro começam desmarcados sempre, mesmo que a exportação anterior os tenha usado.
        self.separador.setCurrentIndex(self.separador.findData(anterior.opcoes.separador))
        self.decimal.setCurrentIndex(self.decimal.findData(anterior.opcoes.decimal))
        for seletor in (self.formato, self.regiao, self.valores):
            seletor.escolhaMudou.connect(lambda _i: self._atualizar())
        for combo in (self.separador, self.decimal):
            combo.currentIndexChanged.connect(lambda _i: self._atualizar())
        for caixa in (self.transformacoes, self.com_filtro):
            caixa.toggled.connect(lambda _l: self._atualizar())
        self.filtro.mudou.connect(self._atualizar)
        self._atualizar()

    def pedido(self) -> PedidoDeDados:
        """O pedido como está escolhido (levanta ``DadosInvalidos``, se o separador e o decimal são o mesmo)."""
        opcoes = OpcoesDosDados(
            list(ed.FORMATOS)[self.formato.escolhida],
            crus=self.valores.escolhida == 1,
            separador=self.separador.currentData(),
            decimal=self.decimal.currentData(),
        )
        return PedidoDeDados(
            opcoes,
            REGIOES[self.regiao.escolhida],
            transformacoes=self.transformacoes.isEnabled() and self.transformacoes.isChecked(),
            filtro=self.filtro.filtro if self.com_filtro.isEnabled() and self.com_filtro.isChecked() else None,
        )

    def _atualizar(self) -> None:
        formato = list(ed.FORMATOS)[self.formato.escolhida]
        self.descricao.setText(ed.FORMATOS[formato].descricao)
        for widget in (*self._rotulos_do_csv, self.separador, self.decimal):  # sempre ali: o diálogo não pula
            widget.setEnabled(formato == "csv")
            widget.setToolTip("" if formato == "csv" else self.tr("Só no CSV"))
        crus = self.valores.escolhida == 1
        sem_cadeia = "" if self.coleta.tem_transformacoes else self.tr("Nenhum traço visível tem transformações")
        dos_crus = self.tr("Os códigos do ADC saem como a captura os gravou") if crus else ""
        self.transformacoes.setEnabled(not (crus or sem_cadeia))
        self.transformacoes.setToolTip(dos_crus or sem_cadeia)
        self.com_filtro.setEnabled(not crus)
        self.filtro.setVisible(self.com_filtro.isEnabled() and self.com_filtro.isChecked())
        try:
            pedido = self.pedido()
            self._dizer_o_que_sai(pedido)
            trecho = self.coleta.trecho(pedido)
        except DadosInvalidos as erro:
            self.resumo.setText("")
            self._avisar(str(erro)[:1].upper() + str(erro)[1:].rstrip(".") + ".", "erro")
            self.exportar.setEnabled(False)
            return
        t0 = trecho.t0_s
        ultima = t0 + (trecho.n - 1) / trecho.taxa_hz
        self.resumo.setText(
            self.tr("{} coluna(s) × {} linhas, de {} a {} ({}) · ~{}").format(
                len(trecho.colunas),
                _milhares(trecho.n),
                formatar_si(t0, "s", 6),
                formatar_si(ultima, "s", 6),
                formatar_si(trecho.n / trecho.taxa_hz, "s", 4),
                formatar_bytes(tamanho_estimado(trecho, pedido.opcoes)),
            )
        )
        if formato == "csv" and trecho.n * len(trecho.colunas) > VALORES_NO_CSV_GRANDE:
            self._avisar(
                self.tr(
                    "Um CSV deste tamanho é lento de gravar e de abrir; o HDF5, o MAT e o NPZ saem em "
                    "segundos e menores."
                ),
                "aviso",
            )
        else:
            self._avisar("", "info")
        self.exportar.setEnabled(True)

    def _dizer_o_que_sai(self, pedido: PedidoDeDados) -> None:
        grupos = self.coleta.o_que_sai(pedido)
        if all(not texto for texto, _nomes in grupos):
            self.o_que_sai.setText(self.tr("Os dados originais, como a captura os gravou."))
            return
        linhas = [f"{', '.join(nomes)}: {texto or self.tr('os dados originais')}" for texto, nomes in grupos]
        self.o_que_sai.setText(
            "\n".join([*linhas, self.tr("Os dados originais destes traços não vão neste arquivo.")])
            if all(texto for texto, _nomes in grupos)
            else "\n".join(linhas)
        )

    def _avisar(self, texto: str, nivel: str) -> None:
        self.aviso.setText(texto)
        self.aviso.setVisible(bool(texto))
        self.aviso.setProperty("nivel", nivel)
        self.aviso.style().unpolish(self.aviso)
        self.aviso.style().polish(self.aviso)
