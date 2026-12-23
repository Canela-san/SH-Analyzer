"""As análises da Fase 7 sobre o trecho de um traço (docs/history/gui-progress.md, 4h), sem Qt: as estatísticas e o
histograma (F7.4), a potência pela IEEE 1459 e o XY (F7.3). As vistas (``areas/analise/vistas_de_analise.py``) só
desenham o que sai daqui.

**Os valores do trecho** (:func:`blocos_do_trecho`) são os do traço como ele aparece: o canal na unidade física, a
cadeia, e o ganho e o offset do traço; em blocos, para a captura inteira não ir para a memória. Sem cadeia, os
códigos do ADC também saem (:func:`codigos_do_trecho`): o histograma deles é exato, código a código.

**As contas** são as de referência, conferidas nos testes: os momentos centrais pela combinação de Chan (bloco a
bloco, em ``float64``, sem a perda de precisão da soma de x⁴), os percentis exatos até :data:`LIMITE_EXATO` amostras
(e pelo histograma fino acima, com o erro de meia coluna dito), e a potência pelas definições da IEEE 1459-2010
(a fundamental pelos fasores de um número inteiro de ciclos, achados pelos cruzamentos por zero do motor).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import numpy as np
import supraharmonicos.api as api
from supraharmonicos.api import estatisticas as _estatisticas
from supraharmonicos.api import potencia as _potencia

from .espectros import LIMITE_DA_CADEIA, AguardandoMaterializacao, TrechoDoTraco
from .materializacao import leitor_do_canal

BLOCO = _estatisticas.BLOCO
PERCENTIS = _estatisticas.PERCENTIS
MAXIMO_DE_PONTOS_DO_XY = _potencia.MAXIMO_DE_PONTOS_DO_XY
Estatisticas = _estatisticas.Estatisticas
Histograma = _estatisticas.Histograma
Momentos = _estatisticas.Momentos
ResultadoDoHistograma = _estatisticas.ResultadoDoHistograma
Potencia = _potencia.Potencia
ResultadoDoXY = _potencia.ResultadoDoXY
potencia = _potencia.potencia
xy = _potencia.xy
unidades_da_potencia = _potencia.unidades_da_potencia
e_corrente = _potencia.e_corrente


# ------------------------------------------------------------------ os valores do trecho


def _afim(trecho: TrechoDoTraco) -> tuple[float, float]:
    canal = trecho.captura.canal(trecho.numero)
    ganho, offset = trecho.ganho, getattr(trecho, "offset", 0.0)
    return canal.escala * ganho, canal.deslocamento * ganho + offset


def codigos_do_trecho(trecho: TrechoDoTraco) -> list[np.ndarray] | None:
    """Os códigos do ADC do trecho (memmap, sem cópia), numa parte por trecho bom, ou None num traço com cadeia (os
    valores não são códigos)."""
    if not trecho.cadeia.vazia:
        return None
    amostras = trecho.captura.canal(trecho.numero).amostras
    return [amostras[parte.inicio : parte.fim] for parte in trecho.partes_boas()]


def blocos_do_trecho(
    trecho: TrechoDoTraco,
    *,
    bloco: int = BLOCO,
    cancelado: Callable[[], bool] | None = None,
    progresso: Callable[[float], None] | None = None,
) -> Iterator[np.ndarray]:
    """Os valores do traço no trecho, em blocos de ``float64``. Levanta :class:`AguardandoMaterializacao` num trecho
    grande de um traço com cadeia que ainda não foi materializado. Os trechos marcados como ruins não saem."""
    partes = trecho.partes_boas()
    total, feitas = sum(parte.n_amostras for parte in partes), 0
    for parte in partes:
        for valores in _blocos_da_parte(parte, bloco):
            if cancelado is not None and cancelado():
                raise api.Cancelado()
            yield valores
            feitas += len(valores)
            if progresso is not None:
                progresso(feitas / total)


def _blocos_da_parte(trecho: TrechoDoTraco, bloco: int) -> Iterator[np.ndarray]:
    canal = trecho.captura.canal(trecho.numero)
    a, b, n = trecho.inicio, trecho.fim, trecho.n_amostras
    if n <= 0:
        return
    if trecho.cadeia.vazia:
        escala, deslocamento = _afim(trecho)
        fonte = canal.amostras
    elif n <= LIMITE_DA_CADEIA:
        valores = trecho.cadeia.previa(
            leitor_do_canal(trecho.captura, trecho.numero), len(canal.amostras), a, b, trecho.contexto
        ).valores
        yield valores * trecho.ganho + trecho.offset
        return
    elif trecho.materializada is None:
        raise AguardandoMaterializacao()
    else:
        escala, deslocamento, fonte = trecho.ganho, trecho.offset, trecho.materializada
    for inicio in range(a, b, bloco):
        yield np.asarray(fonte[inicio : min(b, inicio + bloco)], dtype=np.float64) * escala + deslocamento


def valores_do_trecho(trecho: TrechoDoTraco, **opcoes) -> np.ndarray:
    """Os valores do trecho inteiro, numa matriz só (para o XY e a potência, que são de uma janela)."""
    partes = list(blocos_do_trecho(trecho, **opcoes))
    return np.concatenate(partes) if partes else np.zeros(0)


# ------------------------------------------------------------------ as estatísticas e o histograma (F7.4)


def histograma_e_estatisticas(
    trecho: TrechoDoTraco, colunas: int = 200, *, progresso=None, cancelado=None
) -> _estatisticas.ResultadoDoHistograma:
    """O histograma (``colunas`` colunas do mínimo ao máximo do trecho) e as estatísticas do trecho. Sem cadeia, a
    contagem é a dos códigos do ADC (exata) e as estatísticas saem dela; com cadeia, duas passadas pelos valores."""
    if trecho.fim <= trecho.inicio:
        raise api.ErroSHAN("o trecho está vazio")
    _estatisticas.conferir_as_colunas(colunas)
    trecho.maior_parte_boa()  # com tudo marcado como ruim, diz isso
    codigos = codigos_do_trecho(trecho)
    if codigos is not None and np.issubdtype(codigos[0].dtype, np.integer) and codigos[0].dtype.itemsize <= 2:
        return _estatisticas.dos_codigos(codigos, *_afim(trecho), colunas, progresso=progresso, cancelado=cancelado)
    n = sum(parte.n_amostras for parte in trecho.partes_boas())
    return _estatisticas.dos_valores(
        lambda andar: blocos_do_trecho(trecho, cancelado=cancelado, progresso=andar), n, colunas, progresso
    )
