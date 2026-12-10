"""O campo de um instante da captura: segundos (``1 800,3 s``, ``300 ms``, ``30 min``) ou a hora do relógio."""

from __future__ import annotations

import math

from PySide6.QtWidgets import QWidget

from .basicos import CampoComUnidade
from .relogio import RelogioDaCaptura, escrever_tempo, ler_tempo


class CampoDeTempo(CampoComUnidade):
    """``relogio`` (pode mudar): com ele, o campo aceita a hora do dia (``14:32:05,5``) e a mostra na dica."""

    def __init__(self, valor: float = 0.0, *, minimo: float = -math.inf, parent: QWidget | None = None):
        self.relogio: RelogioDaCaptura | None = None
        super().__init__("s", valor, minimo=minimo, parent=parent)

    def _formatar(self, valor: float) -> str:
        return escrever_tempo(valor)

    def _ler(self, texto: str) -> float:
        return ler_tempo(texto, self.relogio)


__all__ = ["CampoDeTempo"]
