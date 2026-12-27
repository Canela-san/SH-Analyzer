"""A aparência do traço (``dados/aparencia_do_traco.py``) na figura: o que ele tem na Análise, a página herda, e o estilo do
painel ainda ganha dela.

Só com linhas, polígonos e um texto do Matplotlib, que o pacote e o PGFPlots sabem refazer: o contorno é uma linha por
baixo; o que passa do limite, uma linha da outra cor (a principal para nele); a área, um polígono. Um pixel da tela vale a
espessura de linha do estilo da figura: a de 3 px sai três vezes mais grossa que a de fábrica.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np

from ..aparencia_do_traco import (
    COM_MARCADORES,
    FOLGA_DO_CONTORNO,
    OPACIDADE_DA_AREA,
    AparenciaDoTraco,
    passo_dos_marcadores,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.lines import Line2D
    from matplotlib.patches import Polygon
    from matplotlib.text import Annotation

    from .base import _Curva

DO_MATPLOTLIB = {"tracejado": "--", "pontilhado": ":", "traco_ponto": "-."}
MARCAS = {"circulo": "o", "quadrado": "s", "losango": "D", "triangulo": "^", "x": "x", "mais": "+"}
ORDEM_DA_LINHA = 2.0  # a do Matplotlib
Pontos = tuple[np.ndarray, np.ndarray, np.ndarray]
"""O x, o y e quais pontos têm marcador."""


def estilo_do_traco(a: AparenciaDoTraco, base_pt: float) -> dict[str, Any]:
    """O estilo da linha que a aparência pede. ``base_pt``: a espessura do estilo da figura, o "1 px" dela."""
    estilo: dict[str, Any] = {"linewidth": base_pt * a.espessura}
    if a.tracejado:
        estilo["linestyle"] = DO_MATPLOTLIB.get(a.traco) or (0, a.tracejado)
    if a.opacidade < 1:
        estilo["alpha"] = a.opacidade
    if a.ordem:
        estilo["zorder"] = ORDEM_DA_LINHA + 0.1 * a.ordem
    if a.desenho == "degraus" and a.limite is None:
        estilo["drawstyle"] = "steps-post"
    if a.desenho in COM_MARCADORES:
        estilo.update(marker=MARCAS[a.marcador], markersize=base_pt * a.tamanho)
        if a.desenho == "pontos":
            estilo["linestyle"] = "None"
    return estilo


def aplicar_o_estilo(linha: Line2D, estilo: dict[str, Any]) -> None:
    """Muda o estilo da linha e o do que a acompanha (o contorno, a cor do limite, a área e o nome)."""
    linha.set(**estilo)
    if "linestyle" in estilo:
        guardar_o_padrao(linha, estilo["linestyle"])
    if (vestido := getattr(linha, "_sh_vestido", None)) is not None:
        vestido.acompanhar()


def guardar_o_padrao(linha: Line2D, traco) -> None:
    """O ``get_linestyle`` de um padrão próprio devolve "--": o pacote e o PGFPlots leem daqui."""
    linha._sh_tracejado = [float(v) for v in traco[1]] if isinstance(traco, tuple) else None  # pyright: ignore[reportAttributeAccessIssue]


class Vestido:
    """O que acompanha uma ``linha`` com aparência. ``com_marcas``: os marcadores são os da aparência (o painel não pôs
    outros)."""

    def __init__(self, linha: Line2D, eixo: Axes, a: AparenciaDoTraco, base_pt: float, com_marcas: bool):
        self.linha, self.eixo, self.aparencia, self.base_pt, self.com_marcas = linha, eixo, a, base_pt, com_marcas
        self.contorno: Line2D | None = None
        self.acima: Line2D | None = None
        self.areas: list[tuple[Polygon, bool]] = []  # e se é a de cima do limite
        self.nome: Annotation | None = None

    @classmethod
    def por_baixo(cls, eixo: Axes, a: AparenciaDoTraco) -> Line2D | None:
        """O contorno, criado antes da linha: na mesma ordem dela, cobre só os traços de trás."""
        if not a.contorno or a.desenho == "pontos":
            return None
        zorder = ORDEM_DA_LINHA + 0.1 * a.ordem
        (contorno,) = eixo.plot([], [], color=eixo.get_facecolor(), label="_contorno", zorder=zorder)
        return contorno

    def por_cima(self) -> None:
        """A linha da outra cor e o nome, criados depois da linha."""
        if self.aparencia.limite is not None:
            (self.acima,) = self.eixo.plot([], [], color=self.aparencia.cor_do_limite, label="_acima_do_limite")
        if self.aparencia.nome_na_curva:
            self.nome = self.eixo.annotate(
                str(self.linha.get_label()),
                (0.0, 0.0),
                xytext=(-3, 4),
                textcoords="offset points",
                ha="right",
                va="bottom",
            )
            self.nome.set_in_layout(False)
        self.acompanhar()

    def acompanhar(self) -> None:
        """O estilo de agora da linha, no que a acompanha."""
        linha = self.linha
        if self.contorno is not None:
            self.contorno.set(
                linewidth=linha.get_linewidth() + 2 * FOLGA_DO_CONTORNO * self.base_pt,
                drawstyle=linha.get_drawstyle(),
                antialiased=linha.get_antialiased(),
            )
        if self.acima is not None:
            padrao = getattr(linha, "_sh_tracejado", None)
            traco = (0, tuple(padrao)) if padrao else linha.get_linestyle()
            self.acima.set(
                linewidth=linha.get_linewidth(),
                linestyle=traco,
                marker=linha.get_marker(),
                markersize=linha.get_markersize(),
                alpha=linha.get_alpha(),
                antialiased=linha.get_antialiased(),
                zorder=linha.get_zorder(),
            )
            guardar_o_padrao(self.acima, traco)
        for area, de_cima in self.areas:
            if not de_cima:
                area.set_facecolor(linha.get_color())
        if self.nome is not None:
            self.nome.set(text=str(linha.get_label()), color=linha.get_color())

    # ------------------------------------------------------------------ os dados

    def encher(self, x: np.ndarray, y: np.ndarray, marcas: np.ndarray, limite: float | None, denso: bool) -> None:
        """Os pontos, na unidade dos eixos (o ``limite`` também). ``denso``: há mais amostras que colunas de pixel."""
        a = self.aparencia
        if a.desenho == "hastes":
            x, y, marcas = _em_hastes(x, y, marcas)
        elif a.desenho == "degraus" and limite is not None:
            x, y, marcas = np.repeat(x, 2)[1:], np.repeat(y, 2)[:-1], np.repeat(marcas, 2)[1:]
        elif a.desenho == "pontos" and denso and self.linha.get_linestyle() in ("None", "none"):
            # Os pontos já se tocam: a linha que os cobre, com a grossura deles.
            largura = max(self.linha.get_linewidth(), self.base_pt * a.tamanho)
            self.linha._sh_padrao.update(linestyle="-", linewidth=largura)  # pyright: ignore[reportAttributeAccessIssue]
            aplicar_o_estilo(self.linha, {"linestyle": "-", "linewidth": largura})
        if self.contorno is not None:
            self.contorno.set_data(x, y)
        if a.desenho == "area":
            self._encher_a_area(x, y, limite)
        dentro: Pontos = (x, y, marcas)
        if limite is not None and self.acima is not None:
            dentro, fora = partir_no_limite(x, y, marcas, limite, a.dos_dois_lados)
            self._por(self.acima, fora)
        self._por(self.linha, dentro)
        if self.nome is not None:
            self._por_o_nome(x, y)

    def _por(self, linha: Line2D, pontos: Pontos) -> None:
        x, y, marcas = pontos
        linha.set_data(x, y)
        if self.com_marcas:
            linha.set_markevery(np.flatnonzero(marcas).tolist())

    def _por_o_nome(self, x: np.ndarray, y: np.ndarray) -> None:
        assert self.nome is not None
        a_vista = np.flatnonzero(np.isfinite(y) & (x <= max(self.eixo.get_xlim())))
        self.nome.set_visible(len(a_vista) > 0)
        if len(a_vista):
            self.nome.xy = (float(x[a_vista[-1]]), float(y[a_vista[-1]]))

    def _encher_a_area(self, x: np.ndarray, y: np.ndarray, limite: float | None) -> None:
        a = self.aparencia
        if limite is None or limite <= 0:
            partes = [(y, min(self.eixo.get_ylim()) if getattr(self.eixo, "_sh_ate_a_borda", False) else 0.0, False)]
        else:
            partes = [
                (np.clip(y, -limite if a.dos_dois_lados else None, limite), 0.0, False),
                (np.maximum(y, limite), limite, True),
            ]
            if a.dos_dois_lados:
                partes.append((np.minimum(y, -limite), -limite, True))
        for alturas, base, de_cima in partes:
            for poligono in _ate_a_base(x, alturas, base):
                self._por_a_area(poligono, de_cima)

    def _por_a_area(self, poligono: np.ndarray, de_cima: bool) -> None:
        from matplotlib.patches import Polygon

        area = Polygon(
            poligono,
            closed=True,
            facecolor=self.aparencia.cor_do_limite if de_cima else self.linha.get_color(),
            edgecolor="none",
            linewidth=0.0,
            alpha=OPACIDADE_DA_AREA * self.aparencia.opacidade,
            zorder=self.linha.get_zorder() - 0.05,  # atrás de todas as linhas da mesma ordem
        )
        self.eixo.add_patch(area)
        self.areas.append((area, de_cima))


# ---------------------------------------------------------------------- as contas


def _em_hastes(x: np.ndarray, y: np.ndarray, marcas: np.ndarray) -> Pontos:
    """Cada amostra, uma haste do zero até ela (o NaN separa uma da outra); o marcador fica na ponta."""
    ys = np.column_stack([np.zeros(len(y)), y, np.full(len(y), np.nan)]).ravel()
    tres = np.zeros(3 * len(x), dtype=bool)
    tres[1::3] = marcas
    return np.repeat(x, 3), ys, tres


def _ate_a_base(x: np.ndarray, y: np.ndarray, base: float) -> list[np.ndarray]:
    """Os polígonos entre a curva e a ``base``, um para cada trecho sem buraco."""
    finitos = np.isfinite(y)
    cortes = np.flatnonzero(np.diff(finitos.astype(np.int8))) + 1
    poligonos = []
    for trecho in np.split(np.arange(len(x)), cortes):
        if len(trecho) < 2 or not finitos[trecho[0]] or np.all(y[trecho] == base):
            continue
        xs, ys = x[trecho], y[trecho]
        poligonos.append(np.column_stack([np.r_[xs[0], xs, xs[-1]], np.r_[base, ys, base]]))
    return poligonos


def _com_os_cruzamentos(x: np.ndarray, y: np.ndarray, marcas: np.ndarray, nivel: float) -> Pontos:
    """A mesma linha, com um ponto a mais onde ela cruza o ``nivel``."""
    d = y - nivel
    onde = np.flatnonzero(d[:-1] * d[1:] < 0)
    fracao = d[onde] / (d[onde] - d[onde + 1])
    return (
        np.insert(x, onde + 1, x[onde] + fracao * (x[onde + 1] - x[onde])),
        np.insert(y, onde + 1, nivel),
        np.insert(marcas, onde + 1, False),
    )


def _so_onde(pontos: Pontos, onde: np.ndarray, com_marca: np.ndarray) -> Pontos:
    """Só os pontos de ``onde``, com um NaN em cada buraco."""
    x, y, marcas = pontos
    fica = onde.copy()
    fica[1:] |= onde[:-1]
    return x[fica], np.where(onde, y, np.nan)[fica], (marcas & com_marca)[fica]


def partir_no_limite(
    x: np.ndarray, y: np.ndarray, marcas: np.ndarray, limite: float, dos_dois_lados: bool
) -> tuple[Pontos, Pontos]:
    """O que fica dentro do ``limite`` e o que passa dele (com ``dos_dois_lados``, também abaixo de ``-limite``). Os dois
    pedaços se encontram no cruzamento."""
    pontos = _com_os_cruzamentos(x, y, marcas, limite)
    if dos_dois_lados:
        pontos = _com_os_cruzamentos(*pontos, -limite)
    y = pontos[1]
    with np.errstate(invalid="ignore"):
        partes = [_so_onde(pontos, y >= limite, y > limite)]
        dentro, marca = y <= limite, y <= limite
        if dos_dois_lados:
            partes.append(_so_onde(pontos, y <= -limite, y < -limite))
            dentro, marca = dentro & (y >= -limite), marca & (y >= -limite)
        meio = _so_onde(pontos, dentro, marca)
    if len(partes) == 1:
        return meio, partes[0]
    vao = (np.array([np.nan]), np.array([np.nan]), np.array([False]))
    juntas = [np.concatenate(v) for v in zip(partes[0], vao, partes[1], strict=True)]
    return meio, (juntas[0], juntas[1], juntas[2])


def com_as_marcas(
    curva: _Curva, a: AparenciaDoTraco, posicoes: np.ndarray, valores: np.ndarray, denso: bool, px_por_amostra: float
) -> Pontos:
    """As posições e os valores da linha, com os das amostras que levam marcador: na mesma cadência da tela (de 1, 2, 5,
    10... amostras), contada da amostra 0 do canal."""
    nenhuma = np.zeros(len(posicoes), dtype=bool)
    if a.desenho not in COM_MARCADORES or (denso and a.desenho != "linha_e_pontos"):
        return posicoes, valores, nenhuma
    folga = {"linha_e_pontos": 2 * a.tamanho, "hastes": a.tamanho}.get(a.desenho, 0.0)
    passo = passo_dos_marcadores(px_por_amostra, max(a.espacamento, folga))
    if not denso:
        return posicoes, valores, (posicoes.astype(np.int64) + curva.inicio) % passo == 0
    i0, i1 = int(posicoes[0]), int(posicoes[-1]) + 1
    marcadas = np.arange(i0 + (-(i0 + curva.inicio)) % passo, i1, passo)
    todas = np.concatenate([posicoes, marcadas.astype(np.float64)])
    alturas = np.concatenate([valores, np.asarray(curva.valores[marcadas], np.float64)])
    ordem = np.argsort(todas, kind="stable")
    return todas[ordem], alturas[ordem], ordem >= len(posicoes)


def encher(curva: _Curva, posicoes: np.ndarray, valores: np.ndarray, *, denso: bool) -> None:
    """Os dados da linha, das ``posicoes`` nas amostras e dos ``valores`` delas, já na unidade dos eixos."""
    vestido: Vestido | None = getattr(curva.linha, "_sh_vestido", None)
    marcas = None
    if vestido is not None:
        pt = 72.0 * curva.eixo.get_window_extent().width / curva.eixo.get_figure(root=True).dpi  # pyright: ignore[reportOptionalMemberAccess]
        xa, xb = sorted(v / curva.fator_x for v in curva.eixo.get_xlim())
        por_amostra = pt / vestido.base_pt * curva.passo / (xb - xa)
        posicoes, valores, marcas = com_as_marcas(curva, vestido.aparencia, posicoes, valores, denso, por_amostra)
    x = (curva.x0 + posicoes * curva.passo) * curva.fator_x
    y = (valores * curva.escala + curva.deslocamento) * curva.fator_y
    if vestido is None or marcas is None:
        curva.linha.set_data(x, y)
        return
    limite = vestido.aparencia.limite
    vestido.encher(x, y, marcas, None if limite is None else limite * curva.fator_y, denso)


def encher_o_log(curva: _Curva, x: np.ndarray, y: np.ndarray) -> None:
    """O espectro na frequência logarítmica, já nas colunas."""
    vestido: Vestido | None = getattr(curva.linha, "_sh_vestido", None)
    if vestido is None:
        curva.linha.set_data(x, y)
    else:
        vestido.encher(x, y, np.zeros(len(x), dtype=bool), None, False)


__all__ = ["Vestido", "aplicar_o_estilo", "encher", "encher_o_log", "estilo_do_traco", "partir_no_limite"]
