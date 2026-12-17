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
    assert montar._sem_links_do_aplicativo(texto) == (
        'Veja. *No aplicativo: a paleta (Ctrl+K), "Demonstração".* [b](#aliasing)'
    )


@pytest.fixture
def montado(manual, tmp_path, monkeypatch):
    """O manual montado sem rodar as receitas (o job ``manual`` da CI roda o site inteiro, com o ``--strict``)."""
    montar, _ = manual
    monkeypatch.setenv("SH_ANALYZER_VERSAO_DO_SITE", "9.8.7")
    configuracao = montar.montar(tmp_path / "fonte", rodar_receitas=False)
    return montar, configuracao.read_text(encoding="utf-8"), configuracao.parent / "docs"


def test_o_site_e_so_em_portugues_com_a_letra_do_aplicativo(montado):
    _, yml, docs = montado
    assert "i18n" not in yml and "language: pt-BR" in yml
    for coisa in (
        "pymdownx.keys",
        "pymdownx.tabbed",
        "abbr",
        "content.tabs.link",
        "content.tooltips",
        "navigation.instant",
    ):
        assert coisa in yml, coisa
    assert not (docs / "en").exists() and (docs / "index.md").is_file()
    fontes = sorted(p.name for p in (docs / "assets" / "fontes").glob("*.ttf"))
    assert fontes == [f"AtkinsonHyperlegibleNext-{p}.ttf" for p in ("Bold", "Regular", "SemiBold")]
    assert "http" not in (docs / "assets" / "estilo.css").read_text(encoding="utf-8")


def test_cada_secao_do_guia_mora_num_capitulo(manual):
    montar, _ = manual
    nos_capitulos = [
        e.removeprefix("guia:") for _, entradas in montar.CAPITULOS for e in entradas if e.startswith("guia:")
    ]
    assert sorted(nos_capitulos) == sorted(montar.secoes_do_guia("pt"))  # cada uma uma vez, e nenhuma a mais
    assert len(montar.CAPITULOS) == 10


def test_a_navegacao_e_numerada(montado):
    montar, yml, docs = montado
    navegacao = yml[yml.index("\nnav:") :]
    for numero, (titulo, _) in enumerate(montar.CAPITULOS, 1):
        assert f'"{numero}. {titulo}"' in navegacao
    assert '"3.1 Abrir capturas e pacotes": guia/abrir.md' in navegacao
    assert '"4.2 O espectro": guia/espectro.md' in navegacao
    for pagina in __import__("re").findall(r": ([\w/.-]+\.md)$", navegacao, __import__("re").M):
        assert (docs / pagina).is_file(), pagina


def test_o_capitulo_instalar_tem_os_comandos_do_apt(montado):
    _, _, docs = montado
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    try:
        import repositorio_apt

        texto = (docs / "instalar.md").read_text(encoding="utf-8")
        for comando in repositorio_apt.instrucoes():
            assert comando in texto
    finally:
        sys.path.remove(str(RAIZ / "empacotamento"))
    assert "@" not in texto.replace("@software", "")


def test_os_downloads_usam_a_versao_pedida(montado):
    _, _, docs = montado
    texto = (docs / "instalar.md").read_text(encoding="utf-8")
    for arquivo in ("windows-x64.exe", "macos-arm64.dmg", "macos-x86_64.dmg", "linux-x86_64.AppImage"):
        assert f"/releases/download/v9.8.7/sh-analyzer-v9.8.7-{arquivo}" in texto
    assert "9.8.7" in (docs / "index.md").read_text(encoding="utf-8")


def test_o_portal_tem_um_cartao_por_capitulo(montado):
    montar, _, docs = montado
    inicio = (docs / "index.md").read_text(encoding="utf-8")
    assert inicio.count('<div class="grid cards" markdown>') == 1
    for numero, (titulo, entradas) in enumerate(montar.CAPITULOS, 1):
        assert f"{numero}. {titulo}" in inicio, titulo
        assert f"]({montar.pagina_da_entrada(entradas[0])})" in inicio, titulo


def test_o_glossario_vira_as_dicas_do_mouse(manual, montado):
    montar, _ = manual
    texto = "FFT\n:   A transformada **rápida** de Fourier. Mais texto.\n\nPRU\n:   O microcontrolador de [tempo real](x.md).\n"
    assert montar.abreviacoes(texto) == (
        "*[FFT]: A transformada rápida de Fourier.\n*[PRU]: O microcontrolador de tempo real.\n"
    )
    _, _, docs = montado
    linhas = (docs.parent / "includes" / "abreviacoes.md").read_text(encoding="utf-8").splitlines()
    termos = [linha.split("]")[0] for linha in linhas]
    assert len(termos) >= 15 and len(set(termos)) == len(termos)
    assert all(linha.endswith(".") and "*" not in linha[2:] for linha in linhas)


def test_cada_foto_do_manual_e_de_uma_secao_do_guia(manual, monkeypatch):
    montar, _ = manual
    monkeypatch.syspath_prepend(str(RAIZ / "scripts"))
    import fotografar

    assert set(fotografar.FOTOS_DO_MANUAL) <= set(montar.secoes_do_guia("pt"))


def test_as_fotos_entram_no_alto_da_pagina_da_secao(manual, tmp_path, monkeypatch):
    montar, _ = manual
    fotos = tmp_path / "fotos"
    fotos.mkdir()
    for tema in ("claro", "escuro"):
        (fotos / f"espectro-{tema}.webp").write_bytes(b"RIFF")
    monkeypatch.setenv("SH_ANALYZER_FOTOS_DO_MANUAL", str(fotos))
    docs = montar.montar(tmp_path / "fonte", rodar_receitas=False).parent / "docs"
    espectro = (docs / "guia" / "espectro.md").read_text(encoding="utf-8")
    assert "](../assets/fotos/espectro-claro.webp#only-light)" in espectro
    assert "](../assets/fotos/espectro-escuro.webp#only-dark)" in espectro
    assert espectro.index("#only-light") < espectro.index("\n## ") if "\n## " in espectro else True
    assert (docs / "assets" / "fotos" / "espectro-escuro.webp").is_file()
    assert "assets/fotos" not in (docs / "guia" / "tempo.md").read_text(encoding="utf-8")  # sem a foto, nada


def test_o_passeio_tem_um_texto_para_cada_parte_que_o_fotografo_marca(manual, monkeypatch):
    montar, _ = manual
    monkeypatch.syspath_prepend(str(RAIZ / "scripts"))
    import fotografar

    assert tuple(montar.PASSEIO) == fotografar.PECAS_DO_PASSEIO


def test_o_passeio_numera_as_partes_na_foto_da_janela(manual, tmp_path, monkeypatch):
    montar, _ = manual
    fotos = tmp_path / "fotos"
    fotos.mkdir()
    for tema in ("claro", "escuro"):
        (fotos / f"janela-{tema}.webp").write_bytes(b"RIFF")
    marcas = {nome: [0.1 * n, 0.05 * n] for n, nome in enumerate(montar.PASSEIO, 1)}
    (fotos / "janela.json").write_text(json.dumps(marcas), encoding="utf-8")
    monkeypatch.setenv("SH_ANALYZER_FOTOS_DO_MANUAL", str(fotos))
    docs = montar.montar(tmp_path / "fonte", rodar_receitas=False).parent / "docs"
    janela = (docs / "guia" / "janela.md").read_text(encoding="utf-8")
    assert "](../assets/fotos/janela-claro.webp#only-light)" in janela
    assert "](../assets/fotos/janela-escuro.webp#only-dark)" in janela
    assert '<span class="passeio__marca" style="left: 10.00%; top: 5.00%">1</span>' in janela
    assert f'style="left: {0.1 * len(marcas):.2%}; top: {0.05 * len(marcas):.2%}">{len(marcas)}</span>' in janela
    lista = [linha for linha in janela.splitlines() if linha[:1].isdigit() and ". **" in linha]
    assert len(lista) == len(montar.PASSEIO) and lista[0].startswith("1. **As três áreas")
    assert janela.index("passeio__marca") < janela.index("A barra de cima")  # o passeio vem antes do texto da seção


def test_o_endereco_do_site_e_o_do_repositorio_apt(manual):
    montar, _ = manual
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    try:
        import deb
    finally:
        sys.path.remove(str(RAIZ / "empacotamento"))
    assert deb.URL_DO_REPOSITORIO + "/" == montar.SITE_DO_PROJETO


def test_o_manual_inteiro_tem_a_capa_com_a_versao_e_o_link_do_pdf(montado):
    montar, yml, docs = montado
    capa = (docs.parent / "capa.html").read_text(encoding="utf-8")
    assert "Versão 9.8.7" in capa and montar.SITE_DO_PROJETO + "manual/" in capa and "@" not in capa
    assert "- print-site:" in yml and 'cover_page_template: "capa.html"' in yml
    inicio = (docs / "index.md").read_text(encoding="utf-8")
    assert 'href="print_page/"' in inicio and f'href="{montar.PDF}"' in inicio
