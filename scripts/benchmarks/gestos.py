"""Os gestos num computador fraco (FLU-04 do docs/plan-v1.5.md): o aplicativo inteiro, sem tela, num núcleo só e com 40 % dele,
e quanto cada gesto prende a janela. Cada um tem um limite, perto do dobro do que foi medido em 23/12/2026 num i7-7700HQ: o
que passa dele é uma piora de verdade, e não o vaivém de um runner. A comparação fina, de um dia para o outro, é dos
benchmarks (``rodar.py``, ``comparar.py``).

    python scripts/benchmarks/gestos.py              mede com o limite de CPU, mostra a tabela e falha se algum passou
    python scripts/benchmarks/gestos.py --cpu 100    sem o limite (o computador como ele é: nada falha)

O limite é feito daqui (o processo parado 60 ms a cada 100): o ``CPUQuota`` do systemd faz o mesmo, mas pede uma sessão que a
CI não tem. Só no Linux e no macOS."""

from __future__ import annotations

import argparse
import json
import os
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PERIODO_S = 0.1
CPU_DO_FRACO = 40  # % de um núcleo
PRAZO_S = 400

GESTOS: dict[str, tuple[str, float]] = {
    "partida": ("Da partida à janela na tela", 16_000),
    "arrastar": ("Arrastar 3 ciclos com 2 traços, um quadro (p95)", 150),
    "zoom": ("O zoom da captura inteira até 1 ciclo, um quadro (p95)", 150),
    "espectro": ("Abrir o espectro: a janela presa", 1_100),
    "aba": ("Trocar de aba: a janela presa", 400),
    "tema": ("Trocar o tema: a janela presa", 1_400),
    "aquisicao": ("Entrar na Aquisição: a janela presa", 1_100),
    "figuras": ("Entrar nas Figuras: a janela presa", 2_400),
    "folha": ("O clique na figura nova até a folha em branco", 400),
    "figura": ("O clique na figura nova até ela desenhada", 5_000),
    "mudar_figura": ("Mudar a altura da figura até a página nova", 1_600),
}
"""O gesto: o nome e o limite, em ms, no computador fraco."""


def passaram(medidas: dict[str, float]) -> list[str]:
    """Os gestos acima do limite, e os que não foram medidos."""
    return [g for g, (_nome, limite) in GESTOS.items() if medidas.get(g, float("inf")) > limite]


def tabela(medidas: dict[str, float]) -> str:
    """As medidas em Markdown, para o terminal e para o resumo do job."""
    ruins = set(passaram(medidas))
    linhas = ["| Gesto | Medido | Limite | |", "|---|---:|---:|---|"]
    for gesto, (nome, limite) in GESTOS.items():
        medido = f"{medidas[gesto]:.0f} ms" if gesto in medidas else "não medido"
        linhas.append(f"| {nome} | {medido} | {limite:.0f} ms | {'**passou**' if gesto in ruins else ''} |")
    return "\n".join(linhas)


def limitar(pid: int, cpu: float, parar: threading.Event) -> None:
    """Deixa o processo ``pid`` andar ``cpu`` % do tempo, em períodos de 100 ms, até ``parar``."""
    andando = PERIODO_S * cpu / 100
    try:
        while not parar.is_set():
            os.kill(pid, signal.SIGCONT)
            time.sleep(andando)
            os.kill(pid, signal.SIGSTOP)
            time.sleep(PERIODO_S - andando)
    except ProcessLookupError:
        return
    finally:
        try:
            os.kill(pid, signal.SIGCONT)
        except ProcessLookupError:
            pass


# ------------------------------------------------------------------ a medida, no processo do aplicativo


def medir(pasta: Path) -> dict[str, float]:
    """Cada gesto de :data:`GESTOS`, em ms, no aplicativo aberto sem tela com a captura de exemplo."""
    sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ / "src")]
    import fotografar

    ambiente = fotografar._ambiente(pasta, "pt")
    ambiente.pop("SH_ANALYZER_SEM_MOVIMENTO")  # os movimentos fazem parte do que se sente
    ambiente["MPLCONFIGDIR"] = str(pasta / "matplotlib_cache")  # a lista de fontes pronta, como no pacote
    os.environ.update(ambiente)
    medidas: dict[str, float] = {}
    inicio = time.perf_counter()
    from sh_analyzer_gui.app import criar_aplicacao
    from sh_analyzer_gui.janela import AREA_ANALISE, AREA_AQUISICAO, AREA_FIGURAS, JanelaPrincipal

    app = criar_aplicacao([], tema="escuro")
    janela = JanelaPrincipal()
    janela.montar_antes_de_abrir()
    janela.resize(1920, 1080)
    janela.show()
    app.processEvents()
    medidas["partida"] = 1e3 * (time.perf_counter() - inicio)

    def ate(condicao: Callable[[], object], prazo: float = 90.0) -> None:
        fim = time.monotonic() + prazo
        while not condicao():
            app.processEvents()
            time.sleep(0.001)
            if time.monotonic() > fim:
                raise TimeoutError("o aplicativo não chegou onde o gesto o leva")

    def sossegar(s: float = 0.4) -> None:
        fim = time.monotonic() + s
        ate(lambda: time.monotonic() > fim and not janela.tarefas.ativas)

    def presa(gesto: Callable[[], object], s: float = 0.8) -> float:
        """O maior tempo sem devolver o controle, do gesto até tudo assentar."""
        antes = time.perf_counter()
        gesto()
        app.processEvents()
        pior, fim = time.perf_counter() - antes, time.perf_counter() + s
        while time.perf_counter() < fim:
            antes = time.perf_counter()
            app.processEvents()
            pior = max(pior, time.perf_counter() - antes)
            time.sleep(0.001)
        return 1e3 * pior

    def p95(passo: Callable[[int], object], n: int = 40) -> float:
        tempos = []
        for k in range(n):
            antes = time.perf_counter()
            passo(k)
            app.processEvents()
            tempos.append(1e3 * (time.perf_counter() - antes))
        return statistics.quantiles(tempos, n=20)[-1]

    janela.abrir_o_exemplo()
    ate(lambda: janela.projeto.fontes)
    sossegar()
    fonte = janela.projeto.fontes[0]
    janela.area.plotar_canal(fonte, 0)
    janela.area.plotar_canal(fonte, 1)
    sossegar()
    from sh_analyzer_gui.areas.analise.vista_tempo import VistaDeTempo

    tempo, na_tela = janela.vista_ativa(), janela.area.abas.currentWidget()
    assert tempo is not None and isinstance(na_tela, VistaDeTempo)
    na_tela.mostrar_tempo(1, 1.05)
    sossegar()
    medidas["arrastar"] = p95(lambda k: na_tela.mostrar_tempo(1 + k * 1e-3, 1.05 + k * 1e-3))
    na_tela.mostrar_tempo(0, 5)
    sossegar()
    medidas["zoom"] = p95(lambda k: na_tela.mostrar_tempo(2 - 2 * 0.9**k, 2.02 + 2 * 0.9**k))
    sossegar()
    medidas["espectro"] = presa(lambda: janela.area.abrir_analise("espectro"))
    sossegar()
    medidas["aba"] = presa(lambda: janela.area.ativar_vista(tempo))
    medidas["tema"] = presa(janela.barra.botao_tema.click)
    medidas["aquisicao"] = presa(lambda: janela.mostrar_area(AREA_AQUISICAO))
    medidas["figuras"] = presa(lambda: janela.mostrar_area(AREA_FIGURAS))
    figuras, folha = janela.figuras, janela.figuras.pagina.folha
    antes = time.perf_counter()
    figuras.nova_figura()
    app.processEvents()
    if not (folha.esperando and folha.isVisible()):
        raise AssertionError("a folha em branco não apareceu no clique")
    medidas["folha"] = 1e3 * (time.perf_counter() - antes)
    ate(lambda: folha.imagem is not None)
    medidas["figura"] = 1e3 * (time.perf_counter() - antes)
    sossegar()
    aberta = figuras.figura
    assert aberta is not None
    pagina, antes = folha.imagem, time.perf_counter()
    figuras._mudar(aberta.com(altura_mm=80.0), "a altura", False)
    ate(lambda: folha.imagem is not pagina)
    medidas["mudar_figura"] = 1e3 * (time.perf_counter() - antes)
    janela.mostrar_area(AREA_ANALISE)
    return medidas


def main(argumentos: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    p.add_argument("--cpu", type=float, default=CPU_DO_FRACO, help="quanto de um núcleo, em %% (100: sem limite)")
    p.add_argument("--saida", type=Path, help="as medidas em JSON")
    p.add_argument("--medir", type=Path, metavar="PASTA", help=argparse.SUPPRESS)
    args = p.parse_args(argumentos)
    if args.medir is not None:
        os.sched_setaffinity(0, {min(os.sched_getaffinity(0))}) if hasattr(os, "sched_setaffinity") else None
        medidas = medir(args.medir)
        (args.medir / "medidas.json").write_text(json.dumps(medidas), encoding="utf-8")
        os._exit(0)  # sem esperar o Qt desmontar a janela
    with tempfile.TemporaryDirectory() as pasta:
        sys.path.insert(0, str(RAIZ / "empacotamento"))
        import receita

        receita.lista_de_fontes(Path(pasta, "matplotlib_cache"))
        processo = subprocess.Popen([sys.executable, "-W", "ignore", __file__, "--medir", pasta])
        parar = threading.Event()
        if args.cpu < 100:
            threading.Thread(target=limitar, args=(processo.pid, args.cpu, parar), daemon=True).start()
        try:
            codigo = processo.wait(PRAZO_S)
        except subprocess.TimeoutExpired:
            processo.kill()
            codigo = processo.wait()
        finally:
            parar.set()
        arquivo = Path(pasta, "medidas.json")
        medidas = json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else {}
    if args.saida is not None:
        args.saida.write_text(json.dumps(medidas, indent=1), encoding="utf-8")
    sys.stdout.write(tabela(medidas) + "\n")
    if codigo or not medidas:
        sys.stdout.write(f"\nO aplicativo não terminou os gestos (código {codigo}).\n")
        return 1
    return 1 if args.cpu < 100 and passaram(medidas) else 0


if __name__ == "__main__":
    sys.exit(main())
