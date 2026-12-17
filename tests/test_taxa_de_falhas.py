"""O ``scripts/taxa_de_falhas.py`` (os testes instáveis, QLD-08): quem está na quarentena e a tabela da rodada noturna."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import taxa_de_falhas  # noqa: E402

# O marcador entra pelo format: escrito aqui por extenso, o próprio script acharia este arquivo.
MARCADO = """import pytest


{marca}(
    motivo="às vezes",
    desde="2026-12-16",
)
def test_que_falha_as_vezes(qtbot):
    pass


def test_firme():
    pass
""".format(marca="@pytest.mark.instavel")


def test_os_marcados_sao_achados_tambem_nas_subpastas(tmp_path):
    (tmp_path / "gui").mkdir()
    (tmp_path / "gui" / "test_gui_x.py").write_text(MARCADO, encoding="utf-8")
    (tmp_path / "test_raiz.py").write_text(MARCADO, encoding="utf-8")
    assert taxa_de_falhas._marcados_como_instaveis(tmp_path) == {
        ("test_gui_x", "test_que_falha_as_vezes"),
        ("test_raiz", "test_que_falha_as_vezes"),
    }


def test_a_tabela_separa_o_instavel_novo_do_que_esta_na_quarentena(tmp_path, monkeypatch):
    monkeypatch.setattr(taxa_de_falhas, "_marcados_como_instaveis", lambda: {("test_gui_x", "test_que_falha_as_vezes")})
    relatorio = tmp_path / "rodada-1.xml"
    relatorio.write_text(
        '<testsuites><testsuite name="pytest">'
        '<testcase classname="tests.gui.test_gui_x" name="test_que_falha_as_vezes"><failure message="x"/></testcase>'
        '<testcase classname="tests.gui.test_gui_x" name="test_firme"><failure message="y"/></testcase>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    texto, novo = taxa_de_falhas.tabela([relatorio])
    assert novo
    assert "| `tests.gui.test_gui_x::test_que_falha_as_vezes` | 1 de 1 (100 %) | sim |" in texto
    assert "| `tests.gui.test_gui_x::test_firme` | 1 de 1 (100 %) | **não: um instável novo** |" in texto
