"""Os comandos dos itens escolhidos nas Figuras (``areas/figuras/editor_de_itens.py``) e o texto editado em cima do objeto
(``editor_de_texto.py``); docs/plan-v1.5.md, FIG-03 a FIG-05. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent, QMimeData, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QTextCursor  # noqa: E402
from sh_analyzer_gui.dados.objetos_da_pagina import Trecho  # noqa: E402
from test_gui_a_mao_nas_figuras import A, B, _clicar, _mouse, _parada, _px, area  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402

SEM, SHIFT, CTRL = (
    Qt.KeyboardModifier.NoModifier,
    Qt.KeyboardModifier.ShiftModifier,
    Qt.KeyboardModifier.ControlModifier,
)


def _editor(area):  # noqa: F811
    editor = area.itens.editor
    assert editor is not None
    return editor


def _item(area, id_):  # noqa: F811
    return area.figura.item(id_)


def test_alinhar_distribuir_igualar_e_a_ordem_sao_um_passo_cada(area):  # noqa: F811
    itens, pilha = area.itens, area.projeto.pilha
    area.pagina.folha.mao.escolher(["a", "b"])
    passos = pilha.index()
    itens.alinhar("direita")
    assert _item(area, "a").x + _item(area, "a").largura == pytest.approx(_item(area, "b").x + _item(area, "b").largura)
    itens.igualar("ambos")
    assert (_item(area, "b").largura, _item(area, "b").altura) == (20.0, 10.0)
    itens.na_ordem("frente")
    assert area.figura.em_camadas()[-2:] == ("a", "b")
    assert pilha.index() == passos + 3
    area.pagina.folha.mao.escolher(["a"])
    itens.alinhar("centro")  # um só: na página
    a = _item(area, "a")
    assert a.x + a.largura / 2 == pytest.approx(area.figura.largura_mm / 2)
    # Nada muda: nenhum passo a mais.
    n = pilha.index()
    itens.alinhar("centro")
    assert pilha.index() == n


def test_agrupar_travar_e_esconder(area):  # noqa: F811
    folha, itens = area.pagina.folha, area.itens
    folha.mao.escolher(["a", "b"])
    itens.agrupar()
    assert _item(area, "a").grupo == _item(area, "b").grupo != ""
    _clicar(folha, _px(area, 60, 30))
    _clicar(folha, _px(area, 10, 10))
    assert set(folha.selecao) == {"a", "b"}
    itens.desagrupar()
    assert not _item(area, "a").grupo
    folha.mao.escolher(["a"])
    itens.travar()
    assert _item(area, "a").travado
    assert not itens.campos("Cor", fundo="#123456")  # o travado não muda
    itens.travar()
    assert not _item(area, "a").travado
    itens.esconder()
    assert _item(area, "a").oculto and folha.selecao == []
    itens.esconder(["a"])
    assert not _item(area, "a").oculto


def test_apagar_duplicar_copiar_e_colar_pelo_teclado(area, qtbot):  # noqa: F811
    folha = area.pagina.folha
    folha.mao.escolher(["a"])
    area.itens.acoes["copiar"].trigger()
    area.itens.acoes["colar"].trigger()
    area.itens.acoes["colar"].trigger()
    copias = [o for o in area.figura.objetos if o.tipo == "retangulo" and o.id != "a"]
    assert [c.x - A.x for c in copias] == [5.0, 10.0] and folha.selecao == [copias[-1].id]
    area.duplicar_painel()  # o Ctrl+D
    assert len([o for o in area.figura.objetos if o.tipo == "retangulo"]) == 4
    folha.mao.escolher(["a", "b"])
    area.tirar_o_escolhido()  # o Delete
    assert {"a", "b"}.isdisjoint({o.id for o in area.figura.objetos})
    area.projeto.pilha.undo()
    assert (_item(area, "a"), _item(area, "b")) == (A, B)
    folha.mao.escolher(["a"])
    area.itens.recortar()
    assert _item(area, "a") is None
    # Colar um texto qualquer: não há o que fazer, e nenhum passo.
    QGuiApplication.clipboard().setText("um texto qualquer")
    n = area.projeto.pilha.index()
    area.itens.colar()
    assert area.projeto.pilha.index() == n


def test_colar_com_a_area_de_transferencia_sem_nada(area, monkeypatch):  # noqa: F811
    """Sem nada copiado, o sistema pode não dar dados nenhuns (o Wayland, com a janela sem o foco)."""
    monkeypatch.setattr(type(QGuiApplication.clipboard()), "mimeData", lambda *_: None)
    n = area.projeto.pilha.index()
    area.itens.colar()
    assert area.projeto.pilha.index() == n


def test_por_e_colar_uma_imagem(area, tmp_path):  # noqa: F811
    imagem = QImage(200, 100, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#336699"))
    arquivo = tmp_path / "foto.png"
    assert imagem.save(str(arquivo))
    dados = QMimeData()
    dados.setUrls([QUrl.fromLocalFile(str(arquivo))])
    QGuiApplication.clipboard().setMimeData(dados)
    area.itens.colar()
    o = area.figura.objetos[-1]
    assert o.tipo == "imagem" and o.largura / o.altura == pytest.approx(2.0, abs=0.01)
    assert area.pagina.folha.selecao == [o.id]
    n = len(area.figura.objetos)
    ruim = tmp_path / "ruim.png"
    ruim.write_bytes(b"nada")
    area.itens.por_uma_imagem(ruim)
    assert len(area.figura.objetos) == n


def test_o_texto_se_edita_em_cima_dele(area, qtbot):  # noqa: F811
    folha = area.pagina.folha
    _mouse(folha, QEvent.Type.MouseButtonDblClick, _px(area, 8, 42), Qt.MouseButton.LeftButton)
    editor = area.itens.editor
    assert editor is not None and folha.em_edicao == "c" and editor.toPlainText() == "Um texto"
    assert editor.trechos() == (Trecho("Um texto"),)  # abrir não muda nada
    # Uma palavra em negrito e um subscrito.
    cursor = editor.textCursor()
    cursor.setPosition(3)
    cursor.setPosition(8, QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)
    editor.alternar("negrito")
    editor.moveCursor(QTextCursor.MoveOperation.End)
    editor.alternar("negrito")
    editor.alternar("sub")
    editor.insertPlainText("2")
    assert editor.trechos() == (Trecho("Um "), Trecho("texto", negrito=True), Trecho("2", posicao="sub"))
    passos = area.projeto.pilha.index()
    qtbot.keyClick(editor, Qt.Key.Key_Return, CTRL)
    assert area.itens.editor is None and folha.em_edicao == ""
    assert _item(area, "c").trechos == (Trecho("Um "), Trecho("texto", negrito=True), Trecho("2", posicao="sub"))
    assert area.projeto.pilha.index() == passos + 1
    qtbot.waitUntil(lambda: _parada(area), timeout=ESPERA_MS)
    # O Esc desiste; e apagar tudo tira o objeto.
    area.itens.editar_o_texto("c")
    _editor(area).setPlainText("Outro")
    qtbot.keyClick(area.itens.editor, Qt.Key.Key_Escape)
    assert _item(area, "c").texto == "Um texto2"
    area.itens.editar_o_texto("c")
    _editor(area).setPlainText("  ")
    area.itens.fechar_o_editor()
    assert _item(area, "c") is None


def test_o_texto_em_varias_linhas_vai_e_volta(area):  # noqa: F811
    trechos = (
        Trecho("Linha um\nLinha "),
        Trecho("dois", cor="#cc0000", tamanho_pt=14.0),
        Trecho("\nTrês", italico=True),
    )
    c = _item(area, "c").com(trechos=trechos, largura=60.0, alinhamento="centro")
    area._mudar(area.figura.com(objetos=(*area.figura.objetos[:2], c)), "x", False)
    area.itens.editar_o_texto("c")
    assert area.itens.editor.trechos() == c.trechos
    area.itens.editor.desistir()


def test_a_equacao_mostra_a_previa_enquanto_se_escreve(area, qtbot):  # noqa: F811
    area.itens.por("equacao", (40.0, 50.0))
    editor = area.itens.editor
    assert editor is not None and editor.codigo and area.pagina.folha.em_edicao == ""
    id_ = editor.objeto.id
    editor.setPlainText("\\frac{a}{b}")
    assert area.pagina.folha.figura.item(id_).texto == "\\frac{a}{b}"
    editor.gravar()
    assert _item(area, id_).texto == "\\frac{a}{b}"


def test_o_menu_dos_itens(area):  # noqa: F811
    area.pagina.folha.mao.escolher(["a"])
    nomes = {a.objectName() for a in area.itens.menu().actions()}
    assert {"menu_copiar", "menu_duplicar", "menu_travar", "menu_apagar"} <= nomes and "menu_agrupar" not in nomes
    area.pagina.folha.mao.escolher(["a", "b"])
    menu = area.itens.menu()
    assert menu.findChildren(type(menu)), "sem os submenus"
    area.pagina.folha.mao.escolher(["c"])
    assert "menu_editar" in {a.objectName() for a in area.itens.menu().actions()}
