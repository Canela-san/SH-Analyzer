"""O retoque da página (``dados/retoque.py``, docs/gui-melhorias.md 5.8), sem Qt: o que ele aceita trocar sem montar a
página de novo, e a página retocada igual, pixel a pixel, à desenhada do zero com a figura nova."""

from dataclasses import replace

import numpy as np
import pytest
from sh_analyzer_gui.dados import desenho_da_figura as dd
from sh_analyzer_gui.dados.figura import Estilo, EstiloDoTraco, Figura, Inset, Painel
from sh_analyzer_gui.dados.retoque import retocar, so_retoque
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista

DADOS = Dados(100_000, janela=(0.0, 0.01))
VISTAS = {"v": _vista("v", TENSAO, replace(CORRENTE, canal=0, nome="V_B"), sobrepor=True)}


def _figura(**do_painel) -> Figura:
    return Figura(
        "f",
        "F",
        "ieee_1",
        altura_mm=80.0,
        paineis=(Painel("a", 0, 0, vista="v", inset=Inset((0.002, 0.003)), **do_painel),),
    )


def _desenhada(f: Figura):
    pagina = dd.desenhar(f, VISTAS, DADOS, dpi=100, exato=False)
    pagina.pixels()
    return pagina


def test_o_que_o_retoque_aceita():
    f = _figura()
    p = f.paineis[0]
    assert so_retoque(f, f)
    assert so_retoque(f, replace(f, paineis=(p.com_estilo_do_traco("t0", EstiloDoTraco(cor="#aa0000")),)))
    assert so_retoque(f, replace(f, paineis=(replace(p, legenda="livre", legenda_xy=(0.3, 0.4)),)))
    assert so_retoque(f, replace(f, paineis=(replace(p, deslocamentos=(("nome_x", 3.0, 0.0),)),)))
    # O que muda o leiaute ou os dados: a página de novo.
    assert not so_retoque(f, replace(f, paineis=(replace(p, legenda="fora_dir"),)))
    assert not so_retoque(f, replace(f, paineis=(replace(p, nome_x="Instante"),)))
    assert not so_retoque(f, replace(f, paineis=(p.com_estilo_do_traco("t0", EstiloDoTraco(marcador="o")),)))
    assert not so_retoque(f, replace(f, altura_mm=90.0))
    assert not so_retoque(f, replace(f, estilo=replace(Estilo(), texto_pt=9.0)))


@pytest.mark.parametrize(
    "mudar",
    [
        lambda p: p.com_estilo_do_traco(
            "t0", EstiloDoTraco(cor="#aa0000", espessura_pt=1.5, tracejado="--", nome="rede")
        ),
        lambda p: replace(p, legenda="livre", legenda_xy=(0.3, 0.35)),
        lambda p: replace(p, legenda="inf_esq"),
        lambda p: replace(p, deslocamentos=(("rotulo", 6.0, -3.0), ("nome_y", -4.0, 0.0))),
    ],
    ids=["traco", "legenda_livre", "legenda_no_canto", "deslocamentos"],
)
def test_a_pagina_retocada_e_a_desenhada_do_zero(mudar):
    antes = _figura(rotulo="(a)")
    depois = replace(antes, paineis=(mudar(antes.paineis[0]),))
    pagina = _desenhada(antes)
    assert retocar(pagina, antes, depois)
    retocada, do_zero = pagina.pixels(), _desenhada(depois).pixels()
    assert retocada.shape == do_zero.shape
    diferentes = np.any(retocada != do_zero, axis=2).mean()
    assert diferentes < 2e-4, diferentes
    # E de volta: desfazer também é um retoque.
    assert retocar(pagina, depois, antes)
    assert np.any(pagina.pixels() != _desenhada(antes).pixels(), axis=2).mean() < 2e-4


def test_a_legenda_que_a_pagina_nao_tem_pede_o_desenho():
    # Um traço só: a automática não desenha a legenda, e o canto escolhido precisa dela.
    vistas = {"v": _vista("v", TENSAO)}
    antes = Figura("f", "F", "ieee_1", paineis=(Painel("a", 0, 0, vista="v"),))
    depois = replace(antes, paineis=(replace(antes.paineis[0], legenda="sup_esq"),))
    pagina = dd.desenhar(antes, vistas, DADOS, dpi=80, exato=False)
    pagina.pixels()
    assert so_retoque(antes, depois) and not retocar(pagina, antes, depois)


def test_a_assinatura_dos_dados_colhidos():
    f = _figura()
    um, outro = dd.colher(f, VISTAS, DADOS), dd.colher(f, VISTAS, DADOS)
    assert um.assinatura() == outro.assinatura()
    assert dd.colher(f, VISTAS, Dados(100_000, janela=(0.0, 0.02))).assinatura() != um.assinatura()
