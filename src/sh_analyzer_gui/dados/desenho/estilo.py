"""O estilo do Matplotlib de cada figura (as fontes, a grade, os números no idioma, o LaTeX seguro). Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import TYPE_CHECKING

from ..figura import Estilo, Figura, cor_da_paleta
from ..unidades import PREFIXO_DO_EXPOENTE, aceita_prefixos, expoente_de_engenharia
from ..unidades import grandeza as grandeza_da_unidade
from .base import (
    _ESPECIAIS_DO_LATEX,
    _UNICODE_NO_LATEX,
    FAMILIAS_DO_MATPLOTLIB,
    GRANDEZAS_EM_INGLES,
    LIMIAR_DO_TEMPO_EM_MS,
    PASTA_DAS_FONTES,
    _Plano,
    _registradas,
    _registrando,
)

if TYPE_CHECKING:
    from matplotlib.ticker import FuncFormatter


def registrar_as_fontes() -> None:
    """As fontes do aplicativo no Matplotlib (uma vez; a STIX e a DejaVu já vêm com ele). Na primeira figura, e não
    na partida (ler a Inter variável leva ~0,8 s); com o lock, porque os desenhos rodam em tarefas, e duas delas não
    podem registrar ao mesmo tempo (o ``fontManager`` não é seguro entre threads)."""
    from matplotlib import font_manager  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    global _registradas
    with _registrando:
        if not _registradas:
            for arquivo in sorted(PASTA_DAS_FONTES.glob("*.ttf")):
                font_manager.fontManager.addfont(str(arquivo))
            _registradas = True


FAMILIAS_DO_LATEX = {
    "STIX": ("serif", "Times"),
    "DejaVu Sans": ("sans-serif", "Helvetica"),
    "Inter": ("sans-serif", "Helvetica"),
}
"""A família do estilo -> a do LaTeX (as que o Matplotlib conhece no ``usetex``: o Times e a Helvetica do PSNFSS)."""


PREAMBULO_DO_LATEX = r"\usepackage{amsmath}\usepackage{amssymb}" + "".join(
    rf"\DeclareUnicodeCharacter{{{codigo}}}{{{comando}}}" for codigo, comando in _UNICODE_NO_LATEX.items()
)
"""O que o texto das figuras usa além do LaTeX puro: a matemática da AMS e as letras gregas e os sinais que os
nomes automáticos escrevem em Unicode (o µ dos prefixos, o Ω, o Δ, o espaço fino do milhar)."""


@lru_cache(maxsize=1)
def latex_instalado() -> str | None:
    """``None`` com o LaTeX do ``usetex`` instalado (o ``latex``, o ``dvipng`` e o cm-super, que o Matplotlib
    exige), ou o que falta."""
    import shutil
    import subprocess

    faltam = [p for p in ("latex", "dvipng", "kpsewhich") if shutil.which(p) is None]
    if not faltam:
        try:
            # Sem o arquivo, o kpsewhich sai com 1 e a saída vem vazia: é a resposta.
            achado = subprocess.run(
                ["kpsewhich", "type1ec.sty"], capture_output=True, text=True, timeout=10, check=False
            )
            if not achado.stdout.strip():
                faltam.append("o cm-super")
        except (OSError, subprocess.SubprocessError):
            faltam.append("o kpsewhich")
    return ", ".join(faltam) if faltam else None


def com_o_latex(estilo: Estilo) -> bool:
    """Se o desenho deste estilo compõe o texto pelo LaTeX (pedido e instalado)."""
    return estilo.latex and latex_instalado() is None


def parametros_do_estilo(estilo: Estilo, *, latex: bool | None = None) -> dict:
    """Os ``rcParams`` do estilo: o desenho e a rasterização rodam dentro deles (o Matplotlib lê parte deles na
    hora de desenhar, e não na de criar). ``latex``: o texto pelo LaTeX (``None``: :func:`com_o_latex`)."""
    familia, matematica = FAMILIAS_DO_MATPLOTLIB[estilo.familia]
    direcao = "in" if estilo.marcas_para_dentro else "out"
    extra = {}
    if com_o_latex(estilo) if latex is None else latex:
        generica, nome = FAMILIAS_DO_LATEX[estilo.familia]
        extra = {
            "text.usetex": True,
            "font.family": generica,
            f"font.{generica}": [nome],
            "text.latex.preamble": PREAMBULO_DO_LATEX,
        }
    return {
        "font.family": familia,
        "mathtext.fontset": matematica,
        "font.size": estilo.texto_pt,
        "axes.labelsize": estilo.texto_pt,
        "axes.titlesize": estilo.rotulo_do_painel_pt,
        "legend.fontsize": estilo.legenda_pt,
        "xtick.labelsize": estilo.marcas_pt,
        "ytick.labelsize": estilo.marcas_pt,
        "axes.linewidth": estilo.eixo_pt,
        "xtick.major.width": estilo.eixo_pt,
        "ytick.major.width": estilo.eixo_pt,
        "xtick.minor.width": estilo.eixo_pt * 0.7,
        "ytick.minor.width": estilo.eixo_pt * 0.7,
        "xtick.direction": direcao,
        "ytick.direction": direcao,
        "xtick.top": estilo.moldura,
        "ytick.right": estilo.moldura,
        "axes.spines.top": estilo.moldura,
        "axes.spines.right": estilo.moldura,
        "axes.grid": estilo.grade,
        "axes.grid.which": "both" if estilo.grade and estilo.grade_secundaria else "major",
        "axes.axisbelow": True,
        "grid.color": "0.85",
        "grid.linestyle": "-",
        "grid.linewidth": estilo.eixo_pt * 0.8,
        "grid.alpha": 1.0,
        "lines.linewidth": estilo.linha_pt,
        "path.simplify": False,
        "axes.unicode_minus": True,
        "axes.titlelocation": "left",
        "axes.titlepad": 3.0,
        "legend.frameon": False,
        "xtick.minor.visible": estilo.marcas_menores or (estilo.grade and estilo.grade_secundaria),
        "ytick.minor.visible": estilo.marcas_menores or (estilo.grade and estilo.grade_secundaria),
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
        **extra,
    }


def _grade_secundaria(eixos, estilo) -> None:
    """As linhas da grade nas marcas menores, tracejadas e mais claras que as principais (a grade de leitura da vista
    com a secundária: docs/gui-plano-v1.1.md, B.4)."""
    if not (estilo.grade and estilo.grade_secundaria):
        return
    for eixo in eixos:
        eixo.grid(True, which="minor", color="0.9", linestyle=(0, (2.0, 2.0)), linewidth=estilo.eixo_pt * 0.6)


@lru_cache(maxsize=1)
def _classe_dos_numeros():
    """A classe do formatador, criada no primeiro uso: ela herda do Matplotlib, e importar o desenho não o carrega."""
    from matplotlib.ticker import ScalarFormatter

    class _NumerosDoIdioma(ScalarFormatter):
        """O formatador do Matplotlib (as casas certas para as marcas), com o separador e o menos tipográfico."""

        def __init__(self, separador: str, matematica: bool = False):
            super().__init__(useOffset=False, useMathText=matematica)
            self.set_powerlimits((-4, 5))
            self.separador = separador

        def __call__(self, x, pos=None):
            return super().__call__(x, pos).replace(".", self.separador)

        def fix_minus(self, s):
            return s.replace("-", "−")

    return _NumerosDoIdioma


def _NumerosDoIdioma(separador: str, matematica: bool = False):  # noqa: N802 (o nome da classe que ela cria)
    """O formatador do Matplotlib com o separador do idioma (a classe de :func:`_classe_dos_numeros`)."""
    return _classe_dos_numeros()(separador, matematica)


def _numeros_do_log(separador: str) -> FuncFormatter:
    from matplotlib.ticker import FuncFormatter  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    return FuncFormatter(lambda v, _p=None: f"{v:.10g}".replace("-", "−").replace(".", separador))


def _prefixo(unidade: str, maior: float, fixo: int | None = None) -> tuple[float, str]:
    """O fator e o prefixo do SI que deixam ``maior`` entre 1 e 1000, ou o ``fixo`` (o expoente que o painel
    escolheu); nenhum numa unidade sem prefixo, como °C, ou num eixo sem unidade."""
    if not unidade or not aceita_prefixos(unidade):
        return 1.0, ""
    if fixo is not None:
        return 10.0**-fixo, PREFIXO_DO_EXPOENTE[fixo]
    if not (maior > 0 and math.isfinite(maior)):
        return 1.0, ""
    expoente = expoente_de_engenharia(maior)
    return 10.0**-expoente, PREFIXO_DO_EXPOENTE[expoente]


def _nome_da_grandeza(unidade: str, grandeza: str, idioma: str, textos: dict) -> str:
    nome = grandeza or (grandeza_da_unidade(unidade) if unidade else "")
    if not nome:
        return textos["valor"]
    return GRANDEZAS_EM_INGLES.get(nome.lower(), nome) if idioma == "en" else nome[0].upper() + nome[1:]


def _aviso_no_eixo(eixo, texto: str) -> None:
    eixo.set_xticks([])
    eixo.set_yticks([])
    eixo.text(0.5, 0.5, texto, transform=eixo.transAxes, ha="center", va="center", color="0.45")


def _numeros(eixo, separador: str, formato_y: str = "") -> None:
    eixo.xaxis.set_major_formatter(_NumerosDoIdioma(separador))
    eixo.yaxis.set_major_formatter(_formatador(formato_y, separador))


def _formatador(formato: str, separador: str):
    """O formatador de um eixo (``figura.NUMEROS``), com o separador do idioma e o menos tipográfico."""
    from matplotlib.ticker import FuncFormatter  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    if formato == "cientifico":
        f = _NumerosDoIdioma(separador, matematica=True)
        f.set_powerlimits((0, 0))
        return f
    if formato == "engenharia":
        from matplotlib.ticker import EngFormatter

        engenharia = EngFormatter(sep="")
        return FuncFormatter(lambda v, p=None: engenharia(v, p).replace(".", separador).replace("-", "−"))
    if formato.startswith("casas_"):
        casas = int(formato.removeprefix("casas_"))
        return FuncFormatter(lambda v, _p=None: f"{v:.{casas}f}".replace(".", separador).replace("-", "−"))
    return _NumerosDoIdioma(separador)


def _escala_y_log(eixo, separador: str) -> None:
    """O y logarítmico (o espectro em amplitude): os limites só com o que é positivo."""
    from matplotlib.ticker import NullFormatter  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    y0, y1 = eixo.get_ylim()
    eixo.set_yscale("log")
    if y1 > 0:
        eixo.set_ylim(y0 if y0 > 0 else y1 * 1e-4, y1)
    eixo.yaxis.set_major_formatter(_numeros_do_log(separador))
    eixo.yaxis.set_minor_formatter(NullFormatter())


def erro_no_texto(texto: str) -> str | None:
    """Por que ``texto`` não se desenha (a matemática entre ``$`` que o mathtext não entende), ou ``None``. Os campos
    da área Figuras conferem com ela antes de aceitar um texto."""
    from matplotlib import cbook  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    if not texto or not cbook.is_math_text(texto):
        return None
    from matplotlib.mathtext import MathTextParser

    try:
        MathTextParser("path").parse(texto, dpi=72)
    except ValueError as erro:
        linhas = [linha.strip() for linha in str(erro).splitlines() if linha.strip()]
        return linhas[-1] if linhas else "a matemática entre $ não se desenha"
    return None


def _seguro(texto: str) -> str:
    """Um texto do usuário pronto para o Matplotlib: o que o mathtext não entende sai como foi escrito (com o LaTeX
    de verdade, ele vai como está: quem decide é o LaTeX)."""
    from matplotlib import rcParams

    if rcParams["text.usetex"]:
        return texto
    return texto.replace("$", r"\$") if erro_no_texto(texto) else texto


def para_o_latex(texto: str) -> str:
    r"""Um texto pronto para o LaTeX: fora da matemática (entre ``$`` não escapados), o ``%``, o ``&``, o ``#`` e o
    ``^`` viram letras; os comandos (``\textbf{}``) e a matemática ficam. O ``_`` o Matplotlib já trata (o pacote
    ``underscore``)."""
    saida, na_matematica, anterior = [], False, ""
    for c in texto:
        if c == "$" and anterior != "\\":
            na_matematica = not na_matematica
            saida.append(c)
        elif not na_matematica and c in _ESPECIAIS_DO_LATEX and anterior != "\\":
            saida.append(_ESPECIAIS_DO_LATEX[c])
        else:
            saida.append(c)
        anterior = c
    return "".join(saida)


def _rotulo(nome_automatico: str, nome_do_painel: str | None, unidade: str) -> str:
    """O rótulo de um eixo: o nome da grandeza (o do painel, se ele tem um) e a unidade com o prefixo."""
    nome = nome_automatico if nome_do_painel is None else _seguro(nome_do_painel)
    if not nome:
        return ""
    return f"{nome} ({unidade})" if unidade else nome


def _rc_da_linha() -> float:
    from matplotlib import rcParams

    return float(rcParams["lines.linewidth"])


def _fator_do_tempo(janela: tuple[float, float], prefixo: int | None) -> tuple[float, str]:
    if prefixo is not None:
        return 10.0**-prefixo, f"{PREFIXO_DO_EXPOENTE[prefixo]}s"
    return (1000.0, "ms") if janela[1] - janela[0] < LIMIAR_DO_TEMPO_EM_MS else (1.0, "s")


def _aplicar_a_paleta(plano: _Plano, figura: Figura) -> None:
    """A cor de cada traço do painel pela paleta da figura (na ordem em que aparecem; ``{}`` sem paleta)."""
    tracos = [s.traco for f in plano.faixas for s in f.series] + [s.traco for s in plano.espectros + plano.direita]
    tracos = list(dict.fromkeys(tracos))
    paleta = figura.estilo.paleta
    cores = ((t, cor_da_paleta(paleta, k, len(tracos))) for k, t in enumerate(tracos)) if paleta else ()
    plano.paleta = {t: cor for t, cor in cores if cor is not None}
