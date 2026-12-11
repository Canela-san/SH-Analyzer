"""A validação contra uma referência (CIE-12): casos com o valor que um instrumento de referência deu, medidos pelas contas do
aplicativo e comparados com as incertezas dos dois.

Cada caso (:class:`Caso`) diz a captura, o canal, o que medir (a média, o RMS, a frequência da rede ou o nível de um tom) e o
esperado, com os limites de erro da referência, tirados do manual dela. O resultado é o desvio e o **erro normalizado** dos
ensaios de proficiência, ``En = (medido − esperado) / √(U² + U_ref²)`` com as expandidas: até 1,
os dois concordam dentro do que se sabe deles. Sem os limites da referência não há En, e o relatório diz o que falta.

Os casos ficam num JSON (``docs/validation-cases.json``); o ``adc_tool.py validar`` os mede e escreve a tabela do
``docs/validation-report.md``.

Depende de: ``api``, ``erros``, ``incerteza``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from . import api
from .erros import ErroSHAN
from .incerteza import RAIZ_DE_3, K, NiveisDoEspectro, Orcamento, do_canal

MEDIDAS = ("media", "rms", "frequencia", "tom")
RESOLUCAO_DO_TOM_HZ = 10.0
"""O Welch dos tons: a flat-top, que não perde nível entre dois bins, com bins de 10 Hz."""


@dataclass(frozen=True)
class Caso:
    """Um valor conhecido numa captura. ``limites``: os erros máximos da referência, cada um ``(nome, semilargura)`` na
    unidade do esperado; vazio: ninguém os informou. ``corrigir_sonda``: com o perfil que a captura registra."""

    nome: str
    arquivo: str
    canal: int
    medida: str
    esperado: float
    unidade: str
    limites: tuple[tuple[str, float], ...] = ()
    frequencia_hz: float | None = None
    ganho: float = 1.0
    offset: float = 0.0
    corrigir_sonda: bool = False
    inicio_s: float = 0.0
    fim_s: float | None = None

    def __post_init__(self) -> None:
        if self.medida not in MEDIDAS:
            raise ErroSHAN(f"o caso '{self.nome}': medida desconhecida: {self.medida!r} (use {', '.join(MEDIDAS)}).")
        if self.medida == "tom" and not self.frequencia_hz:
            raise ErroSHAN(f"o caso '{self.nome}': o nível de um tom precisa da frequencia_hz.")

    @property
    def expandida_da_referencia(self) -> float | None:
        if not self.limites:
            return None
        return K * math.sqrt(sum((a / RAIZ_DE_3) ** 2 for _, a in self.limites))


@dataclass(frozen=True)
class Resultado:
    caso: Caso
    medido: Orcamento

    @property
    def desvio(self) -> float:
        return self.medido.valor - self.caso.esperado

    @property
    def en(self) -> float | None:
        """O erro normalizado, ou None sem os limites da referência."""
        da_referencia = self.caso.expandida_da_referencia
        return None if da_referencia is None else self.desvio / math.hypot(self.medido.expandida, da_referencia)


@dataclass(frozen=True)
class Grupo:
    """Os casos medidos do mesmo jeito, com a mesma referência: um título e o texto que a explica."""

    titulo: str
    texto: str
    casos: tuple[Caso, ...]


def ler_casos(caminho: Path) -> tuple[Grupo, ...]:
    """Os grupos do JSON. Os limites da referência vêm em frações, em decibéis ou na unidade do esperado."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        return tuple(_grupo(g) for g in dados["grupos"])
    except (OSError, ValueError) as e:
        raise ErroSHAN(f"os casos de '{caminho}' não se leem: {e}") from e
    except (KeyError, TypeError) as e:
        raise ErroSHAN(f"os casos de '{caminho}' estão incompletos: {e!r}") from e


def _grupo(dados: dict[str, Any]) -> Grupo:
    comuns = dados.get("comuns", {})
    limites = dados.get("limites_da_referencia", [])
    casos = []
    for proprio in dados["casos"]:
        campos = {**comuns, **proprio}
        esperado = float(campos["esperado"])
        campos["limites"] = tuple(
            (a["nome"], _semilargura(a, esperado)) for a in campos.pop("limites_da_referencia", limites)
        )
        casos.append(Caso(**campos))
    return Grupo(dados["titulo"], dados["texto"], tuple(casos))


def _semilargura(limite: dict[str, Any], esperado: float) -> float:
    if "relativo" in limite:
        return abs(esperado) * float(limite["relativo"])
    if "db" in limite:
        return abs(esperado) * (10 ** (float(limite["db"]) / 20) - 1)
    return float(limite["absoluto"])


def medir(caso: Caso, dados: Path) -> Resultado:
    """Mede um caso pelas contas do aplicativo. ``dados``: a pasta das capturas."""
    with api.capturar_avisos():  # os da correção (as frequências fora do perfil) não são do caso
        return Resultado(caso, _medir(caso, dados))


def _medir(caso: Caso, dados: Path) -> Orcamento:
    captura = api.abrir_captura(dados / caso.arquivo)
    canal = captura.canal(caso.canal)
    a = round(caso.inicio_s * canal.taxa_hz)
    b = len(canal.amostras) if caso.fim_s is None else round(caso.fim_s * canal.taxa_hz)
    perfil = canal.perfil if caso.corrigir_sonda else None
    if caso.corrigir_sonda and perfil is None:
        raise ErroSHAN(f"o caso '{caso.nome}': a captura não registra uma sonda para o canal {caso.canal}.")
    medida = do_canal(canal, perfil=perfil, ganho=caso.ganho, somado=caso.offset)
    if medida is None:
        raise ErroSHAN(f"o caso '{caso.nome}': a captura não registra a faixa do conversor.")
    sinal = api.sinal_do_canal(captura, caso.canal, a, b, corrigir_sonda=caso.corrigir_sonda)
    sinal = np.asarray(sinal) * caso.ganho + caso.offset
    if caso.medida == "tom":
        parametros = api.ParametrosEspectro(metodo="welch", janela="flattop", resolucao_hz=RESOLUCAO_DO_TOM_HZ)
        espectro = api.espectro(sinal, canal.taxa_hz, parametros)
        niveis = NiveisDoEspectro(medida, espectro)
        k = niveis.bin_de(float(caso.frequencia_hz or 0.0))
        pico = k - 2 + int(np.argmax(espectro.db[k - 2 : k + 3]))  # o relógio das duas pontas desloca o tom
        return niveis.no_bin(float(espectro.freqs_hz[pico]))
    m = api.medir_sinal(sinal, canal.taxa_hz, fundamental=caso.medida == "frequencia")
    if caso.medida == "media":
        return medida.da_media(m.media, m.n_amostras)
    if caso.medida == "rms":
        return medida.do_rms(m.rms, m.media, m.n_amostras)
    if m.f1_hz is None:
        raise ErroSHAN(f"o caso '{caso.nome}': {m.problema_f1}")
    return medida.da_fundamental(m.f1_hz, m.rms_ac, m.duracao_s)


# ------------------------------------------------------------------ a tabela


_PREFIXOS = ((1.0, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"))


def com_incerteza(valor: float, expandida: float, unidade: str) -> str:
    """``valor ± expandida`` com o mesmo prefixo, e a expandida com dois algarismos significativos."""
    fator, prefixo = next((p for p in _PREFIXOS if max(abs(valor), expandida) >= p[0]), _PREFIXOS[-1])
    casas = max(0, 1 - math.floor(math.log10(expandida / fator))) if expandida > 0 else 4
    return f"{valor / fator:.{casas}f} ± {expandida / fator:.{casas}f} {prefixo}{unidade}".replace(".", ",")


def _desvio(r: Resultado) -> str:
    """Um tom em dB, uma frequência em ppm, um RMS em fração e uma média na unidade dela (ela pode ser zero)."""
    c = r.caso
    if c.medida == "tom":
        return f"{20 * math.log10(r.medido.valor / c.esperado):+.3f} dB"
    if c.medida == "frequencia":
        return f"{1e6 * r.desvio / c.esperado:+.1f} ppm"
    return f"{r.desvio / c.esperado:+.3%}" if c.medida == "rms" else f"{1e3 * r.desvio:+.3g} m{c.unidade}"


def _linha(r: Resultado) -> str:
    c, da_referencia = r.caso, r.caso.expandida_da_referencia
    esperado = com_incerteza(c.esperado, da_referencia, c.unidade) if da_referencia else f"{c.esperado:.6g} {c.unidade}"
    medido = com_incerteza(r.medido.valor, r.medido.expandida, c.unidade) + (" \\*" if r.medido.faltando else "")
    en = "—" if r.en is None else f"{r.en:+.2f}"
    dentro = "falta a incerteza da referência" if r.en is None else ("✅" if abs(r.en) <= 1 else "❌")
    numeros = " | ".join((esperado, medido, _desvio(r), en)).replace(".", ",").replace("-", "−")
    return f"| {c.nome} | {numeros} | {dentro} |"


def tabela(resultados: Sequence[Resultado]) -> str:
    """A tabela em Markdown de um grupo."""
    linhas = ["| Caso | Esperado (U) | Medido (U) | Desvio | En | Dentro |", "|---|---:|---:|---:|---:|:--:|"]
    linhas += [_linha(r) for r in resultados]
    if any(r.medido.faltando for r in resultados):
        linhas += ["", "\\* sem a incerteza da sonda ou do divisor, que ninguém informou."]
    return "\n".join(linhas)


__all__ = ["Caso", "Grupo", "Resultado", "com_incerteza", "ler_casos", "medir", "tabela"]
