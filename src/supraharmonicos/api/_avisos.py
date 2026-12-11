"""Os avisos do motor (o que a linha de comando escreveria no terminal), como dados."""

from __future__ import annotations

import logging
import threading
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass

LOGGER_DO_MOTOR = "supraharmonicos"


@dataclass(frozen=True)
class Aviso:
    """Um aviso do motor: ``nivel`` é ``"info"``, ``"aviso"`` ou ``"erro"``; ``texto``, a mensagem (a da CLI)."""

    nivel: str
    texto: str


class _Coletor(logging.Handler):
    """Junta os registros da thread que o criou: duas contas em threads diferentes não trocam os avisos."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.avisos: list[Aviso] = []
        self._thread = threading.get_ident()

    def emit(self, record: logging.LogRecord) -> None:
        if record.thread != self._thread:
            return
        nivel = "erro" if record.levelno >= logging.ERROR else "aviso" if record.levelno >= logging.WARNING else "info"
        self.avisos.append(Aviso(nivel, record.getMessage()))


_trava_dos_avisos = threading.Lock()
_coletas_abertas = 0
_nivel_antes_das_coletas = logging.NOTSET


@contextmanager
def capturar_avisos() -> Generator[list[Aviso]]:
    """Junta numa lista o que o motor diria no terminal (INFO e acima) enquanto o bloco roda, só os da thread que
    chamou. O nível do logger do motor desce para INFO na primeira coleta aberta e volta ao de antes na última (as
    contas rodam em várias threads ao mesmo tempo)."""
    global _coletas_abertas, _nivel_antes_das_coletas
    logger = logging.getLogger(LOGGER_DO_MOTOR)
    coletor = _Coletor()
    with _trava_dos_avisos:
        if _coletas_abertas == 0:
            _nivel_antes_das_coletas = logger.level
            if logger.getEffectiveLevel() > logging.INFO:
                logger.setLevel(logging.INFO)
        _coletas_abertas += 1
        logger.addHandler(coletor)
    try:
        yield coletor.avisos
    finally:
        with _trava_dos_avisos:
            logger.removeHandler(coletor)
            _coletas_abertas -= 1
            if _coletas_abertas == 0:
                logger.setLevel(_nivel_antes_das_coletas)
