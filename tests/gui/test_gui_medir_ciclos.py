"""Medir ciclos com os cursores (docs/plan-v1.5.md, CUR-01): o menu dos cursores põe os dois nos zeros da fundamental, e
as Medidas mostram a frequência, com a incerteza, e a fase."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
from sh_analyzer_gui.areas.analise.medidas import COLUNA_DA_FASE  # noqa: E402
from sh_analyzer_gui.componentes.toast import Toast  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from sh_analyzer_gui.utilidades_do_qt import texto_da_celula  # noqa: E402
from test_gui_vistas_de_analise import janela, tracos  # noqa: E402,F401

ESPERA_MS = 8000


@pytest.fixture
def no_tempo(janela, tracos, qtbot):  # noqa: F811
    w = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: len(w.itens) == 2, timeout=ESPERA_MS)
    ajustes().ligar(False)  # a medida não depende do ímã
    return janela, w, janela.area.tabela_de_medidas


def _medir(qtbot, w, n):
    assert w.medidor_de_ciclos.medir(n)
    qtbot.waitUntil(lambda: w.medidor_de_ciclos._tarefa is None, timeout=ESPERA_MS)


def test_dez_ciclos_dao_a_frequencia_com_a_incerteza_e_a_fase(no_tempo, qtbot):
    _j, w, tabela = no_tempo
    menu = w.medidor_de_ciclos.menu()
    acao = next(a for a in menu.actions() if a.text().startswith("C1 e C2 em 10 ciclos"))
    acao.trigger()
    qtbot.waitUntil(lambda: w.cursores is not None, timeout=ESPERA_MS)
    c1, c2 = w.cursores
    assert 10 / (c2 - c1) == pytest.approx(60.0, abs=1e-4)
    qtbot.waitUntil(lambda: "10 ciclos" in tabela.resumo.text(), timeout=ESPERA_MS)
    assert " · 10 ciclos · f = 60,0000 ± 0,0035 Hz" in tabela.resumo.text()  # o relógio manda: 50 ppm
    assert not tabela.tabela.isColumnHidden(COLUNA_DA_FASE)
    fases = [texto_da_celula(tabela.tabela.item(i, COLUNA_DA_FASE)) for i in range(2)]
    assert fases[0] == "referência"
    assert float(fases[1].removesuffix("°").replace(",", ".").replace("−", "-")) == pytest.approx(-30.0, abs=0.1)
    linhas = [linha.split("\t") for linha in tabela.texto_para_planilha().splitlines()]
    assert linhas[0][-4:] == ["Ciclos", "f dos ciclos (Hz)", "u(f dos ciclos) (Hz)", "Fase (graus)"]
    assert linhas[1][-4] == "10" and linhas[2][-4:-1] == ["", "", ""] and len(linhas[1]) == len(linhas[0])


def test_ligados_o_c1_fica_no_zero_mais_perto_dele(no_tempo, qtbot):
    _j, w, tabela = no_tempo
    w.ligar_cursores(True)
    w.cursores = [0.2010, 0.35]
    _medir(qtbot, w, 1)
    assert w.cursores[0] == pytest.approx(0.2, abs=1e-6) and w.cursores[1] == pytest.approx(0.2 + 1 / 60, abs=1e-6)
    qtbot.waitUntil(lambda: " · 1 ciclo · " in tabela.resumo.text(), timeout=ESPERA_MS)
    w.cursores = [0.2010, 0.35]  # fora dos zeros: volta ao 1/Δt, e a coluna da fase some
    w._cursores.mudou.emit()
    qtbot.waitUntil(lambda: "1/Δt" in tabela.resumo.text(), timeout=ESPERA_MS)
    assert tabela.tabela.isColumnHidden(COLUNA_DA_FASE)


def test_os_ciclos_fora_da_janela_aparecem_e_os_que_nao_ha_dizem(no_tempo, qtbot):
    j, w, _tabela = no_tempo
    w.mostrar_tempo(0.1, 0.13)
    qtbot.wait(30)
    _medir(qtbot, w, 5)
    qtbot.waitUntil(lambda: w.janela_de_tempo()[1] > w.cursores[1], timeout=ESPERA_MS)
    antes = list(w.cursores)
    _medir(qtbot, w, 100)  # a captura tem 30
    QApplication.processEvents()
    textos = [r.text() for toast in j.findChildren(Toast) for r in toast.findChildren(QLabel)]
    assert any("Não há 100 ciclos" in texto for texto in textos), textos
    assert w.cursores == antes
    w.medidor_de_ciclos.pedir_numero = lambda: 3
    w.medidor_de_ciclos._outro()
    qtbot.waitUntil(lambda: w.medidor_de_ciclos._tarefa is None, timeout=ESPERA_MS)
    assert (w.cursores[1] - w.cursores[0]) * 60 == pytest.approx(3, abs=1e-4)
