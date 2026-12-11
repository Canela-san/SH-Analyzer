"""O gerador de sinais sintéticos (CIE-07): cada componente com o valor pedido, as mesmas amostras em qualquer trecho, o
conversor e a gravação que abre como captura."""

import math
from typing import Any

import numpy as np
import pytest
from supraharmonicos import api
from supraharmonicos.erros import Cancelado, ErroSHAN
from supraharmonicos.sinteticos import (
    BLOCO_DO_RUIDO,
    MODELOS,
    Afundamento,
    BandaDeRuido,
    CanalSintetico,
    Conversor,
    Harmonico,
    SinalSintetico,
    Tom,
    Transitorio,
    gravar,
    receitas_de,
)

FS = 100_000.0
COMPLETO = SinalSintetico(
    taxa_hz=FS,
    harmonicos=(Harmonico(3, 5.0, 30.0),),
    tons=(Tom(9_000, 0.5, am_hz=120, am_pct=80), Tom(20_000, 0.2, ate_hz=30_000)),
    bandas=(BandaDeRuido(10_000, 12_000, 0.3),),
    ruido_rms=0.1,
    afundamentos=(Afundamento(0.3, 0.1, 50.0),),
    transitorios=(Transitorio(0.6, 0.001, 5_000, 80.0),),
    semente=7,
)


def test_um_trecho_tem_as_mesmas_amostras_do_sinal_inteiro():
    inteiro = COMPLETO[:]
    assert len(inteiro) == len(COMPLETO) == FS
    for a, b in ((0, 10), (BLOCO_DO_RUIDO - 5, BLOCO_DO_RUIDO + 5), (70_001, 99_999)):
        np.testing.assert_allclose(COMPLETO[a:b], inteiro[a:b], rtol=0, atol=1e-9)
    outra = SinalSintetico.de_dict(COMPLETO.para_dict() | {"semente": 8})[:]
    assert np.std(outra - inteiro) == pytest.approx(math.sqrt(2) * math.hypot(0.1, 0.3), rel=0.03)


def test_cada_componente_tem_o_valor_pedido():
    s = SinalSintetico(taxa_hz=FS, harmonicos=(Harmonico(3, 5.0, 30.0), Harmonico(5, 2.0)), media=3.0)
    tabela = api.harmonicos(s[:], FS).tabela
    assert tabela.f0_hz == pytest.approx(60.0, abs=1e-4)
    h1, _h2, h3 = tabela.harmonicos[:3]
    assert h1.rms == pytest.approx(127.0, rel=1e-5) and h3.pct_fundamental == pytest.approx(5.0, rel=1e-3)
    assert np.mean(s[:]) == pytest.approx(3.0, abs=1e-9)
    am = SinalSintetico(taxa_hz=FS, rms=0.0, tons=(Tom(9_000, 0.5, am_hz=120, am_pct=80),))[:]
    e = api.espectro(am, FS, api.ParametrosEspectro("fft", sincronizar=False, janela="hann"))
    niveis = e.niveis("rms")
    assert niveis[9_000] == pytest.approx(0.5, rel=1e-6) and niveis[9_120] == pytest.approx(0.2, rel=1e-6)


def test_o_ruido_e_as_bandas_tem_o_rms_pedido_no_lugar_certo():
    s = SinalSintetico(taxa_hz=FS, duracao_s=4.0, rms=0.0, ruido_rms=0.1, bandas=(BandaDeRuido(10_000, 12_000, 0.3),))
    x = s[:]
    assert np.std(x) == pytest.approx(math.hypot(0.1, 0.3), rel=0.01)
    potencia = np.abs(np.fft.rfft(x)) ** 2 * 2 / len(x) ** 2
    f = np.fft.rfftfreq(len(x), 1 / FS)
    na_banda = math.sqrt(potencia[(f > 9_900) & (f < 12_100)].sum())
    assert na_banda == pytest.approx(math.hypot(0.3, 0.1 * math.sqrt(2_200 / 50_000)), rel=0.02)
    assert math.sqrt(potencia[(f > 20_000)].sum()) == pytest.approx(0.1 * math.sqrt(30 / 50), rel=0.02)


def test_os_eventos_e_a_varredura():
    s = SinalSintetico(
        taxa_hz=FS, afundamentos=(Afundamento(0.5, 0.2, 60.0),), transitorios=(Transitorio(0.9, 1e-3, 5e3, 80.0),)
    )
    x = s[:]
    ciclo = round(FS / 60)
    assert np.std(x[60_000 : 60_000 + 3 * ciclo]) == pytest.approx(0.6 * 127.0, rel=2e-3)
    assert np.std(x[20_000 : 20_000 + 3 * ciclo]) == pytest.approx(127.0, rel=2e-3)
    sem = SinalSintetico(taxa_hz=FS, afundamentos=s.afundamentos)[:]
    extra = x - sem
    assert not extra[:90_000].any() and np.abs(extra).max() == pytest.approx(80.0 * math.exp(-0.05), rel=0.02)
    chirp = Tom(20_000, 1.0, ate_hz=30_000)
    varre = SinalSintetico(taxa_hz=FS, rms=0.0, tons=(chirp,))
    fase = np.unwrap(
        np.angle(np.fft.ifft(np.where(np.arange(len(varre)) < len(varre) // 2, 2, 0) * np.fft.fft(varre[:])))
    )
    meio = slice(40_000, 60_000)
    instantanea = np.diff(fase)[meio] * FS / (2 * np.pi)
    np.testing.assert_allclose(
        instantanea, varre.frequencia_do_tom(chirp, np.arange(*meio.indices(len(varre))) / FS), rtol=2e-3
    )


# ------------------------------------------------------------------ o conversor e a gravação


def test_o_conversor_tem_o_ruido_do_datasheet_satura_e_arredonda():
    c = Conversor(20.48, ganho=19.357)
    silencio = np.zeros(200_000)
    codigos = c.codigos(silencio, np.random.default_rng(0).standard_normal(len(silencio)))
    # A SNR mínima de 90 dB em ±10,24 V: 229 µV RMS no pino, 0,73 LSB.
    assert np.std(codigos) == pytest.approx(20.48 / (2 * math.sqrt(2)) * 10 ** (-90 / 20) / (20.48 / 65536), rel=0.01)
    assert c.codigos(np.array([1e3, -1e3])).tolist() == [32767, -32768]
    assert Conversor(5.12, com_ruido=False).codigos(np.array([1.0])).tolist() == [12800]
    with pytest.raises(ErroSHAN, match="não tem a faixa"):
        Conversor(10.0)


@pytest.mark.parametrize("conversor", [None, Conversor(20.48, ganho=20.0)])
def test_a_captura_gravada_abre_com_os_valores_e_a_receita(tmp_path, conversor):
    corrente = SinalSintetico.de_dict(COMPLETO.para_dict() | {"rms": 10.0})
    canais = [CanalSintetico("Tensão", COMPLETO, "V", conversor), CanalSintetico("Corrente", corrente, "A", conversor)]
    visto = []
    captura = api.abrir_captura(gravar(canais, tmp_path / "s.h5", progresso=visto.append))
    assert [c.unidade for c in captura.canais] == ["V", "A"] and captura.canal(0).taxa_hz == FS
    passo = captura.canal(0).escala
    erro = api.sinal_do_canal(captura, 0) - COMPLETO[:]
    assert np.abs(erro).max() <= passo / 2 * 1.001 if conversor is None else np.std(erro) < passo
    assert receitas_de(captura.hdf5.importado_de) == (COMPLETO, corrente) and visto
    assert receitas_de("osciloscópio") == receitas_de(None) == ()


def test_o_que_nao_serve_diz_o_motivo(tmp_path):
    recusados: tuple[tuple[dict[str, Any], str], ...] = (
        (dict(tons=(Tom(60_000, 1.0),)), "Nyquist"),
        (dict(duracao_s=0.0), "duração"),
        (dict(duracao_s=1e-6), "2 amostras"),
    )
    for errado, motivo in recusados:
        with pytest.raises(ErroSHAN, match=motivo):
            SinalSintetico(taxa_hz=FS, **errado)
    partes: tuple[tuple[Any, tuple], ...] = (
        (Harmonico, (1, 5.0)),
        (Tom, (0.0, 1.0)),
        (BandaDeRuido, (5e3, 4e3, 1.0)),
        (Afundamento, (0.1, 0.0)),
    )
    for parte, args in partes:
        with pytest.raises(ErroSHAN):
            parte(*args)
    with pytest.raises(ErroSHAN, match="não serve"):
        SinalSintetico.de_dict({"tensao": 3})
    outra = SinalSintetico(taxa_hz=FS / 2)
    with pytest.raises(ErroSHAN, match="mesma taxa"):
        gravar([CanalSintetico("a", COMPLETO), CanalSintetico("b", outra)], tmp_path / "x.h5")
    with pytest.raises(ErroSHAN, match="ou nenhum"):
        gravar([CanalSintetico("a", COMPLETO), CanalSintetico("b", COMPLETO, "V", Conversor())], tmp_path / "x.h5")
    with pytest.raises(Cancelado):
        gravar([CanalSintetico("a", COMPLETO, "V", Conversor())], tmp_path / "x.h5", cancelado=lambda: True)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("nome", sorted(MODELOS))
def test_os_modelos_prontos_geram(nome):
    s = MODELOS[nome]
    assert len(s.valores(0, 1000)) == 1000 and SinalSintetico.de_dict(s.para_dict()) == s
