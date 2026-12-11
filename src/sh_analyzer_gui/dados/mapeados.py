"""As páginas dos arquivos mapeados (``np.memmap``): as capturas, as pirâmides e as materializações.

Ler uma captura inteira (a pirâmide, o CRC, as bandas de 1 h) deixa as páginas dela na conta do processo: quatro capturas
de 10 min somavam 1,9 GB no monitor do sistema, sem o aplicativo usar nada daquilo. :func:`soltar_paginas` as tira da
conta. O conteúdo continua no cache de arquivos do sistema, e a próxima leitura o acha lá.
"""

from __future__ import annotations

import contextlib
import mmap

import numpy as np


def _mapa(vetor) -> mmap.mmap | None:
    while isinstance(vetor, np.ndarray):
        mapa = getattr(vetor, "_mmap", None)
        if mapa is not None:
            return mapa
        vetor = vetor.base
    return vetor if isinstance(vetor, mmap.mmap) else None


def e_mapeado(vetor: np.ndarray) -> bool:
    """O vetor (ou aquele de que ele é uma fatia) está num arquivo mapeado."""
    return _mapa(vetor) is not None


def soltar_paginas(vetor: np.ndarray) -> None:
    """Devolve ao sistema as páginas já lidas do arquivo de ``vetor``. Nada a fazer num vetor da memória, nem no Windows
    (que não tem o ``madvise`` e tira as páginas sozinho). Outra thread pode estar lendo: ela só relê o que precisar."""
    mapa = _mapa(vetor)
    if mapa is None or not hasattr(mapa, "madvise"):
        return
    with contextlib.suppress(OSError, ValueError):  # ValueError: o arquivo já foi fechado
        mapa.madvise(mmap.MADV_DONTNEED)
