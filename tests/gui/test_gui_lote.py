"""A análise em lote (``dados/lote.py`` e o "Análise em lote…" da janela): as capturas da pasta e das subpastas,
os índices de cada captura e canal iguais aos das vistas, a ordem no tempo, o CSV, a tendência e o duplo clique que
abre a captura. Sem tela."""

import datetime

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados import lote  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

FS = 200_000.0
N = 200_000


def _captura(caminho, thd, afundar=False, inicio=1_700_000_000):
    t = np.arange(N) / FS
    v = 1.6 * (np.sin(2 * np.pi * 60 * t) + thd * np.sin(2 * np.pi * 180 * t))
    if afundar:
        v[100_000:110_000] *= 0.5
    caminho.parent.mkdir(parents=True, exist_ok=True)
    return escrever_bin(caminho, [v, 0.5 * v], grandezas=(0, 1), versao=9, timestamp_unix=inicio)


@pytest.fixture
def pasta(tmp_path):
    _captura(tmp_path / "dia1" / "a.bin", 0.03)
    _captura(tmp_path / "dia2" / "b.bin", 0.06, afundar=True, inicio=1_700_086_400)  # um dia depois
    (tmp_path / "dia2" / "b.h5").write_bytes(b"")  # a exportação do b.bin: fica de fora
    (tmp_path / "notas.txt").write_text("x", encoding="utf-8")
    return tmp_path


def test_as_capturas_e_os_indices(pasta):
    caminhos = lote.capturas_da_pasta(pasta)
    assert [c.name for c in caminhos] == ["a.bin", "b.bin"]
    assert lote.capturas_da_pasta(pasta, recursivo=False) == []
    linhas = lote.calcular(caminhos)
    assert [(linha.arquivo, linha.canal) for linha in linhas] == [
        ("a.bin", 0),
        ("a.bin", 1),
        ("b.bin", 0),
        ("b.bin", 1),
    ]
    a0, _a1, b0, _b1 = linhas
    assert a0.thd_p95 == pytest.approx(0.03, rel=0.02) and b0.thd_p95 == pytest.approx(0.06, rel=0.02)
    assert a0.frequencia_hz == pytest.approx(60, abs=0.01) and a0.integridade == "confere"
    assert a0.eventos == _a1.eventos == 0 and b0.eventos >= 1 and b0.marcadas >= 1
    assert a0.inicio is not None and b0.inicio is not None
    assert (b0.inicio - a0.inicio).days == 1
    csv = lote.em_csv(linhas)
    assert csv.splitlines()[0].startswith("arquivo;caminho;inicio") and "0,03" in csv.splitlines()[1]
    curto = lote.calcular_captura(caminhos[0], canais=[0], limite_s=0.5)
    assert len(curto) == 1 and curto[0].duracao_s == pytest.approx(0.5)


@pytest.fixture(scope="module")
def campanha(tmp_path_factory):
    """Dois dias com uma captura de 0,4 s por hora (o relógio em UTC): uma emissão em 20 kHz de 0,1 V RMS, e de 0,5 V das 18 h às
    22 h. Em 9 kHz, 0,2 V sempre."""
    pasta = tmp_path_factory.mktemp("campanha")
    t = np.arange(80_000) / FS
    for hora in range(48):
        forte = 0.5 if 18 <= hora % 24 < 22 else 0.1
        v = np.sin(2 * np.pi * 60 * t) + np.sqrt(2) * (
            forte * np.sin(2 * np.pi * 20_000 * t) + 0.2 * np.sin(2 * np.pi * 9_100 * t)
        )
        inicio = 1_700_006_400 + 3600 * hora  # 2023-11-15 00:00 UTC
        escrever_bin(pasta / f"h{hora:02d}.bin", [v], canais=(0,), grandezas=(0,), fs_total=200_000,
                     sondas=("",), versao=9, timestamp_unix=inicio)  # fmt: skip
    return pasta


def test_a_campanha_de_dois_dias_da_os_percentis_esperados(campanha):
    campanhas = lote.Campanhas(600.0)
    lote.calcular(lote.capturas_da_pasta(campanha), campanhas=campanhas)
    ((chave, c),) = campanhas.prontas().items()
    assert (chave.canal, chave.unidade) == (0, "V") and len(c.niveis) == 48
    assert np.all(np.diff(c.inicios_s) == 3600) and c.cobertura == pytest.approx(0.4 / 600)
    k20, k9 = c.banda(20_050), c.banda(9_050)
    # o tom de 20 kHz cai na divisa de duas bandas: somadas
    nivel = np.hypot(c.niveis[:, k20], c.niveis[:, k20 - 1])
    assert np.percentile(nivel, 95) == pytest.approx(0.5, rel=0.01)  # 8 de 48 horas: 16,7 % do tempo
    assert np.percentile(nivel, 80) == pytest.approx(0.1, rel=0.01)
    assert c.percentil(95)[k9] == pytest.approx(0.2, rel=0.01) and c.percentil(50)[k9] == pytest.approx(0.2, rel=0.01)
    mapa = c.mapa_por_hora(datetime.UTC)
    de_20k = np.hypot(mapa[:, k20], mapa[:, k20 - 1])
    assert de_20k == pytest.approx([0.5 if 18 <= h < 22 else 0.1 for h in range(24)], rel=0.01)


def test_as_abas_da_campanha(qapp, config_limpa, qtbot, campanha, tmp_path):
    criar_aplicacao([], tema="escuro")
    janela = JanelaPrincipal()
    destinos = [tmp_path / f"{n}.csv" for n in ("percentis", "duracao", "horas")]
    janela.controle.dialogos = DialogosFalsos()
    janela.show()
    try:
        dialogo = janela.analise_em_lote(campanha)
        dialogo.calcular()
        abas = dialogo.campanha
        qtbot.waitUntil(lambda: abas.numeros is not None, timeout=60_000)
        assert "48 intervalos" in abas.resumo.text() and abas.controles.isHidden()
        n = abas.numeros
        assert list(n.por_banda) == ["Máximo", "CP99", "CP95", "CP50"] and n.por_hora.shape[0] == 24
        for i, destino in enumerate(destinos):
            abas.abas.setCurrentIndex(i + 1)
            assert dialogo.exportar(destino) == destino
        percentis, duracao, horas = (d.read_text(encoding="utf-8").splitlines() for d in destinos)
        assert percentis[0] == "banda_hz;Máximo (V);CP99 (V);CP95 (V);CP50 (V)"
        assert len(percentis) == len(n.campanha.centros_hz) + 1 == len(horas) and len(duracao) == 49
        abas.banda.setText("20,05 kHz")
        abas.banda.editingFinished.emit()
        qtbot.waitUntil(lambda: abas.numeros is not n and abas.numeros is not None, timeout=10_000)
        assert abas.numeros.duracao[0] < n.duracao[0]
        abas.banda.setText("500")  # abaixo da primeira banda: o erro vai para o resumo
        abas.banda.editingFinished.emit()
        qtbot.waitUntil(lambda: "nenhuma banda" in abas.resumo.text(), timeout=10_000)
        abas.banda.setText("0")
        abas.banda.editingFinished.emit()
        abas.cobertura.setValue(50)
        qtbot.waitUntil(lambda: "Nenhum intervalo" in abas.resumo.text(), timeout=10_000)
        dialogo.close()
    finally:
        janela.projeto.pilha.setClean()
        janela.close()
        janela.deleteLater()


def test_o_dialogo_da_janela(qapp, config_limpa, qtbot, pasta, tmp_path):
    criar_aplicacao([], tema="escuro")
    janela = JanelaPrincipal()
    janela.controle.dialogos = DialogosFalsos(str(tmp_path / "lote.csv"))
    janela.show()
    try:
        dialogo = janela.analise_em_lote(pasta)
        tarefa = dialogo.calcular()
        qtbot.waitUntil(lambda: tarefa.estado == "concluida" and bool(dialogo.linhas), timeout=30_000)
        assert dialogo.tabela.rowCount() == 4 and "2 capturas" in dialogo.estado.text()
        serie = dialogo.series("thd_p95")
        assert len(serie) == 2 and all(len(x) == 2 for x, _y in serie.values())
        assert list(serie.values())[0][1] == pytest.approx([3.0, 6.0], rel=0.02)
        assert dialogo.exportar().read_text(encoding="utf-8").count("\n") == 5
        dialogo.tabela.cellDoubleClicked.emit(2, 0)
        qtbot.waitUntil(lambda: len(janela.projeto.fontes) == 1, timeout=10_000)
        assert janela.projeto.fontes[0].nome == "b.bin"
        dialogo.close()
    finally:
        janela.projeto.pilha.setClean()
        janela.close()
        janela.deleteLater()
