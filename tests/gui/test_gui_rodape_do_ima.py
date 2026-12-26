"""As chaves do ímã e do ângulo no rodapé da Análise (docs/plan-v1.5.md, IMA-04)."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from sh_analyzer_gui.graficos.ajustes_do_ima import ajustes  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE, AREA_FIGURAS  # noqa: E402
from test_gui_anotacoes_na_tela import vista_aberta  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401
from test_gui_vistas_de_analise import abrir, rede_com_afundamento  # noqa: E402,F401


@pytest.fixture
def rodape(vista_aberta):  # noqa: F811
    j, _vista, w, _caixa, _faixa = vista_aberta
    ajustes().ligar(True)
    return j, w, j.chaves_do_rodape


def test_a_f3_e_a_f10_ligam_e_desligam_as_chaves(rodape, qtbot):
    j, _w, chaves = rodape
    assert chaves.ima.isVisible() and chaves.ima.isChecked() and chaves.angulo.isChecked()
    qtbot.keyClick(j, Qt.Key.Key_F3)
    assert not ajustes().ligado and not chaves.ima.isChecked()
    qtbot.keyClick(j, Qt.Key.Key_F10)
    assert not ajustes().angulo_ligado and not chaves.angulo.isChecked()
    ajustes().ligar(True)  # por outro caminho (a barra de anotação): a chave acompanha
    assert chaves.ima.isChecked()
    qtbot.mouseClick(chaves.ima, Qt.MouseButton.LeftButton, pos=QPoint(10, chaves.ima.height() // 2))
    assert not ajustes().ligado


def test_as_chaves_so_aparecem_na_analise(rodape, qtbot):
    j, _w, chaves = rodape
    j.mostrar_area(AREA_FIGURAS)
    qtbot.waitUntil(lambda: not chaves.isVisible())
    j.mostrar_area(AREA_ANALISE)
    qtbot.waitUntil(chaves.isVisible)


def test_a_folha_do_ima_escolhe_os_pontos_e_o_raio(rodape, qtbot):
    _j, w, chaves = rodape
    qtbot.mouseClick(chaves.ima, Qt.MouseButton.LeftButton, pos=QPoint(chaves.ima.width() - 5, 8))
    folha = chaves.folha
    assert folha.isVisible() and ajustes().ligado  # a seta abre, e não desliga
    assert folha.caixas["zeros"].isChecked() and not folha.caixas["amostras"].isChecked()
    folha.caixas["amostras"].click()
    assert "amostras" in ajustes().da_vista("tempo").pontos
    folha.raio.setValue(20)
    assert ajustes().raio == 20
    assert not folha.passo_da_onda.isVisible()
    folha.caixas["angulos"].click()
    assert folha.passo_da_onda.isVisible()
    folha.referencia.setCurrentIndex(folha.referencia.findData("harmonico"))
    folha.referencia.activated.emit(folha.referencia.currentIndex())
    assert folha.ordem.isVisible() and not folha.corte.isVisible()
    assert ajustes().da_vista("tempo").referencia.tipo == "harmonico"
    qtbot.keyClick(folha, Qt.Key.Key_Escape)
    assert not folha.isVisible()


def test_a_folha_e_a_roda_do_angulo(rodape, qtbot):
    _j, _w, chaves = rodape
    assert "15°" in chaves.angulo.text()
    meio = QPointF(chaves.angulo.rect().center())
    sem = Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False
    na_tela = QPointF(chaves.angulo.mapToGlobal(meio.toPoint()))
    QApplication.sendEvent(chaves.angulo, QWheelEvent(meio, na_tela, QPoint(), QPoint(0, 120), *sem))
    assert ajustes().passo > 15
    chaves.abrir_o_angulo()
    folha = chaves.folha
    folha.opcoes[45.0].click()
    assert ajustes().passo == 45 and "45°" in chaves.angulo.text()
    folha.outro.definir_valor(12.5)
    folha.outro.valorMudou.emit(12.5)
    assert ajustes().passo == 12.5 and not any(o.isChecked() for o in folha.opcoes.values())
    assert "12,5°" in chaves.angulo.text()
    folha.do_anterior.click()
    assert ajustes().do_anterior


def test_numa_vista_sem_pontos_a_folha_explica(rodape):
    from sh_analyzer_gui.areas.analise.chaves_do_rodape import FolhaDoIma

    folha = FolhaDoIma(None)
    assert not folha.caixas and folha.tipo == ""


def test_os_eventos_achados_vao_ao_ima(janela, rede_com_afundamento, qtbot):  # noqa: F811
    from sh_analyzer_gui.areas.analise.vista_tempo import VistaDeTempo

    eventos = abrir(janela, qtbot, "eventos")
    achados = janela.area._eventos_do_traco(eventos.traco)
    assert len(achados) == len(eventos.resultado.eventos) > 0
    tempo = next(
        w for w in map(janela.area.abas.widget, range(janela.area.abas.count())) if isinstance(w, VistaDeTempo)
    )
    assert tempo.pontos_do_ima.eventos(eventos.traco) == achados
