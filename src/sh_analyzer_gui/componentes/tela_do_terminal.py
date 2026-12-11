"""A tela do terminal (``componentes/terminal.py``) sobre a ``pyte.Screen``: o que o pyte não faz (a doc de lá),
a rolagem para o histórico, a tela alternativa e o redimensionamento que guarda o que está perto do cursor.

Num módulo à parte porque importa o pyte: o terminal só o carrega na primeira tela (``terminal._classe_da_tela``),
e a janela abre sem ele (``tests/test_arquitetura.py``)."""

from __future__ import annotations

from collections import defaultdict, deque

import pyte
from pyte.screens import Margins, StaticDefaultDict

ALTERNATIVAS = (1049, 1047, 47)
"""Os modos privados da tela alternativa: o ``?1049`` (com o cursor guardado), o ``?1047`` e o ``?47``."""


def linha_vazia(linha) -> bool:
    return linha is None or all(c.data in (" ", "") and c.bg == "default" and not c.reverse for c in linha.values())


class Tela(pyte.Screen):
    def __init__(self, colunas: int, linhas: int, historico: int, responder):
        self.historico: deque = deque(maxlen=historico)
        self.textos: deque = deque(maxlen=historico)  # o texto de cada linha do histórico, feito na busca
        self.guardadas = 0  # quantas linhas já foram para o histórico: o número da linha 0 da tela
        self._principal = None  # a tela principal, guardada durante a alternativa
        self._responder = responder
        super().__init__(colunas, linhas)

    @property
    def alternativa(self) -> bool:
        return self._principal is not None

    def _nova(self):
        return defaultdict(lambda: StaticDefaultDict(self.default_char))

    def _guardar(self, linha) -> None:
        self.historico.append(linha)
        self.textos.append(None)
        self.guardadas += 1

    def apagar_o_historico(self) -> None:
        self.historico.clear()
        self.textos.clear()

    def reset(self) -> None:
        self._principal = None
        super().reset()

    def index(self) -> None:
        topo, base = self.margins or Margins(0, self.lines - 1)
        if self.cursor.y == base and topo == 0 and not self.alternativa:
            self._guardar(self.buffer[0])
        super().index()

    def erase_in_display(self, how: int = 0, *args, **kwargs) -> None:
        super().erase_in_display(how, *args, **kwargs)
        if how == 3:
            self.apagar_o_historico()

    def set_mode(self, *modes, **kwargs) -> None:
        if kwargs.get("private") and (pedidos := [m for m in modes if m in ALTERNATIVAS]):
            self._entrar_na_alternativa(1049 in pedidos)
            modes = tuple(m for m in modes if m not in ALTERNATIVAS)
        super().set_mode(*modes, **kwargs)

    def reset_mode(self, *modes, **kwargs) -> None:
        if kwargs.get("private") and (pedidos := [m for m in modes if m in ALTERNATIVAS]):
            self._sair_da_alternativa(1049 in pedidos)
            modes = tuple(m for m in modes if m not in ALTERNATIVAS)
        super().reset_mode(*modes, **kwargs)

    def _entrar_na_alternativa(self, com_o_cursor: bool) -> None:
        if self.alternativa:
            return
        if com_o_cursor:
            self.save_cursor()
        self._principal, self.buffer = self.buffer, self._nova()
        self.dirty.update(range(self.lines))

    def _sair_da_alternativa(self, com_o_cursor: bool) -> None:
        if not self.alternativa:
            return
        principal, self._principal = self._principal, None
        assert principal is not None  # o guardado ao entrar
        for y in [y for y in principal if y >= self.lines]:  # o que a tela perdeu enquanto estava na outra
            del principal[y]
        for linha in principal.values():
            for x in [x for x in linha if x >= self.columns]:
                del linha[x]
        self.buffer = principal
        if com_o_cursor:
            self.restore_cursor()
        self.dirty.update(range(self.lines))

    def resize(self, lines: int | None = None, columns: int | None = None) -> None:
        lines, columns = lines or self.lines, columns or self.columns
        if (lines, columns) == (self.lines, self.columns):
            return
        if lines < self.lines:
            self._encolher(self.lines - lines)
        elif lines > self.lines and not self.alternativa and self.cursor.y == self.lines - 1:
            self._crescer(lines - self.lines)
        if columns < self.columns:
            for linha in self.buffer.values():
                for x in [x for x in linha if x >= columns]:
                    del linha[x]
            self.tabstops = {t for t in self.tabstops if t < columns}
        else:
            self.tabstops |= {t for t in range(8, columns, 8) if t >= self.columns}
        self.lines, self.columns = lines, columns
        self.set_margins()
        self.cursor.x = min(self.cursor.x, columns)
        self.cursor.y = min(self.cursor.y, lines - 1)
        self.dirty.update(range(lines))

    def _encolher(self, sobra: int) -> None:
        vazias = 0
        for y in range(self.lines - 1, self.cursor.y, -1):
            if not linha_vazia(self.buffer.get(y)):
                break
            vazias += 1
        de_baixo = min(sobra, vazias)
        for y in range(self.lines - de_baixo, self.lines):
            self.buffer.pop(y, None)
        de_cima = sobra - de_baixo
        if not de_cima:
            return
        antigas = dict(self.buffer)
        self.buffer.clear()
        if not self.alternativa:
            for y in range(de_cima):
                self._guardar(antigas.get(y) or StaticDefaultDict(self.default_char))
        for y, linha in antigas.items():
            if de_cima <= y < self.lines:
                self.buffer[y - de_cima] = linha
        self.cursor.y = max(0, self.cursor.y - de_cima)

    def _crescer(self, falta: int) -> None:
        voltam = min(falta, len(self.historico))
        if not voltam:
            return
        antigas = dict(self.buffer)
        self.buffer.clear()
        for y, linha in antigas.items():
            self.buffer[y + voltam] = linha
        for y in range(voltam - 1, -1, -1):
            self.buffer[y] = self.historico.pop()
            self.textos.pop()
        self.guardadas -= voltam
        self.cursor.y += voltam

    def write_process_input(self, data: str) -> None:
        self._responder(data)
