"""O que a edição pela página da figura grava (docs/gui-melhorias.md, 5.2), sem Qt: cada gesto num elemento do mapa
(``dados/mapa_da_pagina.py``) vira uma :class:`Mudanca` (a figura nova, ou as anotações novas de um painel), que a área
Figuras empilha como um passo de desfazer.

* **arrastar** (:func:`arrastar`): a legenda vira "livre" no lugar solto; o rótulo e os nomes dos eixos ganham um
  deslocamento em pt; a anotação anda nas unidades do eixo (a travada não sai do lugar); o inset anda ou muda de
  tamanho (o canto de baixo à direita); os dados andam com os limites; as divisões mudam os pesos da grade; a borda de
  baixo, a altura da página;
* **ampliar** (:func:`ampliar`, o Ctrl e a roda): os limites em volta do ponto;
* **editar o texto** (:func:`editar_texto`): o rótulo, o nome do eixo, o texto da anotação ou o nome do traço na
  legenda; :func:`texto_para_editar` é o texto com que o campo abre (o que o usuário escreveu, sem a unidade que o
  desenho põe atrás do nome do eixo);
* **o menu do clique direito** (:func:`esconder`, :func:`como_na_vista`, :func:`pode_esconder`,
  :func:`pode_voltar`): esconder o elemento (a legenda, o rótulo, o nome de um eixo, a anotação, o inset) e voltá-lo
  ao automático (os limites, a posição, o nome e o estilo que vêm da vista).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, fields, replace

from ...dados import figura as fig
from ...dados.anotacoes import Anotacao
from ...dados.figura import ALTURA_MINIMA_MM, DESLOCAVEIS, Figura, Painel
from ...dados.mapa_da_pagina import Elemento, MapaDoEixo, pesos_arrastados

ONDE = {
    "eixo": ("painel", "minimo_do_x"),
    "rotulo": ("painel", "rotulo_do_painel"),
    "titulo": ("painel", "campo_do_titulo"),
    "texto_livre": ("figura", "textos_da_figura"),
    "nome_x": ("painel", "nome_do_x"),
    "nome_y": ("painel", "nome_do_y"),
    "legenda": ("painel", "legenda_do_painel"),
    "entrada": ("painel", "traco_do_painel"),
    "anotacao": ("elemento", "anotacoes_do_painel"),
    "inset": ("elemento", "inset_ligado"),
    "divisao_linha": ("figura", "altura_da_figura"),
    "divisao_coluna": ("figura", "largura_da_figura"),
    "fundo": ("figura", "altura_da_figura"),
}
"""A aba das propriedades e o campo que o clique num elemento mostra."""
_UNIDADE = re.compile(r"\s*\([^()]*\)\s*$")


@dataclass(frozen=True)
class Mudanca:
    texto: str
    figura: Figura | None = None  # a figura nova
    painel: Painel | None = None  # ou as anotações novas deste painel
    anotacoes: tuple[Anotacao, ...] = ()


def _painel(figura: Figura, e: Elemento) -> Painel | None:
    return next((p for p in figura.paineis if p.id == e.painel), None)


def _no_painel(figura: Figura, novo: Painel, texto: str) -> Mudanca:
    return Mudanca(texto, figura=fig.trocar_painel(figura, novo))


def _texto_livre(figura: Figura, e: Elemento):
    return next((t for t in figura.textos if t.id == e.chave), None)


def _com_o_texto(figura: Figura, novo, texto: str) -> Mudanca:
    return Mudanca(texto, figura=replace(figura, textos=tuple(novo if t.id == novo.id else t for t in figura.textos)))


def mover_anotacao(a: Anotacao, mapa: MapaDoEixo, dx: float, dy: float) -> Anotacao:
    """A anotação andada ``(dx, dy)`` pixels da página (o y para baixo), cada ponto nas unidades do eixo."""
    x0, y0 = mapa.mover(a.x0, a.y0, dx, dy)
    campos: dict = {"x0": x0, "y0": y0}
    if a.x1 is not None:
        campos["x1"] = mapa.mover(a.x1, a.y0, dx, dy)[0]
    if a.y1 is not None:
        campos["y1"] = mapa.mover(a.x0, a.y1, dx, dy)[1]
    if a.pontos:
        campos["pontos"] = tuple(mapa.mover(float(x), float(y), dx, dy) for x, y in a.pontos)
    return replace(a, **campos)


def arrastar(
    figura: Figura,
    e: Elemento,
    dx: float,
    dy: float,
    modo: str,
    *,
    dpi: float,
    pagina_px: tuple[float, float],
    anotacoes_de: Callable[[Painel], tuple],
) -> Mudanca | None:
    """O que soltar o elemento ``e`` arrastado ``(dx, dy)`` pixels da página (no ``dpi`` dela; o y para baixo)
    grava; ``None``: nada muda (a anotação travada, um eixo sem limites que andem). ``pagina_px``: a largura e a
    altura da página, em pixels."""
    if e.tipo == "divisao_linha":
        pesos = pesos_arrastados(figura.pesos_das_linhas, figura.linhas, int(e.chave), dy, pagina_px[1])
        return Mudanca("Mudar a altura das linhas", figura=replace(figura, pesos_das_linhas=pesos))
    if e.tipo == "divisao_coluna":
        pesos = pesos_arrastados(figura.pesos_das_colunas, figura.colunas, int(e.chave), dx, pagina_px[0])
        return Mudanca("Mudar a largura das colunas", figura=replace(figura, pesos_das_colunas=pesos))
    if e.tipo == "texto_livre":  # anda na fração da página (a ponta da seta fica onde estava)
        t = _texto_livre(figura, e)
        if t is None:
            return None
        return _com_o_texto(figura, t.com(x=t.x + dx / pagina_px[0], y=t.y - dy / pagina_px[1]), "Mover o texto livre")
    if e.tipo == "fundo":
        atual = figura.altura_mm if figura.altura_mm is not None else figura.pagina.altura_mm
        altura = min(max(atual + dy / dpi * 25.4, ALTURA_MINIMA_MM), figura.pagina.altura_maxima_mm)
        return Mudanca("Mudar a altura da figura", figura=replace(figura, altura_mm=round(altura, 1)))
    painel = _painel(figura, e)
    if painel is None or e.eixo is None:
        return None
    mapa = e.eixo
    if e.tipo == "legenda":
        cx, cy = (e.caixa[0] + e.caixa[2]) / 2 + dx, (e.caixa[1] + e.caixa[3]) / 2 + dy
        fx, fy = mapa.fracao(cx, cy)
        return _no_painel(
            figura, replace(painel, legenda="livre", legenda_xy=(round(fx, 4), round(fy, 4))), "Mover a legenda"
        )
    if e.tipo in DESLOCAVEIS:
        pt = 72.0 / dpi
        atuais = {nome: (x, y) for nome, x, y in painel.deslocamentos}
        x, y = atuais.get(e.tipo, (0.0, 0.0))
        atuais[e.tipo] = (x + dx * pt, y - dy * pt)
        deslocamentos = tuple((nome, *v) for nome, v in atuais.items() if abs(v[0]) > 1e-3 or abs(v[1]) > 1e-3)
        return _no_painel(figura, replace(painel, deslocamentos=deslocamentos), "Mover o texto")
    if e.tipo == "anotacao":
        anotacoes = tuple(anotacoes_de(painel))
        a = next((b for b in anotacoes if b.id == e.chave), None)
        if a is None or a.travada:
            return None
        movida = mover_anotacao(a, mapa, dx, dy)
        return Mudanca(
            "Mover a anotação", painel=painel, anotacoes=tuple(movida if b.id == a.id else b for b in anotacoes)
        )
    if e.tipo == "inset" and painel.inset is not None:
        largura, altura = mapa.caixa[2] - mapa.caixa[0], mapa.caixa[3] - mapa.caixa[1]
        x0, y0, w, h = painel.inset.posicao
        if modo == "tamanho":
            w2 = min(max(w + dx / largura, 0.05), 1.0)
            h2 = min(max(h + dy / altura, 0.05), 1.0)
            x0, y0, w, h = x0, y0 + h - h2, w2, h2
            texto = "Mudar o tamanho do inset"
        else:
            x0, y0 = x0 + dx / largura, y0 - dy / altura
            texto = "Mover o inset"
        livre = (round(min(max(x0, -0.5), 1.0), 4), round(min(max(y0, -0.5), 1.0), 4), round(w, 4), round(h, 4))
        return _no_painel(figura, replace(painel, inset=replace(painel.inset, livre=livre)), texto)
    if e.tipo == "eixo" and (mapa.arrasta_x or mapa.arrasta_y):
        lx, ly = mapa.arrastado(dx, dy)
        return _no_painel(figura, _com_limites(painel, mapa, lx, ly), "Andar com os dados")
    return None


def _com_limites(painel: Painel, mapa: MapaDoEixo, lx, ly) -> Painel:
    return replace(
        painel,
        limites_x=lx if mapa.arrasta_x else painel.limites_x,
        limites_y=ly if mapa.arrasta_y else painel.limites_y,
    )


def ampliar(figura: Figura, e: Elemento, px: float, py: float, fator: float) -> Mudanca | None:
    """Os limites do eixo ``e`` ampliados ``fator`` vezes em volta do ponto ``(px, py)`` (pixels da página)."""
    painel = _painel(figura, e)
    if painel is None or e.eixo is None or not (e.eixo.arrasta_x or e.eixo.arrasta_y):
        return None
    lx, ly = e.eixo.ampliado(px, py, fator)
    return _no_painel(figura, _com_limites(painel, e.eixo, lx, ly), "Ampliar os dados")


def lupa(figura: Figura, e: Elemento, px0: float, py0: float, px1: float, py1: float) -> Mudanca | None:
    """A lupa (docs/gui-plano-v1.1.md, C.2): o retângulo arrastado nos dados do eixo ``e`` (os cantos em pixels da
    página) vira o inset do painel, com as linhas de ligação; um inset que já havia dá lugar a ele (o canto e o
    tamanho ficam)."""
    painel = _painel(figura, e)
    if painel is None or e.eixo is None:
        return None
    (xa, ya), (xb, yb) = e.eixo.dados(px0, py0), e.eixo.dados(px1, py1)
    lx, ly = (min(xa, xb), max(xa, xb)), (min(ya, yb), max(ya, yb))
    if not lx[1] > lx[0]:
        return None
    antes = painel.inset
    inset = fig.Inset(
        lx,
        ly if ly[1] > ly[0] else None,
        canto=antes.canto if antes is not None else "sup_dir",
        tamanho=antes.tamanho if antes is not None else 0.4,
        faixa=int(e.chave) if e.chave.isdigit() else 0,
    )
    return _no_painel(figura, replace(painel, inset=inset), "Pôr a lupa")


# ------------------------------------------------------------------ o teclado da página (C.2, item 6)

CAMPOS_DO_ESTILO_DO_PAINEL = (
    "legenda",
    "legenda_colunas",
    "legenda_moldura",
    "legenda_fundo",
    "escala_x",
    "escala_y",
    "numeros_y",
    "eixo_de_cima",
    "estilos_dos_textos",
    "prefixo_x",
    "prefixo_y",
    "tracos",
)
"""O que o Ctrl+Shift+C copia de um painel e o Ctrl+Shift+V cola em outro: a legenda, as escalas, os números, os
tamanhos dos textos e o estilo dos traços (os de mesmo id; os outros ficam)."""
_LUGAR_DO_PAINEL = frozenset({"id", "linha", "coluna", "linhas", "colunas", "caixa"})


def duplicar_painel(figura: Figura, id_do_painel: str, id_novo: str) -> Mudanca | None:
    """O Ctrl+D: uma cópia do painel (a vista, os limites, o estilo, as anotações da figura) na primeira célula livre,
    ou numa linha nova embaixo."""
    painel = next((p for p in figura.paineis if p.id == id_do_painel), None)
    if painel is None:
        return None
    base = fig.acrescentar_painel(figura, id_novo, painel.vista)
    lugar = next(p for p in base.paineis if p.id == id_novo)
    campos = {c.name: getattr(painel, c.name) for c in fields(Painel) if c.name not in _LUGAR_DO_PAINEL}
    return Mudanca("Duplicar o painel", figura=fig.trocar_painel(base, replace(lugar, **campos)))


def tirar_o_painel(figura: Figura, id_do_painel: str) -> Mudanca | None:
    """O Delete com o painel escolhido (sem um elemento): o painel sai, e a célula fica livre."""
    if not any(p.id == id_do_painel for p in figura.paineis):
        return None
    return Mudanca("Tirar o painel", figura=fig.tirar_painel(figura, id_do_painel))


def estilo_do_painel(painel: Painel) -> dict:
    return {nome: getattr(painel, nome) for nome in CAMPOS_DO_ESTILO_DO_PAINEL}


def colar_estilo(figura: Figura, id_do_painel: str, estilo: dict) -> Mudanca | None:
    """O estilo copiado de outro painel neste (:data:`CAMPOS_DO_ESTILO_DO_PAINEL`)."""
    painel = next((p for p in figura.paineis if p.id == id_do_painel), None)
    if painel is None or not estilo:
        return None
    campos = {k: v for k, v in estilo.items() if k in CAMPOS_DO_ESTILO_DO_PAINEL and k != "tracos"}
    tracos = dict(painel.tracos)
    tracos.update(dict(estilo.get("tracos", ())))
    novo = replace(painel, **campos, tracos=tuple(tracos.items()))
    return None if novo == painel else _no_painel(figura, novo, "Colar o estilo do painel")


def texto_para_editar(figura: Figura, e: Elemento, anotacoes_de: Callable[[Painel], tuple]) -> str:
    if e.tipo == "texto_livre":
        t = _texto_livre(figura, e)
        return t.texto if t is not None else e.texto
    painel = _painel(figura, e)
    if painel is None:
        return e.texto
    if e.tipo == "titulo":
        return painel.titulo
    if e.tipo == "rotulo":
        return painel.rotulo if painel.rotulo is not None else e.texto
    if e.tipo in ("nome_x", "nome_y"):
        proprio = getattr(painel, e.tipo)
        return proprio if proprio is not None else _UNIDADE.sub("", e.texto)
    if e.tipo == "anotacao":
        a = next((b for b in anotacoes_de(painel) if b.id == e.chave), None)
        return a.texto if a is not None else ""
    if e.tipo == "entrada":
        nome = painel.estilo_do_traco(e.chave).nome
        return nome if nome is not None else e.texto
    return e.texto


def editar_texto(figura: Figura, e: Elemento, texto: str, anotacoes_de: Callable[[Painel], tuple]) -> Mudanca | None:
    """O texto do elemento trocado por ``texto`` (``None``: não mudou)."""
    if texto == texto_para_editar(figura, e, anotacoes_de):
        return None
    if e.tipo == "texto_livre":
        t = _texto_livre(figura, e)
        return _com_o_texto(figura, t.com(texto=texto), "Mudar o texto livre") if t is not None else None
    painel = _painel(figura, e)
    if painel is None:
        return None
    if e.tipo == "titulo":
        return _no_painel(figura, replace(painel, titulo=texto), "Mudar o título do painel")
    if e.tipo == "rotulo":
        return _no_painel(figura, replace(painel, rotulo=texto), "Mudar o rótulo do painel")
    if e.tipo in ("nome_x", "nome_y"):
        return _no_painel(figura, replace(painel, **{e.tipo: texto}), "Mudar o nome do eixo")
    if e.tipo == "anotacao":
        anotacoes = tuple(anotacoes_de(painel))
        if not any(b.id == e.chave for b in anotacoes):
            return None
        return Mudanca(
            "Mudar o texto da anotação",
            painel=painel,
            anotacoes=tuple(replace(b, texto=texto) if b.id == e.chave else b for b in anotacoes),
        )
    if e.tipo == "entrada":
        estilo = replace(painel.estilo_do_traco(e.chave), nome=texto)
        return _no_painel(figura, painel.com_estilo_do_traco(e.chave, estilo), "Mudar o nome do traço")
    return None


ESCONDIVEIS = ("legenda", "rotulo", "titulo", "nome_x", "nome_y", "anotacao", "inset", "texto_livre")


def pode_esconder(figura: Figura, e: Elemento) -> bool:
    if e.tipo == "texto_livre":
        return _texto_livre(figura, e) is not None
    painel = _painel(figura, e)
    return painel is not None and e.tipo in ESCONDIVEIS and (e.tipo != "inset" or painel.inset is not None)


def esconder(figura: Figura, e: Elemento, anotacoes_de: Callable[[Painel], tuple]) -> Mudanca | None:
    """O elemento some da figura (o menu do clique direito): a legenda "sem legenda", o rótulo, o título e o nome do
    eixo vazios, a anotação oculta, o inset desligado; o texto livre sai da figura."""
    if not pode_esconder(figura, e):
        return None
    if e.tipo == "texto_livre":
        return Mudanca(
            "Tirar o texto livre", figura=replace(figura, textos=tuple(t for t in figura.textos if t.id != e.chave))
        )
    painel = _painel(figura, e)
    if painel is None:
        return None
    if e.tipo == "titulo":
        return _no_painel(figura, replace(painel, titulo=""), "Tirar o título do painel")
    if e.tipo == "legenda":
        return _no_painel(figura, replace(painel, legenda="nenhuma", legenda_xy=None), "Esconder a legenda")
    if e.tipo == "rotulo":
        return _no_painel(figura, replace(painel, rotulo=""), "Esconder o rótulo do painel")
    if e.tipo in ("nome_x", "nome_y"):
        return _no_painel(figura, replace(painel, **{e.tipo: ""}), "Esconder o nome do eixo")
    if e.tipo == "inset":
        return _no_painel(figura, replace(painel, inset=None), "Tirar o inset")
    anotacoes = tuple(anotacoes_de(painel))
    if not any(b.id == e.chave for b in anotacoes):
        return None
    return Mudanca(
        "Esconder a anotação",
        painel=painel,
        anotacoes=tuple(replace(b, oculta=True) if b.id == e.chave else b for b in anotacoes),
    )


def _sem_deslocamento(painel: Painel, nome: str) -> tuple:
    return tuple(d for d in painel.deslocamentos if d[0] != nome)


def pode_voltar(figura: Figura, e: Elemento) -> bool:
    """Se o elemento tem o que voltar ao automático (algo que o painel mudou)."""
    painel = _painel(figura, e)
    if painel is None:
        return False
    if e.tipo == "legenda":
        return painel.legenda != "melhor" or painel.legenda_xy is not None
    if e.tipo in DESLOCAVEIS:
        campo = getattr(painel, e.tipo)
        return campo is not None or any(d[0] == e.tipo for d in painel.deslocamentos)
    if e.tipo == "eixo":
        return any(v is not None for v in (painel.limites_x, painel.limites_y, painel.prefixo_x, painel.prefixo_y))
    if e.tipo == "entrada":
        return not painel.estilo_do_traco(e.chave).vazio
    return False


def como_na_vista(figura: Figura, e: Elemento) -> Mudanca | None:
    """O elemento de volta ao automático: a legenda onde atrapalha menos, o texto com o nome e o lugar de sempre, os
    limites e os prefixos da vista, o traço com o estilo da vista."""
    painel = _painel(figura, e)
    if painel is None or not pode_voltar(figura, e):
        return None
    if e.tipo == "legenda":
        return _no_painel(figura, replace(painel, legenda="melhor", legenda_xy=None), "A legenda como na vista")
    if e.tipo in DESLOCAVEIS:
        novo = replace(painel, **{e.tipo: None}, deslocamentos=_sem_deslocamento(painel, e.tipo))
        return _no_painel(figura, novo, "O texto automático")
    if e.tipo == "eixo":
        novo = replace(painel, limites_x=None, limites_y=None, prefixo_x=None, prefixo_y=None)
        return _no_painel(figura, novo, "Os limites da vista")
    if e.tipo == "entrada":
        return _no_painel(figura, painel.com_estilo_do_traco(e.chave, fig.EstiloDoTraco()), "O traço como na vista")
    return None


# ------------------------------------------------------------------ arrastar as vistas e os painéis (5.2)


def celula_em(figura: Figura, fx: float, fy: float) -> tuple[int, int]:
    """A célula da grade na fração ``(fx, fy)`` da página (de cima para baixo), pelos pesos das linhas e das
    colunas: o alvo de uma vista ou de um painel solto ali."""

    def indice(fracao: float, pesos: tuple[float, ...], n: int) -> int:
        pesos = pesos or (1.0,) * n
        total, acumulado = sum(pesos), 0.0
        for k, peso in enumerate(pesos):
            acumulado += peso / total
            if fracao < acumulado:
                return k
        return n - 1

    fx, fy = min(max(fx, 0.0), 0.999999), min(max(fy, 0.0), 0.999999)
    return indice(fy, figura.pesos_das_linhas, figura.linhas), indice(fx, figura.pesos_das_colunas, figura.colunas)


def _livre(figura: Figura, celulas: set, menos: str = "") -> bool:
    ocupadas = set().union(*(p.celulas for p in figura.paineis if p.id != menos)) if figura.paineis else set()
    return not (celulas & ocupadas)


def soltar_vista(figura: Figura, vista: str, celula: tuple[int, int], id_novo: str) -> Mudanca | None:
    """A vista solta na célula: num painel, ela troca a vista dele (os limites e o estilo dos traços, que eram da
    outra, voltam ao automático); numa célula vazia, vira um painel ligado novo (``id_novo``)."""
    alvo = next((p for p in figura.paineis if celula in p.celulas), None)
    if alvo is not None:
        if alvo.vista == vista and alvo.congelado is None:
            return None
        novo = replace(
            alvo, vista=vista, congelado=None, limites_x=None, limites_y=None, tracos=(), inset=None, imagem=""
        )
        return _no_painel(figura, novo, "Trocar a vista do painel")
    painel = Painel(id_novo, celula[0], celula[1], vista=vista)
    return Mudanca("Pôr a vista na figura", figura=replace(figura, paineis=figura.paineis + (painel,)))


def levar_painel(figura: Figura, id_do_painel: str, celula: tuple[int, int]) -> Mudanca | None:
    """O painel arrastado até a célula: sobre outro painel, os dois trocam de lugar (e de tamanho); numa célula
    vazia, ele vai para lá (do mesmo tamanho, se couber)."""
    painel = next((p for p in figura.paineis if p.id == id_do_painel), None)
    if painel is None or celula in painel.celulas:
        return None
    outro = next((p for p in figura.paineis if celula in p.celulas), None)
    if outro is not None:
        lugar = {"linha": painel.linha, "coluna": painel.coluna, "linhas": painel.linhas, "colunas": painel.colunas}
        novo_outro = replace(outro, **lugar)
        novo = replace(painel, linha=outro.linha, coluna=outro.coluna, linhas=outro.linhas, colunas=outro.colunas)
        paineis = tuple(novo if p.id == painel.id else novo_outro if p.id == outro.id else p for p in figura.paineis)
        return Mudanca("Trocar os painéis de lugar", figura=replace(figura, paineis=paineis))
    linhas = min(painel.linhas, figura.linhas - celula[0])
    colunas = min(painel.colunas, figura.colunas - celula[1])
    celulas = {(i, j) for i in range(celula[0], celula[0] + linhas) for j in range(celula[1], celula[1] + colunas)}
    if not _livre(figura, celulas, menos=painel.id):
        linhas = colunas = 1
        if not _livre(figura, {celula}, menos=painel.id):
            return None
    novo = replace(painel, linha=celula[0], coluna=celula[1], linhas=linhas, colunas=colunas)
    return _no_painel(figura, novo, "Mover o painel")


def esticar_painel(figura: Figura, id_do_painel: str, celula: tuple[int, int]) -> Mudanca | None:
    """O canto de baixo à direita do painel levado até a célula: ele passa a ocupar da célula dele até ela (as
    células no caminho precisam estar livres)."""
    painel = next((p for p in figura.paineis if p.id == id_do_painel), None)
    if painel is None:
        return None
    linhas = max(celula[0] - painel.linha + 1, 1)
    colunas = max(celula[1] - painel.coluna + 1, 1)
    if (linhas, colunas) == (painel.linhas, painel.colunas):
        return None
    celulas = {
        (i, j)
        for i in range(painel.linha, painel.linha + linhas)
        for j in range(painel.coluna, painel.coluna + colunas)
    }
    if not _livre(figura, celulas, menos=painel.id):
        raise fig.FiguraInvalida("o painel esticado cobriria outro painel: tire-o ou mova-o antes")
    return _no_painel(figura, replace(painel, linhas=linhas, colunas=colunas), "Mudar o tamanho do painel")


def celulas_vazias(figura: Figura) -> list[tuple[float, float, float, float]]:
    """As células da grade sem painel, cada uma em fração da página ``(x0, y0, x1, y1)``, de cima para baixo, pelos
    pesos: a página as mostra tracejadas (só na tela), à espera de uma vista."""

    def bordas(pesos: tuple[float, ...], n: int) -> list[float]:
        pesos = pesos or (1.0,) * n
        total, saida = sum(pesos), [0.0]
        for peso in pesos:
            saida.append(saida[-1] + peso / total)
        return saida

    ocupadas = set().union(*(p.celulas for p in figura.paineis)) if figura.paineis else set()
    ys, xs = bordas(figura.pesos_das_linhas, figura.linhas), bordas(figura.pesos_das_colunas, figura.colunas)
    return [
        (xs[j], ys[i], xs[j + 1], ys[i + 1])
        for i in range(figura.linhas)
        for j in range(figura.colunas)
        if (i, j) not in ocupadas
    ]


# ------------------------------------------------------------------ a composição livre (a prancheta)

TAMANHO_DO_PAINEL_NOVO = (0.4, 0.35)
"""O painel posto na prancheta por uma vista solta: a fração da página que a área dos dados ocupa."""


def para_a_prancheta(figura: Figura, caixas: dict[str, tuple[float, float, float, float]]) -> Mudanca:
    """A figura na composição livre, cada painel onde está agora (``caixas``: a área dos dados de cada painel na
    página desenhada, em fração, o y de cima para baixo; o que faltar vem da célula)."""
    paineis = tuple(
        replace(p, caixa=tuple(round(v, 4) for v in caixas[p.id]) if p.id in caixas else fig.caixa_da_celula(figura, p))
        for p in figura.paineis
    )
    return Mudanca("Compor livre", figura=replace(figura, livre=True, paineis=paineis))


def para_a_grade(figura: Figura) -> Mudanca:
    """De volta à grade (as caixas ficam guardadas para a próxima vez)."""
    return Mudanca("Compor na grade", figura=replace(figura, livre=False))


def painel_na_prancheta(figura: Figura, fx: float, fy: float) -> Painel | None:
    """O painel da prancheta cuja caixa contém o ponto ``(fx, fy)`` (fração da página, de cima para baixo); o de
    cima (o último) primeiro."""
    for p in reversed(figura.paineis):
        x, y, largura, altura = fig.caixa_do_painel(figura, p)
        if x <= fx <= x + largura and y <= fy <= y + altura:
            return p
    return None


def mover_na_prancheta(figura: Figura, id_do_painel: str, dx: float, dy: float, modo: str) -> Mudanca | None:
    """O painel da prancheta arrastado ``(dx, dy)`` (fração da página, o y para baixo): ``"levar"`` o move;
    ``"esticar"`` muda a largura e a altura pelo canto de baixo à direita."""
    painel = next((p for p in figura.paineis if p.id == id_do_painel), None)
    if painel is None or (abs(dx) < 1e-6 and abs(dy) < 1e-6):
        return None
    x, y, largura, altura = fig.caixa_do_painel(figura, painel)
    if modo == "esticar":
        largura = min(max(largura + dx, fig.CAIXA_MINIMA), 1.5)
        altura = min(max(altura + dy, fig.CAIXA_MINIMA), 1.5)
        texto = "Mudar o tamanho do painel"
    else:
        x, y = min(max(x + dx, -0.5), 1.0), min(max(y + dy, -0.5), 1.0)
        texto = "Mover o painel"
    caixa = tuple(round(v, 4) for v in (x, y, largura, altura))
    return _no_painel(figura, replace(painel, caixa=caixa), texto)


def soltar_vista_na_prancheta(figura: Figura, vista: str, fx: float, fy: float, id_novo: str) -> Mudanca | None:
    """A vista solta na prancheta: num painel, ela troca a vista dele; fora deles, um painel novo com a área dos
    dados centrada no ponto (:data:`TAMANHO_DO_PAINEL_NOVO`)."""
    alvo = painel_na_prancheta(figura, fx, fy)
    if alvo is not None:
        if alvo.vista == vista and alvo.congelado is None:
            return None
        novo = replace(
            alvo, vista=vista, congelado=None, limites_x=None, limites_y=None, tracos=(), inset=None, imagem=""
        )
        return _no_painel(figura, novo, "Trocar a vista do painel")
    com_o_novo = fig.acrescentar_painel(figura, id_novo, vista)  # uma célula, para a volta à grade
    largura, altura = TAMANHO_DO_PAINEL_NOVO
    x = min(max(fx - largura / 2, 0.0), 1.0 - largura)
    y = min(max(fy - altura / 2, 0.0), 1.0 - altura)
    paineis = tuple(
        replace(p, caixa=(round(x, 4), round(y, 4), largura, altura)) if p.id == id_novo else p
        for p in com_o_novo.paineis
    )
    return Mudanca("Pôr a vista na figura", figura=replace(com_o_novo, paineis=paineis, altura_mm=figura.altura_mm))
