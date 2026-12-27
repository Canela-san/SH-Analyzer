r"""A figura em pgfplots (docs/gui-melhorias.md, 5.3, P3), sem Qt: o código do pgfplots e os dados em tabela,
editáveis no LaTeX (o PGF do Matplotlib, ao lado, é um desenho pronto: as curvas viram caminhos).

**Lido da página desenhada** (``desenho_da_figura.py``): cada eixo vira um ``axis`` no mesmo lugar e no mesmo
tamanho (em mm, com o ``scale only axis``), com os limites, a escala (linear ou log), as marcas onde o Matplotlib as
pôs, os nomes, o rótulo e o título; as curvas são as reduzidas do desenho (no dpi pedido), cada uma numa tabela CSV
(``x,y``) na pasta ``<nome>-dados`` ao lado do ``.tex``. Os números das marcas o pgfplots escreve, com a letra e o
tamanho do documento (com a vírgula, no idioma da figura).

**Entram também:** as regiões e as barras (retângulos), as áreas preenchidas, os textos e as setas das anotações, os
objetos livres da página (as formas, os textos com o tamanho deles e as imagens, num PNG ao lado) e a legenda (a de um painel, no lugar dela; a única da figura, como uma tabela).
**Ficam de fora** (com um comentário no arquivo): o painel de imagem e as linhas de ligação do inset.

**No documento:** ``\usepackage{pgfplots}`` e ``\pgfplotsset{compat=1.18}`` no preâmbulo e ``\input{figura.tex}``.
A pasta dos dados é a do ``\shpastadosdados`` (o nome dela, relativo à pasta do documento principal): para um
``.tex`` dentro de uma subpasta, defina-o antes do ``\input`` (``\newcommand{\shpastadosdados}{figuras/x-dados}``).
Copiado (sem um arquivo), o ``.tex`` leva os dados dentro dele.
"""

from __future__ import annotations

import io
import math
from collections.abc import Iterator, Mapping
from functools import partial
from itertools import groupby
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

import numpy as np

from .desenho.contornos import CURVA, FECHAR, MOVER
from .desenho.objetos import ZORDER_DO_FUNDO, formas_do_fundo
from .desenho.texto_da_pagina import MM_POR_PT
from .desenho_da_figura import PaginaDesenhada, no_estilo
from .figura import Figura
from .proveniencia import em_texto

if TYPE_CHECKING:
    from matplotlib.collections import PolyCollection
    from matplotlib.lines import Line2D


COMPAT = "1.18"
MACRO_DA_PASTA = r"\shpastadosdados"
_TRACEJADOS = {"-": "solid", "--": "dashed", ":": "dotted", "-.": "dashdotted"}
_MARCADORES = {
    "o": "*",
    ".": "*",
    "s": "square*",
    "^": "triangle*",
    "v": "triangle*, mark options={rotate=180}",
    "D": "diamond*",
    "d": "diamond*",
    "x": "x",
    "+": "+",
    "*": "asterisk",
}
_UNICODE = {
    "µ": r"\textmu{}",
    "μ": r"\textmu{}",
    "Ω": r"$\Omega$",
    "Δ": r"$\Delta$",
    "°": r"\textdegree{}",
    "−": "-",
    "\u2009": r"\,",
    "\u202f": r"\,",
    "\u00a0": "~",
    "±": r"$\pm$",
    "×": r"$\times$",
    "≈": r"$\approx$",
    "φ": r"$\varphi$",
    "θ": r"$\theta$",
}
_ESPECIAIS = {"%": r"\%", "&": r"\&", "#": r"\#", "_": r"\_", "^": r"\^{}"}


def pasta_dos_dados(destino: Path) -> Path:
    """A pasta das tabelas, ao lado do ``.tex``."""
    return destino.with_name(destino.stem + "-dados")


def gravar(
    pagina: PaginaDesenhada,
    figura: Figura,
    destino: Path | BinaryIO,
    *,
    criador: str = "SH-Analyzer",
    proveniencia: Mapping | None = None,
) -> list[Path]:
    """Grava o ``.tex`` (num caminho: com a pasta das tabelas ao lado; num arquivo aberto: com os dados dentro).
    Devolve os arquivos gravados."""
    if isinstance(destino, (str, Path)):
        destino = Path(destino)
        pasta = pasta_dos_dados(destino)
        tabelas: dict[str, str | bytes] = {}
        texto = codigo(pagina, figura, tabelas=tabelas, pasta=pasta.name, criador=criador, proveniencia=proveniencia)
        pasta.mkdir(parents=True, exist_ok=True)
        gravados = []
        for nome, conteudo in tabelas.items():
            (pasta / nome).write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
            gravados.append(pasta / nome)
        parcial = destino.with_name(destino.name + ".parcial")
        parcial.write_text(texto, encoding="utf-8")
        parcial.replace(destino)
        return [destino, *gravados]
    destino.write(codigo(pagina, figura, tabelas=None, criador=criador, proveniencia=proveniencia).encode("utf-8"))
    return []


def codigo(
    pagina: PaginaDesenhada,
    figura: Figura,
    *,
    tabelas: dict[str, str | bytes] | None,
    pasta: str = "",
    criador: str = "SH-Analyzer",
    proveniencia: Mapping | None = None,
) -> str:
    """O ``.tex`` da página. ``tabelas`` (nome -> CSV) recebe os dados das curvas, citados pela pasta; ``None``:
    os dados dentro do código."""
    with no_estilo(pagina.rc):
        return _Escritor(pagina, figura, tabelas, pasta, criador, proveniencia).escrever()


def texto_para_o_latex(texto: str, *, ja_latex: bool = False) -> str:
    """Um texto do Matplotlib (com a matemática do mathtext entre ``$``) pronto para o documento: fora da matemática,
    os especiais do LaTeX escapados e os símbolos Unicode como comandos (``ja_latex``: o texto já foi escrito para o
    LaTeX de verdade, e só os símbolos mudam)."""
    saida, na_matematica, anterior = [], False, ""
    for c in texto:
        if c == "$" and anterior != "\\":
            na_matematica = not na_matematica
            saida.append(c)
        elif na_matematica:
            saida.append(c)
        elif c in _UNICODE:
            saida.append(_UNICODE[c])
        elif not ja_latex and anterior != "\\" and (c in _ESPECIAIS or c in "{}"):
            saida.append(_ESPECIAIS.get(c, "\\" + c))
        else:
            saida.append(c)
        anterior = c
    return "".join(saida)


def _num(v: float) -> str:
    v = float(v)
    return "nan" if not np.isfinite(v) else f"{v:.9g}"


def _em_png(dados) -> bytes:
    from PIL import Image

    m = np.asarray(dados)
    if m.dtype != np.uint8:
        m = np.round(np.clip(m, 0.0, 1.0) * 255).astype(np.uint8)
    saida = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(m)).save(saida, format="PNG")
    return saida.getvalue()


def _mm(v: float) -> str:
    return f"{v:.2f}mm"


def _cor(cor) -> str:
    from matplotlib.colors import to_rgba

    r, g, b, _a = to_rgba(cor)
    return f"{{rgb,1:red,{r:.4f};green,{g:.4f};blue,{b:.4f}}}"


def _cor_do_xcolor(cor) -> str:
    from matplotlib.colors import to_rgb

    return "[rgb]{" + ",".join(f"{v:.4f}" for v in to_rgb(cor)) + "}"


def _ancora(ha: str, va: str) -> str:
    vertical = {"top": "north", "bottom": "south", "baseline": "base", "center_baseline": "base"}.get(va, "")
    horizontal = {"left": "west", "right": "east"}.get(ha, "")
    if vertical == "base":
        return "base" + (f" {horizontal}" if horizontal else "")
    return " ".join(p for p in (vertical, horizontal) if p) or "center"


class _Escritor:
    def __init__(self, pagina, figura, tabelas, pasta, criador, proveniencia):
        self.pagina, self.figura, self.tabelas, self.pasta = pagina, figura, tabelas, pasta
        self.criador, self.proveniencia = criador, proveniencia
        self.mpl = pagina.mpl
        self.renderizador = self.mpl.canvas.get_renderer()
        self.largura, self.altura = figura.largura_mm, figura.altura_mm
        self.ja_latex = bool(pagina.rc.get("text.usetex"))
        self.linhas: list[str] = []
        self.n_tabelas = 0
        self.legendas_da_pagina: list = []

    def t(self, texto: str) -> str:
        return texto_para_o_latex(texto, ja_latex=self.ja_latex)

    # ------------------------------------------------------------------ a página

    def escrever(self) -> str:
        e = self.linhas.append
        e(f'% {self.criador}: a figura "{self.figura.nome}" em pgfplots ({self.largura:g} x {self.altura:g} mm).')
        e(f"% No preâmbulo: \\usepackage{{pgfplots}} \\pgfplotsset{{compat={COMPAT}}}")
        if self.tabelas is not None:
            e(f"% Os dados de cada curva: {self.pasta}/*.csv (x,y). De outra pasta, defina antes do \\input:")
            e(f"%   \\newcommand{{{MACRO_DA_PASTA}}}{{caminho/{self.pasta}}}")
            e(f"\\providecommand{{{MACRO_DA_PASTA}}}{{{self.pasta}}}")
        if self.proveniencia:
            e(f"% Proveniência (JSON): {em_texto(self.proveniencia)}")
        e(r"\begin{tikzpicture}")
        if self.figura.separador_decimal == ",":
            e(r"\pgfplotsset{/pgf/number format/.cd, use comma, 1000 sep={}}")
        e(f"\\useasboundingbox (0,0) rectangle ({_mm(self.largura)},{_mm(self.altura)});")
        rotulo_do_painel = {id(ax): pid for pid, eixos in self.pagina.grupos.items() for ax in eixos}
        # Da camada de baixo para a de cima: os eixos dos painéis e os objetos livres, juntos.
        camadas = [(ax.get_zorder(), partial(self._painel, ax, rotulo_do_painel.get(id(ax), f"eixo{k}")))
                   for k, ax in enumerate(self.mpl.axes, start=1)]  # fmt: skip
        camadas.append((ZORDER_DO_FUNDO, partial(self._formas, "o fundo da página", formas_do_fundo(self.figura))))
        for id_, d in self.pagina.objetos.items():
            if d.artistas:
                camadas.append((d.artistas[0].get_zorder(), partial(self._formas, f"objeto {id_}", d.resolvido.formas)))
        for _zorder, por in sorted(camadas, key=lambda c: c[0]):
            por()
        for legenda in [*self.mpl.legends, *self.legendas_da_pagina]:
            self._legenda_da_pagina(legenda)
        e(r"\end{tikzpicture}")
        return "\n".join(self.linhas) + "\n"

    def _painel(self, ax, nome: str) -> None:
        self._eixo(ax, nome)
        for j, dentro in enumerate(ax.child_axes, start=1):
            self._eixo(dentro, f"{nome}-inset{j}")

    # ------------------------------------------------------------------ os objetos livres

    def _formas(self, nome: str, formas: list[dict]) -> None:
        if formas:
            self.linhas.append(f"% {nome}")
        for (tipo, _linha), grupo in groupby(formas, key=lambda f: (f["tipo"], f.get("linha"))):
            if tipo == "texto":
                self._linha_de_texto(list(grupo))
                continue
            for forma in grupo:
                (self._caminho if tipo == "caminho" else self._imagem)(forma)

    def _ponto(self, x: float, y: float) -> str:
        return f"({_mm(x)},{_mm(self.altura - y)})"

    def _caminho(self, forma: dict) -> None:
        partes, pontos, k = [], [self._ponto(*p) for p in forma["pontos"]], 0
        while k < len(pontos):
            codigo = forma["codigos"][k]
            if codigo == CURVA:
                partes.append(f".. controls {pontos[k]} and {pontos[k + 1]} .. {pontos[k + 2]}")
                k += 2
            else:
                partes.append("-- cycle" if codigo == FECHAR else ("" if codigo == MOVER else "-- ") + pontos[k])
            k += 1
        caminho = " ".join(partes) + ";"
        opacidade = f", opacity={forma['opacidade']:.3g}" if forma.get("opacidade", 1.0) < 1 else ""
        fundo = forma.get("fundo")
        if fundo and forma.get("fundo2"):
            de, para, angulo = _cor(fundo), _cor(forma["fundo2"]), 90 + forma.get("angulo", 0.0)
            self.linhas.append(
                f"\\shade[top color={de}, bottom color={para}, shading angle={angulo:.4g}{opacidade}] {caminho}"
            )
            fundo = None
        estilo = [f"fill={_cor(fundo)}"] if fundo else []
        if forma.get("cor") and forma.get("espessura"):
            estilo += [f"draw={_cor(forma['cor'])}", f"line width={forma['espessura']:.3g}pt"]
            if traco := forma.get("tracejado"):
                pares = zip(traco[::2], traco[1::2], strict=True)
                estilo.append("dash pattern=" + " ".join(f"on {a:.3g}pt off {b:.3g}pt" for a, b in pares))
            else:
                estilo.append("line cap=round")
            if forma.get("canto") == "round":
                estilo.append("line join=round")
        if estilo:
            self.linhas.append(f"\\path[{', '.join(estilo)}{opacidade}] {caminho}")

    def _linha_de_texto(self, pedacos: list[dict]) -> None:
        """Uma linha do texto num nó só: as letras do documento têm outra largura, e pedaço a pedaço elas se encostariam."""
        primeiro, ultimo = pedacos[0], pedacos[-1]
        giro = math.radians(primeiro.get("giro", 0.0))
        antes = primeiro["ancora"] * (
            math.hypot(ultimo["x"] - primeiro["x"], ultimo["y"] - primeiro["y"]) + ultimo["largura"]
        )
        base = primeiro["y"] + primeiro.get("sobe", 0.0) * MM_POR_PT
        ancora = {0.0: "base west", 0.5: "base", 1.0: "base east"}[primeiro["ancora"]]
        estilo = [f"anchor={ancora}", "inner sep=0pt"]
        if giro:
            estilo.append(f"rotate={primeiro['giro']:.4g}")
        if primeiro.get("opacidade", 1.0) < 1:
            estilo.append(f"opacity={primeiro['opacidade']:.3g}")
        onde = self._ponto(primeiro["x"] + antes * math.cos(giro), base - antes * math.sin(giro))
        self.linhas.append(f"\\node[{', '.join(estilo)}] at {onde} {{{''.join(map(self._pedaco, pedacos))}}};")

    def _pedaco(self, forma: dict) -> str:
        texto = self.t(forma["texto"])
        corpo = texto.strip(" ")
        texto = "\\ " * (len(texto) - len(texto.lstrip(" "))) + corpo + "\\ " * (len(texto) - len(texto.rstrip(" ")))
        letra = f"\\fontsize{{{forma['tamanho']:.4g}}}{{{1.2 * forma['tamanho']:.4g}}}\\selectfont"
        if not self.ja_latex:  # com o LaTeX de verdade, o texto já traz os comandos
            letra += r"\bfseries" if forma.get("negrito") else ""
            letra += r"\itshape" if forma.get("italico") else ""
        escrito = f"{{{letra}\\color{_cor_do_xcolor(forma['cor'])}{{}}{texto}}}"
        return f"\\raisebox{{{forma['sobe']:.3g}pt}}{{{escrito}}}" if forma.get("sobe") else escrito

    def _imagem(self, forma: dict) -> None:
        """A imagem já cortada, num PNG na pasta dos dados (o PGF carrega o ``graphicx``); sem a pasta, fica de fora."""
        if self.tabelas is None:
            self.linhas.append("% (a imagem fica de fora do código copiado: exporte num arquivo)")
            return
        nome = f"imagem-{sum(n.endswith('.png') for n in self.tabelas) + 1}.png"
        self.tabelas[nome] = _em_png(forma["dados"])
        meio = self._ponto(forma["x"] + forma["largura"] / 2, forma["y"] + forma["altura"] / 2)
        estilo = ["inner sep=0pt"]
        if forma.get("giro"):
            estilo.append(f"rotate={forma['giro']:.4g}")
        if forma.get("opacidade", 1.0) < 1:
            estilo.append(f"opacity={forma['opacidade']:.3g}")
        self.linhas.append(
            f"\\node[{', '.join(estilo)}] at {meio} {{\\includegraphics[width={_mm(forma['largura'])}, "
            f"height={_mm(forma['altura'])}]{{{MACRO_DA_PASTA}/{nome}}}}};"
        )

    def _posicao(self, ax) -> tuple[float, float, float, float]:
        p = ax.get_position()
        return p.x0 * self.largura, p.y0 * self.altura, p.width * self.largura, p.height * self.altura

    # ------------------------------------------------------------------ um eixo

    def _eixo(self, ax, nome: str) -> None:
        e = self.linhas.append
        if not ax.get_visible():
            return
        if ax.get_images() and not ax.axison:
            e(f"% {nome}: o painel de imagem fica de fora (ponha a imagem com \\includegraphics)")
            return
        opcoes = list(self._opcoes_do_eixo(ax))
        if centro := ax.get_title(loc="center"):
            opcoes.append(f"title={{{self.t(centro)}}}")
        restantes = self._nomes_na_legenda(ax)
        if restantes:
            opcoes += self._opcoes_da_legenda(ax.get_legend(), ax)
        e(f"% {nome}")
        e(r"\begin{axis}[" + ",\n  ".join(opcoes) + "]")
        self._desenhos(ax, nome, restantes)
        if esquerda := ax.get_title(loc="left"):
            e(f"\\node[anchor=south west, inner sep=0pt, yshift=3pt] at (rel axis cs:0,1) {{{self.t(esquerda)}}};")
        e(r"\end{axis}")

    def _desenhos(self, ax, nome: str, na_legenda: list[str]) -> None:
        """As regiões, as áreas, as curvas (as de ``na_legenda`` com o nome, uma vez cada) e os textos."""
        from matplotlib.collections import PolyCollection

        for patch in ax.patches:
            self._retangulo(patch, ax)
            self._poligono(patch, ax, nome)
        for colecao in ax.collections:
            if isinstance(colecao, PolyCollection):
                self._area(colecao, nome)
        for linha in ax.get_lines():
            com_nome = linha.get_label() in na_legenda
            if com_nome:
                na_legenda.remove(linha.get_label())
            self._curva(linha, ax, nome, com_nome)
        for texto in ax.texts:
            self._texto(texto, ax)

    def _opcoes_do_eixo(self, ax) -> Iterator[str]:
        """O lugar, os limites, as marcas, a grade e os nomes, nas opções do ``axis``."""
        x0, y0, largura, altura = self._posicao(ax)
        yield f"at={{({_mm(x0)},{_mm(y0)})}}"
        yield from ("anchor=south west", "scale only axis", f"width={_mm(largura)}", f"height={_mm(altura)}")
        (xmin, xmax), (ymin, ymax) = ax.get_xlim(), ax.get_ylim()
        yield from (f"xmin={_num(xmin)}", f"xmax={_num(xmax)}", f"ymin={_num(ymin)}", f"ymax={_num(ymax)}")
        rc = self.pagina.rc
        yield "tick align=" + ("inside" if rc.get("xtick.direction", "in") == "in" else "outside")
        if not rc.get("axes.spines.top", True):
            yield from ("axis x line*=bottom", "axis y line*=left")
        if rc.get("axes.grid"):
            if rc.get("axes.grid.which") == "both":
                yield from ("grid=both", "minor grid style={densely dashed, gray!15}")
            else:
                yield "grid=major"
        if rc.get("xtick.minor.visible"):
            yield "minor tick num=1"
        yield from ("unbounded coords=jump", "clip mode=individual")  # os textos podem sair do eixo
        yield from self._opcoes_de_uma_direcao("x", ax.xaxis, (xmin, xmax))
        yield from self._opcoes_de_uma_direcao("y", ax.yaxis, (ymin, ymax))

    def _opcoes_de_uma_direcao(self, letra: str, eixo, limites: tuple[float, float]) -> Iterator[str]:
        if eixo.get_scale() == "log":
            yield f"{letra}mode=log"
        else:
            lo, hi = sorted(limites)
            folga = 1e-12 * abs(hi - lo)
            marcas = [v for v in eixo.get_majorticklocs() if lo - folga <= v <= hi + folga]
            if marcas:
                yield f"{letra}tick={{{','.join(_num(v) for v in marcas)}}}"
        if not any(r.get_visible() and r.get_text() for r in eixo.get_ticklabels()):
            yield f"{letra}ticklabels={{}}"
        nome = eixo.get_label()
        if nome.get_visible() and nome.get_text():
            yield f"{letra}label={{{self.t(nome.get_text())}}}"

    def _nomes_na_legenda(self, ax) -> list[str]:
        """Os nomes da legenda do eixo (nenhum sem ela). A única, com os traços de outros painéis, vai para a página."""
        legenda = ax.get_legend()
        if legenda is None or not legenda.get_visible():
            return []
        nomes = [r.get_text() for r in legenda.get_texts()]
        disponiveis = [linha.get_label() for linha in ax.get_lines()]
        if all(n in disponiveis for n in nomes):
            return nomes
        self.legendas_da_pagina.append(legenda)
        return []

    def _opcoes_da_legenda(self, legenda, ax) -> list[str]:
        caixa = legenda.get_window_extent(self.renderizador)
        eixo = ax.get_window_extent(self.renderizador)
        fx = ((caixa.x0 + caixa.x1) / 2 - eixo.x0) / eixo.width
        fy = ((caixa.y0 + caixa.y1) / 2 - eixo.y0) / eixo.height
        estilo = [f"at={{({fx:.3f},{fy:.3f})}}", "anchor=center", "cells={anchor=west}"]
        if not legenda.get_frame_on():
            estilo.append("draw=none")
        estilo.append("fill=none")
        opcoes = [f"legend style={{{', '.join(estilo)}}}"]
        colunas = getattr(legenda, "_ncols", 1)
        if colunas > 1:
            opcoes.append(f"legend columns={colunas}")
        return opcoes

    # ------------------------------------------------------------------ o que vai dentro

    def _estilo_da_linha(self, linha: Line2D) -> list[str]:
        estilo = [f"color={_cor(linha.get_color())}", f"line width={linha.get_linewidth():.3g}pt"]
        tracejado = linha.get_linestyle()
        padrao = getattr(linha, "_sh_tracejado", None)
        if tracejado in ("None", "none", " ", ""):
            estilo.append("only marks")
        elif padrao:
            pt = linha.get_linewidth()
            pares = zip(padrao[::2], padrao[1::2], strict=True)
            estilo.append("dash pattern=" + " ".join(f"on {a * pt:.3g}pt off {b * pt:.3g}pt" for a, b in pares))
        else:
            estilo.append(_TRACEJADOS.get(str(tracejado), "solid"))
        if linha.get_drawstyle() == "steps-post":
            estilo.append("const plot")
        alfa = linha.get_alpha()
        if alfa is not None and alfa < 1:
            estilo.append(f"opacity={alfa:.3g}")
        return estilo

    def _curva(self, linha: Line2D, ax, nome: str, na_legenda: bool) -> None:
        if not linha.get_visible():
            return
        x, y = (np.asarray(v, dtype=float) for v in linha.get_data(orig=False))
        if not len(x):
            return
        estilo = self._estilo_da_linha(linha)
        marcador = linha.get_marker()
        indices = self._marcadores(linha, ax, x, y) if marcador not in ("None", "none", "", " ", None) else None
        if indices is not None and len(indices):
            giro = getattr(linha, "_sh_giro_da_marca", 0.0)
            estilo += [
                f"mark={_MARCADORES.get(str(marcador), '*')}",
                f"mark size={linha.get_markersize() / 2:.3g}pt",
                f"mark options={{solid, rotate={giro:.4g}}}" if giro else "mark options={solid}",
            ]
            if len(indices) < len(x):
                estilo.append(f"mark indices={{{','.join(str(i + 1) for i in indices)}}}")
        else:
            estilo.append("mark=none")
        if not na_legenda:
            estilo.append("forget plot")
        tabela = self._tabela(nome, ("x", "y"), (x, y))
        self.linhas.append(f"\\addplot[{', '.join(estilo)}]\n  {tabela};")
        if na_legenda:
            self.linhas.append(f"\\addlegendentry{{{self.t(str(linha.get_label()))}}}")

    @staticmethod
    def _marcadores(linha: Line2D, ax, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Os índices dos pontos com marcador (o ``markevery`` do Matplotlib: todos, a cada n, ou espaçados por uma
        fração da diagonal do eixo)."""
        cada = linha.get_markevery()
        n = len(x)
        if cada is None:
            return np.arange(n)
        if isinstance(cada, (int, np.integer)):
            return np.arange(0, n, max(1, int(cada)))
        if isinstance(cada, tuple) and len(cada) == 2 and all(isinstance(v, float) for v in cada):
            inicio, passo = cada
            pontos = ax.transData.transform(np.column_stack([x, y]))
            caixa = ax.get_window_extent()
            diagonal = float(np.hypot(caixa.width, caixa.height)) or 1.0
            distancias = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pontos, axis=0).T))]) / diagonal
            distancias = np.nan_to_num(distancias, nan=np.inf)
            alvos = np.arange(inicio, distancias[np.isfinite(distancias)].max(initial=0.0) + 1e-12, passo)
            return np.unique(np.clip(np.searchsorted(distancias, alvos), 0, n - 1))
        try:
            return np.arange(n)[cada]  # pyright: ignore[reportArgumentType, reportCallIssue]  # o que não serve cai no except
        except (IndexError, TypeError):
            return np.arange(n)

    def _tabela(self, nome: str, colunas: tuple[str, ...], valores: tuple[np.ndarray, ...]) -> str:
        """A tabela de uma curva: um CSV na pasta dos dados (ou dentro do código, sem a pasta)."""
        self.n_tabelas += 1
        if self.tabelas is None:
            corpo = "\\\\ ".join(" ".join(_num(v) for v in linha) for linha in zip(*valores))
            return f"table[x={colunas[0]}, y={colunas[1]}, row sep=\\\\] {{{' '.join(colunas)}\\\\ {corpo}\\\\}}"
        arquivo = f"{nome}-{self.n_tabelas}.csv"
        saida = io.StringIO()
        saida.write(",".join(colunas) + "\n")
        for linha in zip(*valores):
            saida.write(",".join(_num(v) for v in linha) + "\n")
        self.tabelas[arquivo] = saida.getvalue()
        return f"table[x={colunas[0]}, y={colunas[1]}, col sep=comma] {{{MACRO_DA_PASTA}/{arquivo}}}"

    def _retangulo(self, patch, ax) -> None:
        from matplotlib.colors import to_rgba
        from matplotlib.patches import Rectangle

        if not isinstance(patch, Rectangle) or not patch.get_visible():
            return
        ymin, ymax = ax.get_ylim()
        x0, largura = patch.get_x(), patch.get_width()
        y0, altura = patch.get_y(), patch.get_height()
        transformacao = patch.get_transform()
        if transformacao != ax.transData:  # a região (o axvspan): o x nos dados, o y no eixo todo
            y0, altura = ymin, ymax - ymin
        cor_de_dentro = to_rgba(patch.get_facecolor())
        estilo = []
        if patch.get_fill() and cor_de_dentro[3] > 0:
            estilo += [f"fill={_cor(cor_de_dentro)}", f"fill opacity={cor_de_dentro[3]:.3g}"]
        borda = to_rgba(patch.get_edgecolor())
        if patch.get_linewidth() > 0 and borda[3] > 0:
            estilo += [f"draw={_cor(borda)}", f"line width={patch.get_linewidth():.3g}pt"]
        if not estilo:
            return
        self.linhas.append(
            f"\\path[{', '.join(estilo)}] (axis cs:{_num(x0)},{_num(y0)}) rectangle "
            f"(axis cs:{_num(x0 + largura)},{_num(y0 + altura)});"
        )

    def _poligono(self, patch, ax, nome: str) -> None:
        """Um polígono cheio nos dados: a área de um traço até o zero, o fundo de uma forma das anotações."""
        from matplotlib.colors import to_rgba
        from matplotlib.patches import Polygon

        if not isinstance(patch, Polygon) or not patch.get_visible() or patch.get_transform() != ax.transData:
            return
        cor = to_rgba(patch.get_facecolor())
        if cor[3] == 0:
            return
        v = np.asarray(patch.get_xy())
        tabela = self._tabela(nome, ("x", "y"), (v[:, 0], v[:, 1]))
        self.linhas.append(
            f"\\addplot[draw=none, fill={_cor(cor)}, fill opacity={cor[3]:.3g}, forget plot]\n  {tabela} -- cycle;"
        )

    def _area(self, colecao: PolyCollection, nome: str) -> None:
        cores = np.asarray(colecao.get_facecolor(), dtype=float).reshape(-1, 4)
        if not len(cores):
            return
        cor = cores[0]
        alfa = colecao.get_alpha()
        if alfa is None:
            alfa = cor[3]
        for caminho in colecao.get_paths():
            v = np.asarray(caminho.vertices)
            if len(v) < 3:
                continue
            tabela = self._tabela(nome, ("x", "y"), (v[:, 0], v[:, 1]))
            self.linhas.append(
                f"\\addplot[draw=none, fill={_cor(cor)}, fill opacity={alfa:.3g}, forget plot]\n  {tabela} -- cycle;"
            )

    def _texto(self, texto, ax) -> None:
        from matplotlib.text import Annotation

        if not texto.get_visible() or not texto.get_text().strip():
            return
        ha, va = texto.get_horizontalalignment(), texto.get_verticalalignment()
        cor = _cor(texto.get_color())
        giro = texto.get_rotation()
        girado = f", rotate={giro:.4g}" if giro else ""
        if isinstance(texto, Annotation):
            alvo = self._lugar(texto.xy, texto.xycoords, ax)
            if alvo is None:
                return
            if texto.arrow_patch is not None and texto.xyann is not None:
                saida = self._lugar(texto.xyann, texto.anncoords, ax, base=alvo)
                if saida is not None:
                    dupla = type(texto.arrow_patch.get_arrowstyle()).__name__.endswith("AB")  # "<|-|>", "<->"
                    seta = "<->" if dupla else "->"
                    self.linhas.append(f"\\draw[{seta}, color={cor}] {saida} -- {alvo};")
                    alvo = saida
            elif texto.anncoords == "offset points" and texto.xyann is not None:
                dx, dy = texto.xyann
                self.linhas.append(
                    f"\\node[anchor={_ancora(ha, va)}, text={cor}, xshift={dx:.3g}pt, "
                    f"yshift={dy:.3g}pt, inner sep=1pt{girado}] at {alvo} {{{self.t(texto.get_text())}}};"
                )
                return
            self.linhas.append(
                f"\\node[anchor={_ancora(ha, va)}, text={cor}, inner sep=1pt{girado}] at {alvo} "
                f"{{{self.t(texto.get_text())}}};"
            )
            return
        lugar = self._lugar(
            texto.get_position(), "axes fraction" if texto.get_transform() == ax.transAxes else "data", ax
        )
        self.linhas.append(
            f"\\node[anchor={_ancora(ha, va)}, text={cor}, inner sep=1pt] at {lugar} {{{self.t(texto.get_text())}}};"
        )

    def _lugar(self, xy, coordenadas, ax, base: str | None = None) -> str | None:
        """Um ponto do Matplotlib no sistema do pgfplots (``None``: um sistema que não se traduz)."""
        x, y = xy
        if isinstance(coordenadas, tuple):  # ("data", "axes fraction"): a região, no alto do eixo
            (ymin, ymax) = ax.get_ylim()
            if coordenadas == ("data", "axes fraction"):
                return f"(axis cs:{_num(x)},{_num(ymin + y * (ymax - ymin))})"
            return None
        if coordenadas == "data":
            return f"(axis cs:{_num(x)},{_num(y)})"
        if coordenadas == "axes fraction":
            return f"(rel axis cs:{_num(x)},{_num(y)})"
        if coordenadas == "figure fraction":
            x0, y0, largura, altura = self._posicao(ax)
            return f"(rel axis cs:{_num((x * self.largura - x0) / largura)},{_num((y * self.altura - y0) / altura)})"
        if coordenadas == "offset points" and base is not None:
            return f"([xshift={x:.3g}pt, yshift={y:.3g}pt]{base[1:-1]})"
        return None

    # ------------------------------------------------------------------ o que é da página

    def _legenda_da_pagina(self, legenda) -> None:
        """A legenda única da figura: uma tabela de amostras e nomes, no lugar dela."""
        from matplotlib.lines import Line2D

        if not legenda.get_visible():
            return
        caixa = legenda.get_window_extent(self.renderizador)
        pagina = self.mpl.bbox
        x = (caixa.x0 + caixa.x1) / 2 / pagina.width * self.largura
        y = (caixa.y0 + caixa.y1) / 2 / pagina.height * self.altura
        colunas = max(1, getattr(legenda, "_ncols", 1))
        entradas = []
        for amostra, rotulo in zip(legenda.legend_handles, legenda.get_texts()):
            if isinstance(amostra, Line2D):
                estilo = [s for s in self._estilo_da_linha(amostra) if s != "draw=none"]
                desenho = f"\\tikz[baseline=-0.6ex]\\draw[{', '.join(estilo)}] (0,0) -- (5mm,0);"
            else:
                desenho = ""
            entradas.append(f"{desenho} & {self.t(rotulo.get_text())}")
        linhas = [" & ".join(entradas[i : i + colunas]) for i in range(0, len(entradas), colunas)]
        formato = "@{}" + "l@{\\ }l@{\\quad}" * colunas + "@{}"
        corpo = " ".join(linha + r" \\" for linha in linhas)
        self.linhas.append(
            f"\\node[anchor=center, inner sep=0pt] at ({_mm(x)},{_mm(y)}) "
            f"{{\\begin{{tabular}}{{{formato}}}{corpo}\\end{{tabular}}}};"
        )


__all__ = ["COMPAT", "MACRO_DA_PASTA", "codigo", "gravar", "pasta_dos_dados", "texto_para_o_latex"]
