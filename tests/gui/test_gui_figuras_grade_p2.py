"""A grade, a imagem, o verificador e a lista das Figuras da P2 (docs/gui-melhorias.md, 5.5 a 5.8): o vão entre os
painéis e as células vazias, o painel de imagem, a conferência antes de exportar (com o "Corrigir"), a redução
guardada e as duas passadas da prévia, e as miniaturas da lista com a ordem arrastando. Sem tela."""

from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from espera_da_figura import figura_redesenhada  # noqa: E402
from matplotlib import image  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QPushButton, QWidget  # noqa: E402
from sh_analyzer_gui.areas.figuras import edicao_na_pagina as edicao  # noqa: E402
from sh_analyzer_gui.areas.figuras.exportacao import FORMATOS  # noqa: E402
from sh_analyzer_gui.dados import desenho_da_figura as dd  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados import verificador as vf  # noqa: E402
from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao  # noqa: E402
from sh_analyzer_gui.dados.figura import Estilo, Figura, FiguraInvalida, Painel  # noqa: E402
from sh_analyzer_gui.dados.objetos_da_pagina import Trecho, novo  # noqa: E402
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402

VISTAS = {"v": _vista("v", TENSAO, CORRENTE, sobrepor=True), "t": _vista("t", TENSAO)}


def _desenhada(figura: Figura, dpi: float = 100.0):
    pagina = dd.desenhar(figura, VISTAS, Dados(20_000), dpi=dpi)
    pagina.pixels()
    return pagina


def _foto(caminho, largura=60, altura=30):
    image.imsave(caminho, np.random.default_rng(1).random((altura, largura, 3)))
    return caminho


def test_o_vao_as_celulas_vazias_e_o_painel_de_imagem(tmp_path):
    foto = _foto(tmp_path / "bancada.png")
    f = Figura(
        "f",
        "Grade",
        "ieee_2",
        linhas=2,
        colunas=2,
        pesos_das_colunas=(2.0, 1.0),
        vao_mm=6.0,
        paineis=(Painel("a", 0, 0, vista="t"), Painel("b", 0, 1, imagem=str(foto)), Painel("c", 1, 0, vista="t")),
    )
    assert (
        fig.de_dict(fig.para_dict(f, lambda v: {}), "f", lambda d, o: pytest.fail("a figura não tem vista congelada"))
        == f
    )
    for ruim in ({"vao_mm": -1.0}, {"vao_mm": 99.0}):
        with pytest.raises(FiguraInvalida):
            f.com(**ruim)
    with pytest.raises(FiguraInvalida):
        Painel("x", imagem="foto.png", vista="v")  # a imagem ou a vista
    # A célula vazia de propósito: a de baixo à direita, pelos pesos.
    assert edicao.celulas_vazias(f) == [pytest.approx((2 / 3, 0.5, 1.0, 1.0))]
    pagina = _desenhada(f)
    (imagem_b,) = [im for ax in pagina.grupos["b"] for im in ax.get_images()]
    assert imagem_b.get_array().shape[:2] == (30, 60) and not pagina.grupos["b"][0].axison
    # O vão mais largo afasta os painéis.
    junto = _desenhada(f.com(vao_mm=0.0))

    def folga(p):
        return p.grupos["b"][0].get_position().x0 - p.grupos["a"][0].get_position().x1

    assert folga(pagina) > folga(junto)
    # Sem o arquivo: o aviso no painel, e a página sai.
    sem = _desenhada(
        f.com(paineis=(*f.paineis[:1], Painel("b", 0, 1, imagem=str(tmp_path / "sumiu.png")), f.paineis[2]))
    )
    assert [t.get_text() for t in sem.grupos["b"][0].texts] == ["Imagem não encontrada: sumiu.png"]


def test_a_reducao_guardada(monkeypatch):
    f = Figura("f", "Redução", "ieee_1", paineis=(Painel("a", vista="t"),))
    dd._REDUZIDAS.clear()
    chamadas = []
    original = dd.m4
    monkeypatch.setattr(dd, "m4", lambda *a, **k: chamadas.append(1) or original(*a, **k))
    dados = Dados(200_000)
    dd.desenhar(f, VISTAS, dados, dpi=100).pixels()
    primeira = len(chamadas)
    assert primeira and dd._REDUZIDAS
    dd.desenhar(f.com(nome="Outro nome"), VISTAS, dados, dpi=100).pixels()  # as mesmas colunas: da memória
    assert len(chamadas) == primeira


def test_o_verificador_acusa_e_corrige():
    estilo = Estilo(marcas_pt=6.0, linha_pt=0.3, eixo_pt=0.3)
    f = Figura(
        "f",
        "Conferir",
        "ieee_2",
        colunas=2,
        estilo=estilo,
        paineis=(Painel("a", 0, 0, vista="v"), Painel("b", 0, 1, vista="t")),
        objetos=tuple(novo("texto", i, 50.0, 30.0, trechos=(Trecho("Nota em cima"),)) for i in ("n1", "n2")),
    )
    avisos = vf.verificar(_desenhada(f), f, [OpcoesDeExportacao("png", 150.0)])
    tipos = {a.tipo for a in avisos}
    assert {"letra", "linha", "raster", "cores", "sobreposicao", "unidade"} <= tipos
    letra = next(a for a in avisos if a.tipo == "letra")
    assert "6 pt" in letra.texto and "8 pt" in letra.texto and letra.conserto == "figura"
    assert next(a for a in avisos if a.tipo == "raster").conserto == "exportacao"
    assert any("«Valor»" in a.texto for a in avisos if a.tipo == "unidade")  # a tensão e a corrente num eixo
    for aviso in avisos:
        f = vf.corrigir(f, aviso) or f
    assert (f.estilo.marcas_pt, f.estilo.linha_pt, f.estilo.eixo_pt) == (8.0, 0.5, 0.5)
    assert f.estilo.paleta == "cinza"  # o IEEE se imprime: os tons e os tracejados
    depois = {a.tipo for a in vf.verificar(_desenhada(f), f)}
    assert not depois & {"letra", "linha", "raster", "cores"}
    # O slide: sem o mínimo de dpi e sem o cinza; a letra de 14 pt.
    slide = Figura("s", "Slide", "slide", paineis=(Painel("a", vista="v"),))
    slide = slide.com(estilo=replace(slide.estilo, marcas_pt=12.0))  # o modelo do slide já sai em 14 pt
    avisos = vf.verificar(_desenhada(slide, dpi=50), slide, [OpcoesDeExportacao("png", 150.0)])
    assert not any(a.tipo in ("raster", "cores") for a in avisos)
    assert any("12 pt" in a.texto and "14 pt" in a.texto for a in avisos)
    assert vf.confundem("#d62728", "#2ca02c", "deuteranopia") and not vf.confundem("#000000", "#ffffff", "cinza")


def test_a_foto_pequena_no_painel_de_imagem(tmp_path):
    foto = _foto(tmp_path / "pequena.png", 40, 20)
    f = Figura("f", "Foto", "ieee_1", paineis=(Painel("a", imagem=str(foto)),))
    avisos = vf.verificar(_desenhada(f), f)
    (raster,) = [a for a in avisos if a.tipo == "raster"]
    assert raster.painel == "a" and not raster.conserto
    assert not any(a.tipo == "unidade" for a in avisos)  # a imagem não tem eixos


def test_a_conferencia_as_passadas_a_imagem_e_a_lista(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    pilha, conferencia = janela.projeto.pilha, area.conferencia
    # A conferência embaixo da página, refeita a cada desenho; o "Corrigir" da letra é um passo do desfazer.
    assert conferencia.avisos and conferencia.cabeca.text().startswith("Conferência")
    letra = next(a for a in conferencia.avisos if a.tipo == "letra")
    altura = conferencia.height()
    conferencia.abrir()  # a lista por cima: a linha não muda de altura
    assert conferencia.corpo.isVisible() and conferencia.height() == altura
    linha = conferencia.findChild(QWidget, f"aviso_{letra.tipo}")
    passos = pilha.index()
    with figura_redesenhada(qtbot, area, ESPERA_MS):
        qtbot.mouseClick(linha.findChild(QPushButton, "corrigir"), Qt.MouseButton.LeftButton)
    assert pilha.index() == passos + 1 and area.figura.estilo.marcas_pt >= 8.0
    assert not any(a.tipo == "letra" for a in conferencia.avisos)
    # O raster muda com a exportação, sem desenhar de novo; o "Corrigir" dele sobe o dpi.
    secao = area.exportacao
    secao.perfil.setCurrentIndex(secao.perfil.findData(""))
    secao.formato.escolher(FORMATOS.index("png"))
    secao.dpi.setValue(150)
    qtbot.waitUntil(lambda: any(a.tipo == "raster" for a in conferencia.avisos), timeout=ESPERA_MS)
    area.corrigir_aviso(next(a for a in conferencia.avisos if a.tipo == "raster"))
    assert secao.dpi.value() == 300
    qtbot.waitUntil(lambda: not any(a.tipo == "raster" for a in conferencia.avisos), timeout=ESPERA_MS)
    # As duas passadas num ajuste contínuo: a metade do dpi logo, depois a inteira.
    area.passadas.clear()
    area._mudar(area.figura.com(altura_mm=area.figura.altura_mm + 5), "Altura", True)
    qtbot.waitUntil(lambda: area.passadas[-2:] == ["meia", "inteira"], timeout=2 * ESPERA_MS)
    # O painel de imagem pelo diálogo, e de volta.
    painel = area.figura.paineis[0]
    foto = _foto(tmp_path / "bancada.png")
    janela.controle.dialogos.respostas.append(str(foto))
    with figura_redesenhada(qtbot, area, ESPERA_MS):
        area.imagem_no_painel(painel.id)
    assert area.figura.paineis[0].imagem == str(foto) and area.figura.paineis[0].vista is None
    pilha.undo()
    assert area.figura.paineis[0].imagem == "" and area.figura.paineis[0].vista is not None
    # A miniatura da última página e a ordem arrastando (um passo do desfazer).
    primeira = area.figura.id
    assert primeira in area._miniaturas and not area.lista.item(0).icon().isNull()
    segunda = area.nova_figura("ieee_1").id
    lista = area.lista
    assert lista.ids() == [primeira, segunda]
    antes = lista.ids()
    lista.insertItem(0, lista.takeItem(1))
    lista.reordenou(antes)
    qtbot.waitUntil(lambda: [f.id for f in janela.projeto.figuras] == [segunda, primeira], timeout=ESPERA_MS)
    assert lista.ids() == [segunda, primeira]
    pilha.undo()
    assert [f.id for f in janela.projeto.figuras] == [primeira, segunda] and lista.ids() == [primeira, segunda]
