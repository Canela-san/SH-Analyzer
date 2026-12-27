"""Arrumar os itens da página das Figuras (docs/plan-v1.5.md, FIG-04), sem Qt: mover, redimensionar pela alça, girar,
alinhar, distribuir, igualar, agrupar, travar, a ordem das camadas, duplicar, copiar e colar. Um item é um objeto livre ou,
na composição livre, um painel. Cada função devolve a figura nova; as medidas são em milímetros da página, o y para baixo.

O tamanho de um texto só se sabe depois de o arrumar em linhas: quem chama passa os :class:`Quadro` de agora
(:func:`quadros`, com o que o desenho resolveu).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from typing import NamedTuple

from . import figura as fig
from . import objetos_da_pagina as objs
from .figura import Figura, FiguraInvalida, Painel
from .objetos_da_pagina import DE_PONTOS, Objeto

LADO_MINIMO_MM = 0.5
CANTOS = ((-1, -1), (1, -1), (1, 1), (-1, 1))
LADOS = ((0, -1), (1, 0), (0, 1), (-1, 0))
TODAS_AS_ALCAS = CANTOS + LADOS
"""As alças: −1, 0 e 1 em cada direção, a partir do meio (o y para baixo)."""
A_LETRA_CRESCE = ("texto", "equacao", "legenda")
"""Os que, puxados pelo canto, mudam o tamanho da letra."""
FORMATO_DA_COPIA = "sh-analyzer-objetos"
_PARTE = {"esquerda": 0.0, "centro": 0.5, "direita": 1.0, "cima": 0.0, "meio": 0.5, "baixo": 1.0}
Caixa = tuple[float, float, float, float]


class Quadro(NamedTuple):
    """A caixa de um item, e o giro dela em volta do meio (graus, anti-horário)."""

    x: float
    y: float
    largura: float
    altura: float
    giro: float = 0.0

    @property
    def centro(self) -> tuple[float, float]:
        return self.x + self.largura / 2, self.y + self.altura / 2

    def _eixos(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """As direções da largura e da altura na página."""
        c, s = math.cos(math.radians(self.giro)), math.sin(math.radians(self.giro))
        return (c, -s), (s, c)

    def alca(self, alca: tuple[int, int]) -> tuple[float, float]:
        (cx, cy), (u, v) = self.centro, self._eixos()
        a, b = alca[0] * self.largura / 2, alca[1] * self.altura / 2
        return cx + a * u[0] + b * v[0], cy + a * u[1] + b * v[1]

    @property
    def cantos(self) -> list[tuple[float, float]]:
        return [self.alca(a) for a in CANTOS]

    @property
    def limites(self) -> Caixa:
        if not self.giro:
            return self.x, self.y, self.x + self.largura, self.y + self.altura
        xs, ys = zip(*self.cantos, strict=True)
        return min(xs), min(ys), max(xs), max(ys)

    def contem(self, x: float, y: float, folga: float = 0.0) -> bool:
        (cx, cy), (u, v) = self.centro, self._eixos()
        dx, dy = x - cx, y - cy
        return (
            abs(dx * u[0] + dy * u[1]) <= self.largura / 2 + folga
            and abs(dx * v[0] + dy * v[1]) <= self.altura / 2 + folga
        )


def quadro_do_painel(figura: Figura, p: Painel) -> Quadro:
    x, y, largura, altura = fig.caixa_do_painel(figura, p)
    return Quadro(x * figura.largura_mm, y * figura.altura_mm, largura * figura.largura_mm, altura * figura.altura_mm)


def quadros(figura: Figura, desenhados: Mapping[str, tuple[Objeto, Caixa]] | None = None) -> dict[str, Quadro]:
    """O de cada item. ``desenhados``: de cada objeto, como ele estava no último desenho e a caixa que o desenho achou."""
    desenhados = desenhados or {}
    saida = {p.id: quadro_do_painel(figura, p) for p in figura.paineis}
    for o in figura.objetos:
        letra = letra_da_figura(figura, o)
        saida[o.id] = Quadro(*_caixa_de_agora(o, *desenhados.get(o.id, (o, None)), letra), o.giro)
    return saida


def letra_da_figura(figura: Figura, o: Objeto) -> float:
    """O tamanho (pt) do texto de quem não tem um próprio."""
    return figura.estilo.legenda_pt if o.tipo == "legenda" else figura.estilo.texto_pt


def _caixa_de_agora(o: Objeto, antes: Objeto, caixa: Caixa | None, letra: float) -> Caixa:
    """A caixa de ``o``, que no último desenho era ``antes``, na ``caixa``: a do conteúdo cresce com a letra até o próximo."""
    if o.tipo == "qr":
        return o.x, o.y, o.largura, o.altura or o.largura
    if caixa is None or o.tipo not in objs.DO_TAMANHO_DO_CONTEUDO:
        return o.x, o.y, o.largura, o.altura
    k = (o.tamanho_pt or letra) / (antes.tamanho_pt or letra)
    largura, altura = o.largura or caixa[2] * k, o.altura or caixa[3] * k
    x = o.x if o.largura else o.x - _PARTE[o.alinhamento] * largura
    y = o.y if o.altura else o.y - _PARTE[o.vertical] * altura
    return x, y, largura, altura


def uniao(caixas: Iterable[Caixa]) -> Caixa:
    x0, y0, x1, y1 = zip(*caixas, strict=True)
    return min(x0), min(y0), max(x1), max(y1)


def _com_os_itens(figura: Figura, novos: Mapping[str, Painel | Objeto]) -> Figura:
    if not novos:
        return figura
    return figura.com(
        paineis=tuple(novos.get(p.id, p) for p in figura.paineis),
        objetos=tuple(novos.get(o.id, o) for o in figura.objetos),
    )


def _soltos(figura: Figura, ids: Collection[str]) -> list[Painel | Objeto]:
    return [i for i in (*figura.paineis, *figura.objetos) if i.id in ids and not i.travado]


# ------------------------------------------------------------------ as alças


def alcas(o: Objeto) -> tuple[tuple[int, int], ...]:
    """As alças de um objeto. As linhas não têm: puxam-se os pontos delas."""
    if o.tipo in ("linha", "seta", "polilinha"):
        return ()
    if o.tipo in ("imagem", "qr", "chamada", "equacao", "legenda"):
        return CANTOS
    if o.tipo == "texto":
        return CANTOS + ((1, 0), (-1, 0))
    return TODAS_AS_ALCAS


def na_proporcao(o: Objeto, alca: tuple[int, int]) -> bool:
    """Se a alça muda os dois lados juntos, sem pedir (a imagem, o QR, a letra de um texto)."""
    return o.tipo in objs.NA_PROPORCAO or (o.tipo in A_LETRA_CRESCE and 0 not in alca)


def redimensionar(
    q: Quadro, alca: tuple[int, int], ponto: tuple[float, float], *, proporcao: bool = False, do_centro: bool = False
) -> Quadro:
    """O quadro com a ``alca`` puxada até o ``ponto``: a do lado de lá fica parada (``do_centro``: o meio)."""
    hx, hy = alca
    u, v = q._eixos()
    parado = q.centro if do_centro else q.alca((-hx, -hy))
    dx, dy = ponto[0] - parado[0], ponto[1] - parado[1]
    vezes = 2.0 if do_centro else 1.0
    largura = max(hx * (dx * u[0] + dy * u[1]) * vezes, LADO_MINIMO_MM) if hx else q.largura
    altura = max(hy * (dx * v[0] + dy * v[1]) * vezes, LADO_MINIMO_MM) if hy else q.altura
    if proporcao and q.largura > 0 and q.altura > 0:
        k = max(largura / q.largura if hx else 0.0, altura / q.altura if hy else 0.0)
        k = max(k, LADO_MINIMO_MM / min(q.largura, q.altura))
        largura, altura = q.largura * k, q.altura * k
    a, b = (0.0, 0.0) if do_centro else (hx * largura / 2, hy * altura / 2)
    cx, cy = parado[0] + a * u[0] + b * v[0], parado[1] + a * u[1] + b * v[1]
    return Quadro(cx - largura / 2, cy - altura / 2, largura, altura, q.giro)


def com_o_quadro(o: Objeto, antes: Quadro, depois: Quadro, alca: tuple[int, int], letra_pt: float) -> Objeto:
    """O objeto no quadro novo. Num texto, uma equação ou uma legenda, o canto muda a letra (``letra_pt``: a de quem não
    tem uma própria), e o lado do texto, a largura em que a linha quebra."""
    if o.tipo in A_LETRA_CRESCE and 0 not in alca:
        k = depois.largura / antes.largura if antes.largura > 1e-9 else 1.0
        minimo, maximo = fig.TAMANHO_PT
        tamanho = min(max((o.tamanho_pt or letra_pt) * k, minimo), maximo)
        k = tamanho / (o.tamanho_pt or letra_pt)
        trechos = tuple(
            replace(t, tamanho_pt=min(max(t.tamanho_pt * k, minimo), maximo)) if t.tamanho_pt else t for t in o.trechos
        )
        x = depois.x if o.largura else depois.x + _PARTE[o.alinhamento] * depois.largura
        y = depois.y if o.altura else depois.y + _PARTE[o.vertical] * depois.altura
        return o.com(
            x=x, y=y, tamanho_pt=round(tamanho, 1), trechos=trechos, largura=o.largura * k, altura=o.altura * k,
            margem_mm=o.margem_mm * k, raio_mm=o.raio_mm * k,
        )  # fmt: skip
    if o.tipo == "texto":
        return o.com(x=depois.x, largura=depois.largura)
    return o.com(x=depois.x, y=depois.y, largura=depois.largura, altura=depois.altura)


def com_a_caixa(figura: Figura, id_: str, antes: Quadro, depois: Quadro, alca: tuple[int, int]) -> Figura:
    """A figura com o item no quadro novo."""
    item = figura.item(id_)
    if isinstance(item, Painel):
        return _com_os_itens(figura, {id_: _no_quadro(figura, item, depois)})
    if item is None:
        return figura
    return _com_os_itens(figura, {id_: com_o_quadro(item, antes, depois, alca, letra_da_figura(figura, item))})


def escalar(
    figura: Figura, ids: Collection[str], k: float, parado: tuple[float, float], de: Mapping[str, Quadro]
) -> Figura:
    """Vários itens ``k`` vezes maiores, com o ponto ``parado`` no lugar (as letras também crescem)."""
    novos: dict[str, Painel | Objeto] = {}
    for item in _soltos(figura, ids):
        q = de[item.id]
        cx, cy = (parado[n] + (q.centro[n] - parado[n]) * k for n in (0, 1))
        largura, altura = q.largura * k, q.altura * k
        depois = Quadro(cx - largura / 2, cy - altura / 2, largura, altura, q.giro)
        if isinstance(item, Painel):
            novos[item.id] = _no_quadro(figura, item, depois)
        else:
            novos[item.id] = com_o_quadro(item, q, depois, (1, 1), letra_da_figura(figura, item))
    return _com_os_itens(figura, novos)


def _no_quadro(figura: Figura, p: Painel, q: Quadro) -> Painel:
    largura = min(max(q.largura / figura.largura_mm, fig.CAIXA_MINIMA), 1.5)
    altura = min(max(q.altura / figura.altura_mm, fig.CAIXA_MINIMA), 1.5)
    x = min(max(q.x / figura.largura_mm, -0.5), 1.0)
    y = min(max(q.y / figura.altura_mm, -0.5), 1.0)
    return replace(p, caixa=(round(x, 5), round(y, 5), round(largura, 5), round(altura, 5)))


def com_o_ponto(figura: Figura, id_: str, k: int, ponto: tuple[float, float]) -> Figura:
    """Uma linha com o ponto ``k`` em outro lugar."""
    o = figura.item(id_)
    if not isinstance(o, Objeto) or o.tipo not in DE_PONTOS:
        return figura
    pontos = pontos_na_pagina(o)
    pontos[k] = ponto
    return _com_os_itens(figura, {id_: o.com_os_pontos(pontos)})


def pontos_na_pagina(o: Objeto) -> list[tuple[float, float]]:
    """Os pontos de uma linha onde estão na página, com o giro."""
    from .desenho.contornos import girar_pontos

    return girar_pontos(o.pontos_mm(), (o.x + o.largura / 2, o.y + o.altura / 2), o.giro)


# ------------------------------------------------------------------ mover e girar


def mover(figura: Figura, ids: Collection[str], dx: float, dy: float) -> Figura:
    """Os itens que não estão travados, ``(dx, dy)`` adiante. O que um balão aponta fica parado, a não ser que esteja num
    painel que também anda."""
    if not dx and not dy:
        return figura
    andam = _soltos(figura, ids)
    paineis = [quadro_do_painel(figura, p) for p in andam if isinstance(p, Painel)]
    novos: dict[str, Painel | Objeto] = {}
    for item in andam:
        if isinstance(item, Painel):
            q = quadro_do_painel(figura, item)
            novos[item.id] = _no_quadro(figura, item, q._replace(x=q.x + dx, y=q.y + dy))
        else:
            leva = item.alvo is not None and any(q.contem(*item.alvo) for q in paineis)
            novos[item.id] = item.movido(dx, dy, com_o_alvo=leva)
    return _com_os_itens(figura, novos)


def girar(
    figura: Figura, ids: Collection[str], graus: float, centro: tuple[float, float], de: Mapping[str, Quadro]
) -> Figura:
    """Os objetos girados ``graus`` em volta do ``centro``, cada um com o próprio giro junto (os painéis não giram)."""
    from .desenho.contornos import girar_pontos

    novos: dict[str, Painel | Objeto] = {}
    for item in _soltos(figura, ids):
        if isinstance(item, Painel):
            continue
        meio = de[item.id].centro
        x, y = girar_pontos([meio], centro, graus)[0]
        novos[item.id] = item.movido(x - meio[0], y - meio[1]).com(giro=item.giro + graus)
    return _com_os_itens(figura, novos)


# ------------------------------------------------------------------ alinhar, distribuir, igualar


def com_o_grupo(figura: Figura, ids: Collection[str]) -> set[str]:
    """Os ``ids`` com os companheiros de grupo deles."""
    itens = (*figura.paineis, *figura.objetos)
    grupos = {i.grupo for i in itens if i.id in ids and i.grupo}
    return {i.id for i in itens if i.id in ids or i.grupo in grupos}


def _unidades(figura: Figura, ids: Collection[str], de: Mapping[str, Quadro]) -> list[tuple[set[str], Caixa]]:
    """Cada item, ou cada grupo inteiro, com a caixa dele."""
    saida: dict[str, set[str]] = {}
    for item in _soltos(figura, ids):
        saida.setdefault(f"grupo {item.grupo}" if item.grupo else item.id, set()).add(item.id)
    return [(grupo, uniao(de[i].limites for i in grupo)) for grupo in saida.values()]


def alinhar(
    figura: Figura, ids: Collection[str], como: str, de: Mapping[str, Quadro], *, na_pagina: bool = False
) -> Figura:
    """``como``: esquerda, centro, direita, cima, meio ou baixo. Entre os escolhidos; um só, ou ``na_pagina``, na página."""
    unidades = _unidades(figura, ids, de)
    if not unidades:
        return figura
    if na_pagina or len(unidades) == 1:
        fora = (0.0, 0.0, figura.largura_mm, figura.altura_mm)
    else:
        fora = uniao(c for _g, c in unidades)
    k = 0 if como in ("esquerda", "centro", "direita") else 1
    parte = _PARTE[como]
    for grupo, c in unidades:
        d = (fora[k] + parte * (fora[k + 2] - fora[k])) - (c[k] + parte * (c[k + 2] - c[k]))
        figura = mover(figura, grupo, *((d, 0.0) if k == 0 else (0.0, d)))
    return figura


def distribuir(figura: Figura, ids: Collection[str], eixo: str, de: Mapping[str, Quadro]) -> Figura:
    """Os vãos iguais entre três itens ou mais; o primeiro e o último ficam onde estão."""
    k = 0 if eixo == "x" else 1
    unidades = sorted(_unidades(figura, ids, de), key=lambda u: u[1][k] + u[1][k + 2])
    if len(unidades) < 3:
        return figura
    ocupado = sum(c[k + 2] - c[k] for _g, c in unidades)
    vao = (unidades[-1][1][k + 2] - unidades[0][1][k] - ocupado) / (len(unidades) - 1)
    onde = unidades[0][1][k]
    for grupo, c in unidades:
        d = onde - c[k]
        figura = mover(figura, grupo, *((d, 0.0) if k == 0 else (0.0, d)))
        onde += c[k + 2] - c[k] + vao
    return figura


def igualar(figura: Figura, ids: Sequence[str], o_que: str, de: Mapping[str, Quadro]) -> Figura:
    """A ``largura``, a ``altura`` ou ``ambos`` os lados do primeiro dos ``ids`` nos outros. As letras não mudam: um texto só
    ganha a largura."""
    if len(ids) < 2:
        return figura
    modelo = de[ids[0]]
    novos: dict[str, Painel | Objeto] = {}
    for item in _soltos(figura, set(ids[1:])):
        q = de[item.id]
        largura = modelo.largura if o_que in ("largura", "ambos") else q.largura
        altura = modelo.altura if o_que in ("altura", "ambos") else q.altura
        novo_q = q._replace(largura=largura, altura=altura)
        if isinstance(item, Painel):
            novos[item.id] = _no_quadro(figura, item, novo_q)
        elif item.tipo == "texto":
            novos[item.id] = item.com(x=q.x, largura=largura)
        elif item.tipo not in A_LETRA_CRESCE:
            novos[item.id] = item.com(x=q.x, y=q.y, largura=largura, altura=altura)
    return _com_os_itens(figura, novos)


# ------------------------------------------------------------------ a ordem, os grupos, a trava


def _com_a_ordem(figura: Figura, ordem: Sequence[str]) -> Figura:
    return figura if tuple(ordem) == figura.em_camadas() else figura.com(ordem=tuple(ordem))


def na_ordem(figura: Figura, ids: Collection[str], como: str) -> Figura:
    """``como``: frente, tras, avancar ou recuar (um lugar)."""
    ordem = list(figura.em_camadas())
    deles = [i for i in ordem if i in ids]
    outros = [i for i in ordem if i not in ids]
    if como == "frente":
        return _com_a_ordem(figura, outros + deles)
    if como == "tras":
        return _com_a_ordem(figura, deles + outros)
    passo = 1 if como == "avancar" else -1
    for i in reversed(deles) if passo > 0 else deles:
        k = ordem.index(i)
        if 0 <= k + passo < len(ordem) and ordem[k + passo] not in ids:
            ordem[k], ordem[k + passo] = ordem[k + passo], ordem[k]
    return _com_a_ordem(figura, ordem)


def levar_na_ordem(figura: Figura, id_: str, indice: int) -> Figura:
    """O item na posição ``indice`` da pilha (0: o fundo), como a lista de camadas o soltou."""
    ordem = [i for i in figura.em_camadas() if i != id_]
    ordem.insert(indice, id_)
    return _com_a_ordem(figura, ordem)


def marcar(figura: Figura, ids: Collection[str], **campos) -> Figura:
    """``travado``, ``oculto`` ou ``grupo`` em cada item (e ``nome``, nos objetos)."""
    novos: dict[str, Painel | Objeto] = {}
    for item in (*figura.paineis, *figura.objetos):
        if item.id in ids:
            dele = {k: v for k, v in campos.items() if k != "nome" or isinstance(item, Objeto)}
            novos[item.id] = replace(item, **dele)
    return _com_os_itens(figura, novos)


def agrupar(figura: Figura, ids: Collection[str], grupo: str) -> Figura:
    return marcar(figura, com_o_grupo(figura, ids), grupo=grupo)


def desagrupar(figura: Figura, ids: Collection[str]) -> Figura:
    return marcar(figura, com_o_grupo(figura, ids), grupo="")


# ------------------------------------------------------------------ apagar, duplicar, copiar


def apagar(figura: Figura, ids: Collection[str]) -> Figura:
    """Sem os itens. A grade não fica sem painel nenhum."""
    paineis = tuple(p for p in figura.paineis if p.id not in ids)
    if figura.paineis and not paineis and not figura.livre:
        raise FiguraInvalida("a figura precisa de um painel: apague a figura inteira na lista dela")
    return figura.com(paineis=paineis, objetos=tuple(o for o in figura.objetos if o.id not in ids))


def _renomeados(objetos: Iterable[Objeto], novo_id: Callable[[], str], dx: float, dy: float) -> tuple[Objeto, ...]:
    grupos: dict[str, str] = {}
    saida = []
    for o in objetos:
        if o.grupo and o.grupo not in grupos:
            grupos[o.grupo] = novo_id()
        saida.append(o.movido(dx, dy, com_o_alvo=True).com(id=novo_id(), grupo=grupos.get(o.grupo, ""), travado=False))
    return tuple(saida)


def duplicar(
    figura: Figura, ids: Collection[str], novo_id: Callable[[], str], dx: float, dy: float
) -> tuple[Figura, list[str]]:
    """Os itens repetidos, ``(dx, dy)`` adiante e por cima de tudo, e os ids das cópias."""
    copias = _renomeados((o for o in figura.objetos if o.id in ids), novo_id, dx, dy)
    novos = [o.id for o in copias]
    figura = figura.com(objetos=figura.objetos + copias)
    if figura.livre:
        for p in [p for p in figura.paineis if p.id in ids]:
            id_ = novo_id()
            com = fig.acrescentar_painel(figura, id_, p.vista)
            q = quadro_do_painel(figura, p)
            lugar = {n: getattr(com.item(id_), n) for n in ("linha", "coluna", "linhas", "colunas")}
            copia = replace(p, id=id_, travado=False, grupo="", **lugar)
            copia = _no_quadro(figura, copia, q._replace(x=q.x + dx, y=q.y + dy))
            figura = fig.trocar_painel(com, copia).com(altura_mm=figura.altura_mm)
            novos.append(id_)
    ordem = [i for i in figura.em_camadas() if i not in novos] + novos
    return _com_a_ordem(figura, ordem), novos


def copiar(figura: Figura, ids: Collection[str]) -> str:
    """Os objetos em texto, para a área de transferência."""
    objetos = [objs.para_dict(o) for i in figura.em_camadas() if i in ids and isinstance(o := figura.item(i), Objeto)]
    return json.dumps({"formato": FORMATO_DA_COPIA, "objetos": objetos}, ensure_ascii=False)


def colar(figura: Figura, texto: str, novo_id: Callable[[], str], d: float) -> tuple[Figura, list[str]] | None:
    """Os objetos copiados, ``d`` mm adiante, e os ids deles; ``None``: o texto não é uma cópia de objetos."""
    try:
        dados = json.loads(texto)
        if dados["formato"] != FORMATO_DA_COPIA:
            return None
        objetos = [objs.de_dict(o, f"o objeto {k + 1} copiado") for k, o in enumerate(dados["objetos"])]
    except (ValueError, TypeError, KeyError):
        return None
    novos = _renomeados(objetos, novo_id, d, d)
    return figura.com(objetos=figura.objetos + novos), [o.id for o in novos]


__all__ = [
    "CANTOS",
    "FORMATO_DA_COPIA",
    "LADOS",
    "LADO_MINIMO_MM",
    "TODAS_AS_ALCAS",
    "Quadro",
    "agrupar",
    "alcas",
    "alinhar",
    "apagar",
    "colar",
    "com_a_caixa",
    "com_o_grupo",
    "com_o_ponto",
    "com_o_quadro",
    "copiar",
    "desagrupar",
    "distribuir",
    "duplicar",
    "escalar",
    "girar",
    "igualar",
    "letra_da_figura",
    "levar_na_ordem",
    "marcar",
    "mover",
    "na_ordem",
    "na_proporcao",
    "pontos_na_pagina",
    "quadro_do_painel",
    "quadros",
    "redimensionar",
    "uniao",
]
