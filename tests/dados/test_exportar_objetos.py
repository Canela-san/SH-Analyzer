"""Os objetos livres nas saídas (docs/plan-v1.5.md, FIG-02 e FIG-03): a sangria, o EPS sem transparência, o pgfplots, o
pacote reproduzível e o verificador. Sem Qt."""

import io
import json
import re
from typing import Any

import h5py
import numpy as np
import pytest
from PIL import Image
from sh_analyzer_gui.dados import desenho_da_figura as dd
from sh_analyzer_gui.dados import exportar_figura as ex
from sh_analyzer_gui.dados import pgfplots, verificador
from sh_analyzer_gui.dados.desenho.objetos import sem_transparencia
from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao
from sh_analyzer_gui.dados.figura import Figura, Painel
from sh_analyzer_gui.dados.objetos_da_pagina import Objeto, Trecho, novo
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista
from test_gui_exportar_figura import PROVENIENCIA
from test_gui_pacote import _empacotar, _refazer, _rgb, guardar_se_mudou

VISTAS = {"v": _vista("v", TENSAO, CORRENTE, sobrepor=True)}


def banner(pasta, **campos: Any) -> Figura:
    """Uma página com um pouco de tudo: o fundo, o degradê, a sombra, a imagem cortada, os textos e a legenda solta."""
    rng = np.random.default_rng(1)
    Image.fromarray(rng.integers(0, 255, (60, 80, 3), dtype=np.uint8), "RGB").save(pasta / "foto.png")
    objetos = (
        Objeto("cab", "retangulo", 0.0, 0.0, 88.0, 14.0, fundo="#0f2747", fundo2="#1b5e8c", espessura_pt=0.0),
        novo("texto", "tit", 4.0, 3.0, trechos=(Trecho("Um "), Trecho("título", negrito=True)), cor_do_texto="#ffffff"),
        Objeto("cartao", "retangulo", 60.0, 20.0, 22.0, 12.0, fundo="#ffffff", raio_mm=2.0, sombra=True),
        novo(
            "imagem",
            "foto",
            62.0,
            60.0,
            arquivo=str(pasta / "foto.png"),
            largura=16.0,
            altura=12.0,
            corte=(0.1, 0.0, 0.2, 0.1),
            giro=10.0,
        ),  # fmt: skip
        novo("balao", "nota", 58.0, 40.0, alvo=(40.0, 60.0), trechos=(Trecho("5 % de $V_{ef}$"),)),
        novo("legenda", "leg", 4.0, 82.0),
        novo("qr", "qr", 30.0, 78.0, largura=14.0, trechos=(Trecho("https://github.com/Canela-san/SH-Analyzer"),)),
    )
    paineis = (Painel("p", vista="v", caixa=(0.15, 0.25, 0.45, 0.45), legenda="nenhuma"),)
    campos = {"altura_mm": 100.0, "fundo": "#f4f6fa", "livre": True, **campos}
    return Figura("b", "Banner", "ieee_1", paineis=paineis, objetos=objetos, **campos)


def _exportar(figura, formato, **opcoes) -> bytes:
    return ex.em_bytes(figura, VISTAS, Dados(5_000), OpcoesDeExportacao(formato, **opcoes))


def test_a_sangria_aumenta_a_pagina_e_pinta_ate_a_borda(tmp_path):
    figura = banner(tmp_path, sangria_mm=3.0)
    sem, com = (Image.open(io.BytesIO(_exportar(figura, "png", dpi=150, sangria=s))) for s in (False, True))
    assert sem.size == (round(88 / 25.4 * 150), round(100 / 25.4 * 150))
    assert com.size == pytest.approx((94 / 25.4 * 150, 106 / 25.4 * 150), abs=1.5)
    assert com.getpixel((1, 1)) == (0xF4, 0xF6, 0xFA)  # o fundo passa da página
    caixa = re.search(rb"/MediaBox \[([^\]]+)\]", _exportar(figura, "pdf", sangria=True))
    assert caixa is not None
    _x, _y, largura, altura = (float(v) for v in caixa.group(1).split())
    assert (largura, altura) == pytest.approx((94 / 25.4 * 72, 106 / 25.4 * 72), abs=0.5)


def test_o_eps_nao_tem_transparencia_e_a_pagina_volta_como_era(tmp_path):
    figura = banner(tmp_path)
    pagina = dd.desenhar(figura, VISTAS, Dados(5_000), dpi=80)
    antes = pagina.pixels()
    with dd.no_estilo(pagina.rc), sem_transparencia(pagina, figura):
        cores = [a.get_facecolor() for a in pagina.objetos["cartao"].artistas]
        assert all(c[3] in (0.0, 1.0) for c in cores)
        assert min(min(c[:3]) for c in cores if c[3]) > 0.6  # a sombra clara, e não um borrão preto
    assert np.array_equal(antes, pagina.pixels())
    assert _exportar(figura, "eps").startswith(b"%!PS")


def test_o_pgfplots_leva_os_objetos_na_ordem_das_camadas(tmp_path):
    figura = banner(tmp_path, ordem=("tit", "cab", "p", "cartao"))
    destino = tmp_path / "b.tex"
    ex.exportar(figura, VISTAS, Dados(5_000), destino, OpcoesDeExportacao("pgfplots"), proveniencia=PROVENIENCIA)
    codigo = destino.read_text(encoding="utf-8")
    assert codigo.index("% objeto tit") < codigo.index("% objeto cab") < codigo.index(r"\begin{axis}")
    assert codigo.index(r"\begin{axis}") < codigo.index("% objeto cartao")
    assert r"\bfseries" in codigo and "top color=" in codigo and r"5 \%" in codigo and "$V_{ef}$" in codigo
    imagens = list(pgfplots.pasta_dos_dados(destino).glob("*.png"))
    assert len(imagens) == 1 and imagens[0].name in codigo
    assert Image.open(imagens[0]).size == (56, 54)  # já cortada


def test_o_pacote_refaz_os_objetos_com_os_mesmos_pixels(tmp_path, monkeypatch, pytestconfig):
    import test_gui_pacote

    monkeypatch.setitem(test_gui_pacote.CASOS, "banner", lambda: (banner(tmp_path), VISTAS, Dados(20_000)))
    figura, pasta, nomes = _empacotar(tmp_path, "banner", dpi=200)
    assert f"{figura.nome}/formas_da_figura.py" in nomes
    resultado = _refazer(pasta)
    assert resultado.returncode == 0, resultado.stderr
    guardar_se_mudou(resultado, pasta, pytestconfig, "banner")
    assert np.array_equal(_rgb(pasta / "figura.png"), _rgb(pasta / "figura_refeita.png"))
    with h5py.File(pasta / "dados.h5") as f5:
        grupos: Any = f5["objetos"]
        textos = [json.loads(g["formas"][()].decode("utf-8")) for g in grupos.values()]
    assert str(tmp_path) not in json.dumps(textos)  # o caminho da imagem no computador não vai junto


def test_o_verificador_olha_os_objetos(tmp_path):
    figura = banner(tmp_path)
    figura = figura.com(
        objetos=figura.objetos
        + (
            novo("texto", "mini", 4.0, 95.0, tamanho_pt=4.0, trechos=(Trecho("miúdo"),)),
            novo("texto", "fora", 80.0, 50.0, trechos=(Trecho("um texto que sai da página"),)),
        )
    )
    pagina = dd.desenhar(figura, VISTAS, Dados(5_000), dpi=100)
    pagina.pixels()
    avisos = verificador.verificar(pagina, figura, ())
    letra = next(a for a in avisos if a.tipo == "letra" and "4 pt" in a.texto)
    assert letra.objeto == "mini"
    corrigida = verificador.corrigir(figura, letra)
    mini = corrigida.item("mini") if corrigida is not None else None
    assert isinstance(mini, Objeto) and mini.tamanho_pt == 8.0
    assert [a.objeto for a in avisos if a.tipo == "pagina"] == ["fora"]
    assert any(a.tipo == "raster" and a.objeto == "foto" for a in avisos)  # 56 pixels em 16 mm


def test_uma_palavra_de_estilos_misturados_nao_se_acusa_a_si_mesma():
    texto = novo("texto", "t", 5.0, 5.0, trechos=(Trecho("THD"), Trecho("I", posicao="sub", italico=True), Trecho("x")))
    figura = Figura("f", "F", objetos=(texto,))
    pagina = dd.desenhar(figura, VISTAS, Dados(5_000), dpi=100)
    pagina.pixels()
    assert [a for a in verificador.verificar(pagina, figura, ()) if a.tipo == "sobreposicao"] == []
