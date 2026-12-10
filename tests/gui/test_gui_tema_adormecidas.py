"""A troca de tema sem as páginas escondidas (``tema/adormecidas.py``; docs/gui-melhorias.md, seção 7): as áreas e as
seções que ninguém está vendo ficam de fora da troca e, ao aparecer, ficam iguais às que trocaram pelo caminho de
sempre (as cores da paleta, a fonte e o fundo de cada widget). Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE, AREA_AQUISICAO, AREA_FIGURAS  # noqa: E402
from sh_analyzer_gui.tema.adormecidas import POLIDO  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402
from test_gui_configuracoes import app, janela  # noqa: E402,F401

PAPEIS = (
    QPalette.ColorRole.Window,
    QPalette.ColorRole.WindowText,
    QPalette.ColorRole.Base,
    QPalette.ColorRole.Text,
    QPalette.ColorRole.Button,
    QPalette.ColorRole.ButtonText,
    QPalette.ColorRole.Highlight,
)


def _widgets(raiz: QWidget) -> list[QWidget]:
    return [raiz, *raiz.findChildren(QWidget)]


def _retrato(raiz: QWidget) -> list[tuple]:
    """O que o estilo decide em cada widget: as cores da paleta, a fonte, o tamanho pedido (as margens e as bordas do
    QSS) e se está polido."""
    return [
        (
            type(w).__name__,
            w.objectName(),
            tuple(w.palette().color(p).name() for p in PAPEIS),
            w.font().pointSizeF(),
            w.font().weight(),
            w.sizeHint().toTuple(),
            w.isHidden(),
            w.testAttribute(POLIDO),
        )
        for w in _widgets(raiz)
    ]


def _retrato_assentado(pagina, qtbot):
    """O retrato depois de os leiautes pararem de mudar (numa máquina ocupada, 50 ms não bastam)."""
    retratos = [_retrato(pagina)]

    def parou() -> bool:
        qtbot.wait(50)
        retratos.append(_retrato(pagina))
        return retratos[-1] == retratos[-2]

    qtbot.waitUntil(parou, timeout=10_000)
    return retratos[-1]


def test_as_areas_escondidas_ficam_de_fora_e_acordam_no_tema_novo(janela, qtbot):  # noqa: F811
    figuras, aquisicao = janela.figuras, janela.aquisicao  # montadas, e escondidas atrás da Análise
    capturar = aquisicao.capturar  # e uma seção já visitada, escondida dentro da área escondida
    adormecidas = aparencia().adormecidas
    janela.mostrar_area(AREA_ANALISE)
    qtbot.wait(50)  # os pedidos de polir de quem acabou de nascer (no aplicativo, a área já está montada)
    escuro = aparencia().tema.escuro
    aparencia().alternar()
    assert aparencia().tema.escuro != escuro
    assert adormecidas.esperando(figuras) and adormecidas.esperando(aquisicao)
    assert not any(w.testAttribute(POLIDO) for w in _widgets(figuras))  # o Qt não as repoliu
    assert janela.estudio.isVisible() and not adormecidas.esperando(janela.estudio)
    # A primeira visita repole as Figuras no tema novo; a referência é a troca de sempre, com elas à frente.
    janela.mostrar_area(AREA_FIGURAS)
    assert not adormecidas.esperando(figuras)
    acordada = _retrato_assentado(figuras, qtbot)
    assert all(polido for *_resto, polido in acordada)
    aparencia().alternar()
    aparencia().alternar()
    assert _retrato_assentado(figuras, qtbot) == acordada
    # A Aquisição e uma seção dela que esperava (a pilha das seções também é acompanhada).
    janela.mostrar_area(AREA_ANALISE)
    aparencia().alternar()
    janela.mostrar_area(AREA_AQUISICAO)
    aquisicao.mostrar_secao("capturar")
    acordada = _retrato_assentado(capturar, qtbot)
    aparencia().alternar()
    aparencia().alternar()
    assert _retrato_assentado(capturar, qtbot) == acordada


def test_a_densidade_tambem_acorda_a_pagina(janela, qtbot):  # noqa: F811
    figuras = janela.figuras
    janela.mostrar_area(AREA_ANALISE)
    qtbot.wait(50)
    aparencia().definir_densidade("compacta")
    try:
        janela.mostrar_area(AREA_FIGURAS)
        acordada = _retrato_assentado(figuras, qtbot)
        aparencia().alternar()
        aparencia().alternar()
        assert _retrato_assentado(figuras, qtbot) == acordada
    finally:
        aparencia().definir_densidade("confortavel")
