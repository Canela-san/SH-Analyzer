"""O editor de tabelas do caderno de notas (docs/gui-melhorias.md, seção 4, P3): as colunas alinhadas sozinhas
(``dados/tabela_markdown.py``, sem Qt) e, no editor, o Tab para a próxima célula, o Shift+Tab para a anterior e o
Enter para a linha nova."""

import pytest
from sh_analyzer_gui.dados import tabela_markdown as tm


def test_alinhar_as_colunas_com_o_alinhamento_da_separacao():
    linhas = ["| Grandeza | Valor |", "|:-|-:|", "| THD | 3,2 % |", "| f | 60 Hz | a mais |"]
    a = tm.alinhar(linhas)
    assert len({len(linha) for linha in a}) == 1                          # todas da mesma largura
    assert a[1] == "| :------- | ----: | ------ |"
    assert a[2] == "| THD      | 3,2 % |        |"                         # a coluna à direita
    assert a[3] == "| f        | 60 Hz | a mais |"
    assert tm.celulas(r"| a \| b | c") == [r"a \| b", "c"]                # o | escapado fica na célula
    assert tm.alinhar(["  |x|y|"]) == ["  | x   | y   |"]                  # o recuo da primeira linha
    centro = tm.alinhar(["|a|", "|:-:|", "|b|"])
    assert centro[1] == "| :-: |" and centro[2] == "|  b  |"


def test_o_bloco_a_celula_e_o_conteudo():
    linhas = ["texto", "| a | b |", "| --- | --- |", "| c | d |", "", "| e |"]
    assert tm.bloco_da_tabela(linhas, 3) == (1, 4) and tm.bloco_da_tabela(linhas, 0) is None
    assert tm.bloco_da_tabela(linhas, 5) == (5, 6)
    assert [tm.celula_na_posicao("| ab | cd |", i) for i in (0, 2, 5, 6, 10)] == [0, 0, 0, 1, 1]
    assert tm.conteudo_da_celula("| ab  | cd |", 0) == (2, 4)
    assert tm.conteudo_da_celula("|     | cd |", 0) == (2, 2)
    assert tm.e_separacao("| :-- | --: |") and not tm.e_separacao("| a | -- |")


@pytest.fixture
def editor(request):
    """O editor do caderno, e o qtbot (pedido depois do importorskip: sem o pytest-qt, o teste é pulado, e não um
    erro de fixture)."""
    pytest.importorskip("PySide6")
    pytest.importorskip("pytestqt")
    qtbot = request.getfixturevalue("qtbot")
    from sh_analyzer_gui.app import criar_aplicacao
    from sh_analyzer_gui.componentes.caderno_de_notas import EditorDeMarkdown

    criar_aplicacao([], tema="escuro")
    e = EditorDeMarkdown()
    qtbot.addWidget(e)
    return e, qtbot


def test_o_tab_e_o_enter_na_tabela(editor):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QTextCursor

    editor, qtbot = editor

    editor.setPlainText("Antes\n|Grandeza|Valor|\n|-|-|\n|THD|3 %|\nDepois")
    cursor = editor.textCursor()
    cursor.setPosition(len("Antes\n|Gr"))
    editor.setTextCursor(cursor)
    qtbot.keyClick(editor, Qt.Key.Key_Tab)                    # alinha e vai ao "Valor", selecionado
    assert editor.toPlainText().splitlines()[1:4] == ["| Grandeza | Valor |", "| -------- | ----- |",
                                                      "| THD      | 3 %   |"]
    assert editor.textCursor().selectedText() == "Valor"
    qtbot.keyClick(editor, Qt.Key.Key_Tab)                    # pula a separação: a primeira da linha de baixo
    assert editor.textCursor().selectedText() == "THD"
    qtbot.keyClick(editor, Qt.Key.Key_Backtab)
    assert editor.textCursor().selectedText() == "Valor"
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    qtbot.keyClicks(editor, "3,2 %")                          # escrever troca o selecionado
    qtbot.keyClick(editor, Qt.Key.Key_Tab)                    # da última célula: uma linha nova
    linhas = editor.toPlainText().splitlines()
    assert linhas[3] == "| THD      | 3,2 % |" and linhas[4] == "|          |       |" and linhas[5] == "Depois"
    qtbot.keyClicks(editor, "f")
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    qtbot.keyClicks(editor, "60 Hz")
    qtbot.keyClick(editor, Qt.Key.Key_Return)                 # o Enter: outra linha, no começo dela
    qtbot.keyClick(editor, Qt.Key.Key_Return)                 # na linha vazia: acaba a tabela
    qtbot.keyClicks(editor, "fim")
    assert editor.toPlainText().splitlines() == [
        "Antes", "| Grandeza | Valor |", "| -------- | ----- |", "| THD      | 3,2 % |", "| f        | 60 Hz |",
        "fim", "Depois"]
    # Um passo do desfazer por alinhamento, e fora da tabela o Tab é o de sempre.
    editor.moveCursor(QTextCursor.MoveOperation.Start)
    qtbot.keyClick(editor, Qt.Key.Key_Tab)
    assert editor.toPlainText().startswith("\tAntes")
