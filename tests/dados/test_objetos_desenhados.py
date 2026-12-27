"""Os objetos livres desenhados na página (docs/plan-v1.5.md, FIG-02 e FIG-03), sem Qt."""

import io
from typing import Any

import numpy as np
import pytest
from sh_analyzer_gui.dados import desenho_da_figura as dd
from sh_analyzer_gui.dados.desenho.formas import Contexto, girar_pontos, resolver
from sh_analyzer_gui.dados.desenho.texto_da_pagina import arrumar_o_texto
from sh_analyzer_gui.dados.figura import Estilo, Figura, Painel
from sh_analyzer_gui.dados.objetos_da_pagina import TIPOS, Objeto, Trecho, novo
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista

VISTAS = {"v": _vista("v", TENSAO, CORRENTE, sobrepor=True)}
CTX = Contexto(Estilo("Inter", texto_pt=10.0))


def _pagina(*objetos, dpi=100, **campos: Any):
    campos.setdefault("altura_mm", 60.0)
    f = Figura("f", "F", campos.pop("modelo", "ieee_1"), objetos=objetos, **campos)
    return dd.desenhar(f, VISTAS, Dados(5_000), dpi=dpi)


def _tinta(pagina, caixa=None) -> np.ndarray:
    """Onde a página não é branca (em mm, a caixa pedida)."""
    pixels = pagina.pixels()[..., :3]
    pintado = (pixels != 255).any(axis=2)
    if caixa is not None:
        k = pagina.mpl.dpi / 25.4
        x0, y0, x1, y1 = (round(v * k) for v in caixa)
        pintado = pintado[y0:y1, x0:x1]
    return pintado


@pytest.mark.parametrize("tipo", TIPOS)
def test_cada_tipo_aparece_dentro_da_caixa_dele(tipo, tmp_path):
    from PIL import Image

    campos: dict[str, Any] = {}
    if tipo == "imagem":
        Image.new("RGB", (40, 20), "#2266aa").save(tmp_path / "foto.png")
        campos["arquivo"] = str(tmp_path / "foto.png")
    o = novo(tipo, "o", 30.0, 25.0, **campos)
    paineis = (Painel("p", vista="v", caixa=(0.6, 0.6, 0.3, 0.3)),) if tipo == "legenda" else ()
    pagina = _pagina(o, paineis=paineis, livre=True)
    x, y, largura, altura = pagina.objetos["o"].resolvido.caixa
    assert _tinta(pagina, (x - 1, y - 1, x + largura + 1, y + altura + 1)).any()
    if tipo != "legenda":
        folga = 2.0
        tinta = _tinta(pagina)
        k = pagina.mpl.dpi / 25.4
        tinta[round((y - folga) * k) : round((y + altura + folga) * k), round((x - folga) * k) : round((x + largura + folga) * k)] = False  # fmt: skip
        assert not tinta.any()


def test_o_mesmo_desenho_vai_para_o_vetor(tmp_path):
    objetos = [novo(t, t, 5.0 + 5 * k, 5.0 + 3 * k) for k, t in enumerate(TIPOS) if t != "imagem"]
    pagina = _pagina(*objetos)
    for formato in ("pdf", "svg", "eps"):
        saida = io.BytesIO()
        with dd.no_estilo(pagina.rc):
            pagina.mpl.savefig(saida, format=formato)
        assert len(saida.getvalue()) > 2000


def test_o_texto_quebra_na_largura_e_a_matematica_fica_inteira():
    o = Objeto(
        "t", "texto", largura=30.0, altura=0.0, trechos=(Trecho("A tensão da rede e $V_{ef} = 127$ V na carga"),)
    )
    bloco = arrumar_o_texto(o, "Inter", 10.0, 85.0)
    assert len(bloco.linhas) >= 3 and all(linha.largura <= 85.0 for linha in bloco.linhas)
    escrito = [[p.texto for p in linha.pedacos] for linha in bloco.linhas]
    assert any("$V_{ef} = 127$" in p for linha in escrito for p in linha)
    # O que se escreveu está todo lá, na ordem.
    assert " ".join("".join(linha) for linha in escrito) == o.texto
    solto = arrumar_o_texto(o.com(trechos=(Trecho("uma\nduas"),)), "Inter", 10.0, None)
    assert [linha.pedacos[0].texto for linha in solto.linhas] == ["uma", "duas"]
    longo = arrumar_o_texto(o.com_texto("https://www.exemplo.com.br/um/caminho/comprido"), "Inter", 10.0, 60.0)
    assert len(longo.linhas) > 2 and all(linha.largura <= 60.0 for linha in longo.linhas)


def test_os_estilos_misturados_ficam_na_mesma_linha_de_base():
    o = Objeto(
        "t",
        "texto",
        largura=0.0,
        altura=0.0,
        trechos=(
            Trecho("THD"),
            Trecho("I", posicao="sub"),
            Trecho(" de "),
            Trecho("31,9 %", negrito=True, cor="#d97706"),
        ),
    )
    textos = [f for f in resolver(o, CTX).formas if f["tipo"] == "texto"]
    assert [t["texto"] for t in textos] == ["THD", "I", " de ", "31,9 %"]
    assert textos[0]["y"] == textos[2]["y"] == textos[3]["y"] < textos[1]["y"]  # o índice, mais embaixo
    assert textos[1]["tamanho"] == pytest.approx(6.5) and textos[3]["negrito"] and textos[3]["cor"] == "#d97706"
    assert [t["x"] for t in textos] == sorted(t["x"] for t in textos)


def test_a_caixa_do_texto_automatico_se_prende_no_alinhamento():
    for alinhamento, vertical, fx, fy in (("esquerda", "cima", 0, 0), ("centro", "meio", 0.5, 0.5), ("direita", "baixo", 1, 1)):  # fmt: skip
        o = Objeto("t", "texto", 40.0, 30.0, 0.0, 0.0, trechos=(Trecho("Um título"),), alinhamento=alinhamento, vertical=vertical)  # fmt: skip
        x, y, largura, altura = resolver(o, CTX).caixa
        assert (x + fx * largura, y + fy * altura) == pytest.approx((40.0, 30.0))


def test_o_giro_e_anti_horario_no_papel():
    assert girar_pontos([(1.0, 0.0)], (0.0, 0.0), 90.0)[0] == pytest.approx((0.0, -1.0))  # para cima
    linha = novo("linha", "l", 20.0, 30.0, largura=20.0, giro=90.0)
    pontos = resolver(linha, CTX).formas[0]["pontos"]
    assert pontos[0] == pytest.approx([30.0, 40.0]) and pontos[1] == pytest.approx([30.0, 20.0])


def test_o_bico_do_balao_chega_no_alvo_e_so_se_ele_esta_fora():
    o = novo("balao", "b", 20.0, 20.0, largura=30.0, altura=12.0, alvo=(70.0, 50.0))
    forma = resolver(o, CTX).formas[0]
    assert [70.0, 50.0] in [pytest.approx(p) for p in forma["pontos"]]
    dentro = resolver(o.com(alvo=(35.0, 25.0)), CTX).formas[0]
    assert all(20.0 - 1e-6 <= x <= 50.0 + 1e-6 for x, _y in dentro["pontos"])


def test_a_ordem_das_camadas_vale_no_desenho():
    a = Objeto("a", "retangulo", 10.0, 10.0, 30.0, 30.0, fundo="#ff0000", espessura_pt=0.0)
    b = Objeto("b", "retangulo", 20.0, 20.0, 30.0, 30.0, fundo="#0000ff", espessura_pt=0.0)
    p = Painel("p", vista="v", caixa=(0.15, 0.2, 0.5, 0.6))

    def cor(ordem, x, y):
        pagina = _pagina(a, b, paineis=(p,), livre=True, ordem=ordem)
        k = pagina.mpl.dpi / 25.4
        return tuple(int(v) for v in pagina.pixels()[round(y * k), round(x * k), :3])

    assert cor(("p", "a", "b"), 30, 30) == (0, 0, 255)
    assert cor(("p", "b", "a"), 30, 30) == (255, 0, 0)
    assert cor(("a", "b", "p"), 30, 14) == (255, 255, 255)  # o papel do painel, por cima dos dois


def test_o_fundo_o_oculto_e_o_degrade():
    pagina = _pagina(
        Objeto("d", "retangulo", 10.0, 10.0, 60.0, 20.0, fundo="#000000", fundo2="#ffffff", espessura_pt=0.0),
        Objeto("o", "elipse", 20.0, 35.0, 20.0, 20.0, fundo="#ff0000", oculto=True),
        fundo="#0f2747",
    )
    k = pagina.mpl.dpi / 25.4
    pixels = pagina.pixels()
    assert tuple(pixels[2, 2, :3]) == tuple(pixels[round(45 * k), round(30 * k), :3]) == (15, 39, 71)
    linha = pixels[round(20 * k), round(11 * k) : round(69 * k), 0].astype(int)
    assert linha[0] < 15 and linha[-1] > 240 and (np.diff(linha) >= 0).all()
    assert set(pagina.objetos) == {"d"}


def test_a_legenda_solta_mostra_as_curvas_como_elas_estao():
    from sh_analyzer_gui.dados.figura import EstiloDoTraco

    traco = VISTAS["v"].tracos[1].id
    p = Painel("p", vista="v", legenda="nenhuma", tracos=((traco, EstiloDoTraco("#009e73", 2.0, "--", nome="Carga")),))
    pagina = _pagina(novo("legenda", "l", 10.0, 5.0), paineis=(p,))
    formas = pagina.objetos["l"].resolvido.formas
    assert "Carga" in [f["texto"] for f in formas if f["tipo"] == "texto"]
    amostra = next(f for f in formas if f.get("cor") == "#009e73" and f["tipo"] == "caminho")
    assert amostra["espessura"] == 2.0 and len(amostra["tracejado"]) == 2


def test_a_imagem_que_sumiu_deixa_o_aviso_no_lugar():
    formas = resolver(novo("imagem", "i", 5.0, 5.0, arquivo="/nao/existe/foto.png"), CTX).formas
    assert "foto.png" in " ".join(f["texto"] for f in formas if f["tipo"] == "texto")
