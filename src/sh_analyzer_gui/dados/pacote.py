"""O pacote reproduzível da figura (a F5.6; docs/gui-plan.md, 10.5; FG-08), sem Qt: um ``.zip`` que quem recebe
(um revisor, um repositório de dados) abre e refaz a figura sem o SH-Analyzer. Dentro de uma pasta com o nome do
pacote:

* ``figura.<formato>``: a figura no formato da exportação escolhida, e ``figura.png`` (a referência dos pixels, no
  mesmo dpi até :data:`DPI_DA_REFERENCIA`, ou no maior que a página aguenta);
* ``dados.h5``: a figura descrita como ficou depois do desenho: a posição de cada eixo que o leiaute achou, os
  limites, as escalas, as marcas e os textos delas, os rótulos, os títulos, a legenda, os textos e cada curva na
  resolução da figura (a redução M4), com o estilo (a descrição do leiaute está no ``refazer_figura.py``);
* ``refazer_figura.py`` (``recursos/``): refaz a figura só com NumPy, h5py e Matplotlib, e diz se ela tem os mesmos
  pixels da ``figura.png``;
* ``fontes/``: as fontes do aplicativo que a figura usa (a STIX e a DejaVu vêm com o Matplotlib), com as licenças;
* ``analise.ipynb`` (``dados/jupyter.py``): o notebook para continuar no Jupyter (a figura, os pontos dela e os
  sinais de cada traço pela ``supraharmonicos.api``, com a receita do traço);
* ``proveniencia.json`` e ``LEIA-ME.md``.

**Um desenho só** dá todos os arquivos: os dados do ``dados.h5`` são os pontos que estão nas figuras. A descrição é
lida depois do desenho da ``figura.png`` (o último): o script põe os eixos nas posições dele e dá os mesmos pixels,
com a mesma versão do Matplotlib.

**O que a descrição não conhece** (um artista que o desenho das figuras ainda não usa: uma imagem, uma área
preenchida) recusa o pacote com a razão: um pacote que não refaz a figura não sai. Ela conhece (F5.8) as anotações
(o texto, a seta e a cota são ``annotate``; a região, um ``axvspan``) e os insets (um eixo dentro do eixo, na fração
dele, com as linhas de ligação do ``indicate_inset_zoom``).
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any, cast

import numpy as np
from supraharmonicos.api import ErroSHAN

from .desenho.objetos import ZORDER_DO_FUNDO, formas_do_fundo
from .desenho_da_figura import PASTA_DAS_FONTES, DadosDaFigura, PaginaDesenhada, no_estilo, registrar_as_fontes
from .exportar_figura import (
    OpcoesDeExportacao,
    conferir,
    desenhar_para_exportar,
    dpi_maximo,
    gravar,
    parametros_da_gravacao,
    parte_do_progresso,
)
from .figura import Figura
from .jupyter import notebook
from .projeto import VistaSalva

if TYPE_CHECKING:
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    pass


FORMATO = "sh-analyzer-figura"
VERSAO = 3
"""A 3 trouxe os objetos livres e o fundo da página (``/objetos``) e a altura de cada eixo na pilha (``zorder``)."""
DPI_DA_REFERENCIA = 600.0
SCRIPT = Path(__file__).resolve().parents[1] / "recursos" / "refazer_figura.py"
FORMAS = SCRIPT.with_name("formas_da_figura.py")
"""O desenho dos objetos livres, que o script usa: vai no pacote das figuras que os têm."""
ESTILO_DA_LINHA = (
    "color",
    "linestyle",
    "linewidth",
    "alpha",
    "antialiased",
    "rasterized",
    "zorder",
    "label",
    "marker",
    "markersize",
    "markevery",
    "markerfacecolor",
    "markeredgecolor",
    "markeredgewidth",
    "fillstyle",
    "drawstyle",
    "dash_capstyle",
    "dash_joinstyle",
    "solid_capstyle",
    "solid_joinstyle",
)
ESTILO_DO_TEXTO = (
    "color",
    "fontsize",
    "fontweight",
    "fontstyle",
    "horizontalalignment",
    "verticalalignment",
    "rotation",
    "rotation_mode",
    "zorder",
    "alpha",
)
ESTILO_DA_FAIXA = ("facecolor", "edgecolor", "alpha", "linewidth", "zorder")


class PacoteInvalido(ErroSHAN, ValueError):
    """O pacote não pode sair (a razão vai na mensagem)."""


# ------------------------------------------------------------------ a descrição da figura desenhada


def descrever(pagina: PaginaDesenhada) -> list[tuple[dict, list, list]]:
    """Cada eixo da página **depois de desenhada** (as posições são as do leiaute desse desenho): a descrição dele,
    as curvas (``x``, ``y`` e o estilo) e os insets (cada um, a descrição e as curvas dele). Rode dentro do
    ``rc_context`` do desenho: o localizador das marcas conta quantas cabem pelo tamanho dos números, que vem do
    estilo."""
    mpl = pagina.mpl
    for nome in ("texts", "lines", "patches", "images", "legends", "artists", "subfigs"):
        if any(not (hasattr(a, "_sh_objeto") or hasattr(a, "_sh_fundo")) for a in getattr(mpl, nome, None) or ()):
            raise PacoteInvalido(f"o pacote ainda não descreve {nome} na página")
    renderizador = cast("FigureCanvasAgg", mpl.canvas).get_renderer()
    saida = []
    for ax in mpl.axes:
        descricao, linhas = _descrever_o_eixo(ax, mpl.axes, renderizador)
        descricao["posicao"] = [float(v) for v in ax.get_position().bounds]
        descricao["zorder"] = float(ax.get_zorder())
        insets = []
        for dentro in ax.child_axes:
            d, curvas = _descrever_o_eixo(dentro, mpl.axes, renderizador)
            pai, filho = ax.get_position(), dentro.get_position()
            d["no_eixo"] = [
                (filho.x0 - pai.x0) / pai.width,
                (filho.y0 - pai.y0) / pai.height,
                filho.width / pai.width,
                filho.height / pai.height,
            ]
            d["ligacoes"] = _ligacoes(ax, dentro)
            insets.append((d, curvas))
        saida.append((descricao, linhas, insets))
    return saida


def formas_da_pagina(pagina: PaginaDesenhada, figura: Figura) -> list[tuple[str, float, list[dict]]]:
    """O fundo e cada objeto livre: o nome, a altura na pilha e as formas de que são feitos."""
    saida = [("fundo", ZORDER_DO_FUNDO, formas)] if (formas := formas_do_fundo(figura)) else []
    for d in pagina.objetos.values():
        if d.artistas:
            saida.append((d.objeto.nome or d.objeto.tipo, float(d.artistas[0].get_zorder()), d.resolvido.formas))
    return saida


def _descrever_o_eixo(ax, eixos, renderizador) -> tuple[dict, list]:
    _conferir_os_artistas(ax)
    linhas = [
        (
            np.asarray(linha.get_xdata(), dtype=np.float64),
            np.asarray(linha.get_ydata(), dtype=np.float64),
            _estilo(linha, ESTILO_DA_LINHA),
        )
        for linha in ax.lines
    ]
    return {
        "x": _eixo(ax.xaxis, ax.get_xlim(), ax.get_xscale()),
        "y": _eixo(ax.yaxis, ax.get_ylim(), ax.get_yscale()),
        "titulos": {onde: ax.get_title(loc=onde) for onde in ("left", "center", "right")},
        "estilos_dos_titulos": {
            onde: _fonte_do_texto(t)
            for onde, t in (("left", ax._left_title), ("center", ax.title), ("right", ax._right_title))
            if t.get_text()
        },
        "deslocamento_do_titulo": next(
            (
                list(t._sh_deslocamento)
                for t in (ax._left_title, ax.title, ax._right_title)
                if hasattr(t, "_sh_deslocamento")
            ),
            [0.0, 0.0],
        ),
        "textos": [_texto(t, ax) for t in ax.texts],
        "faixas": [_faixa(r) for r in ax.patches],
        "legenda": _legenda(ax, eixos, renderizador),
        "fundo": bool(ax.patch.get_visible()),  # o twinx não tem fundo (senão cobriria o da esquerda)
        "molduras": {nome: bool(m.get_visible()) for nome, m in ax.spines.items()},
    }, linhas


def _ligacoes(ax, dentro) -> dict | None:
    """As linhas de ligação de um inset (o ``indicate_inset_zoom``): o estilo do retângulo, que elas repetem."""
    from matplotlib.colors import to_hex
    from matplotlib.inset import InsetIndicator

    for artista in ax.artists:
        if isinstance(artista, InsetIndicator) and getattr(artista, "_inset_ax", None) is dentro:
            r = artista.rectangle
            return {
                "edgecolor": to_hex(r.get_edgecolor(), keep_alpha=True),
                "linewidth": float(r.get_linewidth()),
                "alpha": _json_simples(r.get_alpha()),
                "zorder": float(artista.get_zorder()),
            }
    return None


def _faixa(r) -> dict:
    """Uma região (o ``axvspan``: do x0 ao x1, da altura inteira do eixo) ou um polígono cheio nos dados (o fundo de
    um retângulo ou de uma elipse das anotações)."""
    from matplotlib.patches import Polygon, Rectangle

    assert r.axes is not None
    if isinstance(r, Polygon) and r.get_transform() == r.axes.transData:
        return {"poligono": [[float(x), float(y)] for x, y in r.get_xy()], "estilo": _estilo(r, ESTILO_DA_FAIXA)}
    if isinstance(r, Rectangle) and r.get_data_transform() == r.axes.transData:
        # Uma barra (os harmônicos, o histograma, as métricas: o gráfico das vistas de análise), nos dados.
        return {
            "retangulo": [float(r.get_x()), float(r.get_y()), float(r.get_width()), float(r.get_height())],
            "estilo": _estilo(r, ESTILO_DA_FAIXA),
        }
    if not isinstance(r, Rectangle) or r.get_y() != 0 or r.get_height() != 1:
        raise PacoteInvalido(f"o pacote ainda não descreve {type(r).__name__} num eixo")
    return {"x0": float(r.get_x()), "x1": float(r.get_x() + r.get_width()), "estilo": _estilo(r, ESTILO_DA_FAIXA)}


def _conferir_os_artistas(ax) -> None:
    from matplotlib.inset import InsetIndicator

    conhecidos = {
        id(a)
        for a in (
            *ax.lines,
            *ax.texts,
            *ax.patches,
            *ax.child_axes,
            ax.patch,
            ax.xaxis,
            ax.yaxis,
            *ax.spines.values(),
            ax.title,
            getattr(ax, "_left_title", None),
            getattr(ax, "_right_title", None),
        )
    }
    conhecidos |= {
        id(a) for a in ax.artists if isinstance(a, InsetIndicator) and getattr(a, "_inset_ax", None) in ax.child_axes
    }
    legenda = ax.get_legend()
    for artista in ax.get_children():
        if id(artista) in conhecidos or artista is legenda or not artista.get_visible():
            continue
        raise PacoteInvalido(f"o pacote ainda não descreve {type(artista).__name__} num eixo")


def _json_simples(valor):
    """Um valor de propriedade em JSON: os números do NumPy como números, as cores como texto."""
    if isinstance(valor, np.generic):
        return valor.item()
    if isinstance(valor, tuple):
        return [_json_simples(v) for v in valor]
    return valor


def _estilo(artista, nomes) -> dict:
    from matplotlib.colors import to_hex

    estilo = {}
    for nome in nomes:
        valor: Any = getattr(artista, f"get_{nome}")()
        if nome == "marker" and (giro := getattr(artista, "_sh_giro_da_marca", 0.0)):
            valor = {"forma": valor, "giro": giro}
        if nome == "linestyle" and (padrao := getattr(artista, "_sh_tracejado", None)):
            valor = {"padrao": padrao}  # em espessuras da linha
        if nome.endswith("color") and not (isinstance(valor, str) and valor in ("none", "auto")):
            valor = to_hex(valor, keep_alpha=True)
        estilo[nome] = _json_simples(valor)
    return estilo


def _eixo(eixo, limites, escala: str) -> dict:
    marcas = eixo.get_majorticklocs()
    menores = eixo.get_minorticklocs()
    return {
        "escala": escala,
        "limites": [float(limites[0]), float(limites[1])],
        "marcas": [float(v) for v in marcas],
        "textos": [t.label1.get_text() for t in eixo.get_major_ticks(len(marcas))],
        "marcas_menores": [float(v) for v in menores],
        "textos_menores": [t.label1.get_text() for t in eixo.get_minor_ticks(len(menores))],
        "deslocamento": eixo.get_offset_text().get_text(),
        "parametros": {
            qual: {k: _json_simples(v) for k, v in eixo.get_tick_params(which=qual).items()}
            for qual in ("major", "minor")
        },
        "rotulo": eixo.get_label_text(),
        "estilo_do_rotulo": _fonte_do_texto(eixo.label),  # o tamanho e o peso (o estilo de um texto só)
        "deslocamento_do_rotulo": list(getattr(eixo.label, "_sh_deslocamento", (0.0, 0.0))),  # em pt
        "lado_do_rotulo": eixo.get_label_position(),  # o eixo da direita (o twinx de outra grandeza): "right"
        "visivel": bool(eixo.get_visible()),  # o x do twinx é o do eixo da esquerda: escondido
    }


def _fonte_do_texto(texto) -> dict:
    return {"fontsize": float(texto.get_fontsize()), "fontweight": _json_simples(texto.get_fontweight())}


def _coordenadas(valor, texto: str):
    if isinstance(valor, str):
        return valor
    if isinstance(valor, tuple) and len(valor) == 2 and all(isinstance(v, str) for v in valor):
        return list(valor)
    raise PacoteInvalido(f"o pacote ainda não descreve as coordenadas da anotação {texto!r}")


def _texto(t, ax) -> dict:
    from matplotlib.colors import to_hex
    from matplotlib.text import Annotation

    if isinstance(t, Annotation):
        estilo = _estilo(t, ESTILO_DO_TEXTO)
        estilo["ha"], estilo["va"] = estilo.pop("horizontalalignment"), estilo.pop("verticalalignment")
        caixa = t.get_bbox_patch()
        if caixa is not None:  # o texto num quadro (as anotações com "caixa")
            estilo["bbox"] = {
                "boxstyle": "round,pad=0.25",
                "facecolor": to_hex(caixa.get_facecolor(), keep_alpha=True),
                "edgecolor": to_hex(caixa.get_edgecolor(), keep_alpha=True),
                "linewidth": float(caixa.get_linewidth()),
            }
        seta = {k: _json_simples(v) for k, v in t.arrowprops.items()} if t.arrowprops else None
        return {
            "tipo": "anotacao",
            "texto": t.get_text(),
            "xy": [float(v) for v in t.xy],
            "xytext": [float(v) for v in t.xyann],
            "xycoords": _coordenadas(t.xycoords, t.get_text()),
            "textcoords": _coordenadas(t.anncoords, t.get_text()),
            "seta": seta,
            "recorte": t.get_annotation_clip(),
            "estilo": estilo,
        }
    transformacao = t.get_transform()
    if transformacao is ax.transAxes:
        em = "eixos"
    elif transformacao is ax.transData:
        em = "dados"
    else:
        raise PacoteInvalido(f"o pacote ainda não descreve o texto {t.get_text()!r} (fora dos eixos e dos dados)")
    x, y = t.get_position()
    estilo = _estilo(t, ESTILO_DO_TEXTO)
    estilo["ha"], estilo["va"] = estilo.pop("horizontalalignment"), estilo.pop("verticalalignment")
    return {"tipo": "texto", "x": float(x), "y": float(y), "texto": t.get_text(), "em": em, "estilo": estilo}


def _legenda(ax, eixos, renderizador) -> dict | None:
    """A legenda: os textos, as curvas (``[eixo, linha]``: a posição do eixo na página e a da curva nele; a legenda
    de fora do eixo junta as curvas de todas as faixas do painel), as colunas e o canto de baixo à esquerda dela, em
    fração do eixo (onde o ``loc`` a pôs neste desenho)."""
    from matplotlib.colors import to_hex

    legenda = ax.get_legend()
    if legenda is None or not legenda.get_visible():
        return None
    caixa = legenda.get_window_extent(renderizador)
    x0, y0 = ax.transAxes.inverted().transform((caixa.x0, caixa.y0))
    textos = [t.get_text() for t in legenda.get_texts()]
    proprio = list(eixos).index(ax)
    ordem = [proprio] + [i for i in range(len(eixos)) if i != proprio]
    livres = [(i, j) for i in ordem for j in range(len(eixos[i].lines))]
    indices = []
    for texto in textos:
        par = next((par for par in livres if eixos[par[0]].lines[par[1]].get_label() == texto), None)
        if par is None:
            raise PacoteInvalido(f"a legenda {texto!r} não é de uma curva da figura")
        livres.remove(par)
        indices.append(list(par))
    moldura = legenda.get_frame()
    return {
        "textos": textos,
        "linhas": indices,
        "colunas": int(legenda._ncols),
        "canto": [float(x0), float(y0)],
        "moldura": bool(legenda.get_frame_on()),
        "fundo": to_hex(moldura.get_facecolor()),
        "borda": to_hex(moldura.get_edgecolor()),
    }


def dados_h5(
    descricao,
    rc: Mapping,
    *,
    largura_pol: float,
    altura_pol: float,
    dpi: float,
    figura: Figura,
    aplicativo: str,
    formas: Sequence[tuple[str, float, list[dict]]] = (),
) -> bytes:
    """O ``dados.h5`` da descrição."""
    import h5py
    import matplotlib

    saida = io.BytesIO()
    with h5py.File(saida, "w") as f5:
        a = f5.attrs
        a["formato"], a["versao"] = FORMATO, VERSAO
        a["largura_pol"], a["altura_pol"], a["dpi"] = largura_pol, altura_pol, dpi
        a["rc"] = json.dumps(dict(rc), ensure_ascii=False, sort_keys=True)
        a["matplotlib"] = matplotlib.__version__
        a["aplicativo"] = f"SH-Analyzer {aplicativo}".strip()
        a["figura"] = figura.nome
        a["descricao"] = (
            "A figura como o SH-Analyzer a desenhou, já com o leiaute feito; o refazer_figura.py a "
            "refaz. /eixos/NN: o atributo 'eixo' (JSON) e /eixos/NN/linhas/MM com x, y e o 'estilo'; "
            "/eixos/NN/insets/KK: os insets do eixo, do mesmo jeito."
        )
        eixos = f5.create_group("eixos")
        for i, (eixo, linhas, insets) in enumerate(descricao):
            g = _grupo_do_eixo(eixos, f"{i:02d}", eixo, linhas)
            if insets:
                grupo_dos_insets = g.create_group("insets")
                for k, (inset, linhas_do_inset) in enumerate(insets):
                    _grupo_do_eixo(grupo_dos_insets, f"{k:02d}", inset, linhas_do_inset)
        if formas:
            a["pagina_mm"] = [figura.largura_mm, figura.altura_mm]
            objetos = f5.create_group("objetos")
            for i, (nome, zorder, do_objeto) in enumerate(formas):
                _grupo_do_objeto(objetos, f"{i:03d}", nome, zorder, do_objeto)
    return saida.getvalue()


def _grupo_do_objeto(pai, chave: str, nome: str, zorder: float, formas: list[dict]) -> None:
    """As formas em JSON (num ``dataset``: um atributo do HDF5 não passa de 64 KiB), e cada imagem na matriz dela. O
    arquivo de onde a imagem veio fica de fora."""
    g = pai.create_group(chave)
    g.attrs["nome"], g.attrs["zorder"] = nome, zorder
    simples = []
    for forma in formas:
        forma = {k: v for k, v in forma.items() if k not in ("arquivo", "corte")}
        if forma["tipo"] == "imagem":
            matriz = f"imagem_{len(simples):02d}"
            g.create_dataset(matriz, data=np.asarray(forma["dados"]), compression="gzip")
            forma["dados"] = matriz
        simples.append(forma)
    g.create_dataset("formas", data=json.dumps(simples, ensure_ascii=False))


def _grupo_do_eixo(pai, nome: str, eixo: dict, linhas):
    g = pai.create_group(nome)
    g.attrs["eixo"] = json.dumps(eixo, ensure_ascii=False)
    g.attrs["rotulo_x"], g.attrs["rotulo_y"] = eixo["x"]["rotulo"], eixo["y"]["rotulo"]
    grupo_das_linhas = g.create_group("linhas")
    for j, (x, y, estilo) in enumerate(linhas):
        linha = grupo_das_linhas.create_group(f"{j:02d}")
        linha.create_dataset("x", data=x)
        linha.create_dataset("y", data=y)
        linha.attrs["estilo"] = json.dumps(estilo, ensure_ascii=False)
        linha.attrs["rotulo"] = str(estilo.get("label", ""))
    return g


def fontes_da_figura(rc: Mapping, dos_objetos: Iterable[str] = ()) -> list[Path]:
    """As fontes do aplicativo que o estilo usa (a família de ``font.family``) e as dos objetos livres, e as licenças
    delas; nenhuma para as que vêm com o Matplotlib."""
    from matplotlib import font_manager

    registrar_as_fontes()  # a lista do Matplotlib com as do aplicativo (já, se houve um desenho)
    familias = rc.get("font.family")
    familias = {familias} if isinstance(familias, str) else set(familias or ())
    familias |= set(dos_objetos)
    pasta = PASTA_DAS_FONTES.resolve()
    arquivos = sorted(
        {
            Path(f.fname).resolve()
            for f in font_manager.fontManager.ttflist
            if f.name in familias and Path(f.fname).resolve().parent == pasta
        }
    )
    licencas = [
        t for t in sorted(pasta.glob("*.txt")) if any(a.stem.startswith(t.stem.split("-")[0]) for a in arquivos)
    ]
    return arquivos + licencas


# ------------------------------------------------------------------ o pacote


def empacotar(
    figura: Figura,
    vistas: Mapping[str, VistaSalva],
    dados: DadosDaFigura,
    destino: Path,
    opcoes: OpcoesDeExportacao,
    *,
    proveniencia: Mapping,
    aplicativo: str = "",
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Desenha ``figura`` uma vez e grava o pacote em ``destino`` (inteiro, ou nada: um ``.parcial`` renomeado no
    fim). O progresso: o desenho até 0,8, os arquivos depois."""
    conferir(figura, opcoes)
    destino = Path(destino)
    if figura.estilo.latex:
        raise PacoteInvalido(
            "o pacote reproduzível ainda não refaz o texto composto pelo LaTeX de verdade: desligue-o "
            "no estilo da figura para empacotar"
        )
    pagina = desenhar_para_exportar(
        figura, vistas, dados, opcoes, progresso=parte_do_progresso(progresso, 0.0, 0.8), cancelado=cancelado
    )
    formato = opcoes.dados_do_formato
    arquivos: dict[str, bytes] = {}
    with TemporaryDirectory(prefix="sh-analyzer-pacote-") as tmp:
        principal = Path(tmp) / f"figura{formato.extensao}"
        gravar(pagina, figura, principal, opcoes, proveniencia=proveniencia, aplicativo=aplicativo)
        for arquivo in sorted(Path(tmp).iterdir()):  # o PGF com as curvas rasterizadas tem as imagens
            arquivos[arquivo.name] = arquivo.read_bytes()
    if progresso is not None:
        progresso(0.85)
    # A referência dos pixels: o último desenho (a descrição é lida dele).
    dpi = opcoes.dpi_efetivo if formato.id == "png" else min(opcoes.dpi_efetivo, DPI_DA_REFERENCIA, dpi_maximo(figura))
    pagina.mpl.set_dpi(dpi)
    referencia = OpcoesDeExportacao("png", dpi)
    png = io.BytesIO()
    gravar(pagina, figura, png, referencia, proveniencia=proveniencia, aplicativo=aplicativo)
    arquivos["figura.png"] = png.getvalue()
    largura, altura = (float(v) for v in pagina.mpl.get_size_inches())
    rc = parametros_da_gravacao(pagina, figura, referencia)
    with no_estilo(rc):  # as marcas dependem do estilo (o tamanho dos números): leia-as com ele
        descricao = descrever(pagina)
    formas = formas_da_pagina(pagina, figura)
    arquivos["dados.h5"] = dados_h5(
        descricao,
        rc,
        largura_pol=largura,
        altura_pol=altura,
        dpi=dpi,
        figura=figura,
        aplicativo=aplicativo,
        formas=formas,
    )
    if progresso is not None:
        progresso(0.95)
    arquivos["refazer_figura.py"] = SCRIPT.read_bytes()
    if formas:
        arquivos[FORMAS.name] = FORMAS.read_bytes()
    letras = {f["familia"] for _nome, _z, do_objeto in formas for f in do_objeto if f["tipo"] == "texto"}
    for fonte in fontes_da_figura(rc, letras):
        arquivos[f"fontes/{fonte.name}"] = fonte.read_bytes()
    arquivos["proveniencia.json"] = (json.dumps(proveniencia, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    arquivos["analise.ipynb"] = notebook(proveniencia, figura.nome).encode("utf-8")
    arquivos["LEIA-ME.md"] = leia_me(figura, formato.extensao, dpi, aplicativo, sorted(arquivos)).encode("utf-8")
    pasta = _nome_da_pasta(destino.stem)
    parcial = destino.with_name(destino.name + ".parcial")
    try:
        with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED) as z:
            for nome, conteudo in sorted(arquivos.items()):
                z.writestr(f"{pasta}/{nome}", conteudo)
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    parcial.replace(destino)
    if progresso is not None:
        progresso(1.0)
    return destino


def _nome_da_pasta(nome: str) -> str:
    return "".join(c if c.isalnum() or c in " -_." else "_" for c in nome).strip(" .") or "figura"


def leia_me(
    figura: Figura, extensao: str, dpi: float, aplicativo: str, arquivos: list[str], momento: datetime | None = None
) -> str:
    import matplotlib

    momento = momento or datetime.now(UTC).astimezone()
    versao = f"SH-Analyzer {aplicativo}".strip()
    fontes = sorted(a.removeprefix("fontes/") for a in arquivos if a.startswith("fontes/"))
    return f"""# {figura.nome}: o pacote reproduzível

Feito pelo {versao} em {momento:%d/%m/%Y %H:%M} ({figura.modelo}, {figura.largura_mm:g} × {figura.altura_mm:g} mm).

## O que tem aqui

| Arquivo | O que é |
|---|---|
| `figura{extensao}` | a figura exportada |
| `figura.png` | a mesma figura em PNG, a {dpi:g} dpi: a referência dos pixels |
| `dados.h5` | a figura descrita: a posição de cada eixo, os limites, as marcas, os textos e cada curva (os pontos desenhados, na resolução da figura) |
| `refazer_figura.py` | refaz a figura a partir do `dados.h5`, só com NumPy, h5py e Matplotlib |
{"| `formas_da_figura.py` | o desenho dos objetos livres da página, que o `refazer_figura.py` usa |" + chr(10) if FORMAS.name in arquivos else ""}| `analise.ipynb` | o notebook para continuar no Jupyter: a figura, os pontos dela e, com a `supraharmonicos.api` e as capturas, os sinais de cada traço com a mesma receita |
| `proveniencia.json` | de onde a figura veio: as capturas (o caminho, o tamanho, o CRC das amostras, o cabeçalho), as vistas e a receita de cada traço |
{"| `fontes/` | as fontes da figura que não vêm com o Matplotlib (" + ", ".join(fontes) + "), com as licenças |" if fontes else ""}

## Refazer a figura

```
python refazer_figura.py                  # figura_refeita.png, comparada com a figura.png
python refazer_figura.py --formato pdf    # ou svg, eps
```

Com o Matplotlib {matplotlib.__version__} (o que desenhou a figura), a `figura_refeita.png` tem os mesmos pixels da
`figura.png`; com outra versão, pequenas diferenças no desenho das letras são esperadas.

## Os dados

Cada curva de `dados.h5` (`/eixos/NN/linhas/MM`, os vetores `x` e `y`, o nome no atributo `rotulo`) tem os pontos
que estão na figura: a redução M4 das amostras (o primeiro, o mínimo, o máximo e o último ponto de cada coluna de
pixels), que desenha o mesmo que todas as amostras. As unidades estão nos rótulos dos eixos (`rotulo_x`, `rotulo_y`).
As amostras inteiras estão nas capturas do `proveniencia.json`; o SH-Analyzer as exporta em CSV, HDF5, MAT ou NPZ
("Exportar os dados da vista").

## English

A reproducible package of the figure *{figura.nome}*: `figura{extensao}` (the exported figure), `figura.png` (the
pixel reference, {dpi:g} dpi), `dados.h5` (the drawn figure: axes positions, limits, ticks, texts and every curve as
drawn), `refazer_figura.py` (rebuilds the figure from `dados.h5` with NumPy, h5py and Matplotlib only; run
`python refazer_figura.py` and it reports whether the result matches `figura.png` pixel by pixel) and
`proveniencia.json` (the source captures with their checksums, and the recipe of every trace). `analise.ipynb`
continues the analysis in Jupyter.
"""


__all__ = [
    "DPI_DA_REFERENCIA",
    "FORMATO",
    "PacoteInvalido",
    "SCRIPT",
    "VERSAO",
    "dados_h5",
    "descrever",
    "empacotar",
    "fontes_da_figura",
    "leia_me",
]
