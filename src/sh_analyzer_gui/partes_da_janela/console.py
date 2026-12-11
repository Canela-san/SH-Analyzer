"""O console Python e o "gravar como script" (CIE-09): a descrição das vistas sai daqui, sem o Qt, e o console e o script a
usam (``dados/script.py``).

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import supraharmonicos.api as api
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import preferencias
from ..areas.analise.vista_base import VistaBase
from ..componentes.toast import Toast, abrir_a_pasta
from .constantes import ABA_CONSOLE, AREA_ANALISE

if TYPE_CHECKING:
    from ..componentes.console import ConsolePython
    from ..dados.script import VistaDescrita
    from ..janela import JanelaPrincipal


@dataclass(frozen=True)
class ProjetoDoConsole:
    """O projeto como o console o vê: um retrato de agora, refeito a cada comando. Mudar isto não muda o projeto."""

    nome: str
    caminho: Path | None
    capturas: dict[str, api.Captura] = field(repr=False)
    vistas: tuple[VistaDescrita, ...] = ()

    def vista(self, nome: str) -> VistaDescrita:
        """A vista com este nome."""
        for v in self.vistas:
            if v.nome == nome:
                return v
        raise KeyError(f"nenhuma vista com o nome {nome!r}: as que existem são {[v.nome for v in self.vistas]}")


class _AoAparecer(QObject):
    """Chama ``fazer`` na primeira vez em que o widget aparece."""

    def __init__(self, widget: QWidget, fazer) -> None:
        super().__init__(widget)
        self._fazer = fazer
        widget.installEventFilter(self)

    def eventFilter(self, objeto: QObject, evento: QEvent) -> bool:
        if evento.type() == QEvent.Type.Show and self._fazer is not None:
            fazer, self._fazer = self._fazer, None
            fazer()
        return False


class ConsoleDaJanela:
    _console: ConsolePython | None = None

    def _criar_pagina_do_console(self: JanelaPrincipal) -> QWidget:
        """A página da aba, vazia: o console nasce quando ela aparece pela primeira vez (a partida não paga por ele)."""
        self._pagina_do_console = QWidget()
        coluna = QVBoxLayout(self._pagina_do_console)
        coluna.setContentsMargins(0, 0, 0, 0)
        _AoAparecer(self._pagina_do_console, lambda: self.console)
        return self._pagina_do_console

    @property
    def console(self: JanelaPrincipal) -> ConsolePython:
        """O console do painel de baixo, criado no primeiro uso."""
        if self._console is None:
            from ..componentes.console import ConsolePython

            self._console = ConsolePython(
                self._ambiente_do_console,
                self.tr(
                    "projeto, vista_ativa, api (supraharmonicos.api) e np (NumPy) já estão aqui.\n"
                    "vista_ativa.analisar() refaz a conta da vista; vista_ativa.tracos[0].entrada().sinal tem as amostras."
                ),
                (self.acoes["gravar_script"],),
            )
            coluna = self._pagina_do_console.layout()
            assert coluna is not None
            coluna.addWidget(self._console)
            self._console.show()
        return self._console

    def abrir_console(self: JanelaPrincipal) -> None:
        self.mostrar_area(AREA_ANALISE)
        self._painel_de_baixo_escolhido()
        self.abrir_painel_de_baixo(ABA_CONSOLE)
        self.console.linha.setFocus()

    def encerrar_o_console(self: JanelaPrincipal) -> None:
        if self._console is not None:
            self._console.encerrar()

    # ------------------------------------------------------------------ a descrição das vistas

    def _ambiente_do_console(self: JanelaPrincipal) -> dict[str, Any]:
        from ..dados.script import nomes_das_capturas

        ativa = self.area.vista_ativa()
        vistas = self.descrever_as_vistas()
        abertas = [f.fonte.captura for f in self.projeto.fontes if f.fonte is not None]
        return {
            "api": api,
            "np": np,
            "projeto": ProjetoDoConsole(
                self.projeto.nome,
                self.projeto.caminho,
                dict(nomes_das_capturas(abertas).values()),
                tuple(vistas.values()),
            ),
            "vista_ativa": None if ativa is None else vistas.get(ativa.id),
        }

    def descrever_as_vistas(self: JanelaPrincipal) -> dict[str, VistaDescrita]:
        """Cada vista do projeto, pelo id, com o que ela calcula agora: o trecho dos traços e os parâmetros."""
        descritas = {}
        for vista in self.projeto.vistas:
            widget = self.area.widget_da_vista(vista)
            if isinstance(widget, VistaBase):
                descritas[vista.id] = self._descrever(widget)
        return descritas

    def _descrever(self: JanelaPrincipal, widget: VistaBase) -> VistaDescrita:
        from ..dados.script import TracoDescrito, VistaDescrita, parametros_da_api

        vista, tracos = widget.vista, []
        try:
            trechos = widget.trechos_da_conta()
        except api.ErroSHAN:  # o trecho inteiro é ruim: a vista também não tem a conta
            trechos = []
        for traco, trecho in trechos:
            canal, r = trecho.captura.canal(trecho.numero), traco.receita
            fonte = self.projeto.fonte(r.fonte)
            tracos.append(
                TracoDescrito(
                    traco.nome,
                    trecho.captura,
                    trecho.numero,
                    trecho.inicio / canal.taxa_hz,
                    None if trecho.fim >= len(canal.amostras) else trecho.fim / canal.taxa_hz,
                    tuple(r.cadeia.para_lista()),
                    r.ganho,
                    r.offset,
                    r.unidade,
                    () if fonte is None else tuple(fonte.ruins),
                )
            )
        return VistaDescrita(
            vista.nome, vista.tipo, tuple(tracos), parametros_da_api(vista.tipo, vista.opcoes), widget.perfis_da_conta()
        )

    # ------------------------------------------------------------------ o script

    def gravar_script(self: JanelaPrincipal, caminho: Path | None = None) -> Path | None:
        """Pergunta onde (sem ``caminho``) e grava o script das vistas de agora. None: cancelado, ou nada a gravar."""
        from ..dados.script import script
        from ..inicio import versao

        try:
            vistas = list(self.descrever_as_vistas().values())
            if not any(v.tracos or v.perfis for v in vistas):
                raise api.ErroSHAN(self.tr("nenhuma vista com um traço: plote um canal antes de gravar o script"))
        except api.ErroSHAN as e:
            Toast.mostrar(self, self.tr("Nada a gravar: {}").format(e), nivel="aviso")
            return None
        if caminho is None:
            pasta = self.projeto.caminho.parent if self.projeto.caminho is not None else Path.home()
            caminho = self.controle.dialogos.salvar_arquivo(
                self.tr("Gravar as análises como um script Python"),
                self.tr("Python (*.py)"),
                str(pasta / f"{self.projeto.nome}.py"),
            )
            if caminho is None:
                return None
        caminho = caminho if caminho.suffix else caminho.with_suffix(".py")
        pilha = self.projeto.pilha
        texto = script(
            vistas,
            titulo=self.tr("As análises do projeto {}").format(self.projeto.nome),
            versao=versao(),
            passos=[pilha.text(k) for k in range(pilha.index())],
            arquivo=caminho.name,
            sondas=preferencias.pasta("sondas"),
        )
        try:
            caminho.write_text(texto, encoding="utf-8")
        except OSError as e:
            Toast.mostrar(self, self.tr("Não deu para gravar o script: {}").format(e), nivel="erro")
            return None
        Toast.mostrar(self, self.tr("Script gravado: {}").format(caminho.name), "sucesso", acao=abrir_a_pasta(caminho))
        return caminho
