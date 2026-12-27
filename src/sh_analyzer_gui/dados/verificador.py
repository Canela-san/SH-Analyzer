"""O verificador da figura antes de exportar (docs/gui-melhorias.md, 5.6), sem Qt: lê a página desenhada (os
artistas do Matplotlib, com o lugar de cada um) e acusa o que a revista recusa ou o leitor não enxerga.

* **A letra** menor que o mínimo do perfil (:data:`MINIMO_DA_LETRA_PT`: no IEEE, 8 pt), por tipo de texto (as marcas,
  os nomes dos eixos, a legenda…).
* **A linha** mais fina que :data:`LINHA_MINIMA_PT` (0,5 pt): os traços dos dados e a moldura com as marcas. A grade
  (cinza-clara, ao fundo) fica de fora.
* **A parte raster** abaixo de :data:`DPI_MINIMO` (300 dpi): o PNG, o TIFF, as curvas rasterizadas e a foto do
  painel de imagem. O slide (a tela) não tem mínimo.
* **As cores que se confundem** em tons de cinza (os perfis que se imprimem) ou num dos três daltonismos
  (``dados/visao_de_cores.py``): dois traços do mesmo painel, com o mesmo tracejado e o mesmo marcador, mais perto que
  :data:`DIFERENCA_MINIMA` no CIELAB.
* **Um texto por cima de outro** (as caixas desenhadas se cruzam).
* **Um eixo sem a unidade** (nem o nome), fora as grandezas sem dimensão (a ordem harmônica, a contagem).
* **Um objeto cortado** pela borda da página: um texto que sai dela, ou qualquer objeto inteiro fora dela.
* **O LaTeX de verdade pedido e não usado** (não instalado, ou um texto que ele recusou): a figura saiu pelo mathtext.

Cada :class:`Aviso` diz se tem conserto: ``"figura"`` (:func:`corrigir` devolve a figura consertada), ``"exportacao"``
(a área sobe o dpi da exportação) ou ``""`` (só mostra onde está).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from .desenho_da_figura import PaginaDesenhada, no_estilo, titulo_do_eixo
from .exportar_figura import OpcoesDeExportacao
from .figura import Figura
from .objetos_da_pagina import Objeto
from .visao_de_cores import VISOES, simular

MINIMO_DA_LETRA_PT = {"ieee": 8.0, "elsevier": 7.0, "fapesp": 8.0, "slide": 14.0}
"""A menor letra de cada perfil de exportação (``dados/perfis_de_exportacao.py``)."""
LINHA_MINIMA_PT = 0.5
DPI_MINIMO = 300.0
PERFIS_SEM_DPI_MINIMO = {"slide"}
PERFIS_IMPRESSOS = {"ieee", "elsevier", "fapesp"}
"""Os perfis que vão ao papel, talvez em preto e branco: só neles o cinza conta."""
DIFERENCA_MINIMA = 12.0
"""A distância no CIELAB (ΔE*ab) abaixo da qual duas linhas finas se confundem."""
TIPOS = ("letra", "linha", "raster", "cores", "sobreposicao", "unidade", "pagina", "latex")

_COM_UNIDADE = re.compile(r"\(.+\)\s*$|\[.+\]\s*$|/\s*\S+\s*$|\$.*\\mathrm.*\$")
_SEM_DIMENSAO = (
    "ordem",
    "harmônic",
    "harmonic",
    "order",
    "índice",
    "indice",
    "index",
    "amostra",
    "sample",
    "contagem",
    "count",
    "ocorrência",
    "occurrence",
    "fator",
    "factor",
    "p.u.",
    "(pu)",
    "razão",
    "ratio",
)

if TYPE_CHECKING:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.text import Text

    pass
_TIPOS_DE_TEXTO = {
    "marcas": "os números das marcas",
    "nomes": "os nomes dos eixos",
    "legenda": "a legenda",
    "rotulos": "os rótulos dos painéis",
    "titulos": "os títulos dos painéis",
    "textos": "os textos",
}
_CAMPO_DO_TIPO = {
    "marcas": "marcas_pt",
    "nomes": "texto_pt",
    "legenda": "legenda_pt",
    "rotulos": "rotulo_do_painel_pt",
    "textos": "texto_pt",
    "titulos": "texto_pt",
}


@dataclass(frozen=True)
class Aviso:
    tipo: str  # TIPOS
    texto: str
    painel: str | None = None  # o painel do aviso (None: a figura toda)
    conserto: str = ""  # "figura", "exportacao" ou "" (só mostrar onde)
    dados: tuple = ()  # o que o conserto precisa (o mínimo, a paleta, os traços)
    objeto: str | None = None  # o objeto livre do aviso


def perfil_da_figura(figura: Figura, perfil: str | None = None) -> str:
    from .perfis_de_exportacao import PERFIS, perfil_do_modelo

    return perfil if perfil is not None and perfil in PERFIS else perfil_do_modelo(figura.modelo).id


def verificar(
    pagina: PaginaDesenhada, figura: Figura, saidas: Sequence[OpcoesDeExportacao] = (), perfil: str | None = None
) -> list[Aviso]:
    """Os avisos da ``pagina`` (já desenhada: :meth:`PaginaDesenhada.pixels`), para o ``perfil`` (``None``: o do
    modelo da página) e as ``saidas`` da exportação."""
    perfil = perfil_da_figura(figura, perfil)
    rotulos = _rotulos_dos_paineis(figura)
    with no_estilo(pagina.rc):
        renderizador = cast("FigureCanvasAgg", pagina.mpl.canvas).get_renderer()
        do_eixo = {id(ax): pid for pid, eixos in pagina.grupos.items() for ax in eixos}
        textos = [*_textos(pagina.mpl, do_eixo), *_dos_objetos(pagina)]
        avisos = _letras(textos, figura, perfil)
        avisos += _linhas(pagina, figura, do_eixo)
        avisos += _raster(pagina, figura, saidas, perfil, renderizador)
        avisos += _cores(pagina, figura, perfil, do_eixo, rotulos)
        avisos += _sobreposicoes(textos, renderizador, rotulos)
        avisos += _unidades(pagina, figura, rotulos)
        avisos += _na_pagina(pagina, figura)
    if pagina.aviso_do_latex:
        avisos.append(
            Aviso(
                "latex", f"LaTeX de verdade: {pagina.aviso_do_latex}. O Corrigir volta ao mathtext", conserto="figura"
            )
        )
    return avisos


# ------------------------------------------------------------------ os textos da página


@dataclass(frozen=True)
class _Texto:
    artista: Text
    tipo: str  # _TIPOS_DE_TEXTO
    painel: str | None
    objeto: str | None = None

    @property
    def tamanho_pt(self) -> float:
        return float(self.artista.get_fontsize())


def _visivel(t) -> bool:
    return t.get_visible() and bool(t.get_text().strip())


def _marcas_desenhadas(eixo) -> list:
    try:
        marcas = eixo._update_ticks()  # as que o Matplotlib desenha (dentro dos limites)
    except AttributeError:  # um Matplotlib sem ela: as principais
        marcas = eixo.get_major_ticks()
    return [r for m in marcas for r in (m.label1, m.label2) if _visivel(r)]


def _textos(mpl, do_eixo: dict) -> Iterator[_Texto]:
    """Os textos que a página mostra, com o tipo e o painel de cada um (``None``: os da página)."""
    for ax in mpl.axes:
        if ax.get_visible():
            painel = do_eixo.get(id(ax))
            yield from (_Texto(t, tipo, painel) for t, tipo in _os_do_eixo(ax))
    yield from (_Texto(t, "textos", None) for t in mpl.texts if _visivel(t))
    for legenda in mpl.legends:
        yield from (_Texto(t, "legenda", None) for t in legenda.get_texts() if _visivel(t))


def _dos_objetos(pagina: PaginaDesenhada) -> Iterator[_Texto]:
    from matplotlib.text import Text

    for id_, d in pagina.objetos.items():
        yield from (_Texto(a, "textos", None, id_) for a in d.artistas if isinstance(a, Text) and _visivel(a))


def _os_do_eixo(ax) -> Iterator[tuple[Any, str]]:
    if ax.axison:
        for eixo in (e for e in (ax.xaxis, ax.yaxis) if e.get_visible()):
            yield from ((r, "marcas") for r in _marcas_desenhadas(eixo))
            yield from ((t, tipo) for t, tipo in ((eixo.offsetText, "marcas"), (eixo.label, "nomes")) if _visivel(t))
    rotulo = titulo_do_eixo(ax)
    for t in (ax.title, rotulo, ax._right_title):
        if _visivel(t):
            yield t, "rotulos" if t is rotulo else "titulos"
    yield from ((t, "textos") for t in ax.texts if _visivel(t))
    legenda = ax.get_legend()
    if legenda is not None and legenda.get_visible():
        yield from ((t, "legenda") for t in [*legenda.get_texts(), legenda.get_title()] if _visivel(t))


def _rotulos_dos_paineis(figura: Figura) -> dict[str, str]:
    return figura.rotulos()


def _onde(painel: str | None, rotulos: dict[str, str]) -> str:
    return f"no painel {rotulos[painel]}" if painel in rotulos and rotulos[painel] else "na figura"


def _paineis_de(itens: Iterable) -> str | None:
    paineis = {i.painel for i in itens}
    return next(iter(paineis)) if len(paineis) == 1 else None


def _objeto_de(textos: Iterable[_Texto]) -> str | None:
    objetos = {t.objeto for t in textos}
    return next(iter(objetos)) if len(objetos) == 1 else None


# ------------------------------------------------------------------ as letras


def _letras(textos: list[_Texto], figura: Figura, perfil: str) -> list[Aviso]:
    from .perfis_de_exportacao import PERFIS

    minimo = MINIMO_DA_LETRA_PT.get(perfil)
    if minimo is None:
        return []
    pequenos: dict[str, list[_Texto]] = {}
    for t in textos:
        if t.tamanho_pt < minimo - 0.05 and not getattr(t.artista, "_sh_indice", False):
            pequenos.setdefault(t.tipo, []).append(t)
    avisos = []
    for tipo, lista in pequenos.items():
        menor = min(t.tamanho_pt for t in lista)
        avisos.append(
            Aviso(
                "letra",
                f"{_TIPOS_DE_TEXTO[tipo][0].upper()}{_TIPOS_DE_TEXTO[tipo][1:]} têm "
                f"{_pt(menor)} pt: {PERFIS[perfil].nome} pede pelo menos {_pt(minimo)} pt",
                _paineis_de(lista),
                "figura",
                (minimo, tipo),
                _objeto_de(lista),
            )
        )
    return avisos


def _pt(valor: float) -> str:
    return f"{valor:.1f}".rstrip("0").rstrip(".").replace(".", ",")


# ------------------------------------------------------------------ as linhas


def _linhas_dos_dados(pagina: PaginaDesenhada) -> list:
    """Os traços dos dados: as curvas da redução e as linhas com nome na legenda (as vistas genéricas)."""
    vistas = {id(c) for c in pagina.curvas}
    linhas = list(pagina.curvas)
    for eixos in pagina.grupos.values():
        for ax in eixos:
            linhas += [
                lin
                for lin in ax.get_lines()
                if id(lin) not in vistas
                and lin.get_visible()
                and (hasattr(lin, "_sh_traco") or not str(lin.get_label()).startswith("_"))
            ]
    return [lin for lin in linhas if lin.get_visible() and lin.get_linestyle() not in ("None", "", " ")]


def _linhas(pagina: PaginaDesenhada, figura: Figura, do_eixo: dict) -> list[Aviso]:
    finas = [lin for lin in _linhas_dos_dados(pagina) if lin.get_linewidth() < LINHA_MINIMA_PT - 1e-6]
    molduras = [
        (ax, s)
        for eixos in pagina.grupos.values()
        for ax in eixos
        if ax.axison
        for s in ax.spines.values()
        if s.get_visible() and s.get_linewidth() < LINHA_MINIMA_PT - 1e-6
    ]
    avisos = []
    if finas:
        menor = min(lin.get_linewidth() for lin in finas)
        paineis = {do_eixo.get(id(lin.axes)) for lin in finas}
        avisos.append(
            Aviso(
                "linha",
                f"Os traços têm {_pt(menor)} pt: abaixo de {_pt(LINHA_MINIMA_PT)} pt, somem na impressão",
                next(iter(paineis)) if len(paineis) == 1 else None,
                "figura",
                ("tracos",),
            )
        )
    if molduras:
        menor = min(s.get_linewidth() for _ax, s in molduras)
        avisos.append(
            Aviso(
                "linha",
                f"A moldura e as marcas têm {_pt(menor)} pt: abaixo de {_pt(LINHA_MINIMA_PT)} pt, somem na impressão",
                None,
                "figura",
                ("moldura",),
            )
        )
    return avisos


# ------------------------------------------------------------------ o raster


def _raster(
    pagina: PaginaDesenhada, figura: Figura, saidas: Sequence[OpcoesDeExportacao], perfil: str, renderizador
) -> list[Aviso]:
    if perfil in PERFIS_SEM_DPI_MINIMO:
        return []
    avisos = []
    baixas = [o for o in saidas if o.tem_imagem and o.dpi_efetivo < DPI_MINIMO - 1e-6]
    if baixas:
        o = min(baixas, key=lambda o: o.dpi_efetivo)
        parte = "as curvas rasterizadas" if o.dados_do_formato.vetorial else f"o {o.dados_do_formato.nome}"
        avisos.append(
            Aviso(
                "raster",
                f"A exportação sai com {parte} em {o.dpi_efetivo:g} dpi: a revista pede pelo menos {DPI_MINIMO:g} dpi",
                None,
                "exportacao",
                (DPI_MINIMO,),
            )
        )
    for p in figura.paineis:
        if not p.imagem:
            continue
        for ax in pagina.grupos.get(p.id, []):
            for imagem in ax.get_images():
                dados = imagem.get_array()
                largura_pol = imagem.get_window_extent(renderizador).width / pagina.mpl.dpi
                if dados is None or largura_pol <= 0:
                    continue
                dpi = dados.shape[1] / largura_pol
                if dpi < DPI_MINIMO - 1e-6:
                    avisos.append(
                        Aviso(
                            "raster",
                            f"A imagem do painel tem {dpi:.0f} dpi no tamanho dela na página: "
                            f"use um arquivo com mais pixels (pelo menos {DPI_MINIMO:g} dpi)",
                            p.id,
                        )
                    )
    for id_, d in pagina.objetos.items():
        for forma in d.resolvido.formas:
            if forma["tipo"] != "imagem":
                continue
            dpi = forma["dados"].shape[1] / (forma["largura"] / 25.4)
            if dpi < DPI_MINIMO - 1e-6:
                avisos.append(
                    Aviso(
                        "raster",
                        f"A imagem «{d.objeto.nome or Path(d.objeto.arquivo).name}» tem {dpi:.0f} dpi no tamanho dela na "
                        f"página: use um arquivo com mais pixels (pelo menos {DPI_MINIMO:g} dpi)",
                        objeto=id_,
                    )
                )
    return avisos


# ------------------------------------------------------------------ a borda da página


def _na_pagina(pagina: PaginaDesenhada, figura: Figura) -> list[Aviso]:
    """Os textos que a borda da página corta e os objetos inteiros fora dela (uma forma que só passa da borda é o jeito
    de encher a sangria)."""
    avisos = []
    for id_, d in pagina.objetos.items():
        x0, y0, x1, y1 = d.resolvido.limites
        fora = x1 <= 0 or y1 <= 0 or x0 >= figura.largura_mm or y0 >= figura.altura_mm
        folga = 0.2
        corta = min(x0, y0) < -folga or x1 > figura.largura_mm + folga or y1 > figura.altura_mm + folga
        if not fora and not (corta and any(f["tipo"] == "texto" for f in d.resolvido.formas)):
            continue
        o = d.objeto
        nome = " ".join((o.nome or o.texto or o.tipo).split())
        nome = nome if len(nome) <= 24 else nome[:23] + "…"
        avisos.append(Aviso("pagina", f"«{nome}» {'está fora' if fora else 'passa da borda'} da página", objeto=id_))
    return avisos


# ------------------------------------------------------------------ as cores


def _lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0–1, ``n × 3``) → CIELAB (D65)."""
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    xyz = linear @ np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]).T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[:, 1] - 16, 500 * (f[:, 0] - f[:, 1]), 200 * (f[:, 1] - f[:, 2])], axis=1)


def confundem(cor_a, cor_b, visao: str) -> bool:
    """Se as duas cores (``#rrggbb`` ou RGB 0–1) ficam a menos de :data:`DIFERENCA_MINIMA` na ``visao``."""
    from matplotlib.colors import to_rgb

    rgba = np.zeros((1, 2, 4), dtype=np.uint8)
    rgba[0, :, :3] = np.round(np.array([to_rgb(cor_a), to_rgb(cor_b)]) * 255)
    rgba[..., 3] = 255
    vista = simular(rgba, visao)[0, :, :3].astype(float) / 255
    a, b = _lab(vista)
    return float(np.linalg.norm(a - b)) < DIFERENCA_MINIMA


def _cores(pagina: PaginaDesenhada, figura: Figura, perfil: str, do_eixo: dict, rotulos: dict) -> list[Aviso]:
    from matplotlib.colors import to_hex

    visoes = [v for v in VISOES if v != "normal" and (v != "cinza" or perfil in PERFIS_IMPRESSOS)]
    por_painel: dict[str, dict] = {}
    for lin in _linhas_dos_dados(pagina):
        painel = do_eixo.get(id(lin.axes))
        if painel is None:
            continue
        nome = str(lin.get_label())
        chave = (str(lin.get_linestyle()), str(lin.get_marker()))
        cor = to_hex(lin.get_color())
        por_painel.setdefault(painel, {}).setdefault(chave, {}).setdefault(cor, (nome, getattr(lin, "_sh_traco", None)))
    avisos = []
    for painel, grupos in por_painel.items():
        achadas: dict[tuple, list[str]] = {}
        for cores in grupos.values():
            for (cor_a, (nome_a, traco_a)), (cor_b, (nome_b, traco_b)) in combinations(cores.items(), 2):
                for visao in visoes:
                    if confundem(cor_a, cor_b, visao):
                        achadas.setdefault(((nome_a, traco_a), (nome_b, traco_b)), []).append(visao)
        if not achadas:
            continue
        a, b = next(iter(achadas))
        todas = sorted({v for vs in achadas.values() for v in vs}, key=list(VISOES).index)
        nomes = " e ".join(VISOES[v].split(" (")[0].lower() for v in todas)
        mais = f" (e mais {len(achadas) - 1} pares)" if len(achadas) > 1 else ""
        paleta = "cinza" if "cinza" in todas else "okabe_ito"
        tracos = tuple(sorted({t for par in achadas for _n, t in par if t}))
        avisos.append(
            Aviso(
                "cores",
                f"{_onde(painel, rotulos).capitalize()}, «{a[0]}» e «{b[0]}» se confundem em {nomes}{mais}",
                painel,
                "figura",
                (paleta, tracos),
            )
        )
    return avisos


# ------------------------------------------------------------------ os textos sobrepostos


def _sobreposicoes(textos: list[_Texto], renderizador, rotulos: dict, maximo: int = 4) -> list[Aviso]:
    caixas = []
    for t in textos:
        try:
            c = t.artista.get_window_extent(renderizador)
        except (RuntimeError, ValueError):
            continue
        if c.width > 0 and c.height > 0 and np.isfinite([c.x0, c.y0, c.x1, c.y1]).all():
            caixas.append((t, c))
    if len(caixas) < 2:
        return []
    m = np.array([[c.x0, c.y0, c.x1, c.y1] for _t, c in caixas])
    folga = 1.0  # px: o encosto não conta
    dx = np.minimum(m[:, None, 2], m[None, :, 2]) - np.maximum(m[:, None, 0], m[None, :, 0])
    dy = np.minimum(m[:, None, 3], m[None, :, 3]) - np.maximum(m[:, None, 1], m[None, :, 1])
    i, j = np.nonzero(np.triu((dx > folga) & (dy > folga), k=1))
    avisos = []
    pares = [(caixas[a][0], caixas[b][0]) for a, b in zip(i, j, strict=True)]
    pares = [(a, b) for a, b in pares if a.objeto is None or a.objeto != b.objeto]  # os pedaços de um texto se encostam
    for ta, tb in pares:
        painel = ta.painel if ta.painel == tb.painel else (ta.painel or tb.painel)
        avisos.append(
            Aviso(
                "sobreposicao",
                f"{_onde(painel, rotulos).capitalize()}, «{_curto(ta)}» está por cima de «{_curto(tb)}»",
                painel,
                objeto=tb.objeto or ta.objeto,
            )
        )
        if len(avisos) == maximo:
            resto = len(pares) - maximo
            if resto:
                avisos.append(Aviso("sobreposicao", f"E mais {resto} textos por cima de outros"))
            break
    return avisos


def _curto(t: _Texto, n: int = 24) -> str:
    texto = " ".join(t.artista.get_text().split())
    return texto if len(texto) <= n else texto[: n - 1] + "…"


# ------------------------------------------------------------------ as unidades


def _unidades(pagina: PaginaDesenhada, figura: Figura, rotulos: dict) -> list[Aviso]:
    avisos = []
    for p in figura.paineis:
        if p.imagem:
            continue
        for ax in pagina.grupos.get(p.id, []):
            if not ax.get_visible() or not ax.axison:
                continue
            for letra, eixo in (("x", ax.xaxis), ("y", ax.yaxis)):
                if not eixo.get_visible() or not _marcas_desenhadas(eixo):
                    continue
                nome = " ".join(eixo.label.get_text().split()) if eixo.label.get_visible() else ""
                if not nome:
                    avisos.append(
                        Aviso(
                            "unidade",
                            f"{_onde(p.id, rotulos).capitalize()}, o eixo {letra} não tem o nome nem a unidade",
                            p.id,
                        )
                    )
                elif not _COM_UNIDADE.search(nome) and not any(s in nome.lower() for s in _SEM_DIMENSAO):
                    avisos.append(
                        Aviso(
                            "unidade",
                            f"{_onde(p.id, rotulos).capitalize()}, o nome do eixo {letra} («{nome}») não tem a unidade",
                            p.id,
                        )
                    )
    return avisos


# ------------------------------------------------------------------ o conserto


def _com_a_letra(o: Objeto, minimo: float) -> Objeto:
    """O objeto com as letras de pelo menos ``minimo`` pt (o sobrescrito e o subscrito, menores, contam pela linha)."""
    trechos = tuple(replace(t, tamanho_pt=max(t.tamanho_pt, minimo)) if t.tamanho_pt else t for t in o.trechos)
    return o.com(tamanho_pt=max(o.tamanho_pt, minimo) if o.tamanho_pt else 0.0, trechos=trechos)


def corrigir(figura: Figura, aviso: Aviso) -> Figura | None:
    """A figura com o ``aviso`` consertado (só os de ``conserto == "figura"``; os outros: ``None``)."""
    if aviso.conserto != "figura":
        return None
    estilo = figura.estilo
    if aviso.tipo == "letra":
        minimo, _tipo = aviso.dados
        campos = {n: max(getattr(estilo, n), minimo) for n in set(_CAMPO_DO_TIPO.values())}
        paineis = tuple(
            replace(
                p,
                estilos_dos_textos=tuple((k, max(t, minimo) if t else t, peso) for k, t, peso in p.estilos_dos_textos),
            )
            for p in figura.paineis
        )
        objetos = tuple(_com_a_letra(o, minimo) for o in figura.objetos)
        return figura.com(estilo=replace(estilo, **campos), paineis=paineis, objetos=objetos)
    if aviso.tipo == "linha":
        if aviso.dados == ("moldura",):
            return figura.com(estilo=replace(estilo, eixo_pt=max(estilo.eixo_pt, LINHA_MINIMA_PT)))
        paineis = tuple(
            replace(
                p,
                tracos=tuple(
                    (
                        i,
                        replace(e, espessura_pt=max(e.espessura_pt, LINHA_MINIMA_PT))
                        if e.espessura_pt is not None
                        else e,
                    )
                    for i, e in p.tracos
                ),
            )
            for p in figura.paineis
        )
        return figura.com(estilo=replace(estilo, linha_pt=max(estilo.linha_pt, LINHA_MINIMA_PT)), paineis=paineis)
    if aviso.tipo == "cores":
        paleta, tracos = aviso.dados
        tracejado = paleta == "cinza"
        paineis = tuple(
            replace(
                p,
                tracos=tuple(
                    (i, replace(e, cor=None, tracejado=None if tracejado else e.tracejado)) if i in tracos else (i, e)
                    for i, e in p.tracos
                ),
            )
            if p.id == aviso.painel
            else p
            for p in figura.paineis
        )
        return figura.com(estilo=replace(estilo, paleta=paleta), paineis=paineis)
    if aviso.tipo == "latex":
        return figura.com(estilo=replace(estilo, latex=False))
    return None


__all__ = [
    "DIFERENCA_MINIMA",
    "DPI_MINIMO",
    "LINHA_MINIMA_PT",
    "MINIMO_DA_LETRA_PT",
    "TIPOS",
    "Aviso",
    "confundem",
    "corrigir",
    "perfil_da_figura",
    "verificar",
]
