"""O site da documentação (DOC-02, DOC-03: ``manual/``), sem o MkDocs: o guia partido em páginas, os links e o executor das
receitas. O site inteiro, com as receitas rodadas e os links conferidos, é o job ``manual`` da CI."""

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def manual(monkeypatch):
    monkeypatch.syspath_prepend(str(RAIZ / "manual"))
    import executar
    import montar

    yield montar, executar
    for nome in ("montar", "executar"):
        sys.modules.pop(nome, None)


def test_o_guia_vira_uma_pagina_por_secao(manual):
    montar, _ = manual
    pt, en = montar.secoes_do_guia("pt"), montar.secoes_do_guia("en")
    assert list(pt) == list(en) and len(pt) > 35  # as duas línguas, na mesma ordem
    assert all(titulo and texto for titulo, texto in (*pt.values(), *en.values()))
    assert len({titulo for titulo, _ in pt.values()}) == len(pt)  # a navegação traduz pelo título


def test_os_links_apontam_para_o_site_ou_para_o_github(manual):
    montar, _ = manual
    assert all((RAIZ / origem).is_file() for origem in montar.PAGINAS)
    texto = (
        "[a](uncertainty.md#como) [b](gui-guide.md#espectro) [c](../LICENSE) [d](https://x.org) [e](#aqui)\n"
        "```\n[f](uncertainty.md)\n```\n"
    )
    assert montar._com_links(texto, RAIZ / "docs" / "user-guide.md", "linha-de-comando.md") == (
        f"[a](incerteza.md#como) [b](guia/espectro.md) [c]({montar.GITHUB}/LICENSE) [d](https://x.org) [e](#aqui)\n"
        "```\n[f](uncertainty.md)\n```\n"
    )


def test_o_executor_das_receitas(manual, tmp_path):
    _, ex = manual
    celulas = ex.ler_celulas(
        "# %% [markdown]\n# # Título\n#\n# texto\n\n# %%\nx = 2\nprint('oi')\nx * 3\n\n"
        "# %%\nimport matplotlib.pyplot as plt\nplt.plot([x, 1])\n"
    )
    assert [c.markdown for c in celulas] == [True, False, False] and celulas[0].texto == "# Título\n\ntexto"
    ex.executar(celulas, "teste")
    assert celulas[1].saida == "oi\n6" and not celulas[1].figuras
    assert celulas[2].saida == "" and len(celulas[2].figuras) == 1  # a figura, e não o repr da linha
    pagina = ex.para_markdown(celulas, "teste", tmp_path)
    assert pagina.startswith("# Título") and "```text\noi\n6\n```" in pagina and (tmp_path / "teste-1.png").is_file()
    caderno = json.loads(ex.para_notebook(celulas))
    assert [c["cell_type"] for c in caderno["cells"]] == ["markdown", "code", "code"]
    assert "image/png" in caderno["cells"][2]["outputs"][0]["data"]
    with pytest.raises(ZeroDivisionError):  # uma receita que falha derruba a construção
        ex.executar(ex.ler_celulas("# %%\n1 / 0\n"), "teste")


def test_as_receitas_tem_titulo_e_programa(manual):
    _, ex = manual
    receitas = sorted((RAIZ / "examples" / "recipes").glob("*.py"))
    assert len(receitas) >= 5
    for receita in receitas:
        celulas = ex.ler_celulas(receita.read_text(encoding="utf-8"))
        assert celulas[0].markdown and celulas[0].texto.startswith("# "), receita.name
        assert sum(not c.markdown for c in celulas) >= 3, receita.name


def test_o_botao_das_demonstracoes_vira_a_dica_do_aplicativo(manual):
    """No site, o link ``sh-analyzer:`` não abre nada: fica a dica de onde ele está no aplicativo (CIE-08)."""
    montar, _ = manual
    texto = "Veja. [Abrir no SH-Analyzer](sh-analyzer:demonstracao/vazamento) [b](#aliasing)"
    assert montar._sem_links_do_aplicativo(texto, "pt") == (
        'Veja. *No aplicativo: a paleta (Ctrl+K), "Demonstração".* [b](#aliasing)'
    )
    assert "sh-analyzer:" not in montar._sem_links_do_aplicativo(texto, "en")
