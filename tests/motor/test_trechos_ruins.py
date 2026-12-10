"""Os trechos marcados como ruins (DAD-02; trechos_ruins.py): a conta de intervalos, e o Welch, o espectrograma e as
bandas IEC que pulam as janelas que tocam num deles, contra a média direta das janelas boas no NumPy."""

import numpy as np
import pytest
from supraharmonicos import api
from supraharmonicos import trechos_ruins as tr
from supraharmonicos.erros import ErroSHAN

FS = 100_000
N = 3 * FS


@pytest.fixture(scope="module")
def sinal():
    t = np.arange(N) / FS
    ruido = np.random.default_rng(1).normal(0, 0.01, N)
    return 100 * np.sin(2 * np.pi * 60 * t) + np.sin(2 * np.pi * 20_000 * t) + ruido


RUINS = ((50_000, 70_123), (200_000, 200_001))


@pytest.fixture(scope="module")
def estragado(sinal):
    x = sinal.copy()
    for a, b in RUINS:
        x[a:b] = 1e6
    return x


def test_os_intervalos():
    assert tr.juntar([(5, 8), (1, 3), (3, 4), (9, 9), (7, 10)]) == ((1, 4), (5, 10))
    assert tr.dentro([(1, 4), (6, 9)], 3, 7) == ((3, 4), (6, 7))
    assert tr.fora([(1, 4), (6, 9)], 0, 7) == ((0, 1), (4, 6)) and tr.fora([], 2, 5) == ((2, 5),)
    assert tr.fora([(0, 9)], 2, 5) == ()
    assert tr.sem([(1.0, 4.0), (6.0, 9.0)], 2.0, 7.0) == ((1.0, 2.0), (7.0, 9.0))


def test_quais_janelas_tocam_como_na_conta_uma_a_uma():
    sorteio = np.random.default_rng(3)
    inicios = np.sort(sorteio.integers(0, 1000, 200))
    fins = inicios + sorteio.integers(1, 30, 200)
    trechos = [(a, a + d) for a, d in zip(sorteio.integers(0, 1000, 12), sorteio.integers(1, 40, 12), strict=True)]
    esperado = [any(a < f and b > i for a, b in trechos) for i, f in zip(inicios, fins, strict=True)]
    np.testing.assert_array_equal(tr.tocam(inicios, fins, trechos), esperado)
    assert not tr.tocam(inicios, fins, []).any()


def test_o_welch_e_a_media_dos_segmentos_bons(estragado):
    p = api.ParametrosEspectro("welch", "hann", modo="ruido", resolucao_hz=200.0)
    resultado = api.espectro(estragado, FS, p, ignorar=RUINS)
    tamanho = round(FS / 200)
    passo = round(tamanho * (1 - p.sobreposicao))
    janela = api.obter_janela("hann", tamanho, 0.0)
    soma, quantos = 0.0, 0
    for i in range(0, N - tamanho + 1, passo):
        if any(a < i + tamanho and b > i for a, b in RUINS):
            continue
        x = estragado[i : i + tamanho]
        x = (x - np.sum(x * janela) / np.sum(janela)) * janela
        soma, quantos = soma + np.abs(np.fft.rfft(x)) ** 2, quantos + 1
    psd = 2 * soma / quantos / (FS * np.sum(janela**2))
    assert resultado.n_segmentos == quantos
    np.testing.assert_allclose(resultado.db[1:-1], 10 * np.log10(psd[1:-1]), atol=1e-6)


def test_o_resto_do_espectro_nao_sente_o_defeito(sinal, estragado):
    p = api.ParametrosEspectro("welch", "hann", modo="tom", resolucao_hz=200.0)
    limpo, pulado = api.espectro(sinal, FS, p), api.espectro(estragado, FS, p, ignorar=RUINS)
    tom = np.argmin(np.abs(limpo.freqs_hz - 20_000))
    assert pulado.db[tom] == pytest.approx(limpo.db[tom], abs=0.01)
    assert api.espectro(estragado, FS, p).db[tom] > limpo.db[tom] + 20  # sem pular, o defeito domina


def test_o_espectrograma_deixa_um_vazio(sinal, estragado):
    p = api.ParametrosEspectrograma(resolucao_hz=200.0, max_colunas=60)
    limpo, pulado = api.espectrograma(sinal, FS, p), api.espectrograma(estragado, FS, p, ignorar=RUINS)
    vazias = np.isnan(pulado.db).all(axis=1)
    np.testing.assert_array_equal(vazias, np.isnan(pulado.db).any(axis=1))  # uma coluna é boa inteira ou vazia
    meio = limpo.tempos_s * FS
    assert vazias[(meio > 53_000) & (meio < 67_000)].all() and not vazias[(meio < 45_000) | (meio > 75_000)].any()
    tom = np.argmin(np.abs(limpo.freqs_hz - 20_000))
    np.testing.assert_allclose(pulado.db[~vazias, tom], limpo.db[~vazias, tom], atol=0.1)


@pytest.mark.parametrize("sincronizar", (False, True))
def test_as_bandas_pulam_as_janelas_ruins(sinal, sincronizar):
    # O defeito é pequeno aqui: ele não pode mudar os cruzamentos que sincronizam as janelas das duas contas.
    com = sinal.copy()
    com[RUINS[0][0] : RUINS[0][1]] += np.sin(2 * np.pi * 10_000 * np.arange(RUINS[0][1] - RUINS[0][0]) / FS)
    p = api.ParametrosBandasIEC(sincronizar=sincronizar)
    limpas = api.bandas_iec(com, FS, p).bandas
    puladas = api.bandas_iec(com, FS, p, ignorar=RUINS[:1]).bandas
    ruins = np.isnan(puladas.niveis[:, 0])
    assert 1 <= np.count_nonzero(ruins) <= 3 and np.isnan(puladas.niveis[ruins]).all()
    np.testing.assert_array_equal(puladas.niveis[~ruins], limpas.niveis[~ruins])
    est = puladas.estatisticas()
    np.testing.assert_allclose(est["maximo"], limpas.niveis[~ruins].max(axis=0))
    np.testing.assert_allclose(est["p95"], np.percentile(limpas.niveis[~ruins], 95, axis=0))


def test_sem_nada_bom_diz_o_porque(sinal):
    tudo = ((0, N),)
    for conta in (
        lambda: api.espectro(sinal, FS, api.ParametrosEspectro("welch"), ignorar=tudo),
        lambda: api.espectrograma(sinal, FS, ignorar=tudo),
        lambda: api.bandas_iec(sinal, FS, ignorar=tudo),
    ):
        with pytest.raises(ErroSHAN, match="ruins"):
            conta()
    with pytest.raises(ErroSHAN, match="um segmento só"):
        api.espectro(sinal, FS, api.ParametrosEspectro("fft"), ignorar=RUINS)
