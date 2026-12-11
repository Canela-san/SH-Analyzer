"""A jornada curta (QLD-07 do docs/master-plan.md): o que todo usuário faz, rodado no Linux, no Windows e no macOS a
cada push (scripts/ci.sh jornada). Abrir o exemplo, ver o espectro, exportar a figura, salvar e reabrir o projeto, numa
pasta com espaço e acento no nome. Sem tela."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from espera_da_figura import figura_redesenhada  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

ESPERA_MS = 60_000  # o runner do macOS chega a ser 5 vezes mais lento que o do Linux
TONS_DO_EXEMPLO_HZ = (16_000.0, 40_000.0, 72_000.0)


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    qtbot.waitExposed(j)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _espectro_calculado(qtbot, janela):
    widget = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(
        lambda: (
            bool(widget.resultados)
            and widget.opcoes_calculadas == widget.opcoes
            and widget.resultados[0].desenho is not None
        ),
        timeout=ESPERA_MS,
    )
    return widget.resultados[0].espectro


def test_do_exemplo_a_figura_e_ao_projeto_reaberto(janela, qtbot, tmp_path):
    pasta = tmp_path / "Medições de bancada"
    pasta.mkdir()

    # 1. O exemplo, pela janela vazia.
    janela.abrir_o_exemplo()
    qtbot.waitUntil(lambda: bool(janela.projeto.fontes), timeout=ESPERA_MS)
    (fonte,) = janela.projeto.fontes
    qtbot.waitUntil(lambda: fonte.piramides is not None and fonte.integridade == "confere", timeout=ESPERA_MS)

    # 2. A tensão e o espectro dela (Ctrl+E): os supraharmônicos do exemplo estão lá.
    janela.area.plotar_canal(fonte, 1)
    janela.acoes["espectro"].trigger()
    espectro = _espectro_calculado(qtbot, janela)
    piso = float(np.median(espectro.db))
    fundo_hz = float(espectro.freqs_hz[-1])
    for f in (f for f in TONS_DO_EXEMPLO_HZ if f < fundo_hz):
        perto = np.abs(espectro.freqs_hz - f) < 500
        assert espectro.db[perto].max() > piso + 20, f

    # 3. A figura do espectro, em PDF.
    area = janela.figuras
    with figura_redesenhada(qtbot, area, ESPERA_MS):
        qtbot.mouseClick(janela.botao_figura_da_vista, Qt.MouseButton.LeftButton)
    janela.controle.dialogos = DialogosFalsos(pasta / "espectro da tensão.pdf")
    with qtbot.waitSignal(area.exportada, timeout=ESPERA_MS):
        qtbot.mouseClick(area.exportacao.exportar, Qt.MouseButton.LeftButton)
    pdf = (pasta / "espectro da tensão.pdf").read_bytes()
    assert pdf.startswith(b"%PDF") and len(pdf) > 5_000

    # 4. Salvo e reaberto: as vistas, a figura e os mesmos números.
    projeto = pasta / "jornada.shproj"
    assert janela.controle.salvar_como(projeto)
    janela.controle.novo()
    assert not janela.projeto.fontes
    assert janela.controle.abrir(projeto)
    assert [v.tipo for v in janela.projeto.vistas] == ["tempo", "espectro"] and len(janela.projeto.figuras) == 1
    janela.area.ativar_vista(janela.projeto.vistas[1])
    np.testing.assert_array_equal(_espectro_calculado(qtbot, janela).db, espectro.db)
