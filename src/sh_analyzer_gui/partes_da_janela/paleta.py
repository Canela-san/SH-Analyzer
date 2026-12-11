"""A paleta de comandos: as ações e os itens que ela oferece, os ``ir_para_*`` e as configurações.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtGui import (
    QAction,
)
from shiboken6 import isValid

from .. import preferencias
from ..areas.configuracoes import DialogoDeConfiguracoes
from ..componentes.paleta import DialogoDeAtalhos, PaletaDeComandos
from ..dados.notas import Referencia
from ..modelo.objetos import Vista
from .constantes import (
    AREA_ANALISE,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class PaletaDaJanela:
    def acoes_da_paleta(self: JanelaPrincipal) -> list[QAction]:
        """As ações que a paleta busca: as da janela, as da vista aberta (ajustar, voltar, cursores) e, com um traço no
        inspetor, as de adicionar uma etapa à cadeia dele."""
        acoes = [
            a for nome, a in self.acoes.items() if nome not in self._acoes_da_analise or self.area_atual == AREA_ANALISE
        ]
        acoes += self._acoes_das_disposicoes()
        if self.area_atual != AREA_ANALISE:
            return acoes
        vista = self.vistas.currentWidget()
        if vista is not None:
            acoes += [a for a in vista.actions() if a.text()]
        if self.inspetor.currentWidget() is self.inspetor.do_traco:
            acoes += self.inspetor.do_traco.processamento.acoes  # "Adicionar etapa: passa-altas"...
        ativa = self.inspetor.vista_ativa
        if ativa is not None and ativa.tipo == "espectro":
            acoes += self.inspetor.da_vista.espectro.acoes  # "Aplicar o preset IEC 61000-4-7"
        return acoes

    def abrir_paleta(self: JanelaPrincipal) -> None:
        if not hasattr(self, "paleta"):
            self.paleta = PaletaDeComandos(self)
        self.paleta.abrir(self.acoes_da_paleta(), self.itens_da_paleta())

    def itens_da_paleta(self: JanelaPrincipal) -> list[QAction]:
        """O que a paleta busca além dos comandos: as vistas, os traços, as anotações do projeto e as páginas do
        caderno, cada um como uma ação que leva até ele (refeitas a cada abertura)."""
        from ..dados.anotacoes import rotulo

        for antiga in getattr(self, "_itens_da_paleta", []):
            antiga.deleteLater()
        itens: list[QAction] = []

        def item(texto: str, ir) -> None:
            a = QAction(texto, self)
            a.triggered.connect(ir)
            itens.append(a)

        projeto = self.projeto
        for vista in projeto.vistas if projeto is not None else ():
            item(self.tr("Vista: {}").format(vista.nome), partial(self.ir_para_a_vista, vista))
            for traco in vista.tracos:
                item(
                    self.tr("Traço: {} ({})").format(traco.nome, vista.nome),
                    partial(self.ir_para_o_traco, vista, traco),
                )
            for a in vista.anotacoes:
                texto = a.texto or rotulo(a, frequencia=vista.tipo != "tempo")
                item(
                    self.tr("Anotação: {} ({})").format(texto, vista.nome),
                    partial(self.ir_para_a_anotacao, vista, a.id),
                )
        for pagina in self.caderno.todas_as_paginas():
            item(self.tr("Página do caderno: {}").format(pagina.titulo), partial(self.ir_para_a_pagina, pagina.caminho))
        self._itens_da_paleta = itens
        return itens

    def ir_para_a_vista(self: JanelaPrincipal, vista: Vista, *_a) -> bool:
        self.mostrar_area(AREA_ANALISE)
        return self.area.ativar_vista(vista)

    def _ir_da_figura(self: JanelaPrincipal, id_da_vista: str, trecho) -> None:
        """O "Ir para a vista" de um painel: a vista na Análise, no trecho do painel (se ele tem os limites)."""
        vista = next((v for v in self.projeto.vistas if v.id == id_da_vista), None)
        if vista is None:
            return
        if trecho is None:
            self.ir_para_a_vista(vista)
            return
        self.ir_para_referencia(
            Referencia(
                vista.id,
                float(trecho[0]),
                float(trecho[1]),
                nome=vista.nome,
                dominio="f" if vista.tipo == "espectro" else "t",
            )
        )

    def ir_para_o_traco(self: JanelaPrincipal, vista: Vista, traco, *_a) -> None:
        if self.ir_para_a_vista(vista) and self.selecao is not None:
            self.selecao.definir([traco])

    def ir_para_a_anotacao(self: JanelaPrincipal, vista: Vista, id_: str, *_a) -> None:
        if not self.ir_para_a_vista(vista):
            return
        a = next((x for x in vista.anotacoes if x.id == id_), None)
        if a is not None:
            self.lista_de_anotacoes.mostrar(self.vistas.currentWidget())
            self.lista_de_anotacoes.ir_para(a)

    def ir_para_a_pagina(self: JanelaPrincipal, caminho, *_a) -> None:
        if self.dock_caderno.isHidden():
            self.acoes["caderno"].trigger()
        self.caderno.abrir(caminho)

    def abrir_configuracoes(self: JanelaPrincipal, secao: str | None = None) -> DialogoDeConfiguracoes:
        """A tela de configurações (uma só por janela, não modal), na ``secao`` pedida (ou onde estava)."""
        dialogo = getattr(self, "dialogo_de_configuracoes", None)
        if dialogo is None or not isValid(dialogo):
            dialogo = self.dialogo_de_configuracoes = DialogoDeConfiguracoes(self)
        if secao is not None:
            dialogo.mostrar_secao(secao)
        dialogo.show()
        dialogo.raise_()
        dialogo.activateWindow()
        return dialogo

    def aplicar_cache(self: JanelaPrincipal) -> None:
        """A pasta e os limites do cache das configurações, nos três serviços, e o teto dos resultados na memória (o
        limite menor apaga na hora os menos usados, nunca o que está aberto)."""
        self.memoria.orcamento = preferencias.limite("resultados")
        self.servico_de_fontes.definir_cache(preferencias.pasta_do_cache("piramides"), preferencias.limite("piramides"))
        self.materializacoes.definir_cache(
            preferencias.pasta_do_cache("materializacoes"), preferencias.limite("materializacoes")
        )
        self.pacotes.definir_cache(preferencias.pasta_do_cache("pacotes"), preferencias.limite("pacotes"))

    def mostrar_atalhos(self: JanelaPrincipal) -> DialogoDeAtalhos:
        self.dialogo_de_atalhos = DialogoDeAtalhos(self.acoes_da_paleta(), self)
        self.dialogo_de_atalhos.mudarPedido.connect(lambda: self.abrir_configuracoes("atalhos"))
        self.dialogo_de_atalhos.show()
        return self.dialogo_de_atalhos
