"""Os sinais sintéticos (CIE-07): uma rede com o que se quer estudar somado a ela, com cada valor conhecido, para conferir um
método de análise e para ensinar.

Um :class:`SinalSintetico` soma a fundamental e os harmônicos, os tons (parados, modulados em amplitude ou varrendo a
frequência), as bandas de ruído, o ruído branco e os eventos (afundamentos, interrupções e transitórios oscilatórios).
Ele é uma **receita**: cada amostra depende só da posição dela e da ``semente``, e ``valores(a, b)`` dá as mesmas amostras
qualquer que seja o trecho pedido. Por isso um sinal longo é gravado aos pedaços, com a memória de um bloco.

:func:`gravar` escreve um ``.h5`` que abre como captura. Com um :class:`Conversor`, o sinal passa antes por ele: o ruído, a
faixa (o que passa dela satura) e os 16 bits do ADS8688. Sem um, cada canal ocupa os 16 bits inteiros.

Depende de: ``erros``, ``hdf5``, ``importacao``, ``incerteza``, ``constantes``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from .constantes import GRANDEZA_CORRENTE, GRANDEZA_TENSAO
from .erros import ErroSHAN, conferir_cancelamento
from .hdf5 import gravar_amostras_importadas
from .importacao import CanalImportado, Importado, gravar_como_captura
from .incerteza import ADS8688, CadeiaDeMedida

BLOCO_DO_RUIDO = 1 << 16
"""O ruído sai em blocos deste tamanho, cada um com a própria semente: é o que o faz igual em qualquer trecho."""
AMOSTRAS_POR_BLOCO = 1 << 20
ORIGEM = "sinal sintético"


def _positivo(nome: str, valor: float, *, zero: bool = False) -> None:
    if not math.isfinite(valor) or valor < 0 or (valor == 0 and not zero):
        raise ErroSHAN(f"{nome} precisa ser {'zero ou ' if zero else ''}um número positivo (recebido {valor:g}).")


@dataclass(frozen=True)
class Harmonico:
    """``pct``: por cento da fundamental; ``fase_graus``: no referencial seno da fundamental."""

    ordem: int
    pct: float
    fase_graus: float = 0.0

    def __post_init__(self) -> None:
        if self.ordem < 2:
            raise ErroSHAN(f"a ordem de um harmônico começa em 2 (recebido {self.ordem}).")
        _positivo(f"o {self.ordem}º harmônico", self.pct, zero=True)


@dataclass(frozen=True)
class Tom:
    """Um tom de valor RMS ``rms``. ``ate_hz``: a frequência varre em linha reta até ela no fim do sinal. ``am_hz`` e
    ``am_pct``: a modulação em amplitude (o ``rms`` é o da portadora)."""

    frequencia_hz: float
    rms: float
    fase_graus: float = 0.0
    ate_hz: float | None = None
    am_hz: float = 0.0
    am_pct: float = 0.0

    def __post_init__(self) -> None:
        _positivo("a frequência de um tom", self.frequencia_hz)
        _positivo("o RMS de um tom", self.rms, zero=True)
        _positivo("a frequência da modulação", self.am_hz, zero=True)
        if self.ate_hz is not None:
            _positivo("a frequência final de um tom", self.ate_hz)
        if not 0 <= self.am_pct <= 100:
            raise ErroSHAN(f"a profundidade da modulação vai de 0 a 100 % (recebido {self.am_pct:g}).")


@dataclass(frozen=True)
class BandaDeRuido:
    """Ruído gaussiano entre duas frequências, com o valor RMS ``rms`` na banda inteira."""

    de_hz: float
    ate_hz: float
    rms: float

    def __post_init__(self) -> None:
        _positivo("o começo de uma banda", self.de_hz)
        _positivo("o RMS de uma banda", self.rms, zero=True)
        if not self.ate_hz > self.de_hz:
            raise ErroSHAN(f"uma banda de ruído precisa de início < fim ({self.de_hz:g} a {self.ate_hz:g} Hz).")


@dataclass(frozen=True)
class Afundamento:
    """A fundamental e os harmônicos multiplicados por ``nivel_pct`` durante o evento: 70 é um afundamento, 120 uma
    elevação, 0 uma interrupção."""

    inicio_s: float
    duracao_s: float
    nivel_pct: float = 70.0

    def __post_init__(self) -> None:
        _positivo("o início de um evento", self.inicio_s, zero=True)
        _positivo("a duração de um evento", self.duracao_s)
        _positivo("o nível de um afundamento", self.nivel_pct, zero=True)


@dataclass(frozen=True)
class Transitorio:
    """Uma oscilação amortecida de ``pico`` na unidade do sinal: cai a 37 % em ``duracao_s``."""

    inicio_s: float
    duracao_s: float
    frequencia_hz: float
    pico: float

    def __post_init__(self) -> None:
        _positivo("o início de um evento", self.inicio_s, zero=True)
        _positivo("a duração de um evento", self.duracao_s)
        _positivo("a frequência de um transitório", self.frequencia_hz)


@dataclass(frozen=True)
class SinalSintetico:
    """A receita de um canal, na unidade dele (``rms`` é o da fundamental; 0 tira a rede)."""

    taxa_hz: float = 400_000.0
    duracao_s: float = 1.0
    fundamental_hz: float = 60.0
    rms: float = 127.0
    fase_graus: float = 0.0
    media: float = 0.0
    harmonicos: tuple[Harmonico, ...] = ()
    tons: tuple[Tom, ...] = ()
    bandas: tuple[BandaDeRuido, ...] = ()
    ruido_rms: float = 0.0
    afundamentos: tuple[Afundamento, ...] = ()
    transitorios: tuple[Transitorio, ...] = ()
    semente: int = 0

    def __post_init__(self) -> None:
        _positivo("a taxa", self.taxa_hz)
        _positivo("a duração", self.duracao_s)
        _positivo("a fundamental", self.fundamental_hz)
        _positivo("o RMS da fundamental", self.rms, zero=True)
        _positivo("o ruído", self.ruido_rms, zero=True)
        if len(self) < 2:
            raise ErroSHAN("o sinal precisa de pelo menos 2 amostras: aumente a duração ou a taxa.")
        nyquist = self.taxa_hz / 2
        pedidas = [self.fundamental_hz * h.ordem for h in self.harmonicos] + [b.ate_hz for b in self.bandas]
        pedidas += [max(t.frequencia_hz, t.ate_hz or 0.0) + t.am_hz for t in self.tons]
        pedidas += [t.frequencia_hz for t in self.transitorios] + [self.fundamental_hz]
        if max(pedidas) >= nyquist:
            raise ErroSHAN(
                f"uma componente de {max(pedidas):g} Hz não cabe na taxa de {self.taxa_hz:g} Hz (a Nyquist é {nyquist:g} Hz)."
            )

    # ------------------------------------------------------------------ as amostras

    def __len__(self) -> int:
        return int(round(self.duracao_s * self.taxa_hz))

    def __getitem__(self, trecho: slice) -> np.ndarray:
        a, b, _passo = trecho.indices(len(self))
        return self.valores(a, b)

    def valores(self, a: int, b: int) -> np.ndarray:
        """As amostras ``[a, b)``, em ``float64``."""
        t = np.arange(a, b, dtype=np.float64) / self.taxa_hz
        y = self._rede(t)
        for evento in self.afundamentos:
            dentro = (t >= evento.inicio_s) & (t < evento.inicio_s + evento.duracao_s)
            y[dentro] *= evento.nivel_pct / 100
        y += self.media
        for tom in self.tons:
            y += self._tom(tom, t)
        for evento in self.transitorios:
            desde = t - evento.inicio_s
            depois = desde >= 0
            x = desde[depois]
            y[depois] += evento.pico * np.exp(-x / evento.duracao_s) * np.sin(2 * np.pi * evento.frequencia_hz * x)
        if self.ruido_rms:
            y += self.ruido_rms * self._branco(a, b, 0)
        for k, banda in enumerate(self.bandas, start=1):
            y += self._banda(banda, a, b, k)
        return y

    def _rede(self, t: np.ndarray) -> np.ndarray:
        w = 2 * np.pi * self.fundamental_hz * t + math.radians(self.fase_graus)
        y = np.sin(w)
        for h in self.harmonicos:
            y += h.pct / 100 * np.sin(h.ordem * w + math.radians(h.fase_graus))
        return y * (self.rms * math.sqrt(2))

    def _tom(self, tom: Tom, t: np.ndarray) -> np.ndarray:
        subida = 0.0 if tom.ate_hz is None else (tom.ate_hz - tom.frequencia_hz) / self.duracao_s
        y = np.sin(2 * np.pi * (tom.frequencia_hz * t + subida * t * t / 2) + math.radians(tom.fase_graus))
        if tom.am_pct and tom.am_hz:
            y *= 1 + tom.am_pct / 100 * np.cos(2 * np.pi * tom.am_hz * t)
        return y * (tom.rms * math.sqrt(2))

    def frequencia_do_tom(self, tom: Tom, t: np.ndarray) -> np.ndarray:
        """A frequência instantânea de um tom (a resposta certa de quem segue uma varredura)."""
        subida = 0.0 if tom.ate_hz is None else (tom.ate_hz - tom.frequencia_hz) / self.duracao_s
        return tom.frequencia_hz + subida * np.asarray(t, dtype=np.float64)

    def _branco(self, a: int, b: int, qual: int) -> np.ndarray:
        """Ruído branco de RMS 1 em ``[a, b)`` (``a`` pode ser negativo: a margem do filtro de uma banda)."""
        partes = []
        for k in range(a // BLOCO_DO_RUIDO, (b - 1) // BLOCO_DO_RUIDO + 1):
            inicio = k * BLOCO_DO_RUIDO
            bloco = np.random.default_rng([self.semente & 0xFFFFFFFF, qual, k + 1]).standard_normal(BLOCO_DO_RUIDO)
            partes.append(bloco[max(a - inicio, 0) : min(b - inicio, BLOCO_DO_RUIDO)])
        return np.concatenate(partes)

    def _banda(self, banda: BandaDeRuido, a: int, b: int, qual: int) -> np.ndarray:
        h = _filtro_da_banda(banda.de_hz / self.taxa_hz, banda.ate_hz / self.taxa_hz)
        margem = len(h) // 2
        branco = self._branco(a - margem, b + margem, qual)
        oitavo = 1 << max((len(branco) - 1).bit_length() - 3, 0)
        n = -(-len(branco) // oitavo) * oitavo  # rápido na FFT e quase sem sobra
        # A volta do fim da convolução cai nas amostras da margem, que são descartadas.
        filtrado = np.fft.irfft(np.fft.rfft(branco, n) * np.fft.rfft(h, n), n)
        return banda.rms * filtrado[2 * margem : 2 * margem + b - a]

    # ------------------------------------------------------------------ a receita em texto

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> SinalSintetico:
        """A receita de :meth:`para_dict`; um campo desconhecido é recusado (um nome errado não some em silêncio)."""
        listas: dict[str, Any] = {
            "harmonicos": Harmonico,
            "tons": Tom,
            "bandas": BandaDeRuido,
            "afundamentos": Afundamento,
            "transitorios": Transitorio,
        }
        try:
            campos: dict[str, Any] = {
                k: tuple(listas[k](**item) for item in v) if k in listas else v for k, v in dados.items()
            }
            return cls(**campos)
        except TypeError as e:
            raise ErroSHAN(f"a receita do sinal não serve: {e}") from e


@lru_cache(maxsize=16)
def _filtro_da_banda(de: float, ate: float) -> np.ndarray:
    """O FIR passa-faixa (frequências em fração da taxa; o seno cardinal com a janela de Hamming) com energia 1: ruído
    branco de RMS 1 sai com RMS 1. Só com o NumPy: a prévia da interface o usa antes de o SciPy estar carregado."""
    n = int(min(max(16 / (ate - de), 1023), 32_767)) | 1
    x = np.arange(n) - n // 2
    h = (2 * ate * np.sinc(2 * ate * x) - 2 * de * np.sinc(2 * de * x)) * np.hamming(n)
    return h / math.sqrt(float(np.dot(h, h)))


# ------------------------------------------------------------------ o conversor


@dataclass(frozen=True)
class Conversor:
    """O ADS8688 na frente do sinal: a faixa total (20,48, 10,24 ou 5,12 V) e o ``ganho`` (a unidade do sinal por volt no
    pino). Soma o ruído do datasheet, satura no fim da faixa e arredonda para 16 bits."""

    faixa_v: float = 20.48
    ganho: float = 1.0
    com_ruido: bool = True

    def __post_init__(self) -> None:
        if self.faixa_v not in ADS8688.offset_v:
            raise ErroSHAN(f"o ADS8688 não tem a faixa de {self.faixa_v:g} V (use 20.48, 10.24 ou 5.12).")
        _positivo("o ganho", self.ganho)

    @property
    def fim_da_faixa(self) -> float:
        """O maior valor que cabe, na unidade do sinal."""
        return self.faixa_v / 2 * self.ganho

    @cached_property
    def ruido_rms(self) -> float:
        """O do conversor, na unidade do sinal, sem o da quantização (que o arredondamento já faz)."""
        if not self.com_ruido:
            return 0.0
        medida = CadeiaDeMedida(ADS8688, self.faixa_v, self.ganho, 1.0)
        return math.sqrt(max(medida.ruido**2 - medida.lsb**2 / 12, 0.0))

    def codigos(self, valores: np.ndarray, ruido: np.ndarray | None = None) -> np.ndarray:
        """Os códigos (``int16``, o 0 no meio da faixa)."""
        com = valores if ruido is None else valores + self.ruido_rms * ruido
        return np.clip(np.round(com / self.fim_da_faixa * 32768), -32768, 32767).astype("<i2")


@dataclass(frozen=True)
class CanalSintetico:
    nome: str
    sinal: SinalSintetico
    unidade: str = "V"
    conversor: Conversor | None = field(default=None)


def gravar(
    canais: Sequence[CanalSintetico],
    destino: Path,
    *,
    versao_codigo: str = "",
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> Path:
    """Os canais (da mesma taxa e duração) num ``.h5`` que abre como captura, com a receita de cada um no nome da origem.
    Todos com o conversor, ou nenhum."""
    if not canais:
        raise ErroSHAN("nenhum canal para gerar.")
    primeiro = canais[0].sinal
    if any(c.sinal.taxa_hz != primeiro.taxa_hz or len(c.sinal) != len(primeiro) for c in canais):
        raise ErroSHAN("os canais de um sinal sintético precisam ter a mesma taxa e a mesma duração.")
    conversores = [c.conversor for c in canais if c.conversor is not None]
    if conversores and len(conversores) != len(canais):
        raise ErroSHAN("ou todos os canais passam pelo conversor, ou nenhum.")
    origem = f"{ORIGEM} {json.dumps([c.sinal.para_dict() for c in canais], ensure_ascii=False)}"
    if not conversores:
        importado = Importado(
            tuple(CanalImportado(c.nome, c.sinal, c.unidade) for c in canais), primeiro.taxa_hz, origem
        )
        return gravar_como_captura(
            importado, destino, versao_codigo=versao_codigo, progresso=progresso, cancelado=cancelado
        )
    n = len(primeiro)

    def codigos() -> Iterator[np.ndarray]:
        for a in range(0, n, AMOSTRAS_POR_BLOCO):
            conferir_cancelamento(cancelado)
            b = min(n, a + AMOSTRAS_POR_BLOCO)
            quadros = np.empty((b - a, len(canais)), dtype="<i2")
            for j, (canal, conversor) in enumerate(zip(canais, conversores, strict=True)):
                ruido = canal.sinal._branco(a, b, 1000 + j) if conversor.com_ruido else None
                quadros[:, j] = conversor.codigos(canal.sinal.valores(a, b), ruido)
            yield quadros
            if progresso is not None:
                progresso(min(0.99, b / n))

    return gravar_amostras_importadas(
        destino,
        codigos(),
        n,
        faixas=[c.fim_da_faixa for c in conversores],
        offsets=[0.0] * len(canais),
        grandezas=[GRANDEZA_CORRENTE if c.unidade == "A" else GRANDEZA_TENSAO for c in canais],
        taxa_total_hz=primeiro.taxa_hz * len(canais),
        nomes=[c.nome for c in canais],
        origem=origem,
        versao_codigo=versao_codigo,
    )


def receitas_de(origem: str | None) -> tuple[SinalSintetico, ...]:
    """As receitas que :func:`gravar` deixou na origem de um ``.h5`` (``OrigemDoHdf5.importado_de``); vazia noutro."""
    if not origem or not origem.startswith(ORIGEM + " "):
        return ()
    return tuple(SinalSintetico.de_dict(d) for d in json.loads(origem[len(ORIGEM) + 1 :]))


# ------------------------------------------------------------------ os modelos prontos


_IMPARES = (Harmonico(3, 2.0), Harmonico(5, 3.0, 180.0), Harmonico(7, 1.5))
MODELOS: dict[str, SinalSintetico] = {
    "A rede limpa": SinalSintetico(harmonicos=_IMPARES, ruido_rms=0.01),
    "Um inversor e drivers de LED": SinalSintetico(
        harmonicos=_IMPARES,
        tons=(Tom(16_000, 0.8, am_hz=120, am_pct=30), Tom(32_000, 0.2)),
        bandas=(BandaDeRuido(38_000, 44_000, 0.3),),
        ruido_rms=0.01,
    ),
    "Dois tons próximos": SinalSintetico(tons=(Tom(20_000, 0.5), Tom(20_030, 0.5)), ruido_rms=0.01, duracao_s=2.0),
    "Uma frequência que varre": SinalSintetico(tons=(Tom(30_000, 0.5, ate_hz=60_000),), ruido_rms=0.02, duracao_s=5.0),
    "Um afundamento e um transitório": SinalSintetico(
        harmonicos=_IMPARES,
        afundamentos=(Afundamento(0.5, 0.2, 60.0),),
        transitorios=(Transitorio(1.2, 0.001, 5_000, 80.0),),
        ruido_rms=0.01,
        duracao_s=2.0,
    ),
    "Só o ruído do conversor": SinalSintetico(rms=0.0),
}
"""Os pontos de partida do gerador da interface, pelo nome."""
