"""O acabamento das telas (DEF-04 e DEF-06 a DEF-11 do docs/plan-v1.5.md): o ícone do botão desligado, o vão entre o ícone e
o texto, a barra de anotação, os eixos empilhados e as colunas das tabelas. Sem tela."""

import re
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import sh_analyzer_gui  # noqa: E402
from capturas_sinteticas import FS_TOTAL_2CH, escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtCore import QPoint, QSize  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QTabWidget, QToolButton, QWidget  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.areas.analise.medidas import celula  # noqa: E402
from sh_analyzer_gui.componentes.basicos import VARIANTES, Botao, texto_ao_lado  # noqa: E402
from sh_analyzer_gui.componentes.tabela_que_cabe import TabelaQueCabe  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402
from sh_analyzer_gui.tema.icones import icone  # noqa: E402
from textos_cortados import na_tabela  # noqa: E402

ESPERA_MS = 20_000
FS = FS_TOTAL_2CH / 2


def pintar(widget: QWidget, escala: int = 4) -> np.ndarray:
    """O widget desenhado sobre a superfície do tema: (altura, largura, RGB), em ``escala`` px por px lógico."""
    imagem = QImage(widget.size() * escala, QImage.Format.Format_ARGB32)
    imagem.setDevicePixelRatio(escala)
    imagem.fill(QColor(aparencia().tema.superficie))
    widget.render(imagem, QPoint(), renderFlags=QWidget.RenderFlag.DrawChildren)
    dados = np.frombuffer(imagem.constBits(), np.uint8).reshape(imagem.height(), imagem.bytesPerLine() // 4, 4)
    return dados[..., 2::-1].astype(int)


@pytest.mark.parametrize("tema", ["claro", "escuro"])
@pytest.mark.parametrize("variante", VARIANTES)
def test_o_icone_do_botao_desligado_continua_visivel(qapp, config_limpa, qtbot, tema, variante):
    """O "Capturar" sem a placa ficava com um buraco no lugar do ícone: a cor do ligado some no fundo do desligado."""
    criar_aplicacao([], tema=tema)
    botao = Botao("", variante, "alerta")
    qtbot.addWidget(botao)
    botao.setEnabled(False)
    botao.resize(40, 30)
    quadro = pintar(botao)[20:-20, 20:-20]
    fundo = quadro[2, 2]
    assert np.abs(quadro - fundo).sum(axis=2).max() > 120


def _vao(botao) -> float:
    """Do último px do ícone (vermelho) ao primeiro do texto, em px lógicos."""
    botao.setIcon(icone("alerta", "#ff0000", 16))
    botao.resize(botao.sizeHint())
    quadro = pintar(botao)[12:-12, 8:-8]
    vermelho = (quadro[..., 0] > 200) & (quadro[..., 1] < 90) & (quadro[..., 2] < 90)
    fim = np.flatnonzero(vermelho.any(axis=0)).max()
    escuro = np.flatnonzero((quadro.max(axis=2) < 190).any(axis=0))
    return float(escuro[escuro > fim].min() - fim) / 4


def test_seis_pixels_entre_o_icone_e_o_texto(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="claro")
    ferramenta = QToolButton()
    ferramenta.setText("Hpar")
    ferramenta.setIconSize(QSize(16, 16))
    texto_ao_lado(ferramenta)
    for botao in (Botao("Hpar", "secundario", "alerta"), Botao("Hpar", "fantasma", "alerta"), ferramenta):
        qtbot.addWidget(botao)
        assert _vao(botao) == pytest.approx(6.5, abs=0.6)  # os 6 px, e a margem do próprio desenho do ícone
    texto_ao_lado(ferramenta, False)
    assert ferramenta.iconSize() == QSize(16, 16)  # só o ícone: no meio do botão


def test_o_vao_sai_de_um_lugar_so():
    raiz = Path(sh_analyzer_gui.__file__).parent
    usam = {
        p.relative_to(raiz).as_posix() for p in raiz.rglob("*.py") if "ToolButtonTextBesideIcon" in p.read_text("utf-8")
    }
    assert usam == {"componentes/basicos.py"}


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1366, 800)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


@pytest.fixture
def com_dois_tracos(janela, tmp_path):
    ruido = np.random.default_rng(3).normal(size=int(FS * 0.3))
    (fonte,) = janela.controle.abrir_capturas([escrever_bin(tmp_path / "xy.bin", [ruido, 2 * ruido], versao=9)])
    janela.area.plotar_canal(fonte, 0)
    janela.area.plotar_canal(fonte, 1)
    return janela


def test_nenhuma_aba_do_painel_de_baixo_pede_largura_demais(com_dois_tracos, qtbot):
    """A das anotações pedia 995 px, e a das medidas 659: o painel cobria o inspetor até numa tela de 1 536 (v1.4.7)."""
    janela = com_dois_tracos
    vista = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: janela.tabela_de_medidas.tabela.rowCount() == 2, timeout=ESPERA_MS)
    janela.tabela_de_medidas.definir_divisoes("50 ms/div · 100 V/div · 2 A/div · 5 mV/div · 20 kV/div · 1 °C/div")
    vista.anotacoes.por(Anotacao(vista.anotacoes.novo_id(), "texto", 0.1, 0.0, texto="uma nota"))
    abas = janela.dock_inferior.findChild(QTabWidget)
    for i in range(abas.count()):
        abas.setCurrentIndex(i)
        qtbot.wait(20)
        pagina = abas.widget(i)
        assert pagina.minimumSizeHint().width() <= 420, abas.tabText(i)


def test_a_barra_de_anotacao(com_dois_tracos, qtbot):
    janela = com_dois_tracos
    vista = janela.area.widget_da_vista(janela.vista_ativa())
    vista.acao_anotar.trigger()
    barra = vista.barra_de_anotacao
    qtbot.waitUntil(barra.isVisible, timeout=ESPERA_MS)
    qtbot.wait(50)
    separadores = barra.findChildren(QWidget, "separador_da_barra")
    borda = QColor(aparencia().tema.borda)
    for s in separadores:
        meio = pintar(s)[s.height() * 2, 1]
        assert np.abs(meio - [borda.red(), borda.green(), borda.blue()]).max() <= 3
    # Cada linha tem um centro só: os separadores ficavam colados no alto.
    centros: dict[int, set[int]] = {}
    for w in (*separadores, *barra.findChildren(QToolButton)):
        if w.isVisible() and w.parentWidget() is barra:
            y = w.geometry().center().y()
            centros.setdefault(round(y / 20), set()).add(y)
    assert all(max(c) - min(c) <= 1 for c in centros.values()), centros
    # A cor e o fundo, e a espessura e o traço, não se confundem.
    botoes = (barra.cor, barra.fundo, barra.espessura, barra.traco)
    desenhos = [pintar(b).astype(np.uint8).tobytes() for b in botoes]
    for a, b in combinations(range(len(botoes)), 2):
        assert desenhos[a] != desenhos[b], (botoes[a].objectName(), botoes[b].objectName())


def test_os_graficos_da_transferencia_alinham_a_frequencia(com_dois_tracos, qtbot):
    janela = com_dois_tracos
    janela.acoes["transferencia"].trigger()
    widget = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: widget.resultado is not None, timeout=ESPERA_MS)
    eixos = [g.getAxis("left") for g in widget.graficos]

    def alinhados() -> bool:
        return len({round(e.sceneBoundingRect().right()) for e in eixos}) == 1 and eixos[0].width() > 20

    qtbot.waitUntil(alinhados, timeout=ESPERA_MS)
    # Um ganho constante é uma reta, e não o ruído da conta ampliado até encher a tela ("1,5e-08 dB").
    for grafico, minimo in ((widget.grafico, 0.1), (widget.grafico_fase, 1.0)):
        baixo, alto = grafico.getViewBox().viewRange()[1]
        assert alto - baixo >= minimo * 0.999
    assert not re.search(r"e-\d", " ".join(rotulo for e in eixos for _, _, rotulo in _marcas(e)))


def _marcas(eixo):
    from PySide6.QtGui import QPainter, QPixmap

    mapa = QPixmap(10, 10)
    pintor = QPainter(mapa)
    try:
        return (eixo.generateDrawSpecs(pintor) or (None, None, []))[2]
    finally:
        pintor.end()


@pytest.mark.parametrize("largura", [250, 320, 460, 900])
def test_a_coluna_do_valor_nunca_corta(qapp, config_limpa, qtbot, largura):
    criar_aplicacao([], tema="claro")
    tabela = TabelaQueCabe(2, 3, explicacao=2)
    qtbot.addWidget(tabela)
    tabela.setHorizontalHeaderLabels(["Grandeza", "Valor", "O que é"])
    linhas = [
        ("Maior espúrio", "18,000 05 kHz", "31,2 dB acima do piso, no segundo harmônico do tom da bancada"),
        ("RMS CA", "2,123 45 A", ""),
    ]
    for k, linha in enumerate(linhas):
        for c, texto in enumerate(linha):
            tabela.setItem(k, c, celula(texto))
    tabela.resize(largura, 220)
    tabela.show()
    tabela.arranjar()
    assert na_tabela(tabela) == []
    usada = sum(tabela.columnWidth(c) for c in range(3))
    assert usada >= tabela.viewport().width() - 1  # a tabela enche o lugar dela
    qtbot.waitUntil(lambda: tabela.horizontalScrollBar().maximum() == 0, timeout=2000)  # nada fica para o lado
    assert tabela.isColumnHidden(2) == (largura < 400)  # sem lugar, a explicação fica só na dica
    simples = tabela.rowHeight(1)
    tabela.resize(1200, 220)
    qtbot.waitUntil(lambda: tabela.rowHeight(0) == simples, timeout=2000)  # cabe numa linha: a altura volta


def test_o_inspetor_dobra_os_botoes_da_captura(janela, tmp_path, qtbot):
    (fonte,) = janela.controle.abrir_capturas(
        [escrever_bin(tmp_path / "x.bin", [np.ones(4000), np.ones(4000)], versao=9)]
    )
    janela.inspetor.mostrar("fonte", fonte)
    qtbot.wait(50)
    da_fonte = janela.inspetor.da_fonte
    for botao in (da_fonte.corrigir, da_fonte.copiar_texto, da_fonte.copiar_json):
        assert botao.width() >= botao.sizeHint().width(), botao.text()
