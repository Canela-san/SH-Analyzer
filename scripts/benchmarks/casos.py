"""Os casos dos benchmarks contínuos (DES-01 do docs/master-plan.md): pequenos, determinísticos e cada um num processo
novo (o :mod:`rodar` cuida disso), para que a importação seja a de quem abre o aplicativo e a memória de pico seja a
do caso.

Cada caso tem um ``preparar`` (fora do tempo: monta o que ele usa, numa chamada só) e um ``medir`` que devolve as
medidas: ``s`` (os segundos da parte medida, a que o alerta compara) e, quando faz sentido, uma vazão (``amostras_s``)
ou uma contagem (``widgets``). As escalas são menores que as do uso de verdade (1 min de captura e não 1 h; 60 M
amostras no Welch), para a rodada toda caber em poucos minutos; a vazão leva à escala de verdade.

``SH_BENCHMARK_LENTIDAO=caso:segundos`` soma uma espera à parte medida de um caso: a lentidão proposital com que o
teste do alerta confere que ele dispara (``tests/test_benchmarks.py``).
"""

from __future__ import annotations

import math
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TAXA_TOTAL_HZ = 400_000
DURACAO_DA_CAPTURA_S = 60.0
AMOSTRAS_DO_WELCH = 60_000_000
SEMENTE = 20261205


@dataclass(frozen=True)
class Caso:
    medir: Callable[[Path], dict[str, float]]
    preparar: Callable[[Path], None] | None = None
    interface: bool = False  # precisa do Qt (sem tela)
    oculto: bool = False  # fora da rodada padrão (o caso do teste do alerta)


def _lentidao(nome: str) -> float:
    pedido = os.environ.get("SH_BENCHMARK_LENTIDAO", "")
    caso, _, segundos = pedido.partition(":")
    return float(segundos) if caso == nome and segundos else 0.0


def cronometrar[T](nome: str, parte: Callable[[], T]) -> tuple[float, T]:
    """Os segundos de ``parte()`` (com a lentidão proposital de ``nome``, se pedida) e o que ela devolveu."""
    inicio = time.perf_counter()
    resultado = parte()
    espera = _lentidao(nome)
    if espera:
        time.sleep(espera)
    return time.perf_counter() - inicio, resultado


# ---------------------------------------------------------------------------------------------- os dados de entrada


def _captura(pasta: Path) -> Path:
    return pasta / "captura-1min.bin"


def preparar_captura(pasta: Path) -> None:
    """1 min da placa simulada a 400 kS/s nos dois canais (~96 MB), uma vez por pasta."""
    from sh_placa.capturas_simuladas import BLOCO_DAS_CAPTURAS, Sistema, gravar_captura

    caminho = _captura(pasta)
    if not caminho.is_file():
        blocos = math.ceil(DURACAO_DA_CAPTURA_S * TAXA_TOTAL_HZ / BLOCO_DAS_CAPTURAS)
        gravar_captura(caminho, inicio=1_765_000_000.0, blocos=blocos, sistema=Sistema("", "", ""), semente=SEMENTE)


def _sinal_da_rede(n: int, taxa_hz: float):
    """A rede de 60 Hz com o 3º e o 5º harmônicos, um tom de 16 kHz e ruído: o que o Welch, o espectrograma e as bandas
    veem numa medição de bancada. Feito aos pedaços, para a memória de pico ser a da conta e não a da montagem."""
    import numpy as np

    sinal = np.empty(n, dtype=np.float64)
    rng = np.random.default_rng(SEMENTE)
    w = 2 * np.pi * 60.0
    pedaco = 1 << 20
    for a in range(0, n, pedaco):
        t = np.arange(a, min(a + pedaco, n), dtype=np.float64) / taxa_hz
        sinal[a : a + len(t)] = (
            180 * np.sin(w * t)
            + 9 * np.sin(3 * w * t)
            + 5 * np.sin(5 * w * t)
            + 0.5 * np.sin(2 * np.pi * 16e3 * t)
            + rng.normal(0, 0.05, len(t))
        )
    return sinal


# ---------------------------------------------------------------------------------------------- o motor


def importar_motor(_pasta: Path) -> dict[str, float]:
    s, _ = cronometrar("importar_motor", lambda: __import__("supraharmonicos.api"))
    return {"s": s}


def abrir_captura(pasta: Path) -> dict[str, float]:
    from supraharmonicos import api

    s, captura = cronometrar("abrir_captura", lambda: api.abrir_captura(_captura(pasta)))
    return {"s": s, "amostras_s": captura.amostras.size / s}


def conferir_integridade(pasta: Path) -> dict[str, float]:
    from supraharmonicos import api

    captura = api.abrir_captura(_captura(pasta))
    s, _ = cronometrar("conferir_integridade", lambda: api.conferir_integridade(captura))
    return {"s": s, "amostras_s": captura.amostras.size / s}


def piramide(pasta: Path) -> dict[str, float]:
    """Como o aplicativo a constrói: nas threads que ele usa com a máquina livre (DES-10; antes, em uma)."""
    from sh_analyzer_gui.dados import piramide as pir
    from supraharmonicos import api

    captura = api.abrir_captura(_captura(pasta))
    opcoes: dict[str, Any] = {"threads": pir.threads_da_construcao()} if hasattr(pir, "threads_da_construcao") else {}
    s, _ = cronometrar("piramide", lambda: pir.construir(captura.amostras, len(captura.canais), **opcoes))
    return {"s": s, "amostras_s": captura.amostras.size / s}


def materializacao(pasta: Path) -> dict[str, float]:
    """Um canal com um passa-altas, inteiro, gravado no cache com a pirâmide dele (o que a vista de tempo espera)."""
    from sh_analyzer_gui.dados import materializacao as mat
    from sh_analyzer_gui.dados.cadeia import Cadeia, Filtro
    from supraharmonicos import api

    captura = api.abrir_captura(_captura(pasta))
    canal = captura.canais[0]
    cadeia, contexto = Cadeia((Filtro("passa_altas", (2000.0,), 4),)), mat.contexto_do_canal(canal)
    destino = pasta / f"materializada{mat.EXTENSAO_DADOS}"
    ler, n = mat.leitor_do_canal(captura, canal.numero), len(canal.amostras)
    s, _ = cronometrar("materializacao", lambda: mat.materializar(cadeia, ler, n, contexto, destino))
    bytes_ = destino.stat().st_size
    destino.unlink()
    return {"s": s, "amostras_s": n / s, "disco_bytes": bytes_}


def welch(_pasta: Path) -> dict[str, float]:
    from supraharmonicos import api

    sinal = _sinal_da_rede(AMOSTRAS_DO_WELCH, TAXA_TOTAL_HZ)
    parametros = api.ParametrosEspectro(metodo="welch")
    s, _ = cronometrar("welch", lambda: api.espectro(sinal, TAXA_TOTAL_HZ, parametros))
    return {"s": s, "amostras_s": sinal.size / s}


def espectrograma(_pasta: Path) -> dict[str, float]:
    from supraharmonicos import api

    sinal = _sinal_da_rede(AMOSTRAS_DO_WELCH, TAXA_TOTAL_HZ)
    s, _ = cronometrar("espectrograma", lambda: api.espectrograma(sinal, TAXA_TOTAL_HZ))
    return {"s": s, "amostras_s": sinal.size / s}


def bandas_iec(_pasta: Path) -> dict[str, float]:
    from supraharmonicos import api

    taxa = TAXA_TOTAL_HZ / 2
    sinal = _sinal_da_rede(int(DURACAO_DA_CAPTURA_S * taxa), taxa)
    s, _ = cronometrar("bandas_iec", lambda: api.bandas_iec(sinal, taxa))
    return {"s": s, "amostras_s": sinal.size / s}


def welch_em_blocos(pasta: Path) -> dict[str, float]:
    """O Welch de um canal que fica no arquivo, com o passa-altas de 2 kHz: o caminho de um trecho que não cabe na
    memória (DES-02). O que importa aqui é o pico de memória, que não depende da duração."""
    from supraharmonicos import api
    from supraharmonicos.filtros import aplicar_filtro_digital

    captura = api.abrir_captura(_captura(pasta))
    canal = captura.canais[0]
    sinal = api.sinal_do_canal_em_blocos(captura, canal.numero)
    sinal = aplicar_filtro_digital(sinal, canal.taxa_hz, "high", 2_000.0, 4)
    s, _ = cronometrar("welch_em_blocos", lambda: api.espectro(sinal, canal.taxa_hz))
    return {"s": s, "amostras_s": len(sinal) / s}


def qualidade(pasta: Path) -> dict[str, float]:
    from sh_analyzer_gui.dados import qualidade as q
    from sh_analyzer_gui.dados.cadeia import Cadeia
    from sh_analyzer_gui.dados.espectros import TrechoDoTraco
    from sh_analyzer_gui.dados.materializacao import contexto_do_canal
    from supraharmonicos import api

    captura = api.abrir_captura(_captura(pasta))
    canal = captura.canal(1)  # a tensão da tomada
    n = len(canal.amostras)
    trecho = TrechoDoTraco(captura, 1, Cadeia(), contexto_do_canal(canal, captura=captura), 0, n)
    s, _ = cronometrar("qualidade", lambda: q.indices(trecho))
    return {"s": s, "amostras_s": n / s}


def exportar_hdf5(pasta: Path) -> dict[str, float]:
    from supraharmonicos.cli_adc_tool import main

    destino = pasta / "exportada.h5"
    destino.unlink(missing_ok=True)
    s, codigo = cronometrar("exportar_hdf5", lambda: main([str(_captura(pasta)), "--export-hdf5", str(destino)]))
    if codigo not in (0, None):
        raise RuntimeError(f"adc_tool --export-hdf5 saiu com {codigo}")
    return {"s": s, "mb": destino.stat().st_size / 1e6}


def vazio(_pasta: Path) -> dict[str, float]:
    """Nada: o caso do teste do alerta (com a lentidão proposital)."""
    s, _ = cronometrar("vazio", lambda: None)
    return {"s": s}


# ---------------------------------------------------------------------------------------------- a interface


def _app():
    from sh_analyzer_gui import preferencias
    from sh_analyzer_gui.app import criar_aplicacao

    app = criar_aplicacao([], tema="escuro")
    preferencias.aplicar_na_partida(app)
    return app


def _esperar(app, condicao: Callable[[], bool], limite_s: float = 60.0) -> None:
    fim = time.perf_counter() + limite_s
    while not condicao():
        if time.perf_counter() > fim:
            raise TimeoutError("o benchmark da interface não terminou no limite")
        app.processEvents()
        time.sleep(0.002)


def _janela(app, montar: bool = True):
    from sh_analyzer_gui.janela import JanelaPrincipal

    janela = JanelaPrincipal()
    if montar:
        janela.montar_antes_de_abrir()
    janela.resize(1440, 900)
    janela.show()
    app.processEvents()
    return janela


def _fechar(app, janela) -> None:
    janela.projeto.pilha.setClean()
    janela.close()
    app.processEvents()


def importar_interface(_pasta: Path) -> dict[str, float]:
    def importar():
        import sh_analyzer_gui.app  # noqa: F401
        import sh_analyzer_gui.janela  # noqa: F401

    s, _ = cronometrar("importar_interface", importar)
    return {"s": s}


def criar_janela(_pasta: Path) -> dict[str, float]:
    from sh_analyzer_gui.janela import JanelaPrincipal

    app = _app()
    s, janela = cronometrar("criar_janela", JanelaPrincipal)
    _fechar(app, janela)
    return {"s": s}


def montar_areas(_pasta: Path) -> dict[str, float]:
    from PySide6.QtCore import QObject
    from sh_analyzer_gui.janela import JanelaPrincipal

    app = _app()
    janela = JanelaPrincipal()
    s, _ = cronometrar("montar_areas", janela.montar_antes_de_abrir)
    widgets = len(janela.findChildren(QObject))
    _fechar(app, janela)
    return {"s": s, "widgets": widgets}


def preparar_exemplo(pasta: Path) -> None:
    from sh_analyzer_gui import preferencias
    from sh_analyzer_gui.componentes.primeiros_passos import gerar_exemplo

    gerar_exemplo(preferencias.pasta("cache"))


def abrir_exemplo(_pasta: Path) -> dict[str, float]:
    app = _app()
    janela = _janela(app)
    s, _ = cronometrar("abrir_exemplo", janela.abrir_o_exemplo)
    fonte = janela.projeto.fontes[0]
    _esperar(app, lambda: fonte.integridade == "confere")
    _fechar(app, janela)
    return {"s": s}


def trocar_tema(_pasta: Path) -> dict[str, float]:
    from sh_analyzer_gui.tema.aplicar import aparencia

    app = _app()
    janela = _janela(app)

    def trocar():
        aparencia(app).aplicar("claro")
        app.processEvents()

    s, _ = cronometrar("trocar_tema", trocar)
    _fechar(app, janela)
    return {"s": s}


def figura(pasta: Path) -> dict[str, float]:
    """A vista de tempo do exemplo vira uma figura e sai em PNG: o desenho do Matplotlib e a exportação."""
    from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao

    app = _app()
    janela = _janela(app)
    janela.abrir_o_exemplo()
    fonte = janela.projeto.fontes[0]
    _esperar(app, lambda: fonte.integridade == "confere")
    janela.area.plotar_canal(fonte, fonte.canais[-1].numero)
    app.processEvents()
    janela.figura_da_vista_ativa()
    app.processEvents()
    destino = pasta / "figura.png"
    destino.unlink(missing_ok=True)

    def exportar():
        tarefa = janela.figuras.exportar(OpcoesDeExportacao("png"), destino)
        if tarefa is None:
            raise RuntimeError("a exportação da figura não começou")
        _esperar(app, lambda: not tarefa.ativa)
        if tarefa.erro:
            raise RuntimeError(f"a exportação da figura falhou: {tarefa.erro}")

    s, _ = cronometrar("figura", exportar)
    if not destino.is_file():
        raise RuntimeError("a figura não foi exportada")
    _fechar(app, janela)
    return {"s": s}


def trocar_area(_pasta: Path) -> dict[str, float]:
    """A troca de área com o exemplo plotado (MOV-02, a 1 920 px): o tempo até a página nova sem animação e com ela
    (a imagem da antiga e a da nova), e o tempo de quadro durante a animação (a meta: abaixo de 16 ms)."""
    from sh_analyzer_gui.janela import AREA_ANALISE, AREA_FIGURAS
    from sh_analyzer_gui.tema import movimento
    from sh_analyzer_gui.tema.aplicar import aparencia

    app = _app()
    janela = _janela(app)
    janela.resize(1920, 1080)
    janela.abrir_o_exemplo()
    fonte = janela.projeto.fontes[0]
    _esperar(app, lambda: fonte.integridade == "confere")
    for canal in fonte.canais:
        janela.area.plotar_canal(fonte, canal.numero)
    janela.area.abrir_espectro()
    janela.mostrar_area(AREA_FIGURAS)  # monta as Figuras fora da medida
    janela.mostrar_area(AREA_ANALISE)
    for _ in range(30):
        app.processEvents()
        time.sleep(0.005)
    antes = (movimento.desligado, aparencia(app).movimento)

    def trocar(area: int) -> None:
        janela.mostrar_area(area)
        pagina = janela.paginas.currentWidget()
        assert pagina is not None
        pagina.repaint()  # o primeiro quadro da página nova (ou da imagem por cima)

    try:
        movimento.desligado = True
        sem, _ = cronometrar("trocar_area", lambda: trocar(AREA_FIGURAS))
        trocar(AREA_ANALISE)
        movimento.desligado = False
        aparencia(app).movimento = "normal"
        com, _ = cronometrar("trocar_area", lambda: trocar(AREA_FIGURAS))
        quadros = []
        fim = time.perf_counter() + 1.0
        while janela.paginas.findChildren(movimento.Instantaneo) and time.perf_counter() < fim:
            inicio = time.perf_counter()
            app.processEvents()
            quadros.append(time.perf_counter() - inicio)
            time.sleep(0.001)
    finally:
        movimento.desligado, aparencia(app).movimento = antes
    _fechar(app, janela)
    quadros.sort()
    return {
        "s": com,
        "s_sem_animacao": sem,
        "quadro_p95_ms": 1e3 * quadros[int(0.95 * (len(quadros) - 1))],
        "quadro_max_ms": 1e3 * quadros[-1],
    }


def deslizar_os_paineis(_pasta: Path) -> dict[str, float]:
    """Recolher e abrir os três painéis da Análise com o exemplo plotado (MOV-04, a 1 920 px): o tempo até a geometria
    final, e o de cada quadro do deslize (a meta: abaixo de 16 ms)."""
    from sh_analyzer_gui.tema import movimento
    from sh_analyzer_gui.tema.aplicar import aparencia

    app = _app()
    janela = _janela(app)
    janela.resize(1920, 1080)
    janela.abrir_o_exemplo()
    fonte = janela.projeto.fontes[0]
    _esperar(app, lambda: fonte.integridade == "confere")
    for canal in fonte.canais:
        janela.area.plotar_canal(fonte, canal.numero)
    for _ in range(60):
        app.processEvents()
        time.sleep(0.005)
    antes = (movimento.desligado, aparencia(app).movimento)
    inicios, quadros = [], []
    try:
        movimento.desligado, aparencia(app).movimento = False, "normal"
        for dock in (janela.dock_projeto, janela.dock_inspetor, janela.dock_inferior) * 2:
            inicio = time.perf_counter()
            dock.setVisible(dock.isHidden())
            inicios.append(time.perf_counter() - inicio)
            app.processEvents()  # a pintura da geometria final
            while janela.estudio.findChildren(movimento.Instantaneo):
                inicio = time.perf_counter()
                app.processEvents()
                quadros.append(time.perf_counter() - inicio)
                time.sleep(0.001)
    finally:
        movimento.desligado, aparencia(app).movimento = antes
    _fechar(app, janela)
    quadros.sort()
    return {
        "s": sum(inicios) / len(inicios),
        "quadro_p95_ms": 1e3 * quadros[int(0.95 * (len(quadros) - 1))],
        "quadro_max_ms": 1e3 * quadros[-1],
    }


CASOS: dict[str, Caso] = {
    "importar_motor": Caso(importar_motor),
    "abrir_captura": Caso(abrir_captura, preparar_captura),
    "conferir_integridade": Caso(conferir_integridade, preparar_captura),
    "piramide": Caso(piramide, preparar_captura),
    "materializacao": Caso(materializacao, preparar_captura),
    "welch": Caso(welch),
    "welch_em_blocos": Caso(welch_em_blocos, preparar_captura),
    "espectrograma": Caso(espectrograma),
    "bandas_iec": Caso(bandas_iec),
    "qualidade": Caso(qualidade, preparar_captura),
    "exportar_hdf5": Caso(exportar_hdf5, preparar_captura),
    "importar_interface": Caso(importar_interface, interface=True),
    "criar_janela": Caso(criar_janela, interface=True),
    "montar_areas": Caso(montar_areas, interface=True),
    "abrir_exemplo": Caso(abrir_exemplo, preparar_exemplo, interface=True),
    "trocar_tema": Caso(trocar_tema, interface=True),
    "trocar_area": Caso(trocar_area, preparar_exemplo, interface=True),
    "deslizar_os_paineis": Caso(deslizar_os_paineis, preparar_exemplo, interface=True),
    "figura": Caso(figura, preparar_exemplo, interface=True),
    "vazio": Caso(vazio, oculto=True),
}
