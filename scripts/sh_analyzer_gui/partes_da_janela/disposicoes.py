"""O estado e o leiaute: salvar e restaurar, as disposições e o modo foco.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import base64
from dataclasses import asdict
from typing import TYPE_CHECKING

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import (
    QAction,
)

from ..componentes import disposicoes
from ..componentes.grade_de_vistas import DISPOSICOES
from ..componentes.painel import PainelQueDesliza
from ..componentes.painel_solto import EstadoDoPainel, PainelFixavel
from ..componentes.toast import Toast
from ..configuracao import gravar, ler_bytes
from ..tema.movimento import deslizar_paineis
from .constantes import (
    ALTURA_DO_PAINEL_INFERIOR,
    CHAVE_DA_GEOMETRIA,
    CHAVE_DO_ESTADO,
    LARGURA_DO_INSPETOR,
    LARGURA_DO_PROJETO,
    VERSAO_DO_LAYOUT,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class DisposicoesDaJanela:
    # ------------------------------------------------------------------ layout

    def estado(self: JanelaPrincipal) -> QByteArray:
        """O estado dos painéis da Análise (quais abertos, os tamanhos), para guardar no projeto."""
        return self.estudio.saveState(VERSAO_DO_LAYOUT)

    def _paineis_da_analise(self: JanelaPrincipal) -> list[PainelFixavel]:
        return [p for nome, p in getattr(self, "paineis", {}).items() if nome != "caderno"]

    def restaurar_estado(self: JanelaPrincipal, estado: QByteArray) -> bool:
        """O layout guardado (no projeto, nas preferências): os painéis soltos voltam ao layout por um instante (o
        ``restoreState`` só conhece os docks dele) e saem de novo depois."""
        with PainelQueDesliza.parados():
            soltos = [p for p in self._paineis_da_analise() if p.fixar_por_um_instante()]
            try:
                return self.estudio.restoreState(estado, VERSAO_DO_LAYOUT)
            finally:
                for painel in soltos:
                    painel.aplicar()

    def salvar_layout(self: JanelaPrincipal) -> None:
        """Ao fechar: os soltos entram no estado como fixos (o aberto ou o recolhido de cada um fica guardado)."""
        for painel in self._paineis_da_analise():
            painel.fixar_por_um_instante()
        gravar(CHAVE_DA_GEOMETRIA, self.saveGeometry())
        gravar(CHAVE_DO_ESTADO, self.estudio.saveState(VERSAO_DO_LAYOUT))

    def restaurar_layout(self: JanelaPrincipal) -> bool:
        """Restaura o layout salvo; ``False`` (e o padrão) se não houver um, ou se for de outra versão ou inválido."""
        geometria, estado = ler_bytes(CHAVE_DA_GEOMETRIA), ler_bytes(CHAVE_DO_ESTADO)
        if geometria is not None:
            self.restoreGeometry(geometria)
        return estado is not None and self.restaurar_estado(estado)

    def layout_padrao(self: JanelaPrincipal, *, com_os_modos: bool = False) -> None:
        """Os três painéis da Análise abertos, nas larguras do mockup. ``com_os_modos``: o alfinete de cada painel
        também volta ao padrão (todos fixos, menos o Caderno, solto à direita)."""
        if com_os_modos:
            for painel in self.paineis.values():
                painel.voltar_ao_padrao()
        with PainelQueDesliza.parados():
            for dock in (self.dock_projeto, self.dock_inspetor, self.dock_inferior):
                dock.show()
        fixos = {p.dock for p in self._paineis_da_analise() if not p.solto}
        lados = [
            (d, m)
            for d, m in ((self.dock_projeto, LARGURA_DO_PROJETO), (self.dock_inspetor, LARGURA_DO_INSPETOR))
            if d in fixos
        ]
        if lados:
            self.estudio.resizeDocks([d for d, _ in lados], [m for _, m in lados], Qt.Orientation.Horizontal)
        if self.dock_inferior in fixos:
            self.estudio.resizeDocks([self.dock_inferior], [ALTURA_DO_PAINEL_INFERIOR], Qt.Orientation.Vertical)
        self._recolher_o_painel_de_baixo_vazio()

    # ------------------------------------------------------------------ as disposições e o modo foco

    def disposicao_atual(self: JanelaPrincipal, nome: str) -> disposicoes.Disposicao:
        """A janela de agora com um nome: os painéis (abertos, tamanhos, alfinetes) e a grade das vistas."""
        estado = base64.b64encode(bytes(self.estado())).decode("ascii")
        paineis = {n: {**asdict(p.estado()), "aberto": not p.dock.isHidden()} for n, p in self.paineis.items()}
        if self.em_foco:  # o modo foco esconde tudo: guarda o de antes dele
            for n, aberto in self._antes_do_foco[0].items():
                paineis[n]["aberto"] = aberto
        return disposicoes.Disposicao(nome, estado, paineis, self.vistas.disposicao)

    def aplicar_disposicao(self: JanelaPrincipal, disposicao: disposicoes.Disposicao) -> None:
        """Os alfinetes primeiro (o solto sai do layout), depois os docks fixos e os abertos, e a grade das vistas."""
        if self.em_foco:
            self.alternar_modo_foco(False)
        for nome, dados in disposicao.paineis.items():
            if nome in self.paineis:
                painel = self.paineis[nome]
                painel.aplicar(EstadoDoPainel.de_dict(dados, painel.padrao))
        if disposicao.estado:
            try:
                self.restaurar_estado(QByteArray(base64.b64decode(disposicao.estado, validate=True)))
            except ValueError:
                pass  # o layout é conforto: estragado, ficam os alfinetes
        with PainelQueDesliza.parados():
            for nome, dados in disposicao.paineis.items():
                if nome in self.paineis and isinstance(dados.get("aberto"), bool):
                    self.paineis[nome].dock.setVisible(dados["aberto"])
        if disposicao.vistas in DISPOSICOES and self.projeto is not None:
            self.area.definir_disposicao(disposicao.vistas)
            self.acoes[f"disposicao_{disposicao.vistas}"].setChecked(True)
        Toast.mostrar(self, self.tr("Disposição: {}").format(disposicao.nome))

    def salvar_disposicao(self: JanelaPrincipal, nome: str | None = None) -> disposicoes.Disposicao | None:
        """Guarda a janela de agora com ``nome`` (pergunta, se ``None``; o mesmo nome troca a guardada)."""
        if nome is None:
            nome = self.controle.dialogos.pedir_texto(
                self.tr("Salvar a disposição da janela"),
                self.tr("O nome (o mesmo nome troca a guardada): por exemplo, Medição, Análise ou Apresentação"),
            )
        if not nome:
            return None
        disposicao = self.disposicao_atual(nome)
        disposicoes.guardar(disposicao)
        Toast.mostrar(self, self.tr("Disposição guardada: {}").format(nome), "sucesso")
        return disposicao

    def _montar_menu_das_disposicoes(self: JanelaPrincipal) -> None:
        menu = self.menu_das_disposicoes
        menu.clear()
        guardadas = disposicoes.ler()
        for d in guardadas:
            menu.addAction(d.nome).triggered.connect(lambda _=False, d=d: self.aplicar_disposicao(d))
        if guardadas:
            menu.addSeparator()
        menu.addAction(self.acoes["salvar_disposicao"])
        menu.addAction(self.acoes["layout_padrao"])
        if guardadas:
            apagar = menu.addMenu(self.tr("Apagar uma disposição"))
            for d in guardadas:
                apagar.addAction(d.nome).triggered.connect(lambda _=False, n=d.nome: disposicoes.apagar(n))

    def _acoes_das_disposicoes(self: JanelaPrincipal) -> list[QAction]:
        """As guardadas, para a paleta ("Disposição: Medição"): ações novas a cada abertura dela."""
        for antiga in getattr(self, "_acoes_da_paleta_de_disposicoes", []):
            antiga.deleteLater()
        acoes = []
        for d in disposicoes.ler():
            a = QAction(self.tr("Disposição da janela: {}").format(d.nome), self)
            a.setToolTip(self.tr("Os painéis, os alfinetes e a grade das vistas guardados com esse nome"))
            a.triggered.connect(lambda _=False, d=d: self.aplicar_disposicao(d))
            acoes.append(a)
        self._acoes_da_paleta_de_disposicoes = acoes
        return acoes

    def alternar_modo_foco(self: JanelaPrincipal, ligar: bool | None = None) -> None:
        """O modo foco (F11): esconde a barra de cima, os painéis (e os trilhos deles) e a barra de status, em tela
        cheia; F11 ou Esc volta tudo como estava. O atalho de cada painel ainda o abre por cima do foco.

        Os painéis deslizam juntos (MOV-04), e a tela cheia vem no fim do deslize: o tamanho novo da janela o cortaria."""
        ligar = not self.em_foco if ligar is None else ligar
        if ligar == self.em_foco:
            self.acoes["modo_foco"].setChecked(ligar)
            return
        if ligar:
            # A barra escondida: a tela ainda é a do foco de antes, que acabou de sair (o deslize dele não terminou).
            estado = self._antes_do_foco[1] if self.barra.isHidden() else self.windowState()
            self._antes_do_foco = ({n: not p.dock.isHidden() for n, p in self.paineis.items()}, estado)
        self.em_foco = ligar
        self.acoes["modo_foco"].setChecked(ligar)
        self._sair_do_foco.setEnabled(ligar)
        da_analise = [p.dock for p in self._paineis_da_analise() if not p.solto]
        deslizar_paineis(da_analise, self.estudio, self._mudar_os_paineis_do_foco, self._tela_do_foco)
        if ligar:
            Toast.mostrar(self, self.tr("Modo foco: F11 ou Esc volta"))

    def _mudar_os_paineis_do_foco(self: JanelaPrincipal) -> None:
        abertos = {} if self.em_foco else self._antes_do_foco[0]
        with PainelQueDesliza.parados():
            for nome, painel in self.paineis.items():
                painel.dock.setVisible(abertos.get(nome, not self.em_foco))
        for lado, dock in (
            ("esquerda", self.dock_projeto),
            ("direita", self.dock_inspetor),
            ("baixo", self.dock_inferior),
        ):
            self.trilhos[lado].setVisible(dock.isHidden() and not self.em_foco)

    def _tela_do_foco(self: JanelaPrincipal) -> None:
        self.barra.setVisible(not self.em_foco)
        self.statusBar().setVisible(not self.em_foco)
        if self.em_foco:
            self.setWindowState(self.windowState() | Qt.WindowState.WindowFullScreen)
        else:
            self.setWindowState(self._antes_do_foco[1])
