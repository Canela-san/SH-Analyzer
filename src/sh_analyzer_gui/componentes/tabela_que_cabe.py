"""Uma tabela em que nada sai cortado (DEF-11 do docs/plan-v1.5.md): cada coluna tem a largura que o texto dela pede, e as
**elásticas** (o nome do traço) cedem: o que não cabe nelas quebra a linha. A da **explicação** cede antes delas e, sem lugar
nem para o mínimo, some: o texto dela fica na dica de cada linha. Um número nunca sai cortado: quando nem assim cabe, a tabela
rola de lado.

As larguras são medidas uma vez por preenchimento (:meth:`TabelaQueCabe.arranjar`) e repartidas a cada mudança de tamanho. Com
o ``ResizeToContents``, o Qt mede a coluna inteira a cada célula escrita (36 ms para 8 traços)."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

MINIMO_DA_ELASTICA = 130
MARGEM = 12
"""O que a célula põe em volta do texto, com um respiro."""
PASSO = 4
FOLGA = 24
"""Uma coluna só encolhe quando sobra mais que isto: com os números mudando ao vivo, ela não treme."""
LINHAS_MEDIDAS = 200
"""As linhas olhadas (e com a altura própria): uma lista de milhares de eventos segue as primeiras."""


class TabelaQueCabe(QTableWidget):
    """A ``QTableWidget`` com as colunas arranjadas: chame :meth:`arranjar` depois de preencher. ``elasticas``: as colunas
    que cedem (-1: a última), até ``minimo`` px. ``explicacao``: a coluna que pode sumir. ``por_igual``: o espaço que sobra é
    de todas, e não só das que cedem."""

    def __init__(
        self,
        linhas: int,
        colunas: int,
        *,
        elasticas: tuple[int, ...] = (0,),
        explicacao: int | None = None,
        minimo: int = MINIMO_DA_ELASTICA,
        por_igual: bool = False,
        parent=None,
    ):
        self._pedidas: list[int] = []  # antes do Qt: ele já manda um changeEvent durante a construção
        super().__init__(linhas, colunas, parent)
        self._elasticas, self._minimo, self._por_igual = elasticas, minimo, por_igual
        self.explicacao = explicacao
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.horizontalHeader().setMinimumSectionSize(24)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        if len(self._pedidas) != self.columnCount():  # ainda sem um preenchimento
            self._pedidas = self._pedir()
        self._repartir()

    def changeEvent(self, evento) -> None:
        super().changeEvent(evento)
        if evento.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange) and self._pedidas:
            self._pedidas = []
            self.arranjar()

    def arranjar(self) -> None:
        """Mede os textos e reparte a largura entre as colunas."""
        self._pedidas = self._pedir()
        self._repartir()

    def _do_icone(self, item: QTableWidgetItem) -> int:
        return 0 if item.icon().isNull() else max(20, self.iconSize().width() + 4)

    def _do_titulo(self, coluna: int) -> int:
        cabecalho = self.horizontalHeader()
        return 0 if cabecalho.isHidden() else cabecalho.sectionSizeHint(coluna)

    def _pedir(self) -> list[int]:
        """O que cada coluna pede para mostrar cada texto numa linha só."""
        metrica = self.fontMetrics()
        pedidas = []
        for c in range(self.columnCount()):
            if self.isColumnHidden(c) and c != self.explicacao:
                pedidas.append(0)
                continue
            maior = self._do_titulo(c)
            for linha in range(min(self.rowCount(), LINHAS_MEDIDAS)):
                item = self.item(linha, c)
                if item is not None:
                    maior = max(maior, metrica.horizontalAdvance(item.text()) + MARGEM + self._do_icone(item))
            maior = -(-maior // PASSO) * PASSO
            antes = self._pedidas[c] if len(self._pedidas) == self.columnCount() else 0
            pedidas.append(antes if maior <= antes <= maior + FOLGA else maior)
        return pedidas

    def _repartir(self) -> None:
        n = self.columnCount()
        if len(self._pedidas) != n or not n:
            return
        elasticas = sorted({c % n for c in self._elasticas})
        larguras, livre = list(self._pedidas), self.viewport().width()
        if self.explicacao is not None:
            precisa = sum(larguras) - larguras[self.explicacao] + self._menor(self.explicacao)
            escondida = self.isColumnHidden(self.explicacao)
            # Só volta com folga: sem ela, a barra de rolagem que aparece e some faria a coluna piscar.
            esconder = livre < precisa + (FOLGA if escondida else 0)
            if esconder != escondida:
                self.setColumnHidden(self.explicacao, esconder)
            if esconder:
                larguras[self.explicacao] = 0
            else:
                elasticas = [self.explicacao]
        sobra = livre - sum(larguras)
        if sobra < 0:  # cada elástica com o mínimo dela, e o que ainda houver na proporção do que lhe falta
            minimos = {c: self._menor(c) for c in elasticas}
            faltam = {c: larguras[c] - minimos[c] for c in elasticas}
            resto, total = max(0, sobra + sum(faltam.values())), max(1, sum(faltam.values()))
            for c in elasticas:
                larguras[c] = minimos[c] + resto * faltam[c] // total
        else:
            ganham = [c for c in (range(n) if self._por_igual else elasticas) if not self.isColumnHidden(c)]
            for k, c in enumerate(ganham):
                larguras[c] += sobra // len(ganham) + (k < sobra % len(ganham))
        for c, largura in enumerate(larguras):
            if largura and self.columnWidth(c) != largura:
                self.setColumnWidth(c, largura)
        self._quebrar({c: larguras[c] - MARGEM for c in elasticas if larguras[c] < self._pedidas[c]})

    def _menor(self, coluna: int) -> int:
        """O mínimo de uma coluna que cede: o título dela cabe sempre."""
        return min(max(self._minimo, self._do_titulo(coluna)), self._pedidas[coluna])

    def _quebrar(self, estreitas: dict[int, int]) -> None:
        """A altura de cada linha: a do texto mais alto das colunas ``estreitas`` (a coluna: a largura do texto)."""
        metrica, padrao = self.fontMetrics(), self.verticalHeader().defaultSectionSize()
        respiro = max(6, padrao - metrica.height() - 8)
        for linha in range(min(self.rowCount(), LINHAS_MEDIDAS)):
            altura = padrao
            for c, largura in estreitas.items():
                item = self.item(linha, c)
                if item is None:
                    continue
                largura -= self._do_icone(item)
                if metrica.horizontalAdvance(item.text()) <= largura:
                    continue
                quadro = metrica.boundingRect(QRect(0, 0, largura, 10_000), int(Qt.TextFlag.TextWordWrap), item.text())
                if quadro.height() > metrica.lineSpacing() * 1.5:
                    altura = max(altura, quadro.height() + respiro)
            if self.rowHeight(linha) != altura:
                self.setRowHeight(linha, altura)
