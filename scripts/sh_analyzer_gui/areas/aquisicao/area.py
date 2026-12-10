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

**O caderno de bancada** (a F4.5; ``caderno``, o ``anotacoes.md`` da pasta da sessão): a área o cria e liga a ele as
entradas automáticas (``entradas_do_caderno.py``); ele aparece na seção Capturar, e o diagnóstico manda o relatório
para ele.
"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QWidget
from sh_placa.destino import SENHA_PADRAO_DA_IMAGEM

from ... import preferencias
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
from .arquivos import Arquivos
from .capturar import Capturar
from .diagnostico import Diagnostico
from .dialogo_de_conexao import DialogoDeConexao
from .dialogo_de_correcao import DialogoDeCorrecao
from .lateral import SECOES, BarraLateral
from .manutencao import Manutencao
from .rotinas import Rotinas
from .terminal import Terminal
from .textos import frase, traduzir
from .visao_geral import SecaoQueChega, VisaoGeral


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
        self.diagnostico = Diagnostico(conexao, saude, dialogos_de, caderno=self.caderno)
        extras = {"abrir_url": abrir_url} if abrir_url is not None else {}
        self.arquivos = Arquivos(
            conexao, saude, self.transferencias, abrir_na_analise=abrir_na_analise, dialogos_de=dialogos_de, **extras
        )
        if executar_programa is not None:
            extras["executar_programa"] = executar_programa
        self.terminal = Terminal(conexao, dialogos_de=dialogos_de, **extras)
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
        self.capturar = Capturar(
            conexao, saude, self.conferencia, captura=self.captura, ao_vivo=self.ao_vivo, caderno=self.caderno, **opcoes
        )
        self.rotinas = Rotinas(
            conexao,
            pedido_atual=lambda: self.capturar.formulario.pedido,
            rodar_no_terminal=self.rodar_no_terminal,
            pasta_firmware=self.captura.pasta_firmware,
        )
        self.servico_da_manutencao = (
            manutencao if manutencao is not None else ManutencaoDaPlaca(conexao, saude, parent=self)
        )
        self.servico_do_sistema = sistema if sistema is not None else SistemaDaPlaca(conexao, saude, parent=self)
        self.servico_do_monitor = MonitorDaPlaca(conexao, parent=self)
        self.manutencao = Manutencao(
            conexao,
            self.servico_da_manutencao,
            self.servico_do_sistema,
            self.servico_do_monitor,
            dialogos_de,
            captura_rodando=lambda: self.captura.rodando,
            registrar_no_caderno=self.caderno.registrar,
            senha_padrao=lambda: SENHA_PADRAO_DA_IMAGEM in (conexao.senha_da_placa(), saude.senha_do_sudo),
        )
        entradas_do_caderno.ligar(
            self.caderno,
            captura=self.captura,
            conferencia=self.conferencia,
            transferencias=self.transferencias,
            saude=saude,
            rotinas=self.rotinas,
            manutencao=self.servico_da_manutencao,
            sistema=self.servico_do_sistema,
        )
        self.paginas: dict[str, QWidget] = {
            "visao_geral": self.visao_geral,
            "diagnostico": self.diagnostico,
            "arquivos": self.arquivos,
            "terminal": self.terminal,
            "capturar": self.capturar,
            "rotinas": self.rotinas,
            "manutencao": self.manutencao,
        }
        for nome, _titulo, _icone in SECOES:
            if nome not in self.paginas:
                self.paginas[nome] = SecaoQueChega(nome)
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
        self.diagnostico.corrigir.connect(self.corrigir)
        conexao.mudou.connect(self._conexao_mudou)
        saude.correcaoMudou.connect(self._correcao_mudou)
        self.mostrar_secao("visao_geral")

    @property
    def secao(self) -> str:
        return self.lateral.navegacao.secao

    def mostrar_secao(self, nome: str) -> None:
        self.lateral.navegacao.escolher(nome)

    def acompanhar(self, projeto) -> None:
        """O projeto da janela: os modelos de captura são dele."""
        self.capturar.acompanhar(projeto)

    def rodar_no_terminal(self, comando: str, rotulo: str) -> bool:
        """Uma rotina numa aba nova do Terminal, que passa para a frente (``False``: a aba não abriu)."""
        if self.terminal.rodar(comando, rotulo) is None:
            return False
        self.mostrar_secao("terminal")
        return True

    def _secao_escolhida(self, nome: str) -> None:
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
