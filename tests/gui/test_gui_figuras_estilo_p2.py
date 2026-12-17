"""O estilo das Figuras da P2 (docs/gui-melhorias.md, 5.4): o título do painel e o estilo de um texto só, a legenda
(as colunas, a moldura, o fundo, a ordem, as entradas escondidas e a legenda única da figura), os textos livres (com a
seta) na página e no pacote reproduzível, "Aplicar o estilo a todas as figuras" e os modelos de figura. Sem tela."""

from dataclasses import replace
from typing import Any

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.areas.figuras import edicao_na_pagina as edicao  # noqa: E402
from sh_analyzer_gui.dados import desenho_da_figura as dd  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados.figura import Estilo, Figura, FiguraInvalida, Painel, TextoLivre  # noqa: E402
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista  # noqa: E402
from test_gui_jornada_estilo import _figura_com_dois_tracos, janela  # noqa: E402,F401
from test_gui_pacote import CASOS, _empacotar, _refazer  # noqa: E402

VISTAS = {"v": _vista("v", TENSAO, CORRENTE, sobrepor=True)}


def _completa(**campos) -> Figura:
    p1 = Painel(
        "a",
        0,
        0,
        vista="v",
        titulo="Rede de casa",
        estilos_dos_textos=(("titulo", 11.0, "negrito"), ("nome_y", 0.0, "negrito")),
        legenda="sup_dir",
        legenda_colunas=2,
        legenda_moldura="sim",
        legenda_fundo="#ffeecc",
        legenda_ordem=("t1",),
    )
    p2 = Painel("b", 0, 1, vista="v", legenda_escondidas=("t0",), legenda="sup_dir")
    textos = (
        TextoLivre("n", "Nota: 60 Hz", 0.5, 0.03, tamanho_pt=7.0),
        TextoLivre("s", "pico", 0.45, 0.55, negrito=True, seta=(0.62, 0.8)),
    )
    return Figura("f", "Estilo", "ieee_2", colunas=2, paineis=(p1, p2), textos=textos, **campos)


def test_os_campos_novos_vao_e_voltam_e_o_que_o_modelo_recusa():
    f = _completa(legenda_unica=True)
    assert (
        fig.de_dict(fig.para_dict(f, lambda v: {}), "f", lambda d, o: pytest.fail("a figura não tem vista congelada"))
        == f
    )
    assert f.paineis[0].estilo_do_texto("titulo") == (11.0, "negrito") and f.paineis[0].estilo_do_texto("rotulo") == (
        0.0,
        "",
    )
    ruim: dict[str, Any]
    for ruim in (
        {"estilos_dos_textos": (("legenda", 10.0, ""),)},
        {"estilos_dos_textos": (("titulo", 2.0, ""),)},
        {"legenda_colunas": 9},
        {"legenda_moldura": "talvez"},
        {"legenda_fundo": "azul"},
        {"legenda_ordem": ("t1", "t1")},
    ):
        with pytest.raises(FiguraInvalida):
            Painel("a", **ruim)
    with pytest.raises(FiguraInvalida):
        TextoLivre("t", "x", tamanho_pt=1.0)
    with pytest.raises(FiguraInvalida):
        Figura("f", "F", textos=(TextoLivre("t", "a"), TextoLivre("t", "b")))
    # O modelo de figura: sem os dados, e uma figura nova dele com ids novos e a vista no primeiro painel.
    modelo = fig.modelo_de_figura(f)
    assert all(p.vista is None and p.legenda_ordem == () for p in modelo.paineis) and modelo.textos == f.textos
    ((nome, lido),) = fig.modelos_de_figura_de_json(fig.modelos_de_figura_para_json([("Artigo", f)]))
    assert nome == "Artigo" and lido == modelo
    contador = iter(f"id{k}" for k in range(10))
    nova = fig.figura_do_modelo(lido, "g", "Nova", lambda: next(contador), "v9")
    assert nova.id == "g" and nova.paineis[0].vista == "v9" and nova.paineis[1].vista is None
    assert {p.id for p in nova.paineis}.isdisjoint({"a", "b"}) and nova.paineis[0].titulo == "Rede de casa"


def test_o_desenho_o_mapa_e_a_edicao_na_pagina():
    pagina = dd.desenhar(_completa(), VISTAS, Dados(20_000), dpi=100)
    pagina.pixels()
    a, b = pagina.mpl.axes
    assert (a.title.get_text(), a.title.get_fontsize(), a.title.get_fontweight()) == ("Rede de casa", 11.0, "bold")
    assert a.get_title(loc="left") == "(a)" and a.yaxis.label.get_fontweight() == "bold"
    legenda = a.get_legend()
    assert legenda is not None
    assert [t.get_text() for t in legenda.get_texts()] == ["I_A", "V_A"] and legenda._ncols == 2  # pyright: ignore[reportAttributeAccessIssue]  # sem leitura pública
    assert legenda.get_frame_on()
    assert [t.get_text() for t in b.get_legend().get_texts()] == ["I_A"]  # a V_A escondida no (b)
    assert [t.get_text() for t in a.texts][-2:] == ["Nota: 60 Hz", "pico"]
    elementos = pagina.elementos()
    tipos = {(e.tipo, e.chave) for e in elementos}
    assert ("titulo", "") in tipos and ("texto_livre", "n") in tipos and ("texto_livre", "s") in tipos
    figura = _completa()
    livre = next(e for e in elementos if e.tipo == "texto_livre" and e.chave == "n")
    m = edicao.arrastar(
        figura, livre, 50.0, -20.0, "mover", dpi=100, pagina_px=(500.0, 200.0), anotacoes_de=lambda _p: ()
    )
    nota = m.figura.textos[0]
    assert (nota.x, nota.y) == pytest.approx((0.6, 0.13))
    assert edicao.editar_texto(figura, livre, "Rodapé", lambda _p: ()).figura.textos[0].texto == "Rodapé"
    assert edicao.esconder(figura, livre, lambda _p: ()).figura.textos == figura.textos[1:]
    titulo = next(e for e in elementos if e.tipo == "titulo")
    assert edicao.texto_para_editar(figura, titulo, lambda _p: ()) == "Rede de casa"
    assert edicao.esconder(figura, titulo, lambda _p: ()).figura.paineis[0].titulo == ""
    # A legenda única: uma, no primeiro eixo, embaixo; o leiaute deixa o lugar dela.
    unica = dd.desenhar(_completa(legenda_unica=True), VISTAS, Dados(20_000), dpi=100)
    unica.pixels()
    assert [ax.get_legend() is not None for ax in unica.mpl.axes] == [True, False]
    assert unica.mpl.axes[0].get_position().y0 > a.get_position().y0
    nomes = [t.get_text() for t in unica.mpl.axes[0].get_legend().get_texts()]
    assert sorted(nomes) == ["I_A", "V_A"]
    assert not any(e.tipo == "legenda" for e in unica.elementos())


@pytest.mark.parametrize("unica", [False, True])
def test_o_pacote_refaz_os_textos_e_a_legenda(tmp_path, monkeypatch, unica):
    figura = _completa(legenda_unica=unica, estilo=Estilo("Inter"))
    monkeypatch.setitem(CASOS, "estilo_p2", lambda: (figura, VISTAS, Dados(20_000)))
    _f, pasta, _nomes = _empacotar(tmp_path, "estilo_p2")
    resultado = _refazer(pasta)
    assert resultado.returncode == 0, resultado.stderr
    assert "os mesmos pixels da figura.png" in resultado.stdout


def test_as_propriedades_o_estilo_para_todas_e_o_modelo_de_figura(janela, qtbot, tmp_path):  # noqa: F811
    area = _figura_com_dois_tracos(janela, qtbot, tmp_path)
    props, pilha = area.propriedades, janela.projeto.pilha
    painel = area.figura.paineis[0]
    area.escolher_painel(painel.id)
    props.abrir_aba("painel")
    # O título e o estilo de um texto.
    props.secao_dos_textos.titulo.setText("Tensão")
    props.secao_dos_textos.titulo.editingFinished.emit()
    assert area.figura.paineis[0].titulo == "Tensão"
    props.secao_dos_textos.tamanhos["titulo"].setValue(12.0)
    assert area.figura.paineis[0].estilo_do_texto("titulo") == (12.0, "")
    # A legenda: as colunas e uma entrada desmarcada.
    props.secao_da_legenda.colunas.setValue(2)
    assert area.figura.paineis[0].legenda_colunas == 2
    entradas = props.secao_da_legenda.entradas
    assert entradas.count() == 2
    primeira = entradas.item(0).data(Qt.ItemDataRole.UserRole)
    entradas.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert area.figura.paineis[0].legenda_escondidas == (primeira,)
    # Um texto livre pela aba Figura.
    props.abrir_aba("figura")
    props.textos_livres.por.click()
    (texto,) = area.figura.textos
    assert texto.texto == "Nota" and props.textos_livres.texto.text() == "Nota"
    props.textos_livres.texto.setText("Carga de 100 W")  # pelo campo, e não só pelo duplo clique na página
    props.textos_livres.texto.editingFinished.emit()
    assert area.figura.textos[-1].texto == "Carga de 100 W"
    props.textos_livres.com_seta.setChecked(True)
    assert area.figura.textos[0].seta is not None
    props.textos_livres.legenda_unica.setChecked(True)
    assert area.figura.legenda_unica
    # O estilo para todas (um passo) e o modelo de figura.
    outra = area.nova_figura("ieee_1")
    area.escolher_figura(janela.projeto.figuras[0].id)
    area._mudar(area.figura.com(estilo=replace(area.figura.estilo, texto_pt=11.0)), "Estilo", False)
    passos = pilha.index()
    assert area.aplicar_o_estilo_a_todas() == 1
    assert pilha.index() == passos + 1 and janela.projeto.figura(outra.id).estilo.texto_pt == 11.0
    pilha.undo()
    assert janela.projeto.figura(outra.id).estilo.texto_pt != 11.0
    area.pedir_nome = lambda *_a: "Artigo de duas faixas"
    assert area.salvar_modelo_de_figura() == "Artigo de duas faixas"
    area.menu_de_modelos.aboutToShow.emit()
    assert any(a.text() == "Nova figura do modelo “Artigo de duas faixas”" for a in area.menu_de_modelos.actions())
    nova = area.nova_do_modelo("Artigo de duas faixas")
    assert nova is not None and nova.paineis[0].titulo == "Tensão" and nova.legenda_unica
    assert nova.paineis[0].vista == janela.vista_ativa().id
    area.apagar_modelo_de_figura("Artigo de duas faixas")
    assert area.modelos_de_figura() == []
