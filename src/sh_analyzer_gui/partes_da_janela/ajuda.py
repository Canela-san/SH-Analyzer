"""A ajuda, o histórico, relatar um problema e o diálogo de erro inesperado.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from ..ajuda import SECAO_DO_TIPO, abrir_ajuda
from ..componentes.dialogo_de_erro import DialogoDeErro
from ..componentes.toast import Toast, abrir_a_pasta
from ..graficos import diagnostico
from ..graficos.medidor_de_quadros import MedidorDeQuadros
from ..registro import caminho_do_log
from ..servicos.erros import ErroInesperado
from .constantes import (
    AREA_AQUISICAO,
    AREA_FIGURAS,
    log,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


class AjudaDaJanela:
    # ------------------------------------------------------------------ o diagnóstico dos gráficos

    def redesenhar_graficos(self: JanelaPrincipal) -> int:
        """Refaz e repinta inteiros os gráficos abertos (``graficos/diagnostico.py``)."""
        n = diagnostico.redesenhar()
        Toast.mostrar(
            self, self.tr("{} gráficos redesenhados").format(n) if n != 1 else self.tr("1 gráfico redesenhado")
        )
        return n

    def mostrar_tempo_dos_quadros(self: JanelaPrincipal, ligado: bool) -> None:
        """A etiqueta com o tempo de cada quadro (``graficos/medidor_de_quadros.py``)."""
        if self.medidor_de_quadros is None:
            self.medidor_de_quadros = MedidorDeQuadros(self)
        self.medidor_de_quadros.ligar(ligado)

    def registrar_estado_dos_graficos(self: JanelaPrincipal) -> Path | None:
        """Grava o estado dos gráficos abertos na pasta do log e diz onde (``graficos/diagnostico.py``)."""
        medidor = self.medidor_de_quadros
        caminho = diagnostico.registrar(quadros=str(medidor.resumo or "") if medidor is not None else "")
        if caminho is None:
            Toast.mostrar(self, self.tr("Não deu para gravar o estado dos gráficos na pasta do log."), "erro")
        else:
            log.info("o estado dos gráficos foi gravado em %s", caminho)
            Toast.mostrar(
                self,
                self.tr("O estado dos gráficos foi gravado em {}").format(caminho.name),
                "sucesso",
                acao=abrir_a_pasta(caminho),
            )
        return caminho

    def relatar_problema(self: JanelaPrincipal, destino: Path | None = None) -> Path | None:
        """O relato de um problema (``servicos/relato.py``) num ``.zip`` onde o usuário escolher."""
        from ..servicos.relato import montar_relato, url_da_issue

        if destino is None:
            sugestao = f"relato-sh-analyzer-{datetime.now():%Y-%m-%d-%H%M}.zip"
            destino = self.controle.dialogos.salvar_arquivo(
                self.tr("Relatar um problema"), self.tr("Arquivo zip (*.zip)"), sugestao
            )
            if destino is None:
                return None
        try:
            caminho = montar_relato(Path(destino))
        except OSError as erro:
            Toast.mostrar(self, self.tr("Não deu para gravar o relato: {}").format(erro), "erro")
            return None
        log.info("o relato de um problema foi gravado em %s", caminho)
        Toast.mostrar(
            self,
            self.tr(
                "O relato foi gravado em {}. Abra uma issue, conte o que você fazia e arraste o arquivo para ela."
            ).format(caminho),
            "sucesso",
            15000,
            acao=(self.tr("Abrir uma issue"), lambda: QDesktopServices.openUrl(QUrl(url_da_issue()))),
        )
        return caminho

    # ------------------------------------------------------------------ o histórico do desfazer

    PASSOS_NO_HISTORICO = 25

    def _montar_o_historico(self: JanelaPrincipal) -> None:
        """Os passos da pilha do projeto: os feitos (do mais novo ao mais velho; o clique desfaz até ele, ele
        incluído) e os desfeitos (o clique refaz até ele)."""
        menu = self.menu_do_historico
        menu.clear()
        pilha = self.grupo_desfazer.activeStack()
        if pilha is None or pilha.count() == 0:
            menu.addAction(self.tr("Nenhum passo ainda")).setEnabled(False)
            return
        atual = pilha.index()
        if atual > 0:
            menu.addSection(self.tr("Desfazer até"))
            for k in range(atual - 1, max(-1, atual - 1 - self.PASSOS_NO_HISTORICO), -1):
                a = menu.addAction(pilha.text(k))
                a.setObjectName(f"desfazer_ate_{k}")
                a.triggered.connect(lambda _=False, k=k: pilha.setIndex(k))
        if atual < pilha.count():
            menu.addSection(self.tr("Refazer até"))
            for k in range(atual, min(pilha.count(), atual + self.PASSOS_NO_HISTORICO)):
                a = menu.addAction(pilha.text(k))
                a.setObjectName(f"refazer_ate_{k}")
                a.triggered.connect(lambda _=False, k=k: pilha.setIndex(k + 1))

    def mostrar_o_historico(self: JanelaPrincipal) -> None:
        botao = self.barra.botao_desfazer
        self.menu_do_historico.popup(botao.mapToGlobal(botao.rect().bottomLeft()))

    # ------------------------------------------------------------------ a ajuda e os primeiros passos

    def secao_da_ajuda(self: JanelaPrincipal) -> str:
        """A seção do guia do que está à frente: a da área, ou a da vista aberta na Análise."""
        area = self.area_atual
        if area == AREA_FIGURAS:
            return "figuras"
        if area == AREA_AQUISICAO:
            return "aquisicao"
        vista = self.vista_ativa()
        if vista is not None:
            return SECAO_DO_TIPO.get(vista.tipo, "janela")
        return "primeiros-passos" if self.projeto is None or not self.projeto.fontes else "janela"

    def abrir_ajuda(self: JanelaPrincipal, secao: str | None = None):
        """O guia (F1) na seção pedida, ou na do que está à frente."""
        return abrir_ajuda(self, secao or self.secao_da_ajuda())

    # ------------------------------------------------------------------ o erro inesperado

    def _erro_inesperado(self: JanelaPrincipal, erro: ErroInesperado) -> None:
        """O diálogo, sem parar o trabalho (não é modal); com ele aberto, o erro entra na lista dele. Um erro aqui
        dentro vai só para o log: voltar ao relator faria um laço. Com o programa atualizado por baixo, o erro é da
        troca, e não um defeito: em vez do relatório, o convite para reabrir."""
        try:
            if self.conferir_o_programa():
                return
            if self.dialogo_de_erro is None:
                self.dialogo_de_erro = DialogoDeErro(caminho_do_log(), self)
                self.dialogo_de_erro.finished.connect(self._dialogo_de_erro_fechou)
            self.dialogo_de_erro.adicionar(erro)
            if not self.dialogo_de_erro.isVisible():
                self.dialogo_de_erro.show()
        except Exception:  # o diálogo do erro não pode virar outro erro inesperado: só o log
            log.exception("o diálogo de erro inesperado falhou")

    def _dialogo_de_erro_fechou(self: JanelaPrincipal, _resultado: int) -> None:
        if self.dialogo_de_erro is not None:
            self.dialogo_de_erro.deleteLater()
            self.dialogo_de_erro = None
