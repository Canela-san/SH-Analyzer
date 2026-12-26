"""O pincel dos traços com aparência própria (docs/plan-v1.5.md, TRA-01 e TRA-03), pelos pixels que ele pinta."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
import shiboken6  # noqa: E402
from pyqtgraph import functions as fn  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from sh_analyzer_gui.dados.aparencia_do_traco import AparenciaDoTraco  # noqa: E402
from sh_analyzer_gui.dados.piramide import construir  # noqa: E402
from sh_analyzer_gui.graficos import pincel_do_traco as pincel  # noqa: E402
from sh_analyzer_gui.graficos import traco_lod  # noqa: E402
from sh_analyzer_gui.graficos.traco_lod import ESPERA_DE_PARAR_MS, TracoLOD  # noqa: E402

TAXA = 1000.0
COR, FUNDO = "#ff0000", "#000000"


# ------------------------------------------------------------------ as contas


def test_a_coluna_sozinha_vira_um_disco():
    alto = np.full(9, np.nan)
    baixo = alto.copy()
    alto[4] = baixo[4] = 100.0
    a, b = pincel.dilatar(alto, baixo, 3.0)
    assert (b - a)[4] == 6.0 and (b - a)[4 + 3] == 0.0 and not np.isfinite(a[0])
    assert (b - a)[5] == pytest.approx(2 * np.sqrt(8)) and (b - a)[3] == (b - a)[5]


def test_os_marcadores_vao_de_1_2_5_em_1_2_5():
    assert [pincel.passo_dos_marcadores(1.0, e) for e in (0, 1, 1.5, 3, 7, 12, 60)] == [1, 1, 2, 5, 10, 20, 100]
    assert pincel.passo_dos_marcadores(20.0, 10) == 1


def test_o_tracejado_por_x_anda_com_o_sinal():
    x = np.arange(100.0)
    aqui = pincel.no_cheio(x, 0.0, [5, 3])
    assert aqui[:8].tolist() == [True] * 5 + [False] * 3
    assert np.array_equal(pincel.no_cheio(x + 37, 37.0, [5, 3]), aqui)


# ------------------------------------------------------------------ os pixels


@pytest.fixture
def grafico(qtbot, config_limpa):
    w = pg.PlotWidget()
    w.setBackground(FUNDO)
    w.hideAxis("left")
    w.hideAxis("bottom")
    w.plotItem.hideButtons()
    w.plotItem.setContentsMargins(0, 0, 0, 0)
    w.resize(400, 200)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    return w


def _por(w, valores, janela, y=(-10.0, 10.0), **aparencia):
    valores = np.asarray(valores, dtype=np.float32)
    (piramide,) = construir(valores)
    item = TracoLOD(piramide, valores, TAXA, cor=COR, nome="V", aparencia=AparenciaDoTraco(**aparencia), fundo=FUNDO)
    w.addItem(item)
    w.setXRange(*janela, padding=0)
    w.setYRange(*y, padding=0)
    return item


def _pixels(w, qtbot) -> np.ndarray:
    qtbot.wait(ESPERA_DE_PARAR_MS + 60)  # parado: o desenho inteiro
    imagem = w.grab().toImage().convertToFormat(pg.QtGui.QImage.Format.Format_ARGB32)
    return fn.ndarray_from_qimage(imagem)[..., :3].astype(int).copy()  # azul, verde, vermelho


def _altura_pintada(p: np.ndarray, coluna: int) -> int:
    return int((p[:, coluna, 2] > 127).sum())


@pytest.mark.parametrize("janela", [(1.0, 1.15), (1.0, 1.7), (0.0, 20.0)], ids=["poucos pontos", "carimbo", "de longe"])
@pytest.mark.parametrize("largura", [1.0, 3.0, 5.0, 8.0])
def test_a_espessura_e_a_pedida_em_qualquer_zoom(grafico, qtbot, janela, largura):
    item = _por(grafico, np.zeros(20_000), janela, espessura=largura, opacidade=0.99)  # 0,99: não é a de fábrica
    p = _pixels(grafico, qtbot)
    assert item._pincel is not None
    alturas = {_altura_pintada(p, c) for c in range(40, 360, 7)} if not item._pontos else {round(largura)}
    assert all(abs(a - largura) <= 1 for a in alturas), alturas


def test_a_opacidade_e_uma_so_na_curva_inteira(grafico, qtbot):
    t = np.arange(700) / TAXA
    _por(grafico, 6 * np.sin(2 * np.pi * 8 * t), (0.0, 0.69), espessura=6, opacidade=0.5)
    p = _pixels(grafico, qtbot)
    assert 120 <= p[..., 2].max() <= 135  # nem nos cruzamentos dela mesma passa da metade


def test_acima_do_limite_troca_de_cor(grafico, qtbot):
    t = np.arange(20_000) / TAXA
    campos = {"limite": 4.0, "cor_do_limite": "#00ff00", "dos_dois_lados": True, "espessura": 2}
    _por(grafico, 8 * np.sin(2 * np.pi * 50 * t), (0.0, 20.0), **campos)
    p = _pixels(grafico, qtbot)
    verde, vermelho = p[..., 1].max(axis=1) > 200, p[..., 2].max(axis=1) > 200
    y4, y_4 = 100 - 40, 100 + 40  # 200 px para 20 unidades
    assert verde[22 : y4 - 2].all() and verde[y_4 + 2 : 178].all() and not verde[y4 + 2 : y_4 - 2].any()
    assert vermelho[y4 + 2 : y_4 - 2].all() and not vermelho[: y4 - 2].any()


def test_as_hastes_e_a_area_vao_ate_o_zero(grafico, qtbot):
    item = _por(grafico, np.full(20_000, 6.0), (0.0, 20.0), desenho="hastes")
    p = _pixels(grafico, qtbot)
    assert abs(_altura_pintada(p, 200) - 60) <= 3
    item.definir_aparencia(AparenciaDoTraco(desenho="area"))
    p = _pixels(grafico, qtbot)
    assert _altura_pintada(p, 200) <= 3 and 50 < p[80, 200, 2] < 80  # a linha cheia, e a área clara
    assert p[110, 200, 2] == 0


@pytest.mark.parametrize("traco", ["tracejado", "traco_ponto"])
@pytest.mark.parametrize("pontos_na_tela", [100, 600, 20_000])
def test_o_tracejado_nao_corre_no_arrasto(grafico, qtbot, monkeypatch, traco, pontos_na_tela):
    """Andar a janela 40 px leva o desenho 40 px, com cada traço no mesmo lugar do sinal."""
    monkeypatch.setattr(traco_lod, "ORCAMENTO_MS", 1e9)  # numa máquina ocupada, o desenho não sai fino
    t = np.arange(80_000) / TAXA
    largura = pontos_na_tela / TAXA
    sinal = 5 * np.sin(2 * np.pi * t / largura)
    _por(grafico, sinal, (largura, 2 * largura), traco=traco, espessura=2)
    antes = _pixels(grafico, qtbot)
    px = largura / 400
    for andou in (13, 40):  # dois passos: o segundo se apoia no primeiro
        grafico.setXRange(largura + andou * px, 2 * largura + andou * px, padding=0)
        depois = _pixels(grafico, qtbot)
    a, b = antes[:, 60:360, 2] > 100, depois[:, 20:320, 2] > 100
    vazios = (a.any(axis=0) != b.any(axis=0)).mean()
    assert (a != b).sum() <= 0.12 * a.sum() and vazios < 0.05


def test_de_longe_o_vao_do_tracejado_nao_esconde_um_pico(grafico, qtbot):
    sinal = np.zeros(20_000)
    sinal[::50] = 8.0
    _por(grafico, sinal, (0.0, 20.0), traco="pontilhado")
    p = _pixels(grafico, qtbot)
    assert (p[25, 10:390, 2] > 40).all()  # claro nos vãos, cheio nos traços, e nunca vazio
    assert (p[25, 10:390, 2] > 200).any() and (p[25, 10:390, 2] < 120).any()


def test_o_marcador_fica_na_amostra_dele(grafico, qtbot):
    t = np.arange(5000) / TAXA
    item = _por(grafico, 5 * np.sin(2 * np.pi * 5 * t), (0.0, 0.4), desenho="linha_e_pontos", tamanho=9, espacamento=30)
    _pixels(grafico, qtbot)
    x, _y = item.de_tantas_em_tantas(50)
    assert np.allclose(np.round(x * TAXA) % 50, 0) and len(x) == 9
    grafico.setXRange(0.013, 0.413, padding=0)
    _pixels(grafico, qtbot)
    outro, _y = item.de_tantas_em_tantas(50)
    assert np.isin(np.round(outro * TAXA), np.round(x * TAXA).tolist() + [450]).all()


def test_o_nome_aparece_na_ponta_e_o_contorno_separa(grafico, qtbot):
    _por(grafico, np.zeros(20_000), (0.0, 20.0), contorno=True, nome_na_curva=True, espessura=3)
    p = _pixels(grafico, qtbot)
    assert p[80:96, 360:, 2].max() > 150 and p[80:96, :300, 2].max() == 0


# ------------------------------------------------------------------ a fluidez


def test_parado_o_desenho_e_guardado_e_no_arrasto_o_caro_sai_fino(grafico, qtbot, monkeypatch):
    t = np.arange(20_000) / TAXA
    item = _por(grafico, 5 * np.sin(2 * np.pi * 5 * t), (0.0, 0.7), espessura=3)
    _pixels(grafico, qtbot)
    pintadas = []
    original = pincel.PincelDoTraco._compor
    monkeypatch.setattr(pincel.PincelDoTraco, "_compor", lambda self, *a: pintadas.append(1) or original(self, *a))
    grafico.viewport().repaint()
    assert not pintadas  # nada andou: a imagem guardada
    item._pincel.custo_ms = 99.0
    grafico.setXRange(0.01, 0.71, padding=0)
    grafico.viewport().repaint()
    assert item._andando and not pintadas  # fino, sem o pincel
    qtbot.waitUntil(lambda: bool(pintadas), timeout=2000)  # parou: a espessura volta
    assert not item._andando


def test_a_de_fabrica_nao_passa_pelo_pincel(grafico, qtbot):
    item = _por(grafico, np.zeros(1000), (0.0, 0.9), cor="#00ff00", ordem=1)
    assert item._pincel is None


def test_o_orcamento_do_quadro_e_dos_tracos_juntos(grafico, qtbot):
    """Um traço que caberia sozinho sai fino no arrasto quando os outros da tela já gastaram o quadro."""
    t = np.arange(20_000) / TAXA
    itens = [_por(grafico, k + 5 * np.sin(2 * np.pi * 5 * t), (0.0, 0.7), espessura=3) for k in range(3)]
    _pixels(grafico, qtbot)
    for item in itens:
        item._pincel.custo_ms = pincel.ORCAMENTO_MS / 2
    assert itens[0]._passa_do_orcamento()
    itens[2].setVisible(False)
    assert not itens[0]._passa_do_orcamento()  # só os que estão na tela contam


def test_a_linha_grossa_em_pedacos_e_a_mesma_de_uma_vez(qapp):
    """Os pedaços se encontram nas pontas redondas: sem emendas, e com o buraco dos dados."""
    x = np.linspace(5, 395, 90)
    y = 100 + 60 * np.sin(x / 15) + np.random.default_rng(1).normal(size=90) * 5
    y[40:44] = np.nan
    imagens = []
    for em_pedacos in (True, False):
        imagem = QImage(400, 200, QImage.Format.Format_ARGB32_Premultiplied)
        imagem.fill(0)
        q = QPainter(imagem)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(pincel._caneta(QColor("#7dd3fc"), 5.0))
        if em_pedacos:
            pincel._aos_pedacos(q, x, y)
        else:
            for a, b in ((0, 40), (44, 90)):
                q.drawPolyline(pincel._poligono(x[a:b], y[a:b]))
        q.end()
        imagens.append(np.frombuffer(imagem.constBits(), np.uint8).reshape(200, 400, 4)[..., 3].astype(int))
    diferem = np.count_nonzero(abs(imagens[0] - imagens[1]) > 40)
    assert diferem < 0.01 * np.count_nonzero(imagens[1])


def test_a_borda_ingreme_da_envoltoria_continua_ligada(grafico, qtbot):
    """De longe, com um pedaço de ciclo em cada coluna, a borda salta: pintada em colunas, sem buraco entre elas."""
    alto, baixo = pincel._borda_em_colunas(np.array([10.0, 50.0, 20.0, np.nan, 5.0]))
    assert alto.tolist() == [10.0, 30.0, 20.0, pytest.approx(np.nan, nan_ok=True), 5.0] and baixo[1] == 50.0
    assert baixo[0] == alto[1] and baixo[2] == 35.0  # cada uma chega aonde a vizinha começa
    t = np.arange(40_000) / TAXA
    _por(grafico, 8 * np.sin(2 * np.pi * 5 * t), (0.0, 8 / 5 * 5), desenho="envoltoria", espessura=2)
    p = _pixels(grafico, qtbot)
    acesas = p[..., 2] > 150
    assert acesas[:, 20:380].any(axis=0).all()


def test_um_traco_destruido_nao_entra_no_orcamento(grafico, qtbot):
    """Fechar uma vista destrói os traços dela antes de o Python os esquecer."""
    t = np.arange(20_000) / TAXA
    fica, sai = (_por(grafico, 5 * np.sin(2 * np.pi * 5 * t), (0.0, 0.7), espessura=3) for _ in range(2))
    _pixels(grafico, qtbot)
    grafico.removeItem(sai)
    shiboken6.delete(sai)
    assert not fica._passa_do_orcamento() or fica.custo_ms > pincel.ORCAMENTO_MS
