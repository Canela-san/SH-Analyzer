"""O caderno de notas do projeto e as referências: citar a vista ativa e voltar a ela.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDockWidget,
)

from .. import preferencias
from ..areas.analise.vista_base import VistaBase
from ..componentes.caderno_de_notas import CadernoDeNotas
from ..componentes.painel import PainelComTitulo, TituloDoPainel
from ..componentes.toast import Toast
from ..dados.notas import Referencia
from ..servicos.notas import central
from .constantes import (
    AREA_ANALISE,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class CadernoDaJanela:
    def _caderno_do_projeto(self: JanelaPrincipal, *_args) -> None:
        """As notas do projeto no caderno seguem o projeto aberto (e o arquivo dele, depois do "Salvar como")."""
        caderno = getattr(self, "caderno", None)
        if caderno is not None:
            caderno.trocou_de_projeto()

    def _citacoes_da_vista(self: JanelaPrincipal, vista) -> list:
        """As páginas do caderno (e as notas do projeto) que citam ``vista``: o Inspetor da vista."""
        from ..dados import notas

        return notas.citacoes(self.caderno.todas_as_paginas(), vista.id, self.projeto.caminho)

    # ------------------------------------------------------------------ o caderno de notas

    def _criar_caderno(self: JanelaPrincipal) -> None:
        """O caderno de notas (``componentes/caderno_de_notas.py``) no lado direito da janela, por cima de qualquer
        área: Ctrl+Shift+N (ou o botão da barra) o mostra e o recolhe."""
        self.caderno = CadernoDeNotas(lambda: preferencias.pasta_do_caderno())  # lida a cada vez
        self.caderno.referencia_da_vista = self._referencia_da_vista_ativa
        self.caderno.imagem_da_vista = self._imagem_da_vista_ativa
        self.caderno.projeto = lambda: (
            (self.projeto.caminho, self.projeto.nome) if self.projeto is not None else (None, "")
        )
        self.caderno.gravado.connect(lambda _p: self.area.citacoes_mudaram())
        self.dock_caderno = PainelComTitulo(self.tr("Caderno"), self)
        self.dock_caderno.setObjectName("caderno")
        self.dock_caderno.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.dock_caderno.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        self.dock_caderno.titulo = TituloDoPainel(self.tr("Caderno"))
        self.dock_caderno.setTitleBarWidget(self.dock_caderno.titulo)
        self.dock_caderno.setWidget(self.caderno)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_caderno)
        self.dock_caderno.hide()
        acao = self._acao(
            "caderno",
            self.tr("Caderno de notas"),
            atalho="Ctrl+Shift+N",
            icone="caderno",
            dica=self.tr("O caderno de notas: páginas em Markdown, com referências aos gráficos"),
            acao=self.dock_caderno.toggleViewAction(),
        )
        acao.setText(self.tr("Caderno de notas"))
        self.dock_caderno.titulo.adicionar_ajuda("caderno")
        self.dock_caderno.visibilityChanged.connect(self._caderno_visivel)
        central().referenciaPedida.connect(self._referencia_pedida)
        central().irPedido.connect(self.ir_para_referencia)

    def _caderno_visivel(self: JanelaPrincipal, visivel: bool) -> None:
        if visivel:
            self.caderno.editor.setFocus()
        else:
            self.caderno.gravar()

    def mostrar_caderno(self: JanelaPrincipal) -> None:
        self.dock_caderno.show()
        self.dock_caderno.raise_()

    def _referencia_pedida(self: JanelaPrincipal, referencia: Referencia) -> None:
        self.mostrar_caderno()
        self.caderno.inserir_referencia(referencia)

    def _widget_ativo(self: JanelaPrincipal):
        vista = self.area.vista_ativa() if self.projeto is not None else None
        return (vista, self.area.widget_da_vista(vista)) if vista is not None else (None, None)

    def _referencia_da_vista_ativa(self: JanelaPrincipal) -> Referencia | None:
        """A referência ao que a vista à frente da Análise mostra (o tempo ou a frequência)."""
        vista, w = self._widget_ativo()
        anotacoes = getattr(w, "anotacoes", None)
        if vista is None or anotacoes is None:
            return None
        caixas = anotacoes.caixas()
        if not caixas:
            return None
        faixa, caixa = caixas[0]
        v0, v1 = caixa.viewRange()[0]
        caminho = self.projeto.caminho
        return Referencia(
            vista=vista.id,
            nome=vista.nome,
            x0=anotacoes.do_eixo(v0),
            x1=anotacoes.do_eixo(v1),
            faixa=faixa,
            dominio="f" if anotacoes.frequencia else "t",
            projeto=str(caminho) if caminho else "",
        )

    def _imagem_da_vista_ativa(self: JanelaPrincipal):
        vista, w = self._widget_ativo()
        if vista is None or w is None:
            return None
        grafico = w.widget_da_imagem() if isinstance(w, VistaBase) else w
        return grafico.grab(), f"{vista.nome}, {time.strftime('%H:%M')}"

    def _abrir_o_projeto_da_referencia(self: JanelaPrincipal, referencia: Referencia) -> bool:
        """O projeto da referência aberto (perguntando, se é outro); ``False`` se ele não está lá ou não abriu."""
        if not referencia.projeto or (
            self.projeto.caminho is not None and Path(referencia.projeto) == Path(self.projeto.caminho)
        ):
            return True
        caminho = Path(referencia.projeto)
        if not caminho.exists():
            Toast.mostrar(
                self, self.tr("A referência é do projeto {}, que não está mais lá.").format(caminho.name), "aviso"
            )
            return False
        resposta = self.controle.dialogos.perguntar(
            self.tr("Ir à referência"),
            self.tr("A referência é do projeto “{}”. Abrir esse projeto?").format(caminho.stem),
            {"abrir": self.tr("Abrir o projeto")},
            "abrir",
        )
        return resposta == "abrir" and bool(self.controle.abrir(caminho))

    def ir_para_referencia(self: JanelaPrincipal, referencia: Referencia) -> bool:
        """Leva a Análise até a referência: abre o projeto dela (perguntando), a vista e o trecho (com uma folga), e
        destaca o ponto ou o trecho por um instante."""
        if not self._abrir_o_projeto_da_referencia(referencia):
            return False
        vista = next((v for v in self.projeto.vistas if v.id == referencia.vista), None)
        if vista is None:
            Toast.mostrar(self, self.tr("A vista da referência não está neste projeto."), "aviso")
            return False
        self.mostrar_area(AREA_ANALISE)
        self.area.ativar_vista(vista)
        w: Any = self.area.widget_da_vista(vista)  # a de tempo, a de espectro ou outra
        if w is None:
            return False
        x0, x1 = referencia.x0, referencia.x1
        if referencia.tipo == "intervalo" or x1 <= x0:
            largura = (x1 - x0) or abs(x0) * 0.1 or 1e-3
            x0, x1 = x0 - 0.15 * largura, x1 + 0.15 * largura
        if referencia.dominio == "f" and hasattr(w, "mostrar_frequencias"):
            w.mostrar_frequencias(x0, x1, animar=True)
        elif hasattr(w, "mostrar_tempo"):
            w.mostrar_tempo(x0, x1, animar=True)
        anotacoes = getattr(w, "anotacoes", None)
        if anotacoes is not None:
            caixa = anotacoes.caixa_da_faixa(referencia.faixa)
            if caixa is None and anotacoes.caixas():
                caixa = anotacoes.caixas()[0][1]
            if referencia.tipo == "ponto":
                QTimer.singleShot(60, lambda: anotacoes.destacar(caixa, referencia.px, y=referencia.py))
            else:
                QTimer.singleShot(60, lambda: anotacoes.destacar(caixa, referencia.x0, referencia.x1))
        return True
