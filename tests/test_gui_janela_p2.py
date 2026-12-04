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
    monkeypatch.delenv("SH_ANALYZER_ESCALA_POSTA", raising=False)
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
    centro = janela.centralWidget()
    # O mouse fora do gráfico (o cursor de verdade fica onde um teste anterior o deixou: em cima dele, era o Enter).
    QApplication.sendEvent(centro, QEvent(QEvent.Type.Leave))
    janela.acoes["caderno"].trigger()
    assert caderno.solto and caderno.opacidade_agora() == 1.0 and caderno.moldura.graphicsEffect() is None
    caderno.definir_opacidade(85)
    assert caderno.estado().opacidade == 85 and caderno.moldura.graphicsEffect().opacity() == pytest.approx(0.85)
    # Com o mouse no gráfico, mais transparente; fora dele, a escolhida.
    QApplication.sendEvent(centro, QEvent(QEvent.Type.Enter))
    assert caderno.moldura.graphicsEffect().opacity() == pytest.approx(0.55)
    QApplication.sendEvent(centro, QEvent(QEvent.Type.Leave))
    assert caderno.moldura.graphicsEffect().opacity() == pytest.approx(0.85)
    # Guardada com o estado; fixo, opaco.
    assert caderno._ler().opacidade == 85
    caderno.definir_modo("fixo")
    assert caderno.moldura.graphicsEffect() is None
    caderno.definir_opacidade(100)


# ------------------------------------------------------------------ a paleta, os atalhos e as novidades

def test_a_paleta_busca_as_vistas_os_tracos_as_anotacoes_e_as_paginas(janela, tmp_path, monkeypatch):  # noqa: F811
    from dataclasses import replace as substituir

    from sh_analyzer_gui.dados.anotacoes import Anotacao
    from sh_analyzer_gui.modelo.comandos import MudarAnotacoes

    (v,) = _vistas(janela, "Rede de casa")
    janela.projeto.pilha.push(MudarAnotacoes(v, (Anotacao("n1", "texto", 0.01, 1.0, texto="o pico estranho"),), texto="Anotar"))
    pasta = tmp_path / "caderno"
    pasta.mkdir()
    (pasta / "bancada.md").write_text("# Medição de quinta\n\nnotas\n", encoding="utf-8")
    monkeypatch.setattr(preferencias, "pasta_do_caderno", lambda: pasta)
    janela.abrir_paleta()
    paleta = janela.paleta
    # Sem nada escrito, só os comandos; com a busca, os itens também.
    assert not any(paleta.lista.item(i).text().startswith("Vista:") for i in range(paleta.lista.count()))
    paleta.campo.setText("estranho")
    assert paleta.lista.currentItem().text() == "Anotação: o pico estranho (Rede de casa)"
    paleta.campo.setText("quinta")
    assert paleta.lista.currentItem().text() == "Página do caderno: Medição de quinta"
    assert paleta.executar()
    assert not janela.dock_caderno.isHidden() and janela.caderno.pagina == pasta / "bancada.md"
    janela.abrir_paleta()
    paleta.campo.setText("rede de casa")
    assert paleta.lista.currentItem().text() == "Vista: Rede de casa" and paleta.executar()
    assert janela.vista_ativa() is v
    del substituir


def test_os_atalhos_editaveis_com_o_conflito(janela, qtbot):  # noqa: F811
    from PySide6.QtGui import QKeySequence

    gerente = janela.gerente_de_atalhos
    paleta = janela.acoes["paleta"]
    assert paleta.shortcut().toString() == "Ctrl+K"
    # Um atalho livre: entra, vai para a dica e fica guardado.
    assert gerente.definir("paleta", QKeySequence("Ctrl+Shift+P")) is None
    assert paleta.shortcut().toString() == "Ctrl+Shift+P" and "Ctrl+Shift+P" in paleta.toolTip()
    assert gerente.proprio("paleta")
    # Um atalho de outra ação: não entra calado; trocar deixa a outra sem.
    assert gerente.definir("paleta", QKeySequence("F11")) == "modo_foco"
    assert paleta.shortcut().toString() == "Ctrl+Shift+P"
    assert gerente.definir("paleta", QKeySequence("F11"), trocar=True) is None
    assert paleta.shortcut().toString() == "F11" and janela.acoes["modo_foco"].shortcut().isEmpty()
    # Numa janela nova, os guardados valem; "Voltar todos ao padrão" os desfaz.
    gerente.aplicar_salvos()
    assert janela.acoes["modo_foco"].shortcut().isEmpty()
    gerente.voltar_todos()
    assert paleta.shortcut().toString() == "Ctrl+K" and janela.acoes["modo_foco"].shortcut().toString() == "F11"
    # Pelas Configurações: o campo, o aviso e o Trocar.
    dialogo = janela.abrir_configuracoes("atalhos")
    campo = dialogo.campos_de_atalho["paleta"]
    campo.setKeySequence(QKeySequence("F11"))
    campo.editingFinished.emit()
    assert dialogo.aviso_de_atalho.isVisibleTo(dialogo) and "Modo foco" in dialogo.aviso_de_atalho.text()
    assert campo.keySequence().toString() == "Ctrl+K"
    dialogo.trocar_atalho.click()
    assert paleta.shortcut().toString() == "F11" and campo.keySequence().toString() == "F11"
    gerente.voltar_todos()
    assert campo.keySequence().toString() == "Ctrl+K"
    dialogo.close()


def test_o_que_ha_de_novo(janela, monkeypatch):  # noqa: F811
    from pathlib import Path

    from sh_analyzer_gui.componentes import novidades

    # A release traz só a versão nova (a página das releases já mostra as anteriores); o aplicativo, a nova e as de
    # antes (para quem pulou versões). A da release é a primeira das novidades, com o mesmo fim (o formato, a licença).
    notas = (Path(__file__).parents[1] / "empacotamento" / "notas-da-versao.md").read_text(encoding="utf-8")
    secao = notas.split("## O que há de novo\n", 1)[1].strip()
    nova, fim = secao.split("\n\nOs projetos continuam", 1)
    assert sum(linha.startswith("A v") for linha in nova.splitlines()) == 1, "a release com mais de uma versão"
    texto = novidades.texto_das_novidades().strip()
    assert texto.startswith(nova.strip() + "\n\nA v") and texto.endswith("Os projetos continuam" + fim)
    # Mostra só depois de uma atualização (nem na primeira abertura, nem na mesma versão).
    assert novidades.deve_mostrar("0.10.0", "0.9.1") and not novidades.deve_mostrar("0.9.1", "0.9.1")
    assert not novidades.deve_mostrar("0.9.1", "") and not novidades.deve_mostrar("dev", "0.9.1")
    monkeypatch.setattr("sh_analyzer_gui.janela.versao", lambda: "0.10.0")
    preferencias.trocar_a_versao_aberta("0.9.1")
    janela._novidades_da_atualizacao()
    cartao = janela.cartao_de_novidades
    abertura = secao.splitlines()[0][:30]   # o começo das novidades, que mudam a cada versão
    assert cartao.isVisible() and "0.10.0" in cartao.titulo.text() and abertura in cartao.texto.toPlainText()
    assert preferencias.trocar_a_versao_aberta("0.10.0") == "0.10.0"
    cartao.fechar.click()
    assert not cartao.isVisible()
    janela.acoes["novidades"].trigger()
    assert cartao.isVisible()


# ------------------------------------------------------------------ a vista numa janela própria

def test_a_vista_numa_janela_propria_e_de_volta(janela, qtbot):  # noqa: F811
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from sh_analyzer_gui.areas.analise.janela_da_vista import AvisoDaVistaSolta, JanelaDaVista
    from sh_analyzer_gui.modelo.comandos import RemoverVista

    a, b = _vistas(janela, "A", "B")
    area = janela.area
    area.ativar_vista(a)
    widget = area.widget_da_vista(a)
    janela.acoes["vista_em_janela"].trigger()
    propria = area._janelas[widget]
    assert isinstance(propria, JanelaDaVista) and propria.isVisible() and widget.window() is propria
    assert propria.windowTitle().startswith("A") and area.em_janela(a)
    # A aba fica, e a célula mostra o aviso.
    assert janela.vistas.indexOf(widget) == 0 and janela.vistas.solta(widget)
    celula = janela.vistas.celulas[0]
    assert isinstance(janela.vistas.exibido(widget), AvisoDaVistaSolta)
    assert celula.widget is widget and janela.vistas.exibido(widget).isVisibleTo(celula)
    # O nome novo vai para o título; fechar a janela traz a vista de volta à célula.
    from sh_analyzer_gui.modelo.comandos import RenomearVista

    janela.projeto.pilha.push(RenomearVista(a, "A2"))
    assert propria.windowTitle().startswith("A2")
    propria.close()
    assert not area.em_janela(a) and widget.window() is janela and widget.isVisibleTo(celula)
    # A aba solta longe da barra também abre a janela; a vista que sai do projeto a fecha.
    barra = janela.vistas.tabBar()
    centro = barra.tabRect(1).center()
    for tipo, ponto in ((QMouseEvent.Type.MouseButtonPress, centro), (QMouseEvent.Type.MouseButtonRelease,
                                                                        QPoint(centro.x(), barra.height() + 120))):
        evento = QMouseEvent(tipo, QPointF(ponto), QPointF(barra.mapToGlobal(ponto)), Qt.MouseButton.LeftButton,
                             Qt.MouseButton.LeftButton if tipo == QMouseEvent.Type.MouseButtonPress
                             else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        janela.vistas.eventFilter(barra, evento)
    qtbot.waitUntil(lambda: area.em_janela(b), timeout=2000)
    propria_b = area._janelas[area.widget_da_vista(b)]
    janela.projeto.pilha.push(RemoverVista(janela.projeto, b))
    assert not propria_b.isVisible() and janela.vistas.count() == 1
    janela.projeto.pilha.undo()
    assert janela.vistas.count() == 2 and not area.em_janela(b)
