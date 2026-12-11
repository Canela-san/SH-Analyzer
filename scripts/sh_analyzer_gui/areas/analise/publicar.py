"""O diálogo "Preparar para publicar…" (CIE-11): os metadados que um repositório pede, e a pasta de ``dados/publicar.py`` numa
tarefa que se cancela. Os autores, a licença e o financiamento ficam lembrados para a próxima vez, só neste computador.
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from supraharmonicos.api import ErroSHAN

from ... import preferencias
from ...componentes.basicos import Botao
from ...componentes.numeros import formatar_bytes
from ...dados import publicar as pub
from ...dados.notas import nome_de_arquivo
from ...dados.projeto import ProjetoSalvo
from ...idioma import N_, idioma_atual
from ...tema.movimento import AparecerEsmaecendo

CHAVE_DOS_METADADOS = "publicar/metadados"
COLUNAS_DO_AUTOR = (N_("Nome"), N_("Sobrenome"), "ORCID", N_("Afiliação"))
IDIOMAS = (("pt", "Português"), ("en", "English"))


class DialogoDePublicar(AparecerEsmaecendo, QDialog):
    """``pronta(PastaPronta)`` sai quando a pasta está feita. ``descrever(pasta)`` dá o projeto como vai para o arquivo."""

    pronta = Signal(object)

    def __init__(self, capturas, descrever, tarefas, dialogos, abrir_url, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dialogo_de_publicar")
        self.setWindowTitle(self.tr("Preparar para publicar"))
        self.resize(760, 640)
        self.capturas = pub.nomes_dos_arquivos(capturas)
        self.descrever, self.tarefas, self.dialogos, self.abrir_url = descrever, tarefas, dialogos, abrir_url
        self._tarefa = None
        self.feita: pub.PastaPronta | None = None
        total = sum(c.captura.amostras.nbytes for c in self.capturas)
        explicacao = QLabel(
            self.tr(
                "Uma pasta pronta para um repositório de dados (o Zenodo é gratuito): as capturas do projeto em HDF5 "
                "({} no total, até {}), o projeto, a proveniência, a citação e os metadados. Nada é enviado: você confere a pasta e a envia."
            ).format(len(self.capturas), formatar_bytes(total))
        )
        explicacao.setWordWrap(True)
        explicacao.setObjectName("subtitulo_inspetor")
        self.titulo = self._campo("publicar_titulo", self.tr("O que são os dados, onde e quando"))
        self.descricao = QPlainTextEdit()
        self.descricao.setObjectName("publicar_descricao")
        self.descricao.setPlaceholderText(self.tr("Como foram medidos, com o quê, e para que servem"))
        self.descricao.setTabChangesFocus(True)
        self.descricao.setMaximumHeight(110)
        self.autores = QTableWidget(0, len(COLUNAS_DO_AUTOR))
        self.autores.setObjectName("publicar_autores")
        self.autores.setAccessibleName(self.tr("Autores"))
        self.autores.setHorizontalHeaderLabels([self.tr(c) for c in COLUNAS_DO_AUTOR])
        self.autores.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.autores.verticalHeader().hide()
        self.autores.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.autores.setMinimumHeight(110)
        mais = Botao(self.tr("Autor"), "fantasma", "mais")
        mais.clicked.connect(lambda: self.por_autor(pub.Autor("", "")))
        menos = Botao(self.tr("Tirar"), "fantasma")
        menos.clicked.connect(self._tirar_autor)
        botoes_dos_autores = QHBoxLayout()
        botoes_dos_autores.addWidget(mais)
        botoes_dos_autores.addWidget(menos)
        botoes_dos_autores.addStretch(1)
        self.palavras = self._campo("publicar_palavras", self.tr("separadas por vírgulas"))
        self.licenca = QComboBox()
        self.licenca.setObjectName("publicar_licenca")
        for id_, (nome, _url) in pub.LICENCAS.items():
            self.licenca.addItem(f"{id_} · {nome}", id_)
        self.licenca.setToolTip(self.tr("O que os outros podem fazer com os dados. A CC BY pede só a citação"))
        self.financiador = self._campo("publicar_financiador", self.tr("a agência (opcional)"))
        self.financiador.setAccessibleName(self.tr("Agência de financiamento"))
        self.processo = self._campo("publicar_processo", self.tr("o número do processo"))
        self.processo.setAccessibleName(self.tr("Número do processo"))
        financiamento = QHBoxLayout()
        financiamento.addWidget(self.financiador)
        financiamento.addWidget(self.processo)
        self.doi = self._campo("publicar_doi", self.tr("o reservado no repositório, se já houver (10.5281/zenodo…)"))
        self.idioma = QComboBox()
        self.idioma.setObjectName("publicar_idioma")
        for codigo, nome in IDIOMAS:
            self.idioma.addItem(nome, codigo)
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(idioma_atual())))
        formulario = QFormLayout()
        formulario.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        for texto, campo in (
            (self.tr("Título"), self.titulo),
            (self.tr("Descrição"), self.descricao),
            (self.tr("Autores"), self.autores),
            ("", botoes_dos_autores),
            (self.tr("Palavras-chave"), self.palavras),
            (self.tr("Licença"), self.licenca),
            (self.tr("Financiamento"), financiamento),
            ("DOI", self.doi),
            (self.tr("Idioma"), self.idioma),
        ):
            formulario.addRow(texto, campo)
        self.estado = QLabel()
        self.estado.setObjectName("publicar_estado")
        self.estado.setWordWrap(True)
        self.andamento = QProgressBar()
        self.andamento.setRange(0, 1000)
        self.andamento.setMaximumWidth(200)
        self.andamento.hide()
        self.abrir_a_pasta = Botao(self.tr("Abrir a pasta"), "secundario", "pasta")
        self.abrir_a_pasta.clicked.connect(self._abrir_a_pasta)
        self.abrir_a_pasta.hide()
        self.preparar_botao = Botao(self.tr("Preparar a pasta…"), "primario", "baixar")
        self.preparar_botao.setObjectName("publicar_preparar")
        self.preparar_botao.clicked.connect(lambda: self.preparar())
        fechar = Botao(self.tr("Fechar"), "secundario")
        fechar.clicked.connect(self.close)
        rodape = QHBoxLayout()
        rodape.addWidget(self.estado, 1)
        for w in (self.andamento, self.abrir_a_pasta, self.preparar_botao, fechar):
            rodape.addWidget(w)
        coluna = QVBoxLayout(self)
        coluna.addWidget(explicacao)
        coluna.addLayout(formulario, 1)
        coluna.addLayout(rodape)
        self._lembrar_do_anterior()

    def _campo(self, nome: str, dica: str) -> QLineEdit:
        campo = QLineEdit()
        campo.setObjectName(nome)
        campo.setPlaceholderText(dica)
        return campo

    # ------------------------------------------------------------------ os metadados

    def por_autor(self, autor: pub.Autor) -> None:
        linha = self.autores.rowCount()
        with QSignalBlocker(self.autores):
            self.autores.insertRow(linha)
            for c, texto in enumerate((autor.nome, autor.sobrenome, autor.orcid, autor.afiliacao)):
                self.autores.setItem(linha, c, QTableWidgetItem(texto))
        self.autores.setCurrentCell(linha, 0)

    def _tirar_autor(self) -> None:
        for linha in sorted({i.row() for i in self.autores.selectedIndexes()}, reverse=True):
            self.autores.removeRow(linha)

    def _texto(self, linha: int, coluna: int) -> str:
        item = self.autores.item(linha, coluna)
        return item.text().strip() if item is not None else ""

    def metadados(self) -> pub.MetadadosDaPublicacao:
        """Os do formulário (as linhas de autor vazias ficam de fora); ``validar`` diz o que falta."""
        linhas = ([self._texto(i, c) for c in range(len(COLUNAS_DO_AUTOR))] for i in range(self.autores.rowCount()))
        return pub.MetadadosDaPublicacao(
            titulo=self.titulo.text().strip(),
            descricao=self.descricao.toPlainText().strip(),
            autores=tuple(pub.Autor(*textos) for textos in linhas if any(textos)),
            licenca=self.licenca.currentData(),
            palavras=tuple(p.strip() for p in self.palavras.text().split(",") if p.strip()),
            idioma=self.idioma.currentData(),
            financiador=self.financiador.text().strip(),
            processo=self.processo.text().strip(),
            doi=self.doi.text().strip().removeprefix("https://doi.org/"),
        )

    def _lembrar_do_anterior(self) -> None:
        try:
            d = json.loads(preferencias.ler_texto(CHAVE_DOS_METADADOS, "{}"))
            autores = [pub.Autor(*(str(t) for t in a)) for a in d.get("autores", [])]
            palavras, financiador, processo = (str(d.get(k, "")) for k in ("palavras", "financiador", "processo"))
            licenca = self.licenca.findData(d.get("licenca", "CC-BY-4.0"))
        except (ValueError, TypeError, AttributeError):  # as preferências editadas à mão
            autores, palavras, financiador, processo, licenca = [], "", "", "", 0
        for autor in autores or [pub.Autor("", "")]:
            self.por_autor(autor)
        self.palavras.setText(palavras)
        self.financiador.setText(financiador)
        self.processo.setText(processo)
        self.licenca.setCurrentIndex(max(0, licenca))

    def _guardar(self, m: pub.MetadadosDaPublicacao) -> None:
        dados = {
            "autores": [[a.nome, a.sobrenome, a.orcid, a.afiliacao] for a in m.autores],
            "palavras": ", ".join(m.palavras),
            "financiador": m.financiador,
            "processo": m.processo,
            "licenca": m.licenca,
        }
        preferencias.gravar(CHAVE_DOS_METADADOS, json.dumps(dados, ensure_ascii=False))

    # ------------------------------------------------------------------ a pasta

    def preparar(self, destino: Path | None = None):
        """Confere os metadados, pergunta onde (sem ``destino``) e monta a pasta; devolve a tarefa. Com uma em curso, a
        cancela."""
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
            return None
        m = self.metadados()
        try:
            m.validar()
        except ErroSHAN as e:
            self.estado.setText(str(e))
            return None
        if destino is None:
            onde = self.dialogos.escolher_pasta(
                self.tr("Onde criar a pasta da publicação"), str(preferencias.pasta("dados"))
            )
            if onde is None:
                return None
            destino = Path(onde) / f"publicar-{nome_de_arquivo(m.titulo)}"
        destino = Path(destino)
        self._guardar(m)
        projeto: ProjetoSalvo = self.descrever(destino)  # na thread da interface: lê a tela
        capturas, versao = self.capturas, projeto.versao_do_aplicativo

        def trabalho(progresso, cancelado):
            return pub.preparar(
                destino, m, capturas, projeto, aplicativo=versao, progresso=progresso, cancelado=cancelado
            )

        self.estado.setText(self.tr("Montando {}…").format(destino.name))
        self.preparar_botao.setText(self.tr("Cancelar"))
        self.abrir_a_pasta.hide()
        self.andamento.setValue(0)
        self.andamento.show()
        self._tarefa = self.tarefas.iniciar(
            self.tr("Preparar {} para publicar").format(destino.name),
            trabalho,
            "publicar",
            pesada=True,
            ao_terminar=self._terminou,
            ao_progredir=lambda _t, f: self.andamento.setValue(int(1000 * f)),
        )
        return self._tarefa

    def _terminou(self, tarefa) -> None:
        self._tarefa = None
        self.preparar_botao.setText(self.tr("Preparar a pasta…"))
        self.andamento.hide()
        if tarefa.estado == "falhou":
            self.estado.setText(self.tr("A pasta não foi montada: {}").format(tarefa.erro))
            return
        if tarefa.estado != "concluida":
            self.estado.setText(self.tr("Cancelado."))
            return
        self.feita = feita = tarefa.resultado
        texto = self.tr("Pronta: {} ({}). Confira o README.md e envie a pasta ao repositório.").format(
            feita.pasta.name, formatar_bytes(feita.bytes)
        )
        if feita.nao_conferem:
            texto = (
                self.tr("Atenção: as amostras de {} não conferem com o CRC da placa. ").format(
                    ", ".join(feita.nao_conferem)
                )
                + texto
            )
        self.estado.setText(texto)
        self.abrir_a_pasta.show()
        self.pronta.emit(feita)

    def _abrir_a_pasta(self) -> None:
        if self.feita is not None:
            self.abrir_url(QUrl.fromLocalFile(str(self.feita.pasta)))

    def closeEvent(self, evento) -> None:
        if self._tarefa is not None and self._tarefa.ativa:
            self._tarefa.cancelar()
        super().closeEvent(evento)
