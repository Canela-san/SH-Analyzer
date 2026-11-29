"""A página das Figuras da P2 (docs/gui-melhorias.md, 5.2): o menu do clique direito de cada elemento (o estilo,
esconder, "Como na vista", "Ir para a vista"), arrastar uma vista até a página (a célula vazia, o painel que troca de
vista), trocar os painéis de lugar e esticá-los, a régua em mm e o zoom da página pelo Ctrl e a roda. Sem tela."""

from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QContextMenuEvent, QDragEnterEvent, QDropEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from sh_analyzer_gui.areas.figuras import edicao_na_pagina as edicao  # noqa: E402
from sh_analyzer_gui.componentes.arrastar_vista import dados_da_vista, vista_dos_dados  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.dados.figura import EstiloDoTraco, Figura, Inset, Painel  # noqa: E402
from sh_analyzer_gui.dados.mapa_da_pagina import Elemento  # noqa: E402
from sh_analyzer_gui.modelo.comandos import AdicionarVista  # noqa: E402
from sh_analyzer_gui.modelo.objetos import Vista  # noqa: E402
from test_gui_figuras_no_mouse import _arrastar, _elemento, _redesenhada  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401

# ------------------------------------------------------------------ sem Qt


def _grade(**campos) -> Figura:
    paineis = (Painel("a", 0, 0, vista="v1", limites_x=(0.0, 1.0)), Painel("b", 0, 1, vista="v2"))
    return Figura("f", "F", "ieee_2", linhas=2, colunas=2, paineis=paineis, **campos)


def test_a_celula_soltar_a_vista_levar_e_esticar_os_paineis():
    f = _grade(pesos_das_colunas=(3.0, 1.0))
    assert edicao.celula_em(f, 0.7, 0.2) == (0, 0) and edicao.celula_em(f, 0.8, 0.9) == (1, 1)   # pelos pesos
    assert edicao.celula_em(f, 1.5, -1.0) == (0, 1)                                              # na borda
    # A vista num painel troca a dele (os limites, que eram da outra, saem); numa célula vazia, um painel novo.
    m = edicao.soltar_vista(f, "v3", (0, 0), "novo")
    a = next(p for p in m.figura.paineis if p.id == "a")
    assert (a.vista, a.limites_x) == ("v3", None) and len(m.figura.paineis) == 2
    m = edicao.soltar_vista(f, "v3", (1, 0), "novo")
    assert next(p for p in m.figura.paineis if p.id == "novo") == Painel("novo", 1, 0, vista="v3")
    assert edicao.soltar_vista(f, "v1", (0, 0), "x") is None                                     # a mesma vista
    # Um painel sobre o outro: trocam de lugar; numa célula vazia: vai para lá.
    m = edicao.levar_painel(f, "a", (0, 1))
    assert {p.id: (p.linha, p.coluna) for p in m.figura.paineis} == {"a": (0, 1), "b": (0, 0)}
    m = edicao.levar_painel(f, "a", (1, 1))
    assert {p.id: (p.linha, p.coluna) for p in m.figura.paineis} == {"a": (1, 1), "b": (0, 1)}
    assert edicao.levar_painel(f, "a", (0, 0)) is None
    # Esticar pelo canto: até a célula, se o caminho está livre.
    m = edicao.esticar_painel(f, "a", (1, 0))
    assert next(p for p in m.figura.paineis if p.id == "a").linhas == 2
    with pytest.raises(fig.FiguraInvalida, match="cobriria"):
        edicao.esticar_painel(f, "a", (0, 1))


def test_esconder_e_voltar_ao_automatico():
    nota = Anotacao("n", "texto", 0.1, 1.0, texto="pico")
    painel = Painel("a", vista="v1", rotulo="(x)", nome_x="Tempo", legenda="sup_dir", limites_y=(0.0, 2.0),
                    inset=Inset((0.1, 0.2), (0.0, 1.0)), tracos=(("t1", EstiloDoTraco(cor="#ff0000")),),
                    deslocamentos=(("rotulo", 3.0, 0.0),))
    f = Figura("f", "F", "ieee_1", paineis=(painel,))

    def e(tipo, chave=""):
        return Elemento(tipo, (0.0, 0.0, 10.0, 10.0), painel="a", chave=chave)

    def so(m):
        return m.figura.paineis[0]

    assert so(edicao.esconder(f, e("legenda"), lambda _p: ())).legenda == "nenhuma"
    assert so(edicao.esconder(f, e("rotulo"), lambda _p: ())).rotulo == ""
    assert so(edicao.esconder(f, e("nome_y"), lambda _p: ())).nome_y == ""
    assert so(edicao.esconder(f, e("inset"), lambda _p: ())).inset is None
    m = edicao.esconder(f, e("anotacao", "n"), lambda _p: (nota,))
    assert m.painel.id == "a" and m.anotacoes == (nota.com(oculta=True),)
    assert not edicao.pode_esconder(f, e("eixo")) and not edicao.pode_esconder(f, e("entrada", "t1"))
    # "Como na vista": o automático de cada um.
    assert so(edicao.como_na_vista(f, e("legenda"))).legenda == "melhor"
    rotulo = so(edicao.como_na_vista(f, e("rotulo")))
    assert rotulo.rotulo is None and rotulo.deslocamentos == ()
    assert so(edicao.como_na_vista(f, e("eixo"))).limites_y is None
    assert so(edicao.como_na_vista(f, e("entrada", "t1"))).tracos == ()
    sem_nada = Figura("g", "G", "ieee_1", paineis=(Painel("a", vista="v1"),))
    assert not edicao.pode_voltar(sem_nada, e("legenda")) and edicao.como_na_vista(sem_nada, e("eixo")) is None


# ------------------------------------------------------------------ na janela


def _menu(area, e, painel):
    menu = area.menu_do_elemento(e, painel, None)
    return {a.text(): a for a in menu.actions() if not a.isSeparator()}


def test_o_menu_do_clique_direito_na_pagina(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha = area.pagina.folha
    legenda = _elemento(folha, "legenda")
    painel = legenda.painel
    # O clique direito escolhe o elemento e pede o menu dele.
    with qtbot.waitSignal(folha.menuPedido) as pedido:
        ponto = folha.retangulo(legenda).center().toPoint()
        QApplication.sendEvent(folha, QContextMenuEvent(QContextMenuEvent.Reason.Mouse, ponto,
                                                        folha.mapToGlobal(ponto)))
    assert pedido.args[0] == legenda and pedido.args[1] == painel and folha.elemento == legenda
    acoes = _menu(area, legenda, painel)
    assert list(acoes) == ["O estilo…", "Esconder", "Como na vista", "Ir para a vista"]
    assert acoes["Esconder"].isEnabled() and not acoes["Como na vista"].isEnabled()
    _redesenhada(qtbot, area, acoes["Esconder"].trigger)
    assert area.figura.paineis[0].legenda == "nenhuma"
    acoes = _menu(area, legenda, painel)
    assert acoes["Como na vista"].isEnabled()
    _redesenhada(qtbot, area, acoes["Como na vista"].trigger)
    assert area.figura.paineis[0].legenda == "melhor"
    # "O estilo…" abre a aba e o campo do elemento.
    area.propriedades.abrir_aba("figura")
    _menu(area, legenda, painel)["O estilo…"].trigger()
    assert area.propriedades.currentIndex() == 1
    # "Ir para a vista": a Análise, na vista do painel.
    vista = next(v for v in janela.projeto.vistas if v.id == area.figura.paineis[0].vista)
    with qtbot.waitSignal(area.vistaPedida) as ir:
        _menu(area, None, painel)["Ir para a vista"].trigger()
    assert ir.args == [vista.id, None] and janela.vista_ativa() is vista


def _soltar(folha, vista_id: str, ponto: QPointF):
    dados = dados_da_vista(vista_id)
    assert vista_dos_dados(dados) == vista_id
    acao = Qt.DropAction.CopyAction
    QApplication.sendEvent(folha, QDragEnterEvent(ponto.toPoint(), acao, dados, Qt.MouseButton.LeftButton,
                                                  Qt.KeyboardModifier.NoModifier))
    QApplication.sendEvent(folha, QDropEvent(ponto, acao, dados, Qt.MouseButton.LeftButton,
                                             Qt.KeyboardModifier.NoModifier))


def test_arrastar_a_vista_e_os_paineis_na_pagina(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha, pilha = area.pagina.folha, janela.projeto.pilha
    janela.projeto.pilha.push(AdicionarVista(janela.projeto, Vista("Outra")))
    outra = janela.projeto.vistas[-1]
    assert "Outra" in [area.lista_de_vistas.item(i).text() for i in range(area.lista_de_vistas.count())]
    assert vista_dos_dados(area.lista_de_vistas.mimeData([area.lista_de_vistas.item(1)])) == outra.id
    arvore = janela.painel_projeto.modelo
    indice = arvore.indice_da_vista(outra)
    assert arvore.flags(indice) & Qt.ItemFlag.ItemIsDragEnabled
    assert vista_dos_dados(arvore.mimeData([indice])) == outra.id
    # Uma coluna a mais: a vista solta na célula vazia vira um painel ligado.
    figura = area.figura
    _redesenhada(qtbot, area, lambda: area._mudar(replace(figura, colunas=2), "Duas colunas", False))
    passos = pilha.index()
    _redesenhada(qtbot, area, lambda: _soltar(folha, outra.id, QPointF(folha.width() * 0.8, folha.height() / 2)))
    assert pilha.index() == passos + 1
    novo = next(p for p in area.figura.paineis if p.vista == outra.id)
    assert (novo.linha, novo.coluna) == (0, 1) and area.painel_id == novo.id
    # O Shift+arrasto de um painel sobre o outro troca os dois de lugar.
    primeiro = next(p for p in area.figura.paineis if p.id != novo.id)
    de = folha.caixa(primeiro.id).center()
    ate = folha.caixa(novo.id).center()
    _redesenhada(qtbot, area, lambda: _arrastar(folha, de, ate, mods=Qt.KeyboardModifier.ShiftModifier))
    lugares = {p.id: (p.linha, p.coluna) for p in area.figura.paineis}
    assert lugares == {primeiro.id: (0, 1), novo.id: (0, 0)}
    _redesenhada(qtbot, area, pilha.undo)
    assert {p.id: (p.linha, p.coluna) for p in area.figura.paineis} == {primeiro.id: (0, 0), novo.id: (0, 1)}


def test_a_regua_e_o_zoom_da_pagina(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    pagina = area.pagina
    assert pagina.coluna_mm == area.figura.pagina.largura_mm and pagina.regua
    assert not pagina.folha.parentWidget().grab().isNull()           # a régua pinta (com a coluna da revista)
    pagina.botao_regua.setChecked(False)
    assert not pagina.regua
    pagina.botao_regua.setChecked(True)
    # O Ctrl e a roda fora de um eixo: o zoom da página (dentro de um eixo, a roda amplia os dados).
    folha = pagina.folha
    antes = pagina.fator_de_zoom()
    fora = QPointF(2.0, 2.0)
    assert folha.elemento_em(fora.x(), fora.y(), tipos=("eixo",)) is None

    def roda():
        QApplication.sendEvent(folha, QWheelEvent(fora, folha.mapToGlobal(fora), QPoint(0, 0), QPoint(0, 120),
                                                  Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                                                  Qt.ScrollPhase.NoScrollPhase, False))

    _redesenhada(qtbot, area, roda)
    assert not pagina.caber and pagina.escala == pytest.approx(antes * 1.2)
    assert pagina.zoom.text() == f"{round(antes * 120)} %"
    _redesenhada(qtbot, area, lambda: pagina.definir_caber(False))         # o tamanho real: 100 %
    assert pagina.escala == 1.0 and pagina.zoom.text().endswith("tamanho real")
    for _ in range(12):
        pagina.ampliar(-1)
    assert pagina.escala == pytest.approx(0.25)                            # o mínimo
