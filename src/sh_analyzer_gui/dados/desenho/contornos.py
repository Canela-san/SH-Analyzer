"""Os contornos dos objetos livres: o retângulo de cantos redondos, a elipse, a chave, o balão com o bico e as contas com
eles. Parte do desenho das figuras (as formas de cada objeto são ``dados/desenho/formas.py``)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

MOVER, RETA, CURVA, FECHAR = 1, 2, 4, 79
K = 0.5522847498
"""O braço da curva de Bézier que faz um quarto de círculo."""


@dataclass
class Traco:
    """Um caminho sendo feito."""

    pontos: list[tuple[float, float]] = field(default_factory=list)
    codigos: list[int] = field(default_factory=list)

    def ir(self, x: float, y: float) -> Traco:
        self.pontos.append((x, y))
        self.codigos.append(MOVER)
        return self

    def reta(self, x: float, y: float) -> Traco:
        self.pontos.append((x, y))
        self.codigos.append(RETA)
        return self

    def curva(self, *pontos: tuple[float, float]) -> Traco:
        self.pontos += pontos
        self.codigos += [CURVA] * 3
        return self

    def fechar(self) -> Traco:
        self.pontos.append(self.pontos[0])
        self.codigos.append(FECHAR)
        return self


def girar_pontos(pontos, centro: tuple[float, float], graus: float) -> list[tuple[float, float]]:
    """Os pontos girados no sentido anti-horário em volta de ``centro`` (o y é para baixo)."""
    if not graus:
        return [(float(x), float(y)) for x, y in pontos]
    c, s = math.cos(math.radians(graus)), math.sin(math.radians(graus))
    cx, cy = centro
    return [(cx + (x - cx) * c + (y - cy) * s, cy - (x - cx) * s + (y - cy) * c) for x, y in pontos]


# ------------------------------------------------------------------ os contornos


def retangulo(x: float, y: float, largura: float, altura: float, raio: float = 0.0) -> Traco:
    raio = min(raio, largura / 2, altura / 2)
    x1, y1 = x + largura, y + altura
    if raio <= 0:
        return Traco().ir(x, y).reta(x1, y).reta(x1, y1).reta(x, y1).fechar()
    b = raio * (1 - K)
    t = Traco().ir(x + raio, y).reta(x1 - raio, y).curva((x1 - b, y), (x1, y + b), (x1, y + raio))
    t.reta(x1, y1 - raio).curva((x1, y1 - b), (x1 - b, y1), (x1 - raio, y1))
    t.reta(x + raio, y1).curva((x + b, y1), (x, y1 - b), (x, y1 - raio))
    return t.reta(x, y + raio).curva((x, y + b), (x + b, y), (x + raio, y)).fechar()


def elipse(x: float, y: float, largura: float, altura: float) -> Traco:
    rx, ry = largura / 2, altura / 2
    cx, cy, kx, ky = x + rx, y + ry, rx * K, ry * K
    t = Traco().ir(cx + rx, cy)
    t.curva((cx + rx, cy + ky), (cx + kx, cy + ry), (cx, cy + ry))
    t.curva((cx - kx, cy + ry), (cx - rx, cy + ky), (cx - rx, cy))
    t.curva((cx - rx, cy - ky), (cx - kx, cy - ry), (cx, cy - ry))
    return t.curva((cx + kx, cy - ry), (cx + rx, cy - ky), (cx + rx, cy)).fechar()


def linhas(pontos, fechado: bool = False) -> Traco:
    t = Traco().ir(*pontos[0])
    for p in pontos[1:]:
        t.reta(*p)
    return t.fechar() if fechado else t


def chave(x: float, y: float, largura: float, altura: float) -> Traco:
    """Uma chave deitada, com o bico para cima, no meio da largura."""
    meio, x1, baixo, corpo = x + largura / 2, x + largura, y + altura, y + altura / 2
    d = min(altura / 2, largura / 4)
    t = Traco().ir(x, baixo).curva((x, corpo), (x, corpo), (x + d, corpo)).reta(meio - d, corpo)
    t.curva((meio, corpo), (meio, corpo), (meio, y)).curva((meio, corpo), (meio, corpo), (meio + d, corpo))
    return t.reta(x1 - d, corpo).curva((x1, corpo), (x1, corpo), (x1, baixo))


def em_pontos(t: Traco, por_curva: int = 10) -> list[tuple[float, float]]:
    """O contorno fechado em segmentos de reta, para achar onde uma reta o corta."""
    saida: list[tuple[float, float]] = []
    k = 0
    while k < len(t.codigos):
        if t.codigos[k] == CURVA:
            p0, (p1, p2, p3) = np.array(saida[-1]), (np.array(p) for p in t.pontos[k : k + 3])
            for u in np.linspace(0, 1, por_curva + 1)[1:]:
                p = (1 - u) ** 3 * p0 + 3 * u * (1 - u) ** 2 * p1 + 3 * u * u * (1 - u) * p2 + u**3 * p3
                saida.append((float(p[0]), float(p[1])))
            k += 3
            continue
        if t.codigos[k] != FECHAR:
            saida.append(t.pontos[k])
        k += 1
    if math.dist(saida[0], saida[-1]) < 1e-9:
        saida.pop()
    return saida


def saida_do_contorno(
    pontos, centro: tuple[float, float], alvo: tuple[float, float]
) -> tuple[int, tuple[float, float]]:
    """Onde a reta do ``centro`` ao ``alvo`` cruza o contorno: o lado (o número do primeiro ponto dele) e o lugar."""
    cx, cy = centro
    dx, dy = alvo[0] - cx, alvo[1] - cy
    melhor, saida = -1.0, (0, centro)
    for k, (a, b) in enumerate(zip(pontos, pontos[1:] + pontos[:1], strict=True)):
        ex, ey = b[0] - a[0], b[1] - a[1]
        det = ex * dy - ey * dx
        if abs(det) < 1e-12:
            continue
        # centro + t * d == a + u * e
        t = (ex * (a[1] - cy) - ey * (a[0] - cx)) / det
        u = (dx * (a[1] - cy) - dy * (a[0] - cx)) / det
        if t > 0 and -1e-9 <= u <= 1 + 1e-9 and t > melhor:
            melhor, saida = t, (k, (cx + t * dx, cy + t * dy))
    return saida


def com_o_bico(contorno: Traco, centro: tuple[float, float], alvo: tuple[float, float], base: float) -> Traco:
    """O contorno com um bico até o ``alvo``, de ``base`` mm de largura onde sai dele."""
    pontos = em_pontos(contorno)
    lado, onde = saida_do_contorno(pontos, centro, alvo)
    if math.dist(centro, alvo) <= math.dist(centro, onde):
        return contorno  # o alvo está dentro do balão
    n = len(pontos)
    antes, depois = _andar(pontos, lado, onde, -base / 2), _andar(pontos, lado, onde, base / 2)
    k, fim = (depois[0] + 1) % n, antes[0]
    meio = []
    while True:
        meio.append(pontos[k])
        if k == fim or len(meio) > n:
            break
        k = (k + 1) % n
    return linhas([alvo, depois[1], *meio, antes[1]], fechado=True)


def _andar(pontos, lado: int, onde: tuple[float, float], quanto: float) -> tuple[int, tuple[float, float]]:
    """O ponto do contorno a ``quanto`` mm de ``onde`` (que fica no ``lado``), e o lado em que ele caiu."""
    n, passo, falta, atual = len(pontos), 1 if quanto > 0 else -1, abs(quanto), onde
    for _ in range(n):
        ponta = pontos[(lado + 1) % n] if passo > 0 else pontos[lado]
        d = math.dist(atual, ponta)
        if d >= falta:
            f = falta / d if d > 0 else 0.0
            return lado, (atual[0] + (ponta[0] - atual[0]) * f, atual[1] + (ponta[1] - atual[1]) * f)
        falta, atual, lado = falta - d, ponta, (lado + passo) % n
    return lado, atual


__all__ = [
    "CURVA",
    "FECHAR",
    "MOVER",
    "RETA",
    "Traco",
    "chave",
    "com_o_bico",
    "elipse",
    "em_pontos",
    "girar_pontos",
    "linhas",
    "retangulo",
    "saida_do_contorno",
]
