"""Os desenhos dos ícones (docs/gui-plan.md, 12.6), sem Qt: o caminho SVG de cada um (do Lucide, ``lucide.py``, ou feito
aqui, ``icones_proprios.py``: um traço num quadro de 24 px) e o SVG inteiro numa cor. ``icones.py`` os desenha nos botões;
:func:`arquivo_svg` os põe em arquivo para o QSS, que só lê imagens de arquivos (a seta das caixas de escolha, em
``aplicar.gerar_qss``).
"""

from __future__ import annotations

import atexit
import re
import shutil
import tempfile
from pathlib import Path

from . import lucide
from .icones_proprios import CAMINHOS_PROPRIOS

CAMINHOS = {**lucide.CAMINHOS, **CAMINHOS_PROPRIOS}

_pasta_dos_arquivos: Path | None = None


def svg(nome: str, cor: str, espessura: float = 1.8) -> str:
    """O SVG do ícone ``nome`` na cor ``cor`` (``#rrggbb``)."""
    if nome not in CAMINHOS:
        raise KeyError(f"ícone desconhecido: {nome!r}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{cor}" '
        f'stroke-width="{espessura}" stroke-linecap="round" stroke-linejoin="round"><path d="{CAMINHOS[nome]}"/></svg>'
    )


def arquivo_svg(nome: str, cor: str) -> Path:
    """O SVG do ícone ``nome`` na ``cor``, num arquivo da pasta temporária da sessão (criada no primeiro pedido e
    apagada na saída); o mesmo pedido devolve o mesmo arquivo, sem escrever de novo."""
    global _pasta_dos_arquivos
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
        raise ValueError(f"cor inválida: {cor!r} (use #rrggbb)")
    texto = svg(nome, cor)
    if _pasta_dos_arquivos is None or not _pasta_dos_arquivos.is_dir():
        _pasta_dos_arquivos = Path(tempfile.mkdtemp(prefix="sh-analyzer-icones-"))
        atexit.register(shutil.rmtree, _pasta_dos_arquivos, ignore_errors=True)
    arquivo = _pasta_dos_arquivos / f"{nome}-{cor[1:].lower()}.svg"
    if not arquivo.is_file():
        arquivo.write_text(texto, encoding="utf-8")
    return arquivo
