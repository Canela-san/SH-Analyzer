"""Os passos de ângulo (``graficos/angulo.py``), sem Qt."""

import math

import numpy as np
import pytest
from sh_analyzer_gui.graficos.angulo import angulo_de, girar, normalizar, prender, prender_o_giro


def test_o_angulo_e_o_da_tela_no_sentido_anti_horario():
    assert angulo_de((0, 0), (10, 0)) == 0 and angulo_de((0, 0), (0, -10)) == 90  # o y da tela cresce para baixo
    assert angulo_de((0, 0), (-10, 0)) == 180 and angulo_de((0, 0), (10, 10)) == -45
    assert normalizar(-180) == 180 and normalizar(725) == 5


def test_perto_de_um_raio_a_direcao_prende_e_o_comprimento_fica():
    longe = 200.0
    quase_30 = (longe * math.cos(math.radians(31)), -longe * math.sin(math.radians(31)))
    d = prender((0, 0), quase_30, passo=15, raio=12)
    assert d.presa and d.angulo == 30
    assert angulo_de((0, 0), (d.x, d.y)) == pytest.approx(30)
    assert math.hypot(d.x, d.y) == pytest.approx(longe * math.cos(math.radians(1)))


def test_entre_dois_raios_a_linha_segue_o_mouse():
    mouse = (200 * math.cos(math.radians(37)), -200 * math.sin(math.radians(37)))
    d = prender((0, 0), mouse, passo=15, raio=12)
    assert not d.presa and (d.x, d.y) == mouse and d.angulo == pytest.approx(37)
    assert not prender((0, 0), (1, 1), passo=15, raio=12).presa  # curta demais para ter uma direção


def test_os_passos_contam_da_base():
    mouse = (200 * math.cos(math.radians(52)), -200 * math.sin(math.radians(52)))
    assert prender((0, 0), mouse, passo=45, raio=12, base=7).angulo == 52


def test_o_giro_prende_perto_do_passo():
    assert prender_o_giro(47, 15) == (45, True) and prender_o_giro(52, 15) == (52, False)
    assert prender_o_giro(47, 0) == (47, False) and prender_o_giro(359, 15) == (0, True)


def test_girar_um_quarto_de_volta():
    x, y = girar(np.array([10.0]), np.array([0.0]), 0.0, 0.0, 90.0)
    assert (float(x[0]), float(y[0])) == pytest.approx((0, -10))  # da direita para cima
