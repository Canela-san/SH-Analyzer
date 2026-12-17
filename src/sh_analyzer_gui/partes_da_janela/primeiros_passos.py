"""O primeiro uso: o exemplo, os primeiros passos, o tour guiado (UX-02) e a conferência das bibliotecas da placa.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QToolButton,
    QWidget,
)

from .. import idioma, preferencias
from ..areas.analise.vista_tempo import VistaDeTempo
from ..componentes.barra_da_vista import BarraDaVista
from ..componentes.primeiros_passos import NOME_DO_EXEMPLO, Passo, gerar_exemplo
from ..componentes.toast import Toast
from ..componentes.tour import EtapaDoTour, Tour
from .constantes import (
    AREA_ANALISE,
    AREA_AQUISICAO,
)

if TYPE_CHECKING:
    from ..areas.analise.vista_base import VistaNaTela
    from ..janela import JanelaPrincipal


class PrimeirosPassosDaJanela:
    def abrir_o_exemplo(self: JanelaPrincipal) -> None:
        """A captura de exemplo (gerada uma vez na pasta do cache) no projeto, na Análise."""
        self.mostrar_area(AREA_ANALISE)
        self.controle.abrir_capturas([gerar_exemplo(preferencias.pasta("cache"))])

    def abrir_demonstracao(self: JanelaPrincipal, demo_id: str):
        """Uma demonstração do modo didático (CIE-08, ``dados/demonstracoes.py``): os sinais gerados numa tarefa (só na
        primeira vez; depois, do cache) e abertos arrumados para a lição, numa vista de tempo nova com o espectro
        embaixo. Devolve a tarefa."""
        from ..app import versao
        from ..dados.demonstracoes import demonstracao, gerar

        demo = demonstracao(demo_id)
        self.mostrar_area(AREA_ANALISE)

        def terminou(tarefa) -> None:
            if tarefa.estado == "concluida":
                self._arrumar_a_demonstracao(demo, tarefa.resultado)
            elif tarefa.estado == "falhou":
                Toast.mostrar(self, self.tr("A demonstração não abriu: {}").format(tarefa.erro), "erro")

        return self.tarefas.iniciar(
            self.tr("Preparar a demonstração"),
            lambda progresso, cancelado: gerar(
                demo, preferencias.pasta("cache"), versao=versao(), progresso=progresso, cancelado=cancelado
            ),
            "demonstracao",
            ao_terminar=terminou,
        )

    def _arrumar_a_demonstracao(self: JanelaPrincipal, demo, caminhos) -> None:
        def no_projeto(caminho):
            return next(
                (f for f in self.projeto.fontes if not f.esta_ausente and f.caminho.resolve() == caminho.resolve()),
                None,
            )

        pilha = self.projeto.pilha
        pilha.beginMacro(self.tr("Abrir a demonstração {}").format(idioma.t(demo.titulo)))  # um Ctrl+Z tira tudo
        try:
            self._montar_a_demonstracao(demo, caminhos, no_projeto)
        finally:
            pilha.endMacro()

    def _montar_a_demonstracao(self: JanelaPrincipal, demo, caminhos, no_projeto) -> None:
        from dataclasses import replace

        from ..modelo.comandos import MudarOpcoesDaVista

        self.controle.abrir_capturas([c for c in caminhos if no_projeto(c) is None])
        fontes = [fonte for c in caminhos if (fonte := no_projeto(c)) is not None]
        if len(fontes) != len(caminhos):
            return  # uma não abriu: o controle já disse por quê
        area = self.area
        tempo = area.nova_vista()
        for fonte in fontes:
            area.plotar_canal(fonte, fonte.canais[0].numero, tempo)
        area.ativar_vista(tempo)
        espectro = area.abrir_analise("espectro")
        if espectro is None:
            return
        self.projeto.pilha.push(MudarOpcoesDaVista(espectro, replace(espectro.opcoes, **demo.espectro)))
        widgets: list[QWidget | None] = [area.widget_da_vista(tempo), area.widget_da_vista(espectro)]
        area.abas.definir_disposicao("empilhadas", widgets)
        area.ativar_vista(espectro)  # o inspetor mostra as opções do espectro, as que a lição muda
        if demo.trecho_s is not None and isinstance(widgets[0], VistaDeTempo):
            widgets[0].mostrar_tempo(*demo.trecho_s)

    def _passos_iniciais(self: JanelaPrincipal) -> list[Passo]:
        """Os passos do cartão, com o estado e as ações desta janela."""

        def tempo_ativo() -> VistaNaTela | None:
            vista = self.vista_ativa()
            if vista is None or vista.tipo != "tempo":
                vista = next((v for v in self.projeto.vistas if v.tipo == "tempo" and v.tracos), None)
            return self.area.widget_da_vista(vista) if vista is not None else None

        def plotar():
            self.mostrar_area(AREA_ANALISE)
            fontes = [f for f in self.projeto.fontes if not f.esta_ausente]
            if not fontes:
                return
            fonte = next((f for f in fontes if f.nome == NOME_DO_EXEMPLO), fontes[0])
            numeros = [c.numero for c in fonte.canais]
            self.area.plotar_canal(fonte, 1 if 1 in numeros else numeros[0])

        def ligar_os_cursores():
            widget = tempo_ativo()
            if isinstance(widget, VistaDeTempo):
                self.area.ativar_vista(widget.vista)
                widget.acao_cursores.setChecked(True)

        def cursores_ligados() -> bool:
            widget = tempo_ativo()
            return widget is not None and getattr(widget, "cursores", None) is not None

        return [
            Passo(
                "abrir",
                self.tr("Abrir uma captura"),
                self.tr("A de exemplo é a bancada do projeto: a rede de 60 Hz com supraharmônicos."),
                self.tr("Abrir o exemplo"),
                lambda: bool(self.projeto.fontes),
                self.abrir_o_exemplo,
            ),
            Passo(
                "plotar",
                self.tr("Plotar um canal"),
                self.tr("Duplo clique num canal do painel do projeto, ou o botão."),
                self.tr("Plotar a tensão"),
                lambda: any(v.tipo == "tempo" and v.tracos for v in self.projeto.vistas),
                plotar,
            ),
            Passo(
                "medir",
                self.tr("Medir com os cursores"),
                self.tr("C liga os cursores; a tabela de Medidas, embaixo, traz o RMS e a frequência."),
                self.tr("Ligar os cursores"),
                cursores_ligados,
                ligar_os_cursores,
            ),
            Passo(
                "espectro",
                self.tr("Ver o espectro"),
                self.tr("Ctrl+E: os supraharmônicos de 16, 40 e 72 kHz do exemplo."),
                self.tr("Abrir o espectro"),
                lambda: any(v.tipo == "espectro" for v in self.projeto.vistas),
                lambda: self.acoes["espectro"].trigger(),
            ),
            Passo(
                "aquisicao",
                self.tr("Experimentar a aquisição"),
                self.tr("Na área Aquisição, conecte a placa simulada e faça uma captura."),
                self.tr("Ir para a Aquisição"),
                lambda: self._visitou_a_aquisicao,
                lambda: self.mostrar_area(AREA_AQUISICAO),
                opcional=True,
            ),
        ]

    # UX-02: o tour guiado (componentes/tour.py), com os passos do cartão dos primeiros passos.

    def _fazer_o_tour(self: JanelaPrincipal) -> None:
        self.iniciar_tour()

    def iniciar_tour(self: JanelaPrincipal) -> Tour:
        if getattr(self, "tour", None) is None:
            self.tour = Tour(self, self._etapas_do_tour(), self._preparar_o_tour)
        if not self.tour.ativo:
            self.tour.iniciar()
        return self.tour

    def _preparar_o_tour(self: JanelaPrincipal) -> None:
        if self.em_foco:
            self.alternar_modo_foco(False)
        self.mostrar_area(AREA_ANALISE)
        self.dock_projeto.show()

    def _etapas_do_tour(self: JanelaPrincipal) -> list[EtapaDoTour]:
        passos = {p.id: p for p in self.primeiros_passos.passos}

        def etapa(passo: Passo, alvo, preparar=None) -> EtapaDoTour:
            return EtapaDoTour(
                passo.id, passo.titulo, passo.texto, alvo, passo.feito, passo.fazer, passo.botao, preparar
            )

        return [
            etapa(passos["abrir"], self._alvo_de_abrir),
            etapa(passos["plotar"], lambda: self.painel_projeto.arvore),
            etapa(passos["espectro"], lambda: self.vistas if self.vistas.count() else None),
            etapa(passos["medir"], self._alvo_dos_cursores, self._tempo_a_frente),
            EtapaDoTour(
                "exportar",
                self.tr("Exportar"),
                self.tr(
                    "Este botão leva os dados da vista para CSV, HDF5, MAT, NPZ, WAV ou COMTRADE; a "
                    "figura para o relatório sai pela área Figuras."
                ),
                lambda: self.botao_exportar_dados,
            ),
        ]

    def _alvo_de_abrir(self: JanelaPrincipal) -> QWidget | None:
        central = self.findChild(QWidget, "botao_exemplo_central")
        if central is not None and central.isVisible():
            return central
        return (
            next(
                (
                    b
                    for b in self.dock_projeto.findChildren(QToolButton)
                    if b.defaultAction() is self.acoes["abrir"] and b.isVisible()
                ),
                None,
            )
            or self.painel_projeto
        )

    def _vista_de_tempo_do_tour(self: JanelaPrincipal):
        vista = next((v for v in self.projeto.vistas if v.tipo == "tempo" and v.tracos), None)
        return self.area.widget_da_vista(vista) if vista is not None else None

    def _tempo_a_frente(self: JanelaPrincipal) -> None:
        widget = self._vista_de_tempo_do_tour()
        if widget is not None:
            self.area.ativar_vista(widget.vista)

    def _alvo_dos_cursores(self: JanelaPrincipal) -> QWidget | None:
        """O botão dos cursores da vista do tempo; no "Mais" (a barra estreita), o "Mais"."""
        widget = self._vista_de_tempo_do_tour()
        if widget is None:
            return None
        botao = widget.findChild(QToolButton, "botao_cursores")
        if botao is not None and not botao.isHidden():
            return botao
        barra = widget.findChild(BarraDaVista)
        return barra.mais if barra is not None and not barra.mais.isHidden() else widget

    def conferir_as_bibliotecas(self: JanelaPrincipal, existe=None) -> list:
        """As bibliotecas da placa que faltam neste Python (o código-fonte sem a parte ``placa``): um aviso no painel
        de Avisos, que fica, e um toast. Ver servicos/dependencias.py. Devolve as que faltam."""
        from ..servicos import dependencias

        faltas = dependencias.faltando() if existe is None else dependencias.faltando(existe)
        self.avisos.remover_origem(dependencias.ORIGEM)
        aviso = dependencias.aviso_das_faltas(faltas)
        if aviso is not None:
            self.avisos.adicionar([aviso], dependencias.ORIGEM, self.tr("Bibliotecas"))
            Toast.mostrar(self, dependencias.resumo_das_faltas(faltas), aviso.nivel, duracao_ms=8000)
        return faltas

    def _abrir_os_primeiros_passos(self: JanelaPrincipal) -> None:
        """Antes de o cartão aparecer: a Análise à frente e o painel do projeto aberto (o cartão mora nele)."""
        self.mostrar_area(AREA_ANALISE)
        if not self.em_foco:
            self.dock_projeto.show()
