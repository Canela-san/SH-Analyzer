"""A aparência de um traço (``dados/aparencia_do_traco.py``): os limites, o que vai para o projeto e a receita."""

from typing import Any

import pytest
from sh_analyzer_gui.dados.aparencia_do_traco import PALETAS, AparenciaDoTraco, AparenciaInvalida
from sh_analyzer_gui.dados.receita import ReceitaDoTraco, ReceitaInvalida


def test_a_de_fabrica_e_simples_e_nao_vai_para_o_projeto():
    a = AparenciaDoTraco()
    assert a.simples and a.para_dict() == {}
    receita = ReceitaDoTraco("f1", 0, "V", 0)
    assert "aparencia" not in receita.para_dict() and ReceitaDoTraco.de_dict(receita.para_dict()) == receita


def test_a_mudada_vai_e_volta():
    a = AparenciaDoTraco().com(cor="#FF8800", espessura=3, traco="proprio", limite=2, dos_dois_lados=True, ordem=1)
    assert a.cor == "#ff8800" and a.tracejado == (5.0, 3.0) and not a.simples
    assert a.para_dict() == {
        "cor": "#ff8800",
        "espessura": 3.0,
        "traco": "proprio",
        "padrao": [5.0, 3.0],
        "limite": 2.0,
        "dos_dois_lados": True,
        "ordem": 1,
    }
    receita = ReceitaDoTraco("f1", 0, "V", 0).com(aparencia=a)
    assert ReceitaDoTraco.de_dict(receita.para_dict()) == receita
    assert AparenciaDoTraco.de_dict({"espessura": 2, "de_uma_versao_nova": 1}) == AparenciaDoTraco(espessura=2)


def test_so_a_cor_e_a_ordem_ficam_no_caminho_rapido():
    assert AparenciaDoTraco(cor="#123456", ordem=-1).simples
    casos: tuple[dict[str, Any], ...] = (
        {"espessura": 2},
        {"opacidade": 0.5},
        {"traco": "tracejado"},
        {"desenho": "area"},
        {"contorno": True},
    )
    for campos in casos:
        assert not AparenciaDoTraco(**campos).simples


@pytest.mark.parametrize(
    "campos",
    [
        {"cor": "vermelho"},
        {"espessura": 0.5},
        {"espessura": 9},
        {"espessura": True},
        {"opacidade": 0},
        {"traco": "ondulado"},
        {"traco": "proprio", "padrao": (3,)},
        {"traco": "proprio", "padrao": (3, 0)},
        {"desenho": "nuvem"},
        {"marcador": "coracao"},
        {"ordem": 2},
        {"limite": float("nan")},
        {"contorno": 1},
    ],
)
def test_o_que_ela_recusa(campos):
    with pytest.raises(AparenciaInvalida):
        AparenciaDoTraco(**campos)


def test_a_receita_recusa_a_aparencia_estragada_do_projeto():
    dados = ReceitaDoTraco("f1", 0, "V", 0).para_dict() | {"aparencia": {"espessura": "grossa"}}
    with pytest.raises(ReceitaInvalida, match="aparência"):
        ReceitaDoTraco.de_dict(dados)


def test_as_paletas_tem_cores_que_a_aparencia_aceita():
    assert len(PALETAS) == 3
    for cores in PALETAS.values():
        assert len(cores) == 8 == len({AparenciaDoTraco(cor=c).cor for c in cores})
