"""A placa conectada (docs/gui-plan.md, 11.3; a F3.5): a busca das placas, a conexão (uma por vez), a primeira
conexão, o enlace e a queda. A área de Aquisição, a barra superior e a barra de status mostram o que está aqui;
nenhuma delas fala com o ``sh_placa`` sozinha. Tudo o que fala com a placa roda no laço da ponte
(``servicos/placa.py``), e o estado muda só na thread da interface.

**O estado** (:attr:`ConexaoDaPlaca.estado`; ``mudou`` sai a cada troca, e quem mostra lê o resto dos atributos):

* ``desconectada``;
* ``conectando``: a caminho de :attr:`destino`;
* ``confirmar_host``: a primeira conexão com o endereço; a impressão digital (:attr:`impressao_pedida`) espera o sim
  ou o não do usuário (:meth:`confirmar_host`). A chave de uma placa conhecida (a mesma placa, por outro endereço) é
  aceita sem perguntar, e o registro de atividade diz por quê;
* ``pedir_senha``: a placa (ou o salto: :attr:`destino_pedido`) não aceitou a chave do aplicativo, e não há senha (ou
  a dada foi recusada: :attr:`motivo`). Antes de perguntar, vale a do cofre do sistema; depois, espera
  :meth:`informar_senha`;
* ``bloqueada``: a chave de host mudou (:attr:`bloqueio`) e nada foi enviado. :meth:`esquecer_chave_do_host` é a
  saída para uma placa regravada: a próxima conexão mostra a impressão nova para conferir;
* ``conectada``: com :attr:`estado_da_placa` (o ``estado`` do agente) e, logo depois, :attr:`enlace`;
* ``reconectando``: a conexão caiu (o cabo USB com mau contato é o caso comum) e o serviço tenta de novo sozinho,
  por um minuto, com a mesma chave e a mesma senha; ou a placa reinicia (a queda esperada: :attr:`queda_esperada` é
  ``"reinicio"``) e o serviço espera ela voltar, por até quatro minutos;
* ``desligando``: a placa pediu para desligar (a queda esperada ``"desligamento"``) e o serviço espera ela sumir da
  rede; depois, ``desconectada`` com :attr:`desligada` (já pode tirar da tomada);
* ``falhou``: não conectou, ou caiu e não voltou (:attr:`motivo`).

**A queda esperada** (:meth:`esperar`, a F6.5): quem pede o reinício ou o desligamento avisa antes. A queda que vem
não conta como do cabo (:attr:`quedas`). **No reinício**, a volta só vale com o boot novo (o ``boot_id`` do
``estado``: a placa que ainda está descendo aceita conexões por um instante), e sai ``reiniciou`` (:attr:`reinicios`
conta; a saúde lê tudo de novo e acerta o relógio, que a placa sem bateria perde). **No desligamento**, a placa só
"sumiu" quando nem recusa a conexão (recusar é o kernel ainda de pé, desmontando o cartão): pelo USB, a interface
some; na rede, ninguém responde. Aí sai ``desligou``. A queda que não vem no prazo (:data:`PRAZO_DA_QUEDA_S`) sai em
``quedaNaoVeio``.

**A primeira conexão** (:attr:`primeira_conexao`, logo depois de conectar): o que aconteceu (a impressão confirmada, a
chave do aplicativo instalada, a senha padrão da imagem) e a pergunta do relógio, que :meth:`responder_relogio`
lembra com a placa (``PlacaConhecida.acertar_relogio``; quem acerta o relógio é o diagnóstico, na F3.6).
A chave do aplicativo entra na placa sempre que a conexão foi com a senha (a digitada ou a do cofre), menos onde o
usuário desmarcou a opção (``PlacaConhecida.instalar_chave``).

**A busca** (:meth:`procurar`, e :meth:`procurar_sempre` enquanto a área está à vista): a ``Descoberta`` da F3.3. A
lista anterior fica até a próxima chegar; com uma placa conectada, a busca é mais espaçada (cada sondagem é uma
conexão no SSH da placa, que tem um núcleo só).

**A saúde da placa** (o que ela tem, as capturas, as correções) é do ``servicos/saude_da_placa.py``; daqui ele usa a
conexão de agora (:attr:`conexao_ssh`, :attr:`cliente`), a senha da placa que a sessão conhece
(:meth:`senha_da_placa`) e o cofre (:meth:`cofre`). Ao conectar, o agente responde a ``saude`` (o ``estado`` com as
conferências, no mesmo tempo): :attr:`estado_da_placa` já traz o diagnóstico.

**O simulador** (``sh_placa/servidor_do_simulador.py``) é uma placa servida por SSH neste computador, no
:attr:`cenario` escolhido (:meth:`trocar_cenario`; o último fica nas preferências): conectar a ele monta a placa
simulada, inicia o servidor e entra com a chave dele, sem perguntas, e a conexão é a de sempre (os arquivos, as
correções, a queda e a volta).
Fechar a conexão apaga a placa simulada; trocar o cenário monta outra. Sem a medida do enlace (é este computador).

**A partida da janela não carrega a rede:** o asyncssh, o zeroconf e o keyring custam ~0,7 s para importar, e
entram no laço da placa na primeira busca ou conexão (``tests/test_arquitetura.py`` confere).
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, QTimer, Signal
from sh_placa import conhecidas as lista_de_conhecidas
from sh_placa.agente import ClienteDoAgente, ErroDaPlaca
from sh_placa.destino import SENHA_PADRAO_DA_IMAGEM, Destino
from sh_placa.erros import (
    ChaveDoHostTrocada,
    ErroDeAutenticacao,
    ErroDeConexao,
    HostNaoConfirmado,
    SemABibliotecaDaPlaca,
    exigir_a_biblioteca_da_placa,
)
from sh_placa.estado import EstadoDaPlaca
from sh_placa.registro import Entrada, RegistroDeAtividade
from shiboken6 import isValid

from .. import preferencias
from .placa import Chamada, ServicoDaPlaca

if TYPE_CHECKING:
    from sh_placa.conexao import ConexaoSSH, Enlace
    from sh_placa.descoberta import Descoberta, PlacaVista
    from sh_placa.servidor_do_simulador import ServidorDoSimulador

log = logging.getLogger(__name__)

ESTADOS = (
    "desconectada",
    "conectando",
    "confirmar_host",
    "pedir_senha",
    "bloqueada",
    "conectada",
    "reconectando",
    "desligando",
    "falhou",
)
ESPERANDO_O_USUARIO = ("confirmar_host", "pedir_senha")
INTERVALO_DA_BUSCA_MS = 5_000
INTERVALO_DA_BUSCA_CONECTADA_MS = 30_000
ESPERAS_DA_RECONEXAO_S = (1, 2, 3, 5, 5, 5, 8, 8, 10, 10)
"""As esperas antes de cada tentativa de reconectar: ~1 min ao todo (a placa que reiniciou leva uns 40 s para
subir o SSH; o cabo que voltou, um segundo)."""
ESPERA_AO_ENCERRAR_S = 3.0
QUEDAS_ESPERADAS = ("reinicio", "desligamento")
PRAZO_DA_QUEDA_S = 90
"""Quanto a queda esperada pode demorar depois do aviso (o ``systemctl`` para os serviços antes de cortar o SSH)."""
ESPERA_DO_REINICIO_S = 240
"""Quanto a placa que reinicia pode demorar para voltar (a de verdade leva ~1 min: o u-boot, o kernel, o SSH e a rede
pelo USB, que o computador configura de novo)."""
INTERVALO_DO_REINICIO_S = 3.0
ESPERA_DO_MESMO_BOOT_S = 60
"""A placa que segue respondendo no mesmo boot por isto, depois da queda, não está reiniciando (a que desce para de
responder em segundos): a queda era outra (o cabo), e a conexão volta sem o reinício."""
ESPERA_DO_DESLIGAMENTO_S = 90
"""Quanto a placa que desliga pode demorar para sumir da rede (o sistema desmonta o cartão antes)."""
ESPERA_PELO_SALTO_S = 20
"""Pelo salto, não dá para ver a placa sumir: espera-se isto, e o aviso pede para conferir os LEDs."""


@dataclass(frozen=True)
class PrimeiraConexao:
    """O que a primeira conexão com uma placa (ou com um endereço novo dela) fez e o que falta perguntar."""

    host_confirmado: bool  # a impressão digital foi confirmada agora
    chave_instalada: bool | None  # True: instalada agora; False: já estava; None: não foi instalada
    sem_a_chave: bool  # o usuário digitou a senha e não quis a chave do aplicativo na placa
    senha_padrao: bool  # entrou com a senha padrão da imagem (temppwd)
    perguntar_relogio: bool  # a placa ainda não disse se o relógio é acertado a cada conexão
    aviso_do_cofre: str = ""  # o cofre do sistema não guardou a senha (o motivo)


@dataclass
class _Tentativa:
    """Uma conexão pedida: o destino (``None`` no simulador), a placa da lista, se houver, e o que o usuário disse."""

    destino: Destino | None
    placa: PlacaVista | None = None
    senha: str | None = field(default=None, repr=False)
    senha_do_salto: str | None = field(default=None, repr=False)
    guardar_senha: bool = False
    instalar_chave: bool | None = None  # a escolha na página da senha (None: não passou por ela)
    host_confirmado: bool = False
    pedida_pelo_usuario: bool = True
    confiaveis: frozenset[str] = frozenset()  # as impressões das placas conhecidas (aceitas sem perguntar)
    sem_chave: frozenset[str] = frozenset()  # os nºs de série das placas em que o usuário não quis a chave
    cenario: str = "normal"  # o do simulador (destino None)

    @property
    def para(self) -> Destino:
        """O destino de uma conexão pela rede (o simulador não chega aqui)."""
        assert self.destino is not None
        return self.destino


@dataclass
class _Sessao:
    """Uma placa conectada: o cliente do agente e o que fecha a conexão."""

    tentativa: _Tentativa
    cliente: ClienteDoAgente
    conexao: ConexaoSSH | None = None
    simulador: ServidorDoSimulador | None = None
    impressao: str | None = None
    quedas: int = 0

    @property
    def rede(self) -> ConexaoSSH:
        """A conexão SSH, para o que só se faz com ela (a queda e o reinício)."""
        assert self.conexao is not None
        return self.conexao


@dataclass(frozen=True)
class _Aberta:
    """O que a conexão devolve à thread da interface."""

    cliente: ClienteDoAgente
    estado: EstadoDaPlaca
    conexao: ConexaoSSH | None = None
    simulador: ServidorDoSimulador | None = None
    impressao: str | None = None
    autenticada_com: str | None = None
    chave_instalada: bool | None = None
    aviso_do_cofre: str = ""
    senha: str | None = field(default=None, repr=False)


def _responder(futuro: asyncio.Future, valor: Any) -> None:
    """Na thread do laço: a resposta do usuário ao futuro que a corrotina espera (se ela ainda espera)."""
    if not futuro.done():
        futuro.set_result(valor)


class ConexaoDaPlaca(QObject):
    """A placa da Aquisição. ``mudou`` sai a cada mudança do estado da conexão (e do enlace, da primeira conexão);
    ``placasMudaram``, a cada busca que terminou (e quando a placa conectada muda, que a lista marca)."""

    mudou = Signal()
    placasMudaram = Signal()
    relogioRespondido = Signal(bool)  # a resposta da primeira conexão (acertar a cada conexão?)
    _pediuConfirmacao = Signal(object, str, object)  # do laço: (destino, impressão, futuro)
    _caiu = Signal(object, str)  # do laço: (conexão, motivo)
    reiniciou = Signal()  # a placa voltou do reinício esperado (o boot novo)
    desligou = Signal()  # a placa desligada sumiu da rede: pode tirar da tomada
    quedaNaoVeio = Signal(str)  # a queda esperada (o motivo) não veio, ou não terminou

    def __init__(
        self,
        servico: ServicoDaPlaca,
        *,
        descoberta: Descoberta | None = None,
        pasta: Path | None = None,
        cofre: Any = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.servico = servico
        self.registro = RegistroDeAtividade()
        self._pasta = pasta if pasta is not None else preferencias.pasta_da_placa()
        # Criada no laço, na primeira busca (o asyncssh fica fora da partida); os testes põem uma com fontes falsas.
        self.descoberta = descoberta
        self._cofre = cofre
        self._chave = self._hosts = None  # idem, na primeira conexão
        self.estado = "desconectada"
        self.destino: Destino | None = None
        self.placa: PlacaVista | None = None
        self.motivo = ""
        self.impressao_pedida: str | None = None
        self.destino_pedido: Destino | None = None
        self.bloqueio: ChaveDoHostTrocada | None = None
        self.estado_da_placa: EstadoDaPlaca | None = None
        self.enlace: Enlace | None = None
        self.medindo_enlace = False
        self.erro_do_enlace = ""
        self.autenticada_com: str | None = None
        self.primeira_conexao: PrimeiraConexao | None = None
        self.conectada_em: float | None = None
        self.sessoes = 0  # quantas conexões deram certo (a saúde vê uma nova)
        self.queda_esperada: str | None = None  # QUEDAS_ESPERADAS: o reinício ou o desligamento pedido
        self.reinicios = 0  # os reinícios esperados que voltaram (a saúde lê de novo)
        self.desligada = False  # a última conexão acabou com a placa desligada
        self.aviso_do_desligamento = ""  # pelo salto: não deu para ver a placa sumir
        self._boot_antes_da_queda: str | None = None
        self.placas: list[PlacaVista] = []
        self.falhas_da_busca: list[str] = []
        self.sem_a_biblioteca = False  # o Python sem o asyncssh (o código rodado sem a parte placa)
        self.procurando = False
        self.encerrada = False
        self._tentativa: _Tentativa | None = None
        self._sessao: _Sessao | None = None
        self._chamada_de_conexao: Chamada | None = None
        self._chamada_do_enlace: Chamada | None = None
        self._chamada_de_reconexao: Chamada | None = None
        self._futuro_da_confirmacao: asyncio.Future | None = None
        self._procurar_sempre = False
        self._busca = QTimer(self)
        self._busca.setSingleShot(True)
        self._busca.timeout.connect(self.procurar)
        self._prazo_da_queda = QTimer(self)
        self._prazo_da_queda.setSingleShot(True)
        self._prazo_da_queda.timeout.connect(self._a_queda_nao_veio)
        self._pediuConfirmacao.connect(self._ao_pedir_confirmacao)
        self._caiu.connect(self._ao_cair)

    # ------------------------------------------------------------------ o que a interface lê

    @property
    def conectada(self) -> bool:
        return self.estado == "conectada"

    @property
    def simulada(self) -> bool:
        return self._sessao is not None and self._sessao.simulador is not None

    @property
    def cenario(self) -> str | None:
        """O cenário do simulador conectado (ou a caminho); ``None`` numa placa de verdade, ou sem conexão."""
        t = self._tentativa if self._sessao is None else self._sessao.tentativa
        return t.cenario if t is not None and t.destino is None else None

    @property
    def tipo_do_caminho(self) -> str | None:
        """``usb``, ``lan``, ``wan`` ou ``simulador`` (o da placa da lista; ``None`` num destino digitado)."""
        t = self._tentativa if self._sessao is None else self._sessao.tentativa
        if t is None:
            return None
        if t.destino is None:
            return "simulador"
        caminho = _caminho_de(t.placa, t.destino)
        return caminho.tipo if caminho is not None else None

    @property
    def detalhe_do_caminho(self) -> str:
        """ "USB (ECM)", "beaglebone.local (mDNS)", "neste computador"; vazio num destino digitado."""
        t = self._tentativa if self._sessao is None else self._sessao.tentativa
        caminho = _caminho_de(t.placa, t.destino) if t is not None else None
        return caminho.detalhe if caminho is not None else ""

    @property
    def pedida_pelo_usuario(self) -> bool:
        """A conexão em andamento (ou a última) foi pedida agora pelo usuário (e não é uma reconexão sozinha)."""
        return self._tentativa is not None and self._tentativa.pedida_pelo_usuario

    @property
    def quedas(self) -> int:
        """Quantas vezes a conexão de agora caiu (e voltou)."""
        return self._sessao.quedas if self._sessao is not None else 0

    @property
    def alvo_do_pedido(self) -> Destino:
        """De quem é a senha ou a impressão digital pedida: o salto, ou a placa (só com um pedido à espera)."""
        destino = self.destino_pedido or self.destino
        assert destino is not None
        return destino

    @property
    def conexao_ssh(self) -> ConexaoSSH | None:
        """A conexão SSH com a placa conectada (``None`` no simulador e sem placa)."""
        return self._sessao.conexao if self._sessao is not None else None

    @property
    def cliente(self) -> ClienteDoAgente | None:
        return self._sessao.cliente if self._sessao is not None else None

    def senha_da_placa(self) -> str | None:
        """A senha do usuário da placa que esta sessão conhece (a digitada para conectar, ou a do cofre que entrou);
        ``None`` se ela entrou só com a chave. Só na memória, enquanto a placa está conectada."""
        conexao = self.conexao_ssh
        return conexao.senha if conexao is not None else None

    def cofre(self):
        """O cofre de senhas do sistema (criado na primeira vez, na thread do laço: o keyring fica fora da partida)."""
        if self._cofre is None:
            from sh_placa.chaves import CofreDeSenhas

            self._cofre = CofreDeSenhas()
        return self._cofre

    def e_a_conectada(self, placa: PlacaVista) -> bool:
        """``placa`` (da lista) é a que está conectada (ou reconectando)?"""
        sessao = self._sessao
        if sessao is None or self.estado not in ("conectada", "reconectando"):
            return False
        if (sessao.simulador is not None) != (placa.estado == "simulador"):
            return False  # o simulador e as placas de verdade nunca são a mesma
        if sessao.simulador is not None:
            return True
        serie = self.estado_da_placa.serie if self.estado_da_placa is not None else None
        if serie and placa.serie == serie:
            return True
        destino = sessao.tentativa.destino
        return any(c.destino == destino for c in placa.caminhos)

    # ------------------------------------------------------------------ a busca

    def procurar(self) -> Chamada | None:
        """Uma busca agora (nada, se já há uma rodando). A lista nova chega em :attr:`placas`."""
        self._busca.stop()
        if self.procurando or self.encerrada:
            return None
        self.procurando = True
        conhecidas = preferencias.placas_conhecidas()
        return self.servico.chamar("procurar as placas", self._varrer, conhecidas, ao_terminar=self._varreu)

    def procurar_sempre(self, ligado: bool) -> None:
        """Busca de tempos em tempos (enquanto a área está à vista), a primeira já."""
        self._procurar_sempre = ligado
        if not ligado:
            self._busca.stop()
        elif not self.procurando:
            self.procurar()

    async def _varrer(self, conhecidas) -> tuple[list[PlacaVista], list[str]]:
        if self.descoberta is None:
            exigir_a_biblioteca_da_placa()
            from sh_placa.descoberta import Descoberta

            self.descoberta = Descoberta()
        placas = await self.descoberta.varrer(conhecidas)
        return placas, list(self.descoberta.falhas)

    def _varreu(self, chamada: Chamada) -> None:
        self.procurando = False
        if chamada.estado == "concluida":
            self.placas, self.falhas_da_busca = chamada.resultado
        elif chamada.estado == "falhou":
            self.falhas_da_busca = [chamada.erro]
        self.sem_a_biblioteca = isinstance(chamada.excecao, SemABibliotecaDaPlaca)
        self.placasMudaram.emit()
        if self.sem_a_biblioteca:
            return  # sem o asyncssh, procurar de novo dá no mesmo: o aviso fica até reabrir
        if self._procurar_sempre and not self.encerrada:
            self._busca.start(INTERVALO_DA_BUSCA_CONECTADA_MS if self._sessao is not None else INTERVALO_DA_BUSCA_MS)

    # ------------------------------------------------------------------ conectar

    def conectar(
        self, placa: PlacaVista | None = None, destino: Destino | None = None, cenario: str | None = None
    ) -> None:
        """Conecta à ``placa`` da lista (pelo melhor caminho dela, ou por ``destino``, um dos caminhos dela) ou a um
        ``destino`` digitado. Uma placa conectada antes é desconectada; a mesma, já conectada, fica como está. No
        simulador, ``cenario`` (lembrado; sem ele, o último escolhido)."""
        if self.encerrada:
            return
        if placa is not None and placa.estado == "simulador":
            alvo = None
            if cenario is not None:
                preferencias.mudar_cenario_do_simulador(cenario)
        else:
            alvo = (
                destino
                if destino is not None
                else (placa.melhor.destino if placa is not None and placa.melhor else None)
            )
            if alvo is None:
                raise ValueError("conectar: sem um endereço (a placa não tem um caminho pela rede)")
        cenario = cenario or preferencias.cenario_do_simulador()

        def a_mesma(t: _Tentativa) -> bool:
            return t.destino == alvo and (alvo is not None or t.cenario == cenario)

        if (
            self._sessao is not None
            and self.estado in ("conectada", "reconectando")
            and a_mesma(self._sessao.tentativa)
            and (alvo is not None or self.simulada)
        ):
            return
        if (
            self._tentativa is not None
            and self._sessao is None
            and self.estado in ("conectando", *ESPERANDO_O_USUARIO)
            and a_mesma(self._tentativa)
        ):
            return  # a mesma conexão já está a caminho (um clique duplo)
        self._largar()
        conhecidas = preferencias.placas_conhecidas()
        confiaveis = frozenset(p.impressao for p in conhecidas if p.impressao)
        sem_chave = frozenset(p.serie for p in conhecidas if p.instalar_chave is False)
        self._comecar(_Tentativa(alvo, placa, confiaveis=confiaveis, sem_chave=sem_chave, cenario=cenario))

    def trocar_cenario(self, cenario: str) -> None:
        """Outro cenário no simulador: lembrado e, com o simulador conectado (ou a caminho), uma placa simulada nova
        nele (a de antes é fechada e apagada)."""
        preferencias.mudar_cenario_do_simulador(cenario)
        t = self._tentativa if self._sessao is None else self._sessao.tentativa
        if t is None or t.destino is not None or self.estado == "desconectada" or t.cenario == cenario:
            return
        self._largar()
        self._comecar(replace(t, cenario=cenario, pedida_pelo_usuario=True))

    def informar_senha(self, senha: str, *, guardar: bool = False, instalar_chave: bool = True) -> None:
        """A senha que o usuário digitou (no estado ``pedir_senha``) para :attr:`destino_pedido` (a placa ou o
        salto): conecta de novo com ela. ``instalar_chave`` põe a chave do aplicativo na placa logo depois (as
        próximas conexões não pedem a senha); ``guardar`` leva a senha para o cofre do sistema."""
        t = self._tentativa
        if self.estado != "pedir_senha" or t is None:
            return
        if self.destino_pedido is not None and t.destino is not None and self.destino_pedido == t.destino.salto:
            t = replace(t, senha_do_salto=senha)
        else:
            t = replace(t, senha=senha, instalar_chave=instalar_chave)
        self._comecar(replace(t, guardar_senha=guardar or t.guardar_senha))

    def confirmar_host(self, sim: bool) -> None:
        """A resposta à impressão digital (no estado ``confirmar_host``)."""
        futuro, self._futuro_da_confirmacao = self._futuro_da_confirmacao, None
        if self.estado != "confirmar_host" or futuro is None:
            return
        if self._tentativa is not None:
            self._tentativa.host_confirmado = sim
        self.servico.laco.agendar(_responder, futuro, sim)
        self.impressao_pedida = self.destino_pedido = None
        self._mudar("conectando" if sim else "desconectada")

    def cancelar(self) -> None:
        """Desiste da conexão em andamento (ou da pergunta pendente)."""
        if self.estado in ("conectando", "confirmar_host", "pedir_senha", "bloqueada", "falhou"):
            self._largar()
            self._mudar("desconectada")

    def tentar_de_novo(self) -> None:
        """A mesma conexão de antes (depois de uma falha, ou de esquecer a chave de host)."""
        t = self._tentativa
        if t is not None and self.estado in ("falhou", "bloqueada", "desconectada"):
            self._largar()
            self._comecar(replace(t, host_confirmado=False, pedida_pelo_usuario=True))

    def _comecar(self, tentativa: _Tentativa) -> None:
        self._tentativa = tentativa
        self.destino = tentativa.destino
        self.placa = tentativa.placa
        self.motivo = ""
        self.bloqueio = None
        self.impressao_pedida = self.destino_pedido = None
        self.primeira_conexao = None
        self.desligada, self.aviso_do_desligamento = False, ""
        self._mudar("conectando")
        if tentativa.destino is None:
            self._chamada_de_conexao = self.servico.chamar(
                "conectar ao simulador", self._abrir_simulador, tentativa, ao_terminar=self._abriu
            )
        else:
            self._chamada_de_conexao = self.servico.chamar(
                f"conectar a {tentativa.destino}", self._abrir_ssh, tentativa, ao_terminar=self._abriu
            )

    async def _abrir_ssh(self, t: _Tentativa) -> _Aberta:
        """Na thread do laço: a conexão, a chave do aplicativo (se o usuário quis), o ``estado`` do agente e a
        impressão fixada. Uma falha depois de conectar fecha a conexão."""
        exigir_a_biblioteca_da_placa()
        from sh_placa.agente import TransporteSSH
        from sh_placa.chaves import ChaveDoAplicativo, HostsConhecidos
        from sh_placa.conexao import ConexaoSSH

        if self._chave is None:
            self._chave = ChaveDoAplicativo(self._pasta)
        if self._hosts is None:
            self._hosts = HostsConhecidos(self._pasta / "known_hosts")
        self.cofre()
        conexao = ConexaoSSH(
            t.para,
            chave=self._chave,
            hosts=self._hosts,
            registro=self.registro,
            senha=t.senha,
            senha_do_salto=t.senha_do_salto,
            confirmar_host=lambda d, i: self._confirmar_no_laco(t, d, i),
        )
        conexao.ao_cair = lambda motivo: self._caiu_no_laco(conexao, motivo)
        await self._conectar_com_o_cofre(conexao, t)
        try:
            com_senha = conexao.autenticada_com == "senha"
            chave_instalada = await conexao.instalar_chave() if com_senha and t.instalar_chave else None
            cliente = ClienteDoAgente(TransporteSSH(conexao))
            estado = await cliente.saude()
            if com_senha and t.instalar_chave is None and estado.serie not in t.sem_chave:
                chave_instalada = await self._instalar_com_o_cofre(conexao, t)
            fixada = self._hosts.chave_de(t.para.host, t.para.porta)
            avisos = []
            for destino, senha in ((t.destino, t.senha), (t.para.salto, t.senha_do_salto)):
                if t.guardar_senha and destino is not None and senha is not None:
                    try:
                        await asyncio.to_thread(self._cofre.guardar, destino.conta, senha)
                    except ErroDaPlaca as e:
                        avisos.append(str(e))
            aviso = " ".join(avisos)
        except BaseException:
            await conexao.fechar()
            raise
        return _Aberta(
            cliente,
            estado,
            conexao=conexao,
            impressao=fixada.get_fingerprint() if fixada else None,
            autenticada_com=conexao.autenticada_com,
            chave_instalada=chave_instalada,
            aviso_do_cofre=aviso,
            senha=t.senha,
        )

    async def _instalar_com_o_cofre(self, conexao: ConexaoSSH, t: _Tentativa) -> bool | None:
        """Entrou com a senha do cofre: a chave do aplicativo não está na placa (regravada, ou a chave foi refeita), e
        sem isto ela entraria com a senha para sempre. Uma falha aqui só vai para o registro: a conexão já funciona.
        ``True`` se instalou agora; ``None`` se não deu ou se ela já estava (não há o que contar ao usuário)."""
        try:
            return await conexao.instalar_chave() or None
        except ErroDeConexao:
            raise
        except ErroDaPlaca as e:
            self._fato(t.para, str(e))
            return None

    async def _conectar_com_o_cofre(self, conexao: ConexaoSSH, t: _Tentativa) -> None:
        """Conecta; se a placa (ou o salto) recusar a chave do aplicativo e não houver senha para ela, tenta a do
        cofre do sistema, uma vez por conta. Sem senha no cofre, o erro sobe (a interface pergunta)."""
        tentadas: set[str] = set()
        while True:
            try:
                await conexao.conectar()
                return
            except ErroDeAutenticacao as e:
                alvo = e.destino
                do_salto = alvo is not None and alvo == t.para.salto
                if alvo is None or alvo.conta in tentadas or (t.senha_do_salto if do_salto else t.senha) is not None:
                    raise
                tentadas.add(alvo.conta)
                senha = await asyncio.to_thread(self._cofre.senha, alvo.conta)
                if senha is None:
                    raise
                self._fato(alvo, "a chave do aplicativo não foi aceita: tentando a senha do cofre do sistema")
                if do_salto:
                    conexao.senha_do_salto = senha
                else:
                    conexao.senha = senha

    async def _abrir_simulador(self, t: _Tentativa) -> _Aberta:
        """Na thread do laço: a placa simulada no cenário pedido (montada numa pasta temporária, com as capturas), o
        servidor SSH dela e a conexão, com a chave dele. A senha da conexão é a do sudo dela (o acerto do relógio não
        pergunta); pelo SSH, ele só aceita a chave. Uma falha no caminho fecha e apaga o que abriu."""
        exigir_a_biblioteca_da_placa()
        from sh_placa.agente import TransporteSSH
        from sh_placa.conexao import ConexaoSSH
        from sh_placa.servidor_do_simulador import ServidorDoSimulador

        servidor = await asyncio.to_thread(ServidorDoSimulador, None, t.cenario)
        conexao = None
        try:
            await servidor.iniciar()
            chave, hosts = await asyncio.to_thread(servidor.acesso)
            conexao = ConexaoSSH(
                servidor.destino, chave=chave, hosts=hosts, registro=self.registro, senha=servidor.senha_do_sudo
            )
            conexao.ao_cair = lambda motivo: self._caiu_no_laco(conexao, motivo)
            await conexao.conectar()
            cliente = ClienteDoAgente(TransporteSSH(conexao))
            estado = await cliente.saude()
        except BaseException:
            if conexao is not None:
                await conexao.fechar()
            await servidor.fechar()
            raise
        return _Aberta(cliente, estado, conexao=conexao, simulador=servidor, autenticada_com=conexao.autenticada_com)

    async def _confirmar_no_laco(self, t: _Tentativa, destino: Destino, impressao: str) -> bool:
        """O ``confirmar_host`` da conexão: a chave de uma placa conhecida passa direto (é a mesma placa, por outro
        endereço, e a conexão de verdade confere que ela tem a chave privada); outra espera o usuário."""
        if impressao in t.confiaveis:
            self._fato(destino, f"a chave de host ({impressao}) é a de uma placa conhecida: aceita sem perguntar")
            return True
        futuro = asyncio.get_running_loop().create_future()
        if not isValid(self):
            return False
        try:
            self._pediuConfirmacao.emit(destino, impressao, futuro)
        except RuntimeError:  # apagado entre o isValid e o emit (a janela fechou)
            return False
        return await futuro

    def _fato(self, destino: Destino, descricao: str) -> None:
        self.registro.registrar(Entrada(time.time(), destino.conta, "conexao", descricao))

    def _ao_pedir_confirmacao(self, destino: Destino, impressao: str, futuro: asyncio.Future) -> None:
        if self.estado != "conectando" or self._chamada_de_conexao is None:
            self.servico.laco.agendar(_responder, futuro, False)  # uma tentativa que já foi largada
            return
        self._futuro_da_confirmacao = futuro
        self.impressao_pedida, self.destino_pedido = impressao, destino
        self._mudar("confirmar_host")

    def _nao_abriu(self, chamada: Chamada, t: _Tentativa) -> None:
        """A conexão falhou: a placa de outra impressão digital bloqueia, a senha é pedida, e o resto é o motivo."""
        e = chamada.excecao
        if isinstance(e, ChaveDoHostTrocada):
            self.bloqueio, self.motivo = e, str(e)
            self._mudar("bloqueada")
        elif isinstance(e, HostNaoConfirmado):
            self._mudar("desconectada")
        elif isinstance(e, ErroDeAutenticacao):
            self.destino_pedido = e.destino or t.destino
            do_salto = t.para.salto is not None and self.destino_pedido == t.para.salto
            digitada = t.senha_do_salto if do_salto else t.senha
            if not e.senha_recusada:
                self.motivo = ""
            elif digitada is not None:
                self.motivo = self.tr("A senha foi recusada.")
            else:
                self.motivo = self.tr("A senha guardada no cofre do sistema foi recusada.")
            self._mudar("pedir_senha")
        else:
            self.motivo = chamada.erro
            self._mudar("falhou")

    def _abriu(self, chamada: Chamada) -> None:
        if chamada is not self._chamada_de_conexao:
            if chamada.estado == "concluida":  # largada no caminho: fecha o que abriu
                self._fechar_em_segundo_plano(_sessao_de(chamada.resultado, self._tentativa or _Tentativa(None)))
            return
        self._chamada_de_conexao = None
        t = self._tentativa
        assert t is not None  # a da chamada que acaba de terminar
        if chamada.estado == "cancelada":
            self._mudar("desconectada")
            return
        if chamada.estado == "falhou":
            self._nao_abriu(chamada, t)
            return
        aberta: _Aberta = chamada.resultado
        self._sessao = _sessao_de(aberta, t)
        self.estado_da_placa = aberta.estado
        self.autenticada_com = aberta.autenticada_com
        self.conectada_em = time.time()
        self.sessoes += 1
        self.primeira_conexao = self._lembrar(aberta, t)
        medir = aberta.conexao is not None and aberta.simulador is None  # o simulador é este computador
        self.medindo_enlace = medir  # já à vista de quem espera a placa ficar livre
        self._mudar("conectada")
        self.placasMudaram.emit()  # a lista marca a conectada
        if medir:
            self._medir_enlace()

    def _lembrar(self, aberta: _Aberta, t: _Tentativa) -> PrimeiraConexao | None:
        """A placa nas conhecidas (pelo nº de série da EEPROM) e o resumo da primeira conexão, se houver o que dizer.
        O simulador não é lembrado (ele está sempre na lista)."""
        if aberta.simulador is not None:
            return None
        serie = aberta.estado.serie
        perguntar = False
        if serie:
            todas = preferencias.placas_conhecidas()
            anterior = next((p for p in todas if p.serie == serie), None)
            nome = (
                anterior.nome
                if anterior is not None
                else (
                    t.placa.nome
                    if t.placa is not None and t.placa.conhecida is None and t.placa.nome
                    else aberta.estado.nome_da_placa or serie
                )
            )
            todas = lista_de_conhecidas.lembrar(todas, serie, nome, aberta.impressao, t.para)
            if t.instalar_chave is not None:
                todas = lista_de_conhecidas.definir_chave(todas, serie, t.instalar_chave)
            preferencias.mudar_placas_conhecidas(todas)
            perguntar = todas[0].acertar_relogio is None
        else:
            log.warning("a placa em %s não disse o nº de série: não fica entre as conhecidas", t.destino)
        primeira = PrimeiraConexao(
            host_confirmado=t.host_confirmado,
            chave_instalada=aberta.chave_instalada,
            sem_a_chave=aberta.autenticada_com == "senha" and t.instalar_chave is False,
            senha_padrao=aberta.senha == SENHA_PADRAO_DA_IMAGEM,
            perguntar_relogio=perguntar,
            aviso_do_cofre=aberta.aviso_do_cofre,
        )
        if not (
            primeira.host_confirmado
            or primeira.chave_instalada is not None
            or primeira.sem_a_chave
            or primeira.senha_padrao
            or primeira.perguntar_relogio
            or primeira.aviso_do_cofre
        ):
            return None
        return primeira

    def responder_relogio(self, acertar: bool) -> None:
        """A resposta da primeira conexão: acertar ou não o relógio da placa a cada conexão (lembrada com ela)."""
        serie = self.estado_da_placa.serie if self.estado_da_placa is not None else None
        if serie:
            try:
                preferencias.mudar_placas_conhecidas(
                    lista_de_conhecidas.definir_relogio(preferencias.placas_conhecidas(), serie, acertar)
                )
            except KeyError:
                log.warning("a placa %s não está entre as conhecidas: a resposta do relógio não foi lembrada", serie)
        self.dispensar_primeira_conexao()
        self.relogioRespondido.emit(acertar)

    def dispensar_primeira_conexao(self) -> None:
        """O resumo da primeira conexão foi visto (a pergunta do relógio, sem resposta, volta na próxima)."""
        if self.primeira_conexao is not None:
            self.primeira_conexao = None
            self.mudou.emit()

    def lembrar_acertar_relogio(self) -> bool | None:
        """O que a placa conectada respondeu à pergunta do relógio (``None``: não perguntado, ou sem placa)."""
        serie = self.estado_da_placa.serie if self.estado_da_placa is not None else None
        return next((p.acertar_relogio for p in preferencias.placas_conhecidas() if p.serie == serie), None)

    # ------------------------------------------------------------------ o enlace

    def _medir_enlace(self) -> None:
        sessao = self._sessao
        if sessao is None or sessao.conexao is None:
            return
        self.medindo_enlace, self.erro_do_enlace = True, ""
        self._chamada_do_enlace = self.servico.chamar(
            "medir o enlace", sessao.conexao.medir_enlace, ao_terminar=self._mediu_enlace
        )

    def _mediu_enlace(self, chamada: Chamada) -> None:
        if chamada is not self._chamada_do_enlace:
            return
        self._chamada_do_enlace = None
        self.medindo_enlace = False
        if chamada.estado == "concluida":
            self.enlace = chamada.resultado
        elif chamada.estado == "falhou":
            self.erro_do_enlace = chamada.erro
        self.mudou.emit()

    # ------------------------------------------------------------------ a queda e a volta

    def _caiu_no_laco(self, conexao: ConexaoSSH, motivo: str) -> None:
        if isValid(self):
            try:
                self._caiu.emit(conexao, motivo)
            except RuntimeError:
                pass

    def _ao_cair(self, conexao: ConexaoSSH, motivo: str) -> None:
        sessao = self._sessao
        if sessao is None or sessao.conexao is not conexao or self.estado != "conectada":
            return
        esperada = self.queda_esperada
        self._prazo_da_queda.stop()
        if esperada is None:
            sessao.quedas += 1
        self.motivo = motivo
        if self._chamada_do_enlace is not None:
            self._chamada_do_enlace.cancelar()
            self._chamada_do_enlace, self.medindo_enlace = None, False
        if esperada == "desligamento":
            self._mudar("desligando")
            self._chamada_de_reconexao = self.servico.chamar(
                "esperar a placa desligar", self._esperar_sumir, sessao, ao_terminar=self._sumiu
            )
            return
        self._mudar("reconectando")
        if esperada == "reinicio":
            self._chamada_de_reconexao = self.servico.chamar(
                "esperar a placa reiniciar",
                self._voltar_do_reinicio,
                sessao,
                self._boot_antes_da_queda,
                ao_terminar=self._voltou_do_reinicio,
            )
        else:
            self._chamada_de_reconexao = self.servico.chamar(
                "reconectar", self._reconectar, sessao, ao_terminar=self._reconectou
            )

    def senha_trocada(self, nova: str) -> None:
        """A senha do usuário da placa mudou (a manutenção a trocou): a sessão passa a usar a nova (a reconexão por
        senha, o sudo); a chave do aplicativo continua valendo."""
        if self._tentativa is not None and self._tentativa.senha is not None:
            self._tentativa = replace(self._tentativa, senha=nova)
        sessao = self._sessao
        if sessao is not None and sessao.conexao is not None and sessao.conexao.senha is not None:
            sessao.conexao.senha = nova

    # ------------------------------------------------------------------ a queda esperada (o reinício, o desligamento)

    def esperar(self, motivo: str | None) -> None:
        """Avisa que a próxima queda é esperada (``"reinicio"`` ou ``"desligamento"``, :data:`QUEDAS_ESPERADAS`):
        quem pede chama isto antes de mandar o comando. ``None`` desfaz o aviso (o comando falhou antes)."""
        if motivo is not None and motivo not in QUEDAS_ESPERADAS:
            raise ValueError(f"queda esperada desconhecida: {motivo!r}")
        if motivo is not None and self.estado != "conectada":
            return
        self.queda_esperada = motivo
        self._boot_antes_da_queda = self.estado_da_placa.boot if motivo and self.estado_da_placa else None
        if motivo is None:
            self._prazo_da_queda.stop()
        else:
            self._prazo_da_queda.start(PRAZO_DA_QUEDA_S * 1000)
        self.mudou.emit()

    def _a_queda_nao_veio(self) -> None:
        if self.queda_esperada is None or self.estado != "conectada":
            return
        motivo, self.queda_esperada = self.queda_esperada, None
        self.mudou.emit()
        self.quedaNaoVeio.emit(motivo)

    async def _voltar_do_reinicio(self, sessao: _Sessao, boot_antes: str | None) -> tuple[EstadoDaPlaca, bool]:
        """Espera a placa voltar do reinício, tentando a cada :data:`INTERVALO_DO_REINICIO_S` por até
        :data:`ESPERA_DO_REINICIO_S`: ``(estado, True)``. Vale só a volta com o boot novo (o ``boot_id``); a placa que
        ainda está descendo (o mesmo boot) é largada e esperada de novo, e a que segue no mesmo boot por
        :data:`ESPERA_DO_MESMO_BOOT_S` não reiniciou: ``(estado, False)``. Sem o ``boot_id``, vale a primeira volta."""
        laco = asyncio.get_running_loop()
        fim = laco.time() + ESPERA_DO_REINICIO_S
        mesmo_boot_desde: float | None = None
        ultimo: Exception | None = None
        while laco.time() < fim:
            await asyncio.sleep(INTERVALO_DO_REINICIO_S)
            try:
                await sessao.rede.conectar()
                estado = await sessao.cliente.saude()
            except (ChaveDoHostTrocada, ErroDeAutenticacao, HostNaoConfirmado):
                raise
            except ErroDeConexao as e:
                ultimo, mesmo_boot_desde = e, None
                await sessao.rede.fechar()
                continue
            if boot_antes is None or estado.boot is None or estado.boot != boot_antes:
                return estado, True
            mesmo_boot_desde = laco.time() if mesmo_boot_desde is None else mesmo_boot_desde
            if laco.time() - mesmo_boot_desde >= ESPERA_DO_MESMO_BOOT_S:
                return estado, False
            ultimo = ErroDeConexao("a placa ainda não tinha reiniciado (o mesmo boot)")
            await sessao.rede.fechar()
        raise ErroDeConexao(
            f"a placa não voltou do reinício em {ESPERA_DO_REINICIO_S // 60} min ({ultimo}). "
            "A serial mostra o boot dela (a Manutenção, Resgate)"
        )

    async def _esperar_sumir(self, sessao: _Sessao) -> bool | None:
        """Depois da queda do desligamento, espera a placa sumir: ``True`` quando sumiu, ``False`` se ainda responde
        depois de :data:`ESPERA_DO_DESLIGAMENTO_S`, ``None`` pelo salto (não dá para ver: espera
        :data:`ESPERA_PELO_SALTO_S`). A placa simulada diz que desligou; a de verdade sumiu quando duas tentativas
        seguidas na porta do SSH nem são recusadas (recusar é o kernel ainda de pé)."""
        if sessao.conexao is not None:
            await sessao.conexao.fechar()
        laco = asyncio.get_running_loop()
        fim = laco.time() + ESPERA_DO_DESLIGAMENTO_S
        if sessao.simulador is not None:
            while laco.time() < fim:
                if sessao.simulador.desligada:
                    return True
                await asyncio.sleep(0.2)
            return False
        destino = sessao.tentativa.destino
        if destino is None or destino.salto is not None:
            await asyncio.sleep(ESPERA_PELO_SALTO_S)
            return None
        sem_resposta = 0
        while laco.time() < fim:
            try:
                _, escritor = await asyncio.wait_for(asyncio.open_connection(destino.host, destino.porta), 2.0)
                escritor.close()
                sem_resposta = 0  # o SSH ainda aceita: o sistema não parou
            except ConnectionRefusedError:
                sem_resposta = 0  # o kernel recusa: ainda de pé
            except (TimeoutError, OSError):
                sem_resposta += 1  # a interface sumiu, ou ninguém responde
                if sem_resposta >= 2:
                    return True
            await asyncio.sleep(1.0)
        return False

    def _sumiu(self, chamada: Chamada) -> None:
        if chamada is not self._chamada_de_reconexao:
            return
        self._chamada_de_reconexao = None
        if chamada.estado == "cancelada":
            return
        self._largar()
        if chamada.estado == "concluida" and chamada.resultado is not False:
            self.desligada, self.motivo = True, ""
            self.aviso_do_desligamento = (
                ""
                if chamada.resultado
                else (
                    "A placa está pelo salto: daqui não dá para ver quando ela some. Espere os LEDs dela apagarem antes "
                    "de tirar da tomada."
                )
            )
            self._mudar("desconectada")
            self.desligou.emit()
        else:
            self.motivo = (
                chamada.erro
                if chamada.estado == "falhou"
                else f"a conexão caiu, mas a placa ainda responde depois de {ESPERA_DO_DESLIGAMENTO_S} s: o "
                "desligamento não terminou. Não a tire da tomada ainda"
            )
            self._mudar("falhou")
            self.quedaNaoVeio.emit("desligamento")
        self.placasMudaram.emit()

    async def _reconectar(self, sessao: _Sessao) -> EstadoDaPlaca:
        """Tenta de novo, com esperas crescentes, até ~1 min. A chave de host trocada e a autenticação recusada param
        na hora: nenhuma das duas melhora tentando."""
        ultimo: ErroDaPlaca | None = None
        for espera in ESPERAS_DA_RECONEXAO_S:
            await asyncio.sleep(espera)
            try:
                await sessao.rede.conectar()
                return await sessao.cliente.saude()
            except (ChaveDoHostTrocada, ErroDeAutenticacao, HostNaoConfirmado):
                raise
            except ErroDeConexao as e:
                ultimo = e
                await sessao.rede.fechar()
        total = sum(ESPERAS_DA_RECONEXAO_S)
        raise ErroDeConexao(f"a conexão caiu e não voltou em {total} s ({ultimo})")

    def _voltou_do_reinicio(self, chamada: Chamada) -> None:
        if chamada.estado == "concluida":
            estado, reiniciou = chamada.resultado
            self._reconectou(chamada, estado=estado, reiniciou=reiniciou)
        else:
            self._reconectou(chamada)

    def _voltou(self, estado: EstadoDaPlaca | None, esperava_o_reinicio: bool, reiniciou: bool) -> None:
        self.estado_da_placa = estado
        self.motivo = ""
        if reiniciou:
            self.reinicios += 1
        self._mudar("conectada")
        if reiniciou:
            self.reiniciou.emit()
        elif esperava_o_reinicio:
            self.quedaNaoVeio.emit("reinicio")  # voltou no mesmo boot: a placa não reiniciou

    def _reconectou(
        self, chamada: Chamada, *, estado: EstadoDaPlaca | None = None, reiniciou: bool | None = None
    ) -> None:
        """A volta da queda (``reiniciou``: ``None`` na queda do cabo; no reinício esperado, se o boot é novo)."""
        if chamada is not self._chamada_de_reconexao:
            return
        self._chamada_de_reconexao = None
        if chamada.estado == "cancelada":
            return
        reinicio, self.queda_esperada = self.queda_esperada == "reinicio", None
        if chamada.estado == "concluida":
            self._voltou(estado if estado is not None else chamada.resultado, reinicio, bool(reiniciou))
            return
        sessao, self._sessao = self._sessao, None
        if sessao is not None:
            self._fechar_em_segundo_plano(sessao)
        e = chamada.excecao
        if isinstance(e, ChaveDoHostTrocada):
            self.bloqueio, self.motivo = e, str(e)
            if self._tentativa is not None:
                self._tentativa = replace(self._tentativa, pedida_pelo_usuario=False)
            self._mudar("bloqueada")
        else:
            self.motivo = chamada.erro
            self._mudar("falhou")
        if reinicio:
            self.quedaNaoVeio.emit("reinicio")
        self.placasMudaram.emit()

    # ------------------------------------------------------------------ desconectar

    def desconectar(self) -> None:
        if self.estado == "desconectada" and self._sessao is None:
            return
        self._largar()
        self._mudar("desconectada")
        self.placasMudaram.emit()

    def esquecer_chave_do_host(self) -> Chamada | None:
        """Depois do bloqueio, numa placa regravada: esquece a chave antiga do endereço e conecta de novo (a
        impressão nova aparece para conferir; a placa conhecida com a chave antiga não a aceita sozinha)."""
        if self.estado != "bloqueada" or self.bloqueio is None:
            return None
        destino = self.bloqueio.destino
        return self.servico.chamar(
            "esquecer a chave de host", self._esquecer_no_laco, destino, ao_terminar=lambda _c: self.tentar_de_novo()
        )

    async def _esquecer_no_laco(self, destino: Destino) -> bool:
        if self._hosts is None:
            from sh_placa.chaves import HostsConhecidos

            self._hosts = HostsConhecidos(self._pasta / "known_hosts")
        esquecida = await asyncio.to_thread(self._hosts.esquecer, destino.host, destino.porta)
        if esquecida:
            self._fato(destino, "a chave de host antiga foi esquecida, a pedido do usuário")
        return esquecida

    def esquecer_placa(self, serie: str) -> None:
        """Tira a placa das conhecidas (o nome, os endereços, a resposta do relógio). As chaves de host ficam: uma
        placa conhecida de novo pelo mesmo endereço tem de apresentar a mesma."""
        preferencias.mudar_placas_conhecidas(lista_de_conhecidas.esquecer(preferencias.placas_conhecidas(), serie))
        self.procurar()

    def encerrar(self, espera_s: float = ESPERA_AO_ENCERRAR_S) -> None:
        """Ao fechar a janela: fecha a conexão (e para o simulador e apaga a pasta dele) antes de o laço parar."""
        self.encerrada = True
        self._busca.stop()
        sessao = self._sessao
        self._largar(fechar=False)
        if sessao is not None and self.servico.laco.rodando:
            try:
                self.servico.laco.submeter(_fechar_sessao, sessao).resultado(espera_s)
            except Exception as e:  # o fim da janela segue; o laço para logo depois
                log.warning("a conexão com a placa não fechou direito ao sair: %s", e)

    def _largar(self, fechar: bool = True) -> None:
        """Larga o que está em andamento (a conexão, a reconexão, o enlace, a pergunta) e fecha a sessão."""
        futuro, self._futuro_da_confirmacao = self._futuro_da_confirmacao, None
        if futuro is not None:
            self.servico.laco.agendar(_responder, futuro, False)
        for nome in ("_chamada_de_conexao", "_chamada_do_enlace", "_chamada_de_reconexao"):
            chamada = getattr(self, nome)
            setattr(self, nome, None)
            if chamada is not None:
                chamada.cancelar()
        sessao, self._sessao = self._sessao, None
        if sessao is not None and fechar:
            self._fechar_em_segundo_plano(sessao)
        self._prazo_da_queda.stop()
        self.queda_esperada = self._boot_antes_da_queda = None
        self.estado_da_placa = self.enlace = self.autenticada_com = self.conectada_em = None
        self.impressao_pedida = self.destino_pedido = None
        self.medindo_enlace, self.erro_do_enlace = False, ""
        self.primeira_conexao = None

    def _fechar_em_segundo_plano(self, sessao: _Sessao | None) -> None:
        if sessao is not None and not self.servico.encerrado:
            self.servico.chamar("desconectar", _fechar_sessao, sessao)

    def _mudar(self, estado: str) -> None:
        if estado not in ESTADOS:
            raise ValueError(f"estado desconhecido: {estado!r}")
        self.estado = estado
        self.mudou.emit()


async def _fechar_sessao(sessao: _Sessao) -> None:
    if sessao.conexao is not None:
        await sessao.conexao.fechar()
    if sessao.simulador is not None:
        await sessao.simulador.fechar()


def _sessao_de(aberta: _Aberta, tentativa: _Tentativa) -> _Sessao:
    return _Sessao(tentativa, aberta.cliente, aberta.conexao, aberta.simulador, aberta.impressao)


def _caminho_de(placa: PlacaVista | None, destino: Destino | None):
    """O caminho da placa da lista que leva a ``destino`` (o simulador: o dele)."""
    if placa is None:
        return None
    return next((c for c in placa.caminhos if c.destino == destino), None)
