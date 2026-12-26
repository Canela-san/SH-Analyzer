"""As medidas, os textos e os tipos do desenho das figuras: as séries colhidas das vistas, o plano de cada painel, a página desenhada. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from ..anotacoes import Anotacao
from ..espectros import Desenho
from ..figura import Painel
from ..grafico_generico import GraficoGenerico
from ..piramide import Piramide
from .colhidos import SerieDoEspectro, SerieDoTempo

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.lines import Line2D


PASTA_DAS_FONTES = Path(__file__).resolve().parents[2] / "recursos" / "fontes"


FAMILIAS_DO_MATPLOTLIB = {
    "STIX": ("STIXGeneral", "stix"),
    "DejaVu Sans": ("DejaVu Sans", "dejavusans"),
    "Inter": ("Inter", "dejavusans"),
}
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


LUGARES_DA_LEGENDA = {
    "melhor": {"loc": "best"},
    "sup_dir": {"loc": "upper right"},
    "sup_esq": {"loc": "upper left"},
    "inf_dir": {"loc": "lower right"},
    "inf_esq": {"loc": "lower left"},
    "fora_dir": {"loc": "upper left", "bbox_to_anchor": (1.02, 1.0), "borderaxespad": 0.0},
    "fora_acima": {"loc": "lower right", "bbox_to_anchor": (1.0, 1.02), "borderaxespad": 0.0},
    "livre": {"loc": "center"},
}
"""Os ``Painel.legenda`` no Matplotlib (fora do eixo, a legenda é uma só, com os traços de todas as faixas)."""


TEXTOS = {
    "pt-BR": {
        "tempo": "Tempo",
        "frequencia": "Frequência",
        "valor": "Valor",
        "nivel": "Nível",
        "depois": "Congelado, este tipo de vista não desenha: religue o painel",
        "vazio": "Painel vazio",
        "sem_dados": "Sem dados",
        "sem_imagem": "Imagem não encontrada: {}",
        "espectro_congelado": "O espectro congelado entra nas figuras depois",
    },
    "en": {
        "tempo": "Time",
        "frequencia": "Frequency",
        "valor": "Value",
        "nivel": "Level",
        "depois": "Frozen, this view type does not draw: link the panel again",
        "vazio": "Empty panel",
        "sem_dados": "No data",
        "sem_imagem": "Image not found: {}",
        "espectro_congelado": "Frozen spectra come to figures later",
    },
}


GRANDEZAS_EM_INGLES = {
    "aceleração": "Acceleration",
    "ângulo": "Angle",
    "campo magnético": "Magnetic field",
    "comprimento": "Length",
    "corrente": "Current",
    "deformação": "Strain",
    "deslocamento": "Displacement",
    "energia": "Energy",
    "força": "Force",
    "frequência": "Frequency",
    "iluminância": "Illuminance",
    "massa": "Mass",
    "percentual": "Percentage",
    "potência": "Power",
    "potência aparente": "Apparent power",
    "potência reativa": "Reactive power",
    "pressão": "Pressure",
    "resistência": "Resistance",
    "rotação": "Rotational speed",
    "temperatura": "Temperature",
    "tensão": "Voltage",
    "torque": "Torque",
    "umidade relativa": "Relative humidity",
    "vazão": "Flow rate",
    "velocidade": "Velocity",
}
"""As grandezas do catálogo de ``unidades`` em inglês (o teste confere que nenhuma falta)."""


_registradas = False


_registrando = threading.Lock()


_FORA_DA_PARTIDA = (
    "backend",
    "interactive",
    "toolbar",
    "webagg.",
    "tk.",
    "savefig.directory",
    "figure.max_open_warning",
    "figure.raise_window",
    "docstring.",
    "date.epoch",
)


_UNICODE_NO_LATEX = {
    "00B5": r"\textmu",
    "03BC": r"\ensuremath{\mu}",
    "03A9": r"\ensuremath{\Omega}",
    "2126": r"\ensuremath{\Omega}",
    "0394": r"\ensuremath{\Delta}",
    "03C6": r"\ensuremath{\varphi}",
    "03B8": r"\ensuremath{\theta}",
    "00B1": r"\ensuremath{\pm}",
    "00D7": r"\ensuremath{\times}",
    "2248": r"\ensuremath{\approx}",
    "2009": r"\,",
    "202F": r"\,",
}


@dataclass(eq=False)
class _Faixa:
    """Um eixo de tempo: os traços dele e os limites do y (na unidade física)."""

    series: list[SerieDoTempo]
    unidade: str
    limites_y: tuple[float, float]
    grandeza: str = ""
    numero: int = 0  # o receita.faixa dos traços (o das anotações)


@dataclass(eq=False)
class _Plano:
    """O que um painel vai desenhar, antes de haver eixos: o tipo, a janela do x (s ou Hz) e o resto do tipo."""

    painel: Painel
    tipo: str  # "tempo", "espectro", "imagem", "vazio", "depois", "espectro_congelado" ou "sem_dados"
    janela: tuple[float, float] = (0.0, 1.0)
    faixas: list[_Faixa] = field(default_factory=list)
    espectros: list[SerieDoEspectro] = field(default_factory=list)
    log: bool = False
    limites_y: tuple[float, float] | None = None
    rotulo_y: str = ""
    anotacoes: tuple[Anotacao, ...] = ()
    direita: list[SerieDoEspectro] = field(default_factory=list)  # o espectro: as séries de outra unidade
    limites_y2: tuple[float, float] | None = None
    rotulo_y2: str = ""
    paleta: dict[Any, tuple[str, str | None]] = field(default_factory=dict)  # o traço -> a cor e o tracejado
    generico: GraficoGenerico | None = None  # o gráfico de uma vista de análise (o tipo "generico")

    @property
    def y(self) -> tuple[float, float]:
        """Os limites do y de um painel com o que desenhar."""
        assert self.limites_y is not None, self.tipo
        return self.limites_y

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


def _com_folga(mn: float, mx: float) -> tuple[float, float]:
    if not mn <= mx:
        return 0.0, 1.0
    if mn == mx:
        d = abs(mn) * 0.1 or 1.0
        return mn - d, mx + d
    d = FOLGA_DO_Y * (mx - mn)
    return mn - d, mx + d


@dataclass(eq=False)
class _Curva:
    """Uma linha que a segunda passada reduz: a posição ``i`` de ``valores`` está em ``x0 + i · passo`` (s ou Hz) e
    vale ``valores[i] · escala + deslocamento``; os fatores levam à unidade dos eixos (ms, kHz, kV)."""

    linha: Line2D
    eixo: Axes
    valores: np.ndarray
    piramide: Piramide | None
    x0: float
    passo: float
    fator_x: float = 1.0
    fator_y: float = 1.0
    escala: float = 1.0
    deslocamento: float = 0.0
    inicio: int = 0  # a amostra do canal em ``valores[0]`` (os marcadores contam dela)
    desenho_log: Desenho | None = None  # um espectro na frequência logarítmica (``envoltoria_log``)


_ESPECIAIS_DO_LATEX = {"%": r"\%", "&": r"\&", "#": r"\#", "^": r"\^{}"}


CANTOS_DA_LEGENDA = (
    ("upper right", 1.0, 1.0),
    ("upper left", 0.0, 1.0),
    ("lower right", 1.0, 0.0),
    ("lower left", 0.0, 0.0),
)
"""Os cantos da legenda automática, na ordem de preferência do empate."""


GRADE_DA_LEGENDA = (24, 16)


CAIXA_DA_LEGENDA = (0.42, 0.32)


_ESTILOS_DO_TRACO = {"solido": "-", "tracejado": "--", "pontilhado": ":", "traco_ponto": "-."}


_PONTAS_DA_SETA = {"cheia": "-|>", "aberta": "->", "dupla": "<|-|>", "circulo": "-", "nenhuma": "-"}


_MARCAS_DO_MARCADOR = {
    "circulo": "o",
    "quadrado": "s",
    "losango": "D",
    "triangulo": "^",
    "x": "x",
    "mais": "+",
    "estrela": "*",
}


PT_POR_PX = 0.75  # a espessura da tela (px a 96 dpi) na figura (pt)
