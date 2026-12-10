"""O botão "Editar os dados" do gráfico do tempo (DAD-01): selecionar o trecho arrastando, acertar os dois tempos, recortar
sem perguntas e voltar com o Desfazer."""

import hashlib

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from sh_analyzer_gui.areas.analise import recortar as rec  # noqa: E402
from sh_analyzer_gui.dados.cadeia import Cadeia, Filtro  # noqa: E402
from sh_analyzer_gui.modelo.comandos import MudarTracos  # noqa: E402
from sh_analyzer_gui.tema import movimento  # noqa: E402
from supraharmonicos import api  # noqa: E402
from test_gui_recortar import ESPERA_MS, TAXA, N, abrir, janela  # noqa: E402, F401


@pytest.fixture(autouse=True)
def sem_animacao(monkeypatch):
    monkeypatch.setattr(movimento, "sem_animacao", lambda: True)


def arrastar(widget, de: float, para: float) -> None:
    """Arrasta na primeira faixa de um instante a outro, em passos (o pyqtgraph precisa deles)."""
    caixa, tela = widget._faixa_principal().getViewBox(), widget.grafico.viewport()
    y = caixa.viewRect().center().y()

    def ponto(x: float) -> QPoint:
        from pyqtgraph import Point

        return widget.grafico.mapFromScene(caixa.mapViewToScene(Point(x, y)))

    inicio, fim = ponto(de), ponto(para)
    QTest.mouseMove(tela, inicio)
    QTest.mousePress(tela, Qt.MouseButton.LeftButton, pos=inicio)
    for k in range(1, 11):
        onde = inicio + (fim - inicio) * k / 10
        evento_de_arrasto(tela, onde)
    QTest.mouseRelease(tela, Qt.MouseButton.LeftButton, pos=fim)


def evento_de_arrasto(tela, onde: QPoint) -> None:
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    QTest.qWait(8)  # o pyqtgraph junta os movimentos mais próximos que isso
    evento = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(onde),
        QPointF(tela.mapToGlobal(onde)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(tela, evento)


def esperar_o_recorte(janela, qtbot, antes: int) -> None:  # noqa: F811
    qtbot.waitUntil(lambda: janela.projeto.pilha.count() > antes, timeout=ESPERA_MS)


def test_selecionar_no_grafico_recortar_e_desfazer(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    resumo = hashlib.sha256(fonte.caminho.read_bytes()).hexdigest()
    janela_de_antes = w.janela_de_tempo()
    barra, selecao = w.edicao.barra, w.edicao.selecao
    assert not barra.isVisible()
    w.acao_editar.trigger()
    assert barra.isVisible() and w.acao_editar.isChecked()
    a, b = selecao.trecho  # começa dentro da janela, com as duas bordas à vista
    assert janela_de_antes[0] < a < b < janela_de_antes[1] + 1e-9

    # Arrastar no gráfico desenha um trecho novo, sem andar com a janela; do fim para o começo também vale.
    arrastar(w, 0.35, 0.15)
    a, b = selecao.trecho
    assert a == pytest.approx(0.15, abs=0.003) and b == pytest.approx(0.35, abs=0.003)
    assert w.janela_de_tempo() == janela_de_antes
    # O tempo de cada lado se digita, e a seleção acompanha em todas as faixas.
    barra.de.setText("100 ms")
    barra.de.editingFinished.emit()
    barra.ate.setText("0,3")
    barra.ate.editingFinished.emit()
    assert selecao.trecho == (pytest.approx(0.1), pytest.approx(0.3))
    assert all([x.value() for x in par] == pytest.approx([0.1, 0.3]) for par in selecao._bordas)
    assert len(selecao._bordas) == len(w.faixas)
    assert barra.resumo.text().startswith("200 ms") and "kB" in barra.resumo.text().replace("KB", "kB").replace(
        "KiB", "kB"
    )

    antes = janela.projeto.pilha.count()
    qtbot.mouseClick(barra.recortar, Qt.MouseButton.LeftButton)
    assert not barra.isVisible() and not w.acao_editar.isChecked() and selecao.trecho is None
    assert janela.area.dialogo_de_recortar is None  # nenhuma pergunta
    esperar_o_recorte(janela, qtbot, antes)
    (nova,) = janela.projeto.fontes
    # Já desenhada no mesmo passo em que entrou: sem esperar pirâmide nenhuma.
    assert len(w.itens) == 2 and all(i.dados[0].n_amostras == 40_000 for i in w.itens.values())
    assert w.janela_de_tempo() == (pytest.approx(0.0), pytest.approx(0.2))
    np.testing.assert_array_equal(
        nova.canais[0].amostras, api.abrir_captura(fonte.caminho).canais[0].amostras[20_000:60_000]
    )
    assert hashlib.sha256(fonte.caminho.read_bytes()).hexdigest() == resumo

    janela.projeto.pilha.undo()  # o resto volta a aparecer, na janela de antes da edição
    assert janela.projeto.fontes == (fonte,) and w.janela_de_tempo() == pytest.approx(janela_de_antes)
    janela.projeto.pilha.redo()
    assert w.janela_de_tempo() == (pytest.approx(0.0), pytest.approx(0.2))


def test_o_traco_filtrado_entra_ja_transformado(janela, qtbot, tmp_path):  # noqa: F811
    (_fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "a.bin", canais=(0,))
    (traco,) = vista.tracos
    janela.projeto.pilha.push(MudarTracos([traco], cadeia=Cadeia((Filtro("passa_altas", (1000.0,), 4),))))
    servico = janela.materializacoes
    qtbot.waitUntil(lambda: servico.estado_de(traco) is not None and servico.estado_de(traco).pronta is not None)
    vazios = []
    janela.projeto.tempoAndou.connect(lambda *_a: vazios.append(servico.estado_de(traco).pronta is None))
    w.editar_os_dados()
    w.edicao.selecao.definir(0.1, 0.3)
    antes = janela.projeto.pilha.count()
    w.edicao.recortar()
    esperar_o_recorte(janela, qtbot, antes)
    assert vazios == [False] and w.itens[traco].dados[0].n_amostras == 40_000


def test_duas_capturas_se_recortam_juntas_num_passo_so(janela, qtbot, tmp_path):  # noqa: F811
    (a, b), vista, w = abrir(janela, qtbot, tmp_path / "d", "a.bin", "b.bin", canais=(0,))
    antes = w.janela_de_tempo()
    n = janela.projeto.pilha.count()
    w.editar_os_dados()
    w.edicao.selecao.definir(0.1, 0.2)
    w.edicao.recortar()
    esperar_o_recorte(janela, qtbot, n)
    assert janela.projeto.pilha.count() == n + 1
    assert [len(f.canais[0].amostras) for f in janela.projeto.fontes] == [20_000, 20_000]
    # O eixo do tempo é o das duas: cada uma fica no lugar dela.
    assert [t.receita.deslocamento_s for t in vista.tracos] == pytest.approx([0.1, 0.1])
    assert w.janela_de_tempo() == pytest.approx((0.1, 0.2))
    janela.projeto.pilha.undo()
    assert janela.projeto.fontes == (a, b) and w.janela_de_tempo() == pytest.approx(antes)


def test_a_hora_do_relogio_da_placa(janela, qtbot, tmp_path, monkeypatch):  # noqa: F811
    from datetime import datetime

    inicio = datetime(2026, 12, 10, 14, 30, 0).astimezone()
    monkeypatch.setattr(rec.api, "instante_da_primeira_amostra", lambda _c: inicio)
    _f, _v, w = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    w.editar_os_dados()
    barra = w.edicao.barra
    barra.de.setText("14:30:00,1")
    barra.de.editingFinished.emit()
    barra.ate.setText("14:30:00,25")
    barra.ate.editingFinished.emit()
    assert w.edicao.selecao.trecho == (pytest.approx(0.1), pytest.approx(0.25))
    assert "14:30:00,1 – 14:30:00,2" in barra.resumo.text() and "14:30:00,100000" in barra.de.toolTip()


def test_esc_fecha_e_a_anotacao_e_a_edicao_nao_ficam_juntas(janela, qtbot, tmp_path):  # noqa: F811
    _f, _v, w = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    w.editar_os_dados()
    caixas = [f.getViewBox() for f in w.faixas.values()]
    assert all(c.selecionando for c in caixas)
    w._esc()
    assert not w.edicao.aberta and not w.acao_editar.isChecked() and not any(c.selecionando for c in caixas)
    w.editar_os_dados()
    w.acao_anotar.trigger()
    assert not w.edicao.aberta and w.barra_de_anotacao.isVisible()
    w.acao_editar.trigger()
    assert w.edicao.aberta and not w.barra_de_anotacao.isVisible()


def test_o_mais_abre_o_dialogo_com_o_trecho_do_grafico(janela, qtbot, tmp_path):  # noqa: F811
    _f, _v, w = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    w.editar_os_dados()
    w.edicao.selecao.definir(0.1, 0.2)
    qtbot.mouseClick(w.edicao.barra.mais, Qt.MouseButton.LeftButton)
    dialogo = janela.area.dialogo_de_recortar
    assert (dialogo.de.valor, dialogo.ate.valor) == (pytest.approx(0.1), pytest.approx(0.2))
    dialogo.reject()
    assert w.edicao.aberta


def test_a_gravacao_que_falha_devolve_a_janela(janela, qtbot, tmp_path, monkeypatch):  # noqa: F811
    (fonte,), _v, w = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    antes = w.janela_de_tempo()

    def falhar(*_a, **_k):
        raise api.ErroSHAN("sem espaço")

    monkeypatch.setattr(rec.api, "recortar_captura", falhar)
    w.editar_os_dados()
    w.edicao.selecao.definir(0.1, 0.2)
    w.edicao.recortar()
    assert w.janela_de_tempo() == pytest.approx((0.1, 0.2))
    qtbot.waitUntil(lambda: w.janela_de_tempo() == pytest.approx(antes), timeout=ESPERA_MS)
    assert janela.projeto.fontes == (fonte,) and N == len(fonte.canais[0].amostras) and TAXA
