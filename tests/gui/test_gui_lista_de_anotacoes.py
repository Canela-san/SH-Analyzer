"""A lista das anotações (a aba Anotações do painel de baixo, ``areas/analise/lista_de_anotacoes.py``) e o grudar no
dado (a ponta da seta e o marcador vão à amostra mais perto: o botão da barra, ou o Ctrl). Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from sh_analyzer_gui.janela import ABA_ANOTACOES  # noqa: E402
from test_gui_anotacoes_na_tela import _arrastar, _clicar, _no_viewport, vista_aberta  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401


def _itens(arvore):
    for k in range(arvore.topLevelItemCount()):
        topo = arvore.topLevelItem(k)
        yield topo
        for j in range(topo.childCount()):
            yield topo.child(j)


def test_a_lista_mostra_esconde_agrupa_trava_e_leva_ate_a_anotacao(vista_aberta, qtbot):  # noqa: F811
    janela, vista, w, caixa, faixa = vista_aberta  # noqa: F811
    (x0, x1), (y0, y1) = caixa.viewRange()
    largura = x1 - x0
    an = w.anotacoes
    fora = x1 + 3 * largura  # longe, à direita da janela visível
    an.por(Anotacao(an.novo_id(), "texto", x0 + 0.2 * largura, (y0 + y1) / 2, texto="pico", faixa=faixa))
    an.por(Anotacao(an.novo_id(), "marcador", fora, 0.0, faixa=faixa))
    an.por(Anotacao(an.novo_id(), "regiao", x0 + 0.1 * largura, 0.0, x0 + 0.3 * largura, faixa=faixa))
    lista = janela.lista_de_anotacoes
    janela.abrir_painel_de_baixo(ABA_ANOTACOES)
    assert janela.painel_inferior.currentWidget() is lista and lista.widget is w
    qtbot.waitUntil(lambda: lista.arvore.topLevelItemCount() == 3, timeout=2000)
    assert "3 anotações" in lista.resumo.text()
    texto, marcador, regiao = vista.anotacoes
    linhas = list(_itens(lista.arvore))
    assert [i.text(0) for i in linhas] == ["Texto", "Marcador", "Região"] and linhas[0].text(1) == "pico"

    # A caixa esconde (no gráfico também) e é um passo de desfazer.
    linhas[0].setCheckState(0, Qt.CheckState.Unchecked)
    assert vista.anotacoes[0].oculta and texto.id not in an.itens
    janela.projeto.pilha.undo()
    assert not vista.anotacoes[0].oculta and texto.id in an.itens

    # O grupo: as escolhidas vão juntas; a caixa do grupo esconde todas; "Mostrar todas" volta.
    an.escolher([texto.id, regiao.id])
    assert lista.por_no_grupo("Ensaio 1")
    qtbot.waitUntil(lambda: lista.arvore.topLevelItemCount() == 2, timeout=2000)
    grupo = next(i for i in _itens(lista.arvore) if i.text(0) == "Ensaio 1")
    assert grupo.childCount() == 2
    grupo.setCheckState(0, Qt.CheckState.Unchecked)
    assert [a.oculta for a in vista.anotacoes] == [True, False, True]
    qtbot.waitUntil(lista.botao_mostrar.isEnabled, timeout=2000)
    lista.mostrar_todas()
    assert not any(a.oculta for a in vista.anotacoes)
    # Travar todas, destravar todas.
    lista.travar_ou_destravar_todas()
    assert all(a.travada for a in vista.anotacoes)
    qtbot.waitUntil(lambda: lista.botao_travar.text() == "Destravar todas", timeout=2000)
    lista.travar_ou_destravar_todas()
    assert not any(a.travada for a in vista.anotacoes)

    # O clique numa linha escolhe a anotação e leva a vista até ela (a mesma largura).
    qtbot.waitUntil(lambda: any(i.text(0) == "Marcador" for i in _itens(lista.arvore)), timeout=2000)
    linha = next(i for i in _itens(lista.arvore) if i.text(0) == "Marcador")
    lista.arvore.itemClicked.emit(linha, 0)
    assert an.selecionadas == {marcador.id}
    qtbot.waitUntil(lambda: caixa.viewRange()[0][0] <= fora <= caixa.viewRange()[0][1], timeout=2000)
    assert caixa.viewRange()[0][1] - caixa.viewRange()[0][0] == pytest.approx(largura, rel=0.05)
    # Outra aba: a lista segue a vista à frente (sem vista, ela diz).
    lista.mostrar(None)
    assert lista.arvore.topLevelItemCount() == 0 and "Abra uma vista" in lista.vazio.texto.text()


def test_com_as_amostras_ligadas_a_ponta_e_o_marcador_vao_a_elas(vista_aberta, qtbot):  # noqa: F811
    janela, vista, w, caixa, faixa = vista_aberta  # noqa: F811
    an = w.anotacoes
    # De perto: as amostras uma a uma (a senoide de 60 Hz em 200 kS/s).
    w.mostrar_tempo(0.0041, 0.0043)
    qtbot.waitUntil(lambda: any(len(i.candidatos(0.0041, 0.0043)[0]) > 10 for i in w.itens.values()), timeout=3000)
    (x0, x1), (y0, y1) = caixa.viewRange()
    (item,) = w.itens.values()
    xs, ys = item.amostras_em(x0, x1)
    k = len(xs) // 2
    alvo = (float(xs[k]), float(ys[k]))
    perto = (alvo[0] + 0.3 * (xs[1] - xs[0]), alvo[1] + 0.02 * (y1 - y0))  # um pouco fora do traço
    w.acao_anotar.trigger()
    qtbot.wait(60)  # a barra abriu: o gráfico encolheu
    # Sem o ímã, o marcador fica onde o clique caiu; com o Ctrl, vai à amostra.
    an.definir_ferramenta("marcador")
    _clicar(qtbot, w, _no_viewport(w, caixa, *perto))
    solto = vista.anotacoes[-1]
    assert solto.tipo == "marcador" and solto.y0 != pytest.approx(alvo[1], abs=1e-9)
    ajustes().ligar_o_ponto("tempo", "amostras", True)
    ajustes().ligar_o_ponto("tempo", "centros", False)  # o marcador solto está ali do lado
    an.definir_ferramenta("marcador")
    _clicar(qtbot, w, _no_viewport(w, caixa, *perto), Qt.KeyboardModifier.ControlModifier)
    grudado = vista.anotacoes[-1]
    assert (grudado.x0, grudado.y0) == pytest.approx(alvo, rel=1e-9)
    # O botão da barra é a chave do ímã, a mesma do rodapé; a ponta da seta (o começo do arrasto) vai à amostra.
    w.barra_de_anotacao.acao_grudar.trigger()
    assert ajustes().ligado
    an.definir_ferramenta("seta")
    fim = (alvo[0] - 0.3 * (x1 - x0), alvo[1] + 0.3 * (y1 - y0))
    _arrastar(qtbot, w, _no_viewport(w, caixa, *perto), _no_viewport(w, caixa, *fim))
    seta = vista.anotacoes[-1]
    assert seta.tipo == "seta" and (seta.x0, seta.y0) == pytest.approx(alvo, rel=1e-9)
    # Longe de qualquer dado (mais que o raio), não gruda.
    camada = an.camadas[id(caixa)]
    longe = caixa.mapViewToScene(QPointF(alvo[0], y1 + 10 * (y1 - y0)))
    assert camada.no_dado(longe)[1] == pytest.approx(camada._dados(longe)[1])
    w.barra_de_anotacao.acao_grudar.trigger()
    assert not ajustes().ligado
