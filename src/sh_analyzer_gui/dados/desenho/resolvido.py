"""O que um objeto livre da página precisa saber da figura para virar formas, e o que sai disso (quem as faz é
``formas.py``). Parte do desenho das figuras (a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..figura import Estilo
from ..objetos_da_pagina import Objeto
from .contornos import girar_pontos


@dataclass(frozen=True)
class EntradaDaLegenda:
    """Um traço na legenda solta."""

    nome: str
    cor: str
    espessura: float
    tracejado: tuple[float, ...] | None = None  # em espessuras da linha; None: contínuo; (): sem linha
    marcador: str = ""


@dataclass(frozen=True)
class Contexto:
    """O que o objeto precisa saber da figura."""

    estilo: Estilo
    latex: bool = False
    entradas: Callable[[Objeto], list[EntradaDaLegenda]] = lambda _o: []
    sem_imagem: str = "Imagem não encontrada: {}"
    seguro: Callable[[str], str] = str


@dataclass(frozen=True)
class Resolvido:
    """As formas do objeto e a caixa dele, em mm, sem o giro (``giro``, em volta do meio dela)."""

    formas: list[dict]
    caixa: tuple[float, float, float, float]
    giro: float = 0.0
    dentro: tuple[float, float, float, float] | None = None  # a caixa do texto, para o editor no lugar

    @property
    def centro(self) -> tuple[float, float]:
        x, y, largura, altura = self.caixa
        return x + largura / 2, y + altura / 2

    @property
    def cantos(self) -> list[tuple[float, float]]:
        """Os quatro cantos da caixa na página, já girados, a partir do de cima e da esquerda, em sentido horário."""
        x, y, largura, altura = self.caixa
        retos = [(x, y), (x + largura, y), (x + largura, y + altura), (x, y + altura)]
        return girar_pontos(retos, self.centro, self.giro)

    @property
    def limites(self) -> tuple[float, float, float, float]:
        """``(x0, y0, x1, y1)`` do que a caixa girada ocupa."""
        xs, ys = zip(*self.cantos, strict=True)
        return min(xs), min(ys), max(xs), max(ys)


__all__ = ["Contexto", "EntradaDaLegenda", "Resolvido"]
