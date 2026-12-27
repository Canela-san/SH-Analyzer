"""A página da figura na tela, por camadas (docs/plan-v1.5.md, FIG-01; docs/adr/0007), sem Qt: cada painel e cada objeto
guarda o próprio desenho, e uma mudança refaz só o que ela toca. Os pixels são os do Matplotlib, como na exportação.

:func:`comparar` diz, só olhando as duas figuras, o que se refaz (:class:`Mudanca`), ou ``None`` quando a página precisa ser
montada de novo (o tamanho, o estilo, a grade). :meth:`PaginaViva.atualizar` faz a mudança e devolve os ids das camadas
novas. Os dados das curvas são os colhidos no primeiro desenho: com outros, quem usa a página monta outra.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, fields
from typing import TYPE_CHECKING, cast

import numpy as np

from .desenho.anotacoes import girar_as_formas
from .desenho.base import TEXTOS
from .desenho.camadas import Camada, camada_do_fundo, camada_do_objeto, camada_do_painel, somar
from .desenho.eixos import _eixos_do_plano
from .desenho.formas import Resolvido
from .desenho.legendas import _assentar_as_legendas, _assentar_as_legendas_livres, _deslocar_os_textos
from .desenho.montagem import Montagem
from .desenho.objetos import contexto_da_figura, eixos_da_camada, ordenar_as_camadas, por_os_objetos
from .desenho.pagina import PaginaDesenhada
from .desenho.planos import _plano
from .desenho_da_figura import DadosDaFigura, _as_caixas, _para_o_latex, _reduzir, desenhar, no_estilo
from .figura import Figura, Painel
from .objetos_da_pagina import Objeto
from .projeto import VistaSalva
from .retoque import painel_so_retoque, pode_retocar, retocar_os_paineis

if TYPE_CHECKING:
    from matplotlib.backends.backend_agg import FigureCanvasAgg

NEUTROS = {"nome", "mantida", "margens_mm", "sangria_mm", "unidade", "ordem", "objetos", "paineis"}
"""Os campos da figura que não mudam os pixels, ou que têm a própria comparação."""
DO_FUNDO = {"fundo", "imagem_de_fundo"}
DA_GRADE = {"linhas", "colunas", "pesos_das_linhas", "pesos_das_colunas", "vao_mm"}
"""Os que na composição livre não contam."""
NEUTROS_DO_PAINEL = {"travado", "grupo", "oculto"}
_QUE_PINTAM = tuple(f.name for f in fields(Objeto) if f.name not in ("nome", "travado", "grupo", "oculto"))


@dataclass(frozen=True)
class Mudanca:
    """O que se refaz: os objetos (novos ou mudados), os painéis que só se retocam e os montados de novo (na composição
    livre, cada um sozinho)."""

    objetos: frozenset[str] = frozenset()
    retocados: frozenset[str] = frozenset()
    refeitos: frozenset[str] = frozenset()
    fundo: bool = False

    @property
    def leve(self) -> bool:
        """Se não mexe em nenhum painel: sai em poucos milissegundos."""
        return not self.retocados and not self.refeitos


def comparar(antes: Figura, depois: Figura) -> Mudanca | None:
    """O que muda de ``antes`` para ``depois``, com os mesmos dados; ``None``: a página inteira."""
    if antes.id != depois.id:
        return None
    livre = antes.livre and depois.livre
    fora = NEUTROS | DO_FUNDO | (DA_GRADE if livre else set())
    if any(getattr(antes, f.name) != getattr(depois, f.name) for f in fields(Figura) if f.name not in fora):
        return None
    paineis = _dos_paineis(antes, depois, livre)
    if paineis is None:
        return None
    retocados, refeitos = paineis
    de_antes = {o.id: o for o in antes.objetos}
    objetos = {o.id for o in depois.objetos if _pinta_diferente(de_antes.get(o.id), o)}
    mexidos = retocados | refeitos | ({p.id for p in antes.paineis} - {p.id for p in depois.paineis})
    if mexidos:  # a legenda solta mostra as curvas como elas estão
        objetos |= {
            o.id for o in depois.objetos if o.tipo == "legenda" and not o.oculto and (not o.paineis or mexidos & set(o.paineis))
        }  # fmt: skip
    fundo = any(getattr(antes, n) != getattr(depois, n) for n in DO_FUNDO)
    return Mudanca(frozenset(objetos), frozenset(retocados), frozenset(refeitos), fundo)


def _pinta_diferente(antes: Objeto | None, depois: Objeto) -> bool:
    """Se o objeto tem outro desenho: o nome, a trava e o grupo não pintam, e o que estava oculto não tinha camada."""
    if antes is depois or depois.oculto:
        return False
    if antes is None or antes.oculto:
        return True
    return any(getattr(antes, n) != getattr(depois, n) for n in _QUE_PINTAM)


def _dos_paineis(antes: Figura, depois: Figura, livre: bool) -> tuple[set[str], set[str]] | None:
    de_antes = {p.id: p for p in antes.paineis}
    if not livre and [p.id for p in antes.paineis] != [p.id for p in depois.paineis]:
        return None
    rotulos_antes, rotulos = antes.rotulos(), depois.rotulos()
    retocados, refeitos = set(), set()
    for p in depois.paineis:
        velho = de_antes.get(p.id)
        if velho is not None and velho.oculto != p.oculto and not livre:
            return None  # a grade se arruma sem ele
        if p.oculto:
            continue
        if velho is None or velho.oculto or rotulos_antes.get(p.id) != rotulos[p.id]:
            refeitos.add(p.id)
        elif any(
            getattr(velho, f.name) != getattr(p, f.name) for f in fields(Painel) if f.name not in _NAO_PINTAM[livre]
        ):
            (retocados if painel_so_retoque(velho, p, NEUTROS_DO_PAINEL) else refeitos).add(p.id)
    sozinhos = livre and not (depois.legenda_unica or depois.eixos_x_compartilhados or depois.eixos_y_compartilhados)
    sairam = set(de_antes) - {p.id for p in depois.paineis}
    if (refeitos or sairam) and not sozinhos:
        return None
    return retocados, refeitos


_NAO_PINTAM = {
    False: NEUTROS_DO_PAINEL,
    True: NEUTROS_DO_PAINEL | {"linha", "coluna", "linhas", "colunas"},  # a célula, na composição livre
}


def _refazer_os_paineis(
    pagina: PaginaDesenhada,
    figura: Figura,
    ids: Collection[str],
    sairam: Collection[str],
    vistas: Mapping[str, VistaSalva],
    dados: DadosDaFigura,
) -> None:
    """Na composição livre, os painéis ``ids`` montados de novo na ``pagina`` (e os que ``sairam``, tirados), sem tocar nos
    outros. Chame dentro do estilo da página; as curvas saem com a redução da prévia."""
    mpl = pagina.mpl
    for id_ in {*ids, *sairam}:
        _tirar_o_painel(pagina, id_)
    planos = [_plano(p, vistas, dados) for p in figura.em_ordem() if p.id in ids and not p.oculto]
    textos = TEXTOS[figura.idioma]
    montagem = Montagem(mpl, figura, textos, True)
    for plano in planos:
        montagem.por(plano)
    montagem.terminar()
    novos = [ax for eixos in montagem.eixos_do_painel.values() for ax in eixos_da_camada(eixos)]
    _assentar_as_legendas_livres(mpl)
    if pagina.rc.get("text.usetex"):
        _para_o_latex([t for ax in novos for t in ax.findobj()])
    renderizador = cast("FigureCanvasAgg", mpl.canvas).get_renderer()
    with renderizador._draw_disabled():  # pyright: ignore[reportAttributeAccessIssue]  # os textos e os títulos acham o lugar deles, sem pintar nada
        for ax in novos:
            ax.draw(renderizador)
    girar_as_formas(mpl)
    for plano in planos:
        _deslocar_os_textos(mpl, montagem.eixos_do_painel[plano.painel.id], plano.painel)
    for curva in montagem.curvas:
        _reduzir(curva, exato=False, todos=False)
    _assentar_as_legendas(mpl, novos)
    pagina.grupos.update(montagem.eixos_do_painel)
    pagina.curvas += [c.linha for c in montagem.curvas]
    pagina.paineis.update(_as_caixas(mpl.canvas, montagem.eixos_do_painel, 1.0))
    pagina.eixos.update({p.painel.id: e for p in planos if (e := _eixos_do_plano(p, figura, textos)) is not None})
    pagina.celulas = {p.id: (p.linha, p.coluna, p.linhas, p.colunas) for p in figura.paineis if not p.oculto}


def _tirar_o_painel(pagina: PaginaDesenhada, id_: str) -> None:
    eixos = eixos_da_camada(pagina.grupos.pop(id_, []))
    dele = {id(ax) for ax in eixos}
    pagina.curvas = [linha for linha in pagina.curvas if id(linha.axes) not in dele]
    for ax in eixos:
        ax.remove()
    for guardado in (pagina.paineis, pagina.eixos, pagina.celulas):
        guardado.pop(id_, None)


class PaginaViva:
    """A página desenhada de ``figura``, com as camadas. Uma thread de cada vez."""

    def __init__(self, figura: Figura, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura, dpi: float):
        self.figura, self.vistas, self.dados, self.dpi = figura, vistas, dados, dpi
        self.pagina = desenhar(figura, vistas, dados, dpi=dpi, exato=False)
        self.camadas: dict[str, Camada] = {}
        self._elementos: list | None = None
        with no_estilo(self.pagina.rc):
            self.fundo = camada_do_fundo(self.pagina, figura)
            self._refazer_as_camadas([p.id for p in figura.paineis], list(self.pagina.objetos))

    def _refazer_as_camadas(self, paineis, objetos) -> set[str]:
        novas = {id_: camada_do_painel(self.pagina, id_) for id_ in paineis}
        novas |= {i: camada_do_objeto(self.pagina, self.pagina.objetos[i]) for i in objetos if i in self.pagina.objetos}
        for id_, camada in novas.items():
            if camada is None:
                self.camadas.pop(id_, None)
            else:
                self.camadas[id_] = camada
        return {id_ for id_, c in novas.items() if c is not None}

    # ------------------------------------------------------------------ ler

    @property
    def tamanho(self) -> tuple[int, int]:
        """A largura e a altura da página em pixels."""
        return int(self.pagina.mpl.bbox.width), int(self.pagina.mpl.bbox.height)

    @property
    def objetos(self) -> dict[str, Resolvido]:
        """De cada objeto à vista, as formas e a caixa dele (mm)."""
        return {id_: d.resolvido for id_, d in self.pagina.objetos.items()}

    def desenhados(self) -> dict[str, tuple[Objeto, tuple[float, float, float, float]]]:
        """Cada objeto à vista como foi desenhado, e a caixa dele: o que ``arrumar.quadros`` pede."""
        return {id_: (d.objeto, d.resolvido.caixa) for id_, d in self.pagina.objetos.items()}

    def ordem(self) -> list[str]:
        """As camadas à vista, do fundo para a frente."""
        ocultos = {i.id for i in (*self.figura.paineis, *self.figura.objetos) if i.oculto}
        return [i for i in self.figura.em_camadas() if i in self.camadas and i not in ocultos]

    def elementos(self) -> list:
        """O mapa dos painéis (``dados/mapa_da_pagina.py``), refeito só quando um deles muda."""
        if self._elementos is None:
            self._elementos = self.pagina.elementos()
        return self._elementos

    def compor(self) -> np.ndarray:
        """As camadas somadas (RGBA): o que a tela mostra."""
        from matplotlib.colors import to_rgb

        largura, altura = self.tamanho
        papel = np.empty((altura, largura, 4))
        papel[...] = (*(255.0 * np.asarray(to_rgb(self.figura.fundo or "white"))), 255.0)
        for camada in [*([self.fundo] if self.fundo is not None else []), *(self.camadas[i] for i in self.ordem())]:
            somar(papel, camada)
        return np.round(papel).astype(np.uint8)

    # ------------------------------------------------------------------ mudar

    def atualizar(
        self, figura: Figura, vistas: Mapping[str, VistaSalva] | None = None, dados: DadosDaFigura | None = None
    ) -> set[str] | None:
        """Leva a página a ``figura`` e devolve os ids das camadas que mudaram de desenho; ``None`` (sem mexer em nada): ela
        precisa ser desenhada de novo. ``vistas`` e ``dados``: os de agora, iguais aos de antes para os painéis que ficam
        (``colhidos.py``, :func:`mesmos_dados`)."""
        mudanca = comparar(self.figura, figura)
        if mudanca is None or not pode_retocar(self.pagina, self.figura, figura, mudanca.retocados):
            return None
        antes, self.figura = self.figura, figura
        self.vistas = self.vistas if vistas is None else vistas
        self.dados = self.dados if dados is None else dados
        pagina = self.pagina
        with no_estilo(pagina.rc):
            sairam = {p.id for p in antes.paineis} - {p.id for p in figura.paineis}
            if mudanca.refeitos or sairam:
                _refazer_os_paineis(pagina, figura, mudanca.refeitos, sairam, self.vistas, self.dados)
            if mudanca.retocados:
                retocar_os_paineis(pagina, antes, figura, mudanca.retocados)
            if mudanca.fundo:
                self.fundo = camada_do_fundo(pagina, figura)
            ficam = {o.id for o in figura.objetos}
            for id_ in [i for i in pagina.objetos if i not in ficam or i in mudanca.objetos]:
                for artista in pagina.objetos.pop(id_).artistas:
                    artista.remove()
            for id_ in [i for i in self.camadas if i not in ficam and figura.item(i) is None]:
                del self.camadas[id_]
            if mudanca.objetos:
                contexto = contexto_da_figura(figura, pagina.grupos, bool(pagina.rc.get("text.usetex")))
                pagina.objetos.update(por_os_objetos(pagina.mpl, figura, contexto, mudanca.objetos))
            ordenar_as_camadas(figura, pagina.grupos, pagina.objetos)
            if not mudanca.leve or sairam:
                self._elementos = None
            return self._refazer_as_camadas(mudanca.retocados | mudanca.refeitos, mudanca.objetos)


__all__ = ["Camada", "Mudanca", "PaginaViva", "comparar"]
