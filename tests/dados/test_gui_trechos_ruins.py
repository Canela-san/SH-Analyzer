"""As contas das vistas com trechos marcados como ruins (DAD-02): as que somam janelas os pulam, e as de um segmento só
usam a maior parte boa. Cada uma contra a conta direta nas amostras boas."""

import math
from dataclasses import replace

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from sh_analyzer_gui.dados import analises as an
from sh_analyzer_gui.dados import bancada
from sh_analyzer_gui.dados import espectros as esp
from sh_analyzer_gui.dados import instrumento as ins
from sh_analyzer_gui.dados import qualidade as q
from sh_analyzer_gui.dados.cadeia import Cadeia, Filtro
from sh_analyzer_gui.dados.materializacao import contexto_do_canal
from supraharmonicos import api

FS = 100_000
N = 6 * FS
DEFEITO = (250_000, 275_000)  # de 2,5 a 2,75 s: o conector solto


@pytest.fixture(scope="module")
def captura(tmp_path_factory):
    t = np.arange(N) / FS
    v = 5 * np.sin(2 * np.pi * 60 * t) + 0.05 * np.sin(2 * np.pi * 5_000 * t)
    v[DEFEITO[0] : DEFEITO[1]] = 0.0
    v[DEFEITO[0] + 5_000 : DEFEITO[0] + 5_100] = 10.5  # e uma saturação lá dentro
    caminho = escrever_bin(tmp_path_factory.mktemp("ruins") / "r.bin", [v, v / 2], fs_total=2 * FS, versao=9)
    return api.abrir_captura(caminho)


def trecho(captura, cadeia=None, ruins=(DEFEITO,), **campos):
    c = captura.canais[0]
    inteiro = esp.TrechoDoTraco(
        captura, c.numero, cadeia or Cadeia(), contexto_do_canal(c, captura=captura), 0, len(c.amostras), ruins=ruins
    )
    return replace(inteiro, **campos)


def boas(captura) -> np.ndarray:
    v = api.sinal_do_canal(captura, captura.canais[0].numero)
    return np.concatenate([v[: DEFEITO[0]], v[DEFEITO[1] :]])


def test_as_partes_do_trecho(captura):
    t = trecho(captura, inicio=100_000, fim=260_000)
    assert t.ruins_dentro == ((150_000, 160_000),)
    assert [(p.inicio, p.fim) for p in t.partes_boas()] == [(100_000, 250_000)]
    t = trecho(captura)
    assert [(p.inicio, p.fim) for p in t.partes_boas()] == [(0, 250_000), (275_000, N)]
    assert (t.maior_parte_boa().inicio, t.maior_parte_boa().fim) == (275_000, N)
    inteiro = trecho(captura, fim=100_000)
    assert inteiro.partes_boas() == [inteiro] and inteiro.maior_parte_boa() is inteiro
    with pytest.raises(api.ErroSHAN, match="ruim"):
        trecho(captura, inicio=255_000, fim=260_000).maior_parte_boa()


@pytest.mark.parametrize("cadeia", (None, Cadeia((Filtro("passa_baixas", (20_000.0,), 2),))))
def test_as_estatisticas_so_das_amostras_boas(captura, cadeia):
    r = an.histograma_e_estatisticas(trecho(captura, cadeia))
    if cadeia is None:
        x = boas(captura)
    else:
        x = np.concatenate([an.valores_do_trecho(p) for p in trecho(captura, cadeia).partes_boas()])
    e = r.estatisticas
    assert (e.n, r.histograma.total) == (len(x), len(x))
    assert e.rms == pytest.approx(math.sqrt(np.mean(x**2)), rel=1e-9) and e.maximo == pytest.approx(x.max())
    assert e.percentis[95.0] == pytest.approx(np.percentile(x, 95), rel=1e-6)
    if cadeia is None:
        assert r.histograma.saturadas_alto == 0
        assert an.histograma_e_estatisticas(trecho(captura, ruins=())).histograma.saturadas_alto == 100


def test_o_espectro_pula_ou_usa_a_maior_parte_boa(captura):
    t = trecho(captura)
    welch = esp.OpcoesDoEspectro(metodo="welch", resolucao_hz=200.0).parametros
    com, sem = esp.espectro_do_trecho(t, welch), esp.espectro_do_trecho(replace(t, ruins=()), welch)
    assert com.n_segmentos < sem.n_segmentos
    tom = np.argmin(np.abs(com.freqs_hz - 5_000))
    assert 10 ** (com.db[tom] / 20) == pytest.approx(0.05, rel=2e-3)
    assert sem.db[tom] < com.db[tom] - 0.1  # com o defeito na média, o tom aparece menor

    fft = esp.OpcoesDoEspectro().parametros
    com = esp.espectro_do_trecho(t, fft)
    direto = esp.espectro_do_trecho(trecho(captura, inicio=275_000, ruins=()), fft)
    np.testing.assert_array_equal(com.db, direto.db)
    assert "ruim" in com.avisos[-1].texto and "2.75" in com.avisos[-1].texto
    h = esp.harmonicos_do_trecho(t, api.ParametrosHarmonicos())
    assert h.tabela.thd_pct < 0.1 and "ruim" in h.avisos[-1].texto


def test_o_espectrograma_e_as_bandas_deixam_o_vazio(captura):
    t = trecho(captura)
    e = esp.espectrograma_do_trecho(t, esp.OpcoesDoEspectrograma(resolucao_hz=100.0).parametros)
    vazias = np.isnan(e.db).all(axis=1)
    dentro = (e.tempos_s > 2.52) & (e.tempos_s < 2.73)
    assert vazias[dentro].all() and not vazias[(e.tempos_s < 2.45) | (e.tempos_s > 2.8)].any()
    for sincronizar in (False, True):
        b = esp.bandas_do_trecho(t, api.ParametrosBandasIEC(sincronizar=sincronizar)).bandas
        fins = b.tempos_s + b.duracao_janela_s
        tocam = (b.tempos_s < DEFEITO[1] / FS) & (fins > DEFEITO[0] / FS)  # sincronizadas, o salto já as descarta
        np.testing.assert_array_equal(np.isnan(b.niveis[:, 0]), tocam)
        k = np.argmin(np.abs(b.centros_hz - 5_000))
        assert b.estatisticas()["minimo"][k] + b.estatisticas()["minimo"][k - 1] > 0.05 / math.sqrt(2) * 0.9


def test_a_qualidade_e_os_eventos_nao_veem_o_defeito(captura):
    com, sem = q.indices(trecho(captura)), q.indices(trecho(captura, ruins=()))
    ruins = np.isnan(com.valores["rms"])
    assert 2 <= ruins.sum() <= 3 and np.isnan(com.valores["thd"][ruins]).all()
    for nome, valores in com.valores.items():
        np.testing.assert_array_equal(valores[~ruins], sem.valores[nome][~ruins])
    assert com.estatisticas["rms"].minimo == pytest.approx(5 / math.sqrt(2), rel=2e-3)
    assert sem.estatisticas["rms"].minimo < 3
    tipos = {e.tipo for e in q.eventos(trecho(captura, ruins=()))}
    assert {"interrupcao", "saturacao", "descontinuidade"} <= tipos
    assert q.eventos(trecho(captura), indices_prontos=com) == []


def test_as_metricas_e_o_instrumento(captura):
    m = bancada.medir(trecho(captura))
    assert m.inicio == 275_000 and m.saturacao == 0 and "ruim" in m.avisos[0]
    antes, depois = 0.002, 0.018
    com = ins.disparos_do_trecho(trecho(captura), 0.0, "subindo", 0.5, antes, depois)
    sem = ins.disparos_do_trecho(trecho(captura, ruins=()), 0.0, "subindo", 0.5, antes, depois)
    a, b = sem.instantes - antes * FS, sem.instantes + depois * FS
    esperado = sem.instantes[(b < DEFEITO[0]) | (a >= DEFEITO[1])]
    np.testing.assert_allclose(com.instantes, esperado)
    np.testing.assert_allclose(ins.sem_os_ruins(sem, trecho(captura), antes, depois).instantes, esperado)


def test_tudo_ruim_diz_o_porque(captura):
    t = trecho(captura, ruins=((0, N),))
    for conta in (
        an.histograma_e_estatisticas,
        bancada.medir,
        lambda t: esp.espectro_do_trecho(t, esp.OpcoesDoEspectro().parametros),
        lambda t: esp.harmonicos_do_trecho(t, api.ParametrosHarmonicos()),
        q.indices,
    ):
        with pytest.raises(api.ErroSHAN, match="rui"):
            conta(t)
