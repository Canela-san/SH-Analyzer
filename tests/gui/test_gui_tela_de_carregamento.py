"""A tela de carregamento (``sh_analyzer_gui.tela_de_carregamento`` e ``inicio``; o pedido de 03/12/2026): os três
desenhos animam (e param no movimento reduzido), a janela esmaece e fecha, o processo à parte anima a ~60 quadros por
segundo e sai com o "fim" ou com a entrada fechada, a partida não a lança quando não deve, e a escolha nas
Configurações (com a prévia). Sem tela."""

import os
import subprocess
import sys
import time

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from sh_analyzer_gui import inicio, preferencias  # noqa: E402
from sh_analyzer_gui import tela_de_carregamento as tc  # noqa: E402
from sh_analyzer_gui.configuracao import gravar  # noqa: E402
from sh_analyzer_gui.tema.tokens import TEMAS  # noqa: E402
from test_gui_configuracoes import app, janela  # noqa: E402,F401


def _quadro(estilo: str, tempo: float, tema: str = "escuro", parado: bool = False) -> QImage:
    img = QImage(tc.LARGURA + 2 * tc.SOMBRA, tc.ALTURA + 2 * tc.SOMBRA, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    tc.pintar(p, QRectF(tc.SOMBRA, tc.SOMBRA, tc.LARGURA, tc.ALTURA), TEMAS[tema], estilo, tempo, "1.1.2", parado)
    p.end()
    return img


@pytest.mark.parametrize("estilo", ["ciclo", "espectro", "lissajous"])
def test_cada_desenho_anima_e_para_no_movimento_reduzido(qapp, estilo):
    assert _quadro(estilo, 0.4) != _quadro(estilo, 1.3)
    assert _quadro(estilo, 0.4, parado=True) == _quadro(estilo, 1.3, parado=True)
    # O tema muda as cores do cartão (o fundo do claro e o do escuro).
    meio = (tc.SOMBRA + 12, tc.SOMBRA + tc.ALTURA - 12)
    assert _quadro(estilo, 0.4, "claro").pixelColor(*meio) != _quadro(estilo, 0.4, "escuro").pixelColor(*meio)


def test_a_onda_da_marca():
    """O ciclo do ícone: a metade positiva é o seno; a negativa carrega a ondulação."""
    assert tc.onda_da_marca(0.25) == pytest.approx(1.0)
    assert tc.onda_da_marca(0.0) == pytest.approx(0.0, abs=1e-12)
    assert min(tc.onda_da_marca(x / 1000) for x in range(500, 1000)) < -1.15


def test_a_janela_anima_esmaece_e_fecha(qapp, qtbot):
    tela = tc.TelaDeCarregamento("ciclo", TEMAS["escuro"], "1.1.2")
    qtbot.addWidget(tela)
    tela.mostrar()
    qtbot.waitUntil(lambda: tela.quadros_pintados >= 10, timeout=3_000)
    assert tela.isVisible() and tela.opacidade() > 0.5
    with qtbot.waitSignal(tela.terminou, timeout=2_000):
        tela.terminar()
    assert not tela.isVisible()
    parada = tc.TelaDeCarregamento("espectro", TEMAS["claro"], parado=True)
    qtbot.addWidget(parada)
    parada.mostrar()
    assert parada.opacidade() == 1.0 and not parada._quadros.isActive()
    with qtbot.waitSignal(parada.terminou, timeout=500):          # sem esmaecer: na hora
        parada.terminar()


def _ambiente(config) -> dict:
    return {**os.environ, "QT_QPA_PLATFORM": "offscreen", "SH_ANALYZER_CONFIG": str(config),
            tc.VARIAVEL_DO_RELATORIO: "1"}


def test_o_processo_anima_e_sai_com_o_fim(tmp_path):
    """O processo à parte: anima enquanto o aplicativo carrega (~60 quadros por segundo; aqui, com a máquina ocupada
    pelos outros testes, pelo menos 10) e sai com o "fim" na entrada."""
    processo = subprocess.Popen(tc.comando("lissajous", "1.1.2"), stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, env=_ambiente(tmp_path))
    time.sleep(1.5)
    processo.stdin.write(b"fim\n")
    processo.stdin.flush()
    _, erros = processo.communicate(timeout=20)
    assert processo.returncode == 0, erros.decode(errors="replace")[-2000:]
    relatorio = dict(par.split("=") for par in erros.decode().split()[-2:])
    assert int(relatorio["quadros"]) / float(relatorio["segundos"]) > 10, relatorio


def test_o_processo_some_quando_o_aplicativo_cai(tmp_path):
    """Sem o "fim": a entrada fechada (o aplicativo caiu) também encerra a tela."""
    processo = subprocess.Popen(tc.comando("ciclo", ""), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=_ambiente(tmp_path))
    processo.stdin.close()
    assert processo.wait(timeout=20) == 0


def test_iniciar_respeita_a_escolha_e_a_variavel(config_limpa, monkeypatch):
    lancados = []

    class Falso:
        def __init__(self, comando, **_):
            lancados.append(comando)
            self.stdin = None

    monkeypatch.setattr(tc.subprocess, "Popen", Falso)
    monkeypatch.delenv(tc.VARIAVEL_PARA_DESLIGAR, raising=False)
    assert isinstance(tc.iniciar("1.1.2"), tc.Carregamento)
    assert tc.OPCAO in lancados[-1] and "espectro" in lancados[-1] and "1.1.2" in lancados[-1]   # o padrão
    gravar(tc.CHAVE, "ciclo")
    tc.iniciar("1.1.2")
    assert "ciclo" in lancados[-1]
    gravar(tc.CHAVE, "aleatoria")                  # um dos desenhos, sorteado; todos saem, e nunca a "nenhuma"
    sorteados = set()
    for _ in range(60):
        tc.iniciar("1.1.2")
        sorteados.add(lancados[-1][lancados[-1].index(tc.OPCAO) + 1])
    assert sorteados == set(tc.DESENHOS)
    gravar(tc.CHAVE, "nenhuma")
    assert tc.iniciar() is None
    gravar(tc.CHAVE, "um estilo que não existe")
    assert tc.estilo_salvo() == "espectro"
    monkeypatch.setenv(tc.VARIAVEL_PARA_DESLIGAR, "1")
    n = len(lancados)
    assert tc.iniciar() is None and len(lancados) == n


def test_sem_o_contorno_da_janela_ativa(qapp, config_limpa, monkeypatch):
    """O contorno que o compositor desenha em volta da janela ativa (o do COSMIC, na margem da sombra): a tela não pega
    o foco; numa sessão Wayland, vai pelo XWayland, fora do gerenciador; e o pedido de ativação de quem abriu fica
    para a janela do aplicativo."""
    tela = tc.TelaDeCarregamento("espectro", TEMAS["escuro"])
    assert tela.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert tela.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    tela.deleteLater()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    monkeypatch.delenv("DISPLAY", raising=False)
    assert not tc._pelo_xwayland()                                # sem o XWayland: fica no Wayland
    monkeypatch.setenv("DISPLAY", ":1")
    assert tc._pelo_xwayland() and os.environ["QT_QPA_PLATFORM"] == "xcb;wayland"
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    assert not tc._pelo_xwayland() and os.environ["QT_QPA_PLATFORM"] == "offscreen"
    ambientes = []

    class Falso:
        def __init__(self, _comando, env, **_):
            ambientes.append(env)
            self.stdin = None

    monkeypatch.setattr(tc.subprocess, "Popen", Falso)
    monkeypatch.delenv(tc.VARIAVEL_PARA_DESLIGAR, raising=False)
    monkeypatch.setenv("XDG_ACTIVATION_TOKEN", "do-lancador")
    monkeypatch.setenv("DESKTOP_STARTUP_ID", "do-lancador")
    tc.iniciar("1.1.3")
    assert "XDG_ACTIVATION_TOKEN" not in ambientes[-1] and "DESKTOP_STARTUP_ID" not in ambientes[-1]
    assert os.environ["XDG_ACTIVATION_TOKEN"] == "do-lancador"


def test_a_partida_nao_lanca_a_tela_para_so_escrever(monkeypatch, capsys):
    monkeypatch.setattr(inicio, "iniciar", lambda *_: pytest.fail("a tela não devia subir"))
    assert inicio.main(["sh-analyzer-gui", "--versao"]) == 0
    assert capsys.readouterr().out.startswith("SH-Analyzer")


def test_o_comando_fora_e_dentro_do_pacote(monkeypatch):
    comando = tc.comando("ciclo", "1.1.2")
    assert comando[0] == sys.executable and comando[1] == "-c" and comando[3:] == [tc.OPCAO, "ciclo", "--versao",
                                                                                    "1.1.2"]
    assert tc.comando("ciclo", "1.1.2", "claro")[-2:] == ["--tema", "claro"]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert tc.comando("ciclo", "1.1.2") == [sys.executable, tc.OPCAO, "ciclo", "--versao", "1.1.2"]


def test_o_tema_da_linha_de_comando_chega_a_tela(qapp, config_limpa):
    assert inicio.tema_pedido(["sh-analyzer-gui", "--tema", "claro", "x.shproj"]) == "claro"
    assert inicio.tema_pedido(["sh-analyzer-gui", "--tema=escuro"]) == "escuro"
    assert inicio.tema_pedido(["sh-analyzer-gui", "x.shproj"]) == inicio.tema_pedido(["sh-analyzer-gui", "--tema"]) == ""
    gravar("aparencia/tema", "escuro")
    assert tc._tema_salvo()[0].escuro and not tc._tema_salvo("claro")[0].escuro      # o --tema ganha do gravado


def test_a_escolha_nas_configuracoes_com_a_previa(janela, qtbot):  # noqa: F811
    dialogo = janela.abrir_configuracoes("aparencia")
    caixa = dialogo.tela_de_carregamento
    assert [caixa.itemData(i) for i in range(caixa.count())] == list(tc.ESTILOS)
    assert caixa.currentData() == "espectro" and dialogo.ver_a_tela.isEnabled()
    caixa.setCurrentIndex(tc.ESTILOS.index("lissajous"))
    caixa.activated.emit(caixa.currentIndex())
    assert preferencias.tela_de_carregamento_salva() == "lissajous"
    previa = dialogo.previa_da_tela
    assert isinstance(previa, tc.TelaDeCarregamento) and previa.isVisible() and previa.estilo == "lissajous"
    qtbot.waitUntil(lambda: previa.quadros_pintados >= 3, timeout=3_000)
    dialogo.ver_a_tela.click()                                    # de novo: a de antes fecha
    assert dialogo.previa_da_tela is not previa and dialogo.previa_da_tela.isVisible()
    assert dialogo.previa_da_tela.parentWidget() is dialogo         # presa às Configurações: sem o contorno
    dialogo.previa_da_tela.terminar()
    caixa.setCurrentIndex(tc.ESTILOS.index("aleatoria"))
    caixa.activated.emit(caixa.currentIndex())
    assert dialogo.previa_da_tela.estilo in tc.DESENHOS and dialogo.ver_a_tela.isEnabled()
    dialogo.previa_da_tela.terminar()
    caixa.setCurrentIndex(tc.ESTILOS.index("nenhuma"))
    caixa.activated.emit(caixa.currentIndex())
    assert preferencias.tela_de_carregamento_salva() == "nenhuma" and not dialogo.ver_a_tela.isEnabled()
    assert dialogo.previa_da_tela is None
    with pytest.raises(ValueError):
        preferencias.mudar_tela_de_carregamento("arco-íris")
    dialogo.close()


def test_a_janela_monta_as_areas_antes_de_abrir(janela, monkeypatch):  # noqa: F811
    """Com a tela de carregamento, as áreas Figuras e Aquisição ficam prontas antes da janela aparecer (sem elas, eram
    montadas com a janela já na tela, e ela não respondia por segundos)."""
    monkeypatch.setenv("SH_ANALYZER_AREAS_SO_NO_USO", "1")
    janela.montar_antes_de_abrir()
    assert janela._figuras is None and janela._aquisicao is None          # nos testes, só no primeiro uso
    monkeypatch.delenv("SH_ANALYZER_AREAS_SO_NO_USO")
    janela.montar_antes_de_abrir()
    assert janela._figuras is not None and janela._aquisicao is not None


def test_nenhuma_janela_solta_ao_montar(app, tmp_path, monkeypatch):  # noqa: F811
    """Montar a janela e as áreas não abre janela nenhuma: um widget sem pai que recebe o ``setVisible(True)`` vira uma
    janela solta, e no Windows elas piscavam na tela durante o carregamento (os textos dos estados vazios, a barra de
    uso e o botão do caderno)."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget
    from sh_analyzer_gui.janela import JanelaPrincipal

    class Espia(QObject):
        def __init__(self):
            super().__init__()
            self.soltas = []

        def eventFilter(self, objeto, evento):
            if evento.type() == QEvent.Type.Show and isinstance(objeto, QWidget) and objeto.isWindow():
                self.soltas.append(f"{type(objeto).__name__} {objeto.objectName()}")
            return False

    preferencias.mudar_pasta("cache", tmp_path / "cache")
    espia = Espia()
    app.installEventFilter(espia)
    monkeypatch.delenv("SH_ANALYZER_AREAS_SO_NO_USO", raising=False)
    try:
        janela = JanelaPrincipal()
        janela.montar_antes_de_abrir()
    finally:
        app.removeEventFilter(espia)
    montadas = janela._figuras is not None and janela._aquisicao is not None
    janela.projeto.pilha.setClean()
    janela.close()
    janela.deleteLater()
    assert montadas
    assert espia.soltas == []
