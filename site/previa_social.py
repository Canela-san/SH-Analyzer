"""A imagem de prévia do projeto (1280 × 640): a do "Social preview" do repositório no GitHub e a ``og:image`` da página
do projeto, que aparece quando o link é colado no WhatsApp, no Telegram ou numa rede social.

    uv run --extra gui python site/previa_social.py   # refaz docs/images/social-preview.png

Desenhada com o Qt, sem tela, com a letra, as cores e o ícone do aplicativo, e o espectro do topo da página do projeto
(``site/espectro.json``: a captura de exemplo, calculada pelo motor), com os três supraharmônicos dela.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
RAIZ = PASTA.parent
SAIDA = RAIZ / "docs" / "images" / "social-preview.png"
LARGURA, ALTURA = 1280, 640
"""O tamanho que o GitHub recomenda para a prévia (no mínimo 640 × 320; até 1 MB)."""
MARGEM = 72

NAVY, PAPEL, CEU, AMBAR, APAGADO = "#0f1a2e", "#f3f5f9", "#7dd3fc", "#fbbf24", "#93a1b8"


def desenhar(saida: Path = SAIDA) -> Path:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import (
        QColor,
        QFont,
        QFontDatabase,
        QGuiApplication,
        QImage,
        QLinearGradient,
        QPainter,
        QPainterPath,
        QPen,
    )
    from PySide6.QtSvg import QSvgRenderer

    sys.path.insert(0, str(PASTA))
    import montar  # o site/montar.py: o espectro, a faixa e os picos da página do projeto

    _app = QGuiApplication.instance() or QGuiApplication([])
    fontes = RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "fontes"
    familia = ""
    for peso in ("Regular", "SemiBold", "Bold"):
        indice = QFontDatabase.addApplicationFont(str(fontes / f"AtkinsonHyperlegibleNext-{peso}.ttf"))
        familia = QFontDatabase.applicationFontFamilies(indice)[0]

    def letra(pixels: int, peso: QFont.Weight) -> QFont:
        f = QFont(familia)
        f.setPixelSize(pixels)
        f.setWeight(peso)
        return f

    imagem = QImage(LARGURA, ALTURA, QImage.Format.Format_RGB32)
    imagem.fill(QColor(NAVY))
    p = QPainter(imagem)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    # O espectro, embaixo, de margem a margem: a área com o degradê, a grade apagada e o traço
    dados = montar.json.loads(montar.ESPECTRO.read_text(encoding="utf-8"))
    baixo, alto = montar.FAIXA_DB
    topo, base = 318.0, ALTURA - 92.0
    esquerda, direita = float(MARGEM), float(LARGURA - MARGEM)

    def x(hz: float) -> float:
        return esquerda + (direita - esquerda) * hz / montar.FAIXA_HZ

    def y(db: float) -> float:
        return topo + (base - topo) * (alto - min(max(db, baixo), alto)) / (alto - baixo)

    p.setPen(QPen(QColor(255, 255, 255, 22), 1))
    for k in range(5):
        altura = topo + (base - topo) * k / 4
        p.drawLine(QPointF(esquerda, altura), QPointF(direita, altura))
    traco = QPainterPath()
    pontos = list(zip(dados["freqs_hz"], dados["db"], strict=True))
    traco.moveTo(x(pontos[0][0]), y(pontos[0][1]))
    for hz, db in pontos[1:]:
        traco.lineTo(x(hz), y(db))
    area = QPainterPath(traco)
    area.lineTo(x(pontos[-1][0]), base)
    area.lineTo(x(pontos[0][0]), base)
    area.closeSubpath()
    degrade = QLinearGradient(0, topo, 0, base)
    degrade.setColorAt(0, QColor(125, 211, 252, 110))
    degrade.setColorAt(1, QColor(125, 211, 252, 0))
    # como no topo da página do projeto: até 2 kHz (a fundamental e os harmônicos) apagado, dali em diante a cor
    corte = x(montar.INICIO_DA_FAIXA_HZ)
    for de, ate, cor, fundo in ((0.0, corte, QColor(147, 161, 184, 150), None), (corte, LARGURA, QColor(CEU), degrade)):
        p.save()
        p.setClipRect(QRectF(de, 0, ate - de, ALTURA))
        if fundo is not None:
            p.fillPath(area, fundo)
        p.setPen(QPen(cor, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(traco)
        p.restore()

    # Os três supraharmônicos da captura de exemplo, em âmbar, com o nome em cima
    for hz, rotulo, _causa in montar.PICOS:
        pico_hz, pico_db = max(((f, db) for f, db in pontos if abs(f - hz) <= 4000), key=lambda ponto: ponto[1])
        px, py = x(pico_hz), y(pico_db)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(AMBAR))
        p.drawEllipse(QPointF(px, py), 6, 6)
        p.setPen(QColor(AMBAR))
        p.setFont(letra(22, QFont.Weight.Bold))
        p.drawText(QRectF(px - 90, py - 42, 180, 30), Qt.AlignmentFlag.AlignCenter, rotulo)

    # O eixo: o começo da faixa (2 kHz) e o fim do desenho (100 kHz)
    p.setPen(QColor(APAGADO))
    p.setFont(letra(20, QFont.Weight.Normal))
    p.drawText(QRectF(corte - 100, base + 12, 200, 28), Qt.AlignmentFlag.AlignHCenter, "2 kHz")
    p.drawText(QRectF(direita - 200, base + 12, 200, 28), Qt.AlignmentFlag.AlignRight, "100 kHz")

    # Em cima, à esquerda: o ícone, o nome e o que ele faz
    QSvgRenderer(str(RAIZ / "docs" / "images" / "app-icon.svg")).render(p, QRectF(MARGEM, 64, 96, 96))
    p.setPen(QColor(PAPEL))
    p.setFont(letra(80, QFont.Weight.Bold))
    p.drawText(QRectF(MARGEM + 124, 54, 900, 110), Qt.AlignmentFlag.AlignVCenter, "SH-Analyzer")
    p.setPen(QColor(CEU))
    p.setFont(letra(40, QFont.Weight.DemiBold))
    p.drawText(QRectF(MARGEM, 186, 1100, 52), Qt.AlignmentFlag.AlignVCenter, "Supraharmônicos de 2 a 150 kHz")
    p.setPen(QColor(APAGADO))
    p.setFont(letra(28, QFont.Weight.Normal))
    p.drawText(
        QRectF(MARGEM, 240, 1100, 40), Qt.AlignmentFlag.AlignVCenter, "A placa de aquisição, o aplicativo e o manual"
    )
    p.end()

    saida.parent.mkdir(parents=True, exist_ok=True)
    if not imagem.save(str(saida)):  # o formato sai da extensão
        raise OSError(f"não deu para gravar {saida}")
    return saida


if __name__ == "__main__":
    sys.stdout.write(f"{desenhar()}\n")
