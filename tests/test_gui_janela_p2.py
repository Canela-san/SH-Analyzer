"""A janela, os P2 de docs/gui-melhorias.md (seções 1 e 2): a ordem das abas pelo arrasto (um passo de desfazer, que
a árvore do projeto acompanha), o histórico do desfazer no botão, a escala da interface (ao reabrir) e o painel solto
translúcido. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.modelo.comandos import AdicionarVista, RenomearVista  # noqa: E402
from sh_analyzer_gui.modelo.objetos import Vista  # noqa: E402
from test_gui_paineis_soltos import janela  # noqa: E402,F401


def _vistas(janela, *nomes):  # noqa: F811
    for nome in nomes:
        janela.projeto.pilha.push(AdicionarVista(janela.projeto, Vista(nome)))
    return list(janela.projeto.vistas)


def _nomes_das_abas(janela):  # noqa: F811
    return [janela.vistas.tabText(i) for i in range(janela.vistas.count())]


def test_arrastar_a_aba_muda_a_ordem_das_vistas_com_desfazer(janela):  # noqa: F811
    a, b, c = _vistas(janela, "A", "B", "C")
    arvore = janela.painel_projeto.arvore.model() if hasattr(janela, "painel_projeto") else None
    pilha, passos = janela.projeto.pilha, janela.projeto.pilha.index()
    # O arrasto da aba (o QTabBar move e avisa): a vista vai para o mesmo lugar no projeto, num passo.
    janela.vistas.tabBar().moveTab(0, 2)
    assert list(janela.projeto.vistas) == [b, c, a] and _nomes_das_abas(janela) == ["B", "C", "A"]
    assert pilha.index() == passos + 1 and pilha.text(passos) == "Mover a aba A"
    assert [janela.vistas.widget(i).vista for i in range(3)] == [b, c, a]
    if arvore is not None:
        modelo = arvore.sourceModel() if hasattr(arvore, "sourceModel") else arvore
        raiz = modelo.indice_da_vista(a).parent()
        assert [modelo.index(i, 0, raiz).data() for i in range(3)] == ["B", "C", "A"]
    # Desfazer volta a aba e a vista.
    pilha.undo()
    assert list(janela.projeto.vistas) == [a, b, c] and _nomes_das_abas(janela) == ["A", "B", "C"]
    assert [janela.vistas.widget(i).vista for i in range(3)] == [a, b, c]
    pilha.redo()
    assert _nomes_das_abas(janela) == ["B", "C", "A"]


def test_o_historico_do_desfazer_volta_e_refaz_varios_passos(janela):  # noqa: F811
    (v,) = _vistas(janela, "V")
    pilha = janela.projeto.pilha
    for nome in ("V1", "V2", "V3"):
        pilha.push(RenomearVista(v, nome))
    assert janela.barra.botao_desfazer.menu() is janela.menu_do_historico
    janela._montar_o_historico()
    menu = janela.menu_do_historico
    feitos = [a for a in menu.actions() if a.objectName().startswith("desfazer_ate_")]
    assert [a.text() for a in feitos][:2] == [pilha.text(3), pilha.text(2)]
    # Desfazer até o primeiro renomear (ele incluído): o nome volta a "V".
    next(a for a in feitos if a.objectName() == "desfazer_ate_1").trigger()
    assert pilha.index() == 1 and v.nome == "V"
    janela._montar_o_historico()
    refazer = [a for a in menu.actions() if a.objectName().startswith("refazer_ate_")]
    assert len(refazer) == 3
    next(a for a in refazer if a.objectName() == "refazer_ate_2").trigger()
    assert pilha.index() == 3 and v.nome == "V2"
    assert janela.acoes["historico"].shortcut().toString() == "Ctrl+Alt+Z"


def test_a_escala_da_interface_vale_ao_reabrir(janela, monkeypatch):  # noqa: F811
    assert preferencias.escala_salva() == 100
    assert janela.mudar_a_escala(+1) == 110 and preferencias.escala_salva() == 110
    assert janela.mudar_a_escala(+5) == 150
    assert janela.mudar_a_escala(-9) == 90
    assert preferencias.mudar_escala(120) == 125
    # Antes da aplicação, a salva vai para o QT_SCALE_FACTOR (a variável de quem abriu ganha).
    monkeypatch.delenv("QT_SCALE_FACTOR", raising=False)
    monkeypatch.setattr(preferencias, "_escala_em_uso", 100)
    preferencias.aplicar_escala_salva()
    assert QApplication.instance() is not None
    import os

    assert os.environ["QT_SCALE_FACTOR"] == "1.25" and preferencias.escala_em_uso() == 125
    # Reabrir: fecha a janela e abre o mesmo comando de novo.
    abertos = []
    janela.iniciar_processo = lambda programa, argumentos: abertos.append((programa, argumentos))
    janela.projeto.pilha.setClean()
    assert janela.reabrir()
    assert abertos and abertos[0][0] == preferencias.comando_para_reabrir()[0]


def test_o_painel_solto_translucido(janela):  # noqa: F811
    caderno = janela.paineis["caderno"]
    janela.acoes["caderno"].trigger()
    assert caderno.solto and caderno.opacidade_agora() == 1.0 and caderno.moldura.graphicsEffect() is None
    caderno.definir_opacidade(85)
    assert caderno.estado().opacidade == 85 and caderno.moldura.graphicsEffect().opacity() == pytest.approx(0.85)
    # Com o mouse no gráfico, mais transparente; fora dele, a escolhida.
    centro = janela.centralWidget()
    QApplication.sendEvent(centro, QEvent(QEvent.Type.Enter))
    assert caderno.moldura.graphicsEffect().opacity() == pytest.approx(0.55)
    QApplication.sendEvent(centro, QEvent(QEvent.Type.Leave))
    assert caderno.moldura.graphicsEffect().opacity() == pytest.approx(0.85)
    # Guardada com o estado; fixo, opaco.
    assert caderno._ler().opacidade == 85
    caderno.definir_modo("fixo")
    assert caderno.moldura.graphicsEffect() is None
    caderno.definir_opacidade(100)
