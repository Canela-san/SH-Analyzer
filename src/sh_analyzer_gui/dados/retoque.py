"""O retoque da página desenhada (docs/gui-melhorias.md, 5.8): a mudança que só troca artistas não monta a página de
novo. A área Figuras guarda a última :class:`~.desenho_da_figura.PaginaDesenhada`, e uma figura nova que difere dela
só no que o retoque sabe trocar muda os artistas e só rasteriza (o leiaute, os eixos e a redução das curvas ficam).

**O que o retoque troca** (:data:`CAMPOS`), painel a painel:

* o estilo dos traços (a cor, a espessura, o tracejado e o nome na legenda; o marcador e o preenchimento não): nas linhas do painel,
  no inset e na legenda;
* a legenda, de um canto a outro, para o "livre" (o arrasto) ou a automática: fora do eixo ou sem ela, o leiaute
  muda, e a página é desenhada de novo;
* os deslocamentos do rótulo e dos nomes dos eixos (o arrasto).

Qualquer outra diferença (o estilo da figura, os textos, os limites, a grade, os dados colhidos) monta a página do
zero, como antes. :func:`so_retoque` decide na thread da interface (só compara as figuras);
:func:`retocar` troca os artistas na de trabalho, e devolve ``False`` (sem mexer em nada) quando falta um artista
que ele esperava (a legenda que a figura antiga não tinha): então a página também é desenhada de novo.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import fields

from .desenho.aparencia import aplicar_o_estilo
from .desenho_da_figura import (
    LUGARES_DA_LEGENDA,
    PaginaDesenhada,
    _assentar_as_legendas,
    _seguro,
    deslocar_o_texto,
    no_estilo,
    textos_deslocaveis,
)
from .figura import DESLOCAVEIS, EstiloDoTraco, Figura, Painel

CAMPOS = ("tracos", "legenda", "legenda_xy", "deslocamentos")
"""Os campos do painel que o retoque troca."""
LEGENDAS_DO_RETOQUE = ("melhor", "sup_dir", "sup_esq", "inf_dir", "inf_esq", "livre")
"""As legendas dentro do eixo: trocar entre elas não muda o leiaute."""


def so_retoque(antes: Figura, depois: Figura) -> bool:
    """Se ``depois`` difere de ``antes`` só no que :func:`retocar` troca."""
    if any(getattr(antes, f.name) != getattr(depois, f.name) for f in fields(Figura) if f.name != "paineis"):
        return False
    if [p.id for p in antes.paineis] != [p.id for p in depois.paineis]:
        return False
    return all(painel_so_retoque(a, d) for a, d in zip(antes.paineis, depois.paineis, strict=True))


def painel_so_retoque(a: Painel, d: Painel, neutros: Collection[str] = ()) -> bool:
    """Se o painel ``d`` difere de ``a`` só no que o retoque troca (e nos campos ``neutros``)."""
    fora = {*CAMPOS, *neutros}
    if any(getattr(a, f.name) != getattr(d, f.name) for f in fields(Painel) if f.name not in fora):
        return False
    if a.legenda != d.legenda and not (a.legenda in LEGENDAS_DO_RETOQUE and d.legenda in LEGENDAS_DO_RETOQUE):
        return False
    ids = {i for i, _e in a.tracos} | {i for i, _e in d.tracos}
    return all(
        (antes.marcador, antes.preencher) == (depois.marcador, depois.preencher)
        for antes, depois in ((a.estilo_do_traco(i), d.estilo_do_traco(i)) for i in ids)
    )


def retocar(pagina: PaginaDesenhada, antes: Figura, depois: Figura) -> bool:
    """Troca em ``pagina`` (a desenhada de ``antes``) o que mudou para ``depois``. ``False``: a página precisa ser
    desenhada de novo (nada foi trocado)."""
    if not so_retoque(antes, depois):
        return False
    mudados = {d.id for a, d in zip(antes.paineis, depois.paineis, strict=True) if a != d}
    if not pode_retocar(pagina, antes, depois, mudados):
        return False
    retocar_os_paineis(pagina, antes, depois, mudados)
    return True


def _pares(antes: Figura, depois: Figura, ids: Collection[str]) -> list[tuple[Painel, Painel]]:
    de_antes = {p.id: p for p in antes.paineis}
    return [(de_antes[p.id], p) for p in depois.paineis if p.id in ids]


def pode_retocar(pagina: PaginaDesenhada, antes: Figura, depois: Figura, ids: Collection[str]) -> bool:
    """Se a página tem as legendas que o retoque dos painéis ``ids`` precisa (a automática com um traço só não existe)."""
    return all(a.legenda == d.legenda or _legendas(pagina, d.id) for a, d in _pares(antes, depois, ids))


def retocar_os_paineis(pagina: PaginaDesenhada, antes: Figura, depois: Figura, ids: Collection[str]) -> None:
    with no_estilo(pagina.rc):
        for a, d in _pares(antes, depois, ids):
            if a.tracos != d.tracos:
                _retocar_os_tracos(pagina, d)
            if (a.legenda, a.legenda_xy) != (d.legenda, d.legenda_xy):
                _retocar_a_legenda(pagina, d)
            if a.deslocamentos != d.deslocamentos:
                _retocar_os_textos(pagina, a, d)


def _eixos(pagina: PaginaDesenhada, id_do_painel: str) -> list:
    """Os eixos do painel, os gêmeos (o y da direita do espectro) e os insets."""
    proprios = pagina.grupos.get(id_do_painel, [])
    todos = [ax for ax in pagina.mpl.axes if any(ax.bbox.bounds == p.bbox.bounds for p in proprios)]
    return todos + [dentro for ax in todos for dentro in ax.child_axes]


def _legendas(pagina: PaginaDesenhada, id_do_painel: str) -> list:
    return [lg for ax in pagina.grupos.get(id_do_painel, []) if (lg := ax.get_legend()) is not None]


def _estilo(linha, e: EstiloDoTraco) -> dict:
    padrao = linha._sh_padrao
    espessura = e.espessura_pt if e.espessura_pt is not None else padrao["linewidth"]
    estilo = {
        "color": e.cor or padrao["color"],
        "linestyle": e.tracejado or padrao["linestyle"],
        "linewidth": espessura,
        "label": padrao["label"] if e.nome is None else _seguro(e.nome),
    }
    if e.marcador:
        estilo["markersize"] = 2.5 + 2.5 * espessura
    return estilo


def _retocar_os_tracos(pagina: PaginaDesenhada, painel: Painel) -> None:
    for ax in _eixos(pagina, painel.id):
        for linha in ax.lines:
            if getattr(linha, "_sh_painel", None) == painel.id and hasattr(linha, "_sh_padrao"):
                aplicar_o_estilo(linha, _estilo(linha, painel.estilo_do_traco(linha._sh_traco)))
    for legenda in _legendas(pagina, painel.id):
        tracos = getattr(legenda, "_sh_tracos", [])
        linhas = {
            linha._sh_traco: linha
            for ax in _eixos(pagina, painel.id)
            for linha in ax.lines
            if getattr(linha, "_sh_painel", None) == painel.id and hasattr(linha, "_sh_traco")
        }
        for traco, alca, texto in zip(tracos, legenda.legend_handles, legenda.get_texts(), strict=False):
            linha = linhas.get(traco)
            if linha is None:
                continue
            estilo = _estilo(linha, painel.estilo_do_traco(traco))
            texto.set_text(estilo.pop("label"))
            estilo.pop("markersize", None)
            if alca is not None:
                alca.set(**estilo)


def _retocar_a_legenda(pagina: PaginaDesenhada, painel: Painel) -> None:
    for legenda in _legendas(pagina, painel.id):
        ax = legenda.axes
        legenda._sh_melhor = painel.legenda == "melhor"
        if painel.legenda == "livre":
            legenda._sh_livre = painel.legenda_xy or (0.5, 0.5)
            legenda.set_loc("center")
            legenda.set_bbox_to_anchor(legenda._sh_livre, transform=ax.transAxes)
            legenda.set_in_layout(False)
        else:
            legenda._sh_livre = None
            legenda.set_bbox_to_anchor(None)
            legenda.set_loc(LUGARES_DA_LEGENDA[painel.legenda]["loc"] if painel.legenda != "melhor" else "upper right")
    if painel.legenda == "melhor":
        _assentar_as_legendas(pagina.mpl)


def _retocar_os_textos(pagina: PaginaDesenhada, antes: Painel, depois: Painel) -> None:
    eixos = pagina.grupos.get(depois.id, [])
    if not eixos:
        return
    de_antes = {nome: (dx, dy) for nome, dx, dy in antes.deslocamentos}
    de_depois = {nome: (dx, dy) for nome, dx, dy in depois.deslocamentos}
    for nome in DESLOCAVEIS:
        if de_antes.get(nome) != de_depois.get(nome):
            dx, dy = de_depois.get(nome, (0.0, 0.0))
            for texto in textos_deslocaveis(eixos, nome):
                deslocar_o_texto(pagina.mpl, texto, dx, dy)
