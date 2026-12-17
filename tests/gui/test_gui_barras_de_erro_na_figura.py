"""As barras de erro do Bode na figura (docs/gui-plano-v1.1.md, D.1; ES-07): o ``ErrorBarItem`` da vista dos perfis
de sonda entra no gráfico genérico e é desenhado como uma linha com NaN entre as barras (o pacote reproduzível já
descreve linhas). O que só existe na tela (os valores sob o mouse, a grade de leitura) não vai para a figura."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from sh_analyzer_gui.areas.figuras import extrair  # noqa: E402
from sh_analyzer_gui.dados.desenho_da_figura import desenhar_barras_de_erro  # noqa: E402
from sh_analyzer_gui.dados.grafico_generico import BarrasDeErro, Texto  # noqa: E402
from sh_analyzer_gui.utilidades_do_qt import so_na_tela  # noqa: E402


def test_o_errorbaritem_vira_barras_de_erro_e_linhas(qapp):
    grafico = pg.PlotWidget()
    plot = grafico.getPlotItem()
    assert plot is not None
    plot.setLogMode(x=True, y=False)
    f = np.array([100.0, 1_000.0, 10_000.0])
    plot.addItem(pg.PlotDataItem(f, [0.0, -1.0, -3.0]))
    plot.addItem(pg.ErrorBarItem(x=np.log10(f), y=np.array([0.0, -1.0, -3.0]), height=np.array([0.2, 0.4, 1.0])))
    marca = pg.TextItem("valor sob o mouse")
    so_na_tela(marca)
    plot.addItem(marca)
    eixo = extrair._eixo(plot, extrair._Cores())
    (barras,) = [a for a in eixo.artistas if isinstance(a, BarrasDeErro)]
    np.testing.assert_allclose(barras.x, f)
    np.testing.assert_allclose(barras.abaixo, [0.1, 0.2, 0.5])
    assert not [a for a in eixo.artistas if isinstance(a, Texto)]  # o que é só da tela fica de fora
    ax = Figure().add_subplot()
    linha = desenhar_barras_de_erro(ax, barras, 1.0, 1.0, 1.0)
    xs, ys = map(np.asarray, linha.get_data())
    assert len(xs) == 9 and np.isnan(xs[2::3]).all()
    np.testing.assert_allclose(ys[0:2], [-0.1, 0.1])
    grafico.deleteLater()
