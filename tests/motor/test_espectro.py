"""As contas do espectro nos limites delas (QLD-05): cada teste daqui acusa uma troca no código que nenhum outro
acusava (a borda de uma banda, o fator de um lado no Nyquist, um lote que pára o laço em vez de ser pulado)."""

import numpy as np
import pytest
from scipy.signal import get_window
from supraharmonicos import espectro
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.espectro import (
    agrupar_em_bandas,
    calcular_espectro_welch,
    calcular_espectrograma,
    calcular_multitaper,
    calcular_zoom,
    encontrar_picos_espectro,
    graus_de_liberdade_do_welch,
    obter_janela,
    pontos_do_zoom,
    quantos_tapers,
)

FS = 1_000.0


def ruido(n: int, semente: int = 1) -> np.ndarray:
    return np.random.default_rng(semente).normal(size=n)


# ---------------------------------------------------------------------------
# As janelas e os graus de liberdade
# ---------------------------------------------------------------------------


def nu_de_referencia(w: np.ndarray, passo: int, k: int) -> float:
    """ν = 2K / (1 + 2·Σⱼ (1 − j/K)·ρ(j)²), Percival e Walden (1993), 7.3, com ρ pela correlação inteira."""
    n, correlacao = len(w), np.correlate(w, w, "full")
    soma = sum(
        (1 - j / k) * (correlacao[n - 1 + j * passo] / correlacao[n - 1]) ** 2 for j in range(1, k) if j * passo < n
    )
    return 2 * k / (1 + 2 * soma)


@pytest.mark.parametrize(("passo", "segmentos"), [(500, 10), (250, 10), (250, 3), (100, 40)])
def test_os_graus_de_liberdade_do_welch_sao_os_de_percival_e_walden(passo, segmentos):
    hann = get_window("hann", 1000, fftbins=True)
    assert graus_de_liberdade_do_welch(hann, passo, segmentos) == pytest.approx(
        nu_de_referencia(hann, passo, segmentos)
    )
    # A escala da janela não muda nada (ρ é normalizada).
    assert graus_de_liberdade_do_welch(1e-3 * hann, passo, segmentos) == pytest.approx(
        graus_de_liberdade_do_welch(hann, passo, segmentos)
    )


def test_os_graus_de_liberdade_nos_casos_de_borda():
    hann = get_window("hann", 1000, fftbins=True)
    assert graus_de_liberdade_do_welch(hann, 500, 1) == 2.0  # um segmento: o periodograma, 2 graus
    assert graus_de_liberdade_do_welch(np.ones(100), 100, 40) == 80.0  # sem sobreposição, 2K
    assert np.isnan(graus_de_liberdade_do_welch(hann, 500, 0))
    assert np.isnan(graus_de_liberdade_do_welch(np.zeros(100), 50, 3))


@pytest.mark.parametrize(("nw", "k"), [(4.0, 7), (2.5, 4), (1.0, 1), (0.5, 1)])
def test_os_tapers_sao_2nw_menos_1_e_pelo_menos_um(nw, k):
    assert quantos_tapers(nw) == k


def test_a_janela_em_cache_e_fora_dele_e_a_mesma_e_a_kaiser_usa_o_beta(monkeypatch):
    kaiser = get_window(("kaiser", 5.0), 64, fftbins=True)
    np.testing.assert_allclose(obter_janela("kaiser", 64, 5.0), kaiser)
    monkeypatch.setattr(espectro, "_JANELA_MAX_EM_CACHE", 32)
    np.testing.assert_allclose(obter_janela("kaiser", 64, 5.0), kaiser)
    np.testing.assert_allclose(obter_janela("hann", 64, 5.0), get_window("hann", 64, fftbins=True))
    # Até o limite, inclusive, a janela vem do cache: a mesma, sem refazer a conta.
    assert obter_janela("hann", 32, 0.0) is obter_janela("hann", 32, 0.0)
    assert obter_janela("hann", 33, 0.0) is not obter_janela("hann", 33, 0.0)


# ---------------------------------------------------------------------------
# As bandas e os picos
# ---------------------------------------------------------------------------


def test_cada_banda_vai_do_comeco_exclusive_ao_fim_inclusive():
    freqs = np.arange(0.0, 1_001.0, 10.0)
    centros, db = agrupar_em_bandas(freqs, np.zeros_like(freqs), 100.0, "ruido")
    np.testing.assert_allclose(centros, np.arange(50.0, 1_000.0, 100.0))
    np.testing.assert_allclose(db, 10 * np.log10(10 * 10.0))  # 10 bins de 1 unidade²/Hz × 10 Hz em cada banda


def test_a_largura_do_bin_vem_da_diferenca_e_nao_do_comeco():
    freqs = 1_000.0 + np.arange(0.0, 501.0, 10.0)
    _, db = agrupar_em_bandas(freqs, np.zeros_like(freqs), 100.0, "ruido")
    np.testing.assert_allclose(db, 20.0)


def test_no_modo_tom_so_o_dc_nao_vira_rms():
    freqs = np.arange(0.0, 201.0, 10.0)
    centros, db = agrupar_em_bandas(freqs, np.zeros_like(freqs), 100.0, "tom")
    # 10 bins de 1 de pico em cada banda: 10 × ½ de RMS²; o bin de 10 Hz (o primeiro depois do DC) também é ½.
    np.testing.assert_allclose(db, 10 * np.log10(5.0))
    assert list(centros) == [50.0, 150.0]


def test_uma_banda_sem_bins_e_pulada_sem_parar_as_seguintes():
    freqs = np.arange(0.0, 101.0, 10.0)
    centros, _ = agrupar_em_bandas(freqs, np.zeros_like(freqs), 4.0, "ruido")
    # As bandas de 4 Hz entre dois bins de 10 Hz ficam vazias; as que contêm um bin seguem até o fim.
    assert len(centros) == 10 and centros[-1] == pytest.approx(98.0)


def parabola(freqs: np.ndarray, vertice: float) -> np.ndarray:
    return -(((freqs - vertice) / 10.0) ** 2)


def test_o_pico_refinado_cai_no_vertice_da_parabola():
    freqs = 100.0 + np.arange(0.0, 1_000.0, 10.0)
    picos = encontrar_picos_espectro(freqs, parabola(freqs, 603.0), 150.0, 1_000.0, -50.0, 5.0)
    assert len(picos) == 1
    assert picos[0]["frequencia_hz"] == pytest.approx(603.0) and picos[0]["amplitude_db"] == pytest.approx(0.0)


def test_os_limites_da_busca_entram_e_tres_bins_bastam():
    freqs = np.arange(0.0, 1_000.0, 10.0)
    db = parabola(freqs, 500.0)
    # O pico no segundo bin e no penúltimo da busca, e uma busca de três bins só.
    assert len(encontrar_picos_espectro(freqs, db, 490.0, 900.0, -50.0, 5.0)) == 1
    assert len(encontrar_picos_espectro(freqs, db, 100.0, 510.0, -50.0, 5.0)) == 1
    assert len(encontrar_picos_espectro(freqs, db, 490.0, 510.0, -50.0, 5.0)) == 1
    assert encontrar_picos_espectro(freqs, db, 495.0, 510.0, -50.0, 5.0) == []


def test_a_proeminencia_tira_o_ombro_de_um_pico():
    freqs = np.arange(0.0, 1_000.0, 10.0)
    db = -(((freqs - 500.0) / 100.0) ** 2)
    db[60] += 0.3  # um ombro de 0,1 dB de proeminência na encosta, em 600 Hz
    assert [p["frequencia_hz"] for p in encontrar_picos_espectro(freqs, db, 0.0, 1_000.0, -60.0, 5.0)][
        1
    ] == pytest.approx(600.0, abs=5.0)
    assert len(encontrar_picos_espectro(freqs, db, 0.0, 1_000.0, -60.0, 5.0, proeminencia_db=3.0)) == 1


# ---------------------------------------------------------------------------
# O zoom
# ---------------------------------------------------------------------------


def test_os_pontos_do_zoom_sao_4_por_bin_dentro_dos_limites():
    assert pontos_do_zoom(100_000, 100_000.0, (1_000.0, 3_000.0)) == 8_001
    assert pontos_do_zoom(100_000, 100_000.0, (0.0, 100.0)) == espectro.PONTOS_DO_ZOOM[0]
    assert pontos_do_zoom(200_000, 100_000.0, (0.0, 50_000.0)) == espectro.PONTOS_DO_ZOOM[1]


def test_no_zoom_o_nyquist_nao_dobra_e_o_nivel_dc_sai():
    n = 1_000
    alternado = np.cos(np.pi * np.arange(n))  # um tom de 1 de pico em fs/2
    freqs, db = calcular_zoom(alternado, FS, "hann", 8.6, (400.0, 500.0))
    assert freqs[-1] == 500.0 and db[-1] == pytest.approx(0.0, abs=1e-6)
    tom = 5.0 + np.sin(2 * np.pi * 200 * np.arange(n) / FS)
    freqs, db = calcular_zoom(tom, FS, "hann", 8.6, (0.0, 10.0))
    assert freqs[0] == 0.0 and db[0] < -100  # o nível DC (5 V) foi tirado antes da transformada


# ---------------------------------------------------------------------------
# O Welch e o espectrograma
# ---------------------------------------------------------------------------


def test_um_segmento_exato_basta_ao_welch_e_ao_espectrograma():
    x = ruido(100)
    assert calcular_espectro_welch(x, FS, "hann", 8.6, 10.0, 0.5)[2] == 1
    tempos, _, matriz = calcular_espectrograma(x, FS, "hann", 8.6, 10.0, 0.5)
    np.testing.assert_allclose(tempos, [0.05])
    assert matriz.shape[0] == 1
    with pytest.raises(ErroSHAN, match="99 amostras insuficiente"):
        calcular_espectrograma(x[:99], FS, "hann", 8.6, 10.0, 0.5)


@pytest.mark.parametrize("modo", ["ruido", "tom"])
def test_o_espectrograma_de_uma_coluna_e_o_welch(modo):
    x = ruido(20_000) + 3.0 + np.sin(2 * np.pi * 120 * np.arange(20_000) / FS)
    _, welch, _ = calcular_espectro_welch(x, FS, "hann", 8.6, 10.0, 0.5, modo)
    _, _, matriz = calcular_espectrograma(x, FS, "hann", 8.6, 10.0, 0.5, modo, max_colunas=1)
    np.testing.assert_allclose(matriz[0], welch, atol=1e-9)


def test_o_tempo_de_cada_coluna_e_o_centro_dos_segmentos_dela():
    # 11 segmentos de 100 amostras a cada 50, em 5 colunas: 3 por coluna, e a última com 2 (os 9 e 10).
    tempos, _, matriz = calcular_espectrograma(ruido(100 + 10 * 50), FS, "hann", 8.6, 10.0, 0.5, max_colunas=5)
    np.testing.assert_allclose(tempos, [0.1, 0.25, 0.4, 0.525])
    assert matriz.shape[0] == 4
    tempos, _, _ = calcular_espectrograma(ruido(100 + 10 * 50), FS, "hann", 8.6, 10.0, 0.5, max_colunas=1)
    np.testing.assert_allclose(tempos, [0.3])
    # Sem dizer quantas, são até 600: 601 segmentos viram 301 colunas de 2.
    tempos, _, _ = calcular_espectrograma(ruido(100 + 600 * 50), FS, "hann", 8.6, 10.0, 0.5)
    assert len(tempos) == 301


def test_um_lote_inteiro_de_segmentos_ruins_e_pulado_e_os_seguintes_contam(monkeypatch):
    monkeypatch.setattr(espectro, "_segmentos_por_lote", lambda tamanho: 4)
    x = ruido(100 + 19 * 50)
    ruins = [(0, 151)]  # os segmentos 0 a 3, que começam antes da amostra 151: o primeiro lote inteiro
    f, welch, usados = calcular_espectro_welch(x, FS, "hann", 8.6, 10.0, 0.5, ignorar=ruins)
    _, sem_o_comeco, todos = calcular_espectro_welch(x[200:], FS, "hann", 8.6, 10.0, 0.5)
    assert usados == todos == 16
    np.testing.assert_allclose(welch, sem_o_comeco, atol=1e-9)
    _, _, matriz = calcular_espectrograma(x, FS, "hann", 8.6, 10.0, 0.5, max_colunas=1, ignorar=ruins)
    np.testing.assert_allclose(
        matriz[0], calcular_espectro_welch(x[200:], FS, "hann", 8.6, 10.0, 0.5, "tom")[1], atol=1e-9
    )


# ---------------------------------------------------------------------------
# O multitaper
# ---------------------------------------------------------------------------


def test_o_multitaper_em_lotes_e_o_mesmo_de_uma_vez(monkeypatch):
    x = ruido(100 * 30) + np.sin(2 * np.pi * 120 * np.arange(3_000) / FS)
    inteiro = calcular_multitaper(x, FS, 4.0, 10.0)
    andamento: list[float] = []
    monkeypatch.setattr(espectro, "_segmentos_por_lote", lambda tamanho: 2 * quantos_tapers(4.0))
    em_lotes = calcular_multitaper(x, FS, 4.0, 10.0, progresso=andamento.append)
    np.testing.assert_allclose(em_lotes.psd, inteiro.psd, rtol=1e-9)
    np.testing.assert_allclose(em_lotes.graus, inteiro.graus, rtol=1e-9)
    assert andamento == sorted(andamento) and andamento[-1] == 1.0 and len(andamento) == 15


def test_o_multitaper_de_um_lado_dobra_tudo_menos_o_dc_e_o_nyquist():
    r = calcular_multitaper(ruido(100 * 400, semente=7), FS, 4.0, 10.0)
    meio = np.median(r.psd[2:-2])
    assert r.psd[1] == pytest.approx(meio, rel=0.15)
    assert r.psd[-1] == pytest.approx(meio / 2, rel=0.15)  # o Nyquist (segmento par) não tem par: não dobra
    # Os graus: 2·(Σ pesos)²/Σ pesos² por segmento, no máximo 2K (todas as janelas valendo) e, no ruído branco, perto disso.
    teto = 2 * quantos_tapers(4.0) * r.segmentos
    assert r.graus.max() <= teto * (1 + 1e-9) and np.median(r.graus) > 0.9 * teto


@pytest.mark.parametrize("fracao", [0.0, 0.1, 0.3, 0.5, 0.8])
@pytest.mark.parametrize("janela", ["boxcar", "hann", "blackmanharris", "flattop", "kaiser"])
def test_o_nivel_do_pico_nao_depende_de_onde_o_tom_cai(janela, fracao):
    """Um tom entre duas raias perde nível (até 3,9 dB na retangular, a da FFT sincronizada), e a parábola só devolvia uma
    parte: o supraharmônico saía até 2,5 dB abaixo (v1.4.7). A forma da janela devolve tudo."""
    n = fs = 200_000
    f = 16_000 + fracao
    x = 0.02 * np.sin(2 * np.pi * f * np.arange(n) / fs + 0.7)
    freqs, db = espectro.calcular_espectro(x, float(fs), janela, 8.6, "tom")
    (pico,) = encontrar_picos_espectro(freqs, db, 2_000.0, 90_000.0, -50.0, 500.0, janela=janela, kaiser_beta=8.6)
    assert pico["amplitude_db"] == pytest.approx(20 * np.log10(0.02), abs=0.01)
    assert pico["frequencia_hz"] == pytest.approx(f, abs=0.01)


def test_uma_emissao_larga_nao_ganha_nivel():
    """Três raias quase iguais não são um tom entre duas raias: o nível de uma emissão larga não sobe os 3,9 dB dele."""
    freqs = np.arange(100.0)
    db = np.full(100, -100.0)
    db[49:52] = (-21.0, -20.0, -20.5)
    (pico,) = encontrar_picos_espectro(freqs, db, 10.0, 90.0, -50.0, 5.0, janela="boxcar")
    assert pico["amplitude_db"] == pytest.approx(-20.0, abs=0.1)
