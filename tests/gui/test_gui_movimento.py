"""O movimento da interface (docs/master-plan.md, MOV-01 e MOV-11): sem animação, tudo termina no mesmo passo; com
ela, o estado final é o pedido; uma animação nova cancela a anterior; a imagem da página que sai não segura o clique
da que entra."""

import os
import subprocess
import sys

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Property, QObject, QPoint, QVariantAnimation, Signal  # noqa: E402
from PySide6.QtWidgets import QPushButton, QStackedWidget  # noqa: E402
from sh_analyzer_gui.tema import movimento  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402


class Alvo(QObject):
    mudou = Signal()

    def __init__(self):
        super().__init__()
        self._valor = 0.0

    def _ler(self) -> float:
        return self._valor

    def _escrever(self, valor: float) -> None:
        self._valor = valor
        self.mudou.emit()

    valor = Property(float, _ler, _escrever, notify=mudou)


@pytest.fixture
def com_movimento(qapp, monkeypatch):
    """As animações ligadas: a suíte roda sem elas (o ``SH_ANALYZER_SEM_MOVIMENTO`` do conftest)."""
    monkeypatch.setattr(movimento, "desligado", False)
    monkeypatch.setattr(aparencia(), "movimento", "normal")


def test_a_suite_roda_sem_animacao(qapp):
    assert movimento.desligado and movimento.sem_animacao()


@pytest.mark.parametrize("como", ["reduzido", "chave_dos_testes"])
def test_sem_animacao_tudo_termina_no_mesmo_passo(qapp, monkeypatch, como):
    monkeypatch.setattr(movimento, "desligado", como == "chave_dos_testes")
    monkeypatch.setattr(aparencia(), "movimento", "reduzido" if como == "reduzido" else "normal")
    alvo, fins, valores = Alvo(), [], []
    assert movimento.animar(alvo, "valor", 0.0, 0.7, "longo", ao_terminar=lambda: fins.append("animar")) is None
    assert alvo.valor == pytest.approx(0.7) and fins == ["animar"]
    assert movimento.variar(alvo, "x", 0.0, 3.0, valores.append, ao_terminar=lambda: fins.append("variar")) is None
    assert valores == [3.0] and fins == ["animar", "variar"]
    assert movimento.em_andamento(alvo, "valor") is None


def test_com_movimento_o_estado_final_e_o_pedido(com_movimento, qtbot):
    alvo, fins, valores = Alvo(), [], []
    animacao = movimento.animar(alvo, "valor", 0.0, 1.0, "micro", ao_terminar=lambda: fins.append(1))
    assert animacao is not None and movimento.em_andamento(alvo, "valor") is animacao
    assert animacao.duration() == movimento.DURACOES["micro"]
    movimento.variar(alvo, "x", 0.0, 5.0, valores.append, "micro", ao_terminar=lambda: fins.append(2))
    qtbot.waitUntil(lambda: sorted(fins) == [1, 2], timeout=2000)
    assert alvo.valor == pytest.approx(1.0) and valores[-1] == pytest.approx(5.0)
    assert movimento.em_andamento(alvo, "valor") is None


def test_a_animacao_nova_cancela_a_anterior(com_movimento, qtbot):
    alvo, fins = Alvo(), []
    movimento.animar(alvo, "valor", 0.0, 1.0, "longo", ao_terminar=lambda: fins.append("primeira"))
    movimento.animar(alvo, "valor", None, 0.5, "micro", ao_terminar=lambda: fins.append("segunda"))
    rodando = [a for a in alvo.children() if a.objectName() == "movimento:valor" and a.parent() is alvo]
    assert len(rodando) == 1
    qtbot.waitUntil(lambda: fins == ["segunda"], timeout=2000)
    qtbot.wait(movimento.DURACOES["longo"] + 50)
    assert fins == ["segunda"] and alvo.valor == pytest.approx(0.5)


def _pilha(qtbot):
    pilha = QStackedWidget()
    qtbot.addWidget(pilha)
    botoes = [QPushButton(f"página {i}") for i in range(2)]
    for b in botoes:
        pilha.addWidget(b)
    pilha.resize(300, 200)
    pilha.show()
    qtbot.waitExposed(pilha)
    return pilha, botoes


def test_a_pagina_nova_recebe_o_clique_no_primeiro_quadro(com_movimento, qtbot):
    pilha, (antiga, nova) = _pilha(qtbot)
    imagem = movimento.trocar_pagina(pilha, nova, direcao=1)
    assert isinstance(imagem, movimento.Instantaneo) and imagem.isVisible()
    assert pilha.currentWidget() is nova  # a pilha trocou na hora
    assert pilha.childAt(QPoint(150, 100)) is nova  # e a imagem por cima não segura o mouse
    qtbot.waitUntil(lambda: not pilha.findChildren(movimento.Instantaneo), timeout=2000)


def test_o_primeiro_clique_apaga_a_imagem_na_hora(com_movimento, qtbot):
    from PySide6.QtCore import Qt

    pilha, (antiga, nova) = _pilha(qtbot)
    cliques = []
    nova.clicked.connect(lambda: cliques.append(1))
    imagem = movimento.trocar_pagina(pilha, nova)
    assert imagem is not None
    assert imagem.fundo is not None  # opaca: a página de baixo não se repinta a cada quadro
    qtbot.mouseClick(nova, Qt.MouseButton.LeftButton)
    assert cliques == [1] and not imagem.isVisible() and movimento.em_andamento(imagem, "sumir") is None


def test_a_imagem_da_tela_e_a_do_grab(com_movimento, qtbot):
    """A cópia do backing store (~1 ms) dá os mesmos pixels que o ``grab()`` (que pinta tudo de novo)."""
    from PySide6.QtGui import QImage

    pilha, (antiga, _nova) = _pilha(qtbot)
    pilha.repaint()  # a tela em dia (a cópia é o que está nela)
    copia = movimento.imagem_de(antiga).toImage().convertToFormat(QImage.Format.Format_RGB32)
    pintada = antiga.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    assert copia.size() == pintada.size() and copia == pintada


def test_sem_animacao_a_troca_de_pagina_e_so_a_troca(qapp, qtbot):
    pilha, (_antiga, nova) = _pilha(qtbot)
    assert movimento.trocar_pagina(pilha, nova) is None
    assert pilha.currentWidget() is nova and not pilha.findChildren(movimento.Instantaneo)


def test_o_toast_anima_pelo_modulo(com_movimento, qtbot):
    from PySide6.QtWidgets import QWidget
    from sh_analyzer_gui.componentes.toast import Toast

    pai = QWidget()
    qtbot.addWidget(pai)
    pai.resize(400, 300)
    pai.show()
    t = Toast.mostrar(pai, "Figura exportada", duracao_ms=60)
    assert movimento.em_andamento(t._opacidade, "opacity") is not None
    qtbot.waitUntil(lambda: not pai.findChildren(Toast), timeout=2000)


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    from dialogos_falsos import DialogosFalsos
    from sh_analyzer_gui.app import criar_aplicacao
    from sh_analyzer_gui.janela import JanelaPrincipal

    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1280, 800)
    j.show()
    qtbot.waitExposed(j)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _no_meio(pilha: QStackedWidget):
    return pilha.childAt(pilha.rect().center())


def test_a_troca_de_area_deixa_a_nova_viva_no_primeiro_quadro(com_movimento, janela, qtbot):
    from sh_analyzer_gui.janela import AREA_ANALISE, AREA_FIGURAS

    janela.mostrar_area(AREA_FIGURAS)
    imagens = janela.paginas.findChildren(movimento.Instantaneo)
    assert len(imagens) == 1 and janela.area_atual == AREA_FIGURAS
    alvo = _no_meio(janela.paginas)
    assert alvo is not None and not isinstance(alvo, movimento.Instantaneo)
    assert janela.paginas.currentWidget().isAncestorOf(alvo)  # o clique cai na página nova
    janela.mostrar_area(AREA_ANALISE)  # e outra troca no meio da primeira
    qtbot.waitUntil(lambda: not janela.paginas.findChildren(movimento.Instantaneo), timeout=2000)


def test_os_paineis_deslizam_com_a_geometria_final_na_hora(com_movimento, janela, qtbot):
    """MOV-04: recolher e abrir um painel (por qualquer caminho) muda o layout uma vez só, e a imagem dele desliza por
    cima, da borda dele e até ela."""
    estudio, centro = janela.estudio, janela.estudio.centralWidget()

    def deslizando():
        return estudio.findChildren(movimento.Instantaneo)

    qtbot.waitUntil(lambda: not deslizando(), timeout=2000)
    for acao, dock, sentido in (
        ("painel_projeto", janela.dock_projeto, (-1, 0)),
        ("painel_inspetor", janela.dock_inspetor, (1, 0)),
        ("painel_inferior", janela.dock_inferior, (0, 1)),
    ):
        estava = not dock.isHidden()
        for aberto in (not estava, estava):
            larguras, altura = [], centro.height()
            janela.acoes[acao].trigger()
            assert dock.isHidden() is not aberto
            (cobertura,) = deslizando()
            depois = centro.geometry()
            fora = cobertura.deslocamento if aberto else movimento._ate_a_borda(cobertura.geometry(), estudio)
            assert ((fora.x() > 0) - (fora.x() < 0), (fora.y() > 0) - (fora.y() < 0)) == sentido
            if aberto:
                assert cobertura.geometry() == dock.geometry()
            while deslizando():
                qtbot.wait(10)
                larguras.append(centro.geometry() == depois)
            assert all(larguras) and (centro.height() != altura or dock is not janela.dock_inferior)
    # A seta do trilho e o restaurar o leiaute: o primeiro desliza, o segundo não.
    janela.dock_projeto.hide()
    assert deslizando()
    janela.layout_padrao()
    assert not janela.dock_projeto.isHidden()
    qtbot.waitUntil(lambda: not deslizando(), timeout=2000)


def test_o_modo_foco_desliza_os_paineis_e_depois_toma_a_tela(com_movimento, janela, qtbot):
    estudio = janela.estudio
    abertos = {n: not p.dock.isHidden() for n, p in janela.paineis.items()}
    janela.alternar_modo_foco(True)
    assert janela.em_foco and janela.dock_projeto.isHidden() and janela.dock_inspetor.isHidden()
    assert len(estudio.findChildren(movimento.Instantaneo)) == 2 and not janela.isFullScreen()
    qtbot.waitUntil(janela.isFullScreen, timeout=2000)
    assert janela.barra.isHidden() and all(t.isHidden() for t in janela.trilhos.values())
    janela.alternar_modo_foco(False)
    assert {n: not p.dock.isHidden() for n, p in janela.paineis.items()} == abertos
    janela.alternar_modo_foco(True)  # de novo, no meio do deslize: vale o último pedido
    qtbot.waitUntil(lambda: not estudio.findChildren(movimento.Instantaneo), timeout=2000)
    assert janela.isFullScreen() and janela.barra.isHidden()
    janela.alternar_modo_foco(False)
    qtbot.waitUntil(lambda: not janela.isFullScreen(), timeout=2000)
    assert not janela.barra.isHidden() and not janela.statusBar().isHidden()


def test_com_o_reduzir_movimento_a_troca_de_area_e_instantanea(qapp, janela, monkeypatch):
    from sh_analyzer_gui.janela import AREA_FIGURAS

    monkeypatch.setattr(movimento, "desligado", False)
    monkeypatch.setattr(aparencia(), "movimento", "reduzido")
    janela.mostrar_area(AREA_FIGURAS)
    assert janela.area_atual == AREA_FIGURAS and not janela.findChildren(movimento.Instantaneo)


def test_nenhum_efeito_grafico_na_janela(com_movimento, janela, qtbot):
    """Nenhum ``QGraphicsOpacityEffect`` nem ``QGraphicsDropShadowEffect`` (a seção 2.3 do plano mestre): eles pintam
    o widget e os filhos fora da tela a cada quadro. Só o toast tem um (é pequeno, e os filhos não se redesenham)."""
    from PySide6.QtWidgets import QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QWidget
    from sh_analyzer_gui.componentes.toast import Toast
    from sh_analyzer_gui.janela import AREA_ANALISE, AREA_AQUISICAO, AREA_FIGURAS

    janela.abrir_o_exemplo()
    fonte = janela.projeto.fontes[0]
    qtbot.waitUntil(lambda: fonte.integridade == "confere", timeout=20_000)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    janela.area.abrir_espectro()
    achados = set()
    for area in (AREA_FIGURAS, AREA_AQUISICAO, AREA_ANALISE):
        janela.mostrar_area(area)
        qtbot.wait(movimento.TROCA_MS + 50)
        for w in janela.findChildren(QWidget):
            efeito = w.graphicsEffect()
            if isinstance(efeito, QGraphicsOpacityEffect | QGraphicsDropShadowEffect) and not isinstance(w, Toast):
                achados.add(f"{type(w).__name__} {w.objectName()!r}: {type(efeito).__name__}")
    assert not achados, achados


def test_a_troca_de_aba_da_vista_esmaece_a_que_sai(com_movimento, qtbot):
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QLabel
    from sh_analyzer_gui.componentes.grade_de_vistas import AbasEmGrade

    grade = AbasEmGrade()
    qtbot.addWidget(grade)
    vistas = [QLabel(f"vista {i}") for i in range(2)]
    for v in vistas:
        grade.addTab(v, QIcon(), v.text())
    grade.resize(500, 300)
    grade.show()
    qtbot.waitExposed(grade)
    grade.setCurrentIndex(0)
    qtbot.wait(20)
    grade.setCurrentIndex(1)
    coberturas = grade.findChildren(movimento.Instantaneo)
    assert len(coberturas) == 1 and coberturas[0].fundo is not None
    assert vistas[1].isVisible() and coberturas[0].geometry() == vistas[1].geometry()
    qtbot.waitUntil(lambda: not grade.findChildren(movimento.Instantaneo), timeout=2000)


def _segmentado(qtbot):
    from sh_analyzer_gui.componentes.basicos import Segmentado

    seg = Segmentado(["FFT", "Welch", "IEC 200 Hz"])
    qtbot.addWidget(seg)
    seg.show()
    qtbot.waitExposed(seg)
    return seg


def test_a_pilula_do_segmentado_desliza_e_para_no_botao(com_movimento, qtbot):
    """MOV-03: a pílula sai do botão de antes e para exatamente no escolhido, sem nenhum quadro fora do controle."""
    from PySide6.QtCore import QRectF

    seg = _segmentado(qtbot)
    assert seg.pilula == QRectF(seg.botao(0).geometry())
    seg.escolher(2)
    animacao = movimento.em_andamento(seg, "pilula")
    assert animacao is not None and animacao.duration() == 160
    quadros = []
    assert isinstance(animacao, QVariantAnimation)
    animacao.valueChanged.connect(quadros.append)
    qtbot.waitUntil(lambda: movimento.em_andamento(seg, "pilula") is None, timeout=2000)
    assert quadros and all(QRectF(seg.rect()).contains(r) for r in quadros)
    assert seg.pilula == QRectF(seg.botao(2).geometry())
    seg.escolher(1)  # e de novo, do meio do caminho
    seg.escolher(0)
    qtbot.waitUntil(lambda: movimento.em_andamento(seg, "pilula") is None, timeout=2000)
    assert seg.pilula == QRectF(seg.botao(0).geometry())


def test_sem_animacao_a_pilula_salta(qtbot):
    from PySide6.QtCore import QRectF

    seg = _segmentado(qtbot)
    seg.escolher(1)
    assert movimento.em_andamento(seg, "pilula") is None and seg.pilula == QRectF(seg.botao(1).geometry())


def _grafico(qtbot):
    import numpy as np
    import pyqtgraph as pg

    grafico = pg.PlotWidget()
    qtbot.addWidget(grafico)
    grafico.plot(np.linspace(0, 10, 200), np.sin(np.linspace(0, 10, 200)))
    grafico.resize(400, 300)
    grafico.show()
    qtbot.waitExposed(grafico)
    vb = grafico.getViewBox()
    vb.setRange(xRange=(2, 3), yRange=(0, 0.5), padding=0)
    return grafico, vb


def test_o_ajustar_desliza_e_chega_ao_intervalo_exato(com_movimento, qtbot):
    """MOV-06: o salto parte de onde está (nada muda no mesmo passo) e termina no intervalo do salto sem animação."""
    from sh_analyzer_gui.graficos.saltos import saltando, saltar

    _grafico_, vb = _grafico(qtbot)
    antes = vb.viewRange()
    vb.autoRange(padding=0.02)  # o mesmo salto, na hora, do mesmo começo
    esperado = vb.viewRange()
    vb.setRange(xRange=antes[0], yRange=antes[1], padding=0)
    saltar([vb], lambda: vb.autoRange(padding=0.02))
    assert saltando(vb) and vb.viewRange() == antes
    qtbot.waitUntil(lambda: not saltando(vb), timeout=2000)
    assert vb.viewRange() == esperado


def test_a_roda_e_as_setas_nao_passam_pelo_movimento(com_movimento, qtbot, monkeypatch):
    """MOV-11: os gestos do usuário mudam o intervalo no mesmo passo, sem animação nenhuma."""
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication

    chamadas = []
    monkeypatch.setattr(movimento, "variar", lambda *a, **k: chamadas.append(a))
    monkeypatch.setattr(movimento, "animar", lambda *a, **k: chamadas.append(a))
    grafico, vb = _grafico(qtbot)
    antes = vb.viewRange()
    vp = grafico.viewport()
    centro = QPointF(vp.rect().center())
    roda = QWheelEvent(
        centro,
        QPointF(vp.mapToGlobal(centro.toPoint())),
        QPoint(),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(vp, roda)
    assert vb.viewRange() != antes and not chamadas
    antes = vb.viewRange()
    vb.translateBy(x=0.1)  # o que o arrasto e as setas fazem
    assert vb.viewRange() != antes and not chamadas


def test_a_paleta_esmaece_sem_atrasar_o_teclado(com_movimento, janela, qtbot, monkeypatch):
    """MOV-05: a paleta abre esmaecendo pela opacidade da janela, e o que se digita logo depois chega todo ao campo.
    (O ``offscreen`` não tem a opacidade da janela: o teste a liga e o Qt avisa no terminal, sem efeito.)"""
    monkeypatch.setattr(movimento, "PLATAFORMAS_COM_OPACIDADE", frozenset({"offscreen"}))
    janela.abrir_paleta()
    paleta = janela.paleta
    assert movimento.em_andamento(paleta, "windowOpacity") is not None
    qtbot.keyClicks(paleta.campo, "ajustar")
    assert paleta.campo.text() == "ajustar"
    qtbot.waitUntil(lambda: movimento.em_andamento(paleta, "windowOpacity") is None, timeout=2000)
    assert paleta.windowOpacity() == pytest.approx(1.0, abs=0.01)


def test_os_dialogos_esmaecem_ao_abrir(com_movimento, qtbot, monkeypatch):
    from sh_analyzer_gui.componentes.barra_da_vista import MenuQueFica
    from sh_analyzer_gui.componentes.dialogo_de_erro import DialogoDeErro
    from sh_analyzer_gui.componentes.paleta import DialogoDeAtalhos, PaletaDeComandos

    for classe in (DialogoDeErro, DialogoDeAtalhos, PaletaDeComandos, MenuQueFica):
        assert issubclass(classe, movimento.AparecerEsmaecendo), classe
    monkeypatch.setattr(movimento, "PLATAFORMAS_COM_OPACIDADE", frozenset())  # o Wayland: aparece na hora
    dialogo = DialogoDeAtalhos([])
    qtbot.addWidget(dialogo)
    dialogo.show()
    assert movimento.em_andamento(dialogo, "windowOpacity") is None and dialogo.windowOpacity() == 1.0


def test_o_esqueleto_so_aparece_depois_de_300_ms(com_movimento, qtbot):
    """MOV-07: uma conta rápida não mostra nada; uma lenta mostra o esqueleto por cima do alvo, fora do leiaute, e o
    resultado o substitui sem mudar nada de lugar."""
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    from sh_analyzer_gui.componentes.esqueleto import Esqueleto, EsqueletoAdiado

    pai = QWidget()
    qtbot.addWidget(pai)
    coluna = QVBoxLayout(pai)
    alvo, embaixo = QLabel("o gráfico"), QLabel("a linha de informação")
    coluna.addWidget(alvo, 1)
    coluna.addWidget(embaixo)
    pai.resize(500, 300)
    pai.show()
    qtbot.waitExposed(pai)
    adiado = EsqueletoAdiado(alvo, atraso_ms=60)
    adiado.comecar()
    adiado.terminar()  # a conta rápida
    qtbot.wait(120)
    assert not alvo.findChildren(Esqueleto)
    antes = (alvo.geometry(), embaixo.geometry())
    adiado.comecar()  # a lenta
    qtbot.waitUntil(lambda: bool(alvo.findChildren(Esqueleto)), timeout=2000)
    esqueleto = adiado.esqueleto
    assert esqueleto.geometry() == alvo.rect() and esqueleto.isVisible()
    fases = {esqueleto.fase}
    qtbot.waitUntil(lambda: fases.add(esqueleto.fase) or len(fases) > 3, timeout=2000)  # o brilho varre
    pai.resize(600, 320)
    qtbot.waitUntil(lambda: esqueleto.geometry() == alvo.rect(), timeout=1000)
    pai.resize(500, 300)
    qtbot.waitUntil(lambda: alvo.geometry() == antes[0], timeout=1000)
    adiado.terminar()
    assert (alvo.geometry(), embaixo.geometry()) == antes and not esqueleto.isVisible()


def test_sem_animacao_o_esqueleto_fica_parado(qtbot):
    from PySide6.QtWidgets import QLabel
    from sh_analyzer_gui.componentes.esqueleto import Esqueleto

    alvo = QLabel("x")
    qtbot.addWidget(alvo)
    alvo.show()
    esqueleto = Esqueleto(alvo)
    assert esqueleto._varredura is None
    esqueleto.grab()


def test_a_conta_lenta_mostra_o_esqueleto_e_o_anel(com_movimento, janela, qtbot, monkeypatch):
    """MOV-07 com uma conta lenta falsa (o espectrograma que leva 0,6 s): o esqueleto cobre o gráfico, o anel
    aparece na barra de status, e o resultado substitui o esqueleto sem mudar o leiaute."""
    import time

    from sh_analyzer_gui.areas.analise.vistas_de_mapa import VistaDeEspectrograma
    from sh_analyzer_gui.componentes.esqueleto import Esqueleto

    original = VistaDeEspectrograma._conta_com

    def lenta(self, *args, **kwargs):
        time.sleep(0.6)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(VistaDeEspectrograma, "_conta_com", lenta)
    monkeypatch.setattr("sh_analyzer_gui.areas.analise.vistas_de_mapa.AMOSTRAS_PARA_MOSTRAR_A_TAREFA", 0)
    janela.abrir_o_exemplo()
    fonte = janela.projeto.fontes[0]
    qtbot.waitUntil(lambda: fonte.integridade == "confere", timeout=20_000)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    janela.area.abrir_analise("espectrograma")
    vista = next(w for w in janela.findChildren(VistaDeEspectrograma) if w.isVisible())
    qtbot.waitUntil(lambda: bool(vista.grafico.findChildren(Esqueleto)), timeout=5000)
    assert janela.anel_das_tarefas.isVisible()
    antes = vista.grafico.geometry()
    qtbot.waitUntil(lambda: vista.resultado is not None or bool(vista.erro), timeout=20_000)
    assert vista.resultado is not None, (vista.erro, vista.aguardando, vista.info.text())
    assert not [e for e in vista.grafico.findChildren(Esqueleto) if e.isVisible()]
    assert vista.grafico.geometry() == antes
    qtbot.waitUntil(lambda: not janela.anel_das_tarefas.isVisible(), timeout=5000)


def test_a_troca_de_pagina_e_rapida():
    """A pedido do dono (a troca parecia lenta): no máximo 150 ms, e a imagem da página antiga já está mais que meio
    transparente com um quarto do tempo (a página nova legível em ~30 ms)."""
    from PySide6.QtCore import QEasingCurve
    from sh_analyzer_gui.tema import movimento

    assert movimento.TROCA_MS <= 150
    assert QEasingCurve(movimento.CURVA_DA_TROCA).valueForProgress(0.25) > 0.5


def test_o_dono_que_so_a_animacao_segura_nao_derruba_o_processo():
    """A função de cada quadro guarda o dono (``lambda v: self...``). Solto por todo mundo no meio da animação, ele só vive
    por ela; e, destruído junto com as ligações dela, apagava a própria animação pela segunda vez (achado em 11/12/2026, um
    em cada três da CI). Num processo à parte, com a memória liberada preenchida: o defeito o derruba sempre."""
    programa = """
import sys
from PySide6.QtWidgets import QApplication, QWidget
from sh_analyzer_gui.tema import movimento
from sh_analyzer_gui.tema.aplicar import aparencia
app = QApplication([])
movimento.desligado = False
aparencia().movimento = "normal"
vivos = set()

def soltar_no_meio(k, anima):
    dono = QWidget()
    vivos.add(k)
    dono.destroyed.connect(lambda: vivos.discard(k))
    anima(dono)

def de_valor(dono):
    movimento.variar(dono, "x", 0.0, 1.0, lambda v: dono.setProperty("v", v), 30)

def de_propriedade(dono):
    movimento.animar(dono, "windowOpacity", 1.0, 0.0, 30, ao_terminar=lambda: dono.setProperty("fim", 1))

for k in range(12):
    soltar_no_meio(k, (de_valor, de_propriedade)[k % 2])
    while k in vivos:
        app.processEvents()
print("sobreviveu")
"""
    ambiente = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "MALLOC_PERTURB_": "165", "SH_ANALYZER_SEM_MOVIMENTO": ""}
    ambiente["PYTHONPATH"] = os.pathsep.join(sys.path)
    r = subprocess.run(
        [sys.executable, "-c", programa], capture_output=True, text=True, timeout=60, env=ambiente, check=False
    )
    assert r.returncode == 0 and "sobreviveu" in r.stdout, r.stderr[-800:]
