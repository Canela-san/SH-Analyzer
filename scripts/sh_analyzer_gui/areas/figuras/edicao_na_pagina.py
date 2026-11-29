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
  desenho põe atrás do nome do eixo).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from ...dados import figura as fig
from ...dados.anotacoes import Anotacao
from ...dados.figura import ALTURA_MINIMA_MM, DESLOCAVEIS, Figura, Painel
from ...dados.mapa_da_pagina import Elemento, MapaDoEixo, pesos_arrastados

ONDE = {"eixo": ("painel", "minimo_do_x"), "rotulo": ("painel", "rotulo_do_painel"),
        "nome_x": ("painel", "nome_do_x"), "nome_y": ("painel", "nome_do_y"),
        "legenda": ("painel", "legenda_do_painel"), "entrada": ("painel", "traco_do_painel"),
        "anotacao": ("elemento", "anotacoes_do_painel"), "inset": ("elemento", "inset_ligado"),
        "divisao_linha": ("figura", "altura_da_figura"), "divisao_coluna": ("figura", "largura_da_figura"),
        "fundo": ("figura", "altura_da_figura")}
"""A aba das propriedades e o campo que o clique num elemento mostra."""
_UNIDADE = re.compile(r"\s*\([^()]*\)\s*$")


@dataclass(frozen=True)
class Mudanca:
    texto: str
    figura: Figura | None = None          # a figura nova
    painel: Painel | None = None          # ou as anotações novas deste painel
    anotacoes: tuple[Anotacao, ...] = ()


def _painel(figura: Figura, e: Elemento) -> Painel | None:
    return next((p for p in figura.paineis if p.id == e.painel), None)


def _no_painel(figura: Figura, novo: Painel, texto: str) -> Mudanca:
    return Mudanca(texto, figura=fig.trocar_painel(figura, novo))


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


def arrastar(figura: Figura, e: Elemento, dx: float, dy: float, modo: str, *, dpi: float,
             pagina_px: tuple[float, float], anotacoes_de: Callable[[Painel], tuple]) -> Mudanca | None:
    """O que soltar o elemento ``e`` arrastado ``(dx, dy)`` pixels da página (no ``dpi`` dela; o y para baixo)
    grava; ``None``: nada muda (a anotação travada, um eixo sem limites que andem). ``pagina_px``: a largura e a
    altura da página, em pixels."""
    if e.tipo == "divisao_linha":
        pesos = pesos_arrastados(figura.pesos_das_linhas, figura.linhas, int(e.chave), dy, pagina_px[1])
        return Mudanca("Mudar a altura das linhas", figura=replace(figura, pesos_das_linhas=pesos))
    if e.tipo == "divisao_coluna":
        pesos = pesos_arrastados(figura.pesos_das_colunas, figura.colunas, int(e.chave), dx, pagina_px[0])
        return Mudanca("Mudar a largura das colunas", figura=replace(figura, pesos_das_colunas=pesos))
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
        return _no_painel(figura, replace(painel, legenda="livre", legenda_xy=(round(fx, 4), round(fy, 4))),
                          "Mover a legenda")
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
        return Mudanca("Mover a anotação", painel=painel,
                       anotacoes=tuple(movida if b.id == a.id else b for b in anotacoes))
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
    return replace(painel, limites_x=lx if mapa.arrasta_x else painel.limites_x,
                   limites_y=ly if mapa.arrasta_y else painel.limites_y)


def ampliar(figura: Figura, e: Elemento, px: float, py: float, fator: float) -> Mudanca | None:
    """Os limites do eixo ``e`` ampliados ``fator`` vezes em volta do ponto ``(px, py)`` (pixels da página)."""
    painel = _painel(figura, e)
    if painel is None or e.eixo is None or not (e.eixo.arrasta_x or e.eixo.arrasta_y):
        return None
    lx, ly = e.eixo.ampliado(px, py, fator)
    return _no_painel(figura, _com_limites(painel, e.eixo, lx, ly), "Ampliar os dados")


def texto_para_editar(figura: Figura, e: Elemento, anotacoes_de: Callable[[Painel], tuple]) -> str:
    painel = _painel(figura, e)
    if painel is None:
        return e.texto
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


def editar_texto(figura: Figura, e: Elemento, texto: str,
                 anotacoes_de: Callable[[Painel], tuple]) -> Mudanca | None:
    """O texto do elemento trocado por ``texto`` (``None``: não mudou)."""
    painel = _painel(figura, e)
    if painel is None or texto == texto_para_editar(figura, e, anotacoes_de):
        return None
    if e.tipo == "rotulo":
        return _no_painel(figura, replace(painel, rotulo=texto), "Mudar o rótulo do painel")
    if e.tipo in ("nome_x", "nome_y"):
        return _no_painel(figura, replace(painel, **{e.tipo: texto}), "Mudar o nome do eixo")
    if e.tipo == "anotacao":
        anotacoes = tuple(anotacoes_de(painel))
        if not any(b.id == e.chave for b in anotacoes):
            return None
        return Mudanca("Mudar o texto da anotação", painel=painel,
                       anotacoes=tuple(replace(b, texto=texto) if b.id == e.chave else b for b in anotacoes))
    if e.tipo == "entrada":
        estilo = replace(painel.estilo_do_traco(e.chave), nome=texto)
        return _no_painel(figura, painel.com_estilo_do_traco(e.chave, estilo), "Mudar o nome do traço")
    return None
