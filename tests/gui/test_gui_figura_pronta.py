"""A figura nova já publicável (docs/plan-v1.5.md, FIG-07), pela janela: três ciclos e o espectro de Welch num passo de
desfazer, com o espectro que já existe reaproveitado. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from sh_analyzer_gui.janela import AREA_FIGURAS  # noqa: E402
from test_gui_jornada_estilo import janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402
from test_gui_visual import _exemplo  # noqa: E402


def test_a_figura_nova_mostra_tres_ciclos_e_o_espectro(janela, qtbot):  # noqa: F811
    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    tempo = janela.vista_ativa()
    qtbot.waitUntil(lambda: janela.area.janela_da_vista(tempo) is not None, timeout=ESPERA_MS)
    janela.mostrar_area(AREA_FIGURAS)
    area, passos = janela.figuras, janela.projeto.pilha.index()
    figura = area.nova_figura()
    a, b = figura.paineis
    assert (a.titulo, b.titulo) == ("Forma de onda", "Espectro (Welch)")
    inicio, fim = janela.area.janela_da_vista(tempo)
    if fim - inicio > 0.05:
        assert a.limites_x == pytest.approx((inicio, inicio + 0.05))  # 60 Hz
    else:  # o exemplo é mais curto que três ciclos: fica o que a vista mostra
        assert a.limites_x is None
    espectro = next(v for v in janela.projeto.vistas if v.id == b.vista)
    assert espectro.opcoes.metodo == "welch" and espectro.opcoes.vista_de_tempo == tempo.id
    assert area.vista_ativa() is tempo and janela.projeto.pilha.index() == passos + 1
    # Com o espectro à frente, a mesma figura.
    janela.area.ativar_vista(espectro)
    do_espectro = area.nova_figura()
    assert [p.vista for p in do_espectro.paineis] == [tempo.id, espectro.id]
    janela.projeto.pilha.undo()
    # Outra figura usa o mesmo espectro; desfazer a primeira leva o que nasceu com ela.
    outra = area.nova_figura("slide")
    assert outra.paineis[1].vista == espectro.id and outra.colunas == 2
    janela.projeto.pilha.undo()
    janela.projeto.pilha.undo()
    assert not janela.projeto.figuras and [v.id for v in janela.projeto.vistas] == [tempo.id]
