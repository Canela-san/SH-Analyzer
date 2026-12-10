"""Compara duas medidas dos benchmarks contínuos (DES-01 do docs/master-plan.md): o tempo e a memória de pico de cada
caso, antes e depois. Alerta quando o depois passa do antes em mais de :data:`LIMITE` (15 %) e em mais que o piso
absoluto (:data:`PISO_S`, :data:`PISO_MB`: abaixo disso, a diferença é o ruído da máquina).

    python scripts/benchmarks/comparar.py medidas.json                  # os lados "ontem" e "hoje" do mesmo arquivo
    python scripts/benchmarks/comparar.py antes.json depois.json        # o primeiro lado de cada arquivo

Escreve a tabela em Markdown (e no resumo do job, no GitHub) e sai com 1 se algum caso passou do limite.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path

LIMITE = 0.15
PISO_S = 0.02
PISO_MB = 20.0


@dataclass(frozen=True)
class Linha:
    caso: str
    antes_s: float
    depois_s: float
    antes_mb: float
    depois_mb: float

    @property
    def variacao(self) -> float:
        return self.depois_s / self.antes_s - 1 if self.antes_s > 0 else 0.0

    @property
    def variacao_mb(self) -> float:
        return self.depois_mb / self.antes_mb - 1 if self.antes_mb > 0 else 0.0

    @property
    def mais_lento(self) -> bool:
        return self.variacao > LIMITE and self.depois_s - self.antes_s > PISO_S

    @property
    def mais_memoria(self) -> bool:
        return (
            not math.isnan(self.variacao_mb) and self.variacao_mb > LIMITE and self.depois_mb - self.antes_mb > PISO_MB
        )


def comparar(antes: dict[str, dict], depois: dict[str, dict]) -> list[Linha]:
    """As linhas dos casos medidos nos dois lados (``{caso: {"s": ..., "pico_mb": ...}}``), na ordem do depois."""
    return [
        Linha(caso, antes[caso]["s"], m["s"], antes[caso].get("pico_mb", math.nan), m.get("pico_mb", math.nan))
        for caso, m in depois.items()
        if caso in antes
    ]


def tabela(linhas: list[Linha], nome_antes: str = "antes", nome_depois: str = "depois") -> str:
    saida = [
        f"| Caso | {nome_antes} | {nome_depois} | Δ | pico {nome_antes} | pico {nome_depois} | |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for x in linhas:
        alerta = " ".join(a for a, sim in (("⚠ tempo", x.mais_lento), ("⚠ memória", x.mais_memoria)) if sim)
        saida.append(
            f"| {x.caso} | {x.antes_s * 1e3:.1f} ms | {x.depois_s * 1e3:.1f} ms | {x.variacao:+.1%} "
            f"| {x.antes_mb:.0f} MB | {x.depois_mb:.0f} MB | {alerta} |"
        )
    return "\n".join(saida) + "\n"


def _erros(caminhos: list[Path]) -> list[str]:
    """Os casos que falharam em algum lado (``rodar.py`` os põe em ``erros``), para o resumo."""
    vistos = []
    for c in caminhos:
        for lado, casos in json.loads(c.read_text(encoding="utf-8")).get("erros", {}).items():
            vistos += [f"{caso} ({lado})" for caso in casos]
    return vistos


def _lados(caminhos: list[Path], antes: str, depois: str) -> tuple[dict, dict, str, str]:
    dados = [json.loads(c.read_text(encoding="utf-8"))["lados"] for c in caminhos]
    if len(dados) == 1:
        return dados[0][antes], dados[0][depois], antes, depois
    (la, a), (ld, d) = next(iter(dados[0].items())), next(iter(dados[1].items()))
    return a, d, caminhos[0].stem if la == ld else la, caminhos[1].stem if la == ld else ld


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("medidas", type=Path, nargs="+", help="um JSON com os dois lados, ou dois JSONs")
    p.add_argument("--antes", default="ontem", help="o lado de antes, num JSON só (padrão: ontem)")
    p.add_argument("--depois", default="hoje", help="o lado de depois, num JSON só (padrão: hoje)")
    args = p.parse_args(argv)
    if len(args.medidas) > 2:
        p.error("um JSON com os dois lados, ou dois JSONs")
    antes, depois, nome_antes, nome_depois = _lados(args.medidas, args.antes, args.depois)
    linhas = comparar(antes, depois)
    alertas = [x.caso for x in linhas if x.mais_lento or x.mais_memoria]
    texto = f"### Os benchmarks: {nome_depois} contra {nome_antes}\n\n" + tabela(linhas, nome_antes, nome_depois)
    texto += (
        f"\n**Acima de {LIMITE:.0%}:** {', '.join(alertas)}.\n"
        if alertas
        else f"\nNenhum caso passou de {LIMITE:.0%}.\n"
    )
    falhas = _erros(args.medidas)
    if falhas:
        texto += f"\n**Não medidos** (o caso falhou nesse lado): {', '.join(falhas)}.\n"
    sys.stdout.write(texto)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(texto)
    return 1 if alertas else 0


if __name__ == "__main__":
    raise SystemExit(main())
