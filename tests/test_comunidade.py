"""Os arquivos de comunidade (DOC-06) e o CHANGELOG gerado (DOC-07): existem, apontam para arquivos que existem e estão
em dia com o que o aplicativo usa."""

import re
import sys
import tomllib
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "empacotamento"))

import changelog  # noqa: E402
import fotografar  # noqa: E402

PAGINAS = [
    "README.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    "CHANGELOG.md",
    "docs/commercial-use.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
]


@pytest.mark.parametrize("tema", ["claro", "escuro"])
def test_a_foto_do_aplicativo_no_readme_e_da_versao_atual(tema):
    """DOC-05: a foto é refeita a cada versão (``scripts/ci.sh readme``), com a versão do rodapé gravada no arquivo."""
    versao = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    foto = RAIZ / "docs" / "images" / "readme" / f"aplicativo-{tema}.webp"
    assert fotografar.versao_da_foto(foto) == versao, "refaça a foto do README: scripts/ci.sh readme"


def test_o_changelog_esta_em_dia():
    assert changelog.main(["--conferir"]) == 0


def test_o_changelog_sai_das_novidades():
    novidades = "A v2.0.1 traz X:\n\n- um;\n\nA v2.0 traz Y:\n\n- dois.\n"
    citacao = "version: 2.0.1\ndate-released: 2030-02-03\n"
    texto = changelog.montar(novidades, citacao, "## [2.0.0] - 2030-01-02\n")
    assert changelog.TITULO.findall(texto) == [("2.0.1", "2030-02-03"), ("2.0.0", "2030-01-02")]
    assert "compare/v2.0.0...v2.0.1" in texto and "releases/tag/v2.0.0" in texto
    assert changelog.montar(novidades, citacao, texto) == texto  # gerar de novo não muda nada
    with pytest.raises(SystemExit, match="2.0.0"):
        changelog.montar(novidades, citacao, "")


@pytest.mark.parametrize("pagina", PAGINAS)
def test_os_links_das_paginas_existem(pagina):
    arquivo = RAIZ / pagina
    texto = arquivo.read_text(encoding="utf-8")
    for alvo in re.findall(r"\]\(([^)#\s]+)", texto):
        if not alvo.startswith(("http://", "https://", "mailto:")):
            assert (arquivo.parent / alvo).exists(), f"{pagina}: {alvo}"


def test_os_modelos_de_issue():
    """Os ``id`` de um formulário são únicos, e os que o uso comercial e o aplicativo citam pelo endereço existem."""
    pasta = RAIZ / ".github" / "ISSUE_TEMPLATE"
    for nome in ("defeito", "funcao", "licenca-comercial"):
        texto = (pasta / f"{nome}.yml").read_text(encoding="utf-8")
        ids = re.findall(r"^    id: (\S+)$", texto, re.M)
        assert ids and len(ids) == len(set(ids)), nome
        assert re.search(r"^name: ", texto, re.M) and re.search(r"^description: ", texto, re.M)
    citados = re.findall(r"template=([\w-]+\.yml)", (RAIZ / "docs" / "commercial-use.md").read_text(encoding="utf-8"))
    assert citados and all((pasta / c).is_file() for c in citados)
