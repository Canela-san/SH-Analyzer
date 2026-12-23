"""O vetorial num gesto (docs/gui-melhorias.md, 5.3): o Ctrl+E que exporta de novo sem o diálogo (a primeira vez
pergunta), o Ctrl+Shift+E que abre as opções, a alça que arrasta o arquivo para fora, o PDF no copiar e o "Manter
exportada" (a figura ligada a um arquivo, gravado de novo a cada mudança). Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402


def test_exportar_de_novo_arrastar_e_copiar_o_pdf(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    destino = tmp_path / "artigo" / "fig1.pdf"
    destino.parent.mkdir()
    janela.controle.dialogos = DialogosFalsos(str(destino))
    # A primeira vez pergunta onde (no formato escolhido: o PDF)...
    assert area.acao_exportar.shortcut().toString() == "Ctrl+E"
    with qtbot.waitSignal(area.exportada, timeout=ESPERA_MS) as sinal:
        area.acao_exportar.trigger()
    assert sinal.args[0] == destino and destino.read_bytes().startswith(b"%PDF")
    # ... e as seguintes gravam no mesmo arquivo, sem perguntar (o botão da barra da página faz o mesmo).
    destino.unlink()
    with qtbot.waitSignal(area.exportada, timeout=ESPERA_MS):
        area.pagina.botao_exportar.click()
    assert destino.exists() and janela.controle.dialogos.perguntas == ["Exportar a figura"]
    # O Ctrl+Shift+E abre a aba Exportar.
    area.propriedades.abrir_aba("figura")
    area.acao_opcoes.trigger()
    assert area.propriedades.currentIndex() == 3
    # A alça do arrasto: o arquivo gravado na hora, numa pasta temporária, nos dados do arrasto.
    levados = []
    area.iniciar_arrasto = levados.append
    area.pagina.alca_do_arrasto.arrastoPedido.emit()
    (dados,) = levados
    (url,) = dados.urls()
    assert url.toLocalFile().endswith(".pdf") and bytes(dados.data("application/pdf")).startswith(b"%PDF")
    # O copiar põe também o PDF.
    with qtbot.waitSignal(area.copiada, timeout=ESPERA_MS):
        area.copiar()
    assert bytes(QGuiApplication.clipboard().mimeData().data("application/pdf").data()).startswith(b"%PDF")


def test_ligar_o_manter_exportada_grava_o_arquivo_uma_vez(janela, qtbot, tmp_path):  # noqa: F811
    """Ligar a exportação mantida contava como uma mudança da página, e o arquivo era gravado duas vezes: a segunda chegava
    às vezes depois da mudança seguinte, com o conteúdo de antes (o teste de baixo falhou em 1 de 5 rodadas, DEF-21)."""
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    area.espera_da_mantida.setInterval(0)
    gravacoes = []
    area.exportada.connect(lambda *_: gravacoes.append(1))
    with qtbot.waitSignal(area.exportada, timeout=ESPERA_MS):
        assert area.manter_exportada(True, tmp_path / "fig.pdf")

    def quieta() -> bool:
        return not (janela.tarefas.ativas or area.espera.isActive() or area.espera_da_mantida.isActive())

    qtbot.wait(area.espera.interval() + 100)
    qtbot.waitUntil(quieta, timeout=ESPERA_MS)
    assert len(gravacoes) == 1


def test_manter_exportada_grava_de_novo_a_cada_mudanca(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    area.espera_da_mantida.setInterval(0)
    destino = tmp_path / "fig_mantida.pdf"
    janela.controle.dialogos = DialogosFalsos(None, str(destino))
    # Cancelar o arquivo deixa como estava.
    assert not area.manter_exportada(True) and area.figura.mantida is None
    assert not area.exportacao.manter.isChecked()
    with qtbot.waitSignal(area.exportada, timeout=ESPERA_MS):
        assert area.manter_exportada(True)
    assert area.figura.mantida == fig.ExportacaoMantida(str(destino), "pdf", 600.0, True, False)
    assert area.exportacao.manter.isChecked() and "fig_mantida.pdf" in area.exportacao.arquivo_mantido.text()
    primeiro = destino.read_bytes()
    # Uma mudança da figura: o arquivo é gravado de novo, sozinho (sem pergunta).
    with qtbot.waitSignal(area.exportada, timeout=ESPERA_MS):
        area.propriedades.altura.setValue(area.figura.altura_mm + 20)
    assert destino.read_bytes() != primeiro
    # A ligação vai com o projeto, e desligar é um passo de desfazer.
    from sh_analyzer_gui.dados.projeto import _vista_para_dict

    volta = fig.de_dict(
        fig.para_dict(area.figura, _vista_para_dict), "a figura", lambda v, o: pytest.fail("sem vista congelada")
    )
    assert volta.mantida == area.figura.mantida
    area.manter_exportada(False)
    assert area.figura.mantida is None
    janela.projeto.pilha.undo()
    assert area.figura.mantida is not None
