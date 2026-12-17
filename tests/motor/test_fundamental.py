"""As contas da fundamental nos limites delas (QLD-05): cada teste daqui nasceu de uma troca no código que nenhum outro
acusava (um ``<`` por ``<=``, a média somada em vez de tirada, a busca com a frequência invertida)."""

import logging
import math

import numpy as np
import pytest
from supraharmonicos import fundamental
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.fundamental import (
    cruzamentos_da_fundamental,
    detectar_cruzamentos_por_zero,
    estimar_amostras_para_n_ciclos,
    estimar_frequencia_fundamental,
    recortar_ciclos_inteiros,
    refinar_periodo_fundamental,
    refinar_pico_parabolico,
)
from supraharmonicos.sinal_em_blocos import SinalEmBlocos

FS = 20_000.0


def rede(n: int, f: float = 60.0, amplitude: float = 1.0, fs: float = FS) -> np.ndarray:
    return amplitude * np.sin(2 * np.pi * f * np.arange(n) / fs + 0.3)


def em_blocos(x: np.ndarray) -> SinalEmBlocos:
    return SinalEmBlocos(lambda a, b: x[a:b], len(x))


# ---------------------------------------------------------------------------
# O vértice da parábola
# ---------------------------------------------------------------------------


def test_o_vertice_da_parabola_e_exato():
    # y = -(x - 2,2)² + 7: o máximo entre as amostras, em 2,2 com 7.
    y = 7.0 - (np.arange(5) - 2.2) ** 2
    delta, altura = refinar_pico_parabolico(y, 2)
    assert (delta, altura) == pytest.approx((0.2, 7.0))


@pytest.mark.parametrize("indice", [0, 4])
def test_na_ponta_do_espectro_nao_ha_vizinho_e_o_pico_fica_onde_esta(indice):
    y = np.array([9.0, 1.0, 2.0, 1.0, 8.0])
    assert refinar_pico_parabolico(y, indice) == (0.0, y[indice])


def test_um_patamar_nao_tem_vertice():
    assert refinar_pico_parabolico(np.array([3.0, 3.0, 3.0]), 1) == (0.0, 3.0)


@pytest.mark.parametrize(("y", "esperado"), [([1.0, 2.0, 2.9], 0.5), ([2.9, 2.0, 1.0], -0.5)])
def test_fora_de_um_pico_o_refino_nao_passa_de_meio_bin(y, esperado):
    assert refinar_pico_parabolico(np.array(y), 1)[0] == esperado


# ---------------------------------------------------------------------------
# A estimativa grosseira
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("nivel_dc", "amplitude"), [(0.0, 1.0), (1e5, 1.0), (0.0, 1e-9)])
def test_a_estimativa_nao_depende_do_nivel_dc_nem_da_amplitude(nivel_dc, amplitude):
    # Com 1 s, o bin é de 1 Hz. O DC, sem ser tirado, vazaria para a busca; e um piso alto demais no dB apagaria o sinal.
    x = rede(int(FS), 60.3, amplitude) + nivel_dc
    assert estimar_frequencia_fundamental(x, FS, 45, 65) == pytest.approx(60.3, abs=0.05)


def test_a_busca_inclui_os_dois_limites():
    x = rede(int(FS), 50.0)
    assert estimar_frequencia_fundamental(x, FS, 50, 65) == pytest.approx(50.0, abs=0.01)
    assert estimar_frequencia_fundamental(x, FS, 45, 50) == pytest.approx(50.0, abs=0.01)


def test_a_estimativa_aceita_16_amostras_e_recusa_15():
    x = rede(16, 2_000.0)
    # Com 1,6 ciclo a estimativa é grosseira (~1,7 kHz), mas sai, e dentro da busca.
    assert 1_000 <= estimar_frequencia_fundamental(x, FS, 1_000, 3_000) <= 3_000
    with pytest.raises(ErroSHAN, match="poucos dados"):
        estimar_frequencia_fundamental(x[:15], FS, 1_000, 3_000)


def test_sem_um_bin_na_busca_o_erro_diz_qual_busca():
    with pytest.raises(ErroSHAN, match="entre 60.1 Hz e 60.2 Hz"):
        estimar_frequencia_fundamental(rede(int(FS)), FS, 60.1, 60.2)


def test_a_estimativa_de_um_sinal_longo_e_a_mediana_de_pedacos_espalhados(monkeypatch):
    monkeypatch.setattr(fundamental, "AMOSTRAS_DA_ESTIMATIVA", 20_000)
    lidos = []
    x = rede(200_000)
    x[:60_000] = rede(60_000, 47.0)  # o começo noutra frequência: só 2 dos 8 pedaços caem nele

    def ler(a, b):
        lidos.append((a, b))
        return x[a:b]

    f = fundamental._estimar_em_blocos(SinalEmBlocos(ler, len(x)), FS, 45, 65)
    assert f == pytest.approx(60.0, abs=0.05)
    assert len(lidos) == fundamental.PEDACOS_DA_ESTIMATIVA
    assert lidos[0] == (0, 20_000) and lidos[-1] == (180_000, 200_000)
    # Um sinal que cabe num pedaço só é estimado uma vez.
    lidos.clear()
    fundamental._estimar_em_blocos(SinalEmBlocos(lambda a, b: lidos.append((a, b)) or x[a:b], 15_000), FS, 45, 65)
    assert lidos == [(0, 15_000)]


# ---------------------------------------------------------------------------
# Os cruzamentos e o período
# ---------------------------------------------------------------------------


def test_uma_amostra_em_zero_e_um_cruzamento_so():
    np.testing.assert_array_equal(detectar_cruzamentos_por_zero(np.array([-1.0, 0.0, 1.0, -1.0, 3.0])), [1.0, 3.25])
    assert len(detectar_cruzamentos_por_zero(np.array([0.0, 1.0, -1.0]))) == 0


def test_o_periodo_precisa_de_um_ciclo():
    assert refinar_periodo_fundamental(np.array([10.0, 30.0]), 100.0) == (0.2, 1)
    assert refinar_periodo_fundamental(np.array([10.0, 30.0, 70.0]), 100.0) == (0.3, 2)
    with pytest.raises(ErroSHAN, match="cruzamentos por zero insuficientes"):
        refinar_periodo_fundamental(np.array([10.0]), 100.0)


def test_as_amostras_de_n_ciclos_sao_as_do_periodo_mais_longo_com_a_folga():
    assert estimar_amostras_para_n_ciclos(10, 1_000.0, 50.0) == (10 + 5) * 20
    assert estimar_amostras_para_n_ciclos(1, 1_000.0, 45.0, margem_ciclos=0) == math.ceil(1_000 / 45)


def test_as_duas_passadas_em_blocos_dao_os_cruzamentos_e_os_rms_do_sinal_inteiro(monkeypatch):
    from scipy.signal import butter

    monkeypatch.setattr(fundamental, "BLOCO", 7_000)
    # Um tom forte longe da rede: o RMS do sinal e o da fundamental são diferentes, e a borda não é igual ao miolo.
    x = rede(50_000, amplitude=2.0) + 5 * np.sin(2 * np.pi * 4_000 * np.arange(50_000) / FS) + 3.0
    x[:2_000] *= 4
    x[-2_000:] *= 3
    sos = butter(4, 150 / (FS / 2), btype="low", output="sos")
    inteiro = fundamental._passar_o_passa_baixas(x, sos, 2_500)
    blocos = fundamental._passar_o_passa_baixas_em_blocos(em_blocos(x), sos, 2_500)
    assert len(blocos[0]) == len(inteiro[0])
    np.testing.assert_allclose(blocos[0], inteiro[0], atol=1e-5)
    assert blocos[1:] == pytest.approx(inteiro[1:], rel=1e-9)
    from scipy.signal import sosfiltfilt

    centrado = x - x.mean()
    assert inteiro[1] == pytest.approx(np.sqrt(np.mean(centrado[2_500:-2_500] ** 2)), rel=1e-12)
    filtrado = sosfiltfilt(sos, centrado)
    assert inteiro[2] == pytest.approx(np.sqrt(np.mean(filtrado[2_500:-2_500] ** 2)), rel=1e-12)
    assert inteiro[2] < inteiro[1] / 2  # o tom de 4 kHz fica de fora da fundamental


def test_os_cruzamentos_da_borda_seguem_o_periodo_do_miolo():
    posicoes = np.arange(5.0, 1_000.0, 100.0)  # 5, 105, ..., 905: o período é 100
    tortas = posicoes.copy()
    tortas[0], tortas[1], tortas[-1] = 9.0, 103.0, 901.0  # os das bordas, deslocados pelo transitório do filtro
    # A borda de 120 deixa 205…805 no miolo: 5 e 105 são refeitos para trás, e 905, para a frente.
    np.testing.assert_allclose(fundamental._refazer_os_das_bordas(tortas, 1_000, 120), posicoes)
    # Com menos de três no miolo não há período que sirva: ficam como estão.
    curtas = np.array([9.0, 105.0, 205.0, 301.0])
    np.testing.assert_array_equal(fundamental._refazer_os_das_bordas(curtas, 310, 50), curtas)


def test_o_periodo_da_borda_e_o_dos_vizinhos_dela():
    # O período muda de 100 para 110 no meio: cada ponta segue o seu lado.
    posicoes = np.concatenate((20 + 100.0 * np.arange(10), 920 + 110.0 * np.arange(1, 11)))
    refeitos = fundamental._refazer_os_das_bordas(posicoes, 2_100, 60)
    assert refeitos[0] == pytest.approx(20.0) and refeitos[-1] == pytest.approx(2_020.0)


# ---------------------------------------------------------------------------
# A fundamental tem de existir
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("comprido", [False, True])
def test_a_estimativa_que_ja_se_tem_poupa_a_fft(monkeypatch, comprido):
    x = rede(int(FS))
    feitas = []
    for nome in ("estimar_frequencia_fundamental", "_estimar_em_blocos"):
        original = getattr(fundamental, nome)
        monkeypatch.setattr(fundamental, nome, lambda *a, f=original: feitas.append(1) or f(*a))
    sinal = em_blocos(x) if comprido else x
    # Vale de metade do começo da busca ao dobro do fim dela (45 e 65 Hz), com os dois incluídos.
    for dada, refaz in ((None, True), (60.0, False), (22.5, False), (130.0, False), (22.4, True), (130.1, True)):
        feitas.clear()
        _, f0 = cruzamentos_da_fundamental(sinal, FS, 45, 65, dada)
        assert f0 == pytest.approx(60.0, abs=0.01)
        assert bool(feitas) == refaz, dada


@pytest.mark.parametrize(("nivel_db", "tem"), [(-55, True), (-65, False)])
def test_a_fundamental_existe_ate_60_db_abaixo_do_sinal(nivel_db, tem):
    n = 40_000
    tom = np.sin(2 * np.pi * 4_000 * np.arange(n) / FS)
    x = tom + rede(n, amplitude=10 ** (nivel_db / 20))
    if tem:
        assert cruzamentos_da_fundamental(x, FS, 45, 65)[1] == pytest.approx(60.0, abs=0.05)
    else:
        with pytest.raises(ErroSHAN, match=f"abaixo de 1[45][0-9] Hz está {nivel_db} dB abaixo do sinal"):
            cruzamentos_da_fundamental(x, FS, 45, 65)


def test_o_corte_do_passa_baixas_deixa_a_fundamental_e_tira_o_3o_harmonico():
    # 60 Hz com 40 % de 3º harmônico em fase oposta: sem o corte em 2,5 vezes a f1, os cruzamentos dele entrariam.
    n = 40_000
    x = rede(n) - 1.2 * np.sin(2 * np.pi * 180 * np.arange(n) / FS)
    posicoes, f0 = cruzamentos_da_fundamental(x, FS, 45, 65)
    assert f0 == pytest.approx(60.0, abs=0.01)
    np.testing.assert_allclose(np.diff(posicoes), FS / 60, atol=0.5)


def test_um_sinal_todo_em_zero_nao_tem_ciclos():
    with pytest.raises(ErroSHAN, match="ciclos completos"):
        cruzamentos_da_fundamental(np.zeros(2_000), FS, 45, 65)


# ---------------------------------------------------------------------------
# O corte em ciclos inteiros
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("pedidos", [None, 0])
def test_sem_pedir_o_corte_leva_todos_os_ciclos(pedidos):
    x = rede(int(FS))
    recorte, inicio, fim, f0, ciclos = recortar_ciclos_inteiros(x, FS, 45, 65, pedidos)
    assert ciclos == 59 and f0 == pytest.approx(60.0, abs=0.01)
    assert len(recorte) == fim - inicio == pytest.approx(59 * FS / 60, abs=1)


@pytest.mark.parametrize("comprido", [False, True])
def test_um_ciclo_pedido_e_um_ciclo(comprido, caplog):
    x = rede(int(FS))
    with caplog.at_level(logging.WARNING):
        recorte, inicio, fim, _, ciclos = recortar_ciclos_inteiros(em_blocos(x) if comprido else x, FS, 45, 65, 1)
    assert ciclos == 1 and len(recorte) == fim - inicio == pytest.approx(FS / 60, abs=1)
    assert not caplog.records


def test_pedir_todos_os_que_ha_nao_avisa_e_um_a_mais_avisa(caplog):
    x = rede(int(FS))
    with caplog.at_level(logging.WARNING):
        assert recortar_ciclos_inteiros(x, FS, 45, 65, 59)[4] == 59
        assert not caplog.records
        assert recortar_ciclos_inteiros(x, FS, 45, 65, 60)[4] == 59
    assert "pediu 60 ciclos" in caplog.text and "Usando 59" in caplog.text


def test_os_ciclos_que_cabem_na_fft_unica(monkeypatch, caplog):
    monkeypatch.setattr(fundamental, "AMOSTRAS_DA_FFT_UNICA", 20_000)
    cabem = fundamental._ciclos_que_cabem
    with caplog.at_level(logging.WARNING):
        assert cabem(em_blocos(np.zeros(20_000)), FS, 50.0, None) is None  # cabe inteiro
        assert cabem(em_blocos(np.zeros(20_001)), FS, 50.0, 1) == 1  # quem pediu sabe
        assert not caplog.records
        assert cabem(em_blocos(np.zeros(20_001)), FS, 50.0, 0) == 45  # 1 s a 50 Hz, menos os 5 de folga
    assert "os 45 primeiros ciclos (~1 s)" in caplog.text
