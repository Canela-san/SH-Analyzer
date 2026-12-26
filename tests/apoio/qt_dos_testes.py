"""O que os testes com o Qt precisam em volta de cada um: apagar de verdade os widgets do teste, acusar a janela esquecida,
a pasta de configuração limpa e a coleta dos textos sem tradução. Um lugar só, importado pelo ``conftest.py`` de
``tests/gui/`` e pelo de ``tests/dados/`` (alguns testes dos dados abrem um widget)."""

import gc
import os
import sys

import pytest


@pytest.fixture(autouse=True)
def _coletar_os_textos_sem_traducao(request):
    """Com ``SH_ANALYZER_TEXTOS_FALTANDO`` (uma pasta), o tradutor da coleta entra antes do teste (idioma.py)."""
    if os.environ.get("SH_ANALYZER_TEXTOS_FALTANDO"):
        from sh_analyzer_gui import idioma

        idioma.instalar(request.getfixturevalue("qapp"))
    yield


def _apagar_o_que_o_qt_adiou() -> bool:
    """Apaga de verdade o que foi mandado apagar (o ``deleteLater`` das fixtures e do ``qtbot``): fora de um laço de
    eventos, o ``processEvents`` não apaga nada. Sem isso, cada janela de teste ficava viva (~1 200 widgets, as
    pirâmides abertas), o tema de cada teste novo passava por todas as anteriores, e a interface em série levava
    52 min. Sem o Qt carregado, não faz nada (os testes do motor nem o importam)."""
    qtcore = sys.modules.get("PySide6.QtCore")
    if qtcore is None or qtcore.QCoreApplication.instance() is None:
        return False
    qtcore.QCoreApplication.sendPostedEvents(None, qtcore.QEvent.Type.DeferredDelete)
    return True


def pytest_fixture_post_finalizer(fixturedef, request):
    """Logo depois de cada fixture terminar: a janela que ela fechou some antes da próxima limpeza (a fixture ``app``
    que volta o tema e as fontes repassava o QSS pela janela fechada, ~1 s por teste)."""
    _apagar_o_que_o_qt_adiou()


def _janelas_do_aplicativo() -> set[int]:
    """As janelas (widgets sem pai) do aplicativo vivas agora: as do ``sh_analyzer_gui``, não as do próprio Qt (a
    dica, os menus)."""
    qtw = sys.modules.get("PySide6.QtWidgets")
    if qtw is None or qtw.QApplication.instance() is None:
        return set()
    return {id(w) for w in qtw.QApplication.topLevelWidgets() if type(w).__module__.startswith("sh_analyzer_gui")}


@pytest.fixture(autouse=True)
def _apagar_os_widgets_do_teste():
    """No fim de cada teste, o que sobrou, e os ciclos entre o Python e os widgets (sem o ``gc``, sobram alguns). E
    acusa a janela que o teste abriu e não mandou apagar (``deleteLater`` ou ``qtbot.addWidget``): uma esquecida
    deixava a interface 20 vezes mais lenta para todos os testes seguintes do mesmo processo."""
    antes = _janelas_do_aplicativo()
    yield
    if not _apagar_o_que_o_qt_adiou():
        return
    # O gc só quando sobra uma janela (um ciclo entre o Python e ela a segura): no meio da suíte, com o heap cheio, o
    # gc.collect() de todo teste custava ~0,2 s, e os ciclos sem janela o gc automático junta sozinho.
    sobraram = _janelas_do_aplicativo() - antes
    if sobraram:
        gc.collect()
        _apagar_o_que_o_qt_adiou()
    qtw = sys.modules["PySide6.QtWidgets"]
    sobraram = (
        [
            w
            for w in qtw.QApplication.topLevelWidgets()
            if type(w).__module__.startswith("sh_analyzer_gui") and id(w) not in antes
        ]
        if sobraram
        else []
    )
    if sobraram:
        nomes = ", ".join(sorted({type(w).__name__ for w in sobraram}))
        for w in sobraram:  # o teste falha, mas os seguintes não pagam por ele
            w.close()
            w.deleteLater()
        _apagar_o_que_o_qt_adiou()
        pytest.fail(
            f"o teste deixou {len(sobraram)} janela(s) viva(s): {nomes}. Feche-a(s) com deleteLater() "
            "(ou registre com qtbot.addWidget)",
            pytrace=False,
        )


def _esquecer_o_ima() -> None:
    ajustes = sys.modules.get("sh_analyzer_gui.graficos.ajustes_do_ima")
    if ajustes is not None:
        ajustes.esquecer()


@pytest.fixture
def config_limpa(tmp_path, monkeypatch):
    """Uma pasta de configuração da interface só deste teste (``sh_analyzer_gui.configuracao``), com os primeiros
    passos já vistos (o cartão não aparece por cima das vistas; o teste dele apaga a marca). No fim, as fontes voltam
    às de fábrica: elas valem para o processo inteiro, e a de um teste passava ao seguinte."""
    pasta = tmp_path / "config"
    pasta.mkdir(exist_ok=True)
    (pasta / "SH-Analyzer.ini").write_text("[ajuda]\nprimeiros_passos=vistos\n", encoding="utf-8")
    monkeypatch.setenv("SH_ANALYZER_CONFIG", str(pasta))
    _esquecer_o_ima()  # os ajustes dele são um só no processo, e se leem da configuração no primeiro uso
    yield pasta
    _esquecer_o_ima()
    fontes = sys.modules.get("sh_analyzer_gui.tema.fontes")
    if fontes is not None:
        for papel, familia in (("interface", fontes.FONTE_INTERFACE), ("mono", fontes.FONTE_MONO)):
            if fontes.fonte_escolhida(papel) != familia:
                fontes.escolher_fonte(papel, familia)
