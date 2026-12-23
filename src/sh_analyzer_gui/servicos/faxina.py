"""A primeira abertura de outra versão do programa (CAC-01 do docs/plan-v1.5.md): o cache que as versões de antes deixaram
sai do disco, em segundo plano. Nada dele seria usado (o selo no nome de cada arquivo, ``dados/selo.py``): a faxina só
devolve o espaço."""

from __future__ import annotations

import logging

from ..configuracao import gravar, ler_texto
from ..dados import selo
from . import redefinir

log = logging.getLogger(__name__)

CHAVE_DOS_SELOS = "cache/selos"
"""O selo da última abertura de cada instalação deste computador, em JSON (``selo.registrar``)."""


def na_partida(tarefas) -> bool:
    """Começa a faxina se esta versão é nova aqui; devolve se começou. O selo só é guardado quando ela termina: fechado no
    meio, o programa a faz de novo na próxima vez."""
    registro = selo.registrar(ler_texto(CHAVE_DOS_SELOS, ""))
    if registro is None:
        return False
    texto, em_uso = registro
    pastas = sorted(redefinir.bases_do_cache())

    def terminou(tarefa) -> None:
        if tarefa.estado == "concluida":
            gravar(CHAVE_DOS_SELOS, texto)
            log.info("versão nova: %d bytes do cache das anteriores apagados", tarefa.resultado)

    tarefas.iniciar(
        "Faxina do cache",
        lambda _progresso, _cancelado: sum(selo.faxina(pasta, em_uso) for pasta in pastas),
        mostrar=False,
        ao_terminar=terminou,
    )
    return True
