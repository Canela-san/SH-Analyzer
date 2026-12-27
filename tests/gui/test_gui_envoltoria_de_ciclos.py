"""A envoltória sem batimento (docs/plan-v1.5.md, GRA-01), as colunas num polígono só e a cor do traço nas telas com
escala."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPdfWriter  # noqa: E402
from sh_analyzer_gui.dados.consulta import colunas_do_ciclo, envoltoria_de_ciclos  # noqa: E402
from sh_analyzer_gui.dados.piramide import construir  # noqa: E402
from sh_analyzer_gui.graficos import colunas  # noqa: E402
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
        w.getViewBox().setYRange(-150, 150, padding=0)
        w.getViewBox().setXRange(x0, x1, padding=0)
        qtbot.waitUntil(lambda: item.pinturas > 0 and item.consulta is not None, timeout=3_000)
        return item

    abrir.vista = w
    return abrir


@pytest.mark.parametrize("largura", [900, 1280, 1920])
def test_a_captura_inteira_nao_parece_modulada(vista, largura):
    vista.vista.resize(largura, 400)
    item = vista(_rede())
    vistas = item.consulta
    assert np.ptp(vistas.maximos) > 25  # as colunas, sozinhas, sobem e descem
    _x, minimos, maximos, opacidade = item.ciclos
    assert opacidade > 0
    dentro = slice(10, -10)  # nas pontas, a captura corta um ciclo no meio
    assert np.all(maximos[dentro] > 99) and np.all(minimos[dentro] < -99)  # a amplitude de verdade, em toda coluna
    assert np.all(maximos >= vistas.maximos) and np.all(minimos <= vistas.minimos)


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


def _linha_por_linha(n: int, altura: int, colunas) -> QImage:
    """O que as colunas pintam, pixel a pixel (a referência)."""
    imagem = QImage(n, altura, QImage.Format.Format_RGB32)
    imagem.fill(0)
    p = QPainter(imagem)
    for x, a, b in colunas:
        p.fillRect(int(np.floor(x)), int(np.floor(a)), 1, int(np.floor(b) - np.floor(a)) + 1, QColor("#7dd3fc"))
    p.end()
    return imagem


@pytest.mark.parametrize("passo", [1, 2, 4])
@pytest.mark.parametrize(
    "ruido, altura, jeito", [(0, 140, "em_degraus"), (60, 140, "_mascara"), (300, 200, None), (30, 3, "_linhas")]
)
@pytest.mark.parametrize("recorte", [None, QRect(40, 30, 333, 171)])
def test_as_colunas_pintam_os_mesmos_pixels_uma_a_uma(qapp, monkeypatch, passo, ruido, altura, jeito, recorte):
    """O polígono (o contorno liso), a máscara (o picado, também com o que sai da tela) e as linhas (as curtas)."""
    usado: list[object] = [] if jeito else ["qualquer um"]
    if jeito:
        original = getattr(colunas, jeito)
        monkeypatch.setattr(colunas, jeito, lambda *a: usado.append(1) or original(*a))
    sorteio, n = np.random.default_rng(3), 500 // passo
    x = (np.arange(n) + 0.5) * passo
    um = 80 + sorteio.normal(size=n) * ruido
    outro = um + altura + (abs(sorteio.normal(size=n)) * ruido if altura > 5 else 0)
    alto, baixo = np.minimum(um, outro), np.maximum(um, outro) + 1
    falta = slice(100, 104) if ruido else slice(0)  # um buraco nos dados
    alto[falta] = np.nan
    imagem = QImage(500, 300, QImage.Format.Format_RGB32)
    imagem.fill(0)
    p = QPainter(imagem)
    if recorte is not None:
        p.setClipRect(recorte)
    assert colunas.pintar_as_colunas(p, x, alto, baixo, QColor("#7dd3fc"), passo) and usado
    p.end()
    inteiras = [c for c in zip(x, alto, baixo, strict=True) if np.isfinite(c[1])]
    certa = _linha_por_linha(500, 300, [(c[0] - passo / 2 + k, *c[1:]) for c in inteiras for k in range(passo)])
    if recorte is not None:
        assert imagem.copy(recorte) == certa.copy(recorte)
        inteira = QImage(imagem)
        p = QPainter(inteira)
        p.fillRect(recorte, QColor("black"))
        p.end()
        vazia = QImage(500, 300, QImage.Format.Format_RGB32)
        vazia.fill(0)
        assert inteira == vazia  # nada fora do recorte
    else:
        assert imagem == certa


def test_duas_colunas_no_mesmo_pixel_guardam_os_dois_extremos(qapp):
    imagem = QImage(20, 80, QImage.Format.Format_RGB32)
    imagem.fill(0)
    p = QPainter(imagem)
    x, alto, baixo = np.array([10.2, 10.8, 13.5]), np.array([50.0, 20.0, 40.0]), np.array([60.0, 55.0, 60.0])
    colunas.pintar_as_colunas(p, x, alto, baixo, QColor("#7dd3fc"))
    p.end()
    assert imagem == _linha_por_linha(20, 80, [(10, 20, 60), (13, 40, 60)])


def test_num_pdf_as_colunas_continuam_linhas(qapp, tmp_path):
    escritor = QPdfWriter(str(tmp_path / "c.pdf"))
    p = QPainter(escritor)
    x = np.arange(9) + 0.5
    assert not colunas.pintar_as_colunas(p, x, x, x + 5, QColor("#7dd3fc"))
    p.end()


def test_numa_tela_com_escala_o_arrasto_caro_usa_colunas_largas(vista, qtbot, monkeypatch):
    """A 200 %, o quadro que não cabe no orçamento sai com colunas mais largas, com a mesma faixa atrás; parou, volta."""
    item = vista(_rede())
    monkeypatch.setattr(TracoLOD, "_colunas_visiveis", lambda self: setattr(self, "_dpr", 2.0) or 2556)
    item.recalcular()
    faixa, inteiras = item.ciclos[3], len(item.consulta)
    item._custo_ms = 0.0  # o medido aqui dependeria de o computador estar livre
    vista.vista.setXRange(0.0, SEGUNDOS + 0.01, padding=0)
    item._parou.setInterval(60_000)  # a espera para voltar não corre contra o teste
    consultas = item.recalculos
    qtbot.waitUntil(lambda: item.recalculos > consultas, timeout=2_000)
    assert item._andando and item._passo == 1  # cabe no quadro
    item._custo_ms = 99.0
    vista.vista.setXRange(0.0, SEGUNDOS + 0.02, padding=0)
    qtbot.waitUntil(lambda: item._passo == 3, timeout=2_000)
    assert len(item.consulta) == pytest.approx(inteiras / 3, abs=2)
    vista.vista.viewport().repaint()
    assert item.ciclos[3] == pytest.approx(faixa, rel=0.02) and item.custo_ms == 99.0  # o do desenho inteiro
    item._voltou_a_parar()
    assert item._passo == 1 and len(item.consulta) == pytest.approx(inteiras, abs=2)


@pytest.mark.parametrize("da_cor, do_pintor, jeito", [(1, 1, "_linhas"), (0.4, 1, "_mascara"), (1, 0.4, "_mascara")])
def test_as_colunas_largas_translucidas_vao_pela_mascara(qapp, monkeypatch, da_cor, do_pintor, jeito):
    """Com um quinto da área preenchida, os retângulos opacos ganham da máscara, e os translúcidos custam mais que ela."""
    usados: list[str] = []
    for nome in ("_linhas", "_mascara"):
        monkeypatch.setattr(colunas, nome, lambda *_a, n=nome: usados.append(n))
    x, sobe = np.arange(200) * 3.0, np.arange(200) % 2 == 0
    alto, baixo = np.where(sobe, 0.0, 240.0), np.where(sobe, 60.0, 300.0)
    imagem = QImage(600, 300, QImage.Format.Format_RGB32)
    cor = QColor("#7dd3fc")
    cor.setAlphaF(da_cor)
    p = QPainter(imagem)
    p.setOpacity(do_pintor)
    assert colunas.pintar_as_colunas(p, x, alto, baixo, cor, 3)
    p.end()
    assert usados == [jeito]
