"""Os métodos espectrais avançados (CIE-04), cada um contra uma resposta conhecida: o multitaper e o zoom como métodos do
espectro; a DFT interpolada, o Goertzel, o ESPRIT e o MUSIC como medidas dos tons."""

import math
from typing import Any

import numpy as np
import pytest
from supraharmonicos import api, tons
from supraharmonicos.erros import Cancelado, ErroSHAN
from supraharmonicos.sinteticos import Harmonico, SinalSintetico, Tom

FS = 200_000.0
REDE: dict[str, Any] = dict(taxa_hz=FS, harmonicos=(Harmonico(3, 5.0), Harmonico(5, 3.0)), ruido_rms=0.01)


def _medir(sinal, **parametros):
    return api.medir_tons(sinal, FS, api.ParametrosDosTons(**parametros)).tons


def _conferir(medidos, esperados, *, hz, rel, graus):
    assert len(medidos) == len(esperados)
    for m, e in zip(medidos, esperados, strict=True):
        assert m.frequencia_hz == pytest.approx(e.frequencia_hz, abs=hz)
        assert m.rms == pytest.approx(e.rms, rel=rel)
        assert m.fase_graus == pytest.approx(e.fase_graus, abs=graus)


# ------------------------------------------------------------------ o multitaper


def test_o_multitaper_le_o_nivel_de_um_tom_e_a_densidade_do_ruido():
    tom = SinalSintetico(taxa_hz=FS, rms=0.0, media=2.0, tons=(Tom(20_100, 0.5),))[:]
    p = api.ParametrosEspectro("multitaper", resolucao_hz=200.0)
    e = api.espectro(tom, FS, p)
    niveis = e.niveis("rms")
    # Meio bin fora do centro: a Hann leria 15 % a menos; o patamar do multitaper, 2,2 %.
    assert niveis[100] == pytest.approx(0.5 * 0.978, rel=4e-3)
    assert e.db[0] < -120  # o nível constante saiu
    ruido = SinalSintetico(taxa_hz=FS, rms=0.0, ruido_rms=0.1)[:]
    psd = api.espectro(ruido, FS, api.ParametrosEspectro("multitaper", modo="ruido", resolucao_hz=200.0))
    assert np.mean(psd.niveis("linear")[1:-1]) * FS / 2 == pytest.approx(0.01, rel=0.01)
    bandas = api.espectro(
        ruido, FS, api.ParametrosEspectro("multitaper", resolucao_hz=200.0, largura_bandas_hz=10_000.0)
    )
    assert np.mean(10 ** (bandas.db_bandas / 10)) == pytest.approx(0.01 / 10, rel=0.03)


def test_a_rede_nao_cobre_os_supraharmonicos_no_multitaper():
    """127 V de rede e um tom de 20 mV a 20 kHz, 76 dB abaixo: com pesos iguais, o vazamento da rede dava 0,24 V lá."""
    x = SinalSintetico(tons=(Tom(20_000, 0.02),), **REDE)[:]
    e = api.espectro(x, FS, api.ParametrosEspectro("multitaper", resolucao_hz=200.0))
    niveis = e.niveis("rms")
    assert niveis[100] == pytest.approx(0.02, rel=0.02)
    assert np.median(niveis[150:450]) < 1e-3
    welch = api.espectro(x, FS, api.ParametrosEspectro("welch", resolucao_hz=200.0))
    assert np.median(e.niveis("rms")[150:450]) < 1.6 * np.median(welch.niveis("rms")[150:450])


def test_num_trecho_curto_o_multitaper_varia_menos_que_o_welch():
    """20 ms de ruído a 200 Hz: o Welch tem 7 segmentos sobrepostos; o multitaper, 4 × 7 médias independentes."""
    ruido = SinalSintetico(taxa_hz=FS, duracao_s=0.02, rms=0.0, ruido_rms=0.1)[:]
    desvio = {}
    for metodo in ("welch", "multitaper"):
        e = api.espectro(ruido, FS, api.ParametrosEspectro(metodo, modo="ruido", resolucao_hz=200.0))
        linear = e.niveis("linear")[2:-2]
        desvio[metodo] = np.std(linear) / np.mean(linear)
    assert desvio["multitaper"] == pytest.approx(1 / math.sqrt(4 * 7), rel=0.15)
    assert desvio["multitaper"] < 0.6 * desvio["welch"]


def test_o_multitaper_pula_os_trechos_ruins_e_diz_o_que_nao_da():
    x = SinalSintetico(taxa_hz=FS, duracao_s=0.1, rms=0.0, tons=(Tom(20_000, 0.5),))[:]
    x[5_000:6_000] = 1e3
    p = api.ParametrosEspectro("multitaper", resolucao_hz=200.0)
    e = api.espectro(x, FS, p, ignorar=((5_000, 6_000),))
    assert e.n_segmentos == 19 and e.niveis("rms")[100] == pytest.approx(0.5, rel=1e-3)
    with pytest.raises(ErroSHAN, match="trecho maior"):
        api.espectro(x[:500], FS, p)
    with pytest.raises(ErroSHAN, match="NW"):
        api.espectro(x, FS, api.ParametrosEspectro("multitaper", nw=0.5))
    with pytest.raises(Cancelado):
        api.espectro(x, FS, p, cancelado=lambda: True)


# ------------------------------------------------------------------ o zoom


def test_o_zoom_e_a_curva_que_a_fft_amostra():
    x = SinalSintetico(tons=(Tom(20_000.9, 0.5),), duracao_s=0.5, **REDE)[:]
    fft = api.espectro(x, FS, api.ParametrosEspectro("fft", sincronizar=False))
    zoom = api.espectro(x, FS, api.ParametrosEspectro("zoom", faixa_hz=(19_900.0, 20_100.0)))
    assert len(zoom.freqs_hz) == 4096 and zoom.freqs_hz[0] == 19_900 and zoom.freqs_hz[-1] == 20_100
    dentro = (fft.freqs_hz >= 19_900) & (fft.freqs_hz <= 20_100)
    nos_bins = np.interp(fft.freqs_hz[dentro], zoom.freqs_hz, zoom.niveis("rms"))
    np.testing.assert_allclose(nos_bins, fft.niveis("rms")[dentro], atol=5e-4)
    pico = int(np.argmax(zoom.db))
    assert zoom.freqs_hz[pico] == pytest.approx(20_000.9, abs=0.03)
    assert zoom.niveis("rms")[pico] == pytest.approx(0.5, rel=1e-3)  # a FFT, entre os bins, lê 12 % a menos
    assert fft.niveis("rms").max() > 100 and fft.niveis("rms")[9_000:12_000].max() < 0.45


def test_o_zoom_no_modo_ruido_e_o_que_ele_recusa():
    x = SinalSintetico(taxa_hz=FS, rms=0.0, ruido_rms=0.1)[:]
    e = api.espectro(x, FS, api.ParametrosEspectro("zoom", modo="ruido", faixa_hz=(10_000.0, 12_000.0)))
    assert np.mean(e.niveis("linear")) * FS / 2 == pytest.approx(0.01, rel=0.1)
    recusados: tuple[dict[str, Any], ...] = (
        dict(),
        dict(faixa_hz=(5e3, 4e3)),
        dict(faixa_hz=(5e3, 2e5)),
        dict(faixa_hz=(0, 1e3), largura_bandas_hz=9.0),
    )
    for errados in recusados:
        with pytest.raises(ErroSHAN, match="zoom"):
            api.espectro(x, FS, api.ParametrosEspectro("zoom", **errados))


def test_a_incerteza_do_nivel_vale_para_os_dois():
    """O bin do multitaper (um patamar) e o ponto do zoom perdem quase nada: o orçamento diz isso, e cobre o erro."""
    from supraharmonicos.incerteza import ADS8688, CadeiaDeMedida, NiveisDoEspectro, sem_sensor

    x = SinalSintetico(tons=(Tom(20_050, 0.5),), duracao_s=0.5, **REDE)[:]
    medida = CadeiaDeMedida(ADS8688, 20.48, 20.0, FS, sem_sensor)
    for p in (
        api.ParametrosEspectro("multitaper", resolucao_hz=200.0),
        api.ParametrosEspectro("zoom", faixa_hz=(19_000.0, 21_000.0)),
    ):
        niveis = NiveisDoEspectro(medida, api.espectro(x, FS, p))
        o = niveis.no_bin(20_050.0)
        escalonamento = next(c for c in o.componentes if c.nome == "escalonamento da janela")
        assert escalonamento.u / o.valor < 0.014 and abs(o.valor - 0.5) < 3 * o.u


# ------------------------------------------------------------------ os tons


def test_a_dft_interpolada_acerta_a_frequencia_o_nivel_e_a_fase():
    esperados = (Tom(20_000.3, 0.5, 30.0), Tom(20_045.7, 0.05, -70.0), Tom(31_234.56, 0.01, 10.0))
    x = SinalSintetico(tons=esperados, **REDE)[:]
    _conferir(_medir(x, faixa_hz=(19_000.0, 35_000.0)), esperados, hz=3e-3, rel=5e-3, graus=1.0)
    assert len(_medir(x, faixa_hz=(19_000.0, 35_000.0), quantos=1)) == 1
    with pytest.raises(ErroSHAN, match="8 bins"):
        _medir(x, faixa_hz=(20_000.0, 20_004.0))


def test_a_incerteza_de_um_tom_cobre_o_erro_do_ruido():
    from supraharmonicos.incerteza import ADS8688, CadeiaDeMedida, sem_sensor

    erros, u = [], []
    medida = CadeiaDeMedida(ADS8688, 5.12, 1.0, FS, sem_sensor)
    for semente in range(60):
        x = SinalSintetico(
            taxa_hz=FS, duracao_s=0.1, rms=0.0, tons=(Tom(20_002.5, 0.05),), ruido_rms=0.1, semente=semente
        )[:]
        m = api.medir_tons(x, FS, api.ParametrosDosTons(faixa_hz=(19_000.0, 21_000.0), quantos=1))
        (tom,) = m.tons
        frequencia, nivel = medida.do_tom_ajustado(tom.frequencia_hz, tom.rms, 0.1, m.pisos_rms[0], m.maior)
        erros.append((tom.frequencia_hz - 20_002.5, tom.rms - 0.05))
        u.append([next(c.u for c in o.componentes if c.nome == "ruído no bin") for o in (frequencia, nivel)])
    np.testing.assert_allclose(np.std(erros, axis=0), np.mean(u, axis=0), rtol=0.25)


def test_os_lobulos_de_um_tom_forte_nao_viram_tons():
    x = SinalSintetico(taxa_hz=FS, rms=0.0, tons=(Tom(20_000.5, 1.0),))[:]  # sem ruído: só os lóbulos da Hann em volta
    assert len(_medir(x, faixa_hz=(19_000.0, 21_000.0))) == 1


def test_o_goertzel_mede_qualquer_frequencia_em_blocos(monkeypatch):
    x = SinalSintetico(tons=(Tom(20_000.3, 0.5, 30.0),), media=1.0, **REDE)[:]
    visto = []
    inteiro = tons.goertzel(x, FS, [60.0, 20_000.3])
    monkeypatch.setattr(tons, "BLOCO", 7_001)
    aos_pedacos = tons.goertzel(x, FS, [60.0, 20_000.3], progresso=visto.append)
    _conferir(aos_pedacos, (Tom(60.0, 127.0, 0.0), Tom(20_000.3, 0.5, 30.0)), hz=0, rel=1e-3, graus=0.1)
    assert aos_pedacos[1].rms == pytest.approx(inteiro[1].rms, rel=1e-9) and len(visto) > 20
    with pytest.raises(ErroSHAN, match="ao menos uma"):
        _medir(x, metodo="goertzel")
    with pytest.raises(Cancelado):
        tons.goertzel(x, FS, [60.0], cancelado=lambda: True)


@pytest.mark.parametrize("metodo", ["esprit", "music"])
@pytest.mark.parametrize("quantos", [None, 2])
def test_os_subespacos_separam_tons_mais_proximos_que_a_fft(metodo, quantos):
    """Dois tons a 3 Hz num trecho de 0,2 s: a Hann só separa a partir de ~15 Hz."""
    esperados = (Tom(20_000.0, 0.5, 30.0), Tom(20_003.0, 0.4, -70.0))
    x = SinalSintetico(tons=esperados, duracao_s=0.2, **REDE)[:]
    assert len(_medir(x, faixa_hz=(19_500.0, 20_500.0))) == 1
    achados = api.medir_tons(x, FS, api.ParametrosDosTons(metodo, (19_500.0, 20_500.0), quantos))
    _conferir(achados.tons, esperados, hz=0.05, rel=0.02, graus=2.0)
    if metodo == "music":
        assert achados.grade_hz is not None and achados.pseudoespectro_db is not None
        assert achados.grade_hz[0] >= 19_500 and achados.grade_hz[-1] <= 20_500
        assert achados.grade_hz[int(np.argmax(achados.pseudoespectro_db))] == pytest.approx(20_001.5, abs=2.0)


@pytest.mark.parametrize("metodo", ["interpolada", "esprit", "music"])
def test_so_o_ruido_nao_da_tom_nenhum(metodo):
    for semente in range(10):
        x = SinalSintetico(taxa_hz=FS, duracao_s=0.2, harmonicos=(Harmonico(3, 5.0),), ruido_rms=0.01, semente=semente)[
            :
        ]
        assert not _medir(x, metodo=metodo, faixa_hz=(19_500.0, 20_500.0)), semente


def test_o_que_os_tons_recusam():
    x = np.zeros(20_000)
    for errados, motivo in (
        (dict(metodo="fft"), "desconhecido"),
        (dict(), "faixa dos tons"),
        (dict(faixa_hz=(1e3, 2e3), quantos=0), "número de tons"),
        (dict(metodo="goertzel", frequencias_hz=(2e5,)), "Nyquist"),
        (dict(metodo="esprit", faixa_hz=(1e3, 1.05e3)), "estreita demais"),
    ):
        with pytest.raises(ErroSHAN, match=motivo):
            _medir(x, **errados)
