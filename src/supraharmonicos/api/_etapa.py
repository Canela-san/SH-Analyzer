"""A base das etapas da cadeia de transformações: o que cada uma declara, e o que ela sabe do canal."""

from __future__ import annotations

from ..sonda import PerfilSonda
from ._avisos import LOGGER_DO_MOTOR
from ._filtros import carregar_perfil
from collections.abc import Callable
from dataclasses import dataclass
from dataclasses import field
from typing import ClassVar
import logging
import math
import numpy as np


class EtapaInvalida(ValueError):
    """Um parâmetro de etapa fora do que ela aceita; a mensagem diz qual e por quê. A receita do traço
    (``receita.py``) a repassa como ``ReceitaInvalida``."""


@dataclass(frozen=True)
class ContextoDaCadeia:
    """O que a cadeia precisa saber do canal: a taxa; o perfil de sonda que a captura registra para ele (a correção
    automática); a média do canal inteiro, na unidade física e antes da cadeia (o "remover o DC"); e como carregar
    um perfil escolhido."""

    taxa_hz: float
    perfil_do_canal: PerfilSonda | None = None
    media: float | None = None
    problema_sonda: str = ""  # por que a sonda registrada não pôde ser usada ('' se não houve)
    carregar_perfil: Callable[[str], PerfilSonda] = field(default=carregar_perfil, repr=False, compare=False)
    ler_canal: Callable[[int, int, int], np.ndarray] | None = field(default=None, repr=False, compare=False)
    """``ler_canal(numero, a, b)``: as amostras ``[a, b)`` de outro canal da mesma captura, na unidade física (a
    :class:`Expressao`); None sem a captura."""
    n_canais: int = 0  # quantos canais a captura tem (os ``c0``… da expressão)


def _finito(valor) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor)


@dataclass(frozen=True)
class Etapa:
    """Uma etapa da cadeia. ``ligada`` falsa: a etapa fica na cadeia, mas não é aplicada."""

    tipo: ClassVar[str] = ""
    classe: ClassVar[str] = "afim"  # "afim" ou "memoria" (docs/gui-plan.md, 7.2)
    ligada: bool = field(default=True, kw_only=True)

    def __post_init__(self) -> None:
        if not isinstance(self.ligada, bool):
            raise EtapaInvalida(f"ligada tem de ser verdadeiro ou falso, não {self.ligada!r}")

    def validar(self, contexto: ContextoDaCadeia) -> None:
        """O que depende do canal (a Nyquist, o perfil); levanta ``ErroSHAN`` com o motivo."""

    def margem(self, contexto: ContextoDaCadeia) -> int:
        """Até quantas amostras de distância a etapa mistura o sinal (0 numa etapa afim)."""
        return 0

    def ganho_dc(self, contexto: ContextoDaCadeia) -> float:
        """Quanto a média do sinal é multiplicada pela etapa."""
        return 1.0

    def aplicar(self, sinal: np.ndarray, contexto: ContextoDaCadeia, media: float | None) -> np.ndarray:
        """A etapa sobre ``sinal`` (``float64``); ``media`` é a média do canal inteiro na entrada desta etapa (None
        se não se sabe)."""
        raise NotImplementedError

    def aplicar_em(
        self, sinal: np.ndarray, contexto: ContextoDaCadeia, media: float | None, inicio: int | None
    ) -> np.ndarray:
        """:meth:`aplicar`, sabendo que ``sinal[0]`` é a amostra ``inicio`` do canal (None: não se sabe). Só a
        :class:`Expressao` precisa: ela lê os outros canais no mesmo lugar."""
        return self.aplicar(sinal, contexto, media)

    def unidade(self, entrada: str) -> str:
        """A unidade da saída da etapa, dada a da entrada (a mesma, por padrão)."""
        return entrada

    def aviso(self, contexto: ContextoDaCadeia) -> str | None:
        """Um aviso sobre a etapa neste canal (ela não faz nada, por exemplo), ou None."""
        return None

    def resumo(self) -> str:
        """O texto curto do chip do traço."""
        raise NotImplementedError

    def para_dict(self) -> dict:
        return {"tipo": self.tipo, "ligada": self.ligada}


def _avisar(texto: str) -> None:
    """Um aviso que a cadeia junta aos do motor (``capturar_avisos``)."""
    logging.getLogger(LOGGER_DO_MOTOR).warning(texto)


def _por(unidade: str, outra: str) -> str:
    return f"{unidade}/{outra}" if "/" not in unidade else f"({unidade})/{outra}"
