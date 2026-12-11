"""Os métodos avançados na interface (CIE-04): o multitaper e o zoom na barra do espectro, e o diálogo que mede os tons da
faixa à vista. Sem tela."""

from typing import Any

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados.espectros import OpcoesDoEspectro, OpcoesInvalidas  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

FS, N, ESPERA_MS = 200_000.0, 100_000, 10_000


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


@pytest.fixture
def espectro(janela, qtbot, tmp_path):
    t = np.arange(N) / FS
    v = 3.0 * np.sin(2 * np.pi * 50 * t) + 0.05 * np.sin(2 * np.pi * 9_000.7 * t) + 0.04 * np.sin(2 * np.pi * 9_040 * t)
    v += np.random.default_rng(8).normal(0, 1e-3, N)
    (fonte,) = janela.controle.abrir_capturas(
        [escrever_bin(tmp_path / "c.bin", [v, 0.5 * v], grandezas=(0, 1), versao=9)]
    )
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=ESPERA_MS)
    janela.area.plotar_canal(fonte, 0)
    janela.acoes["espectro"].trigger()
    vista = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: bool(vista.resultados), timeout=ESPERA_MS)
    return vista


def _esperar(qtbot, vista):
    qtbot.waitUntil(
        lambda: vista.opcoes_calculadas == vista.opcoes and vista.resultados[0].espectro is not None, timeout=ESPERA_MS
    )
    return vista.resultados[0]


def test_o_zoom_calcula_a_faixa_a_vista_e_o_botao_a_refaz(janela, espectro, qtbot):
    caixa = espectro.grafico.getViewBox()
    caixa.setXRange(8_900, 9_100, padding=0)
    espectro.metodo.escolher(3)
    r = _esperar(qtbot, espectro)
    assert espectro.opcoes.metodo == "zoom" and espectro.opcoes.zoom_hz == pytest.approx((8_900, 9_100), abs=1)
    assert r.espectro.freqs_hz[0] == pytest.approx(8_900, abs=1) and r.desenho.primeiro_bin == 0
    assert r.espectro.niveis("rms").max() == pytest.approx(0.05 / np.sqrt(2), rel=2e-3)
    assert espectro.faixa_do_zoom.isVisible() and "kHz" in espectro.faixa_do_zoom.text()
    assert "Zoom" in espectro.info.text() and not espectro.resolucao.isVisible()
    caixa.setXRange(8_990, 9_010, padding=0)
    espectro.faixa_do_zoom.click()
    assert _esperar(qtbot, espectro).espectro.freqs_hz[-1] == pytest.approx(9_010, abs=1)
    janela.projeto.pilha.undo()
    janela.projeto.pilha.undo()
    assert espectro.opcoes.metodo == "fft" and not espectro.faixa_do_zoom.isVisible()


def test_o_multitaper_na_barra_e_o_nw_no_inspetor(janela, espectro, qtbot):
    espectro.metodo.escolher(2)
    r = _esperar(qtbot, espectro)
    assert r.espectro.parametros.metodo == "multitaper" and espectro.resolucao.isVisible()
    assert "7 janelas" in espectro.info.text()
    niveis, motivo = r.incerteza
    assert not motivo and niveis.no_bin(9_000.0).expandida > 0
    secao = janela.area.inspetor.da_vista.espectro
    assert secao.nw.isEnabled() and not secao.janela.isEnabled() and not secao.ciclos.isEnabled()
    secao.nw.setValue(2.5)
    assert _esperar(qtbot, espectro).espectro.janela == "dpss:2.5" and "4 janelas" in espectro.info.text()


def test_as_opcoes_novas_vao_para_o_projeto_so_quando_usadas():
    padrao = OpcoesDoEspectro().para_dict()
    assert "nw" not in padrao and "zoom_hz" not in padrao  # abre na versão anterior
    o = OpcoesDoEspectro(metodo="zoom", zoom_hz=(1e3, 2e3), nw=3.0)
    assert OpcoesDoEspectro.de_dict(o.para_dict() | {"zoom_hz": [1e3, 2e3]}) == o
    recusadas: tuple[dict[str, Any], ...] = (
        dict(metodo="zoom"),
        dict(zoom_hz=(2e3, 1e3)),
        dict(zoom_hz=(1.0,)),
        dict(nw=0.5),
        dict(nw=True),
    )
    for errado in recusadas:
        with pytest.raises(OpcoesInvalidas):
            OpcoesDoEspectro(**errado)


def test_o_dialogo_mede_os_tons_da_faixa_a_vista(janela, espectro, qtbot):
    espectro.grafico.getViewBox().setXRange(8_800, 9_200, padding=0)
    dialogo = janela.area.medir_tons()
    qtbot.waitUntil(lambda: dialogo.resultado is not None, timeout=ESPERA_MS)
    assert dialogo.de.valor == pytest.approx(8_800, abs=1)
    tons = dialogo.resultado.medidos.tons
    assert [t.frequencia_hz for t in tons] == pytest.approx([9_000.7, 9_040.0], abs=0.01)
    assert tons[0].rms == pytest.approx(0.05 / np.sqrt(2), rel=2e-3)
    assert (
        dialogo.tabela.rowCount() == 2
        and "±" in dialogo.tabela.item(0, 0).text()
        and "±" in dialogo.tabela.item(0, 1).text()
    )
    dialogo.copiar()
    linhas = QGuiApplication.clipboard().text().splitlines()
    assert len(linhas) == 3 and linhas[1].startswith("9000,7")


def test_o_goertzel_e_o_que_nao_da(janela, espectro, qtbot):
    dialogo = janela.area.medir_tons()
    qtbot.waitUntil(lambda: dialogo.resultado is not None, timeout=ESPERA_MS)
    dialogo.metodo.setCurrentIndex(dialogo.metodo.findData("goertzel"))
    assert dialogo.frequencias.isVisible() and not dialogo.faixa.isVisible()
    qtbot.waitUntil(lambda: "ao menos uma" in dialogo.estado.text(), timeout=ESPERA_MS)
    assert dialogo.tabela.rowCount() == 0 and not dialogo.copiar_botao.isEnabled()
    dialogo.frequencias.setText("50; 9,0007k")
    dialogo.medir()
    qtbot.waitUntil(lambda: dialogo.tabela.rowCount() == 2, timeout=ESPERA_MS)
    assert dialogo.resultado.medidos.tons[0].rms == pytest.approx(3 / np.sqrt(2), rel=2e-3)
    dialogo.frequencias.setText("nove mil")
    assert dialogo.medir() is None and dialogo.tabela.rowCount() == 0


def test_os_tons_proximos_pelo_esprit(janela, espectro, qtbot):
    espectro.grafico.getViewBox().setXRange(8_900, 9_200, padding=0)
    dialogo = janela.area.medir_tons()
    dialogo.metodo.setCurrentIndex(dialogo.metodo.findData("esprit"))
    dialogo.quantos.setValue(2)
    qtbot.waitUntil(
        lambda: dialogo.resultado is not None and dialogo.resultado.medidos.parametros.quantos == 2, timeout=ESPERA_MS
    )
    assert [t.frequencia_hz for t in dialogo.resultado.medidos.tons] == pytest.approx([9_000.7, 9_040.0], abs=0.02)
    assert "±" not in dialogo.tabela.item(0, 0).text()  # a incerteza da frequência não vale para tons próximos


def test_sem_um_espectro_um_aviso_diz_o_que_fazer(janela):
    assert janela.area.medir_tons() is None and janela.area.dialogo_dos_tons is None
