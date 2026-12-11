"""A estatística de uma campanha (CIE-06): as bandas IEC de muitas capturas, em dias ou semanas, resumidas em intervalos do
relógio, com os percentis, a curva de duração e o mapa hora × banda.

**A agregação.** Cada intervalo guarda o RMS (a raiz da média dos quadrados) das janelas de ~200 ms que caem nele, por banda,
como nas séries de 150/180 ciclos e de 10 min do ``--bandas-iec-agregar`` (IEC 61000-4-30). A diferença é o começo: aqui os
intervalos são os do relógio (10 min: 00:00, 00:10...), o mesmo em todas as capturas, e não os do início de cada uma.
**A cobertura** diz quanto do intervalo tem dados: uma captura de 1 min a cada 10 cobre 10 %.

**Os percentis** são sobre os intervalos: o CP95 é o nível que a banda não passa em 95 % deles. Só há memória para o resumo
(uma semana de intervalos de 10 min são 1008 linhas): as janelas de cada captura são somadas e largadas.

Depende de: ``bandas_iec``, ``erros``.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np

from .bandas_iec import BandasIEC
from .erros import ErroSHAN

INTERVALOS_S = (3.0, 60.0, 600.0, 3600.0)
INTERVALO_PADRAO_S = 600.0
VALORES_MAXIMOS = 60_000_000  # intervalos × bandas: 480 MB de somas


@dataclass(frozen=True, eq=False)
class Campanha:
    """``niveis[intervalo, banda]`` (RMS, NaN sem dados), com o começo de cada intervalo em ``inicios_s`` (UTC, em segundos desde
    1970) e a ``cobertura`` (0 a 1)."""

    inicios_s: np.ndarray
    intervalo_s: float
    centros_hz: np.ndarray
    largura_hz: float
    niveis: np.ndarray
    cobertura: np.ndarray

    def com_cobertura(self, minima: float) -> Campanha:
        """Só os intervalos com pelo menos ``minima`` (0 a 1) de dados."""
        ficam = self.cobertura >= minima
        return replace(
            self, inicios_s=self.inicios_s[ficam], niveis=self.niveis[ficam], cobertura=self.cobertura[ficam]
        )

    def percentil(self, p: float) -> np.ndarray:
        """O nível de cada banda que ``p`` % dos intervalos não passam (NaN numa banda sem dados)."""
        return _por_banda(self.niveis, lambda v: np.percentile(v, p, axis=0))

    def rms(self) -> np.ndarray:
        """O RMS de cada banda na campanha inteira, com o mesmo peso para cada intervalo."""
        return _por_banda(self.niveis, lambda v: np.sqrt(np.mean(v**2, axis=0)))

    def maximo(self) -> np.ndarray:
        return _por_banda(self.niveis, lambda v: np.max(v, axis=0))

    def serie(self, banda_hz: float | None = None) -> np.ndarray:
        """O nível em cada intervalo: o da banda que contém ``banda_hz``, ou (sem ela) a soma quadrática de todas."""
        if banda_hz is not None:
            return self.niveis[:, self.banda(banda_hz)]
        com_dados = np.isfinite(self.niveis).any(axis=1)
        return np.where(com_dados, np.sqrt(np.nansum(self.niveis**2, axis=1)), np.nan)

    def banda(self, hz: float) -> int:
        i = int(np.argmin(np.abs(self.centros_hz - hz)))
        if abs(self.centros_hz[i] - hz) > self.largura_hz / 2 + 1e-6:
            raise ErroSHAN(
                f"nenhuma banda contém {hz:g} Hz: elas vão de {self.centros_hz[0]:g} a {self.centros_hz[-1]:g} Hz."
            )
        return i

    def curva_de_duracao(self, banda_hz: float | None = None) -> tuple[np.ndarray, np.ndarray]:
        """``(porcentagem do tempo, nível)``: o nível que a série alcança ou passa em cada porcentagem dos intervalos, do mais
        alto para o mais baixo."""
        nivel = self.serie(banda_hz)
        nivel = np.sort(nivel[np.isfinite(nivel)])[::-1]
        return 100.0 * np.arange(1, len(nivel) + 1) / max(len(nivel), 1), nivel

    def mapa_por_hora(self, fuso: datetime.tzinfo | None = None, percentil: float = 95.0) -> np.ndarray:
        """``mapa[hora, banda]``: o percentil dos intervalos que começam em cada hora do dia (a local, ou a do ``fuso``); NaN
        numa hora sem dados."""
        horas = np.array(
            [datetime.datetime.fromtimestamp(t, datetime.UTC).astimezone(fuso).hour for t in self.inicios_s], dtype=int
        )
        mapa = np.full((24, len(self.centros_hz)), np.nan)
        for hora in np.unique(horas):
            mapa[hora] = _por_banda(self.niveis[horas == hora], lambda v: np.percentile(v, percentil, axis=0))
        return mapa


def _por_banda(niveis: np.ndarray, conta: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """``conta`` em cada banda, só com os intervalos que têm dados nela."""
    if np.isfinite(niveis).all() and len(niveis):
        return conta(niveis)
    saida = np.full(niveis.shape[1], np.nan)
    for k in range(niveis.shape[1]):
        bons = niveis[np.isfinite(niveis[:, k]), k]
        if len(bons):
            saida[k] = conta(bons[:, None])[0]
    return saida


@dataclass(eq=False)
class SomadorDaCampanha:
    """Junta as bandas de cada captura (:meth:`juntar`) e dá a :class:`Campanha`. As capturas podem vir em qualquer ordem e com
    taxas diferentes: uma banda que só algumas têm fica com os intervalos delas."""

    intervalo_s: float = INTERVALO_PADRAO_S
    _centros: np.ndarray = field(default_factory=lambda: np.empty(0))
    _largura: float = 0.0
    _somas: dict[int, tuple[np.ndarray, np.ndarray, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.intervalo_s > 0:
            raise ErroSHAN(f"o intervalo da campanha precisa ser maior que zero: {self.intervalo_s:g} s.")

    def juntar(self, inicio_s: float, bandas: BandasIEC) -> None:
        """``inicio_s``: o instante (UTC, desde 1970) da primeira amostra do trecho de que as ``bandas`` saíram."""
        if not len(bandas.centros_hz) or not len(bandas.tempos_s):
            return
        if not len(self._centros):
            self._centros, self._largura = np.asarray(bandas.centros_hz, dtype=float), float(bandas.largura_hz)
        elif abs(self._largura - bandas.largura_hz) > 1e-6 or abs(self._centros[0] - bandas.centros_hz[0]) > 1e-6:
            raise ErroSHAN("as capturas de uma campanha precisam das mesmas bandas (a primeira e a largura).")
        elif len(bandas.centros_hz) > len(self._centros):
            self._centros = np.asarray(bandas.centros_hz, dtype=float)
        meio = inicio_s + np.asarray(bandas.tempos_s) + bandas.duracao_janela_s / 2
        qual = np.floor(meio / self.intervalo_s).astype(np.int64)
        for k in np.unique(qual):
            potencia = np.asarray(bandas.niveis[qual == k], dtype=float) ** 2
            com = np.isfinite(potencia)
            soma, conta = np.where(com, potencia, 0.0).sum(axis=0), com.sum(axis=0).astype(np.int64)
            tempo = float(com.any(axis=1).sum()) * bandas.duracao_janela_s
            if int(k) in self._somas:
                antes, de_antes, tempo_antes = self._somas[int(k)]
                n = max(len(antes), len(soma))
                soma = _ate(antes, n) + _ate(soma, n)
                conta = _ate(de_antes, n) + _ate(conta, n)
                tempo += tempo_antes
            self._somas[int(k)] = (soma, conta, tempo)
        if len(self._somas) * len(self._centros) > VALORES_MAXIMOS:
            raise ErroSHAN(
                f"{len(self._somas)} intervalos de {self.intervalo_s:g} s × {len(self._centros)} bandas não cabem na memória: use um "
                "intervalo maior."
            )

    def campanha(self) -> Campanha | None:
        """None: nada foi junto."""
        if not self._somas:
            return None
        ordem, n = sorted(self._somas), len(self._centros)
        niveis = np.full((len(ordem), n), np.nan)
        for linha, k in enumerate(ordem):
            soma, conta, _tempo = self._somas[k]
            com = conta > 0
            niveis[linha, : len(soma)][com] = np.sqrt(soma[com] / conta[com])
        return Campanha(
            np.array(ordem, dtype=float) * self.intervalo_s,
            self.intervalo_s,
            self._centros,
            self._largura,
            niveis,
            np.minimum(np.array([self._somas[k][2] for k in ordem]) / self.intervalo_s, 1.0),
        )


def _ate(v: np.ndarray, n: int) -> np.ndarray:
    return v if len(v) == n else np.pad(v, (0, n - len(v)))
