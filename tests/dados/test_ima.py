"""O motor do ímã (``graficos/ima.py``) e os pontos dos desenhos (``graficos/pontos_do_desenho.py``), sem Qt."""

import math

import numpy as np
import pytest
from sh_analyzer_gui.graficos import pontos_do_desenho as pd
from sh_analyzer_gui.graficos.ima import FOLGA_PX, TIPOS, Ima, Pontos


def pontos(tipo, *xy, rotulos=("",)):
    x, y = np.array([p[0] for p in xy], float), np.array([p[1] for p in xy], float)
    return Pontos(tipo, x, y, x / 100, y / 100, rotulos)


def test_pega_o_mais_perto_dentro_do_raio():
    ima, grupo = Ima(), pontos("ponta", (0, 0), (30, 0), (100, 0), rotulos=("a", "b", "c"))
    pego = ima.escolher([grupo], 27, 1, raio=10)
    assert (pego.rotulo, pego.x, pego.x_px) == ("b", 0.3, 30.0)
    assert ima.escolher([grupo], 60, 0, raio=10) is None and ima.pego is None
    assert ima.escolher([], 0, 0) is None


def test_um_ponto_forte_ganha_de_uma_amostra_um_pouco_mais_perto():
    grupos = [pontos("amostra", (10, 0)), pontos("zero_sobe", (13, 0))]
    assert Ima().escolher(grupos, 10, 0).tipo == "zero_sobe"  # a 3 px, contra a amostra em cima do mouse
    assert Ima().escolher(grupos, 8, 0, raio=4).tipo == "amostra"  # o zero está fora do raio


def test_o_ja_pego_nao_troca_por_um_tremor():
    ima, grupo = Ima(), pontos("pico", (0, 0), (10, 0))
    assert ima.escolher([grupo], 4, 0).x_px == 0
    assert ima.escolher([grupo], 5 + FOLGA_PX / 2 - 0.1, 0).x_px == 0  # o outro já é o mais perto, por pouco
    assert ima.escolher([grupo], 5 + FOLGA_PX / 2 + 0.1, 0).x_px == 10
    ima.soltar()
    assert ima.escolher([grupo], 5.5, 0).x_px == 10  # num gesto novo, o mais perto


def test_num_cursor_so_conta_o_x():
    zero = Pontos("zero_sobe", np.array([50.0]), np.array([math.nan]), np.array([0.5]), np.array([math.nan]))
    assert Ima().escolher([zero], 55, 400, so_x=True).x == 0.5
    assert Ima().escolher([zero], 55, 400) is None


def test_o_tab_passa_ao_proximo_e_vale_ate_o_mouse_sair():
    ima, grupo = Ima(), pontos("ponta", (0, 0), (6, 0), (0, 8))
    assert ima.escolher([grupo], 1, 0).x_px == 0 and ima.quantos == 3
    segundo = ima.proximo(1, 0)
    assert segundo.x_px == 6
    assert ima.escolher([grupo], 2, 1).o_mesmo_que(segundo)  # tremeu: continua o do Tab
    assert ima.proximo(2, 1).y_px == 8 and ima.proximo(2, 1).x_px == 0  # dá a volta
    ima.proximo(1, 0)
    assert ima.escolher([grupo], -8, 0).x_px == 0  # saiu de perto: volta o mais perto
    assert Ima().proximo(0, 0) is None


def test_dois_pontos_no_mesmo_lugar_sao_um_candidato_so():
    ima = Ima()
    ima.escolher([pontos("centro", (5, 5)), pontos("intersecao", (5, 5.4))], 5, 5)
    assert ima.quantos == 1


def test_todo_tipo_dos_desenhos_tem_marca():
    assert {t for tipos in pd.GRUPOS.values() for t in tipos} <= set(TIPOS)


# ---------------------------------------------------------------------- os pontos dos desenhos


def test_os_pontos_de_uma_linha_e_de_um_retangulo():
    linha = pd.de_linha([0, 100], [0, 50])
    assert linha.pontos["ponta"].tolist() == [[0, 0], [100, 50]] and linha.pontos["meio"].tolist() == [[50, 25]]
    r = pd.de_retangulo([0, 40, 40, 0], [0, 0, 20, 20])
    assert len(r.pontos["canto"]) == 4 and r.pontos["centro"].tolist() == [[20, 10]]
    assert sorted(map(tuple, r.pontos["meio"].tolist())) == [(0, 10), (20, 0), (20, 20), (40, 10)]


def test_os_quadrantes_da_elipse_seguem_o_giro():
    e = pd.de_elipse(pd.Elipse(100, 100, 50, 20))
    assert np.allclose(e.pontos["quadrante"], [[150, 100], [100, 80], [50, 100], [100, 120]])
    girada = pd.de_elipse(pd.Elipse(100, 100, 50, 20, giro=90))
    assert np.allclose(girada.pontos["quadrante"][0], [100, 50])  # o 0° dela aponta para cima


def test_as_intersecoes_entre_dois_desenhos():
    a, b = pd.de_linha([0, 100], [0, 100]), pd.de_linha([0, 100], [100, 0])
    achados = pd.pontos_perto([a, b], 52, 51, 10, ("intersecoes",))
    assert np.allclose(achados["intersecao"], [[50, 50]]) and set(achados) == {"intersecao"}
    assert pd.pontos_perto([a, b], 10, 90, 10, ("intersecoes",)) == {}  # longe do cruzamento
    assert not len(pd.intersecoes(a.segmentos, a.segmentos + [0, 5, 0, 5]))  # paralelas


def test_a_perpendicular_e_a_tangente_precisam_de_onde_a_linha_sai():
    linha = pd.de_linha([0, 100], [0, 0])
    assert "perpendicular" not in pd.pontos_perto([linha], 40, 2, 10, ("perpendicular",))
    achados = pd.pontos_perto([linha], 40, 2, 10, ("perpendicular",), de=(38, 60))
    assert np.allclose(achados["perpendicular"], [[38, 0]])
    circulo = pd.de_elipse(pd.Elipse(0, 0, 30, 30))
    tx, ty = circulo.elipse.tangentes(50, 0)
    # A distância do centro à reta que toca o círculo é o raio: o raio e a reta fazem 90°.
    for x, y in zip(tx, ty):
        assert math.hypot(x, y) == pytest.approx(30) and x * (50 - x) + y * (0 - y) == pytest.approx(0, abs=1e-9)
    assert not len(circulo.elipse.tangentes(5, 5)[0])  # de dentro, não há
    normais = pd.pontos_perto([circulo], 30, 0, 10, ("perpendicular",), de=(50, 0))
    assert np.allclose(normais["perpendicular"], [[30, 0]], atol=0.1)


def test_o_ponto_mais_perto_do_desenho_e_so_o_que_esta_ligado():
    linha = pd.de_linha([0, 100], [0, 0])
    assert np.allclose(pd.pontos_perto([linha], 33, 6, 10, ("proximo",))["proximo"], [[33, 0]])
    assert set(pd.pontos_perto([linha], 0, 0, 10, ("centros",))) == set()
    assert set(pd.pontos_perto([linha], 0, 0, 10, ("pontas", "proximo"))) == {"ponta", "proximo"}
