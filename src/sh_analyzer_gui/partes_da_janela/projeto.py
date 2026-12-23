"""O projeto aberto: a pilha de desfazer, trocar de projeto, os recentes, importar, o lote, reabrir e soltar arquivos na janela.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QDragEnterEvent,
    QDropEvent,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
)
from shiboken6 import isValid

from .. import preferencias
from ..componentes.toast import Toast
from ..modelo.objetos import Projeto
from ..modelo.selecao import Selecao
from .constantes import (
    AREA_ANALISE,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class ProjetoDaJanela:
    # ------------------------------------------------------------------ projeto

    @property
    def pilha(self: JanelaPrincipal) -> QUndoStack:
        """A pilha de desfazer do projeto aberto."""
        return self.projeto.pilha

    def trocar_projeto(self: JanelaPrincipal, projeto: Projeto) -> None:
        """Passa a mostrar ``projeto``: o desfazer, o nome na barra e no título, e uma seleção nova."""
        anterior = self.projeto
        if anterior is not None:
            anterior.modificadoMudou.disconnect(self._projeto_mudou)
            anterior.nomeMudou.disconnect(self._projeto_mudou)
            anterior.nomeMudou.disconnect(self._caderno_do_projeto)
            for sinal in (anterior.fonteEntrou, anterior.fonteSaiu, anterior.figurasMudaram):
                sinal.disconnect(self._atualizar_centro)
            self.grupo_desfazer.removeStack(anterior.pilha)
        self.projeto = projeto
        if self.selecao is not None:
            self.selecao.deleteLater()
        self.selecao = Selecao(projeto, self)
        self.grupo_desfazer.addStack(projeto.pilha)
        self.grupo_desfazer.setActiveStack(projeto.pilha)
        projeto.modificadoMudou.connect(self._projeto_mudou)
        projeto.nomeMudou.connect(self._projeto_mudou)
        projeto.nomeMudou.connect(self._caderno_do_projeto)
        for sinal in (projeto.fonteEntrou, projeto.fonteSaiu, projeto.figurasMudaram):
            sinal.connect(self._atualizar_centro)
        self._projeto_mudou()
        self._caderno_do_projeto()
        self.servico_de_fontes.acompanhar(projeto)
        self.area.acompanhar(projeto)
        for montada in (self._aquisicao, self._figuras):
            if montada is not None:
                montada.acompanhar(projeto)

    def _projeto_mudou(self: JanelaPrincipal, *_) -> None:
        """O nome do projeto e o ponto das mudanças não salvas, na barra e no título da janela."""
        if not isValid(self) or self.projeto is None:
            return
        nome, modificado = self.projeto.nome, self.projeto.modificado
        self.barra.definir_projeto(nome, modificado)
        self.setWindowTitle(f"{nome}[*] — {QApplication.applicationName() or 'SH-Analyzer'}")
        self.setWindowModified(modificado)
        self._atualizar_centro()

    def _menu_do_projeto(self: JanelaPrincipal) -> QMenu:
        menu = QMenu(self)
        menu.setObjectName("menu_projeto")
        menu.addAction(self.acoes["novo_projeto"])
        menu.addAction(self.acoes["abrir_projeto"])
        menu.addAction(self.acoes["importar"])
        menu.addAction(self.acoes["gerar_sinal"])
        demonstracoes = menu.addMenu(self.tr("Demonstrações"))  # o modo didático (CIE-08)
        demonstracoes.setObjectName("menu_demonstracoes")
        for nome in sorted(n for n in self.acoes if n.startswith("demonstracao_")):
            demonstracoes.addAction(self.acoes[nome])
        menu.addAction(self.acoes["relatorio"])
        menu.addAction(self.acoes["lote"])
        menu.addAction(self.acoes["publicar"])
        menu.addAction(self.acoes["gravar_script"])
        self.menu_recentes = menu.addMenu(self.tr("Abrir recente"))
        self.menu_capturas_recentes = menu.addMenu(self.tr("Capturas recentes"))
        menu.addSeparator()
        menu.addAction(self.acoes["salvar"])
        menu.addAction(self.acoes["salvar_como"])
        menu.aboutToShow.connect(self._preencher_recentes)
        return menu

    def _preencher_recentes(self: JanelaPrincipal) -> None:
        """Os projetos e as capturas recentes que ainda existem; um menu sem nenhum fica desabilitado."""
        for menu, recentes, abrir, nome in (
            (self.menu_recentes, self.controle.recentes(), self.controle.abrir, lambda c: c.stem),
            (
                self.menu_capturas_recentes,
                self.controle.recentes_capturas(),
                lambda c: self.controle.abrir_arquivos([c]),
                lambda c: c.name,
            ),
        ):
            menu.clear()
            existentes = [c for c in recentes if c.is_file()]
            for caminho in existentes:
                a = menu.addAction(nome(caminho))
                a.setToolTip(str(caminho))
                a.triggered.connect(lambda _=False, c=caminho, f=abrir: self._na_analise(f(c)))
            menu.setEnabled(bool(existentes))

    def _capturas_abertas(self: JanelaPrincipal) -> set[Path]:
        """Os arquivos das capturas abertas no projeto (o cache dos pacotes não apaga as pastas deles)."""
        if self.projeto is None:
            return set()
        return {f.caminho for f in self.projeto.fontes if not f.esta_ausente}

    def importar_dados(self: JanelaPrincipal, caminho: Path | None = None):
        """O diálogo "Importar dados de fora" (não bloqueia a janela); com ``caminho``, já lendo o arquivo. A
        captura gravada entra no projeto. Devolve o diálogo."""
        from ..areas.analise.importar import DialogoDeImportacao

        self.mostrar_area(AREA_ANALISE)
        dialogo = DialogoDeImportacao(self.tarefas, preferencias.pasta("dados"), self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.importadaPronta.connect(lambda destino: self.controle.abrir_capturas([destino]))
        dialogo.show()
        if caminho is not None:
            dialogo.carregar(Path(caminho))
        self.dialogo_de_importacao = dialogo
        return dialogo

    def gerar_sinal(self: JanelaPrincipal):
        """O diálogo do gerador de sinais (CIE-07; não bloqueia a janela); o sinal gravado entra no projeto."""
        from ..areas.analise.gerar_sinal import DialogoDoGerador

        self.mostrar_area(AREA_ANALISE)
        dialogo = DialogoDoGerador(self.tarefas, preferencias.pasta("dados"), self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.geradoPronto.connect(lambda destino: self.controle.abrir_capturas([destino]))
        dialogo.show()
        self.dialogo_do_gerador = dialogo
        return dialogo

    def preparar_para_publicar(self: JanelaPrincipal):
        """O diálogo da pasta de publicação (CIE-11; não bloqueia a janela). Sem capturas abertas, um aviso."""
        from ..areas.analise.publicar import DialogoDePublicar

        fontes = self.projeto.fontes if self.projeto is not None else ()
        capturas = [(f.id, f.captura) for f in fontes if f.fonte is not None]
        if not capturas:
            Toast.mostrar(self, self.tr("Abra primeiro as capturas que vão para a publicação."), "info")
            return None
        dialogo = DialogoDePublicar(
            capturas, self.controle.descrever, self.tarefas, self.controle.dialogos, self.area.abrir_url, self
        )
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.show()
        self.dialogo_de_publicar = dialogo
        return dialogo

    def analise_em_lote(self: JanelaPrincipal, pasta: Path | None = None):
        """O diálogo da análise em lote (não bloqueia a janela); o duplo clique numa linha abre a captura aqui.
        Devolve o diálogo."""
        from ..areas.analise.lote import DialogoDoLote

        dialogo = DialogoDoLote(self.tarefas, self.controle.dialogos, self, pasta=pasta or preferencias.pasta("dados"))
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.abrirCaptura.connect(lambda caminho: self._na_analise(self.controle.abrir_capturas([caminho])))
        dialogo.show()
        self.dialogo_do_lote = dialogo
        return dialogo

    def reabrir(self: JanelaPrincipal, argumentos: list[str] | None = None) -> bool:
        """Fecha a janela (o projeto não salvo pergunta antes) e abre o aplicativo de novo, com o mesmo comando ou, no
        pacote, com outros ``argumentos``."""
        if not self.close():
            return False
        comando = preferencias.comando_para_reabrir()
        self.iniciar_processo(comando[0], comando[1:] if argumentos is None else argumentos)
        return True

    @staticmethod
    def iniciar_processo(programa: str, argumentos: list[str]) -> None:
        from PySide6.QtCore import QProcess

        QProcess.startDetached(programa, argumentos)

    # ------------------------------------------------------------------ arrastar e soltar

    @staticmethod
    def _arquivos_soltos(evento) -> list[Path]:
        dados = evento.mimeData()
        if not dados.hasUrls():
            return []
        return [Path(u.toLocalFile()) for u in dados.urls() if u.isLocalFile()]

    def dragEnterEvent(self: JanelaPrincipal, evento: QDragEnterEvent) -> None:
        if self._arquivos_soltos(evento):
            evento.acceptProposedAction()

    def dropEvent(self: JanelaPrincipal, evento: QDropEvent) -> None:
        caminhos = self._arquivos_soltos(evento)
        if caminhos:
            evento.acceptProposedAction()
            self._na_analise(self.controle.abrir_arquivos(caminhos))
