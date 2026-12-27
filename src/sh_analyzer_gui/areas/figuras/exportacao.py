"""A seção Exportar das propriedades da figura (a F5.4; o fim da coluna da direita no F1): o formato, o dpi, as
opções (o texto editável do SVG, as curvas rasterizadas, todos os pontos) e os botões de exportar e de copiar.

A seção só monta o pedido (``OpcoesDeExportacao``) e o mostra: quem exporta é a área (numa tarefa, com o progresso).
O que não pode sair diz o porquê ali mesmo (o dpi acima do que a página aguenta, o PGF sem LaTeX), e "todos os
pontos" diz quantos vão, com o aviso do tamanho acima de 2 M.

**Os perfis, os formatos juntos e o nome** (docs/gui-melhorias.md, 5.3; ``dados/perfis_de_exportacao.py``): o perfil
escolhe as saídas (o IEEE, a Elsevier, o relatório FAPESP, o slide, ou o do modelo da página de cada figura); sem
perfil, o formato de cima e, se marcados, outros "junto" (o PDF e a PNG de uma vez). O modelo do nome
(``{figura}_{data}``) vale para os arquivos que saem juntos. "Exportar todas" leva as figuras do projeto a uma pasta,
cada uma pelas mesmas escolhas.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...componentes.basicos import Botao, Segmentado
from ...componentes.numeros import formatar_si
from ...dados import exportar_figura as ex
from ...dados import perfis_de_exportacao as perfis
from ...dados.exportar_figura import OpcoesDeExportacao, OpcoesInvalidas
from ...dados.figura import Figura

FORMATOS = tuple(ex.FORMATOS)
JUNTO = ("pdf", "png", "svg")
"""Os formatos que saem junto com o de cima, sem perfil."""


class SecaoDeExportacao(QFrame):
    exportarPedido = Signal(object)  # OpcoesDeExportacao
    copiarPedido = Signal()
    empacotarPedido = Signal(object)  # OpcoesDeExportacao: o pacote reproduzível, com a figura nelas
    manterPedido = Signal(bool)  # ligar (pergunta o arquivo) ou desligar o "Manter exportada"
    exportarVariasPedido = Signal(object)  # list[OpcoesDeExportacao]: a figura em vários arquivos, numa pasta
    exportarTodasPedido = Signal()  # as figuras do projeto, numa pasta
    opcoesMudaram = Signal()  # o formato, o dpi, o perfil… (a conferência da figura refaz o raster)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("secao_da_figura")
        self.figura: Figura | None = None
        self.contar_pontos: Callable[[], int] | None = None  # a área dá (os dados vêm do projeto)
        self._ocupada = False
        self._dpi_por_formato = {f: ex.FORMATOS[f].dpi_padrao for f in FORMATOS}

        titulo = QLabel(self.tr("Exportar"))
        titulo.setObjectName("titulo_da_secao_da_figura")
        self.formato = Segmentado([ex.FORMATOS[f].nome for f in FORMATOS], colunas=4)
        self.formato.setProperty("compacto", True)  # os sete formatos, em duas linhas, na largura da lateral
        self.formato.escolhaMudou.connect(self._formato_mudou)
        self.descricao = QLabel()
        self.descricao.setObjectName("rotulo_da_propriedade")
        self.descricao.setWordWrap(True)
        self.dpi = QSpinBox()
        self.dpi.setObjectName("dpi_da_exportacao")
        self.dpi.setAccessibleName(self.tr("Resolução da imagem"))
        self.dpi.setRange(150, int(ex.DPI_MAXIMO))
        self.dpi.setSingleStep(50)
        self.dpi.setSuffix(" dpi")
        self.dpi.setKeyboardTracking(False)
        self.dpi.valueChanged.connect(self._dpi_mudou)
        self.texto_editavel = QCheckBox(self.tr("Texto editável"))
        self.texto_editavel.setObjectName("texto_editavel")
        self.texto_editavel.setChecked(True)
        self.texto_editavel.setToolTip(self.tr("O texto como texto (editável no Inkscape); desmarcado, como curvas"))
        self.rasterizar = QCheckBox(self.tr("Rasterizar as curvas densas"))
        self.rasterizar.setObjectName("rasterizar_curvas")
        self.rasterizar.setToolTip(
            self.tr(
                "As curvas como imagem no dpi escolhido; os eixos e o texto continuam "
                "vetoriais (o arquivo de uma captura longa fica leve)"
            )
        )
        self.todos = QCheckBox(self.tr("Todos os pontos"))
        self.todos.setObjectName("todos_os_pontos")
        self.todos.setToolTip(self.tr("Sem a redução pelo M4: cada amostra da janela vira um ponto"))
        self.sangria = QCheckBox(self.tr("Com a sangria"))
        self.sangria.setObjectName("com_a_sangria")
        self.sangria.setToolTip(
            self.tr("O arquivo sai maior que a página, com o fundo passando da borda, para a gráfica cortar")
        )
        for caixa in (self.texto_editavel, self.rasterizar, self.todos, self.sangria):
            caixa.toggled.connect(self._atualizar)
        self.perfil = QComboBox()
        self.perfil.setObjectName("perfil_da_exportacao")
        self.perfil.setAccessibleName(self.tr("Perfil da exportação"))
        self.perfil.addItem(self.tr("O formato de cima"), "")
        self.perfil.addItem(self.tr("O do modelo da página"), "modelo")
        for perfil in perfis.PERFIS.values():
            self.perfil.addItem(self.tr(perfil.nome), perfil.id)
            self.perfil.setItemData(self.perfil.count() - 1, self.tr(perfil.descricao), 3)  # a dica (ToolTipRole)
        self.perfil.setToolTip(
            self.tr(
                "O que o destino pede: o IEEE, a Elsevier, o relatório FAPESP, o slide, ou o "
                "perfil do modelo da página de cada figura"
            )
        )
        self.perfil.currentIndexChanged.connect(self._atualizar)
        self.saidas_do_perfil = QLabel()
        self.saidas_do_perfil.setObjectName("rotulo_da_propriedade")
        self.saidas_do_perfil.setWordWrap(True)
        self.junto: dict[str, QCheckBox] = {}
        linha_do_junto = QHBoxLayout()
        linha_do_junto.setContentsMargins(0, 0, 0, 0)
        self.rotulo_do_junto = QLabel(self.tr("Junto:"))
        self.rotulo_do_junto.setObjectName("rotulo_da_propriedade")
        linha_do_junto.addWidget(self.rotulo_do_junto)
        for formato in JUNTO:
            caixa = QCheckBox(ex.FORMATOS[formato].nome)
            caixa.setObjectName(f"junto_{formato}")
            caixa.setToolTip(
                self.tr("Sai também em {} (no dpi dele), na mesma pasta").format(ex.FORMATOS[formato].nome)
            )
            caixa.toggled.connect(self._atualizar)
            linha_do_junto.addWidget(caixa)
            self.junto[formato] = caixa
        linha_do_junto.addStretch(1)
        self.nome = QLineEdit()
        self.nome.setObjectName("modelo_do_nome")
        self.nome.setAccessibleName(self.tr("Nome dos arquivos"))
        self.nome.setPlaceholderText(perfis.MODELO_PADRAO)
        self.nome.setToolTip(
            self.tr("O nome dos arquivos que saem juntos (e de todas as figuras): ")
            + ", ".join(f"{{{c}}} ({self.tr(d)})" for c, d in perfis.CAMPOS_DO_NOME.items())
        )
        self.nome.textChanged.connect(self._atualizar)
        self.aviso = QLabel()
        self.aviso.setObjectName("aviso_da_exportacao")
        self.aviso.setWordWrap(True)
        self.exportar = Botao(self.tr("Exportar figura…"), "primario", "baixar")
        self.exportar.setObjectName("exportar_figura")
        self.exportar.clicked.connect(self._pedir_a_exportacao)
        self.exportar_todas = Botao(self.tr("Exportar todas as figuras…"), "secundario", "pasta")
        self.exportar_todas.setObjectName("exportar_todas_as_figuras")
        self.exportar_todas.setToolTip(
            self.tr("As figuras do projeto numa pasta, pelas escolhas daqui (o perfil, os formatos juntos e o nome)")
        )
        self.exportar_todas.clicked.connect(self.exportarTodasPedido)
        self.copiar = Botao("", "secundario", "copiar")
        self.copiar.setObjectName("copiar_figura")
        self.copiar.setToolTip(self.tr("Copiar a figura (PNG, SVG e PDF) para a área de transferência"))
        self.copiar.clicked.connect(self.copiarPedido)
        self.empacotar = Botao(self.tr("Pacote reproduzível…"), "secundario", "pacote")
        self.empacotar.setObjectName("empacotar_figura")
        self.empacotar.setToolTip(
            self.tr("Um .zip com a figura, os dados dela, um script em Python que a refaz e a proveniência")
        )
        self.empacotar.clicked.connect(lambda: (o := self.opcoes()) is not None and self.empacotarPedido.emit(o))
        self.manter = QCheckBox(self.tr("Manter exportada"))
        self.manter.setObjectName("manter_exportada")
        self.manter.setToolTip(
            self.tr(
                "A figura ligada a um arquivo (o PDF que o LaTeX do artigo inclui): ele é "
                "gravado de novo, sozinho, a cada mudança da figura ou da vista ligada a ela"
            )
        )
        self.manter.clicked.connect(self.manterPedido)
        self.arquivo_mantido = QLabel()
        self.arquivo_mantido.setObjectName("rotulo_da_propriedade")
        self.arquivo_mantido.setWordWrap(True)
        self.arquivo_mantido.hide()

        grade = QGridLayout(self)
        grade.setContentsMargins(0, 8, 0, 10)
        grade.setHorizontalSpacing(10)
        grade.setVerticalSpacing(6)
        grade.addWidget(titulo, 0, 0, 1, 2)
        grade.addWidget(self.formato, 1, 0, 1, 2)
        grade.addWidget(self.descricao, 2, 0, 1, 2)
        rotulo = QLabel(self.tr("Resolução"))
        rotulo.setObjectName("rotulo_da_propriedade")
        grade.addWidget(rotulo, 3, 0)
        grade.addWidget(self.dpi, 3, 1)
        grade.addWidget(self.texto_editavel, 4, 0, 1, 2)
        grade.addWidget(self.rasterizar, 5, 0, 1, 2)
        ultimas = QVBoxLayout()
        ultimas.addWidget(self.todos)
        ultimas.addWidget(self.sangria)
        grade.addLayout(ultimas, 6, 0, 1, 2)
        rotulo_do_perfil = QLabel(self.tr("Perfil"))
        rotulo_do_perfil.setObjectName("rotulo_da_propriedade")
        grade.addWidget(rotulo_do_perfil, 7, 0)
        grade.addWidget(self.perfil, 7, 1)
        grade.addWidget(self.saidas_do_perfil, 8, 0, 1, 2)
        grade.addLayout(linha_do_junto, 9, 0, 1, 2)
        rotulo_do_nome = QLabel(self.tr("Nome"))
        rotulo_do_nome.setObjectName("rotulo_da_propriedade")
        grade.addWidget(rotulo_do_nome, 10, 0)
        grade.addWidget(self.nome, 10, 1)
        grade.addWidget(self.aviso, 11, 0, 1, 2)
        botoes = QHBoxLayout()
        botoes.addWidget(self.exportar, 1)
        botoes.addWidget(self.copiar)
        grade.addLayout(botoes, 12, 0, 1, 2)
        grade.addWidget(self.exportar_todas, 13, 0, 1, 2)
        grade.addWidget(self.empacotar, 14, 0, 1, 2)
        grade.addWidget(self.manter, 15, 0, 1, 2)
        grade.addWidget(self.arquivo_mantido, 16, 0, 1, 2)
        grade.setColumnStretch(1, 1)
        self._sem_latex = ex.sistema_do_latex() is None
        if self._sem_latex:
            self.formato.habilitar(
                FORMATOS.index("pgf"),
                False,
                self.tr("O PGF precisa de um LaTeX instalado (xelatex, lualatex ou pdflatex)"),
            )
        self._formato_mudou(0)

    # ------------------------------------------------------------------ o estado

    @property
    def id_do_formato(self) -> str:
        return FORMATOS[self.formato.escolhida]

    def mostrar(self, figura: Figura | None) -> None:
        self.figura = figura
        mantida = figura.mantida if figura is not None else None
        self.manter.setChecked(mantida is not None)
        self.arquivo_mantido.setVisible(mantida is not None)
        if mantida is not None:
            caminho = Path(mantida.caminho)
            self.arquivo_mantido.setText(
                self.tr("Em {} ({}, {} dpi)").format(
                    caminho.name,
                    ex.FORMATOS[mantida.formato].nome if mantida.formato in ex.FORMATOS else mantida.formato,
                    f"{mantida.dpi:g}",
                )
            )
            self.arquivo_mantido.setToolTip(str(caminho))
        self._atualizar()

    def definir_ocupada(self, ocupada: bool, texto: str = "") -> None:
        """Uma exportação em curso: os botões esperam, e o aviso diz o andamento."""
        self._ocupada = ocupada
        self._atualizar()
        if texto:
            self._avisar(texto, "info")

    def _com_a_sangria(self) -> bool:
        return self.sangria.isChecked() and self.figura is not None and self.figura.sangria_mm > 0

    def opcoes(self, conferir: bool = True) -> OpcoesDeExportacao | None:
        """O pedido como está (``None``: um que não vale, com a razão no aviso)."""
        try:
            opcoes = OpcoesDeExportacao(
                self.id_do_formato,
                float(self.dpi.value()),
                texto_editavel=self.texto_editavel.isChecked(),
                rasterizar_curvas=self.rasterizar.isChecked(),
                todos_os_pontos=self.todos.isChecked(),
                sangria=self._com_a_sangria(),
            )
            if self.figura is not None and conferir:
                ex.conferir(self.figura, opcoes)
        except OpcoesInvalidas as erro:
            self._avisar(str(erro).capitalize(), "erro")
            return None
        return opcoes

    # ------------------------------------------------------------------ os perfis e os formatos juntos

    @property
    def id_do_perfil(self) -> str:
        return self.perfil.currentData() or ""

    def modelo_do_nome(self) -> str:
        return self.nome.text().strip() or perfis.MODELO_PADRAO

    def saidas_para(self, figura: Figura) -> list[OpcoesDeExportacao] | None:
        """Os arquivos que a ``figura`` dá pelas escolhas daqui (``None``: o pedido de cima não vale)."""
        base = self.opcoes(conferir=False)
        if base is None:
            return None
        if self.id_do_perfil:
            perfil = (
                perfis.perfil_do_modelo(figura.modelo)
                if self.id_do_perfil == "modelo"
                else perfis.PERFIS[self.id_do_perfil]
            )
            return perfis.opcoes_do_perfil(perfil, base)
        saidas = [base]
        for formato, caixa in self.junto.items():
            if caixa.isChecked() and formato != base.formato:
                saidas.append(
                    OpcoesDeExportacao(
                        formato,
                        self._dpi_por_formato[formato],
                        texto_editavel=base.texto_editavel,
                        rasterizar_curvas=base.rasterizar_curvas,
                        todos_os_pontos=base.todos_os_pontos,
                        sangria=base.sangria,
                    )
                )
        return saidas

    def _pedir_a_exportacao(self) -> None:
        if self.figura is None:
            return
        saidas = self.saidas_para(self.figura)
        if not saidas:
            return
        if len(saidas) == 1 and self.modelo_do_nome() == perfis.MODELO_PADRAO and not self.id_do_perfil:
            self.exportarPedido.emit(saidas[0])
        else:
            self.exportarVariasPedido.emit(saidas)

    def _descrever_as_saidas(self) -> None:
        if not self.id_do_perfil or self.figura is None:
            self.saidas_do_perfil.hide()
            return
        perfil = (
            perfis.perfil_do_modelo(self.figura.modelo)
            if self.id_do_perfil == "modelo"
            else perfis.PERFIS[self.id_do_perfil]
        )
        saidas = " + ".join(f"{ex.FORMATOS[f].nome} {d:g} dpi" for f, d in perfil.saidas)
        prefixo = self.tr("{}: ").format(self.tr(perfil.nome)) if self.id_do_perfil == "modelo" else ""
        self.saidas_do_perfil.setText(f"{prefixo}{saidas} · {self.tr(perfil.descricao)}")
        self.saidas_do_perfil.show()

    def _formato_mudou(self, _indice: int) -> None:
        f = ex.FORMATOS[self.id_do_formato]
        self.descricao.setText(self.tr(f.descricao))
        self.dpi.blockSignals(True)
        self.dpi.setMinimum(int(f.dpi_minimo))
        self.dpi.setValue(int(self._dpi_por_formato[f.id]))
        self.dpi.blockSignals(False)
        self.dpi.setToolTip(
            self.tr("O dpi da imagem")
            if not f.vetorial
            else self.tr(
                "A resolução do dispositivo final: as curvas são reduzidas nela (2 colunas por pixel), e as rasterizadas "
                "saem nela"
            )
        )
        self._atualizar()

    def _dpi_mudou(self, valor: int) -> None:
        self._dpi_por_formato[self.id_do_formato] = float(valor)
        self._atualizar()

    def _atualizar(self, *_a) -> None:
        self.opcoesMudaram.emit()
        f = ex.FORMATOS[self.id_do_formato]
        self.texto_editavel.setVisible(f.id == "svg")
        self.rasterizar.setVisible(f.vetorial and f.id != "pgfplots")
        self.sangria.setVisible(self.figura is not None and self.figura.sangria_mm > 0)
        pode = self.figura is not None and not self._ocupada
        for botao in (self.exportar, self.copiar, self.empacotar, self.manter, self.exportar_todas):
            botao.setEnabled(pode)
        sem_perfil = not self.id_do_perfil
        self.rotulo_do_junto.setVisible(sem_perfil)
        for formato, caixa in self.junto.items():
            caixa.setVisible(sem_perfil and formato != f.id)
        self._descrever_as_saidas()
        if self._ocupada:
            return
        self._avisar("", "info")
        if self.figura is None:
            return
        try:
            perfis.conferir_o_modelo(self.modelo_do_nome())
        except OpcoesInvalidas as erro:
            self._avisar(str(erro).capitalize(), "erro")
            self.exportar.setEnabled(False)
            self.exportar_todas.setEnabled(False)
            return
        if self.opcoes() is None:
            self.exportar.setEnabled(False)
            self.empacotar.setEnabled(False)
            return
        if self.todos.isChecked() and self.contar_pontos is not None:
            n = self.contar_pontos()
            texto = self.tr("{} pontos na figura").format(formatar_si(n, "", 3))
            if n > ex.LIMITE_DE_PONTOS:
                self._avisar(
                    texto + self.tr(": o arquivo fica grande e lento de abrir (rasterizar as curvas resolve)"), "aviso"
                )
            else:
                self._avisar(texto, "info")

    def _avisar(self, texto: str, nivel: str) -> None:
        self.aviso.setText(texto)
        self.aviso.setProperty("nivel", nivel)
        self.aviso.setVisible(bool(texto))
        self.aviso.style().unpolish(self.aviso)
        self.aviso.style().polish(self.aviso)


__all__ = ["SecaoDeExportacao"]
