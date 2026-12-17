"""As demonstrações do modo didático (CIE-08): as receitas, os arquivos e os links do guia."""

import re
from pathlib import Path

import numpy as np
import pytest
from sh_analyzer_gui.dados import demonstracoes as d

RAIZ = Path(__file__).resolve().parents[2]


def test_tres_demonstracoes_com_o_que_o_guia_ensina():
    assert set(d.TITULOS) == {"vazamento", "aliasing", "resolucao"}
    for demo_id in d.TITULOS:
        demo = d.demonstracao(demo_id)
        assert demo.id == demo_id and demo.capturas and demo.titulo and demo.espectro


def test_a_captura_lenta_do_aliasing_cai_sobre_a_onda_rapida():
    """As amostras a 20 kS/s são as da onda de 13 kHz nos mesmos instantes: o que a placa lenta veria."""
    from dataclasses import replace

    (_, rapida), (_, lenta) = d.demonstracao("aliasing").capturas
    rapida, lenta = replace(rapida, ruido_rms=0.0), replace(lenta, ruido_rms=0.0)  # o ruído de cada uma é outro
    passo = round(rapida.taxa_hz / lenta.taxa_hz)
    n = len(lenta)
    np.testing.assert_allclose(lenta.valores(0, n), rapida.valores(0, n * passo)[::passo], atol=1e-9)
    assert rapida.tons[0].frequencia_hz > lenta.taxa_hz / 2 > lenta.tons[0].frequencia_hz


def test_o_tom_do_vazamento_cai_entre_dois_bins():
    demo = d.demonstracao("vazamento")
    sinal = demo.capturas[0][1]
    bins = sinal.tons[0].frequencia_hz * sinal.duracao_s
    assert bins % 1 == pytest.approx(0.5)
    assert demo.espectro["janela"] == "retangular" and demo.espectro["metodo"] == "fft"


def test_os_dois_tons_da_resolucao_nao_se_separam_no_comeco():
    demo = d.demonstracao("resolucao")
    a, b = (t.frequencia_hz for t in demo.capturas[0][1].tons)
    assert abs(b - a) < float(str(demo.espectro["resolucao_hz"]))


def test_os_arquivos_sao_gerados_uma_vez_e_refeitos_se_a_receita_muda(tmp_path, monkeypatch):
    demo = d.demonstracao("aliasing")
    caminhos = d.gerar(demo, tmp_path, versao="teste")
    assert len({c.parent for c in caminhos}) == 1 and caminhos[0].parent.parent == tmp_path / "demonstracoes"
    assert caminhos[0].parent.name.startswith("aliasing-") and caminhos[0].name == "13 kHz a 400 kSps.h5"
    assert all(c.exists() and c.suffix == ".h5" for c in caminhos)
    antes = [c.stat().st_mtime_ns for c in caminhos]
    assert d.gerar(demo, tmp_path, versao="teste") == caminhos
    assert [c.stat().st_mtime_ns for c in caminhos] == antes
    from dataclasses import replace

    outra = replace(demo, capturas=((demo.capturas[0][0], replace(demo.capturas[0][1], semente=7)), demo.capturas[1]))
    assert d.gerar(outra, tmp_path, versao="teste")[0] != caminhos[0]


def test_o_link_do_guia(monkeypatch):
    assert d.id_do_link("sh-analyzer:demonstracao/vazamento") == "vazamento"
    assert d.id_do_link("sh-analyzer:demonstracao/nao-existe") is None
    assert d.id_do_link("https://example.com") is None
    assert d.link("aliasing") == "sh-analyzer:demonstracao/aliasing"


@pytest.mark.parametrize("guia", ["docs/gui-guide.md", "docs/gui-guide.en.md"])
def test_cada_demonstracao_tem_o_botao_no_guia(guia):
    texto = (RAIZ / guia).read_text(encoding="utf-8")
    links = re.findall(r"\]\((sh-analyzer:[^)]+)\)", texto)
    assert sorted(str(d.id_do_link(x)) for x in links) == sorted(d.TITULOS)
