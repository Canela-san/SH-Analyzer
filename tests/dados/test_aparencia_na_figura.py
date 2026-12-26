"""A figura herda a aparência do traço (docs/plan-v1.5.md, TRA-03): a espessura, o tracejado, a opacidade, o desenho, os
marcadores, o limite, o contorno, a ordem e o nome; o estilo do painel ainda ganha dela."""

from dataclasses import replace

import numpy as np
import pytest
from matplotlib.patches import Polygon
from matplotlib.text import Annotation
from sh_analyzer_gui.dados import desenho_da_figura as dd
from sh_analyzer_gui.dados.aparencia_do_traco import AparenciaDoTraco
from sh_analyzer_gui.dados.desenho.aparencia import partir_no_limite
from sh_analyzer_gui.dados.espectros import Desenho, Marcas
from sh_analyzer_gui.dados.figura import EstiloDoTraco, Figura, Inset, Painel
from sh_analyzer_gui.dados.pgfplots import codigo
from sh_analyzer_gui.dados.piramide import construir
from sh_analyzer_gui.dados.retoque import retocar
from test_gui_desenho_da_figura import CORRENTE, TAXA, TENSAO, Dados, _vista

PERTO, LONGE = (0.0, 0.0002), (0.0, 0.02)  # 80 amostras; 8 000


def _marcas(linha) -> np.ndarray:
    """Os índices dos pontos com marcador (sempre uma lista deles, nas curvas do aplicativo)."""
    return np.asarray(linha.get_markevery(), dtype=int)


class DadosVestidos(Dados):
    def tempo(self, vista, receita):
        return replace(super().tempo(vista, receita), aparencia=receita.aparencia)

    def espectros(self, vista):
        return [replace(s, aparencia=APARENCIA_DO_ESPECTRO) for s in super().espectros(vista)]


APARENCIA_DO_ESPECTRO = AparenciaDoTraco(espessura=2.0, traco="tracejado", contorno=True)


def _pagina(aparencia, janela=PERTO, estilo=None, outra=None, inset=None, **kw):
    receitas = [replace(TENSAO, aparencia=aparencia)]
    if outra is not None:
        receitas.append(replace(CORRENTE, canal=0, nome="V_B", faixa=0, aparencia=outra))
    painel = Painel("a", 0, 0, vista="v", inset=inset)
    if estilo is not None:
        painel = painel.com_estilo_do_traco("t0", estilo)
    figura = Figura("f", "F", "ieee_1", altura_mm=70.0, paineis=(painel,))
    dados = DadosVestidos(20_000, janela=janela)
    pagina = dd.desenhar(figura, {"v": _vista("v", *receitas, sobrepor=True)}, dados, dpi=150, exato=False, **kw)
    return pagina, figura, dados


def _linhas(pagina):
    """A linha do traço, a do contorno e a de cima do limite."""
    linhas = pagina.mpl.axes[0].lines
    return tuple(
        next((x for x in linhas if x.get_label() == nome), None) for nome in ("V_A", "_contorno", "_acima_do_limite")
    )


def test_a_aparencia_de_fabrica_nao_muda_um_pixel():
    com, _, _ = _pagina(AparenciaDoTraco(), LONGE)
    dados = Dados(20_000, janela=LONGE)
    figura = Figura("f", "F", "ieee_1", altura_mm=70.0, paineis=(Painel("a", 0, 0, vista="v"),))
    sem = dd.desenhar(figura, {"v": _vista("v", TENSAO, sobrepor=True)}, dados, dpi=150, exato=False)
    assert np.array_equal(com.pixels(), sem.pixels())
    assert len(com.mpl.axes[0].lines) == 1


def test_a_linha_leva_a_espessura_o_tracejado_a_opacidade_e_a_ordem():
    fina, _, _ = _pagina(AparenciaDoTraco())
    base = _linhas(fina)[0].get_linewidth()
    pagina, _, _ = _pagina(AparenciaDoTraco(espessura=3.0, traco="traco_ponto", opacidade=0.4, ordem=1))
    linha = _linhas(pagina)[0]
    assert linha.get_linewidth() == pytest.approx(3 * base)
    assert linha.get_linestyle() == "-." and linha.get_alpha() == 0.4 and linha.get_zorder() > 2
    # O estilo do painel ganha dela.
    pagina, _, _ = _pagina(
        AparenciaDoTraco(espessura=3.0, traco="tracejado"), estilo=EstiloDoTraco("#aa0000", 1.0, ":")
    )
    linha = _linhas(pagina)[0]
    assert (linha.get_linewidth(), linha.get_linestyle(), linha.get_color()) == (1.0, ":", "#aa0000")


def test_o_contorno_vai_por_baixo_da_linha_e_por_cima_dos_tracos_de_tras():
    pagina, _, _ = _pagina(AparenciaDoTraco(), outra=AparenciaDoTraco(contorno=True))
    linhas = pagina.mpl.axes[0].lines
    assert [x.get_label() for x in linhas] == ["V_A", "_contorno", "V_B"]
    assert linhas[1].get_linewidth() > linhas[2].get_linewidth()
    assert np.array_equal(linhas[1].get_xdata(), linhas[2].get_xdata())


@pytest.mark.parametrize(("desenho", "cada"), [("pontos", 1), ("linha_e_pontos", None), ("hastes", None)])
def test_os_marcadores_ficam_nas_amostras(desenho, cada):
    pagina, _, dados = _pagina(AparenciaDoTraco(desenho=desenho, marcador="losango", tamanho=4))
    linha = _linhas(pagina)[0]
    x, y = np.asarray(linha.get_xdata()), np.asarray(linha.get_ydata())
    marcas = _marcas(linha)
    amostras = (
        np.round(x[marcas] / 1e6 * TAXA).astype(int) if x[-1] > 1 else np.round(x[marcas] / 1e3 * TAXA).astype(int)
    )
    assert linha.get_marker() == "D" and len(marcas) > 3
    passo = np.unique(np.diff(amostras))
    assert len(passo) == 1 and np.all(amostras % passo[0] == 0) and (cada is None or passo[0] == cada)
    valores = dados.canais[0][amostras] * 0.1
    assert np.corrcoef(y[marcas], valores)[0, 1] > 1 - 1e-9
    if desenho == "hastes":
        assert np.count_nonzero(y == 0) >= len(y) // 3 and np.isnan(y[2::3]).all()


def test_de_longe_a_linha_com_pontos_marca_amostras_de_verdade():
    pagina, _, dados = _pagina(AparenciaDoTraco(desenho="linha_e_pontos", espacamento=40), LONGE)
    linha = _linhas(pagina)[0]
    x, y = np.asarray(linha.get_xdata()), np.asarray(linha.get_ydata())
    marcas = _marcas(linha)
    amostras = np.round(x[marcas] / 1e3 * TAXA).astype(int)
    assert 4 < len(marcas) < 60 and len(np.unique(np.diff(amostras))) == 1
    assert np.corrcoef(y[marcas], dados.canais[0][amostras])[0, 1] > 1 - 1e-9
    assert np.all(np.diff(x) >= 0)  # os marcadores entraram no lugar deles


def test_os_pontos_que_se_tocam_viram_a_linha_da_grossura_deles():
    pagina, _, _ = _pagina(AparenciaDoTraco(desenho="pontos", tamanho=4), LONGE)
    linha = _linhas(pagina)[0]
    base = _linhas(_pagina(AparenciaDoTraco())[0])[0].get_linewidth()
    assert linha.get_linestyle() == "-" and linha.get_linewidth() == pytest.approx(4 * base)
    assert linha.get_markevery() == []


@pytest.mark.parametrize("dos_dois_lados", [False, True])
def test_o_limite_parte_a_linha_no_cruzamento(dos_dois_lados):
    x = np.arange(6.0)
    y = np.array([0.0, 4.0, 4.0, -4.0, 0.0, 3.0])
    marcas = np.ones(6, dtype=bool)
    (xd, yd, md), (xf, yf, mf) = partir_no_limite(x, y, marcas, 2.0, dos_dois_lados)
    assert np.nanmax(yd) == 2.0 and np.nanmin(yd) == (-2.0 if dos_dois_lados else -4.0)
    assert np.nanmin(np.abs(yf)) == 2.0 and np.nanmax(yf) == 4.0 and np.nanmin(yf) == (-4.0 if dos_dois_lados else 2.0)
    # O comprimento das duas partes juntas é o da linha inteira, e cada marcador está em uma delas.
    comprimento = lambda x, y: np.nansum(np.hypot(np.diff(x), np.diff(y)))  # noqa: E731
    assert comprimento(xd, yd) + comprimento(xf, yf) == pytest.approx(comprimento(x, y))
    assert md.sum() + mf.sum() == 6 and mf.sum() == (4 if dos_dois_lados else 3)
    assert xd[np.flatnonzero(yd == 2.0)[0]] == pytest.approx(0.5)


def test_o_limite_na_pagina_esta_na_unidade_do_traco():
    pagina, _, _ = _pagina(AparenciaDoTraco(limite=200.0, dos_dois_lados=True, cor_do_limite="#00aa00"), LONGE)
    linha, _, acima = _linhas(pagina)
    assert acima.get_color() == "#00aa00" and acima.get_linewidth() == linha.get_linewidth()
    maior = 0.2  # 200 V, no eixo em kV
    assert np.nanmax(np.abs(linha.get_ydata())) == pytest.approx(maior)
    assert np.nanmin(np.abs(acima.get_ydata())) == pytest.approx(maior)


def test_a_area_o_nome_e_os_degraus():
    pagina, _, _ = _pagina(AparenciaDoTraco(desenho="area", nome_na_curva=True), LONGE)
    eixo = pagina.mpl.axes[0]
    (area,) = eixo.patches
    assert isinstance(area, Polygon)
    assert area.get_zorder() < _linhas(pagina)[0].get_zorder() and np.any(area.get_xy()[:, 1] == 0)
    (nome,) = eixo.texts
    assert isinstance(nome, Annotation)
    assert nome.get_text() == "V_A" and nome.xy[0] <= eixo.get_xlim()[1]
    pagina, _, _ = _pagina(AparenciaDoTraco(desenho="degraus"))
    assert _linhas(pagina)[0].get_drawstyle() == "steps-post"


@pytest.mark.parametrize("log", [False, True])
def test_o_espectro_herda_a_espessura_e_o_contorno(log):
    niveis = np.full(2001, -80.0)
    niveis[12] = 20.0
    dados = DadosVestidos(
        20_000, espectro=Desenho(niveis, construir(niveis)[0], Marcas((), float("nan"), ()), 0.0, 5.0)
    )
    figura = Figura("f", "F", "ieee_1", paineis=(Painel("a", 0, 0, vista="e"),))
    pagina = dd.desenhar(figura, {"e": _vista("e", TENSAO, tipo="espectro", frequencia_log=log)}, dados, dpi=150)
    contorno, linha = pagina.mpl.axes[0].lines
    assert linha.get_linestyle() == "--" and contorno.get_linewidth() > linha.get_linewidth()
    assert np.size(linha.get_xdata()) == np.size(contorno.get_xdata()) > 100


APARENCIAS = {
    "limite": AparenciaDoTraco(espessura=2.0, limite=200.0, contorno=True, nome_na_curva=True),
    "pontos": AparenciaDoTraco(desenho="linha_e_pontos", traco="proprio", padrao=(6.0, 2.0), marcador="x"),
    "area": AparenciaDoTraco(desenho="area", limite=150.0, dos_dois_lados=True, opacidade=0.7),
}


@pytest.mark.parametrize("nome", APARENCIAS)
def test_o_retoque_leva_junto_o_que_acompanha_a_linha(nome):
    estilo = EstiloDoTraco(cor="#aa0000", espessura_pt=1.5, tracejado="--", nome="rede")
    pagina, antes, _ = _pagina(APARENCIAS[nome], LONGE)
    depois = _pagina(APARENCIAS[nome], LONGE, estilo)
    assert retocar(pagina, antes, depois[1])
    assert np.any(pagina.pixels() != depois[0].pixels(), axis=2).mean() < 2e-4


def test_o_inset_tambem_herda():
    pagina, _, _ = _pagina(APARENCIAS["limite"], LONGE, inset=Inset((0.002, 0.003)))
    (dentro,) = pagina.mpl.axes[0].child_axes
    assert [x.get_label() for x in dentro.lines] == ["_contorno", "V_A", "_acima_do_limite"]


def test_o_pgfplots_escreve_cada_desenho():
    def tex(a, janela=PERTO):
        pagina, figura, _ = _pagina(a, janela)
        return codigo(pagina, figura, tabelas=None)

    assert "dash pattern=on" in tex(AparenciaDoTraco(traco="traco_longo"))
    assert "const plot" in tex(AparenciaDoTraco(desenho="degraus"))
    assert "only marks" in tex(AparenciaDoTraco(desenho="pontos"))
    assert "-- cycle" in tex(AparenciaDoTraco(desenho="area"))
    assert tex(AparenciaDoTraco(limite=200.0), LONGE).count(r"\addplot") == 2
