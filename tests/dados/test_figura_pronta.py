"""O que uma figura nova mostra (``dados/figura_pronta.py``; docs/plan-v1.5.md, FIG-07): três ciclos da rede e o espectro,
no lugar deles em cada página."""

import numpy as np
import pytest
from sh_analyzer_gui.dados import figura as fig
from sh_analyzer_gui.dados import figura_pronta as fp
from sh_analyzer_gui.dados.figura import Painel


def _sinal(*tons, taxa=400e3, dura=0.25, **ruido):
    t = np.arange(round(taxa * dura)) / taxa
    x = sum(a * np.sin(2 * np.pi * f * t + 0.3) for f, a in tons)
    return x + ruido.get("dc", 0.0) + ruido.get("sigma", 0.0) * np.random.default_rng(1).normal(size=len(t)), taxa


@pytest.mark.parametrize(
    "sinal,rede",
    [
        (_sinal((60, 1.0), (180, 0.6), (40e3, 0.2), dc=2.0), 60.0),
        (_sinal((50.05, 1.0), (150, 0.8), sigma=0.2), 50.0),
        (_sinal((59.9, 1.0), taxa=2e6), 60.0),
        (_sinal((130e3, 1.0)), None),  # um tom de teste, sem a rede
        (_sinal((180, 1.0), (60, 0.3)), None),  # a rede não é a mais forte
        (_sinal((60, 1.0), dura=0.1), None),  # curto demais para dizer
        ((np.zeros(100_000), 400e3), None),
    ],
)
def test_a_rede_do_trecho(sinal, rede):
    assert fp.rede_do_trecho(*sinal) == rede


def test_os_tres_ciclos():
    assert fp.tres_ciclos((0.0, 10.0), 60.0) == pytest.approx((0.0, 0.05))
    assert fp.tres_ciclos((2.0, 10.0), 50.0) == pytest.approx((2.0, 2.06))
    assert fp.tres_ciclos((0.0, 0.02), 60.0) is None  # o trecho já é curto: fica o da vista
    assert fp.tres_ciclos((0.0, 10.0), None) is None


@pytest.mark.parametrize("modelo", [m.id for m in fig.MODELOS])
def test_os_dois_paineis_cabem_em_toda_pagina(modelo):
    paineis = fp.com_os_titulos([(Painel("a", vista="t"), "tempo"), (Painel("b", vista="e"), "welch")])
    f = fp.montar("f", "F", modelo, paineis)
    assert [p.titulo for p in f.paineis] == ["Forma de onda", "Espectro (Welch)"] and f.modelo == modelo
    caixas = [fig.caixa_do_painel(f, p) for p in f.paineis]
    for x, y, largura, altura in caixas:
        assert 0 <= x and x + largura <= 1 and 0 <= y and y + altura <= 1
    (xa, ya, la, aa), (xb, yb, _lb, _ab) = caixas
    assert xa + la <= xb or ya + aa <= yb  # um ao lado ou embaixo do outro, sem se cobrir
    assert f.livre == f.pagina.livre
