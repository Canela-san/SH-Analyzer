"""O que a janela monta só no primeiro uso (DES-05): as seções da Aquisição e as páginas das Configurações."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from sh_analyzer_gui.partes_da_janela.constantes import AREA_AQUISICAO  # noqa: E402
from test_gui_recortar import janela  # noqa: E402, F401


def test_as_secoes_sao_montadas_no_primeiro_uso(janela, qtbot):  # noqa: F811
    """DES-05: a área abre só com a visão geral; cada seção entra no lugar do esqueleto quando é aberta, e o projeto da
    janela chega à Capturar montada depois."""
    janela.mostrar_area(AREA_AQUISICAO)
    area = janela.aquisicao
    outras = [n for n in area.paginas if n != "visao_geral"]
    assert len(outras) == 6 and not any(area.montada(n) for n in outras)
    posicoes = {n: area.secoes.indexOf(p) for n, p in area.paginas.items()}
    for nome in outras:
        area.mostrar_secao(nome)
        qtbot.waitUntil(lambda n=nome: area.montada(n))
        assert area.secoes.currentWidget() is area.paginas[nome]
    assert {n: area.secoes.indexOf(p) for n, p in area.paginas.items()} == posicoes
    assert area.capturar.projeto is janela.projeto


def test_a_rotina_usa_o_pedido_sem_montar_a_capturar(janela):  # noqa: F811
    area = janela.aquisicao
    assert area.rotinas is area.paginas["rotinas"] and not area.montada("capturar")
    assert area._pedido_atual() == area.capturar.formulario.pedido


def test_as_configuracoes_montam_cada_pagina_ao_mostrar(janela):  # noqa: F811
    dialogo = janela.abrir_configuracoes()
    assert [n for n in dialogo.SECOES if dialogo.montada(n)] == ["aparencia"]
    for i, nome in enumerate(dialogo.SECOES):
        dialogo.mostrar_secao(nome)
        assert dialogo.montada(nome) and dialogo.paginas.currentIndex() == i and dialogo.secao == nome
    assert dialogo.paginas.count() == len(dialogo.SECOES)
    dialogo.close()
