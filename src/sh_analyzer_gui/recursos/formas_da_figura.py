"""As formas simples de uma figura do SH-Analyzer desenhadas no Matplotlib: os caminhos, os textos e as imagens de que são
feitos os objetos livres da página. Só NumPy e Matplotlib: o aplicativo desenha com este arquivo, e o pacote reproduzível o
leva junto, para a figura refeita ter os mesmos pixels.

Cada forma é um dicionário, com as medidas em milímetros da página, a partir do canto de cima e da esquerda, e o y para
baixo:

* ``{"tipo": "caminho", "pontos", "codigos", "cor", "espessura", "tracejado", "fundo", "fundo2", "angulo", "opacidade"}``:
  os códigos são os do Matplotlib (1, 2, 3, 4 e 79); a espessura, em pt; ``fundo2``, a segunda cor de um degradê, na
  direção ``angulo``;
* ``{"tipo": "texto", "x", "y", "texto", "familia", "matematica", "tamanho", "negrito", "italico", "cor", "giro",
  "opacidade", "sobe"}``: o ponto é o começo da linha de base; ``sobe`` (pt), quanto um índice sai da linha (o ``y`` já o
  conta). ``linha``, ``largura`` e ``ancora`` só interessam a quem escreve o texto com outras letras (o LaTeX);
* ``{"tipo": "imagem", "dados", "x", "y", "largura", "altura", "giro", "opacidade"}``: ``dados``, a matriz de cores; o ponto,
  o canto de cima e da esquerda antes do giro (em volta do meio).
"""

from __future__ import annotations

import math

import numpy as np

PASSOS_DO_DEGRADE = 1024


def do_papel(figura, pagina_mm, deslocamento=None):
    """Dos milímetros da página (o y para baixo) para a tela da ``figura``. ``deslocamento``: outra transformação, em
    pixels, por cima (as camadas da prévia). Passa pela fração da página: é o que o Matplotlib desloca ao gravar uma
    caixa maior que ela (a sangria)."""
    from matplotlib.transforms import Affine2D

    largura, altura = pagina_mm
    t = Affine2D().scale(1.0 / largura, -1.0 / altura).translate(0.0, 1.0) + figura.transFigure
    return t if deslocamento is None else t + deslocamento


def desenhar_as_formas(figura, formas, pagina_mm, zorder=0.0, deslocamento=None):
    """Põe as ``formas`` em ``figura`` (de ``pagina_mm``: a largura e a altura), na frente do que tem um ``zorder`` menor, e devolve os
    artistas, na ordem em que se desenham."""
    papel = do_papel(figura, pagina_mm, deslocamento)
    artistas = []
    for forma in formas:
        artistas += _DESENHISTAS[forma["tipo"]](figura, forma, papel)
    for artista in artistas:
        artista.set_zorder(zorder)
        artista.set_in_layout(False)
    return artistas


def _com_opacidade(cor, opacidade):
    from matplotlib.colors import to_rgba

    return to_rgba(cor, opacidade) if cor else "none"


def _caminho(figura, forma, papel):
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path

    caminho = Path(np.asarray(forma["pontos"], dtype=float), forma["codigos"])
    opacidade = forma.get("opacidade", 1.0)
    saida = []
    fundo, fundo2 = forma.get("fundo"), forma.get("fundo2")
    if fundo and fundo2:
        saida.append(_degrade(figura, caminho, forma, papel, opacidade))
        fundo = None
    espessura = forma.get("espessura", 0.0)
    if not fundo and not (espessura and forma.get("cor")):
        return saida
    tracejado = forma.get("tracejado")
    remendo = PathPatch(
        caminho,
        transform=papel,
        facecolor=_com_opacidade(fundo, opacidade),
        edgecolor=_com_opacidade(forma.get("cor") if espessura else None, opacidade),
        linewidth=espessura,
        linestyle=(0, tuple(tracejado)) if tracejado else "-",
        capstyle="butt" if tracejado else forma.get("ponta", "round"),
        joinstyle=forma.get("canto", "miter"),
    )
    remendo._sh_sombra = forma.get("sombra", False)  # pyright: ignore[reportAttributeAccessIssue]
    figura.add_artist(remendo)
    return [*saida, remendo]


def _degrade(figura, caminho, forma, papel, opacidade):
    """O fundo de duas cores: uma tira de cores esticada na direção do ângulo e cortada pelo caminho."""
    from matplotlib.colors import to_rgb
    from matplotlib.transforms import Affine2D

    caixa = caminho.get_extents()
    angulo = math.radians(forma.get("angulo", 0.0))
    ux, uy = math.cos(angulo), -math.sin(angulo)  # o y é para baixo
    meio_x, meio_y = (caixa.x0 + caixa.x1) / 2, (caixa.y0 + caixa.y1) / 2
    longo = max((abs(ux) * caixa.width + abs(uy) * caixa.height) / 2, 1e-6)
    largo = max((abs(uy) * caixa.width + abs(ux) * caixa.height) / 2, 1e-6)
    t = np.linspace(0.0, 1.0, PASSOS_DO_DEGRADE)[None, :, None]
    cores = np.asarray(to_rgb(forma["fundo"])) * (1 - t) + np.asarray(to_rgb(forma["fundo2"])) * t
    dados = np.concatenate([cores, np.full_like(cores[..., :1], opacidade)], axis=2)
    no_lugar = Affine2D().rotate(math.atan2(uy, ux)).translate(meio_x, meio_y) + papel
    imagem = _nova_imagem(figura, dados, (-longo, longo, largo, -largo), no_lugar, "none")
    imagem.set_clip_on(True)
    imagem.set_clip_path(caminho, papel)
    return imagem


def _nova_imagem(figura, dados, extensao, no_lugar, interpolacao):
    """Uma imagem solta na figura: o Matplotlib só a sabe desenhar dentro de um eixo, e este fica fora da figura."""
    from matplotlib.axes import Axes
    from matplotlib.image import AxesImage

    eixo = Axes(figura, (0.0, 0.0, 1.0, 1.0))
    imagem = AxesImage(eixo, extent=extensao, origin="upper", interpolation=interpolacao, resample=True)
    imagem.set_data(dados)
    imagem.set_transform(no_lugar)
    imagem.set_clip_on(False)
    figura.add_artist(imagem)
    return imagem


def _imagem(figura, forma, papel):
    from matplotlib.transforms import Affine2D

    dados = np.asarray(forma["dados"])
    opacidade = forma.get("opacidade", 1.0)
    x, y, largura, altura = (float(forma[k]) for k in ("x", "y", "largura", "altura"))
    # O giro é anti-horário, e o y é para baixo.
    no_lugar = Affine2D().rotate_deg(-forma.get("giro", 0.0)).translate(x + largura / 2, y + altura / 2) + papel
    imagem = _nova_imagem(
        figura,
        dados,
        (-largura / 2, largura / 2, altura / 2, -altura / 2),
        no_lugar,
        forma.get("interpolacao", "antialiased"),
    )
    if opacidade < 1.0:
        imagem.set_alpha(opacidade)
    return [imagem]


def _classe_do_texto():
    """O texto sem o ajuste das letras aos pixels (feita uma vez, com o Matplotlib já carregado)."""
    global _Texto
    if _Texto is None:
        from matplotlib import rcParams
        from matplotlib.text import Text

        class TextoSemAjuste(Text):
            """Com o ajuste, as letras ficam mais largas na tela que no papel, e os pedaços de uma linha se encostam."""

            def draw(self, renderer):
                antes = rcParams["text.hinting"]
                rcParams["text.hinting"] = "none"
                try:
                    super().draw(renderer)
                finally:
                    rcParams["text.hinting"] = antes

        _Texto = TextoSemAjuste
    return _Texto


_Texto = None


def _texto(figura, forma, papel):
    if not forma["texto"]:
        return []
    texto = _classe_do_texto()(
        forma["x"],
        forma["y"],
        forma["texto"],
        transform=papel,
        ha="left",
        va="baseline",
        rotation=forma.get("giro", 0.0),
        rotation_mode="anchor",
        fontfamily=forma["familia"],
        math_fontfamily=forma["matematica"],
        fontsize=forma["tamanho"],
        fontweight="bold" if forma.get("negrito") else "normal",
        fontstyle="italic" if forma.get("italico") else "normal",
        color=forma["cor"],
        alpha=forma.get("opacidade", 1.0),
    )
    texto._sh_indice = bool(forma.get("sobe"))  # pyright: ignore[reportAttributeAccessIssue]
    figura.add_artist(texto)
    return [texto]


_DESENHISTAS = {"caminho": _caminho, "texto": _texto, "imagem": _imagem}
