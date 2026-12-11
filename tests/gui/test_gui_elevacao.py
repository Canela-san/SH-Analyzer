"""A elevação (``tema/elevacao.py``, VIS-09): a sombra em nove partes acompanha o que flutua, sem efeito gráfico."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QFrame, QWidget  # noqa: E402
from sh_analyzer_gui.componentes.toast import Toast  # noqa: E402
from sh_analyzer_gui.tema.elevacao import DESCIDA, MARGEM, Sombra, imagem_da_sombra, pintar_sombra  # noqa: E402


@pytest.fixture
def base(qtbot):
    b = QWidget()
    qtbot.addWidget(b)
    b.resize(600, 400)
    b.show()
    return b


def _alfa(area: QRect, raio: int = 8, forca: float = 0.5):
    mapa = QPixmap(area.size())
    mapa.fill(Qt.GlobalColor.transparent)
    p = QPainter(mapa)
    pintar_sombra(p, area, raio, forca)
    p.end()
    imagem = mapa.toImage()
    return lambda x, y: imagem.pixelColor(x, y).alpha()


def test_a_sombra_em_nove_partes(qapp):
    """Forte encostada no widget, nula na borda da margem, simétrica dos lados, mais embaixo do que em cima, e a mesma
    ao longo de um lado, do tamanho que for."""
    largura, altura = 300 + 2 * MARGEM, 120 + 2 * MARGEM
    alfa = _alfa(QRect(0, 0, largura, altura))
    meio_x, meio_y, base_do_alvo = largura // 2, altura // 2, altura - MARGEM
    assert alfa(MARGEM - 1, meio_y) > 100 > alfa(MARGEM - 8, meio_y) > alfa(MARGEM - 14, meio_y) >= 0
    assert alfa(0, meio_y) == alfa(0, 0) == 0
    assert alfa(MARGEM - 5, meio_y) == alfa(largura - MARGEM + 4, meio_y) == alfa(MARGEM - 5, meio_y + 10)
    assert alfa(meio_x, base_do_alvo + 6) > alfa(meio_x, MARGEM - 7)  # a luz vem de cima
    assert alfa(meio_x, base_do_alvo + MARGEM - 1) <= 2 and alfa(meio_x, meio_y) == 0  # o meio não é pintado
    assert imagem_da_sombra(8, 0.5, 1.0) is imagem_da_sombra(8, 0.5, 1.0)
    assert imagem_da_sombra(8, 0.5, 1.5).width() == round((2 * (MARGEM + 8 + DESCIDA) + 1) * 1.5)
    assert _alfa(QRect(0, 0, 2 * MARGEM + 10, 2 * MARGEM + 10))(MARGEM - 2, MARGEM + 5) > 50  # menor que os cantos


def test_a_sombra_acompanha_o_elevado(base):
    alvo = QFrame(base)
    alvo.setGeometry(100, 80, 200, 60)
    sombra = Sombra(alvo)
    assert not sombra.isVisible()
    alvo.show()
    folga = (-MARGEM, -MARGEM, MARGEM, MARGEM)
    assert sombra.isVisible() and sombra.geometry() == alvo.geometry().adjusted(*folga)
    alvo.setGeometry(50, 40, 250, 90)
    assert sombra.geometry() == alvo.geometry().adjusted(*folga)
    outro = QFrame(base)
    outro.setGeometry(0, 0, 600, 400)
    outro.show()
    alvo.raise_()  # ela vai junto, por baixo dele e por cima do outro
    filhos = [w for w in base.children() if w in (sombra, alvo, outro)]
    assert filhos == [outro, sombra, alvo]
    assert base.childAt(QPoint(45, 60)) is outro  # o clique atravessa a sombra
    assert alvo.graphicsEffect() is None
    alvo.hide()
    assert not sombra.isVisible()


def test_a_de_um_popup_e_pintada_na_janela_que_ele_cobre(base, qtbot):
    popup = QFrame(base, Qt.WindowType.Popup)
    popup.resize(120, 80)
    sombra = Sombra(popup, 12)
    popup.move(base.mapToGlobal(QPoint(200, 150)))
    popup.show()
    assert sombra.parentWidget() is base and sombra.isVisible()
    assert sombra.geometry() == QRect(200, 150, 120, 80).adjusted(-MARGEM, -MARGEM, MARGEM, MARGEM)
    popup.hide()
    assert not sombra.isVisible()


def test_a_sombra_do_toast_some_com_ele(base, qtbot):
    toast = Toast.mostrar(base, "pronto", duracao_ms=10)
    sombra = toast.sombra
    toast._opacidade.setOpacity(0.5)
    assert sombra.opacidade == pytest.approx(0.5)
    with qtbot.waitSignal(sombra.destroyed, timeout=3000):
        toast.esconder()
