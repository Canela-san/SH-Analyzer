r"""O desenho da figura com o Matplotlib (a F5.2; docs/gui-plan.md, 10.1 e 10.3), sem Qt: a figura do projeto
(``figura.py``) vira uma página do Matplotlib no tamanho dela, que a prévia (a área Figuras) e a exportação (a F5.4)
usam iguais.

**Os dados vêm de fora** (:class:`DadosDaFigura`): quem desenha não sabe de capturas abertas, de materializações nem
de temas. Para cada traço de tempo, a pirâmide e as amostras (as do canal ou as da materialização), a taxa, o início,
a conversão para a unidade física, a cor e o nome; para cada traço de espectro, o desenho já calculado pela vista
(``espectros.Desenho``) e o rótulo do eixo; e a janela que a vista mostra (os limites de um painel ligado sem limites
próprios).

**A vista de tempo** sai como ela está na tela: uma faixa por eixo (a mesma ordem, o tempo compartilhado e os números
do tempo só embaixo), ou todos os traços num eixo se ela sobrepõe. Os limites do y são os extremos exatos da janela
(pela pirâmide, com as pontas lidas das amostras), com 4 % de folga; os de um painel com ``limites_y`` valem quando a
vista tem uma faixa só.

**A fidelidade** (10.3): cada traço é reduzido pelo M4 (a primeira, a mínima, a máxima e a última amostra de cada
coluna, nos instantes delas) em 2 colunas por pixel do dispositivo final, **alinhadas aos pixels do eixo**: o desenho
tem duas passadas, a primeira acha o leiaute (os eixos, os rótulos, os limites já fixos) e a segunda reduz cada traço
nas colunas que caem sobre os pixels. Na linha de 1 pixel, a curva reduzida pinta o que a de todos os pontos pinta
(Jugel et al., 2014); no traço mais grosso da página, a borda do traço pode mudar de 1 pixel (ela depende da posição
de cada ponto dentro da coluna): ``tests/test_gui_desenho_da_figura.py`` compara as duas pixel a pixel (a distância
de Hausdorff de 1 pixel, ~5 % dos pixels de tinta na borda, nenhum pico perdido). Um eixo de 1 000 px desenha ~8 000
pontos de uma captura de qualquer tamanho. ``exato=False`` (a prévia na tela) troca a leitura das amostras pela
envoltória da pirâmide, com a primeira e a última de cada coluna lidas direto: o mesmo desenho a olho, sem ler a
captura inteira. ``todos_os_pontos=True`` desliga a redução.

**Os números** saem no idioma da figura (o separador decimal, o sinal de menos tipográfico) e com o prefixo do SI comum
ao eixo ("Tensão (kV)"); o tempo em ms abaixo de 2 s, como o ``adc_tool``. O painel pode fixar o prefixo de cada eixo
e trocar o nome da grandeza (a unidade vem sempre atrás, com o prefixo dos números).

**O estilo de cada elemento** (F5.7): o da figura vai nos ``rcParams`` (:func:`parametros_do_estilo`: as letras, as
espessuras, as marcas, a moldura, a grade), e o de cada traço do painel (``Painel.tracos``: a cor, a espessura, o
tracejado, o marcador, o nome) e a legenda (num canto, fora do eixo ou nenhuma) vão nos artistas. Os marcadores ficam
espaçados na linha (:data:`MARCADORES_POR_EIXO` por eixo, defasados entre os traços), e não em cada ponto da redução.
**Os textos do usuário** (os nomes, os rótulos) aceitam a matemática do mathtext (``$\Delta t$``); um que o mathtext
não entende sai como foi escrito, sem derrubar o desenho (:func:`erro_no_texto` diz por quê).

**O LaTeX de verdade** (``Estilo.latex``, o ``usetex`` do Matplotlib): o texto inteiro composto pelo LaTeX instalado
(o ``latex`` e o ``dvipng``), com os comandos dele (``\textbf``, o ``\text`` da AMS...). Fora da matemática, o ``%``, o ``&``, o ``#``
e o ``^`` valem como letras (:func:`para_o_latex`). Sem o LaTeX, ou com um texto que ele recusa, a figura sai pelo
mathtext, e :attr:`PaginaDesenhada.aviso_do_latex` diz por quê (a conferência o mostra).

**As anotações e o inset** (F5.8): as anotações da vista (``dados/anotacoes.py``: o texto, a seta, a região e a cota)
vão sobre os traços, na faixa delas, nas unidades do eixo; uma fora dos limites não aparece. O inset é um eixo dentro
do painel (num canto, ``Painel.inset``) com os mesmos traços da faixa dele no trecho ampliado: as curvas dele são
reduzidas nas colunas dos pixels dele, como as do eixo, e as linhas de ligação saem do retângulo do trecho.

**As vistas que ainda não entram** (as bandas, o espectrograma, os harmônicos) deixam o painel com um aviso; o
espectro congelado também (a cópia da vista não guarda o espectro, e recalculá-lo fica para depois).
"""

from __future__ import annotations

import dataclasses
import math
import threading
import weakref
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Protocol

import numpy as np
from matplotlib import cbook, font_manager, rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure as FiguraDoMatplotlib
from matplotlib.text import Text
from matplotlib.ticker import FuncFormatter, MaxNLocator, NullFormatter, ScalarFormatter
from matplotlib.transforms import Bbox, ScaledTranslation
from supraharmonicos.api import Cancelado

from . import figura as fig
from .anotacoes import Anotacao, texto_da_cota, texto_do_nivel
from .consulta import Amostras, consultar
from .espectros import Desenho, envoltoria_log
from .figura import Estilo, EstiloDoTraco, Figura, Painel, cor_da_paleta
from .grafico_generico import TIPOS_GENERICOS, GraficoGenerico
from .medida_da_anotacao import medir, texto_da_medida, valores_da_serie
from .piramide import Piramide
from .projeto import VistaSalva
from .receita import ReceitaDoTraco
from .unidades import PREFIXO_DO_EXPOENTE, aceita_prefixos, expoente_de_engenharia
from .unidades import grandeza as grandeza_da_unidade

PASTA_DAS_FONTES = Path(__file__).resolve().parents[1] / "recursos" / "fontes"
FAMILIAS_DO_MATPLOTLIB = {"STIX": ("STIXGeneral", "stix"), "DejaVu Sans": ("DejaVu Sans", "dejavusans"),
                          "Inter": ("Inter", "dejavusans"), "IBM Plex Sans": ("IBM Plex Sans", "dejavusans")}
"""A família do estilo -> (o nome dela no Matplotlib, as letras da matemática)."""
COLUNAS_POR_PIXEL = 2
DPI_DO_LEIAUTE = 150.0
LIMIAR_DO_TEMPO_EM_MS = 2.0
FOLGA_DO_Y = 0.04
MARCADORES_POR_EIXO = 10
MARCAS_DO_INSET = 3
COR_DAS_ANOTACOES = "#1a1a1a"
COR_DAS_REGIOES = "#808080"
COR_DAS_LIGACOES = "#4d4d4d"
LUGARES_DA_LEGENDA = {"melhor": {"loc": "best"}, "sup_dir": {"loc": "upper right"}, "sup_esq": {"loc": "upper left"},
                      "inf_dir": {"loc": "lower right"}, "inf_esq": {"loc": "lower left"},
                      "fora_dir": {"loc": "upper left", "bbox_to_anchor": (1.02, 1.0), "borderaxespad": 0.0},
                      "fora_acima": {"loc": "lower right", "bbox_to_anchor": (1.0, 1.02), "borderaxespad": 0.0},
                      "livre": {"loc": "center"}}
"""Os ``Painel.legenda`` no Matplotlib (fora do eixo, a legenda é uma só, com os traços de todas as faixas)."""
LOTE_DO_M4 = 1 << 23                    # amostras lidas de uma vez na redução exata (~64 MB em float64)
TEXTOS = {"pt-BR": {"tempo": "Tempo", "frequencia": "Frequência", "valor": "Valor", "nivel": "Nível",
                    "depois": "Congelado, este tipo de vista não desenha: religue o painel", "vazio": "Painel vazio",
                    "sem_dados": "Sem dados", "sem_imagem": "Imagem não encontrada: {}", "espectro_congelado": "O espectro congelado entra nas figuras depois"},
          "en": {"tempo": "Time", "frequencia": "Frequency", "valor": "Value", "nivel": "Level",
                 "depois": "Frozen, this view type does not draw: link the panel again", "vazio": "Empty panel", "sem_dados": "No data",
                 "sem_imagem": "Image not found: {}",
                 "espectro_congelado": "Frozen spectra come to figures later"}}
GRANDEZAS_EM_INGLES = {
    "aceleração": "Acceleration", "ângulo": "Angle", "campo magnético": "Magnetic field", "comprimento": "Length",
    "corrente": "Current", "deformação": "Strain", "deslocamento": "Displacement", "energia": "Energy",
    "força": "Force", "frequência": "Frequency", "iluminância": "Illuminance", "massa": "Mass",
    "percentual": "Percentage", "potência": "Power", "potência aparente": "Apparent power",
    "potência reativa": "Reactive power", "pressão": "Pressure", "resistência": "Resistance",
    "rotação": "Rotational speed", "temperatura": "Temperature", "tensão": "Voltage", "torque": "Torque",
    "umidade relativa": "Relative humidity", "vazão": "Flow rate", "velocidade": "Velocity"}
"""As grandezas do catálogo de ``unidades`` em inglês (o teste confere que nenhuma falta)."""


# ------------------------------------------------------------------ o que vem de fora

@dataclass(frozen=True, eq=False)
class SerieDoTempo:
    """Um traço de tempo: as ``amostras`` (a posição 0 é a amostra ``inicio`` do canal) e a ``piramide`` delas, a
    taxa, ``t0`` (o deslocamento no tempo, em s), a conversão ``valor = amostra · escala + deslocamento`` para a
    ``unidade``, e como desenhá-lo."""

    piramide: Piramide
    amostras: np.ndarray
    taxa_hz: float
    nome: str
    cor: str
    unidade: str = ""
    t0: float = 0.0
    escala: float = 1.0
    deslocamento: float = 0.0
    inicio: int = 0
    tracejado: bool = False
    grandeza: str = ""                  # a do canal ("tensão"), quando a unidade não a diz (uma unidade digitada)
    traco: str = ""                     # o id do traço na vista (o estilo dele no painel)

    def __post_init__(self) -> None:
        if not (self.taxa_hz > 0 and math.isfinite(self.taxa_hz)):
            raise ValueError(f"taxa inválida: {self.taxa_hz!r}")
        if len(self.amostras) != self.piramide.n_amostras:
            raise ValueError("as amostras e a pirâmide não são do mesmo tamanho")


@dataclass(frozen=True, eq=False)
class SerieDoEspectro:
    """Um traço de espectro: o desenho da vista (os níveis na escala dela, numa grade uniforme), o rótulo do eixo y
    ("dBV", "V") e se a frequência é logarítmica."""

    desenho: Desenho
    nome: str
    cor: str
    rotulo_y: str = ""
    frequencia_log: bool = False
    tracejado: bool = False
    traco: str = ""                     # o id do traço de tempo de que ele veio (o estilo dele no painel)


class DadosDaFigura(Protocol):
    """O que o desenho pede a quem tem as capturas (a área Figuras, com o projeto aberto; um teste, com vetores)."""

    def tempo(self, vista: VistaSalva, receita: ReceitaDoTraco) -> SerieDoTempo | None: ...

    def espectros(self, vista: VistaSalva) -> Sequence[SerieDoEspectro]: ...

    def janela(self, vista: VistaSalva) -> tuple[float, float] | None: ...

    # Opcional: o gráfico que uma vista de análise mostra (``grafico_generico``; quem não tem, não desenha esses tipos).
    # def generico(self, vista: VistaSalva) -> GraficoGenerico | None: ...


class DadosColhidos:
    """O que :func:`colher` tirou de outro :class:`DadosDaFigura`, guardado: a área Figuras colhe na thread da
    interface (as vistas abertas, as materializações) e desenha numa de trabalho, que só lê estes vetores."""

    def __init__(self):
        self._tempo: dict[tuple[int, ReceitaDoTraco], SerieDoTempo | None] = {}
        self._espectros: dict[int, list[SerieDoEspectro]] = {}
        self._janela: dict[int, tuple[float, float] | None] = {}
        self._generico: dict[int, GraficoGenerico | None] = {}
        self._ids: dict[int, str] = {}                 # id(vista) -> vista.id (a assinatura)

    def assinatura(self) -> tuple:
        """O que identifica os dados colhidos, com os vetores pela identidade: dois desenhos com a mesma assinatura
        leem os mesmos números (o retoque da página, ``dados/retoque.py``, só vale assim). O gráfico genérico,
        lido de novo da vista a cada vez, nunca se repete."""
        def chave(k):
            return (self._ids.get(k[0], k[0]), *k[1:]) if isinstance(k, tuple) else self._ids.get(k, k)

        return tuple((nome, tuple(sorted(((repr(chave(k)), _assinar(v)) for k, v in d.items()), key=lambda c: c[0])))
                     for nome, d in (("tempo", self._tempo), ("espectros", self._espectros),
                                     ("janela", self._janela), ("generico", self._generico)))

    def tempo(self, vista: VistaSalva, receita: ReceitaDoTraco) -> SerieDoTempo | None:
        return self._tempo.get((id(vista), receita))

    def espectros(self, vista: VistaSalva) -> list[SerieDoEspectro]:
        return self._espectros.get(id(vista), [])

    def janela(self, vista: VistaSalva) -> tuple[float, float] | None:
        return self._janela.get(id(vista))

    def generico(self, vista: VistaSalva) -> GraficoGenerico | None:
        return self._generico.get(id(vista))


def _assinar(v):
    """``v`` comparável sem copiar os vetores: os do NumPy (e o que não é dado simples) pela identidade."""
    if v is None or isinstance(v, (str, int, float, bool)):
        return v
    if isinstance(v, np.ndarray):
        return ("vetor", id(v))
    if isinstance(v, (list, tuple)):
        return tuple(_assinar(x) for x in v)
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        return (type(v).__name__, tuple(_assinar(getattr(v, f.name)) for f in dataclasses.fields(v)))
    return ("objeto", id(v))


def colher(figura: Figura, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura) -> DadosColhidos:
    """Tudo o que :func:`desenhar` vai pedir a ``dados`` para desenhar ``figura`` com ``vistas`` (as mesmas, que
    seguram as vistas vivas até o desenho)."""
    colhidos = DadosColhidos()
    for painel in figura.paineis:
        vista = vista_do_painel(painel, vistas)
        if vista is None:
            continue
        colhidos._ids[id(vista)] = vista.id
        if painel.congelado is None:
            colhidos._janela[id(vista)] = dados.janela(vista)
        if vista.tipo == "tempo":
            for t in vista.tracos:
                if t.receita.visivel:
                    colhidos._tempo[(id(vista), t.receita)] = dados.tempo(vista, t.receita)
        elif vista.tipo == "espectro" and painel.congelado is None:
            colhidos._espectros[id(vista)] = list(dados.espectros(vista))
        elif vista.tipo in TIPOS_GENERICOS and painel.congelado is None and hasattr(dados, "generico"):
            colhidos._generico[id(vista)] = dados.generico(vista)
    return colhidos


# ------------------------------------------------------------------ as fontes e o estilo

_registradas = False
_registrando = threading.Lock()
TRAVA_DO_MATPLOTLIB = threading.RLock()
"""Um desenho com o Matplotlib por vez, no processo inteiro: o ``rcParams`` é global, e o ``rc_context`` de uma
tarefa (o pacote reproduzível) mudava o estilo da outra no meio (a prévia da área Figuras): a figura refeita saía
com 1,8 % dos pixels diferentes numa CI carregada (20/11/2026). Reentrante: um desenho dentro de outro (o pacote
desenha e lê as marcas no mesmo estilo) não se tranca."""


@contextmanager
def no_estilo(rc: Mapping):
    """O ``rc_context(rc)`` com a :data:`TRAVA_DO_MATPLOTLIB`: use no lugar dele em todo desenho. O estilo parte do
    ``rcParams`` com que o Matplotlib abriu (:func:`estilo_de_partida`), e não do que o processo mudou depois: o script
    do pacote reproduzível refaz a figura num processo limpo, e o ``supraharmonicos/plotagem.py``, importado, muda o
    ``agg.path.chunksize`` do processo inteiro."""
    with TRAVA_DO_MATPLOTLIB, rc_context({**estilo_de_partida(), **rc}):
        yield


_FORA_DA_PARTIDA = ("backend", "interactive", "toolbar", "webagg.", "tk.", "savefig.directory",
                    "figure.max_open_warning", "figure.raise_window", "docstring.", "date.epoch")


@lru_cache(maxsize=1)
def estilo_de_partida() -> dict:
    """O ``rcParams`` com que o Matplotlib abriu (o ``matplotlibrc``), sem o que é do processo e não do desenho (o
    backend, a janela, a pasta do último arquivo)."""
    from matplotlib import rcParamsOrig

    return {k: v for k, v in rcParamsOrig.items() if not k.startswith(_FORA_DA_PARTIDA)}


def registrar_as_fontes() -> None:
    """As fontes do aplicativo no Matplotlib (uma vez; a STIX e a DejaVu já vêm com ele). Na primeira figura, e não
    na partida (ler a Inter variável leva ~0,8 s); com o lock, porque os desenhos rodam em tarefas, e duas delas não
    podem registrar ao mesmo tempo (o ``fontManager`` não é seguro entre threads)."""
    global _registradas
    with _registrando:
        if not _registradas:
            for arquivo in sorted(PASTA_DAS_FONTES.glob("*.ttf")):
                font_manager.fontManager.addfont(str(arquivo))
            _registradas = True


FAMILIAS_DO_LATEX = {"STIX": ("serif", "Times"), "DejaVu Sans": ("sans-serif", "Helvetica"),
                     "Inter": ("sans-serif", "Helvetica"), "IBM Plex Sans": ("sans-serif", "Helvetica")}
"""A família do estilo -> a do LaTeX (as que o Matplotlib conhece no ``usetex``: o Times e a Helvetica do PSNFSS)."""
_UNICODE_NO_LATEX = {"00B5": r"\textmu", "03BC": r"\ensuremath{\mu}", "03A9": r"\ensuremath{\Omega}",
                     "2126": r"\ensuremath{\Omega}", "0394": r"\ensuremath{\Delta}", "03C6": r"\ensuremath{\varphi}",
                     "03B8": r"\ensuremath{\theta}", "00B1": r"\ensuremath{\pm}", "00D7": r"\ensuremath{\times}",
                     "2248": r"\ensuremath{\approx}", "2009": r"\,", "202F": r"\,"}
PREAMBULO_DO_LATEX = r"\usepackage{amsmath}\usepackage{amssymb}" + "".join(
    rf"\DeclareUnicodeCharacter{{{codigo}}}{{{comando}}}" for codigo, comando in _UNICODE_NO_LATEX.items())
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
            achado = subprocess.run(["kpsewhich", "type1ec.sty"], capture_output=True, text=True, timeout=10)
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
        extra = {"text.usetex": True, "font.family": generica, f"font.{generica}": [nome],
                 "text.latex.preamble": PREAMBULO_DO_LATEX}
    return {"font.family": familia, "mathtext.fontset": matematica, "font.size": estilo.texto_pt,
            "axes.labelsize": estilo.texto_pt, "axes.titlesize": estilo.rotulo_do_painel_pt,
            "legend.fontsize": estilo.legenda_pt, "xtick.labelsize": estilo.marcas_pt,
            "ytick.labelsize": estilo.marcas_pt, "axes.linewidth": estilo.eixo_pt,
            "xtick.major.width": estilo.eixo_pt, "ytick.major.width": estilo.eixo_pt,
            "xtick.minor.width": estilo.eixo_pt * 0.7, "ytick.minor.width": estilo.eixo_pt * 0.7,
            "xtick.direction": direcao, "ytick.direction": direcao, "xtick.top": estilo.moldura,
            "ytick.right": estilo.moldura, "axes.spines.top": estilo.moldura, "axes.spines.right": estilo.moldura,
            "axes.grid": estilo.grade, "axes.grid.which": "both" if estilo.grade and estilo.grade_secundaria
            else "major", "axes.axisbelow": True, "grid.color": "0.85",
            "grid.linestyle": "-", "grid.linewidth": estilo.eixo_pt * 0.8, "grid.alpha": 1.0,
            "lines.linewidth": estilo.linha_pt, "path.simplify": False, "axes.unicode_minus": True,
            "axes.titlelocation": "left", "axes.titlepad": 3.0, "legend.frameon": False,
            "xtick.minor.visible": estilo.marcas_menores or (estilo.grade and estilo.grade_secundaria),
            "ytick.minor.visible": estilo.marcas_menores or (estilo.grade and estilo.grade_secundaria),
            "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white", **extra}


def _grade_secundaria(eixos, estilo) -> None:
    """As linhas da grade nas marcas menores, tracejadas e mais claras que as principais (a grade de leitura da vista
    com a secundária: docs/gui-plano-v1.1.md, B.4)."""
    if not (estilo.grade and estilo.grade_secundaria):
        return
    for eixo in eixos:
        eixo.grid(True, which="minor", color="0.9", linestyle=(0, (2.0, 2.0)), linewidth=estilo.eixo_pt * 0.6)


@dataclass(frozen=True)
class EixosDoPainel:
    """O que o desenho achou para os eixos de um painel, nas unidades sem prefixo (s, Hz, V): os limites, as unidades
    e os nomes automáticos (a área Figuras os mostra nos campos vazios e parte deles para o inset e as anotações).
    ``y`` é ``None`` num painel com várias faixas (cada uma tem o seu); ``faixas`` conta os eixos de tempo, e
    ``por_faixa`` dá o de cada um, de cima para baixo: ``(o número da faixa, os limites do y, a unidade, o nome)``."""

    tipo: str
    x: tuple[float, float]
    unidade_x: str
    nome_x: str
    y: tuple[float, float] | None
    unidade_y: str
    nome_y: str
    faixas: int = 1
    log: bool = False
    por_faixa: tuple[tuple[int, tuple[float, float], str, str], ...] = ()


@dataclass(eq=False)
class PaginaDesenhada:
    """A página do Matplotlib e o estilo dela (a rasterização roda dentro dele), e onde cada painel ficou: ``paineis``
    leva o id à caixa ``(x0, y0, x1, y1)`` em pixels da página, de cima para baixo (os eixos, os números, os rótulos
    e o título): a área Figuras escolhe o painel clicado por ela."""

    mpl: FiguraDoMatplotlib
    rc: dict = field(default_factory=dict)
    paineis: dict[str, tuple[float, float, float, float]] = field(default_factory=dict)
    curvas: list = field(default_factory=list)          # as linhas dos dados (rasterizá-las, na exportação)
    eixos: dict[str, EixosDoPainel] = field(default_factory=dict)
    grupos: dict[str, list] = field(default_factory=dict)              # os eixos do Matplotlib de cada painel
    celulas: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)   # (linha, coluna, linhas, colunas)
    grade: tuple[int, int] = (1, 1)
    aviso_do_latex: str = ""            # o LaTeX de verdade pedido e não usado: por quê (a figura saiu pelo mathtext)

    def elementos(self) -> list:
        """O mapa da página (``dados/mapa_da_pagina.py``): o que o mouse escolhe, arrasta e edita, depois de
        :meth:`pixels` (os textos só têm lugar depois de desenhados)."""
        from .mapa_da_pagina import mapear

        with no_estilo(self.rc):
            return mapear(self.mpl, self.grupos, self.celulas, self.grade, self.paineis)

    def pixels(self) -> np.ndarray:
        """A página rasterizada (RGBA, ``altura × largura × 4``) no dpi dela: a prévia e o teste de fidelidade."""
        with no_estilo(self.rc):
            self.mpl.canvas.draw()
            return np.asarray(self.mpl.canvas.buffer_rgba()).copy()


# ------------------------------------------------------------------ a redução

def m4(valores: np.ndarray, bordas: np.ndarray, *, piramide: Piramide | None = None,
       ler: Callable[[int], None] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """O M4 das colunas ``[bordas[c], bordas[c + 1])`` (posições em ``valores``): as posições (em ordem, sem repetir)
    da primeira, da mínima, da máxima e da última amostra de cada coluna, e os valores delas. Com ``piramide``, a
    mínima e a máxima vêm da envoltória dela, no meio da coluna (a prévia: sem ler as amostras do meio). ``ler(n)``
    sai depois de cada lote lido (o progresso; ele pode interromper levantando uma exceção)."""
    bordas = np.asarray(bordas, dtype=np.int64)
    bordas = bordas[np.concatenate([[True], bordas[1:] > bordas[:-1]])]
    if len(bordas) < 2:
        return np.zeros(0), np.zeros(0)
    primeiros, ultimos = bordas[:-1], bordas[1:] - 1
    if piramide is not None:
        mn, mx = _envoltoria_nas_colunas(piramide, valores, bordas)
        meio = (primeiros + ultimos) / 2.0
        posicoes = np.stack([primeiros, meio - 0.25, meio + 0.25, ultimos], axis=1).astype(np.float64)
        saida = np.stack([np.asarray(valores[primeiros], np.float64), mn, mx,
                          np.asarray(valores[ultimos], np.float64)], axis=1)
        largas = (ultimos - primeiros) >= 3           # as de 1 a 3 amostras saem com elas mesmas, sem o meio
        estreitas = np.flatnonzero(~largas)
        posicoes, saida = posicoes[largas].ravel(), saida[largas].ravel()
        if len(estreitas):
            soltas = np.concatenate([np.arange(primeiros[c], ultimos[c] + 1) for c in estreitas]).astype(np.float64)
            posicoes = np.concatenate([posicoes, soltas])
            saida = np.concatenate([saida, np.asarray(valores[soltas.astype(np.int64)], np.float64)])
            ordem = np.argsort(posicoes, kind="stable")
            posicoes, saida = posicoes[ordem], saida[ordem]
        return posicoes, saida
    i_min, i_max = _argextremos(valores, bordas, ler)
    indices = np.sort(np.stack([primeiros, i_min, i_max, ultimos], axis=1), axis=1)
    distintos = np.ones(indices.shape, dtype=bool)
    distintos[:, 1:] = indices[:, 1:] != indices[:, :-1]
    indices = indices[distintos]
    return indices.astype(np.float64), np.asarray(valores[indices], np.float64)


def _argextremos(valores: np.ndarray, bordas: np.ndarray,
                 ler: Callable[[int], None] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """A posição da (primeira) mínima e da (primeira) máxima de cada coluna, lendo as amostras em lotes de colunas
    inteiras. Os NaN não contam; uma coluna só de NaN fica com a primeira posição."""
    n_colunas = len(bordas) - 1
    i_min, i_max = bordas[:-1].copy(), bordas[:-1].copy()
    c = 0
    while c < n_colunas:
        fim = max(int(np.searchsorted(bordas, bordas[c] + LOTE_DO_M4, side="right")) - 1, c + 1)
        trecho = np.asarray(valores[bordas[c]:bordas[fim]])
        relativas = bordas[c:fim] - bordas[c]
        tamanhos = np.diff(bordas[c:fim + 1])
        coluna = np.repeat(np.arange(fim - c), tamanhos)
        for saida, reduzir in ((i_min, np.fmin), (i_max, np.fmax)):
            extremos_ = reduzir.reduceat(trecho, relativas)
            onde = np.flatnonzero(trecho == np.repeat(extremos_, tamanhos))
            colunas, primeira = np.unique(coluna[onde], return_index=True)
            saida[c + colunas] = bordas[c] + onde[primeira]
        if ler is not None:
            ler(len(trecho))
        c = fim
    return i_min, i_max


def _envoltoria_nas_colunas(piramide: Piramide, valores: np.ndarray, bordas: np.ndarray):
    """O mínimo e o máximo de cada coluna pela pirâmide (uma consulta de tantas colunas quantas as bordas pedem; a
    coluna mais estreita que um bloco fica com a do bloco vizinho)."""
    n = len(bordas) - 1
    consulta = consultar(piramide, valores, float(bordas[0]), float(bordas[-1]), n)
    if isinstance(consulta, Amostras):
        posicoes = np.searchsorted(bordas, consulta.indices, side="right") - 1
        mn_bloco = mx_bloco = np.asarray(consulta.valores, np.float64)
    else:
        centros = (consulta.bordas[:-1] + consulta.bordas[1:]) / 2
        posicoes = np.searchsorted(bordas, centros, side="right") - 1
        mn_bloco, mx_bloco = consulta.minimos.astype(np.float64), consulta.maximos.astype(np.float64)
    posicoes = np.clip(posicoes, 0, n - 1)
    mn, mx = np.full(n, np.inf), np.full(n, -np.inf)
    np.fmin.at(mn, posicoes, mn_bloco)
    np.fmax.at(mx, posicoes, mx_bloco)
    vazias = mn > mx
    if vazias.any() and not vazias.all():
        cheias = np.flatnonzero(~vazias)
        perto = cheias[np.clip(np.searchsorted(cheias, np.flatnonzero(vazias)), 0, len(cheias) - 1)]
        mn[vazias], mx[vazias] = mn[perto], mx[perto]
    return mn, mx


def extremos(piramide: Piramide, valores: np.ndarray, i0: int, i1: int) -> tuple[float, float] | None:
    """O mínimo e o máximo exatos de ``valores[i0:i1]``: os blocos inteiros pela pirâmide (do nível mais grosso ao
    mais fino) e as pontas que sobram (menos de um bloco do nível 0 de cada lado) lidas das amostras. Sem os NaN;
    ``None`` se não sobra valor."""
    mn, mx = math.inf, -math.inf
    pedacos = [(i0, i1)] if i1 > i0 else []
    for nivel in reversed(piramide.niveis):
        b, restantes = nivel.bloco, []
        for a, z in pedacos:
            ba, bz = -(-a // b), z // b
            if bz > ba:
                mins, maxs = nivel.minimos[ba:bz], nivel.maximos[ba:bz]
                if np.isfinite(mins).any():
                    mn, mx = min(mn, float(np.nanmin(mins))), max(mx, float(np.nanmax(maxs)))
                restantes += [(a, ba * b), (bz * b, z)]
            else:
                restantes.append((a, z))
        pedacos = [(a, z) for a, z in restantes if z > a]
    for a, z in pedacos:
        trecho = np.asarray(valores[a:z], np.float64)
        trecho = trecho[np.isfinite(trecho)]
        if len(trecho):
            mn, mx = min(mn, float(trecho.min())), max(mx, float(trecho.max()))
    return (mn, mx) if mn <= mx else None


# ------------------------------------------------------------------ os números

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


def _numeros_do_log(separador: str) -> FuncFormatter:
    return FuncFormatter(lambda v, _p=None: f"{v:.10g}".replace("-", "−").replace(".", separador))


def _prefixo(unidade: str, maior: float, fixo: int | None = None) -> tuple[float, str]:
    """O fator e o prefixo do SI que deixam ``maior`` entre 1 e 1000, ou o ``fixo`` (o expoente que o painel
    escolheu); nenhum numa unidade sem prefixo, como °C, ou num eixo sem unidade."""
    if not unidade or not aceita_prefixos(unidade):
        return 1.0, ""
    if fixo is not None:
        return 10.0 ** -fixo, PREFIXO_DO_EXPOENTE[fixo]
    if not (maior > 0 and math.isfinite(maior)):
        return 1.0, ""
    expoente = expoente_de_engenharia(maior)
    return 10.0 ** -expoente, PREFIXO_DO_EXPOENTE[expoente]


def _nome_da_grandeza(unidade: str, grandeza: str, idioma: str, textos: dict) -> str:
    nome = grandeza or (grandeza_da_unidade(unidade) if unidade else "")
    if not nome:
        return textos["valor"]
    return GRANDEZAS_EM_INGLES.get(nome.lower(), nome) if idioma == "en" else nome[0].upper() + nome[1:]


# ------------------------------------------------------------------ o plano de cada painel

@dataclass(eq=False)
class _Faixa:
    """Um eixo de tempo: os traços dele e os limites do y (na unidade física)."""

    series: list[SerieDoTempo]
    unidade: str
    limites_y: tuple[float, float]
    grandeza: str = ""
    numero: int = 0                     # o receita.faixa dos traços (o das anotações)


@dataclass(eq=False)
class _Plano:
    """O que um painel vai desenhar, antes de haver eixos: o tipo, a janela do x (s ou Hz) e o resto do tipo."""

    painel: Painel
    tipo: str                 # "tempo", "espectro", "imagem", "vazio", "depois", "espectro_congelado" ou "sem_dados"
    janela: tuple[float, float] = (0.0, 1.0)
    faixas: list[_Faixa] = field(default_factory=list)
    espectros: list[SerieDoEspectro] = field(default_factory=list)
    log: bool = False
    limites_y: tuple[float, float] | None = None
    rotulo_y: str = ""
    anotacoes: tuple[Anotacao, ...] = ()
    direita: list[SerieDoEspectro] = field(default_factory=list)   # o espectro: as séries de outra unidade
    limites_y2: tuple[float, float] | None = None
    rotulo_y2: str = ""
    paleta: dict[str, tuple[str, str | None]] = field(default_factory=dict)   # o traço -> a cor e o tracejado
    generico: GraficoGenerico | None = None   # o gráfico de uma vista de análise (o tipo "generico")

    @property
    def chave_x(self) -> tuple | None:
        """Os painéis da mesma coluna com a mesma chave dividem o x (``eixos_x_compartilhados``)."""
        if self.tipo == "tempo":
            return ("tempo", self.painel.coluna, self.painel.colunas)
        if self.tipo == "espectro":
            return ("espectro", self.log, self.painel.coluna, self.painel.colunas)
        return None

    @property
    def chave_y(self) -> tuple | None:
        """Os painéis da mesma linha com a mesma chave dividem o y (``eixos_y_compartilhados``): a mesma grandeza."""
        if self.tipo == "tempo" and len(self.faixas) == 1:
            return ("tempo", self.faixas[0].unidade, self.painel.linha, self.painel.linhas)
        if self.tipo == "espectro":
            return ("espectro", self.rotulo_y, self.painel.linha, self.painel.linhas)
        return None


def vista_do_painel(painel: Painel, vistas: Mapping[str, VistaSalva]) -> VistaSalva | None:
    """O que o painel desenha: a cópia congelada, ou a vista ligada (``None``: o painel vazio, ou a vista sumiu)."""
    return painel.congelado or (vistas.get(painel.vista) if painel.vista else None)


def _janela_da_vista(painel: Painel, vista: VistaSalva, dados: DadosDaFigura) -> tuple[float, float] | None:
    """Os limites do x: os do painel ou, num painel ligado, os que a vista mostra agora (o congelado sem limites
    próprios mostra tudo)."""
    return painel.limites_x or (dados.janela(vista) if painel.congelado is None else None)


def _plano(painel: Painel, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura) -> _Plano:
    if painel.imagem:
        return _Plano(painel, "imagem")
    vista = vista_do_painel(painel, vistas)
    if vista is None:
        return _Plano(painel, "vazio")
    if vista.tipo == "tempo":
        return _plano_do_tempo(painel, vista, dados)
    if vista.tipo == "espectro":
        return _plano_do_espectro(painel, vista, dados)
    if vista.tipo in TIPOS_GENERICOS:
        if painel.congelado is not None:
            return _Plano(painel, "depois")
        grafico = dados.generico(vista) if hasattr(dados, "generico") else None
        if grafico is None or grafico.vazio:
            return _Plano(painel, "sem_dados")
        return _Plano(painel, "generico", generico=grafico)
    return _Plano(painel, "depois")


def _plano_do_tempo(painel: Painel, vista: VistaSalva, dados: DadosDaFigura) -> _Plano:
    por_faixa: dict[int, list[SerieDoTempo]] = {}
    sobrepor = bool(vista.opcoes.get("sobrepor", False))
    for t in vista.tracos:
        if t.receita.visivel and (s := dados.tempo(vista, t.receita)) is not None and s.piramide.n_amostras:
            por_faixa.setdefault(0 if sobrepor else t.receita.faixa, []).append(
                s if s.traco == t.id else replace(s, traco=t.id))
    if not por_faixa:
        return _Plano(painel, "sem_dados")
    todas = [s for series in por_faixa.values() for s in series]
    janela = _janela_da_vista(painel, vista, dados) or (
        min(s.t0 + s.inicio / s.taxa_hz for s in todas),
        max(s.t0 + (s.inicio + s.piramide.n_amostras - 1) / s.taxa_hz for s in todas))
    faixas = []
    for numero in sorted(por_faixa):
        series = por_faixa[numero]
        unidades, grandezas = {s.unidade for s in series}, {s.grandeza for s in series}
        unidade = next(iter(unidades)) if len(unidades) == 1 else ""
        grandeza = next(iter(grandezas)) if len(unidades) == 1 and len(grandezas) == 1 else ""
        faixas.append(_Faixa(series, unidade, _limites_do_tempo(series, janela), grandeza, numero))
    if painel.limites_y and len(faixas) == 1:
        faixas[0].limites_y = painel.limites_y
    visiveis = tuple(a for a in vista.anotacoes if not a.oculta)
    anotacoes = tuple(replace(a, faixa=0) for a in visiveis) if sobrepor else visiveis
    return _Plano(painel, "tempo", janela, faixas=faixas, anotacoes=anotacoes)


def _limites_do_tempo(series: list[SerieDoTempo], janela: tuple[float, float]) -> tuple[float, float]:
    mn, mx = math.inf, -math.inf
    for s in series:
        a = math.ceil((janela[0] - s.t0) * s.taxa_hz) - s.inicio           # só as de dentro da janela
        z = math.floor((janela[1] - s.t0) * s.taxa_hz) - s.inicio + 1
        e = extremos(s.piramide, s.amostras, max(0, a), min(s.piramide.n_amostras, z))
        if e is not None:
            v = (e[0] * s.escala + s.deslocamento, e[1] * s.escala + s.deslocamento)
            mn, mx = min(mn, *v), max(mx, *v)
    return _com_folga(mn, mx)


def _com_folga(mn: float, mx: float) -> tuple[float, float]:
    if not mn <= mx:
        return 0.0, 1.0
    if mn == mx:
        d = abs(mn) * 0.1 or 1.0
        return mn - d, mx + d
    d = FOLGA_DO_Y * (mx - mn)
    return mn - d, mx + d


def _plano_do_espectro(painel: Painel, vista: VistaSalva, dados: DadosDaFigura) -> _Plano:
    if painel.congelado is not None:
        return _Plano(painel, "espectro_congelado")
    series = list(dados.espectros(vista))
    if not series:
        return _Plano(painel, "sem_dados")
    log = series[0].frequencia_log if not painel.escala_x else painel.escala_x == "log"
    f_min = min(s.desenho.primeira_positiva if log else s.desenho.f0 for s in series)
    f_max = max(s.desenho.f0 + s.desenho.df * (len(s.desenho.niveis) - 1) for s in series)
    janela = _janela_da_vista(painel, vista, dados) or (f_min, f_max)
    # Grandezas diferentes (a tensão em dBV e a corrente em dBA) nunca dividem um eixo: a unidade da primeira série
    # fica à esquerda, e as outras vão para o eixo da direita, com o rótulo delas.
    esquerda = [s for s in series if s.rotulo_y == series[0].rotulo_y]
    direita = [s for s in series if s.rotulo_y != series[0].rotulo_y]
    limites_y = painel.limites_y or _limites_do_espectro(esquerda, janela)
    rotulo_y2 = " · ".join(dict.fromkeys(s.rotulo_y for s in direita))
    return _Plano(painel, "espectro", janela, espectros=esquerda, log=log, limites_y=limites_y,
                  rotulo_y=series[0].rotulo_y, anotacoes=tuple(a for a in vista.anotacoes if not a.oculta),
                  direita=direita,
                  limites_y2=_limites_do_espectro(direita, janela) if direita else None, rotulo_y2=rotulo_y2)


def _limites_do_espectro(series: list[SerieDoEspectro], janela: tuple[float, float]) -> tuple[float, float]:
    mn, mx = math.inf, -math.inf
    for s in series:
        d = s.desenho
        a = max(0, math.ceil((janela[0] - d.f0) / d.df))
        z = min(len(d.niveis), math.floor((janela[1] - d.f0) / d.df) + 1)
        trecho = d.niveis[a:z][np.isfinite(d.niveis[a:z])]
        if len(trecho):
            mn, mx = min(mn, float(trecho.min())), max(mx, float(trecho.max()))
    return _com_folga(mn, mx)


def pontos(figura: Figura, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura) -> int:
    """Quantos pontos as curvas da figura têm na janela de cada painel: o que "todos os pontos" desenha (e o que deixa
    o arquivo vetorial grande)."""
    planos = [_plano(p, vistas, dados) for p in figura.em_ordem()]
    _compartilhar(planos, figura)
    total = 0
    for plano in planos:
        inset = plano.painel.inset if plano.tipo in ("tempo", "espectro") else None
        for janela, faixas in ((plano.janela, plano.faixas),
                               *(((inset.limites_x, [_faixa_do_inset(plano, inset)]),) if inset else ())):
            for faixa in faixas:
                for s in faixa.series:
                    a = math.ceil((janela[0] - s.t0) * s.taxa_hz) - s.inicio
                    z = math.floor((janela[1] - s.t0) * s.taxa_hz) - s.inicio + 1
                    total += max(0, min(s.piramide.n_amostras, z) - max(0, a))
            if plano.tipo == "espectro":
                for s in plano.espectros:
                    d = s.desenho
                    a = max(0, math.floor((janela[0] - d.f0) / d.df))
                    z = min(len(d.niveis), math.ceil((janela[1] - d.f0) / d.df) + 1)
                    total += max(0, z - a)
    return total


def _faixa_do_inset(plano: _Plano, inset) -> _Faixa:
    """A faixa que o inset amplia (a última, se ele pede uma que a vista não tem mais); o espectro não tem faixas."""
    return plano.faixas[min(inset.faixa, len(plano.faixas) - 1)] if plano.faixas else _Faixa([], "", (0.0, 1.0))


def _compartilhar(planos: list[_Plano], figura: Figura) -> None:
    """Os painéis que dividem um eixo passam a ter a mesma janela (a união) ou os mesmos limites do y (a união)."""
    if figura.eixos_x_compartilhados:
        for grupo in _grupos(planos, lambda p: p.chave_x):
            janela = (min(p.janela[0] for p in grupo), max(p.janela[1] for p in grupo))
            for p in grupo:
                p.janela = janela
    if figura.eixos_y_compartilhados:
        for grupo in _grupos(planos, lambda p: p.chave_y):
            limites = [p.faixas[0].limites_y if p.tipo == "tempo" else p.limites_y for p in grupo]
            uniao = (min(v[0] for v in limites), max(v[1] for v in limites))
            for p in grupo:
                if p.tipo == "tempo":
                    p.faixas[0].limites_y = uniao
                else:
                    p.limites_y = uniao


def _grupos(planos: list[_Plano], chave) -> list[list[_Plano]]:
    grupos: dict[tuple, list[_Plano]] = {}
    for p in planos:
        if (k := chave(p)) is not None:
            grupos.setdefault(k, []).append(p)
    return [g for g in grupos.values() if len(g) > 1]


# ------------------------------------------------------------------ o desenho

@dataclass(eq=False)
class _Curva:
    """Uma linha que a segunda passada reduz: a posição ``i`` de ``valores`` está em ``x0 + i · passo`` (s ou Hz) e
    vale ``valores[i] · escala + deslocamento``; os fatores levam à unidade dos eixos (ms, kHz, kV)."""

    linha: object
    eixo: object
    valores: np.ndarray
    piramide: Piramide | None
    x0: float
    passo: float
    fator_x: float = 1.0
    fator_y: float = 1.0
    escala: float = 1.0
    deslocamento: float = 0.0
    desenho_log: Desenho | None = None       # um espectro na frequência logarítmica (``envoltoria_log``)


def desenhar(figura: Figura, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura, *, dpi: float = 300.0,
             exato: bool = True, todos_os_pontos: bool = False, suavizar: bool = True,
             progresso: Callable[[float], None] | None = None, cancelado: Callable[[], bool] | None = None,
             pixels_inteiros: bool = False) -> PaginaDesenhada:
    """A página desenhada (:func:`_desenhar`). Com o LaTeX de verdade pedido: sem ele instalado, ou com um texto que
    ele recusa, a página sai pelo mathtext, com o aviso (:attr:`PaginaDesenhada.aviso_do_latex`)."""
    opcoes = dict(dpi=dpi, exato=exato, todos_os_pontos=todos_os_pontos, suavizar=suavizar, progresso=progresso,
                  cancelado=cancelado, pixels_inteiros=pixels_inteiros)
    if not figura.estilo.latex:
        return _desenhar(figura, vistas, dados, latex=False, **opcoes)
    falta = latex_instalado()
    if falta is None:
        try:
            pagina = _desenhar(figura, vistas, dados, latex=True, **opcoes)
            with no_estilo(pagina.rc):
                pagina.mpl.canvas.draw()          # o dvipng de cada texto (a prévia e o PNG rasterizam)
            return pagina
        except Cancelado:
            raise
        except Exception as erro:  # noqa: BLE001 - o LaTeX recusa de muitos jeitos (RuntimeError, OSError...)
            aviso = f"o LaTeX recusou um texto da figura ({_primeira_linha(erro)}); ela saiu pelo mathtext"
    else:
        aviso = f"o LaTeX não está instalado (falta: {falta}); a figura saiu pelo mathtext"
    pagina = _desenhar(figura, vistas, dados, latex=False, **opcoes)
    pagina.aviso_do_latex = aviso
    return pagina


def _primeira_linha(erro: Exception) -> str:
    """A linha do erro do LaTeX que diz o que houve (a que começa com ``!``), ou a primeira."""
    linhas = [linha.strip() for linha in str(erro).splitlines() if linha.strip()]
    marcada = next((linha for linha in linhas if linha.startswith("!")), None)
    return (marcada or (linhas[0] if linhas else type(erro).__name__))[:160]


def _desenhar(figura: Figura, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura, *, latex: bool,
              dpi: float, exato: bool, todos_os_pontos: bool, suavizar: bool,
              progresso: Callable[[float], None] | None, cancelado: Callable[[], bool] | None,
              pixels_inteiros: bool) -> PaginaDesenhada:
    """A figura no tamanho da página (``figura.largura_mm`` × ``figura.altura_mm``) e em ``dpi`` (o da exportação,
    ou o da tela na prévia). ``suavizar=False`` desliga o antisserrilhado das curvas (o teste de fidelidade).

    O leiaute é achado em no máximo :data:`DPI_DO_LEIAUTE` (ele é em polegadas: não depende do dpi), e só a redução
    usa o ``dpi``: um pôster A0 a 1 200 dpi não aloca a página inteira em pixels para isso. ``progresso(fração)`` sai
    a cada lote de amostras lido pela redução exata; ``cancelado()`` verdadeiro a interrompe (``Cancelado``).
    ``pixels_inteiros``: a página com um número inteiro de pixels em ``dpi``, o mais perto do tamanho do modelo (as
    imagens: o Matplotlib truncaria 519,7 px em 519)."""
    registrar_as_fontes()
    rc = parametros_do_estilo(figura.estilo, latex=latex)
    textos = TEXTOS[figura.idioma]
    planos = [_plano(p, vistas, dados) for p in figura.em_ordem()]
    _compartilhar(planos, figura)
    with no_estilo(rc):
        dpi_do_leiaute = min(dpi, DPI_DO_LEIAUTE)
        tamanho = (figura.largura_mm / 25.4, figura.altura_mm / 25.4)
        if pixels_inteiros:
            tamanho = tuple((round(polegadas * dpi) + 1e-6) / dpi for polegadas in tamanho)
        livre = figura.livre
        mpl = FiguraDoMatplotlib(figsize=tamanho, dpi=dpi_do_leiaute, layout=None if livre else "constrained")
        canvas = FigureCanvasAgg(mpl)
        if not livre:
            vao_x, vao_y = ((0.02, 0.02) if figura.vao_mm is None
                            else (figura.vao_mm / figura.largura_mm, figura.vao_mm / figura.altura_mm))
            mpl.get_layout_engine().set(w_pad=2 / 72, h_pad=2 / 72, wspace=vao_x, hspace=vao_y)
            grade = mpl.add_gridspec(figura.linhas, figura.colunas, height_ratios=figura.pesos_das_linhas or None,
                                     width_ratios=figura.pesos_das_colunas or None)
        rotulos = figura.rotulos()
        primeiro_x: dict[tuple, object] = {}
        primeiro_y: dict[tuple, object] = {}
        eixos_x: dict[tuple, list] = {}
        eixos_y: dict[tuple, list] = {}
        curvas: list[_Curva] = []
        eixos_do_painel: dict[str, list] = {}
        for plano in planos:
            p = plano.painel
            if livre:                   # a prancheta: a área dos dados na caixa do painel, sem o leiaute da grade
                x, y, w, h = fig.caixa_do_painel(figura, p)
                celula = mpl.add_gridspec(1, 1, left=x, right=x + w, bottom=1.0 - y - h, top=1.0 - y)[0, 0]
            else:
                celula = grade[p.linha:p.linha + p.linhas, p.coluna:p.coluna + p.colunas]
            kx = plano.chave_x if figura.eixos_x_compartilhados and not livre else None
            ky = plano.chave_y if figura.eixos_y_compartilhados and not livre else None
            if plano.tipo == "tempo":
                eixos = _eixos_das_faixas(mpl, celula, len(plano.faixas), primeiro_x.get(kx), primeiro_y.get(ky))
                curvas += _desenhar_o_tempo(eixos, plano, figura, textos, suavizar)
            elif plano.tipo == "generico":
                eixos = _eixos_soltos(mpl, celula, len(plano.generico.eixos))
                _desenhar_o_generico(eixos, plano, figura)
            else:
                eixos = [mpl.add_subplot(celula, sharex=primeiro_x.get(kx), sharey=primeiro_y.get(ky))]
                if plano.tipo == "espectro":
                    curvas += _desenhar_o_espectro(eixos[0], plano, figura, textos, suavizar)
                elif plano.tipo == "imagem":
                    _desenhar_a_imagem(eixos[0], p, textos)
                else:
                    _aviso_no_eixo(eixos[0], textos[plano.tipo])
            if kx is not None:
                primeiro_x.setdefault(kx, eixos[-1])
                eixos_x.setdefault(kx, []).append((p.linha + p.linhas, eixos[-1]))
            if ky is not None:
                primeiro_y.setdefault(ky, eixos[0])
                eixos_y.setdefault(ky, []).append((p.coluna, eixos[0]))
            if rotulos[p.id]:
                eixos[0].set_title(_seguro(rotulos[p.id]))
            if p.titulo:
                eixos[0].set_title(_seguro(p.titulo), loc="center")
            _estilizar_os_textos(eixos, p)
            _grade_secundaria(eixos, figura.estilo)
            eixos_do_painel[p.id] = eixos
        _so_os_de_fora(eixos_x, eixos_y)
        primeiros = eixos_do_painel[planos[0].painel.id] if planos else []
        if figura.legenda_unica and primeiros:
            _legenda_unica(mpl, figura, [eixos_do_painel[pl.painel.id] for pl in planos])
        if primeiros:
            _textos_livres(primeiros[0], figura)
        _assentar_as_legendas_livres(mpl)
        if latex:
            for texto in mpl.findobj(lambda a: isinstance(a, Text)):
                texto.set_text(para_o_latex(texto.get_text()))
        # A segunda passada: com o leiaute feito, cada curva reduzida nas colunas dos pixels do eixo dela, no dpi
        # de saída.
        mpl.draw_without_rendering()
        # O leiaute fica o desta passada: a redução se alinha aos pixels destes eixos, e as gravações seguintes (o
        # PDF, a PNG de referência do pacote) não o refazem com as medidas de outro renderizador (o inset e as
        # linhas de ligação dele, desenhadas antes dele, ficariam com posições de gravações diferentes).
        mpl.set_layout_engine("none")
        # Os textos arrastados (o rótulo e os nomes dos eixos) saem do lugar depois do leiaute: o resto da página
        # não se mexe por eles.
        for plano in planos:
            _deslocar_os_textos(mpl, eixos_do_painel[plano.painel.id], plano.painel)
        renderizador = canvas.get_renderer()
        escala = dpi / dpi_do_leiaute
        altura = mpl.bbox.height
        caixas = {}
        for id_, eixos in eixos_do_painel.items():
            uniao = Bbox.union([e.get_tightbbox(renderizador) for e in eixos])
            caixas[id_] = (uniao.x0 * escala, (altura - uniao.y1) * escala, uniao.x1 * escala,
                           (altura - uniao.y0) * escala)
        mpl.set_dpi(dpi)
        leitura = _Leitura(curvas, exato=exato, todos=todos_os_pontos, progresso=progresso, cancelado=cancelado)
        for curva in curvas:
            _reduzir(curva, exato=exato, todos=todos_os_pontos, ler=leitura.leu)
        _assentar_as_legendas(mpl)
        if progresso is not None:
            progresso(1.0)
    return PaginaDesenhada(mpl, rc, caixas, [c.linha for c in curvas],
                           {p.painel.id: e for p in planos if (e := _eixos_do_plano(p, figura, textos)) is not None},
                           grupos=eixos_do_painel,
                           celulas={p.id: (p.linha, p.coluna, p.linhas, p.colunas) for p in figura.paineis},
                           grade=(1, 1) if figura.livre else (figura.linhas, figura.colunas))


def _deslocar_os_textos(mpl, eixos: list, painel: Painel) -> None:
    """Os deslocamentos do painel (``Painel.deslocamentos``, em pt) no rótulo e nos nomes dos eixos."""
    for nome, dx, dy in painel.deslocamentos:
        for texto in textos_deslocaveis(eixos, nome):
            deslocar_o_texto(mpl, texto, dx, dy)


def textos_deslocaveis(eixos: list, nome: str) -> list:
    """Os textos do painel que o deslocamento ``nome`` (:data:`~.figura.DESLOCAVEIS`) leva."""
    if nome == "rotulo":
        # O lugar que o leiaute achou fica: o Matplotlib subiria de novo o rótulo deslocado para baixo.
        titulo = titulo_do_eixo(eixos[0])
        titulo.set_y(titulo.get_position()[1])
        eixos[0]._autotitlepos = False
        return [titulo]
    if nome == "nome_x":
        return [eixos[-1].xaxis.label]
    return [e.yaxis.label for e in eixos]


def deslocar_o_texto(mpl, texto, dx: float, dy: float) -> None:
    """O texto ``(dx, dy)`` pt fora do lugar dele (o de antes do primeiro deslocamento, guardado no texto)."""
    base = getattr(texto, "_sh_base", None)
    if base is None:
        base = texto._sh_base = texto.get_transform()
    if dx or dy:
        texto.set_transform(base + ScaledTranslation(dx / 72.0, dy / 72.0, mpl.dpi_scale_trans))
    else:
        texto.set_transform(base)
    texto._sh_deslocamento = (dx, dy)                  # o pacote reproduzível o refaz


def titulo_do_eixo(ax):
    """O rótulo do painel: ele fica no ``axes.titlelocation`` do estilo, à esquerda (o título do painel, no meio, é o
    ``ax.title``)."""
    return ax._left_title


def _estilizar_os_textos(eixos: list, painel: Painel) -> None:
    """O estilo de um texto só (``Painel.estilos_dos_textos``): o tamanho e o peso por cima dos da figura."""
    for nome, tamanho, peso in painel.estilos_dos_textos:
        if nome == "rotulo":
            textos = [eixos[0]._left_title]
        elif nome == "titulo":
            textos = [eixos[0].title]
        elif nome == "nome_x":
            textos = [eixos[-1].xaxis.label]
        else:
            textos = [e.yaxis.label for e in eixos]
        for texto in textos:
            if tamanho:
                texto.set_fontsize(tamanho)
            if peso:
                texto.set_fontweight("bold" if peso == "negrito" else "normal")


def _legenda_unica(mpl, figura: Figura, grupos: list[list]) -> None:
    """A legenda da figura inteira (``Figura.legenda_unica``): embaixo, fora dos painéis, com os traços de todos (um
    nome que se repete entra uma vez). Ela fica no primeiro eixo (o pacote reproduzível a descreve como as outras),
    fora do leiaute, que deixa o lugar dela embaixo."""
    alcas, nomes = [], []
    paineis = {p.id: p for p in figura.paineis}
    for eixos in grupos:
        for ax in eixos:
            legenda = ax.get_legend()
            if legenda is not None and any(getattr(legenda, "_sh_tracos", ())):     # a dos traços (a genérica fica)
                legenda.remove()
            for linha in ax.lines:
                nome, traco = linha.get_label(), getattr(linha, "_sh_traco", None)
                painel = paineis.get(getattr(linha, "_sh_painel", ""))
                if not nome or nome.startswith("_") or nome in nomes or not traco:
                    continue
                if painel is not None and traco in painel.legenda_escondidas:
                    continue
                alcas.append(linha)
                nomes.append(nome)
    if not alcas:
        return
    colunas = min(len(alcas), 4)
    linhas = -(-len(alcas) // colunas)
    altura = (linhas * 1.5 * figura.estilo.legenda_pt + 6.0) / 72.0 / mpl.get_figheight()
    if mpl.get_layout_engine() is not None:          # na prancheta, o lugar dela é o que os painéis deixam
        mpl.get_layout_engine().set(rect=(0.0, min(altura, 0.4), 1.0, 1.0 - min(altura, 0.4)))
    legenda = grupos[0][0].legend(handles=alcas, labels=nomes, loc="lower center", bbox_to_anchor=(0.5, 0.0),
                                  bbox_transform=mpl.transFigure, ncols=colunas, borderaxespad=0.2)
    legenda.set_in_layout(False)
    legenda._sh_unica = True
    legenda._sh_tracos = [getattr(a, "_sh_traco", "") for a in alcas]


def _textos_livres(ax, figura: Figura) -> None:
    """Os textos livres da figura, na fração da página (fora do leiaute), com a seta opcional; no primeiro eixo, como
    anotações (o pacote reproduzível as descreve)."""
    for t in figura.textos:
        if not t.texto.strip() and t.seta is None:
            continue
        cor = t.cor or "#000000"
        estilo = {"fontsize": t.tamanho_pt or figura.estilo.texto_pt, "fontweight": "bold" if t.negrito else "normal",
                  "color": cor, "ha": "center", "va": "center", "annotation_clip": False}
        if t.seta is not None:
            a = ax.annotate(_seguro(t.texto), xy=t.seta, xycoords="figure fraction", xytext=(t.x, t.y),
                            textcoords="figure fraction",
                            arrowprops={"arrowstyle": "-|>", "color": cor, "linewidth": figura.estilo.eixo_pt * 1.4,
                                        "shrinkA": 3.0, "shrinkB": 2.0,
                                        "mutation_scale": 0.9 * figura.estilo.texto_pt}, **estilo)
        else:
            a = ax.annotate(_seguro(t.texto), xy=(t.x, t.y), xycoords="figure fraction", **estilo)
        a.set_in_layout(False)
        a._sh_texto_livre = t.id


def _assentar_as_legendas_livres(mpl) -> None:
    """A legenda "livre" (a arrastada) com o centro em ``legenda_xy``, em fração do eixo."""
    for eixo in mpl.axes:
        legenda = eixo.get_legend()
        centro = getattr(legenda, "_sh_livre", None) if legenda is not None else None
        if centro is not None:
            legenda.set_loc("center")
            legenda.set_bbox_to_anchor(centro, transform=eixo.transAxes)


def _eixos_do_plano(plano: _Plano, figura: Figura, textos: dict) -> EixosDoPainel | None:
    if plano.tipo == "tempo":
        um = plano.faixas[0] if len(plano.faixas) == 1 else None
        por_faixa = tuple((f.numero, f.limites_y, f.unidade,
                           _nome_da_grandeza(f.unidade, f.grandeza, figura.idioma, textos)) for f in plano.faixas)
        return EixosDoPainel("tempo", plano.janela, "s", textos["tempo"], um.limites_y if um else None,
                             um.unidade if um else "", por_faixa[0][3] if um else "", len(plano.faixas),
                             por_faixa=por_faixa)
    if plano.tipo == "espectro":
        return EixosDoPainel("espectro", plano.janela, "Hz", textos["frequencia"], plano.limites_y, plano.rotulo_y,
                             textos["nivel"], log=plano.log,
                             por_faixa=((0, plano.limites_y, plano.rotulo_y, textos["nivel"]),))
    return None


def _eixos_das_faixas(mpl, celula, n: int, junto_x, junto_y) -> list:
    """Um eixo por faixa na célula do painel, de cima para baixo, com o tempo compartilhado."""
    if n == 1:
        return [mpl.add_subplot(celula, sharex=junto_x, sharey=junto_y)]
    sub = celula.subgridspec(n, 1, hspace=0.0)
    eixos: list = []
    for i in range(n):
        eixos.append(mpl.add_subplot(sub[i, 0], sharex=eixos[0] if eixos else junto_x))
    for eixo in eixos[:-1]:
        eixo.tick_params(labelbottom=False)
    return eixos


def _eixos_soltos(mpl, celula, n: int) -> list:
    """Os eixos de um gráfico genérico na célula do painel, de cima para baixo, cada um com os limites dele."""
    if n == 1:
        return [mpl.add_subplot(celula)]
    sub = celula.subgridspec(n, 1, hspace=0.08)
    return [mpl.add_subplot(sub[i, 0]) for i in range(n)]


def _desenhar_o_generico(eixos: list, plano: _Plano, figura: Figura) -> None:
    """O gráfico de uma vista de análise (``grafico_generico``) com o estilo da figura: as unidades com o prefixo
    (o fixo do painel, num eixo só), a paleta nas linhas, os nomes e os limites do painel, os números do idioma."""
    from matplotlib.colors import ListedColormap

    from .grafico_generico import Barras, BarrasDeErro, Imagem, Linha, Preenchimento, Regiao, Reta, Texto

    painel, separador, g = plano.painel, figura.separador_decimal, plano.generico
    um = len(g.eixos) == 1
    linhas_da_paleta = [a for e in g.eixos for a in e.artistas if isinstance(a, Linha)]
    paleta = {id(a): cor_da_paleta(figura.estilo.paleta, k, len(linhas_da_paleta))
              for k, a in enumerate(linhas_da_paleta)} if figura.estilo.paleta else {}
    largura = _rc_da_linha()
    for k, (eixo, e) in enumerate(zip(eixos, g.eixos, strict=True)):
        ultimo = k == len(g.eixos) - 1
        lx = (painel.limites_x if um else None) or e.limites_x or _extremos(e, "x")
        ly = (painel.limites_y if um else None) or e.limites_y or _extremos(e, "y")
        fx, px = (1.0, "") if e.log_x else _prefixo(e.unidade_x, max(map(abs, lx)) if lx else 1.0, painel.prefixo_x)
        fy, py = (1.0, "") if e.log_y else _prefixo(e.unidade_y, max(map(abs, ly)) if ly else 1.0,
                                                    painel.prefixo_y if um else None)
        linhas = []
        for a in e.artistas:
            if isinstance(a, Linha):
                x, y = _ralear(np.asarray(a.x, dtype=float), np.asarray(a.y, dtype=float))
                cor, tracejado = a.cor, a.tracejado
                if id(a) in paleta:
                    cor, outro = paleta[id(a)]
                    tracejado = outro or tracejado if tracejado else tracejado
                estilo = {"color": cor, "linestyle": tracejado or "none", "linewidth": largura * (1.6 if a.grossa else 1),
                          "label": _seguro(a.nome) if a.nome else "_sem_nome"}
                if a.marcador:
                    estilo.update(marker=a.marcador, markersize=min(8.0, max(2.0, 0.6 * (a.tamanho_do_marcador or 5))),
                                  markerfacecolor=a.cor_do_marcador or cor, markeredgewidth=0)
                linha, = eixo.plot(x * fx, y * fy, **estilo)
                if a.nome:
                    linhas.append(linha)
                if a.preencher_ate is not None:
                    eixo.fill_between(x * fx, y * fy, a.preencher_ate * fy, color=a.cor_do_preenchimento or cor,
                                      alpha=a.alfa_do_preenchimento, linewidth=0)
            elif isinstance(a, Barras):
                cores = list(a.cores) if len(a.cores) > 1 else a.cores[0]
                if a.horizontais:
                    eixo.barh(a.x0 * fy, a.altura * fx, height=a.largura * fy, left=a.base * fx, align="edge",
                              color=cores, linewidth=0, label=_seguro(a.nome) if a.nome else "_sem_nome")
                else:
                    eixo.bar(a.x0 * fx, a.altura * fy, width=a.largura * fx, bottom=a.base * fy, align="edge",
                             color=cores, linewidth=0, label=_seguro(a.nome) if a.nome else "_sem_nome")
            elif isinstance(a, Imagem):
                mapa = ListedColormap(list(a.cores)) if a.cores else "viridis"
                vmin, vmax = a.niveis if a.niveis is not None else (None, None)
                ny, nx = a.valores.shape
                if a.log_x:
                    bx = 10.0 ** np.linspace(a.bordas_x[0], a.bordas_x[1], nx + 1)
                    by = np.linspace(a.bordas_y[0], a.bordas_y[1], ny + 1) * fy
                    imagem = eixo.pcolormesh(bx, by, a.valores, cmap=mapa, vmin=vmin, vmax=vmax, shading="flat",
                                             rasterized=True)
                else:
                    imagem = eixo.imshow(a.valores, extent=(a.bordas_x[0] * fx, a.bordas_x[1] * fx,
                                                            a.bordas_y[0] * fy, a.bordas_y[1] * fy),
                                         origin="lower", aspect="auto", cmap=mapa, vmin=vmin, vmax=vmax,
                                         interpolation="nearest")
                if a.rotulo_da_barra is not None:
                    barra = eixo.figure.colorbar(imagem, ax=eixo, pad=0.02, fraction=0.05)
                    barra.set_label(_seguro(a.rotulo_da_barra))
                    barra.ax.yaxis.set_major_formatter(_NumerosDoIdioma(separador))
            elif isinstance(a, Reta):
                (eixo.axvline(a.valor * fx, color=a.cor, linestyle=a.tracejado, linewidth=largura) if a.vertical
                 else eixo.axhline(a.valor * fy, color=a.cor, linestyle=a.tracejado, linewidth=largura))
            elif isinstance(a, Regiao):
                eixo.axvspan(a.x0 * fx, a.x1 * fx, color=a.cor, alpha=a.alfa, linewidth=0)
            elif isinstance(a, Texto):
                eixo.text(a.x * fx, a.y * fy, _seguro(a.texto), color=a.cor)
            elif isinstance(a, Preenchimento):
                eixo.fill_between(np.asarray(a.x) * fx, np.asarray(a.y_baixo) * fy, np.asarray(a.y_alto) * fy,
                                  color=a.cor, alpha=a.alfa, linewidth=0)
            elif isinstance(a, BarrasDeErro):
                desenhar_barras_de_erro(eixo, a, fx, fy, largura)
        if e.log_x:
            eixo.set_xscale("log")
        if e.log_y or (um and painel.escala_y == "log"):
            eixo.set_yscale("log")
        if lx is not None and lx[0] < lx[1] and not (e.log_x and lx[0] <= 0):
            eixo.set_xlim(lx[0] * fx, lx[1] * fx)
        if ly is not None and ly[0] < ly[1] and not (e.log_y and ly[0] <= 0):
            eixo.set_ylim(ly[0] * fy, ly[1] * fy)
        _numeros(eixo, separador, painel.numeros_y)
        if e.log_x:
            eixo.xaxis.set_major_formatter(_numeros_do_log(separador))
            eixo.xaxis.set_minor_formatter(NullFormatter())
        if e.log_y:
            eixo.yaxis.set_major_formatter(_numeros_do_log(separador))
            eixo.yaxis.set_minor_formatter(NullFormatter())
        nome_x = painel.nome_x if ultimo else None
        eixo.set_xlabel(_rotulo(_seguro(e.nome_x), nome_x, f"{px}{e.unidade_x}" if e.unidade_x else "")
                        if ultimo else "")
        if not ultimo:
            eixo.tick_params(labelbottom=False)
        eixo.set_ylabel(_rotulo(_seguro(e.nome_y), painel.nome_y if um else None,
                                f"{py}{e.unidade_y}" if e.unidade_y else ""))
        _legenda(eixo, painel, linhas)


def desenhar_barras_de_erro(eixo, a, fx: float, fy: float, largura: float):
    """As barras de erro como uma linha só, com um NaN entre as barras (e não o ``errorbar`` do Matplotlib, uma
    coleção que o pacote reproduzível não descreve)."""
    x, y = np.asarray(a.x, dtype=float) * fx, np.asarray(a.y, dtype=float) * fy
    baixo, alto = y - np.asarray(a.abaixo, dtype=float) * fy, y + np.asarray(a.acima, dtype=float) * fy
    finitos = np.isfinite(x) & np.isfinite(baixo) & np.isfinite(alto)
    n = int(finitos.sum())
    if not n:
        return None
    xs = np.column_stack([x[finitos], x[finitos], np.full(n, np.nan)]).ravel()
    ys = np.column_stack([baixo[finitos], alto[finitos], np.full(n, np.nan)]).ravel()
    linha, = eixo.plot(xs, ys, color=a.cor, linestyle="-", linewidth=largura * 0.8, label="_barras_de_erro")
    return linha


def _extremos(e, eixo: str) -> tuple[float, float] | None:
    """Os limites dos dados de um eixo genérico (sem os da vista)."""
    from .grafico_generico import Barras, Linha

    valores = []
    for a in e.artistas:
        if isinstance(a, Linha):
            valores.append(np.asarray(a.x if eixo == "x" else a.y, dtype=float))
        elif isinstance(a, Barras) and not a.horizontais:
            valores += ([a.x0, a.x0 + a.largura] if eixo == "x" else [a.base, a.base + a.altura])
    if not valores:
        return None
    tudo = np.concatenate([np.ravel(v) for v in valores])
    tudo = tudo[np.isfinite(tudo)]
    return (float(tudo.min()), float(tudo.max())) if len(tudo) and tudo.min() < tudo.max() else None


def _ralear(x: np.ndarray, y: np.ndarray, maximo: int = 40_000) -> tuple[np.ndarray, np.ndarray]:
    """Uma curva longa demais para o vetorial, de passo em passo (a do gráfico genérico não passa pela redução M4)."""
    if len(x) <= maximo:
        return x, y
    passo = int(np.ceil(len(x) / maximo))
    return x[::passo], y[::passo]


def _so_os_de_fora(eixos_x: dict, eixos_y: dict) -> None:
    """Nos eixos compartilhados, os números e o rótulo só no de baixo (o x) e no da esquerda (o y)."""
    for grupo in eixos_x.values():
        ultimo = max(b for b, _e in grupo)
        for baixo, eixo in grupo:
            if baixo < ultimo:
                eixo.tick_params(labelbottom=False)
                eixo.set_xlabel("")
    for grupo in eixos_y.values():
        primeira = min(c for c, _e in grupo)
        for coluna, eixo in grupo:
            if coluna > primeira:
                eixo.tick_params(labelleft=False)
                eixo.set_ylabel("")


@lru_cache(maxsize=8)
def _ler_a_imagem(caminho: str, _mudou_em: float) -> np.ndarray:
    """A imagem do painel (o PNG pelo Matplotlib; o JPEG e o TIFF pelo Pillow), guardada pela hora do arquivo."""
    from matplotlib import image

    if caminho.lower().endswith(".png"):
        return image.imread(caminho)
    from PIL import Image

    with Image.open(caminho) as aberta:
        return np.asarray(aberta.convert("RGBA"))


def _desenhar_a_imagem(eixo, painel: Painel, textos: dict) -> None:
    """O painel de imagem (5.5): a foto da bancada ou o esquema do circuito, sem eixos, na proporção dela."""
    caminho = Path(painel.imagem)
    try:
        dados = _ler_a_imagem(str(caminho), caminho.stat().st_mtime)
    except (OSError, ValueError, SyntaxError):
        _aviso_no_eixo(eixo, textos["sem_imagem"].format(caminho.name))
        return
    eixo.imshow(dados, interpolation="antialiased")
    eixo.set_axis_off()


def _aviso_no_eixo(eixo, texto: str) -> None:
    eixo.set_xticks([])
    eixo.set_yticks([])
    eixo.text(0.5, 0.5, texto, transform=eixo.transAxes, ha="center", va="center", color="0.45")


def _numeros(eixo, separador: str, formato_y: str = "") -> None:
    eixo.xaxis.set_major_formatter(_NumerosDoIdioma(separador))
    eixo.yaxis.set_major_formatter(_formatador(formato_y, separador))


def _formatador(formato: str, separador: str):
    """O formatador de um eixo (``figura.NUMEROS``), com o separador do idioma e o menos tipográfico."""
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
    y0, y1 = eixo.get_ylim()
    eixo.set_yscale("log")
    if y1 > 0:
        eixo.set_ylim(y0 if y0 > 0 else y1 * 1e-4, y1)
    eixo.yaxis.set_major_formatter(_numeros_do_log(separador))
    eixo.yaxis.set_minor_formatter(NullFormatter())


def _eixo_de_cima(eixo, painel: Painel, fator_x: float, figura: Figura) -> None:
    """A ordem harmônica em cima do espectro (a frequência dividida pela fundamental)."""
    if not painel.eixo_de_cima.startswith("ordem_"):
        return
    f0 = float(painel.eixo_de_cima.removeprefix("ordem_")) * fator_x
    em_cima = eixo.secondary_xaxis("top", functions=(lambda x: x / f0, lambda h: h * f0))
    em_cima.xaxis.set_major_formatter(_NumerosDoIdioma(figura.separador_decimal))
    eixo.tick_params(axis="x", which="both", top=False)
    ingles = figura.idioma == "en"
    em_cima.set_xlabel(("Harmonic order ({} Hz)" if ingles else "Ordem harmônica ({} Hz)").format(
        painel.eixo_de_cima.removeprefix("ordem_")))


def erro_no_texto(texto: str) -> str | None:
    """Por que ``texto`` não se desenha (a matemática entre ``$`` que o mathtext não entende), ou ``None``. Os campos
    da área Figuras conferem com ela antes de aceitar um texto."""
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


_ESPECIAIS_DO_LATEX = {"%": r"\%", "&": r"\&", "#": r"\#", "^": r"\^{}"}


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


def _plotar(eixo, painel: Painel, id_do_traco: str, cor: str, nome: str, tracejado: bool, suavizar: bool,
            ordem: tuple[int, int], da_paleta: tuple[str, str | None] | None = None):
    """Uma linha vazia (a redução a enche) com o estilo do traço no painel. ``ordem`` = (k, n): o k-ésimo dos n
    traços com marcador no eixo (os marcadores de um ficam entre os do outro). ``da_paleta``: a cor e o tracejado
    que a paleta da figura dá (o estilo do traço no painel ainda ganha dela)."""
    e: EstiloDoTraco = painel.estilo_do_traco(id_do_traco)
    if da_paleta is not None:
        cor = da_paleta[0]
    tracejado_padrao = da_paleta[1] if da_paleta is not None and da_paleta[1] else ("--" if tracejado else "-")
    estilo = {"color": e.cor or cor, "linestyle": e.tracejado or tracejado_padrao,
              "label": _seguro(e.nome if e.nome is not None else nome), "antialiased": suavizar}
    if e.espessura_pt is not None:
        estilo["linewidth"] = e.espessura_pt
    if e.marcador:
        espessura = e.espessura_pt if e.espessura_pt is not None else _rc_da_linha()
        passo = 1.0 / MARCADORES_POR_EIXO
        k, n = ordem
        estilo.update(marker=e.marcador, markersize=2.5 + 2.5 * espessura,
                      markevery=(passo * k / max(n, 1), passo))
    linha, = eixo.plot([], [], **estilo)
    linha._sh_traco, linha._sh_painel = id_do_traco, painel.id
    # O estilo sem o do painel: o retoque (``dados/retoque.py``) volta a ele quando o painel desfaz o dele.
    linha._sh_padrao = {"color": cor, "linestyle": tracejado_padrao, "linewidth": _rc_da_linha(),
                        "label": _seguro(nome)}
    return linha


def _rc_da_linha() -> float:
    from matplotlib import rcParams

    return float(rcParams["lines.linewidth"])


def _ordem_dos_marcadores(painel: Painel, ids: list[str]) -> dict[str, tuple[int, int]]:
    com = [i for i in ids if painel.estilo_do_traco(i).marcador]
    return {i: (com.index(i) if i in com else 0, len(com)) for i in ids}


def _linhas_da_legenda(painel: Painel, linhas: list) -> list:
    """As entradas da legenda: sem as escondidas, e na ordem do painel (as que ele não ordena, depois)."""
    linhas = [linha for linha in linhas if getattr(linha, "_sh_traco", "") not in painel.legenda_escondidas]
    ordem = {traco: k for k, traco in enumerate(painel.legenda_ordem)}
    return sorted(linhas, key=lambda linha: ordem.get(getattr(linha, "_sh_traco", ""), len(ordem)))


def _legenda(eixo, painel: Painel, linhas: list) -> None:
    """A legenda de um eixo com ``linhas``: a automática com mais de uma; um canto escolhido, com qualquer uma. As
    colunas, a moldura e o fundo são as do painel."""
    linhas = _linhas_da_legenda(painel, linhas)
    if painel.legenda == "nenhuma" or not linhas or (painel.legenda == "melhor" and len(linhas) < 2):
        return
    lugar = dict(LUGARES_DA_LEGENDA[painel.legenda])
    if painel.legenda == "fora_acima":
        lugar["ncols"] = len(linhas)
    if painel.legenda_colunas:
        lugar["ncols"] = painel.legenda_colunas
    if painel.legenda_moldura:
        lugar["frameon"] = painel.legenda_moldura == "sim"
    if painel.legenda_fundo:
        lugar["facecolor"] = painel.legenda_fundo
    legenda = eixo.legend(handles=linhas, **lugar)
    legenda._sh_melhor = painel.legenda == "melhor"     # o canto sai depois dos dados: _assentar_as_legendas
    if painel.legenda == "livre":
        legenda._sh_livre = painel.legenda_xy or (0.5, 0.5)
        legenda.set_in_layout(False)          # arrastada para fora do eixo, ela não encolhe o painel
    legenda._sh_tracos = [getattr(linha, "_sh_traco", "") for linha in linhas]   # o mapa da página: as entradas


CANTOS_DA_LEGENDA = (("upper right", 1.0, 1.0), ("upper left", 0.0, 1.0), ("lower right", 1.0, 0.0),
                     ("lower left", 0.0, 0.0))
"""Os cantos da legenda automática, na ordem de preferência do empate."""
GRADE_DA_LEGENDA = (24, 16)
CAIXA_DA_LEGENDA = (0.42, 0.32)


def _ocupacao(pontos: np.ndarray, colunas: int, linhas: int) -> np.ndarray:
    """As células de uma grade (em fração do eixo) por onde as linhas passam: cada segmento amostrado na resolução da
    grade, e não só os vértices (a redução M4 guarda o mínimo e o máximo de cada coluna de pixels, e o traço vertical
    entre eles cruza células sem vértice)."""
    grade = np.zeros((linhas, colunas), dtype=bool)
    p = pontos[np.isfinite(pontos).all(axis=1)]
    if len(p) < 2:
        p = np.vstack([p, p]) if len(p) else p
    if not len(p):
        return grade
    a, b = p[:-1], p[1:]
    n = np.ceil(np.maximum(np.abs(b[:, 0] - a[:, 0]) * colunas, np.abs(b[:, 1] - a[:, 1]) * linhas)).astype(int) + 1
    n = np.minimum(n, colunas + linhas + 1)
    qual = np.repeat(np.arange(len(a)), n)
    t = (np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)) / np.repeat(np.maximum(n - 1, 1), n)
    q = a[qual] + (b[qual] - a[qual]) * t[:, None]
    dentro = (q[:, 0] >= 0) & (q[:, 0] <= 1) & (q[:, 1] >= 0) & (q[:, 1] <= 1)
    c = np.minimum((q[dentro, 0] * colunas).astype(int), colunas - 1)
    r = np.minimum((q[dentro, 1] * linhas).astype(int), linhas - 1)
    grade[r, c] = True
    return grade


def _assentar_as_legendas(mpl) -> None:
    """O canto de cada legenda automática, depois dos dados: o que cobre menos células da grade por onde as linhas
    passam, fora do inset. O "best" do Matplotlib decidia pelos vértices desenhados, que a redução M4 faz diferentes
    em cada dpi: a PNG e o PDF da mesma figura punham a legenda em cantos diferentes, às vezes em cima do inset (que
    ele não considera)."""
    colunas, linhas = GRADE_DA_LEGENDA
    for eixo in mpl.axes:
        legenda = eixo.get_legend()
        if legenda is None or not getattr(legenda, "_sh_melhor", False):
            continue
        posicao = eixo.get_position().bounds
        grade = np.zeros((linhas, colunas), dtype=bool)
        for outro in mpl.axes:                    # o eixo e o gêmeo dele (o twinx do espectro)
            if outro.get_position().bounds != posicao:
                continue
            para_o_eixo = outro.transScale + outro.transLimits
            for linha in outro.lines:
                x, y = (np.asarray(v, dtype=float) for v in linha.get_data())
                if len(x):
                    grade |= _ocupacao(para_o_eixo.transform(np.column_stack([x, y])), colunas, linhas)
        inset = getattr(eixo, "_sh_inset", None)
        largura, altura = CAIXA_DA_LEGENDA
        melhor, menor = CANTOS_DA_LEGENDA[0][0], None
        for nome, cx, cy in CANTOS_DA_LEGENDA:
            x0, y0 = cx - largura * cx, cy - altura * cy
            c0, c1 = int(x0 * colunas), int(np.ceil((x0 + largura) * colunas))
            r0, r1 = int(y0 * linhas), int(np.ceil((y0 + altura) * linhas))
            nota = int(grade[r0:r1, c0:c1].sum())
            if inset is not None:
                ix, iy, il, ia = inset
                if x0 < ix + il and ix < x0 + largura and y0 < iy + ia and iy < y0 + altura:
                    nota += colunas * linhas
            if menor is None or nota < menor:
                melhor, menor = nome, nota
        legenda.set_loc(melhor)


def _fator_do_tempo(janela: tuple[float, float], prefixo: int | None) -> tuple[float, str]:
    if prefixo is not None:
        return 10.0 ** -prefixo, f"{PREFIXO_DO_EXPOENTE[prefixo]}s"
    return (1000.0, "ms") if janela[1] - janela[0] < LIMIAR_DO_TEMPO_EM_MS else (1.0, "s")


def _aplicar_a_paleta(plano: _Plano, figura: Figura) -> None:
    """A cor de cada traço do painel pela paleta da figura (na ordem em que aparecem; ``{}`` sem paleta)."""
    tracos = [s.traco for f in plano.faixas for s in f.series] + [s.traco for s in plano.espectros + plano.direita]
    tracos = list(dict.fromkeys(tracos))
    paleta = figura.estilo.paleta
    plano.paleta = {t: cor_da_paleta(paleta, k, len(tracos)) for k, t in enumerate(tracos)} if paleta else {}


def _desenhar_o_tempo(eixos: list, plano: _Plano, figura: Figura, textos: dict, suavizar: bool) -> list[_Curva]:
    _aplicar_a_paleta(plano, figura)
    janela, painel = plano.janela, plano.painel
    fator_x, unidade_x = _fator_do_tempo(janela, painel.prefixo_x)
    um_y = len(plano.faixas) == 1
    curvas, todas = [], []
    for eixo, faixa in zip(eixos, plano.faixas, strict=True):
        y0, y1 = faixa.limites_y
        fator_y, prefixo = _prefixo(faixa.unidade, max(abs(y0), abs(y1)), painel.prefixo_y if um_y else None)
        ordem = _ordem_dos_marcadores(painel, [s.traco for s in faixa.series])
        linhas = []
        for s in faixa.series:
            linha = _plotar(eixo, painel, s.traco, s.cor, s.nome, s.tracejado, suavizar, ordem[s.traco],
                         plano.paleta.get(s.traco))
            linhas.append(linha)
            curvas.append(_Curva(linha, eixo, s.amostras, s.piramide, s.t0 + s.inicio / s.taxa_hz, 1.0 / s.taxa_hz,
                                 fator_x, fator_y, s.escala, s.deslocamento))
        eixo.set_ylim(y0 * fator_y, y1 * fator_y)
        eixo._sh_eixo = (fator_x, fator_y, True, um_y)
        nome = _nome_da_grandeza(faixa.unidade, faixa.grandeza, figura.idioma, textos)
        unidade = f"{prefixo}{faixa.unidade}" if faixa.unidade else ""
        eixo.set_ylabel(_rotulo(nome, painel.nome_y if um_y else None, unidade))
        _numeros(eixo, figura.separador_decimal, painel.numeros_y)
        if not painel.legenda.startswith("fora"):
            _legenda(eixo, painel, linhas)
        todas += linhas
    if painel.legenda.startswith("fora"):
        _legenda(eixos[0], painel, todas)
    eixos[0].set_xlim(janela[0] * fator_x, janela[1] * fator_x)
    eixos[-1].set_xlabel(_rotulo(textos["tempo"], painel.nome_x, unidade_x))
    fatores_y = [_prefixo(f.unidade, max(abs(f.limites_y[0]), abs(f.limites_y[1])),
                          painel.prefixo_y if um_y else None)[0] for f in plano.faixas]
    if painel.inset is not None:
        k = plano.faixas.index(_faixa_do_inset(plano, painel.inset))
        curvas += _inset_do_tempo(eixos[k], plano.faixas[k], plano, figura, suavizar, fator_x, fatores_y[k])
    numeros = [f.numero for f in plano.faixas]
    for a in plano.anotacoes:
        if a.faixa in numeros:
            k = numeros.index(a.faixa)
            rotulo = _rotulo_da_medida(a, plano, plano.faixas[k], figura) if a.tipo == "medida" else None
            _anotar(eixos[k], a, fator_x, fatores_y[k], figura, frequencia=False, unidade_y=plano.faixas[k].unidade,
                    rotulo=rotulo)
    return curvas


def _rotulo_da_medida(a: Anotacao, plano: _Plano, faixa: _Faixa, figura: Figura) -> str:
    """O texto da anotação de medida, medido na série que o painel desenha (a do traço dela; sem ele, a primeira
    da faixa)."""
    todas = [s for f in plano.faixas for s in f.series]
    serie = next((s for s in todas if s.traco == a.do_traco), None) or (faixa.series[0] if faixa.series else None)
    resultado = None
    if serie is not None:
        resultado = medir(valores_da_serie(serie, a.x0, a.x1), serie.taxa_hz, a.medida, serie.unidade)
    return texto_da_medida(a, resultado, separador=figura.separador_decimal, matematica=True)


def _inset_do_tempo(eixo, faixa: _Faixa, plano: _Plano, figura: Figura, suavizar: bool, fator_x: float,
                    fator_y: float) -> list[_Curva]:
    inset, painel = plano.painel.inset, plano.painel
    dentro = eixo.inset_axes(inset.posicao)
    eixo._sh_inset = tuple(inset.posicao)          # a legenda automática foge dele
    dentro._sh_e_inset = True
    ordem = _ordem_dos_marcadores(painel, [s.traco for s in faixa.series])
    curvas = []
    for s in faixa.series:
        linha = _plotar(dentro, painel, s.traco, s.cor, s.nome, s.tracejado, suavizar, ordem[s.traco],
                         plano.paleta.get(s.traco))
        curvas.append(_Curva(linha, dentro, s.amostras, s.piramide, s.t0 + s.inicio / s.taxa_hz, 1.0 / s.taxa_hz,
                             fator_x, fator_y, s.escala, s.deslocamento))
    y0, y1 = inset.limites_y or _limites_do_tempo(faixa.series, inset.limites_x)
    _eixo_do_inset(eixo, dentro, inset, figura, (inset.limites_x[0] * fator_x, inset.limites_x[1] * fator_x),
                   (y0 * fator_y, y1 * fator_y))
    return curvas


def _eixo_do_inset(eixo, dentro, inset, figura: Figura, limites_x, limites_y, log: bool = False) -> None:
    if log:
        dentro.set_xscale("log")
    dentro.set_xlim(*limites_x)
    dentro.set_ylim(*limites_y)
    _numeros(dentro, figura.separador_decimal)
    for numeros in ((dentro.yaxis,) if log else (dentro.xaxis, dentro.yaxis)):
        numeros.set_major_locator(MaxNLocator(nbins=MARCAS_DO_INSET))       # o inset é pequeno: poucas marcas
    if log:
        dentro.xaxis.set_major_formatter(_numeros_do_log(figura.separador_decimal))
        dentro.xaxis.set_minor_formatter(NullFormatter())
    if inset.ligacoes:
        eixo.indicate_inset_zoom(dentro, edgecolor=COR_DAS_LIGACOES, linewidth=figura.estilo.eixo_pt, alpha=1.0)


_ESTILOS_DO_TRACO = {"solido": "-", "tracejado": "--", "pontilhado": ":", "traco_ponto": "-."}
_PONTAS_DA_SETA = {"cheia": "-|>", "aberta": "->", "dupla": "<|-|>", "circulo": "-", "nenhuma": "-"}
_MARCAS_DO_MARCADOR = {"circulo": "o", "quadrado": "s", "losango": "D", "triangulo": "^", "x": "x", "mais": "+",
                       "estrela": "*"}
PT_POR_PX = 0.75                  # a espessura da tela (px a 96 dpi) na figura (pt)


def _anotar(eixo, a: Anotacao, fator_x: float, fator_y: float, figura: Figura, *, frequencia: bool,
            unidade_y: str = "", rotulo: str | None = None) -> None:
    """A anotação no eixo (:func:`_desenhar_a_anotacao`), com cada artista dela marcado pelo id: o mapa da página
    (``dados/mapa_da_pagina.py``) acha onde ela ficou."""
    antes = {id(artista) for artista in eixo.get_children()}
    _desenhar_a_anotacao(eixo, a, fator_x, fator_y, figura, frequencia=frequencia, unidade_y=unidade_y,
                         rotulo=rotulo)
    for artista in eixo.get_children():
        if id(artista) not in antes:
            artista._sh_anotacao = a.id


def _desenhar_a_anotacao(eixo, a: Anotacao, fator_x: float, fator_y: float, figura: Figura, *, frequencia: bool,
                         unidade_y: str = "", rotulo: str | None = None) -> None:
    """Uma anotação no eixo (as coordenadas dela nas unidades do eixo: o prefixo de cada um), com o estilo dela: a
    cor (vazia: o preto das anotações), a espessura (0: a da figura), o traço, a opacidade, o preenchimento e a
    fonte. Só com o que o pacote reproduzível descreve (``dados/pacote.py``): os ``annotate``, as linhas (com NaN
    entre os trechos), as regiões e os polígonos cheios."""
    x0, y0 = a.x0 * fator_x, a.y0 * fator_y
    texto = _seguro(a.texto)
    cor = a.cor or COR_DAS_ANOTACOES
    espessura = a.espessura * PT_POR_PX if a.espessura else figura.estilo.eixo_pt * 1.6
    tracado = _ESTILOS_DO_TRACO[a.traco]
    estilo = {"color": cor, "fontsize": a.fonte or figura.estilo.texto_pt, "alpha": a.opacidade,
              "fontweight": "bold" if a.negrito else "normal", "fontstyle": "italic" if a.italico else "normal"}
    if a.caixa:
        # A transparência na cor do fundo (não no quadro inteiro): é como o pacote reproduzível a guarda.
        estilo["bbox"] = {"boxstyle": "round,pad=0.25", "edgecolor": cor, "linewidth": 0.6,
                          "facecolor": to_rgba(a.preenchimento or "#ffffff",
                                               a.opacidade_do_fundo if a.preenchimento else 0.9)}
    linha = {"color": cor, "linewidth": espessura, "linestyle": tracado, "alpha": a.opacidade}
    seta = {"color": cor, "linewidth": espessura, "shrinkA": 0.0, "shrinkB": 0.0, "alpha": a.opacidade}

    def no_meio(x, y, va="center"):
        if texto:
            eixo.annotate(texto, (x, y), ha="center", va=va, **estilo)

    if a.tipo == "texto":
        if texto:
            eixo.annotate(texto, (x0, y0), ha="left", va="bottom", **estilo)
    elif a.tipo == "seta":
        eixo.annotate(texto, (x0, y0), xytext=(a.x1 * fator_x, a.y1 * fator_y), ha="center", va="center",
                      arrowprops={"arrowstyle": _PONTAS_DA_SETA[a.ponta], "mutation_scale": 0.9 * figura.estilo.texto_pt,
                                  **seta, "shrinkA": 2.0}, **estilo)
        if a.ponta == "circulo":
            # Acima do texto (3): o pacote refaz as linhas antes dos textos, e a ordem não pode depender disso.
            eixo.plot([x0], [y0], marker="o", markersize=2.5 + espessura, color=cor, alpha=a.opacidade, zorder=3.05,
                      scalex=False, scaley=False)
    elif a.tipo == "linha":
        x1, y1 = a.x1 * fator_x, a.y1 * fator_y
        eixo.plot([x0, x1], [y0, y1], solid_capstyle="round", scalex=False, scaley=False, **linha)
        no_meio((x0 + x1) / 2, (y0 + y1) / 2, va="bottom")
    elif a.tipo == "regiao":
        eixo.axvspan(x0, a.x1 * fator_x, facecolor=a.preenchimento or a.cor or COR_DAS_REGIOES,
                     alpha=a.opacidade_do_fundo * 0.9, edgecolor="none", linewidth=0.0, zorder=0.9)
        if texto:
            eixo.annotate(texto, (x0, 1.0), xycoords=("data", "axes fraction"), xytext=(2.0, -2.0),
                          textcoords="offset points", ha="left", va="top", **estilo)
    elif a.tipo in ("cota", "medida"):          # a medida: a cota com o valor do traço (``rotulo``)
        x1 = a.x1 * fator_x
        eixo.annotate("", (x0, y0), xytext=(x1, y0), arrowprops={"arrowstyle": "<|-|>",
                                                                 "mutation_scale": 0.7 * figura.estilo.texto_pt,
                                                                 **seta})
        if a.tipo == "cota" or rotulo is None:
            rotulo = texto_da_cota(a.com(tipo="cota", medida="", do_traco="") if a.tipo == "medida" else a,
                                   frequencia=frequencia, separador=figura.separador_decimal, matematica=True)
        eixo.annotate(_seguro(rotulo), ((x0 + x1) / 2, y0), xytext=(0.0, 2.0), textcoords="offset points",
                      ha="center", va="bottom", **estilo)
    elif a.tipo in ("retangulo", "elipse"):
        x1, y1 = a.x1 * fator_x, a.y1 * fator_y
        if a.tipo == "retangulo":
            xs, ys = np.array([x0, x1, x1, x0, x0]), np.array([y0, y0, y1, y1, y0])
        else:
            angulos = np.linspace(0.0, 2.0 * np.pi, 129)
            xs = (x0 + x1) / 2 + (x1 - x0) / 2 * np.cos(angulos)
            ys = (y0 + y1) / 2 + (y1 - y0) / 2 * np.sin(angulos)
        if a.preenchimento:
            eixo.fill(xs, ys, facecolor=a.preenchimento, alpha=a.opacidade_do_fundo * a.opacidade,
                      edgecolor="none", linewidth=0.0, zorder=1.5)
        eixo.plot(xs, ys, scalex=False, scaley=False, solid_joinstyle="miter", **linha)
        no_meio((x0 + x1) / 2, (y0 + y1) / 2)
    elif a.tipo == "nivel":
        eixo.plot(eixo.get_xlim(), [y0, y0], scalex=False, scaley=False, **linha)
        rotulo = a.texto or texto_do_nivel(a, unidade_y, figura.separador_decimal)
        eixo.annotate(_seguro(rotulo), (x0, y0), xytext=(2.0, 2.0), textcoords="offset points", ha="left",
                      va="bottom", **estilo)
    elif a.tipo == "marcador":
        cheio = a.preenchimento or cor
        eixo.plot([x0], [y0], linestyle="none", marker=_MARCAS_DO_MARCADOR[a.forma],
                  markersize=4.0 + (a.espessura or 2.0) * 1.2, color=cor, markerfacecolor=cheio,
                  markeredgecolor=cor, alpha=a.opacidade, zorder=3, scalex=False, scaley=False)
        if texto:
            eixo.annotate(texto, (x0, y0), xytext=(6.0, 0.0), textcoords="offset points", ha="left", va="center",
                          **estilo)
    else:                                                       # o desenho à mão livre
        pontos = np.asarray(a.pontos, dtype=float) * (fator_x, fator_y)
        redondo = {"solid_capstyle": "round", "solid_joinstyle": "round", "scalex": False, "scaley": False}
        if len(pontos) == 1:
            eixo.plot(pontos[:, 0], pontos[:, 1], marker="o", markersize=espessura, color=cor, alpha=a.opacidade,
                      scalex=False, scaley=False)
        elif a.pressoes:
            # A espessura pela pressão: os trechos em 6 grupos, cada grupo uma linha (com NaN entre os trechos).
            pressoes = np.asarray(a.pressoes, dtype=float)
            grupos = np.clip(np.round((0.25 + 1.5 * (pressoes[:-1] + pressoes[1:]) / 2) * 3), 0, 6).astype(int)
            for grupo in np.unique(grupos):
                i = np.flatnonzero(grupos == grupo)
                xs = np.column_stack([pontos[i, 0], pontos[i + 1, 0], np.full(len(i), np.nan)]).ravel()
                ys = np.column_stack([pontos[i, 1], pontos[i + 1, 1], np.full(len(i), np.nan)]).ravel()
                eixo.plot(xs, ys, color=cor, linewidth=max(0.3, espessura * grupo / 3), alpha=a.opacidade, **redondo)
        else:
            eixo.plot(pontos[:, 0], pontos[:, 1], **redondo, **linha)


def _desenhar_o_espectro(eixo, plano: _Plano, figura: Figura, textos: dict, suavizar: bool) -> list[_Curva]:
    _aplicar_a_paleta(plano, figura)
    painel = plano.painel
    fator_x, prefixo_x = _prefixo("Hz", max(abs(plano.janela[0]), abs(plano.janela[1])), painel.prefixo_x)
    ordem = _ordem_dos_marcadores(painel, [s.traco for s in plano.espectros + plano.direita])
    direito = eixo.twinx() if plano.direita else None
    curvas, linhas = [], []
    for alvo, series in ((eixo, plano.espectros), (direito, plano.direita)):
        for s in series:
            linha = _plotar(alvo, painel, s.traco, s.cor, s.nome, s.tracejado, suavizar, ordem[s.traco],
                         plano.paleta.get(s.traco))
            linhas.append(linha)
            d = s.desenho
            curvas.append(_Curva(linha, alvo, d.niveis, d.piramide, d.f0, d.df, fator_x,
                                 desenho_log=d if plano.log else None))
    if plano.log:
        eixo.set_xscale("log")
    eixo.set_xlim(plano.janela[0] * fator_x, plano.janela[1] * fator_x)
    eixo.set_ylim(*plano.limites_y)
    eixo._sh_eixo = (fator_x, 1.0, True, True)
    _numeros(eixo, figura.separador_decimal, painel.numeros_y)
    if plano.log:
        eixo.xaxis.set_major_formatter(_numeros_do_log(figura.separador_decimal))
        eixo.xaxis.set_minor_formatter(NullFormatter())
    if painel.escala_y == "log":
        _escala_y_log(eixo, figura.separador_decimal)
    _eixo_de_cima(eixo, painel, fator_x, figura)
    eixo.set_xlabel(_rotulo(textos["frequencia"], painel.nome_x, f"{prefixo_x}Hz"))
    eixo.set_ylabel(_rotulo(textos["nivel"], painel.nome_y, plano.rotulo_y))
    if direito is not None:
        direito.set_ylim(*plano.limites_y2)
        # Só o y: o x é o mesmo objeto do eixo da esquerda (a escala log e o formatador dele).
        direito.yaxis.set_major_formatter(_NumerosDoIdioma(figura.separador_decimal))
        direito.set_ylabel(_rotulo(textos["nivel"], None, plano.rotulo_y2))
    _legenda(eixo, painel, linhas)
    if painel.inset is not None:
        curvas += _inset_do_espectro(eixo, plano, figura, suavizar, fator_x)
    for a in plano.anotacoes:
        _anotar(eixo, a, fator_x, 1.0, figura, frequencia=True)
    return curvas


def _inset_do_espectro(eixo, plano: _Plano, figura: Figura, suavizar: bool, fator_x: float) -> list[_Curva]:
    inset, painel = plano.painel.inset, plano.painel
    dentro = eixo.inset_axes(inset.posicao)
    eixo._sh_inset = tuple(inset.posicao)          # a legenda automática foge dele
    dentro._sh_e_inset = True
    ordem = _ordem_dos_marcadores(painel, [s.traco for s in plano.espectros])
    curvas = []
    for s in plano.espectros:
        linha = _plotar(dentro, painel, s.traco, s.cor, s.nome, s.tracejado, suavizar, ordem[s.traco],
                         plano.paleta.get(s.traco))
        d = s.desenho
        curvas.append(_Curva(linha, dentro, d.niveis, d.piramide, d.f0, d.df, fator_x,
                             desenho_log=d if plano.log else None))
    limites_y = inset.limites_y or _limites_do_espectro(plano.espectros, inset.limites_x)
    _eixo_do_inset(eixo, dentro, inset, figura, (inset.limites_x[0] * fator_x, inset.limites_x[1] * fator_x),
                   limites_y, log=plano.log)
    return curvas


def _colunas_e_janela(curva: _Curva) -> tuple[int, int, int, int]:
    """As colunas do eixo na tela (``k0``, ``k1``: os meios pixels) e as posições da janela (``i0``, ``i1``)."""
    eixo = curva.eixo
    xa, xb = sorted(v / curva.fator_x for v in eixo.get_xlim())
    caixa = eixo.get_window_extent()
    k0, k1 = math.floor(caixa.x0 * COLUNAS_POR_PIXEL), math.ceil(caixa.x1 * COLUNAS_POR_PIXEL)
    n = len(curva.valores)
    i0 = max(0, math.floor((xa - curva.x0) / curva.passo) - 1)
    i1 = min(n, math.ceil((xb - curva.x0) / curva.passo) + 2)
    return k0, k1, i0, i1


REDUZIDAS_GUARDADAS = 48
_REDUZIDAS: OrderedDict = OrderedDict()
"""A redução M4 de cada curva, guardada entre os desenhos (docs/gui-melhorias.md, 5.8): pelas amostras (o mesmo vetor:
uma referência fraca fica junto: a chave não se confunde com um vetor novo no mesmo endereço, e o vetor não fica vivo
por causa dela) e pelas bordas das colunas.
Mudar o estilo, um texto ou a legenda não lê as amostras de novo; o zoom, o tamanho do eixo ou o dpi, sim."""
_TRAVA_DAS_REDUZIDAS = threading.Lock()


class _Leitura:
    """A conta do progresso da redução: as amostras que a redução exata vai ler, e as já lidas."""

    def __init__(self, curvas: list[_Curva], *, exato: bool, todos: bool, progresso, cancelado):
        self.progresso, self.cancelado, self.lidas = progresso, cancelado, 0
        self.total = 0
        if exato and not todos:
            for c in curvas:
                if c.desenho_log is None:
                    k0, k1, i0, i1 = _colunas_e_janela(c)
                    if i1 - i0 > 4 * (k1 - k0):
                        self.total += i1 - i0

    def leu(self, n: int) -> None:
        if self.cancelado is not None and self.cancelado():
            raise Cancelado()
        self.lidas += n
        if self.progresso is not None and self.total:
            self.progresso(min(1.0, self.lidas / self.total))


def _reduzir(curva: _Curva, *, exato: bool, todos: bool, ler: Callable[[int], None] | None = None) -> None:
    """Os dados da linha: os pontos que pintam a janela do eixo (o M4 nas colunas dos pixels, ou todos)."""
    eixo = curva.eixo
    xa, xb = sorted(v / curva.fator_x for v in eixo.get_xlim())
    k0, k1, i0, i1 = _colunas_e_janela(curva)
    if curva.desenho_log is not None:
        x, y = envoltoria_log(curva.desenho_log, xa, xb, max(2, k1 - k0))
        curva.linha.set_data(np.asarray(x) * curva.fator_x, y)
        return
    if i1 <= i0:
        curva.linha.set_data([], [])
        return
    if todos or i1 - i0 <= 4 * (k1 - k0):
        posicoes = np.arange(i0, i1, dtype=np.float64)
        valores = np.asarray(curva.valores[i0:i1], np.float64)
    else:
        # As bordas das colunas: as dos meios pixels do eixo na tela, levadas ao x dos dados e daí às posições
        # (arredondadas para cima: a amostra na borda fica na coluna da direita, como a rasterização a põe).
        tela = np.column_stack([np.arange(k0, k1 + 1) / COLUNAS_POR_PIXEL, np.zeros(k1 - k0 + 1)])
        x_das_bordas = eixo.transData.inverted().transform(tela)[:, 0] / curva.fator_x
        bordas = np.ceil((x_das_bordas - curva.x0) / curva.passo)
        bordas = np.clip(np.concatenate([[i0], bordas, [i1]]), i0, i1).astype(np.int64)
        bordas = np.maximum.accumulate(bordas)
        piramide = None if exato else curva.piramide
        chave = (id(curva.valores), len(curva.valores), id(piramide), hash(bordas.tobytes()), len(bordas))
        guardada = _REDUZIDAS.get(chave)
        if guardada is not None and guardada[0]() is curva.valores and np.array_equal(guardada[1], bordas):
            _REDUZIDAS.move_to_end(chave)
            posicoes, valores = guardada[2], guardada[3]
        else:
            posicoes, valores = m4(curva.valores, bordas, piramide=piramide, ler=ler)
            try:
                referencia = weakref.ref(curva.valores)
            except TypeError:
                referencia = None
            with _TRAVA_DAS_REDUZIDAS:
                if referencia is not None:
                    _REDUZIDAS[chave] = (referencia, bordas, posicoes, valores)
                while len(_REDUZIDAS) > REDUZIDAS_GUARDADAS:
                    _REDUZIDAS.popitem(last=False)
    x = (curva.x0 + posicoes * curva.passo) * curva.fator_x
    curva.linha.set_data(x, (valores * curva.escala + curva.deslocamento) * curva.fator_y)
