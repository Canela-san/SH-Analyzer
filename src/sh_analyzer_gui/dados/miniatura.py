"""A miniatura de um projeto (VIS-10), sem Qt: as envoltórias da primeira vista de tempo, com poucas colunas e em
milésimos da altura da faixa. A tela inicial a pinta com as cores do tema de agora; guardada como imagem, ela seria do
tema de quando o projeto foi salvo.

Um JSON de alguns KB por projeto, na pasta ``miniaturas`` do cache, com o nome tirado do caminho dele: perdida, o cartão
só fica sem o desenho até o projeto ser salvo de novo.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .consulta import Amostras, Envoltoria

PASTA = "miniaturas"
COLUNAS = 120
MAXIMO_DE_TRACOS = 6
MAXIMO_GUARDADAS = 60
ALTURA = 1000
VERSAO = 1


@dataclass(frozen=True)
class TracoDaMiniatura:
    """``x0`` e ``x1`` (0 a 1) na largura da miniatura; ``minimos`` e ``maximos``, de 0 a :data:`ALTURA`, para cima."""

    faixa: int
    cor: int | str  # a posição na paleta, ou #rrggbb
    x0: float
    x1: float
    minimos: list[int]
    maximos: list[int]


@dataclass(frozen=True)
class Miniatura:
    faixas: int
    tracos: list[TracoDaMiniatura]


def montar(tracos: Iterable[tuple[int, int | str, float, float, Amostras | Envoltoria]]) -> Miniatura | None:
    """``tracos``: a faixa, a cor, o começo e o fim (s) e a consulta da captura inteira. ``None`` sem nada que desenhar."""
    prontos = []
    for faixa, cor, t0, t1, consulta in list(tracos)[:MAXIMO_DE_TRACOS]:
        mn, mx = (
            (consulta.valores, consulta.valores)
            if isinstance(consulta, Amostras)
            else (consulta.minimos, consulta.maximos)
        )
        if len(mn) and np.isfinite(mn).any() and t1 > t0:
            prontos.append((faixa, cor, t0, t1, np.asarray(mn, dtype=np.float64), np.asarray(mx, dtype=np.float64)))
    if not prontos:
        return None
    inicio, fim = min(p[2] for p in prontos), max(p[3] for p in prontos)
    ordem = {faixa: k for k, faixa in enumerate(sorted({p[0] for p in prontos}))}
    saida = []
    for faixa, cor, t0, t1, mn, mx in prontos:
        da_faixa = [p for p in prontos if p[0] == faixa]
        piso, topo = min(float(np.nanmin(p[4])) for p in da_faixa), max(float(np.nanmax(p[5])) for p in da_faixa)
        escala = ALTURA / (topo - piso) if topo > piso else 0.0

        def milesimos(valores: np.ndarray, piso=piso, escala=escala) -> list[int]:
            return [round(v) for v in np.nan_to_num((valores - piso) * escala if escala else valores * 0 + ALTURA / 2)]

        x0, x1 = ((t - inicio) / (fim - inicio) for t in (t0, t1))
        saida.append(TracoDaMiniatura(ordem[faixa], cor, x0, x1, milesimos(mn), milesimos(mx)))
    return Miniatura(len(ordem), saida)


def caminho_da(pasta_do_cache: Path, projeto: Path) -> Path:
    nome = hashlib.sha256(str(Path(projeto)).encode("utf-8", "surrogatepass")).hexdigest()[:20]
    return Path(pasta_do_cache) / PASTA / f"{nome}.json"


def guardar(pasta_do_cache: Path, projeto: Path, miniatura: Miniatura | None) -> None:
    """Escreve a do ``projeto`` (ou apaga a de antes, sem nenhuma) e tira as mais antigas que :data:`MAXIMO_GUARDADAS`."""
    caminho = caminho_da(pasta_do_cache, projeto)
    if miniatura is None:
        caminho.unlink(missing_ok=True)
        return
    caminho.parent.mkdir(parents=True, exist_ok=True)
    provisorio = caminho.with_suffix(".tmp")
    provisorio.write_text(json.dumps({"versao": VERSAO, **asdict(miniatura)}, separators=(",", ":")), encoding="utf-8")
    provisorio.replace(caminho)
    guardadas = sorted(caminho.parent.glob("*.json"), key=lambda c: c.stat().st_mtime, reverse=True)
    for antiga in guardadas[MAXIMO_GUARDADAS:]:
        antiga.unlink(missing_ok=True)


def ler(pasta_do_cache: Path, projeto: Path) -> Miniatura | None:
    """A guardada; ``None`` se não há, ou se o arquivo não serve (o cache é de qualquer um)."""
    try:
        d = json.loads(caminho_da(pasta_do_cache, projeto).read_text(encoding="utf-8"))
        tracos = [TracoDaMiniatura(**t) for t in d["tracos"][:MAXIMO_DE_TRACOS]]
        miniatura = Miniatura(int(d["faixas"]), tracos)
        serve = d["versao"] == VERSAO and 1 <= miniatura.faixas <= MAXIMO_DE_TRACOS and all(map(_serve, tracos))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return miniatura if serve and all(t.faixa < miniatura.faixas for t in tracos) else None


def _serve(t: TracoDaMiniatura) -> bool:
    return (
        isinstance(t.faixa, int)
        and t.faixa >= 0
        and (isinstance(t.cor, int) and t.cor >= 0 or bool(re.fullmatch("#[0-9a-f]{6}", str(t.cor))))
        and 0 < len(t.minimos) == len(t.maximos) <= 4 * COLUNAS
        and all(isinstance(v, int) and 0 <= v <= ALTURA for v in (*t.minimos, *t.maximos))
        and all(isinstance(x, int | float) and math.isfinite(x) and 0 <= x <= 1 for x in (t.x0, t.x1))
    )
