"""A versão nova: a consulta, o cartão, o botão amarelo e a atualização.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import time
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from shiboken6 import isValid

from .. import atalho, preferencias
from ..componentes.toast import Toast
from ..dados import selo
from ..dados.piramide import Cancelado
from ..servicos import versao_nova
from .constantes import (
    log,
)

if TYPE_CHECKING:
    from ..janela import JanelaPrincipal


ESPERA_DA_TROCA_MS = 3000
"""Da troca do executável ao convite para reabrir: o instalador acaba de pôr os outros arquivos do programa."""
DURACAO_DO_CONVITE_MS = 15_000


class VersaoNovaDaJanela:
    programa_trocado = False
    """Se o programa foi atualizado com esta janela aberta (o botão amarelo passa a reabrir)."""

    # ------------------------------------------------------------------ atualizado com ele aberto (CAC-02)

    def conferir_o_programa(self: JanelaPrincipal, *_) -> bool:
        """Se o programa foi atualizado com ele aberto (o apt troca o executável na hora), oferece reabrir: o que ainda não
        foi carregado não abre mais. Custa um ``stat``: chamado ao voltar para a janela, ao entrar numa área e num erro."""
        if not selo.trocado():
            return False
        if not self.programa_trocado:
            self.programa_trocado = True
            QTimer.singleShot(ESPERA_DA_TROCA_MS, self, self._oferecer_reabrir)
        return True

    def _oferecer_reabrir(self: JanelaPrincipal) -> None:
        self.barra.mostrar_reabrir()
        Toast.mostrar(
            self,
            self.tr("O SH-Analyzer foi atualizado com ele aberto. Reabra para usar a versão nova."),
            duracao_ms=DURACAO_DO_CONVITE_MS,
            acao=(self.tr("Reabrir"), self.reabrir_na_versao_nova),
        )

    def reabrir_na_versao_nova(self: JanelaPrincipal) -> bool:
        """Fecha a janela (o projeto não salvo pergunta antes) e abre a versão nova no mesmo projeto."""
        salvo = self.projeto.caminho
        return self.reabrir([str(salvo)] if salvo is not None else None)

    # ------------------------------------------------------------------ a versão nova na internet

    def consultar_versao_nova(self: JanelaPrincipal, *, forcar: bool = False):
        """Procura uma versão nova numa tarefa sem painel (uma vez por dia, se ligado nas configurações e fora do
        código; ``forcar``: agora, pelo botão das configurações, avisando também quando não há). Devolve a tarefa, ou
        ``None`` se não procurou."""
        if not forcar and (
            self.modo_de_instalacao == "dev"
            or not preferencias.procurar_versoes_novas()
            or not versao_nova.deve_consultar(preferencias.ultima_consulta(), time.time())
        ):
            return None
        preferencias.marcar_consulta(time.time())
        local = self._versao_local()

        def consultar(_progresso, _cancelado):
            try:
                return versao_nova.consultar(local)
            except Exception as erro:  # sem rede, o GitHub fora, uma resposta estranha: fica para amanhã
                log.info("a consulta de versão nova falhou: %s", erro)
                return erro

        return self.tarefas.iniciar(
            self.tr("Procurar versão nova"),
            consultar,
            "versao_nova",
            mostrar=False,
            ao_terminar=partial(self._versao_consultada, forcar),
        )

    def _versao_consultada(self: JanelaPrincipal, forcar: bool, tarefa) -> None:
        if not isValid(self) or tarefa.estado != "concluida":
            return
        resultado = tarefa.resultado
        if not isinstance(resultado, Exception):  # sem rede, fica o que se sabia
            preferencias.guardar_versao_disponivel(resultado)
            self._mostrar_o_aviso_de_versao()
        if isinstance(resultado, versao_nova.Lancamento):
            if forcar or resultado.versao != preferencias.versao_pulada():
                self.versao_nova.mostrar(resultado, self._versao_local(), self.modo_de_instalacao)
        elif forcar:
            texto = (
                self.tr("Não deu para procurar agora (sem internet?).")
                if isinstance(resultado, Exception)
                else self.tr("Você já tem a versão mais nova ({0}).").format(self._versao_local())
            )
            Toast.mostrar(self, texto)

    def _pular_versao(self: JanelaPrincipal) -> None:
        if self.versao_nova.lancamento is not None:
            preferencias.pular_versao(self.versao_nova.lancamento.versao)
        self._mostrar_o_aviso_de_versao()

    def versao_disponivel(self: JanelaPrincipal) -> versao_nova.Lancamento | None:
        """A versão nova que o botão amarelo anuncia: a guardada da última consulta, se for mais nova que esta e não
        tiver sido pulada (fora do código: no desenvolvimento, nunca)."""
        guardada = preferencias.versao_disponivel()
        if (
            self.modo_de_instalacao == "dev"
            or guardada is None
            or not versao_nova.mais_nova(guardada.versao, self._versao_local())
            or guardada.versao == preferencias.versao_pulada()
        ):
            return None
        return guardada

    def _mostrar_o_aviso_de_versao(self: JanelaPrincipal) -> None:
        if self.programa_trocado:  # o botão já é o de reabrir
            return
        disponivel = self.versao_disponivel()
        self.barra.mostrar_atualizacao(disponivel.versao if disponivel is not None else None)

    def mostrar_a_versao_nova(self: JanelaPrincipal) -> None:
        """O clique no botão amarelo: o cartão da versão nova de novo (o mesmo do aviso do dia), com o que cabe à
        instalação. Com o download andando ou o instalador já baixado, o cartão volta como estava. Se ela já entrou no
        lugar da aberta, reabre."""
        if self.programa_trocado:
            self.reabrir_na_versao_nova()
            return
        disponivel = self.versao_disponivel()
        if disponivel is None:
            return
        if not (self.versao_nova.isVisible() or self.instalador_ao_fechar is not None):
            self.versao_nova.mostrar(disponivel, self._versao_local(), self.modo_de_instalacao)
        elif self.instalador_ao_fechar is not None:
            self.versao_nova.esperando_fechar()
        self.versao_nova.show()
        self.versao_nova.raise_()

    def _atualizar_o_aplicativo(self: JanelaPrincipal) -> None:
        """O Atualizar agora (no Windows e no AppImage): baixa e confere a versão nova numa tarefa do painel; no fim, fecha
        a janela (que oferece salvar o projeto) e a versão nova entra no closeEvent."""
        if self.instalador_ao_fechar is not None:  # já baixado; o fechar tinha sido cancelado
            self._fechar_para_instalar()
            return
        lancamento, local = self.versao_nova.lancamento, self._versao_local()
        if lancamento is None:
            return
        modo = self.modo_de_instalacao
        pasta = Path(atalho.executavel_do_pacote()).parent if modo == "appimage" else None

        def baixar(progresso, cancelado):
            try:
                return versao_nova.baixar_instalador(lancamento, local, progresso, cancelado, pasta, modo)
            except InterruptedError:
                raise Cancelado from None
            except (versao_nova.ErroDeAtualizacao, OSError, ValueError) as erro:
                return erro

        self.versao_nova.baixando(0.0)
        self.tarefas.iniciar(
            self.tr("Baixar o SH-Analyzer {0}").format(lancamento.versao),
            baixar,
            "versao_nova",
            ao_progredir=lambda _t, fracao: self.versao_nova.baixando(fracao),
            ao_terminar=self._instalador_baixado,
        )

    def _instalador_baixado(self: JanelaPrincipal, tarefa) -> None:
        if not isValid(self):
            return
        if tarefa.estado == "cancelada":
            self.versao_nova.falhou(self.tr("o download foi cancelado"))
            return
        if tarefa.estado != "concluida" or not isinstance(tarefa.resultado, Path):
            motivo = tarefa.erro if tarefa.estado == "falhou" else tarefa.resultado
            self.versao_nova.falhou(str(motivo))
            return
        self.instalador_ao_fechar = tarefa.resultado
        self._fechar_para_instalar()

    def instalar_a_versao_baixada(self: JanelaPrincipal) -> None:
        """A atualização pedida no aviso, com a janela já fechando: no Windows, o instalador calado fecha o que restar e
        reabre o aplicativo; no AppImage, o arquivo novo toma o lugar do antigo e abre."""
        assert self.instalador_ao_fechar is not None
        try:
            if self.modo_de_instalacao == "appimage":
                versao_nova.iniciar_o_appimage(self.instalador_ao_fechar, Path(atalho.executavel_do_pacote()))
            else:
                versao_nova.iniciar_instalador(self.instalador_ao_fechar)
        except (
            OSError
        ):  # a janela já está fechando: a versão de antes continua inteira, e o aviso volta na próxima abertura
            log.exception("a versão baixada não foi instalada: %s", self.instalador_ao_fechar)

    def _fechar_para_instalar(self: JanelaPrincipal) -> None:
        if not self.close():  # o usuário cancelou (o projeto não salvo)
            self.versao_nova.esperando_fechar()
