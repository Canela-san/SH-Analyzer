"""As outras etapas da cadeia: o RMS móvel, a envoltória, a frequência instantânea e a expressão."""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property, lru_cache
from typing import TYPE_CHECKING, ClassVar

import numpy as np

from ..erros import ErroSHAN
from ..sinal_em_blocos import MARGEM_MAXIMA
from ._etapa import ContextoDaCadeia, Etapa, EtapaInvalida, _avisar, _finito
from ._etapas import Filtro, _hz

if TYPE_CHECKING:
    from ..expressao import ContaCompilada


@dataclass(frozen=True)
class RMSMovel(Etapa):
    """O RMS numa janela centrada de ``janela_ms`` (um ciclo de 60 Hz, por padrão): ``sqrt`` da média móvel de x²,
    pela soma acumulada em ``float64``. Num seno puro com a janela de ciclos inteiros, a amplitude ÷ √2."""

    tipo: ClassVar[str] = "rms_movel"
    classe: ClassVar[str] = "memoria"
    janela_ms: float = 1000.0 / 60.0

    def __post_init__(self) -> None:
        super().__post_init__()
        if not _finito(self.janela_ms) or self.janela_ms <= 0:
            raise EtapaInvalida(f"a janela do RMS móvel precisa ser positiva, em ms (recebido {self.janela_ms!r})")
        object.__setattr__(self, "janela_ms", float(self.janela_ms))

    def amostras(self, taxa_hz: float) -> int:
        return max(1, round(self.janela_ms * 1e-3 * taxa_hz))

    def validar(self, contexto: ContextoDaCadeia) -> None:
        if self.amostras(contexto.taxa_hz) > MARGEM_MAXIMA:
            raise ErroSHAN(
                f"a janela do RMS móvel ({self.janela_ms:g} ms) passa de 10 s de amostras",
                o_que_fazer="Use uma janela menor.",
                ajuda="transformacoes",
            )

    def margem(self, contexto: ContextoDaCadeia) -> int:
        self.validar(contexto)
        return self.amostras(contexto.taxa_hz) // 2 + 1

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return math.nan

    def aplicar(self, sinal, contexto, media):
        n = len(sinal)
        w = self.amostras(contexto.taxa_hz)
        if n == 0:
            return sinal
        acumulado = np.concatenate(([0.0], np.cumsum(sinal * sinal)))
        centro = np.arange(n)
        a = np.clip(centro - w // 2, 0, n)
        b = np.clip(centro - w // 2 + w, 0, n)
        media2 = (acumulado[b] - acumulado[a]) / np.maximum(b - a, 1)
        return np.sqrt(np.maximum(media2, 0.0))

    def resumo(self) -> str:
        return f"RMS {self.janela_ms:.4g} ms"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "janela_ms": self.janela_ms}


_HILBERT_PERIODOS = 8
"""O FIR de Hilbert tem 8 períodos da menor frequência pedida: acima de ~2× ela, a envoltória erra menos de 0,1 %."""


@lru_cache(maxsize=16)
def _fir_de_hilbert(n: int) -> np.ndarray:
    """O transformador de Hilbert ideal (2/(πk) nos k ímpares) com a janela de Blackman, ``2n + 1`` coeficientes."""
    k = np.arange(-n, n + 1)
    h = np.zeros(2 * n + 1)
    impares = k % 2 != 0
    h[impares] = 2.0 / (np.pi * k[impares])
    return h * np.blackman(2 * n + 1)


@dataclass(frozen=True)
class Envoltoria(Etapa):
    """O módulo do sinal analítico, ``sqrt(x² + H{x}²)``, com a transformada de Hilbert por um FIR de fase zero
    (:func:`_fir_de_hilbert`, pela FFT em pedaços): a envoltória de uma modulação, de um transitório. ``freq_min_hz``
    é a menor frequência que ela acompanha (o comprimento do FIR sai dela)."""

    tipo: ClassVar[str] = "envoltoria"
    classe: ClassVar[str] = "memoria"
    freq_min_hz: float = 20.0

    def __post_init__(self) -> None:
        super().__post_init__()
        if not _finito(self.freq_min_hz) or self.freq_min_hz <= 0:
            raise EtapaInvalida(
                f"a frequência mínima da envoltória precisa ser positiva (recebido {self.freq_min_hz!r})"
            )
        object.__setattr__(self, "freq_min_hz", float(self.freq_min_hz))

    def meio(self, taxa_hz: float) -> int:
        return max(8, math.ceil(_HILBERT_PERIODOS * taxa_hz / self.freq_min_hz / 2))

    def validar(self, contexto: ContextoDaCadeia) -> None:
        if self.freq_min_hz >= contexto.taxa_hz / 4:
            raise ErroSHAN(
                f"a frequência mínima da envoltória ({_hz(self.freq_min_hz)}) tem de ficar abaixo de um "
                f"quarto da taxa ({_hz(contexto.taxa_hz / 4)})"
            )
        if self.meio(contexto.taxa_hz) > MARGEM_MAXIMA:
            raise ErroSHAN(
                "a frequência mínima da envoltória é baixa demais para esta taxa (o FIR passaria de 10 s de amostras)",
                o_que_fazer="Use uma frequência maior.",
                ajuda="transformacoes",
            )

    def margem(self, contexto: ContextoDaCadeia) -> int:
        self.validar(contexto)
        return self.meio(contexto.taxa_hz)

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return math.nan

    def aplicar(self, sinal, contexto, media):
        from scipy.signal import oaconvolve

        if len(sinal) == 0:
            return sinal
        h = _fir_de_hilbert(self.meio(contexto.taxa_hz))
        imaginaria = oaconvolve(sinal, h, mode="same")
        return np.hypot(sinal, imaginaria)

    def resumo(self) -> str:
        return f"envoltória ≥ {_hz(self.freq_min_hz)}"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "freq_min_hz": self.freq_min_hz}


@dataclass(frozen=True)
class FrequenciaInstantanea(Etapa):
    """A frequência, ciclo a ciclo: o sinal passa por um passa-faixa de fase zero em volta da fundamental
    (``0,5·f`` a ``2·f``, ordem 2) e os cruzamentos por zero subindo (interpolados entre as amostras) dão o período de
    cada ciclo; o valor de cada ciclo fica no meio dele, e entre um meio e outro a reta. Sem dois cruzamentos no
    trecho, a nominal. Na unidade Hz."""

    tipo: ClassVar[str] = "frequencia_instantanea"
    classe: ClassVar[str] = "memoria"
    nominal_hz: float = 60.0

    def __post_init__(self) -> None:
        super().__post_init__()
        if not _finito(self.nominal_hz) or self.nominal_hz <= 0:
            raise EtapaInvalida(f"a frequência nominal precisa ser positiva (recebido {self.nominal_hz!r})")
        object.__setattr__(self, "nominal_hz", float(self.nominal_hz))

    def _filtro(self) -> Filtro:
        return Filtro("passa_faixa", (0.5 * self.nominal_hz, 2.0 * self.nominal_hz), 2)

    def validar(self, contexto: ContextoDaCadeia) -> None:
        self._filtro().validar(contexto)

    def margem(self, contexto: ContextoDaCadeia) -> int:
        periodo = math.ceil(contexto.taxa_hz / (0.5 * self.nominal_hz))
        return min(MARGEM_MAXIMA, self._filtro().margem(contexto) + 3 * periodo)

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return math.nan

    def aplicar(self, sinal, contexto, media):
        n = len(sinal)
        if n == 0:
            return sinal
        x = self._filtro().aplicar(sinal, contexto, None)
        abaixo = x[:-1] < 0
        subidas = np.nonzero(abaixo & (x[1:] >= 0))[0]
        if len(subidas) < 2:
            return np.full(n, self.nominal_hz)
        y0, y1 = x[subidas], x[subidas + 1]
        instantes = subidas + y0 / (y0 - y1)  # em amostras: a reta entre as duas
        periodos = np.diff(instantes)
        meios = instantes[:-1] + periodos / 2
        f = float(contexto.taxa_hz) / periodos
        return np.interp(np.arange(n, dtype=np.float64), meios, f)

    def unidade(self, entrada: str) -> str:
        return "Hz"

    def resumo(self) -> str:
        return f"f inst. ({self.nominal_hz:g} Hz)"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "nominal_hz": self.nominal_hz}


@dataclass(frozen=True)
class Expressao(Etapa):
    """Uma conta com o traço e os outros canais da captura (TR-05): ``a`` é o traço na entrada desta etapa, ``c0``…
    os canais da captura na unidade física (sem a cadeia deles), amostra a amostra. A expressão é lida por
    :mod:`..expressao` (a lista do que vale, nunca ``eval``). ``unidade``: a da saída (vazia, a da entrada). Os valores
    sem número (uma divisão por zero, o log de um negativo) viram 0, com um aviso que diz quantos."""

    tipo: ClassVar[str] = "expressao"
    classe: ClassVar[str] = "afim"
    expressao: str = "a"
    unidade_da_saida: str = ""

    def __post_init__(self) -> None:
        super().__post_init__()
        from .. import expressao as ex

        try:
            self._conta  # noqa: B018  # compila agora: a expressão errada não entra na cadeia
        except ex.ExpressaoInvalida as e:
            raise EtapaInvalida(str(e)) from None
        if self.unidade_da_saida:
            try:
                object.__setattr__(self, "unidade_da_saida", ex.validar_simbolo(self.unidade_da_saida))
            except ex.UnidadeInvalida as e:
                raise EtapaInvalida(f"a unidade da expressão: {e}") from None

    @cached_property
    def _conta(self) -> ContaCompilada:
        from .. import expressao as ex

        return ex.compilar(self.expressao)

    @property
    def canais(self) -> tuple[int, ...]:
        return self._conta.canais

    def validar(self, contexto: ContextoDaCadeia) -> None:
        if not self.canais:
            return
        if contexto.ler_canal is None:
            raise ErroSHAN("a expressão usa outros canais, e aqui não há a captura para lê-los")
        fora = [c for c in self.canais if c >= contexto.n_canais]
        if fora:
            raise ErroSHAN(
                f"a expressão usa c{fora[0]}, e a captura tem {contexto.n_canais} canal(is) "
                f"(c0 a c{contexto.n_canais - 1})"
            )

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return self._conta.ganho_em_a

    def aplicar(self, sinal, contexto, media):
        return self.aplicar_em(sinal, contexto, media, None)

    def aplicar_em(self, sinal, contexto, media, inicio):
        canais = {}
        if self.canais:
            if inicio is None:
                raise ErroSHAN("a expressão com outros canais precisa saber em que ponto da captura está")
            self.validar(contexto)
            ler = contexto.ler_canal
            assert ler is not None  # o validar já conferiu
            for c in self.canais:
                canais[c] = np.asarray(ler(c, inicio, inicio + len(sinal)), dtype=np.float64)
        y = np.asarray(self._conta(sinal, canais), dtype=np.float64)
        if y.shape != sinal.shape:
            y = np.broadcast_to(y, sinal.shape).copy()
        ruins = ~np.isfinite(y)
        if ruins.any():
            y = np.where(ruins, 0.0, y)
            _avisar(
                f"a expressão {self.expressao} não deu número em {int(ruins.sum())} amostra(s) (uma divisão por "
                "zero, o log de um negativo): ficaram em 0"
            )
        return y

    def unidade(self, entrada: str) -> str:
        return self.unidade_da_saida or entrada

    def resumo(self) -> str:
        return f"= {self.expressao}"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "expressao": self.expressao, "unidade_da_saida": self.unidade_da_saida}
