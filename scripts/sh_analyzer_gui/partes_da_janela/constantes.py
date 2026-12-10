"""As medidas, as chaves da configuração e os índices da janela principal (reexportados por ``janela.py``)."""

from __future__ import annotations

import logging

from PySide6.QtGui import (
    QAction,
    QKeySequence,
)
from shiboken6 import isValid

ANALISES_DO_MENU = (("espectro", "bandas", "espectrograma", "harmonicos"),
                    ("xy", "histograma", "eventos", "qualidade", "transferencia", "metricas", "instrumento"),
                    ("perfis_de_sonda", "aliasing", "alinhar"))
"""O menu "Análises" do canto das abas, em grupos (a frequência; as análises da Fase 7; as ferramentas)."""

log = logging.getLogger("sh_analyzer_gui.janela")

TAMANHO_INICIAL = (1440, 900)
ATRASO_DA_CONSULTA_DE_VERSAO_MS = 4000
"""A consulta de versão nova espera a janela assentar: a partida fica só com o que o usuário pediu."""
ESPERA_PARA_MONTAR_MS = 150
"""Depois da primeira pintura, as Figuras e (o dobro) a Aquisição montam: a janela aparece antes delas."""
TAMANHO_MINIMO = (960, 600)
LADO_DA_MARCA = 72              # px da marca no estado vazio
LARGURA_DO_PROJETO = 264
LARGURA_MINIMA_DO_PROJETO = 220
CHAVE_DO_PAINEL_DE_BAIXO = "interface/painel_de_baixo"   # "automatico" (VIS-05) ou "do_usuario"
LARGURA_DO_INSPETOR = 380
ALTURA_DO_PAINEL_INFERIOR = 200
LARGURA_DO_CADERNO = 420      # o caderno solto, por cima, à direita (o padrão dele)

VERSAO_DO_LAYOUT = 2      # 2: o inspetor mais largo (um layout salvo da 1 tinha ele estreito demais)
"""Sobe quando os docks mudam: um layout salvo por outra versão é ignorado (o padrão vale), em vez de deixar um
painel novo escondido ou fora do lugar."""
CHAVE_DA_GEOMETRIA = "janela/geometria"
CHAVE_DO_ESTADO = "janela/estado"

ABA_MEDIDAS, ABA_TAREFAS, ABA_AVISOS, ABA_ANOTACOES = range(4)
AREA_ANALISE, AREA_FIGURAS, AREA_AQUISICAO = range(3)


def _dica_com_atalho(acao: QAction) -> None:
    """A dica = o texto da ação + o atalho. Confere se a ação ainda existe: ao destruir a janela, a pilha se limpa e
    muda o texto do desfazer quando a ação já pode ter sido apagada."""
    if isValid(acao):
        atalho = acao.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
        dica = f"{acao.text()} ({atalho})" if atalho else acao.text()
        if acao.toolTip() != dica:
            acao.setToolTip(dica)
