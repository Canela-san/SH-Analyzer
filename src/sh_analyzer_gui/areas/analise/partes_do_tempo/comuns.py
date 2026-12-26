"""As medidas e as classes auxiliares da vista de tempo (reexportadas por ``vista_tempo.py``)."""

from __future__ import annotations

DA_COR = frozenset({"cor", "aparencia"})
"""Os campos da receita que mudam como o traço se pinta (o chip, o rótulo e o minimapa também)."""
PARADA_DO_HISTORICO_MS = 400
ESPERA_DA_MEDIDA_MS = 250
INTERVALO_DO_MINIMAPA_MS = 30  # o minimapa acompanha o zoom a ~30 q/s: ele é outro widget, pintado à parte
ESPERA_DAS_DIVISOES_MS = 80  # a escala por divisão sai 80 ms depois do último passo do zoom
MAXIMO_DO_HISTORICO = 100
ESPERA_DA_PREVIA_MS = 60  # a prévia sai 60 ms depois da última mudança do zoom ou do pan
FOLGA_DA_PREVIA = 0.25  # a prévia cobre um quarto de janela a mais de cada lado: o pan curto não espera
