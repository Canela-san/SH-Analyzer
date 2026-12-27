"""O que o mouse acerta e o que ele cria na página (``dados/no_mouse.py``; docs/plan-v1.5.md, FIG-04 e FIG-06), sem Qt."""

import math

import pytest
from sh_analyzer_gui.dados import arrumar as ar
from sh_analyzer_gui.dados import no_mouse as nm
from sh_analyzer_gui.dados.figura import Figura, Painel
from sh_analyzer_gui.dados.objetos_da_pagina import LOSANGO, Objeto, novo


def _figura(*objetos, **campos) -> Figura:
    return Figura("f", "F", "ieee_1", objetos=objetos, **{"altura_mm": 100.0, "livre": True, **campos})


def _em(f, x, y, folga=0.5):
    return nm.item_em(f, ar.quadros(f), x, y, folga)


def test_o_de_cima_ganha_e_o_vazio_deixa_passar():
    f = _figura(
        Objeto("cheio", "retangulo", 0, 0, 40, 40, fundo="#ffffff"),
        Objeto("oco", "retangulo", 10, 10, 20, 20),
    )
    assert _em(f, 20, 20) == "cheio" and _em(f, 10.2, 20) == "oco" and _em(f, 60, 60) == ""
    so_o_oco = f.com(objetos=(f.objetos[1],))
    assert _em(so_o_oco, 20, 20) == "oco"  # sem nada embaixo, o meio dele também vale


def test_as_formas_acertam_pelo_contorno():
    elipse = _figura(Objeto("e", "elipse", 0, 0, 40, 20, fundo="#ff0000"))
    assert _em(elipse, 20, 10) == "e" and _em(elipse, 1, 1) == ""
    losango = _figura(novo("poligono", "l", 0, 0, largura=20, altura=20, pontos=LOSANGO, fundo="#ff0000"))
    assert _em(losango, 10, 10) == "l" and _em(losango, 1, 1) == ""
    linha = _figura(novo("linha", "r", 0, 0).com_os_pontos([(0, 0), (30, 30)]))
    assert _em(linha, 15.2, 15) == "r" and _em(linha, 20, 5) == ""


def test_o_giro_o_oculto_e_o_travado():
    girado = _figura(Objeto("g", "retangulo", 0, 8, 40, 4, giro=90.0, fundo="#ff0000"))
    assert _em(girado, 20, 28) == "g" and _em(girado, 2, 10) == ""
    assert _em(_figura(Objeto("o", "retangulo", 0, 0, 9, 9, fundo="#ff0000", oculto=True)), 5, 5) == ""
    assert _em(_figura(Objeto("t", "retangulo", 0, 0, 9, 9, fundo="#ff0000", travado=True)), 5, 5) == ""


def test_os_paineis_so_na_composicao_livre():
    p = Painel("p", vista="v", caixa=(0.0, 0.0, 0.5, 0.5))
    assert _em(_figura(paineis=(p,)), 10, 10) == "p" and _em(_figura(paineis=(p,), livre=False), 10, 10) == ""


def test_o_laco_pega_o_que_esta_inteiro_dentro():
    f = _figura(Objeto("a", "retangulo", 5, 5, 10, 10), Objeto("b", "retangulo", 30, 5, 10, 10, grupo="g"),
                Objeto("c", "retangulo", 70, 70, 10, 10, grupo="g"))  # fmt: skip
    q = ar.quadros(f)
    assert nm.no_laco(f, q, (0, 0), (20, 20)) == ["a"]
    assert nm.no_laco(f, q, (45, 20), (0, 0)) == ["a", "b", "c"]  # o grupo vem inteiro, e o laço vale dos dois lados


@pytest.mark.parametrize("tipo", ["retangulo", "elipse", "poligono", "chave", "texto", "equacao", "legenda"])
def test_arrastar_desenha_a_caixa(tipo):
    o = nm.do_arrasto(tipo, "n", (30.0, 40.0), (10.0, 20.0))
    assert (o.x, o.y, o.largura) == (10.0, 20.0, 0.0 if tipo in ("equacao", "legenda") else 20.0)
    assert o.altura == (0.0 if tipo in ("texto", "equacao", "legenda") else 20.0)


def test_com_o_shift_sai_quadrado_e_com_o_alt_do_centro():
    o = nm.do_arrasto("retangulo", "n", (10.0, 10.0), (20.0, 40.0), quadrado=True)
    assert (o.largura, o.altura) == (30.0, 30.0)
    o = nm.do_arrasto("retangulo", "n", (10.0, 10.0), (20.0, 15.0), do_centro=True)
    assert (o.x, o.y, o.largura, o.altura) == (0.0, 5.0, 20.0, 10.0)
    assert nm.do_arrasto("qr", "n", (0.0, 0.0), (20.0, 9.0)).altura in (0.0, 20.0)


def test_a_seta_a_chamada_e_o_balao():
    seta = nm.do_arrasto("seta", "n", (10.0, 10.0), (30.0, 5.0))
    assert ar.pontos_na_pagina(seta) == [pytest.approx((10.0, 10.0)), pytest.approx((30.0, 5.0))]
    chamada = nm.do_arrasto("chamada", "n", (10.0, 10.0), (30.0, 30.0))
    assert chamada.alvo == (10.0, 10.0) and ar.Quadro(chamada.x, chamada.y, 7, 7).centro == (30.0, 30.0)
    balao = nm.do_arrasto("balao", "n", (10.0, 10.0), (30.0, 20.0))
    assert balao.alvo is not None and balao.alvo[1] > 20.0


def test_um_clique_so_usa_o_tamanho_de_fabrica():
    o = nm.do_clique("retangulo", "n", (50.0, 40.0), fundo="#ff0000")
    assert ar.Quadro(o.x, o.y, o.largura, o.altura).centro == (50.0, 40.0) and o.fundo == "#ff0000"
    assert (nm.do_clique("texto", "n", (5.0, 6.0)).x, nm.do_clique("texto", "n", (5.0, 6.0)).y) == (5.0, 6.0)
    linha = nm.do_clique("linha", "n", (50.0, 40.0))
    assert linha.largura > 0 and linha.altura == 0
    assert nm.do_clique("chamada", "n", (50.0, 40.0)).alvo is None


def test_os_pontos_viram_linha_ou_poligono():
    assert (
        nm.dos_pontos("polilinha", "n", [(0, 0)]) is None and nm.dos_pontos("poligono", "n", [(0, 0), (1, 1)]) is None
    )
    o = nm.dos_pontos("poligono", "n", [(0, 0), (10, 0), (10, 10), (10, 10)])
    assert o is not None and len(o.pontos) == 3  # o duplo clique repete o último
    assert math.isclose(o.largura, 10.0)


def test_o_que_nasce_acompanha_o_tamanho_da_letra_da_pagina():
    """Num banner, a seta e o número de chamada de um artigo quase somem: eles nascem na proporção da letra dele."""
    from sh_analyzer_gui.dados import figura as fig

    artigo, banner = (nm.escala_da(fig.nova("f", "F", m)) for m in ("ieee_1", "banner"))
    assert artigo == 1.0 and banner == pytest.approx(34 / 8)
    seta = nm.do_arrasto("seta", "s", (0, 0), (100, 0), escala=banner)
    assert seta.espessura_pt == pytest.approx(4.25)
    numero = nm.do_arrasto("chamada", "n", (0, 0), (100, 50), escala=banner)
    assert (numero.largura, numero.altura) == pytest.approx((7 * banner, 7 * banner), abs=0.01)
    assert numero.x + numero.largura / 2 == pytest.approx(100)
    caixa = nm.do_clique("retangulo", "r", (200, 200), escala=banner, raio_mm=3.0)
    assert (caixa.largura, caixa.raio_mm) == pytest.approx((40 * banner, 3 * banner), abs=0.01)
    assert caixa.x + caixa.largura / 2 == pytest.approx(200)
    # O que a pessoa já disse fica (a foto tem o tamanho dela), e o que não tem traço continua sem.
    foto = nm.do_clique("imagem", "i", (200, 200), escala=banner, largura=300.0, altura=200.0)
    assert (foto.largura, foto.altura, foto.espessura_pt) == (300.0, 200.0, 0.0)
    assert nm.do_clique("retangulo", "r", (20, 20)).espessura_pt == 1.0
