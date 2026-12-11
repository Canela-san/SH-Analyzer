"""O tempo escrito e digitado (sem Qt): os segundos desde o começo da captura e a hora do relógio.

``escrever_tempo(1800.3)`` é ``"1 800,3 s"`` (sem o "1,8003 ks" do prefixo do SI), e ``ler_tempo`` aceita o mesmo, os
prefixos (``300 ms``), os minutos e as horas (``30 min``, ``1,5 h``), o tempo passado (``00:30:00``) e, com um
:class:`RelogioDaCaptura`, a hora do dia (``14:32:05,5``)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from .numeros import NumeroInvalido, formatar_si, ler_numero, separador_decimal

_HORA = re.compile(r"^(?:(\d{1,2}):)?(\d{1,2}):(\d{1,2})(?:[.,](\d{1,9}))?$")
_EXTENSO = re.compile(r"^(.+?)\s*(min|h)$", re.IGNORECASE)
CASAS = 6
"""1 µs: menos que uma amostra a 400 kS/s (2,5 µs)."""


def escrever_tempo(segundos: float) -> str:
    """Abaixo de 1 s, com o prefixo do SI (``"250 ms"``); dali em diante, em segundos, com até 6 casas."""
    if abs(segundos) < 1.0:
        return formatar_si(segundos, "s", 7)
    texto = f"{segundos:,.{CASAS}f}".rstrip("0").rstrip(".")
    return texto.replace(",", " ").replace(".", separador_decimal()) + " s"


def _em_segundos(partes: re.Match[str]) -> float:
    horas, minutos, segundos, fracao = partes.groups()
    return int(horas or 0) * 3600 + int(minutos) * 60 + int(segundos) + (float(f"0.{fracao}") if fracao else 0.0)


@dataclass(frozen=True)
class RelogioDaCaptura:
    """A hora (local) do tempo 0 do eixo, e até onde os dados vão."""

    inicio: datetime
    duracao_s: float

    def hora(self, segundos: float, casas: int = 3) -> str:
        """``"14:32:05,125"``: a hora do instante ``segundos``."""
        quando = self.inicio + timedelta(seconds=segundos)
        fracao = f"{quando.microsecond:06d}"[:casas]
        return f"{quando:%H:%M:%S}" + (separador_decimal() + fracao if casas else "")

    def segundos_ate(self, hora_do_dia_s: float) -> float:
        """O instante da hora do dia, no primeiro dia em que ela vem depois do começo (a captura que passa da meia-noite)."""
        i = self.inicio
        comeco = i.hour * 3600 + i.minute * 60 + i.second + i.microsecond / 1e6
        return (hora_do_dia_s - comeco) % 86_400


def ler_tempo(texto: str, relogio: RelogioDaCaptura | None = None) -> float:
    """O instante digitado, em segundos. Com ``:``, a hora do dia, se ela cai dentro da captura; senão, o tempo passado
    desde o começo. Levanta ``NumeroInvalido``."""
    limpo = texto.strip()
    if partes := _HORA.match(limpo):
        segundos = _em_segundos(partes)
        if relogio is not None and partes.group(1) is not None:
            instante = relogio.segundos_ate(segundos)
            if instante <= relogio.duracao_s:
                return instante
        return segundos
    if extenso := _EXTENSO.match(limpo):
        return ler_numero(extenso.group(1)) * (60.0 if extenso.group(2).lower() == "min" else 3600.0)
    return ler_numero(limpo, "s")


__all__ = ["NumeroInvalido", "RelogioDaCaptura", "escrever_tempo", "ler_tempo"]
