"""A composição livre das Figuras, a prancheta (docs/gui-melhorias.md, 5.5, P3): os painéis em qualquer lugar da
página, cada um na caixa dele; ligar a prancheta deixa cada painel onde está, o Shift+arrasto o move (com as guias) e
pelo canto muda o tamanho dele, e a vista solta fora dos painéis vira um painel ali. Sem tela."""

from dataclasses import replace
from typing import Any

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from sh_analyzer_gui.areas.figuras import edicao_na_pagina as edicao  # noqa: E402
from sh_analyzer_gui.dados import desenho_da_figura as dd  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados.figura import Figura, FiguraInvalida, Painel  # noqa: E402
from sh_analyzer_gui.dados.mapa_da_pagina import mapear  # noqa: E402
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista  # noqa: E402
from test_gui_figuras_no_mouse import _arrastar, _redesenhada  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401

VISTAS = {"v": _vista("v", TENSAO, CORRENTE, sobrepor=True), "t": _vista("t", TENSAO)}


def _livre() -> Figura:
    return Figura(
        "f",
        "Prancheta",
        "ieee_2",
        colunas=2,
        livre=True,
        paineis=(
            Painel("a", 0, 0, vista="v", caixa=(0.08, 0.1, 0.55, 0.7)),
            Painel("b", 0, 1, vista="t", caixa=(0.5, 0.45, 0.4, 0.4)),
        ),
    )  # por cima do outro: o inset grande


def test_o_modelo_guarda_a_prancheta_e_recusa_a_caixa_fora():
    f = _livre()
    assert (
        fig.de_dict(fig.para_dict(f, lambda v: {}), "f", lambda d, o: pytest.fail("a figura não tem vista congelada"))
        == f
    )
    assert "livre" not in fig.para_dict(f.com(livre=False), lambda v: {})
    ruim: Any
    for ruim in ((0.1, 0.1, 0.0, 0.5), (2.0, 0.1, 0.3, 0.3), ("a", 0, 0, 0), (0.1, 0.1, 0.3)):
        with pytest.raises(FiguraInvalida):
            Painel("x", caixa=ruim)
    # Sem caixa, a da célula: dentro dela, com o lugar dos números e dos nomes.
    sem = Figura("g", "G", "ieee_2", colunas=2, livre=True, paineis=(Painel("a", 0, 1, vista="t"),))
    x, y, w, h = fig.caixa_do_painel(sem, sem.paineis[0])
    assert 0.5 < x < x + w < 1.0 and 0.0 < y < y + h < 1.0


def test_o_desenho_poe_cada_painel_na_caixa_dele():
    f = _livre()
    pagina = dd.desenhar(f, VISTAS, Dados(5_000), dpi=80)
    pagina.pixels()
    for p in f.paineis:
        assert p.caixa is not None
        x, y, w, h = p.caixa
        caixas = [ax.get_position() for ax in pagina.grupos[p.id]]
        assert min(c.x0 for c in caixas) == pytest.approx(x, abs=1e-6)
        assert max(c.y1 for c in caixas) == pytest.approx(1 - y, abs=1e-6)
        assert max(c.x1 for c in caixas) - min(c.x0 for c in caixas) == pytest.approx(w, abs=1e-6)
        assert max(c.y1 for c in caixas) - min(c.y0 for c in caixas) == pytest.approx(h, abs=1e-6)
    elementos = pagina.elementos()
    assert not [e for e in elementos if e.tipo.startswith("divisao")]  # na prancheta, sem as divisões
    assert pagina.celulas and mapear  # o mapa é o de sempre


def test_ligar_mover_esticar_e_soltar_uma_vista():
    grade = Figura(
        "f", "Grade", "ieee_2", colunas=2, paineis=(Painel("a", 0, 0, vista="v"), Painel("b", 0, 1, vista="t"))
    )
    m = edicao.para_a_prancheta(grade, {"a": (0.1, 0.1, 0.35, 0.7)})
    assert m.figura.livre and m.figura.paineis[0].caixa == (0.1, 0.1, 0.35, 0.7)
    assert m.figura.paineis[1].caixa == fig.caixa_da_celula(grade, grade.paineis[1])  # o que faltou: a célula
    f = m.figura
    assert f is not None
    movida = edicao.mover_na_prancheta(f, "a", 0.05, -0.02, "levar").figura
    assert movida.paineis[0].caixa == pytest.approx((0.15, 0.08, 0.35, 0.7))
    esticada = edicao.mover_na_prancheta(f, "a", 0.1, -0.9, "esticar").figura
    assert esticada.paineis[0].caixa == pytest.approx((0.1, 0.1, 0.45, fig.CAIXA_MINIMA))
    assert edicao.mover_na_prancheta(f, "a", 0.0, 0.0, "levar") is None
    # A vista solta: num painel, troca a dele; fora, um painel novo centrado no ponto (a página não cresce).
    trocada = edicao.soltar_vista_na_prancheta(f, "t", 0.2, 0.3, "novo").figura
    assert trocada.paineis[0].vista == "t" and len(trocada.paineis) == 2
    sem_lugar = replace(
        f,
        paineis=(replace(f.paineis[0], caixa=(0.0, 0.0, 0.3, 0.3)), replace(f.paineis[1], caixa=(0.0, 0.4, 0.3, 0.3))),
    )
    nova = edicao.soltar_vista_na_prancheta(sem_lugar, "v", 0.7, 0.5, "novo").figura
    novo = next(p for p in nova.paineis if p.id == "novo")
    assert novo.caixa == pytest.approx((0.5, 0.325, 0.4, 0.35)) and nova.altura_mm == f.altura_mm
    assert nova is not None
    assert not edicao.para_a_grade(nova).figura.livre


def test_a_prancheta_na_area(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    folha, pilha = area.pagina.folha, janela.projeto.pilha
    antes = area.areas_dos_dados()
    (id_,) = antes
    # Ligar a prancheta deixa o painel onde estava (a área dos dados é a mesma).
    _redesenhada(qtbot, area, lambda: area.propriedades.prancheta.setChecked(True))
    assert area.figura.livre and folha.prancheta and not folha.vazias
    assert area.figura.paineis[0].caixa == pytest.approx(antes[id_], abs=2e-3)
    assert area.areas_dos_dados()[id_] == pytest.approx(antes[id_], abs=4e-3)
    assert not area.propriedades.vao.isEnabled()
    # O Shift+arrasto move o painel (com o Alt, sem as guias)...
    centro = folha.area_dos_dados(id_).center()
    passos = pilha.index()
    _redesenhada(
        qtbot,
        area,
        lambda: _arrastar(
            folha,
            centro,
            centro + QPointF(-30, 20),
            mods=Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier,
        ),
    )
    x, y, w, h = area.figura.paineis[0].caixa
    assert x == pytest.approx(antes[id_][0] - 30 / folha.width(), abs=2e-3)
    assert y == pytest.approx(antes[id_][1] + 20 / folha.height(), abs=2e-3) and pilha.index() == passos + 1
    # ... e pelo canto muda o tamanho.
    canto = folha.area_dos_dados(id_).bottomRight() - QPointF(1, 1)
    _redesenhada(
        qtbot,
        area,
        lambda: _arrastar(
            folha,
            canto,
            canto + QPointF(-40, -25),
            mods=Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.AltModifier,
        ),
    )
    assert area.figura.paineis[0].caixa[2] == pytest.approx(w - 40 / folha.width(), abs=2e-3)
    assert area.figura.paineis[0].caixa[3] == pytest.approx(h - 25 / folha.height(), abs=2e-3)
    # As guias: perto do meio da página, ele gruda.
    area_agora = folha.area_dos_dados(id_)
    d, (guias_x, _guias_y) = folha._grudar_o_painel(
        id_, "levar", QPointF(folha.width() / 2 - area_agora.center().x() + 3, 0)
    )
    assert guias_x == [folha.width() / 2] and d.x() == pytest.approx(folha.width() / 2 - area_agora.center().x())
    # Desfazer volta à grade, passo a passo.
    for _ in range(3):
        _redesenhada(qtbot, area, pilha.undo)
    assert not area.figura.livre and not folha.prancheta and not area.propriedades.prancheta.isChecked()
