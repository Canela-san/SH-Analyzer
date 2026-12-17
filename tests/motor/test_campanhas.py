"""A estatística de uma campanha (CIE-06), contra uma campanha sintética de sete dias com os percentis conhecidos."""

import datetime

import numpy as np
import pytest
from supraharmonicos.bandas_iec import BandasIEC
from supraharmonicos.campanhas import SomadorDaCampanha
from supraharmonicos.erros import ErroSHAN

SEGUNDA = datetime.datetime(2026, 12, 7, tzinfo=datetime.UTC).timestamp()
CENTROS = np.array([2_100.0, 2_300.0, 2_500.0])


def _bandas(niveis, janela=0.2):
    niveis = np.atleast_2d(np.asarray(niveis, dtype=float))
    centros = 2_100.0 + 200.0 * np.arange(niveis.shape[1])
    return BandasIEC(centros, np.arange(len(niveis)) * janela, niveis, 200.0, janela)


def _semana(fora_de_ordem=False):
    """Uma captura de 2 s a cada 10 min, por 7 dias. Banda 0: sobe de 1 a 1008, um por intervalo. Banda 1: 5 das 18 h às 22 h (UTC)
    e 1 no resto. Banda 2: sempre 2."""
    ordem = np.arange(1008)
    if fora_de_ordem:
        np.random.default_rng(1).shuffle(ordem)
    somador = SomadorDaCampanha()
    for k in ordem:
        hora = (k // 6) % 24
        somador.juntar(
            SEGUNDA + 600.0 * k + 120.0, _bandas(np.tile(np.array([k + 1, 5 if 18 <= hora < 22 else 1, 2]), (10, 1)))
        )
    c = somador.campanha()
    assert c is not None
    return c


def test_os_percentis_de_uma_semana():
    c = _semana()
    assert c.niveis.shape == (1008, 3) and c.inicios_s[0] == SEGUNDA and c.inicios_s[-1] == SEGUNDA + 600 * 1007
    np.testing.assert_allclose(c.percentil(95), [1 + 0.95 * 1007, 5, 2])  # 4 h de 24 são 16,7 % do tempo
    np.testing.assert_allclose(c.percentil(80), [1 + 0.80 * 1007, 1, 2])
    np.testing.assert_allclose(c.rms(), [np.sqrt(1009 * 2017 / 6), np.sqrt((4 * 25 + 20) / 24), 2])
    np.testing.assert_allclose(c.maximo(), [1008, 5, 2])
    np.testing.assert_allclose(c.cobertura, 2 / 600)


def test_a_ordem_das_capturas_nao_muda_nada():
    a, b = _semana(), _semana(fora_de_ordem=True)
    np.testing.assert_array_equal(a.inicios_s, b.inicios_s)
    np.testing.assert_array_equal(a.niveis, b.niveis)


def test_a_curva_de_duracao():
    tempo, nivel = _semana().curva_de_duracao(2_300.0)
    assert tempo[-1] == 100.0 and np.all(np.diff(nivel) <= 0)
    assert tempo[nivel >= 5][-1] == pytest.approx(100 * 4 / 24)
    _tempo, total = _semana().curva_de_duracao()
    assert total[0] == pytest.approx(np.sqrt(1008**2 + 1 + 4))


def test_o_mapa_hora_por_banda_no_fuso():
    c = _semana()
    mapa = c.mapa_por_hora(datetime.UTC)
    np.testing.assert_allclose(mapa[:, 1], [5 if 18 <= h < 22 else 1 for h in range(24)])
    brasilia = c.mapa_por_hora(datetime.timezone(datetime.timedelta(hours=-3)))
    np.testing.assert_allclose(brasilia[:, 1], [5 if 15 <= h < 19 else 1 for h in range(24)])


def test_o_intervalo_e_o_do_relogio_e_o_rms_das_janelas():
    """Uma captura que atravessa as 00:10: as janelas de cada lado vão para o intervalo delas, em RMS."""
    somador = SomadorDaCampanha()
    somador.juntar(SEGUNDA + 599.0, _bandas([[3.0]] * 2 + [[4.0]] * 3 + [[7.0]] * 5))
    c = somador.campanha()
    assert c is not None
    np.testing.assert_allclose(c.inicios_s, [SEGUNDA, SEGUNDA + 600])
    np.testing.assert_allclose(c.niveis[:, 0], [np.sqrt((2 * 9 + 3 * 16) / 5), 7])
    assert len(c.com_cobertura(0.5).niveis) == 0


def test_taxas_diferentes_e_trechos_ruins():
    somador = SomadorDaCampanha()
    somador.juntar(SEGUNDA, _bandas([[1.0, 2.0], [np.nan, np.nan]]))
    somador.juntar(SEGUNDA + 600, _bandas([[1.0, 2.0, 3.0]]))
    somador.juntar(SEGUNDA + 1200, _bandas([[np.nan, np.nan]]))
    c = somador.campanha()
    assert c is not None
    np.testing.assert_allclose(c.niveis, [[1, 2, np.nan], [1, 2, 3], [np.nan] * 3])
    np.testing.assert_allclose(c.percentil(95), [1, 2, 3])
    np.testing.assert_allclose(c.cobertura * 600, [0.2, 0.2, 0])
    assert np.isnan(c.serie()[2])


def test_o_que_a_campanha_recusa():
    assert SomadorDaCampanha().campanha() is None
    with pytest.raises(ErroSHAN, match="maior que zero"):
        SomadorDaCampanha(0.0)
    somador = SomadorDaCampanha()
    somador.juntar(0.0, _bandas([[1.0]]))
    with pytest.raises(ErroSHAN, match="mesmas bandas"):
        somador.juntar(0.0, BandasIEC(np.array([9_100.0]), np.zeros(1), np.ones((1, 1)), 200.0, 0.2))
    c = somador.campanha()
    assert c is not None
    with pytest.raises(ErroSHAN, match="nenhuma banda"):
        c.serie(50_000.0)
