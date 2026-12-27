"""A mão nas Figuras (``areas/figuras/mao.py`` e ``folha.py``; docs/plan-v1.5.md, FIG-04, FIG-06 e ANG-02), pela janela:
escolher, mover, esticar, girar, copiar, criar e o teclado. Sem tela."""

import math

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from sh_analyzer_gui.areas.figuras.mao import Ferramenta  # noqa: E402
from sh_analyzer_gui.dados.objetos_da_pagina import Objeto, Trecho, novo  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from test_gui_figuras_no_mouse import SEM, _arrastar, _clicar, _mouse, _redesenhada  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402

SHIFT, CTRL, ALT = (
    Qt.KeyboardModifier.ShiftModifier,
    Qt.KeyboardModifier.ControlModifier,
    Qt.KeyboardModifier.AltModifier,
)
ESQUERDO = Qt.MouseButton.LeftButton
A = Objeto("a", "retangulo", 5.0, 5.0, 20.0, 10.0, fundo="#ff0000")
B = Objeto("b", "elipse", 40.0, 5.0, 10.0, 10.0, fundo="#00ff00")
C = novo("texto", "c", 5.0, 40.0, trechos=(Trecho("Um texto"),))


@pytest.fixture
def area(janela, qtbot, tmp_path):  # noqa: F811
    """Uma página livre e alta, com o painel embaixo e três objetos em cima."""
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    f = area.figura
    painel = f.paineis[0].__class__(f.paineis[0].id, vista=f.paineis[0].vista, caixa=(0.2, 0.6, 0.6, 0.3))
    _redesenhada(
        qtbot,
        area,
        lambda: area._mudar(f.com(livre=True, altura_mm=120.0, paineis=(painel,), objetos=(A, B, C)), "Livre", False),
    )
    area.pagina.definir_caber(False)
    qtbot.waitUntil(lambda: _parada(area), timeout=ESPERA_MS)
    return area


def _parada(area) -> bool:
    d = area._desenhista
    return not area.espera.isActive() and area._desenhando is None and d is not None and d.viva.figura == area.figura


def _px(area, x: float, y: float) -> QPointF:
    return area.pagina.folha.mao.px((x, y))


def _leva(area, de, ate, mods=SEM, depois=None):
    _arrastar(area.pagina.folha, _px(area, *de), _px(area, *ate), mods=mods, depois=depois)


def test_escolher_com_o_clique_o_shift_e_o_laco(area):
    folha, passos = area.pagina.folha, area.projeto.pilha.index()
    _clicar(folha, _px(area, 10, 10))
    assert folha.selecao == ["a"]
    _mouse(folha, QEvent.Type.MouseButtonPress, _px(area, 45, 10), ESQUERDO, SHIFT)
    _mouse(folha, QEvent.Type.MouseButtonRelease, _px(area, 45, 10), Qt.MouseButton.NoButton, SHIFT)
    assert folha.selecao == ["a", "b"]
    _mouse(folha, QEvent.Type.MouseButtonPress, _px(area, 10, 10), ESQUERDO, SHIFT)
    _mouse(folha, QEvent.Type.MouseButtonRelease, _px(area, 10, 10), Qt.MouseButton.NoButton, SHIFT)
    assert folha.selecao == ["b"]
    _clicar(folha, _px(area, 60, 30))
    assert folha.selecao == []
    _leva(area, (1, 1), (60, 30))
    assert folha.selecao == ["a", "b"] and area.projeto.pilha.index() == passos  # escolher não é um passo


def test_mover_grava_um_passo_e_a_tela_anda_na_hora(area, qtbot):
    folha, pilha = area.pagina.folha, area.projeto.pilha
    passos, desenhos = pilha.index(), []
    area.desenhada.connect(lambda: desenhos.append(1))
    antes = folha.imagem
    de = _px(area, 10, 10)
    _mouse(folha, QEvent.Type.MouseButtonPress, de, ESQUERDO, SEM)
    _mouse(folha, QEvent.Type.MouseMove, de + QPointF(30, 0), ESQUERDO, CTRL)
    assert folha.imagem != antes and not desenhos and pilha.index() == passos  # sem Matplotlib e sem passo
    _mouse(folha, QEvent.Type.MouseMove, de + QPointF(60, 40), ESQUERDO, CTRL)
    _mouse(folha, QEvent.Type.MouseButtonRelease, de + QPointF(60, 40), Qt.MouseButton.NoButton, CTRL)
    o = area.figura.item("a")
    assert (o.x, o.y) == pytest.approx((5 + 60 / folha.por_mm, 5 + 40 / folha.por_mm), abs=0.06)
    assert pilha.index() == passos + 1 and folha.selecao == ["a"]
    qtbot.waitUntil(lambda: _parada(area), timeout=ESPERA_MS)
    pilha.undo()
    assert area.figura.item("a") == A


def test_o_ima_e_a_chave_dele(area):
    """A borda de cima de b, a menos de 1 mm da de baixo de a (15 mm), encaixa nela; com a chave do rodapé desligada, não."""
    for ligado, fica in ((True, 15.0), (False, 15.6)):
        ajustes().ligar(ligado)
        try:
            _leva(area, (45, 10), (45, 40), depois=CTRL)
            b = area.figura.item("b")
            _leva(area, (b.x + 5, b.y + 5), (b.x + 5, 15.6 + 5))
            assert area.figura.item("b").y == pytest.approx(fica, abs=0.11 if fica != 15.0 else 1e-6)
            area.projeto.pilha.undo()
            area.projeto.pilha.undo()
        finally:
            ajustes().ligar(True)
    assert area.pagina.folha.mao.gesto is None


def test_o_shift_anda_reto_e_o_alt_leva_uma_copia(area, qtbot):
    _leva(area, (10, 10), (30, 13), depois=SHIFT | CTRL)
    assert area.figura.item("a").y == 5.0 and area.figura.item("a").x == pytest.approx(25.0, abs=0.1)
    n = len(area.figura.objetos)
    a = area.figura.item("a")
    _leva(area, (a.x + 5, 10), (a.x + 5, 30), depois=ALT | CTRL)
    (copia,) = area.pagina.folha.selecao
    assert len(area.figura.objetos) == n + 1 and copia != "a" and area.figura.item("a") == a
    assert area.figura.item(copia).y == pytest.approx(25.0, abs=0.1)


def test_as_alcas_esticam_e_giram(area):
    folha = area.pagina.folha
    _clicar(folha, _px(area, 10, 10))
    canto = next(a for a in folha.mao.alcas() if a.dado == (1, 1)).onde
    _arrastar(folha, canto, _px(area, 35, 25), depois=CTRL)
    a = area.figura.item("a")
    assert (a.x, a.y, a.largura, a.altura) == pytest.approx((5.0, 5.0, 30.0, 20.0), abs=0.11)
    giro = next(a for a in folha.mao.alcas() if a.tipo == "giro").onde
    meio = _px(area, 20, 15)
    _arrastar(folha, giro, meio + QPointF(200, 3), depois=SEM)  # quase na horizontal: prende em -90
    assert area.figura.item("a").giro == -90.0
    # Vários: o canto aumenta os dois na mesma proporção.
    folha.mao.escolher(["a", "b"])
    q = folha.mao.caixa_da_selecao()
    canto = next(a for a in folha.mao.alcas() if a.dado == (1, 1)).onde
    _arrastar(folha, canto, _px(area, q.x + 2 * q.largura, q.y + 2 * q.altura), depois=CTRL)
    assert area.figura.item("b").largura == pytest.approx(20.0, abs=0.3)


def test_o_painel_se_move_e_o_duplo_clique_entra_nos_dados(area, qtbot):
    folha = area.pagina.folha
    (p,) = area.figura.paineis
    centro = folha.area_dos_dados(p.id).center()
    _arrastar(folha, centro, centro + QPointF(0, -40), depois=CTRL)
    assert folha.selecao == [p.id] and area.figura.paineis[0].caixa[1] < 0.6
    assert area.figura.paineis[0].limites_x is None
    qtbot.waitUntil(lambda: _parada(area), timeout=ESPERA_MS)
    centro = folha.area_dos_dados(p.id).center()
    _mouse(folha, QEvent.Type.MouseButtonDblClick, centro, ESQUERDO)
    assert folha.modo_dos_dados == p.id
    caixa = area.figura.paineis[0].caixa
    _arrastar(folha, centro, centro + QPointF(25, 0))
    assert area.figura.paineis[0].caixa == caixa and area.figura.paineis[0].limites_x is not None
    folha.setFocus()
    qtbot.keyClick(folha, Qt.Key.Key_Escape)
    assert folha.modo_dos_dados == ""


@pytest.mark.parametrize("tipo", ["retangulo", "elipse", "seta", "linha", "chave", "balao", "chamada"])
def test_criar_com_o_mouse(area, tipo):
    folha, n = area.pagina.folha, len(area.figura.objetos)
    folha.mao.usar(Ferramenta(tipo))
    assert folha.cursor().shape() == Qt.CursorShape.CrossCursor
    _leva(area, (60, 40), (80, 55), depois=CTRL)
    assert len(area.figura.objetos) == n + 1 and folha.mao.ferramenta is None
    novo_objeto = area.figura.objetos[-1]
    assert novo_objeto.tipo == tipo and folha.selecao == [novo_objeto.id]
    if tipo in ("retangulo", "elipse", "chave"):
        assert (novo_objeto.x, novo_objeto.largura) == pytest.approx((60.0, 20.0), abs=0.3)


def test_criar_por_pontos_e_desistir(area, qtbot):
    folha, n = area.pagina.folha, len(area.figura.objetos)
    folha.mao.usar(Ferramenta("poligono"))
    for x, y in ((60, 40), (80, 40), (80, 55)):
        _clicar(folha, _px(area, x, y))
        _mouse(folha, QEvent.Type.MouseMove, _px(area, x - 1, y + 1), Qt.MouseButton.NoButton)
    folha.setFocus()
    qtbot.keyClick(folha, Qt.Key.Key_Return)
    assert len(area.figura.objetos) == n + 1 and len(area.figura.objetos[-1].pontos) == 3
    folha.mao.usar(Ferramenta("retangulo"))
    _mouse(folha, QEvent.Type.MouseButtonPress, _px(area, 60, 40), ESQUERDO)
    _mouse(folha, QEvent.Type.MouseMove, _px(area, 80, 60), ESQUERDO)
    qtbot.keyClick(folha, Qt.Key.Key_Escape)
    assert folha.mao.gesto is None and len(area.figura.objetos) == n + 1
    qtbot.keyClick(folha, Qt.Key.Key_Escape)
    assert folha.mao.ferramenta is None


def test_as_setas_juntam_os_passos_e_o_tab_percorre(area, qtbot):
    folha, pilha = area.pagina.folha, area.projeto.pilha
    _clicar(folha, _px(area, 10, 10))
    passos = pilha.index()
    qtbot.keyClick(folha, Qt.Key.Key_Right)
    qtbot.keyClick(folha, Qt.Key.Key_Right)
    qtbot.keyClick(folha, Qt.Key.Key_Down, SHIFT)
    a = area.figura.item("a")
    assert (a.x, a.y) == (7.0, 15.0) and pilha.index() == passos + 1
    folha.mao.escolher([])
    vistos = set()
    for _ in range(4):
        qtbot.keyClick(folha, Qt.Key.Key_Tab)
        vistos |= set(folha.selecao)
    assert {"a", "b"} <= vistos


def test_a_ponta_de_uma_seta_e_o_alvo_do_balao(area, qtbot):
    folha = area.pagina.folha
    seta = novo("seta", "s", 0, 0).com_os_pontos([(60.0, 30.0), (80.0, 30.0)])
    balao = novo("balao", "n", 40.0, 55.0, alvo=(60.0, 60.0))
    _redesenhada(
        qtbot, area, lambda: area._mudar(area.figura.com(objetos=(*area.figura.objetos, seta, balao)), "x", False)
    )
    folha.mao.escolher(["s"])
    ponta = next(a for a in folha.mao.alcas() if a.dado == 1).onde
    _arrastar(folha, ponta, _px(area, 60.4, 45), depois=SEM)  # quase na vertical: o passo de ângulo prende
    s = area.figura.item("s")
    assert s.largura == pytest.approx(0.0, abs=1e-6) and s.altura == pytest.approx(15.0, abs=0.3)
    folha.mao.escolher(["n"])
    alvo = next(a for a in folha.mao.alcas() if a.tipo == "alvo").onde
    _arrastar(folha, alvo, _px(area, 70, 65), depois=CTRL)
    assert area.figura.item("n").alvo == pytest.approx((70.0, 65.0), abs=0.3)
    x = area.figura.item("n").x
    folha.mao.escolher(["n"])
    _leva(area, (40, 55), (45, 55), depois=CTRL)
    assert area.figura.item("n").x > x and area.figura.item("n").alvo == pytest.approx((70.0, 65.0), abs=0.3)
    assert math.isfinite(folha.por_mm)


def test_a_regua_so_se_refaz_quando_muda(area, monkeypatch):
    """A folha repinta a cada quadro de um arrasto: a régua, que não mudou, sai pronta."""
    from sh_analyzer_gui.areas.figuras import pagina as mod

    pagina, feitas = area.pagina, []
    original = mod._tracos_da_regua
    monkeypatch.setattr(mod, "_tracos_da_regua", lambda *a: feitas.append(a) or original(*a))
    pagina.mostrar_a_regua(True)
    pagina.folha.parentWidget().repaint()
    feitas.clear()
    for _ in range(3):
        pagina.folha.repaint()
    assert not feitas
    pagina.ampliar(3)
    pagina.folha.parentWidget().repaint()
    assert len(feitas) == 2  # a de cima e a do lado, no zoom novo
