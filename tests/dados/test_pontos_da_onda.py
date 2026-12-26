"""Os pontos da onda (``dados/pontos_da_onda.py``) contra sinais de resposta conhecida."""

import math

import numpy as np
import pytest
from sh_analyzer_gui.dados.pontos_da_onda import Referencia, SemPontos, achar

FS, F, FASE = 200_000.0, 60.0055, -1.1


def sinal(duracao=0.3, dc=0.0, ruido=0.0, f=F):
    """Uma corrente de carga eletrônica: a fundamental, o 3º, o 5º e o 7º, e uma emissão a 38 kHz."""
    t = np.arange(round(duracao * FS)) / FS
    w = 2 * np.pi * f * t
    x = dc + 3 * np.sin(w + FASE) + np.sin(3 * w + 0.4) + 0.6 * np.sin(5 * w - 2) + 0.3 * np.sin(7 * w)
    x += 0.15 * np.sin(2 * np.pi * 38_000 * t)
    return x + ruido * np.random.default_rng(2).normal(size=len(t))


def verdade(fracao, duracao=0.3, ordem=1, fase=FASE):
    """Os instantes em que ``sen(ordem·w·t + fase)`` está na ``fracao`` do ciclo."""
    k = np.arange(-3, 2000)
    t = (k + fracao - fase / (2 * np.pi)) / (ordem * F)
    return t[(t >= 0) & (t <= duracao - 1 / FS)]


def test_os_zeros_e_os_picos_sao_os_da_fundamental():
    """O sinal cruza o zero muitas vezes por ciclo; a fundamental, uma subindo e uma descendo."""
    p = achar(sinal(dc=5.0), FS)
    for achados, fracao in ((p.subindo, 0.0), (p.picos, 0.25), (p.descendo, 0.5), (p.vales, 0.75)):
        certos = verdade(fracao)
        assert len(achados) == len(certos) and np.abs(achados - certos).max() < 0.3e-6
    assert p.f1_hz == pytest.approx(F, abs=1e-4)
    assert p.y_em(p.subindo) == pytest.approx(np.full(len(p.subindo), 5.0), abs=5e-3)
    assert p.y_em(p.picos) == pytest.approx(np.full(len(p.picos), 8.0), abs=1e-2)


def test_um_ciclo_entre_dois_zeros_da_a_frequencia():
    """O critério da onda 2: um ciclo só, com o ímã, erra menos de 1 mHz (com o ruído do conversor)."""
    p = achar(sinal(ruido=0.002), FS)
    assert np.abs(1 / np.diff(p.subindo) - F).max() < 1e-3


def test_a_incerteza_do_zero_cobre_o_erro_dele():
    p = achar(sinal(duracao=2.0, ruido=0.05), FS)
    erros = p.subindo[2:-2] - verdade(0.0, 2.0)[2:-2]
    assert p.u_do_zero_s is not None
    assert 0.5 * p.u_do_zero_s < np.std(erros) < 2 * p.u_do_zero_s
    assert achar(sinal(duracao=0.08), FS).u_do_zero_s is None  # poucos ciclos para dizer


def test_os_angulos_e_a_fase():
    p = achar(sinal(), FS, t0=10.0)
    t, graus = p.angulos(30.0)
    assert set(graus.tolist()) == {30.0 * k for k in range(12)}
    assert np.allclose(t[graus == 90.0], p.picos) and np.allclose(t[graus == 0.0], p.subindo)
    assert p.fase_em(float(p.picos[3])) == pytest.approx(90.0, abs=1e-6) and p.fase_em(0.0) is None
    assert len(p.angulos(0.0)[0]) == 0


def test_os_zeros_de_um_harmonico():
    p = achar(sinal(), FS, Referencia("harmonico", ordem=3))
    certos = verdade(0.0, ordem=3, fase=0.4)
    assert len(p.subindo) == len(certos) and np.abs(p.subindo - certos).max() < 1e-6
    assert p.f1_hz == pytest.approx(3 * F, abs=1e-3)


def test_os_do_sinal_filtrado_e_os_do_sinal_como_esta():
    x = 2 * np.sin(2 * np.pi * 1000 * np.arange(4000) / FS + 0.3) + 0.5 * np.sin(
        2 * np.pi * 45_000 * np.arange(4000) / FS
    )
    filtrado = achar(x, FS, Referencia("filtrado", corte_hz=5000))
    assert np.allclose(np.diff(filtrado.subindo)[2:-2], 1e-3, atol=2e-6)
    assert np.allclose(filtrado.y_em(filtrado.picos)[2:-2], 2.0, atol=0.02)
    assert len(achar(x, FS, Referencia("sinal")).subindo) > len(filtrado.subindo)


@pytest.mark.parametrize(
    ("x", "referencia", "motivo"),
    [
        (np.sin(2 * np.pi * 9000 * np.arange(40_000) / FS), Referencia(), "não tem uma fundamental"),
        (sinal(0.03), Referencia(), "menos de 3 ciclos"),
        (np.zeros(40_000), Referencia(), "não tem uma fundamental"),
        (np.full(40_000, math.nan), Referencia(), "sem valor"),
        (np.zeros(4), Referencia("sinal"), "poucas amostras"),
        (sinal(), Referencia("filtrado", corte_hz=1e6), "metade da taxa"),
    ],
)
def test_sem_a_onda_o_motivo(x, referencia, motivo):
    with pytest.raises(SemPontos, match=motivo):
        achar(x, FS, referencia)


@pytest.mark.parametrize("campos", [{"tipo": "outra"}, {"ordem": 1}, {"ordem": 2.5}, {"corte_hz": 0}])
def test_uma_referencia_invalida_nao_entra(campos):
    with pytest.raises(ValueError):
        Referencia(**campos)
