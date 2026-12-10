"""O mesmo tamanho da interface no Windows e no Linux, na mesma tela (``sh_analyzer_gui.escala_da_tela``)."""

import os

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from sh_analyzer_gui import escala_da_tela as ed  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui import tela_de_carregamento as tc  # noqa: E402
from sh_analyzer_gui.configuracao import gravar  # noqa: E402

NOTEBOOK = (1.25, 1920 / (340 / 25.4))
"""O notebook do laboratório no Windows: 1920×1080 em 340×190 mm (143 dpi), que o Windows amplia a 125 % e o COSMIC
deixa em 100 %."""


@pytest.mark.parametrize(("dpi", "escala"), [
    (92, 1.0),          # monitor de mesa de 24" com 1920×1080
    (143.4, 1.0),       # o notebook de 15" com 1920×1080
    (157, 1.0),         # 14" com 1920×1080
    (166, 1.25),        # 13,3" com 1920×1080
    (216, 1.5),         # 14" com 2560×1600
    (282, 2.0),         # 15,6" com 4K
    (0, None), (30, None), (1000, None),        # o monitor que não diz o tamanho, o projetor
])
def test_a_escala_pela_densidade_da_tela(dpi, escala):
    assert ed.escala_pela_densidade(dpi) == escala


def test_a_correcao_desfaz_a_ampliacao_do_windows():
    assert ed.fator_de_compensacao(NOTEBOOK) == pytest.approx(0.8)              # 125 % -> 100 %, o do Linux
    assert ed.fator_de_compensacao((1.0, 92)) == 1.0                             # o monitor de mesa fica
    assert ed.fator_de_compensacao((2.5, 282)) == pytest.approx(0.8)             # 4K a 250 % -> 200 %
    assert ed.fator_de_compensacao(None) == 1.0                                  # sem a leitura, a do sistema
    assert ed.fator_de_compensacao((1.25, 0)) == 1.0                             # o tamanho não informado
    assert ed.fator_de_compensacao((0.0, 143)) == 1.0
    # A escala das Configurações vai por cima; "Seguir a escala do Windows" nem lê a tela.
    assert ed.fator_do_qt(100, False, lambda: NOTEBOOK) == pytest.approx(0.8)
    assert ed.fator_do_qt(125, False, lambda: NOTEBOOK) == pytest.approx(1.0)
    assert ed.fator_do_qt(110, True, lambda: pytest.fail("leu a tela")) == pytest.approx(1.1)


def test_fora_do_windows_a_escala_e_a_do_sistema(monkeypatch):
    monkeypatch.setattr(ed.sys, "platform", "linux")
    assert ed.ler_a_tela_do_windows() is None
    assert ed.fator_do_qt(100, False) == 1.0


def test_a_correcao_vai_para_o_qt_e_para_a_tela_de_carregamento(config_limpa, monkeypatch):
    monkeypatch.setattr(ed, "ler_a_tela_do_windows", lambda: NOTEBOOK)
    monkeypatch.delenv("QT_SCALE_FACTOR", raising=False)
    monkeypatch.delenv(ed.VARIAVEL_DA_MARCA, raising=False)
    monkeypatch.setattr(preferencias, "_escala_em_uso", 100)
    monkeypatch.setattr(preferencias, "_segue_o_sistema_em_uso", False)
    preferencias.aplicar_escala_salva()
    assert os.environ["QT_SCALE_FACTOR"] == "0.8" and not preferencias.escala_muda_ao_reabrir()
    monkeypatch.delenv("QT_SCALE_FACTOR")
    tc._escala_salva()                                  # o processo da tela de carregamento faz a mesma conta
    assert os.environ["QT_SCALE_FACTOR"] == "0.8"
    # Seguindo o Windows: a escala dele fica, e a troca só vale ao reabrir. O processo reaberto herda o ambiente deste:
    # a variável que o aplicativo pôs (a da marca) sai, e não passa por uma de quem abriu.
    preferencias.mudar_seguir_a_escala_do_sistema(True)
    assert preferencias.escala_muda_ao_reabrir()
    preferencias.aplicar_escala_salva()
    assert "QT_SCALE_FACTOR" not in os.environ and not preferencias.escala_muda_ao_reabrir()
    ed.por_no_ambiente(0.8)
    tc._escala_salva()
    assert "QT_SCALE_FACTOR" not in os.environ
    # A escala nova também vale com a variável herdada.
    preferencias.mudar_seguir_a_escala_do_sistema(False)
    gravar("aparencia/escala", "125")
    ed.por_no_ambiente(0.8)
    preferencias.aplicar_escala_salva()
    assert "QT_SCALE_FACTOR" not in os.environ          # 125 % sobre os 0,8 do Windows: 1
    gravar("aparencia/escala", "100")
    # Quem abriu o aplicativo com a variável posta ganha.
    monkeypatch.setenv("QT_SCALE_FACTOR", "2")
    preferencias.mudar_seguir_a_escala_do_sistema(False)
    gravar("aparencia/escala", "150")
    preferencias.aplicar_escala_salva()
    tc._escala_salva()
    assert os.environ["QT_SCALE_FACTOR"] == "2"


def test_a_opcao_so_aparece_no_windows(qapp, config_limpa, qtbot, monkeypatch):
    from sh_analyzer_gui.app import criar_aplicacao
    from sh_analyzer_gui.areas import configuracoes
    from sh_analyzer_gui.janela import JanelaPrincipal

    criar_aplicacao([], tema="escuro")
    janela = JanelaPrincipal()
    qtbot.addWidget(janela)
    monkeypatch.setattr(preferencias, "_segue_o_sistema_em_uso", False)
    monkeypatch.setattr(preferencias, "_escala_em_uso", preferencias.escala_salva())
    for windows in (False, True):
        monkeypatch.setattr(configuracoes, "no_windows", lambda w=windows: w)
        dialogo = configuracoes.DialogoDeConfiguracoes(janela)
        qtbot.addWidget(dialogo)
        assert (dialogo.escala_do_sistema is not None) == windows
    assert not dialogo.escala_do_sistema.isChecked() and dialogo.aviso_de_reabrir.isHidden()
    dialogo.escala_do_sistema.setChecked(True)
    assert preferencias.segue_a_escala_do_sistema() and not dialogo.aviso_de_reabrir.isHidden()
    dialogo.escala_do_sistema.setChecked(False)
    assert not preferencias.segue_a_escala_do_sistema() and dialogo.aviso_de_reabrir.isHidden()
