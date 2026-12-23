"""A tabela de harmônicos nos limites dela (QLD-05): os grupos e subgrupos da IEC 61000-4-7 com as bordas, o THDG, a
fase de um harmônico par e o Nyquist. Cada teste daqui acusa uma troca no código que nenhum outro acusava."""

import math

import numpy as np
import pytest
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.harmonicos import calcular_harmonicos

FS = 12_000.0


def rede(f0: float, ciclos: int, tons: dict[float, float | tuple[float, float]], nivel_dc: float = 0.0) -> np.ndarray:
    """``tons``: frequência → RMS, ou (RMS, fase em graus no referencial seno)."""
    t = np.arange(int(round(ciclos * FS / f0))) / FS
    x = np.full_like(t, nivel_dc)
    for f, valor in tons.items():
        rms, fase = valor if isinstance(valor, tuple) else (valor, 0.0)
        x += math.sqrt(2) * rms * np.sin(2 * np.pi * f * t + math.radians(fase))
    return x


def test_os_grupos_com_os_bins_da_borda_pela_metade_e_o_thdg():
    """12 ciclos a 60 Hz (bins de 5 Hz): o grupo do 3º vai de 150 a 210 Hz, e os bins de 150 e de 210 Hz, que ficam no
    meio do caminho para o 2º e o 4º, entram com metade da potência nos dois grupos."""
    tons: dict[float, float | tuple[float, float]] = {
        60: 100.0,
        120: (8.0, 60.0),
        180: 4.0,
        145: 1.5,
        150: 3.0,
        155: 2.0,
        210: 1.0,
    }
    tabela = calcular_harmonicos(rede(60, 12, tons, nivel_dc=7.0), FS, 60.0, 12, 4)
    h1, h2, h3, h4 = tabela.harmonicos
    grupos = [100.0**2, 8**2 + 1.5**2 + 3**2 / 2, 4**2 + 3**2 / 2 + 2**2 + 1**2 / 2, 1**2 / 2]
    np.testing.assert_allclose([h.rms_grupo for h in (h1, h2, h3, h4)], np.sqrt(grupos), rtol=1e-9)
    np.testing.assert_allclose([h.rms_subgrupo for h in (h1, h2, h3)], [100.0, 8.0, 4.0], rtol=1e-9)
    assert h4.rms < 1e-9
    assert tabela.thd_pct == pytest.approx(100 * math.hypot(8, 4) / 100, rel=1e-9)  # o 2º entra na distorção
    assert tabela.thdg_pct == pytest.approx(100 * math.sqrt(sum(grupos[1:])) / 100, rel=1e-9)
    assert tabela.thds_pct == pytest.approx(100 * math.hypot(8, 4) / 100, rel=1e-9)
    assert h2.fase_graus == pytest.approx(60.0, abs=1e-6)  # um harmônico par: a correção de 90° por ordem
    # O nível DC sai antes da conta: o RMS total é o dos tons.
    assert tabela.rms_total == pytest.approx(
        math.sqrt(sum((v[0] if isinstance(v, tuple) else v) ** 2 for v in tons.values()))
    )


def test_com_dois_ciclos_o_grupo_e_o_subgrupo_da_fundamental_comecam_no_primeiro_bin():
    """2 ciclos (bins de 30 Hz): o bin de 30 Hz é a borda do grupo da fundamental (metade) e cabe no subgrupo (inteiro)."""
    h1 = calcular_harmonicos(rede(60, 2, {60: 100.0, 30: 3.0}), FS, 60.0, 2, 1).harmonicos[0]
    assert h1.rms_grupo == pytest.approx(math.sqrt(100**2 + 3**2 / 2), rel=1e-9)
    assert h1.rms_subgrupo == pytest.approx(math.hypot(100, 3), rel=1e-9)


def test_um_ciclo_e_uma_ordem_bastam_e_menos_e_erro():
    tabela = calcular_harmonicos(rede(60, 1, {60: 1.0}), FS, 60.0, 1, 1)
    assert len(tabela.harmonicos) == 1 and tabela.harmonicos[0].rms == pytest.approx(1.0)
    with pytest.raises(ErroSHAN, match="1 ciclo completo"):
        calcular_harmonicos(rede(60, 1, {60: 1.0}), FS, 60.0, 0, 1)
    with pytest.raises(ErroSHAN, match="--harmonicos precisa ser >= 1"):
        calcular_harmonicos(rede(60, 1, {60: 1.0}), FS, 60.0, 1, 0)


@pytest.mark.parametrize(("fs", "f0", "ordens"), [(1_200.0, 60.0, 9), (1_100.0, 100.0, 5)])
def test_o_bin_de_nyquist_fica_fora_so_quando_existe(fs, f0, ordens):
    """Com um número par de amostras, o último bin é o de Nyquist, que não tem par: a ordem que cai nele fica fora (10 ×
    60 Hz = 600 Hz a 1,2 kS/s). Com um número ímpar não há bin de Nyquist, e o último entra (5 × 100 Hz a 1,1 kS/s)."""
    ciclos = 10 if f0 == 60.0 else 1
    t = np.arange(int(round(ciclos * fs / f0))) / fs
    tabela = calcular_harmonicos(np.sin(2 * np.pi * f0 * t), fs, f0, ciclos, 20)
    assert len(tabela.harmonicos) == ordens


@pytest.mark.parametrize(
    ("f0", "ciclos", "vizinho", "subgrupo"),
    [(50.0, 100, 155.0, 5.0), (60.0, 60, 185.0, 5.0), (60.0, 60, 186.0, 4.0)],
)
def test_o_subgrupo_vai_ate_5_hz_do_harmonico_em_50_e_em_60_hz(f0, ciclos, vizinho, subgrupo):
    """O subgrupo da norma é ±1 bin da janela de 10 ciclos (50 Hz) ou de 12 (60 Hz): ±5 Hz nas duas redes, qualquer que
    seja o trecho. Um inter-harmônico a 5 Hz do 3º entra nele; a 6 Hz, não."""
    tabela = calcular_harmonicos(rede(f0, ciclos, {f0: 100.0, 3 * f0: 4.0, vizinho: 3.0}), FS, f0, ciclos, 3)
    assert tabela.harmonicos[2].rms_subgrupo == pytest.approx(subgrupo, rel=1e-9)


@pytest.mark.parametrize(("ciclos", "avisa"), [(3, True), (4, True), (5, False), (12, False)])
def test_com_poucos_ciclos_a_conta_avisa(ciclos, avisa):
    """Com menos de 5 ciclos no trecho, a f1 saía até 1,8 % errada (e a 40ª ordem, 0,7 ordem fora do lugar), sem nada que o
    dissesse (v1.4.7). Medido em 7 fases de um sinal com 12 % de THD."""
    from supraharmonicos import api

    t = np.arange(int((ciclos + 1.9) / 60.0 * 200_000)) / 200_000
    r = api.harmonicos(np.sin(2 * np.pi * 60 * t) + 0.1 * np.sin(2 * np.pi * 180 * t + 1), 200_000)
    assert r.tabela.n_ciclos == ciclos
    assert any("ciclos" in a.texto and "IEC" in a.texto for a in r.avisos) == avisa
