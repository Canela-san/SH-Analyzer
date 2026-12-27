"""A figura em pgfplots (docs/gui-melhorias.md, 5.3, P3; ``dados/pgfplots.py``): o código e as tabelas lidos da
página desenhada, e o ``.tex`` compilado de verdade onde há o LaTeX com o pgfplots. Sem tela."""

import io
import shutil
import subprocess
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")

from sh_analyzer_gui.dados import desenho_da_figura as dd  # noqa: E402
from sh_analyzer_gui.dados import exportar_figura as ex  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados import pgfplots  # noqa: E402
from sh_analyzer_gui.dados.espectros import Desenho, Marcas  # noqa: E402
from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao  # noqa: E402
from sh_analyzer_gui.dados.figura import Figura, Painel  # noqa: E402
from sh_analyzer_gui.dados.piramide import construir  # noqa: E402
from test_gui_desenho_da_figura import TENSAO, Dados, _vista  # noqa: E402
from test_gui_figuras_estilo_p2 import VISTAS, _completa  # noqa: E402


def _compila(pasta, tex) -> bool:
    """Compila um documento com o ``tex`` (``\\input``) na ``pasta``; ``None`` sem o LaTeX com o pgfplots."""
    if shutil.which("pdflatex") is None or shutil.which("kpsewhich") is None:
        pytest.skip("sem o pdflatex")
    if not subprocess.run(["kpsewhich", "pgfplots.sty"], capture_output=True, text=True, check=False).stdout.strip():
        pytest.skip("sem o pgfplots")
    (pasta / "doc.tex").write_text(
        "\\documentclass{article}\n\\usepackage[T1]{fontenc}\n\\usepackage{pgfplots}\n"
        "\\pgfplotsset{compat=1.18}\n\\begin{document}\n"
        f"\\input{{{tex.name}}}\n\\end{{document}}\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=pasta,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    assert r.returncode == 0, r.stdout[-3000:]
    return (pasta / "doc.pdf").stat().st_size > 1000


def test_os_paineis_as_curvas_em_tabelas_a_legenda_e_os_textos(tmp_path):
    f = _completa()
    pagina = ex.desenhar_para_exportar(f, VISTAS, Dados(20_000), OpcoesDeExportacao("pgfplots", 150.0))
    destino = tmp_path / "Rede.tex"
    ex.gravar(pagina, f, destino, OpcoesDeExportacao("pgfplots", 150.0), proveniencia={"figura": "f"})
    texto = destino.read_text(encoding="utf-8")
    pasta = pgfplots.pasta_dos_dados(destino)
    tabelas = sorted(pasta.glob("*.csv"))
    linhas = [linha for ax in pagina.mpl.axes for linha in ax.get_lines() if np.size(linha.get_xdata())]
    assert len(tabelas) == len(linhas) and texto.count("\\begin{axis}") == len(pagina.mpl.axes)
    assert "\\providecommand{\\shpastadosdados}{Rede-dados}" in texto and "Proveniência" in texto
    # A primeira tabela é a primeira curva desenhada (a reduzida, no dpi pedido).
    primeira = np.loadtxt(tabelas[0], delimiter=",", skiprows=1)
    x, y = map(np.asarray, linhas[0].get_data())
    assert tabelas[0].read_text().startswith("x,y\n") and primeira.shape == (len(x), 2)
    np.testing.assert_allclose(primeira[:, 1], y, rtol=1e-8)
    assert "\\addlegendentry" in texto and "legend columns=2" in texto
    assert (
        "Rede de casa" in texto and "Nota: 60 Hz" in texto and "pico" in texto and "-- cycle" in texto
    )  # o texto com a seta
    assert "use comma" in texto  # o idioma da figura
    assert _compila(tmp_path, destino)


def test_o_espectro_em_log_a_legenda_unica_e_os_dados_dentro_do_codigo(tmp_path):
    rng = np.random.default_rng(5)
    niveis = -100 + 5 * rng.standard_normal(40_001)
    niveis[60] = 40.0
    desenho = Desenho(niveis, construir(niveis)[0], Marcas((), float("nan"), ()), 0.0, 5.0)
    vistas = {"e": _vista("e", TENSAO, tipo="espectro", frequencia_log=True)}
    f = replace(fig.nova("f", "Espectro 100% & #1", "ieee_1", vista="e"), idioma="en")
    destino = tmp_path / "espectro.tex"
    ex.exportar(f, vistas, Dados(1000, espectro=desenho), destino, OpcoesDeExportacao("pgfplots"))
    texto = destino.read_text(encoding="utf-8")
    assert "xmode=log" in texto and "use comma" not in texto
    assert _compila(tmp_path, destino)
    # Copiado: um .tex só, com os dados dentro.
    dentro = ex.em_bytes(_completa(legenda_unica=True), VISTAS, Dados(5_000), OpcoesDeExportacao("pgfplots"))
    assert b"row sep=" in dentro and b"shpastadosdados" not in dentro
    unico = tmp_path / "unica.tex"
    unico.write_bytes(dentro)
    assert _compila(tmp_path, unico)
    # A legenda única com traços que um painel só não tem: uma tabela na página.
    vistas = {"v": VISTAS["v"], "t": _vista("t", TENSAO)}
    mista = Figura(
        "m",
        "Mista",
        "ieee_2",
        colunas=2,
        legenda_unica=True,
        paineis=(Painel("a", 0, 0, vista="t"), Painel("b", 0, 1, vista="v")),
    )
    destino = tmp_path / "mista.tex"
    ex.exportar(mista, vistas, Dados(5_000), destino, OpcoesDeExportacao("pgfplots"))
    assert "\\begin{tabular}" in destino.read_text(encoding="utf-8") and _compila(tmp_path, destino)


def test_o_texto_para_o_latex_e_as_opcoes():
    assert (
        pgfplots.texto_para_o_latex(r"THD_A (%) {x} 5 µV $\Delta t_1$")
        == r"THD\_A (\%) \{x\} 5 \textmu{}V $\Delta t_1$"
    )
    assert pgfplots.texto_para_o_latex(r"\textbf{a} & b", ja_latex=True) == r"\textbf{a} & b"
    assert not OpcoesDeExportacao("pgfplots", rasterizar_curvas=True).rasterizar_curvas
    assert ex.FORMATOS["pgfplots"].extensao == ".tex" and ex.FORMATOS["pgfplots"].vetorial
    f = Figura("f", "Imagem", "ieee_1", paineis=(Painel("a", imagem="/nao/existe.png"),))
    saida = io.BytesIO()
    ex.exportar(f, {}, Dados(1000), saida, OpcoesDeExportacao("pgfplots"))
    assert b"\\begin{tikzpicture}" in saida.getvalue()
    assert dd  # o desenho é o mesmo das outras exportações
