"""O que anda no tempo com o recorte de uma captura (dados/recorte.py; DAD-01), sem Qt."""

import pytest
from sh_analyzer_gui.dados.anotacoes import Anotacao
from sh_analyzer_gui.dados.figura import Inset, Painel
from sh_analyzer_gui.dados.projeto import TracoSalvo, VistaSalva
from sh_analyzer_gui.dados.receita import ReceitaDoTraco
from sh_analyzer_gui.dados.recorte import TrechoRecortado, nome_do_recorte, vista_do_tempo

TRECHO = TrechoRecortado("a", "n", 1_800.3, 10.0)


def receita(fonte="a", **campos):
    return ReceitaDoTraco(fonte, 0, "x", 0, **campos)


def vista(id_, *fontes, tipo="tempo", **campos):
    return VistaSalva(
        id_, id_, tipo, tuple(TracoSalvo(f"{id_}{i}", receita(f)) for i, f in enumerate(fontes)), **campos
    )


def test_a_vista_so_da_captura_anda_e_a_que_tem_outras_nao():
    assert TRECHO.andar(["a", "a"]) == -1_800.3
    assert TRECHO.andar(["a", "b"]) == TRECHO.andar(["b"]) == TRECHO.andar([]) == 0.0


def test_o_traco_anda_so_onde_a_vista_fica():
    andou = TRECHO.receita(receita(deslocamento_s=0.1), -1_800.3)
    assert (andou.fonte, andou.deslocamento_s) == ("n", 0.1)  # exato: nenhuma conta no meio
    ficou = TRECHO.receita(receita(deslocamento_s=0.1), 0.0)
    assert ficou.deslocamento_s == pytest.approx(1_800.4)
    assert TRECHO.receita(receita("b"), 0.0) == receita("b")


def test_as_anotacoes_andam_e_as_de_fora_saem():
    def em(x0, x1=None, tipo="regiao"):
        return Anotacao(f"{tipo}{x0}", tipo, x0, x1=x1)

    dentro, atravessa, fora = em(1_802.3, 1_803.3), em(1_790.0, 1_801.3), em(10.0, 20.0)
    nivel = Anotacao("nivel", "nivel", 5.0, 120.0)
    traco = Anotacao("d", "desenho", 0.0, pontos=((1_801.3, 0.0), (1_802.3, 1.0)))
    todas = (dentro, atravessa, fora, nivel, traco)
    novas = TRECHO.anotacoes(todas, -1_800.3)
    assert [a.id for a in novas] == [dentro.id, atravessa.id, "nivel", "d"]
    assert (novas[0].x0, novas[0].x1) == (pytest.approx(2.0), pytest.approx(3.0))
    assert novas[3].pontos[1][0] == pytest.approx(2.0)
    assert TRECHO.de_fora(todas, -1_800.3) == (fora,)
    assert TRECHO.anotacoes(todas, 0.0) == todas and TRECHO.de_fora(todas, 0.0) == ()


def test_a_janela_e_os_cursores_ficam_dentro_da_captura_nova():
    assert TRECHO.janela((1_801.3, 1_803.3), -1_800.3) == (pytest.approx(1.0), pytest.approx(3.0))
    assert TRECHO.janela((0.0, 3_600.0), -1_800.3) == (0.0, 10.0)
    assert TRECHO.janela((0.0, 20.0), -1_800.3) == (0.0, 10.0)  # nada do trecho: ele inteiro
    assert TRECHO.janela((0.0, 20.0), 0.0) == (0.0, 20.0)
    assert TRECHO.cursores([1_800.3, 1_810.3], -1_800.3) == [0.0, pytest.approx(10.0)]
    assert TRECHO.cursores([5.0, 1_803.3], -1_800.3) == [0.0, pytest.approx(3.0)]


def test_os_paineis_das_figuras():
    vistas = {
        "t": vista("t", "a"),
        "mista": vista("mista", "a", "b"),
        "e": vista("e", tipo="espectro"),
        "m": vista("m", tipo="bandas", opcoes={"vista_de_tempo": "t"}),
    }
    andares = {"t": -1_800.3, "mista": 0.0}
    painel = Painel("p", vista="t", limites_x=(1_801.3, 1_802.3), inset=Inset((1_801.5, 1_801.6)))
    novo = TRECHO.painel(painel, vistas, andares)
    assert novo.limites_x == pytest.approx((1.0, 2.0)) and novo.inset.limites_x == pytest.approx((1.2, 1.3))
    assert not TRECHO.painel_de_fora(novo)
    assert TRECHO.painel(Painel("p", vista="m", limites_x=(1_801.3, 1_802.3)), vistas, andares).limites_x[0] < 2
    for fica in (
        Painel("p", vista="mista", limites_x=(1.0, 2.0)),
        Painel("p", vista="e", limites_x=(50.0, 60.0)),
        Painel("p"),
    ):
        assert TRECHO.painel(fica, vistas, andares) is fica
    de_fora = TRECHO.painel(Painel("p", vista="t", limites_x=(0.0, 1.0)), vistas, andares)
    assert TRECHO.painel_de_fora(de_fora)
    # O congelado é uma vista à parte: os traços dele também passam para a captura nova.
    congelado = TRECHO.painel(Painel("p", congelado=vista("t", "a"), limites_x=(1_801.3, 1_802.3)), vistas, andares)
    assert congelado.congelado.tracos[0].receita.fonte == "n" and congelado.limites_x[0] == pytest.approx(1.0)
    espectro = TRECHO.painel(Painel("p", congelado=vista("e", "a", tipo="espectro"), limites_x=(5.0, 9.0)), {}, {})
    assert espectro.limites_x == (5.0, 9.0) and espectro.congelado.tracos[0].receita.fonte == "n"


def test_a_vista_do_tempo_de_cada_vista():
    vistas = {"t": vista("t"), "u": vista("u"), "e": vista("e", tipo="espectro")}
    assert vista_do_tempo(vistas["u"], vistas) == "u"
    assert vista_do_tempo(vistas["e"], vistas) == "t"
    assert vista_do_tempo(vista("x", tipo="bandas", opcoes={"vista_de_tempo": "u"}), vistas) == "u"


def test_o_nome_do_arquivo_nao_cai_num_que_existe(tmp_path):
    origem = tmp_path / "rede.bin"
    nome = nome_do_recorte(origem, 1_800.0, 1_810.25, ".bin")
    assert nome == tmp_path / "rede 1800-1810.25 s.bin"
    nome.touch()
    assert nome_do_recorte(origem, 1_800.0, 1_810.25, ".bin").name == "rede 1800-1810.25 s (2).bin"


def test_os_tracos_de_um_canal_que_saiu():
    so_o_0 = TrechoRecortado("a", "n", 0.0, 10.0, frozenset({0}))
    assert not so_o_0.sai(receita()) and so_o_0.sai(ReceitaDoTraco("a", 1, "y", 0))
    assert not so_o_0.sai(ReceitaDoTraco("b", 1, "y", 0)) and not TRECHO.sai(ReceitaDoTraco("a", 1, "y", 0))
