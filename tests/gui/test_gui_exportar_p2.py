"""A exportação da P2 (docs/gui-melhorias.md, 5.3): os perfis por revista ligados aos modelos de página, vários
formatos de uma vez, o modelo do nome do arquivo e "Exportar todas" as figuras do projeto numa pasta. Sem tela."""

import datetime

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from sh_analyzer_gui.dados import perfis_de_exportacao as perfis  # noqa: E402
from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao, OpcoesInvalidas  # noqa: E402
from sh_analyzer_gui.dados.figura import Figura, Painel  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402

AGORA = datetime.datetime(2026, 11, 28, 14, 32)


def test_os_perfis_o_modelo_do_nome_e_o_plano():
    assert perfis.perfil_do_modelo("ieee_2").id == "ieee" and perfis.perfil_do_modelo("slide").id == "slide"
    assert perfis.perfil_do_modelo("desconhecido").id == "fapesp"
    base = OpcoesDeExportacao("svg", 300.0, rasterizar_curvas=True)
    elsevier = perfis.opcoes_do_perfil(perfis.PERFIS["elsevier"], base)
    assert [(o.formato, o.dpi, o.rasterizar_curvas) for o in elsevier] == [("pdf", 600.0, True), ("tiff", 600.0, True)]
    slide = perfis.opcoes_do_perfil(perfis.PERFIS["slide"])[0]
    assert (slide.formato, slide.dpi) == ("png", 192.0)
    figura = Figura("f", "Tensão: rede/casa", "ieee_1", paineis=(Painel("p"),))
    pdf = OpcoesDeExportacao("pdf")
    assert perfis.nome_pelo_modelo("", figura, pdf, agora=AGORA) == "Tensão_ rede_casa.pdf"
    assert perfis.nome_pelo_modelo("{figura}_{data}", figura, pdf, agora=AGORA) == "Tensão_ rede_casa_2026-11-28.pdf"
    assert perfis.nome_pelo_modelo("fig{n}_{formato}_{dpi}_{hora}", figura, OpcoesDeExportacao("png"), n=3,
                                   agora=AGORA) == "fig3_png_300_1432.png"
    for ruim in ("{figurra}", "{figura", "{0}"):
        with pytest.raises(OpcoesInvalidas):
            perfis.nome_pelo_modelo(ruim, figura, pdf)
    outra = Figura("g", "Tensão: rede/casa", "ieee_1", paineis=(Painel("p"),))      # o mesmo nome
    plano = perfis.plano_da_exportacao([(figura, pdf), (outra, pdf), (figura, OpcoesDeExportacao("png"))],
                                       "/tmp/saida", "{figura}", agora=AGORA)
    assert [c.name for _f, _o, c in plano] == ["Tensão_ rede_casa.pdf", "Tensão_ rede_casa-2.pdf",
                                               "Tensão_ rede_casa.png"]


def test_varios_formatos_o_nome_e_exportar_todas(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    secao = area.exportacao
    # O PDF e a PNG juntos, com o nome pelo modelo.
    secao.formato.escolher(0)                                            # o PDF
    secao.junto["png"].setChecked(True)
    assert not secao.junto["pdf"].isVisible() or not secao.junto["pdf"].isVisibleTo(secao)
    secao.nome.setText("{figura}_{formato}")
    saidas = secao.saidas_para(area.figura)
    assert [o.formato for o in saidas] == ["pdf", "png"]
    pedidos = []
    secao.exportarVariasPedido.connect(pedidos.append)
    pasta = tmp_path / "artigo"
    pasta.mkdir()
    janela.controle.dialogos.respostas.append(str(pasta))               # a pasta que o diálogo pergunta
    with qtbot.waitSignal(area.loteExportado, timeout=4 * ESPERA_MS) as feito:
        secao.exportar.click()
    assert [[o.formato for o in p] for p in pedidos] == [["pdf", "png"]]
    assert janela.controle.dialogos.perguntas[-1] == "Exportar a figura em"
    arquivos, falhas = feito.args
    nome = area.figura.nome
    assert falhas == [] and sorted(p.name for p in arquivos) == sorted([f"{nome}_pdf.pdf", f"{nome}_png.png"])
    assert (pasta / f"{nome}_pdf.pdf").read_bytes()[:5] == b"%PDF-"
    # O modelo que não vale: o aviso, e o botão espera.
    secao.nome.setText("{figurra}")
    assert not secao.exportar.isEnabled() and "figurra" in secao.aviso.text()
    secao.nome.setText("")
    # Todas as figuras, cada uma pelo perfil do modelo da página dela (a segunda é um slide).
    area.nova_figura("slide")
    assert len(janela.projeto.figuras) == 2
    secao.perfil.setCurrentIndex(secao.perfil.findData("modelo"))
    assert secao.saidas_do_perfil.isVisibleTo(secao) and "PNG 192 dpi" in secao.saidas_do_perfil.text()
    todas = tmp_path / "todas"
    todas.mkdir()
    with qtbot.waitSignal(area.loteExportado, timeout=4 * ESPERA_MS) as feito:
        area.exportar_todas(todas)
    arquivos, falhas = feito.args
    assert falhas == []
    assert sorted(p.suffix for p in arquivos) == [".pdf", ".png"]                # o IEEE e o slide
    # O perfil de um destino só, pelo botão: sai pela pasta (o perfil, mesmo de um arquivo, usa o nome do modelo).
    secao.perfil.setCurrentIndex(secao.perfil.findData("ieee"))
    pedidos.clear()
    janela.controle.dialogos.respostas.append(None)                       # e desiste na pasta
    secao.exportar.click()
    assert [[(o.formato, o.dpi) for o in p] for p in pedidos] == [[("pdf", 600.0)]]
    assert not janela.controle.dialogos.respostas
