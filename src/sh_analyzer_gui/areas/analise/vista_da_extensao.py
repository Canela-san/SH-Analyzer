"""A vista de uma análise de terceiros (EST-07): o gráfico da tabela que ela devolve (a primeira coluna é o x), as medidas, e
um campo para cada parâmetro. Com as extensões desligadas, a vista continua no projeto e diz o que falta."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QSplitter, QVBoxLayout, QWidget

from ...componentes.basicos import CampoComUnidade
from ...componentes.numeros import decimal
from ...dados.extensoes import entrada_do_trecho
from ...servicos.extensoes import servico
from ...tema.aplicar import aparencia
from ...tema.tokens import cor_do_traco
from .medidas import numero_para_planilha
from .vistas_de_analise import _ComSegundoTraco, _preencher, _tabela
from .vistas_de_mapa import VistaLigada

MAXIMO_DE_CURVAS = 12


class VistaDeExtensao(_ComSegundoTraco):
    nome_da_conta = "Extensão"
    unidade_x = ""

    @property
    def analise(self) -> api.AnaliseRegistrada | None:
        return api.ANALISES.get(self.vista.tipo)

    def _montar_conteudo(self, coluna: QVBoxLayout) -> None:
        self.setObjectName("vista_da_extensao")
        self.barra.adicionar_escolha(self._novo_seletor_y(self.tr("O segundo traço da análise")))
        self.grafico = self._novo_grafico()
        self.grafico.setObjectName("grafico_da_extensao")
        self.grafico.showGrid(x=False, y=True, alpha=0.15)
        self.legenda = self.grafico.addLegend(offset=(-10, 10))
        self.curvas: list[pg.PlotDataItem] = []
        self.tabela = _tabela("medidas_da_extensao", 3)
        self.tabela.setHorizontalHeaderLabels([self.tr("Medida"), self.tr("Valor"), self.tr("Unidade")])
        self.campos: dict[str, QWidget] = {}
        self.formulario = QFormLayout()
        self.formulario.setContentsMargins(10, 8, 10, 8)
        lado = QWidget()
        coluna_do_lado = QVBoxLayout(lado)
        coluna_do_lado.setContentsMargins(0, 0, 0, 0)
        coluna_do_lado.addLayout(self.formulario)
        coluna_do_lado.addWidget(self.tabela, 1)
        divisor = QSplitter(Qt.Orientation.Horizontal)
        divisor.addWidget(self.grafico)
        divisor.addWidget(lado)
        divisor.setSizes([640, 320])
        coluna.addWidget(divisor, 1)
        self._montar_os_campos()
        servico().mudou.connect(self._extensoes_mudaram)

    # ------------------------------------------------------------------ os parâmetros

    def _montar_os_campos(self) -> None:
        while self.formulario.rowCount():
            self.formulario.removeRow(0)
        self.campos = {}
        analise = self.analise
        self.seletor_y.setVisible(analise is not None and analise.sinais == 2)
        for nome, padrao in analise.parametros.items() if analise is not None else ():
            campo = self._campo(nome, padrao)
            if campo is not None:
                campo.setObjectName(f"parametro_{nome}")
                campo.setAccessibleName(nome)
                self.campos[nome] = campo
                self.formulario.addRow(QLabel(nome.replace("_", " ")), campo)

    def _campo(self, nome: str, padrao: Any) -> QWidget | None:
        """O campo de um parâmetro, pelo tipo do padrão dele (None: um tipo que não dá para editar aqui)."""
        mudar = partial(self._mudar_o_parametro, nome)
        if isinstance(padrao, bool):
            caixa = QCheckBox()
            caixa.toggled.connect(lambda v: mudar(bool(v)))
            return caixa
        if isinstance(padrao, int):
            numero = QSpinBox()
            numero.setRange(-(2**31) + 1, 2**31 - 1)
            numero.setKeyboardTracking(False)
            numero.valueChanged.connect(lambda v: mudar(int(v)))
            return numero
        if isinstance(padrao, float):
            valor = CampoComUnidade("", padrao, digitos=6)
            valor.valorMudou.connect(lambda v: mudar(float(v)))
            return valor
        if isinstance(padrao, str):
            texto = QLineEdit()
            texto.editingFinished.connect(lambda: mudar(texto.text()))
            return texto
        return None

    def _parametros(self) -> dict[str, Any]:
        """Os valores de agora; um parâmetro que a extensão não tem mais fica de fora."""
        analise = self.analise
        if analise is None:
            return {}
        escolhidos = dict(self.opcoes.parametros)
        return {nome: escolhidos.get(nome, padrao) for nome, padrao in analise.parametros.items()}

    def _mudar_o_parametro(self, nome: str, valor: Any) -> None:
        if self._parametros().get(nome) != valor:
            self._mudar(parametros=self.opcoes.com_o_parametro(nome, valor).parametros)

    def _mostrar_opcoes_proprias(self) -> None:
        valores = self._parametros()
        for nome, campo in self.campos.items():
            valor = valores[nome]
            campo.blockSignals(True)
            if isinstance(campo, QCheckBox):
                campo.setChecked(bool(valor))
            elif isinstance(campo, QSpinBox):
                campo.setValue(int(valor))
            elif isinstance(campo, CampoComUnidade):
                campo.definir_valor(float(valor))
            elif isinstance(campo, QLineEdit):
                campo.setText(str(valor))
            campo.blockSignals(False)

    def _extensoes_mudaram(self) -> None:
        self._montar_os_campos()
        self._mostrar_opcoes_proprias()
        self._chave_calculada = None  # o arquivo pode ter mudado
        self._pedir()

    def soltar(self) -> None:
        servico().mudou.disconnect(self._extensoes_mudaram)
        super().soltar()

    # ------------------------------------------------------------------ a conta

    def _extras(self, tempo, tracos, traco, inicio, fim):
        analise, versao = self.analise, servico().versao
        if analise is None or analise.sinais == 1:
            self._extra_y = None
            return (versao,), None
        chave, extra = super()._extras(tempo, tracos, traco, inicio, fim)
        return (versao, chave), extra

    def trechos_da_conta(self) -> list:
        um = self.analise is None or self.analise.sinais == 1
        return VistaLigada.trechos_da_conta(self) if um else super().trechos_da_conta()

    def _conta_com(self, trecho, extra, progresso, cancelado):
        analise = self.analise
        if analise is None:
            raise api.ErroSHAN(
                self.tr("a extensão desta vista não está carregada: ligue as extensões em Configurações → Extensões")
            )
        if analise.sinais == 1:
            entrada = entrada_do_trecho(trecho, self.traco_unidade())
        else:
            x, y = self._os_dois(trecho, extra)
            entrada = entrada_do_trecho(x, self.traco_unidade()).com_o_segundo(entrada_do_trecho(y, self._unidade_y()))
        return api.analisar(analise.id, entrada, progresso=progresso, cancelado=cancelado, **self._parametros())

    # ------------------------------------------------------------------ o desenho

    def _colunas(self) -> tuple[str, np.ndarray, list[tuple[str, np.ndarray]]]:
        """O nome e os valores do x, e as curvas: a primeira coluna da tabela é o x; sozinha, ela é a curva."""
        r: api.ResultadoDaAnalise = self.resultado
        numericas = [(n, np.asarray(v, dtype=float)) for n, v in r.tabela.items() if np.asarray(v).dtype.kind in "biuf"]
        if not numericas:
            return "", np.zeros(0), []
        if len(numericas) == 1:
            return "", np.arange(len(numericas[0][1]), dtype=float), numericas
        (nome, x), *curvas = numericas
        return nome, x, curvas[:MAXIMO_DE_CURVAS]

    def _desenhar(self) -> None:
        for curva in self.curvas:
            self.grafico.removeItem(curva)
        self.curvas = []
        r = self.resultado
        self.grafico.setVisible(r is None or bool(r.tabela))
        if r is None:
            self.tabela.setRowCount(0)
            return
        nome_do_x, x, curvas = self._colunas()
        tema = aparencia().tema
        receita = self.traco.receita if self.traco is not None else None
        cor, tinta = (receita.cor, receita.tinta) if receita is not None else (0, 0)
        for k, (nome, y) in enumerate(curvas):
            item = pg.PlotDataItem(
                x,
                y,
                pen=pg.mkPen(cor_do_traco(cor + k if k else tinta, tema)[0], width=1),
                name=nome if len(curvas) > 1 else None,
            )
            self.grafico.addItem(item)  # antes do corte pela janela, que pergunta a faixa ao gráfico
            item.setDownsampling(auto=True, method="peak")
            item.setClipToView(True)
            self.curvas.append(item)
        self.grafico.setLabel("bottom", nome_do_x or self.tr("índice"))
        self.grafico.setLabel("left", curvas[0][0] if len(curvas) == 1 else "")
        self.grafico.getViewBox().autoRange(padding=0.02)
        _preencher(self.tabela, [(n, _com_seis_algarismos(v), u) for n, (v, u) in r.medidas.items()])

    def _passo_do_cursor(self) -> float:
        _nome, x, _c = self._colunas() if self.resultado is not None else ("", np.zeros(0), [])
        return float(np.median(np.diff(x))) if len(x) > 1 else 0.0

    def _texto_x(self, valor: float) -> str:
        return _com_seis_algarismos(valor)

    def medidas(self):
        return None  # os cursores só leem o gráfico: o x da extensão não é o tempo da captura

    def _descricao(self) -> list[str]:
        analise = self.analise
        if self.resultado is None or analise is None:
            return []
        return [self.tr("da extensão {}").format(Path(analise.origem).name), *self.resultado.avisos]

    def texto_dos_dados(self) -> str:
        if self.resultado is None or not self.resultado.tabela:
            return ""
        colunas = [np.asarray(c) for c in self.resultado.tabela.values()]
        linhas = ["\t".join(self.resultado.tabela)]
        for k in range(len(colunas[0])):
            linhas.append(
                "\t".join(numero_para_planilha(float(c[k])) if c.dtype.kind in "biuf" else str(c[k]) for c in colunas)
            )
        return "\n".join(linhas) + "\n"


def _com_seis_algarismos(valor: float) -> str:
    return decimal(f"{valor:.6g}") if np.isfinite(valor) else "—"
