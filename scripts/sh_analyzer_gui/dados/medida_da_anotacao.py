r"""O valor da anotação de medida (``dados/anotacoes.py``, o tipo ``medida``), sem Qt: o RMS, o pico a pico, a f₁ ou
a THD de um trecho do traço, calculados **das amostras** (com a cadeia do traço, o ganho e o offset) pela ``api``,
as mesmas contas da tabela das medidas.

Quem tem as amostras chama :func:`medir`: a Análise lê o trecho do canal (``servicos/medidas.valores_no_trecho``), e
a figura o tira da série que ela desenha (:func:`valores_da_serie`). O texto (:func:`texto_da_medida`) é o mesmo nos
dois lugares, com a matemática do mathtext na figura (``$f_1$``).

Um trecho com mais de :data:`LIMITE_DE_AMOSTRAS` amostras não é medido (a conta roda na hora, na interface): o texto
diz para encurtar o trecho.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .anotacoes import MEDIDAS, Anotacao, formatar

LIMITE_DE_AMOSTRAS = 2_000_000
SEM_VALOR = "—"
_NA_FIGURA = {"f1": "$f_1$", "rms_ac": "RMS$_{AC}$"}


@dataclass(frozen=True)
class ValorDaMedida:
    """O valor (``None`` com o ``erro``) e a unidade dele (a do traço; a f₁ em Hz, a THD em %)."""

    valor: float | None
    unidade: str = ""
    erro: str = ""


def unidade_da_medida(medida: str, unidade_do_traco: str) -> str:
    return {"f1": "Hz", "thd": "%"}.get(medida, unidade_do_traco)


def medir(
    valores, taxa_hz: float, medida: str, unidade_do_traco: str = "", ruins: Sequence[tuple[int, int]] = ()
) -> ValorDaMedida:
    """A ``medida`` (uma das :data:`MEDIDAS`) de ``valores`` (já na unidade do traço), amostrados a ``taxa_hz``.
    ``ruins``: os trechos marcados como ruins, em posições de ``valores``; a f₁ e a THD, que são de um pedaço contínuo,
    usam a maior parte boa."""
    from supraharmonicos.api import ErroSHAN, harmonicos, medir_sinal, trechos_ruins

    unidade = unidade_da_medida(medida, unidade_do_traco)
    n = len(valores)
    if trechos_ruins.dentro(ruins, 0, n):
        partes = [valores[a:b] for a, b in trechos_ruins.fora(ruins, 0, n)]
        if not partes:
            return ValorDaMedida(None, unidade, "o trecho inteiro está marcado como ruim")
        valores = max(partes, key=len) if medida in ("f1", "thd") else np.concatenate(partes)
        n = len(valores)
    if n > LIMITE_DE_AMOSTRAS:
        return ValorDaMedida(None, unidade, f"trecho grande demais ({n} amostras): encurte a medida")
    if n < 2:
        return ValorDaMedida(None, unidade, "o trecho não tem amostras do traço")
    try:
        if medida == "thd":
            return ValorDaMedida(
                float(harmonicos(np.asarray(valores, dtype=np.float64), taxa_hz).tabela.thd_pct), unidade
            )
        m = medir_sinal(valores, taxa_hz, fundamental=medida == "f1")
    except ErroSHAN as erro:
        return ValorDaMedida(None, unidade, str(erro))
    if medida == "f1":
        return ValorDaMedida(m.f1_hz, unidade, "" if m.f1_hz is not None else (m.problema_f1 or "sem a fundamental"))
    return ValorDaMedida(float(getattr(m, medida)), unidade)


def valores_da_serie(serie, inicio: float, fim: float) -> tuple[np.ndarray, list[tuple[int, int]]]:
    """Os valores da série de tempo da figura (``desenho_da_figura.SerieDoTempo``) entre ``inicio`` e ``fim`` (s, no
    tempo da vista): as amostras que ela tem, na unidade dela, e os trechos ruins, em posições deles."""
    i0 = math.ceil((inicio - serie.t0) * serie.taxa_hz - 1e-9) - serie.inicio
    i1 = math.floor((fim - serie.t0) * serie.taxa_hz + 1e-9) + 1 - serie.inicio
    n = len(serie.amostras)
    i0, i1 = min(max(i0, 0), n), min(max(i1, 0), n)
    valores = np.asarray(serie.amostras[i0 : max(i1, i0)], dtype=np.float64) * serie.escala + serie.deslocamento
    return valores, [(a - serie.inicio - i0, b - serie.inicio - i0) for a, b in serie.ruins]


def texto_da_medida(
    a: Anotacao, resultado: ValorDaMedida | None, *, separador: str = ",", matematica: bool = False
) -> str:
    """O texto da anotação de medida: o nome (o texto do usuário, ou o da medida) e o valor ("RMS = 1,23 V");
    sem o valor, o traço (o motivo fica na dica da Análise)."""
    nome = a.texto or (_NA_FIGURA.get(a.medida, MEDIDAS[a.medida]) if matematica else MEDIDAS[a.medida])
    if resultado is None or resultado.valor is None or not math.isfinite(resultado.valor):
        return f"{nome} = {SEM_VALOR}"
    if resultado.unidade == "%":
        casas = 3 if abs(resultado.valor) < 10 else 2
        numero = f"{resultado.valor:.{casas}f}".replace(".", separador).replace("-", "−")
        return f"{nome} = {numero} %"
    return f"{nome} = {formatar(resultado.valor, resultado.unidade, separador)}".rstrip()


__all__ = [
    "LIMITE_DE_AMOSTRAS",
    "SEM_VALOR",
    "ValorDaMedida",
    "medir",
    "texto_da_medida",
    "unidade_da_medida",
    "valores_da_serie",
]
