"""Um quadro, uma pintura (DES-06): o que uma mudança da vista pede é feito logo **antes** de o gráfico ser pintado.

O PyQtGraph guarda a mudança de escala e só a aplica dentro da pintura (``ViewBox.prepareForPaint``). Aplicá-la move os
itens, o Qt vê a cena mudada e pinta tudo de novo: cada passo de um arrasto ou de um zoom custava **duas** pinturas
de cada gráfico, e a primeira ainda saía com a consulta do traço na janela de antes. Aqui, a mudança pede um evento de
prioridade alta, que o Qt entrega antes do aviso da cena (é ele que pinta, na hora): primeiro a escala de cada caixa,
depois a consulta de cada traço, e então uma pintura só, já certa.

Vários passos no mesmo ciclo (a roda do mouse depressa) fazem a conta uma vez.
"""

from __future__ import annotations

from typing import Any

import pyqtgraph as pg
from PySide6.QtCore import QCoreApplication, QEvent, QObject, Qt
from shiboken6 import isValid


class _AntesDaPintura(QObject):
    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._caixas: dict[int, Any] = {}
        self._tracos: dict[int, Any] = {}

    def customEvent(self, _evento: QEvent) -> None:
        self.fazer()

    def _guardar(self, fila: dict[int, Any], item) -> None:
        if not self._caixas and not self._tracos:
            QCoreApplication.postEvent(self, QEvent(QEvent.Type.User), Qt.EventPriority.HighEventPriority.value)
        fila[id(item)] = item

    def caixa(self, caixa: pg.ViewBox) -> None:
        self._guardar(self._caixas, caixa)

    def traco(self, traco) -> None:
        self._guardar(self._tracos, traco)

    def fazer(self) -> None:
        while self._caixas:  # aplicar a escala de uma caixa pode mexer numa ligada a ela, e suja os traços
            _, caixa = self._caixas.popitem()
            if isValid(caixa):
                caixa.updateMatrix()
        tracos, self._tracos = self._tracos, {}
        for traco in tracos.values():
            if isValid(traco):
                traco.recalcular()


_fila: _AntesDaPintura | None = None


def _da_aplicacao() -> _AntesDaPintura:
    global _fila
    if _fila is None or not isValid(_fila):
        _fila = _AntesDaPintura(QCoreApplication.instance())
    return _fila


def consultar_antes_de_pintar(traco) -> None:
    """``traco.recalcular()`` antes da próxima pintura, uma vez só por mais que se peça."""
    _da_aplicacao().traco(traco)


def ajustar_antes_de_pintar(caixa: pg.ViewBox) -> None:
    """A escala nova de ``caixa`` aplicada aos itens dela antes da próxima pintura."""
    _da_aplicacao().caixa(caixa)
