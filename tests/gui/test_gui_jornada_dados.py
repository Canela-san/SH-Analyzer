"""A exportação dos dados pela janela (F5.5; FG-07): o botão da vista abre o diálogo, que diz o que vai sair e o que
não dá (os cursores desligados, nenhuma transformação), pergunta onde e grava numa tarefa; o arquivo volta igual aos
valores do traço, com a proveniência ao lado; o diálogo lembra a escolha; um traço com transformações sai como na
tela (a materialização), sem elas (o canal) ou em códigos do ADC."""

import json

import h5py
import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

import scipy.io  # noqa: E402
from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from hdf5_dos_testes import atributo, dataset  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.areas.analise.exportar_dados import PedidoDeDados  # noqa: E402
from sh_analyzer_gui.dados.cadeia import Cadeia, Filtro  # noqa: E402
from sh_analyzer_gui.dados.exportar_dados import OpcoesDosDados  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.modelo.comandos import MudarTracos  # noqa: E402
from supraharmonicos import api  # noqa: E402
from test_gui_jornada_figura import _plotar  # noqa: E402

ESPERA_MS = 30_000
TAXA = 400_000
N = 20_000
PA = Cadeia((Filtro("passa_altas", (1000.0,), 4),))


@pytest.fixture
def janela(qapp, config_limpa):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _abrir(janela, qtbot, pasta, *canais):
    t = np.arange(N) / (TAXA / 2)
    v = 3.0 * np.sin(2 * np.pi * 60 * t) + 0.3 * np.sin(2 * np.pi * 3000 * t)
    i = 1.0 * np.sin(2 * np.pi * 60 * t - 0.5)
    pasta.mkdir(parents=True, exist_ok=True)
    assert janela.controle.abrir_capturas([escrever_bin(pasta / "rede.bin", [v, i], canais=(1, 3), versao=9)])
    (fonte,) = janela.projeto.fontes
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=ESPERA_MS)
    for numero in canais:
        _plotar(janela, fonte, numero)
    vista = janela.area.vista_ativa()
    widget = janela.area.widget_da_vista(vista)
    qtbot.waitUntil(
        lambda: len(vista.tracos) == len(canais) and widget.janela_de_tempo() is not None, timeout=ESPERA_MS
    )
    return fonte, vista, widget


def _em_unidades(canal, inicio=0, fim=None):
    return canal.amostras[inicio:fim].astype(np.float64) * canal.escala + canal.deslocamento


def _exportar_pelo_dialogo(janela, qtbot, dialogo, destino):
    janela.controle.dialogos = DialogosFalsos(destino)
    with qtbot.waitSignal(janela.area.dadosExportados, timeout=ESPERA_MS) as sinal:
        qtbot.mouseClick(dialogo.exportar, Qt.MouseButton.LeftButton)
    return sinal.args[0]


def test_exportar_os_dados_pela_janela(janela, qtbot, tmp_path):
    fonte, vista, widget = _abrir(janela, qtbot, tmp_path / "dados", 1, 3)
    area = janela.area
    (tmp_path / "saida").mkdir()

    # 1. O diálogo: o CSV e a janela, por padrão; sem cursores e sem transformações, essas opções dizem por quê.
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = area.dialogo_de_dados
    assert dialogo is not None and dialogo.isVisible() and dialogo.exportar.isEnabled()
    assert not dialogo.regiao.botao(1).isEnabled() and "cursores" in dialogo.regiao.botao(1).toolTip()
    assert not dialogo.transformacoes.isEnabled()
    assert dialogo.separador.isEnabled() and dialogo.resumo.text().startswith("2 coluna(s)")

    # 2. A captura inteira em HDF5: o arquivo (a extensão entra sozinha), os valores e a captura de onde vieram.
    dialogo.formato.botao(1).click()
    assert not dialogo.separador.isEnabled() and dialogo.separador.toolTip() == "Só no CSV"
    dialogo.regiao.botao(2).click()
    assert "20 000 linhas" in dialogo.resumo.text()
    h5 = _exportar_pelo_dialogo(janela, qtbot, dialogo, tmp_path / "saida" / "rede")
    assert h5 == tmp_path / "saida" / "rede.h5" and area.dialogo_de_dados is None
    canais = [fonte.canal(1), fonte.canal(3)]
    with h5py.File(h5) as f5:
        np.testing.assert_array_equal(dataset(f5, "valores")[:], np.column_stack([_em_unidades(c) for c in canais]))
        assert list(atributo(f5, "nomes")) == [t.receita.nome for t in vista.tracos]
        assert f5["captura"].attrs["cabecalho_versao"] == 9
    p = json.loads((tmp_path / "saida" / "rede.proveniencia.json").read_text(encoding="utf-8"))
    assert p["dados"]["regiao"] == "captura inteira" and p["dados"]["linhas"] == N
    assert p["fontes"][0]["crc32_amostras"] == fonte.fonte.captura.cabecalho.crc32_amostras
    assert p["comandos_da_cli"][0]["comando"].startswith("adc_tool.py ")

    # 3. O diálogo lembra; a janela visível em CSV, com o tempo de cada linha.
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = area.dialogo_de_dados
    assert dialogo is not None
    assert (dialogo.formato.escolhida, dialogo.regiao.escolhida) == (1, 2)
    dialogo.formato.botao(0).click()
    dialogo.regiao.botao(0).click()
    a, b = widget.janela_de_tempo()
    csv = _exportar_pelo_dialogo(janela, qtbot, dialogo, tmp_path / "saida" / "janela.csv")
    linhas = [x for x in csv.read_text(encoding="utf-8").splitlines() if not x.startswith("#")][1:]
    tabela = np.array([[float(v.replace(",", ".")) for v in x.split(";")] for x in linhas])
    i0 = max(0, int(np.ceil(a * canais[0].taxa_hz - 1e-9)))  # a janela pode começar antes da captura
    assert tabela[0, 0] == pytest.approx(i0 / canais[0].taxa_hz, abs=1e-12) and tabela[-1, 0] <= b + 1e-12
    np.testing.assert_allclose(tabela[:, 1], _em_unidades(canais[0], i0, i0 + len(tabela)), rtol=1e-14, atol=1e-15)

    # 4. Entre os cursores, em NPZ, direto (sem o diálogo).
    widget.cursores = [0.02, 0.01]
    npz = tmp_path / "saida" / "cursores.npz"
    with qtbot.waitSignal(area.dadosExportados, timeout=ESPERA_MS):
        area.exportar_dados(vista, PedidoDeDados(OpcoesDosDados("npz"), "cursores"), npz)
    with np.load(npz) as z:
        assert z["valores"].shape == (round(0.01 * canais[0].taxa_hz) + 1, 2)
        assert float(z["t0_s"]) == pytest.approx(0.01)


def test_os_originais_por_padrao_e_as_transformacoes_a_pedido(janela, qtbot, tmp_path):
    """DAD-03: sem mexer em nada, sai o original; com a opção, os números da tela."""
    fonte, vista, _widget = _abrir(janela, qtbot, tmp_path / "dados", 1, 3)
    area = janela.area
    traco, outro = vista.tracos
    janela.projeto.pilha.push(MudarTracos([traco], cadeia=PA))
    canal = fonte.canal(1)

    # 1. O diálogo abre nos originais, com as duas opções desmarcadas.
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = area.dialogo_de_dados
    assert dialogo.transformacoes.isEnabled() and not dialogo.transformacoes.isChecked()
    assert not dialogo.com_filtro.isChecked() and not dialogo.filtro.isVisible()
    assert dialogo.o_que_sai.text() == "Os dados originais, como a captura os gravou."
    dialogo.formato.botao(3).click()
    dialogo.regiao.botao(2).click()
    original = _exportar_pelo_dialogo(janela, qtbot, dialogo, tmp_path / "original.npz")
    with np.load(original) as z:
        np.testing.assert_array_equal(z["valores"][:, 0], _em_unidades(canal))
        assert z["dados_originais"] and "aviso" not in z
    p = json.loads((tmp_path / "original.proveniencia.json").read_text(encoding="utf-8"))
    assert p["dados"]["dados_originais"] is True
    assert p["colunas"][0]["receita"]["etapas_nao_aplicadas"] and p["comandos_da_cli"][0]["comando"]

    # 2. Com as transformações: o diálogo diz quais, o nome sugerido também, e saem os números da tela.
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = area.dialogo_de_dados
    dialogo.transformacoes.click()
    assert dialogo.o_que_sai.text().splitlines() == [
        f"{traco.receita.nome}: Passa-altas de 1 kHz, ordem 4",
        f"{outro.receita.nome}: os dados originais",
    ]
    tela = _exportar_pelo_dialogo(janela, qtbot, dialogo, tmp_path / "tela.npz")
    estado = janela.materializacoes.acompanhar("teste", fonte, 1, PA)
    qtbot.waitUntil(lambda: estado.pronta is not None, timeout=ESPERA_MS)
    with np.load(tela) as z:
        np.testing.assert_allclose(z["valores"][:, 0], estado.pronta.amostras, atol=1e-6)
        np.testing.assert_array_equal(z["valores"][:, 1], _em_unidades(fonte.canal(3)))
        assert json.loads(str(z["transformacoes_por_coluna"][0]))[0]["tipo"] == "filtro"
        assert not z["dados_originais"] and "não estão neste arquivo" in str(z["aviso"])

    # 3. O diálogo lembra o formato e a região, e nunca as transformações.
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = area.dialogo_de_dados
    assert (dialogo.formato.escolhida, dialogo.regiao.escolhida) == (3, 2)
    assert not dialogo.transformacoes.isChecked() and not dialogo.com_filtro.isChecked()
    # Os códigos do ADC nunca são transformados: as opções desligam.
    dialogo.transformacoes.click()
    dialogo.valores.botao(1).click()
    assert not dialogo.transformacoes.isEnabled() and not dialogo.com_filtro.isEnabled()
    assert not dialogo.pedido().transformacoes
    dialogo.reject()

    # 4. Os códigos do ADC, em MAT: o tipo da captura e a escala para a unidade.
    crus = tmp_path / "crus.mat"
    with qtbot.waitSignal(area.dadosExportados, timeout=ESPERA_MS):
        area.exportar_dados(vista, PedidoDeDados(OpcoesDosDados("mat", crus=True), "inteira"), crus)
    m = scipy.io.loadmat(crus, spmatrix=False)
    assert m["amostras"].dtype == canal.amostras.dtype
    np.testing.assert_array_equal(m["amostras"][:, 0], canal.amostras)
    assert m["escala_por_coluna"][0, 0] == canal.escala


def test_um_filtro_so_desta_exportacao(janela, qtbot, tmp_path):
    """DAD-03: um filtro escolhido no diálogo, sem mudar a vista; as bordas do trecho são as da captura inteira
    filtrada, e a captura derivada entra no projeto."""
    fonte, vista, widget = _abrir(janela, qtbot, tmp_path / "dados", 1)
    area, (traco,) = janela.area, vista.tracos
    inteira = api.filtrar(_em_unidades(fonte.canal(1)), TAXA / 2, "passa_baixas", (500.0,), 4)

    widget.mostrar_tempo(0.04, 0.06)
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = area.dialogo_de_dados
    assert not dialogo.transformacoes.isEnabled()  # nenhum traço tem
    dialogo.com_filtro.click()
    assert dialogo.filtro.isVisible() and "Passa-altas de 2 kHz, ordem 5" in dialogo.o_que_sai.text()
    dialogo.filtro._trocar(Filtro("passa_baixas", (500.0,), 4), "")
    qtbot.waitUntil(lambda: dialogo.filtro._cartao.etapa.filtro == "passa_baixas", timeout=ESPERA_MS)
    assert "Passa-baixas de 500 Hz, ordem 4" in dialogo.o_que_sai.text()
    assert dialogo.o_que_sai.text().endswith("não vão neste arquivo.")
    dialogo.formato.botao(3).click()
    npz = _exportar_pelo_dialogo(janela, qtbot, dialogo, tmp_path / "filtrado.npz")
    with np.load(npz) as z:
        i0 = round(float(z["t0_s"]) * TAXA / 2)
        np.testing.assert_allclose(z["valores"][:, 0], inteira[i0 : i0 + len(z["valores"])], atol=1e-9)
    p = json.loads((tmp_path / "filtrado.proveniencia.json").read_text(encoding="utf-8"))
    assert p["dados"]["transformados"] == [traco.receita.nome]
    assert p["colunas"][0]["receita"]["so_nesta_exportacao"] and traco.receita.cadeia.vazia

    # A captura derivada (TR-08) com o filtro, que entra no projeto e diz de onde veio.
    derivada = tmp_path / "filtrada.derivada.h5"
    pedido = PedidoDeDados(OpcoesDosDados("captura"), "inteira", filtro=Filtro("passa_baixas", (500.0,), 4))
    with qtbot.waitSignal(area.dadosExportados, timeout=ESPERA_MS):
        area.exportar_dados(vista, pedido, derivada)
    nova = janela.projeto.fontes[-1]
    assert nova.nome == "filtrada.derivada.h5" and "PB 500 Hz" in nova.fonte.captura.hdf5.importado_de
    um_codigo = np.ptp(inteira) / 52_428
    assert np.max(np.abs(api.sinal_do_canal(nova.fonte.captura, 0) - inteira)) <= um_codigo


def test_um_corte_que_nao_cabe_e_recusado(janela, qtbot, tmp_path):
    _fonte, vista, _widget = _abrir(janela, qtbot, tmp_path / "dados", 1)
    qtbot.mouseClick(janela.botao_exportar_dados, Qt.MouseButton.LeftButton)
    dialogo = janela.area.dialogo_de_dados
    dialogo.com_filtro.click()
    campo = dialogo.filtro._cartao.cortes[0]
    campo.setText("150 kHz")  # a Nyquist é 100 kHz
    campo.editingFinished.emit()
    assert dialogo.pedido().filtro.cortes == (2000.0,)  # o campo fica marcado, e o filtro não muda
    dialogo.reject()
    pedido = PedidoDeDados(OpcoesDosDados("npz"), "inteira", filtro=Filtro("passa_altas", (150_000.0,), 4))
    assert janela.area.exportar_dados(vista, pedido, tmp_path / "x.npz") is None
