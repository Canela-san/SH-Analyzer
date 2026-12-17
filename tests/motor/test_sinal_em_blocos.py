"""O sinal em blocos (DES-02 do docs/master-plan.md): as contas de uma captura que não cabe na memória dão o mesmo que as
do trecho inteiro, e 1 h a 400 kS/s passa com menos de 1 GB de pico."""

import subprocess
import sys
import textwrap

import numpy as np
import pytest
import supraharmonicos.api as api
from capturas_sinteticas import escrever_bin, escrever_perfil_sonda
from supraharmonicos import fundamental, modos, plotagem
from supraharmonicos.amostras import converter_para_tensao, tensao_em_blocos
from supraharmonicos.filtros import aplicar_filtro_digital
from supraharmonicos.fundamental import cruzamentos_da_fundamental
from supraharmonicos.sinal_em_blocos import SinalEmBlocos, na_memoria_ou_em_blocos
from supraharmonicos.sonda import aplicar_correcao_sonda, carregar_perfil_sonda

TAXA = 200_000.0


def rede(n: int, taxa: float = TAXA, semente: int = 1) -> np.ndarray:
    t = np.arange(n) / taxa
    w = 2 * np.pi * 60.02
    return (
        180 * np.sin(w * t + 0.3)
        + 9 * np.sin(3 * w * t)
        + 0.4 * np.sin(2 * np.pi * 17_300 * t)
        + np.random.default_rng(semente).normal(0, 0.05, n)
        + 1.5
    )


def em_blocos(x: np.ndarray) -> SinalEmBlocos:
    return SinalEmBlocos(lambda a, b: x[a:b], len(x))


def test_faz_as_vezes_de_um_vetor():
    x = np.arange(10.0)
    s = em_blocos(x)
    assert len(s) == s.size == 10 and s.shape == (10,) and s.ndim == 1 and s.dtype == np.float64
    np.testing.assert_array_equal(s[2:5], x[2:5])
    np.testing.assert_array_equal(s[-3:], x[-3:])
    assert s[5:2].size == 0 and s[20:30].size == 0
    assert s[-1] == 9.0
    np.testing.assert_array_equal(np.asarray(s), x)
    np.testing.assert_array_equal(s.trecho(3, 8)[1:4], x[4:7])
    assert [(a, list(b)) for a, b in em_blocos(x[:5]).blocos(2)] == [(0, [0, 1]), (2, [2, 3]), (4, [4])]
    with pytest.raises(IndexError):
        s[10]
    with pytest.raises(IndexError):
        s[::2]


def test_so_le_o_pedaco_pedido_com_a_margem():
    lidos = []

    def ler(a, b):
        lidos.append((a, b))
        return np.arange(a, b, dtype=float)

    s = SinalEmBlocos(ler, 1_000).com(10, lambda bloco: bloco * 2).com(5, lambda bloco: bloco + 1)
    np.testing.assert_array_equal(s[100:200], np.arange(100, 200) * 2.0 + 1)
    np.testing.assert_array_equal(s[0:3], np.arange(3) * 2.0 + 1)  # no começo não há de onde ler a folga
    assert lidos == [(85, 215), (0, 18)]


def test_na_memoria_quando_cabe():
    s = em_blocos(np.arange(8.0))
    assert isinstance(na_memoria_ou_em_blocos(s, 8), np.ndarray)
    assert na_memoria_ou_em_blocos(s, 7) is s


@pytest.mark.parametrize("formato", ["int16", "uint16"])
def test_os_volts_sao_os_da_conversao(formato):
    codigos = np.random.default_rng(2).integers(0, 30_000, 5_000).astype(formato)
    s = tensao_em_blocos(codigos, 10.24, 50.0, formato, 0.3)
    np.testing.assert_array_equal(s[100:4_000], converter_para_tensao(codigos, 10.24, 50.0, formato, 0.3)[100:4_000])


@pytest.mark.parametrize(("tipo", "corte"), [("low", 2_000.0), ("high", 2_000.0), ("bandpass", (9_000.0, 40_000.0))])
def test_o_filtro_em_blocos_e_o_do_sinal_inteiro(tipo, corte):
    x = rede(300_000)
    inteiro = aplicar_filtro_digital(x, TAXA, tipo, corte, 4)
    blocos = np.concatenate([b for _, b in aplicar_filtro_digital(em_blocos(x), TAXA, tipo, corte, 4).blocos(70_000)])
    np.testing.assert_allclose(blocos, inteiro, atol=1e-8)


def test_a_correcao_de_sonda_em_blocos_e_a_do_sinal_inteiro(tmp_path, caplog):
    perfil = carregar_perfil_sonda(escrever_perfil_sonda(tmp_path))
    x = rede(300_000)
    inteiro = aplicar_correcao_sonda(x, TAXA, perfil)
    em_pedacos = aplicar_correcao_sonda(em_blocos(x), TAXA, perfil)
    caplog.clear()
    blocos = np.concatenate([b for _, b in em_pedacos.blocos(70_000)])
    # A curva do perfil é amostrada na grade da FFT de cada pedaço: 1e-6 da amplitude, 50 vezes abaixo de um LSB do ADC.
    np.testing.assert_allclose(blocos, inteiro, atol=180e-6)
    assert not caplog.records  # os avisos da correção saem uma vez, e não a cada pedaço


def test_o_welch_o_espectrograma_e_as_bandas_em_blocos():
    x = rede(1_000_000)
    s = em_blocos(x)
    np.testing.assert_array_equal(api.espectro(s, TAXA).db, api.espectro(x, TAXA).db)
    np.testing.assert_array_equal(api.espectrograma(s, TAXA).db, api.espectrograma(x, TAXA).db)
    np.testing.assert_array_equal(api.bandas_iec(s, TAXA).bandas.niveis, api.bandas_iec(x, TAXA).bandas.niveis)


def test_os_cruzamentos_da_fundamental_em_blocos(monkeypatch):
    monkeypatch.setattr(fundamental, "BLOCO", 130_000)  # vários blocos, com cruzamentos perto das emendas
    x = rede(1_500_000)
    inteiro, f0 = cruzamentos_da_fundamental(x, TAXA, 45, 65)
    blocos, f0_b = cruzamentos_da_fundamental(em_blocos(x), TAXA, 45, 65)
    assert len(blocos) == len(inteiro)
    assert f0_b == pytest.approx(f0, rel=1e-7)
    # O corte do passa-baixas sai de outra estimativa da frequência: no miolo, menos de 1/100 de amostra de diferença.
    np.testing.assert_allclose(blocos[5:-5], inteiro[5:-5], atol=0.01)
    assert np.all(np.diff(blocos) > 0)


def test_os_cruzamentos_em_blocos_recusam_um_sinal_sem_a_rede():
    t = np.arange(400_000) / TAXA
    tom = np.sin(2 * np.pi * 30_000 * t) + np.random.default_rng(3).normal(0, 1e-5, len(t))
    with pytest.raises(api.ErroSHAN, match="não tem uma fundamental"):
        cruzamentos_da_fundamental(em_blocos(tom), TAXA, 45, 65)


def test_as_bandas_sincronizadas_em_blocos():
    x = rede(1_200_000)
    p = api.ParametrosBandasIEC(sincronizar=True)
    inteiro, blocos = api.bandas_iec(x, TAXA, p), api.bandas_iec(em_blocos(x), TAXA, p)
    assert blocos.bandas.niveis.shape == inteiro.bandas.niveis.shape
    # A borda de uma janela pode arredondar para a amostra vizinha (o ruído dela muda; o tom de 17,3 kHz, não).
    tom = int(np.argmax(inteiro.bandas.niveis[0]))
    assert blocos.bandas.centros_hz[tom] == 17_300
    np.testing.assert_allclose(blocos.bandas.niveis[:, tom], inteiro.bandas.niveis[:, tom], rtol=2e-3)
    estatisticas = blocos.bandas.estatisticas(), inteiro.bandas.estatisticas()
    np.testing.assert_allclose(estatisticas[0]["rms"], estatisticas[1]["rms"], rtol=0.05)


def test_a_fft_unica_de_um_trecho_longo_usa_os_ciclos_que_cabem(monkeypatch):
    monkeypatch.setattr(fundamental, "AMOSTRAS_DA_FFT_UNICA", 400_000)
    monkeypatch.setattr("supraharmonicos.api._espectro.AMOSTRAS_DA_FFT_UNICA", 400_000)
    x = rede(1_000_000)
    fft = api.ParametrosEspectro("fft")
    longo = api.espectro(em_blocos(x), TAXA, fft)
    assert longo.n_ciclos == 85  # 400 000 amostras a 200 kS/s, no período mais longo da busca (45 Hz), menos 5 de folga
    assert any("não cabe na memória" in a.texto for a in longo.avisos)
    np.testing.assert_array_equal(longo.db, api.espectro(x, TAXA, api.ParametrosEspectro("fft", n_ciclos=85)).db)
    curto = api.espectro(em_blocos(x[:300_000]), TAXA, fft)
    np.testing.assert_array_equal(curto.db, api.espectro(x[:300_000], TAXA, fft).db)
    assert not curto.avisos
    with pytest.raises(api.ErroSHAN, match="use o Welch"):
        api.espectro(em_blocos(x), TAXA, api.ParametrosEspectro("fft", sincronizar=False))


def test_o_canal_em_blocos_da_api(tmp_path):
    volts = [rede(20_000, semente=k) for k in (1, 2)]
    captura = api.abrir_captura(escrever_bin(tmp_path / "c.bin", volts, canais=(0, 3)))
    for canal in (0, 3):
        inteiro = api.sinal_do_canal(captura, canal, 100, 15_000)
        s = api.sinal_do_canal_em_blocos(captura, canal, 100, 15_000)
        assert len(s) == len(inteiro)
        np.testing.assert_array_equal(s[:], inteiro)


def test_a_cli_da_o_mesmo_com_o_trecho_em_blocos(tmp_path, monkeypatch, cli):
    """``adc_tool`` com o trecho no arquivo (o limite baixado) e na memória: o mesmo CSV e a forma de onda simplificada."""
    from supraharmonicos.cli_adc_tool import main

    bruto = escrever_bin(tmp_path / "c.bin", [rede(1_200_000)], canais=(0,), grandezas=(0,), sondas=("",))
    partes = ["--welch", "--bandas-iec", "--filtro-passa-alta", "2000", "--sem-grafico"]
    saidas = {}
    for nome, limite in (("memoria", 1 << 24), ("blocos", 100_000)):
        monkeypatch.setattr(modos, "na_memoria_ou_em_blocos", lambda s, lim=limite: na_memoria_ou_em_blocos(s, lim))
        saidas[nome] = tmp_path / nome
        saidas[nome].mkdir()
        codigo, _, erro = cli(main, str(bruto), *partes, "--exportar", str(saidas[nome] / "r"))
        assert codigo in (0, None), erro
    arquivos = sorted(p.name for p in saidas["memoria"].glob("*.csv"))
    assert len(arquivos) >= 2 and arquivos == sorted(p.name for p in saidas["blocos"].glob("*.csv"))
    for nome in arquivos:
        a, b = (np.genfromtxt(saidas[k] / nome, delimiter=",", names=True) for k in ("memoria", "blocos"))
        assert a.dtype == b.dtype and a.size == b.size > 10
        a, b = (np.array(x.tolist(), dtype=float) for x in (a, b))
        np.testing.assert_allclose(a, b, atol=2e-6, err_msg=nome)


def test_a_envoltoria_em_blocos_e_a_do_sinal_inteiro(monkeypatch):
    monkeypatch.setattr(plotagem, "BLOCO", 10_000)
    x = rede(123_457)
    for esperado, obtido in zip(
        plotagem.pontos_para_plot(x, TAXA, 1.0, 1_000), plotagem.pontos_para_plot(em_blocos(x), TAXA, 1.0, 1_000)
    ):
        np.testing.assert_array_equal(obtido, esperado)


@pytest.mark.desempenho
@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="o pico de memória vem do /proc")
def test_uma_hora_a_400_ks_com_menos_de_1_gb(tmp_path):
    """O Welch, as bandas IEC e as sincronizadas de 1 h a 400 kS/s (1,44 G amostras; um arquivo esparso de 2,9 GB, com a
    rede no começo). Com o sinal inteiro em ``float64`` seriam 11,5 GB por cópia. O pico é o da memória anônima do
    processo: as páginas do arquivo mapeado são do cache do sistema, que as solta quando precisa."""
    codigo = textwrap.dedent("""
        import sys, threading, time
        import numpy as np
        import supraharmonicos.api as api
        pico = [0]
        def vigiar():
            while True:
                for linha in open("/proc/self/status"):
                    if linha.startswith("RssAnon"):
                        pico[0] = max(pico[0], int(linha.split()[1]) / 1024)
                time.sleep(0.02)
        threading.Thread(target=vigiar, daemon=True).start()
        n = 1_440_000_000
        m = np.memmap(sys.argv[1], dtype="<i2", mode="w+", shape=(n,))
        um_segundo = np.round(20_000 * np.sin(2 * np.pi * 60 * np.arange(400_000) / 400_000)).astype("<i2")
        for a in range(0, n, 400_000):
            m[a : a + 400_000] = um_segundo
        sinal = api.SinalEmBlocos(lambda a, b: m[a:b] * 0.01, n)
        api.espectro(sinal, 400_000.0)
        api.bandas_iec(sinal, 400_000.0)
        r = api.bandas_iec(sinal, 400_000.0, api.ParametrosBandasIEC(sincronizar=True))
        assert len(r.bandas.tempos_s) > 17_900, len(r.bandas.tempos_s)
        print(round(pico[0]))
    """)
    r = subprocess.run(
        [sys.executable, "-c", codigo, str(tmp_path / "1h.bin")], capture_output=True, text=True, check=False
    )
    (tmp_path / "1h.bin").unlink(missing_ok=True)
    assert r.returncode == 0, r.stderr[-2_000:]
    assert int(r.stdout) < 1_000, f"pico de {r.stdout.strip()} MB"
