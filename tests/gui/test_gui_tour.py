"""O tour do primeiro uso (docs/master-plan.md, UX-02): a jornada que percorre as cinco marcas."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    from sh_analyzer_gui.janela import JanelaPrincipal
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1280, 800)
    j.show()
    qtbot.waitExposed(j)
    yield j
    aparencia(qapp).aplicar("escuro")
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _buraco_em(tour, widget) -> bool:
    """O buraco do véu contém ``widget`` inteiro, e o véu não cobre o meio dele (a máscara deixa o clique passar)."""
    from PySide6.QtCore import QPoint, QRect
    r = QRect(widget.mapTo(tour.janela, QPoint(0, 0)), widget.size()).intersected(tour.janela.rect())
    return tour.veu.buraco.contains(r) and not tour.veu.mask().contains(r.center())


def test_a_jornada_percorre_as_cinco_marcas(janela, qtbot):
    from PySide6.QtWidgets import QWidget
    from sh_analyzer_gui.componentes.tour import tour_visto
    from sh_analyzer_gui.janela import AREA_ANALISE

    leitor = janela.abrir_ajuda()                        # o tour se reabre pela Ajuda
    assert leitor.botao_tour.isVisible()
    leitor.botao_tour.click()
    tour = janela.tour
    assert tour.ativo and not leitor.isVisible() and janela.area_atual == AREA_ANALISE
    assert tour.veu.isVisible() and tour.cartao.isVisible()
    assert tour.cartao.contador.text() == "1 de 5" and tour.etapa.id == "abrir"
    assert _buraco_em(tour, janela.findChild(QWidget, "botao_exemplo_central"))
    assert tour.veu.mask().contains(tour.veu.rect().topLeft())          # fora do buraco, o véu segura o clique
    assert not tour.cartao.geometry().intersects(tour.veu.buraco)       # o cartão não cobre o alvo

    tour.cartao.fazer.click()                            # "Abrir o exemplo": a etapa anda sozinha quando ele abre
    qtbot.waitUntil(lambda: tour.etapa is not None and tour.etapa.id == "plotar", timeout=20_000)
    fonte = janela.projeto.fontes[0]
    qtbot.waitUntil(lambda: fonte.integridade == "confere", timeout=20_000)
    assert tour.cartao.contador.text() == "2 de 5" and _buraco_em(tour, janela.painel_projeto.arvore)

    tour.cartao.fazer.click()                            # plota a tensão
    qtbot.waitUntil(lambda: tour.etapa.id == "espectro", timeout=5000)
    tour.cartao.fazer.click()                            # Ctrl+E
    qtbot.waitUntil(lambda: tour.etapa.id == "medir", timeout=5000)
    qtbot.waitUntil(lambda: not tour.veu.buraco.isNull(), timeout=2000)
    assert tour.cartao.contador.text() == "4 de 5"
    tour.cartao.fazer.click()                            # liga os cursores na vista do tempo
    qtbot.waitUntil(lambda: tour.etapa.id == "exportar", timeout=5000)
    qtbot.waitUntil(lambda: _buraco_em(tour, janela.botao_exportar_dados), timeout=2000)
    assert tour.cartao.proximo.text() == "Concluir" and not tour.cartao.pular.isVisible()

    finais = []
    tour.terminou.connect(finais.append)
    tour.cartao.proximo.click()
    assert finais == [True] and not tour.ativo and not tour.veu.isVisible() and not tour.cartao.isVisible()
    assert tour_visto()


def test_o_tour_se_pula_com_esc_e_o_veu_nao_repinta_parado(janela, qtbot, monkeypatch):
    from PySide6.QtCore import Qt
    from sh_analyzer_gui.componentes import tour as modulo
    from sh_analyzer_gui.componentes.tour import tour_visto

    # O véu só se redesenha por conta própria quando o buraco muda (a máscara): parado, o relógio confere e não mexe
    # nele. O que ele ainda pinta é a composição por cima de um widget de baixo que se repintou (um retângulo cheio).
    mascaras = []
    original = modulo.VeuDoTour.setMask
    monkeypatch.setattr(modulo.VeuDoTour, "setMask", lambda self, r: (mascaras.append(r), original(self, r)))
    janela.acoes["tour"].trigger()                       # pela paleta (a ação)
    tour = janela.tour
    assert tour.ativo and len(mascaras) == 1
    qtbot.wait(150)
    antes = len(mascaras)
    qtbot.wait(2 * modulo.INTERVALO_MS + 100)            # o relógio confere duas vezes, sem mudança
    assert len(mascaras) == antes                        # o véu é estático: nada de redesenhar a cada quadro
    finais = []
    tour.terminou.connect(finais.append)
    qtbot.keyClick(janela, Qt.Key.Key_Escape)
    assert finais == [False] and not tour.ativo and tour_visto()


def test_o_cartao_dos_primeiros_passos_oferece_o_tour(janela, qtbot):
    janela.primeiros_passos.mostrar()
    qtbot.waitUntil(lambda: janela.primeiros_passos.isVisible(), timeout=2000)
    janela.primeiros_passos.botao_tour.click()
    assert janela.tour.ativo
    janela.tour.encerrar(False)
