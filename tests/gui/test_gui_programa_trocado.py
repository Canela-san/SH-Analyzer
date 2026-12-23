"""O programa atualizado com ele aberto (CAC-02 do docs/plan-v1.5.md). O apt troca o executável na hora, e o pacote relê os
módulos do próprio arquivo: a primeira figura de uma janela aberta antes da troca falhava com ``Error -3 while
decompressing data`` (v1.4.7)."""

import os
import sys

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados import selo  # noqa: E402
from sh_analyzer_gui.janela import AREA_FIGURAS, JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.partes_da_janela import versao_nova as parte  # noqa: E402
from sh_analyzer_gui.servicos.erros import relatar  # noqa: E402


@pytest.fixture
def programa(tmp_path, monkeypatch):
    """O executável do pacote, aberto agora; ``programa()`` o troca pelo de outra versão, como o dpkg faz."""
    arquivo = tmp_path / "sh-analyzer-gui"
    arquivo.write_bytes(b"a versao de antes")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(arquivo))
    monkeypatch.setattr(parte, "ESPERA_DA_TROCA_MS", 50)
    for guardado in (selo.na_abertura, selo.selo):
        guardado.cache_clear()
    selo.selo()

    def trocar():
        nova = tmp_path / "novo"
        nova.write_bytes(b"a versao nova, de outro tamanho")
        os.replace(nova, arquivo)

    yield trocar
    monkeypatch.undo()
    for guardado in (selo.na_abertura, selo.selo):
        guardado.cache_clear()


@pytest.fixture
def janela(qapp, config_limpa, qtbot, programa):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1300, 800)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def test_a_troca_do_executavel_e_percebida(programa, tmp_path):
    assert not selo.trocado()
    programa()
    assert selo.trocado()
    (tmp_path / "sh-analyzer-gui").unlink()  # desinstalado, ou o meio da troca: não há o que reabrir
    assert not selo.trocado()


def test_ao_voltar_para_a_janela_ela_oferece_reabrir(janela, programa, qtbot, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication

    ativa = QGuiApplication.instance().applicationStateChanged
    ativa.emit(Qt.ApplicationState.ApplicationActive)
    qtbot.wait(120)
    assert not janela.barra.botao_atualizacao.isVisible()
    programa()
    ativa.emit(Qt.ApplicationState.ApplicationActive)
    qtbot.waitUntil(janela.barra.botao_atualizacao.isVisible, timeout=3000)
    assert janela.barra.botao_atualizacao.text() == "Reabrir"
    lancados = []
    monkeypatch.setattr(
        janela, "iniciar_processo", lambda programa, argumentos: lancados.append([programa, *argumentos])
    )
    janela.barra.botao_atualizacao.click()
    assert len(lancados) == 1 and not janela.isVisible()


def test_reabrir_volta_ao_projeto_salvo(janela, programa, qtbot, monkeypatch, tmp_path):
    projeto = tmp_path / "medida.shproj"
    assert janela.controle.salvar_como(projeto)
    lancados = []
    monkeypatch.setattr(
        janela, "iniciar_processo", lambda programa, argumentos: lancados.append([programa, *argumentos])
    )
    monkeypatch.setattr(sys, "orig_argv", ["sh-analyzer-gui", "outra.bin"])
    programa()
    janela.reabrir_na_versao_nova()
    assert lancados == [[sys.executable, str(projeto)]]


def test_entrar_numa_area_tambem_confere(janela, programa, qtbot):
    programa()
    janela.mostrar_area(AREA_FIGURAS)
    qtbot.waitUntil(janela.barra.botao_atualizacao.isVisible, timeout=3000)


def test_um_erro_depois_da_troca_vira_o_convite(janela, programa, qtbot):
    """Sem isto, a pessoa recebia o relatório de um defeito que não existe."""
    programa()
    relatar(ZeroDivisionError("Error -3 while decompressing data: incorrect header check"), "ao desenhar")
    qtbot.waitUntil(janela.barra.botao_atualizacao.isVisible, timeout=3000)
    assert janela.dialogo_de_erro is None
