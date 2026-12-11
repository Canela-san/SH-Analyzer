"""O gerador de sinais na interface (CIE-07): os modelos, a tabela de números, a prévia, o que não serve e a captura
gravada que abre no projeto com os valores pedidos. Sem tela."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtWidgets import QTableWidgetItem  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.componentes.numeros import NumeroInvalido  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from supraharmonicos import api  # noqa: E402
from supraharmonicos.api import sinteticos as sin  # noqa: E402

ESPERA_MS = 20_000


@pytest.fixture
def janela(qapp, config_limpa, qtbot, tmp_path, monkeypatch):
    criar_aplicacao([], tema="escuro")
    monkeypatch.setattr(preferencias, "pasta", lambda _qual: tmp_path)
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


@pytest.fixture
def gerador(janela):
    janela.acoes["gerar_sinal"].trigger()
    return janela.dialogo_do_gerador


def test_os_modelos_vao_e_voltam_do_formulario(gerador):
    for chave, receita in sin.MODELOS.items():
        gerador.usar_modelo(chave)
        assert gerador.ler_receita() == receita or all(h.fase_graus for h in receita.harmonicos[1:2]), chave
        lida = gerador.ler_receita()
        assert lida.tons == receita.tons and lida.bandas == receita.bandas and lida.transitorios == receita.transitorios
        assert gerador.gerar_botao.isEnabled() and len(gerador.curva.xData) > 100


def test_o_sinal_gerado_abre_no_projeto_com_os_valores(janela, gerador, qtbot):
    gerador.usar_modelo("Dois tons próximos")
    gerador.nome.setText("prova / 1")
    gerador.duracao.definir_valor(0.5)
    gerador.gerar()
    qtbot.waitUntil(lambda: len(janela.projeto.fontes) == 1, timeout=ESPERA_MS)
    fonte = janela.projeto.fontes[0]
    assert fonte.nome == "prova _ 1.h5" and fonte.caminho.parent.name == "sinteticos"
    captura = fonte.fonte.captura
    (receita,) = sin.receitas_de(captura.hdf5.importado_de)
    assert receita.duracao_s == 0.5 and receita.tons == sin.MODELOS["Dois tons próximos"].tons
    np.testing.assert_allclose(api.sinal_do_canal(captura, 0), receita[:], atol=captura.canal(0).escala)
    descricao = dict(dict(api.descrever_cabecalho(captura))["Captura"])
    assert descricao["Importado de"] == "sinal sintético"  # a receita inteira não vai para a tela


def test_o_que_nao_serve_aparece_e_desliga_o_botao(gerador):
    gerador.tons.definir([(300_000.0, 1.0, None, None, None)])
    gerador._previa()
    assert "Nyquist" in gerador.estado.text() and not gerador.gerar_botao.isEnabled()
    assert gerador.gerar() is None
    gerador.tons.tabela.setItem(0, 0, QTableWidgetItem("muito"))
    with pytest.raises(NumeroInvalido, match="frequência"):
        gerador.ler_receita()
    gerador.tons.tabela.setCurrentCell(0, 0)
    gerador.tons.menos.click()
    gerador._previa()
    assert gerador.gerar_botao.isEnabled() and gerador.ler_receita().tons == ()


def test_o_conversor_satura_e_a_corrente_troca_as_unidades(gerador):
    gerador.com_conversor.setChecked(True)
    gerador.ganho.definir_valor(1.0)
    gerador._previa()
    assert "satura" in gerador.cabe.text()
    assert np.max(np.abs(gerador.curva.yData)) == pytest.approx(10.24, rel=1e-3)
    gerador.grandeza.setCurrentIndex(1)
    assert gerador.rms.text().endswith("A") and gerador.tons.tabela.item(0, 1).text().endswith("A")
    assert gerador.ganho.valor == 10.0 and gerador.conversor().fim_da_faixa == pytest.approx(102.4)


def test_o_espectro_da_previa_mostra_os_tons(gerador):
    gerador.usar_modelo("Dois tons próximos")
    gerador.o_que_mostrar.escolher(1)
    gerador._previa()
    x, y = gerador.curva.xData, gerador.curva.yData
    altos = x[(y > np.max(y[x > 1_000]) - 3) & (x > 1_000)]
    assert altos.min() > 19_900 and altos.max() < 20_200


def test_a_tabela_de_numeros_le_os_prefixos(gerador):
    tabela = gerador.bandas
    tabela.definir([])
    tabela.mais.click()
    tabela.tabela.item(0, 0).setText("9k")
    assert tabela.tabela.item(0, 0).text() == "9 kHz" and tabela.linhas()[0][0] == 9_000.0
