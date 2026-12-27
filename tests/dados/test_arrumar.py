"""Arrumar os itens da página (``dados/arrumar.py`` e ``dados/encaixe.py``; docs/plan-v1.5.md, FIG-04 e ANG-02), sem Qt."""

import itertools
import math

import pytest
from sh_analyzer_gui.dados import arrumar as ar
from sh_analyzer_gui.dados import encaixe as al
from sh_analyzer_gui.dados.figura import Figura, FiguraInvalida, Painel, caixa_do_painel
from sh_analyzer_gui.dados.objetos_da_pagina import Objeto, Trecho, novo

Q = ar.Quadro


def _obj(f: Figura | None, id_: str) -> Objeto:
    """O objeto ``id_`` da figura (e não um painel)."""
    objeto = f.item(id_) if f is not None else None
    assert isinstance(objeto, Objeto)
    return objeto


def _figura(*objetos, **campos) -> Figura:
    campos = {"altura_mm": 100.0, "livre": True, **campos}
    return Figura("f", "F", "ieee_1", objetos=objetos, **campos)


def _ret(id_, x, y, largura=10.0, altura=10.0, **campos) -> Objeto:
    return Objeto(id_, "retangulo", x, y, largura, altura, **campos)


def _ids():
    contador = itertools.count(1)
    return lambda: f"n{next(contador)}"


def _x(f, id_):
    return _obj(f, id_).x


# ------------------------------------------------------------------ as alças


def test_puxar_uma_alca_deixa_o_lado_de_la_parado():
    q = Q(10.0, 10.0, 20.0, 10.0)
    assert ar.redimensionar(q, (1, 1), (40.0, 30.0)) == Q(10.0, 10.0, 30.0, 20.0)
    assert ar.redimensionar(q, (-1, 0), (0.0, 99.0)) == Q(0.0, 10.0, 30.0, 10.0)
    assert ar.redimensionar(q, (1, 1), (50.0, 11.0), proporcao=True) == Q(10.0, 10.0, 40.0, 20.0)
    assert ar.redimensionar(q, (1, 0), (40.0, 0.0), do_centro=True) == Q(0.0, 10.0, 40.0, 10.0)
    minimo = ar.redimensionar(q, (1, 1), (-50.0, -50.0))  # não vira do avesso
    assert (minimo.x, minimo.y, minimo.largura, minimo.altura) == (10.0, 10.0, ar.LADO_MINIMO_MM, ar.LADO_MINIMO_MM)


@pytest.mark.parametrize("giro", [30.0, -75.0, 180.0])
@pytest.mark.parametrize("alca", [(1, 1), (-1, 1), (0, -1), (1, 0)])
def test_com_o_giro_a_alca_oposta_tambem_fica(giro, alca):
    q = Q(10.0, 10.0, 20.0, 10.0, giro)
    parada = q.alca((-alca[0], -alca[1]))
    ponto = q.alca(alca)
    novo_q = ar.redimensionar(q, alca, (ponto[0] + 3.0, ponto[1] + 2.0))
    assert novo_q.alca((-alca[0], -alca[1])) == pytest.approx(parada)
    assert ar.redimensionar(q, alca, ponto) == pytest.approx(q)


def test_o_canto_de_um_texto_aumenta_a_letra_e_o_lado_quebra_a_linha():
    o = novo("texto", "t", 10.0, 10.0, tamanho_pt=10.0, trechos=(Trecho("Um "), Trecho("texto", tamanho_pt=20.0)))
    q = Q(10.0, 10.0, 20.0, 5.0)
    maior = ar.com_o_quadro(o, q, Q(10.0, 10.0, 40.0, 10.0), (1, 1), 8.0)
    assert maior.tamanho_pt == 20.0 and maior.trechos[1].tamanho_pt == 40.0 and maior.automatico
    assert (maior.x, maior.y) == (10.0, 10.0)
    largo = ar.com_o_quadro(o, q, Q(10.0, 10.0, 12.0, 5.0), (1, 0), 8.0)
    assert largo.largura == 12.0 and largo.altura == 0.0 and largo.tamanho_pt == 10.0
    # Centralizado: o ponto de apoio é o meio de cima, e a letra da figura é a de partida.
    meio = o.com(alinhamento="centro", tamanho_pt=0.0)
    maior = ar.com_o_quadro(meio, Q(0.0, 10.0, 20.0, 5.0), Q(0.0, 10.0, 40.0, 10.0), (1, 1), 8.0)
    assert (maior.x, maior.tamanho_pt) == (20.0, 16.0)


def test_as_alcas_de_cada_tipo():
    assert set(ar.alcas(_ret("r", 0, 0))) == set(ar.TODAS_AS_ALCAS)
    assert (0, 1) not in ar.alcas(novo("texto", "t", 0, 0)) and (1, 0) in ar.alcas(novo("texto", "t", 0, 0))
    assert set(ar.alcas(novo("imagem", "i", 0, 0))) == set(ar.CANTOS)
    assert ar.alcas(novo("seta", "s", 0, 0)) == ()  # as pontas dela são pontos


# ------------------------------------------------------------------ mover, girar, apagar, duplicar


def test_mover_leva_os_paineis_e_os_objetos_juntos():
    p = Painel("p", vista="v", caixa=(0.1, 0.1, 0.4, 0.4))
    b = novo("balao", "b", 50.0, 50.0, alvo=(20.0, 20.0))
    f = ar.mover(_figura(b, paineis=(p,)), {"p", "b"}, 8.8, 10.0)
    assert caixa_do_painel(f, f.paineis[0]) == pytest.approx((0.2, 0.2, 0.4, 0.4))
    assert (_obj(f, "b").x, _obj(f, "b").alvo) == (58.8, (28.8, 30.0))  # o alvo está no painel que andou
    so_o_balao = ar.mover(_figura(b, paineis=(p,)), {"b"}, 8.8, 10.0)
    assert _obj(so_o_balao, "b").alvo == (20.0, 20.0)


def test_os_travados_nao_andam():
    f = _figura(_ret("a", 0, 0, travado=True), _ret("b", 0, 0))
    g = ar.mover(f, {"a", "b"}, 5, 5)
    assert (_x(g, "a"), _x(g, "b")) == (0.0, 5.0)


def test_girar_varios_em_volta_do_meio():
    f = _figura(_ret("a", 0.0, 0.0), _ret("b", 20.0, 0.0))
    g = ar.girar(f, {"a", "b"}, 90.0, (15.0, 5.0), ar.quadros(f))
    assert (_obj(g, "a").x, _obj(g, "a").y, _obj(g, "a").giro) == pytest.approx((10.0, 10.0, 90.0))
    assert (_obj(g, "b").x, _obj(g, "b").y, _obj(g, "b").giro) == pytest.approx((10.0, -10.0, 90.0))


def test_apagar_e_duplicar():
    f = _figura(_ret("a", 0, 0, grupo="g"), _ret("b", 20, 0, grupo="g"), ordem=("b", "a"))
    g, ids = ar.duplicar(f, {"a", "b"}, _ids(), 5.0, 5.0)
    assert len(g.objetos) == 4 and [_obj(g, i).x for i in ids] == [5.0, 25.0]
    grupos = {_obj(g, i).grupo for i in ids}
    assert len(grupos) == 1 and "g" not in grupos  # um grupo novo
    assert g.em_camadas()[:2] == ("b", "a") and set(g.em_camadas()[2:]) == set(ids)
    assert ar.apagar(g, set(ids)) == f
    with pytest.raises(FiguraInvalida):
        ar.apagar(Figura("f", "F", paineis=(Painel("p"),)), {"p"})  # a grade não fica sem painel


def test_copiar_e_colar_em_outra_figura():
    f = _figura(_ret("a", 1, 2, nome="Um", grupo="g"), novo("texto", "t", 3, 4, grupo="g"))
    texto = ar.copiar(f, {"a", "t"})
    colado = ar.colar(_figura(), texto, _ids(), 5.0)
    assert colado is not None
    destino, ids = colado
    assert [o.tipo for o in destino.objetos] == ["retangulo", "texto"] and _obj(destino, ids[0]).x == 6.0
    assert _obj(destino, ids[0]).nome == "Um" and _obj(destino, ids[0]).grupo == _obj(destino, ids[1]).grupo != "g"
    for estranho in ("", "um texto qualquer", '{"formato": "outro"}'):
        assert ar.colar(destino, estranho, _ids(), 5.0) is None


# ------------------------------------------------------------------ alinhar e distribuir


def test_alinhar_entre_si_e_na_pagina():
    f = _figura(_ret("a", 5, 0), _ret("b", 30, 20, 20), _ret("c", 60, 50))
    q = ar.quadros(f)
    assert [_x(ar.alinhar(f, {"a", "b", "c"}, "esquerda", q), i) for i in "abc"] == [5.0, 5.0, 5.0]
    assert [_x(ar.alinhar(f, {"a", "b", "c"}, "direita", q), i) for i in "abc"] == [60.0, 50.0, 60.0]
    assert [_x(ar.alinhar(f, {"a", "b"}, "centro", q), i) for i in "abc"] == [22.5, 17.5, 60.0]
    assert _x(ar.alinhar(f, {"a"}, "centro", q), "a") == 39.0  # um só: na página de 88 mm
    assert _obj(ar.alinhar(f, {"a", "b"}, "baixo", q, na_pagina=True), "b").y == 90.0


def test_um_grupo_se_alinha_como_um_item_so():
    f = _figura(_ret("a", 5, 0, grupo="g"), _ret("b", 20, 0, grupo="g"), _ret("c", 50, 0))
    g = ar.alinhar(f, {"a", "b", "c"}, "direita", ar.quadros(f))
    assert [_x(g, i) for i in "abc"] == [35.0, 50.0, 50.0]


def test_distribuir_iguala_os_vaos():
    f = _figura(_ret("a", 0, 0), _ret("b", 12, 0, 20), _ret("c", 70, 0))
    g = ar.distribuir(f, {"a", "b", "c"}, "x", ar.quadros(f))
    assert [_x(g, i) for i in "abc"] == [0.0, 30.0, 70.0]  # 20 mm entre cada um
    assert ar.distribuir(f, {"a", "b"}, "x", ar.quadros(f)) == f


def test_igualar_os_tamanhos_pelo_primeiro_escolhido():
    f = _figura(_ret("a", 0, 0, 10, 5), _ret("b", 12, 0, 20, 30))
    g = ar.igualar(f, ["b", "a"], "largura", ar.quadros(f))
    assert (_obj(g, "a").largura, _obj(g, "a").altura) == (20.0, 5.0)
    g = ar.igualar(f, ["b", "a"], "ambos", ar.quadros(f))
    assert (_obj(g, "a").largura, _obj(g, "a").altura) == (20.0, 30.0)


# ------------------------------------------------------------------ a ordem, os grupos e as travas


def test_a_ordem_das_camadas():
    f = _figura(*(_ret(i, 0, 0) for i in "abcd"))
    assert ar.na_ordem(f, {"a"}, "frente").em_camadas() == ("b", "c", "d", "a")
    assert ar.na_ordem(f, {"d"}, "tras").em_camadas() == ("d", "a", "b", "c")
    assert ar.na_ordem(f, {"a", "b"}, "avancar").em_camadas() == ("c", "a", "b", "d")
    assert ar.na_ordem(f, {"c", "d"}, "recuar").em_camadas() == ("a", "c", "d", "b")
    assert ar.na_ordem(f, {"d"}, "avancar") == f
    assert ar.levar_na_ordem(f, "a", 2).em_camadas() == ("b", "c", "a", "d")


def test_agrupar_travar_e_esconder():
    f = _figura(_ret("a", 0, 0), _ret("b", 0, 0), _ret("c", 0, 0))
    g = ar.agrupar(f, {"a", "c"}, "g1")
    assert ar.com_o_grupo(g, {"a"}) == {"a", "c"} and ar.com_o_grupo(g, {"b"}) == {"b"}
    assert ar.desagrupar(g, {"a", "c"}) == f
    t = ar.marcar(g, {"b"}, travado=True, oculto=True, nome="Fundo")
    assert _obj(t, "b").travado and _obj(t, "b").oculto and _obj(t, "b").nome == "Fundo"


# ------------------------------------------------------------------ as guias


def test_a_guia_prende_a_borda_ou_o_meio_do_vizinho():
    outra = (10.0, 10.0, 30.0, 20.0)
    e = al.encaixar((11.0, 40.0, 26.0, 50.0), [outra], (100.0, 80.0), (), 1.5)
    assert (e.dx, e.dy) == (-1.0, 0.0) and [g.valor for g in e.guias if g.eixo == "x"] == [10.0]
    guia = e.guias[0]
    assert (guia.de, guia.ate) == (10.0, 50.0)  # a guia vai de um ao outro
    e = al.encaixar((44.0, 34.0, 55.0, 45.0), [outra], (100.0, 80.0), (), 1.5)
    assert (e.dx, e.dy) == (0.5, 0.5)  # o meio da página
    assert al.encaixar((60.0, 60.0, 65.0, 63.0), [outra], (100.0, 80.0), (), 1.5) == al.Encaixe()


def test_as_margens_da_pagina_tambem_sao_guias():
    e = al.encaixar((6.0, 30.0, 16.0, 33.0), [], (100.0, 80.0), (5.0, 5.0, 5.0, 5.0), 1.5)
    assert e.dx == -1.0


def test_o_espacamento_igual_entre_tres():
    a, b = (0.0, 0.0, 10.0, 10.0), (70.0, 0.0, 80.0, 10.0)
    entre = al.encaixar((35.6, 1.3, 45.6, 13.3), [a, b], (300.0, 200.0), (), 1.0)
    assert entre.dx == pytest.approx(-0.6) and [round(v.tamanho, 3) for v in entre.vaos] == [25.0, 25.0]
    depois = al.encaixar((141.0, 1.3, 151.0, 13.3), [a, b], (500.0, 200.0), (), 1.5)  # o mesmo vão de 60 mm
    assert depois.dx == pytest.approx(-1.0) and [round(v.tamanho, 3) for v in depois.vaos] == [60.0, 60.0]


def test_um_ponto_prende_nas_guias():
    assert al.encaixar_ponto((29.4, 55.0), [(10.0, 10.0, 30.0, 20.0)], (100.0, 80.0), (), 1.0).dx == pytest.approx(0.6)


def test_os_limites_do_que_esta_girado():
    q = Q(0.0, 0.0, 10.0, 10.0, 45.0)
    lado = 10.0 / math.sqrt(2)
    assert q.limites == pytest.approx((5 - lado, 5 - lado, 5 + lado, 5 + lado))
    assert ar.uniao([(0, 0, 1, 1), (5, -2, 6, 0)]) == (0, -2, 6, 1)


def test_a_caixa_de_um_texto_acompanha_a_letra_antes_do_desenho():
    o = novo("texto", "t", 10.0, 10.0, tamanho_pt=10.0, alinhamento="centro")
    f = _figura(o.com(x=15.0, tamanho_pt=20.0, giro=30.0))
    assert ar.quadros(f, {"t": (o, (0.0, 10.0, 20.0, 5.0))})["t"] == Q(-5.0, 10.0, 40.0, 10.0, 30.0)


def test_escalar_varios_deixa_o_canto_parado():
    f = _figura(_ret("a", 10, 10), _ret("b", 30, 10, 10, 20), novo("texto", "t", 10, 20, tamanho_pt=8.0))
    q = ar.quadros(f, {"t": (_obj(f, "t"), (10.0, 20.0, 12.0, 4.0))})
    g = ar.escalar(f, {"a", "b", "t"}, 2.0, (10.0, 10.0), q)
    assert (_obj(g, "a").x, _obj(g, "a").largura) == (10.0, 20.0) and _obj(g, "t").tamanho_pt == 16.0
    assert (_obj(g, "b").x, _obj(g, "b").altura) == (50.0, 40.0)
