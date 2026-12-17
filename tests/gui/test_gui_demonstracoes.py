"""O modo didático na janela (CIE-08): cada demonstração abre arrumada para a lição, pela paleta ou pelo botão do guia.
Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtCore import QUrl  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.ajuda import abrir_ajuda  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados.demonstracoes import TITULOS, demonstracao, link  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

ESPERA_MS = 20_000


@pytest.fixture
def janela(qapp, config_limpa, qtbot, tmp_path, monkeypatch):
    criar_aplicacao([], tema="claro")
    monkeypatch.setattr(preferencias, "pasta", lambda _qual: tmp_path)
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _espectro(janela):
    return next((v for v in janela.projeto.vistas if v.tipo == "espectro"), None)


@pytest.mark.parametrize("demo_id", sorted(TITULOS))
def test_cada_demonstracao_abre_arrumada_para_a_licao(janela, qtbot, demo_id):
    demo = demonstracao(demo_id)
    janela.acoes[f"demonstracao_{demo_id}"].trigger()
    qtbot.waitUntil(lambda: _espectro(janela) is not None, timeout=ESPERA_MS)
    assert len(janela.projeto.fontes) == len(demo.capturas)
    tempo = next(v for v in janela.projeto.vistas if v.tipo == "tempo")
    assert len(tempo.tracos) == len(demo.capturas)
    espectro = _espectro(janela)
    for chave, valor in demo.espectro.items():
        assert getattr(espectro.opcoes, chave) == valor, chave
    assert janela.area.abas.disposicao == "empilhadas"
    assert janela.vista_ativa() is espectro
    if demo.trecho_s is not None:
        # O trecho fica pedido até os dados chegarem (a pirâmide): antes, a vista vazia diz um intervalo provisório.
        widget = janela.area.widget_da_vista(tempo)
        pedido = pytest.approx(demo.trecho_s, abs=1e-6)
        qtbot.waitUntil(lambda: widget.janela_de_tempo() == pedido, timeout=ESPERA_MS)


def test_abrir_de_novo_usa_os_arquivos_do_cache_e_as_capturas_abertas(janela, qtbot):
    janela.abrir_demonstracao("aliasing")
    qtbot.waitUntil(lambda: _espectro(janela) is not None, timeout=ESPERA_MS)
    caminhos = sorted(f.caminho for f in janela.projeto.fontes)
    datas = [c.stat().st_mtime_ns for c in caminhos]
    tarefa = janela.abrir_demonstracao("aliasing")
    qtbot.waitUntil(lambda: tarefa.estado == "concluida", timeout=ESPERA_MS)
    qtbot.waitUntil(lambda: sum(v.tipo == "espectro" for v in janela.projeto.vistas) == 2, timeout=ESPERA_MS)
    assert sorted(f.caminho for f in janela.projeto.fontes) == caminhos
    assert [c.stat().st_mtime_ns for c in caminhos] == datas


def test_o_botao_do_guia_abre_a_demonstracao(janela, qtbot, monkeypatch):
    abertas = []
    monkeypatch.setattr(janela, "abrir_demonstracao", abertas.append)
    leitor = abrir_ajuda(janela, "didatico")
    leitor.texto.anchorClicked.emit(QUrl(link("vazamento")))
    assert abertas == ["vazamento"]
    assert leitor.secao_atual == "didatico"


def test_os_links_de_fora_vao_para_o_navegador_e_os_de_dentro_trocam_a_secao(janela, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    fora = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: fora.append(url.toString()) or True)
    leitor = abrir_ajuda(janela, "didatico")
    leitor.texto.anchorClicked.emit(QUrl("https://example.com/x"))
    assert fora == ["https://example.com/x"]
    outra = next(s.id for s in leitor.secoes if s.id != "didatico")
    leitor.texto.anchorClicked.emit(QUrl(f"#{outra}"))
    assert leitor.secao_atual == outra


def test_as_demonstracoes_no_menu_do_projeto(janela):
    from PySide6.QtWidgets import QMenu

    menu = janela.findChild(QMenu, "menu_demonstracoes")
    assert menu is not None
    assert sorted(a.text() for a in menu.actions()) == sorted(janela.acoes[f"demonstracao_{i}"].text() for i in TITULOS)


def test_um_desfazer_tira_a_demonstracao_inteira(janela, qtbot):
    pilha = janela.projeto.pilha
    antes = pilha.index()
    tarefa = janela.abrir_demonstracao("aliasing")
    qtbot.waitUntil(lambda: _espectro(janela) is not None, timeout=ESPERA_MS)
    assert tarefa.estado == "concluida" and pilha.index() == antes + 1
    pilha.undo()
    assert not janela.projeto.fontes and not janela.projeto.vistas
