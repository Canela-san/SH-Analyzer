"""O texto de um objeto editado em cima dele, na página (docs/plan-v1.5.md, FIG-03 e FIG-05): com as letras no tamanho em
que elas saem, a linha quebrando na largura da caixa e os estilos misturados (negrito, itálico, cor, sobrescrito).

Ctrl+Enter ou um clique fora grava; Esc desiste. Na equação e no código QR o texto não é o que se vê: o editor abre
embaixo do objeto, que acompanha o que se escreve.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEvent, QSizeF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontDatabase,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import QFrame, QTextEdit, QWidget

from ...dados.arrumar import Quadro
from ...dados.desenho.texto_da_pagina import MENOR
from ...dados.objetos_da_pagina import Objeto, Trecho, juntar_trechos

PT_EM_MM = 25.4 / 72
SO_O_CODIGO = ("equacao", "qr")
"""Os tipos em que o texto escrito não é o que aparece na página."""
PAPEL_DA_POSICAO = int(QTextCharFormat.Property.UserProperty) + 1
"""O sobrescrito e o subscrito, guardados no formato: o alinhamento vertical do Qt também muda o tamanho."""
ALINHAMENTO = {
    "esquerda": Qt.AlignmentFlag.AlignLeft,
    "centro": Qt.AlignmentFlag.AlignHCenter,
    "direita": Qt.AlignmentFlag.AlignRight,
}
_DO_QT = {"DejaVu Sans": "DejaVu Sans", "Inter": "Inter"}


def familia_do_qt(familia: str) -> str:
    """A letra das figuras no Qt; a STIX vem dentro do Matplotlib, e entra na primeira vez."""
    if familia in _DO_QT:
        return _DO_QT[familia]
    import matplotlib

    achadas = [
        nome
        for arquivo in ("STIXGeneral", "STIXGeneralBol", "STIXGeneralItalic", "STIXGeneralBolIta")
        for nome in QFontDatabase.applicationFontFamilies(
            QFontDatabase.addApplicationFont(str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / f"{arquivo}.ttf"))
        )
    ]
    _DO_QT[familia] = achadas[0] if achadas else "serif"
    return _DO_QT[familia]


class EditorDeTexto(QTextEdit):
    """``terminou(trechos)``: gravou (``None``: desistiu). ``textoMudou(trechos)``: cada letra, para a prévia da equação."""

    terminou = Signal(object)
    textoMudou = Signal(object)

    def __init__(self, folha: QWidget, o: Objeto, q: Quadro, por_mm: float, familia: str, letra_pt: float):
        super().__init__(folha)
        self.setObjectName("editor_de_texto")
        self.objeto, self.por_mm, self.letra_pt = o, por_mm, o.tamanho_pt or letra_pt
        self.quadro, self.codigo, self._fechado = q, o.tipo in SO_O_CODIGO, False
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptRichText(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.setViewportMargins(4, 2, 4, 2)
        self.base = QTextCharFormat()
        if self.codigo:
            self.base.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
            self.setToolTip(self.tr("Ctrl+Enter ou um clique fora grava; Esc desiste"))
        else:
            fonte = QFont(familia_do_qt(o.familia or familia))
            fonte.setPixelSize(max(1, round(self._px(self.letra_pt))))
            fonte.setBold(o.negrito)
            fonte.setItalic(o.italico)
            self.base.setFont(fonte)
            self.base.setForeground(QBrush(QColor(o.cor_do_texto)))
            fundo = o.fundo or "#ffffff"
            self.setStyleSheet(f"QTextEdit#editor_de_texto {{ background: {fundo}; color: {o.cor_do_texto}; }}")
        self._encher(o.trechos)
        quebra = bool(o.largura) and not self.codigo
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth if quebra else QTextEdit.LineWrapMode.NoWrap)
        self.setWordWrapMode(QTextOption.WrapMode.WordWrap if quebra else QTextOption.WrapMode.NoWrap)
        self.document().contentsChanged.connect(self._mudou)
        self._ajustar()
        self.show()
        self.selectAll()
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def _px(self, pt: float) -> float:
        return pt * PT_EM_MM * self.por_mm

    # ------------------------------------------------------------------ os trechos

    def _formato(self, t: Trecho) -> QTextCharFormat:
        f = QTextCharFormat(self.base)
        if t.negrito is not None:
            f.setFontWeight(QFont.Weight.Bold if t.negrito else QFont.Weight.Normal)
        if t.italico is not None:
            f.setFontItalic(t.italico)
        if t.cor:
            f.setForeground(QBrush(QColor(t.cor)))
        self._no_tamanho(f, t.tamanho_pt or self.letra_pt, t.posicao)
        return f

    def _no_tamanho(self, f: QTextCharFormat, pt: float, posicao: str) -> None:
        f.setProperty(PAPEL_DA_POSICAO, posicao)
        f.setProperty(PAPEL_DA_POSICAO + 1, float(pt))
        fonte = f.font()
        fonte.setPixelSize(max(1, round(self._px(pt * (MENOR if posicao else 1.0)))))
        f.setFont(fonte, QTextCharFormat.FontPropertiesInheritanceBehavior.FontPropertiesSpecifiedOnly)
        f.setBaselineOffset({"sobre": 45.0, "sub": -18.0}.get(posicao, 0.0))

    def _encher(self, trechos: tuple[Trecho, ...]) -> None:
        cursor = self.textCursor()
        bloco = QTextBlockFormat()
        if not self.codigo:
            bloco.setAlignment(ALINHAMENTO[self.objeto.alinhamento])
            altura = self.objeto.entrelinha * self._px(self.letra_pt)
            bloco.setLineHeight(altura, int(QTextBlockFormat.LineHeightTypes.MinimumHeight.value))
        cursor.setBlockFormat(bloco)
        self.setCurrentCharFormat(self.base)
        for t in trechos:
            cursor.insertText(t.texto, self.base if self.codigo else self._formato(t))

    def trechos(self) -> tuple[Trecho, ...]:
        """O texto como está, em trechos: só o que difere do estilo do objeto."""
        saida: list[Trecho] = []
        bloco = self.document().begin()
        while bloco.isValid():
            if bloco.blockNumber():
                saida.append(self._quebra(bloco.charFormat(), saida[-1] if saida else Trecho("")))
            pedacos = bloco.begin()
            while not pedacos.atEnd():
                pedaco = pedacos.fragment()
                if pedaco.isValid():
                    texto = pedaco.text().replace("\u2028", "\n")
                    saida.append(Trecho(texto) if self.codigo else self._trecho(texto, pedaco.charFormat()))
                pedacos += 1
            bloco = bloco.next()
        return juntar_trechos(saida)

    def _quebra(self, f: QTextCharFormat, antes: Trecho) -> Trecho:
        """A quebra de linha: com o estilo com que ela foi escrita ou, sem ele, o da linha que acaba."""
        if self.codigo or not f.hasProperty(PAPEL_DA_POSICAO + 1):
            return replace(antes, texto="\n")
        return self._trecho("\n", f)

    def _trecho(self, texto: str, f: QTextCharFormat) -> Trecho:
        o = self.objeto
        negrito, italico = f.fontWeight() >= QFont.Weight.DemiBold, f.fontItalic()
        cor = f.foreground().color().name() if f.foreground().style() != Qt.BrushStyle.NoBrush else o.cor_do_texto
        tamanho = float(f.property(PAPEL_DA_POSICAO + 1) or self.letra_pt)
        return Trecho(
            texto,
            None if negrito == o.negrito else negrito,
            None if italico == o.italico else italico,
            "" if cor == o.cor_do_texto else cor,
            0.0 if abs(tamanho - self.letra_pt) < 1e-6 else tamanho,
            str(f.property(PAPEL_DA_POSICAO) or ""),
        )

    # ------------------------------------------------------------------ o estilo da seleção

    def mudar_o_estilo(self, funcao: Callable[[QTextCharFormat], None]) -> None:
        """``funcao(formato)`` em cada pedaço da seleção (sem seleção, no que se escrever dali em diante)."""
        cursor = self.textCursor()
        if not cursor.hasSelection():
            f = self.currentCharFormat()
            funcao(f)
            self.setCurrentCharFormat(f)
            return
        inicio, fim = cursor.selectionStart(), cursor.selectionEnd()
        cursor.beginEditBlock()
        for p in range(inicio, fim):
            um = QTextCursor(self.document())
            um.setPosition(p)
            um.setPosition(p + 1, QTextCursor.MoveMode.KeepAnchor)
            f = um.charFormat()
            funcao(f)
            um.setCharFormat(f)
        cursor.endEditBlock()

    def alternar(self, o_que: str) -> None:
        """Liga ou desliga na seleção: ``negrito``, ``italico``, ``sobre`` ou ``sub``."""
        agora = self.currentCharFormat()
        if o_que == "negrito":
            peso = QFont.Weight.Normal if agora.fontWeight() >= QFont.Weight.DemiBold else QFont.Weight.Bold
            self.mudar_o_estilo(lambda f: f.setFontWeight(peso))
        elif o_que == "italico":
            inclinado = not agora.fontItalic()
            self.mudar_o_estilo(lambda f: f.setFontItalic(inclinado))
        else:
            posicao = "" if agora.property(PAPEL_DA_POSICAO) == o_que else o_que
            self.mudar_o_estilo(
                lambda f: self._no_tamanho(f, float(f.property(PAPEL_DA_POSICAO + 1) or self.letra_pt), posicao)
            )

    def pintar(self, cor: str) -> None:
        self.mudar_o_estilo(lambda f: f.setForeground(QBrush(QColor(cor))))

    # ------------------------------------------------------------------ o tamanho e o lugar

    def _mudou(self) -> None:
        self._ajustar()
        self.textoMudou.emit(self.trechos())

    def _ajustar(self) -> None:
        """A caixa do editor em volta do texto, no lugar em que ele sai na página."""
        o, q, folha = self.objeto, self.quadro, self.parentWidget()
        doc, k = self.document(), self.por_mm
        folga_x, folga_y = 8 + 2, 4
        if self.codigo:
            doc.setTextWidth(-1)
            largura, altura = max(doc.idealWidth() + 24, 220.0), doc.size().height()
            x, y = q.x * k, (q.y + q.altura) * k + 8
            if folha is not None and y + altura + folga_y > folha.height():
                y = max(q.y * k - altura - folga_y - 8, 0.0)
        else:
            margem = o.margem_mm * k
            dentro = max(o.largura * k - 2 * margem, 8.0) if o.largura else 0.0
            doc.setTextWidth(dentro if dentro else -1)
            largura = dentro or max(doc.idealWidth(), self._px(self.letra_pt))
            if not dentro and self.objeto.alinhamento != "esquerda":
                doc.setTextWidth(largura)
            altura = doc.size().height()
            cx, cy = q.centro
            parte = {"esquerda": 0.0, "centro": 0.5, "direita": 1.0}[o.alinhamento]
            x = (q.x + parte * q.largura) * k - parte * largura + (margem if not parte else 0.0)
            y = cy * k - altura / 2 if o.vertical == "meio" else q.y * k + margem
            if o.vertical == "baixo":
                y = (q.y + q.altura) * k - margem - altura
            if q.giro:  # o editor não gira: abre no meio do objeto
                x, y = cx * k - largura / 2, cy * k - altura / 2
        tamanho = QSizeF(largura + folga_x, altura + folga_y).toSize()
        if folha is not None:
            x = min(max(x - 4, 0.0), max(folha.width() - tamanho.width(), 0))
        self.setGeometry(round(x), round(max(y - 2, 0.0)), tamanho.width(), tamanho.height())

    # ------------------------------------------------------------------ acabar

    def gravar(self) -> None:
        if not self._fechado:
            self._fechado = True
            self.terminou.emit(self.trechos())
            self.deleteLater()

    def desistir(self) -> None:
        if not self._fechado:
            self._fechado = True
            self.terminou.emit(None)
            self.deleteLater()

    def keyPressEvent(self, evento) -> None:
        tecla, ctrl = evento.key(), evento.modifiers() & Qt.KeyboardModifier.ControlModifier
        if tecla == Qt.Key.Key_Escape:
            self.desistir()
        elif tecla in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (ctrl or self.codigo):
            self.gravar()
        elif ctrl and tecla in (Qt.Key.Key_B, Qt.Key.Key_I) and not self.codigo:
            self.alternar("negrito" if tecla == Qt.Key.Key_B else "italico")
        else:
            super().keyPressEvent(evento)

    def event(self, evento) -> bool:
        # As teclas daqui não são os atalhos da janela (o Ctrl+B, o Ctrl+I, o Esc, o Delete).
        if evento.type() == QEvent.Type.ShortcutOverride and (
            evento.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Delete, Qt.Key.Key_Return, Qt.Key.Key_Enter)
            or evento.modifiers() & Qt.KeyboardModifier.ControlModifier
        ):
            evento.accept()
            return True
        return super().event(evento)

    def focusOutEvent(self, evento) -> None:
        super().focusOutEvent(evento)
        if evento.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.gravar()


__all__ = ["EditorDeTexto", "familia_do_qt"]
