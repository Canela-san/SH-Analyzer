"""As etapas lineares da cadeia: os filtros, a correção de sonda, o DC, a derivada e a integral."""

from __future__ import annotations

from ..constantes import ORDEM_FILTRO_PADRAO
from ..erros import ErroSHAN
from ..sinal_em_blocos import MARGEM_MAXIMA
from ..sinal_em_blocos import margem_do_filtro
from ..sonda import aplicar_correcao_sonda
from ._etapa import ContextoDaCadeia
from ._etapa import Etapa
from ._etapa import EtapaInvalida
from ._etapa import _finito
from ._etapa import _por
from ._filtros import ORDEM_MAXIMA_DO_FILTRO
from ._filtros import TIPOS_DE_FILTRO
from ._filtros import filtrar
from ._filtros import margem_da_correcao_sonda
from ._filtros import projetar_filtro
from ._filtros import validar_filtro
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import ClassVar
import math
import numpy as np


def _hz(valor: float) -> str:
    return f"{valor / 1000:g} kHz" if valor >= 1000 else f"{valor:g} Hz"


@lru_cache(maxsize=64)
def _margem_do_filtro(filtro: str, cortes: tuple[float, ...], ordem: int, taxa_hz: float) -> int:
    """A margem de um filtro de fase zero (``margem_do_filtro``), guardada: cada janela da prévia a pede."""
    return margem_do_filtro(projetar_filtro(filtro, cortes, ordem, taxa_hz))


@dataclass(frozen=True)
class Filtro(Etapa):
    """O Butterworth de fase zero (``filtrar``): ``filtro`` é ``passa_baixas`` ou ``passa_altas`` (um corte) ou
    ``passa_faixa`` ou ``rejeita_faixa`` (o inferior e o superior), em Hz."""

    tipo: ClassVar[str] = "filtro"
    classe: ClassVar[str] = "memoria"
    filtro: str = "passa_altas"
    cortes: tuple[float, ...] = (2000.0,)
    ordem: int = ORDEM_FILTRO_PADRAO

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.filtro not in TIPOS_DE_FILTRO:
            raise EtapaInvalida(f"filtro desconhecido: {self.filtro!r} (use {', '.join(TIPOS_DE_FILTRO)})")
        if isinstance(self.cortes, (int, float)) and not isinstance(self.cortes, bool):
            object.__setattr__(self, "cortes", (self.cortes,))
        if not isinstance(self.cortes, (tuple, list)) or not all(_finito(c) and c > 0 for c in self.cortes):
            raise EtapaInvalida(f"cortes inválidos: {self.cortes!r} (frequências positivas, em Hz)")
        object.__setattr__(self, "cortes", tuple(float(c) for c in self.cortes))
        esperados = 2 if self.filtro in ("passa_faixa", "rejeita_faixa") else 1
        if len(self.cortes) != esperados:
            raise EtapaInvalida(f"o filtro {self.nome} tem {esperados} corte(s), não {len(self.cortes)}")
        if esperados == 2 and not self.cortes[0] < self.cortes[1]:
            raise EtapaInvalida(
                f"o corte inferior ({self.cortes[0]:g} Hz) precisa ser menor que o superior ({self.cortes[1]:g} Hz)"
            )
        if not (
            isinstance(self.ordem, int)
            and not isinstance(self.ordem, bool)
            and 1 <= self.ordem <= ORDEM_MAXIMA_DO_FILTRO
        ):
            raise EtapaInvalida(
                f"a ordem do filtro precisa ser um inteiro de 1 a {ORDEM_MAXIMA_DO_FILTRO} (recebido {self.ordem!r})"
            )

    @property
    def nome(self) -> str:
        return self.filtro.replace("_", "-")

    def validar(self, contexto: ContextoDaCadeia) -> None:
        validar_filtro(self.filtro, self.cortes, self.ordem, contexto.taxa_hz)

    def margem(self, contexto: ContextoDaCadeia) -> int:
        self.validar(contexto)
        return _margem_do_filtro(self.filtro, self.cortes, self.ordem, float(contexto.taxa_hz))

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return 0.0 if self.filtro in ("passa_altas", "passa_faixa") else 1.0

    def aplicar(self, sinal, contexto, media):
        return filtrar(sinal, contexto.taxa_hz, self.filtro, self.cortes, self.ordem)

    def resumo(self) -> str:
        sigla = {"passa_baixas": "PB", "passa_altas": "PA", "passa_faixa": "PF", "rejeita_faixa": "RF"}[self.filtro]
        return f"{sigla} {'–'.join(_hz(c) for c in self.cortes)}"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "filtro": self.filtro, "cortes": list(self.cortes), "ordem": self.ordem}


@dataclass(frozen=True)
class CorrecaoSonda(Etapa):
    """A correção pelo perfil de sonda (``aplicar_correcao_sonda``). ``perfil`` None: automática, o perfil que a
    captura registra para o canal (sem um, a etapa não muda nada e avisa); senão, o caminho do ``.json`` escolhido."""

    tipo: ClassVar[str] = "correcao_sonda"
    classe: ClassVar[str] = "memoria"
    perfil: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.perfil is not None and (not isinstance(self.perfil, str) or not self.perfil.strip()):
            raise EtapaInvalida(f"perfil de sonda inválido: {self.perfil!r} (o caminho do .json, ou automático)")

    def perfil_usado(self, contexto: ContextoDaCadeia):
        """O ``PerfilSonda`` que a etapa aplica, ou None (automática, num canal sem sonda registrada)."""
        if self.perfil is None:
            return contexto.perfil_do_canal
        return contexto.carregar_perfil(self.perfil)

    def validar(self, contexto: ContextoDaCadeia) -> None:
        self.perfil_usado(contexto)

    def margem(self, contexto: ContextoDaCadeia) -> int:
        perfil = self.perfil_usado(contexto)
        return 0 if perfil is None else min(margem_da_correcao_sonda(perfil, contexto.taxa_hz), MARGEM_MAXIMA)

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        perfil = self.perfil_usado(contexto)
        if perfil is None:
            return 1.0
        return 1.0 / float(perfil.ganho_em(np.zeros(1))[0])

    def aviso(self, contexto: ContextoDaCadeia) -> str | None:
        if self.perfil_usado(contexto) is not None:
            return None
        if contexto.problema_sonda:
            return (
                "a correção de sonda automática não muda nada: a sonda registrada no canal não pôde ser usada "
                "(escolha um perfil)"
            )
        return (
            "a correção de sonda automática não tem o que aplicar: a captura não registra uma sonda para este "
            "canal (escolha um perfil)"
        )

    def aplicar(self, sinal, contexto, media):
        perfil = self.perfil_usado(contexto)
        return sinal if perfil is None else aplicar_correcao_sonda(sinal, contexto.taxa_hz, perfil)

    def resumo(self) -> str:
        return "sonda" if self.perfil is None else f"sonda {Path(self.perfil).stem}"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "perfil": self.perfil}


@dataclass(frozen=True)
class RemoverDC(Etapa):
    """Tira a média do canal inteiro na entrada da etapa (sem ela, a do trecho)."""

    tipo: ClassVar[str] = "remover_dc"
    classe: ClassVar[str] = "afim"

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return 0.0

    def aplicar(self, sinal, contexto, media):
        return sinal - (float(np.mean(sinal)) if media is None else media)

    def resumo(self) -> str:
        return "−DC"


@dataclass(frozen=True)
class Derivar(Etapa):
    """A derivada no tempo: a diferença central (``np.gradient``) vezes a taxa; nas duas pontas do trecho, a de um
    lado só."""

    tipo: ClassVar[str] = "derivar"
    classe: ClassVar[str] = "memoria"

    def margem(self, contexto: ContextoDaCadeia) -> int:
        return 1

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return 0.0

    def aplicar(self, sinal, contexto, media):
        if len(sinal) < 2:
            return np.zeros_like(sinal)
        return np.gradient(sinal) * float(contexto.taxa_hz)

    def unidade(self, entrada: str) -> str:
        return _por(entrada, "s")

    def resumo(self) -> str:
        return "d/dt"


_INTEGRAL_DECAIMENTO = math.log(1e12)
"""O integrador esquece a entrada de antes em ``exp(−2π·fc·t)``: a margem é o tempo até 1e-12."""


@dataclass(frozen=True)
class Integrar(Etapa):
    """A integral no tempo com um passa-altas de primeira ordem em ``corte_hz`` (o integrador "com fuga",
    H(s) = 1/(s + 2π·fc), pela transformação bilinear): sem ele, o DC e a deriva acumulariam sem fim, e o bloco a bloco
    não valeria. Bem acima do corte é a integral (a 10× o corte, 0,5 % e 5,7° de diferença; a 100×, 0,005 % e
    0,57°); no corte, metade da potência. Causal, como um integrador analógico."""

    tipo: ClassVar[str] = "integrar"
    classe: ClassVar[str] = "memoria"
    corte_hz: float = 1.0

    def __post_init__(self) -> None:
        super().__post_init__()
        if not _finito(self.corte_hz) or self.corte_hz <= 0:
            raise EtapaInvalida(f"o corte do integrador precisa ser positivo, em Hz (recebido {self.corte_hz!r})")
        object.__setattr__(self, "corte_hz", float(self.corte_hz))

    def validar(self, contexto: ContextoDaCadeia) -> None:
        if self.corte_hz >= contexto.taxa_hz / 2:
            raise ErroSHAN(
                f"o corte do integrador ({_hz(self.corte_hz)}) tem de ficar abaixo da Nyquist "
                f"({_hz(contexto.taxa_hz / 2)})"
            )
        if self._margem(contexto.taxa_hz) > MARGEM_MAXIMA:
            minimo = _INTEGRAL_DECAIMENTO * contexto.taxa_hz / (2 * math.pi * MARGEM_MAXIMA)
            raise ErroSHAN(
                f"o corte do integrador é baixo demais para esta taxa: o mínimo é {minimo:.3g} Hz (a "
                "memória dele passaria de 10 s de amostras)"
            )

    def _margem(self, taxa_hz: float) -> int:
        return math.ceil(_INTEGRAL_DECAIMENTO * taxa_hz / (2 * math.pi * self.corte_hz)) + 1

    def margem(self, contexto: ContextoDaCadeia) -> int:
        self.validar(contexto)
        return self._margem(contexto.taxa_hz)

    def _coeficientes(self, taxa_hz: float) -> tuple[np.ndarray, np.ndarray]:
        from scipy.signal import bilinear

        return bilinear([1.0], [1.0, 2 * math.pi * self.corte_hz], fs=taxa_hz)

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        return 1.0 / (2 * math.pi * self.corte_hz)

    def aplicar(self, sinal, contexto, media):
        from scipy.signal import lfilter, lfilter_zi

        b, a = self._coeficientes(contexto.taxa_hz)
        if len(sinal) == 0:
            return sinal
        # Começa em regime com a primeira amostra (um degrau no começo da captura não vira uma rampa); no bloco a bloco,
        # a margem esquece esse começo.
        y, _ = lfilter(b, a, sinal, zi=lfilter_zi(b, a) * float(sinal[0]))
        return y

    def unidade(self, entrada: str) -> str:
        return f"{entrada}·s"

    def resumo(self) -> str:
        return f"∫ (fc {_hz(self.corte_hz)})"

    def para_dict(self) -> dict:
        return {**super().para_dict(), "corte_hz": self.corte_hz}
