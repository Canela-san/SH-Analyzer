"""O ímã na tela (docs/plan-v1.5.md, IMA-01 a IMA-04 e CUR-01): os cursores vão aos zeros da fundamental, as pontas
dos desenhos se prendem umas nas outras, o Ctrl inverte, o Tab passa ao próximo, e Alt com as setas anda de ponto em
ponto. Pelo mouse de verdade, sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from sh_analyzer_gui.areas.analise import pontos_do_tempo  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.dados.pontos_da_onda import Referencia  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from test_gui_anotacoes_na_tela import _arrastar, _mouse, _no_viewport, vista_aberta  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401


@pytest.fixture
def com_o_ima(vista_aberta):  # noqa: F811
    ajustes().ligar(True)
    return vista_aberta


@pytest.fixture
def no_tempo(com_o_ima, qtbot):
    """A vista de tempo com 100 ms na tela, os cursores ligados e os pontos da onda calculados."""
    vista, w, caixa = com_o_ima[1:4]
    w.mostrar_tempo(0.02, 0.12)
    qtbot.wait(30)
    w.ligar_cursores(True)
    (traco,) = vista.tracos
    qtbot.waitUntil(lambda: w.pontos_do_ima.da_onda(traco) is not None, timeout=5000)
    return *com_o_ima, w.pontos_do_ima.da_onda(traco)


def _arrastar_o_cursor(qtbot, w, caixa, k: int, para_x: float, px: int = 0, soltar=True):
    """Arrasta o cursor ``k`` até ``px`` pixels do instante ``para_x``."""
    y = sum(caixa.viewRange()[1]) / 2
    de, para = _no_viewport(w, caixa, w.cursores[k], y), _no_viewport(w, caixa, para_x, y) + QPoint(px, 0)
    _mouse(w, QEvent.Type.MouseMove, de, botoes=Qt.MouseButton.NoButton, botao=Qt.MouseButton.NoButton)
    _mouse(w, QEvent.Type.MouseButtonPress, de)
    for ponto in (de + QPoint(8, 0), QPoint((de.x() + para.x()) // 2, de.y()), para - QPoint(3, 0), para):
        qtbot.wait(12)
        _mouse(w, QEvent.Type.MouseMove, ponto, botao=Qt.MouseButton.NoButton)
    if soltar:
        _mouse(w, QEvent.Type.MouseButtonRelease, para, botoes=Qt.MouseButton.NoButton)


def _tecla(w, tecla):
    evento = QKeyEvent(QEvent.Type.KeyPress, tecla, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(w.grafico, evento)


def test_o_cursor_vai_ao_zero_da_fundamental_e_um_ciclo_da_a_frequencia(no_tempo, qtbot):
    _janela, _vista, w, caixa, _faixa, pontos = no_tempo
    a, b = pontos.subindo[(pontos.subindo > 0.03) & (pontos.subindo < 0.09)][:2]
    _arrastar_o_cursor(qtbot, w, caixa, 0, a, px=7)
    assert w.cursores[0] == pytest.approx(a, abs=1e-12)  # o instante do zero, e não o do pixel
    assert not w.ima._marca.isVisible()  # solto, a marca some
    _arrastar_o_cursor(qtbot, w, caixa, 1, b, px=-6, soltar=False)
    marca = w.ima._marca
    assert marca.isVisible() and marca.simbolo == "zero" and w.ima._curva.isVisible()
    assert marca.texto.startswith("zero da fundamental ↑\n1 ciclo · f = 60")
    assert 1 / (w.cursores[1] - w.cursores[0]) == pytest.approx(60.0, abs=1e-3)
    _mouse(w, QEvent.Type.MouseButtonRelease, QPoint(0, 0), botoes=Qt.MouseButton.NoButton)


def test_longe_de_tudo_e_com_o_ima_desligado_o_cursor_fica_no_mouse(no_tempo, qtbot, monkeypatch):
    _janela, _vista, w, caixa, _faixa, pontos = no_tempo
    zero = float(pontos.subindo[2])
    _arrastar_o_cursor(qtbot, w, caixa, 0, zero, px=30)
    assert abs(w.cursores[0] - zero) > 1e-4
    ajustes().ligar(False)
    _arrastar_o_cursor(qtbot, w, caixa, 0, zero, px=7)
    assert abs(w.cursores[0] - zero) > 1e-5
    # O Ctrl inverte: com o ímã desligado, prende.
    monkeypatch.setattr(QApplication, "keyboardModifiers", staticmethod(lambda: Qt.KeyboardModifier.ControlModifier))
    _arrastar_o_cursor(qtbot, w, caixa, 0, zero, px=7)
    assert w.cursores[0] == pytest.approx(zero, abs=1e-12)


def test_alt_e_as_setas_andam_de_ponto_em_ponto(no_tempo):
    _janela, _vista, w, _caixa, _faixa, pontos = no_tempo
    ajustes().ligar_o_ponto("tempo", "picos", False)
    w._cursores.mover(0, float(pontos.subindo[2]) + 1e-4)
    assert w._cursores.ao_proximo(+1) and w.cursores[0] == pytest.approx(
        float(pontos.descendo[pontos.descendo > w.cursores[0] - 1e-9][0])
    )
    antes = w.cursores[0]
    assert w._cursores.ao_proximo(-1) and w.cursores[0] == pytest.approx(
        float(pontos.subindo[pontos.subindo < antes][-1])
    )
    acao = next(a for a in w.ferramentas.acoes_das_setas if a.shortcut().toString() == "Alt+Right")
    acao.trigger()
    assert w.cursores[0] == pytest.approx(antes)
    w._cursores.soltar()  # o Esc: as setas voltam a andar o gráfico, e o Alt com elas não anda o cursor
    assert not w._cursores.ao_proximo(+1)


def test_uma_linha_se_prende_na_ponta_da_outra_e_o_tab_troca(com_o_ima, qtbot):
    _janela, vista, w, caixa, faixa = com_o_ima
    for ponto in ("zeros", "picos"):
        ajustes().ligar_o_ponto("tempo", ponto, False)
    (x0, x1), (y0, y1) = caixa.viewRange()
    L, A = x1 - x0, y1 - y0
    an = w.anotacoes
    alvo = (x0 + 0.5 * L, y0 + 0.8 * A)
    an.por(Anotacao(an.novo_id(), "linha", x0 + 0.2 * L, y0 + 0.7 * A, *alvo, faixa=faixa))
    um_px = caixa.viewPixelSize()
    outro = (alvo[0] + 9 * um_px[0], alvo[1])
    an.por(Anotacao(an.novo_id(), "linha", *outro, x0 + 0.8 * L, y0 + 0.9 * A, faixa=faixa))
    an.escolher(())
    w.acao_anotar.trigger()
    an.definir_ferramenta("linha")
    comeco, perto = _no_viewport(w, caixa, x0 + 0.5 * L, y0 + 0.3 * A), _no_viewport(w, caixa, *alvo) + QPoint(3, 2)
    _arrastar(qtbot, w, comeco, perto)
    nova = vista.anotacoes[-1]
    assert nova.tipo == "linha" and (nova.x1, nova.y1) == pytest.approx(alvo, rel=1e-9)
    an.escolher(())
    # Com o Tab no meio do arrasto, a outra ponta que está ao alcance.
    an.definir_ferramenta("linha")
    _mouse(w, QEvent.Type.MouseButtonPress, comeco)
    for p in (comeco + QPoint(0, -20), perto):
        qtbot.wait(12)
        _mouse(w, QEvent.Type.MouseMove, p, botao=Qt.MouseButton.NoButton)
    assert w.ima._marca.texto == "ponta" and w.ima.ima.quantos >= 2
    _tecla(w, Qt.Key.Key_Tab)
    _mouse(w, QEvent.Type.MouseButtonRelease, perto, botoes=Qt.MouseButton.NoButton)
    assert (vista.anotacoes[-1].x1, vista.anotacoes[-1].y1) == pytest.approx(outro, rel=1e-6)


def test_a_forma_movida_se_prende_pelo_canto(com_o_ima, qtbot):
    _janela, vista, w, caixa, faixa = com_o_ima
    for ponto in ("zeros", "picos"):
        ajustes().ligar_o_ponto("tempo", ponto, False)
    (x0, x1), (y0, y1) = caixa.viewRange()
    L, A = x1 - x0, y1 - y0
    an = w.anotacoes
    an.por(Anotacao(an.novo_id(), "marcador", x0 + 0.7 * L, y0 + 0.75 * A, faixa=faixa))
    r = Anotacao(an.novo_id(), "retangulo", x0 + 0.2 * L, y0 + 0.4 * A, x0 + 0.4 * L, y0 + 0.6 * A, faixa=faixa)
    an.por(r)
    an.escolher(())
    lado = _no_viewport(w, caixa, x0 + 0.3 * L, y0 + 0.4 * A)  # pega o retângulo pela borda de baixo
    delta = _no_viewport(w, caixa, x0 + 0.7 * L, y0 + 0.75 * A) - _no_viewport(w, caixa, x0 + 0.4 * L, y0 + 0.6 * A)
    _arrastar(qtbot, w, lado, lado + delta + QPoint(5, -4))
    movido = next(a for a in vista.anotacoes if a.tipo == "retangulo")
    assert (movido.x1, movido.y1) == pytest.approx((x0 + 0.7 * L, y0 + 0.75 * A), rel=1e-9)
    assert movido.x1 - movido.x0 == pytest.approx(0.2 * L)


def test_a_cota_mede_de_zero_a_zero_na_altura_do_mouse(no_tempo, qtbot):
    _janela, vista, w, caixa, _faixa, pontos = no_tempo
    a, b = (float(t) for t in pontos.subindo[pontos.subindo > 0.03][:2])
    y = caixa.viewRange()[1][0] + 0.9 * (caixa.viewRange()[1][1] - caixa.viewRange()[1][0])  # bem acima da onda
    w.ligar_cursores(False)
    w.acao_anotar.trigger()
    w.anotacoes.definir_ferramenta("cota")
    qtbot.wait(60)  # a barra de anotação abriu: o gráfico encolheu
    qtbot.waitUntil(lambda: w.pontos_do_ima.da_onda(vista.tracos[0]) is not None, timeout=5000)
    _arrastar(qtbot, w, _no_viewport(w, caixa, a, y) + QPoint(4, 0), _no_viewport(w, caixa, b, y) - QPoint(5, 0))
    cota = vista.anotacoes[-1]
    assert (cota.tipo, cota.x0, cota.x1) == ("cota", pytest.approx(a, abs=1e-12), pytest.approx(b, abs=1e-12))
    assert cota.y0 == pytest.approx(y, abs=0.02 * abs(caixa.viewRange()[1][1]))


def test_de_longe_o_ima_diz_para_aproximar(com_o_ima, qtbot, monkeypatch):
    _janela, vista, w, _caixa, _faixa = com_o_ima
    with monkeypatch.context() as m:
        m.setattr(pontos_do_tempo, "MINIMO_POR_CICLO_PX", 1e6)
        ajustes().mudar_a_vista("tempo", referencia=Referencia("harmonico", 3))
        w.pontos_do_ima.preparar()
        qtbot.waitUntil(lambda: "aproxime o zoom" in w.pontos_do_ima.motivo(), timeout=5000)
        assert w.pontos_do_ima.da_onda(vista.tracos[0]) is None
        w.pontos_do_ima._prontos.clear()
    # De perto, os zeros do 3º harmônico (que a captura não tem) não existem.
    w.pontos_do_ima.preparar()
    qtbot.waitUntil(lambda: "harmônico" in w.pontos_do_ima.motivo(), timeout=5000)


def test_o_ima_acha_o_pico_do_espectro_no_bin_dele(com_o_ima, qtbot):
    aplicativo = com_o_ima[0]
    aplicativo.acoes["espectro"].trigger()
    espectro = aplicativo.area.widget_da_vista(aplicativo.vista_ativa())
    qtbot.waitUntil(lambda: any(r.desenho is not None for r in espectro.resultados), timeout=10_000)
    espectro.mostrar_frequencias(0.0, 500.0)
    qtbot.wait(300)
    espectro.acao_cursores.setChecked(True)
    r = espectro.resultados[0].curva
    pico = r.f0 + r.df * int(r.niveis.argmax())
    vb = espectro.grafico.getViewBox()
    linha = espectro.cursores.linhas[0][0]
    linha.setValue(espectro._x(pico) + 5 * vb.viewPixelSize()[0])
    assert espectro.cursores.posicoes[0] == pytest.approx(pico, abs=1e-9)
    assert espectro.ima._marca.texto.startswith("pico em 59,99")


def test_as_bordas_do_recorte_vao_aos_zeros(no_tempo, qtbot):
    _janela, _vista, w, caixa, _faixa, pontos = no_tempo
    a, b = (float(t) for t in pontos.subindo[pontos.subindo > 0.03][:2])
    w.ligar_cursores(False)
    w.editar_os_dados()
    qtbot.wait(60)
    y = sum(caixa.viewRange()[1]) / 2
    _arrastar(qtbot, w, _no_viewport(w, caixa, a, y) + QPoint(5, 0), _no_viewport(w, caixa, b, y) - QPoint(4, 0))
    assert w.edicao.selecao.trecho == pytest.approx((a, b), abs=1e-12)
    assert not w.ima._marca.isVisible()


def test_os_outros_pontos_da_onda(no_tempo, qtbot):
    """Os ângulos, os picos do sinal, as amostras e o cruzamento com um nível, cada um ligado por si."""
    _janela, _vista, w, caixa, faixa, pontos = no_tempo
    an, um_px = w.anotacoes, caixa.viewPixelSize()[0]

    def achados(ligado: str, x: float):
        ajustes().mudar_a_vista("tempo", pontos=frozenset({ligado}))
        grupos = w.pontos_do_ima.pontos(caixa, x - 12 * um_px, x + 12 * um_px, w.ima.ajuste)
        return {tipo: (xs, ys, rotulos) for tipo, xs, ys, rotulos in grupos if len(xs)}

    pico = float(pontos.picos[pontos.picos > 0.03][0])
    (xs, _ys, rotulos) = achados("angulos", pico)["angulo"]
    i = int(abs(xs - pico).argmin())
    assert xs[i] == pytest.approx(pico) and rotulos[i] == "90° da fundamental"
    (xs, ys, _r) = achados("picos_do_sinal", pico)["pico_do_sinal"]
    assert len(xs) == 1 and ys[0] == pytest.approx(3.3, abs=0.02)  # os 3 da fundamental mais os 0,3 do tom de 3 kHz
    (xs, _ys, _r) = achados("amostras", pico)["amostra"]
    assert len(xs) == pytest.approx(24 * um_px * 200_000, abs=2)
    an.por(Anotacao(an.novo_id(), "nivel", 0.05, 1.5, faixa=faixa))
    subida = float(pontos.subindo[pontos.subindo > 0.03][0])
    (xs, ys, rotulos) = achados("niveis", subida + 1.3e-3)["nivel"]
    assert set(ys) == {1.5} and rotulos == ("cruzamento com o nível",) and all(abs(xs - subida - 1.3e-3) < 1.5e-3)
