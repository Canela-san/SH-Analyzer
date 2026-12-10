"""Os painéis lado a lado ou por cima (``componentes/painel_solto.py``): o alfinete solta o painel por cima das vistas
(o gráfico fica com o espaço inteiro) e o fixa de novo; o atalho, o trilho e o Esc nos dois modos; o tamanho pela
borda de dentro; o lado pelo arrasto do título; o "recolhe ao clicar fora"; o Caderno, que nasce solto; a memória
nas preferências, o layout do projeto e o layout padrão. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QToolButton  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.componentes.painel_solto import SOMBRA, EstadoDoPainel  # noqa: E402
from sh_analyzer_gui.janela import LARGURA_DO_CADERNO, JanelaPrincipal  # noqa: E402


def _nova_janela(qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    qtbot.waitExposed(j)
    return j


def _fechar(j):
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    from sh_analyzer_gui.configuracao import gravar
    from sh_analyzer_gui.janela import CHAVE_DO_PAINEL_DE_BAIXO
    gravar(CHAVE_DO_PAINEL_DE_BAIXO, "do_usuario")          # o painel de baixo aberto (o VIS-05 tem o teste dele)
    j = _nova_janela(qtbot)
    yield j
    _fechar(j)


def _botao(pai, acao):
    return next(b for b in pai.findChildren(QToolButton) if b.defaultAction() is acao)


def _arrastar(qtbot, widget, de: QPoint, ate: QPoint, passos: int = 4) -> None:
    """Arrasta de ``de`` a ``ate`` (no widget, onde ele estava no começo): o widget pode andar com o arrasto, e o
    mouse de verdade não anda com ele."""
    de_g, ate_g = widget.mapToGlobal(de), widget.mapToGlobal(ate)
    qtbot.mousePress(widget, Qt.MouseButton.LeftButton, pos=de)
    for k in range(1, passos + 1):
        qtbot.mouseMove(widget, widget.mapFromGlobal(de_g + (ate_g - de_g) * (k / passos)))
    qtbot.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=widget.mapFromGlobal(ate_g))


def test_o_alfinete_solta_o_inspetor_por_cima_e_o_fixa_de_novo(janela, qtbot):
    inspetor, dock, centro = janela.paineis["inspetor"], janela.dock_inspetor, janela._centro_com_trilhos
    assert inspetor.modo == "fixo" and not inspetor.solto
    largura_fixa, largura_do_centro = dock.width(), centro.width()
    alfinete = _botao(dock.titulo, inspetor.acao_fixar)
    qtbot.mouseClick(alfinete, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: centro.width() >= largura_do_centro + largura_fixa - 4, timeout=2000)
    # Solto: fora do layout, na moldura por cima da área central, ancorado à direita, com a largura que tinha.
    assert inspetor.solto and inspetor.modo == "por_cima"
    assert janela.estudio.dockWidgetArea(dock) == Qt.DockWidgetArea.NoDockWidgetArea
    moldura = inspetor.moldura
    assert dock.parentWidget() is moldura and moldura.isVisible() and dock.isVisible()
    qtbot.waitUntil(lambda: moldura.geometry().right() == centro.geometry().right(), timeout=2000)
    assert moldura.width() == pytest.approx(largura_fixa + SOMBRA, abs=2)
    assert moldura.geometry().height() == centro.height()
    # O atalho do painel (Ctrl+I) esconde e mostra igual; o trilho segue.
    alternar = dock.toggleViewAction()
    alternar.trigger()
    assert not moldura.isVisible() and janela.trilhos["direita"].isVisible()
    alternar.trigger()
    assert moldura.isVisible() and dock.isVisible() and not janela.trilhos["direita"].isVisible()
    # O Esc, com o foco dentro, fecha o solto.
    dock.widget().setFocus()
    qtbot.keyClick(dock.widget(), Qt.Key.Key_Escape)
    assert not moldura.isVisible() and not alternar.isChecked()
    alternar.trigger()
    # O duplo clique no título fixa de novo: o dock volta à direita, e as vistas dividem o espaço.
    qtbot.mouseDClick(dock.titulo, Qt.MouseButton.LeftButton, pos=QPoint(40, 10))
    assert not inspetor.solto and inspetor.modo == "fixo" and inspetor.acao_fixar.isChecked()
    assert janela.estudio.dockWidgetArea(dock) == Qt.DockWidgetArea.RightDockWidgetArea and dock.isVisible()
    assert not moldura.isVisible()
    qtbot.waitUntil(lambda: abs(centro.width() - largura_do_centro) <= 4, timeout=2000)


def test_o_tamanho_pela_borda_o_lado_pelo_titulo_e_a_memoria(janela, qtbot):
    projeto, dock = janela.paineis["projeto"], janela.dock_projeto
    projeto.definir_modo("por_cima")
    moldura = projeto.moldura
    qtbot.waitUntil(lambda: moldura.isVisible() and moldura.width() > 100, timeout=2000)
    # A alça fica na borda de dentro (à direita, no painel da esquerda): puxar para o centro aumenta.
    antes = projeto.tamanho_solto()
    alca = moldura.alca
    assert alca.geometry().right() == moldura.rect().right()
    meio = alca.rect().center()
    _arrastar(qtbot, alca, meio, meio + QPoint(80, 0))
    assert projeto.tamanho_solto() == pytest.approx(antes + 80, abs=2)
    assert moldura.width() == pytest.approx(antes + 80 + SOMBRA, abs=2)
    # O tamanho não passa do que deixa o gráfico usável.
    projeto.mudar_tamanho(10_000)
    assert projeto.tamanho_solto() < janela._centro_com_trilhos.width()
    projeto.mudar_tamanho(antes + 80)
    # Arrastar o título para o outro lado leva o painel solto para lá (a guia mostra onde ele vai cair).
    titulo, centro = dock.titulo, janela._centro_com_trilhos
    destino = titulo.mapFromGlobal(centro.mapToGlobal(QPoint(centro.width() - 30, centro.height() // 2)))
    _arrastar(qtbot, titulo, QPoint(40, 12), destino)
    assert projeto.lado == "direita" and projeto.solto
    qtbot.waitUntil(lambda: moldura.geometry().right() == centro.geometry().right(), timeout=2000)
    # Guardado: uma janela nova abre o painel solto, no mesmo lado e no mesmo tamanho.
    _fechar(janela)
    outra = _nova_janela(qtbot)
    try:
        p = outra.paineis["projeto"]
        assert p.estado() == EstadoDoPainel("por_cima", "direita", antes + 80)
        assert p.solto and outra.dock_projeto.parentWidget() is p.moldura
        # O layout padrão volta tudo: fixo, na casa dele.
        outra.acoes["layout_padrao"].trigger()
        assert not p.solto and outra.estudio.dockWidgetArea(outra.dock_projeto) == \
            Qt.DockWidgetArea.LeftDockWidgetArea
        assert outra.paineis["caderno"].solto                 # o do Caderno é solto
    finally:
        _fechar(outra)


def test_recolhe_ao_clicar_fora(janela, qtbot):
    inferior, dock = janela.paineis["inferior"], janela.dock_inferior
    inferior.acoes_dos_modos["recolhe"].trigger()
    moldura = inferior.moldura
    qtbot.waitUntil(lambda: moldura.isVisible(), timeout=2000)
    assert moldura.geometry().bottom() == janela._centro_com_trilhos.geometry().bottom()
    # O clique dentro não fecha; o clique nas vistas, sim.
    qtbot.mouseClick(janela.painel_inferior.tabBar(), Qt.MouseButton.LeftButton, pos=QPoint(20, 10))
    assert moldura.isVisible()
    qtbot.mouseClick(janela.centro, Qt.MouseButton.LeftButton, pos=QPoint(50, 50))
    assert not moldura.isVisible() and janela.trilhos["baixo"].isVisible()
    # O trilho o abre de novo; de volta ao fixo, o clique fora não faz nada.
    janela.abrir_painel_de_baixo(0)
    assert moldura.isVisible()
    inferior.definir_modo("fixo")
    qtbot.mouseClick(janela.centro, Qt.MouseButton.LeftButton, pos=QPoint(50, 50))
    assert dock.isVisible() and not inferior.solto


def test_o_caderno_nasce_solto_por_cima_a_direita(janela, qtbot):
    caderno, dock = janela.paineis["caderno"], janela.dock_caderno
    assert caderno.solto and caderno.modo == "por_cima" and not dock.isVisible()
    largura_das_paginas = janela.paginas.width()
    janela.acoes["caderno"].trigger()
    moldura = caderno.moldura
    assert dock.isVisible() and moldura.isVisible()
    assert janela.paginas.width() == largura_das_paginas            # não empurra a área
    assert moldura.geometry().right() == janela.paginas.geometry().right()
    assert moldura.width() == LARGURA_DO_CADERNO + SOMBRA
    # O botão de fechar do título; o alfinete o fixa ao lado (e a área diminui).
    _botao(dock.titulo, dock.findChild(type(janela.acoes["caderno"]), "fechar_caderno")).click()
    assert not dock.isVisible()
    janela.acoes["caderno"].trigger()
    caderno.acao_fixar.trigger()
    assert not caderno.solto and janela.dockWidgetArea(dock) == Qt.DockWidgetArea.RightDockWidgetArea
    qtbot.waitUntil(lambda: janela.paginas.width() < largura_das_paginas - 200, timeout=2000)


def test_o_layout_do_projeto_nao_prende_o_painel_solto(janela, qtbot):
    inspetor = janela.paineis["inspetor"]
    estado_fixo = janela.estado()                    # o Inspetor fixo, no estado guardado
    inspetor.definir_modo("por_cima")
    assert janela.restaurar_estado(estado_fixo)
    assert inspetor.solto and janela.dock_inspetor.parentWidget() is inspetor.moldura
    estado_solto = janela.estado()                   # sem o Inspetor: o restoreState o deixa onde está
    inspetor.definir_modo("fixo")
    assert janela.restaurar_estado(estado_solto) and not inspetor.solto


# ------------------------------------------------------------------ o modo foco e as disposições


def test_o_modo_foco_esconde_tudo_e_volta_como_estava(janela, qtbot):
    janela.dock_inferior.hide()                         # recolhido antes: volta recolhido
    assert janela.trilhos["baixo"].isVisible()
    foco = janela.acoes["modo_foco"]
    assert foco.shortcut().toString() == "F11"
    foco.trigger()
    assert janela.em_foco and foco.isChecked()
    assert not janela.barra.isVisible() and not janela.statusBar().isVisible()
    assert not any(p.dock.isVisible() for p in janela.paineis.values())
    assert not any(t.isVisible() for t in janela.trilhos.values())
    assert janela.windowState() & Qt.WindowState.WindowFullScreen
    # O Esc sai (o atalho só vale no foco).
    qtbot.keyClick(janela.centro, Qt.Key.Key_Escape)
    assert not janela.em_foco and not foco.isChecked()
    assert janela.barra.isVisible() and janela.statusBar().isVisible()
    assert janela.dock_projeto.isVisible() and janela.dock_inspetor.isVisible()
    assert not janela.dock_inferior.isVisible() and janela.trilhos["baixo"].isVisible()
    assert not janela.trilhos["esquerda"].isVisible()
    assert not janela.windowState() & Qt.WindowState.WindowFullScreen


def test_as_disposicoes_guardadas_pelo_nome(janela, qtbot):
    from sh_analyzer_gui.componentes import disposicoes

    janela.controle.dialogos = DialogosFalsos("Medição", None)
    # "Medição": o Inspetor solto e o painel de baixo recolhido.
    janela.paineis["inspetor"].definir_modo("recolhe")
    janela.dock_inferior.hide()
    medicao = janela.salvar_disposicao()
    assert medicao is not None and [d.nome for d in disposicoes.ler()] == ["Medição"]
    assert medicao.paineis["inspetor"]["modo"] == "recolhe" and medicao.paineis["inferior"]["aberto"] is False
    assert janela.salvar_disposicao() is None                       # cancelado: nada muda
    # Outra janela de agora; depois, a guardada volta pelo menu.
    janela.layout_padrao(com_os_modos=True)
    assert not janela.paineis["inspetor"].solto and janela.dock_inferior.isVisible()
    menu = janela.menu_das_disposicoes
    menu.aboutToShow.emit()
    textos = [a.text() for a in menu.actions()]
    assert textos[0] == "Medição" and janela.acoes["salvar_disposicao"] in menu.actions()
    menu.actions()[0].trigger()
    assert janela.paineis["inspetor"].solto and janela.paineis["inspetor"].modo == "recolhe"
    assert not janela.dock_inferior.isVisible() and janela.dock_projeto.isVisible()
    # Na paleta também; o mesmo nome troca a guardada; apagar tira.
    assert any(a.text() == "Disposição da janela: Medição" for a in janela.acoes_da_paleta())
    janela.salvar_disposicao("medição")
    assert [d.nome for d in disposicoes.ler()] == ["medição"]
    disposicoes.apagar("Medição")
    assert disposicoes.ler() == []
