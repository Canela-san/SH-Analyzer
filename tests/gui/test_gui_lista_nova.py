"""O relato de um problema num clique (docs/gui-melhorias.md, 10.1): o ``.zip`` com as versões, o estado dos
gráficos e o registro do aplicativo, sem as capturas nem o projeto. Sem tela."""

import zipfile
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from test_gui_vistas_de_mapa import janela, plotado  # noqa: E402,F401


def test_o_relato_junta_as_versoes_os_graficos_e_o_log(janela, plotado, tmp_path, monkeypatch):  # noqa: F811
    log = tmp_path / "log"
    log.mkdir()
    (log / "sh-analyzer.log").write_text("x" * 3_000_000 + "o fim do registro\n", encoding="utf-8")
    monkeypatch.setenv("SH_ANALYZER_LOG", str(log))
    from sh_analyzer_gui import registro

    monkeypatch.setattr(registro, "pasta_do_log", lambda: log)
    caminho = janela.relatar_problema(tmp_path / "saida" / "relato")
    assert caminho == tmp_path / "saida" / "relato.zip" and caminho.is_file()
    with zipfile.ZipFile(caminho) as z:
        nomes = set(z.namelist())
        assert {
            "relato/LEIA-ME.txt",
            "relato/versoes.txt",
            "relato/graficos.txt",
            "relato/log/sh-analyzer.log",
        } <= nomes
        assert "PySide6" in z.read("relato/versoes.txt").decode()
        assert "TracoLOD" in z.read("relato/graficos.txt").decode()  # a vista de tempo aberta
        registro_lido = z.read("relato/log/sh-analyzer.log")
        assert registro_lido.endswith(b"o fim do registro\n") and len(registro_lido) <= 2_000_000
        assert not [n for n in nomes if n.endswith((".bin", ".shproj", ".h5"))]
    assert "relatar_problema" in janela.acoes
    # "Abrir uma issue" (DIS-06): o modelo do repositório, com a versão e o sistema, e mais nada.
    from urllib.parse import parse_qs, urlsplit

    from sh_analyzer_gui.componentes.toast import Toast
    from sh_analyzer_gui.servicos.relato import url_da_issue

    assert any(t.botao is not None and t.botao.text() == "Abrir uma issue" for t in janela.findChildren(Toast))
    campos = parse_qs(urlsplit(url_da_issue("o zoom trava")).query)
    assert set(campos) == {"template", "title", "versao", "sistema"}
    modelo = (Path(__file__).resolve().parents[2] / ".github" / "ISSUE_TEMPLATE" / campos["template"][0]).read_text(
        encoding="utf-8"
    )
    assert all(f"id: {campo}" in modelo for campo in ("versao", "sistema"))
    assert campos["title"] == ["[defeito] o zoom trava"]


def test_o_estado_vazio_abre_uma_captura(janela, qtbot):  # noqa: F811
    from dialogos_falsos import DialogosFalsos
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton

    janela.controle.dialogos = DialogosFalsos([])  # a pergunta do arquivo, cancelada
    vista = janela.area.nova_vista()
    w = janela.area.widget_da_vista(vista)
    assert w.vazio.isVisible()
    botao = w.vazio.findChild(QPushButton, "abrir_captura_da_vista")
    with qtbot.waitSignal(janela.acoes["abrir"].triggered, timeout=2_000):
        qtbot.mouseClick(botao, Qt.MouseButton.LeftButton)


def test_a_mira_ligada_nas_outras_faixas_e_no_espectrograma(janela, qtbot, plotado):  # noqa: F811
    import math

    from sh_analyzer_gui.modelo.comandos import MudarTracos
    from test_gui_vistas_de_mapa import abrir

    fonte, traco, tempo = plotado
    outro = janela.area.plotar_canal(fonte, 1)
    janela.projeto.pilha.push(MudarTracos([outro], faixa=1))
    qtbot.waitUntil(lambda: len(tempo.faixas) == 2, timeout=5_000)
    espectrograma = abrir(janela, qtbot, "espectrograma")
    janela.area.ativar_vista(tempo.vista)
    primeira, segunda = (tempo.faixas[n] for n in sorted(tempo.faixas))
    vistos = []
    tempo.miraMudou.connect(vistos.append)
    centro = primeira.getViewBox().sceneBoundingRect().center()
    tempo._mira_movida(centro)
    x = primeira.getViewBox().mapSceneToView(centro).x()
    linha = tempo.mira._linhas[segunda.getViewBox()]
    assert linha.isVisible() and linha.value() == pytest.approx(x)
    assert (
        not tempo.mira._linhas.get(primeira.getViewBox(), linha).isVisible()
        or primeira.getViewBox() not in tempo.mira._linhas
    )
    assert vistos[-1] == pytest.approx(x)
    if espectrograma._caixa_ligada is not None:  # o espectrograma segue o tempo da vista
        (linha_dela,) = espectrograma._mira._linhas.values()
        assert linha_dela.isVisible() and linha_dela.value() == pytest.approx(x)
    tempo._mira_movida(None)
    assert math.isnan(vistos[-1]) and not linha.isVisible()
