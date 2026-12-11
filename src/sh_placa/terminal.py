"""O terminal da placa (docs/gui-plan.md, 11.8; a F3.8): um shell interativo num PTY sobre a conexão SSH, em bytes,
gravado como o ``lab ssh`` grava (o ``script -a``: a saída do terminal, acrescentada ao ``$DIA/terminal_bbb.txt``).
Sem Qt: a interface pinta (``componentes/terminal.py``, com o ``pyte``) e manda as teclas.

**Na thread do laço:** :meth:`SessaoDeTerminal.rodar` lê a saída até o shell terminar (ou a conexão cair) e a entrega
a ``ao_receber(bytes)``, que roda no laço (a interface a leva para a thread dela por um sinal). :meth:`escrever` e
:meth:`redimensionar` também são do laço: a interface os agenda (``LacoAsyncio.agendar``).

**O registro de atividade** diz que um terminal abriu e fechou (e onde ficou gravado); os comandos que a pessoa
digita são dela, e ficam na gravação.

**O terminal do sistema** (:func:`argumentos_do_ssh`): o ``ssh`` com a chave e o ``known_hosts`` do aplicativo, para
entrar na placa sem a senha e sem a pergunta da impressão digital, já respondida na primeira conexão.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from .registro import Entrada

if TYPE_CHECKING:
    from .conexao import ConexaoSSH
    from .destino import Destino

log = logging.getLogger(__name__)

TIPO_DO_TERMINAL = "xterm-256color"
BLOCO = 64 * 1024
ESPERA_DO_CODIGO_S = 5.0


def cabecalho_da_gravacao(conta: str, colunas: int, linhas: int, quando: float | None = None) -> bytes:
    """A linha que separa as sessões no arquivo da gravação (o ``script`` escreveria "Script started on …")."""
    quando = time.time() if quando is None else quando
    data = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(quando))
    return f"\n--- terminal da placa {conta}, aberto em {data} ({colunas}×{linhas}, SH-Analyzer) ---\n".encode()


def argumentos_do_ssh(
    destino: Destino, chave: Path | None, known_hosts: Path, plataforma: str = sys.platform
) -> list[str]:
    """O ``ssh`` para a placa em ``destino`` (com o salto, se houver), com a chave do aplicativo (se ela existe: sem
    ela, o ``ssh`` pede a senha) e o ``known_hosts`` dele."""
    opcoes = []
    if chave is not None and chave.exists():
        opcoes += ["-i", str(chave), "-o", "IdentitiesOnly=yes"]
    arquivo = str(known_hosts)
    opcoes += ["-o", "UserKnownHostsFile=" + (f'"{arquivo}"' if any(c.isspace() for c in arquivo) else arquivo)]
    argumentos = ["ssh", *opcoes]
    if destino.salto is not None:
        s = destino.salto
        salto = ["ssh", *opcoes, "-p", str(s.porta), "-W", "%h:%p", f"{s.usuario}@{s.host}"]
        juntar = subprocess.list2cmdline if plataforma == "win32" else shlex.join
        argumentos += ["-o", "ProxyCommand=" + juntar(salto)]
    if destino.porta != 22:
        argumentos += ["-p", str(destino.porta)]
    return [*argumentos, f"{destino.usuario}@{destino.host}"]


class SessaoDeTerminal:
    """Um terminal na placa. ``ao_receber(bytes)`` a cada pedaço da saída; ``gravacao``: o arquivo em que a saída é
    acrescentada (``None``: sem gravar)."""

    def __init__(
        self,
        conexao: ConexaoSSH,
        colunas: int,
        linhas: int,
        *,
        ao_receber: Callable[[bytes], object],
        gravacao: Path | None = None,
        tipo: str = TIPO_DO_TERMINAL,
        entrada_inicial: bytes = b"",
    ):
        self.conexao, self.colunas, self.linhas, self.tipo = conexao, colunas, linhas, tipo
        self.ao_receber, self.gravacao = ao_receber, gravacao
        self.entrada_inicial = entrada_inicial  # o que o shell recebe assim que abre (a linha de uma rotina)
        self._processo = None
        self._fechado_aqui = False
        self.codigo: int | None = None

    def _fato(self, descricao: str) -> None:
        self.conexao.registro.registrar(Entrada(time.time(), self.conexao.destino.conta, "conexao", descricao))

    async def rodar(self) -> int | None:
        """Abre o shell e lê até ele terminar; devolve o código de saída (``None``: a conexão caiu, ou o terminal foi
        fechado na interface)."""
        pedido = (self.colunas, self.linhas)
        self._processo = await self.conexao.abrir_terminal(*pedido, self.tipo)
        if self._fechado_aqui:  # fechado na interface enquanto abria
            self._fechar_processo()
        elif (self.colunas, self.linhas) != pedido:  # a tela mudou de tamanho enquanto abria
            self.redimensionar(self.colunas, self.linhas)
        if self.entrada_inicial and not self._fechado_aqui:
            self.escrever(self.entrada_inicial)  # o PTY guarda até o shell ler: chega depois do prompt
        arquivo = self._abrir_a_gravacao()
        onde = f", gravado em {self.gravacao}" if arquivo is not None else ""
        self._fato(f"terminal aberto ({self.tipo}, {self.colunas}×{self.linhas}){onde}")
        try:
            import asyncssh

            while True:
                try:
                    dados = await self._processo.stdout.read(BLOCO)
                except (asyncssh.Error, OSError):
                    break  # a conexão caiu: o fim do terminal
                if not dados:
                    break
                if arquivo is not None:
                    arquivo.write(dados)
                    arquivo.flush()
                self.ao_receber(dados)
            # O código chega depois do fim da saída no OpenSSH (o EOF, o exit-status e o close, nessa ordem).
            with contextlib.suppress(asyncio.TimeoutError, asyncssh.Error, OSError):
                await asyncio.wait_for(self._processo.wait_closed(), ESPERA_DO_CODIGO_S)
            self.codigo = self._processo.exit_status
        finally:
            if arquivo is not None:
                arquivo.close()
            self._fechar_processo()
            self._fato(f"terminal fechado {self._como_fechou()}")
        return self.codigo

    def _abrir_a_gravacao(self) -> BinaryIO | None:
        """O arquivo da gravação com o cabeçalho (``None``: sem ela, ou a pasta não deixou)."""
        if self.gravacao is None:
            return None
        try:
            self.gravacao.parent.mkdir(parents=True, exist_ok=True)
            arquivo = self.gravacao.open("ab")
            arquivo.write(cabecalho_da_gravacao(self.conexao.destino.conta, self.colunas, self.linhas))
        except OSError as e:
            log.warning("o terminal não vai ser gravado em %s: %s", self.gravacao, e)
            return None
        return arquivo

    def _como_fechou(self) -> str:
        if self._fechado_aqui:
            return "na interface"
        if self.codigo is not None:
            return f"(o shell saiu com o código {self.codigo})"
        return "(a conexão caiu antes do fim do shell)"

    def escrever(self, dados: bytes) -> None:
        """Na thread do laço: o que a pessoa digitou (ou colou)."""
        if self._processo is not None:
            with contextlib.suppress(Exception):  # o shell que acabou de sair: a tecla não tem para onde ir
                self._processo.stdin.write(dados)

    def redimensionar(self, colunas: int, linhas: int) -> None:
        """Na thread do laço: o tamanho novo do terminal chega ao PTY da placa (o ``SIGWINCH`` do shell)."""
        self.colunas, self.linhas = colunas, linhas
        if self._processo is not None:
            with contextlib.suppress(Exception):
                self._processo.change_terminal_size(colunas, linhas)

    def fechar(self) -> None:
        """Na thread do laço: fecha o canal (o shell recebe o fim; o :meth:`rodar` termina)."""
        self._fechado_aqui = True
        self._fechar_processo()

    def _fechar_processo(self) -> None:
        if self._processo is not None:
            with contextlib.suppress(Exception):
                self._processo.close()
