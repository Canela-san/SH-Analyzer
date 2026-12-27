"""As amostras do painel de inserir das Figuras: cada forma pintada com o próprio desenho dela (``dados/desenho/formas.py``),
sem o Matplotlib; o que leva texto ganha um desenho simples."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap

from ...dados.formas_prontas import FormaPronta

LADO = 34
"""A altura (px) da amostra; a largura é de quatro terços dela."""
_SO_LETRAS = {"titulo": ("T", 24, True), "subtitulo": ("T", 17, False), "texto": ("Abc", 13, False)}


def caminho(forma: dict) -> QPainterPath:
    """O caminho de uma forma resolvida (os códigos são os do Matplotlib: 1 vai, 2 reta, 4 curva, 79 fecha)."""
    p, pontos, k = QPainterPath(), [QPointF(x, y) for x, y in forma["pontos"]], 0
    while k < len(pontos):
        codigo = forma["codigos"][k]
        if codigo == 1:
            p.moveTo(pontos[k])
        elif codigo == 2:
            p.lineTo(pontos[k])
        elif codigo == 4:
            p.cubicTo(pontos[k], pontos[k + 1], pontos[k + 2])
            k += 2
        else:
            p.closeSubpath()
        k += 1
    return p


def _das_formas(p: QPainter, f: FormaPronta, area: QRectF, cor: QColor) -> None:
    """A forma de verdade, encolhida: as linhas na cor do tema e os dentros com um véu dela."""
    from ...dados.desenho.formas import Contexto, resolver
    from ...dados.figura import Estilo
    from ...dados.objetos_da_pagina import novo

    escala = 3.0
    campos = {n: v for n, v in f.campos.items() if n != "trechos"}
    if f.id == "poligono":  # o livre: um contorno qualquer, para não parecer o triângulo
        campos["pontos"] = ((0.0, 0.35), (0.4, 0.0), (0.62, 0.3), (1.0, 0.15), (0.85, 1.0), (0.2, 0.9))
    if f.tipo in ("linha", "seta"):
        o = novo(f.tipo, "a", 0, 0, **campos).com_os_pontos(
            [(0.0, area.height() / escala), (area.width() / escala, 0.0)]
        )
    else:
        o = novo(f.tipo, "a", 0, 0, **campos)
        altura = area.height() / escala * (0.45 if f.tipo == "chave" else 1.0)
        o = o.com(largura=area.width() / escala, altura=altura, y=(area.height() / escala - altura) / 2)
    p.save()
    p.translate(area.topLeft())
    p.scale(escala, escala)
    veu = QColor(cor)
    veu.setAlphaF(0.16)
    for forma in resolver(o.com(espessura_pt=1.5), Contexto(Estilo())).formas:
        if forma.get("tipo") != "caminho":
            continue
        preenche = f.tipo in ("retangulo", "elipse", "poligono")
        p.setBrush(
            QBrush(cor if forma.get("fundo") else veu) if forma.get("fundo") or preenche else Qt.BrushStyle.NoBrush
        )
        caneta = QPen(cor, 1.6 / escala)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if forma.get("tracejado"):
            caneta.setDashPattern([3.0, 2.4])
        p.setPen(caneta if forma.get("cor") else Qt.PenStyle.NoPen)
        p.drawPath(caminho(forma))
    p.restore()


def _letras(p: QPainter, area: QRectF, cor: QColor, texto: str, px: int, negrito: bool, familia: str = "") -> None:
    fonte = QFont(familia) if familia else QFont(p.font())
    fonte.setPixelSize(px)
    fonte.setBold(negrito)
    p.setFont(fonte)
    p.setPen(cor)
    p.drawText(area, Qt.AlignmentFlag.AlignCenter, texto)


def _balao(p: QPainter, area: QRectF, cor: QColor, forma: str) -> None:
    corpo = area.adjusted(1, 1, -1, -area.height() * 0.3)
    bico = QPainterPath(QPointF(corpo.left() + 7, corpo.bottom() - 2))
    bico.lineTo(corpo.left() + 5, area.bottom())
    bico.lineTo(corpo.left() + 17, corpo.bottom() - 2)
    dentro = QPainterPath()
    if forma == "elipse":
        dentro.addEllipse(corpo)
    else:
        dentro.addRoundedRect(corpo, 4, 4)
    veu = QColor(cor)
    veu.setAlphaF(0.16)
    p.setPen(QPen(cor, 1.5))
    p.setBrush(veu)
    p.drawPath(dentro.united(bico))


def _caixa_de_texto(p: QPainter, area: QRectF, cor: QColor) -> None:
    p.setPen(QPen(cor, 1.4))
    p.drawRoundedRect(area.adjusted(1, 2, -1, -2), 3, 3)
    for k, parte in enumerate((0.72, 0.8, 0.5)):
        y = area.top() + area.height() * (0.32 + 0.18 * k)
        p.drawLine(QPointF(area.left() + 7, y), QPointF(area.left() + 7 + (area.width() - 14) * parte, y))


def _texto_com_seta(p: QPainter, area: QRectF, cor: QColor) -> None:
    _letras(p, area.adjusted(0, -area.height() * 0.42, -area.width() * 0.25, 0), cor, "Abc", 12, False)
    p.setPen(QPen(cor, 1.5))
    a, b = QPointF(area.center().x(), area.center().y()), area.bottomRight() - QPointF(3, 3)
    p.drawLine(a, b)
    p.drawLine(b, b - QPointF(8, 1))
    p.drawLine(b, b - QPointF(3, 7))


def _numero_de_chamada(p: QPainter, area: QRectF, cor: QColor) -> None:
    disco = QRectF(0, 0, 24, 24)
    disco.moveCenter(area.center())
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(cor)
    p.drawEllipse(disco)
    _letras(p, disco, QColor("#ffffff" if cor.lightnessF() < 0.55 else "#0b1526"), "1", 15, True)


def _legenda(p: QPainter, area: QRectF, cor: QColor) -> None:
    for k in (0, 1, 2):
        y = area.top() + 7 + k * (area.height() - 14) / 2
        p.setPen(QPen(cor, 2.2))
        p.drawLine(QPointF(area.left() + 4, y), QPointF(area.left() + 15, y))
        p.setPen(QPen(cor, 1.2))
        p.drawLine(QPointF(area.left() + 20, y), QPointF(area.right() - (4 + 6 * k), y))


def _codigo_qr(p: QPainter, area: QRectF, cor: QColor) -> None:
    from ...dados.codigo_qr import matriz

    modulos = matriz("SH")
    n = len(modulos)
    lado = area.height() / n
    p.setPen(Qt.PenStyle.NoPen)
    for i, linha in enumerate(modulos):
        for j, cheio in enumerate(linha):
            if cheio:
                p.fillRect(QRectF(area.center().x() + (j - n / 2) * lado, area.top() + i * lado, lado, lado), cor)


def _imagem(p: QPainter, area: QRectF, cor: QColor) -> None:
    quadro = area.adjusted(2, 2, -2, -2)
    p.setPen(QPen(cor, 1.5))
    p.drawRoundedRect(quadro, 3, 3)
    p.drawEllipse(QPointF(quadro.left() + 10, quadro.top() + 9), 3, 3)
    morro = QPainterPath(QPointF(quadro.left() + 3, quadro.bottom() - 4))
    for x, y in ((0.35, 0.5), (0.55, 0.75), (0.72, 0.42), (0.95, 0.85)):
        morro.lineTo(quadro.left() + quadro.width() * x, quadro.top() + quadro.height() * y)
    p.drawPath(morro)


_DESENHOS = {
    "caixa": _caixa_de_texto,
    "texto_com_seta": _texto_com_seta,
    "chamada": _numero_de_chamada,
    "legenda": _legenda,
    "qr": _codigo_qr,
    "imagem": _imagem,
}


def _pintar(p: QPainter, f: FormaPronta, area: QRectF, cor: QColor) -> None:
    if f.id in _SO_LETRAS:
        _letras(p, area, cor, *_SO_LETRAS[f.id])
    elif f.id in _DESENHOS:
        _DESENHOS[f.id](p, area, cor)
    elif f.id == "equacao":
        _letras(p, area, cor, "√x²", 18, False, "serif")
    elif f.tipo == "balao" and f.campos.get("forma") != "nenhuma":
        _balao(p, area, cor, f.campos.get("forma", ""))
    else:
        _das_formas(p, f, area.adjusted(2, 3, -2, -3), cor)


@lru_cache(maxsize=256)
def amostra(f_id: str, cor: str, razao: float) -> QPixmap:
    """A amostra da forma pronta ``f_id``, na cor e na escala da tela pedidas."""
    from ...dados.formas_prontas import pronta

    largura = round(LADO * 4 / 3)
    imagem = QImage(round(largura * razao), round(LADO * razao), QImage.Format.Format_ARGB32_Premultiplied)
    imagem.setDevicePixelRatio(razao)
    imagem.fill(Qt.GlobalColor.transparent)
    p = QPainter(imagem)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _pintar(p, pronta(f_id), QRectF(0, 0, largura, LADO), QColor(cor))
    p.end()
    return QPixmap.fromImage(imagem)


def icone_da_amostra(f_id: str, cor: str, razao: float) -> QIcon:
    return QIcon(amostra(f_id, cor, razao))


__all__ = ["amostra", "caminho", "icone_da_amostra"]
