"""A envoltória sem batimento (docs/plan-v1.5.md, GRA-01), as colunas num polígono só e a cor do traço nas telas com
escala."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from sh_analyzer_gui.dados.consulta import colunas_do_ciclo, envoltoria_de_ciclos  # noqa: E402
from sh_analyzer_gui.dados.piramide import construir  # noqa: E402
from sh_analyzer_gui.graficos.colunas import em_degraus  # noqa: E402
from sh_analyzer_gui.graficos.traco_lod import TracoLOD  # noqa: E402

FS, SEGUNDOS = 100_000.0, 5.0


def _rede(pico: float = 100.0) -> np.ndarray:
    return (pico * np.sin(2 * np.pi * 60 * np.arange(int(FS * SEGUNDOS)) / FS)).astype(np.float32)


@pytest.fixture
def vista(qtbot):
    w = pg.PlotWidget()
    qtbot.addWidget(w)
    w.resize(1280, 400)
    w.hideAxis("left")
    w.hideAxis("bottom")
    w.show()

    def abrir(valores, x0=0.0, x1=SEGUNDOS):
        (piramide,) = construir(valores)
        item = TracoLOD(piramide, valores, FS, cor="#7dd3fc")
        w.addItem(item)
        w.setYRange(-150, 150, padding=0)
        w.setXRange(x0, x1, padding=0)
        qtbot.waitUntil(lambda: item.pinturas > 0 and item.consulta is not None, timeout=3_000)
        return item

    abrir.vista = w
    return abrir


@pytest.mark.parametrize("largura", [900, 1280, 1920])
def test_a_captura_inteira_nao_parece_modulada(vista, largura):
    vista.vista.resize(largura, 400)
    item = vista(_rede())
    colunas = item.consulta
    assert np.ptp(colunas.maximos) > 25  # as colunas, sozinhas, sobem e descem
    _x, minimos, maximos, opacidade = item.ciclos
    assert opacidade > 0
    dentro = slice(10, -10)  # nas pontas, a captura corta um ciclo no meio
    assert np.all(maximos[dentro] > 99) and np.all(minimos[dentro] < -99)  # a amplitude de verdade, em toda coluna
    assert np.all(maximos >= colunas.maximos) and np.all(minimos <= colunas.minimos)


def test_a_faixa_some_quando_ja_se_ve_a_onda(vista):
    assert vista(_rede(), 0.0, 0.5).ciclos is None  # 43 colunas por ciclo
    assert colunas_do_ciclo(1 / 60 / 12.5)[1] == 0 and colunas_do_ciclo(1 / 60 / 6)[1] == 1
    assert 0 < colunas_do_ciclo(1 / 60 / 9)[1] < 1  # aparece aos poucos
    assert colunas_do_ciclo(0.03) == (0, 0.0)  # cada coluna já cobre um ciclo


def test_um_pico_isolado_nao_se_alarga_e_um_buraco_continua_buraco():
    maximos = np.sin(2 * np.pi * np.arange(400) / 5.3) * 10
    maximos[200] = 99.0
    _, fechados = envoltoria_de_ciclos(-maximos, maximos, 7)
    assert np.flatnonzero(fechados > 11).tolist() == [200]
    assert len(envoltoria_de_ciclos(maximos[:3], maximos[:3], 7)[1]) == 3  # mais colunas por ciclo do que há na tela


def test_a_faixa_pintada_e_clara_e_as_colunas_tem_a_cor_inteira(vista):
    item = vista(_rede())
    imagem = vista.vista.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    cores = np.frombuffer(imagem.constBits(), np.uint32).reshape(imagem.height(), -1) & 0xFFFFFF
    cheia = np.count_nonzero(cores == 0x7DD3FC)
    valores, vezes = np.unique(cores, return_counts=True)
    segunda = vezes[(valores != 0x7DD3FC) & (valores != 0)].max()
    assert cheia > 10_000 and segunda > 10_000 and item.ciclos is not None


def test_a_cor_do_traco_e_inteira_numa_tela_a_200_por_cento(vista):
    """A caneta cosmética já é em pixels do dispositivo: dividida pela escala, o traço saía com metade da cor."""
    item = vista(_rede(), 0.0, 0.5)
    item._dpr = 2.0
    imagem = QImage(1280, 400, QImage.Format.Format_RGB32)
    imagem.setDevicePixelRatio(2.0)
    imagem.fill(0)
    p = QPainter(imagem)
    p.setTransform(item.sceneTransform())
    item.paint(p)
    p.end()
    cores = np.frombuffer(imagem.constBits(), np.uint32) & 0xFFFFFF
    assert set(np.unique(cores).tolist()) == {0, 0x7DD3FC}


@pytest.mark.parametrize("ruido", [0.0, 1.0, 60.0])
def test_o_poligono_pinta_os_mesmos_pixels_das_linhas(qapp, ruido):
    sorteio, n = np.random.default_rng(3), 500
    x = np.arange(n) + 0.5
    alto, baixo = 80 + sorteio.normal(size=n) * ruido, 220 + sorteio.normal(size=n) * ruido
    alto, baixo = np.minimum(alto, baixo), np.maximum(alto, baixo) + 1
    imagens = []
    for poligono in (False, True):
        imagem = QImage(n, 300, QImage.Format.Format_RGB32)
        imagem.fill(0)
        p = QPainter(imagem)
        if poligono:
            p.fillPath(em_degraus(x, alto, baixo, sempre=True), QColor("#ffffff"))
        else:
            p.setPen(QColor("#ffffff"))
            for a, b, c in zip(x, alto, baixo, strict=True):
                p.fillRect(int(a), int(np.floor(b)), 1, int(np.floor(c) - np.floor(b)) + 1, QColor("#ffffff"))
        p.end()
        imagens.append(imagem)
    assert imagens[0] == imagens[1]
    assert (em_degraus(x, alto, baixo) is None) == (ruido > 30)  # picado, as linhas custam menos


def test_duas_colunas_no_mesmo_pixel_guardam_os_dois_extremos(qapp):
    caminho = em_degraus(np.array([10.2, 10.8, 11.5]), np.array([50.0, 20.0, 50.0]), np.array([60.0, 55.0, 60.0]), True)
    caixa = caminho.boundingRect()
    assert (caixa.left(), caixa.right(), caixa.top(), caixa.bottom()) == (10.0, 12.0, 20.0, 61.0)
