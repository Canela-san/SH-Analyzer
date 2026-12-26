"""Os pontos que o ímã pega na vista de espectro (docs/plan-v1.5.md, IMA-02): os picos das curvas, e, se ligados, os
múltiplos da fundamental e o centro das bandas de 200 Hz (2,1, 2,3, ... kHz).

Os picos saem dos bins do espectro, e não das colunas da tela: a frequência é a do bin em qualquer zoom.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING

import numpy as np

from ... import idioma
from ...componentes.numeros import formatar_si
from ...graficos.ajustes_do_ima import DaVista
from ...graficos.ima_da_vista import Grupo
from ...idioma import N_

if TYPE_CHECKING:
    from .partes_do_espectro.comuns import ResultadoDoTraco
    from .vista_espectro import VistaDeEspectro

QUANTOS_PICOS = 12
LARGURA_DA_BANDA, PRIMEIRO_CENTRO, ULTIMO_CENTRO = 200.0, 2100.0, 149_900.0


class PontosDoEspectro:
    """A :class:`~sh_analyzer_gui.graficos.ima_da_vista.FonteDePontos` da vista de espectro."""

    def __init__(self, vista: VistaDeEspectro):
        self.vista = vista

    def preparar(self) -> None:
        """Nada a calcular: o espectro já está pronto."""

    def _resultados(self) -> list[ResultadoDoTraco]:
        v = self.vista
        return [r for r in v.resultados if r.desenho is not None and r.traco in v.curvas]

    def pontos(self, _caixa, x0: float, x1: float, ajuste: DaVista, so_x: bool = False) -> Iterable[Grupo]:
        v = self.vista
        f0, f1 = v._f(x0), v._f(x1)
        aqui = [r for r in self._resultados() if v.curvas[r.traco].isVisible()]
        if "picos" in ajuste.pontos:
            for r in aqui:
                f, nivel = _picos(r.curva, f0, f1, 1 if so_x else QUANTOS_PICOS)
                if len(f):
                    rotulos = tuple(idioma.t(N_("pico em {}")).format(formatar_si(x, "Hz", 7)) for x in f.tolist())
                    yield "pico_do_espectro", *self._na_vista(r, f, nivel), rotulos
        if not aqui:
            return
        fundamental = v.fundamental()
        if "harmonicos" in ajuste.pontos and fundamental:
            ordens = np.arange(max(1, int(np.ceil(f0 / fundamental))), int(np.floor(f1 / fundamental)) + 1)
            if 0 < len(ordens) <= 40:
                rotulos = tuple(idioma.t(N_("{}º harmônico")).format(n) for n in ordens.tolist())
                yield "harmonico", *self._na_curva(aqui[0], ordens * fundamental), rotulos
        if "bandas" in ajuste.pontos:
            k0 = max(0, int(np.ceil((f0 - PRIMEIRO_CENTRO) / LARGURA_DA_BANDA)))
            centros = np.arange(PRIMEIRO_CENTRO + k0 * LARGURA_DA_BANDA, min(f1, ULTIMO_CENTRO) + 1.0, LARGURA_DA_BANDA)
            if 0 < len(centros) <= 40:
                rotulos = tuple(
                    idioma.t(N_("centro da banda de {}")).format(formatar_si(c, "Hz", 4)) for c in centros.tolist()
                )
                yield "banda", *self._na_curva(aqui[0], centros), rotulos

    def _na_vista(self, r: ResultadoDoTraco, f: np.ndarray, nivel: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        y = self.vista.escalas.escala(r.traco).y
        x = np.log10(np.maximum(f, 1e-12)) if self.vista.opcoes.frequencia_log else f
        return x, y.k * nivel + y.c

    def _na_curva(self, r: ResultadoDoTraco, f: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        return self._na_vista(r, f, np.array([r.curva.nivel_em(x) for x in f.tolist()]))

    def curva(self, _caixa, _pego):
        return None

    def posicoes(self, _caixa, ajuste: DaVista) -> np.ndarray:
        """O x dos picos mais altos da janela visível (Alt e as setas)."""
        x0, x1 = self.vista.grafico.getViewBox().viewRange()[0]
        grupos = list(self.pontos(_caixa, x0, x1, ajuste))
        return np.concatenate([g[1] for g in grupos]) if grupos else np.empty(0)


def _picos(d, f0: float, f1: float, quantos: int) -> tuple[np.ndarray, np.ndarray]:
    """Os ``quantos`` máximos locais mais altos do desenho ``d`` entre ``f0`` e ``f1``, na ordem da frequência."""
    if f1 < d.f0 or f0 > d.f0 + d.df * (len(d.niveis) - 1):
        return np.empty(0), np.empty(0)
    a, b = max(d.indice(f0), 1), min(d.indice(f1), len(d.niveis) - 2)
    if b < a:
        return np.empty(0), np.empty(0)
    y = np.asarray(d.niveis[a - 1 : b + 2], dtype=float)
    i = np.flatnonzero((y[1:-1] >= y[:-2]) & (y[1:-1] > y[2:]))
    if len(i) > quantos:
        i = np.sort(i[np.argpartition(y[i + 1], -quantos)[-quantos:]])
    return d.f0 + d.df * (a + i), y[i + 1]


__all__ = ["PontosDoEspectro"]
