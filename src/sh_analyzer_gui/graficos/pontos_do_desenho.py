"""Os pontos notáveis dos desenhos (as anotações), para o ímã: as pontas, os meios, os centros, os quadrantes, os
cantos, as interseções, a perpendicular, a tangente e o ponto mais perto (docs/plan-v1.5.md, IMA-03). Sem Qt: tudo em
pixels da tela, onde o ângulo e a distância são os que se veem.

Cada desenho vira uma :class:`Forma`: uma linha quebrada (a seta, a linha, o retângulo, a cota) ou uma elipse, mais os
pontos que ele tem de seu. As interseções são contadas só entre o que passa perto do mouse.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

import numpy as np

GRUPOS = {
    "pontas": ("ponta", "canto", "meio"),
    "centros": ("centro", "quadrante"),
    "intersecoes": ("intersecao",),
    "perpendicular": ("perpendicular", "tangente"),
    "proximo": ("proximo",),
}
"""O que cada opção do menu do ímã liga."""

LADOS_DA_ELIPSE = 64


@dataclass(frozen=True)
class Elipse:
    cx: float
    cy: float
    a: float  # o semieixo na direção do giro
    b: float
    giro: float = 0.0  # em graus, no sentido anti-horário da tela

    def em(self, angulos) -> tuple[np.ndarray, np.ndarray]:
        """Os pontos nos ``angulos`` (graus, contados do eixo dela)."""
        t, g = np.radians(np.asarray(angulos, dtype=float)), math.radians(self.giro)
        u, v = self.a * np.cos(t), self.b * np.sin(t)
        return self.cx + u * math.cos(g) - v * math.sin(g), self.cy - u * math.sin(g) - v * math.cos(g)

    def _para_dentro(self, x: float, y: float) -> tuple[float, float]:
        """O ponto da tela no sistema da elipse (os eixos dela, o y para cima)."""
        g, dx, dy = math.radians(self.giro), x - self.cx, -(y - self.cy)
        return dx * math.cos(g) + dy * math.sin(g), -dx * math.sin(g) + dy * math.cos(g)

    def tangentes(self, x: float, y: float) -> tuple[np.ndarray, np.ndarray]:
        """Onde as retas que saem de ``(x, y)`` tocam a elipse (nenhum ponto, de dentro dela)."""
        if self.a <= 0 or self.b <= 0:
            return np.empty(0), np.empty(0)
        u, v = self._para_dentro(x, y)
        p, q = u / self.a, v / self.b
        r = math.hypot(p, q)
        if r <= 1.0:
            return np.empty(0), np.empty(0)
        meio, abertura = math.degrees(math.atan2(q, p)), math.degrees(math.acos(1.0 / r))
        return self.em([meio - abertura, meio + abertura])


@dataclass(frozen=True)
class Forma:
    """Um desenho na tela: os segmentos dele (``(n, 4)``: x0, y0, x1, y1), a elipse se ele é uma, e os pontos próprios
    por tipo."""

    segmentos: np.ndarray
    pontos: dict[str, np.ndarray] = field(default_factory=dict)  # tipo -> (n, 2)
    elipse: Elipse | None = None


def _segmentos(xs, ys) -> np.ndarray:
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    if len(xs) < 2:
        return np.empty((0, 4))
    s = np.column_stack([xs[:-1], ys[:-1], xs[1:], ys[1:]])
    return s[np.isfinite(s).all(axis=1)]


def _pares(xs, ys) -> np.ndarray:
    return np.column_stack([np.atleast_1d(np.asarray(xs, dtype=float)), np.atleast_1d(np.asarray(ys, dtype=float))])


def de_linha(xs, ys, *, cantos: bool = False, com_meios: bool = True) -> Forma:
    """Uma linha quebrada: as pontas dela (os ``cantos``, numa fechada) e o meio de cada trecho."""
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    segmentos = _segmentos(xs, ys)
    pontos = {"canto" if cantos else "ponta": _pares(xs[:-1], ys[:-1]) if cantos else _pares(xs, ys)}
    if com_meios and len(segmentos):
        pontos["meio"] = (segmentos[:, :2] + segmentos[:, 2:]) / 2
    return Forma(segmentos, pontos)


def de_retangulo(xs, ys) -> Forma:
    """Um retângulo (os quatro cantos, girado ou não, na ordem do contorno): os cantos, os meios dos lados e o centro."""
    xs, ys = list(xs), list(ys)
    forma = de_linha([*xs, xs[0]], [*ys, ys[0]], cantos=True)
    forma.pontos["centro"] = _pares(float(np.mean(xs)), float(np.mean(ys)))
    return forma


def de_elipse(e: Elipse) -> Forma:
    xs, ys = e.em(np.linspace(0.0, 360.0, LADOS_DA_ELIPSE + 1))
    return Forma(
        _segmentos(xs, ys), {"centro": _pares(e.cx, e.cy), "quadrante": _pares(*e.em([0.0, 90.0, 180.0, 270.0]))}, e
    )


def de_ponto(x: float, y: float, tipo: str = "centro") -> Forma:
    return Forma(np.empty((0, 4)), {tipo: _pares(x, y)})


# ---------------------------------------------------------------------- as contas


def mais_perto_dos_segmentos(segmentos: np.ndarray, x: float, y: float) -> tuple[np.ndarray, np.ndarray]:
    """O ponto de cada segmento mais perto de ``(x, y)`` e a distância dele."""
    a, b = segmentos[:, :2], segmentos[:, 2:]
    d = b - a
    comprimento = np.einsum("ij,ij->i", d, d)
    with np.errstate(invalid="ignore", divide="ignore"):
        u = np.where(comprimento > 0, ((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / comprimento, 0.0)
    p = a + np.clip(u, 0.0, 1.0)[:, None] * d
    return p, np.hypot(p[:, 0] - x, p[:, 1] - y)


def intersecoes(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Onde os segmentos de ``a`` cruzam os de ``b`` (``(n, 2)``)."""
    if not len(a) or not len(b):
        return np.empty((0, 2))
    p, r = a[:, None, :2], (a[:, 2:] - a[:, :2])[:, None, :]
    q, s = b[None, :, :2], (b[:, 2:] - b[:, :2])[None, :, :]
    det = r[..., 0] * s[..., 1] - r[..., 1] * s[..., 0]
    dif = q - p
    with np.errstate(invalid="ignore", divide="ignore"):
        t = (dif[..., 0] * s[..., 1] - dif[..., 1] * s[..., 0]) / det
        u = (dif[..., 0] * r[..., 1] - dif[..., 1] * r[..., 0]) / det
    cruza = (np.abs(det) > 1e-9) & (t >= 0) & (t <= 1) & (u >= 0) & (u <= 1)
    i, j = np.nonzero(cruza)
    return a[i, :2] + t[i, j][:, None] * (a[i, 2:] - a[i, :2]) if len(i) else np.empty((0, 2))


def pontos_perto(
    formas: Sequence[Forma],
    x: float,
    y: float,
    raio: float,
    grupos,
    de: tuple[float, float] | None = None,
) -> dict[str, np.ndarray]:
    """Os pontos notáveis das ``formas`` a até ``raio`` px de ``(x, y)``, por tipo. ``grupos``: as opções ligadas
    (:data:`GRUPOS`). ``de``: de onde sai a linha que está sendo desenhada (a perpendicular e a tangente só existem
    com ela)."""
    tipos = {t for g in grupos for t in GRUPOS.get(g, ())}
    candidatos = [(tipo, pontos) for f in formas for tipo, pontos in f.pontos.items()]
    if de is not None:
        candidatos += [par for f in formas for par in _da_linha(f, tipos, de)]
    if tipos & {"intersecao", "proximo"}:
        candidatos += _dos_segmentos(formas, x, y, raio)
    achados: dict[str, list[np.ndarray]] = {}
    for tipo, pontos in candidatos:
        if tipo in tipos and len(pontos):
            perto = np.hypot(pontos[:, 0] - x, pontos[:, 1] - y) <= raio
            if perto.any():
                achados.setdefault(tipo, []).append(pontos[perto])
    return {tipo: np.concatenate(partes) for tipo, partes in achados.items()}


def _da_linha(f: Forma, tipos: set[str], de: tuple[float, float]) -> Iterator[tuple[str, np.ndarray]]:
    """A tangente e a perpendicular à forma ``f`` da linha que sai de ``de``."""
    if not len(f.segmentos):
        return
    if "tangente" in tipos and f.elipse is not None:
        yield "tangente", _pares(*f.elipse.tangentes(*de))
    if "perpendicular" in tipos:
        yield "perpendicular", _pes(f, *de)


def _dos_segmentos(formas: Sequence[Forma], x: float, y: float, raio: float) -> Iterator[tuple[str, np.ndarray]]:
    """O ponto mais perto de cada forma e as interseções entre elas, só dos segmentos que passam a até ``raio`` px."""
    do_lado: list[np.ndarray] = []
    for f in formas:
        if not len(f.segmentos):
            continue
        p, d = mais_perto_dos_segmentos(f.segmentos, x, y)
        perto = d <= raio
        if perto.any():
            yield "proximo", p[[int(np.argmin(d))]]
            do_lado.append(f.segmentos[perto])
    for i, a in enumerate(do_lado):
        for b in do_lado[i + 1 :]:
            yield "intersecao", intersecoes(a, b)


def _pes(f: Forma, x: float, y: float) -> np.ndarray:
    """O pé da perpendicular de ``(x, y)`` a cada segmento da forma (só os que caem dentro dele); na elipse, os pontos
    em que a reta até ``(x, y)`` é normal a ela."""
    if f.elipse is not None:
        xs, ys = f.elipse.em(np.linspace(0.0, 360.0, 721)[:-1])
        d = np.hypot(xs - x, ys - y)
        extremos = np.flatnonzero(
            (d <= np.roll(d, 1)) & (d < np.roll(d, -1)) | (d >= np.roll(d, 1)) & (d > np.roll(d, -1))
        )
        return _pares(xs[extremos], ys[extremos])
    a, b = f.segmentos[:, :2], f.segmentos[:, 2:]
    d = b - a
    comprimento = np.einsum("ij,ij->i", d, d)
    com = comprimento > 0
    a, d, comprimento = a[com], d[com], comprimento[com]
    u = ((x - a[:, 0]) * d[:, 0] + (y - a[:, 1]) * d[:, 1]) / comprimento
    dentro = (u >= 0) & (u <= 1)
    return a[dentro] + u[dentro][:, None] * d[dentro]


__all__ = [
    "GRUPOS",
    "Elipse",
    "Forma",
    "de_elipse",
    "de_linha",
    "de_ponto",
    "de_retangulo",
    "intersecoes",
    "mais_perto_dos_segmentos",
    "pontos_perto",
]
