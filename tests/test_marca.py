"""Testes de ``report/gerar_marca.py``: os SVGs da marca commitados em ``docs/images/`` são os que o script gera
(ninguém editou um à mão nem esqueceu de refazê-los depois de mudar o desenho)."""

import importlib.util
import sys
import xml.dom.minidom
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "report" / "gerar_marca.py"


@pytest.fixture(scope="module")
def gm():
    spec = importlib.util.spec_from_file_location("gerar_marca", SCRIPT)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    yield modulo
    sys.modules.pop(spec.name, None)


def test_svgs_commitados_sao_os_que_o_script_gera(gm):
    for nome, conteudo in gm.svgs().items():
        commitado = RAIZ / "docs" / "images" / nome
        assert commitado.exists(), f"{nome}: rode 'uv run report/gerar_marca.py' e commite o SVG"
        assert commitado.read_bytes() == conteudo.encode("utf-8"), (
            f"{nome} difere do que report/gerar_marca.py gera: rode o script e commite o SVG"
        )


def test_svgs_sao_xml_valido_com_titulo_e_descricao(gm):
    for nome, conteudo in gm.svgs().items():
        raiz = xml.dom.minidom.parseString(conteudo.encode("utf-8")).documentElement
        assert raiz.tagName == "svg", nome
        assert raiz.getElementsByTagName("title")[0].firstChild.nodeValue == "SH-Analyzer", nome
        assert raiz.getElementsByTagName("desc")[0].firstChild.nodeValue, nome


def test_main_grava_os_arquivos_na_pasta_pedida(gm, tmp_path):
    assert gm.main(["--saida", str(tmp_path)]) == 0
    assert sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*.svg")) == sorted(gm.svgs())


def test_a_interface_grafica_leva_o_icone_atual():
    """O pacote da interface (``src/sh_analyzer_gui/recursos/``) leva uma cópia do ícone, para funcionar
    instalado; a cópia tem de ser a de ``docs/images/``, a que o ``gerar_marca.py`` gera."""
    for nome in ("app-icon.svg", "app-icon-small.svg"):
        copia = RAIZ / "src" / "sh_analyzer_gui" / "recursos" / nome
        assert copia.read_bytes() == (RAIZ / "docs" / "images" / nome).read_bytes(), (
            f"{copia.relative_to(RAIZ)} difere de docs/images/{nome}: copie o de docs/images/"
        )
