"""A cor de acento, o alto contraste e a partida que reabre o último projeto (docs/gui-melhorias.md, seção 2, P3).
Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtGui import QPalette  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.areas.configuracoes import DialogoDeConfiguracoes  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402
from sh_analyzer_gui.tema.cores import CONTRASTE_GRAFICO, CONTRASTE_TEXTO, contraste  # noqa: E402
from sh_analyzer_gui.tema.tokens import ACENTOS, TEMAS, variante  # noqa: E402
from test_gui_controle_projeto import captura, montar_projeto  # noqa: E402


@pytest.mark.parametrize("base", sorted(TEMAS))
@pytest.mark.parametrize("acento", sorted(ACENTOS))
@pytest.mark.parametrize("alto", [False, True])
def test_cada_variante_passa_nas_contas_do_tema(base, acento, alto):
    t = variante(TEMAS[base], acento, alto)
    for papel in ("texto", "texto2", "mudo", "acento", "ok", "aviso", "erro"):
        assert contraste(getattr(t, papel), t.superficie) >= CONTRASTE_TEXTO, (t.nome, papel)
    assert contraste(t.acento_texto, t.acento) >= CONTRASTE_TEXTO
    assert contraste(t.destaque_texto, t.destaque) >= CONTRASTE_TEXTO
    assert contraste(t.eixo, t.afundada) >= CONTRASTE_TEXTO
    assert all(contraste(c, t.afundada) >= CONTRASTE_GRAFICO for c in t.tracos)
    if alto:          # o alto contraste é mais alto que o normal no texto e nas bordas
        normal = TEMAS[base]
        assert contraste(t.texto, t.superficie) > contraste(normal.texto, normal.superficie)
        assert contraste(t.borda, t.superficie) > contraste(normal.borda, normal.superficie)


def test_sem_mudanca_e_o_proprio_tema():
    assert variante(TEMAS["escuro"]) is TEMAS["escuro"]
    with pytest.raises(ValueError):
        variante(TEMAS["claro"], "laranja")


def test_o_acento_e_o_contraste_na_aplicacao_e_gravados(qapp, config_limpa):
    criar_aplicacao([], tema="claro")
    ap = aparencia()
    try:
        preferencias.mudar_acento("esmeralda")
        assert ap.tema.acento == ACENTOS["esmeralda"][1][0]
        assert qapp.palette().color(QPalette.ColorRole.Highlight).name() == ap.tema.acento
        assert ap.tema.acento in qapp.styleSheet()
        preferencias.mudar_contraste("alto")
        assert ap.tema.texto == "#000000" and ap.tema.acento == ACENTOS["esmeralda"][1][0]
        ap.alternar()                                  # o escuro também fica com os dois
        assert ap.tema.fundo == "#000000" and ap.tema.acento == ACENTOS["esmeralda"][0][0]
        assert (preferencias.acento_salvo(), preferencias.contraste_salvo()) == ("esmeralda", "alto")
        with pytest.raises(ValueError):
            ap.definir_cores(contraste="altissimo")
    finally:
        ap.definir_cores("ceu", "sistema")
        ap.aplicar("escuro")
    assert ap.tema is TEMAS["escuro"]


def test_as_configuracoes_mudam_o_acento_e_o_contraste(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    janela = JanelaPrincipal()
    qtbot.addWidget(janela)
    dialogo = DialogoDeConfiguracoes(janela)
    qtbot.addWidget(dialogo)
    try:
        indice = list(ACENTOS).index("rosa")
        dialogo.acento.setCurrentIndex(indice)
        dialogo.acento.activated.emit(indice)
        assert aparencia().acento == "rosa" and not dialogo.acento.itemIcon(indice).isNull()
        dialogo.contraste.escolher(2)
        assert aparencia().contraste == "alto" and aparencia().tema.texto == "#ffffff"
    finally:
        aparencia().definir_cores("ceu", "sistema")
        aparencia().aplicar("escuro")


def test_a_partida_reabre_o_ultimo_projeto_so_com_a_opcao(qapp, config_limpa, qtbot, tmp_path):
    criar_aplicacao([], tema="escuro")
    primeira = JanelaPrincipal()
    qtbot.addWidget(primeira)
    montar_projeto(primeira, captura(tmp_path / "dados"))
    primeira.controle.dialogos = DialogosFalsos(tmp_path / "rede.shproj")
    assert primeira.controle.salvar()
    primeira.projeto.pilha.setClean()

    desligada = JanelaPrincipal()
    qtbot.addWidget(desligada)
    desligada.controle.dialogos = DialogosFalsos()
    assert not desligada.controle.na_partida() and desligada.projeto.caminho is None

    preferencias.mudar_reabrir_o_ultimo_projeto(True)
    ligada = JanelaPrincipal()
    qtbot.addWidget(ligada)
    ligada.controle.dialogos = DialogosFalsos()
    assert ligada.controle.na_partida() and ligada.projeto.caminho == (tmp_path / "rede.shproj").resolve()
    assert [v.nome for v in ligada.projeto.vistas] == ["Afundamento"]

    (tmp_path / "rede.shproj").unlink()                # o arquivo sumiu: a partida fica vazia, sem erro
    sumiu = JanelaPrincipal()
    qtbot.addWidget(sumiu)
    sumiu.controle.dialogos = DialogosFalsos()
    assert not sumiu.controle.na_partida() and sumiu.controle.dialogos.perguntas == []
