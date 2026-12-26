"""Os passos de ângulo (docs/plan-v1.5.md, ANG-01; o *Polar Tracking* do AutoCAD), sem Qt e em pixels da tela.

A direção só prende quando o mouse passa perto de um raio do passo (o mesmo raio do ímã): entre dois raios, a linha
segue livre. Assim, o passo ajuda e não atrapalha quem quer outro ângulo.

**O ângulo é o da tela:** o tempo e a amplitude têm escalas próprias, e uma linha a 30° muda de inclinação quando o zoom
muda. Conta-se da horizontal, no sentido anti-horário, de −180° a 180°.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

COMPRIMENTO_MINIMO_PX = 4.0


@dataclass(frozen=True)
class Direcao:
    """De um ponto a outro na tela: onde a ponta fica, o ângulo (graus) e se ele prendeu num múltiplo do passo."""

    x: float
    y: float
    angulo: float
    presa: bool


def normalizar(graus: float) -> float:
    """O mesmo ângulo entre −180° (fora) e 180° (dentro)."""
    g = math.fmod(graus, 360.0)
    return g - 360.0 if g > 180.0 else g + 360.0 if g <= -180.0 else g + 0.0


def angulo_de(de: tuple[float, float], para: tuple[float, float]) -> float:
    """O ângulo da direção na tela (o y dela cresce para baixo)."""
    return normalizar(math.degrees(math.atan2(de[1] - para[1], para[0] - de[0])))


def prender(
    de: tuple[float, float], mouse: tuple[float, float], passo: float, raio: float, base: float = 0.0
) -> Direcao:
    """A ponta de uma linha que sai de ``de``, com o mouse em ``mouse``: no raio do ``passo`` (contado de ``base``) que
    passa a até ``raio`` px dele, ou no próprio mouse."""
    dx, dy = mouse[0] - de[0], mouse[1] - de[1]
    angulo = angulo_de(de, mouse)
    if passo <= 0 or math.hypot(dx, dy) < COMPRIMENTO_MINIMO_PX:
        return Direcao(*mouse, angulo, False)
    do_passo = base + round((angulo - base) / passo) * passo
    ux, uy = math.cos(math.radians(do_passo)), -math.sin(math.radians(do_passo))
    ao_longo, ao_lado = dx * ux + dy * uy, abs(dx * uy - dy * ux)
    if ao_lado > raio or ao_longo <= 0:
        return Direcao(*mouse, angulo, False)
    return Direcao(de[0] + ao_longo * ux, de[1] + ao_longo * uy, normalizar(do_passo), True)


def prender_o_giro(graus: float, passo: float, folga: float = 4.0) -> tuple[float, bool]:
    """O giro de uma forma: o múltiplo do ``passo`` a até ``folga`` graus dele, ou o próprio."""
    if passo > 0:
        perto = round(graus / passo) * passo
        if abs(perto - graus) <= min(folga, passo / 2):
            return normalizar(perto), True
    return normalizar(graus), False


def girar(x, y, cx: float, cy: float, graus: float):
    """Os pontos ``(x, y)`` da tela girados em volta de ``(cx, cy)``, no sentido anti-horário."""
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    dx, dy = x - cx, y - cy
    return cx + dx * c + dy * s, cy - dx * s + dy * c


__all__ = ["Direcao", "angulo_de", "girar", "normalizar", "prender", "prender_o_giro"]
