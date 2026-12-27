"""O mapa da página desenhada (``dados/mapa_da_pagina.py``, docs/gui-melhorias.md 5.2), sem Qt: onde fica cada coisa
que o mouse escolhe; as contas do arrasto (os pixels nas unidades do eixo, os limites arrastados e ampliados, os pesos
da grade); e o que o arrasto grava, desenhado: a legenda livre, os textos deslocados e os pesos das linhas."""

import math
from dataclasses import replace

import numpy as np
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg, RendererAgg
from sh_analyzer_gui.dados import desenho_da_figura as dd
from sh_analyzer_gui.dados.anotacoes import Anotacao
from sh_analyzer_gui.dados.figura import EstiloDoTraco, Figura, FiguraInvalida, Inset, Painel, usa_o_estudio
from sh_analyzer_gui.dados.mapa_da_pagina import MapaDoEixo, pesos_arrastados
from sh_analyzer_gui.dados.retoque import so_retoque
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista


def _pagina(**do_painel):
    dados = Dados(100_000, janela=(0.0, 0.01))
    vista = replace(
        _vista("v", TENSAO, replace(CORRENTE, canal=0, nome="V_B"), sobrepor=True),
        anotacoes=(Anotacao("n1", "texto", 0.004, 100.0, texto="pico"),),
    )
    f = Figura(
        "f",
        "F",
        "ieee_1",
        altura_mm=110.0,
        linhas=2,
        paineis=(Painel("a", 0, 0, vista="v", inset=Inset((0.002, 0.003)), **do_painel), Painel("b", 1, 0, vista="v")),
    )
    pagina = dd.desenhar(f, {"v": vista}, dados, dpi=100)
    pagina.pixels()
    return f, pagina


def test_o_mapa_acha_cada_coisa_da_pagina():
    _f, pagina = _pagina()
    elementos = pagina.elementos()
    tipos = {(e.tipo, e.painel) for e in elementos}
    for tipo in ("eixo", "rotulo", "nome_x", "nome_y", "legenda", "entrada", "anotacao", "inset"):
        assert (tipo, "a") in tipos, tipo
    assert ("divisao_linha", "") in tipos and ("fundo", "") in tipos
    por = {(e.tipo, e.painel, e.chave): e for e in elementos}
    eixo = por[("eixo", "a", "0")]
    # Cada coisa dentro da página e a anotação dentro do eixo dela; as entradas pelo traço.
    for e in elementos:
        x0, y0, x1, y1 = e.caixa
        assert 0 <= x0 <= x1 <= pagina.mpl.bbox.width + 1 and 0 <= y0 <= y1 <= pagina.mpl.bbox.height + 1
    nota = por[("anotacao", "a", "n1")]
    assert eixo.caixa[0] <= nota.caixa[0] and nota.caixa[3] <= eixo.caixa[3] and nota.editavel
    assert {e.chave for e in elementos if e.tipo == "entrada" and e.painel == "a"} == {"t0", "t1"}
    # A divisão fica entre os dois painéis: embaixo do (a), em cima do (b).
    divisao = por[("divisao_linha", "", "1")]
    assert pagina.paineis["a"][3] <= divisao.caixa[1] <= pagina.paineis["b"][1]
    # O clique prefere a entrada à legenda, e o texto ao eixo.
    ordem = [e.tipo for e in elementos]
    assert ordem.index("entrada") < ordem.index("legenda") < ordem.index("eixo")
    # O mapa do eixo: os limites nas unidades sem prefixo (o tempo em s, a tensão em V), e o arrasto só no x e no y
    # de um eixo só.
    assert eixo.eixo.x == pytest.approx((0.0, 0.01)) and eixo.eixo.arrasta_x and eixo.eixo.arrasta_y


def test_as_contas_do_mapa_do_eixo():
    linear = MapaDoEixo((100.0, 50.0, 300.0, 150.0), (0.0, 10.0), (-1.0, 1.0))
    assert linear.dados(200.0, 100.0) == pytest.approx((5.0, 0.0))
    assert linear.fracao(150.0, 75.0) == pytest.approx((0.25, 0.75))
    assert linear.mover(5.0, 0.0, 20.0, -25.0) == pytest.approx((6.0, 0.5))
    # Arrastar os dados para a direita e para baixo: os limites andam para a esquerda e para cima.
    x, y = linear.arrastado(20.0, 25.0)
    assert x == pytest.approx((-1.0, 9.0)) and y == pytest.approx((-0.5, 1.5))
    x, y = linear.ampliado(200.0, 100.0, 0.5)
    assert x == pytest.approx((2.5, 7.5)) and y == pytest.approx((-0.5, 0.5))
    # No log, as contas nas décadas: meio eixo de 10 Hz a 10 kHz é uma década e meia.
    log = MapaDoEixo((0.0, 0.0, 300.0, 100.0), (10.0, 10_000.0), (0.0, 1.0), log_x=True)
    assert log.dados(100.0, 0.0)[0] == pytest.approx(100.0)
    assert log.mover(100.0, 0.0, 100.0, 0.0)[0] == pytest.approx(1000.0)
    assert log.arrastado(100.0, 0.0)[0] == pytest.approx((1.0, 1000.0))


def test_os_pesos_da_grade_arrastados():
    # Duas linhas iguais numa grade de 200 px: descer a divisão 20 px faz a de cima 1,2 e a de baixo 0,8.
    assert pesos_arrastados((), 2, 1, 20.0, 200.0) == pytest.approx((1.2, 0.8))
    # Cada uma com pelo menos um décimo da média; de volta ao meio, os pesos somem (todas iguais).
    assert min(pesos_arrastados((), 2, 1, 500.0, 200.0)) == pytest.approx(0.1)
    assert pesos_arrastados((1.2, 0.8), 2, 1, -20.0, 200.0) == ()
    assert pesos_arrastados((), 3, 2, 30.0, 300.0) == pytest.approx((1.0, 1.3, 0.7))


def _renderizador(pagina) -> RendererAgg:
    """O renderizador da página desenhada (ela é desenhada no Agg)."""
    canvas = pagina.mpl.canvas
    assert isinstance(canvas, FigureCanvasAgg)
    return canvas.get_renderer()


def test_a_legenda_livre_os_textos_deslocados_e_os_pesos():
    _f, livre = _pagina(legenda="livre", legenda_xy=(0.3, 0.6), deslocamentos=(("rotulo", 10.0, -5.0),))
    _f, normal = _pagina()
    ax = livre.mpl.axes[0]
    caixa = ax.get_legend().get_window_extent(_renderizador(livre))
    fx, fy = ax.transAxes.inverted().transform(((caixa.x0 + caixa.x1) / 2, (caixa.y0 + caixa.y1) / 2))
    assert (fx, fy) == pytest.approx((0.3, 0.6), abs=0.01)
    # O rótulo andou 10 pt para a direita e 5 para baixo (a 100 dpi, 13,9 px e 6,9 px).
    r = _renderizador(livre)
    t1 = dd.titulo_do_eixo(livre.mpl.axes[0]).get_window_extent(r)
    t0 = dd.titulo_do_eixo(normal.mpl.axes[0]).get_window_extent(_renderizador(normal))
    assert dd.titulo_do_eixo(livre.mpl.axes[0]).get_text() == "(a)"
    assert (t1.x0 - t0.x0, t1.y0 - t0.y0) == pytest.approx((10 / 72 * 100, -5 / 72 * 100), abs=0.6)
    # A linha de cima com o dobro da altura da de baixo.
    dados = Dados(100_000, janela=(0.0, 0.01))
    f = Figura(
        "f",
        "F",
        "ieee_1",
        altura_mm=120.0,
        linhas=2,
        pesos_das_linhas=(2.0, 1.0),
        paineis=(Painel("a", 0, 0, vista="v"), Painel("b", 1, 0, vista="v")),
    )
    pagina = dd.desenhar(f, {"v": _vista("v", TENSAO)}, dados, dpi=100)
    a, b = (ax.get_position().height for ax in pagina.mpl.axes)
    assert a / b == pytest.approx(2.0, rel=0.15)


def test_o_que_cada_gesto_grava():
    from sh_analyzer_gui.areas.figuras import edicao_na_pagina as edicao

    f, pagina = _pagina()
    por = {(e.tipo, e.painel, e.chave): e for e in pagina.elementos()}
    nota = Anotacao("n1", "texto", 0.004, 100.0, texto="pico")
    anotacoes_de = lambda _p: (nota,)  # noqa: E731
    tamanho = (pagina.mpl.bbox.width, pagina.mpl.bbox.height)

    def arrastar(e, dx, dy, modo="mover", anotacoes=anotacoes_de):
        return edicao.arrastar(f, e, dx, dy, modo, dpi=100.0, pagina_px=tamanho, anotacoes_de=anotacoes)

    # A anotação anda nas unidades do eixo (um décimo da largura do eixo é um décimo da janela de 10 ms).
    e = por[("anotacao", "a", "n1")]
    largura = e.eixo.caixa[2] - e.eixo.caixa[0]
    m = arrastar(e, largura / 10, 0.0)
    assert m.painel.id == "a" and m.anotacoes[0].x0 == pytest.approx(0.005) and m.anotacoes[0].y0 == 100.0
    assert arrastar(e, 10, 0, anotacoes=lambda _p: (replace(nota, travada=True),)) is None
    # O inset anda e muda de tamanho pelo canto (o de cima fica onde estava).
    e = por[("inset", "a", "0")]
    altura = e.eixo.caixa[3] - e.eixo.caixa[1]
    x0, y0, w, h = f.paineis[0].inset.posicao
    movido = arrastar(e, -largura / 10, altura / 10).figura.paineis[0].inset.livre
    assert movido == pytest.approx((x0 - 0.1, y0 - 0.1, w, h), abs=1e-3)
    maior = arrastar(e, largura / 10, altura / 10, "tamanho").figura.paineis[0].inset.livre
    assert maior == pytest.approx((x0, y0 - 0.1, w + 0.1, h + 0.1), abs=1e-3)
    # A divisão entre as linhas: os pesos; a borda de baixo: a altura (100 dpi: 1 mm é 3,94 px).
    assert arrastar(por[("divisao_linha", "", "1")], 0, 20).figura.pesos_das_linhas[0] > 1.0
    assert arrastar(por[("fundo", "", "")], 0, 100 / 25.4 * 10).figura.altura_mm == pytest.approx(120.0)
    # A edição: o nome do eixo abre sem a unidade; o mesmo texto não é um passo.
    nome_x = por[("nome_x", "a", "")] if ("nome_x", "a", "") in por else por[("nome_x", "b", "")]
    assert edicao.texto_para_editar(f, nome_x, anotacoes_de) == "Tempo"
    assert edicao.editar_texto(f, nome_x, "Tempo", anotacoes_de) is None
    assert edicao.editar_texto(f, por[("anotacao", "a", "n1")], "vale", anotacoes_de).anotacoes[0].texto == "vale"


def test_o_clique_acha_a_curva_e_os_numeros_do_eixo():
    """FIG-05: a barra é a do que foi clicado. A curva se acha pela distância até ela, e não pela caixa."""
    _f, pagina = _pagina()
    por = {(e.tipo, e.painel, e.chave): e for e in pagina.elementos()}
    curva, eixo = por[("curva", "a", "t0")], por[("eixo", "a", "0")]
    assert {c for t, p, c in por if t == "curva" and p == "b"} == {"t0", "t1"}
    # Em cima de um segmento dela, a distância é zero; no meio do vazio, não há curva perto.
    finitos = curva.pontos[np.isfinite(curva.pontos).all(axis=1)]
    k = len(finitos) // 3
    x, y = (finitos[k] + finitos[k + 1]) / 2
    assert curva.distancia(x, y, 4.0) == pytest.approx(0.0, abs=1e-6)
    assert curva.distancia(x + 0.0, y + 3.0, 4.0) <= 3.0 and curva.distancia(x, y, 4.0) < 4.0
    longe = [(px, eixo.caixa[1] + 1.0) for px in np.linspace(eixo.caixa[0], eixo.caixa[2], 40)]
    assert any(math.isinf(curva.distancia(*p, 2.0)) for p in longe)
    # Dentro do eixo, e a caixa também.
    assert eixo.caixa[0] <= curva.caixa[0] <= curva.caixa[2] <= eixo.caixa[2]
    assert eixo.caixa[1] <= curva.caixa[1] <= curva.caixa[3] <= eixo.caixa[3]
    # Os números: entre o eixo e o nome dele.
    xs, ys = por[("numeros_x", "a", "")], por[("numeros_y", "a", "0")]
    assert xs.caixa[1] == eixo.caixa[3] and xs.caixa[3] <= por[("nome_x", "a", "")].caixa[1]
    assert ys.caixa[2] == eixo.caixa[0] and ys.caixa[0] >= por[("nome_y", "a", "0")].caixa[2]
    # Um elemento sem os pontos vale pela caixa inteira.
    assert eixo.distancia(0.0, 0.0, 1.0) == 0.0


def test_a_curva_preenchida_no_painel():
    """O preenchimento do painel troca o da vista, vai até o zero no tempo, e o retoque não o alcança."""
    estilo = (("t0", EstiloDoTraco(preencher=True)),)
    f, pagina = _pagina(tracos=estilo)
    linha = next(ln for ln in pagina.grupos["a"][0].lines if getattr(ln, "_sh_traco", "") == "t0")
    areas = [a for a, _de_cima in linha._sh_vestido.areas]
    assert areas and any(np.isclose(a.get_xy()[:, 1], 0.0).any() for a in areas)
    sem = f.com(paineis=tuple(replace(p, tracos=()) for p in f.paineis))
    assert not so_retoque(sem, f)
    # Só a v1.5 conhece o campo: o projeto sai na versão nova, e volta igual.
    assert usa_o_estudio(f) and not usa_o_estudio(sem)
    with pytest.raises(FiguraInvalida):
        EstiloDoTraco(preencher="sim")  # pyright: ignore[reportArgumentType]
