"""A página da figura editada com o mouse (docs/gui-melhorias.md, 5.2), pela janela: o clique que escolhe um elemento
e abre a aba dele, o arrasto da legenda, do rótulo, dos dados e da borda da página (um passo de desfazer cada), as
guias, o Ctrl e a roda, as setas, o Tab e a edição no lugar. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from espera_da_figura import figura_redesenhada  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402

SEM = Qt.KeyboardModifier.NoModifier


def _mouse(folha, tipo, ponto: QPointF, botoes, mods=SEM):
    botao = Qt.MouseButton.LeftButton if tipo != QEvent.Type.MouseMove else Qt.MouseButton.NoButton
    evento = QMouseEvent(tipo, ponto, folha.mapToGlobal(ponto), botao, botoes, mods)
    QApplication.sendEvent(folha, evento)


def _arrastar(folha, de: QPointF, ate: QPointF, mods=Qt.KeyboardModifier.AltModifier, depois=None):
    """Aperta em ``de``, anda em dois passos e solta em ``ate`` (com o Alt: sem grudar nas guias). ``depois``: aperta sem
    tecla nenhuma, e anda com estas."""
    esquerdo = Qt.MouseButton.LeftButton
    if depois is not None:
        _mouse(folha, QEvent.Type.MouseButtonPress, de, esquerdo, SEM)
        for ponto in ((de + ate) / 2, ate):
            _mouse(folha, QEvent.Type.MouseMove, ponto, esquerdo, depois)
        _mouse(folha, QEvent.Type.MouseButtonRelease, ate, Qt.MouseButton.NoButton, depois)
        return
    _mouse(folha, QEvent.Type.MouseButtonPress, de, esquerdo, mods)
    _mouse(folha, QEvent.Type.MouseMove, (de + ate) / 2, esquerdo, mods)
    _mouse(folha, QEvent.Type.MouseMove, ate, esquerdo, mods)
    _mouse(folha, QEvent.Type.MouseButtonRelease, ate, Qt.MouseButton.NoButton, mods)


def _clicar(folha, ponto: QPointF):
    _mouse(folha, QEvent.Type.MouseButtonPress, ponto, Qt.MouseButton.LeftButton)
    _mouse(folha, QEvent.Type.MouseButtonRelease, ponto, Qt.MouseButton.NoButton)


def _elemento(folha, tipo: str):
    return next(e for e in folha.elementos if e.tipo == tipo)


def _meio(folha, e) -> QPointF:
    return folha.retangulo(e).center()


def _painel(area):
    return area.figura.paineis[0]


def _redesenhada(qtbot, area, gesto):
    with figura_redesenhada(qtbot, area, ESPERA_MS):
        gesto()


def test_escolher_arrastar_e_desfazer_pelo_mouse(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha, pilha = area.pagina.folha, janela.projeto.pilha
    tipos = {e.tipo for e in folha.elementos}
    assert {"eixo", "rotulo", "nome_x", "nome_y", "legenda", "entrada", "fundo"} <= tipos
    # O clique no nome do x o escolhe e abre a aba do painel, sem tirar o foco da página.
    area.propriedades.abrir_aba("figura")
    nome_x = _elemento(folha, "nome_x")
    _clicar(folha, _meio(folha, nome_x))
    assert folha.elemento == nome_x and area.propriedades.currentIndex() == 1
    # O arrasto da legenda a solta no lugar (a "livre"): um passo de desfazer.
    legenda = _elemento(folha, "legenda")
    antes, passos = folha.retangulo(legenda).center(), pilha.index()
    _redesenhada(qtbot, area, lambda: _arrastar(folha, antes, antes + QPointF(-30, 20)))
    p = _painel(area)
    eixo = legenda.eixo
    fx, fy = eixo.fracao(
        *(
            ((legenda.caixa[0] + legenda.caixa[2]) / 2 - 30 * _escala(folha)),
            ((legenda.caixa[1] + legenda.caixa[3]) / 2 + 20 * _escala(folha)),
        )
    )
    assert p.legenda == "livre" and p.legenda_xy == pytest.approx((fx, fy), abs=1e-3)
    assert pilha.index() == passos + 1
    nova = _elemento(folha, "legenda")
    assert folha.retangulo(nova).center().x() == pytest.approx(antes.x() - 30, abs=2)
    _redesenhada(qtbot, area, pilha.undo)
    assert _painel(area).legenda == "melhor"
    # As setas movem o escolhido 0,5 pt (5 pt com o Shift).
    legenda = _elemento(folha, "legenda")
    _clicar(folha, _meio(folha, legenda))
    _redesenhada(qtbot, area, lambda: qtbot.keyClick(folha, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier))
    p = _painel(area)
    largura = legenda.eixo.caixa[2] - legenda.eixo.caixa[0]
    centro = (legenda.caixa[0] + legenda.caixa[2]) / 2
    passo = 5.0 * folha.dpi / 72.0
    assert p.legenda == "livre" and p.legenda_xy[0] == pytest.approx(
        (centro + passo - legenda.eixo.caixa[0]) / largura, abs=1e-3
    )
    # O rótulo arrastado ganha o deslocamento em pt.
    rotulo = _elemento(folha, "rotulo")
    de = _meio(folha, rotulo)
    _redesenhada(qtbot, area, lambda: _arrastar(folha, de, de + QPointF(12, 0)))
    ((nome, dx, dy),) = _painel(area).deslocamentos
    assert nome == "rotulo" and dx == pytest.approx(12 * _escala(folha) * 72 / folha.dpi, abs=0.05) and dy == 0
    # Os dados arrastados para a direita: o x anda para a esquerda.
    eixo = _elemento(folha, "eixo")
    x0, x1 = eixo.eixo.x
    meio = QPointF(folha.retangulo(eixo).left() + 8, folha.retangulo(eixo).bottom() - 6)
    _redesenhada(qtbot, area, lambda: _arrastar(folha, meio, meio + QPointF(40, 0)))
    lx = _painel(area).limites_x
    assert lx[0] < x0 and lx[1] < x1 and lx[1] - lx[0] == pytest.approx(x1 - x0, rel=1e-6)
    # O Ctrl e a roda ampliam em volta do ponto.
    eixo = _elemento(folha, "eixo")
    largura_antes = eixo.eixo.x[1] - eixo.eixo.x[0]
    ponto = folha.retangulo(eixo).center()
    roda = QWheelEvent(
        ponto,
        folha.mapToGlobal(ponto),
        QPoint(),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    _redesenhada(qtbot, area, lambda: QApplication.sendEvent(folha, roda))
    lx = _painel(area).limites_x
    assert lx[1] - lx[0] == pytest.approx(0.8 * largura_antes, rel=1e-3)
    # A borda de baixo da página arrastada: a figura mais alta.
    fundo = _elemento(folha, "fundo")
    altura = area.figura.altura_mm
    # Um ponto da borda sem outro elemento por cima: com outras fontes (as da CI), o nome do x desce até ela no meio.
    y = min(folha.retangulo(fundo).center().y(), folha.height() - 2)
    x = next(
        x
        for x in (folha.width() * k for k in (0.95, 0.85, 0.5, 0.15, 0.05))
        if getattr(folha.elemento_em(x, y), "tipo", None) == "fundo"
    )
    borda = QPointF(x, y)
    _redesenhada(qtbot, area, lambda: _arrastar(folha, borda, borda + QPointF(0, 30)))
    assert area.figura.altura_mm == pytest.approx(altura + 30 * _escala(folha) / folha.dpi * 25.4, abs=0.2)
    assert fundo.tipo == "fundo"


def _escala(folha) -> float:
    """Pixels da imagem por pixel lógico (1 sem tela)."""
    return 1.0 / folha._fator()


def test_as_guias_o_tab_e_a_edicao_no_lugar(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha = area.pagina.folha
    # A legenda solta a 3 px da borda esquerda do eixo gruda nela, e a guia aparece.
    legenda, eixo = _elemento(folha, "legenda"), _elemento(folha, "eixo")
    falta = folha.retangulo(eixo).left() - folha.retangulo(legenda).left() + 3
    d, (guias_x, _guias_y) = folha.grudar(legenda, QPointF(falta, 0.0))
    assert folha.retangulo(legenda).left() + d.x() == pytest.approx(folha.retangulo(eixo).left())
    assert guias_x == [pytest.approx(folha.retangulo(eixo).left())]
    # O Tab passa de um elemento a outro, e o Esc solta o escolhido.
    folha.setFocus()
    qtbot.keyClick(folha, Qt.Key.Key_Tab)
    primeiro = folha.elemento
    qtbot.keyClick(folha, Qt.Key.Key_Tab)
    assert primeiro is not None and folha.elemento not in (None, primeiro)
    qtbot.keyClick(folha, Qt.Key.Key_Escape)
    assert folha.elemento is None
    # O duplo clique no nome do x abre o campo com o nome sem a unidade; o Enter grava.
    nome_x = _elemento(folha, "nome_x")
    ponto = _meio(folha, nome_x)
    _mouse(folha, QEvent.Type.MouseButtonDblClick, ponto, Qt.MouseButton.LeftButton)
    editor = folha.editor
    assert editor is not None and editor.campo.text() == "Tempo"
    editor.campo.setText(r"Instante $t$")
    assert editor.previa.isVisibleTo(editor) and editor.previa.pixmap() is not None
    _redesenhada(qtbot, area, lambda: qtbot.keyClick(editor.campo, Qt.Key.Key_Return))
    assert _painel(area).nome_x == r"Instante $t$"
    # A entrada da legenda: o nome do traço; o Esc desiste.
    entrada = _elemento(folha, "entrada")
    _mouse(folha, QEvent.Type.MouseButtonDblClick, _meio(folha, entrada), Qt.MouseButton.LeftButton)
    folha.editor.campo.setText("outro")
    qtbot.keyClick(folha.editor.campo, Qt.Key.Key_Escape)
    assert _painel(area).estilo_do_traco(entrada.chave).nome is None
    _mouse(folha, QEvent.Type.MouseButtonDblClick, _meio(folha, entrada), Qt.MouseButton.LeftButton)
    folha.editor.campo.setText("V da rede")
    _redesenhada(qtbot, area, lambda: qtbot.keyClick(folha.editor.campo, Qt.Key.Key_Return))
    assert _painel(area).estilo_do_traco(entrada.chave).nome == "V da rede"
    assert any(e.tipo == "entrada" and e.texto == "V da rede" for e in folha.elementos)


def test_o_desenho_atrasado_nao_troca_a_figura_da_folha(janela, qtbot, tmp_path):  # noqa: F811
    """A prévia de um gesto se desenha em segundo plano: se ela chega depois de outra figura ter sido escolhida, a
    folha continua na escolhida (com a velha, o gesto seguinte mudaria a figura errada)."""
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha, primeira = area.pagina.folha, area.figura
    area._previa_da_mao(primeira.com(altura_mm=primeira.altura_mm + 5.0))
    qtbot.waitUntil(lambda: area._desenhando is not None, timeout=ESPERA_MS)
    segunda = area.nova_figura()
    na_folha = []
    mostrar = folha.mostrar
    folha.mostrar = lambda *a: (mostrar(*a), na_folha.append(folha.figura.id))
    qtbot.waitUntil(lambda: folha.pronta is not None and folha.pronta.figura.id == segunda.id, timeout=ESPERA_MS)
    assert set(na_folha) == {segunda.id} != {primeira.id}
