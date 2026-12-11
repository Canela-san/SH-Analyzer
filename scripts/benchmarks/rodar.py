"""Roda os benchmarks contínuos (DES-01 do docs/master-plan.md) e grava um JSON. Cada caso roda num processo novo, e
a memória de pico é a desse processo (o ``ru_maxrss`` do ``os.wait4``).

    python scripts/benchmarks/rodar.py --saida hoje.json
    python scripts/benchmarks/rodar.py --codigo hoje=src --codigo ontem=/tmp/ontem/src --saida medidas.json

Com dois ``--codigo``, os dois lados se alternam caso a caso e rodada a rodada (hoje, ontem, hoje, ontem...): a máquina
que esquenta ou que divide a CPU com outro job atrapalha os dois igual, e a comparação do :mod:`comparar` é justa.
Os mesmos casos (os deste arquivo e de ``casos.py``) medem o código de cada lado: ``--codigo`` é a pasta ``src`` (a ``scripts``, até a v1.4.2)
de onde vêm o motor e a interface. Cada caso vale a mediana das ``--rodadas``.

O bytecode de cada lado fica guardado, como no aplicativo instalado: uma rodada a mais, que não conta, o faz antes dos
casos que importam a interface (sem ele, a importação media quase o dobro: compilava tudo a cada vez).

A configuração, o cache e as pastas do XDG ficam em ``--pasta`` (nada do usuário é lido nem escrito).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FONTES = AQUI.parents[1] / "src"


def _ambiente(pasta: Path, codigo: Path, lado: str) -> dict[str, str]:
    """O ambiente de um caso: o Qt sem tela, a configuração e as pastas do XDG em ``pasta``, e o ``codigo`` à frente
    no caminho do Python (antes do pacote instalado no ambiente)."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["SH_ANALYZER_CONFIG"] = str(pasta / "config")
    for var in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        env[var] = str(pasta / var.lower())
    env["PYTHONPATH"] = os.pathsep.join(
        [str(codigo), str(AQUI)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])
    )
    env["PYTHONPYCACHEPREFIX"] = str(pasta / "bytecode" / lado)  # nada escrito ao lado do código medido
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    return env


def _preparar_pasta(pasta: Path) -> None:
    (pasta / "config").mkdir(parents=True, exist_ok=True)
    ini = pasta / "config" / "SH-Analyzer.ini"
    if not ini.is_file():  # sem o cartão dos primeiros passos
        ini.write_text("[ajuda]\nprimeiros_passos=vistos\n", encoding="utf-8")


def _rodar_filho(argumentos: list[str], env: dict[str, str]) -> tuple[dict, float]:
    """Roda este arquivo num processo novo e devolve o JSON que ele imprime e a memória de pico dele, em MB (o
    ``ru_maxrss`` do ``os.wait4``; ``nan`` onde ele não existe, no Windows). A saída vai para arquivos: um cano cheio
    não trava o filho."""
    with tempfile.TemporaryFile("w+") as saida, tempfile.TemporaryFile("w+") as erro:
        processo = subprocess.Popen(
            [sys.executable, "-u", __file__, *argumentos], env=env, stdout=saida, stderr=erro, text=True
        )
        if hasattr(os, "wait4"):
            _, status, uso = os.wait4(processo.pid, 0)
            processo.returncode = codigo = os.waitstatus_to_exitcode(status)
            pico_mb = uso.ru_maxrss / (1e6 if sys.platform == "darwin" else 1e3)  # bytes no macOS, KB no Linux
        else:
            codigo, pico_mb = processo.wait(), float("nan")
        saida.seek(0)
        erro.seek(0)
        if codigo != 0:
            raise RuntimeError(f"o caso {argumentos} falhou ({codigo}):\n{erro.read()[-4000:]}")
        linha = [x for x in saida.read().splitlines() if x.startswith("{")][-1]
    return json.loads(linha), pico_mb


def _um_caso(nome: str, pasta: Path, preparar: bool) -> None:
    """Dentro do processo filho: prepara ou mede um caso e imprime o JSON."""
    from casos import CASOS

    caso = CASOS[nome]
    if preparar:
        if caso.preparar is not None:
            caso.preparar(pasta)
        sys.stdout.write("{}\n")
        return
    sys.stdout.write(json.dumps(caso.medir(pasta)) + "\n")


def _escolher(pedidos: str | None, com_interface: bool) -> list[str]:
    from casos import CASOS

    if pedidos:
        nomes = [n.strip() for n in pedidos.split(",") if n.strip()]
        desconhecidos = sorted(set(nomes) - set(CASOS))
        if desconhecidos:
            raise SystemExit(f"casos desconhecidos: {', '.join(desconhecidos)} (os casos: {', '.join(CASOS)})")
        return nomes
    return [n for n, c in CASOS.items() if not c.oculto and (com_interface or not c.interface)]


def _importa(nome: str) -> bool:
    """Se o caso mede uma importação, ou a interface (que importa enquanto se monta)."""
    from casos import CASOS

    return CASOS[nome].interface or nome.startswith("importar")


def _maquina() -> dict[str, str | int]:
    return {
        "sistema": platform.platform(),
        "python": platform.python_version(),
        "cpus": os.cpu_count() or 0,
        "processador": platform.processor() or platform.machine(),
    }


def _guardar_o_bytecode(nomes: list[str], pasta: Path, ambientes: dict[str, dict[str, str]]) -> None:
    """Uma rodada que não conta de cada caso que importa, em cada lado. O que falhar falha de novo na rodada que conta."""
    for nome in nomes:
        for ambiente in ambientes.values():
            with contextlib.suppress(RuntimeError):
                _rodar_filho(["--um", nome, "--pasta", str(pasta)], ambiente)


def rodar(codigos: dict[str, Path], nomes: list[str], rodadas: int, pasta: Path) -> tuple[dict, dict]:
    """``({lado: {caso: {medida: mediana, ..., "pico_mb": ...}}}, {lado: {caso: erro}})``, com os lados alternados
    caso a caso. Um caso que falha num lado (o código de ontem sem uma função que o caso novo usa) fica fora desse lado
    e vai para os erros; os outros seguem."""
    _preparar_pasta(pasta)
    brutos: dict[str, dict[str, list[dict]]] = {lado: {n: [] for n in nomes} for lado in codigos}
    erros: dict[str, dict[str, str]] = {lado: {} for lado in codigos}
    ambientes = {lado: _ambiente(pasta, codigo, lado) for lado, codigo in codigos.items()}
    primeiro = next(iter(ambientes.values()))
    for nome in nomes:
        _rodar_filho(["--um", nome, "--pasta", str(pasta), "--preparar"], primeiro)
    _guardar_o_bytecode([n for n in nomes if _importa(n)], pasta, ambientes)
    for rodada in range(rodadas):
        for nome in nomes:
            for lado in list(codigos) if rodada % 2 == 0 else list(reversed(codigos)):
                if nome in erros[lado]:
                    continue
                try:
                    medidas, pico_mb = _rodar_filho(["--um", nome, "--pasta", str(pasta)], ambientes[lado])
                except RuntimeError as e:
                    erros[lado][nome] = str(e)[-2000:]
                    sys.stderr.write(f"  {lado:>6} {nome:<22} falhou\n")
                    continue
                medidas["pico_mb"] = pico_mb
                brutos[lado][nome].append(medidas)
                sys.stderr.write(f"  {lado:>6} {nome:<22} {medidas['s'] * 1e3:9.1f} ms  {pico_mb:7.0f} MB\n")
    medianas = {
        lado: {
            nome: {chave: statistics.median(m[chave] for m in medidas) for chave in medidas[0]}
            for nome, medidas in casos.items()
            if medidas and nome not in erros[lado]
        }
        for lado, casos in brutos.items()
    }
    return medianas, {lado: e for lado, e in erros.items() if e}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "--codigo",
        action="append",
        default=[],
        metavar="LADO=PASTA",
        help="a pasta src/ de um lado da comparação (a scripts/, até a v1.4.2; padrão: hoje=a deste repositório)",
    )
    p.add_argument("--casos", help="os casos, separados por vírgula (padrão: todos os não ocultos)")
    p.add_argument("--sem-interface", action="store_true", help="só os casos sem o Qt")
    p.add_argument("--rodadas", type=int, default=3, help="as rodadas de cada caso (a mediana; padrão 3)")
    p.add_argument("--pasta", type=Path, help="onde ficam os dados e a configuração (padrão: uma pasta temporária)")
    p.add_argument("--saida", type=Path, help="o JSON (padrão: só a saída padrão)")
    p.add_argument("--um", help=argparse.SUPPRESS)
    p.add_argument("--preparar", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.um:
        _um_caso(args.um, args.pasta, args.preparar)
        return 0
    codigos = {}
    for item in args.codigo or [f"hoje={FONTES}"]:
        lado, _, pasta = item.partition("=")
        if not pasta:
            p.error(f"--codigo {item!r}: use LADO=PASTA")
        codigos[lado] = Path(pasta).resolve()
    nomes = _escolher(args.casos, not args.sem_interface)
    pasta = args.pasta or Path(tempfile.mkdtemp(prefix="sh-benchmarks-"))
    inicio = time.time()
    lados, erros = rodar(codigos, nomes, args.rodadas, pasta)
    resultado = {
        "data": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(inicio)),
        "maquina": _maquina(),
        "rodadas": args.rodadas,
        "lados": lados,
        "erros": erros,
        "duracao_s": round(time.time() - inicio, 1),
    }
    texto = json.dumps(resultado, indent=1, ensure_ascii=False)
    if args.saida:
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        args.saida.write_text(texto + "\n", encoding="utf-8")
    else:
        sys.stdout.write(texto + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
