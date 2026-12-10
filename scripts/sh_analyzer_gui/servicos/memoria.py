"""O teto de memória do aplicativo (DES-04): um cache só, com um orçamento em bytes, para os resultados das vistas (os
espectros, os mapas, as bandas, os índices). Passou do orçamento, sai o que há mais tempo ninguém olha.

O que uma vista mostra agora nunca sai (:meth:`MemoriaDosResultados.usar`): ela tem o resultado na mão, e apagá-lo daqui
não devolveria um byte. O resto fica para voltar na hora: desfazer um zoom, reabrir uma aba, trocar o método e
destrocar, ou fechar e abrir a mesma captura mostra o que já foi calculado. As chaves são do conteúdo (a captura, a cadeia
e os perfis dela, o trecho e os parâmetros: :meth:`ServicoDeMaterializacao.identidade`), e não da vista que pediu.

As pirâmides e as materializações não entram na conta: elas ficam em arquivos mapeados, e quem cuida dessa memória é o
sistema (``dados/mapeados.py`` devolve as páginas depois de uma leitura da captura inteira).

Tudo aqui roda na thread da interface.
"""

from __future__ import annotations

import os
import sys
from collections import OrderedDict
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import fields, is_dataclass
from typing import Any

import numpy as np
from PySide6.QtCore import QObject, Signal

from ..dados.mapeados import e_mapeado

GIB = 1024**3
ORCAMENTO_MINIMO_BYTES = GIB
ORCAMENTO_MAXIMO_PADRAO_BYTES = 4 * GIB
FRACAO_DA_MEMORIA = 0.25


def memoria_da_maquina() -> int | None:
    """A memória RAM da máquina em bytes, ou ``None`` se o sistema não diz."""
    if sys.platform == "win32":
        import ctypes

        class _Estado(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                *((nome, ctypes.c_ulonglong) for nome in ("total", "livre", "b", "c", "d", "e", "f")),
            ]

        estado = _Estado()
        estado.dwLength = ctypes.sizeof(_Estado)
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado))
        return int(estado.total) if ok else None
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (ValueError, OSError):
        return None


def orcamento_padrao(memoria: int | None = None) -> int:
    """Um quarto da memória da máquina, em GiB inteiros, entre 1 e 4 GiB (1 se o sistema não diz quanto tem)."""
    memoria = memoria if memoria is not None else memoria_da_maquina()
    if not memoria:
        return ORCAMENTO_MINIMO_BYTES
    quarto = round(FRACAO_DA_MEMORIA * memoria / GIB) * GIB
    return max(ORCAMENTO_MINIMO_BYTES, min(ORCAMENTO_MAXIMO_PADRAO_BYTES, quarto))


def bytes_de(valor: Any, _vistos: set[int] | None = None) -> int:
    """Quanto os vetores dentro de ``valor`` (dataclasses, listas, dicionários) ocupam. Um vetor que aparece duas vezes
    conta uma; o que está num arquivo mapeado não conta."""
    vistos = _vistos if _vistos is not None else set()
    if isinstance(valor, np.ndarray):
        dono = valor
        while isinstance(dono.base, np.ndarray):
            dono = dono.base
        if id(dono) in vistos or e_mapeado(valor):
            return 0
        vistos.add(id(dono))
        return dono.nbytes
    if is_dataclass(valor) and not isinstance(valor, type):
        return sum(bytes_de(getattr(valor, f.name), vistos) for f in fields(valor))
    if isinstance(valor, Mapping):
        return sum(bytes_de(v, vistos) for v in valor.values())
    if isinstance(valor, (list, tuple)):
        return sum(bytes_de(v, vistos) for v in valor)
    return 0


class MemoriaDosResultados(QObject):
    mudou = Signal()  # o ocupado ou o orçamento

    def __init__(self, orcamento_bytes: int | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self._orcamento = orcamento_bytes if orcamento_bytes is not None else orcamento_padrao()
        self._guardados: OrderedDict[Hashable, tuple[Any, int]] = OrderedDict()
        self._em_uso: dict[Hashable, frozenset] = {}
        self.ocupado = 0

    @property
    def orcamento(self) -> int:
        return self._orcamento

    @orcamento.setter
    def orcamento(self, bytes_: int) -> None:
        self._orcamento = int(bytes_)
        self._aparar()
        self.mudou.emit()

    def __contains__(self, chave: Hashable) -> bool:
        return chave in self._guardados

    def obter(self, chave: Hashable) -> Any | None:
        """O resultado guardado (que passa a ser o mais recente), ou ``None``."""
        guardado = self._guardados.get(chave)
        if guardado is None:
            return None
        self._guardados.move_to_end(chave)
        return guardado[0]

    def guardar(self, chave: Hashable, valor: Any) -> None:
        anterior = self._guardados.pop(chave, None)
        if anterior is not None:
            self.ocupado -= anterior[1]
        bytes_ = bytes_de(valor)
        self._guardados[chave] = (valor, bytes_)
        self.ocupado += bytes_
        self._aparar()
        self.mudou.emit()

    def usar(self, usuario: Hashable, chaves: Iterable[Hashable]) -> None:
        """``usuario`` (uma vista) mostra agora estes resultados, e não os de antes: estes não saem."""
        self._em_uso[usuario] = frozenset(chaves)
        self._aparar()

    def largar(self, usuario: Hashable) -> None:
        """A vista fechou: os resultados dela ficam, e saem quando o lugar fizer falta."""
        self._em_uso.pop(usuario, None)
        self._aparar()

    def limpar(self) -> int:
        """Joga fora o que nenhuma vista mostra; devolve os bytes liberados."""
        antes, orcamento = self.ocupado, self._orcamento
        self._orcamento = 0
        self._aparar()
        self._orcamento = orcamento
        self.mudou.emit()
        return antes - self.ocupado

    def _aparar(self) -> None:
        if self.ocupado <= self._orcamento:
            return
        presos = frozenset().union(*self._em_uso.values())
        for chave in [c for c in self._guardados if c not in presos]:
            self.ocupado -= self._guardados.pop(chave)[1]
            if self.ocupado <= self._orcamento:
                return
