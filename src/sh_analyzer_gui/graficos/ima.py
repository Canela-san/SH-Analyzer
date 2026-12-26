"""O ímã dos gráficos (docs/plan-v1.5.md, 4.1): qual ponto notável o mouse pega. Sem Qt.

Quem tem pontos (a onda, os desenhos, o espectro) os entrega em pixels da tela (:class:`Pontos`), e o :class:`Ima`
devolve o melhor deles perto do mouse. O mesmo motor serve aos cursores, às ferramentas de anotação, às alças, ao
recorte e às figuras.

* **Quem ganha:** o mais perto, com um desconto por tipo (:data:`TIPOS`): um zero ou uma ponta ganha de uma amostra
  um pouco mais perto, porque amostras há em todo lugar.
* **Sem pular:** o ponto já pego só perde para outro que seja melhor por mais de :data:`FOLGA_PX`. Sem isso, com o
  mouse entre dois pontos, o tremor da mão trocaria de um para o outro a cada pixel.
* **O próximo candidato:** com vários ao alcance, :meth:`Ima.proximo` (a tecla Tab) passa ao seguinte, e a escolha
  vale até o mouse sair dali.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

RAIO_MINIMO, RAIO_MAXIMO, RAIO_PADRAO = 6, 24, 12
FOLGA_PX = 3.0
"""Quanto outro ponto tem de ser melhor que o já pego para tomar o lugar dele."""


@dataclass(frozen=True)
class TipoDePonto:
    simbolo: str  # a forma da marca (graficos/guias.py)
    desconto: float = 0.0  # quantos pixels ele perde para os tipos mais fortes


TIPOS = {
    # da onda
    "zero_sobe": TipoDePonto("zero"),
    "zero_desce": TipoDePonto("zero"),
    "pico": TipoDePonto("pico"),
    "vale": TipoDePonto("vale"),
    "angulo": TipoDePonto("angulo", 1.0),
    "cruzamento": TipoDePonto("x"),
    "nivel": TipoDePonto("x"),
    "evento": TipoDePonto("ponta"),
    "pico_do_sinal": TipoDePonto("pico", 2.0),
    "vale_do_sinal": TipoDePonto("vale", 2.0),
    "amostra": TipoDePonto("amostra", 4.0),
    # do espectro
    "pico_do_espectro": TipoDePonto("pico"),
    "harmonico": TipoDePonto("zero", 1.0),
    "banda": TipoDePonto("meio", 1.0),
    # dos desenhos
    "ponta": TipoDePonto("ponta"),
    "canto": TipoDePonto("ponta"),
    "intersecao": TipoDePonto("x"),
    "centro": TipoDePonto("centro"),
    "meio": TipoDePonto("meio", 1.0),
    "quadrante": TipoDePonto("quadrante", 1.0),
    "perpendicular": TipoDePonto("perpendicular", 2.0),
    "tangente": TipoDePonto("tangente", 2.0),
    "proximo": TipoDePonto("proximo", 8.0),
}


@dataclass(frozen=True)
class Pontos:
    """Os pontos de um ``tipo``: onde estão na tela (pixels) e no gráfico (as unidades do eixo). ``y`` com ``NaN``: o
    ponto só tem lugar no x (vale para um cursor vertical). ``rotulos``: o texto de cada um, ou um só para todos."""

    tipo: str
    x_px: np.ndarray
    y_px: np.ndarray
    x: np.ndarray
    y: np.ndarray
    rotulos: tuple[str, ...] = ("",)

    def __len__(self) -> int:
        return len(self.x_px)

    def rotulo(self, i: int) -> str:
        return self.rotulos[i] if len(self.rotulos) > 1 else self.rotulos[0]


@dataclass(frozen=True)
class Pego:
    """O ponto que o ímã pegou, no gráfico e na tela."""

    tipo: str
    x: float
    y: float
    x_px: float
    y_px: float
    rotulo: str

    @property
    def simbolo(self) -> str:
        return TIPOS[self.tipo].simbolo

    def o_mesmo_que(self, outro: Pego | None) -> bool:
        """Se é o mesmo ponto do gráfico (na tela ele anda com o zoom)."""
        return (
            outro is not None
            and self.tipo == outro.tipo
            and self.x == outro.x
            and (self.y == outro.y or (math.isnan(self.y) and math.isnan(outro.y)))
        )


class Ima:
    """Escolhe o ponto e lembra do que pegou por último (a folga e o Tab)."""

    def __init__(self) -> None:
        self.pego: Pego | None = None
        self._ao_alcance: list[Pego] = []
        self._fixado: tuple[Pego, float, float] | None = None  # o que o Tab escolheu, e onde estava o mouse

    def soltar(self) -> None:
        """O gesto acabou (ou o ímã foi desligado): nada pego."""
        self.pego, self._ao_alcance, self._fixado = None, [], None

    def escolher(
        self, pontos: Iterable[Pontos], x: float, y: float, raio: float = RAIO_PADRAO, so_x: bool = False
    ) -> Pego | None:
        """O ponto para o mouse em ``(x, y)`` px, a até ``raio`` px dele, ou ``None``. ``so_x``: só conta a distância na
        horizontal (um cursor vertical)."""
        candidatos: list[tuple[float, Pego]] = []
        for grupo in pontos:
            if not len(grupo):
                continue
            dx, dy = np.asarray(grupo.x_px, dtype=float) - x, np.asarray(grupo.y_px, dtype=float) - y
            with np.errstate(invalid="ignore"):
                d = np.abs(dx) if so_x else np.hypot(dx, dy)
                perto = np.flatnonzero(d <= raio)
            if len(perto) > 24:  # muitos de um tipo só (as amostras de longe): bastam os mais perto
                perto = perto[np.argsort(d[perto], kind="stable")[:24]]
            desconto = TIPOS[grupo.tipo].desconto
            for i in perto.tolist():
                pego = Pego(
                    grupo.tipo,
                    float(grupo.x[i]),
                    float(grupo.y[i]),
                    float(grupo.x_px[i]),
                    float(grupo.y_px[i]),
                    grupo.rotulo(i),
                )
                candidatos.append((float(d[i]) + desconto, pego))
        candidatos.sort(key=lambda c: c[0])
        self._ao_alcance = _sem_repetidos([p for _custo, p in candidatos])
        if not candidatos:
            self.pego = self._fixado = None
            return None
        self.pego = self._do_tab(x, y, raio) or self._com_folga(candidatos)
        return self.pego

    def _com_folga(self, candidatos: list[tuple[float, Pego]]) -> Pego:
        melhor_custo, melhor = candidatos[0]
        if self.pego is not None and not melhor.o_mesmo_que(self.pego):
            for custo, p in candidatos:
                if p.o_mesmo_que(self.pego) and custo <= melhor_custo + FOLGA_PX:
                    return p
        return melhor

    def _do_tab(self, x: float, y: float, raio: float) -> Pego | None:
        """O escolhido pelo Tab, enquanto o mouse está perto de onde o Tab foi apertado."""
        if self._fixado is None:
            return None
        escolhido, x0, y0 = self._fixado
        if math.hypot(x - x0, y - y0) <= raio / 2:
            for p in self._ao_alcance:
                if p.o_mesmo_que(escolhido):
                    return p
        self._fixado = None
        return None

    def proximo(self, x: float, y: float) -> Pego | None:
        """O Tab: o candidato seguinte ao pego, dos que estão ao alcance do mouse em ``(x, y)`` (dá a volta)."""
        if not self._ao_alcance:
            return None
        atual = next((i for i, p in enumerate(self._ao_alcance) if p.o_mesmo_que(self.pego)), -1)
        self.pego = self._ao_alcance[(atual + 1) % len(self._ao_alcance)]
        self._fixado = (self.pego, x, y)
        return self.pego

    @property
    def quantos(self) -> int:
        """Quantos pontos diferentes estão ao alcance."""
        return len(self._ao_alcance)


def _sem_repetidos(pegos: list[Pego]) -> list[Pego]:
    """Um por lugar da tela (o centro de uma elipse em cima de um cruzamento é um candidato só para o Tab)."""
    saida: list[Pego] = []
    for p in pegos:
        if not any(math.hypot(p.x_px - q.x_px, _dif(p.y_px, q.y_px)) < 1.0 for q in saida):
            saida.append(p)
    return saida


def _dif(a: float, b: float) -> float:
    return 0.0 if math.isnan(a) or math.isnan(b) else a - b


__all__ = ["FOLGA_PX", "RAIO_MAXIMO", "RAIO_MINIMO", "RAIO_PADRAO", "TIPOS", "Ima", "Pego", "Pontos", "TipoDePonto"]
