"""Os objetos livres e a página livre das Figuras (docs/plan-v1.5.md, FIG-02 e FIG-03): o modelo, sem Qt."""

from dataclasses import replace
from typing import Any

import pytest
from sh_analyzer_gui.dados import figura as fig
from sh_analyzer_gui.dados.figura import Figura, FiguraInvalida, Painel
from sh_analyzer_gui.dados.objetos_da_pagina import TIPOS, Objeto, Trecho, de_dict, novo, para_dict


def _ida_e_volta(f: Figura) -> Figura:
    return fig.de_dict(fig.para_dict(f, lambda v: {}), "f", lambda d, o: pytest.fail("sem vista congelada"))


@pytest.mark.parametrize("tipo", TIPOS)
def test_cada_tipo_nasce_valido_e_volta_do_arquivo(tipo):
    o = novo(tipo, "o1", 12.0, 30.0)
    assert o.tipo == tipo and (o.x, o.y) == (12.0, 30.0)
    assert de_dict(para_dict(o), "o objeto") == o


def test_o_arquivo_so_leva_o_que_saiu_do_padrao():
    d = para_dict(Objeto("r", "retangulo", 1.0, 2.0, 30.0, 40.0))
    assert set(d) == {"id", "tipo", "x", "y", "largura", "altura"}


@pytest.mark.parametrize(
    "campos",
    [
        {"tipo": "circuito"},
        {"x": float("nan")},
        {"largura": -1.0},
        {"cor": "azul"},
        {"opacidade": 1.5},
        {"tamanho_pt": 500.0},
        {"giro": "muito"},
        {"tipo": "linha", "pontos": ((0.0, 0.0),)},
        {"alinhamento": "torto"},
        {"corte": (0.6, 0.0, 0.6, 0.0)},
    ],
)
def test_o_que_nao_vale_e_recusado_com_a_razao(campos):
    base: dict[str, Any] = {"id": "a", "tipo": "retangulo"}
    with pytest.raises(FiguraInvalida):
        Objeto(**{**base, **campos})


def test_o_giro_fica_entre_menos_180_e_180():
    assert Objeto("a", "retangulo", giro=270.0).giro == -90.0
    assert Objeto("a", "retangulo", giro=-180.0).giro == 180.0


def test_os_trechos_guardam_os_estilos_misturados():
    o = Objeto("t", "texto", trechos=(Trecho("A "), Trecho("THD", negrito=True, cor="#D97706"), Trecho("")))
    assert o.texto == "A THD"
    assert [t.texto for t in o.trechos] == ["A ", "THD"]  # o vazio sai
    assert o.trechos[1].cor == "#d97706"
    assert o.com_texto("Outro").trechos == (Trecho("Outro"),)
    assert de_dict(para_dict(o), "o objeto") == o


def test_o_texto_vai_ate_400_pt():
    assert Objeto("t", "texto", tamanho_pt=400.0).tamanho_pt == 400.0
    assert fig.Estilo(texto_pt=400.0).texto_pt == 400.0


def test_a_pagina_de_qualquer_tamanho_com_fundo_margens_e_sangria():
    f = Figura("f", "Banner", "ieee_1", altura_mm=1200.0, largura_propria_mm=900.0, fundo="#0F2747",
               margens_mm=(20.0, 20.0, 30.0, 20.0), sangria_mm=5.0, unidade="cm")  # fmt: skip
    assert (f.largura_mm, f.altura_mm) == (900.0, 1200.0) and f.fundo == "#0f2747"
    assert _ida_e_volta(f) == f
    for ruim in ({"largura_propria_mm": 3.0}, {"margens_mm": (1.0, 2.0)}, {"sangria_mm": -1.0}, {"unidade": "légua"}):
        with pytest.raises(FiguraInvalida):
            f.com(**ruim)


def test_os_prontos_tem_do_a4_ao_a0_e_o_banner():
    tamanhos = {m.id: (m.largura_mm, m.altura_mm, m.livre) for m in fig.MODELOS}
    assert tamanhos["a4"] == (210.0, 297.0, True) and tamanhos["a0"] == (841.0, 1189.0, True)
    assert tamanhos["banner"] == (900.0, 1200.0, True)
    assert not tamanhos["ieee_1"][2]


def test_a_ordem_das_camadas_e_uma_so_para_os_paineis_e_os_objetos():
    r, t = Objeto("r", "retangulo"), Objeto("t", "texto", trechos=(Trecho("oi"),))
    f = Figura("f", "F", paineis=(Painel("p"),), objetos=(r, t))
    assert f.em_camadas() == ("p", "r", "t")  # de baixo para cima; os objetos nascem na frente
    atras = f.com(ordem=("r", "p", "t", "sumiu"))
    assert atras.em_camadas() == ("r", "p", "t") and atras.ordem == ("r", "p", "t")
    assert _ida_e_volta(atras) == atras
    assert f.com(ordem=("p", "r", "t")).ordem == ()  # a de sempre não se guarda
    assert atras.com(objetos=(t,)).em_camadas() == ("p", "t")
    assert f.item("r") is r and f.item("p") is f.paineis[0] and f.item("x") is None
    with pytest.raises(FiguraInvalida):
        f.com(objetos=(r, replace(t, id="p")))  # o mesmo id de um painel


def test_o_texto_livre_de_antes_vira_objeto_no_mesmo_lugar():
    antes = {
        "id": "f",
        "nome": "Antiga",
        "modelo": "ieee_2",
        "altura_mm": 90.0,
        "textos": [
            {"id": "n", "texto": "Nota: 60 Hz", "x": 0.5, "y": 0.1, "tamanho_pt": 7.0},
            {"id": "s", "texto": "pico", "x": 0.4, "y": 0.5, "negrito": True, "cor": "#be123c", "seta": [0.6, 0.8]},
        ],
    }
    f = fig.de_dict(antes, "f", lambda d, o: pytest.fail("sem vista"))
    nota, pico = f.objetos
    assert (nota.tipo, nota.texto, nota.tamanho_pt) == ("texto", "Nota: 60 Hz", 7.0)
    assert (nota.x, nota.y) == pytest.approx((90.5, 81.0)) and nota.largura == nota.altura == 0.0
    assert (nota.alinhamento, nota.vertical) == ("centro", "meio")
    assert (pico.tipo, pico.forma, pico.ligacao, pico.negrito) == ("balao", "nenhuma", "seta", True)
    assert pico.alvo == pytest.approx((108.6, 18.0)) and pico.cor == pico.cor_do_texto == "#be123c"


def test_o_arquivo_so_pede_a_versao_nova_quando_usa_algo_novo():
    velha = Figura("f", "F", paineis=(Painel("p"),))
    assert not fig.usa_o_estudio(velha)
    for nova in (
        velha.com(objetos=(Objeto("r", "retangulo"),)),
        velha.com(fundo="#000000"),
        velha.com(largura_propria_mm=100.0),
        velha.com(paineis=(Painel("p", travado=True),)),
        fig.trocar_modelo(velha, "a0"),
        velha.com(estilo=replace(velha.estilo, texto_pt=100.0)),
    ):
        assert fig.usa_o_estudio(nova)


def test_mudar_a_pagina_leva_os_objetos_junto():
    f = Figura("f", "F", "ieee_1", altura_mm=66.0, objetos=(Objeto("r", "retangulo", 44.0, 33.0, 10.0, 10.0),))
    alta = fig.com_o_tamanho(f, 88.0, 132.0)
    assert (alta.objetos[0].x, alta.objetos[0].y) == (44.0, 71.0)
    assert (alta.objetos[0].largura, alta.objetos[0].altura) == (10.0, 10.0)  # só o lugar acompanha
    grande = fig.trocar_modelo(f, "ieee_2")
    assert grande.objetos[0].x + 5.0 == pytest.approx(49.0 * 181.0 / 88.0, abs=1e-3)
    assert grande.largura_propria_mm is None


def test_o_projeto_so_sai_na_versao_10_com_o_estudio():
    from sh_analyzer_gui.dados import projeto as arq

    velha = Figura("f", "F", paineis=(Painel("p"),))
    assert arq.para_dict(arq.ProjetoSalvo(figuras=(velha,)))["versao"] == 9
    com = arq.ProjetoSalvo(figuras=(velha.com(objetos=(Objeto("r", "retangulo"),)),))
    dados = arq.para_dict(com)
    assert dados["versao"] == arq.VERSAO == 10
    assert arq.de_dict(dados).figuras == com.figuras


def test_a_pagina_maior_leva_ate_o_que_esta_longe_dela():
    """Um objeto muito fora da página não impede a troca do modelo: ele para no limite do lugar."""
    longe = Objeto("longe", "retangulo", x=-4000.0, y=9000.0, largura=900.0, altura=900.0, raio_mm=900.0)
    f = fig.nova("f", "F", "ieee_1").com(objetos=(longe,))
    grande = fig.trocar_modelo(f, "a0").item("longe")
    assert (grande.x, grande.y) == (-5000.0, 10000.0)
    assert grande.largura == grande.altura == grande.raio_mm == 5000.0
