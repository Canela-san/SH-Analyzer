"""A cadeia de transformações de um traço: a do motor (``supraharmonicos.api``, :class:`Cadeia`), com os nomes de sempre.

Ela morava aqui até a v1.4.2; no motor, o lote, um script e uma extensão aplicam as mesmas etapas do traço."""

from __future__ import annotations

from supraharmonicos.api import (
    MARGEM_MAXIMA,
    ORDEM_FILTRO_PADRAO,
    BLOCO_PADRAO,
    Cadeia,
    ContextoDaCadeia,
    CorrecaoSonda,
    Derivar,
    Envoltoria,
    Etapa,
    EtapaInvalida,
    Expressao,
    Filtro,
    FrequenciaInstantanea,
    Integrar,
    RMSMovel,
    RemoverDC,
    SinalTransformado,
    TIPOS_DE_ETAPA,
    etapa_de_dict,
)

ORDEM_PADRAO = ORDEM_FILTRO_PADRAO

__all__ = [
    "BLOCO_PADRAO",
    "Cadeia",
    "ContextoDaCadeia",
    "CorrecaoSonda",
    "Derivar",
    "Envoltoria",
    "Etapa",
    "EtapaInvalida",
    "Expressao",
    "Filtro",
    "FrequenciaInstantanea",
    "Integrar",
    "MARGEM_MAXIMA",
    "ORDEM_PADRAO",
    "RMSMovel",
    "RemoverDC",
    "SinalTransformado",
    "TIPOS_DE_ETAPA",
    "etapa_de_dict",
]
