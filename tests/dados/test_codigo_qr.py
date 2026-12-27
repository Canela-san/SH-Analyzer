"""O código QR das Figuras (``dados/codigo_qr.py``): as matrizes de referência saíram da libqrencode 4, outra biblioteca."""

import hashlib

import numpy as np
import pytest
from sh_analyzer_gui.dados import codigo_qr as qr


@pytest.mark.parametrize(
    ("texto", "correcao", "mascara", "lado", "resumo"),
    [
        ("https://github.com/Canela-san/SH-Analyzer", "M", 6, 29, "c296db2be3709a79"),
        ("Supraharmônicos: 2 a 150 kHz", "H", 4, 33, "7d606559e9fb4c90"),
        ("a" * 300, "Q", 2, 81, "1e6d1014558ce4f1"),
        ("0123456789" * 180, "L", 2, 141, "b55ec9b010cf011c"),
    ],
)
def test_a_matriz_e_a_de_outra_biblioteca(texto, correcao, mascara, lado, resumo):
    m = qr.matriz(texto, correcao, mascara)
    assert m.shape == (lado, lado)
    assert hashlib.sha256(np.packbits(m).tobytes()).hexdigest()[:16] == resumo


def test_os_contornos_cobrem_so_os_quadrados_escuros():
    from matplotlib.path import Path

    m = qr.matriz("https://doi.org/10.1000/182")
    pontos, codigos = [], []
    for volta in qr.contornos(m):
        pontos += [*volta, volta[0]]
        codigos += [1, *([2] * (len(volta) - 1)), 79]
    meios = np.stack(np.meshgrid(np.arange(len(m)) + 0.5, np.arange(len(m)) + 0.5), axis=-1).reshape(-1, 2)
    voltas = sum(Path(v).contains_points(meios).astype(int) * s for v, s in _com_o_sentido(qr.contornos(m)))
    assert np.array_equal(np.asarray(voltas).reshape(m.shape) > 0, m)


def _com_o_sentido(voltas):
    for v in voltas:
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(v, [*v[1:], v[0]], strict=True))
        yield v, 1 if area > 0 else -1


def test_o_que_nao_cabe_e_dito():
    with pytest.raises(qr.NaoCabeNoCodigo, match="leva 2953"):
        qr.matriz("x" * 3000, "L")
    with pytest.raises(ValueError, match="correção desconhecida"):
        qr.matriz("x", "Z")
