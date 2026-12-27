"""A tela é o desenho de agora (docs/gui-plano-v1.1.md, A.3): depois de cada gesto sorteado (a roda, as faixas
digitadas, o arrasto, o ajustar, o voltar, a frequência log, o método, o "Valores" com o mouse passando, a janela de
tempo que muda o espectro), o que está na tela (o ``backing store`` da janela, com as repinturas parciais) é igual ao
gráfico desenhado inteiro de novo (``grab``). Pega a classe inteira dos bugs de pintura velha: o traço que sumia
depois de alguns zooms (o retângulo do item preso na primeira vista, 02/12/2026) e o desenho que trocava só por onde o
mouse passava.

A plataforma ``offscreen`` guarda a tela da janela como uma imagem que só muda onde o Qt repinta, igual a uma tela de
verdade; o ``grab`` do widget pinta tudo de novo. Uma falha imprime a semente e os passos até ela.

``SH_PINTURA_SEQUENCIAS=N`` roda N sementes de cada vista (o padrão, 3, é o da CI)."""

import os
import random
import time

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

FS = 200_000.0
N = 1_200_000  # 6 s: a janela de tempo anda por trechos de tamanhos diferentes
SEQUENCIAS = int(os.environ.get("SH_PINTURA_SEQUENCIAS", "3"))
PASSOS = 18
LIMITE = 0.001  # a fração dos pixels que pode diferir (a borda de um texto)
PERSISTENCIA_S = 0.3  # quanto a diferença tem de durar para ser tela velha


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    qtbot.waitExposed(j)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


@pytest.fixture
def aberto(janela, qtbot, tmp_path):
    """Uma rede de 60 Hz com ±9 V (a faixa do ADC vai a ±10,24 V) e supraharmônicos, no tempo e no espectro (o
    espectro segue a janela de tempo)."""
    t = np.arange(N) / FS
    v = (
        9 * np.sin(2 * np.pi * 60 * t)
        + 0.1 * np.sin(2 * np.pi * 9_000 * t)
        + np.random.default_rng(3).normal(0, 0.003, N)
    )
    caminho = escrever_bin(tmp_path / "rede.bin", [v, 0.1 * v], grandezas=(0, 0), versao=9)
    (fonte,) = janela.controle.abrir_capturas([caminho])
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=10_000)
    janela.area.plotar_canal(fonte, 0)
    vista_tempo = janela.vista_ativa()
    tempo = janela.area.widget_da_vista(vista_tempo)
    janela.acoes["espectro"].trigger()
    espectro = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: bool(espectro.resultados), timeout=10_000)
    espectro.trecho.botao(0).click()  # o trecho é a janela visível do tempo: muda com ela
    return janela, vista_tempo, tempo, espectro


def _rgb(imagem: QImage) -> np.ndarray:
    imagem = imagem.convertToFormat(QImage.Format.Format_RGB32)
    bruto = np.frombuffer(imagem.constBits(), np.uint8).reshape(imagem.height(), imagem.bytesPerLine())
    return bruto[:, : imagem.width() * 4].reshape(imagem.height(), imagem.width(), 4)[:, :, :3].astype(np.int16)


def diferenca(grafico) -> float:
    """A fração dos pixels do ``grafico`` em que a tela (o que o Qt repintou até agora) e o desenho inteiro de agora
    diferem. Sem processar eventos entre as duas: nada chega no meio."""
    topo = grafico.window()
    canto = grafico.mapTo(topo, QPoint(0, 0))
    tela = topo.screen().grabWindow(topo.winId(), canto.x(), canto.y(), grafico.width(), grafico.height())
    a, b = _rgb(tela.toImage()), _rgb(grafico.grab().toImage())
    if a.shape != b.shape:
        return 1.0
    return float((np.abs(a - b).max(axis=2) > 40).mean())


def tela_velha(qtbot, grafico) -> float:
    """A diferença que fica (:func:`diferenca`): uma repintura já pedida (o quadro de uma animação, o resultado que
    acabou de chegar) chega em poucos milissegundos; a tela velha de verdade fica até outro gesto. Espera até
    :data:`PERSISTENCIA_S` antes de dizer que ficou."""
    fracao, fim = diferenca(grafico), time.monotonic() + PERSISTENCIA_S
    while fracao > LIMITE and time.monotonic() < fim:
        qtbot.wait(10)
        fracao = diferenca(grafico)
    return fracao


def tracos_mal_pintados(grafico) -> list[str]:
    """Os traços (``TracoLOD``) que a cena deixaria de pintar: um traço com dados na faixa visível tem o retângulo
    cobrindo essa parte e é pintado no desenho inteiro. A tela velha não pega este caso (o desenho inteiro também
    pula o item fora do retângulo): era o traço que sumia depois de alguns zooms (02/12/2026)."""
    from sh_analyzer_gui.graficos.traco_lod import TracoLOD

    tracos = [i for i in grafico.scene().items() if isinstance(i, TracoLOD) and i.isVisible()]
    antes = {i: i.pinturas for i in tracos}
    grafico.grab()
    problemas = []
    for item in tracos:
        caixa = item.getViewBox()
        visivel = item.mapRectFromView(caixa.viewRect()).normalized().intersected(item._retangulo_dos_dados())
        if visivel.isEmpty():
            continue
        r = item.boundingRect()
        folga_x, folga_y = 1e-9 * max(visivel.width(), 1e-30), 1e-9 * max(visivel.height(), 1e-30)
        if not (
            r.left() <= visivel.left() + folga_x
            and r.right() >= visivel.right() - folga_x
            and r.top() <= visivel.top() + folga_y
            and r.bottom() >= visivel.bottom() - folga_y
        ):
            problemas.append(f"{item.nome}: o retângulo {r} não cobre o visível {visivel}")
        elif item.pinturas == antes[item]:
            problemas.append(f"{item.nome}: não foi pintado")
    return problemas


def itens_orfaos(vista) -> list[str]:
    """As curvas na cena que a vista não conhece mais (um traço trocado que ficou desenhado por baixo)."""
    import pyqtgraph as pg
    from sh_analyzer_gui.graficos.traco_lod import TracoLOD

    conhecidos = set(vista.curvas.values()) if hasattr(vista, "curvas") else None
    if conhecidos is None:
        return []
    cenas = {vista.grafico.scene()}
    soltos = [
        i
        for c in cenas
        for i in c.items()
        if isinstance(i, (TracoLOD, pg.PlotDataItem))
        and i not in conhecidos
        and i.parentItem() is not None
        and i.getViewBox() is vista.grafico.getViewBox()
    ]
    return [type(i).__name__ for i in soltos]


def _no_grafico(rng: random.Random, caixa) -> QPointF:
    r = caixa.viewRect()
    return QPointF(r.left() + rng.random() * r.width(), r.top() + rng.random() * r.height())


def gestos_do_tempo(tempo, rng: random.Random):
    caixa = next(iter(tempo.faixas.values())).getViewBox()
    duracao = N / FS

    def janela_qualquer():
        largura = 10 ** rng.uniform(-4, np.log10(duracao))
        x0 = rng.uniform(0, duracao - largura)
        caixa.setXRange(x0, x0 + largura, padding=0)

    return {
        "roda": lambda: caixa.scaleBy(
            x=rng.choice([0.5, 0.8, 1.25, 2.0]), y=rng.choice([None, 0.7, 1.4]), center=_no_grafico(rng, caixa)
        ),
        "x digitado": janela_qualquer,
        "um período": lambda: caixa.setXRange(
            *(lambda x0: (x0, x0 + 1 / 60))(rng.uniform(0, duracao - 0.02)), padding=0
        ),
        "y digitado": lambda: caixa.setYRange(*sorted(rng.uniform(-11, 11) for _ in range(2)), padding=0),
        "y cabe": lambda: caixa.setYRange(-10.5, 10.5, padding=0),
        "arrasto": lambda: caixa.translateBy(
            x=caixa.viewRect().width() * rng.uniform(-0.6, 0.6), y=caixa.viewRect().height() * rng.uniform(-0.6, 0.6)
        ),
        "ajustar": tempo.acao_ajustar.trigger,
        "voltar": tempo.acao_voltar.trigger,
    }


def gestos_do_espectro(tempo, espectro, rng: random.Random):
    caixa = espectro.grafico.getViewBox()
    gestos = gestos_do_tempo(tempo, rng)

    def valores():
        if not espectro.acao_valores.isChecked():
            espectro.acao_valores.setChecked(True)
        area = espectro.grafico.viewport()
        for _ in range(6):
            QTest.mouseMove(area, QPoint(rng.randrange(20, area.width() - 20), rng.randrange(20, area.height() - 20)))

    return {
        "roda": lambda: caixa.scaleBy(
            x=rng.choice([0.5, 0.8, 1.25, 2.0]), y=rng.choice([None, 0.7, 1.4]), center=_no_grafico(rng, caixa)
        ),
        "arrasto": lambda: caixa.translateBy(
            x=caixa.viewRect().width() * rng.uniform(-0.5, 0.5), y=caixa.viewRect().height() * rng.uniform(-0.5, 0.5)
        ),
        "ajustar": espectro.acao_ajustar.trigger,
        "log": espectro.log.trigger,
        "método": lambda: espectro.metodo.escolher(rng.randrange(2)),
        "valores": valores,
        # A janela do tempo muda o trecho: o espectro novo tem outro número de bins e outro espaçamento.
        "janela do tempo": gestos["x digitado"],
        "um período do tempo": gestos["um período"],
    }


def _rodar(qtbot, grafico, gestos, semente: int, esperar=lambda: True, vista=None):
    rng = random.Random(semente)
    feitos = []
    for _ in range(PASSOS):
        nome = rng.choice(sorted(gestos))
        feitos.append(nome)
        gestos[nome]()
        qtbot.wait(40)
        qtbot.waitUntil(esperar, timeout=10_000)
        qtbot.wait(20)
        fracao = tela_velha(qtbot, grafico)
        assert fracao <= LIMITE, f"semente {semente}: a tela ficou velha em {fracao:.2%} depois de {feitos}"
        problemas = tracos_mal_pintados(grafico)
        assert not problemas, f"semente {semente}: {problemas} depois de {feitos}"
        if vista is not None:
            orfaos = itens_orfaos(vista)
            assert not orfaos, f"semente {semente}: curvas órfãs na cena {orfaos} depois de {feitos}"


@pytest.mark.parametrize("semente", range(SEQUENCIAS))
def test_a_vista_de_tempo_mostra_o_desenho_de_agora(aberto, qtbot, semente):
    janela, vista_tempo, tempo, _espectro = aberto
    janela.area.ativar_vista(vista_tempo)
    qtbot.waitUntil(lambda: tempo.isVisible(), timeout=5_000)
    _rodar(qtbot, tempo.grafico, gestos_do_tempo(tempo, random.Random(semente)), 100 + semente)


@pytest.mark.parametrize("semente", range(SEQUENCIAS))
def test_a_vista_de_espectro_mostra_o_desenho_de_agora(aberto, qtbot, semente):
    _janela, _vista_tempo, tempo, espectro = aberto
    assert espectro.isVisible()
    pronto = lambda: (  # noqa: E731
        espectro.opcoes_calculadas == espectro.opcoes and not any(r.aguardando for r in espectro.resultados)
    )
    _rodar(
        qtbot,
        espectro.grafico,
        gestos_do_espectro(tempo, espectro, random.Random(semente)),
        200 + semente,
        esperar=pronto,
        vista=espectro,
    )


def test_um_pedaco_repintado_e_igual_ao_desenho_inteiro(aberto, qtbot):
    """O cursor e a etiqueta do "Valores" repintam tiras estreitas da faixa translúcida do espectro. Duas colunas que
    caem no mesmo pixel não somam a transparência: era a moldura clara onde o mouse passava."""
    _janela, _vista_tempo, _tempo, espectro = aberto
    grafico, rng = espectro.grafico, random.Random(1)
    qtbot.wait(300)
    area, topo = grafico.viewport(), grafico.window()
    canto = grafico.mapTo(topo, QPoint(0, 0))
    inteiro = _rgb(grafico.grab().toImage())
    for _ in range(60):
        largura, altura = rng.choice([(3, 200), (150, 24), (1, 100), (40, 40)])
        x, y = rng.randrange(60, area.width() - largura), rng.randrange(100, area.height() - altura)
        area.repaint(x, y, largura, altura)
        tela = topo.screen().grabWindow(topo.winId(), canto.x(), canto.y(), grafico.width(), grafico.height())
        outros = int((np.abs(_rgb(tela.toImage()) - inteiro).max(axis=2) > 8).sum())
        assert outros == 0, f"{outros} pixels mudaram ao repintar {largura} x {altura} em ({x}, {y})"


def test_a_comparacao_pega_a_tela_velha(qapp, qtbot):
    """O próprio detector: um item que muda o desenho sem pedir a repintura deixa a tela diferente do desenho."""
    import pyqtgraph as pg
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor

    class Quadrado(pg.GraphicsObject):
        cor = QColor("#ffffff")

        def boundingRect(self):
            return QRectF(0, 0, 1, 1)

        def paint(self, p, *_):
            p.fillRect(QRectF(0, 0, 1, 1), self.cor)

    grafico = pg.PlotWidget(background="#000000")
    grafico.resize(300, 200)
    qtbot.addWidget(grafico)
    grafico.show()
    qtbot.waitExposed(grafico)
    item = Quadrado()
    grafico.addItem(item)
    grafico.getViewBox().setRange(xRange=(-1, 2), yRange=(-1, 2), padding=0)
    qtbot.wait(50)
    assert diferenca(grafico) <= LIMITE
    item.cor = QColor("#000000")  # sem update()
    qtbot.wait(50)
    assert tela_velha(qtbot, grafico) > 0.05
    item.update()
    qtbot.wait(50)
    assert diferenca(grafico) <= LIMITE


def test_o_projeto_reaberto_perto_nao_perde_o_traco(aberto, qtbot, tmp_path):
    """O relato de 02/12/2026, com o projeto do usuário: reaberto numa janela de três ciclos, a vista ficava no Y de 0
    a 1 da caixa nova (só o tempo do projeto era aplicado), o primeiro desenho do traço via esse Y, e o retângulo do
    item ficava preso nele. Ajustar, pôr um período no X e mexer no Y: daí em diante, qualquer zoom fazia o traço
    sumir. Agora o Y se ajusta aos dados ao reabrir, e o retângulo acompanha a vista."""
    janela, vista_tempo, tempo, _espectro = aberto
    janela.area.ativar_vista(vista_tempo)
    caixa = next(iter(tempo.faixas.values())).getViewBox()
    caixa.setXRange(2.0, 2.05, padding=0)
    qtbot.wait(50)
    assert janela.controle.salvar_como(tmp_path / "perto.shproj")
    assert janela.controle.abrir(tmp_path / "perto.shproj")
    vista = next(v for v in janela.projeto.vistas if v.tipo == "tempo")
    janela.area.ativar_vista(vista)
    tempo = janela.area.widget_da_vista(vista)
    qtbot.waitUntil(lambda: bool(tempo.itens) and tempo.isVisible(), timeout=10_000)
    qtbot.wait(100)
    caixa = next(iter(tempo.faixas.values())).getViewBox()
    (x0, x1), (y0, y1) = caixa.viewRange()
    assert x0 == pytest.approx(2.0) and x1 == pytest.approx(2.05)  # o tempo do projeto
    assert y0 < -8.5 and y1 > 8.5, (y0, y1)  # e o Y dos dados, não o 0 a 1
    passos = {
        "ajustar": tempo.acao_ajustar.trigger,
        "um período": lambda: caixa.setXRange(0.0, 1 / 60, padding=0),
        "y cabe": lambda: caixa.setYRange(-10.5, 10.5, padding=0),
        "y no pico": lambda: caixa.setYRange(5, 10, padding=0),
        "zoom": lambda: caixa.scaleBy(x=0.5, y=0.5, center=caixa.targetRect().center()),
        "zoom de novo": lambda: caixa.scaleBy(x=0.5, y=0.5, center=caixa.targetRect().center()),
    }
    feitos = []
    for nome, passo in passos.items():
        passo()
        feitos.append(nome)
        qtbot.wait(40)
        assert not tracos_mal_pintados(tempo.grafico), feitos
        assert tela_velha(qtbot, tempo.grafico) <= LIMITE, feitos


def test_redesenhar_e_registrar_o_estado_dos_graficos(aberto, qtbot, tmp_path, monkeypatch):
    """O diagnóstico para quando o bug aparece na máquina do usuário: o Ctrl+Shift+F5 refaz os traços e repinta os
    gráficos; o Ctrl+Alt+Shift+G grava o estado deles (os itens, os retângulos, as faixas de cada caixa) na pasta do
    log, sem amostras."""
    from sh_analyzer_gui.graficos.traco_lod import TracoLOD

    janela, vista_tempo, tempo, espectro = aberto
    monkeypatch.setenv("SH_ANALYZER_LOG", str(tmp_path / "log"))
    caixa = espectro.grafico.getViewBox()
    caixa.setXRange(1_000, 20_000, padding=0)
    qtbot.wait(30)
    traco = next(i for i in espectro.grafico.scene().items() if isinstance(i, TracoLOD))
    antes = traco.recalculos
    assert janela.acoes["redesenhar_graficos"].shortcut().toString() == "Ctrl+Shift+F5"
    janela.acoes["redesenhar_graficos"].trigger()
    assert traco.recalculos > antes
    assert janela.redesenhar_graficos() >= 1
    janela.acoes["estado_dos_graficos"].trigger()
    (arquivo,) = (tmp_path / "log").glob("graficos-*.txt")
    texto = arquivo.read_text(encoding="utf-8")
    assert "TracoLOD" in texto and "OpenGL" in texto and "PyQtGraph" in texto
    assert "x=(1000, 20000)" in texto  # a faixa de agora, e ela no histórico das faixas
    assert "as últimas" in texto and texto.count("#") > 2


def test_os_graficos_sem_o_indice_bsp(aberto):
    """A cena de cada gráfico sem o índice BSP (os itens mudam de retângulo a cada zoom; graficos/remendos.py), e a
    repintura parcial sem o OpenGL (com ele, a inteira)."""
    import pyqtgraph as pg
    from PySide6.QtWidgets import QApplication, QGraphicsScene, QGraphicsView
    from sh_analyzer_gui.graficos.remendos import ajustar_grafico

    graficos = [g for w in QApplication.topLevelWidgets() for g in w.findChildren(pg.GraphicsView)]
    assert len(graficos) >= 2
    for g in graficos:
        assert g.scene().itemIndexMethod() == QGraphicsScene.ItemIndexMethod.NoIndex
        assert g.viewportUpdateMode() == QGraphicsView.ViewportUpdateMode.MinimalViewportUpdate
    g = graficos[0]

    class ViewportDoOpenGL(pg.QtWidgets.QWidget):  # o nome da classe é o que diz que é outro viewport
        pass

    g.setViewport(ViewportDoOpenGL())
    ajustar_grafico(g)
    assert g.viewportUpdateMode() == QGraphicsView.ViewportUpdateMode.FullViewportUpdate
