"""A área de Aquisição (o B1; docs/gui-plan.md, 11 e 13.2): a barra lateral (a placa, as seções e a lista de placas) e
a seção escolhida. A placa conectada mora em ``servicos/conexao_da_placa.py``, e o que se sabe dela, em
``servicos/saude_da_placa.py``; a área mostra e pergunta.

**A busca** roda enquanto a área está à vista (``procurar_sempre``), e para quando ela sai (outra área, a janela
minimizada): quem não está olhando a lista não sonda a rede.

**O diálogo da conexão** abre sozinho só quando a conexão precisa do usuário (a impressão digital, a senha, o
bloqueio de uma conexão que ele pediu, o resumo da primeira conexão); conectar a uma placa conhecida da lista não abre
nada.

**As correções** (o "Corrigir" da visão geral e do diagnóstico) passam pelo diálogo da correção, que confirma e
mostra o comando; o resultado aparece num toast na janela, inclusive o do relógio acertado sozinho ao conectar.

**As seções são montadas na primeira vez que são abertas** (DES-05): a janela abre com a visão geral, e as outras seis (a
Capturar e a Manutenção são as mais pesadas) esperam o clique, com o esqueleto no lugar enquanto montam. Os serviços
(a captura, as transferências, o diário) existem desde o começo: uma seção montada depois lê deles o estado de agora.

**O caderno de bancada** (a F4.5; ``caderno``, o ``anotacoes.md`` da pasta da sessão): a área o cria e liga a ele as
entradas automáticas (``entradas_do_caderno.py``); ele aparece na seção Capturar, e o diagnóstico manda o relatório
para ele.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QWidget
from sh_placa.destino import SENHA_PADRAO_DA_IMAGEM
from sh_placa.pedido import PedidoDeCaptura
from shiboken6 import isValid

from ... import preferencias
from ...componentes.acessibilidade import em_pausa, nomear_os_botoes
from ...componentes.toast import Toast
from ...servicos.ao_vivo import AoVivo
from ...servicos.caderno import CadernoDaSessao
from ...servicos.captura_da_placa import CapturaDaPlaca
from ...servicos.conexao_da_placa import ESPERANDO_O_USUARIO, ConexaoDaPlaca
from ...servicos.conferencia_da_placa import ConferenciaDaPlaca
from ...servicos.manutencao_da_placa import ManutencaoDaPlaca
from ...servicos.monitor_da_placa import MonitorDaPlaca
from ...servicos.saude_da_placa import SaudeDaPlaca
from ...servicos.sistema_da_placa import SistemaDaPlaca
from ...servicos.transferencias import TransferenciasDaPlaca
from ...tema import movimento
from ...tema.aplicar import aparencia
from . import entradas_do_caderno
from .capturar import Capturar
from .dialogo_de_conexao import DialogoDeConexao
from .dialogo_de_correcao import DialogoDeCorrecao
from .lateral import SECOES, BarraLateral
from .textos import frase, traduzir
from .visao_geral import SecaoQueChega, VisaoGeral

if TYPE_CHECKING:
    from .arquivos import Arquivos
    from .diagnostico import Diagnostico
    from .manutencao import Manutencao
    from .rotinas import Rotinas
    from .terminal import Terminal


class SecaoPorMontar(QWidget):
    """O lugar de uma seção que ainda não foi aberta: o esqueleto dela (blocos no lugar dos cartões), parado."""

    def paintEvent(self, _evento) -> None:
        t = aparencia().tema
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.borda))
        largura = min(self.width() - 48, 720)
        x = (self.width() - largura) / 2
        p.drawRoundedRect(QRectF(x, 28, largura * 0.3, 18), 5, 5)
        p.setBrush(QColor(t.superficie))
        y = 70.0
        for altura in (150, 110, 180):
            p.drawRoundedRect(QRectF(x, y, largura, altura), 10, 10)
            y += altura + 14


class AreaDeAquisicao(QWidget):
    """``dialogos_de()``: quem pergunta (onde salvar o relatório, apagar da placa, fechar um terminal ou a janela com
    uma captura rodando); o ``controle.dialogos`` da janela. ``abrir_na_analise(caminhos)``: as cópias das capturas,
    abertas na Análise; ``abrir_no_projeto(caminhos)``: postas no projeto, sem trocar de área; e
    ``mostrar_na_analise(caminhos)``: a Análise com elas (as que faltam entram). ``abrir_url``: o gerenciador de
    arquivos do sistema, e ``executar_programa``: o terminal do sistema (os testes passam uns que não abrem nada)."""

    def __init__(
        self,
        conexao: ConexaoDaPlaca,
        saude: SaudeDaPlaca,
        dialogos_de=None,
        transferencias: TransferenciasDaPlaca | None = None,
        abrir_na_analise=None,
        abrir_url=None,
        executar_programa=None,
        conferencia: ConferenciaDaPlaca | None = None,
        opcoes_da_captura: dict | None = None,
        captura: CapturaDaPlaca | None = None,
        abrir_no_projeto=None,
        mostrar_na_analise=None,
        caderno: CadernoDaSessao | None = None,
        manutencao: ManutencaoDaPlaca | None = None,
        sistema: SistemaDaPlaca | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("area_aquisicao")
        self.conexao, self.saude = conexao, saude
        self._dialogo: DialogoDeConexao | None = None
        self.dialogo_de_correcao: DialogoDeCorrecao | None = None
        self._avisada = None  # a correção cujo resultado já foi avisado
        self.lateral = BarraLateral(conexao)
        self.secoes = QStackedWidget()
        self.secoes.setObjectName("secoes_aquisicao")
        aparencia().adormecidas.acompanhar(self.secoes)  # as seções escondidas fora da troca de tema
        self.transferencias = (
            transferencias if transferencias is not None else TransferenciasDaPlaca(conexao, saude, parent=self)
        )
        opcoes = dict(opcoes_da_captura or {})
        self.caderno = (
            caderno
            if caderno is not None
            else CadernoDaSessao(opcoes.get("pasta_do_destino", preferencias.pasta_da_sessao), parent=self)
        )
        self.visao_geral = VisaoGeral(conexao, saude, self.transferencias)
        self.abrir_com_o_sistema = {"abrir_url": abrir_url} if abrir_url is not None else {}
        self.executar_programa, self.abrir_na_analise = executar_programa, abrir_na_analise
        self.projeto = None
        self.conferencia = conferencia if conferencia is not None else ConferenciaDaPlaca(conexao, saude, parent=self)
        self.dialogos_de = dialogos_de
        self.captura = (
            captura
            if captura is not None
            else CapturaDaPlaca(
                conexao,
                saude,
                self.transferencias,
                parent=self,
                **({"pasta_do_destino": opcoes["pasta_do_destino"]} if "pasta_do_destino" in opcoes else {}),
            )
        )
        self.ao_vivo = AoVivo(self, sondas_dir=opcoes["pasta_das_sondas"]() if "pasta_das_sondas" in opcoes else None)
        if abrir_no_projeto is not None:
            opcoes.setdefault("abrir_no_projeto", lambda caminho: abrir_no_projeto([caminho]))
        if mostrar_na_analise is not None:
            opcoes.setdefault("abrir_na_analise", lambda caminho: mostrar_na_analise([caminho]))
        if abrir_url is not None:
            opcoes.setdefault("abrir_url", abrir_url)
        self.opcoes_da_captura = opcoes
        self.servico_da_manutencao = (
            manutencao if manutencao is not None else ManutencaoDaPlaca(conexao, saude, parent=self)
        )
        self.servico_do_sistema = sistema if sistema is not None else SistemaDaPlaca(conexao, saude, parent=self)
        self.servico_do_monitor = MonitorDaPlaca(conexao, parent=self)
        entradas_do_caderno.ligar(
            self.caderno,
            captura=self.captura,
            conferencia=self.conferencia,
            transferencias=self.transferencias,
            saude=saude,
            manutencao=self.servico_da_manutencao,
            sistema=self.servico_do_sistema,
        )
        self._fabricas: dict[str, Callable[[], QWidget]] = {
            "diagnostico": self._montar_o_diagnostico,
            "arquivos": self._montar_os_arquivos,
            "terminal": self._montar_o_terminal,
            "capturar": self._montar_a_capturar,
            "rotinas": self._montar_as_rotinas,
            "manutencao": self._montar_a_manutencao,
        }
        self.paginas: dict[str, QWidget] = {"visao_geral": self.visao_geral}
        for nome, _titulo, _icone in SECOES:
            if nome not in self.paginas:
                self.paginas[nome] = SecaoPorMontar() if nome in self._fabricas else SecaoQueChega(nome)
            self.secoes.addWidget(self.paginas[nome])
        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(0)
        linha.addWidget(self.lateral)
        linha.addWidget(self.secoes, 1)

        self.lateral.navegacao.secaoEscolhida.connect(self._secao_escolhida)
        self.lateral.conectarPorIp.connect(self.conectar_por_ip)
        self.lateral.cartao.responder.connect(lambda: self.dialogo.acompanhar())
        self.lateral.lista.conectadaClicada.connect(lambda: self.mostrar_secao("visao_geral"))
        self.visao_geral.conectarPorIp.connect(self.conectar_por_ip)
        self.visao_geral.verBloqueio.connect(lambda: self.dialogo.acompanhar())
        self.visao_geral.corrigir.connect(self.corrigir)
        conexao.mudou.connect(self._conexao_mudou)
        saude.correcaoMudou.connect(self._correcao_mudou)
        self.captura.mudou.connect(self._captura_mudou)
        self.mostrar_secao("visao_geral")

    # ------------------------------------------------------------------ as seções, montadas no primeiro uso

    def montada(self, nome: str) -> bool:
        return not isinstance(self.paginas[nome], SecaoPorMontar)

    def _secao(self, nome: str) -> QWidget:
        """A seção, montada agora se ainda não foi, no lugar do esqueleto dela."""
        espera = self.paginas[nome]
        if isinstance(espera, SecaoPorMontar):
            with em_pausa():
                pagina = self._fabricas[nome]()
                nomear_os_botoes(pagina)
            posicao, a_vista = self.secoes.indexOf(espera), self.secoes.currentWidget() is espera
            self.paginas[nome] = pagina
            self.secoes.insertWidget(posicao, pagina)
            if a_vista:
                self.secoes.setCurrentWidget(pagina)
            self.secoes.removeWidget(espera)
            espera.deleteLater()
        return self.paginas[nome]

    @property
    def diagnostico(self) -> Diagnostico:
        return cast("Diagnostico", self._secao("diagnostico"))

    @property
    def arquivos(self) -> Arquivos:
        return cast("Arquivos", self._secao("arquivos"))

    @property
    def terminal(self) -> Terminal:
        return cast("Terminal", self._secao("terminal"))

    @property
    def capturar(self) -> Capturar:
        return cast("Capturar", self._secao("capturar"))

    @property
    def rotinas(self) -> Rotinas:
        return cast("Rotinas", self._secao("rotinas"))

    @property
    def manutencao(self) -> Manutencao:
        return cast("Manutencao", self._secao("manutencao"))

    def _montar_o_diagnostico(self) -> QWidget:
        from .diagnostico import Diagnostico

        diagnostico = Diagnostico(self.conexao, self.saude, self.dialogos_de, caderno=self.caderno, parent=self.secoes)
        diagnostico.corrigir.connect(self.corrigir)
        return diagnostico

    def _montar_os_arquivos(self) -> QWidget:
        from .arquivos import Arquivos

        return Arquivos(
            self.conexao,
            self.saude,
            self.transferencias,
            abrir_na_analise=self.abrir_na_analise,
            dialogos_de=self.dialogos_de,
            parent=self.secoes,
            **self.abrir_com_o_sistema,
        )

    def _montar_o_terminal(self) -> QWidget:
        from .terminal import Terminal

        extras = dict(self.abrir_com_o_sistema)
        if self.executar_programa is not None:
            extras["executar_programa"] = self.executar_programa
        return Terminal(self.conexao, dialogos_de=self.dialogos_de, parent=self.secoes, **extras)

    def _montar_a_capturar(self) -> QWidget:
        capturar = Capturar(
            self.conexao,
            self.saude,
            self.conferencia,
            captura=self.captura,
            ao_vivo=self.ao_vivo,
            caderno=self.caderno,
            parent=self.secoes,
            **self.opcoes_da_captura,
        )
        if self.projeto is not None:
            capturar.acompanhar(self.projeto)
        return capturar

    def _montar_as_rotinas(self) -> QWidget:
        from .rotinas import Rotinas

        rotinas = Rotinas(
            self.conexao,
            pedido_atual=self._pedido_atual,
            rodar_no_terminal=self.rodar_no_terminal,
            pasta_firmware=self.captura.pasta_firmware,
            parent=self.secoes,
        )
        entradas_do_caderno.ligar(self.caderno, rotinas=rotinas)
        return rotinas

    def _pedido_atual(self) -> PedidoDeCaptura:
        """O pedido da Capturar; com ela por montar, o que ela vai mostrar (o último pedido, ou o padrão)."""
        if self.montada("capturar"):
            return self.capturar.formulario.pedido
        lembrado = preferencias.ultimo_pedido() if self.opcoes_da_captura.get("lembrar", True) else None
        return lembrado or PedidoDeCaptura()

    def _montar_a_manutencao(self) -> QWidget:
        from .manutencao import Manutencao

        conexao, saude = self.conexao, self.saude
        return Manutencao(
            conexao,
            self.servico_da_manutencao,
            self.servico_do_sistema,
            self.servico_do_monitor,
            self.dialogos_de,
            captura_rodando=lambda: self.captura.rodando,
            registrar_no_caderno=self.caderno.registrar,
            senha_padrao=lambda: SENHA_PADRAO_DA_IMAGEM in (conexao.senha_da_placa(), saude.senha_do_sudo),
            parent=self.secoes,
        )

    def _captura_mudou(self) -> None:
        """Uma captura que anda sem a seção (a do cartão, acompanhada de novo ao conectar): a seção cuida dela (o ao vivo,
        o fim, a captura no projeto)."""
        if self.captura.estado is not None and not self.montada("capturar"):
            self._secao("capturar")

    @property
    def secao(self) -> str:
        return self.lateral.navegacao.secao

    def mostrar_secao(self, nome: str) -> None:
        self.lateral.navegacao.escolher(nome)

    def acompanhar(self, projeto) -> None:
        """O projeto da janela: os modelos de captura são dele."""
        self.projeto = projeto
        if self.montada("capturar"):
            self.capturar.acompanhar(projeto)

    def rodar_no_terminal(self, comando: str, rotulo: str) -> bool:
        """Uma rotina numa aba nova do Terminal, que passa para a frente (``False``: a aba não abriu)."""
        if self.terminal.rodar(comando, rotulo) is None:
            return False
        self.mostrar_secao("terminal")
        return True

    def _secao_escolhida(self, nome: str) -> None:
        espera = self.paginas[nome]
        if isinstance(espera, SecaoPorMontar) and self.isVisible():
            self.secoes.setCurrentWidget(espera)
            espera.repaint()  # o esqueleto na tela já: montar a Capturar leva uns décimos de segundo
            QTimer.singleShot(0, lambda: isValid(self) and self.secao == nome and self._mostrar(nome))
        else:
            self._mostrar(nome)

    def _mostrar(self, nome: str) -> None:
        self._secao(nome)
        if nome == "capturar":
            self.capturar.ler_os_perfis()
            self.capturar.validar()
            self.capturar.procurar_parciais()
        nova = self.paginas[nome]
        movimento.trocar_pagina(self.secoes, nova, self.secoes.indexOf(nova) - self.secoes.currentIndex())  # MOV-02

    def pode_fechar(self) -> bool:
        """Fechar a janela no meio de uma captura para o computador a interrompe: pergunta antes. A do cartão segue
        na placa (o aplicativo volta a acompanhá-la quando abrir de novo)."""
        c = self.captura
        if not c.rodando or c.no_cartao or self.dialogos_de is None:
            return True
        resposta = self.dialogos_de().perguntar(
            traduzir("Uma captura está rodando"),
            traduzir(
                "A captura {} vem direto para este computador: fechar a janela a interrompe agora. O que chegou "
                "fica num .parcial, que a seção Capturar fecha da próxima vez. Fechar mesmo assim?"
            ).format(c.nome),
            {"fechar": traduzir("Fechar e interromper")},
            "fechar",
        )
        if resposta != "fechar":
            return False
        c.cancelar()
        return True

    @property
    def dialogo(self) -> DialogoDeConexao:
        """O diálogo da conexão (um só, criado na primeira vez, filho da janela)."""
        if self._dialogo is None:
            self._dialogo = DialogoDeConexao(self.conexao, self.window())
        return self._dialogo

    def conectar_por_ip(self) -> None:
        self.dialogo.abrir_para_destino()

    def corrigir(self, nome: str) -> DialogoDeCorrecao | None:
        """A confirmação da correção ``nome`` (nada roda antes dela); a do firmware e a do ``uEnv.txt`` abrem a página
        delas na Manutenção (a do firmware, a da inicialização)."""
        if nome in ("firmware", "uenv"):
            self.mostrar_secao("manutencao")
            self.manutencao.mostrar_pagina("firmware" if nome == "firmware" else "inicializacao")
            return None
        if self.dialogo_de_correcao is not None:
            self.dialogo_de_correcao.deleteLater()
        self.dialogo_de_correcao = DialogoDeCorrecao(self.saude, nome, self.window())
        self.dialogo_de_correcao.open()
        return self.dialogo_de_correcao

    def _correcao_mudou(self) -> None:
        """O resultado de uma correção, num toast: a feita (pedida ou a do relógio a cada conexão) e a automática que
        falhou (a pedida que falhou fica no diálogo dela)."""
        correcao = self.saude.correcao
        if correcao is None or correcao is self._avisada:
            return
        if correcao.estado == "feita":
            self._avisada = correcao
            Toast.mostrar(self.window(), correcao.mensagem, "sucesso")
        elif correcao.estado == "falhou" and correcao.automatica:
            self._avisada = correcao
            Toast.mostrar(
                self.window(), traduzir("O relógio não foi acertado: {}").format(frase(correcao.mensagem)), "aviso"
            )

    def _conexao_mudou(self) -> None:
        c = self.conexao
        precisa = (
            c.estado in ESPERANDO_O_USUARIO
            or (c.estado == "bloqueada" and c.pedida_pelo_usuario)
            or (c.estado == "conectada" and c.primeira_conexao is not None)
        )
        if precisa and not self.dialogo.isVisible():
            self.dialogo.acompanhar()

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self.conexao.procurar_sempre(True)

    def hideEvent(self, evento) -> None:
        super().hideEvent(evento)
        self.conexao.procurar_sempre(False)
