"""As guias de alinhamento ao arrastar um desenho na Análise (``graficos/camada_de_anotacoes.py``; docs/plan-v1.5.md,
ANG-02): as bordas e os meios alinhados com os outros desenhos, os vãos iguais, e quando não valem. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from test_gui_anotacoes_na_tela import _mouse, _no_viewport, vista_aberta  # noqa: E402,F401
from test_gui_ima import com_o_ima  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401

SEM = Qt.KeyboardModifier.NoModifier


@pytest.fixture
def mesa(com_o_ima):  # noqa: F811
    """``por(tipo, x0, y0, x1, y1)`` em fração do gráfico, e ``levar`` um desenho parando antes de soltar."""
    _janela, vista, w, caixa, faixa = com_o_ima
    for ponto in ("zeros", "picos"):
        ajustes().ligar_o_ponto("tempo", ponto, False)
    (x0, x1), (y0, y1) = caixa.viewRange()
    an = w.anotacoes

    class Mesa:
        camada = an.camadas[id(caixa)]

        @staticmethod
        def px(x, y) -> QPoint:
            return _no_viewport(w, caixa, x0 + x * (x1 - x0), y0 + y * (y1 - y0))

        @staticmethod
        def por(tipo, *f):
            pontos = [x0 + f[0] * (x1 - x0), y0 + f[1] * (y1 - y0), x0 + f[2] * (x1 - x0), y0 + f[3] * (y1 - y0)]
            if tipo == "regiao":
                a = Anotacao(an.novo_id(), tipo, pontos[0], x1=pontos[2], faixa=faixa)
            else:
                a = Anotacao(an.novo_id(), tipo, *pontos, faixa=faixa)
            an.por(a)
            return a.id

        @staticmethod
        def de_agora(id_):
            return next(a for a in vista.anotacoes if a.id == id_)

        def levar(self, id_, de: QPoint, ate: QPoint, qtbot, mods=SEM):
            """Leva o desenho pego em ``de``; devolve as guias com o botão ainda embaixo, e solta."""
            an.escolher(())
            _mouse(w, QEvent.Type.MouseMove, de, botoes=Qt.MouseButton.NoButton, botao=Qt.MouseButton.NoButton)
            _mouse(w, QEvent.Type.MouseButtonPress, de)
            for f in (0.3, 0.7, 1.0):
                qtbot.wait(12)
                p = de + (ate - de) * f
                _mouse(w, QEvent.Type.MouseMove, p, botao=Qt.MouseButton.NoButton, modificadores=mods)
            guias = self.camada._alinhadas
            _mouse(w, QEvent.Type.MouseButtonRelease, ate, botoes=Qt.MouseButton.NoButton, modificadores=mods)
            return guias

    return Mesa()


def test_a_borda_se_alinha_com_a_do_outro_desenho(mesa, qtbot):
    parado = mesa.por("retangulo", 0.70, 0.60, 0.85, 0.80)
    movido = mesa.por("retangulo", 0.10, 0.20, 0.25, 0.35)
    # A borda de cima chega a 4 px da de cima do outro, longe dos cantos dele: só o y se alinha.
    de = mesa.px(0.175, 0.20)
    ate = de + (mesa.px(0.30, 0.80) - mesa.px(0.10, 0.35)) + QPoint(0, 4)
    guias = mesa.levar(movido, de, ate, qtbot)
    assert [g.eixo for g in guias.guias] == ["y"]
    a, b = mesa.de_agora(movido), mesa.de_agora(parado)
    assert max(a.y0, a.y1) == pytest.approx(max(b.y0, b.y1), rel=1e-6)
    assert abs(a.y1 - a.y0) == pytest.approx(abs(b.y1 - b.y0) * 0.15 / 0.20, rel=1e-6)  # o tamanho não muda
    assert mesa.camada._alinhadas is None  # soltou: a guia some


def test_com_o_ctrl_o_desenho_fica_onde_a_mao_o_pos(mesa, qtbot):
    mesa.por("retangulo", 0.70, 0.60, 0.85, 0.80)
    movido = mesa.por("retangulo", 0.10, 0.20, 0.25, 0.35)
    antes, de = mesa.de_agora(movido), mesa.px(0.175, 0.20)
    ate = de + (mesa.px(0.30, 0.80) - mesa.px(0.10, 0.35)) + QPoint(0, 4)
    assert mesa.levar(movido, de, ate, qtbot, mods=Qt.KeyboardModifier.ControlModifier) is None
    andou = mesa.de_agora(movido).y0 - antes.y0
    um_px = abs(mesa.camada.caixa.viewPixelSize()[1])
    assert andou == pytest.approx((de.y() - ate.y()) * um_px, abs=0.6 * um_px)


def test_os_vaos_iguais_entre_tres(mesa, qtbot):
    mesa.por("retangulo", 0.05, 0.62, 0.15, 0.72)
    mesa.por("retangulo", 0.21, 0.60, 0.31, 0.74)
    movido = mesa.por("retangulo", 0.60, 0.15, 0.70, 0.27)
    # O vão dos dois primeiros é 0,06 da largura: o terceiro encaixa com o mesmo vão, a 0,37.
    de = mesa.px(0.65, 0.15)
    ate = de + (mesa.px(0.37, 0.61) - mesa.px(0.60, 0.15)) + QPoint(3, 0)
    guias = mesa.levar(movido, de, ate, qtbot)
    assert len([v for v in guias.vaos if v.eixo == "x"]) == 2
    a, b = sorted(v.tamanho for v in guias.vaos if v.eixo == "x")
    assert a == pytest.approx(b, abs=1e-6)


def test_uma_regiao_so_se_alinha_no_tempo(mesa, qtbot):
    mesa.por("retangulo", 0.60, 0.40, 0.80, 0.60)
    regiao = mesa.por("regiao", 0.10, 0.0, 0.20, 1.0)
    antes, de = mesa.de_agora(regiao), mesa.px(0.10, 0.9)
    ate = de + (mesa.px(0.60, 0.9) - mesa.px(0.10, 0.9)) + QPoint(4, 0)
    guias = mesa.levar(regiao, de, ate, qtbot)
    assert guias is None or {g.eixo for g in guias.guias} <= {"x"}
    depois = mesa.de_agora(regiao)
    assert (depois.y0, depois.y1) == (antes.y0, antes.y1) and depois.x0 != antes.x0
