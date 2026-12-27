"""As camadas da página das Figuras na tela (docs/plan-v1.5.md, FIG-01; docs/adr/0007).

* **O :class:`Desenhista`** mora na thread de trabalho: guarda a página viva (``dados/pagina_viva.py``) e a imagem do Qt
  de cada camada, e refaz só as que mudaram. O que ele entrega (:class:`PaginaPronta`) não muda mais: a tela o lê à
  vontade enquanto a próxima se desenha.
* **:func:`pintar`** soma as camadas na ordem da figura de **agora**, cada uma no lugar de agora: enquanto a mão arrasta,
  a camada anda, gira e estica sem desenho novo. As que não mudam ficam somadas na :class:`Pilha`: mover um objeto entre
  outros trinta pinta três imagens.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace

import numpy as np
from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QTransform

from ...dados import arrumar
from ...dados.arrumar import Quadro
from ...dados.desenho.camadas import Camada
from ...dados.figura import Figura
from ...dados.pagina_viva import PaginaViva
from ...dados.visao_de_cores import simular

PREMULTIPLICADA = QImage.Format.Format_ARGB32_Premultiplied
PARTES_GUARDADAS = 4


@dataclass(frozen=True, eq=False)
class NaTela:
    """Uma camada pronta para o Qt: onde começa (px da página), a imagem e o quadro do item quando ela foi desenhada."""

    x: int
    y: int
    imagem: QImage
    quadro: Quadro
    pixels: np.ndarray = field(repr=False)

    @classmethod
    def de(cls, camada: Camada, quadro: Quadro) -> NaTela:
        altura, largura = camada.pixels.shape[:2]
        imagem = QImage(camada.pixels.data, largura, altura, 4 * largura, QImage.Format.Format_RGBA8888)
        return cls(camada.x, camada.y, imagem.convertToFormat(PREMULTIPLICADA), quadro, camada.pixels)

    @property
    def retangulo(self) -> QRect:
        return QRect(self.x, self.y, self.imagem.width(), self.imagem.height())


@dataclass(frozen=True, eq=False)
class PaginaPronta:
    """A página desenhada: o que a tela precisa dela."""

    figura: Figura
    dpi: float
    largura: int  # px
    altura: int
    fundo: NaTela | None
    camadas: Mapping[str, NaTela]
    desenhados: Mapping[str, tuple]  # ``arrumar.quadros``
    dentro: Mapping[str, tuple | None]  # a caixa do texto de cada objeto, para o editor no lugar (mm)
    caixas: Mapping[str, tuple]
    eixos: Mapping
    elementos: list
    visao: str = "normal"

    def com_a_visao(self, visao: str) -> PaginaPronta:
        """A mesma página como ``visao`` a mostra (``dados/visao_de_cores.py``)."""
        if visao == self.visao:
            return self

        def vista(c: NaTela) -> NaTela:
            return NaTela.de(Camada(c.x, c.y, simular(c.pixels, visao)), c.quadro)

        camadas = {i: vista(c) for i, c in self.camadas.items()}
        return replace(self, visao=visao, camadas=camadas, fundo=None if self.fundo is None else vista(self.fundo))

    @property
    def cor(self) -> QColor:
        cor = QColor(self.figura.fundo or "#ffffff")
        if self.visao == "normal":
            return cor
        r, g, b, _a = simular(np.array([[[cor.red(), cor.green(), cor.blue(), 255]]], dtype=np.uint8), self.visao)[0, 0]
        return QColor(int(r), int(g), int(b))


class Desenhista:
    """A página viva e as imagens das camadas dela. Uma thread de cada vez."""

    def __init__(self, figura: Figura, vistas, dados, dpi: float):
        self.viva = PaginaViva(figura, vistas, dados, dpi)
        self._feitas: dict[str, tuple[Camada, NaTela]] = {}
        self._fundo: tuple[Camada, NaTela] | None = None

    def atualizar(self, figura: Figura, vistas=None, dados=None) -> bool:
        """Leva a página a ``figura``; ``False``: ela precisa ser desenhada de novo."""
        return self.viva.atualizar(figura, vistas, dados) is not None

    def pronta(self) -> PaginaPronta:
        viva = self.viva
        desenhados = viva.desenhados()
        quadros = arrumar.quadros(viva.figura, desenhados)
        feitas = {}
        for id_, camada in viva.camadas.items():
            antes = self._feitas.get(id_)
            igual = antes is not None and antes[0] is camada
            feitas[id_] = antes if igual else (camada, NaTela.de(camada, quadros[id_]))
        self._feitas = feitas
        if viva.fundo is None:
            self._fundo = None
        elif self._fundo is None or self._fundo[0] is not viva.fundo:
            self._fundo = (viva.fundo, NaTela.de(viva.fundo, Quadro(0, 0, 1, 1)))
        largura, altura = viva.tamanho
        return PaginaPronta(
            viva.figura,
            viva.dpi,
            largura,
            altura,
            None if self._fundo is None else self._fundo[1],
            {id_: na_tela for id_, (_c, na_tela) in feitas.items()},
            desenhados,
            {id_: r.dentro for id_, r in viva.objetos.items()},
            dict(viva.pagina.paineis),
            dict(viva.pagina.eixos),
            viva.elementos(),
        )


class Pilha:
    """As somas de camadas que não mudam, guardadas (as últimas): a chave é a identidade delas."""

    def __init__(self):
        self._partes: OrderedDict[tuple, tuple[QRect, QImage, list]] = OrderedDict()

    def __len__(self) -> int:
        return len(self._partes)

    def soma(self, camadas: list[NaTela], pagina: QRect, cor: QColor | None) -> tuple[QRect, QImage] | None:
        """As ``camadas`` numa imagem só, no retângulo dela; com ``cor``, a página inteira pintada antes."""
        r = pagina if cor is not None else QRect()
        if cor is None:
            for c in camadas:
                r = r.united(c.retangulo)
            r = r.intersected(pagina)
        if r.isEmpty():
            return None
        chave = (*(id(c) for c in camadas), None if cor is None else cor.rgba(), pagina.width(), pagina.height())
        if chave in self._partes:
            self._partes.move_to_end(chave)
        else:
            imagem = QImage(r.size(), PREMULTIPLICADA)
            imagem.fill(cor if cor is not None else 0)
            p = QPainter(imagem)
            for c in camadas:
                p.drawImage(c.x - r.x(), c.y - r.y(), c.imagem)
            p.end()
            self._partes[chave] = (r, imagem, camadas)  # as camadas seguradas: o id delas não se repete
            while len(self._partes) > PARTES_GUARDADAS:
                self._partes.popitem(last=False)
        return self._partes[chave][:2]


def _transformacao(de: Quadro, para: Quadro, por_mm: float) -> QTransform:
    """Do lugar em que a camada foi desenhada ao de agora: anda, gira e estica em volta do meio."""
    (x0, y0), (x1, y1) = de.centro, para.centro
    sx = para.largura / de.largura if de.largura > 1e-9 else 1.0
    sy = para.altura / de.altura if de.altura > 1e-9 else 1.0
    if abs(sx - 1) < 1e-6 and abs(sy - 1) < 1e-6 and abs(para.giro - de.giro) < 1e-6:
        return QTransform.fromTranslate(round((x1 - x0) * por_mm), round((y1 - y0) * por_mm))  # nítida
    t = QTransform()
    t.translate(x1 * por_mm, y1 * por_mm)
    t.rotate(-para.giro)
    t.scale(sx, sy)
    t.rotate(de.giro)
    t.translate(-x0 * por_mm, -y0 * por_mm)
    return t


def pintar(
    p: QPainter,
    pronta: PaginaPronta,
    figura: Figura,
    quadros: Mapping[str, Quadro],
    pilha: Pilha,
    vivos: Collection[str] = (),
    emprestadas: Mapping[str, str] | None = None,
    menos: Collection[str] = (),
) -> None:
    """A ``figura`` de agora com as camadas da página ``pronta``, em pixels dela. ``vivos``: os itens que estão mudando
    (não entram nas somas guardadas); ``emprestadas``: uma cópia ainda sem desenho usa a camada da original; ``menos``: os
    que não aparecem (o texto aberto no editor)."""
    emprestadas = emprestadas or {}
    por_mm = pronta.dpi / 25.4
    itens: list[tuple[NaTela, QTransform | None]] = []
    ocultos = {i.id for i in (*figura.paineis, *figura.objetos) if i.oculto} | set(menos)
    primeiro, ultimo = None, None
    for id_ in figura.em_camadas():
        camada = pronta.camadas.get(id_) or pronta.camadas.get(emprestadas.get(id_, ""))
        if camada is None or id_ in ocultos:
            continue
        transformacao = _transformacao(camada.quadro, quadros[id_], por_mm)
        parada = transformacao.isIdentity()
        if not parada or id_ in vivos:
            primeiro = len(itens) if primeiro is None else primeiro
            ultimo = len(itens)
        itens.append((camada, None if parada else transformacao))
    pagina = QRect(0, 0, pronta.largura, pronta.altura)
    fundo = [pronta.fundo] if pronta.fundo is not None else []
    embaixo = itens if primeiro is None else itens[:primeiro]
    soma = pilha.soma([*fundo, *(c for c, _t in embaixo)], pagina, pronta.cor)
    if soma is not None:
        p.drawImage(soma[0].topLeft(), soma[1])
    if primeiro is None or ultimo is None:
        return
    p.save()
    p.setClipRect(QRectF(pagina), Qt.ClipOperation.IntersectClip)
    for camada, transformacao in itens[primeiro : ultimo + 1]:
        if transformacao is None:
            p.drawImage(camada.x, camada.y, camada.imagem)
            continue
        p.save()
        p.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform, transformacao.type() != QTransform.TransformationType.TxTranslate
        )
        p.setTransform(transformacao, True)
        p.drawImage(camada.x, camada.y, camada.imagem)
        p.restore()
    p.restore()
    if (soma := pilha.soma([c for c, _t in itens[ultimo + 1 :]], pagina, None)) is not None:
        p.drawImage(soma[0].topLeft(), soma[1])


__all__ = ["Desenhista", "NaTela", "PaginaPronta", "Pilha", "pintar"]
