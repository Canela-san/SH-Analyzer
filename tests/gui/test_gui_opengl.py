"""O OpenGL opcional nos gráficos (docs/gui-melhorias.md, 7): a preferência, os gráficos abertos que trocam de
viewport na hora e os novos que nascem com ele, e a linha das Configurações. Sem tela: o viewport troca, mas nada é
pintado pelo OpenGL (o ``offscreen`` não cria o contexto)."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
pytest.importorskip("PySide6.QtOpenGLWidgets")

import pyqtgraph as pg  # noqa: E402
from pyqtgraph.widgets import GraphicsView as _gv  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.configuracao import ler_texto  # noqa: E402
from sh_analyzer_gui.graficos import opengl  # noqa: E402
from test_gui_configuracoes import app, janela  # noqa: E402,F401

GL = _gv.OpenGLHelpers.GraphicsViewGLWidget


@pytest.fixture
def desligar_no_fim():
    yield
    opengl.definir_opengl(False)


def test_ligar_troca_os_abertos_e_os_novos(qtbot, config_limpa, desligar_no_fim):
    aberto = pg.PlotWidget()
    qtbot.addWidget(aberto)
    assert not isinstance(aberto.viewport(), GL) and not preferencias.opengl_salvo()
    assert preferencias.mudar_opengl(True) >= 1
    assert ler_texto(preferencias.CHAVE_DO_OPENGL) == "sim" and preferencias.opengl_salvo() and opengl.opengl_ligado()
    assert isinstance(aberto.viewport(), GL)
    novo = pg.GraphicsLayoutWidget()
    qtbot.addWidget(novo)
    assert isinstance(novo.viewport(), GL)
    assert opengl.definir_opengl(True) == 0                    # já ligados: nada troca
    preferencias.mudar_opengl(False)
    assert not isinstance(aberto.viewport(), GL) and not isinstance(novo.viewport(), GL)
    assert not preferencias.opengl_salvo()


def test_a_linha_das_configuracoes_vale_na_hora(janela, qtbot, desligar_no_fim):  # noqa: F811
    dialogo = janela.abrir_configuracoes("numeros")
    assert dialogo.opengl.escolhida == 0
    assert dialogo.opengl.isEnabled() == opengl.opengl_disponivel()          # sem contexto: a linha explica e espera
    aberto = pg.PlotWidget()                     # um gráfico aberto (a janela vazia ainda não tem vistas)
    qtbot.addWidget(aberto)
    dialogo.opengl.escolher(1)
    assert isinstance(aberto.viewport(), GL) and preferencias.opengl_salvo()
    dialogo.opengl.escolher(0)
    assert not isinstance(aberto.viewport(), GL) and not preferencias.opengl_salvo()
