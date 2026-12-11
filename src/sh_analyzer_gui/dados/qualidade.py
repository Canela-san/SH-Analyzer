"""A qualidade de energia, os eventos e a transferência **de um traço**, sem Qt (F7.5 a F7.7).

As contas são do motor (``api.qualidade``, ``api.eventos`` e ``api.transferencia``): aqui, o traço vira o sinal que elas
percorrem (o canal com a cadeia, o ganho e o offset, lido aos pedaços), e os nomes delas continuam a um import só."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import supraharmonicos.api as api
from supraharmonicos.api import eventos as _eventos
from supraharmonicos.api import qualidade as _qualidade
from supraharmonicos.api import transferencia as _transferencia

from .espectros import LIMITE_DA_CADEIA, AguardandoMaterializacao, TrechoDoTraco
from .materializacao import leitor_do_canal
from .piramide import threads_da_construcao

FAIXAS_SUPRA = _qualidade.FAIXAS_SUPRA
FATOR_DO_PICO_SUPRA = _eventos.FATOR_DO_PICO_SUPRA
INDICES = _qualidade.INDICES
INDICES_DE_RMS = _qualidade.INDICES_DE_RMS
JANELAS_DA_AGREGACAO = _qualidade.JANELAS_DA_AGREGACAO
LIMIAR_DA_ELEVACAO = _qualidade.LIMIAR_DA_ELEVACAO
LIMIAR_DO_AFUNDAMENTO = _qualidade.LIMIAR_DO_AFUNDAMENTO
NOMES_DOS_INDICES = _qualidade.NOMES_DOS_INDICES
PEDACO = _qualidade.PEDACO
TIPOS_DE_EVENTO = _eventos.TIPOS_DE_EVENTO
CriteriosDosEventos = _eventos.CriteriosDosEventos
EstatisticaDoIndice = _qualidade.EstatisticaDoIndice
Evento = _eventos.Evento
IndicesDeQualidade = _qualidade.IndicesDeQualidade
Transferencia = _transferencia.Transferencia
intervalo_de_confianca_db = _transferencia.intervalo_de_confianca_db
medias_equivalentes = _transferencia.medias_equivalentes
transferencia = _transferencia.transferencia


def ler(trecho: TrechoDoTraco, a: int, b: int) -> np.ndarray:
    """Os valores do traço nas amostras ``[a, b)`` do canal (``float64``, com o ganho e o offset)."""
    canal = trecho.captura.canal(trecho.numero)
    if trecho.cadeia.vazia:
        return np.asarray(canal.amostras[a:b], dtype=np.float64) * (canal.escala * trecho.ganho) + (
            canal.deslocamento * trecho.ganho + trecho.offset
        )
    if trecho.n_amostras <= LIMITE_DA_CADEIA:
        valores = trecho.cadeia.previa(
            leitor_do_canal(trecho.captura, trecho.numero), len(canal.amostras), a, b, trecho.contexto
        ).valores
        return valores * trecho.ganho + trecho.offset
    if trecho.materializada is None:
        raise AguardandoMaterializacao()
    return np.asarray(trecho.materializada[a:b], dtype=np.float64) * trecho.ganho + trecho.offset


def sinal_do_trecho(trecho: TrechoDoTraco) -> api.SinalEmBlocos:
    """O traço no trecho como o sinal que as contas do motor percorrem."""
    return api.SinalEmBlocos(lambda a, b: ler(trecho, trecho.inicio + a, trecho.inicio + b), trecho.n_amostras)


def indices(
    trecho: TrechoDoTraco,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
    pedaco: int | None = None,
) -> _qualidade.IndicesDeQualidade:
    """Os índices de qualidade do trecho (``api.qualidade.indices``). Levanta ``api.ErroSHAN`` sem a fundamental."""
    api.aquecer()  # antes das threads: o SciPy importado por duas ao mesmo tempo pode travar
    return _qualidade.indices(
        sinal_do_trecho(trecho),
        trecho.captura.canal(trecho.numero).taxa_hz,
        inicio=trecho.inicio,
        ignorar=trecho.ruins_dentro,
        progresso=progresso,
        cancelado=cancelado,
        pedaco=pedaco,
        threads=threads_da_construcao(),
    )


CRITERIOS_PADRAO = _eventos.CriteriosDosEventos()


def eventos(
    trecho: TrechoDoTraco,
    opcoes: _eventos.CriteriosDosEventos = CRITERIOS_PADRAO,
    *,
    indices_prontos: _qualidade.IndicesDeQualidade | None = None,
    progresso=None,
    cancelado=None,
    pedaco: int | None = None,
    numero: Callable[[float, int], str] = _eventos.numero_simples,
) -> list[_eventos.Evento]:
    """Os eventos do trecho (``api.eventos.eventos``). A saturação e o degrau do ADC só valem no traço sem cadeia."""
    canal = trecho.captura.canal(trecho.numero)
    crus = trecho.cadeia.vazia
    return _eventos.eventos(
        sinal_do_trecho(trecho),
        canal.taxa_hz,
        opcoes,
        codigos=canal.amostras[trecho.inicio : trecho.fim] if crus else None,
        degrau=abs(canal.escala * trecho.ganho) if crus else 0.0,
        inicio=trecho.inicio,
        ignorar=trecho.ruins_dentro,
        cabecalho=trecho.captura.cabecalho,
        indices_prontos=indices_prontos,
        progresso=progresso,
        cancelado=cancelado,
        pedaco=pedaco,
        numero=numero,
    )


def transferencia_do_trecho(
    entrada: TrechoDoTraco,
    saida: TrechoDoTraco,
    resolucao_hz: float,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
    pedaco: int | None = None,
) -> _transferencia.Transferencia:
    """A transferência da entrada para a saída, lidas em pedaços (a captura inteira não vai para a memória); os
    dois trechos começam no mesmo instante, e vale o tamanho do menor."""
    return _transferencia.transferencia_lida(
        sinal_do_trecho(entrada).ler,
        sinal_do_trecho(saida).ler,
        min(entrada.n_amostras, saida.n_amostras),
        entrada.captura.canal(entrada.numero).taxa_hz,
        resolucao_hz,
        progresso=progresso,
        cancelado=cancelado,
        pedaco=pedaco,
    )


def intervalo_do_multitaper(espectro: api.Espectro, confianca: float = 0.95) -> tuple[float, float]:
    """O intervalo (dB) do bin típico de um multitaper: os pesos mudam de bin para bin, e vale a mediana dos graus."""
    assert espectro.graus_por_bin is not None
    return intervalo_de_confianca_db(0, confianca, graus=float(np.median(espectro.graus_por_bin)))


def intervalo_do_welch(espectro: api.Espectro, confianca: float = 0.95) -> tuple[float, float]:
    """O intervalo de confiança (dB) de cada bin de um espectro do Welch do motor: a janela, o segmento e o passo
    dele (a sobreposição), com os graus de liberdade de ``api.graus_de_liberdade_do_welch``. Vale para um bin de
    ruído (um processo aleatório); um tom estável varia muito menos."""

    p = espectro.parametros
    n = api.tamanho_segmento_welch(espectro.taxa_hz, p.resolucao_hz)
    passo = max(1, int(round(n * (1.0 - p.sobreposicao))))
    janela = api.obter_janela(espectro.janela, n, p.kaiser_beta)
    return intervalo_de_confianca_db(
        espectro.n_segmentos, confianca, graus=api.graus_de_liberdade_do_welch(janela, passo, espectro.n_segmentos)
    )
