r"""A matemática do Markdown na página formatada do caderno (docs/gui-melhorias.md, seção 4): ``$\Delta f$`` no meio do
texto e ``$$P = V I \cos\varphi$$`` sozinha, desenhadas pelo mathtext do Matplotlib (o mesmo das figuras; sem o LaTeX
instalado).

* **Onde vale:** fora do código (os blocos entre crases triplas e o código entre crases). O ``$`` do meio do texto
  segue a regra do Pandoc: o de abrir vem colado no que segue, o de fechar no que vem antes e não antes de um
  algarismo ("custa $5 e $10" não é matemática). ``\$`` é o cifrão.
* **O desenho** (:func:`imagem_da_formula`) é uma ``QImage`` na cor e no tamanho do texto, na densidade da tela, e
  fica guardado (a mesma fórmula não se desenha de novo). Uma fórmula que o mathtext não entende fica como foi escrita.
* **Na página** (:func:`trocar_por_imagens`), cada fórmula vira uma imagem ``matematica:<hash>``, que a página
  formatada (``caderno_de_notas.PaginaFormatada``) acha no próprio cache.
"""

from __future__ import annotations

import hashlib
import io
import re
from collections.abc import Callable
from functools import lru_cache

from PySide6.QtGui import QImage

ESQUEMA = "matematica"
_CODIGO = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`", re.S)
_FORMULA = re.compile(
    r"(?<!\\)\$\$(?P<exibida>.+?)(?<!\\)\$\$"
    r"|(?<![\\$\w])\$(?=[^\s$])(?P<linha>[^\n$]*?[^\s\\$])\$(?![\d$])",
    re.S,
)
ESCALA_DA_EXIBIDA = 1.25


def formulas(texto: str) -> list[tuple[int, int, str, bool]]:
    """As fórmulas de ``texto`` fora do código: ``(início, fim, a expressão, se é exibida)``, em ordem."""
    achadas: list[tuple[int, int, str, bool]] = []
    inicio = 0
    partes = []
    for m in _CODIGO.finditer(texto):
        partes.append((inicio, m.start()))
        inicio = m.end()
    partes.append((inicio, len(texto)))
    for de, ate in partes:
        for m in _FORMULA.finditer(texto, de, ate):
            exibida = m.group("exibida") is not None
            expressao = (m.group("exibida") if exibida else m.group("linha")).strip()
            if expressao:
                achadas.append((m.start(), m.end(), expressao, exibida))
    return achadas


def nome_da_formula(expressao: str, exibida: bool) -> str:
    chave = hashlib.sha1(f"{int(exibida)}:{expressao}".encode()).hexdigest()[:16]
    return f"{ESQUEMA}:{chave}"


@lru_cache(maxsize=512)
def imagem_da_formula(expressao: str, tamanho_px: float, cor: str, densidade: float = 1.0) -> QImage | None:
    """A fórmula desenhada (fundo transparente), na ``densidade`` da tela; ``None`` se o mathtext não a entende."""
    return imagem_do_texto(f"${expressao}$", tamanho_px, cor, densidade)


@lru_cache(maxsize=128)
def imagem_do_texto(texto: str, tamanho_px: float, cor: str, densidade: float = 1.0) -> QImage | None:
    """Um texto com a matemática entre ``$`` desenhado como a figura o desenha (a prévia da edição na página da
    figura); ``None`` se o mathtext não o entende."""
    from matplotlib import mathtext
    from matplotlib.font_manager import FontProperties

    from ..dados.desenho_da_figura import TRAVA_DO_MATPLOTLIB

    saida = io.BytesIO()
    try:
        with TRAVA_DO_MATPLOTLIB:
            mathtext.math_to_image(
                texto, saida, prop=FontProperties(size=tamanho_px), dpi=72.0 * densidade, format="png", color=cor
            )
    except (ValueError, RuntimeError):
        return None
    imagem = QImage.fromData(saida.getvalue(), "PNG")  # pyright: ignore[reportArgumentType]  # o nome do formato, em texto
    if imagem.isNull():
        return None
    imagem.setDevicePixelRatio(densidade)
    return imagem


def trocar_por_imagens(texto: str, desenhar: Callable[[str, bool], QImage | None]) -> tuple[str, dict[str, QImage]]:
    """``texto`` com cada fórmula que ``desenhar(expressão, exibida)`` desenha trocada pela imagem dela (a exibida
    num parágrafo só dela), e as imagens pelo nome. As que não se desenham ficam como estavam."""
    partes, imagens, fim_anterior = [], {}, 0
    for inicio, fim, expressao, exibida in formulas(texto):
        imagem = desenhar(expressao, exibida)
        if imagem is None:
            continue
        nome = nome_da_formula(expressao, exibida)
        imagens[nome] = imagem
        partes.append(texto[fim_anterior:inicio])
        # O texto alternativo não pode ficar vazio: o Markdown do Qt descarta a imagem sem ele (a fórmula sumia).
        partes.append(f"\n\n![fórmula]({nome})\n\n" if exibida else f"![fórmula]({nome})")
        fim_anterior = fim
    partes.append(texto[fim_anterior:])
    return "".join(partes), imagens
