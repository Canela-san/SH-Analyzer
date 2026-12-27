"""De que formas simples cada objeto livre da página é feito (docs/plan-v1.5.md, FIG-03). Parte do desenho das figuras (a
página é ``dados/desenho_da_figura.py``).

:func:`resolver` devolve os caminhos, os textos e as imagens de um objeto, em milímetros da página, já girados. As mesmas
formas vão para o Matplotlib (``recursos/formas_da_figura.py``: a prévia, o PDF, o SVG, o PNG), para o LaTeX
(``pgfplots.py``) e para o pacote reproduzível (``pacote.py``).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import codigo_qr
from ..figura import Estilo
from ..objetos_da_pagina import Objeto, Trecho
from .base import FAMILIAS_DO_MATPLOTLIB
from .contornos import (
    FECHAR,
    MOVER,
    RETA,
    Traco,
    chave,
    com_o_bico,
    elipse,
    em_pontos,
    girar_pontos,
    linhas,
    retangulo,
    saida_do_contorno,
)
from .texto_da_pagina import MM_POR_PT, Bloco, arrumar_o_texto, no_latex
from .tracos_das_formas import encurtar, forma, linha_com_pontas

SOMBRA = {"passos": 6, "opacidade": 0.05}
PARTE = {"esquerda": 0.0, "centro": 0.5, "direita": 1.0, "cima": 0.0, "meio": 0.5, "baixo": 1.0}
"""Que parte do que sobra na caixa fica antes do texto."""
FOLGA_DA_SETA_PT = 3.0
"""Entre o texto sem forma e a seta que sai dele."""


@dataclass(frozen=True)
class EntradaDaLegenda:
    """Um traço na legenda solta."""

    nome: str
    cor: str
    espessura: float
    tracejado: tuple[float, ...] | None = None  # em espessuras da linha; None: contínuo; (): sem linha
    marcador: str = ""


@dataclass(frozen=True)
class Contexto:
    """O que o objeto precisa saber da figura."""

    estilo: Estilo
    latex: bool = False
    entradas: Callable[[Objeto], list[EntradaDaLegenda]] = lambda _o: []
    sem_imagem: str = "Imagem não encontrada: {}"
    seguro: Callable[[str], str] = str


@dataclass(frozen=True)
class Resolvido:
    """As formas do objeto e a caixa dele, em mm, sem o giro (``giro``, em volta do meio dela)."""

    formas: list[dict]
    caixa: tuple[float, float, float, float]
    giro: float = 0.0
    dentro: tuple[float, float, float, float] | None = None  # a caixa do texto, para o editor no lugar

    @property
    def centro(self) -> tuple[float, float]:
        x, y, largura, altura = self.caixa
        return x + largura / 2, y + altura / 2

    @property
    def cantos(self) -> list[tuple[float, float]]:
        """Os quatro cantos da caixa na página, já girados, a partir do de cima e da esquerda, em sentido horário."""
        x, y, largura, altura = self.caixa
        retos = [(x, y), (x + largura, y), (x + largura, y + altura), (x, y + altura)]
        return girar_pontos(retos, self.centro, self.giro)

    @property
    def limites(self) -> tuple[float, float, float, float]:
        """``(x0, y0, x1, y1)`` do que a caixa girada ocupa."""
        xs, ys = zip(*self.cantos, strict=True)
        return min(xs), min(ys), max(xs), max(ys)


# ------------------------------------------------------------------ os objetos


def _fechada(t: Traco, o: Objeto, centro: tuple[float, float], fundo_de_fabrica: str = "") -> list[dict]:
    """Uma forma com dentro: a sombra, o fundo e o traço."""
    t = Traco(girar_pontos(t.pontos, centro, o.giro), t.codigos)
    saida = []
    if o.sombra:
        passo = max(min(o.largura, o.altura) * 0.012, 0.15)
        caido = Traco([(x, y + 2 * passo) for x, y in t.pontos], t.codigos)
        for k in range(1, SOMBRA["passos"] + 1):
            saida.append(
                forma(
                    caido,
                    cor="#000000",
                    espessura=2 * k * passo / MM_POR_PT,
                    fundo="#000000",
                    opacidade=SOMBRA["opacidade"] * o.opacidade,
                    canto="round",
                )
            )
            saida[-1]["sombra"] = True
    saida.append(
        forma(
            t,
            cor=o.cor,
            espessura=o.espessura_pt,
            tracejado=o.tracejado,
            fundo=o.fundo or fundo_de_fabrica,
            fundo2=o.fundo2,
            angulo=o.angulo_do_fundo + o.giro,
            opacidade=o.opacidade,
        )
    )
    return saida


def caixa_do_conteudo(o: Objeto, largura: float, altura: float) -> tuple[float, float, float, float]:
    """A caixa de um objeto do tamanho do que leva dentro (``largura`` × ``altura`` mm): cada lado que ele não diz é o do
    conteúdo, e o ``x`` e o ``y`` são o ponto a que ele se alinha."""
    x, y, lado, alto = o.x, o.y, o.largura, o.altura
    if lado == 0.0:
        lado = largura
        x -= lado * PARTE[o.alinhamento]
    if alto == 0.0:
        alto = altura
        y -= alto * PARTE[o.vertical]
    return x, y, lado, alto


def _escrever(bloco: Bloco, o: Objeto, dentro, centro, latex: bool) -> list[dict]:
    """As linhas do texto na caixa ``dentro`` (mm), alinhadas e giradas em volta do ``centro``."""
    x, y, largura, altura = dentro
    folga = altura - bloco.altura * MM_POR_PT
    topo = y + folga * PARTE[o.vertical]
    saida = []
    for k, linha in enumerate(bloco.linhas):
        sobra = largura - linha.largura * MM_POR_PT
        comeco = x + sobra * PARTE[o.alinhamento]
        for p in linha.pedacos:
            if not p.texto.strip():
                continue
            onde = (comeco + p.x * MM_POR_PT, topo + (linha.base - p.letra.sobe) * MM_POR_PT)
            px, py = girar_pontos([onde], centro, o.giro)[0]
            letra, matematica = FAMILIAS_DO_MATPLOTLIB[p.letra.familia]
            escrito = {
                "tipo": "texto",
                "x": px,
                "y": py,
                "texto": no_latex(p.texto, p.letra.negrito, p.letra.italico) if latex else p.texto,
                "familia": letra,
                "matematica": matematica,
                "tamanho": p.letra.tamanho,
                "cor": p.letra.cor,
                "linha": k,
                "largura": p.largura * MM_POR_PT,
                "ancora": PARTE[o.alinhamento],
            }
            opcionais = {
                "sobe": p.letra.sobe,
                "negrito": p.letra.negrito,
                "italico": p.letra.italico,
                "giro": o.giro,
            }
            escrito.update({k: v for k, v in opcionais.items() if v})
            if o.opacidade < 1.0:
                escrito["opacidade"] = o.opacidade
            saida.append(escrito)
        topo += linha.altura * MM_POR_PT
    return saida


def _bloco(o: Objeto, ctx: Contexto) -> tuple[Bloco, tuple[float, float, float, float]]:
    """O texto arrumado e a caixa do objeto em volta dele (com a margem)."""
    margem = o.margem_mm
    limite = max(o.largura - 2 * margem, 0.5) / MM_POR_PT if o.largura else None
    bloco = arrumar_o_texto(o, ctx.estilo.familia, ctx.estilo.texto_pt, limite, latex=ctx.latex, seguro=ctx.seguro)
    largura, altura = (v * MM_POR_PT + 2 * margem for v in (bloco.largura, bloco.altura))
    return bloco, caixa_do_conteudo(o, largura, altura)


def _dentro(caixa, margem: float) -> tuple[float, float, float, float]:
    x, y, largura, altura = caixa
    return x + margem, y + margem, max(largura - 2 * margem, 0.0), max(altura - 2 * margem, 0.0)


def _meio(caixa) -> tuple[float, float]:
    return caixa[0] + caixa[2] / 2, caixa[1] + caixa[3] / 2


def _do_texto(o: Objeto, ctx: Contexto) -> Resolvido:
    bloco, caixa = _bloco(o, ctx)
    formas = _fechada(retangulo(*caixa, o.raio_mm), o.com(espessura_pt=0.0), _meio(caixa)) if o.fundo else []
    dentro = _dentro(caixa, o.margem_mm)
    return Resolvido(formas + _escrever(bloco, o, dentro, _meio(caixa), ctx.latex), caixa, o.giro, dentro)


def _da_equacao(o: Objeto, ctx: Contexto) -> Resolvido:
    texto = " ".join(o.texto.split())
    if texto and "$" not in texto:
        texto = f"${texto}$"
    return _do_texto(o.com_texto(texto), ctx)


def _do_balao(o: Objeto, ctx: Contexto) -> Resolvido:
    bloco, caixa = _bloco(o, ctx)
    centro, dentro = _meio(caixa), _dentro(caixa, o.margem_mm)
    contorno = (
        elipse(*caixa) if o.forma == "elipse" else retangulo(*caixa, o.raio_mm if o.forma == "arredondado" else 0)
    )
    formas: list[dict] = []
    alvo = None
    if o.alvo is not None and o.ligacao != "nenhuma":  # o alvo não gira com o balão
        alvo = girar_pontos([o.alvo], centro, -o.giro)[0]
    if alvo is not None and o.ligacao == "bico" and o.forma != "nenhuma":
        contorno = com_o_bico(contorno, centro, alvo, max(min(caixa[2], caixa[3]) * 0.35, 1.0))
    elif alvo is not None:
        onde = saida_do_contorno(em_pontos(contorno), centro, alvo)[1]
        if o.forma == "nenhuma":
            onde = encurtar(onde, alvo, FOLGA_DA_SETA_PT * MM_POR_PT)
        if math.dist(centro, alvo) > math.dist(centro, onde):
            fim = {"seta": "seta", "bico": "seta"}.get(o.ligacao, "")
            formas += linha_com_pontas(
                girar_pontos([onde, alvo], centro, o.giro), o.com(ponta_inicio="", ponta_fim=fim)
            )
    if o.forma != "nenhuma":
        formas += _fechada(contorno, o, centro)
    return Resolvido(formas + _escrever(bloco, o, dentro, centro, ctx.latex), caixa, o.giro, dentro)


def _dos_pontos(o: Objeto, _ctx: Contexto) -> Resolvido:
    caixa = (o.x, o.y, o.largura, o.altura)
    pontos = o.pontos_mm()
    if o.tipo == "poligono":
        return Resolvido(_fechada(linhas(pontos, fechado=True), o, _meio(caixa)), caixa, o.giro)
    return Resolvido(linha_com_pontas(girar_pontos(pontos, _meio(caixa), o.giro), o), caixa, o.giro)


def _da_caixa(o: Objeto, _ctx: Contexto) -> Resolvido:
    caixa = (o.x, o.y, o.largura, o.altura)
    if o.tipo == "chave":
        t = chave(*caixa)
        t = Traco(girar_pontos(t.pontos, _meio(caixa), o.giro), t.codigos)
        traco = forma(t, cor=o.cor, espessura=o.espessura_pt, tracejado=o.tracejado, opacidade=o.opacidade)
        return Resolvido([traco], caixa, o.giro)
    contorno = elipse(*caixa) if o.tipo == "elipse" else retangulo(*caixa, o.raio_mm)
    return Resolvido(_fechada(contorno, o, _meio(caixa)), caixa, o.giro)


def _da_imagem(o: Objeto, ctx: Contexto) -> Resolvido:
    from .eixos import _ler_a_imagem

    caixa = (o.x, o.y, o.largura, o.altura)
    centro = _meio(caixa)
    caminho = Path(o.arquivo)
    try:
        dados = np.asarray(_ler_a_imagem(str(caminho), caminho.stat().st_mtime))
    except (OSError, ValueError, SyntaxError):
        moldura = forma(retangulo(*caixa), cor="#8a8a8a", espessura=0.75, tracejado="--")
        aviso = Objeto(
            o.id, "texto", o.x, o.y, max(o.largura, 1.0), max(o.altura, 1.0), alinhamento="centro", vertical="meio",
            trechos=(Trecho(ctx.sem_imagem.format(caminho.name)),), cor_do_texto="#737373",
        )  # fmt: skip
        return Resolvido([moldura, *_do_texto(aviso, ctx).formas], caixa, 0.0)
    n_y, n_x = dados.shape[:2]
    esquerda, cima, direita, baixo = o.corte
    dados = dados[
        round(cima * n_y) : max(round((1 - baixo) * n_y), round(cima * n_y) + 1),
        round(esquerda * n_x) : max(round((1 - direita) * n_x), round(esquerda * n_x) + 1),
    ]
    formas: list[dict] = [
        {
            "tipo": "imagem",
            "dados": dados,
            "arquivo": o.arquivo,
            "corte": list(o.corte),
            "x": o.x,
            "y": o.y,
            "largura": o.largura,
            "altura": o.altura,
            "giro": o.giro,
            "opacidade": o.opacidade,
        }  # fmt: skip
    ]
    if o.sombra:
        formas = _fechada(retangulo(*caixa), o.com(espessura_pt=0.0, fundo=""), centro)[:-1] + formas
    if o.espessura_pt:
        t = Traco(girar_pontos((r := retangulo(*caixa)).pontos, centro, o.giro), r.codigos)
        formas.append(forma(t, cor=o.cor, espessura=o.espessura_pt, tracejado=o.tracejado, opacidade=o.opacidade))
    return Resolvido(formas, caixa, o.giro)


def _do_qr(o: Objeto, _ctx: Contexto) -> Resolvido:
    caixa = (o.x, o.y, o.largura, o.altura or o.largura)
    centro = _meio(caixa)
    formas = _fechada(retangulo(*caixa, o.raio_mm), o, centro) if o.fundo or o.espessura_pt else []
    try:
        m = codigo_qr.matriz(o.texto or " ")
    except codigo_qr.NaoCabeNoCodigo:
        return Resolvido(formas, caixa, o.giro)
    lado = len(m) + 2 * codigo_qr.MARGEM
    kx, ky = caixa[2] / lado, caixa[3] / lado
    t = Traco()
    for volta in codigo_qr.contornos(m):
        pontos = [(o.x + (x + codigo_qr.MARGEM) * kx, o.y + (y + codigo_qr.MARGEM) * ky) for x, y in volta]
        pontos = girar_pontos(pontos, centro, o.giro)
        t.pontos += [*pontos, pontos[0]]
        t.codigos += [MOVER, *([RETA] * (len(pontos) - 1)), FECHAR]
    return Resolvido([*formas, forma(t, fundo=o.cor, opacidade=o.opacidade)], caixa, o.giro)


def _da_legenda(o: Objeto, ctx: Contexto) -> Resolvido:
    """A amostra de cada traço e o nome dele, em colunas."""
    entradas = ctx.entradas(o)
    tamanho = o.tamanho_pt or ctx.estilo.legenda_pt
    amostra, vao, entre = 2.2 * tamanho, 0.7 * tamanho, 1.6 * tamanho
    base = o.com(tamanho_pt=tamanho, largura=0.0, altura=0.0, margem_mm=0.0, giro=0.0)
    blocos = [
        arrumar_o_texto(base.com_texto(e.nome), ctx.estilo.familia, tamanho, None, latex=ctx.latex, seguro=ctx.seguro)
        for e in entradas
    ]
    colunas = min(o.colunas, max(len(entradas), 1))
    n_linhas = -(-len(entradas) // colunas)
    larguras = [
        max((amostra + vao + b.largura for b in blocos[k::colunas]), default=amostra + vao) for k in range(colunas)
    ]
    alturas = [max((b.altura for b in blocos[i * colunas : (i + 1) * colunas]), default=0) for i in range(n_linhas)]
    conteudo = (sum(larguras) + entre * (colunas - 1)) * MM_POR_PT, (sum(alturas) or tamanho) * MM_POR_PT
    caixa = caixa_do_conteudo(o, conteudo[0] + 2 * o.margem_mm, conteudo[1] + 2 * o.margem_mm)
    centro = _meio(caixa)
    formas = _fechada(retangulo(*caixa, o.raio_mm), o, centro) if o.fundo or o.espessura_pt else []
    x0, y0, dentro_l, dentro_a = _dentro(caixa, o.margem_mm)
    x0, y0 = x0 + (dentro_l - conteudo[0]) / 2, y0 + (dentro_a - conteudo[1]) / 2
    for k, (e, bloco) in enumerate(zip(entradas, blocos, strict=True)):
        i, j = divmod(k, colunas)
        x = x0 + (sum(larguras[:j]) + entre * j) * MM_POR_PT
        y = y0 + sum(alturas[:i]) * MM_POR_PT
        meio = y + alturas[i] * MM_POR_PT / 2
        formas += _amostra(e, x, meio, amostra * MM_POR_PT, o, centro)
        lugar = (x + (amostra + vao) * MM_POR_PT, y, bloco.largura * MM_POR_PT, alturas[i] * MM_POR_PT)
        formas += _escrever(bloco, o.com(alinhamento="esquerda", vertical="meio"), lugar, centro, ctx.latex)
    return Resolvido(formas, caixa, o.giro)


def _amostra(e: EntradaDaLegenda, x: float, y: float, comprimento: float, o: Objeto, centro) -> list[dict]:
    """O pedaço de linha (e o marcador no meio dele) de um traço."""
    saida = []
    if e.tracejado != ():
        t = linhas(girar_pontos([(x, y), (x + comprimento, y)], centro, o.giro))
        traco = forma(t, cor=e.cor, espessura=e.espessura, opacidade=o.opacidade)
        if e.tracejado:
            traco["tracejado"] = [round(v * e.espessura, 4) for v in e.tracejado]
        saida.append(traco)
    if e.marcador:
        from matplotlib.markers import MarkerStyle

        marca = MarkerStyle(e.marcador)
        caminho = marca.get_path().transformed(marca.get_transform())
        lado = (2.5 + 2.5 * e.espessura) * MM_POR_PT
        pontos = [(x + comprimento / 2 + a * lado, y - b * lado) for a, b in np.asarray(caminho.vertices).tolist()]
        codigos = caminho.codes
        if codigos is None:
            codigos = [MOVER] + [RETA] * (len(pontos) - 1)
        t = Traco(girar_pontos(pontos, centro, o.giro), [int(c) for c in codigos])
        cheio = marca.is_filled()
        saida.append(
            forma(t, cor=e.cor, espessura=0.5 if cheio else 1.0, fundo=e.cor if cheio else "", opacidade=o.opacidade)
        )
    return saida


_RESOLVEM = {
    "texto": _do_texto,
    "linha": _dos_pontos,
    "seta": _dos_pontos,
    "polilinha": _dos_pontos,
    "poligono": _dos_pontos,
    "retangulo": _da_caixa,
    "elipse": _da_caixa,
    "chave": _da_caixa,
    "balao": _do_balao,
    "chamada": _do_balao,
    "imagem": _da_imagem,
    "equacao": _da_equacao,
    "legenda": _da_legenda,
    "qr": _do_qr,
}


def resolver(o: Objeto, ctx: Contexto) -> Resolvido:
    """As formas de ``o`` na página."""
    return _RESOLVEM[o.tipo](o, ctx)


__all__ = ["Contexto", "EntradaDaLegenda", "Resolvido", "Traco", "girar_pontos", "resolver"]
