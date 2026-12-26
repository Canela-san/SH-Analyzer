#!/usr/bin/env python3
"""Gera ``src/sh_analyzer_gui/tema/lucide.py``, os caminhos dos ícones da interface, do pacote ``lucide-static``
(VIS-07). Um ícone novo entra em :data:`ICONES`, com o nome que a interface usa e o do Lucide (https://lucide.dev).

    curl -sLo lucide.tgz https://registry.npmjs.org/lucide-static/-/lucide-static-1.89.0.tgz
    tar -xzf lucide.tgz
    python empacotamento/icones_lucide.py package

As formas do SVG (o círculo, a elipse, o retângulo, a linha e a polilinha) viram caminhos, porque cada ícone é um ``d`` só.
A licença (ISC, e MIT nos que vêm do Feather) está em ``empacotamento/licencas/Lucide.txt``.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

DESTINO = Path(__file__).resolve().parents[1] / "src" / "sh_analyzer_gui" / "tema" / "lucide.py"
LICENCA = Path(__file__).resolve().parent / "licencas" / "Lucide.txt"

ICONES = {
    "ajustes": "sliders-horizontal",
    "alerta": "triangle-alert",
    "alfinete": "pin",
    "alfinete_solto": "pin-off",
    "angulo": "triangle-right",
    "arquivo": "file",
    "baixar": "download",
    "baixo": "chevron-down",
    "borracha": "eraser",
    "busca": "search",
    "cadeado": "lock",
    "cadeado_aberto": "lock-open",
    "caderno": "notebook-text",
    "camadas": "layers",
    "caneta": "pencil",
    "chave": "wrench",
    "chip": "cpu",
    "cima": "chevron-up",
    "conta_gotas": "pipette",
    "copiar": "copy",
    "cursores": "unfold-horizontal",
    "desfazer": "undo-2",
    "direita": "chevron-right",
    "disco": "hard-drive",
    "disposicao": "columns-2",
    "elipse": "circle",
    "energia": "power",
    "enviar": "upload",
    "escudo": "shield-check",
    "espectro": "chart-no-axes-column",
    "esquerda": "chevron-left",
    "expandir": "maximize",
    "filtro": "funnel",
    "frente": "arrow-up",
    "girar": "rotate-cw",
    "grade": "layout-grid",
    "igualar": "fold-vertical",
    "ima": "magnet",
    "imagem": "image",
    "info": "info",
    "linha": "slash",
    "link": "link",
    "livro": "book-open",
    "lixeira": "trash-2",
    "lua": "moon",
    "mais": "plus",
    "mao": "hand",
    "marca_texto": "highlighter",
    "marcador": "map-pin",
    "mira": "crosshair",
    "nivel": "separator-horizontal",
    "ok": "check",
    "olho": "eye",
    "onda": "audio-waveform",
    "pacote": "package",
    "pagina": "file-text",
    "paleta": "palette",
    "pasta": "folder",
    "play": "play",
    "ponteiro": "mouse-pointer-2",
    "pulso": "activity",
    "raio": "zap",
    "recortar": "crop",
    "refazer": "redo-2",
    "regiao": "brackets",
    "regua": "ruler",
    "relogio": "clock",
    "retangulo": "rectangle-horizontal",
    "seta": "arrow-up-right",
    "sol": "sun",
    "sonda": "pipette",
    "stop": "square",
    "terminal": "terminal",
    "texto": "type",
    "tras": "arrow-down",
    "usb": "usb",
    "x": "x",
    "zoom": "zoom-in",
}


def numero(valor: float) -> str:
    return f"{valor:.4f}".rstrip("0").rstrip(".")


def elipse(cx: float, cy: float, rx: float, ry: float) -> str:
    arco = f"a{numero(rx)} {numero(ry)} 0 1 0"
    return f"M{numero(cx - rx)} {numero(cy)} {arco} {numero(2 * rx)} 0 {arco} {numero(-2 * rx)} 0z"


def retangulo(x: float, y: float, w: float, h: float, r: float) -> str:
    if not r:
        return f"M{numero(x)} {numero(y)}h{numero(w)}v{numero(h)}h{numero(-w)}z"
    canto, n = f"a{numero(r)} {numero(r)} 0 0 1", numero(r)
    reto_h, reto_v = w - 2 * r, h - 2 * r
    return (
        f"M{numero(x + r)} {numero(y)}h{numero(reto_h)}{canto} {n} {n}v{numero(reto_v)}{canto} -{n} {n}"
        f"h{numero(-reto_h)}{canto} -{n} -{n}v{numero(-reto_v)}{canto} {n} -{n}z"
    )


def _com_o_inicio_absoluto(d: str) -> str:
    """O primeiro ``m`` de um caminho já é absoluto, mas, depois de outro caminho no mesmo ``d``, seria relativo: vira
    ``M``, e os pares que o seguem, que são linhas relativas, ganham o ``l``."""
    achado = re.match(r"m\s*(-?[\d.]+)[\s,]*(-?[\d.]+)\s*", d)
    if achado is None:
        return d
    resto = d[achado.end() :]
    return f"M{achado[1]} {achado[2]}{'l' if re.match(r'[-.\d]', resto) else ''}{resto}"


def caminho(forma: ET.Element) -> str:
    """A forma do SVG como o ``d`` de um caminho. Uma forma desconhecida é um erro: nada some em silêncio."""

    def v(nome: str) -> float:
        return float(forma.get(nome, 0))

    tipo = forma.tag.rsplit("}", 1)[-1]
    if tipo == "path":
        return _com_o_inicio_absoluto(forma.get("d", ""))
    if tipo == "line":
        return f"M{numero(v('x1'))} {numero(v('y1'))}L{numero(v('x2'))} {numero(v('y2'))}"
    if tipo in ("polyline", "polygon"):
        return "M" + " ".join(re.split(r"[\s,]+", forma.get("points", "").strip())) + ("z" if tipo == "polygon" else "")
    if tipo == "circle":
        return elipse(v("cx"), v("cy"), v("r"), v("r"))
    if tipo == "ellipse":
        return elipse(v("cx"), v("cy"), v("rx"), v("ry"))
    if tipo == "rect":
        return retangulo(v("x"), v("y"), v("width"), v("height"), v("rx") or v("ry"))
    raise ValueError(f"forma de SVG desconhecida: {tipo}")


def gerar(pacote: Path) -> str:
    versao = json.loads((pacote / "package.json").read_text(encoding="utf-8"))["version"]
    linhas = [
        f'"""Os ícones da interface, do Lucide {versao} (https://lucide.dev, licença ISC): o nome que a interface usa e o',
        "caminho SVG de cada um, num quadro de 24 px. Gerado por ``empacotamento/icones_lucide.py``: não edite à mão.",
        '"""',
        "",
        f'VERSAO = "{versao}"',
        "",
        "CAMINHOS = {",
    ]
    for nome, do_lucide in sorted(ICONES.items()):
        raiz = ET.parse(pacote / "icons" / f"{do_lucide}.svg").getroot()
        linhas.append(f'    "{nome}": "{" ".join(caminho(f) for f in raiz)}",  # {do_lucide}')
    return "\n".join([*linhas, "}", ""])


if __name__ == "__main__":
    pacote = Path(sys.argv[1])
    DESTINO.write_text(gerar(pacote), encoding="utf-8")
    LICENCA.write_bytes((pacote / "LICENSE").read_bytes())
    print(f"{DESTINO.name}: {len(ICONES)} ícones")
