"""O caderno da P2 (docs/gui-melhorias.md, seção 4): as notas do projeto (a página ao lado do ``.shproj``, fixa no
alto da lista), exportar a página em PDF e em HTML (as imagens dentro, as fórmulas desenhadas e as referências como
texto) e as citações de uma vista no Inspetor, com o link para a página. Sem tela."""

import os

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.dados import notas  # noqa: E402
from sh_analyzer_gui.dados.notas import Referencia  # noqa: E402
from sh_analyzer_gui.modelo.comandos import AdicionarVista  # noqa: E402
from sh_analyzer_gui.modelo.objetos import Vista  # noqa: E402
from test_gui_paineis_soltos import janela  # noqa: E402,F401

# ------------------------------------------------------------------ sem Qt


def test_a_pagina_do_projeto_as_referencias_como_texto_e_as_citacoes(tmp_path):
    projeto = tmp_path / "medicao.shproj"
    pagina = notas.pagina_do_projeto(projeto)
    assert pagina == tmp_path / "medicao.notas.md" and notas.e_do_projeto(pagina)
    assert notas.garantir_pagina_do_projeto(projeto, "medicao") == pagina
    assert pagina.read_text(encoding="utf-8") == "# Notas do projeto medicao\n\n"
    pagina.write_text("# Mexida\n", encoding="utf-8")
    notas.garantir_pagina_do_projeto(projeto, "medicao")                   # a que existe fica como está
    assert pagina.read_text(encoding="utf-8") == "# Mexida\n"

    ref = Referencia("v1", 0.01, 0.02, nome="Tempo 1", projeto=str(projeto))
    sem_projeto = Referencia("v2", 0.0, 1.0, tipo="ponto", px=0.5, py=1.0)
    texto = f"Veja {ref.markdown()} e [](" + sem_projeto.url() + ")."
    legivel = notas.referencias_como_texto(texto)
    assert "shanalyzer:" not in legivel and f"*{ref.texto()}*" in legivel and f"*{sem_projeto.texto()}*" in legivel

    caderno = tmp_path / "caderno"
    a = caderno / "a.md"
    b = caderno / "b.md"
    notas.gravar(a, f"# A\n\n{ref.markdown()}\n")
    notas.gravar(b, f"# B\n\n{sem_projeto.markdown()}\n")
    paginas = notas.paginas(caderno)
    assert [p.titulo for p in notas.citacoes(paginas, "v1", projeto)] == ["A"]
    assert notas.citacoes(paginas, "v1", tmp_path / "outro.shproj") == []         # a referência é de outro projeto
    assert [p.titulo for p in notas.citacoes(paginas, "v2", None)] == ["B"]       # sem o projeto, vale para todos
    # A página que muda: as referências dela são lidas de novo (pela hora do arquivo).
    notas.gravar(b, f"# B\n\n{ref.markdown()}\n")
    os.utime(b, (b.stat().st_atime, b.stat().st_mtime + 5))
    assert [p.titulo for p in notas.citacoes(notas.paginas(caderno), "v1", projeto)] == ["B", "A"]


# ------------------------------------------------------------------ na janela


@pytest.fixture
def caderno(janela, tmp_path, monkeypatch):  # noqa: F811
    pasta = tmp_path / "caderno"
    monkeypatch.setattr(preferencias, "pasta_do_caderno", lambda: pasta)
    janela.acoes["caderno"].trigger()
    janela.caderno.listar()
    return janela.caderno


def test_as_notas_do_projeto_ficam_ao_lado_do_shproj(janela, caderno, tmp_path):  # noqa: F811
    assert caderno.lista.count() == 0                       # o projeto sem arquivo ainda não tem notas
    pasta_do_projeto = tmp_path / "bancada"
    pasta_do_projeto.mkdir()
    janela.projeto.definir_caminho(pasta_do_projeto / "medicao.shproj")
    item = caderno.lista.item(0)
    assert item.text() == "Notas do projeto medicao" and item.data(Qt.ItemDataRole.UserRole + 1) == "projeto"
    caderno.lista.setCurrentItem(item)
    pagina = pasta_do_projeto / "medicao.notas.md"
    assert caderno.pagina == pagina and pagina.read_text(encoding="utf-8").startswith("# Notas do projeto medicao")
    caderno.editor.appendPlainText("A sonda nova chegou.")
    assert caderno.gravar()
    # A imagem colada vai para "imagens", ao lado da página do projeto, e entra com o caminho relativo a ela.
    imagem = QImage(8, 8, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#3366cc"))
    markdown = caderno._gravar_imagem(imagem, "sonda")
    assert markdown.startswith("![sonda](imagens/") and any((pasta_do_projeto / "imagens").glob("*.png"))
    # As páginas soltas continuam abaixo, e a do projeto aparece na paleta também.
    caderno.nova_pagina("Solta")
    assert [caderno.lista.item(i).text() for i in range(caderno.lista.count())] == ["Notas do projeto medicao",
                                                                                   "Solta"]
    janela.itens_da_paleta()
    assert any(i.text() == "Página do caderno: Notas do projeto medicao" for i in janela._itens_da_paleta)
    # Outro projeto: a página do anterior fecha.
    caderno.abrir(pagina)
    janela.projeto.definir_caminho(pasta_do_projeto / "outro.shproj")
    assert caderno.pagina is None or caderno.pagina != pagina
    assert caderno.lista.item(0).text() == "Notas do projeto outro"


def test_exportar_a_pagina_em_html_e_em_pdf(caderno, tmp_path):
    caderno.nova_pagina("Relatório")
    imagem = QImage(16, 10, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#cc3333"))
    markdown = caderno._gravar_imagem(imagem, "bancada")
    ref = Referencia("v1", 0.01, 0.02, nome="Tempo 1")
    caderno.editor.appendPlainText(f"\nA tensão $V_{{rms}}^2$ no trecho {ref.markdown()}.\n\n{markdown}\n")
    caderno.gravar()
    html = tmp_path / "saida" / "relatorio.html"
    assert caderno.exportar(html)
    conteudo = html.read_text(encoding="utf-8")
    assert "<title>Relatório</title>" in conteudo
    assert conteudo.count("data:image/png;base64,") >= 2                    # a fórmula e a imagem, dentro
    assert "shanalyzer:" not in conteudo and "Tempo 1" in conteudo and "imagens/" not in conteudo
    pdf = tmp_path / "saida" / "relatorio.pdf"
    assert caderno.exportar(pdf)
    assert pdf.read_bytes()[:5] == b"%PDF-" and pdf.stat().st_size > 2000
    # Pelo botão: o destino que o diálogo dá (sem a extensão, ela entra).
    caderno.pedir_destino = lambda formato: tmp_path / "saida" / f"pelo_botao.{formato}"
    assert caderno.exportar_pedindo("html") == tmp_path / "saida" / "pelo_botao.html"


def test_o_inspetor_mostra_as_paginas_que_citam_a_vista(janela, caderno, qtbot):  # noqa: F811
    janela.projeto.pilha.push(AdicionarVista(janela.projeto, Vista("Rede de casa")))
    (vista,) = janela.projeto.vistas
    janela.ir_para_a_vista(vista)
    inspetor = janela.inspetor
    assert inspetor.currentWidget() is not inspetor.da_vista            # a vista de tempo sem citação: como antes
    caderno.nova_pagina("Medição de quinta")
    caderno.inserir_referencia(Referencia(vista.id, 0.0, 0.01, nome=vista.nome))
    caderno.gravar()                                                    # gravada: o inspetor vê a citação
    assert inspetor.currentWidget() is inspetor.da_vista
    citada = inspetor.da_vista.citada
    assert citada.isVisibleTo(inspetor.da_vista) and "Citada em 1 página do caderno" in citada.text()
    assert "Medição de quinta" in citada.text()
    caderno.nova_pagina("Outra")                                        # a página aberta troca
    with qtbot.waitSignal(inspetor.da_vista.paginaPedida):
        citada.linkActivated.emit("0")
    assert caderno.pagina.name == "medicao-de-quinta.md"
