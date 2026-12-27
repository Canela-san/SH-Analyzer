"""O painel de inserir e as camadas das Figuras (``areas/figuras/painel_de_inserir.py`` e ``lista_de_camadas.py``;
docs/plan-v1.5.md, FIG-06), pela janela. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage  # noqa: E402
from sh_analyzer_gui.areas.figuras.painel_de_inserir import ABAS  # noqa: E402
from sh_analyzer_gui.componentes.arrastar_vista import dados_do_objeto  # noqa: E402
from sh_analyzer_gui.dados.formas_prontas import PRONTAS, pronta  # noqa: E402
from test_gui_a_mao_nas_figuras import CTRL, _leva, _parada, area  # noqa: E402,F401
from test_gui_jornada_estilo import janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402


def _soltar(folha, dados: QMimeData, onde: QPointF) -> None:
    copia, esquerdo, sem = Qt.DropAction.CopyAction, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    entrada = QDragEnterEvent(onde.toPoint(), copia, dados, esquerdo, sem)
    folha.dragEnterEvent(entrada)
    assert entrada.isAccepted()
    folha.dropEvent(QDropEvent(onde, copia, dados, esquerdo, sem))


def _lista_da(area, id_):  # noqa: F811
    return next(a for _t, a in area.inserir.formas.grupos if id_ in [a.item(k).data(256) for k in range(a.count())])


def test_as_abas_a_busca_e_o_que_ela_lembra(area):  # noqa: F811
    painel = area.inserir
    painel.abrir("formas")
    assert {f.id for f in PRONTAS} == {i for _t, a in painel.formas.grupos for i in a.visiveis()}
    painel.busca.setText("circulo")  # sem acento, por uma palavra que não está no nome
    assert [i for _t, a in painel.formas.grupos for i in a.visiveis()] == ["elipse"]
    painel.busca.setText("nada disso")
    assert not painel.formas.nada.isHidden()
    for chave in ABAS:
        painel.abrir(chave)
        assert painel.busca.placeholderText() and painel.botoes[chave].isChecked()
    painel.abrir("formas")
    assert painel.busca.text() == "nada disso"  # cada aba com a sua busca


def test_o_clique_deixa_a_forma_na_mao_e_o_duplo_a_poe(area, qtbot):  # noqa: F811
    folha, n = area.pagina.folha, len(area.figura.objetos)
    lista = _lista_da(area, "arredondado")
    lista.escolhido.emit("arredondado")
    assert folha.mao.ferramenta is not None and folha.mao.ferramenta.campos == {"raio_mm": 3.0}
    lista.item(1).setSelected(True)
    _leva(area, (60, 40), (80, 55), depois=CTRL)
    assert area.figura.objetos[-1].raio_mm == 3.0 and not lista.selectedItems()  # a ferramenta largou
    _lista_da(area, "estrela").posto.emit("estrela")
    assert len(area.figura.objetos) == n + 2 and area.figura.objetos[-1].pontos == pronta("estrela").campos["pontos"]
    # O título nasce grande, em proporção ao texto da figura.
    _lista_da(area, "titulo").posto.emit("titulo")
    assert area.figura.objetos[-1].tamanho_pt == pytest.approx(2.4 * area.figura.estilo.texto_pt, abs=0.1)
    area.itens.fechar_o_editor()


def test_arrastar_uma_forma_e_uma_imagem_ate_a_pagina(area, tmp_path):  # noqa: F811
    folha = area.pagina.folha
    _soltar(folha, dados_do_objeto("losango"), folha.mao.px((60.0, 40.0)))
    o = area.figura.objetos[-1]
    assert (o.x + o.largura / 2, o.y + o.altura / 2) == pytest.approx((60.0, 40.0), abs=0.6)
    imagem = QImage(80, 60, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#336699"))
    caminho = tmp_path / "foto.png"
    assert imagem.save(str(caminho))
    dados = QMimeData()
    dados.setUrls([QUrl.fromLocalFile(str(caminho)), QUrl.fromLocalFile(str(tmp_path / "nota.txt"))])
    _soltar(folha, dados, folha.mao.px((40.0, 30.0)))
    assert area.figura.objetos[-1].tipo == "imagem" and area.figura.objetos[-1].arquivo == str(caminho)


def test_as_imagens_usadas_aparecem_na_aba(area, qtbot, tmp_path):  # noqa: F811
    imagem = QImage(80, 60, QImage.Format.Format_RGB32)
    imagem.fill(QColor("#336699"))
    caminho = tmp_path / "foto.png"
    assert imagem.save(str(caminho))
    area.itens.por_uma_imagem(caminho)
    area.inserir.abrir("imagens")
    lista = area.inserir.imagens.lista
    assert lista.visiveis() == [str(caminho)]
    qtbot.waitUntil(lambda: not lista.item(0).icon().isNull(), timeout=ESPERA_MS)
    lista.posto.emit(str(caminho))
    assert [o.tipo for o in area.figura.objetos][-2:] == ["imagem", "imagem"]


def test_a_vista_posta_e_a_miniatura_dela(area, qtbot):  # noqa: F811
    vista = area.projeto.vistas[0]
    n = len(area.figura.paineis)
    area.reconferir()
    qtbot.waitUntil(lambda: vista.id in area._miniaturas_das_vistas, timeout=ESPERA_MS)
    area.inserir.vistas.lista.posto.emit(vista.id)
    assert len(area.figura.paineis) == n + 1 and area.figura.paineis[-1].vista == vista.id


def test_os_modelos_fazem_a_figura_nova(area):  # noqa: F811
    area.inserir.modelos.paginas.escolhido.emit("banner")
    assert area.figura.modelo == "banner" and area.figura.livre


def test_as_camadas_escolhem_escondem_travam_ordenam_e_renomeiam(area, qtbot):  # noqa: F811
    lista, folha = area.camadas.lista, area.pagina.folha
    (p,) = area.figura.paineis
    assert lista.ids() == ["c", "b", "a", p.id]  # a da frente em cima
    lista.item(1).setSelected(True)
    assert folha.selecao == ["b"]
    folha.mao.escolher(["a", "c"])
    assert [i.data(256) for i in lista.selectedItems()] == ["c", "a"]
    lista.olhoClicado.emit("a")
    assert area.figura.item("a").oculto
    lista.cadeadoClicado.emit("b")
    assert area.figura.item("b").travado
    lista.renomeou.emit("b", " Marca ")
    assert area.figura.item("b").nome == "Marca" and lista.item(1).text() == "Marca"
    # Arrastar "a" para o fundo: abaixo do painel.
    antes = lista.ids()
    linha = lista.takeItem(2)
    lista.insertItem(3, linha)
    lista.reordenou(antes)
    assert area.figura.em_camadas()[0] == "a" and lista.ids() == ["c", "b", p.id, "a"]
    folha.mao.escolher(["c"])
    area.camadas.ordemPedida.emit("tras")
    assert area.figura.em_camadas()[0] == "c"
    qtbot.waitUntil(lambda: _parada(area), timeout=ESPERA_MS)


def test_clicar_no_olho_e_no_cadeado(area, qtbot):  # noqa: F811
    from sh_analyzer_gui.areas.figuras.lista_de_camadas import _DesenhoDaCamada

    lista = area.camadas.lista
    olho, cadeado = _DesenhoDaCamada.zonas(lista.visualItemRect(lista.item(0)))
    qtbot.mouseClick(lista.viewport(), Qt.MouseButton.LeftButton, pos=olho.center().toPoint())
    assert area.figura.item("c").oculto and area.pagina.folha.selecao == []
    qtbot.mouseClick(lista.viewport(), Qt.MouseButton.LeftButton, pos=cadeado.center().toPoint())
    assert area.figura.item("c").travado
