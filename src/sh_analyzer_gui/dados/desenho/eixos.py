"""Os eixos de cada painel na grade da página: as faixas, os eixos soltos, o eixo de cima e a imagem. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from ..figura import Figura, Painel
from .base import _Plano
from .estilo import _aviso_no_eixo, _nome_da_grandeza, _NumerosDoIdioma
from .pagina import EixosDoPainel

if TYPE_CHECKING:
    pass


def _eixos_do_plano(plano: _Plano, figura: Figura, textos: dict) -> EixosDoPainel | None:
    if plano.tipo == "tempo":
        um = plano.faixas[0] if len(plano.faixas) == 1 else None
        por_faixa = tuple(
            (f.numero, f.limites_y, f.unidade, _nome_da_grandeza(f.unidade, f.grandeza, figura.idioma, textos))
            for f in plano.faixas
        )
        return EixosDoPainel(
            "tempo",
            plano.janela,
            "s",
            textos["tempo"],
            um.limites_y if um else None,
            um.unidade if um else "",
            por_faixa[0][3] if um else "",
            len(plano.faixas),
            por_faixa=por_faixa,
        )
    if plano.tipo == "espectro":
        return EixosDoPainel(
            "espectro",
            plano.janela,
            "Hz",
            textos["frequencia"],
            plano.y,
            plano.rotulo_y,
            textos["nivel"],
            log=plano.log,
            por_faixa=((0, plano.y, plano.rotulo_y, textos["nivel"]),),
        )
    return None


def _eixos_das_faixas(mpl, celula, n: int, junto_x, junto_y) -> list:
    """Um eixo por faixa na célula do painel, de cima para baixo, com o tempo compartilhado."""
    if n == 1:
        return [mpl.add_subplot(celula, sharex=junto_x, sharey=junto_y)]
    sub = celula.subgridspec(n, 1, hspace=0.0)
    eixos: list = []
    for i in range(n):
        eixos.append(mpl.add_subplot(sub[i, 0], sharex=eixos[0] if eixos else junto_x))
    for eixo in eixos[:-1]:
        eixo.tick_params(labelbottom=False)
    return eixos


def _eixos_soltos(mpl, celula, n: int) -> list:
    """Os eixos de um gráfico genérico na célula do painel, de cima para baixo, cada um com os limites dele."""
    if n == 1:
        return [mpl.add_subplot(celula)]
    sub = celula.subgridspec(n, 1, hspace=0.08)
    return [mpl.add_subplot(sub[i, 0]) for i in range(n)]


def _folgas(mpl, vao_x: float, vao_y: float) -> None:
    """O vão entre os painéis de uma figura com o leiaute "constrained" (em fração da página)."""
    from matplotlib.layout_engine import ConstrainedLayoutEngine

    leiaute = mpl.get_layout_engine()
    assert isinstance(leiaute, ConstrainedLayoutEngine)
    leiaute.set(w_pad=2 / 72, h_pad=2 / 72, wspace=vao_x, hspace=vao_y)


def _extremos(e, eixo: str) -> tuple[float, float] | None:
    """Os limites dos dados de um eixo genérico (sem os da vista)."""
    from ..grafico_generico import Barras, Linha

    valores = []
    for a in e.artistas:
        if isinstance(a, Linha):
            valores.append(np.asarray(a.x if eixo == "x" else a.y, dtype=float))
        elif isinstance(a, Barras) and not a.horizontais:
            valores += [a.x0, a.x0 + a.largura] if eixo == "x" else [a.base, a.base + a.altura]
    if not valores:
        return None
    tudo = np.concatenate([np.ravel(v) for v in valores])
    tudo = tudo[np.isfinite(tudo)]
    return (float(tudo.min()), float(tudo.max())) if len(tudo) and tudo.min() < tudo.max() else None


def _so_os_de_fora(eixos_x: dict, eixos_y: dict) -> None:
    """Nos eixos compartilhados, os números e o rótulo só no de baixo (o x) e no da esquerda (o y)."""
    for grupo in eixos_x.values():
        ultimo = max(b for b, _e in grupo)
        for baixo, eixo in grupo:
            if baixo < ultimo:
                eixo.tick_params(labelbottom=False)
                eixo.set_xlabel("")
    for grupo in eixos_y.values():
        primeira = min(c for c, _e in grupo)
        for coluna, eixo in grupo:
            if coluna > primeira:
                eixo.tick_params(labelleft=False)
                eixo.set_ylabel("")


@lru_cache(maxsize=8)
def _ler_a_imagem(caminho: str, _mudou_em: float) -> np.ndarray:
    """A imagem do painel (o PNG pelo Matplotlib; o JPEG e o TIFF pelo Pillow), guardada pela hora do arquivo."""
    from matplotlib import image

    if caminho.lower().endswith(".png"):
        return image.imread(caminho)
    from PIL import Image

    with Image.open(caminho) as aberta:
        return np.asarray(aberta.convert("RGBA"))


def _desenhar_a_imagem(eixo, painel: Painel, textos: dict) -> None:
    """O painel de imagem (5.5): a foto da bancada ou o esquema do circuito, sem eixos, na proporção dela."""
    caminho = Path(painel.imagem)
    try:
        dados = _ler_a_imagem(str(caminho), caminho.stat().st_mtime)
    except (OSError, ValueError, SyntaxError):
        _aviso_no_eixo(eixo, textos["sem_imagem"].format(caminho.name))
        return
    eixo.imshow(dados, interpolation="antialiased")
    eixo.set_axis_off()


def _eixo_de_cima(eixo, painel: Painel, fator_x: float, figura: Figura) -> None:
    """A ordem harmônica em cima do espectro (a frequência dividida pela fundamental)."""
    if not painel.eixo_de_cima.startswith("ordem_"):
        return
    f0 = float(painel.eixo_de_cima.removeprefix("ordem_")) * fator_x
    em_cima = eixo.secondary_xaxis("top", functions=(lambda x: x / f0, lambda h: h * f0))
    em_cima.xaxis.set_major_formatter(_NumerosDoIdioma(figura.separador_decimal))
    eixo.tick_params(axis="x", which="both", top=False)
    ingles = figura.idioma == "en"
    em_cima.set_xlabel(
        ("Harmonic order ({} Hz)" if ingles else "Ordem harmônica ({} Hz)").format(
            painel.eixo_de_cima.removeprefix("ordem_")
        )
    )
