"""As bandas da IEC 61000-4-7 nos limites delas (QLD-05): as bordas (b − 100, b + 100], o bin de Nyquist de uma janela
par e o último de uma ímpar, as janelas sincronizadas e a agregação de 10 min. Cada teste daqui acusa uma troca no
código que nenhum outro acusava."""

import math

import numpy as np
import pytest
from supraharmonicos.bandas_iec import (
    BandasIEC,
    agregar_iec,
    calcular_bandas_iec,
    centros_das_bandas,
    janelas_dos_cruzamentos,
)
from supraharmonicos.erros import ErroSHAN

FS = 20_000.0  # janelas de 200 ms com 4000 amostras: bins de 5 Hz


def tons(fs: float, n: int, niveis: dict[float, float], nivel_dc: float = 0.0) -> np.ndarray:
    t = np.arange(n) / fs
    x = np.full(n, nivel_dc)
    for f, rms in niveis.items():
        x += math.sqrt(2) * rms * np.sin(2 * np.pi * f * t)
    return x


def banda(bandas: BandasIEC, centro: float) -> np.ndarray:
    return bandas.niveis[:, int(np.argmin(np.abs(bandas.centros_hz - centro)))]


def test_cada_banda_vai_do_comeco_exclusive_ao_fim_inclusive():
    """A banda de 2100 Hz é (2000, 2200]: o tom de 2000 Hz fica fora dela, o de 2010 e o de 2200 Hz dentro, e o de
    2205 Hz na seguinte. O nível DC sai antes da transformada."""
    x = tons(FS, 20_000, {2_000.0: 3.0, 2_010.0: 0.5, 2_200.0: 1.0, 2_205.0: 2.0}, nivel_dc=4.0)
    bandas = calcular_bandas_iec(x, FS)
    np.testing.assert_allclose(banda(bandas, 2_100.0), math.hypot(0.5, 1.0), rtol=1e-9)
    np.testing.assert_allclose(banda(bandas, 2_300.0), 2.0, rtol=1e-9)
    np.testing.assert_allclose(bandas.tempos_s, [0.0, 0.2, 0.4, 0.6, 0.8])
    assert len(bandas.centros_hz) == 40 and bandas.centros_hz[-1] == 9_900.0  # até o Nyquist, 10 kHz


def test_o_bin_de_nyquist_de_uma_janela_par_fica_fora_e_o_ultimo_de_uma_impar_entra():
    alternado = np.cos(np.pi * np.arange(20_000))  # um tom em fs/2: só o bin de Nyquist
    assert np.all(banda(calcular_bandas_iec(alternado, FS), 9_900.0) < 1e-9)
    # A 20 005 S/s, a janela de 200 ms tem 4001 amostras (ímpar): não há bin de Nyquist, e o de 10 kHz é o último.
    impar = calcular_bandas_iec(tons(20_005.0, 20_005, {10_000.0: 1.0}), 20_005.0)
    np.testing.assert_allclose(banda(impar, 9_900.0), 1.0, rtol=1e-6)


@pytest.mark.parametrize(("freq_max", "quantas"), [(3_000.0, 5), (2_200.0, 1)])
def test_o_freq_max_corta_as_bandas_nos_dois_caminhos(freq_max, quantas):
    x = tons(FS, 8_000, {2_150.0: 1.0})
    assert len(calcular_bandas_iec(x, FS, freq_max=freq_max).centros_hz) == quantas
    sincronizadas = calcular_bandas_iec(x, FS, freq_max=freq_max, limites=np.array([[0, 4_000], [4_000, 8_000]]))
    assert len(sincronizadas.centros_hz) == quantas


def test_sem_banda_inteira_ou_sem_janela_inteira_e_erro():
    x = tons(FS, 8_000, {2_150.0: 1.0})
    with pytest.raises(ErroSHAN, match="nenhuma banda de 200 Hz cabe"):
        calcular_bandas_iec(x, FS, freq_max=2_199.0)
    with pytest.raises(ErroSHAN, match="pelo menos uma janela"):
        calcular_bandas_iec(x, FS, duracao_janela_s=1e-9)


def test_os_centros_cabem_inteiros_e_uma_largura_nula_nao_tem_banda():
    np.testing.assert_allclose(centros_das_bandas(0.0, 3.0, 1.0), [0.5, 1.5, 2.5])
    np.testing.assert_allclose(centros_das_bandas(2_000.0, 2_200.0, 200.0), [2_100.0])
    assert len(centros_das_bandas(2_000.0, 9_000.0, 0.0)) == 0


# ---------------------------------------------------------------------------
# As janelas sincronizadas
# ---------------------------------------------------------------------------


def test_as_janelas_sincronizadas_contam_o_tempo_da_primeira_e_cada_uma_tem_o_seu_comprimento():
    x = tons(FS, 20_000, {2_200.0: 1.0, 3_000.0: 2.0})
    limites = np.array([[100, 4_100], [4_100, 8_101], [8_101, 12_101]])  # 4000, 4001 e 4000 amostras
    bandas = calcular_bandas_iec(x, FS, limites=limites, ciclos_por_janela=12, f0_hz=60.0)
    np.testing.assert_allclose(bandas.tempos_s, [0.0, 0.2, 0.40005])
    np.testing.assert_allclose(banda(bandas, 2_100.0)[[0, 2]], 1.0, rtol=1e-9)
    np.testing.assert_allclose(banda(bandas, 2_900.0)[[0, 2]], 2.0, rtol=1e-9)
    assert banda(bandas, 2_900.0)[1] == pytest.approx(
        2.0, rel=0.05
    )  # fora do bin: o vazamento fica quase todo na banda


def test_o_nyquist_nas_janelas_sincronizadas():
    alternado = np.cos(np.pi * np.arange(8_000))
    pares = calcular_bandas_iec(alternado, FS, limites=np.array([[0, 4_000], [4_000, 8_000]]))
    assert np.all(banda(pares, 9_900.0) < 1e-9)
    impares = calcular_bandas_iec(
        tons(20_005.0, 8_002, {10_000.0: 1.0}), 20_005.0, limites=np.array([[0, 4_001], [4_001, 8_002]])
    )
    np.testing.assert_allclose(banda(impares, 9_900.0), 1.0, rtol=1e-6)


@pytest.mark.parametrize(
    "limites",
    [
        np.empty((0, 2), dtype=np.int64),
        np.array([[10, 10]]),
        np.array([[0, 4_000], [0, 4_000]]),
        np.array([[-1, 4_000]]),
        np.array([[0, 8_001]]),
    ],
    ids=["nenhuma", "vazia", "mesmo-inicio", "antes-do-trecho", "depois-do-trecho"],
)
def test_janelas_invalidas_sao_erro(limites):
    with pytest.raises(ErroSHAN, match="janelas inválidas"):
        calcular_bandas_iec(tons(FS, 8_000, {2_150.0: 1.0}), FS, limites=limites)


def test_janelas_validas_nos_limites():
    x = tons(FS, 8_000, {2_150.0: 1.0})
    # Uma janela só, até a última amostra; inícios a 1 amostra um do outro; um fim antes do fim da anterior.
    for limites in ([[0, 8_000]], [[0, 4_000], [1, 4_001]], [[0, 8_000], [10, 4_010]]):
        assert len(calcular_bandas_iec(x, FS, limites=np.array(limites)).tempos_s) == len(limites)


def test_as_janelas_sincronizadas_em_lotes_dao_o_mesmo_que_uma_a_uma():
    x = np.random.default_rng(5).normal(size=130 * 400)
    limites = np.column_stack([np.arange(130) * 400, np.arange(1, 131) * 400])
    andamento: list[float] = []
    todas = calcular_bandas_iec(x, FS, limites=limites, progresso=andamento.append)
    for k in (0, 63, 64, 100, 129):
        np.testing.assert_allclose(todas.niveis[k], calcular_bandas_iec(x, FS, limites=limites[k : k + 1]).niveis[0])
    assert andamento == [64 / 130, 128 / 130, 1.0]
    calcular_bandas_iec(x, FS, limites=limites)  # sem quem mostre o andamento


def test_as_janelas_dos_cruzamentos_com_uma_janela_ou_nenhuma():
    cruzamentos = np.arange(13) * (FS / 60.0)  # 12 ciclos: uma janela
    janelas, descartadas = janelas_dos_cruzamentos(cruzamentos, 12)
    assert janelas.tolist() == [[0, 4_000]] and descartadas == 0
    janelas, descartadas = janelas_dos_cruzamentos(cruzamentos[:12], 12)
    assert janelas.shape == (0, 2) and janelas.dtype == np.int64 and descartadas == 0


def test_dez_minutos_exatos_dao_um_intervalo_de_10_min():
    n = 3_000  # 3000 janelas de 200 ms: 600 s
    niveis = (1.0 + np.arange(n) % 3)[:, None]
    bandas = agregar_iec(BandasIEC(np.array([2_100.0]), np.arange(n) * 0.2, niveis, 200.0, 0.2))
    dez = bandas.agregados["10min"]
    assert dez.niveis.shape == (1, 1) and dez.niveis[0, 0] == pytest.approx(math.sqrt((1 + 4 + 9) / 3))
