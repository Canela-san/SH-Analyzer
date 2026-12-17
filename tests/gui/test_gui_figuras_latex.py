"""O LaTeX de verdade no texto das figuras (docs/gui-melhorias.md, 5.4, P3): o ``usetex`` pedido no estilo, a volta
ao mathtext (sem o LaTeX, ou com um texto que ele recusa) com o aviso da conferência, e o pacote reproduzível que o
recusa. Sem tela; os desenhos pelo LaTeX só onde ele está instalado."""

import io

import pytest

pytest.importorskip("PySide6")

from sh_analyzer_gui.dados import desenho_da_figura as dd  # noqa: E402
from sh_analyzer_gui.dados import figura as fig  # noqa: E402
from sh_analyzer_gui.dados import verificador as vf  # noqa: E402
from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao, gravar  # noqa: E402
from sh_analyzer_gui.dados.figura import Estilo, Figura, Painel  # noqa: E402
from test_gui_desenho_da_figura import TENSAO, Dados, _vista  # noqa: E402

VISTAS = {"t": _vista("t", TENSAO)}
COM_LATEX = pytest.mark.skipif(dd.latex_instalado() is not None, reason="sem o LaTeX do usetex")


def _figura(titulo: str = r"THD (%) & $\Delta V_{\mathrm{rms}}$ #1") -> Figura:
    return Figura("f", "LaTeX", "ieee_1", estilo=Estilo(latex=True), paineis=(Painel("a", vista="t", titulo=titulo),))


def test_os_especiais_fora_da_matematica():
    assert dd.para_o_latex(r"THD (%) & V_A #1 $x^2 \% y$ a^b \% c") == r"THD (\%) \& V_A \#1 $x^2 \% y$ a\^{}b \% c"
    assert dd.para_o_latex(r"custa \$5 & $a$") == r"custa \$5 \& $a$"


def test_o_estilo_guarda_o_latex():
    f = _figura()
    assert (
        fig.de_dict(fig.para_dict(f, lambda v: {}), "f", lambda d, o: pytest.fail("a figura não tem vista congelada"))
        == f
    )
    assert fig.estilo_de_dict({"latex": True}, "o estilo").latex
    assert "text.usetex" not in dd.parametros_do_estilo(Estilo())


def test_sem_o_latex_instalado_a_figura_sai_pelo_mathtext_com_o_aviso(monkeypatch):
    monkeypatch.setattr(dd, "latex_instalado", lambda: "latex, dvipng")
    pagina = dd.desenhar(_figura(), VISTAS, Dados(5_000), dpi=80)
    pagina.pixels()
    assert "text.usetex" not in pagina.rc and "não está instalado (falta: latex, dvipng)" in pagina.aviso_do_latex
    (aviso,) = [a for a in vf.verificar(pagina, _figura()) if a.tipo == "latex"]
    assert aviso.conserto == "figura" and not vf.corrigir(_figura(), aviso).estilo.latex
    # Sem o pedido, nem aviso.
    sem_pedido = dd.desenhar(_figura().com(estilo=Estilo()), VISTAS, Dados(5_000), dpi=80)
    assert sem_pedido.aviso_do_latex == ""


@COM_LATEX
def test_o_texto_composto_pelo_latex(tmp_path):
    pagina = dd.desenhar(_figura(), VISTAS, Dados(5_000), dpi=80)
    assert pagina.rc["text.usetex"] and pagina.aviso_do_latex == ""
    assert pagina.pixels().shape[2] == 4
    (titulo,) = [t for t in pagina.grupos["a"][0].texts + [pagina.grupos["a"][0].title] if "THD" in t.get_text()]
    assert titulo.get_text().startswith(r"THD (\%) \&")
    assert not [a for a in vf.verificar(pagina, _figura()) if a.tipo == "latex"]
    pdf = io.BytesIO()
    gravar(pagina, _figura(), pdf, OpcoesDeExportacao("pdf", 300.0), proveniencia={})
    assert pdf.getvalue().startswith(b"%PDF")


@COM_LATEX
def test_o_texto_que_o_latex_recusa_volta_ao_mathtext():
    pagina = dd.desenhar(_figura(r"\comandoquenaoexiste{x}"), VISTAS, Dados(5_000), dpi=80)
    assert "text.usetex" not in pagina.rc and "recusou" in pagina.aviso_do_latex
    assert pagina.pixels().shape[2] == 4


def test_o_pacote_recusa_o_latex(tmp_path):
    from sh_analyzer_gui.dados.pacote import PacoteInvalido, empacotar

    with pytest.raises(PacoteInvalido, match="LaTeX"):
        empacotar(
            _figura(), VISTAS, Dados(5_000), tmp_path / "p.zip", OpcoesDeExportacao("pdf", 300.0), proveniencia={}
        )
