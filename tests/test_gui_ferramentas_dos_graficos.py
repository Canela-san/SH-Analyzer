"""As ferramentas de todos os gráficos (docs/gui-plano-v1.1.md, B.2, B.4, B.6 e B.7): a barra única, a grade de
leitura (G), o Valores (V), o Ajustar, o Voltar e o Zoom em caixa, e as setas, em cada tipo de vista. Sem tela."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtWidgets import QToolButton  # noqa: E402
from sh_analyzer_gui.componentes.barra_da_vista import MenuQueFica  # noqa: E402
from sh_analyzer_gui.graficos.faixa import EixoDoTema  # noqa: E402
from sh_analyzer_gui.graficos.grade_de_leitura import (  # noqa: E402
    COMPLETA,
    DESLIGADA,
    HORIZONTAIS,
    GradeDeLeitura,
    niveis_do_eixo,
)
from test_gui_vistas_de_mapa import janela, plotado  # noqa: E402,F401,F811

TIPOS = ("espectro", "bandas", "espectrograma", "harmonicos", "histograma", "xy", "eventos", "qualidade",
         "transferencia", "instrumento")


def _pronta(w) -> bool:
    """Com as contas de todos os traços, e nenhuma esperando a captura carregar: a que espera volta a desenhar quando
    ela chega, e o Y andava no meio dos gestos de um teste (na CI, com a máquina ocupada)."""
    if getattr(w, "aguardando", False):
        return False
    if hasattr(w, "resultados"):
        return bool(w.resultados) and not any(r.aguardando for r in w.resultados)
    return getattr(w, "resultado", True) is not None


@pytest.fixture
def todas(janela, qtbot, plotado):  # noqa: F811
    """A vista de tempo com os dois canais e uma vista de cada tipo ligada a ela."""
    fonte, _traco, _w = plotado
    janela.area.plotar_canal(fonte, 1)
    tempo = janela.vista_ativa()
    widgets = {"tempo": janela.area.widget_da_vista(tempo)}
    for acao in TIPOS:
        janela.area.ativar_vista(tempo)
        janela.acoes[acao].trigger()
        vista = janela.vista_ativa()
        if vista is tempo:
            continue
        w = janela.area.widget_da_vista(vista)
        qtbot.waitUntil(lambda w=w: _pronta(w), timeout=10_000)
        widgets[acao] = w
    qtbot.wait(20)
    assert len(widgets) >= 9, sorted(widgets)
    return widgets


def test_os_niveis_da_grade_no_eixo_linear_e_no_log(qapp):
    eixo = EixoDoTema("bottom")
    principal, secundarias = niveis_do_eixo(eixo, 0.0, 10.0, 600)
    assert 0.0 in principal and 10.0 in principal and len(principal) >= 3
    np.testing.assert_allclose(secundarias, [1.0, 3.0, 5.0, 7.0, 9.0])               # as do meio, sem repetir
    eixo.setLogMode(True)
    principal, secundarias = niveis_do_eixo(eixo, 1.0, 3.0, 600)                     # de 10 Hz a 1 kHz
    np.testing.assert_allclose(principal, [1.0, 2.0, 3.0])
    np.testing.assert_allclose(secundarias[:8], 1.0 + np.log10(np.arange(2, 10)))     # de 20 a 90 Hz
    assert len(secundarias) == 16


def test_a_grade_liga_com_o_g_em_todos_os_graficos(todas, qtbot):
    for nome, w in todas.items():
        f = w.ferramentas
        f.atualizar()
        assert f.modo_da_grade == DESLIGADA and f.grades, nome                       # desligada ao abrir
        assert not any(g.isVisible() for g in f.grades.values()), nome
        f.acao_grade.trigger()                                                        # o G
        assert f.modo_da_grade == HORIZONTAIS and f.acao_grade.isChecked(), nome
        com_linhas = [g for g in f.grades.values() if g.isVisible() and g.linhas[0]]
        assert com_linhas and all(isinstance(g, GradeDeLeitura) for g in com_linhas), nome
        # O primeiro estado: só as horizontais (o Y constante), principais e secundárias.
        assert all(linha.dy() == 0 for g in com_linhas for linha in g.linhas[0] + g.linhas[1]), nome
        f.acao_grade.trigger()                                        # o segundo: as verticais também
        assert f.modo_da_grade == COMPLETA, nome
        assert any(linha.dx() == 0 for g in com_linhas for linha in g.linhas[0]), nome
        f.acao_grade.trigger()
        assert f.modo_da_grade == DESLIGADA and not any(g.isVisible() for g in f.grades.values()), nome
    espectrograma = todas.get("espectrograma")
    if espectrograma is not None:                                   # na imagem, a grade fica por cima
        assert all(g.zValue() > 0 for g in espectrograma.ferramentas.grades.values()
                   if any(isinstance(i, pg.ImageItem) for i in g.getViewBox().addedItems))


def test_o_menu_da_grade_escolhe_o_estado(todas):
    f = todas["espectro"].ferramentas
    f.acoes_da_grade[COMPLETA].trigger()
    assert f.modo_da_grade == COMPLETA and f.acao_grade.isChecked()
    f.acoes_da_grade[DESLIGADA].trigger()
    assert f.modo_da_grade == DESLIGADA and not f.acao_grade.isChecked()


def _centro(plot: pg.PlotItem) -> QPointF:
    return plot.getViewBox().sceneBoundingRect().center()


def test_os_valores_em_todos_os_graficos(todas):
    lidos = {}
    for nome, w in todas.items():
        f = w.ferramentas
        if f.acao_valores is None:                     # o espectro tem o dele (a frequência e o nível do bin)
            assert w.acao_valores.shortcut().toString() == "V"
            continue
        assert f.acao_valores.shortcut().toString() == "V"
        f.acao_valores.setChecked(True)
        leituras = []
        for plot in f.graficos():
            if plot.getViewBox().width() > 10:
                leituras += f.mostrar_valores(plot, _centro(plot))
        lidos[nome] = leituras
        f.acao_valores.setChecked(False)
        assert not any(m.texto.isVisible() for m in f._marcas.values()), nome
    com_valor = [n for n, ls in lidos.items() if ls]
    assert "tempo" in com_valor and len(com_valor) >= 6, lidos
    (primeira, *_), = [lidos["tempo"]]
    assert "V" in primeira.texto and "s)" in primeira.texto              # o valor com a unidade e o instante


def test_as_setas_andam_o_grafico_e_o_backspace_volta(todas, qtbot):
    qtbot.wait(300)                                     # as contas de cada vista chegaram (um resultado ajusta o zoom)
    for nome in ("tempo", "espectro", "histograma", "espectrograma", "harmonicos"):
        w = todas.get(nome)
        if w is None:
            continue
        f = w.ferramentas
        vb = f.caixa_alvo()
        (x0, x1), (y0, y1) = vb.viewRange()
        f.seta(1, 0)                                                     # → : 5 % da largura para a direita
        f.seta(1, 0, ctrl=True)                                          # Ctrl + → : 10 %
        (a0, a1), _ = vb.viewRange()
        assert a0 == pytest.approx(x0 + 0.15 * (x1 - x0), rel=1e-6, abs=1e-9 * abs(x1 - x0)), nome
        f.seta(0, 1, grande=True)                                        # Shift + ↑ : 50 % da altura para cima
        _, (b0, b1) = vb.viewRange()
        assert b0 == pytest.approx(y0 + 0.5 * (y1 - y0), rel=1e-6, abs=1e-9 * abs(y1 - y0)), nome
        f.zoom(0.8, "x")                                                 # o +: aproxima no centro
        (c0, c1), _ = vb.viewRange()
        assert (c1 - c0) == pytest.approx(0.8 * (a1 - a0), rel=1e-6), nome
        if f.acao_voltar is not None:                                    # o Voltar das ferramentas
            qtbot.wait(450)
            # Volta a um estado anterior (o inteiro: numa máquina lenta, um ajuste do Y que chega atrasado entra no
            # histórico depois do zoom, e o Voltar desfaz só ele, com o mesmo x).
            depois = vb.viewRange()
            assert f.voltar() and vb.viewRange() != depois, nome


def test_as_setas_andam_o_cursor_escolhido_e_o_esc_solta(todas, qtbot):
    tempo = todas["tempo"]
    tempo.ligar_cursores(True)
    antes = list(tempo.cursores)
    janela_antes = tempo.janela_de_tempo()
    tempo.ferramentas.seta(1, 0)
    assert tempo.cursores != antes and tempo.janela_de_tempo() == janela_antes        # andou o cursor
    tempo._esc()                                                                         # o Esc solta
    depois = list(tempo.cursores)
    tempo.ferramentas.seta(1, 0)
    assert tempo.cursores == depois and tempo.janela_de_tempo() != janela_antes        # andou o gráfico


def test_as_teclas_chegam_pelo_teclado(janela, todas, qtbot):  # noqa: F811
    from PySide6.QtWidgets import QApplication

    w = todas["histograma"]
    janela.area.ativar_vista(w.vista)
    janela.activateWindow()
    qtbot.waitUntil(lambda: QApplication.activeWindow() is janela, timeout=2_000)
    w.grafico.setFocus()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is w.grafico, timeout=2_000)
    qtbot.wait(300)
    vb = w.ferramentas.caixa_alvo()
    (x0, x1), _ = vb.viewRange()
    qtbot.keyClick(w.grafico, Qt.Key.Key_Right)
    assert vb.viewRange()[0][0] == pytest.approx(x0 + 0.05 * (x1 - x0))
    qtbot.keyClick(w.grafico, Qt.Key.Key_Right, Qt.KeyboardModifier.ControlModifier)
    assert vb.viewRange()[0][0] == pytest.approx(x0 + 0.15 * (x1 - x0))
    qtbot.keyClick(w.grafico, Qt.Key.Key_G)
    assert w.ferramentas.modo_da_grade == HORIZONTAIS


def test_o_zoom_em_caixa_em_todos(todas, qtbot):
    for nome in ("espectro", "histograma"):
        f = todas[nome].ferramentas
        f.acao_caixa.trigger()                                           # o Z arma
        vb = f.caixa_alvo()
        assert getattr(vb, "zoom_em_caixa", False) or vb.state["mouseMode"] == pg.ViewBox.RectMode, nome
        (x0, x1), (y0, y1) = vb.viewRange()
        r = QRectF(x0 + 0.25 * (x1 - x0), y0 + 0.25 * (y1 - y0), 0.5 * (x1 - x0), 0.5 * (y1 - y0))
        if hasattr(vb, "zoom_na_caixa"):
            vb.zoom_na_caixa(r.topLeft(), r.bottomRight())
            vb.caixaUsada.emit()
        else:
            vb.showAxRect(r)
        qtbot.waitUntil(lambda f=f: not f.acao_caixa.isChecked(), timeout=2_000)     # um zoom feito desarma
        (a0, a1), _ = vb.viewRange()
        assert (a1 - a0) == pytest.approx(0.5 * (x1 - x0), rel=0.15), nome       # o PyQtGraph põe uma folga


def test_a_barra_mantem_as_ferramentas_na_primeira_linha(janela, todas, qtbot):  # noqa: F811
    janela.resize(1280, 800)
    qtbot.wait(50)
    for nome, w in todas.items():
        barra = getattr(w, "barra", None) or getattr(w, "_barra", None)
        janela.area.ativar_vista(w.vista)
        qtbot.wait(10)
        assert barra.ferramentas.geometry().top() <= 8, nome
        assert barra.ferramentas.geometry().right() <= barra.width(), nome
        for b in barra.ferramentas.findChildren(QToolButton):
            if b.isVisible():
                assert b.width() >= b.minimumSizeHint().width() - 1, (nome, b.objectName())


def test_o_exibir_do_espectro_conta_as_ligadas(todas, qtbot):
    espectro = todas["espectro"]
    barra = espectro.barra
    assert isinstance(barra.menu_exibir, MenuQueFica)
    assert [a.objectName() for a in barra.menu_exibir.actions()] == ["frequencia_log", "harmonicos", "diferenca",
                                                                     "faixas_cenelec", "faixa_da_sonda"]
    # O padrão é só o olho (a faixa da sonda vem ligada e não conta); fora do padrão, o número ao lado.
    assert barra.exibir.text() == "" and not espectro.harmonicos.isChecked() and espectro.faixa_da_sonda.isChecked()
    espectro.cenelec.trigger()
    qtbot.waitUntil(lambda: espectro.opcoes.faixas_cenelec)
    assert barra.exibir.text() == "1"
    espectro.faixa_da_sonda.trigger()                              # desligar a que vem ligada também conta
    qtbot.waitUntil(lambda: not espectro.opcoes.faixa_da_sonda)
    assert barra.exibir.text() == "2"
    for nome in ("botao_ajustar", "botao_grade", "botao_picos", "botao_valores", "botao_cursores", "botao_anotar"):
        assert espectro.findChild(QToolButton, nome) is not None, nome


def test_a_grade_vai_para_o_projeto(janela, todas, tmp_path, qtbot):  # noqa: F811
    from dialogos_falsos import DialogosFalsos

    tempo = todas["tempo"]
    tempo.ferramentas.definir_grade(COMPLETA)
    todas["espectro"].ferramentas.definir_grade(HORIZONTAIS)
    # O Y de cada faixa e o do espectro também vão (a lista nova, P1): antes, só o x voltava.
    numero, faixa = next(iter(tempo.faixas.items()))
    faixa.getViewBox().setYRange(-0.5, 0.25, padding=0)
    todas["espectro"].grafico.getViewBox().setYRange(-90.0, -10.0, padding=0)
    caminho = tmp_path / "grade.shproj"
    assert janela.controle.salvar_como(caminho)
    ids = {tempo.vista.id: COMPLETA, todas["espectro"].vista.id: HORIZONTAIS}
    janela.controle.dialogos = DialogosFalsos()
    assert janela.controle.novo() and janela.controle.abrir(caminho)
    for vista in janela.projeto.vistas:
        w = janela.area.widget_da_vista(vista)
        if w is not None and vista.id in ids:
            assert w.ferramentas.modo_da_grade == ids[vista.id], vista.nome
        if w is not None and vista.tipo == "tempo":
            qtbot.waitUntil(lambda w=w: w.tem_dados and numero in w.faixas and not w._ys_pedidos, timeout=10_000)
            assert w.faixas[numero].getViewBox().viewRange()[1] == pytest.approx([-0.5, 0.25], abs=1e-6)
        if w is not None and vista.tipo == "espectro":
            qtbot.waitUntil(lambda w=w: bool(w.resultados) and w._y_pedido is None, timeout=10_000)
            assert w.grafico.getViewBox().viewRange()[1] == pytest.approx([-90.0, -10.0], abs=1e-6)


def test_a_figura_da_vista_herda_a_grade(janela, todas):  # noqa: F811
    from sh_analyzer_gui.dados import figura as fig
    from sh_analyzer_gui.dados.desenho_da_figura import desenhar

    espectro = todas["espectro"]
    espectro.ferramentas.definir_grade(COMPLETA)
    area = janela.figuras
    figura = area.figura_da_vista(espectro.vista)
    assert figura.estilo.grade and figura.estilo.grade_secundaria
    vistas, colhidos = area._colher(figura)
    pagina = desenhar(figura, vistas, colhidos, dpi=60)
    assert pagina.rc["axes.grid.which"] == "both"
    assert any(linha.get_visible() for linha in pagina.mpl.axes[0].xaxis.get_minorticklines()) or \
        pagina.mpl.axes[0].xaxis.get_minor_locator() is not None
    assert "grade_secundaria" in fig.estilo_para_dict(figura.estilo)
    assert "grade_secundaria" not in fig.estilo_para_dict(fig.Estilo())          # um projeto sem ela abre na v1.0


def test_as_ferramentas_so_com_o_icone_e_os_nomes_por_opcao(janela, todas, qtbot):  # noqa: F811
    """O padrão é só o ícone (o nome na dica); a opção dos nomes vale para todas as barras na hora, e o Exibir diz
    "Exibir · 1" com ela."""
    from sh_analyzer_gui.componentes.barra_da_vista import mudar_nomes_nas_ferramentas, nomes_nas_ferramentas

    janela.resize(1900, 900)
    qtbot.wait(50)
    espectro = todas["espectro"]
    janela.area.ativar_vista(espectro.vista)
    barra = espectro.barra
    assert not nomes_nas_ferramentas() and barra.so_icones
    caixa = barra.findChild(QToolButton, "botao_caixa")
    assert caixa.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
    try:
        mudar_nomes_nas_ferramentas(True)
        assert nomes_nas_ferramentas() and barra.com_nomes
        qtbot.waitUntil(lambda: caixa.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon,
                        timeout=2_000)
        assert barra.exibir.text() == "Exibir"
    finally:
        mudar_nomes_nas_ferramentas(False)
    assert caixa.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly and barra.exibir.text() == ""


def test_a_setinha_da_grade_fica_ao_lado_do_icone(todas):
    """O botão da grade (com o menu dos estados) reserva o espaço da setinha: o ícone não fica embaixo dela."""
    botao = todas["tempo"].findChild(QToolButton, "botao_grade")
    assert botao.popupMode() == QToolButton.ToolButtonPopupMode.MenuButtonPopup
    assert botao.sizeHint().width() >= botao.iconSize().width() + 2 * 4 + 12



def test_as_setas_verticais_andam_o_y_pelo_teclado(janela, todas, qtbot):  # noqa: F811
    """↑ e ↓ andam o Y no tempo e no espectro, as vistas com anotações (os atalhos ↑ e ↓ delas empatavam com os das
    ferramentas, e o Qt não disparava nenhum); com uma anotação escolhida, a seta anda ela, e o gráfico fica."""
    from PySide6.QtWidgets import QApplication
    from sh_analyzer_gui.dados.anotacoes import Anotacao

    for nome in ("tempo", "espectro"):
        w = todas[nome]
        janela.area.ativar_vista(w.vista)
        janela.activateWindow()
        w.grafico.setFocus()
        qtbot.waitUntil(lambda w=w: QApplication.focusWidget() is w.grafico, timeout=2_000)
        vb = w.ferramentas.caixa_alvo()
        _, (y0, y1) = vb.viewRange()
        altura = y1 - y0
        qtbot.keyClick(w.grafico, Qt.Key.Key_Up)                         # ↑ : 5 % da altura para cima
        qtbot.keyClick(w.grafico, Qt.Key.Key_Up, Qt.KeyboardModifier.ControlModifier)   # Ctrl + ↑ : 10 %
        _, (a0, _a1) = vb.viewRange()
        assert a0 == pytest.approx(y0 + 0.15 * altura, rel=1e-6, abs=1e-9 * abs(altura)), nome
        qtbot.keyClick(w.grafico, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)   # Shift + ↓ : 50 %
        _, (b0, _b1) = vb.viewRange()
        assert b0 == pytest.approx(a0 - 0.5 * altura, rel=1e-6, abs=1e-9 * abs(altura)), nome
    w = todas["tempo"]
    janela.area.ativar_vista(w.vista)
    w.grafico.setFocus()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is w.grafico, timeout=2_000)
    vb = w.ferramentas.caixa_alvo()
    (x0, x1), (y0, y1) = vb.viewRange()
    w.anotacoes.por(Anotacao("a1", "texto", (x0 + x1) / 2, (y0 + y1) / 2, texto="pico",
                             faixa=w.faixa_de(w.vista.tracos[0])))
    w.anotacoes.escolher(("a1",))
    antes = vb.viewRange()
    qtbot.keyClick(w.grafico, Qt.Key.Key_Up)
    assert vb.viewRange() == antes
    assert next(a for a in w.vista.anotacoes if a.id == "a1").y0 > (y0 + y1) / 2
