"""Mudar a aparência dos traços na tela (docs/plan-v1.5.md, TRA-01 e TRA-02): o editor do inspetor, a escolha de cor e a
barra ao lado do clique numa curva."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.areas.analise.aparencia_do_traco import ler_o_padrao, mudar_a_aparencia  # noqa: E402
from sh_analyzer_gui.componentes.escolha_de_cor import ContaGotas, EscolhaDeCor, cores_recentes  # noqa: E402
from sh_analyzer_gui.dados.aparencia_do_traco import AparenciaDoTraco  # noqa: E402
from test_gui_vistas_de_analise import janela, tracos  # noqa: E402,F401

ESPERA_MS = 8000


@pytest.fixture
def no_tempo(janela, tracos, qtbot):  # noqa: F811
    w = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: len(w.itens) == 2, timeout=ESPERA_MS)
    return janela, w, *tracos


def _escolher(caixa, valor):
    caixa.setCurrentIndex(caixa.findData(valor))
    caixa.activated.emit(caixa.currentIndex())


def test_cada_controle_do_inspetor_muda_o_traco_na_tela(no_tempo, qtbot):
    j, w, v, _i = no_tempo
    j.selecao.definir([v])
    e, pilha = j.inspetor.do_traco.aparencia_do_traco, j.projeto.pilha
    antes = pilha.count()
    e.espessura.barra.setValue(6)
    _escolher(e.traco, "tracejado")
    e.opacidade.barra.setValue(50)
    assert not e.dos_marcadores.isVisibleTo(e)
    _escolher(e.desenho, "linha_e_pontos")
    assert e.dos_marcadores.isVisibleTo(e)
    _escolher(e.marcador, "losango")
    e.tamanho.setText("9")
    e.tamanho.editingFinished.emit()
    esperada = AparenciaDoTraco(
        espessura=3, traco="tracejado", opacidade=0.5, desenho="linha_e_pontos", marcador="losango", tamanho=9
    )
    assert v.receita.aparencia == esperada == w.itens[v].aparencia
    assert pilha.count() == antes + 6 and "aparência" in pilha.undoText()
    e.mais.click()
    e.com_limite.click()
    e.limite.setText("5")
    e.limite.editingFinished.emit()
    e.dos_dois_lados.click()
    e.contorno.click()
    e.nome_na_curva.click()
    _escolher(e.ordem, 1)
    a = v.receita.aparencia
    assert (a.limite, a.dos_dois_lados, a.contorno, a.nome_na_curva, a.ordem) == (5.0, True, True, True, 1)
    j.selecao.limpar()
    assert w.itens[v].zValue() > w.itens[_i].zValue()  # na frente dos outros
    j.selecao.definir([v])
    e.de_fabrica.click()
    assert v.receita.aparencia == AparenciaDoTraco() and not e.de_fabrica.isEnabled()


def test_os_desenhos_das_opcoes_seguem_o_tema(no_tempo):
    from sh_analyzer_gui.tema.aplicar import aparencia

    j, _w, v, _i = no_tempo
    j.selecao.definir([v])
    caixa = j.inspetor.do_traco.aparencia_do_traco.traco

    def claridade():
        imagem = caixa.itemIcon(0).pixmap(36, 12).toImage()
        cores = [imagem.pixelColor(x, y) for x in range(imagem.width()) for y in range(imagem.height())]
        return max((c.lightness() for c in cores if c.alpha() > 200), default=None)

    assert claridade() > 180  # o tema escuro: o traço claro
    aparencia().aplicar("claro")
    assert claridade() < 80


def test_o_arrasto_de_um_controle_e_um_desfazer_so(no_tempo):
    j, _w, v, _i = no_tempo
    j.selecao.definir([v])
    barra, pilha = j.inspetor.do_traco.aparencia_do_traco.espessura.barra, j.projeto.pilha
    antes = pilha.count()
    barra.setSliderDown(True)
    for valor in (4, 7, 10):
        barra.setValue(valor)
    barra.setSliderDown(False)
    assert pilha.count() == antes + 1 and v.receita.aparencia.espessura == 5.0
    pilha.undo()
    assert v.receita.aparencia.espessura == 1.0


def test_o_padrao_proprio(no_tempo):
    j, _w, v, _i = no_tempo
    j.selecao.definir([v])
    e = j.inspetor.do_traco.aparencia_do_traco
    _escolher(e.traco, "proprio")
    assert e.padrao.isVisibleTo(e) and v.receita.aparencia.padrao == (5.0, 3.0)
    e.padrao.setText("8 2 1,5 2")
    e.padrao.editingFinished.emit()
    assert v.receita.aparencia.padrao == (8.0, 2.0, 1.5, 2.0) == ler_o_padrao("8;2;1.5;2")
    e.padrao.setText("8 2 1")
    e.padrao.editingFinished.emit()
    assert e.padrao.property("invalido") and v.receita.aparencia.padrao == (8.0, 2.0, 1.5, 2.0)


def test_varios_tracos_mudam_so_o_campo_pedido(no_tempo):
    j, _w, v, i = no_tempo
    mudar_a_aparencia(j.projeto, [i], espessura=4.0)
    j.selecao.definir([v, i])
    e = j.inspetor.do_traco.aparencia_do_traco
    assert e.espessura.valor.text() == "—"
    e.opacidade.barra.setValue(40)
    assert [t.receita.aparencia.espessura for t in (v, i)] == [1.0, 4.0]
    assert {t.receita.aparencia.opacidade for t in (v, i)} == {0.4}


def test_a_cor_das_paletas_vale_em_todo_lugar_e_vira_recente(no_tempo, qtbot):
    j, w, v, i = no_tempo
    folha = EscolhaDeCor(v.receita.tinta, j)
    folha.escolhida.connect(lambda cor: mudar_a_aparencia(j.projeto, [v], tinta=cor))
    assert folha.amostras[0].isChecked()
    next(a for a in folha.amostras if a.cor == "#d55e00").click()
    assert v.receita.tinta == "#d55e00" and cores_recentes() == ["#d55e00"]
    assert w.itens[v].cor.name() == "#d55e00" == w.chips[v].cor.name()
    assert j.projeto.cores_do_canal(v.receita.fonte, v.receita.canal) == ["#d55e00"]
    folha = EscolhaDeCor(v.receita.tinta, j)
    folha.escolhida.connect(lambda cor: mudar_a_aparencia(j.projeto, [v], tinta=cor))
    folha.codigo.setText("zz")
    folha.codigo.returnPressed.emit()
    assert folha.codigo.property("invalido") and v.receita.tinta == "#d55e00"
    folha.codigo.setText("1E8")
    folha.codigo.returnPressed.emit()
    assert v.receita.tinta == "#11ee88" and cores_recentes()[0] == "#11ee88"
    j.selecao.definir([v])
    j.inspetor.do_traco.aparencia_do_traco.amostras[2].click()  # uma do tema: volta a mudar com o claro e o escuro
    assert v.receita.tinta == 2 and v.receita.aparencia.cor == ""


def test_o_conta_gotas_pega_a_cor_do_pixel(no_tempo, qtbot):
    j, _w, _v, _i = no_tempo
    gotas, pegas = ContaGotas(j), []
    gotas.escolhida.connect(pegas.append)
    ponto = QPoint(j.width() // 2, 4)
    esperada = j.grab().toImage().pixelColor(ponto * j.devicePixelRatioF()).name()
    qtbot.mouseMove(gotas, ponto)
    gotas.repaint()
    qtbot.mouseClick(gotas, Qt.MouseButton.LeftButton, pos=ponto)
    assert pegas == [esperada]


# ------------------------------------------------------------------ a barra na curva


def _clicar(qtbot, w, item, caixa, modificador=Qt.KeyboardModifier.NoModifier, longe=0):
    x = sum(caixa.viewRange()[0]) / 2 + 0.0031
    y = item.valor_em(x)[1]
    ponto = w.grafico.mapFromScene(caixa.mapViewToScene(QPointF(x, y))) + QPoint(0, longe)
    qtbot.mouseClick(w.grafico.viewport(), Qt.MouseButton.LeftButton, modificador, ponto)
    qtbot.wait(30)
    return w.grafico.viewport().mapTo(w, ponto)


def test_o_clique_na_curva_abre_a_barra_e_ela_muda_o_traco(no_tempo, qtbot):
    j, w, v, _i = no_tempo
    w.mostrar_tempo(0.1, 0.13)
    qtbot.wait(60)
    item, barra = w.itens[v], w.barra_do_traco
    caixa = item.getViewBox()
    ponto = _clicar(qtbot, w, item, caixa)
    assert barra.isVisible() and barra.traco is v and v in j.selecao.tracos
    assert not barra.geometry().contains(ponto)  # não cobre o lugar do clique
    assert w.rect().contains(barra.geometry())
    menu = barra.espessura.menu()
    menu.aboutToShow.emit()
    next(a for a in menu.actions() if a.text() == "3 px").trigger()
    assert v.receita.aparencia.espessura == 3.0 and barra.espessura.text() == "3 px" and barra.isVisible()
    w._esc()
    assert not barra.isVisible()
    _clicar(qtbot, w, item, caixa)
    assert barra.isVisible()
    w.mostrar_tempo(0.1, 0.14)  # o zoom a esconde
    assert not barra.isVisible()
    qtbot.wait(60)
    _clicar(qtbot, w, item, caixa, Qt.KeyboardModifier.ControlModifier)  # somar à seleção não a abre
    assert not barra.isVisible()


def test_os_tres_pontos_abrem_o_inspetor_e_a_preferencia_a_desliga(no_tempo, qtbot):
    j, w, v, _i = no_tempo
    w.mostrar_tempo(0.1, 0.13)
    qtbot.wait(60)
    item = w.itens[v]
    j.dock_inspetor.hide()
    qtbot.wait(60)
    _clicar(qtbot, w, item, item.getViewBox())
    w.barra_do_traco.mais.click()
    assert j.dock_inspetor.isVisible() and j.inspetor.do_traco.aparencia_do_traco.mais.isChecked()
    assert not w.barra_do_traco.isVisible()
    preferencias.mudar_barra_na_curva(False)
    qtbot.wait(60)
    _clicar(qtbot, w, item, item.getViewBox())
    assert not w.barra_do_traco.isVisible() and v in j.selecao.tracos


def test_o_espectro_segue_a_aparencia_nas_duas_escalas(no_tempo, qtbot):
    from sh_analyzer_gui.graficos.curva_com_pincel import CurvaComPincel

    j, _w, v, _i = no_tempo
    j.acoes["espectro"].trigger()
    w = j.area.widget_da_vista(j.vista_ativa())
    qtbot.waitUntil(lambda: v in w.curvas, timeout=ESPERA_MS)
    mudar_a_aparencia(j.projeto, [v], espessura=3.0, traco="tracejado", desenho="area", limite=1.0, tinta="#00ff00")
    qtbot.waitUntil(lambda: w.curvas[v].aparencia.espessura == 3.0, timeout=ESPERA_MS)
    assert w.curvas[v].aparencia == AparenciaDoTraco(cor="#00ff00", espessura=3.0, traco="tracejado")
    w.log.trigger()
    qtbot.waitUntil(lambda: isinstance(w.curvas[v], CurvaComPincel), timeout=ESPERA_MS)
    qtbot.wait(300)
    curva = w.curvas[v]
    assert curva._pincel is not None and curva._pincel.custo_ms > 0  # desenhada pelo pincel
