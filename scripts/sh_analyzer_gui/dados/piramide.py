"""A pirâmide mín/máx de um sinal (docs/gui-plan.md, seção 6.4).

Um gráfico tem ~1 600 colunas de pixel; uma captura de 1 h a 400 kS/s tem 720 milhões de amostras por canal. Para
desenhar qualquer trecho, em qualquer zoom, sem ler a captura inteira a cada quadro, a pirâmide guarda o mínimo e o
máximo de blocos cada vez maiores:

* o nível 0 guarda, para cada bloco de :data:`BLOCO_BASE` (32) amostras, o mínimo e o máximo;
* cada nível seguinte junta :data:`FATOR` (8) blocos do anterior (256, 2 048, 16 384... amostras por bloco);
* os níveis param quando o último tem menos de :data:`MIN_BLOCOS` (16) blocos.

O espaço extra é ~7 % do sinal (os níveis somam 2/32 x 8/7 dos valores, no mesmo tipo do sinal). Os mínimos e máximos
são **exatos**: a consulta (``consulta.py``) completa as bordas da janela com as amostras de verdade, e nenhum pico
some em nenhum zoom.

**O tipo é o do sinal.** Nas capturas, ``uint16`` em binário com deslocamento (o formato do ADS8688) ou ``int16``: a
ordem dos códigos é a mesma dos valores com sinal, então o mínimo e o máximo dos códigos crus valem, e a conversão
para volts (afim) fica para a consulta. Em sinais de ponto flutuante (importados ou derivados), um ``NaN`` não
contamina o bloco: o mínimo e o máximo ignoram os ``NaN`` (só um bloco inteiro de ``NaN`` dá ``NaN``).

Nada aqui importa o Qt. A construção roda onde quem chama quiser (uma thread do ``QThreadPool``, um processo), com
um retorno de progresso e um pedido de cancelamento. Cancelada, ela levanta o ``Cancelado`` do motor (o mesmo das
contas de frequência da ``supraharmonicos.api``): o gerenciador de tarefas reconhece um só.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

import numpy as np
from supraharmonicos.api import Cancelado

BLOCO_BASE = 32
"""Amostras por bloco no nível 0."""
FATOR = 8
"""Blocos de um nível que viram um bloco do nível seguinte."""
MIN_BLOCOS = 2 * FATOR
"""Um nível novo só é feito se o anterior tiver pelo menos isso de blocos."""
AMOSTRAS_POR_LEITURA = BLOCO_BASE * (1 << 20)
"""Amostras por canal lidas de cada vez na construção (~32 M: 64 MB por canal em int16)."""
AMOSTRAS_NO_CACHE = BLOCO_BASE * (1 << 12)
"""Amostras por canal reduzidas de cada vez (128 K: 256 KB em int16, dentro do L2)."""
MAXIMO_DE_THREADS = 4
"""Acima disso, a memória não acompanha."""


def threads_da_construcao(ocupada: bool = False, nucleos: int | None = None) -> int:
    """Em quantas threads construir: até 4, com um núcleo livre para a interface e outro para o resto do aplicativo.
    ``ocupada``: uma conta pesada (as FFTs já usam todos os núcleos) ou uma captura chegando da placa, e então uma só."""
    nucleos = nucleos if nucleos is not None else os.cpu_count() or 1
    return 1 if ocupada else max(1, min(MAXIMO_DE_THREADS, nucleos - 2))


@dataclass(frozen=True, eq=False)
class Nivel:
    """Um nível da pirâmide: o mínimo e o máximo de cada bloco de ``bloco`` amostras.

    O último bloco pode ser incompleto (o sinal raramente é múltiplo do bloco): ele cobre o que sobrou."""

    bloco: int
    minimos: np.ndarray
    maximos: np.ndarray

    def __len__(self) -> int:
        return len(self.minimos)


@dataclass(frozen=True, eq=False)
class Piramide:
    """Os níveis de um canal, do mais fino (``niveis[0]``, blocos de 32 amostras) ao mais grosso."""

    n_amostras: int
    dtype: np.dtype
    niveis: tuple[Nivel, ...]

    @property
    def nbytes(self) -> int:
        return sum(n.minimos.nbytes + n.maximos.nbytes for n in self.niveis)

    def nivel_para(self, amostras_por_coluna: float, blocos_por_coluna: int = 2) -> Nivel | None:
        """O nível mais grosso com pelo menos ``blocos_por_coluna`` blocos por coluna de pixel; ``None`` se nem o
        nível 0 serve (a janela tem tão poucas amostras por coluna que é melhor lê-las direto)."""
        escolhido = None
        for nivel in self.niveis:
            if nivel.bloco * blocos_por_coluna <= amostras_por_coluna:
                escolhido = nivel
            else:
                break
        return escolhido


def _reduzir(blocos: np.ndarray, flutuante: bool) -> tuple[np.ndarray, np.ndarray]:
    """Mínimo e máximo de cada linha de ``blocos`` (2-D). Em ponto flutuante, ignorando os ``NaN``."""
    if flutuante:
        return np.fmin.reduce(blocos, axis=1), np.fmax.reduce(blocos, axis=1)
    return blocos.min(axis=1), blocos.max(axis=1)


def _reduzir_com_sobra(
    valores_min: np.ndarray, valores_max: np.ndarray, tamanho: int, flutuante: bool
) -> tuple[np.ndarray, np.ndarray]:
    """Junta grupos de ``tamanho`` valores; o grupo final incompleto (se houver) vira um bloco também."""
    cheios = len(valores_min) // tamanho * tamanho
    mn, _ = _reduzir(valores_min[:cheios].reshape(-1, tamanho), flutuante)
    _, mx = _reduzir(valores_max[:cheios].reshape(-1, tamanho), flutuante)
    if cheios < len(valores_min):
        resto_min, _ = _reduzir(valores_min[cheios:].reshape(1, -1), flutuante)
        _, resto_max = _reduzir(valores_max[cheios:].reshape(1, -1), flutuante)
        mn, mx = np.concatenate([mn, resto_min]), np.concatenate([mx, resto_max])
    return mn, mx


def _niveis_acima(base_min: np.ndarray, base_max: np.ndarray, flutuante: bool) -> list[Nivel]:
    niveis = [Nivel(BLOCO_BASE, base_min, base_max)]
    while len(niveis[-1]) >= MIN_BLOCOS:
        anterior = niveis[-1]
        mn, mx = _reduzir_com_sobra(anterior.minimos, anterior.maximos, FATOR, flutuante)
        niveis.append(Nivel(anterior.bloco * FATOR, mn, mx))
    return niveis


def _fatias(inicio: int, fim: int, quantas: int) -> list[tuple[int, int]]:
    """``[inicio, fim)`` em até ``quantas`` fatias, cada uma começando num bloco."""
    passo = max(1, -(-(fim - inicio) // (max(1, quantas) * BLOCO_BASE))) * BLOCO_BASE
    return [(a, min(fim, a + passo)) for a in range(inicio, fim, passo)]


def _vetor_validado(amostras: np.ndarray | Sequence, n_canais: int, amostras_por_leitura: int) -> np.ndarray:
    """As amostras como um vetor 1-D, com os parâmetros da leitura conferidos."""
    if n_canais < 1:
        raise ValueError(f"n_canais deve ser >= 1 (recebido {n_canais}).")
    if amostras_por_leitura < BLOCO_BASE or amostras_por_leitura % BLOCO_BASE:
        raise ValueError(f"amostras_por_leitura deve ser múltiplo de {BLOCO_BASE} (recebido {amostras_por_leitura}).")
    dados = amostras if isinstance(amostras, np.ndarray) else np.asarray(amostras)
    if dados.ndim != 1:
        raise ValueError(f"as amostras devem ser um vetor 1-D (recebido {dados.ndim}-D).")
    return dados


def _nivel_zero(
    dados: np.ndarray, n_canais: int, base_min: list[np.ndarray], base_max: list[np.ndarray], inicio: int, fim: int
) -> None:
    """Escreve em ``base_min`` e ``base_max`` o nível 0 das amostras ``[inicio, fim)`` de cada canal (``inicio`` no começo
    de um bloco), aos pedaços que cabem no cache do processador: o mínimo e o máximo leem a memória uma vez só."""
    flutuante = np.issubdtype(dados.dtype, np.floating)
    for a in range(inicio, fim, AMOSTRAS_NO_CACHE):
        b = min(a + AMOSTRAS_NO_CACHE, fim)
        quadros = np.asarray(dados[a * n_canais : b * n_canais]).reshape(-1, n_canais)
        primeiro, cheios = a // BLOCO_BASE, (b - a) // BLOCO_BASE * BLOCO_BASE
        for c in range(n_canais):
            canal = np.ascontiguousarray(quadros[:, c])
            if cheios:
                mn, mx = _reduzir(canal[:cheios].reshape(-1, BLOCO_BASE), flutuante)
                base_min[c][primeiro : primeiro + len(mn)] = mn
                base_max[c][primeiro : primeiro + len(mx)] = mx
            if cheios < len(canal):  # o bloco final incompleto (só no fim do sinal)
                mn, mx = _reduzir(canal[cheios:].reshape(1, -1), flutuante)
                base_min[c][-1], base_max[c][-1] = mn[0], mx[0]


def construir(
    amostras: np.ndarray | Sequence,
    n_canais: int = 1,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
    amostras_por_leitura: int = AMOSTRAS_POR_LEITURA,
    threads: int | Callable[[], int] = 1,
) -> list[Piramide]:
    """As pirâmides de todos os canais de um sinal intercalado, numa passada só pelo arquivo.

    ``amostras`` é o vetor 1-D das amostras na ordem do arquivo (um ``np.memmap``, de preferência): com ``n_canais``
    canais, a amostra ``i`` é do canal ``i % n_canais``. Um quadro final incompleto (o arquivo cortado no meio de
    uma varredura) é ignorado, como na leitura das capturas.

    Lê ``amostras_por_leitura`` amostras por canal de cada vez (múltiplo de :data:`BLOCO_BASE`). Depois de cada
    leitura chama ``progresso(fração)``; antes de cada uma, ``cancelado()``, e levanta :class:`Cancelado` se ele
    devolver verdadeiro. Devolve uma :class:`Piramide` por canal, na ordem dos canais no arquivo.

    ``threads`` (ou a função que o diz a cada leitura): em quantas threads cada leitura se divide (DES-10). O NumPy
    solta o GIL na redução, cada thread escreve nos blocos da fatia dela, e o resultado é o mesmo de uma só.
    """
    dados = _vetor_validado(amostras, n_canais, amostras_por_leitura)
    dtype = dados.dtype
    flutuante = np.issubdtype(dtype, np.floating)
    n = len(dados) // n_canais
    if n == 0:
        return [Piramide(0, dtype, ()) for _ in range(n_canais)]

    n_blocos = -(-n // BLOCO_BASE)
    base_min = [np.empty(n_blocos, dtype) for _ in range(n_canais)]
    base_max = [np.empty(n_blocos, dtype) for _ in range(n_canais)]

    fazer = partial(_nivel_zero, dados, n_canais, base_min, base_max)
    with ThreadPoolExecutor(MAXIMO_DE_THREADS, thread_name_prefix="piramide") as pool:
        for inicio in range(0, n, amostras_por_leitura):
            if cancelado is not None and cancelado():
                raise Cancelado("construção da pirâmide cancelada")
            fim = min(inicio + amostras_por_leitura, n)
            quantas = threads() if callable(threads) else threads
            fatias = _fatias(inicio, fim, min(quantas, MAXIMO_DE_THREADS))
            outras = [pool.submit(fazer, a, b) for a, b in fatias[1:]]
            fazer(*fatias[0])  # uma das fatias é desta thread
            for outra in outras:
                outra.result()
            if progresso is not None:
                progresso(fim / n)
    return [Piramide(n, dtype, tuple(_niveis_acima(base_min[c], base_max[c], flutuante))) for c in range(n_canais)]


class ConstrutorIncremental:
    """A pirâmide de um sinal que chega aos pedaços, em ordem (a materialização de um traço, bloco a bloco).

    ``acrescentar(valores)`` recebe as próximas amostras; todo pedaço, menos o último, precisa ter um múltiplo de
    :data:`BLOCO_BASE` amostras (os blocos do nível 0 não cruzam os pedaços). ``piramide()`` devolve, a qualquer
    momento, a pirâmide do que já chegou (o traço se preenche enquanto a materialização roda): o nível 0 está pronto,
    e os de cima saem dele (~1/32 das amostras, rápido). Os mínimos e máximos são os mesmos de :func:`construir`
    sobre o sinal inteiro."""

    def __init__(self, n_amostras: int, dtype):
        self.n_amostras = int(n_amostras)
        self.dtype = np.dtype(dtype)
        self._flutuante = np.issubdtype(self.dtype, np.floating)
        n_blocos = -(-self.n_amostras // BLOCO_BASE)
        self._min = np.empty(n_blocos, self.dtype)
        self._max = np.empty(n_blocos, self.dtype)
        self.recebidas = 0

    def acrescentar(self, valores: np.ndarray) -> None:
        valores = np.asarray(valores, dtype=self.dtype)
        if self.recebidas + len(valores) > self.n_amostras:
            raise ValueError(f"amostras demais: {self.recebidas + len(valores)} de {self.n_amostras}")
        if self.recebidas % BLOCO_BASE:
            raise ValueError(f"só o último pedaço pode ter um número de amostras fora do múltiplo de {BLOCO_BASE}")
        b0 = self.recebidas // BLOCO_BASE
        cheios = len(valores) // BLOCO_BASE * BLOCO_BASE
        if cheios:
            mn, mx = _reduzir(np.ascontiguousarray(valores[:cheios]).reshape(-1, BLOCO_BASE), self._flutuante)
            self._min[b0 : b0 + len(mn)], self._max[b0 : b0 + len(mx)] = mn, mx
        if cheios < len(valores):
            mn, mx = _reduzir(np.ascontiguousarray(valores[cheios:]).reshape(1, -1), self._flutuante)
            self._min[b0 + cheios // BLOCO_BASE], self._max[b0 + cheios // BLOCO_BASE] = mn[0], mx[0]
        self.recebidas += len(valores)

    @property
    def completa(self) -> bool:
        return self.recebidas == self.n_amostras

    def piramide(self) -> Piramide:
        """A pirâmide das amostras recebidas até agora (com cópias: o construtor pode continuar recebendo)."""
        if self.recebidas == 0:
            return Piramide(0, self.dtype, ())
        k = -(-self.recebidas // BLOCO_BASE)
        niveis = _niveis_acima(self._min[:k].copy(), self._max[:k].copy(), self._flutuante)
        return Piramide(self.recebidas, self.dtype, tuple(niveis))
