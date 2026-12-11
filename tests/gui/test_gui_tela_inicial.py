"""A tela inicial (VIS-10): os projetos recentes com a miniatura, um clique para abrir, e quando ela aparece."""

import datetime
import json
import os

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.componentes.tela_inicial import ler_recentes, pintar_miniatura, quando  # noqa: E402
from sh_analyzer_gui.dados import miniatura as mini  # noqa: E402
from sh_analyzer_gui.dados.consulta import Amostras, Envoltoria  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402
from sh_analyzer_gui.tema.tokens import cor_do_traco  # noqa: E402
from test_gui_jornada_figura import ESPERA_MS, _captura, _plotar, janela  # noqa: E402, F401


def _envoltoria(minimos, maximos):
    return Envoltoria(np.arange(len(minimos) + 1) * 10, np.asarray(minimos), np.asarray(maximos))


def test_a_miniatura_em_milesimos_da_faixa(tmp_path):
    m = mini.montar(
        [
            (2, 0, 1.0, 3.0, _envoltoria([-1.0, 0.0], [0.0, 3.0])),
            (2, 4, 1.0, 2.0, Amostras(np.arange(3), np.array([1.0, np.nan, 2.0]))),
            (7, 1, 0.0, 3.0, _envoltoria([5.0, 5.0], [5.0, 5.0])),  # uma constante fica no meio
            (7, 1, 0.0, 3.0, Amostras(np.zeros(0), np.zeros(0))),  # sem nada: fora
        ]
    )
    assert m is not None and m.faixas == 2 and len(m.tracos) == 3
    a, b, c = m.tracos
    assert (a.faixa, a.x0, a.x1, a.minimos, a.maximos) == (0, 1 / 3, 1.0, [0, 250], [250, 1000])
    assert (b.faixa, b.cor, b.minimos) == (0, 4, [500, 0, 750]) and c.faixa == 1 and c.minimos == [500, 500]
    assert mini.montar([]) is None

    projeto = tmp_path / "p.shproj"
    assert mini.ler(tmp_path, projeto) is None
    mini.guardar(tmp_path, projeto, m)
    assert mini.ler(tmp_path, projeto) == m
    caminho = mini.caminho_da(tmp_path, projeto)
    bom = json.loads(caminho.read_text())
    for estrago in ({"versao": 9}, {"faixas": 0}, {"faixas": 1}, {"tracos": [{}]}, {"tracos": 3}):
        caminho.write_text(json.dumps({**bom, **estrago}))
        assert mini.ler(tmp_path, projeto) is None, estrago
    for valor in ([1001, 0], ["x", 0], [0]):
        caminho.write_text(json.dumps({**bom, "tracos": [{**bom["tracos"][0], "minimos": valor}]}))
        assert mini.ler(tmp_path, projeto) is None, valor
    mini.guardar(tmp_path, projeto, None)
    assert not caminho.exists()


def test_as_miniaturas_antigas_saem(tmp_path, monkeypatch):
    monkeypatch.setattr(mini, "MAXIMO_GUARDADAS", 3)
    m = mini.montar([(0, 0, 0.0, 1.0, _envoltoria([0.0], [1.0]))])
    for k in range(5):
        mini.guardar(tmp_path, tmp_path / f"{k}.shproj", m)
        os.utime(mini.caminho_da(tmp_path, tmp_path / f"{k}.shproj"), (k, k) if k < 4 else None)
    assert [mini.ler(tmp_path, tmp_path / f"{k}.shproj") is not None for k in range(5)] == [
        False,
        False,
        True,
        True,
        True,
    ]


def test_a_data_do_cartao():
    agora = datetime.datetime(2026, 12, 10, 9, 5)
    assert quando(agora, agora.date()) == "hoje, 09:05"
    assert quando(agora - datetime.timedelta(days=1), agora.date()) == "ontem, 09:05"
    assert quando(datetime.datetime(2026, 12, 1), agora.date()) == "01/12/2026"


@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_a_miniatura_tem_as_cores_do_tema(qapp, tema):
    aparencia(qapp).aplicar(tema)
    try:
        m = mini.montar([(0, 2, 0.0, 1.0, _envoltoria([0.0] * 20, [1.0] * 20))])
        assert m is not None
        imagem = QImage(100, 40, QImage.Format.Format_RGB32)
        imagem.fill(Qt.GlobalColor.white)
        p = QPainter(imagem)
        pintar_miniatura(p, QRectF(0, 0, 100, 40), m)
        p.end()
        assert imagem.pixelColor(50, 20) == QColor(cor_do_traco(2, aparencia().tema)[0])
        assert imagem.pixelColor(50, 1) == QColor("white")
    finally:
        aparencia(qapp).aplicar("escuro")


def test_da_tela_inicial_ao_projeto_com_um_clique(janela, qtbot, tmp_path):  # noqa: F811
    tela, centro = janela.tela_inicial, janela.centro
    assert centro.currentWidget() is tela and not tela.cartoes and tela.primeira_vez.isVisibleTo(tela)
    (fonte,) = janela.controle.abrir_capturas([_captura(tmp_path)])
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=ESPERA_MS)
    assert centro.currentWidget() is janela.vazio_central  # a captura está aberta: falta plotar
    _plotar(janela, fonte, 1)
    _plotar(janela, fonte, 3)
    assert centro.currentWidget() is janela.vistas
    caminho = tmp_path / "medição da rede.shproj"
    assert janela.controle.salvar_como(caminho)
    guardada = mini.ler(preferencias.pasta("cache"), caminho.resolve())
    assert guardada is not None and len(guardada.tracos) == 2

    janela.area.widget_da_vista(janela.projeto.vistas[0]).emitir_regiao()  # com medidas em curso
    janela.acoes["novo_projeto"].trigger()
    qtbot.waitUntil(lambda: len(tela.cartoes) == 1, timeout=ESPERA_MS)
    qtbot.wait(100)
    assert not janela.tabela_de_medidas.medidas  # as do projeto de antes não chegam depois
    (cartao,) = tela.cartoes
    assert centro.currentWidget() is tela and cartao.text() == "medição da rede" and "hoje" in cartao.accessibleName()
    assert cartao.recente.miniatura == guardada and not tela.primeira_vez.isVisibleTo(tela)
    tela.grab()
    QTest.mouseClick(cartao, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: janela.projeto.caminho is not None, timeout=ESPERA_MS)
    assert janela.projeto.caminho.name == caminho.name and centro.currentWidget() is janela.vistas

    assert (
        janela.controle.salvar() and mini.ler(preferencias.pasta("cache"), caminho.resolve()) is not None
    )  # ainda abrindo

    janela.acoes["novo_projeto"].trigger()  # pelo teclado também
    QTest.keyClick(tela.cartoes[0], Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: janela.projeto.caminho is not None, timeout=ESPERA_MS)


def test_um_recente_apagado_nao_vira_cartao(tmp_path):
    a, b = tmp_path / "a.shproj", tmp_path / "b.shproj"
    b.write_text("{}")
    assert [r.caminho for r in ler_recentes([a, b], tmp_path)] == [b]
    assert ler_recentes([a, b], tmp_path, lambda: True) == []


def test_o_novo_projeto_comeca_com_o_arquivo(janela, qtbot, tmp_path):  # noqa: F811
    novo = janela.tela_inicial.findChild(QPushButton, "botao_novo_central")
    janela.controle.dialogos.respostas.append(None)  # cancelou: nada muda
    novo.click()
    assert janela.projeto.caminho is None and janela.centro.currentWidget() is janela.tela_inicial
    janela.controle.dialogos.respostas.append(tmp_path / "novo")
    novo.click()
    assert (tmp_path / "novo.shproj").is_file() and janela.projeto.nome == "novo"
    assert janela.centro.currentWidget() is janela.vazio_central
