"""Os eventos de um sinal (F7.5; docs/history/gui-progress.md, 4h):

* **afundamentos, elevações e interrupções**: o RMS de um ciclo atualizado a cada meio ciclo (o U_rms(½) da norma)
  contra a tensão de referência (a dada, ou a mediana do trecho): abaixo de 90 % é um afundamento, abaixo de 5 % uma
  interrupção, acima de 110 % uma elevação; o fim, quando volta para dentro com a histerese de 2 %;
* **os picos de supraharmônicos**: as janelas de 200 ms em que o RMS de 2 a 9 kHz ou o de 9 a 150 kHz passa de 10×
  (20 dB) a mediana dele (as janelas vizinhas juntas num evento só);
* **a saturação**: as sequências de amostras no menor ou no maior código do ADC (com os códigos do ADC);
* **as descontinuidades**: os saltos de uma amostra para a outra maiores que 8 desvios robustos da diferença (o
  desvio pela mediana do módulo, que um salto não puxa, e nunca menor que o degrau do ADC) e que não seguem a forma
  de onda;
* **o cabeçalho**: os buffers sobrescritos e as amostras atrasadas que o ``ler_adc`` contou (sem o instante).

O sinal é lido em pedaços, com a sobreposição de alguns ciclos: a captura inteira não vai para a memória.

Depende de: ``cabecalho``, ``constantes``, ``erros``, ``qualidade``, ``sinal_em_blocos``, ``trechos_ruins``.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial

import numpy as np

from . import trechos_ruins
from .cabecalho import CabecalhoArquivo
from .constantes import FREQ_MIN_FUNDAMENTAL
from .erros import Cancelado, ErroSHAN
from .qualidade import (
    LIMIAR_DA_ELEVACAO,
    LIMIAR_DO_AFUNDAMENTO,
    NOMES_DOS_INDICES,
    PEDACO,
    SOBRA_EM_CICLOS,
    IndicesDeQualidade,
    cruzamentos_da_rede,
    rms_de_meio_ciclo,
)
from .sinal_em_blocos import Sinal
from .trechos_ruins import Trechos

LIMIAR_DA_INTERRUPCAO = 0.05
HISTERESE = 0.02
FATOR_DO_PICO_SUPRA = 10.0
DESVIOS_DO_SALTO = 8.0
TIPOS_DE_EVENTO = {
    "afundamento": "Afundamento",
    "elevacao": "Elevação",
    "interrupcao": "Interrupção",
    "supraharmonicos": "Pico de supraharmônicos",
    "saturacao": "Saturação",
    "descontinuidade": "Descontinuidade",
    "cabecalho": "Registro do ler_adc",
}


@dataclass(frozen=True)
class Evento:
    """Um evento: o tipo (:data:`TIPOS_DE_EVENTO`), o começo e a duração (s, no tempo do canal desde o começo da
    captura; NaN no do cabeçalho, sem instante), o valor que o caracteriza (a tensão residual de um afundamento, a de
    pico de uma elevação, o RMS da faixa, o salto) e o texto."""

    tipo: str
    inicio_s: float
    duracao_s: float
    valor: float
    detalhe: str = ""


@dataclass(frozen=True)
class CriteriosDosEventos:
    referencia: float | None = None  # a tensão de referência (None: a mediana do RMS de ½ ciclo do trecho)
    tensao: bool = True  # procurar afundamentos, elevações e interrupções (o traço é uma tensão)


def numero_simples(valor: float, casas: int) -> str:
    return f"{valor:.{casas}f}"


def _eventos_de_tensao(
    instantes_s: np.ndarray, rms: np.ndarray, referencia: float, numero: Callable[[float, int], str] = numero_simples
) -> list[Evento]:
    eventos = []
    estado, inicio, extremo = None, 0.0, 0.0
    for t, v in zip(instantes_s, rms):
        r = v / referencia
        if estado is None:
            if r < LIMIAR_DA_INTERRUPCAO:
                estado, inicio, extremo = "interrupcao", t, v
            elif r < LIMIAR_DO_AFUNDAMENTO:
                estado, inicio, extremo = "afundamento", t, v
            elif r > LIMIAR_DA_ELEVACAO:
                estado, inicio, extremo = "elevacao", t, v
            continue
        if estado == "afundamento" and r < LIMIAR_DA_INTERRUPCAO:
            estado = "interrupcao"
        if estado in ("afundamento", "interrupcao"):
            extremo = min(extremo, v)
            terminou = r >= LIMIAR_DO_AFUNDAMENTO + HISTERESE
        else:
            extremo = max(extremo, v)
            terminou = r <= LIMIAR_DA_ELEVACAO - HISTERESE
        if terminou:
            eventos.append(
                Evento(estado, inicio, t - inicio, extremo, f"{numero(100 * extremo / referencia, 1)} % da referência")
            )
            estado = None
    if estado is not None:
        eventos.append(
            Evento(
                estado,
                inicio,
                float(instantes_s[-1]) - inicio,
                extremo,
                f"{numero(100 * extremo / referencia, 1)} % da referência (até o fim do trecho)",
            )
        )
    return eventos


def _sequencias(mascara: np.ndarray) -> list[tuple[int, int]]:
    """As sequências de verdadeiros: ``(início, fim)`` em amostras."""
    if not mascara.any():
        return []
    d = np.diff(np.concatenate([[0], mascara.astype(np.int8), [0]]))
    return list(zip(np.nonzero(d == 1)[0].tolist(), np.nonzero(d == -1)[0].tolist()))


def eventos(
    sinal: Sinal,
    taxa_hz: float,
    opcoes: CriteriosDosEventos = CriteriosDosEventos(),
    *,
    codigos: np.ndarray | None = None,
    degrau: float = 0.0,
    inicio: int = 0,
    ignorar: Trechos = (),
    cabecalho: CabecalhoArquivo | None = None,
    indices_prontos: IndicesDeQualidade | None = None,
    progresso=None,
    cancelado=None,
    pedaco: int | None = None,
    numero: Callable[[float, int], str] = numero_simples,
) -> list[Evento]:
    """Os eventos de ``sinal``, em ordem de tempo (ver o começo do módulo).

    ``codigos``: as mesmas amostras nos códigos do ADC (sem elas, a saturação não é procurada); ``degrau``: o degrau do
    ADC na unidade do sinal; ``inicio``: a amostra da captura em que o sinal começa (os instantes contam dela);
    ``ignorar``: os trechos ruins, em amostras do sinal; ``cabecalho``: o da captura, pelos buffers perdidos;
    ``indices_prontos``: os de ``qualidade.indices`` do mesmo sinal, com o mesmo ``inicio`` (sem eles, os picos de
    supraharmônicos não são procurados). ``numero(valor, casas)`` escreve os números dos detalhes (a interface passa o
    dela, com o separador decimal das configurações)."""
    pedaco = pedaco or PEDACO
    taxa, fim = float(taxa_hz), len(sinal)
    lista: list[Evento] = []
    saltos: list[tuple[int, float]] = []
    tensao = _RmsDeMeioCiclo(taxa)
    sobra = int(SOBRA_EM_CICLOS * taxa / 45.0)
    for pos in range(0, fim, pedaco):
        if cancelado is not None and cancelado():
            raise Cancelado()
        b = min(fim, pos + pedaco)
        p0 = max(0, pos - sobra)
        x = np.asarray(sinal[p0:b], dtype=np.float64)
        if opcoes.tensao:
            tensao.medir(x, p0)
        if codigos is not None:
            lista.extend(_saturacoes(np.asarray(codigos[pos:b]), pos, taxa))
        saltos.extend(_saltos(x[pos - p0 - 1 if pos else 0 :], pos, degrau))
        if progresso is not None:
            progresso(b / fim)
    instantes, rms = np.array(tensao.instantes), np.array(tensao.valores)
    if ignorar:
        bons = partial(_fora_dos_ruins, taxa, ignorar)
        manter = bons(instantes - 1.0 / FREQ_MIN_FUNDAMENTAL, instantes)  # o ciclo que cada RMS mediu
        instantes, rms = instantes[manter], rms[manter]
        lista = [e for e in lista if bons([e.inicio_s], [e.inicio_s + e.duracao_s])[0]]
        saltos = [(k, salto) for k, salto in saltos if bons([(k - 2) / taxa], [(k + 2) / taxa])[0]]  # e o da borda dele
    if inicio:  # do tempo do sinal para o da captura, o dos índices
        lista = [replace(e, inicio_s=e.inicio_s + inicio / taxa) for e in lista]
        saltos = [(inicio + k, salto) for k, salto in saltos]
    if opcoes.tensao and len(rms):
        referencia = opcoes.referencia or float(np.median(rms))
        if referencia > 0:
            lista.extend(_eventos_de_tensao(instantes + inicio / taxa, rms, referencia, numero))
    lista.extend(_descontinuidades(saltos, taxa))
    if indices_prontos is not None and indices_prontos.n_janelas:
        lista.extend(_picos_de_supra(indices_prontos, opcoes, numero))
    lista.extend(_do_registro(cabecalho))
    return sorted(lista, key=lambda e: (math.isnan(e.inicio_s), e.inicio_s))


def _fora_dos_ruins(taxa: float, ruins: Trechos, inicios_s, fins_s) -> np.ndarray:
    """Quais dos intervalos (em segundos) não tocam nenhum dos trechos ``ruins`` (em amostras)."""
    return ~trechos_ruins.tocam(np.asarray(inicios_s) * taxa, np.asarray(fins_s) * taxa, ruins)


class _RmsDeMeioCiclo:
    """O RMS de ½ ciclo do sinal, pedaço a pedaço: cada pedaço traz uma sobra do anterior, e o instante que já foi
    medido não entra de novo. Um pedaço sem a rede (um trecho mudo) fica sem RMS."""

    def __init__(self, taxa: float):
        self.taxa = taxa
        self.instantes: list[float] = []
        self.valores: list[float] = []
        self._ultimo = -math.inf

    def medir(self, x: np.ndarray, p0: int) -> None:
        try:
            cruzamentos, _f1 = cruzamentos_da_rede(x, self.taxa)
            fins, valores = rms_de_meio_ciclo(x, cruzamentos)
        except ErroSHAN:
            return
        novos = (p0 + fins) / self.taxa
        manter = novos > self._ultimo
        self.instantes.extend(novos[manter])
        self.valores.extend(valores[manter])
        if len(novos):
            self._ultimo = float(novos[-1])


def _saturacoes(codigos: np.ndarray, pos: int, taxa: float) -> list[Evento]:
    """Os trechos no fundo de escala dos ``codigos`` inteiros do ADC, que começam na amostra ``pos``."""
    if not np.issubdtype(codigos.dtype, np.integer):
        return []
    info = np.iinfo(codigos.dtype)
    return [
        Evento(
            "saturacao", (pos + i0) / taxa, (i1 - i0) / taxa, float(i1 - i0), f"{i1 - i0} amostra(s) no fundo de escala"
        )
        for i0, i1 in _sequencias((codigos == info.min) | (codigos == info.max))
    ]


def _saltos(x: np.ndarray, pos: int, degrau: float) -> list[tuple[int, float]]:
    """``(amostra, salto)`` das diferenças que não seguem a forma de onda de ``x`` (da amostra ``pos`` em diante)."""
    d = np.diff(x)
    if len(d) <= 2:
        return []
    d2 = np.diff(d)
    desvio = 1.4826 * float(np.median(np.abs(d2 - np.median(d2)))) or float(np.std(d2)) or 1e-30
    # Num sinal lento e quantizado, quase toda segunda diferença é 0 LSB e o desvio robusto vai a zero: sem um piso,
    # cada degrau de quantização virava um salto (19 161 num segundo a 0,8 V de pico).
    desvio = max(desvio, degrau)
    fora = np.nonzero(np.abs(d2) > DESVIOS_DO_SALTO * 3 * desvio)[0]
    return [(pos + j + 1, float(d[j + 1] if j + 1 < len(d) else d[j])) for j in fora.tolist()]


def _descontinuidades(saltos: list[tuple[int, float]], taxa: float) -> list[Evento]:
    """Os saltos vizinhos (o mesmo degrau visto por duas diferenças) viram um só."""
    lista, ultimo = [], -10
    for amostra, salto in sorted(saltos):
        if amostra - ultimo > 2:
            lista.append(Evento("descontinuidade", amostra / taxa, 0.0, salto, "um salto fora da forma de onda"))
        ultimo = amostra
    return lista


def _picos_de_supra(
    q: IndicesDeQualidade, opcoes: CriteriosDosEventos, numero: Callable[[float, int], str]
) -> list[Evento]:
    """As janelas com a faixa dos supraharmônicos acima de :data:`FATOR_DO_PICO_SUPRA` vezes a mediana; as vizinhas são
    um evento só, do começo da primeira ao fim da última. As marcadas (um degrau na tensão espalha a fundamental pelo
    espectro) ficam de fora."""
    lista = []
    marcadas = q.marcadas(opcoes.referencia) if opcoes.tensao else np.zeros(q.n_janelas, dtype=bool)
    for nome in ("supra_9_150k", "supra_2_9k"):
        v = np.where(marcadas, np.nan, q.valores[nome])
        mediana = float(np.nanmedian(v)) if np.isfinite(v).any() else math.nan
        if not mediana > 0:
            continue
        with np.errstate(invalid="ignore"):
            acima = v > FATOR_DO_PICO_SUPRA * mediana
        duracoes = q.ciclos_por_janela / q.valores["frequencia"]
        for k0, k1 in _sequencias(acima):
            pico, inicio_s = float(np.max(v[k0:k1])), float(q.inicios_s[k0])
            detalhe = f"{NOMES_DOS_INDICES[nome]}: {numero(pico / mediana, 1)}× a mediana ({k1 - k0} janela(s))"
            duracao = float(q.inicios_s[k1 - 1] + duracoes[k1 - 1]) - inicio_s
            lista.append(Evento("supraharmonicos", inicio_s, duracao, pico, detalhe))
    return lista


def _do_registro(cabecalho: CabecalhoArquivo | None) -> list[Evento]:
    """O que o ``ler_adc`` registrou de perdido no cabeçalho da captura (sem instante)."""
    lista = []
    for campo, texto in (
        ("buffers_sobrescritos", "buffer(s) sobrescrito(s): amostras perdidas"),
        ("amostras_atrasadas", "amostra(s) atrasada(s): a PRU não acompanhou a taxa"),
    ):
        n = getattr(cabecalho, campo, None)
        if n:
            lista.append(Evento("cabecalho", math.nan, math.nan, float(n), f"{n} {texto}"))
    return lista
