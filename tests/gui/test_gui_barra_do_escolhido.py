"""A barra ao lado do que foi clicado nas Figuras (``areas/figuras/barra_do_escolhido.py``; docs/plan-v1.5.md, FIG-05),
pela janela: o que ela mostra em cada escolha, o que cada campo muda, e quando ela some. Sem tela."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from test_gui_a_mao_nas_figuras import _leva, _px, area  # noqa: E402,F401
from test_gui_figuras_no_mouse import SEM, _clicar, _elemento, _meio, _mouse, _redesenhada  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402


def _na_curva(area, chave: str) -> QPointF:  # noqa: F811
    """Um ponto da curva dentro do eixo e longe da outra."""
    folha = area.pagina.folha
    curvas = {e.chave: e for e in folha.elementos if e.tipo == "curva"}
    e = curvas[chave]
    x0, y0, x1, y1 = e.eixo.caixa
    outras = [c for k, c in curvas.items() if k != chave]
    f = folha._fator()
    for x, y in e.pontos[len(e.pontos) // 4 :]:
        dentro = x0 + 4 < x < x1 - 4 and y0 + 4 < y < y1 - 4
        ponto = QPointF(x, y) * f
        if dentro and folha.elemento_em(ponto.x(), ponto.y()) is e and folha.mao.item_em(ponto) in ("", e.painel):
            if all(np.isinf(c.distancia(x, y, 5.0 / f)) for c in outras):
                return ponto
    raise AssertionError("a curva não tem um ponto livre")


def _campo(area, nome: str):  # noqa: F811
    assert area.barra.isVisible(), nome
    return area.barra.campos[nome]


def _opcao(area, nome: str, valor) -> None:  # noqa: F811
    """Escolhe no menu do botão, como o clique."""
    menu = _campo(area, nome).menu()
    menu.aboutToShow.emit()
    next(a for a in menu.actions() if a.text() == valor).trigger()


@pytest.fixture
def na_grade(janela, qtbot, tmp_path):  # noqa: F811
    return _figura_com_dois_tracos(janela, qtbot, tmp_path)


def test_o_clique_na_curva_abre_as_edicoes_dela(na_grade, qtbot):
    area, folha = na_grade, na_grade.pagina.folha  # noqa: F811
    chave = next(e.chave for e in folha.elementos if e.tipo == "curva")
    ponto = _na_curva(area, chave)
    _clicar(folha, ponto)
    assert area.barra.alvo.tipo == "curva" and folha.elemento.chave == chave
    assert area.propriedades.secao_dos_tracos.traco.currentData() == chave  # a coluna da direita acompanha

    def estilo():
        return area.figura.paineis[0].estilo_do_traco(chave)

    passos = area.projeto.pilha.index()
    _redesenhada(qtbot, area, lambda: _campo(area, "cor").corMudou.emit("#d55e00"))
    _redesenhada(qtbot, area, lambda: _campo(area, "espessura").setValue(2.0))
    _redesenhada(qtbot, area, lambda: _opcao(area, "traco", "tracejado"))
    _redesenhada(qtbot, area, lambda: _opcao(area, "marcador", "círculo"))
    _redesenhada(qtbot, area, _campo(area, "preencher").click)
    nome = _campo(area, "nome")
    nome.setText("Rede")
    _redesenhada(qtbot, area, nome.editingFinished.emit)
    e = estilo()
    assert (e.cor, e.espessura_pt, e.tracejado, e.marcador, e.preencher, e.nome) == (
        "#d55e00",
        2.0,
        "--",
        "o",
        True,
        "Rede",
    )
    assert area.projeto.pilha.index() == passos + 6
    # Desfazer volta um de cada vez, e a barra (a mesma, sem ser remontada) acompanha.
    assert _campo(area, "nome") is nome
    _redesenhada(qtbot, area, area.projeto.pilha.undo)
    assert estilo().nome is None and nome.text() == "" and nome.placeholderText()


def test_os_numeros_do_eixo_abrem_o_eixo(na_grade, qtbot):
    area, folha = na_grade, na_grade.pagina.folha  # noqa: F811
    _clicar(folha, _meio(folha, _elemento(folha, "numeros_x")))
    assert area.barra.alvo.tipo == "eixo" and "log" not in area.barra.campos  # o tempo não tem a escala log
    fim = _campo(area, "maximo")
    fim.setText("5 ms")
    _redesenhada(qtbot, area, fim._confirmar)
    inicio, limite = area.figura.paineis[0].limites_x
    assert limite == pytest.approx(5e-3) and inicio < limite
    antes = area.figura
    fim.setText("-1 s")  # antes do começo: não muda nada, e o campo o diz
    fim._confirmar()
    assert area.figura is antes
    _redesenhada(qtbot, area, _campo(area, "grade").click)
    assert area.figura.estilo.grade
    # O nome do eixo é do eixo também.
    _clicar(folha, _meio(folha, _elemento(folha, "nome_y")))
    assert area.barra.alvo.tipo == "eixo" and "formato" in area.barra.campos


def test_a_legenda_e_os_textos_do_painel(na_grade, qtbot):
    area, folha = na_grade, na_grade.pagina.folha  # noqa: F811
    legenda = folha.retangulo(_elemento(folha, "legenda"))
    entradas = [folha.retangulo(e) for e in folha.elementos if e.tipo == "entrada"]
    livre = next(
        p
        for x in np.linspace(legenda.left() + 1, legenda.right() - 1, 60)
        for y in np.linspace(legenda.top() + 1, legenda.bottom() - 1, 30)
        if not any(r.contains(p := QPointF(x, y)) for r in entradas)
    )
    _clicar(folha, livre)
    assert area.barra.alvo.tipo == "legenda"
    ids = [t.id for t in area.propriedades.secao_dos_tracos.tracos]
    menu = _campo(area, "ordem").menu()
    menu.aboutToShow.emit()
    assert not menu.actions()[0].isEnabled()  # o primeiro já está em cima
    _redesenhada(qtbot, area, menu.actions()[1].trigger)
    assert area.figura.paineis[0].legenda_ordem == (ids[1], ids[0])
    _redesenhada(qtbot, area, lambda: _opcao(area, "lugar", "embaixo, à esquerda"))
    assert area.figura.paineis[0].legenda == "inf_esq"


def test_num_texto_numa_forma_e_em_varios(area, qtbot):  # noqa: F811
    folha = area.pagina.folha
    folha.mao.escolher(["c"])
    assert area.barra.alvo.tipo == "texto"
    _campo(area, "negrito").click()
    _campo(area, "tamanho").setValue(24.0)
    c = area.figura.item("c")
    assert c.negrito and c.tamanho_pt == 24.0 and area.barra.alvo.tipo == "texto"
    folha.mao.escolher(["a"])
    assert area.barra.alvo.tipo == "forma"
    _campo(area, "cantos").setValue(3.0)
    _campo(area, "fundo").corMudou.emit("")
    _campo(area, "sombra").click()
    a = area.figura.item("a")
    assert (a.raio_mm, a.fundo, a.sombra) == (3.0, "", True)
    folha.mao.escolher(["a", "b"])
    assert area.barra.alvo.tipo == "varios" and "distribuir_x" not in area.barra.campos
    _campo(area, "alinhar_esquerda").click()
    assert area.figura.item("a").x == area.figura.item("b").x


def test_a_barra_fica_dentro_da_pagina_e_fora_do_escolhido(area, qtbot):  # noqa: F811
    folha, pagina = area.pagina.folha, area.pagina
    for id_ in ("a", "b", "c"):
        folha.mao.escolher([id_])
        barra, visivel = area.barra.geometry(), pagina.rolagem.geometry()
        assert area.barra.isVisible() and visivel.contains(barra), id_
        caixa = area.barra._caixa(area.barra.alvo).translated(folha.mapTo(pagina, QPointF(0, 0)))
        assert not caixa.toRect().intersects(barra), id_


def test_a_barra_some_no_gesto_com_o_esc_e_com_a_preferencia(area, qtbot):  # noqa: F811
    folha, visiveis = area.pagina.folha, []
    folha.mao.escolher(["a"])
    assert area.barra.isVisible()
    de, ate = _px(area, 12, 8), _px(area, 30, 40)
    _mouse(folha, QEvent.Type.MouseButtonPress, de, Qt.MouseButton.LeftButton)
    _mouse(folha, QEvent.Type.MouseMove, ate, Qt.MouseButton.LeftButton)
    visiveis.append(area.barra.isVisible())
    _mouse(folha, QEvent.Type.MouseButtonRelease, ate, Qt.MouseButton.NoButton)
    visiveis.append(area.barra.isVisible())
    assert visiveis == [False, True]
    QTest.keyClick(area.barra, Qt.Key.Key_Escape)
    assert not area.barra.isVisible() and folha.selecao == ["a"]  # a escolha fica
    folha.mao.escolher(["b"])
    assert area.barra.isVisible()
    preferencias.mudar_barra_na_curva(False)
    try:
        folha.mao.escolher(["a"])
        assert not area.barra.isVisible()
    finally:
        preferencias.mudar_barra_na_curva(True)


def test_no_papel_a_barra_e_a_da_pagina(area, qtbot):  # noqa: F811
    folha = area.pagina.folha
    _clicar(folha, _px(area, 70, 45))
    assert area.barra.alvo.tipo == "pagina" and area.propriedades.currentIndex() == 0
    _campo(area, "fundo").corMudou.emit("#fff8e7")
    _campo(area, "margens").setValue(5.0)
    assert area.figura.fundo == "#fff8e7" and area.figura.margens_mm == (5.0,) * 4
    folha.mao.escolher(["a"])
    assert area.barra.alvo.tipo == "forma"


def test_na_pagina_livre_o_clique_escolhe_a_curva_e_o_arrasto_leva_o_painel(area, qtbot):  # noqa: F811
    folha = area.pagina.folha
    ponto = _na_curva(area, next(e.chave for e in folha.elementos if e.tipo == "curva"))
    _clicar(folha, ponto)
    painel = area.figura.paineis[0]
    assert folha.selecao == [painel.id] and area.barra.alvo.tipo == "curva"
    # Outro clique, agora arrastando dali: quem anda é o painel, e não os limites dele.
    mm = folha.mao.mm(ponto)
    _leva(area, mm, (mm[0] + 6, mm[1] - 8), mods=SEM)
    novo = area.figura.paineis[0]
    assert novo.caixa != painel.caixa and novo.limites_x == painel.limites_x
    qtbot.waitUntil(lambda: area._desenhando is None, timeout=ESPERA_MS)


def test_a_sangria_sai_so_quando_a_pagina_tem_uma(area):  # noqa: F811
    exportacao = area.exportacao
    exportacao.sangria.setChecked(True)
    assert exportacao.sangria.isHidden() and not exportacao.opcoes().sangria
    area._mudar(area.figura.com(sangria_mm=3.0), "Sangria", False)
    assert not exportacao.sangria.isHidden() and exportacao.opcoes().sangria
