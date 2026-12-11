"""A frequência, a amplitude e a fase de cada tom, entre as raias da FFT."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import tons
from ..erros import ErroSHAN
from ..fundamental import AMOSTRAS_DA_FFT_UNICA
from ..sinal_em_blocos import SinalEmBlocos
from ._comum import Cancelar, Progresso, _sinal_float, _validar_taxa
from ._espectro import _na_memoria

METODOS_DOS_TONS = ("interpolada", "goertzel", "esprit", "music")


@dataclass(frozen=True)
class ParametrosDosTons:
    """Como medir os tons de uma faixa (``tons``): ``"interpolada"`` (o pico da FFT entre os bins), ``"esprit"`` e
    ``"music"`` (os tons mais próximos que 1/T) procuram na ``faixa_hz``; ``"goertzel"`` mede as ``frequencias_hz`` dadas.
    ``quantos``: None deixa o método decidir pelo ruído."""

    metodo: str = "interpolada"
    faixa_hz: tuple[float, float] | None = None
    quantos: int | None = None
    frequencias_hz: tuple[float, ...] = ()

    def validar(self, taxa_hz: float) -> None:
        _validar_taxa(taxa_hz)
        if self.metodo not in METODOS_DOS_TONS:
            aceitos = ", ".join(repr(m) for m in METODOS_DOS_TONS)
            raise ErroSHAN(f"método dos tons desconhecido: {self.metodo!r} (use {aceitos}).")
        nyquist = taxa_hz / 2
        if self.metodo == "goertzel":
            if not self.frequencias_hz:
                raise ErroSHAN("o Goertzel mede as frequências que você der: diga ao menos uma.")
            if not all(0 < f < nyquist for f in self.frequencias_hz):
                raise ErroSHAN(f"as frequências do Goertzel precisam estar entre 0 e a Nyquist ({nyquist:g} Hz).")
            return
        if self.faixa_hz is None or not 0 <= self.faixa_hz[0] < self.faixa_hz[1] <= nyquist:
            raise ErroSHAN(
                f"a faixa dos tons precisa estar entre 0 e a Nyquist ({nyquist:g} Hz), com o começo antes do fim."
            )
        if self.quantos is not None and not 1 <= self.quantos <= tons.TONS_NO_MAXIMO:
            raise ErroSHAN(f"o número de tons vai de 1 a {tons.TONS_NO_MAXIMO} (recebido {self.quantos}).")


@dataclass(frozen=True, eq=False)
class TonsMedidos:
    """Os tons, em ordem de frequência; no MUSIC, também o pseudoespectro (dB, sem unidade física) na faixa. ``pisos_rms``: o
    ruído por bin da Hann em volta de cada tom, e ``maior``, a frequência e o RMS da maior componente do trecho: com eles
    saem as incertezas (``incerteza.CadeiaDeMedida.do_tom_ajustado``). O Goertzel de um sinal em blocos não os tem."""

    tons: tuple[tons.TomMedido, ...]
    parametros: ParametrosDosTons
    taxa_hz: float
    n_amostras: int
    pisos_rms: tuple[float, ...] = ()
    maior: tuple[float, float] | None = None
    grade_hz: np.ndarray | None = None
    pseudoespectro_db: np.ndarray | None = None


def medir_tons(
    sinal,
    taxa_hz: float,
    parametros: ParametrosDosTons,
    *,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
) -> TonsMedidos:
    """A frequência, o RMS e a fase (no começo do sinal) dos tons de uma faixa, sem o erro de um tom entre dois bins. O
    trecho vai inteiro para a memória, menos no Goertzel."""
    p = parametros
    p.validar(taxa_hz)
    andar = {"progresso": progresso, "cancelado": cancelado}
    if p.metodo == "goertzel":
        achados = tons.goertzel(sinal, taxa_hz, sorted(p.frequencias_hz), **andar)
        pisos, maior = [], None
        if isinstance(sinal, np.ndarray) and len(sinal) <= AMOSTRAS_DA_FFT_UNICA:
            pisos, maior = tons.piso_e_maior(sinal, taxa_hz, sorted(p.frequencias_hz))
        return TonsMedidos(tuple(achados), p, float(taxa_hz), len(sinal), tuple(pisos), maior)
    assert p.faixa_hz is not None  # o validar conferiu
    x = _sinal_float(sinal)
    x = _na_memoria(x) if isinstance(x, SinalEmBlocos) else x
    grade = pseudo = None
    if p.metodo == "interpolada":
        frequencias = tons.dft_interpolada(x, taxa_hz, p.faixa_hz, p.quantos)
    else:
        z, taxa_z, centro = tons.banda_base(x, taxa_hz, p.faixa_hz)
        ocupacao = (p.faixa_hz[1] - p.faixa_hz[0]) / taxa_z
        if p.metodo == "esprit":
            frequencias = tons.esprit(z, taxa_z, p.quantos, ocupacao) + centro
        else:
            frequencias, grade, pseudo = tons.music(z, taxa_z, p.quantos, ocupacao)
            frequencias, grade = frequencias + centro, grade + centro
            dentro = (grade >= p.faixa_hz[0]) & (grade <= p.faixa_hz[1])
            grade, pseudo = grade[dentro], pseudo[dentro]
    frequencias = frequencias[(frequencias >= p.faixa_hz[0]) & (frequencias <= p.faixa_hz[1])]
    medidos = tons.ajustar_tons(x, taxa_hz, frequencias, **andar)
    pisos, maior = tons.piso_e_maior(x, taxa_hz, frequencias)
    return TonsMedidos(tuple(medidos), p, float(taxa_hz), len(x), tuple(pisos), maior, grade, pseudo)
