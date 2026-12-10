"""Um canal depois de uma cadeia de transformações, calculado a cada pedaço lido (DAD-03), sem Qt: ``sinal[a:b]`` lê do
canal só aquele trecho com a margem da cadeia de cada lado, e devolve as amostras em ``float64``.

É o que a exportação grava. As bordas do arquivo são as da captura inteira transformada (o filtro começa antes do trecho),
a memória não depende do tamanho, e nada espera nem enche o cache das materializações, que existe para a tela
(``float32``). Os números são os da tela, com os algarismos que o ``float32`` não guarda."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import supraharmonicos.api as api

from .cadeia import Cadeia, ContextoDaCadeia
from .materializacao import leitor_do_canal, media_do_canal, precisa_da_media

MARGENS_POR_BLOCO = 4
"""Um bloco tem tantas vezes a margem da cadeia: o que se calcula e joga fora (a margem dos dois lados) é 1/3 da conta."""
MAIOR_BLOCO = 1 << 24
"""128 MB em ``float64``: uma cadeia de memória muito longa (o integrador de corte baixo) recalcula mais."""


class SinalDaCadeia:
    """O canal ``numero`` de ``captura`` depois de ``cadeia``. A média do canal (o −DC) é calculada na primeira leitura,
    se o ``contexto`` não a tem: numa tarefa, e não ao montar."""

    dtype = np.dtype(np.float64)

    def __init__(self, captura: api.Captura, numero: int, cadeia: Cadeia, contexto: ContextoDaCadeia):
        cadeia.validar(contexto)
        self.canal, self.cadeia, self.contexto = captura.canal(numero), cadeia, contexto
        self._ler = leitor_do_canal(captura, numero)
        self.margem = cadeia.margem(contexto)

    def __len__(self) -> int:
        return len(self.canal.amostras)

    def __getitem__(self, trecho: slice) -> np.ndarray:
        inicio, fim, passo = trecho.indices(len(self))
        if passo != 1:
            raise ValueError("um sinal da cadeia é lido em pedaços seguidos")
        if fim <= inicio:
            return np.empty(0, self.dtype)
        if self.contexto.media is None and precisa_da_media(self.cadeia):
            self.contexto = replace(self.contexto, media=media_do_canal(self.canal))
        return self.cadeia.previa(self._ler, len(self), inicio, fim, self.contexto).valores

    @property
    def amostras_por_bloco(self) -> int:
        """O menor bloco que vale a pena ler de uma vez."""
        return min(MAIOR_BLOCO, MARGENS_POR_BLOCO * self.margem)
