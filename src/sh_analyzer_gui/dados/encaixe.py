"""As guias de alinhamento (docs/plan-v1.5.md, ANG-02), sem Qt: o que se arrasta para perto da borda ou do meio de um
vizinho, da página ou das margens encaixa ali, e também onde os vãos com os vizinhos ficam iguais. Em qualquer unidade: as
Figuras usam milímetros, e a Análise, pixels. O y é para baixo.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

Caixa = tuple[float, float, float, float]
"""``(x0, y0, x1, y1)``."""


@dataclass(frozen=True)
class Guia:
    """A linha em que o item encaixou: em ``x`` ou ``y`` igual a ``valor``, desenhada de ``de`` a ``ate`` na outra direção."""

    eixo: str
    valor: float
    de: float
    ate: float


@dataclass(frozen=True)
class Vao:
    """Um dos vãos iguais: de ``de`` a ``ate`` no ``eixo``, na altura ``em`` da outra direção."""

    eixo: str
    de: float
    ate: float
    em: float

    @property
    def tamanho(self) -> float:
        return self.ate - self.de


@dataclass(frozen=True)
class Encaixe:
    """Quanto o item ainda anda para encaixar, e o que mostrar."""

    dx: float = 0.0
    dy: float = 0.0
    guias: tuple[Guia, ...] = ()
    vaos: tuple[Vao, ...] = ()


def _virada(c: Caixa) -> Caixa:
    """A caixa com o x e o y trocados: a conta de uma direção serve para a outra."""
    return c[1], c[0], c[3], c[2]


def _linhas(
    outras: Sequence[Caixa], lado: float, margens: tuple[float, float] | None
) -> list[tuple[float, float, float]]:
    """As linhas verticais em que se encaixa: ``(valor, de, ate)``, as dos vizinhos com a altura deles."""
    saida = [(v, y0, y1) for x0, y0, x1, y1 in outras for v in (x0, (x0 + x1) / 2, x1)]
    inf = float("inf")
    saida += [(v, inf, -inf) for v in (0.0, lado / 2, lado)]
    if margens is not None:
        saida += [(margens[0], inf, -inf), (lado - margens[1], inf, -inf)]
    return saida


def _numa_direcao(
    movida: Caixa, proprios: Iterable[float], outras: Sequence[Caixa], lado: float, margens, grude: float, eixo: str
) -> tuple[float, tuple[Guia, ...]] | None:
    perto = [(valor - p, valor) for valor, _de, _ate in _linhas(outras, lado, margens) for p in proprios]
    perto = [(d, v) for d, v in perto if abs(d) <= grude]
    if not perto:
        return None
    d = min(perto, key=lambda p: abs(p[0]))[0]
    usadas = {v for outro, v in perto if abs(outro - d) < 1e-6}
    guias = []
    for v in sorted(usadas):
        iguais = [(de, ate) for valor, de, ate in _linhas(outras, lado, margens) if abs(valor - v) < 1e-6]
        guias.append(Guia(eixo, v, min(movida[1], *(a for a, _b in iguais)), max(movida[3], *(b for _a, b in iguais))))
    return d, tuple(guias)


def _vaos_iguais(
    movida: Caixa, outras: Sequence[Caixa], grude: float, eixo: str
) -> tuple[float, tuple[Vao, ...]] | None:
    """O lugar em que os vãos com os vizinhos da mesma faixa ficam iguais: no meio de dois, ou à mesma distância que há
    entre os dois de um lado."""
    x0, y0, x1, y1 = movida
    largura = x1 - x0
    faixa = sorted((o for o in outras if o[1] < y1 and o[3] > y0), key=lambda o: (o[0], o[2]))
    antes = sorted((o for o in faixa if (o[0] + o[2]) / 2 < (x0 + x1) / 2), key=lambda o: o[2])
    depois = [o for o in faixa if (o[0] + o[2]) / 2 >= (x0 + x1) / 2]
    achados: list[tuple[float, list[tuple[float, float]]]] = []
    if antes and depois:
        esquerda, direita = antes[-1][2], depois[0][0]
        vao = (direita - esquerda - largura) / 2
        if vao > 0:
            achados.append((esquerda + vao - x0, [(esquerda, esquerda + vao), (direita - vao, direita)]))
    if len(antes) > 1 and (vao := antes[-1][0] - antes[-2][2]) > 0:
        fim = antes[-1][2]
        achados.append((fim + vao - x0, [(antes[-2][2], antes[-1][0]), (fim, fim + vao)]))
    if len(depois) > 1 and (vao := depois[1][0] - depois[0][2]) > 0:
        comeco = depois[0][0]
        achados.append((comeco - vao - x1, [(comeco - vao, comeco), (depois[0][2], depois[1][0])]))
    achados = [a for a in achados if abs(a[0]) <= grude]
    if not achados:
        return None
    d, vaos = min(achados, key=lambda a: abs(a[0]))
    return d, tuple(Vao(eixo, a, b, (y0 + y1) / 2) for a, b in vaos)


def encaixar(
    movida: Caixa,
    outras: Sequence[Caixa],
    pagina: tuple[float, float],
    margens: tuple[float, ...],
    grude: float,
    *,
    vaos: bool = True,
) -> Encaixe:
    """O encaixe da caixa ``movida`` a até ``grude`` de uma linha: as bordas e o meio dela com os das ``outras``, da
    ``pagina`` e das ``margens`` (esquerda, cima, direita, baixo; vazias: nenhuma); sem linha, os vãos iguais."""
    partes: dict[str, tuple[float, tuple[Guia, ...], tuple[Vao, ...]]] = {}
    for eixo, m, vizinhas, lado, k in (
        ("x", movida, list(outras), pagina[0], 0),
        ("y", _virada(movida), [_virada(o) for o in outras], pagina[1], 1),
    ):
        das_margens = (margens[k], margens[k + 2]) if margens else None
        proprios = (m[0], (m[0] + m[2]) / 2, m[2])
        achado = _numa_direcao(m, proprios, vizinhas, lado, das_margens, grude, eixo)
        if achado is not None:
            partes[eixo] = (achado[0], achado[1], ())
        elif vaos and (iguais := _vaos_iguais(m, vizinhas, grude, eixo)) is not None:
            partes[eixo] = (iguais[0], (), iguais[1])
        else:
            partes[eixo] = (0.0, (), ())
    dx, dy = partes["x"][0], partes["y"][0]
    guias = tuple(g for eixo in "xy" for g in partes[eixo][1])
    return Encaixe(dx, dy, _no_lugar(guias, dx, dy), partes["x"][2] + partes["y"][2])


def deslocar(e: Encaixe, x: float, y: float) -> Encaixe:
    """As linhas e os vãos levados para outra origem (o encaixe se faz a partir do canto da área)."""

    def no_eixo(eixo: str) -> tuple[float, float]:
        return (x, y) if eixo == "x" else (y, x)

    guias = tuple(Guia(g.eixo, g.valor + (k := no_eixo(g.eixo))[0], g.de + k[1], g.ate + k[1]) for g in e.guias)
    vaos = tuple(Vao(v.eixo, v.de + (k := no_eixo(v.eixo))[0], v.ate + k[0], v.em + k[1]) for v in e.vaos)
    return Encaixe(e.dx, e.dy, guias, vaos)


def _no_lugar(guias: tuple[Guia, ...], dx: float, dy: float) -> tuple[Guia, ...]:
    """As guias esticadas até onde o item fica depois de encaixar na outra direção."""
    saida = []
    for g in guias:
        d = dy if g.eixo == "x" else dx
        saida.append(Guia(g.eixo, g.valor, min(g.de, g.de + d), max(g.ate, g.ate + d)))
    return tuple(saida)


def encaixar_ponto(
    ponto: tuple[float, float],
    outras: Sequence[Caixa],
    pagina: tuple[float, float],
    margens: tuple[float, ...],
    grude: float,
    eixos: str = "xy",
) -> Encaixe:
    """Um ponto (a alça que se puxa, a ponta de uma linha) nas mesmas linhas, só nas direções ``eixos``."""
    x, y = ponto
    e = encaixar((x, y, x, y), outras, pagina, margens, grude, vaos=False)
    return Encaixe(
        e.dx if "x" in eixos else 0.0, e.dy if "y" in eixos else 0.0, tuple(g for g in e.guias if g.eixo in eixos)
    )


__all__ = ["Caixa", "Encaixe", "Guia", "Vao", "deslocar", "encaixar", "encaixar_ponto"]
