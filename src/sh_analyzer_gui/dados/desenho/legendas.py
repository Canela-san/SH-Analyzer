"""Os textos e as legendas: o estilo, a legenda única da figura e o assentar das legendas sem cobrir dados. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from ..figura import Figura, Painel
from .base import CAIXA_DA_LEGENDA, CANTOS_DA_LEGENDA, GRADE_DA_LEGENDA, LUGARES_DA_LEGENDA
from .estilo import _seguro

if TYPE_CHECKING:
    pass


def _deslocar_os_textos(mpl, eixos: list, painel: Painel) -> None:
    """Os deslocamentos do painel (``Painel.deslocamentos``, em pt) no rótulo e nos nomes dos eixos."""
    for nome, dx, dy in painel.deslocamentos:
        for texto in textos_deslocaveis(eixos, nome):
            deslocar_o_texto(mpl, texto, dx, dy)


def textos_deslocaveis(eixos: list, nome: str) -> list:
    """Os textos do painel que o deslocamento ``nome`` (:data:`~.figura.DESLOCAVEIS`) leva."""
    if nome == "rotulo":
        # O lugar que o leiaute achou fica: o Matplotlib subiria de novo o rótulo deslocado para baixo.
        titulo = titulo_do_eixo(eixos[0])
        titulo.set_y(titulo.get_position()[1])
        eixos[0]._autotitlepos = False
        return [titulo]
    if nome == "nome_x":
        return [eixos[-1].xaxis.label]
    return [e.yaxis.label for e in eixos]


def deslocar_o_texto(mpl, texto, dx: float, dy: float) -> None:
    """O texto ``(dx, dy)`` pt fora do lugar dele (o de antes do primeiro deslocamento, guardado no texto)."""
    from matplotlib.transforms import (
        ScaledTranslation,  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib
    )

    base = getattr(texto, "_sh_base", None)
    if base is None:
        base = texto._sh_base = texto.get_transform()
    if dx or dy:
        texto.set_transform(base + ScaledTranslation(dx / 72.0, dy / 72.0, mpl.dpi_scale_trans))
    else:
        texto.set_transform(base)
    texto._sh_deslocamento = (dx, dy)  # o pacote reproduzível o refaz


def titulo_do_eixo(ax):
    """O rótulo do painel: ele fica no ``axes.titlelocation`` do estilo, à esquerda (o título do painel, no meio, é o
    ``ax.title``)."""
    return ax._left_title


def _estilizar_os_textos(eixos: list, painel: Painel) -> None:
    """O estilo de um texto só (``Painel.estilos_dos_textos``): o tamanho e o peso por cima dos da figura."""
    for nome, tamanho, peso in painel.estilos_dos_textos:
        if nome == "rotulo":
            textos = [eixos[0]._left_title]
        elif nome == "titulo":
            textos = [eixos[0].title]
        elif nome == "nome_x":
            textos = [eixos[-1].xaxis.label]
        else:
            textos = [e.yaxis.label for e in eixos]
        for texto in textos:
            if tamanho:
                texto.set_fontsize(tamanho)
            if peso:
                texto.set_fontweight("bold" if peso == "negrito" else "normal")


def _legenda_unica(mpl, figura: Figura, grupos: list[list]) -> None:
    """A legenda da figura inteira (``Figura.legenda_unica``): embaixo, fora dos painéis, com os traços de todos (um
    nome que se repete entra uma vez). Ela fica no primeiro eixo (o pacote reproduzível a descreve como as outras),
    fora do leiaute, que deixa o lugar dela embaixo."""
    alcas, nomes = [], []
    paineis = {p.id: p for p in figura.paineis}
    for eixos in grupos:
        for ax in eixos:
            legenda = ax.get_legend()
            if legenda is not None and any(getattr(legenda, "_sh_tracos", ())):  # a dos traços (a genérica fica)
                legenda.remove()
            for linha in ax.lines:
                nome, traco = linha.get_label(), getattr(linha, "_sh_traco", None)
                painel = paineis.get(getattr(linha, "_sh_painel", ""))
                if not nome or nome.startswith("_") or nome in nomes or not traco:
                    continue
                if painel is not None and traco in painel.legenda_escondidas:
                    continue
                alcas.append(linha)
                nomes.append(nome)
    if not alcas:
        return
    colunas = min(len(alcas), 4)
    linhas = -(-len(alcas) // colunas)
    altura = (linhas * 1.5 * figura.estilo.legenda_pt + 6.0) / 72.0 / mpl.get_figheight()
    if mpl.get_layout_engine() is not None:  # na prancheta, o lugar dela é o que os painéis deixam
        mpl.get_layout_engine().set(rect=(0.0, min(altura, 0.4), 1.0, 1.0 - min(altura, 0.4)))
    legenda = grupos[0][0].legend(
        handles=alcas,
        labels=nomes,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.0),
        bbox_transform=mpl.transFigure,
        ncols=colunas,
        borderaxespad=0.2,
    )
    legenda.set_in_layout(False)
    legenda._sh_unica = True
    legenda._sh_tracos = [getattr(a, "_sh_traco", "") for a in alcas]


def _textos_livres(ax, figura: Figura) -> None:
    """Os textos livres da figura, na fração da página (fora do leiaute), com a seta opcional; no primeiro eixo, como
    anotações (o pacote reproduzível as descreve)."""
    for t in figura.textos:
        if not t.texto.strip() and t.seta is None:
            continue
        cor = t.cor or "#000000"
        estilo = {
            "fontsize": t.tamanho_pt or figura.estilo.texto_pt,
            "fontweight": "bold" if t.negrito else "normal",
            "color": cor,
            "ha": "center",
            "va": "center",
            "annotation_clip": False,
        }
        if t.seta is not None:
            a = ax.annotate(
                _seguro(t.texto),
                xy=t.seta,
                xycoords="figure fraction",
                xytext=(t.x, t.y),
                textcoords="figure fraction",
                arrowprops={
                    "arrowstyle": "-|>",
                    "color": cor,
                    "linewidth": figura.estilo.eixo_pt * 1.4,
                    "shrinkA": 3.0,
                    "shrinkB": 2.0,
                    "mutation_scale": 0.9 * figura.estilo.texto_pt,
                },
                **estilo,
            )
        else:
            a = ax.annotate(_seguro(t.texto), xy=(t.x, t.y), xycoords="figure fraction", **estilo)
        a.set_in_layout(False)
        a._sh_texto_livre = t.id


def _assentar_as_legendas_livres(mpl) -> None:
    """A legenda "livre" (a arrastada) com o centro em ``legenda_xy``, em fração do eixo."""
    for eixo in mpl.axes:
        legenda = eixo.get_legend()
        centro = getattr(legenda, "_sh_livre", None) if legenda is not None else None
        if legenda is not None and centro is not None:
            legenda.set_loc("center")
            legenda.set_bbox_to_anchor(centro, transform=eixo.transAxes)


def _ordem_dos_marcadores(painel: Painel, ids: list[str]) -> dict[str, tuple[int, int]]:
    com = [i for i in ids if painel.estilo_do_traco(i).marcador]
    return {i: (com.index(i) if i in com else 0, len(com)) for i in ids}


def _linhas_da_legenda(painel: Painel, linhas: list) -> list:
    """As entradas da legenda: sem as escondidas, e na ordem do painel (as que ele não ordena, depois)."""
    linhas = [linha for linha in linhas if getattr(linha, "_sh_traco", "") not in painel.legenda_escondidas]
    ordem = {traco: k for k, traco in enumerate(painel.legenda_ordem)}
    return sorted(linhas, key=lambda linha: ordem.get(getattr(linha, "_sh_traco", ""), len(ordem)))


def _legenda(eixo, painel: Painel, linhas: list) -> None:
    """A legenda de um eixo com ``linhas``: a automática com mais de uma; um canto escolhido, com qualquer uma. As
    colunas, a moldura e o fundo são as do painel."""
    linhas = _linhas_da_legenda(painel, linhas)
    if painel.legenda == "nenhuma" or not linhas or (painel.legenda == "melhor" and len(linhas) < 2):
        return
    lugar = dict(LUGARES_DA_LEGENDA[painel.legenda])
    if painel.legenda == "fora_acima":
        lugar["ncols"] = len(linhas)
    if painel.legenda_colunas:
        lugar["ncols"] = painel.legenda_colunas
    if painel.legenda_moldura:
        lugar["frameon"] = painel.legenda_moldura == "sim"
    if painel.legenda_fundo:
        lugar["facecolor"] = painel.legenda_fundo
    legenda = eixo.legend(handles=linhas, **lugar)
    legenda._sh_melhor = painel.legenda == "melhor"  # o canto sai depois dos dados: _assentar_as_legendas
    if painel.legenda == "livre":
        legenda._sh_livre = painel.legenda_xy or (0.5, 0.5)
        legenda.set_in_layout(False)  # arrastada para fora do eixo, ela não encolhe o painel
    legenda._sh_tracos = [getattr(linha, "_sh_traco", "") for linha in linhas]  # o mapa da página: as entradas


def _ocupacao(pontos: np.ndarray, colunas: int, linhas: int) -> np.ndarray:
    """As células de uma grade (em fração do eixo) por onde as linhas passam: cada segmento amostrado na resolução da
    grade, e não só os vértices (a redução M4 guarda o mínimo e o máximo de cada coluna de pixels, e o traço vertical
    entre eles cruza células sem vértice)."""
    grade = np.zeros((linhas, colunas), dtype=bool)
    p = pontos[np.isfinite(pontos).all(axis=1)]
    if len(p) < 2:
        p = np.vstack([p, p]) if len(p) else p
    if not len(p):
        return grade
    a, b = p[:-1], p[1:]
    n = np.ceil(np.maximum(np.abs(b[:, 0] - a[:, 0]) * colunas, np.abs(b[:, 1] - a[:, 1]) * linhas)).astype(int) + 1
    n = np.minimum(n, colunas + linhas + 1)
    qual = np.repeat(np.arange(len(a)), n)
    t = (np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)) / np.repeat(np.maximum(n - 1, 1), n)
    q = a[qual] + (b[qual] - a[qual]) * t[:, None]
    dentro = (q[:, 0] >= 0) & (q[:, 0] <= 1) & (q[:, 1] >= 0) & (q[:, 1] <= 1)
    c = np.minimum((q[dentro, 0] * colunas).astype(int), colunas - 1)
    r = np.minimum((q[dentro, 1] * linhas).astype(int), linhas - 1)
    grade[r, c] = True
    return grade


def _assentar_as_legendas(mpl) -> None:
    """O canto de cada legenda automática, depois dos dados: o que cobre menos células da grade por onde as linhas
    passam, fora do inset. O "best" do Matplotlib decidia pelos vértices desenhados, que a redução M4 faz diferentes
    em cada dpi: a PNG e o PDF da mesma figura punham a legenda em cantos diferentes, às vezes em cima do inset (que
    ele não considera)."""
    for eixo in mpl.axes:
        legenda = eixo.get_legend()
        if legenda is not None and getattr(legenda, "_sh_melhor", False):
            legenda.set_loc(_canto_mais_livre(_grade_das_linhas(mpl, eixo), getattr(eixo, "_sh_inset", None)))


def _grade_das_linhas(mpl, eixo) -> np.ndarray:
    """As células por onde passam as linhas do ``eixo`` e do gêmeo dele (o ``twinx`` do espectro)."""
    colunas, linhas = GRADE_DA_LEGENDA
    grade = np.zeros((linhas, colunas), dtype=bool)
    posicao = eixo.get_position().bounds
    for outro in mpl.axes:
        if outro.get_position().bounds != posicao:
            continue
        para_o_eixo = outro.transScale + outro.transLimits
        for linha in outro.lines:
            x, y = (np.asarray(v, dtype=float) for v in linha.get_data())
            if len(x):
                grade |= _ocupacao(para_o_eixo.transform(np.column_stack([x, y])), colunas, linhas)
    return grade


def _canto_mais_livre(grade: np.ndarray, inset: tuple[float, float, float, float] | None) -> str:
    """O primeiro canto que cobre menos células ocupadas; o que encosta no ``inset`` perde dos outros."""
    colunas, linhas = GRADE_DA_LEGENDA
    largura, altura = CAIXA_DA_LEGENDA

    def nota(cx: float, cy: float) -> int:
        x0, y0 = cx - largura * cx, cy - altura * cy
        c0, c1 = int(x0 * colunas), int(np.ceil((x0 + largura) * colunas))
        r0, r1 = int(y0 * linhas), int(np.ceil((y0 + altura) * linhas))
        cobertas = int(grade[r0:r1, c0:c1].sum())
        if inset is not None:
            ix, iy, il, ia = inset
            if x0 < ix + il and ix < x0 + largura and y0 < iy + ia and iy < y0 + altura:
                cobertas += colunas * linhas
        return cobertas

    return min(CANTOS_DA_LEGENDA, key=lambda canto: nota(canto[1], canto[2]))[0]
