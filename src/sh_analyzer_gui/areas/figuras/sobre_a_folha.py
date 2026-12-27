"""O que fica por cima da folha das Figuras: o contorno e as alças da escolha, as guias, os vãos iguais, o laço e a medida
do gesto (docs/plan-v1.5.md, FIG-04 e ANG-02). Só pinta: o mouse é da folha (``folha.py``), e as contas, da mão
(``mao.py``). Cobre também a margem em volta da página, para a alça de um objeto encostado na borda aparecer inteira."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ...componentes.numeros import decimal
from ...dados.arrumar import Quadro
from ...dados.objetos_da_pagina import ABERTOS, Objeto
from ...tema.aplicar import aparencia
from .folha import Folha
from .mao import Alca, Gesto

LADO_DA_ALCA = 8.0
RAIO_DO_GIRO = 5.0
FOLGA_DA_MEDIDA = QPointF(14.0, 18.0)
BRANCO = "#ffffff"


class SobreAFolha(QWidget):
    def __init__(self, folha: Folha, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("sobre_a_folha")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.folha = folha
        folha.pintou.connect(self.update)

    # ------------------------------------------------------------------ pintar

    def paintEvent(self, _evento) -> None:
        folha, mao = self.folha, self.folha.mao
        if folha.pronta is None or mao.figura is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(QPointF(folha.pos()))
        acento = QColor(aparencia().tema.acento)
        quadros = mao.quadros()
        if folha.modo_dos_dados:
            self._pintar_os_dados(p, acento)
        if mao.sobre and mao.sobre in quadros and mao.sobre not in mao.selecao:
            p.setPen(QPen(acento, 1.0))
            self._contornar(p, mao.sobre, quadros[mao.sobre])
        for id_ in mao.selecao:
            if id_ in quadros and id_ != folha.em_edicao:
                item = mao.figura.item(id_)
                travado = item is not None and item.travado
                p.setPen(QPen(acento, 1.2, Qt.PenStyle.DotLine if travado else Qt.PenStyle.SolidLine))
                self._contornar(p, id_, quadros[id_])
        if len(mao.selecao) > 1 and (q := mao.caixa_da_selecao()) is not None:
            p.setPen(QPen(acento, 1.0, Qt.PenStyle.DashLine))
            self._poligono(p, q)
        if not folha.em_edicao:
            self._pintar_as_alcas(p, acento, mao.alcas())
        if mao.gesto is not None:
            self._pintar_o_gesto(p, acento, mao.gesto)
        p.end()

    def _poligono(self, p: QPainter, q: Quadro) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(QPolygonF([self.folha.mao.px(c) for c in q.cantos]))

    def _contornar(self, p: QPainter, id_: str, q: Quadro) -> None:
        """A caixa do item, girada com ele; uma linha não tem caixa: as alças dela bastam."""
        item = self.folha.mao.figura.item(id_) if self.folha.mao.figura is not None else None
        if isinstance(item, Objeto) and item.tipo in ABERTOS:
            if id_ == self.folha.mao.sobre:
                self._poligono(p, q)
            return
        self._poligono(p, q)

    def _pintar_as_alcas(self, p: QPainter, acento: QColor, alcas: list[Alca]) -> None:
        q = self.folha.mao.caixa_da_selecao()
        p.setPen(QPen(acento, 1.4))
        p.setBrush(QColor(BRANCO))
        for a in reversed(alcas):
            if a.tipo == "giro" and q is not None:
                p.drawLine(self.folha.mao.px(q.alca((0, -1))), a.onde)
            if a.tipo in ("canto", "lado"):
                p.save()
                p.translate(a.onde)
                p.rotate(-(q.giro if q is not None else 0.0))
                meio = LADO_DA_ALCA / 2
                p.drawRoundedRect(QRectF(-meio, -meio, LADO_DA_ALCA, LADO_DA_ALCA), 1.5, 1.5)
                p.restore()
            elif a.tipo == "alvo":
                p.save()
                p.setBrush(QColor(aparencia().tema.destaque))
                p.drawEllipse(a.onde, RAIO_DO_GIRO, RAIO_DO_GIRO)
                p.restore()
            else:
                p.drawEllipse(a.onde, RAIO_DO_GIRO, RAIO_DO_GIRO)

    def _pintar_os_dados(self, p: QPainter, acento: QColor) -> None:
        """O painel em que arrastar anda com os limites, com a dica de como sair."""
        area = self.folha.area_dos_dados(self.folha.modo_dos_dados)
        if area is None:
            return
        p.setPen(QPen(acento, 2.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(area.adjusted(-2, -2, 2, 2))
        texto = self.tr("Nos dados: arraste para andar, Ctrl e a roda para ampliar, Esc para sair")
        self._etiqueta(p, texto, area.topLeft() + QPointF(-2, -26), acento, QColor(aparencia().tema.acento_texto))

    def _pintar_o_gesto(self, p: QPainter, acento: QColor, g: Gesto) -> None:
        if g.tipo == "laco":
            if g.andou:
                fundo = QColor(acento)
                fundo.setAlphaF(0.10)
                p.setPen(QPen(acento, 1.0))
                p.setBrush(fundo)
                p.drawRect(QRectF(g.de, g.ate).normalized())
            return
        self._pintar_as_guias(p, g)
        if g.medida and (g.andou or g.tipo == "pontos"):
            self._etiqueta(p, g.medida, g.ate + FOLGA_DA_MEDIDA, acento, QColor(aparencia().tema.acento_texto))

    def _pintar_as_guias(self, p: QPainter, g: Gesto) -> None:
        por_mm = self.folha.por_mm
        cor = QColor(aparencia().tema.destaque)
        p.setPen(QPen(cor, 1.0))
        for guia in g.encaixe.guias:
            v, de, ate = guia.valor * por_mm, guia.de * por_mm - 6, guia.ate * por_mm + 6
            p.drawLine(*((QPointF(v, de), QPointF(v, ate)) if guia.eixo == "x" else (QPointF(de, v), QPointF(ate, v))))
        for vao in g.encaixe.vaos:
            de, ate, em = vao.de * por_mm, vao.ate * por_mm, vao.em * por_mm
            deitado = vao.eixo == "x"
            p.drawLine(*((QPointF(de, em), QPointF(ate, em)) if deitado else (QPointF(em, de), QPointF(em, ate))))
            for ponta in (de, ate):
                a, b = (QPointF(ponta, em - 4), QPointF(ponta, em + 4)) if deitado else (QPointF(em - 4, ponta), QPointF(em + 4, ponta))  # fmt: skip
                p.drawLine(a, b)
            meio = QPointF((de + ate) / 2, em - 20) if deitado else QPointF(em + 6, (de + ate) / 2 - 9)
            texto = decimal(f"{vao.tamanho:.1f}")
            self._etiqueta(p, texto, meio, cor, QColor(aparencia().tema.destaque_texto), no_meio=deitado)

    def _etiqueta(
        self, p: QPainter, texto: str, onde: QPointF, fundo: QColor, cor: QColor, no_meio: bool = False
    ) -> None:
        fonte = QFont(self.font())
        fonte.setPixelSize(11)
        p.save()
        p.setFont(fonte)
        r = QRectF(p.fontMetrics().boundingRect(texto)).adjusted(-6, -3, 6, 3)
        r.moveTopLeft(onde - QPointF(r.width() / 2 if no_meio else 0.0, 0.0))
        # A etiqueta fica à vista, mesmo com o gesto na borda.
        fora = QRectF(self.rect()).translated(-QPointF(self.folha.pos()))
        r.moveLeft(min(max(r.left(), fora.left() + 2), fora.right() - r.width() - 2))
        r.moveTop(min(max(r.top(), fora.top() + 2), fora.bottom() - r.height() - 2))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fundo)
        p.drawRoundedRect(r, 4, 4)
        p.setPen(cor)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, texto)
        p.restore()


__all__ = ["SobreAFolha"]
