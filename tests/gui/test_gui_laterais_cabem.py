"""As laterais que rolam só na vertical (``componentes.basicos.RolagemVertical``) cabem na largura delas, em português
e em inglês: nenhuma linha mais larga que a área, e nada que role de lado. O relato de 03/12/2026: as propriedades das
Figuras cortadas dos dois lados (a aba Figura pedia 530 px numa lateral de 340, e o Tab ou o gesto de lado do
touchpad empurravam o conteúdo para a esquerda). Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QCheckBox  # noqa: E402
from sh_analyzer_gui import idioma  # noqa: E402
from sh_analyzer_gui.areas.figuras.propriedades import ABAS  # noqa: E402
from sh_analyzer_gui.componentes.basicos import RolagemVertical  # noqa: E402
from sh_analyzer_gui.dados.objetos_da_pagina import novo  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401


@pytest.fixture(params=["pt-BR", "en"])
def lingua(request, qapp):
    idioma.instalar(qapp, request.param)
    yield request.param
    idioma.instalar(qapp, "pt-BR")


def _medir(rolagem: RolagemVertical) -> tuple[int, int, int]:
    """O que o conteúdo pede de largura, o que a área tem e o quanto rola de lado."""
    return (
        rolagem.widget().layout().minimumSize().width(),
        rolagem.viewport().width(),
        rolagem.horizontalScrollBar().maximum(),
    )


def test_as_propriedades_das_figuras_cabem_na_lateral(lingua, janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    props = area.propriedades
    # O que mais alarga cada parte à vista: o inset ligado.
    props.secao_do_inset.findChild(QCheckBox, "inset_ligado").setChecked(True)
    texto = novo("balao", "t", 5.0, 5.0)
    imagem = novo(
        "imagem", "i", 5.0, 5.0, arquivo=str(tmp_path / "um nome de arquivo bem comprido, com várias palavras.png")
    )
    area._mudar(area.figura.com(objetos=(texto, imagem), livre=True), "Livre", False)
    for chave, escolha in [*((c, ()) for c in ABAS), ("objeto", ("t",)), ("objeto", ("i",)), ("objeto", ("t", "i"))]:
        area.pagina.folha.mao.escolher(escolha)
        rolagem = props.aba(chave)
        props.abrir_aba(chave)
        qtbot.wait(30)
        assert isinstance(rolagem, RolagemVertical)
        precisa, tem, de_lado = _medir(rolagem)
        assert precisa <= tem and de_lado == 0, f"{lingua}, a aba {chave}: pede {precisa} px e tem {tem}"


def test_a_rolagem_vertical_nunca_rola_de_lado(qapp, qtbot):
    """Um conteúdo mais largo que a área fica com a largura dela (o que não cabe é cortado dentro dele, e o teste de
    cima cobra que nada passe), e a barra de lado não tem para onde ir."""
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

    rolagem = RolagemVertical()
    qtbot.addWidget(rolagem)
    conteudo = QWidget()
    linha = QHBoxLayout(conteudo)
    linha.addWidget(QLabel("um rótulo bem mais largo que a lateral estreita " * 3))
    rolagem.setWidget(conteudo)
    rolagem.resize(200, 300)
    rolagem.show()
    qtbot.waitExposed(rolagem)
    assert conteudo.width() == rolagem.viewport().width() and rolagem.horizontalScrollBar().maximum() == 0
