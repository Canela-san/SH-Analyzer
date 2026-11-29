"""As páginas escondidas fora da troca de tema (docs/gui-melhorias.md, seção 7).

A troca de tema tira o QSS da aplicação e põe o novo (``aplicar.py``). O Qt então repole cada widget polido e manda
o ``StyleChange`` a todos, escondidos ou não: com as Figuras e a Aquisição montadas (1 900 dos 2 500 widgets, numa
página da pilha que ninguém está vendo), a troca levava ~0,5 s, e sem elas ~0,26 s.

As pilhas acompanhadas (:meth:`PaginasAdormecidas.acompanhar`: a das áreas da janela, a das seções da Aquisição)
deixam as páginas escondidas de fora da troca:

* **durante a troca,** cada widget de uma página escondida perde a marca de polido (``WA_WState_Polished``: o Qt não
  o repole) e ganha a de estilo próprio (``WA_SetStyle``: o Qt não lhe manda o ``StyleChange``); a segunda volta ao
  que era logo depois;
* **quando a página aparece** (o ``currentChanged`` da pilha), os widgets dela são repolidos no tema de agora, com o
  ``StyleChange``: o custo sai uma vez, na primeira visita depois da troca.

Uma página escondida não é pintada: o estilo velho dela não aparece em lugar nenhum.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QStackedWidget, QWidget
from shiboken6 import isValid

POLIDO = Qt.WidgetAttribute.WA_WState_Polished
ESTILO_PROPRIO = Qt.WidgetAttribute.WA_SetStyle


class PaginasAdormecidas(QObject):
    """As pilhas cujas páginas escondidas ficam de fora da troca de tema, e o que falta repolir em cada página."""

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._pilhas: list[QStackedWidget] = []
        self._por_repolir: dict[int, tuple[QWidget, list[QWidget]]] = {}

    def acompanhar(self, pilha: QStackedWidget) -> None:
        if any(p is pilha for p in self._pilhas):
            return
        self._pilhas.append(pilha)
        pilha.currentChanged.connect(self._mudou_de_pagina)

    def esperando(self, pagina: QWidget) -> bool:
        """Se ``pagina`` ainda espera a repolida (os testes conferem)."""
        entrada = self._por_repolir.get(id(pagina))
        return entrada is not None and entrada[0] is pagina

    @contextmanager
    def durante_a_troca(self) -> Iterator[None]:
        """Em volta do ``setStyleSheet`` da aplicação: as páginas escondidas ficam de fora."""
        marcados = [w for w in self._adormecer() if not w.testAttribute(ESTILO_PROPRIO)]
        for w in marcados:
            w.setAttribute(ESTILO_PROPRIO, True)
        try:
            yield
        finally:
            for w in marcados:
                if isValid(w):
                    w.setAttribute(ESTILO_PROPRIO, False)

    def _adormecer(self) -> list[QWidget]:
        """Os widgets das páginas escondidas (sem repetir os das pilhas de dentro), sem a marca de polido; os que a
        tinham ficam anotados na página, para a repolida."""
        self._pilhas = [p for p in self._pilhas if isValid(p)]
        vistos: set[int] = set()
        dormentes: list[QWidget] = []
        for pilha in self._pilhas:
            atual = pilha.currentWidget()
            for i in range(pilha.count()):
                pagina = pilha.widget(i)
                if pagina is None or pagina is atual or id(pagina) in vistos:
                    continue
                widgets = [pagina, *pagina.findChildren(QWidget)]          # os pais antes dos filhos
                polidos = [w for w in widgets if w.testAttribute(POLIDO)]
                for w in polidos:
                    w.setAttribute(POLIDO, False)
                if polidos:
                    entrada = self._por_repolir.get(id(pagina))
                    if entrada is None or entrada[0] is not pagina:
                        entrada = self._por_repolir[id(pagina)] = (pagina, [])
                    entrada[1].extend(polidos)
                for w in widgets:
                    if id(w) not in vistos:
                        vistos.add(id(w))
                        dormentes.append(w)
        return dormentes

    def _mudou_de_pagina(self, indice: int) -> None:
        pilha = self.sender()
        if isinstance(pilha, QStackedWidget) and isValid(pilha):
            self.acordar(pilha.widget(indice))

    def acordar(self, pagina: QWidget | None) -> None:
        """Repole no tema de agora os widgets da ``pagina`` que ficaram de fora de uma troca."""
        if pagina is None:
            return
        entrada = self._por_repolir.pop(id(pagina), None)
        if entrada is None or entrada[0] is not pagina:
            return
        mudanca = QEvent(QEvent.Type.StyleChange)
        for w in entrada[1]:
            if not isValid(w) or w.testAttribute(POLIDO):
                continue
            w.setAttribute(POLIDO, True)
            estilo = w.style()
            estilo.unpolish(w)
            estilo.polish(w)
            QApplication.sendEvent(w, mudanca)
        pagina.update()


__all__ = ["PaginasAdormecidas"]
