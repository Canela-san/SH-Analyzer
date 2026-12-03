"""Os limites de um eixo digitados (``graficos/limites_do_eixo.py``; o pedido de 03/12/2026): o duplo clique nos
números abre os campos nas pontas, na unidade que o eixo mostra; o Enter aplica, o Esc desiste, o clique fora aplica o
que estiver certo; a escala própria de um traço e o eixo logarítmico; e o espectro de verdade, com o "Voltar". Sem
tela."""

import math

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from mouse_de_verdade import duplo_clique  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QLineEdit  # noqa: E402
from sh_analyzer_gui.componentes.numeros import decimal  # noqa: E402
from sh_analyzer_gui.graficos import limites_do_eixo as lim  # noqa: E402
from sh_analyzer_gui.graficos.faixa import EixoDoTema  # noqa: E402
from test_gui_vista_espectro import aberto, janela  # noqa: E402,F401


@pytest.fixture
def grafico(qapp, qtbot):
    g = pg.PlotWidget(axisItems={"bottom": EixoDoTema("bottom"), "left": EixoDoTema("left")})
    g.getAxis("bottom").definir_rotulo("frequência", "Hz")
    g.getAxis("left").definir_rotulo("tensão", "V")
    g.setXRange(0.0, 235_000.0, padding=0)
    g.setYRange(-2.0, 2.0, padding=0)
    g.resize(800, 500)
    g.show()
    qtbot.addWidget(g)
    qtbot.waitExposed(g)
    qtbot.wait(20)
    return g


def _x(g):
    return tuple(g.getViewBox().viewRange()[0])


def _y(g):
    return tuple(g.getViewBox().viewRange()[1])


def _digitar(qtbot, campo: QLineEdit, texto: str) -> None:
    campo.setFocus()
    campo.selectAll()
    qtbot.keyClicks(campo, texto)


def test_o_duplo_clique_nos_numeros_abre_as_pontas_na_unidade_do_eixo(grafico, qtbot):
    eixo = grafico.getAxis("bottom")
    assert eixo.labelUnitPrefix == "k" and "Duplo clique" in eixo.toolTip()
    perto_do_fim = grafico.mapFromScene(eixo.mapToScene(eixo.width() * 0.9, eixo.height() * 0.4))
    duplo_clique(grafico.viewport(), perto_do_fim)
    edicao = eixo.edicao
    assert edicao is not None and edicao.inicio.isVisible() and edicao.fim.isVisible()
    assert [c.text() for c in edicao.campos] == ["0", "235"] and edicao.inicio.unidade.text() == "kHz"
    assert edicao.fim.campo.hasFocus()                              # a ponta mais perto do clique
    # Nas pontas do eixo: o começo à esquerda, o fim à direita, sobre os números.
    r = grafico.mapFromScene(eixo.mapRectToScene(eixo.rect())).boundingRect()
    assert edicao.inicio.x() <= r.left() + 1 and edicao.fim.geometry().right() >= r.right() - 2
    # Um número sozinho está na unidade do eixo (kHz); com a unidade, vale o que foi escrito.
    _digitar(qtbot, edicao.inicio.campo, "0.1")
    _digitar(qtbot, edicao.fim.campo, "900 Hz")
    qtbot.keyClick(edicao.fim.campo, Qt.Key.Key_Return)
    assert eixo.edicao is None and _x(grafico) == pytest.approx((100.0, 900.0))
    assert _y(grafico) == pytest.approx((-2.0, 2.0))                # o outro eixo fica


def test_o_y_tem_o_fim_em_cima_e_o_esc_desiste(grafico, qtbot):
    eixo = grafico.getAxis("left")
    edicao = lim.editar_os_limites(eixo, QPoint(10, 5))
    assert edicao.fim.campo.hasFocus() and edicao.fim.y() < edicao.inicio.y()
    assert [c.text() for c in edicao.campos] == ["−2", "2"] and edicao.fim.unidade.text() == "V"
    _digitar(qtbot, edicao.fim.campo, "5")
    qtbot.keyClick(edicao.fim.campo, Qt.Key.Key_Escape)
    assert eixo.edicao is None and _y(grafico) == pytest.approx((-2.0, 2.0))


def test_um_limite_errado_marca_a_ponta_e_fica_aberto(grafico, qtbot):
    eixo = grafico.getAxis("left")
    edicao = lim.editar_os_limites(eixo)
    _digitar(qtbot, edicao.inicio.campo, "3")                     # o começo depois do fim
    qtbot.keyClick(edicao.inicio.campo, Qt.Key.Key_Return)
    assert eixo.edicao is edicao and edicao.inicio.property("invalida") == "true"
    assert "menor" in edicao.inicio.campo.toolTip()
    _digitar(qtbot, edicao.inicio.campo, "abc")
    assert edicao.inicio.property("invalida") == "false"           # digitar tira a marca
    qtbot.keyClick(edicao.inicio.campo, Qt.Key.Key_Return)
    assert eixo.edicao is edicao and edicao.inicio.property("invalida") == "true"
    _digitar(qtbot, edicao.inicio.campo, "-1.5")
    qtbot.keyClick(edicao.inicio.campo, Qt.Key.Key_Return)
    assert eixo.edicao is None and _y(grafico) == pytest.approx((-1.5, 2.0))


def test_o_tab_passa_e_o_clique_fora_aplica(grafico, qtbot):
    outro = QLineEdit()
    qtbot.addWidget(outro)
    outro.show()
    eixo = grafico.getAxis("bottom")
    edicao = lim.editar_os_limites(eixo)
    _digitar(qtbot, edicao.inicio.campo, "10")
    qtbot.keyClick(edicao.inicio.campo, Qt.Key.Key_Tab)
    assert edicao.fim.campo.hasFocus() and eixo.edicao is edicao
    qtbot.keyClicks(edicao.fim.campo, "20")
    outro.setFocus()
    qtbot.waitUntil(lambda: eixo.edicao is None)
    assert _x(grafico) == pytest.approx((10e3, 20e3))


def test_a_escala_propria_do_traco_e_o_eixo_log(grafico, qtbot):
    """Os números do eixo são os do traço de referência (``na vista = k·u + c``), e no log a caixa está em log10."""
    eixo_y = grafico.getAxis("left")
    eixo_y.definir_conversao(2.0, 1.0)
    edicao = lim.editar_os_limites(eixo_y)
    assert [c.text() for c in edicao.campos] == [decimal("−1.5"), decimal("0.5")]     # o separador de agora
    _digitar(qtbot, edicao.inicio.campo, "0")
    _digitar(qtbot, edicao.fim.campo, "10")
    qtbot.keyClick(edicao.fim.campo, Qt.Key.Key_Return)
    assert _y(grafico) == pytest.approx((1.0, 21.0))
    assert tuple(sorted(eixo_y.range)) == pytest.approx((0.0, 10.0))
    grafico.setLogMode(x=True, y=False)
    grafico.setXRange(1.0, 5.0, padding=0)                         # de 10 Hz a 100 kHz
    eixo_x = grafico.getAxis("bottom")
    edicao = lim.editar_os_limites(eixo_x)
    assert [c.text() for c in edicao.campos] == ["10", "100k"] and edicao.inicio.unidade.text() == "Hz"
    _digitar(qtbot, edicao.inicio.campo, "0")
    qtbot.keyClick(edicao.inicio.campo, Qt.Key.Key_Return)
    assert eixo_x.edicao is edicao and "positivos" in edicao.inicio.campo.toolTip()
    _digitar(qtbot, edicao.inicio.campo, "100")
    _digitar(qtbot, edicao.fim.campo, "2k")
    qtbot.keyClick(edicao.fim.campo, Qt.Key.Key_Return)
    assert _x(grafico) == pytest.approx((2.0, math.log10(2000.0)))


def test_um_eixo_de_nomes_nao_abre(qapp, qtbot):
    g = pg.PlotWidget(axisItems={"left": EixoDoTema("left", categorias=True)})
    qtbot.addWidget(g)
    assert not g.getAxis("left").toolTip()


def test_no_espectro_de_100_a_900_hz_e_o_voltar(janela, qtbot, aberto):  # noqa: F811
    """O exemplo do pedido: o x do espectro de 100 Hz a 900 Hz, digitados; o "Voltar" devolve o zoom de antes."""
    _fonte, _traco, _tempo, w = aberto
    caixa = w.grafico.getViewBox()
    qtbot.waitUntil(lambda: len(w.ferramentas.historico) >= 1, timeout=5_000)   # o zoom de antes, guardado
    antes = tuple(caixa.viewRange()[0])
    edicao = lim.editar_os_limites(w.eixo_x)
    _digitar(qtbot, edicao.inicio.campo, "100 Hz")
    _digitar(qtbot, edicao.fim.campo, "900 Hz")
    qtbot.keyClick(edicao.fim.campo, Qt.Key.Key_Return)
    assert tuple(caixa.viewRange()[0]) == pytest.approx((100.0, 900.0))
    qtbot.waitUntil(lambda: len(w.ferramentas.historico) >= 2, timeout=5_000)   # guarda o zoom depois de parar
    assert w.ferramentas.historico[-2][caixa][0] == pytest.approx(antes) and w.ferramentas.voltar()
    assert tuple(caixa.viewRange()[0]) == pytest.approx(antes)
