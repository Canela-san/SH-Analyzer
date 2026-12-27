"""O mapa da página desenhada (docs/gui-melhorias.md, 5.2): onde ficou cada coisa que o mouse escolhe, arrasta ou
edita na página da figura, sem Qt.

**Os elementos** (:class:`Elemento`), cada um com a caixa em pixels da página (de cima para baixo, no dpi dela):

* ``eixo``: a área dos dados de um eixo do painel (o arrasto anda com os limites; a roda, com o Ctrl, os amplia);
* ``rotulo``, ``nome_x`` e ``nome_y``: o rótulo do painel e os nomes dos eixos (o arrasto os desloca; o duplo
  clique os edita);
* ``legenda`` e ``entrada`` (uma linha dela, com o traço em ``chave``);
* ``anotacao`` (o id em ``chave``) e ``inset``;
* ``titulo`` (o título do painel, no meio);
* ``curva`` (o traço em ``chave``): vale pela distância até os ``pontos`` dela, e não pela caixa;
* ``numeros_x`` e ``numeros_y`` (a faixa dos números de um eixo, entre ele e o nome);
* ``divisao_linha`` e ``divisao_coluna`` (entre as linhas ou colunas da grade, o número da de baixo ou da direita em
  ``chave``) e ``fundo`` (a borda de baixo da página): uma caixa sem espessura, que a página engrossa.

Cada elemento de um painel leva o :class:`MapaDoEixo` do eixo dele: a conversão entre os pixels e as unidades sem
prefixo (s, Hz, V), que o arrasto usa.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from .desenho_da_figura import titulo_do_eixo

if TYPE_CHECKING:
    from matplotlib.transforms import Bbox


TIPOS = (
    "entrada",
    "legenda",
    "rotulo",
    "titulo",
    "nome_x",
    "nome_y",
    "anotacao",
    "inset",
    "curva",
    "divisao_linha",
    "divisao_coluna",
    "fundo",
    "numeros_x",
    "numeros_y",
    "eixo",
)
"""Os tipos, na ordem em que o clique os prefere (a entrada antes da legenda, o texto antes do eixo)."""
EDITAVEIS = ("rotulo", "titulo", "nome_x", "nome_y", "anotacao", "entrada")
MOVEIS = ("legenda", "rotulo", "nome_x", "nome_y", "anotacao", "inset")
"""Os que as setas do teclado também movem."""
LINHAS = ("divisao_linha", "divisao_coluna", "fundo")
DO_PAINEL = ("curva", "numeros_x", "numeros_y", "eixo")
"""O corpo do painel: o clique escolhe a parte, e o arrasto é o do painel (ou o dos limites dele)."""


@dataclass(frozen=True)
class MapaDoEixo:
    """Um eixo na página: a caixa (pixels, de cima para baixo), os limites nas unidades sem prefixo, as escalas e o
    que o arrasto muda (``arrasta_x``: os ``limites_x`` do painel; ``arrasta_y``: os ``limites_y``)."""

    caixa: tuple[float, float, float, float]
    x: tuple[float, float]
    y: tuple[float, float]
    log_x: bool = False
    log_y: bool = False
    arrasta_x: bool = False
    arrasta_y: bool = False

    @staticmethod
    def _ida(v: float, log: bool) -> float:
        return math.log10(v) if log else v

    @staticmethod
    def _volta(v: float, log: bool) -> float:
        return 10.0**v if log else v

    def fracao(self, px: float, py: float) -> tuple[float, float]:
        """O ponto em fração do eixo (0 a 1, da esquerda para a direita e de baixo para cima)."""
        x0, y0, x1, y1 = self.caixa
        return ((px - x0) / max(x1 - x0, 1e-9), (y1 - py) / max(y1 - y0, 1e-9))

    def dados(self, px: float, py: float) -> tuple[float, float]:
        """O ponto nas unidades do eixo."""
        fx, fy = self.fracao(px, py)
        return (self._no_eixo(fx, self.x, self.log_x), self._no_eixo(fy, self.y, self.log_y))

    def _no_eixo(self, f: float, limites: tuple[float, float], log: bool) -> float:
        a, b = self._ida(limites[0], log), self._ida(limites[1], log)
        return self._volta(a + f * (b - a), log)

    def mover(self, x: float, y: float, dx_px: float, dy_px: float) -> tuple[float, float]:
        """``(x, y)`` andado ``(dx_px, dy_px)`` pixels (o y para baixo), nas unidades do eixo."""
        x0, y0, x1, y1 = self.caixa
        return (
            self._andar(x, dx_px / max(x1 - x0, 1e-9), self.x, self.log_x),
            self._andar(y, -dy_px / max(y1 - y0, 1e-9), self.y, self.log_y),
        )

    def _andar(self, v: float, f: float, limites: tuple[float, float], log: bool) -> float:
        if log and v <= 0:
            return v
        a, b = self._ida(limites[0], log), self._ida(limites[1], log)
        return self._volta(self._ida(v, log) + f * (b - a), log)

    def arrastado(self, dx_px: float, dy_px: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """Os limites depois de arrastar os dados ``(dx_px, dy_px)`` pixels: eles andam ao contrário da mão."""
        return (
            (self._andar(self.x[0], *self._passo(-dx_px, 0)), self._andar(self.x[1], *self._passo(-dx_px, 0))),
            (self._andar(self.y[0], *self._passo(dy_px, 1)), self._andar(self.y[1], *self._passo(dy_px, 1))),
        )

    def _passo(self, d_px: float, qual: int):
        x0, y0, x1, y1 = self.caixa
        lado = (x1 - x0) if qual == 0 else (y1 - y0)
        return (d_px / max(lado, 1e-9), self.x if qual == 0 else self.y, self.log_x if qual == 0 else self.log_y)

    def ampliado(self, px: float, py: float, fator: float) -> tuple[tuple[float, float], tuple[float, float]]:
        """Os limites ampliados ``fator`` vezes (menor que 1: mais perto) em volta do ponto ``(px, py)``."""
        cx, cy = self.dados(px, py)

        def em_volta(c: float, limites: tuple[float, float], log: bool) -> tuple[float, float]:
            ic = self._ida(c, log)
            a, b = (self._volta(ic + (self._ida(v, log) - ic) * fator, log) for v in limites)
            return (a, b)

        return em_volta(cx, self.x, self.log_x), em_volta(cy, self.y, self.log_y)


@dataclass(frozen=True)
class Elemento:
    tipo: str
    caixa: tuple[float, float, float, float]
    painel: str = ""
    chave: str = ""
    texto: str = ""
    eixo: MapaDoEixo | None = None
    editavel: bool = False
    pontos: np.ndarray | None = field(default=None, compare=False, repr=False)  # a curva: (n, 2) em pixels

    @property
    def identidade(self) -> tuple[str, str, str]:
        """O que o acha de novo depois de outro desenho (a caixa muda; o tipo, o painel e a chave não)."""
        return (self.tipo, self.painel, self.chave)

    def distancia(self, px: float, py: float, folga: float) -> float:
        """Quantos pixels do ponto até a curva (infinito: mais que a ``folga``). Sem ``pontos``, vale a caixa: zero."""
        if self.pontos is None:
            return 0.0
        alvo, a, b = np.array([px, py]), self.pontos[:-1], self.pontos[1:]
        alcanca = (np.minimum(a, b) <= alvo + folga).all(axis=1) & (np.maximum(a, b) >= alvo - folga).all(axis=1)
        a, d = a[alcanca], (b - a)[alcanca]
        if not len(a):
            return math.inf
        t = np.clip(((alvo - a) * d).sum(axis=1) / np.maximum((d * d).sum(axis=1), 1e-12), 0.0, 1.0)
        menor = float(np.hypot(*(a + t[:, None] * d - alvo).T).min())
        return menor if menor <= folga else math.inf

    @property
    def area(self) -> float:
        x0, y0, x1, y1 = self.caixa
        return max(x1 - x0, 0.0) * max(y1 - y0, 0.0)


def _caixa(bbox: Bbox, altura: float) -> tuple[float, float, float, float]:
    return (float(bbox.x0), float(altura - bbox.y1), float(bbox.x1), float(altura - bbox.y0))


def _valida(bbox) -> bool:
    return bbox is not None and all(math.isfinite(v) for v in bbox.bounds) and bbox.width >= 0 and bbox.height >= 0


def _mapa_do_eixo(ax, altura: float) -> MapaDoEixo:
    fator_x, fator_y, arrasta_x, arrasta_y = getattr(ax, "_sh_eixo", (1.0, 1.0, False, False))
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    return MapaDoEixo(
        _caixa(ax.bbox, altura),
        (x0 / fator_x, x1 / fator_x),
        (y0 / fator_y, y1 / fator_y),
        ax.get_xscale() == "log",
        ax.get_yscale() == "log",
        arrasta_x,
        arrasta_y,
    )


def mapear(
    mpl,
    grupos: dict[str, list],
    celulas: dict[str, tuple[int, int, int, int]],
    grade: tuple[int, int],
    caixas: dict[str, tuple[float, float, float, float]],
) -> list[Elemento]:
    """Os elementos da página ``mpl`` já desenhada (no dpi dela): ``grupos``, os eixos de cada painel (de cima para
    baixo); ``celulas``, onde cada painel fica na grade; ``caixas``, a caixa de cada painel (as divisões da grade
    ficam no meio do vão entre elas)."""
    altura, largura = float(mpl.bbox.height), float(mpl.bbox.width)
    regua = _Regua(mpl.canvas.get_renderer(), altura)
    saida: list[Elemento] = []
    for id_, eixos in grupos.items():
        mapas = [_mapa_do_eixo(ax, altura) for ax in eixos]
        for k, (ax, mapa) in enumerate(zip(eixos, mapas, strict=True)):
            saida.append(Elemento("eixo", mapa.caixa, id_, str(k), eixo=mapa))
            saida.extend(_da_legenda(ax, regua, id_, k, mapa))
            saida.extend(_das_anotacoes(ax, regua, id_, mapa))
            for dentro in ax.child_axes:
                if getattr(dentro, "_sh_e_inset", False):
                    saida.append(Elemento("inset", _caixa(dentro.bbox, altura), id_, str(k), eixo=mapa))
            saida.extend(_das_curvas(mpl, ax, altura, id_, mapa))
            nome = list(_do_texto("nome_y", ax.yaxis.label, regua, id_, mapa, str(k), editavel=len(eixos) == 1))
            x0, y0, _x1, y1 = mapa.caixa
            fora = nome[0].caixa[2] if nome else caixas[id_][0] if id_ in caixas else x0
            saida += [*nome, *_dos_numeros("numeros_y", (fora, y0, x0, y1), id_, mapa, str(k))]
        saida.extend(_do_texto("rotulo", titulo_do_eixo(eixos[0]), regua, id_, mapas[0]))
        saida.extend(_do_texto("titulo", eixos[0].title, regua, id_, mapas[0]))
        nome = list(_do_texto("nome_x", eixos[-1].xaxis.label, regua, id_, mapas[-1]))
        x0, _y0, x1, y1 = mapas[-1].caixa
        fora = nome[0].caixa[1] if nome else caixas[id_][3] if id_ in caixas else y1
        saida += [*nome, *_dos_numeros("numeros_x", (x0, y1, x1, fora), id_, mapas[-1])]
    saida.extend(_as_divisoes(celulas, grade, caixas, largura, altura))
    saida.append(Elemento("fundo", (0.0, altura, largura, altura)))
    return ordenar(saida)


@dataclass(frozen=True)
class _Regua:
    """Como medir um artista da página: o renderizador e a altura dela."""

    renderizador: Any
    altura: float

    def caixa(self, artista) -> tuple[float, float, float, float]:
        return _caixa(artista.get_window_extent(self.renderizador), self.altura)

    def da_caixa(self, artista) -> Any | None:
        """A caixa do Matplotlib, ``None`` se o artista não a tem (fora da página, ou ainda sem desenho)."""
        try:
            b = artista.get_window_extent(self.renderizador)
        except (RuntimeError, ValueError):
            return None
        return b if _valida(b) else None


def _do_texto(
    tipo: str, texto, regua: _Regua, id_: str, mapa: MapaDoEixo, chave: str = "", editavel: bool = True
) -> Iterator[Elemento]:
    if texto.get_visible() and texto.get_text():
        yield Elemento(tipo, regua.caixa(texto), id_, chave, texto.get_text(), mapa, editavel=editavel)


def _dos_numeros(tipo: str, caixa, id_: str, mapa: MapaDoEixo, chave: str = "") -> Iterator[Elemento]:
    """A faixa entre o eixo e o nome dele, sem medir cada número (nenhuma, se o nome foi arrastado para dentro)."""
    x0, y0, x1, y1 = caixa
    if x1 - x0 >= 1.0 and y1 - y0 >= 1.0:
        yield Elemento(tipo, caixa, id_, chave, eixo=mapa)


def _das_curvas(mpl, ax, altura: float, id_: str, mapa: MapaDoEixo) -> Iterator[Elemento]:
    """As curvas do eixo e as do gêmeo dele (o y da direita), com os pontos como estão na página."""
    x0, y0, x1, y1 = mapa.caixa
    for dono in (a for a in mpl.axes if a.bbox.bounds == ax.bbox.bounds):
        for linha in dono.lines:
            traco = getattr(linha, "_sh_traco", None)
            if traco is None or not linha.get_visible():
                continue
            vestido = getattr(linha, "_sh_vestido", None)
            partes = [linha] if vestido is None or vestido.acima is None else [linha, vestido.acima]
            with np.errstate(all="ignore"):  # o log de um valor que não é positivo: fica sem ponto
                pontos = np.concatenate([_em_pixels(p, altura) for p in partes])
            dentro = pontos[np.isfinite(pontos).all(axis=1)]
            if not len(dentro):
                continue
            (a, b), (c, d) = (
                np.clip(dentro.min(axis=0), (x0, y0), (x1, y1)),
                np.clip(dentro.max(axis=0), (x0, y0), (x1, y1)),
            )
            nome = str(linha.get_label())
            yield Elemento("curva", (float(a), float(b), float(c), float(d)), id_, traco, nome, mapa, pontos=pontos)


def _em_pixels(linha, altura: float) -> np.ndarray:
    """Os pontos da linha em pixels da página, de cima para baixo, e um buraco no fim (as partes não se ligam)."""
    pontos = np.asarray(linha.get_transform().transform(linha.get_xydata()), dtype=float).reshape(-1, 2)
    pontos[:, 1] = altura - pontos[:, 1]
    return np.concatenate([pontos, [[np.nan, np.nan]]])


def _da_legenda(ax, regua: _Regua, id_: str, k: int, mapa: MapaDoEixo) -> Iterator[Elemento]:
    """A legenda do eixo e a entrada de cada traço nela (a única da página é de todos: fica de fora)."""
    from matplotlib.transforms import Bbox

    legenda = ax.get_legend()
    if legenda is None or not legenda.get_visible() or getattr(legenda, "_sh_unica", False):
        return
    yield Elemento("legenda", regua.caixa(legenda), id_, str(k), eixo=mapa)
    tracos = getattr(legenda, "_sh_tracos", [])
    for texto, alca, traco in zip(legenda.get_texts(), legenda.legend_handles, tracos, strict=False):
        if not traco:
            continue
        partes = [a.get_window_extent(regua.renderizador) for a in (texto, alca) if a is not None]
        caixa = Bbox.union([b for b in partes if _valida(b)])
        yield Elemento("entrada", _caixa(caixa, regua.altura), id_, traco, texto.get_text(), mapa, editavel=True)


def _das_anotacoes(ax, regua: _Regua, id_: str, mapa: MapaDoEixo) -> Iterator[Elemento]:
    """Cada anotação com a caixa de todos os artistas dela."""
    from matplotlib.transforms import Bbox

    por_anotacao: dict[str, list] = {}
    for artista in ax.get_children():
        dono = getattr(artista, "_sh_anotacao", None)
        if dono is None or not artista.get_visible():
            continue
        b = regua.da_caixa(artista)
        if b is not None and (b.width > 0 or b.height > 0):
            por_anotacao.setdefault(str(dono), []).append(b)
    for dono, partes in por_anotacao.items():
        yield Elemento("anotacao", _caixa(Bbox.union(partes), regua.altura), id_, dono, eixo=mapa, editavel=True)


def _as_divisoes(
    celulas: dict[str, tuple[int, int, int, int]],
    grade: tuple[int, int],
    caixas: dict[str, tuple[float, float, float, float]],
    largura: float,
    altura: float,
) -> Iterator[Elemento]:
    """As divisões da grade, no meio do vão entre os painéis de um lado e do outro dela."""

    def meio(n: int, eixo: int) -> float | None:  # eixo 0: entre as linhas; 1: entre as colunas
        antes = [caixas[i][3 - eixo] for i, c in celulas.items() if i in caixas and c[eixo] + c[eixo + 2] == n]
        depois = [caixas[i][1 - eixo] for i, c in celulas.items() if i in caixas and c[eixo] == n]
        return (max(antes) + min(depois)) / 2 if antes and depois else None

    linhas, colunas = grade
    for r in range(1, linhas):
        if (y := meio(r, 0)) is not None:
            yield Elemento("divisao_linha", (0.0, y, largura, y), chave=str(r))
    for c in range(1, colunas):
        if (x := meio(c, 1)) is not None:
            yield Elemento("divisao_coluna", (x, 0.0, x, altura), chave=str(c))


def ordenar(elementos: list[Elemento]) -> list[Elemento]:
    """Na ordem do clique: pelo tipo (:data:`TIPOS`) e, no mesmo tipo, o menor primeiro."""
    return sorted(elementos, key=lambda e: (TIPOS.index(e.tipo), e.area))


def pesos_arrastados(pesos: tuple[float, ...], n: int, k: int, d_px: float, total_px: float) -> tuple[float, ...]:
    """Os pesos das ``n`` linhas (ou colunas) da grade depois de arrastar a divisão ``k`` (entre a ``k - 1`` e a
    ``k``) ``d_px`` pixels, numa grade de ``total_px``: a de antes cresce, a de depois diminui (cada uma com pelo
    menos um décimo da média). Vazio quando voltam todos a 1."""
    atuais = list(pesos) if len(pesos) == n else [1.0] * n
    soma = sum(atuais)
    em_px = [p / soma * total_px for p in atuais]
    par = em_px[k - 1] + em_px[k]
    minimo = 0.1 * total_px / n
    em_px[k - 1] = min(max(em_px[k - 1] + d_px, minimo), par - minimo)
    em_px[k] = par - em_px[k - 1]
    media = sum(em_px) / n
    novos = tuple(round(min(max(v / media, 0.1), 10.0), 3) for v in em_px)
    return () if all(abs(v - 1.0) < 1e-3 for v in novos) else novos
