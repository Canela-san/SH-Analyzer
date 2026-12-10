"""O mapa da página desenhada (docs/gui-melhorias.md, 5.2): onde ficou cada coisa que o mouse escolhe, arrasta ou
edita na página da figura, sem Qt.

**Os elementos** (:class:`Elemento`), cada um com a caixa em pixels da página (de cima para baixo, no dpi dela):

* ``eixo``: a área dos dados de um eixo do painel (o arrasto anda com os limites; a roda, com o Ctrl, os amplia);
* ``rotulo``, ``nome_x`` e ``nome_y``: o rótulo do painel e os nomes dos eixos (o arrasto os desloca; o duplo
  clique os edita);
* ``legenda`` e ``entrada`` (uma linha dela, com o traço em ``chave``);
* ``anotacao`` (o id em ``chave``) e ``inset``;
* ``titulo`` (o título do painel, no meio) e ``texto_livre`` (um texto da figura, fora dos eixos: o id em ``chave``,
  sem painel);
* ``divisao_linha`` e ``divisao_coluna`` (entre as linhas ou colunas da grade, o número da de baixo ou da direita em
  ``chave``) e ``fundo`` (a borda de baixo da página): uma caixa sem espessura, que a página engrossa.

Cada elemento de um painel leva o :class:`MapaDoEixo` do eixo dele: a conversão entre os pixels e as unidades sem
prefixo (s, Hz, V), que o arrasto usa.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .desenho_da_figura import titulo_do_eixo

if TYPE_CHECKING:
    from matplotlib.transforms import Bbox


TIPOS = (
    "texto_livre",
    "entrada",
    "legenda",
    "rotulo",
    "titulo",
    "nome_x",
    "nome_y",
    "anotacao",
    "inset",
    "divisao_linha",
    "divisao_coluna",
    "fundo",
    "eixo",
)
"""Os tipos, na ordem em que o clique os prefere (a entrada antes da legenda, o texto antes do eixo)."""
EDITAVEIS = ("rotulo", "titulo", "nome_x", "nome_y", "anotacao", "entrada", "texto_livre")
MOVEIS = ("legenda", "rotulo", "nome_x", "nome_y", "anotacao", "inset", "texto_livre")
"""Os que as setas do teclado também movem."""
LINHAS = ("divisao_linha", "divisao_coluna", "fundo")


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

    @property
    def identidade(self) -> tuple[str, str, str]:
        """O que o acha de novo depois de outro desenho (a caixa muda; o tipo, o painel e a chave não)."""
        return (self.tipo, self.painel, self.chave)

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
    from matplotlib.transforms import Bbox

    renderizador = mpl.canvas.get_renderer()
    altura, largura = float(mpl.bbox.height), float(mpl.bbox.width)
    saida: list[Elemento] = []
    for id_, eixos in grupos.items():
        mapas = [_mapa_do_eixo(ax, altura) for ax in eixos]
        um = len(eixos) == 1
        for k, (ax, mapa) in enumerate(zip(eixos, mapas, strict=True)):
            saida.append(Elemento("eixo", mapa.caixa, id_, str(k), eixo=mapa))
            legenda = ax.get_legend()
            if legenda is not None and legenda.get_visible() and not getattr(legenda, "_sh_unica", False):
                caixa = legenda.get_window_extent(renderizador)
                saida.append(Elemento("legenda", _caixa(caixa, altura), id_, str(k), eixo=mapa))
                tracos = getattr(legenda, "_sh_tracos", [])
                for texto, alca, traco in zip(legenda.get_texts(), legenda.legend_handles, tracos, strict=False):
                    if not traco:
                        continue
                    partes = [texto.get_window_extent(renderizador)]
                    if alca is not None:
                        partes.append(alca.get_window_extent(renderizador))
                    caixa = Bbox.union([b for b in partes if _valida(b)])
                    saida.append(
                        Elemento("entrada", _caixa(caixa, altura), id_, traco, texto.get_text(), mapa, editavel=True)
                    )
            por_anotacao: dict[str, list] = {}
            for artista in ax.get_children():
                livre = getattr(artista, "_sh_texto_livre", None)
                if livre is not None and artista.get_visible():
                    try:
                        b = artista.get_window_extent(renderizador)
                    except (RuntimeError, ValueError):
                        b = None
                    if b is not None and _valida(b) and b.width > 0:
                        saida.append(
                            Elemento("texto_livre", _caixa(b, altura), "", livre, artista.get_text(), editavel=True)
                        )
                    continue
                dono = getattr(artista, "_sh_anotacao", None)
                if dono is not None and artista.get_visible():
                    try:
                        b = artista.get_window_extent(renderizador)
                    except (RuntimeError, ValueError):
                        continue
                    if _valida(b) and (b.width > 0 or b.height > 0):
                        por_anotacao.setdefault(dono, []).append(b)
            for dono, partes in por_anotacao.items():
                saida.append(
                    Elemento("anotacao", _caixa(Bbox.union(partes), altura), id_, dono, eixo=mapa, editavel=True)
                )
            for dentro in ax.child_axes:
                if getattr(dentro, "_sh_e_inset", False):
                    saida.append(Elemento("inset", _caixa(dentro.bbox, altura), id_, str(k), eixo=mapa))
            rotulo_y = ax.yaxis.label
            if rotulo_y.get_visible() and rotulo_y.get_text():
                saida.append(
                    Elemento(
                        "nome_y",
                        _caixa(rotulo_y.get_window_extent(renderizador), altura),
                        id_,
                        str(k),
                        rotulo_y.get_text(),
                        mapa,
                        editavel=um,
                    )
                )
        titulo = titulo_do_eixo(eixos[0])
        if titulo.get_visible() and titulo.get_text():
            saida.append(
                Elemento(
                    "rotulo",
                    _caixa(titulo.get_window_extent(renderizador), altura),
                    id_,
                    "",
                    titulo.get_text(),
                    mapas[0],
                    editavel=True,
                )
            )
        do_meio = eixos[0].title
        if do_meio.get_visible() and do_meio.get_text():
            saida.append(
                Elemento(
                    "titulo",
                    _caixa(do_meio.get_window_extent(renderizador), altura),
                    id_,
                    "",
                    do_meio.get_text(),
                    mapas[0],
                    editavel=True,
                )
            )
        rotulo_x = eixos[-1].xaxis.label
        if rotulo_x.get_visible() and rotulo_x.get_text():
            saida.append(
                Elemento(
                    "nome_x",
                    _caixa(rotulo_x.get_window_extent(renderizador), altura),
                    id_,
                    "",
                    rotulo_x.get_text(),
                    mapas[-1],
                    editavel=True,
                )
            )
    linhas, colunas = grade
    for r in range(1, linhas):
        de_cima = [caixas[i][3] for i, c in celulas.items() if i in caixas and c[0] + c[2] == r]
        de_baixo = [caixas[i][1] for i, c in celulas.items() if i in caixas and c[0] == r]
        if de_cima and de_baixo:
            y = (max(de_cima) + min(de_baixo)) / 2
            saida.append(Elemento("divisao_linha", (0.0, y, largura, y), chave=str(r)))
    for c_ in range(1, colunas):
        da_esquerda = [caixas[i][2] for i, c in celulas.items() if i in caixas and c[1] + c[3] == c_]
        da_direita = [caixas[i][0] for i, c in celulas.items() if i in caixas and c[1] == c_]
        if da_esquerda and da_direita:
            x = (max(da_esquerda) + min(da_direita)) / 2
            saida.append(Elemento("divisao_coluna", (x, 0.0, x, altura), chave=str(c_)))
    saida.append(Elemento("fundo", (0.0, altura, largura, altura)))
    return ordenar(saida)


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
