"""A página por camadas (``dados/pagina_viva.py``, docs/plan-v1.5.md, FIG-01), sem Qt: a soma das camadas é o desenho da
exportação, e cada mudança refaz só a camada dela."""

from dataclasses import replace
from typing import Any

import numpy as np
import pytest
from sh_analyzer_gui.dados import pagina_viva as pv
from sh_analyzer_gui.dados.figura import EstiloDoTraco, Figura, Painel
from sh_analyzer_gui.dados.objetos_da_pagina import Objeto, novo
from test_exportar_objetos import VISTAS, banner
from test_gui_desenho_da_figura import Dados

DADOS = Dados(20_000)


def _dois_paineis(tmp_path, **campos: Any) -> Figura:
    f = banner(tmp_path, **campos)
    outro = Painel("q", 0, 1, vista="v", caixa=(0.6, 0.78, 0.35, 0.18))
    return f.com(colunas=2, paineis=(*f.paineis, outro))


def _viva(figura, dpi=100.0) -> pv.PaginaViva:
    return pv.PaginaViva(figura, VISTAS, DADOS, dpi)


def _iguais(a, b, folga=3) -> bool:
    return a.shape == b.shape and int(np.abs(a.astype(int) - b.astype(int)).max()) <= folga


def test_as_camadas_somadas_sao_o_desenho_da_exportacao(tmp_path):
    figura = _dois_paineis(tmp_path, ordem=("cab", "p", "cartao", "tit"))
    viva = _viva(figura)
    assert set(viva.camadas) == set(figura.em_camadas())
    diferenca = np.abs(viva.compor().astype(int) - viva.pagina.pixels().astype(int)).max(axis=2)
    # Só o arredondamento do serrilhado: nada que se veja.
    assert diferenca.max() <= 16 and np.count_nonzero(diferenca > 3) < 0.005 * diferenca.size


def test_mover_um_objeto_refaz_so_a_camada_dele(tmp_path):
    figura = _dois_paineis(tmp_path)
    viva = _viva(figura)
    antes = dict(viva.camadas)
    movido = figura.item("cartao").movido(5.0, 10.0)
    nova = figura.com(objetos=tuple(movido if o.id == "cartao" else o for o in figura.objetos))
    assert viva.atualizar(nova) == {"cartao"}
    assert all(viva.camadas[i] is antes[i] for i in antes if i != "cartao")
    assert _iguais(viva.compor(), _viva(nova).compor())
    assert viva.objetos["cartao"].caixa[:2] == (movido.x, movido.y)


def test_por_tirar_esconder_e_reordenar(tmp_path):
    figura = _dois_paineis(tmp_path)
    viva = _viva(figura)
    com_outro = figura.com(objetos=(*figura.objetos, novo("seta", "s", 10.0, 70.0)))
    assert viva.atualizar(com_outro) == {"s"}
    reordenada = com_outro.com(ordem=("s", *(i for i in com_outro.em_camadas() if i != "s")))
    assert viva.atualizar(reordenada) == set() and viva.ordem()[0] == "s"
    escondida = reordenada.com(objetos=tuple(replace(o, oculto=o.id == "s") for o in reordenada.objetos))
    assert viva.atualizar(escondida) == set() and "s" not in viva.ordem()
    assert viva.atualizar(figura) == set() and "s" not in viva.camadas
    assert _iguais(viva.compor(), _viva(figura).compor())


def test_o_fundo_nao_refaz_a_pagina(tmp_path):
    figura = _dois_paineis(tmp_path)
    viva = _viva(figura)
    assert viva.atualizar(figura.com(fundo="#223344")) == set()
    assert tuple(viva.compor()[-2, 2, :3]) == (0x22, 0x33, 0x44)


def test_a_cor_de_uma_curva_refaz_so_o_painel_e_a_legenda_solta(tmp_path):
    figura = _dois_paineis(tmp_path)
    viva = _viva(figura)
    traco = VISTAS["v"].tracos[0].id
    p = figura.paineis[0].com_estilo_do_traco(traco, EstiloDoTraco(cor="#009e73", espessura_pt=2.0))
    nova = figura.com(paineis=(p, figura.paineis[1]))
    assert viva.atualizar(nova) == {"p", "leg"}
    assert _iguais(viva.compor(), _viva(nova).compor())


def test_um_painel_da_prancheta_se_refaz_sozinho(tmp_path):
    figura = _dois_paineis(tmp_path)
    viva = _viva(figura)
    outro = viva.camadas["q"]
    p = replace(figura.paineis[0], caixa=(0.2, 0.3, 0.3, 0.3), limites_x=(0.0, 0.004), titulo="Outro")
    nova = figura.com(paineis=(p, figura.paineis[1]))
    mudadas = viva.atualizar(nova)
    assert mudadas is not None and "p" in mudadas and "q" not in mudadas and viva.camadas["q"] is outro
    assert _iguais(viva.compor(), _viva(nova).compor())
    assert viva.pagina.eixos["p"].x == pytest.approx((0.0, 0.004))
    # Os elementos que o mouse escolhe são os do painel novo.
    assert next(e.texto for e in viva.elementos() if e.tipo == "titulo") == "Outro"
    # Tirar e pôr de volta.
    sem = nova.com(paineis=(p,))
    assert viva.atualizar(sem) is not None and set(viva.pagina.grupos) == {"p"}
    assert viva.atualizar(nova) is not None and _iguais(viva.compor(), _viva(nova).compor())


def test_o_que_muda_a_pagina_inteira_pede_outro_desenho(tmp_path):
    figura = _dois_paineis(tmp_path)
    grade = Figura("g", "G", "ieee_2", colunas=2, paineis=(Painel("a", vista="v"), Painel("b", 0, 1, vista="v")))
    for antes, depois in (
        (figura, figura.com(altura_mm=120.0)),
        (figura, figura.com(estilo=replace(figura.estilo, linha_pt=2.0))),
        (figura, figura.com(livre=False)),
        (grade, grade.com(paineis=(replace(grade.paineis[0], titulo="T"), grade.paineis[1]))),  # o leiaute da grade
        (grade, grade.com(pesos_das_colunas=(1.0, 2.0))),
    ):
        assert pv.comparar(antes, depois) is None
    assert pv.comparar(figura, figura.com(nome="Outro", sangria_mm=3.0, margens_mm=(5, 5, 5, 5))) == pv.Mudanca()
    viva = _viva(figura)
    assert viva.atualizar(figura.com(altura_mm=120.0)) is None


def test_o_objeto_que_sai_da_pagina_tem_a_camada_inteira():
    figura = Figura("f", "F", objetos=(Objeto("r", "retangulo", -10.0, -10.0, 20.0, 20.0, fundo="#ff0000"),))
    viva = _viva(figura)
    camada = viva.camadas["r"]
    assert camada.x < 0 and camada.y < 0 and camada.pixels.shape[1] > 20 / 25.4 * 100
    assert viva.compor()[2, 2, 0] == 255
