"""Todos os tipos de vista nas figuras (docs/gui-melhorias.md, 5.5): as vistas de análise entram pelo gráfico que
mostram (``areas/figuras/extrair.py`` -> ``dados/grafico_generico.py``), refeito no estilo da figura: o espectrograma
com a barra de cores, as bandas e os harmônicos em barras, o histograma, a qualidade. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from matplotlib.collections import QuadMesh  # noqa: E402
from matplotlib.image import AxesImage  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from sh_analyzer_gui.areas.figuras.extrair import grafico_da_vista  # noqa: E402
from sh_analyzer_gui.dados.desenho_da_figura import desenhar  # noqa: E402
from sh_analyzer_gui.dados.grafico_generico import Barras, Imagem, Linha  # noqa: E402
from sh_analyzer_gui.janela import AREA_FIGURAS  # noqa: E402
from test_gui_vistas_de_mapa import abrir, janela, plotado  # noqa: E402,F401


def _pagina(janela, vista):  # noqa: F811
    area = janela.figuras
    figura = area.figura_da_vista(vista)
    vistas, colhidos = area._colher(figura)
    return desenhar(figura, vistas, colhidos, dpi=60)


@pytest.mark.parametrize("acao, artista", [("espectrograma", Imagem), ("bandas", Imagem), ("harmonicos", Barras),
                                           ("histograma", Barras)])
def test_a_vista_de_analise_vira_figura(janela, qtbot, plotado, acao, artista):  # noqa: F811
    w = abrir(janela, qtbot, acao)
    vista = janela.vista_ativa()
    assert janela.acoes["figura_da_vista"].isEnabled()
    janela.mostrar_area(AREA_FIGURAS)                      # a Análise escondida: a vista ainda diz o que mostra
    grafico = grafico_da_vista(w)
    assert grafico is not None and any(isinstance(a, artista) for e in grafico.eixos for a in e.artistas)
    pagina = _pagina(janela, vista)
    eixo = pagina.mpl.axes[0]
    assert not [t for t in eixo.texts if t.get_text() in ("Sem dados", "Painel vazio")]
    if artista is Imagem:
        assert any(isinstance(a, AxesImage | QuadMesh) for a in eixo.get_children())
        assert len(pagina.mpl.axes) == 2                   # a barra de cores
    elif artista is Barras:
        assert sum(isinstance(p, Rectangle) for p in eixo.patches) >= 3
    assert eixo.get_xlabel() and eixo.get_ylabel()


def test_as_cores_do_tema_escuro_viram_as_do_claro(janela, qtbot, plotado):  # noqa: F811
    from sh_analyzer_gui.tema.aplicar import aparencia
    from sh_analyzer_gui.tema.tokens import CLARO

    aparencia().aplicar("escuro")
    w = abrir(janela, qtbot, "histograma")
    escuro = aparencia().tema
    cores = {a.cores[0] if isinstance(a, Barras) else a.cor for e in grafico_da_vista(w).eixos for a in e.artistas
             if isinstance(a, Barras | Linha)}
    assert cores and not cores & {c.lower() for c in escuro.tracos if c.lower() not in
                                  {x.lower() for x in CLARO.tracos}}


def test_os_outros_tipos_desenham_sem_erro(janela, qtbot, plotado):  # noqa: F811
    """O XY, os eventos, a qualidade, a transferência, as métricas e o instrumento (com os dois canais na vista de
    tempo): cada um vira figura, e o que a vista mostra aparece nela."""
    fonte, _traco, _w = plotado
    janela.area.plotar_canal(fonte, 1)
    tempo = janela.vista_ativa()
    desenhados = {}
    for acao in ("xy", "eventos", "qualidade", "transferencia", "metricas", "instrumento"):
        janela.area.ativar_vista(tempo)
        janela.acoes[acao].trigger()
        vista = janela.vista_ativa()
        if vista is tempo:
            continue                                       # a análise pede outra coisa (um diálogo): fica de fora
        w = janela.area.widget_da_vista(vista)
        qtbot.waitUntil(lambda w=w: getattr(w, "resultado", True) is not None, timeout=10_000)
        qtbot.wait(20)
        grafico = grafico_da_vista(w)
        eixo = _pagina(janela, vista).mpl.axes[0]
        avisos = [t.get_text() for t in eixo.texts]
        desenhados[acao] = grafico is not None and "Sem dados" not in avisos
    assert sum(desenhados.values()) >= 4, desenhados


def test_o_pacote_refaz_a_figura_das_barras(janela, qtbot, plotado, tmp_path):  # noqa: F811
    """As barras (os harmônicos) vão para o pacote reproduzível, e o script o refaz com os mesmos pixels; o
    espectrograma (uma imagem) o pacote ainda recusa, com a razão."""
    import zipfile

    import numpy as np
    from sh_analyzer_gui.dados import pacote
    from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao
    from test_gui_pacote import PROVENIENCIA, _refazer, _rgb

    abrir(janela, qtbot, "harmonicos")
    area = janela.figuras
    figura = area.figura_da_vista(janela.vista_ativa())
    vistas, colhidos = area._colher(figura)
    destino = tmp_path / "harmonicos.zip"
    pacote.empacotar(figura, vistas, colhidos, destino, OpcoesDeExportacao("pdf"), proveniencia=PROVENIENCIA,
                     aplicativo="0.9.1")
    with zipfile.ZipFile(destino) as z:
        z.extractall(tmp_path / "aberto")
    (pasta,) = (tmp_path / "aberto").iterdir()
    resultado = _refazer(pasta)
    assert resultado.returncode == 0, resultado.stderr
    assert np.array_equal(_rgb(pasta / "figura.png"), _rgb(pasta / "figura_refeita.png"))
    janela.mostrar_area(0)
    janela.area.ativar_vista(next(v for v in janela.projeto.vistas if v.tipo == "tempo"))
    abrir(janela, qtbot, "espectrograma")
    figura = area.figura_da_vista(janela.vista_ativa())
    vistas, colhidos = area._colher(figura)
    with pytest.raises(pacote.PacoteInvalido, match="ainda não descreve"):
        pacote.empacotar(figura, vistas, colhidos, tmp_path / "mapa.zip", OpcoesDeExportacao("pdf"),
                         proveniencia=PROVENIENCIA, aplicativo="0.9.1")
