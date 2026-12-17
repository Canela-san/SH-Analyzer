"""Um quadro, uma pintura (DES-06): cada passo de um arrasto pinta o gráfico uma vez, já com a consulta certa; uma tira
estreita redesenha só as colunas dela; e o tempo dos quadros à vista, para o diagnóstico."""

from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from capturas_sinteticas import escrever_bin  # noqa: E402
from PySide6.QtCore import QPointF, QRectF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath  # noqa: E402
from sh_analyzer_gui.dados.piramide import construir  # noqa: E402
from sh_analyzer_gui.graficos.medidor_de_quadros import MedidorDeQuadros, resumir  # noqa: E402
from sh_analyzer_gui.graficos.traco_lod import TracoLOD  # noqa: E402
from test_gui_recortar import janela  # noqa: E402, F401

FS = 200_000.0


@pytest.fixture
def com_captura(janela, qtbot, tmp_path):  # noqa: F811
    t = np.arange(200_000) / FS
    rng = np.random.default_rng(1)
    v = [3 * np.sin(2 * np.pi * 60 * t) + rng.normal(0, 0.1, len(t)), np.sin(2 * np.pi * 60 * t - 0.4)]
    (fonte,) = janela.controle.abrir_capturas([escrever_bin(tmp_path / "c.bin", v)])
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=10_000)
    for canal in fonte.canais:
        janela.area.plotar_canal(fonte, canal.numero)
    janela.show()
    return janela


def _caixas(widget) -> list[pg.ViewBox]:
    cenas = {g.scene() for g in widget.findChildren(pg.GraphicsView) if g.isVisible()}
    return [i for c in cenas for i in c.items() if isinstance(i, pg.ViewBox) and i.isVisible() and i.height() > 40]


def _parado(w, janela) -> bool:  # noqa: F811
    return getattr(w, "_tarefa", None) is None and not janela.tarefas.ativas and not w._espera.isActive()


@pytest.mark.parametrize("tipo", ["tempo", "espectro", "bandas", "espectrograma", "xy", "transferencia", "histograma"])
def test_cada_passo_do_arrasto_pinta_uma_vez(com_captura, qtbot, qapp, monkeypatch, tipo):
    area = com_captura.area
    w = area.widget_da_vista(com_captura.projeto.vistas[0] if tipo == "tempo" else area.abrir_analise(tipo))
    if tipo != "tempo":
        qtbot.waitUntil(lambda: _parado(w, com_captura), timeout=20_000)
    qtbot.wait(300)
    caixa = max(_caixas(w), key=lambda c: c.width() * c.height())
    (x0, x1), _ = caixa.viewRange()
    largura = x1 - x0
    caixa.setXRange(x0 + 0.2 * largura, x0 + 0.8 * largura, padding=0)
    qtbot.wait(200)
    pintados = []
    preparar = pg.GraphicsScene.prepareForPaint
    monkeypatch.setattr(pg.GraphicsScene, "prepareForPaint", lambda cena: (pintados.append(cena), preparar(cena))[1])
    for passo in range(6):
        pintados.clear()
        caixa.translateBy(x=0.01 * largura)
        for _ in range(5):
            qapp.processEvents()
        assert pintados, passo
        vezes = {id(c): pintados.count(c) for c in pintados}
        assert max(vezes.values()) == 1, (passo, vezes)  # eram 2: a escala só era aplicada dentro da pintura


def test_a_unica_pintura_ja_tem_a_consulta_da_janela_nova(com_captura, qtbot, qapp, monkeypatch):
    w = com_captura.area.widget_da_vista(com_captura.projeto.vistas[0])
    qtbot.wait(200)
    item = next(iter(w.itens.values()))
    caixa = item.getViewBox()
    consultas = []
    preparar = pg.GraphicsScene.prepareForPaint  # o começo da pintura
    monkeypatch.setattr(
        pg.GraphicsScene, "prepareForPaint", lambda cena: (consultas.append(item.consulta), preparar(cena))[1]
    )
    antes = item.consulta
    caixa.setXRange(0.2, 0.3, padding=0)
    for _ in range(5):
        qapp.processEvents()
    assert consultas and all(c is not antes for c in consultas)


def _pintar(item, retangulo: QRectF | None) -> np.ndarray:
    """O traço desenhado num papel de 600 × 300, inteiro ou só num pedaço exposto (em pixels)."""

    papel = QImage(600, 300, QImage.Format.Format_RGB32)
    papel.fill(QColor("black"))
    p = QPainter(papel)
    para_a_tela = item.sceneTransform()
    opcao = SimpleNamespace(exposedRect=item.boundingRect())
    if retangulo is not None:
        p.setClipRect(retangulo)
        opcao.exposedRect = para_a_tela.inverted()[0].mapRect(retangulo)
    p.setTransform(para_a_tela)
    item.paint(p, opcao)
    p.end()
    return np.frombuffer(papel.constBits(), np.uint32).reshape(300, 600).copy()


@pytest.mark.parametrize("faixa", [None, 0.4])
def test_uma_tira_estreita_desenha_so_as_colunas_dela_e_igual(qtbot, faixa):
    x = (9000 * np.sin(np.arange(400_000) / 3000) + np.random.default_rng(2).normal(0, 900, 400_000)).astype(np.int16)
    x[150_000] = 30_000  # um pico
    (piramide,) = construir(x)
    g = pg.PlotWidget()
    qtbot.addWidget(g)
    item = TracoLOD(piramide, x, 400_000.0, faixa_translucida=faixa)
    g.addItem(item)
    g.resize(600, 300)
    g.show()
    qtbot.wait(100)
    g.getViewBox().setXRange(0.1, 0.9, padding=0)
    qtbot.wait(100)
    inteiro = _pintar(item, None)
    assert (inteiro & 0xFFFFFF).any()
    esquerda = int(item.sceneTransform().map(QPointF(0.1, 0.0)).x())
    for x0, largura in ((esquerda + 5, 3), (200, 1), (210, 40), (560, 40)):
        tira = _pintar(item, QRectF(x0, 0, largura, 300))
        np.testing.assert_array_equal(tira[:, x0 : x0 + largura], inteiro[:, x0 : x0 + largura])
        assert not (tira[:, : x0 - 1] & 0xFFFFFF).any()
    assert item._colunas is not None
    colunas, _topo = item._expostas(item._colunas, QRectF(0.5, -1e6, 0.001, 2e6))
    assert 0 < colunas.elementCount() < 0.05 * item._colunas.elementCount()
    fora, _ = item._expostas(item._colunas, QRectF(5.0, 0, 0.001, 1))
    assert isinstance(fora, QPainterPath) and fora.elementCount() == 0


def test_o_tempo_dos_quadros(com_captura, qtbot, tmp_path, monkeypatch):
    preparar = pg.GraphicsScene.prepareForPaint
    acao = com_captura.acoes["tempo_dos_quadros"]
    acao.trigger()
    medidor = com_captura.medidor_de_quadros
    assert isinstance(medidor, MedidorDeQuadros) and medidor.isVisible() and medidor.resumo is None
    caixa = next(iter(com_captura.area.widget_da_vista(com_captura.projeto.vistas[0]).itens.values())).getViewBox()
    for k in range(20):
        caixa.setXRange(0.1 + 0.01 * k, 0.5 + 0.01 * k, padding=0)
        qtbot.wait(5)
    qtbot.waitUntil(lambda: medidor.resumo is not None and medidor.resumo.quadros >= 5, timeout=5_000)
    qtbot.waitUntil(lambda: "p95" in medidor.text(), timeout=5_000)
    monkeypatch.setattr("sh_analyzer_gui.registro.pasta_do_log", lambda: tmp_path)
    assert "quadros: mediana" in com_captura.registrar_estado_dos_graficos().read_text(encoding="utf-8")
    acao.trigger()
    assert medidor.isHidden() and pg.GraphicsScene.prepareForPaint is preparar  # desligado, nada fica no caminho
    r = resumir([1.0] * 99 + [50.0])
    assert (r.quadros, r.mediana_ms, r.pior_ms) == (100, 1.0, 50.0) and resumir([]) is None
