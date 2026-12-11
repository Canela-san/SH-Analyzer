"""Os componentes da interface (``sh_analyzer_gui.componentes``) e a galeria, sem tela (pytest-qt)."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.componentes import toast as toast_mod  # noqa: E402
from sh_analyzer_gui.componentes.basicos import (  # noqa: E402
    Botao,
    CampoComUnidade,
    CartaoDeMedida,
    Interruptor,
    Segmentado,
)
from sh_analyzer_gui.componentes.chip import ChipDeTraco  # noqa: E402
from sh_analyzer_gui.galeria import Galeria  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia, gerar_qss  # noqa: E402
from sh_analyzer_gui.tema.tokens import TEMAS  # noqa: E402


@pytest.fixture
def app(qapp):
    criar_aplicacao([], tema="escuro")
    yield qapp
    aparencia(qapp).aplicar("escuro")


def test_botao_variantes(app, qtbot):
    for variante in ("primario", "secundario", "fantasma", "perigo"):
        b = Botao("ok", variante, "play")
        qtbot.addWidget(b)
        assert not b.icon().isNull()
        assert b.property("variante") == (None if variante == "secundario" else variante)
    with pytest.raises(ValueError):
        Botao("x", "roxo")


def test_campo_aceita_prefixo_e_recusa_o_que_nao_e_numero(app, qtbot):
    campo = CampoComUnidade("Hz", 1000, minimo=1, maximo=500_000)
    qtbot.addWidget(campo)
    assert campo.text() == "1 kHz"
    with qtbot.waitSignal(campo.valorMudou) as sinal:
        campo.setText("2,5k")
        campo.editingFinished.emit()
    assert sinal.args == [2500.0] and campo.valor == 2500 and campo.text() == "2,5 kHz"
    campo.setText("abc")
    campo.editingFinished.emit()
    assert campo.property("invalido") is True and campo.valor == 2500
    campo.setText("1 MHz")  # fora da faixa
    campo.editingFinished.emit()
    assert campo.property("invalido") is True and "fora da faixa" in campo.toolTip()
    campo.definir_valor(400_000)
    assert campo.property("invalido") is False and campo.text() == "400 kHz"


def test_segmentado(app, qtbot):
    s = Segmentado(["FFT", "Welch", "IEC"], 1)
    qtbot.addWidget(s)
    assert s.escolhida == 1
    with qtbot.waitSignal(s.escolhaMudou) as sinal:
        s._grupo.button(2).click()
    assert sinal.args == [2] and s.escolhida == 2
    s.escolher(0)
    assert s.escolhida == 0
    with pytest.raises(ValueError):
        Segmentado([])
    # Com outro nome, o desenho de segmentado continua (o estilo vem da propriedade, não do nome).
    s.setObjectName("contraste")
    assert s.property("segmentado") and 'QWidget[segmentado="true"]' in gerar_qss(TEMAS["escuro"])


def test_interruptor(app, qtbot):
    i = Interruptor()
    qtbot.addWidget(i)
    i.resize(i.sizeHint())
    with qtbot.waitSignal(i.toggled) as sinal:
        qtbot.mouseClick(i, Qt.MouseButton.LeftButton, pos=i.rect().center())
    assert sinal.args == [True] and i.isChecked()
    assert not i.grab().toImage().isNull()


def test_chip_de_traco(app, qtbot):
    chip = ChipDeTraco("V_A", 0, "")
    qtbot.addWidget(chip)
    largura = chip.sizeHint().width()
    chip.definir(resumo="sonda · −DC", progresso=1.7)
    assert chip.sizeHint().width() > largura and chip.progresso == 1.0
    chip.definir(progresso=None)
    assert chip.progresso is None
    with qtbot.waitSignal(chip.clicado):
        qtbot.mouseClick(chip, Qt.MouseButton.LeftButton)
    assert chip.cor.name() == TEMAS["escuro"].tracos[0]
    aparencia().aplicar("claro")  # a posição na paleta segue o tema: o mesmo matiz, outro tom
    assert chip.cor.name() == TEMAS["claro"].tracos[0]
    assert ChipDeTraco("x", "#123456").cor.name() == "#123456"
    chip.grab()  # pinta sem erro nos dois estados
    chip.definir(selecionado=True, visivel=False, progresso=0.5)
    chip.grab()


def test_cartao_de_medida(app, qtbot):
    c = CartaoDeMedida("RMS", 98.73, "V")
    qtbot.addWidget(c)
    assert c.texto == "98,73 V"
    c.definir(0.0012)
    assert c.texto == "1,2 mV"
    c.definir(float("nan"))
    assert c.texto == "—"


def test_toast_aparece_e_some(app, qtbot, monkeypatch):
    from PySide6.QtWidgets import QWidget

    pai = QWidget()
    pai.resize(400, 300)
    qtbot.addWidget(pai)
    pai.show()
    t = toast_mod.Toast.mostrar(pai, "Figura exportada", "sucesso", duracao_ms=50)
    assert t.isVisible() and t.parent() is pai and t.y() > 200
    qtbot.waitUntil(lambda: not pai.findChildren(toast_mod.Toast), timeout=2000)
    monkeypatch.setattr(aparencia(), "movimento", "reduzido")  # a configuração "reduzir movimento"
    t = toast_mod.Toast.mostrar(pai, "sem animação", "aviso", duracao_ms=20)
    assert t._opacidade.opacity() == 1.0  # já inteiro, sem a animação de entrada
    qtbot.waitUntil(lambda: not pai.findChildren(toast_mod.Toast), timeout=1000)
    with pytest.raises(ValueError):
        toast_mod.Toast(pai, "x", "roxo")


def _toasts(pai):
    return [t for t in pai.findChildren(toast_mod.Toast) if not t.saindo]


def test_os_toasts_se_empilham_sem_se_sobrepor(app, qtbot):
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QWidget

    pai = QWidget()
    pai.resize(700, 500)
    qtbot.addWidget(pai)
    pai.show()
    tres = [toast_mod.Toast.mostrar(pai, texto) for texto in ("um", "dois, maior", "três " * 60)]
    caixas = [t.geometry() for t in tres]
    assert not any(a.intersects(b) for i, a in enumerate(caixas) for b in caixas[i + 1 :])
    assert caixas[0].bottom() < caixas[1].top() and caixas[1].bottom() < caixas[2].top()  # o novo entra embaixo
    assert all(pai.rect().contains(c) for c in caixas) and tres[2].height() > tres[0].height()  # o longo quebra a linha
    # A janela muda de tamanho: eles ficam embaixo, no meio.
    pai.resize(900, 640)
    assert tres[2].geometry().bottom() == 640 - toast_mod.MARGEM_INFERIOR - 1
    assert abs(tres[0].geometry().center().x() - 450) <= 1
    # O do meio sai, e o de cima desce para o lugar dele.
    y = tres[1].y()
    tres[1].esconder()
    assert tres[0].geometry().bottom() == y + tres[1].height() - 1
    # Além do máximo, o mais antigo sai.
    for k in range(toast_mod.MAXIMO):
        toast_mod.Toast.mostrar(pai, f"mais {k}")
    assert [t.rotulo.text() for t in _toasts(pai)] == [f"mais {k}" for k in range(toast_mod.MAXIMO)]
    # O ponteiro em cima segura o tempo; fora dele, o tempo recomeça.
    t = _toasts(pai)[0]
    QCoreApplication.sendEvent(t, QEvent(QEvent.Type.Leave))
    assert t._relogio.isActive()


def test_a_acao_do_toast(app, qtbot):
    from PySide6.QtGui import QUndoCommand, QUndoStack
    from PySide6.QtWidgets import QWidget

    pai = QWidget()
    pai.resize(500, 300)
    qtbot.addWidget(pai)
    pai.show()
    feitas = []
    t = toast_mod.Toast.mostrar(pai, "Relatório gravado", acao=("Abrir a pasta", lambda: feitas.append(1)))
    assert t._relogio.interval() == toast_mod.DURACAO_COM_ACAO_MS and t.botao.text() == "Abrir a pasta"
    t.botao.click()
    assert feitas == [1] and t.saindo
    # O Desfazer só desfaz o passo dele: com outro por cima, não faz nada.
    pilha = QUndoStack()
    pilha.push(QUndoCommand("recortar"))
    _rotulo, voltar = toast_mod.desfazer(pilha)
    pilha.push(QUndoCommand("outro"))
    voltar()
    assert pilha.index() == 2
    pilha.undo()
    voltar()
    assert pilha.index() == 0
    # Fora da janela do aplicativo não há guia para abrir.
    assert toast_mod.Toast.mostrar(pai, "x", "erro", ajuda="abrir").botao is None


def test_o_chip_respira_so_durante_a_captura(app, qtbot, monkeypatch):
    from sh_analyzer_gui.componentes.barra_superior import ChipDaPlaca
    from sh_analyzer_gui.tema import movimento

    chip = ChipDaPlaca()
    qtbot.addWidget(chip)
    chip.show()
    chip.capturando(True)  # os testes rodam sem animação
    assert not chip.respiracao.ligada and chip.respiracao.valor == 0
    monkeypatch.setattr(movimento, "desligado", False)
    monkeypatch.setattr(aparencia(), "movimento", "normal")
    chip.capturando(True)
    assert chip.respiracao.ligada
    qtbot.waitUntil(lambda: chip.respiracao.valor > 0.05, timeout=2000)
    chip.capturando(False)
    assert not chip.respiracao.ligada and chip.respiracao.valor == 0


def test_o_realce_do_ponteiro_e_do_foco(app, qtbot, monkeypatch):
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtGui import QColor
    from sh_analyzer_gui.componentes.basicos import Interruptor
    from sh_analyzer_gui.tema import movimento

    i = Interruptor()
    qtbot.addWidget(i)
    i.show()
    QCoreApplication.sendEvent(i, QEvent(QEvent.Type.Enter))
    assert i.realce.ponteiro == 1.0  # sem animação, na hora
    QCoreApplication.sendEvent(i, QEvent(QEvent.Type.Leave))
    assert i.realce.ponteiro == 0.0
    monkeypatch.setattr(movimento, "desligado", False)
    monkeypatch.setattr(aparencia(), "movimento", "normal")
    QCoreApplication.sendEvent(i, QEvent(QEvent.Type.Enter))
    assert i.realce.ponteiro < 1.0 and movimento.em_andamento(i.realce, "ponteiro") is not None
    qtbot.waitUntil(lambda: i.realce.ponteiro == 1.0, timeout=1000)
    assert movimento.misturar(QColor("#000000"), QColor("#ffffff"), 0.5).lightness() in (127, 128)


def test_galeria_abre_e_troca_o_tema(app, qtbot):
    g = Galeria()
    qtbot.addWidget(g)
    g.show()
    assert len(g.botoes) == 4 and len(g.chips) == 4 and len(g.cartoes) == 4
    g.botao_tema.click()
    assert aparencia().tema is TEMAS["claro"]
    qtbot.mouseClick(g.chips[1], Qt.MouseButton.LeftButton)
    assert g.chips[1].selecionado and not g.chips[0].selecionado
