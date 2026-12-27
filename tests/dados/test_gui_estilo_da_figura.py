"""O estilo de cada elemento da figura (F5.7; FG-02, FG-04, FG-05), sem Qt: o modelo (o estilo de cada traço, a
legenda, os nomes e os prefixos dos eixos, os modelos de estilo, a ida e a volta pelo projeto e o projeto da versão
5), cada propriedade nos artistas do Matplotlib, a matemática que não se desenha, a visão em cinza e com os
daltonismos e o pacote reproduzível com o estilo mudado (os mesmos pixels)."""

import json
from dataclasses import replace

import numpy as np
import pytest
from matplotlib.colors import to_hex
from sh_analyzer_gui.dados import desenho_da_figura as dd
from sh_analyzer_gui.dados import figura as fig
from sh_analyzer_gui.dados import visao_de_cores as vc
from sh_analyzer_gui.dados.figura import Estilo, EstiloDoTraco, Figura, FiguraInvalida, ModeloDeEstilo, Painel
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista
from test_gui_pacote import _empacotar, _refazer, _rgb

V_B = replace(TENSAO, nome="V_B", cor=2)
VISTAS = {"v": _vista("v", TENSAO, V_B, CORRENTE)}  # t0 e t1 na faixa 0, t2 (a corrente) na 1


def _figura(estilo: Estilo | None = None, **painel) -> Figura:
    figura = Figura("f", "Estilo", "ieee_1", paineis=(Painel("a", vista="v", **painel),))
    return figura if estilo is None else replace(figura, estilo=estilo)  # sem o estilo, o do modelo


def _desenhar(figura: Figura, vistas=VISTAS, dados=None):
    return dd.desenhar(figura, vistas, dados or Dados(20_000), dpi=100)


# ------------------------------------------------------------------ o modelo


def test_o_estilo_de_cada_traco_e_o_que_ele_recusa():
    p = Painel("a", vista="v").com_estilo_do_traco("t0", EstiloDoTraco(cor="#AA0000", marcador="o"))
    assert p.estilo_do_traco("t0") == EstiloDoTraco(cor="#aa0000", marcador="o") and p.estilo_do_traco("t9").vazio
    assert p.com_estilo_do_traco("t0", EstiloDoTraco()).tracos == ()  # vazio: volta ao da vista
    for criar, mensagem in [
        (lambda: EstiloDoTraco(cor="vermelho"), "cor inválida"),
        (lambda: EstiloDoTraco(espessura_pt=20), "fora de 0.1 a 10"),
        (lambda: EstiloDoTraco(tracejado="~"), "tracejado desconhecido"),
        (lambda: EstiloDoTraco(marcador="*"), "marcador desconhecido"),
        (lambda: Painel("a", legenda="no meio"), "legenda desconhecida"),
        (lambda: Painel("a", prefixo_y=2), "prefixo_y inválido"),
        (lambda: Estilo(legenda_pt=500), "fora de 4 a 400"),
        (lambda: Estilo(grade="sim"), "verdadeiro ou falso"),  # pyright: ignore[reportArgumentType]  # o tipo errado, de propósito
        (lambda: ModeloDeEstilo("  ", Estilo()), "sem nome"),
    ]:
        with pytest.raises(FiguraInvalida, match=mensagem):
            criar()


def test_o_estilo_vai_e_volta_pelo_projeto_e_o_da_versao_5():
    figura = _figura(
        Estilo("Inter", legenda_pt=6.5, marcas_para_dentro=False, moldura=False, grade=True),
        tracos=(("t0", EstiloDoTraco("#000000", 1.5, ":", "s", "$V_{AB}$")),),
        legenda="fora_acima",
        nome_x="Instante",
        nome_y="",
        prefixo_x=-6,
        prefixo_y=3,
        limites_y=(-1.0, 2.0),
    )
    dados = json.loads(json.dumps(fig.para_dict(figura, lambda v: {})))
    assert dados["paineis"][0]["tracos"] == {
        "t0": {"cor": "#000000", "espessura_pt": 1.5, "tracejado": ":", "marcador": "s", "nome": "$V_{AB}$"}
    }
    assert fig.de_dict(dados, "a figura", lambda v, o: pytest.fail("a figura não tem vista congelada")) == figura
    # Um estilo da versão 5 não tem o tamanho da legenda: ela fica do tamanho do texto, como era desenhada.
    antigo = {"id": "f", "nome": "F", "modelo": "fapesp", "estilo": {"familia": "STIX", "texto_pt": 9.5}}
    assert (
        fig.de_dict(antigo, "a figura", lambda v, o: pytest.fail("a figura não tem vista congelada")).estilo.legenda_pt
        == 9.5
    )


def test_os_modelos_de_estilo_em_json():
    a, b = ModeloDeEstilo("Revista", Estilo(grade=True)), ModeloDeEstilo("Slide", Estilo("Inter", texto_pt=16))
    dados = fig.modelos_de_estilo_para_json([a, b])
    # O que não vale (de outra versão, escrito à mão) fica de fora; o mesmo nome duas vezes vale o último.
    dados += [{"nome": "quebrado", "estilo": {"familia": "Comic"}}, "lixo", {"nome": "Revista", "estilo": {}}]
    assert fig.modelos_de_estilo_de_json(dados) == [b, ModeloDeEstilo("Revista", Estilo())]
    assert fig.modelos_de_estilo_de_json("nada") == []


# ------------------------------------------------------------------ o desenho


def test_cada_propriedade_do_traco_no_desenho():
    figura = _figura(
        tracos=(("t0", EstiloDoTraco("#112233", 2.0, "-.", "D", "Fase $A$")), ("t1", EstiloDoTraco(marcador="x")))
    )
    pagina = _desenhar(figura)
    va, vb = pagina.mpl.axes[0].lines
    assert (to_hex(va.get_color()), va.get_linewidth(), va.get_linestyle(), va.get_marker(), va.get_label()) == (
        "#112233",
        2.0,
        "-.",
        "D",
        "Fase $A$",
    )
    assert va.get_markersize() == pytest.approx(2.5 + 2.5 * 2.0)
    # Os marcadores espaçados (dez por eixo) e defasados entre os dois traços que os têm.
    assert va.get_markevery() == (0.0, 0.1) and vb.get_markevery() == pytest.approx((0.05, 0.1))
    assert vb.get_linewidth() == figura.estilo.linha_pt and vb.get_label() == "V_B"
    (corrente,) = pagina.mpl.axes[1].lines
    assert corrente.get_marker() == "None" and corrente.get_markevery() is None


def test_a_legenda_automatica_e_a_mesma_em_todo_dpi_e_foge_do_inset():
    """O canto da automática sai dos dados numa grade grossa (o "best" do Matplotlib decidia pelos vértices da
    redução M4, diferentes em cada dpi: a PNG e o PDF punham a legenda em cantos diferentes), e não cai no inset."""
    from sh_analyzer_gui.dados.figura import Inset

    cantos = {
        dd.desenhar(_figura(), VISTAS, Dados(20_000), dpi=dpi).mpl.axes[0].get_legend()._loc  # pyright: ignore[reportAttributeAccessIssue]  # sem leitura pública
        for dpi in (72, 100, 150, 300)
    }
    assert len(cantos) == 1
    for canto, proibido in (("sup_esq", 2), ("sup_dir", 1), ("inf_esq", 3)):
        figura = _figura(inset=Inset((0.01, 0.02), canto=canto))
        assert dd.desenhar(figura, VISTAS, Dados(20_000), dpi=100).mpl.axes[0].get_legend()._loc != proibido  # pyright: ignore[reportAttributeAccessIssue]  # sem leitura pública


@pytest.mark.parametrize(
    ("legenda", "eixo", "loc", "fora"),
    [
        ("melhor", 0, 0, False),
        ("sup_esq", 0, 2, False),
        ("inf_dir", 1, 4, False),
        ("fora_dir", 0, 2, True),
        ("fora_acima", 0, 4, True),
    ],
)
def test_a_legenda_em_cada_lugar(legenda, eixo, loc, fora):
    pagina = _desenhar(_figura(legenda=legenda))
    pagina.pixels()
    leg = pagina.mpl.axes[eixo].get_legend()
    assert leg is not None and (leg._loc in (1, 2, 3, 4) if legenda == "melhor" else leg._loc == loc)
    textos = [t.get_text() for t in leg.get_texts()]
    if fora:  # uma só, com os traços das duas faixas, fora do eixo de cima
        assert textos == ["V_A", "V_B", "I_A"] and pagina.mpl.axes[1].get_legend() is None
        caixa, eixo_ = leg.get_window_extent(), pagina.mpl.axes[0].get_window_extent()
        assert caixa.x0 > eixo_.x1 if legenda == "fora_dir" else caixa.y0 >= eixo_.y1
        assert leg._ncols == (3 if legenda == "fora_acima" else 1)
    else:  # a automática só com dois traços no eixo; um canto escolhido, também com um
        assert textos == (["V_A", "V_B"] if eixo == 0 else ["I_A"])
    assert all(e.get_legend() is None for e in _desenhar(_figura(legenda="nenhuma")).mpl.axes)


def test_os_nomes_os_prefixos_e_os_limites_dos_eixos():
    vistas = {"v": _vista("v", TENSAO)}
    pagina = _desenhar(
        _figura(
            nome_x="Instante",
            nome_y="$V_{AB}$",
            prefixo_x=-6,
            prefixo_y=-3,
            limites_x=(0.0, 0.01),
            limites_y=(-250.0, 250.0),
        ),
        vistas,
    )
    (ax,) = pagina.mpl.axes
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Instante (µs)", "$V_{AB}$ (mV)")
    assert ax.get_xlim() == pytest.approx((0.0, 10_000.0)) and ax.get_ylim() == pytest.approx((-250e3, 250e3))
    x, y = ax.lines[0].get_data()
    x, y = np.asarray(x), np.asarray(y)
    assert x.max() < 10_010.0 and np.abs(y).max() > 1000  # os dados em µs (e uma amostra além) e em mV
    e = pagina.eixos["a"]
    assert (e.x, e.unidade_x, e.y, e.unidade_y, e.nome_y) == ((0.0, 0.01), "s", (-250.0, 250.0), "V", "Tensão")
    # Sem rótulo ("" no nome); o y de um painel com duas faixas fica o de cada uma.
    pagina = _desenhar(_figura(nome_x="", nome_y="Outro", prefixo_y=3))
    assert pagina.mpl.axes[-1].get_xlabel() == "" and pagina.mpl.axes[0].get_ylabel() == "Tensão (kV)"
    assert pagina.eixos["a"].y is None and pagina.eixos["a"].faixas == 2


def test_o_estilo_da_figura_nos_parametros():
    estilo = Estilo(legenda_pt=6.0, marcas_para_dentro=False, moldura=False, grade=True)
    pagina = _desenhar(_figura(estilo, legenda="sup_dir"))
    pagina.pixels()
    ax = pagina.mpl.axes[0]
    assert ax.get_legend().get_texts()[0].get_fontsize() == 6.0
    assert not ax.spines["top"].get_visible() and not ax.spines["right"].get_visible()
    assert ax.xaxis.get_major_ticks()[0].tick1line.get_marker() == 3  # TICKDOWN: para fora
    assert not ax.xaxis.get_major_ticks()[0].tick2line.get_visible()
    assert any(t.gridline.get_visible() for t in ax.xaxis.get_major_ticks())
    padrao = _desenhar(_figura()).mpl.axes[0]
    padrao.figure.canvas.draw()
    assert padrao.spines["top"].get_visible() and not padrao.xaxis.get_major_ticks()[0].gridline.get_visible()


def test_a_matematica_que_nao_se_desenha_sai_como_foi_escrita():
    assert dd.erro_no_texto("$\\Delta t$ = 1 ms") is None and dd.erro_no_texto("R$ 5") is None
    assert dd.erro_no_texto("$\\naoexiste$") is not None
    pagina = _desenhar(
        _figura(nome_y="$\\naoexiste$", rotulo="$(a$)$", tracos=(("t0", EstiloDoTraco(nome="$x^$")),)),
        {"v": _vista("v", TENSAO)},
    )
    pagina.pixels()  # não derruba o desenho
    ax = pagina.mpl.axes[0]
    assert ax.get_ylabel() == "\\$\\naoexiste\\$ (kV)" and ax.lines[0].get_label() == "\\$x^\\$"


# ------------------------------------------------------------------ a visão de cores


def test_a_visao_em_cinza_e_com_daltonismo():
    vermelho, verde, azul, branco = [255, 0, 0, 255], [0, 160, 0, 255], [0, 0, 255, 255], [255, 255, 255, 128]
    pagina = np.array([[vermelho, verde, azul, branco]], dtype=np.uint8)
    assert vc.simular(pagina, "normal") is pagina
    cinza = vc.simular(pagina, "cinza")
    assert np.all(cinza[..., 0] == cinza[..., 1]) and np.all(cinza[..., 1] == cinza[..., 2])
    assert cinza[0, :, 0].tolist() == [127, 137, 76, 255] and cinza[0, 3, 3] == 128  # a luminância, o alfa
    distancia = {
        v: float(
            np.abs(vc.simular(pagina, v)[0, 0, :3].astype(int) - vc.simular(pagina, v)[0, 1, :3].astype(int)).sum()
        )
        for v in vc.MATRIZES
    }
    normal = float(np.abs(pagina[0, 0, :3].astype(int) - pagina[0, 1, :3].astype(int)).sum())
    # O vermelho e o verde quase se confundem sem o vermelho ou o verde; sem o azul, ficam distintos.
    assert distancia["deuteranopia"] < normal / 3 and distancia["protanopia"] < normal / 3
    assert distancia["tritanopia"] > normal / 2
    assert vc.simular(pagina, "deuteranopia")[0, 3, :3].tolist() == [255, 255, 255]  # o branco fica
    with pytest.raises(ValueError, match="visão desconhecida"):
        vc.simular(pagina, "sépia")


# ------------------------------------------------------------------ o pacote


def test_o_pacote_refaz_o_estilo_com_os_mesmos_pixels(tmp_path, monkeypatch):
    import test_gui_pacote

    estilo = Estilo("Inter", legenda_pt=6.0, marcas_para_dentro=False, moldura=False, grade=True)
    figura = _figura(
        estilo,
        legenda="fora_acima",
        nome_x="$t$",
        prefixo_y=-3,
        tracos=(("t0", EstiloDoTraco("#000000", 1.2, "--", "o", "$V_A$")), ("t2", EstiloDoTraco(marcador="^"))),
    )
    monkeypatch.setitem(test_gui_pacote.CASOS, "estilo", lambda: (figura, VISTAS, Dados(50_000)))
    _figura_, pasta, nomes = _empacotar(tmp_path, "estilo")
    assert any("/fontes/Inter" in n for n in nomes)
    resultado = _refazer(pasta)
    assert resultado.returncode == 0, resultado.stderr
    assert "os mesmos pixels da figura.png" in resultado.stdout
    assert np.array_equal(_rgb(pasta / "figura.png"), _rgb(pasta / "figura_refeita.png"))


# ------------------------------------------------------------------ as paletas e os eixos (docs/gui-melhorias.md, 5.4)


def test_as_paletas_mudam_os_tracos_da_figura_inteira():
    from sh_analyzer_gui.dados.figura import CINZAS, OKABE_ITO

    def linhas(pagina):
        return [
            ln
            for ax in pagina.mpl.axes
            for ln in ax.get_lines()
            if ln.get_label() and not ln.get_label().startswith("_")
        ]

    sem = linhas(_desenhar(_figura()))
    okabe = linhas(_desenhar(_figura(Estilo(paleta="okabe_ito"))))
    assert [to_hex(ln.get_color()) for ln in okabe] == list(OKABE_ITO[:3])
    assert [to_hex(ln.get_color()) for ln in sem] != [to_hex(ln.get_color()) for ln in okabe]
    cinza = linhas(_desenhar(_figura(Estilo(paleta="cinza"))))
    assert [(to_hex(ln.get_color()), ln.get_linestyle()) for ln in cinza] == [
        (c, {"-": "-", "--": "--", ":": ":", "-.": "-."}[t]) for c, t in CINZAS[:3]
    ]
    viridis = {to_hex(ln.get_color()) for ln in linhas(_desenhar(_figura(Estilo(paleta="viridis"))))}
    assert len(viridis) == 3
    # O estilo de um traço no painel ainda ganha da paleta.
    p = _figura(Estilo(paleta="okabe_ito"))
    p = p.com(paineis=(p.paineis[0].com_estilo_do_traco("t0", EstiloDoTraco(cor="#aa0000")),))
    assert to_hex(linhas(_desenhar(p))[0].get_color()) == "#aa0000"
    with pytest.raises(FiguraInvalida, match="paleta desconhecida"):
        Estilo(paleta="arco-íris")


def test_os_eixos_a_escala_os_numeros_as_marcas_menores_e_a_ordem_harmonica():
    from sh_analyzer_gui.dados.espectros import Desenho, Marcas
    from sh_analyzer_gui.dados.piramide import construir

    vistas = {"e": _vista("e", TENSAO, tipo="espectro", frequencia_log=False)}
    niveis = 1e-3 + np.abs(np.random.default_rng(3).standard_normal(4001))  # em amplitude: o log y vale
    niveis[600] = 50.0
    dados = Dados(1000, espectro=Desenho(niveis, construir(niveis)[0], Marcas((), float("nan"), ()), 0.0, 5.0))

    def espectro(estilo=None, **painel):
        f = Figura("f", "Eixos", "ieee_1", paineis=(Painel("a", vista="e", **painel),))
        f = f if estilo is None else replace(f, estilo=estilo)
        pagina = _desenhar(f, vistas, dados)
        pagina.pixels()
        return pagina.mpl.axes[0]

    linear = espectro()
    assert linear.get_xscale() == "linear" and linear.get_yscale() == "linear"
    log = espectro(escala_x="log", escala_y="log")
    assert log.get_xscale() == "log" and log.get_yscale() == "log" and log.get_ylim()[0] > 0
    cientifico = espectro(numeros_y="casas_2")
    marcas = [t.get_text() for t in cientifico.get_yticklabels() if t.get_text()]
    assert marcas and all("," in m and len(m.split(",")[1]) == 2 for m in marcas)
    menores = espectro(Estilo(marcas_menores=True))
    assert len(menores.yaxis.get_minorticklocs()) > len(menores.yaxis.get_majorticklocs())
    harmonica = espectro(eixo_de_cima="ordem_60")
    (em_cima,) = [c for c in harmonica.child_axes]
    assert "Ordem harmônica (60 Hz)" in em_cima.get_xlabel()
    with pytest.raises(FiguraInvalida, match="escala_y desconhecido"):
        Painel("a", escala_y="raiz")
    # Vão e voltam pelo projeto.
    f = Figura(
        "f",
        "Eixos",
        "ieee_1",
        estilo=Estilo(paleta="cinza", marcas_menores=True),
        paineis=(Painel("a", vista="e", escala_x="log", numeros_y="engenharia", eixo_de_cima="ordem_50"),),
    )
    assert (
        fig.de_dict(fig.para_dict(f, lambda v: {}), "f", lambda v, o: pytest.fail("a figura não tem vista congelada"))
        == f
    )


def test_a_paleta_do_aplicativo_e_a_do_tema_claro():
    """A camada de dados copia as cores dos traços do tema claro (ela não importa o tema): as duas iguais."""
    from sh_analyzer_gui.tema.tokens import CLARO

    assert fig.DO_APLICATIVO == CLARO.tracos


def test_a_figura_com_uma_familia_que_saiu_abre_com_a_inter():
    """VIS-08: a IBM Plex Sans saiu do aplicativo na v1.2; o estilo de um projeto antigo que a usava abre com a Inter."""
    from sh_analyzer_gui.dados.figura import estilo_de_dict

    assert estilo_de_dict({"familia": "IBM Plex Sans", "texto_pt": 9.0}, "o estilo").familia == "Inter"
