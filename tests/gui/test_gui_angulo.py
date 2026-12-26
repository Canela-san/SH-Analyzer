"""Os passos de ângulo e o giro das formas na tela (docs/plan-v1.5.md, ANG-01), pelo mouse de verdade."""

import math

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao, AnotacaoInvalida, de_dict, para_dict  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from sh_analyzer_gui.graficos.angulo import angulo_de  # noqa: E402
from test_gui_anotacoes_na_tela import _arrastar, _mouse, _no_viewport, vista_aberta  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401


def _na_tela(w, caixa, a) -> float:
    """O ângulo da linha ``a`` na tela."""
    de, ate = (caixa.mapViewToScene(QPointF(x, y)) for x, y in ((a.x0, a.y0), (a.x1, a.y1)))
    return angulo_de((de.x(), de.y()), (ate.x(), ate.y()))


def _a(graus: float, px: float) -> QPoint:
    return QPoint(round(px * math.cos(math.radians(graus))), -round(px * math.sin(math.radians(graus))))


@pytest.fixture
def anotando(vista_aberta, qtbot):  # noqa: F811
    _j, vista, w, caixa, faixa = vista_aberta
    w.acao_anotar.trigger()
    qtbot.wait(60)
    (x0, x1), (y0, y1) = caixa.viewRange()
    meio = _no_viewport(w, caixa, (x0 + x1) / 2, (y0 + y1) / 2)
    return vista, w, caixa, faixa, meio


def test_a_linha_prende_no_multiplo_do_passo(anotando, qtbot):
    vista, w, caixa, _faixa, meio = anotando
    w.anotacoes.definir_ferramenta("linha")
    _mouse(w, QEvent.Type.MouseButtonPress, meio)
    for alvo in (meio + _a(20, 60), meio + _a(32, 120)):
        qtbot.wait(12)
        _mouse(w, QEvent.Type.MouseMove, alvo, botao=Qt.MouseButton.NoButton)
    camada = w.anotacoes.camadas[id(caixa)]
    _de, _ate, presa, texto = camada._guia
    assert presa and texto.startswith("30° · Δt ") and " · Δy " in texto and texto.endswith("V")
    _mouse(w, QEvent.Type.MouseButtonRelease, meio + _a(32, 120), botoes=Qt.MouseButton.NoButton)
    assert _na_tela(w, caixa, vista.anotacoes[-1]) == pytest.approx(30, abs=1e-6)
    assert camada._guia is None  # solto o botão, a guia some
    # Com o passo desligado, a linha vai para onde o mouse for.
    ajustes().ligar_o_angulo(False)
    w.anotacoes.definir_ferramenta("linha")
    _arrastar(qtbot, w, meio, meio + _a(32, 120))
    assert _na_tela(w, caixa, vista.anotacoes[-1]) == pytest.approx(32, abs=0.5)


def test_os_passos_podem_contar_da_linha_anterior(anotando, qtbot):
    vista, w, caixa, faixa, meio = anotando
    ajustes().contar_do_anterior(True)
    ajustes().definir_passo(90.0)
    w.anotacoes.definir_ferramenta("linha")
    _arrastar(qtbot, w, meio, meio + _a(20, 150))
    primeira = _na_tela(w, caixa, vista.anotacoes[-1])
    assert primeira == pytest.approx(20, abs=0.6)  # sem uma anterior, conta da horizontal: longe de um múltiplo
    w.anotacoes.definir_ferramenta("linha")
    _arrastar(qtbot, w, meio, meio + _a(108, 100))
    assert _na_tela(w, caixa, vista.anotacoes[-1]) == pytest.approx(primeira + 90, abs=1e-6)


def test_o_retangulo_gira_pela_alca_e_estica_girado(anotando, qtbot):
    vista, w, caixa, faixa, meio = anotando
    an = w.anotacoes
    (x0, x1), (y0, y1) = caixa.viewRange()
    L, A = x1 - x0, y1 - y0
    an.por(Anotacao(an.novo_id(), "retangulo", x0 + 0.4 * L, y0 + 0.4 * A, x0 + 0.6 * L, y0 + 0.6 * A, faixa=faixa))
    an.escolher((vista.anotacoes[-1].id,))
    camada = an.camadas[id(caixa)]

    def geometria():
        t = camada._transformacao()
        return camada._geometria(vista.anotacoes[-1], t, camada._tela(t))

    def alca(nome):
        return w.grafico.mapFromScene(dict(geometria().alcas)[nome])

    centro = w.grafico.mapFromScene(geometria().centro)
    raio = math.hypot(*(alca("giro") - centro).toTuple())
    _arrastar(qtbot, w, alca("giro"), centro + _a(90 + 31, raio))  # a alça sai do alto, 31° para a esquerda
    girado = vista.anotacoes[-1]
    assert girado.giro == pytest.approx(30) and w.projeto.pilha.undoText()
    # O canto de cima à direita puxado: o de baixo à esquerda não sai do lugar.
    fixo, livre = dict(geometria().alcas)["be"], alca("cd")
    _arrastar(qtbot, w, livre, livre + QPoint(30, -14))
    g = geometria()
    assert vista.anotacoes[-1].giro == pytest.approx(30)
    assert (g.alcas and dict(g.alcas)["be"].toTuple()) == pytest.approx(fixo.toTuple(), abs=0.01)
    novo = w.grafico.mapFromScene(dict(g.alcas)["cd"])
    assert abs(novo.x() - livre.x() - 30) <= 1 and abs(novo.y() - livre.y() + 14) <= 1
    # O clique dentro do retângulo girado o acha; num canto do retângulo de antes, não.
    dentro, _ = camada.em(g.centro)
    assert dentro is vista.anotacoes[-1]


def test_so_o_que_gira_tem_giro_e_ele_vai_para_o_projeto():
    a = Anotacao("a", "texto", 0.0, 0.0, texto="t", giro=370.0)
    assert a.giro == 10.0 and para_dict(a)["giro"] == 10.0 and de_dict(para_dict(a), "a") == a
    assert "giro" not in para_dict(a.com(giro=0.0))
    with pytest.raises(AnotacaoInvalida, match="giro"):
        Anotacao("b", "linha", 0.0, 0.0, 1.0, 1.0, giro=5.0)
