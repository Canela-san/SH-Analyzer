"""As Figuras mais fluidas (docs/gui-plano-v1.1.md, C.2): a lupa pelo Ctrl e o arrasto nos dados, o duplo clique que
volta os limites ao automático, as receitas de figura e o teclado da página (Ctrl+D, Delete, Ctrl+Shift+C e V).
Sem tela."""

from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from espera_da_figura import figura_redesenhada  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from sh_analyzer_gui.areas.figuras import edicao_na_pagina as edicao  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados.mapa_da_pagina import Elemento, MapaDoEixo  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402

CTRL = Qt.KeyboardModifier.ControlModifier


def _figura_de_dois():
    f = fig.nova("f", "Figura", vista="v1", id_do_painel="a")
    return fig.acrescentar_painel(f, "b", "v2")


def test_a_lupa_vira_o_inset_do_painel():
    f = _figura_de_dois()
    eixo = MapaDoEixo((100.0, 50.0, 300.0, 250.0), (0.0, 2.0), (-1.0, 1.0), arrasta_x=True, arrasta_y=True)
    e = Elemento("eixo", eixo.caixa, "a", "0", eixo=eixo)
    m = edicao.lupa(f, e, 150.0, 100.0, 200.0, 150.0)  # de 0,5 a 1,0 s e de 0 a 0,5 V
    inset = next(p for p in m.figura.paineis if p.id == "a").inset
    assert inset.limites_x == pytest.approx((0.5, 1.0)) and inset.limites_y == pytest.approx((0.0, 0.5))
    assert inset.ligacoes and m.texto == "Pôr a lupa"
    assert edicao.lupa(f, e, 150.0, 100.0, 150.0, 150.0) is None  # sem largura, nada


def test_duplicar_tirar_e_o_estilo_do_painel():
    f = _figura_de_dois()
    estilo = fig.EstiloDoTraco(cor="#123456", espessura_pt=1.5)
    a = next(p for p in f.paineis if p.id == "a")
    f = fig.trocar_painel(f, replace(a, legenda="fora_dir", limites_x=(0.0, 1.0), tracos=(("t1", estilo),)))
    m = edicao.duplicar_painel(f, "a", "c")
    c = next(p for p in m.figura.paineis if p.id == "c")
    assert (c.vista, c.legenda, c.limites_x, c.tracos) == ("v1", "fora_dir", (0.0, 1.0), (("t1", estilo),))
    assert (c.linha, c.coluna) not in {(p.linha, p.coluna) for p in m.figura.paineis if p.id != "c"}
    copiado = edicao.estilo_do_painel(next(p for p in f.paineis if p.id == "a"))
    colado = edicao.colar_estilo(f, "b", copiado)
    b = next(p for p in colado.figura.paineis if p.id == "b")
    assert b.legenda == "fora_dir" and dict(b.tracos)["t1"] == estilo and b.limites_x is None  # os limites ficam
    sem = edicao.tirar_o_painel(f, "b")
    assert [p.id for p in sem.figura.paineis] == ["a"]


def _mouse(folha, tipo, ponto: QPointF, botoes, mods):
    botao = Qt.MouseButton.LeftButton if tipo != QEvent.Type.MouseMove else Qt.MouseButton.NoButton
    QApplication.sendEvent(folha, QMouseEvent(tipo, ponto, folha.mapToGlobal(ponto), botao, botoes, mods))


def test_a_lupa_pelo_mouse_e_o_duplo_clique(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha, pilha = area.pagina.folha, janela.projeto.pilha
    eixo = next(e for e in folha.elementos if e.tipo == "eixo")
    r = folha.retangulo(eixo)
    de, ate = (
        r.topLeft() + QPointF(0.3 * r.width(), 0.3 * r.height()),
        r.topLeft() + QPointF(0.5 * r.width(), 0.6 * r.height()),
    )
    passos = pilha.index()
    with figura_redesenhada(qtbot, area, ESPERA_MS):
        esquerdo = Qt.MouseButton.LeftButton
        _mouse(folha, QEvent.Type.MouseButtonPress, de, esquerdo, CTRL)
        _mouse(folha, QEvent.Type.MouseMove, (de + ate) / 2, esquerdo, CTRL)
        _mouse(folha, QEvent.Type.MouseMove, ate, esquerdo, CTRL)
        _mouse(folha, QEvent.Type.MouseButtonRelease, ate, Qt.MouseButton.NoButton, CTRL)
    painel = area.figura.paineis[0]
    assert painel.inset is not None and pilha.index() == passos + 1
    x0, x1 = painel.inset.limites_x
    assert eixo.eixo.x[0] < x0 < x1 < eixo.eixo.x[1]
    # O duplo clique nos dados volta os limites ao automático (depois de um zoom).
    area.ampliar_eixo(eixo, *eixo.eixo.caixa[:2], 2.0)
    qtbot.waitUntil(lambda: area.figura.paineis[0].limites_x is not None, timeout=ESPERA_MS)
    folha.automaticoPedido.emit(next(e for e in folha.elementos if e.tipo == "eixo"))
    assert area.figura.paineis[0].limites_x is None


def test_as_receitas_e_o_teclado_da_pagina(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    antes = len(janela.projeto.figuras)
    figura = area.receita_tempo_e_espectro()
    assert figura is not None and len(janela.projeto.figuras) == antes + 1
    tipos = [next(v for v in janela.projeto.vistas if v.id == p.vista).tipo for p in figura.paineis]
    assert tipos == ["tempo", "espectro"] and figura.linhas == 2
    todas = area.receita_das_vistas()
    assert len(todas.paineis) == len([v for v in janela.projeto.vistas if v.tipo in ("tempo", "espectro")])
    # O teclado: Ctrl+D duplica o painel escolhido, Delete o tira; Ctrl+Shift+C e V levam o estilo.
    area.escolher_figura(figura.id)
    area.painel_id = figura.paineis[0].id
    area.duplicar_painel()
    assert len(area.figura.paineis) == 3
    novo = area.painel_id
    area.pagina.folha.escolher_elemento(None)
    area.tirar_o_escolhido()
    assert len(area.figura.paineis) == 2 and novo not in {p.id for p in area.figura.paineis}
    primeiro = area.figura.paineis[0]
    area._mudar(fig.trocar_painel(area.figura, replace(primeiro, legenda="fora_dir")), "a legenda", False)
    area.painel_id = primeiro.id
    area.copiar_estilo()
    area.painel_id = area.figura.paineis[1].id
    area.colar_estilo()
    assert area.figura.paineis[1].legenda == "fora_dir"
    acoes = {a.shortcut().toString() for a in area.pagina.actions()}
    assert {"Ctrl+D", "Ctrl+Shift+C", "Ctrl+Shift+V"} <= acoes


def test_o_menu_rapido_da_curva(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    entrada = next(e for e in area.pagina.folha.elementos if e.tipo == "entrada")
    menu = area.menu_do_elemento(entrada, entrada.painel, None)
    subs = {a.menu().objectName(): a.menu() for a in menu.actions() if a.menu() is not None}
    assert {"curva_cor", "curva_espessura_pt", "curva_tracejado", "curva_marcador"} <= set(subs), subs
    espessura = subs["curva_espessura_pt"]
    next(a for a in espessura.actions() if a.text().startswith("2 ")).trigger()
    estilo = dict(area.figura.paineis[0].tracos)[entrada.chave]
    assert estilo.espessura_pt == 2.0
    menu.close()
