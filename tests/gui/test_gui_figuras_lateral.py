"""As Figuras arrumadas (docs/gui-melhorias.md, 5.7): a página abre no "caber" (o 100 % a um clique, lembrado), os
modelos de página na seta do + (com a miniatura de cada; a lista "Modelos" da lateral saiu), as propriedades em abas
(o clique num painel abre a dele) e as seções que fecham e ficam lembradas. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.areas.figuras import pagina as pagina_mod  # noqa: E402
from sh_analyzer_gui.areas.figuras.secoes import secoes_fechadas  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401


def test_a_pagina_no_caber_os_modelos_no_mais_e_as_abas(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    pagina, props = area.pagina, area.propriedades
    # O "caber" por padrão: a página inteira na área (a de uma coluna fica maior que o tamanho real).
    assert pagina.caber and pagina.fator_de_zoom() > 1.0 and "cabe na tela" in pagina.zoom.text()
    pagina.real.click()
    assert not pagina.caber and pagina.fator_de_zoom() == 1.0 and not pagina_mod.caber_salvo()
    pagina.ajustar.click()
    assert pagina_mod.caber_salvo()
    # Nada de lista de modelos na lateral: os modelos estão na seta do +, cada um com a miniatura.
    assert not hasattr(area, "modelos")
    acoes = [a for a in area.menu_de_modelos.actions() if a.data()]  # as receitas e o separador vêm antes
    assert [a.data() for a in acoes] == [m.id for m in fig.MODELOS] and all(not a.icon().isNull() for a in acoes)
    antes = len(janela.projeto.figuras)
    next(a for a in acoes if a.data() == "slide").trigger()
    assert len(janela.projeto.figuras) == antes + 1 and janela.projeto.figuras[-1].modelo == "slide"
    janela.projeto.pilha.undo()
    # As abas: o clique num painel da página abre a do painel.
    assert [props.tabText(i) for i in range(props.count())] == ["Figura", "Painel", "Elemento", "Exportar"]
    props.abrir_aba("figura")
    (id_do_painel,) = [p.id for p in janela.projeto.figuras[0].paineis]
    pagina.painelClicado.emit(id_do_painel)
    assert props.currentIndex() == 1 and not props.sem_painel.isVisible()
    # A seção fecha pela seta (o título também) e fica fechada na próxima abertura.
    eixos = props.secao_dos_eixos.quadro
    assert eixos.aberta()
    eixos.alternar()
    assert not eixos.aberta() and "Eixos" in secoes_fechadas()
    qtbot.mouseClick(eixos.findChild(type(props.titulo_do_painel), "titulo_da_secao_da_figura"),
                     Qt.MouseButton.LeftButton)
    assert eixos.aberta() and "Eixos" not in secoes_fechadas()
