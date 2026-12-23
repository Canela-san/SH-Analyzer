"""As vistas das bandas IEC e do espectrograma (F2.6): os números são os da ``api`` (e esta, os do ``adc_tool
--bandas-iec``), a tabela na ordem da estatística, o tempo ligado ao da vista de tempo, as opções com desfazer e o
pedido novo que cancela o anterior. Sem tela."""

import json
import threading

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.componentes.numeros import ler_numero  # noqa: E402
from sh_analyzer_gui.dados import espectros as esp  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.servicos.memoria import MemoriaDosResultados  # noqa: E402
from supraharmonicos import api  # noqa: E402

FS = 200_000.0
N = 400_000


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    qtbot.waitExposed(j)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


@pytest.fixture
def plotado(janela, qtbot, tmp_path):
    t = np.arange(N) / FS
    v = (
        3.0 * np.sin(2 * np.pi * 50 * t)
        + 0.05 * np.sin(2 * np.pi * 9_050 * t) * (t > 1.0)
        + np.random.default_rng(9).normal(0, 1e-3, N)
    )
    caminho = escrever_bin(tmp_path / "c.bin", [v, 0.5 * v], grandezas=(0, 1), versao=9)
    (fonte,) = janela.controle.abrir_capturas([caminho])
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=10_000)
    traco = janela.area.plotar_canal(fonte, 0)
    return fonte, traco, janela.area.widget_da_vista(janela.vista_ativa())


def abrir(janela, qtbot, acao):
    janela.acoes[acao].trigger()
    w = janela.area.widget_da_vista(janela.vista_ativa())
    qtbot.waitUntil(lambda: w.resultado is not None, timeout=10_000)
    return w


def test_as_bandas_sao_as_da_api_com_a_tabela_e_o_tempo_ligado(janela, qtbot, plotado):
    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "bandas")
    assert w.vista.tipo == "bandas" and w.vista.nome == "Bandas IEC"
    esperado = api.bandas_iec(api.sinal_do_canal(fonte.fonte.captura, 0), FS, esp.OpcoesDasBandas().parametros)
    # Os códigos escalados e os volts arredondam diferente: ~1e-12 nas bandas fracas.
    np.testing.assert_allclose(w.resultado.bandas.niveis, esperado.bandas.niveis, rtol=1e-11)
    p95 = esperado.bandas.estatisticas()["p95"]
    assert w.linhas()[0][0] == esperado.bandas.centros_hz[int(np.argmax(p95))] == 9100.0  # o tom de 9 050 Hz
    assert w.tabela.rowCount() == len(esperado.bandas.centros_hz) and w.tabela.item(0, 0).text() == "9,1 kHz"
    # O mapa no tempo da vista de tempo: o tom só depois de 1 s; e o zoom de lá vem para cá.
    retangulo = w.imagem.mapRectToParent(w.imagem.boundingRect())
    assert retangulo.left() == pytest.approx(0.0) and retangulo.right() == pytest.approx(2.0, abs=1e-9)
    tempo.faixas[0].getViewBox().setXRange(0.5, 1.5, padding=0)
    x0, x1 = w.grafico.getViewBox().viewRange()[0]
    assert (x0, x1) == pytest.approx((0.5, 1.5), abs=1e-6)


def test_a_ordem_da_tabela_e_a_sincronizacao_com_desfazer(janela, qtbot, plotado):
    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "bandas")
    pilha = janela.projeto.pilha
    w.estatistica.botao(3).click()  # o mínimo
    qtbot.waitUntil(lambda: w.opcoes_calculadas == w.opcoes, timeout=10_000)
    minimos = [est["minimo"] for _, est in w.linhas()]
    assert minimos == sorted(minimos, reverse=True)
    w.sincronizar.click()
    qtbot.waitUntil(lambda: w.opcoes_calculadas == w.opcoes, timeout=10_000)
    assert w.resultado.bandas.sincronizada and "sincronizadas" in w.info.text()
    pilha.undo()
    qtbot.waitUntil(lambda: w.opcoes_calculadas == w.opcoes, timeout=10_000)
    assert not w.resultado.bandas.sincronizada and not w.sincronizar.isChecked()
    pilha.undo()
    assert w.opcoes.estatistica == "p95"


def test_o_espectrograma_e_o_da_api_e_a_faixa_dinamica(janela, qtbot, plotado):
    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "espectrograma")
    esperado = api.espectrograma(api.sinal_do_canal(fonte.fonte.captura, 0), FS, esp.OpcoesDoEspectrograma().parametros)
    np.testing.assert_allclose(w.resultado.db, esperado.db, rtol=0, atol=1e-9)
    topo = float(np.max(esperado.db))
    assert w.barra_de_cores.levels() == pytest.approx((topo - 80.0, topo))
    w.faixa.setText("60")
    w.faixa.editingFinished.emit()
    assert w.opcoes.faixa_dinamica_db == 60.0 and w.barra_de_cores.levels() == pytest.approx((topo - 60.0, topo))
    assert "colunas" in w.info.text()
    w.grafico.getViewBox().setYRange(9_000, 9_100, padding=0)  # com zoom, o topo é o da faixa à vista
    k = (esperado.freqs_hz >= 8_999) & (esperado.freqs_hz <= 9_300)
    assert topo - 20 > w.barra_de_cores.levels()[1] >= float(np.max(esperado.db[:, k])) - 1e-6


def test_o_pedido_novo_cancela_o_anterior(janela, qtbot, plotado):
    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "espectrograma")
    soltar = threading.Event()
    conta = w._conta

    def lenta(trecho, progresso, cancelado):
        while not soltar.wait(0.01):
            if cancelado():
                raise api.Cancelado()
        return conta(trecho, progresso, cancelado)

    w._conta = lenta
    w.memoria = MemoriaDosResultados()  # força a conta (o mesmo trecho não seria refeito)
    w._chave_calculada = None
    w._calcular()
    primeira = w._tarefa
    w._chave_calculada = None
    w._calcular()
    qtbot.waitUntil(lambda: primeira.estado == "cancelada", timeout=5_000)
    soltar.set()
    qtbot.waitUntil(lambda: w._tarefa is None, timeout=10_000)


def test_os_harmonicos_sao_os_da_api_com_as_barras_e_os_indices(janela, qtbot, plotado):
    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "harmonicos")
    assert w.vista.tipo == "harmonicos" and w.opcoes.trecho == "janela"
    t0, t1 = tempo.janela_de_tempo()
    a, b = int(min(max(round(t0 * FS), 0), N)), int(min(max(round(t1 * FS), 0), N))
    esperado = api.harmonicos(api.sinal_do_canal(fonte.fonte.captura, 0, a, b), FS).tabela
    tab = w.resultado.tabela
    assert (tab.f0_hz, tab.n_ciclos, tab.thds_pct) == (esperado.f0_hz, esperado.n_ciclos, esperado.thds_pct)
    assert len(tab.harmonicos) == 40 and w.tabela.rowCount() == 40
    ordens, alturas = w.valores()
    np.testing.assert_allclose(
        alturas,
        [100 * h.rms_subgrupo / esperado.harmonicos[0].rms_subgrupo for h in esperado.harmonicos[1:]],
        rtol=1e-12,
    )
    assert list(ordens) == list(range(2, 41))
    assert "THDS" in w.info.text() and f"{esperado.n_ciclos} ciclos" in w.info.text()
    pilha = janela.projeto.pilha
    w.escala.botao(1).click()  # o valor RMS
    w.grandeza.botao(2).click()  # a componente
    _, alturas = w.valores()
    np.testing.assert_allclose(alturas, [h.rms for h in esperado.harmonicos[1:]], rtol=1e-12)
    assert "valor RMS (V)" in w.grafico.getAxis("left").rotulo
    w.ordem.setValue(10)
    qtbot.waitUntil(lambda: w.opcoes_calculadas == w.opcoes, timeout=10_000)
    assert len(w.resultado.tabela.harmonicos) == 10
    for _ in range(3):
        pilha.undo()
    qtbot.waitUntil(lambda: w.opcoes_calculadas == w.opcoes, timeout=10_000)
    assert w.opcoes == type(w.opcoes)(vista_de_tempo=tempo.vista.id) and len(w.resultado.tabela.harmonicos) == 40


def test_os_cursores_nos_mapas_e_nos_harmonicos_vao_para_as_medidas(janela, qtbot, plotado):
    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "espectrograma")
    tabela = janela.tabela_de_medidas
    assert not w.cursores.ligados
    w.acao_cursores.setChecked(True)
    w.cursores.mover(0, 0.5)
    w.cursores.mover(1, 1.0)
    assert "Δt 500 ms" in tabela.resumo.text() and "1/Δt 2 Hz" in tabela.resumo.text()
    h = abrir(janela, qtbot, "harmonicos")
    h.acao_cursores.setChecked(True)
    h.cursores.mover(0, 3.0)
    h.cursores.mover(1, 7.2)
    assert "ordem 3 → ordem 7" in tabela.resumo.text() and tabela.tabela.rowCount() == 1
    assert h.cursores.andar(1, 1.0) and "ordem 3 → ordem 8" in tabela.resumo.text()


def test_o_limite_nas_bandas_a_margem_e_o_editor(janela, qtbot, plotado, monkeypatch):
    from sh_analyzer_gui.configuracao import pasta_dos_limites
    from sh_analyzer_gui.dados import limites as lim

    fonte, traco, tempo = plotado
    w = abrir(janela, qtbot, "bandas")
    assert w.perfil.isHidden() and w.tabela.columnCount() == 5
    # O tom de 9 050 Hz tem ~0,035 V na banda de 9,1 kHz (≈ 91 dBµV): um limite de 80 dBµV o pega.
    curva = lim.CurvaLimite("inventada", ((2_000, 80.0), (99_000, 80.0)), fonte="pontos do teste")
    lim.salvar(curva, pasta_dos_limites())
    w._refazer_limites()
    w._limite_escolhido(w.limite.findText("inventada"))
    qtbot.waitUntil(lambda: w.opcoes_calculadas == w.opcoes, timeout=10_000)
    assert w.opcoes.limite == curva and not w.perfil.isHidden()
    assert w.tabela.columnCount() == 7 and w.tabela.horizontalHeaderItem(6).text() == "margem do P95 (dB)"
    assert w.tabela.item(0, 0).text() == "9,1 kHz" and ler_numero(w.tabela.item(0, 6).text()) < 0
    assert "1 de" in w.info.text() and "acima do limite" in w.info.text()
    # Um traço em ampères com um limite de tensão: sem margem, e a vista diz por quê.
    monkeypatch.setattr(w, "traco_unidade", lambda: "A")
    w._desenhar()
    w._mostrar_info()
    assert w.tabela.columnCount() == 5 and "o traço está em A" in w.info.text()
    monkeypatch.undo()
    janela.projeto.pilha.undo()
    assert w.opcoes.limite is None and w.tabela.columnCount() == 5
    # O editor: colar da planilha e salvar põe a curva na lista da vista.
    dialogo = w.editar_limites()
    dialogo.nova()
    dialogo.nome.setText("colada")
    assert dialogo.colar("9000;66\n150000;56\n") == 2
    assert dialogo.salvar() is not None
    assert w.limite.findText("colada") > 0
    dialogo.lista.setCurrentRow([dialogo.lista.item(k).text() for k in range(dialogo.lista.count())].index("colada"))
    assert dialogo.apagar(perguntar=False) and w.limite.findText("colada") < 0
    dialogo.close()


@pytest.fixture
def varredura(janela, qtbot, tmp_path):
    """Um sinal que varre de 20 a 60 kHz em 1 s, plotado 2 s depois do zero, com o espectrograma aberto."""
    from supraharmonicos.api import sinteticos as sin

    tom = sin.Tom(20_000, 0.5, ate_hz=60_000)
    sinal = sin.SinalSintetico(taxa_hz=200_000.0, duracao_s=1.0, ruido_rms=0.02, tons=(tom,))
    destino = sin.gravar((sin.CanalSintetico("V_A", sinal),), tmp_path / "varre.h5")
    fonte = janela.controle.abrir_capturas([destino])[0]
    traco = janela.area.plotar_canal(fonte, 0, deslocamento_s=2.0)
    return abrir(janela, qtbot, "espectrograma"), traco, lambda t: sinal.frequencia_do_tom(tom, t - 2.0)


def test_a_crista_segue_a_emissao_e_vira_uma_fonte_no_mesmo_instante(janela, qtbot, varredura, tmp_path):
    w, _traco, certo = varredura
    assert w.crista.isHidden() and w.crista.crista is None
    w.grafico.getViewBox().setYRange(15_000, 70_000, padding=0)
    conta = w._chave_calculada
    w.acao_crista.setChecked(True)
    qtbot.waitUntil(lambda: w.crista.crista is not None, timeout=10_000)
    c = w.crista.crista
    assert w._chave_calculada == conta  # o espectrograma não foi refeito
    assert w.opcoes.crista.faixa_hz == (15_000.0, 70_000.0) and not w.crista.isHidden()
    x, y = w.crista.caminho.getData()
    assert c is not None
    assert np.abs(y - certo(x)).max() < 150 and c.presente.all()
    assert "crista de" in w.info.toolTip() + w.info.text()

    w.acao_cursores.setChecked(True)
    w.cursores.posicoes = (2.25, 2.75)
    f1, f2, _d = w.medidas().linhas[0].textos
    assert f1.startswith("30") and f2.startswith("50") and "f (Hz)" in w.medidas().planilha

    novo = janela.area.crista_vira_fonte(w, tmp_path / "crista.h5")
    fonte = janela.projeto.fonte(novo.receita.fonte)
    assert fonte.canal(novo.receita.canal).unidade == "Hz"
    canal = fonte.canal(novo.receita.canal)
    valores = api.sinal_do_canal(fonte.fonte.captura, canal.numero)
    t = novo.receita.deslocamento_s + np.arange(len(valores)) / canal.taxa_hz
    assert np.abs(valores - certo(t))[:-1].max() < 150


def test_a_crista_vai_e_volta_no_projeto_e_desfaz(janela, qtbot, varredura):
    w = varredura[0]
    assert "crista" not in w.opcoes.para_dict()  # um projeto sem ela abre nas versões anteriores
    w.grafico.getViewBox().setYRange(15_000, 70_000, padding=0)
    w.acao_crista.setChecked(True)
    w.crista.largura.setText("1,5 kHz")
    w.crista.largura.editingFinished.emit()
    w.crista.so_o_que_muda.click()
    o = w.opcoes
    assert o.crista.largura_hz == 1500.0 and o.crista.so_o_que_muda
    assert esp.OpcoesDoEspectrograma.de_dict(json.loads(json.dumps(o.para_dict()))) == o
    w.crista.regiao.setRegion((16_000, 50_000))  # como no arrasto
    assert w.opcoes.crista.faixa_hz == (16_000.0, 50_000.0)
    w.crista.de.setText("80 kHz")  # depois do fim: recusada, e o campo volta
    w.crista.de.editingFinished.emit()
    assert w.opcoes.crista.faixa_hz == (16_000.0, 50_000.0) and w.crista.de.valor == 16_000.0
    for _ in range(4):
        janela.projeto.pilha.undo()
    assert w.opcoes.crista is None and not w.acao_crista.isChecked() and w.crista.isHidden()
    with pytest.raises(esp.OpcoesInvalidas, match="começo antes"):
        esp.OpcoesDaCrista((5.0, 1.0), 10.0)
