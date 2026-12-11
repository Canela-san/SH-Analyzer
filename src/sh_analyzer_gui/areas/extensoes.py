"""A página "Extensões" das configurações (EST-07): ligar e desligar, a pasta, a lista do que carregou e o exemplo."""

from __future__ import annotations

from typing import TYPE_CHECKING

import supraharmonicos.api as api
from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget
from shiboken6 import isValid

from .. import preferencias
from ..componentes.basicos import Botao, Interruptor
from ..componentes.toast import Toast, abrir_a_pasta
from ..servicos.extensoes import servico

if TYPE_CHECKING:
    from .configuracoes import DialogoDeConfiguracoes


class PaginaDasExtensoes(QObject):
    """Os controles da página; a janela (``partes_da_janela/extensoes.py``) liga, desliga e carrega."""

    def __init__(self, dialogo: DialogoDeConfiguracoes):
        super().__init__(dialogo)
        self.janela = dialogo.janela
        self.ligadas = Interruptor()
        self.ligadas.setObjectName("extensoes_ligadas")
        self.ligadas.setChecked(preferencias.extensoes_ligadas())
        self.ligadas.toggled.connect(self._ligar)
        self.pasta = QLineEdit(str(preferencias.pasta_das_extensoes()))
        self.pasta.setObjectName("pasta_das_extensoes")
        self.pasta.setReadOnly(True)
        self.abrir = Botao(self.tr("Abrir a pasta"), "secundario", "pasta")
        self.abrir.setObjectName("abrir_pasta_das_extensoes")
        self.abrir.clicked.connect(self._abrir_a_pasta)
        self.recarregar = Botao(self.tr("Recarregar"), "secundario", "girar")
        self.recarregar.setObjectName("recarregar_extensoes")
        self.recarregar.setToolTip(self.tr("Lê de novo os arquivos da pasta, depois de mudar um deles"))
        self.recarregar.clicked.connect(lambda: self.janela.carregar_extensoes())
        self.exemplo = Botao(self.tr("Criar o exemplo"), "secundario", "mais")
        self.exemplo.setObjectName("criar_extensao_de_exemplo")
        self.exemplo.clicked.connect(self._criar_o_exemplo)
        self.lista = QWidget()
        self.lista.setObjectName("lista_de_extensoes")
        self._linhas = QVBoxLayout(self.lista)
        self._linhas.setContentsMargins(0, 0, 0, 0)
        self._linhas.setSpacing(6)
        servico().mudou.connect(self.mostrar)
        self.mostrar()

    def linha_da_pasta(self) -> QWidget:
        linha = QWidget()
        caixa = QHBoxLayout(linha)
        caixa.setContentsMargins(0, 0, 0, 0)
        caixa.setSpacing(8)
        caixa.addWidget(self.pasta, 1)
        caixa.addWidget(self.abrir)
        return linha

    def _ligar(self, ligar: bool) -> None:
        ficou = self.janela.ligar_extensoes(ligar)
        if ficou != ligar:  # cancelou a pergunta
            self.ligadas.blockSignals(True)
            self.ligadas.setChecked(ficou)
            self.ligadas.blockSignals(False)
        self.mostrar()

    def _abrir_a_pasta(self) -> None:
        pasta = preferencias.pasta_das_extensoes()
        pasta.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(pasta)))

    def _criar_o_exemplo(self) -> None:
        caminho = servico().criar_o_exemplo()
        Toast.mostrar(
            self.janela, self.tr("Exemplo gravado: {}").format(caminho.name), "sucesso", acao=abrir_a_pasta(caminho)
        )
        if preferencias.extensoes_ligadas():
            self.janela.carregar_extensoes()

    def mostrar(self) -> None:
        """A lista do que carregou: o arquivo, as análises dele, ou o erro."""
        if not isValid(self) or not isValid(self.lista):
            return
        ligadas = preferencias.extensoes_ligadas()
        self.recarregar.setEnabled(ligadas)
        while (item := self._linhas.takeAt(0)) is not None:
            if (w := item.widget()) is not None:
                w.deleteLater()
        carregadas = servico().carregadas
        for e in carregadas:
            nomes = ", ".join(api.ANALISES[a].nome for a in e.analises if a in api.ANALISES)
            self._linha(f"{e.nome}: {e.erro or nomes}", e.origem)
        if not carregadas:
            self._linha(
                self.tr("Nenhuma na pasta nem nos pacotes instalados.")
                if ligadas
                else self.tr("Desligadas: nada é carregado."),
            )

    def _linha(self, texto: str, dica: str = "") -> None:
        rotulo = QLabel(texto)
        rotulo.setWordWrap(True)
        rotulo.setToolTip(dica)
        self._linhas.addWidget(rotulo)

    def montar(self, formulario) -> None:
        """As linhas da página no ``formulario`` das configurações."""
        formulario.linha(
            self.tr("Carregar as extensões"),
            self.ligadas,
            self.tr(
                "Análises escritas por você ou por outras pessoas, em Python. Elas aparecem no menu Análises, e rodam com as "
                "suas permissões: ligue só com as que você confia."
            ),
        )
        formulario.linha(
            self.tr("Pasta"),
            self.linha_da_pasta(),
            self.tr("Cada arquivo .py desta pasta é uma extensão. Os pacotes instalados no mesmo Python também valem."),
            embaixo=True,
        )
        formulario.linha(
            self.tr("Um exemplo para começar"),
            self.exemplo,
            self.tr("Grava na pasta uma extensão pequena e comentada, que calcula o fator de crista de cada janela."),
        )
        formulario.linha(self.tr("Reler os arquivos"), self.recarregar, self.tr("Depois de mudar um arquivo da pasta."))
        formulario.grupo(self.tr("Carregadas"))
        formulario.linha(self.tr("O que carregou"), self.lista, "", embaixo=True)
