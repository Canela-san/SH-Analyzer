"""O interpretador do console Python (CIE-09): roda o que o usuário digita numa thread própria, sem travar a interface.

* **A thread** é uma do Python (daemon), criada no primeiro comando. Uma conta longa não segura a janela, e o
  :meth:`Interpretador.interromper` levanta o ``KeyboardInterrupt`` nela, como o Ctrl+C de um terminal.
* **A saída** (``print``, o valor da última expressão, os erros) vai para um buffer que a interface esvazia de tempo em
  tempo: um laço que imprime sem parar espera o buffer, e não enche a memória nem a fila de eventos do Qt. Só o que a
  thread do console escreve vem para cá; o resto do aplicativo segue com o ``sys.stdout`` dele.
* **O que ele enxerga** é o ``ambiente`` recebido a cada comando: dados sem o Qt. Um script não mexe nos widgets por
  engano, de outra thread.

O código roda com as permissões de quem usa o programa, como em qualquer Python.
"""

from __future__ import annotations

import ast
import codeop
import ctypes
import io
import queue
import sys
import threading
import traceback
from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import QObject, Signal
from shiboken6 import isValid

NOME_DO_ARQUIVO = "<console>"
MAXIMO_NO_BUFFER = 1 << 20
"""Caracteres à espera da interface: com mais que isto, quem escreve espera."""
MAXIMO_DE_UM_VALOR = 20_000
"""Caracteres mostrados do valor de uma expressão: o ``repr`` de um vetor enorme não trava a janela."""


def esta_completo(texto: str) -> bool:
    """Se o Enter já pode rodar ``texto`` (senão, ele abre uma linha nova, como num terminal): um comando inteiro, ou um
    bloco que terminou com uma linha em branco. Um erro de sintaxe está completo: rodar mostra o erro."""
    linhas = texto.split("\n")
    if len(linhas) > 1 and linhas[-1].strip() and linhas[-1][0].isspace():
        return False  # ainda dentro do bloco
    try:
        return codeop.compile_command(
            texto + ("\n" if len(linhas) > 1 else ""), NOME_DO_ARQUIVO, "exec"
        ) is not None and (len(linhas) > 1 or codeop.compile_command(texto, NOME_DO_ARQUIVO, "single") is not None)
    except (SyntaxError, ValueError, OverflowError):
        return True


class _Saida(io.TextIOBase):
    """O ``sys.stdout`` (ou o ``stderr``) enquanto um comando roda: o da thread do console vai para o buffer."""

    def __init__(self, interpretador: Interpretador, original, tipo: str):
        self._interpretador, self._original, self._tipo = interpretador, original, tipo

    def writable(self) -> bool:
        return True

    def write(self, texto: str) -> int:
        if threading.get_ident() == self._interpretador.thread_id:
            self._interpretador.escrever(texto, self._tipo)
        elif self._original is not None:
            self._original.write(texto)
        return len(texto)

    def flush(self) -> None:
        if self._original is not None and threading.get_ident() != self._interpretador.thread_id:
            self._original.flush()


class Interpretador(QObject):
    """Um interpretador Python numa thread. ``terminou()``: o comando acabou. ``temSaida()``: o buffer deixou de estar
    vazio (a interface o esvazia com :meth:`tirar_a_saida`)."""

    terminou = Signal()
    temSaida = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.ambiente: dict[str, Any] = {"__name__": "__console__", "__doc__": None, "__builtins__": __builtins__}
        self.rodando = False
        self.thread_id: int | None = None
        self._thread: threading.Thread | None = None
        self._comandos: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._buffer: list[tuple[str, str]] = []
        self._no_buffer = 0
        self._vaga = threading.Condition()
        self._encerrado = False
        self._interrompido = False  # quem escreve não espera mais o buffer

    # ------------------------------------------------------------------ da interface

    def rodar(self, texto: str, ambiente: Mapping[str, Any] = {}) -> bool:  # noqa: B006 - só lido
        """Roda ``texto`` com os nomes de ``ambiente`` (que trocam os do mesmo nome). False com outro comando rodando."""
        if self.rodando or self._encerrado:
            return False
        self.ambiente.update(ambiente)
        self.rodando, self._interrompido = True, False
        if self._thread is None:
            self._thread = threading.Thread(target=self._laco, name="console-python", daemon=True)
            self._thread.start()
        self._comandos.put(texto)
        return True

    def interromper(self) -> bool:
        """Levanta ``KeyboardInterrupt`` no comando que roda (entre duas instruções do Python: uma conta inteira do NumPy
        termina antes)."""
        if not self.rodando or self.thread_id is None:
            return False
        self._interrompido = True
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(self.thread_id), ctypes.py_object(KeyboardInterrupt))
        with self._vaga:
            self._vaga.notify_all()
        return True

    def tirar_a_saida(self) -> list[tuple[str, str]]:
        """O que foi escrito desde a última vez: ``(texto, "saida" | "erro")``."""
        with self._vaga:
            saida, self._buffer, self._no_buffer = self._buffer, [], 0
            self._vaga.notify_all()
        return saida

    def encerrar(self, espera_s: float = 1.0) -> None:
        """Interrompe o comando e deixa a thread terminar (ao fechar a janela; ela é daemon e não segura a saída)."""
        self._encerrado = True
        self.interromper()
        self._comandos.put(None)
        self.tirar_a_saida()
        if self._thread is not None:
            self._thread.join(espera_s)

    def completar(self, texto: str) -> list[str]:
        """As continuações do nome no fim de ``texto`` (``projeto.vis`` → ``projeto.vistas``)."""
        import rlcompleter

        completador, achados = rlcompleter.Completer(self.ambiente), []
        for k in range(200):
            try:
                achado = completador.complete(texto, k)
            except Exception:  # uma propriedade que levanta: sem sugestões
                break
            if achado is None:
                break
            if achado not in achados:
                achados.append(achado)
        return achados

    # ------------------------------------------------------------------ na thread

    def escrever(self, texto: str, tipo: str = "saida") -> None:
        if not texto:
            return
        with self._vaga:
            while self._no_buffer > MAXIMO_NO_BUFFER and not (self._encerrado or self._interrompido):
                self._vaga.wait(0.1)
            estava_vazio = not self._buffer
            self._buffer.append((texto, tipo))
            self._no_buffer += len(texto)
        if estava_vazio:
            self._emitir(self.temSaida)

    def _emitir(self, sinal) -> None:
        if isValid(self):
            try:
                sinal.emit()
            except RuntimeError:  # apagado entre as duas linhas (a janela fechou)
                pass

    def _laco(self) -> None:
        self.thread_id = threading.get_ident()
        while not self._encerrado:
            try:
                texto = self._comandos.get()
                if texto is None:
                    return
                self._executar(texto)
            except KeyboardInterrupt:  # chegou entre o fim do comando e o próximo: não interrompe nada
                pass
            finally:
                if self.rodando:
                    self.rodando = False
                    self._emitir(self.terminou)

    def _executar(self, texto: str) -> None:
        saida, erro, mostrar = sys.stdout, sys.stderr, sys.displayhook
        sys.stdout, sys.stderr = _Saida(self, saida, "saida"), _Saida(self, erro, "erro")
        sys.displayhook = self._mostrar_o_valor
        try:
            arvore = ast.parse(texto, NOME_DO_ARQUIVO)
            *antes, ultima = arvore.body or [ast.Pass(lineno=1, col_offset=0)]
            if antes:
                exec(compile(ast.Module(antes, []), NOME_DO_ARQUIVO, "exec"), self.ambiente)
            exec(compile(ast.Interactive([ultima]), NOME_DO_ARQUIVO, "single"), self.ambiente)  # mostra o valor
        except SystemExit:
            self.escrever("exit() não fecha o SH-Analyzer: feche a janela dele.\n", "erro")
        except KeyboardInterrupt:
            self.escrever("KeyboardInterrupt\n", "erro")
        except SyntaxError as e:
            self.escrever("".join(traceback.format_exception_only(e)), "erro")
        except BaseException as e:  # o erro do que foi digitado vai para o console, como no Python
            pilha = e.__traceback__.tb_next if e.__traceback__ is not None else None  # sem a linha do exec daqui
            self.escrever("".join(traceback.format_exception(type(e), e, pilha)), "erro")
        finally:
            sys.stdout, sys.stderr, sys.displayhook = saida, erro, mostrar

    def _mostrar_o_valor(self, valor: Any) -> None:
        if valor is None:
            return
        self.ambiente["_"] = valor
        texto = repr(valor)
        if len(texto) > MAXIMO_DE_UM_VALOR:
            texto = f"{texto[:MAXIMO_DE_UM_VALOR]}… (mais {len(texto) - MAXIMO_DE_UM_VALOR} caracteres)"
        self.escrever(texto + "\n")
