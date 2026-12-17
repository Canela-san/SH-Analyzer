"""A crista do espectrograma (CIE-05), contra emissões de frequência conhecida em cada instante."""

from dataclasses import replace

import numpy as np
import pytest
from supraharmonicos import api, cristas
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.sinteticos import Harmonico, SinalSintetico, Tom

FS = 200_000.0
REDE = SinalSintetico(taxa_hz=FS, duracao_s=2.0, harmonicos=(Harmonico(3, 5.0),), ruido_rms=0.02)


def _espectrograma(x, resolucao=200.0, colunas=400):
    return api.espectrograma(x, FS, api.ParametrosEspectrograma(resolucao_hz=resolucao, max_colunas=colunas))


def _com(*tons):
    return SinalSintetico(taxa_hz=FS, duracao_s=2.0, harmonicos=REDE.harmonicos, ruido_rms=0.02, tons=tons)


def test_a_crista_segue_uma_varredura():
    varre = Tom(30_000, 0.5, ate_hz=60_000)
    s = _com(varre)
    e = _espectrograma(s[:])
    c = api.seguir_crista(e, (25_000.0, 65_000.0))
    assert c.fracao_presente == 1.0
    erro = c.frequencia_hz - s.frequencia_do_tom(varre, c.tempos_s)
    assert np.abs(erro).max() < 60 and np.std(erro) < 25  # em bins de 200 Hz, com 75 Hz de varredura por coluna
    assert np.median(c.rms) == pytest.approx(0.5, rel=0.02)


def test_a_crista_segue_o_chaveamento_que_oscila_com_a_rede():
    """Um chaveamento em 16 kHz que anda ±1 kHz, duas vezes por segundo, com um tom parado e mais forte fora da faixa."""
    t = np.arange(int(2 * FS)) / FS
    certo = lambda t: 16_000 + 1_000 * np.sin(2 * np.pi * 2 * t)  # noqa: E731
    fase = 2 * np.pi * np.cumsum(certo(t)) / FS
    x = _com(Tom(20_000, 2.0))[:] + 0.3 * np.sin(fase)
    e = _espectrograma(x, resolucao=100.0)
    c = api.seguir_crista(e, (14_000.0, 18_000.0))
    assert np.abs(c.frequencia_hz - certo(c.tempos_s)).max() < 60


def test_uma_emissao_larga_tem_o_centro_e_o_rms_dela():
    """Um ruído de 2 kHz de largura que muda de lugar a cada meio segundo, como o chaveamento com espalhamento espectral."""
    from supraharmonicos.sinteticos import BandaDeRuido

    x = REDE[:].copy()
    centros = (70_000.0, 73_000.0, 69_000.0, 72_000.0)
    n = int(0.5 * FS)
    for k, f in enumerate(centros):
        banda = SinalSintetico(taxa_hz=FS, duracao_s=2.0, rms=0.0, bandas=(BandaDeRuido(f - 1_000, f + 1_000, 0.1),))
        x[k * n : (k + 1) * n] += banda[k * n : (k + 1) * n]
    c = api.seguir_crista(_espectrograma(x, colunas=100), (65_000.0, 78_000.0), largura_hz=2_400.0)
    certo = np.array(centros)[np.minimum((c.tempos_s / 0.5).astype(int), 3)]
    meio = np.abs(c.tempos_s % 0.5 - 0.25) < 0.22  # fora das trocas
    assert np.abs(c.frequencia_hz - certo)[meio].max() < 250 and c.presente.all()
    assert np.median(c.rms[meio]) == pytest.approx(0.1, rel=0.05)


def test_uma_falha_nao_quebra_o_caminho_e_fica_marcada():
    varre = Tom(30_000, 0.5, ate_hz=60_000)
    s = _com(varre)
    x = s[:]
    falha = slice(int(0.9 * FS), int(1.1 * FS))
    x[falha] = REDE[:][falha]  # a emissão some por 0,2 s
    e = _espectrograma(x)
    c = api.seguir_crista(e, (25_000.0, 65_000.0))
    assert 0.88 < c.fracao_presente < 0.92
    assert np.abs(c.frequencia_hz - s.frequencia_do_tom(varre, c.tempos_s)).max() < 80  # interpolada na falha
    e.db[50:60] = np.nan  # um trecho marcado como ruim
    c = api.seguir_crista(e, (25_000.0, 65_000.0))
    assert not c.presente[50:60].any() and c.presente[49] and c.presente[60]


def test_ignorar_o_parado_solta_o_caminho_das_linhas_fixas():
    """Uma linha fixa 10 dB mais forte que a varredura, na mesma faixa, como na tomada de uma casa."""
    varre = Tom(30_000, 0.1, ate_hz=60_000)
    s = _com(varre, Tom(45_000, 0.3))
    e = _espectrograma(s[:])
    presa = api.seguir_crista(e, (25_000.0, 65_000.0))
    assert np.median(np.abs(presa.frequencia_hz - 45_000)) < 50
    solta = api.seguir_crista(e, (25_000.0, 65_000.0), ignorar_o_parado=True)
    erro = np.abs(solta.frequencia_hz - s.frequencia_do_tom(varre, solta.tempos_s))
    assert np.percentile(erro, 95) < 100 and solta.fracao_presente > 0.95


def test_so_o_ruido_nao_e_uma_emissao():
    e = _espectrograma(REDE[:])
    c = api.seguir_crista(e, (25_000.0, 65_000.0))
    assert c.fracao_presente <= 0.01


def test_a_crista_gravada_abre_como_captura_em_hz(tmp_path):
    varre = Tom(30_000, 0.5, ate_hz=60_000)
    e = _espectrograma(_com(varre)[:])
    c = api.seguir_crista(e, (25_000.0, 65_000.0))
    captura = api.abrir_captura(cristas.gravar(c, tmp_path / "c.h5", de="Tensão"))
    frequencia, nivel = captura.canais
    assert (frequencia.unidade, nivel.unidade) == ("Hz", "V")
    assert (frequencia.nome, frequencia.nome_grandeza, nivel.nome) == ("frequência", "frequência", "RMS")
    assert frequencia.taxa_hz == pytest.approx(1 / np.diff(e.tempos_s)[0])
    np.testing.assert_allclose(api.sinal_do_canal(captura, 0)[:-1], c.frequencia_hz[:-1], atol=1.0)
    assert np.median(api.sinal_do_canal(captura, 1)) == pytest.approx(0.5, rel=0.05)
    assert "Tensão" in (captura.hdf5.importado_de or "")


def test_o_que_a_crista_recusa():
    e = _espectrograma(REDE[:])
    with pytest.raises(ErroSHAN, match="faixa mais larga"):
        api.seguir_crista(e, (25_000.0, 25_300.0))
    with pytest.raises(ErroSHAN, match="sem dados"):
        api.seguir_crista(replace(e, db=e.db * np.nan), (25_000.0, 35_000.0))
