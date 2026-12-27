"""A figura (a F5.1; docs/gui-plan.md, 10.1): os modelos de página, a figura, os painéis e o estilo. Sem Qt e sem o
desenho (que é a F5.2, com o Matplotlib).

* **Os modelos de página** dão a largura (a da coluna da revista, a do texto do relatório, a do slide), a altura
  inicial e o estilo inicial; a altura é da figura e muda até o máximo do modelo.
* **A figura** é uma grade de painéis (até 6 × 6) numa página de um modelo, com o idioma dos números (o separador
  decimal: "1,5" em pt-BR, "1.5" em en), o estilo e os eixos compartilhados (o x de cada coluna, o y de cada linha).
* **O painel** ocupa uma ou mais células da grade, sem se sobrepor a outro. Ele é **ligado** a uma vista da Análise
  (o id: mudou a vista, a figura acompanha) ou **congelado** (a cópia da vista no momento: os traços com as receitas e
  as opções; os dados vêm das mesmas capturas, que não mudam). O rótulo é automático, (a), (b)… na ordem de leitura,
  a menos que o painel diga outro ("" tira o rótulo). Os limites vazios são os da vista.
* **O estilo** (:class:`Estilo`, a figura inteira): a família (as do aplicativo e as do Matplotlib: a STIX é a do
  tipo Times que as revistas pedem), os tamanhos em pt (os rótulos, os números, o rótulo do painel, a legenda), as
  espessuras em pt, as marcas para dentro ou para fora, a moldura inteira ou só os eixos e a grade. **Os modelos de
  estilo** (:class:`ModeloDeEstilo`, FG-02) são estilos com nome que o usuário salva da figura e aplica em outra; eles
  ficam nas preferências (valem em qualquer projeto), por :func:`estilo_para_dict` e :func:`estilo_de_dict`.
* **O que muda em cada painel** (F5.7, FG-04): o estilo de cada traço (:class:`EstiloDoTraco`, pelo id do traço da
  vista: a cor, a espessura, o tracejado, o marcador e o nome na legenda; o que fica ``None`` vem da vista e do
  estilo), o lugar da legenda (:data:`LEGENDAS`), os limites, o nome de cada eixo (o da grandeza: a unidade vem
  sempre atrás, com o prefixo) e o prefixo do SI de cada eixo (``None``: o automático). O y (os limites, o nome, o
  prefixo) vale no painel de um eixo y só (uma faixa); com várias faixas, cada uma tem o dela, automático.
* **O inset** (:class:`Inset`, F5.8, FG-03): a ampliação de um trecho do painel num canto dele, com as linhas de
  ligação. As anotações (texto, seta, região, cota) são da vista (``dados/anotacoes.py``), e a figura as desenha.
* **Os textos e a legenda** (docs/gui-melhorias.md, 5.4): o título do painel (no meio, além do rótulo à esquerda), o
  estilo de um texto só (``estilos_dos_textos``: o tamanho e o peso do rótulo, do título ou do nome de um eixo), a
  legenda com as colunas, a moldura, o fundo, a ordem e as entradas escondidas, e, na figura, a legenda única
  (embaixo, fora dos painéis).
* **O estúdio** (docs/plan-v1.5.md, 5): a página de qualquer tamanho, com o fundo, as margens e a sangria; os objetos
  livres (``objetos_da_pagina.py``: textos, formas, imagens…) e a ordem das camadas, uma só para os painéis e os objetos.

**No arquivo de projeto** (``dados/projeto.py``, a versão 5) a figura vai por :func:`para_dict` e volta por
:func:`de_dict`; a vista congelada é escrita e lida pelo próprio ``projeto.py`` (os dois parâmetros que ele passa),
que conhece o formato das vistas. O que não vale é recusado com a razão (:class:`FiguraInvalida`).
"""

from __future__ import annotations

import math
import string
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields, replace
from typing import TYPE_CHECKING, Any

from . import objetos_da_pagina as objs
from .objetos_da_pagina import Objeto
from .valores_da_figura import ESPESSURA_PT, TAMANHO_PT, FiguraInvalida, numeros, prender
from .valores_da_figura import booleano as _booleano
from .valores_da_figura import cor_em_hexa as _cor
from .valores_da_figura import no_intervalo as _no_intervalo

if TYPE_CHECKING:
    from .projeto import VistaSalva

IDIOMAS = {"pt-BR": ",", "en": "."}
"""O idioma dos números da figura e o separador decimal dele."""
FAMILIAS = ("STIX", "Inter", "DejaVu Sans")
"""As famílias de letra da figura: a STIX (do tipo Times) e a DejaVu vêm com o Matplotlib; a Inter, com o aplicativo."""
FAMILIAS_QUE_SAIRAM = {"IBM Plex Sans": "Inter"}
"""As famílias que o aplicativo deixou de embutir (VIS-08, v1.2) e a que as substitui ao abrir um projeto antigo."""
GRADE_MAXIMA = 6
ALTURA_MINIMA_MM = 20.0
LARGURA_MM = (5.0, 5000.0)
"""A largura de uma página de tamanho próprio (e a altura máxima dela)."""
UNIDADES_DA_PAGINA = {"mm": 1.0, "cm": 10.0, "pol": 25.4, "px": 25.4 / 96.0}
"""As unidades em que o tamanho da página se escreve, em mm (o pixel é o de 96 por polegada)."""
MARGEM_MM = (0.0, 500.0)
SANGRIA_MM = (0.0, 50.0)
TRACEJADOS = {"-": "contínuo", "--": "tracejado", ":": "pontilhado", "-.": "traço e ponto"}
ESCALAS = {"": "como na vista", "linear": "linear", "log": "logarítmica"}
NUMEROS = {
    "": "automático",
    "cientifico": "científico (×10ⁿ)",
    "engenharia": "de engenharia (k, M, m, µ)",
    "casas_0": "inteiros",
    "casas_1": "1 casa",
    "casas_2": "2 casas",
    "casas_3": "3 casas",
}
"""O formato dos números de um eixo."""
EIXOS_DE_CIMA = {"": "nenhum", "ordem_60": "a ordem harmônica (60 Hz)", "ordem_50": "a ordem harmônica (50 Hz)"}
"""O segundo eixo x, em cima, de um espectro: a mesma frequência em outra unidade."""
PALETAS = {
    "": "como na vista",
    "okabe_ito": "Okabe–Ito (segura para o daltonismo)",
    "tema": "a do aplicativo",
    "cinza": "tons de cinza e tracejados (impressão em preto e branco)",
    "viridis": "viridis",
}
"""As paletas dos traços, aplicadas à figura inteira (o estilo de um traço no painel ainda ganha delas)."""
OKABE_ITO = ("#0072b2", "#d55e00", "#009e73", "#cc79a7", "#e69f00", "#56b4e9", "#000000", "#f0e442")
"""A paleta de Okabe e Ito, na ordem que separa melhor os primeiros traços (o amarelo, fraco no branco, por último)."""
CINZAS = (("#000000", "-"), ("#555555", "--"), ("#000000", ":"), ("#888888", "-."), ("#333333", "--"), ("#777777", ":"))
"""A impressão em preto e branco: o tom e o tracejado de cada traço, os dois mudando (o tom sozinho não basta)."""
DO_APLICATIVO = ("#0284c7", "#d97706", "#be123c", "#3730a3", "#047857", "#c026d3")
"""As cores dos traços do tema claro (``tema/tokens.py``, ``CLARO.tracos``), copiadas: a camada de dados não importa
o tema (``tests/test_arquitetura.py``); ``tests/dados/test_gui_estilo_da_figura.py`` confere que são as mesmas."""


def cor_da_paleta(paleta: str, k: int, n: int) -> tuple[str, str | None] | None:
    """A cor (e, na de cinza, o tracejado) do traço ``k`` de ``n`` num painel; ``None`` na paleta "como na vista"."""
    if not paleta:
        return None
    if paleta == "okabe_ito":
        return OKABE_ITO[k % len(OKABE_ITO)], None
    if paleta == "cinza":
        return CINZAS[k % len(CINZAS)]
    if paleta == "tema":
        return DO_APLICATIVO[k % len(DO_APLICATIVO)], None
    # viridis: amostrada de ponta a ponta (sem o amarelo do fim, fraco no branco)
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    return to_hex(colormaps["viridis"](0.85 * k / max(n - 1, 1))), None


"""Os tracejados de um traço (o código do Matplotlib e o nome)."""
MARCADORES = {
    "": "nenhum",
    "o": "círculo",
    "s": "quadrado",
    "^": "triângulo",
    "v": "triângulo para baixo",
    "D": "losango",
    "x": "xis",
    "+": "cruz",
}
"""Os marcadores de um traço: espaçados na linha (uns dez por eixo), para distinguir os traços sem a cor."""
LEGENDAS = {
    "melhor": "automática",
    "sup_dir": "em cima, à direita",
    "sup_esq": "em cima, à esquerda",
    "inf_dir": "embaixo, à direita",
    "inf_esq": "embaixo, à esquerda",
    "fora_dir": "fora, à direita",
    "fora_acima": "fora, em cima",
    "nenhuma": "sem legenda",
    "livre": "onde foi arrastada",
}
"""Onde a legenda de um painel fica. A automática aparece com mais de um traço no eixo, onde atrapalha menos; um
canto escolhido a mostra mesmo com um traço só."""
PREFIXOS = (-12, -9, -6, -3, 0, 3, 6, 9)
"""Os expoentes dos prefixos do SI que um eixo pode fixar (p a G)."""
DESLOCAVEIS = ("rotulo", "nome_x", "nome_y")
TEXTOS_COM_ESTILO = {"rotulo": "o rótulo", "titulo": "o título", "nome_x": "o nome do x", "nome_y": "o nome do y"}
"""Os textos do painel que têm o estilo próprio (o tamanho e o peso por cima do estilo da figura)."""
PESOS = {"": "o da figura", "normal": "normal", "negrito": "negrito"}
MOLDURAS = {"": "a do estilo", "sim": "com moldura", "nao": "sem moldura"}
COLUNAS_DA_LEGENDA = 6
VAO_MM = (0.0, 40.0)
MARGENS_DA_PRANCHETA_MM = (14.0, 4.0, 6.0, 11.0)
"""Na composição livre, a caixa de um painel sem caixa própria: a célula dele menos o lugar dos números e dos nomes
(à esquerda, à direita, em cima e embaixo, em mm)."""
CAIXA_MINIMA = 0.03
"""O menor lado da caixa de um painel na prancheta (fração da página)."""
"""O vão entre os painéis da grade, em mm."""
"""Os textos do painel que o mouse arrasta (o deslocamento fica em pt, em ``Painel.deslocamentos``)."""
CANTOS = {
    "sup_dir": "em cima, à direita",
    "sup_esq": "em cima, à esquerda",
    "inf_dir": "embaixo, à direita",
    "inf_esq": "embaixo, à esquerda",
}
"""Os cantos do painel em que o inset fica."""
TAMANHO_DO_INSET = (0.2, 0.7)
"""O lado do inset, em fração do eixo."""


@dataclass(frozen=True)
class Estilo:
    """As letras e as linhas da figura (em pt)."""

    familia: str = "STIX"
    texto_pt: float = 8.0  # os rótulos dos eixos e os textos das anotações
    marcas_pt: float = 7.0  # os números das marcas
    rotulo_do_painel_pt: float = 9.0  # o (a), (b)…
    linha_pt: float = 0.8  # os traços
    eixo_pt: float = 0.5  # a moldura e as marcas
    legenda_pt: float = 8.0  # os nomes na legenda
    marcas_para_dentro: bool = True
    moldura: bool = True  # os quatro lados (as marcas em cima e à direita também); ou só os eixos
    grade: bool = False  # as linhas da grade nas marcas principais
    grade_secundaria: bool = False  # e nas menores, tracejadas (a grade de leitura da vista: v1.1)
    paleta: str = ""  # PALETAS: as cores dos traços da figura inteira ("": as da vista)
    marcas_menores: bool = False  # as marcas menores, entre as com número
    latex: bool = False  # o texto composto pelo LaTeX instalado (o usetex), e não pelo mathtext

    def __post_init__(self):
        if self.paleta not in PALETAS:
            raise FiguraInvalida(f"paleta desconhecida: {self.paleta!r} (use {', '.join(p for p in PALETAS if p)})")
        if self.familia not in FAMILIAS:
            raise FiguraInvalida(f"família de letra desconhecida: {self.familia!r} (use {', '.join(FAMILIAS)})")
        for nome in ("texto_pt", "marcas_pt", "rotulo_do_painel_pt", "legenda_pt"):
            object.__setattr__(self, nome, _no_intervalo(getattr(self, nome), TAMANHO_PT, f"o tamanho {nome}"))
        for nome in ("linha_pt", "eixo_pt"):
            object.__setattr__(self, nome, _no_intervalo(getattr(self, nome), ESPESSURA_PT, f"a espessura {nome}"))
        for nome in ("marcas_para_dentro", "moldura", "grade", "grade_secundaria", "marcas_menores", "latex"):
            _booleano(getattr(self, nome), f"o estilo: {nome}")


@dataclass(frozen=True)
class ModeloDeEstilo:
    """Um estilo com nome, salvo pelo usuário (FG-02): aplicado, ele troca o estilo da figura inteira."""

    nome: str
    estilo: Estilo

    def __post_init__(self):
        if not isinstance(self.nome, str) or not self.nome.strip():
            raise FiguraInvalida("um modelo de estilo sem nome")
        object.__setattr__(self, "nome", self.nome.strip())


@dataclass(frozen=True)
class EstiloDoTraco:
    """O estilo de um traço num painel (``None``: o da vista; a espessura, a do estilo da figura)."""

    cor: str | None = None  # #rrggbb
    espessura_pt: float | None = None
    tracejado: str | None = None  # TRACEJADOS
    marcador: str = ""  # MARCADORES
    nome: str | None = None  # o nome na legenda
    preencher: bool | None = None  # a área até o zero (no espectro, até a borda de baixo)

    def __post_init__(self):
        if self.preencher is not None:
            _booleano(self.preencher, "o preenchimento do traço")
        if self.cor is not None:
            object.__setattr__(self, "cor", _cor(self.cor, "o traço"))
        if self.espessura_pt is not None:
            object.__setattr__(
                self, "espessura_pt", _no_intervalo(self.espessura_pt, ESPESSURA_PT, "a espessura do traço")
            )
        if self.tracejado is not None and self.tracejado not in TRACEJADOS:
            raise FiguraInvalida(f"tracejado desconhecido: {self.tracejado!r} (use {', '.join(TRACEJADOS)})")
        if self.marcador not in MARCADORES:
            raise FiguraInvalida(
                f"marcador desconhecido: {self.marcador!r} (use {', '.join(filter(None, MARCADORES))})"
            )
        if self.nome is not None and not isinstance(self.nome, str):
            raise FiguraInvalida(f"o nome do traço é inválido: {self.nome!r}")

    @property
    def vazio(self) -> bool:
        return self == EstiloDoTraco()


@dataclass(frozen=True)
class Inset:
    """A ampliação de um trecho do painel (F5.8): ``limites_x`` (s ou Hz) e ``limites_y`` (``None``: os extremos do
    trecho, com folga), num ``canto`` do eixo, com ``tamanho`` de lado (a fração do eixo); ``faixa``: o eixo da vista
    de tempo com várias faixas (a posição, de cima para baixo); ``ligacoes``: o retângulo no trecho e as linhas que o
    ligam ao inset."""

    limites_x: tuple[float, float]
    limites_y: tuple[float, float] | None = None
    canto: str = "sup_dir"
    tamanho: float = 0.4
    faixa: int = 0
    ligacoes: bool = True
    livre: tuple[float, float, float, float] | None = None  # (x0, y0, largura, altura) no eixo: o arrastado

    def __post_init__(self):
        object.__setattr__(self, "limites_x", _limites(self.limites_x, "o inset: limites_x"))
        if self.livre is not None:
            try:
                x0, y0, w, h = (float(v) for v in self.livre)
            except (TypeError, ValueError):
                raise FiguraInvalida(f"o inset: posição inválida {self.livre!r}") from None
            if not (0.05 <= w <= 1.0 and 0.05 <= h <= 1.0 and -0.5 <= x0 <= 1.0 and -0.5 <= y0 <= 1.0):
                raise FiguraInvalida(f"o inset: posição fora do eixo {self.livre!r}")
            object.__setattr__(self, "livre", (x0, y0, w, h))
        if self.limites_y is not None:
            object.__setattr__(self, "limites_y", _limites(self.limites_y, "o inset: limites_y"))
        if self.canto not in CANTOS:
            raise FiguraInvalida(f"o inset: canto desconhecido {self.canto!r} (use {', '.join(CANTOS)})")
        object.__setattr__(self, "tamanho", _no_intervalo(self.tamanho, TAMANHO_DO_INSET, "o tamanho do inset"))
        if isinstance(self.faixa, bool) or not isinstance(self.faixa, int) or self.faixa < 0:
            raise FiguraInvalida(f"o inset: faixa inválida {self.faixa!r}")
        _booleano(self.ligacoes, "o inset: ligacoes")

    @property
    def posicao(self) -> tuple[float, float, float, float]:
        """``(x0, y0, largura, altura)`` em fração do eixo, com uma margem de 4 % (ou onde ele foi arrastado)."""
        if self.livre is not None:
            return self.livre
        lado, margem = self.tamanho, 0.04
        x0 = 1.0 - margem - lado if self.canto.endswith("dir") else margem
        y0 = 1.0 - margem - lado if self.canto.startswith("sup") else margem
        return (x0, y0, lado, lado)


def _limites(limites, o_que: str) -> tuple[float, float]:
    if (
        not isinstance(limites, (tuple, list))
        or len(limites) != 2
        or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in limites)
        or not limites[0] < limites[1]
    ):
        raise FiguraInvalida(f"{o_que} inválidos: {limites!r} (o primeiro menor que o segundo)")
    return (float(limites[0]), float(limites[1]))


@dataclass(frozen=True)
class ModeloDePagina:
    """Uma página: a largura da figura nela, a altura inicial e a máxima, e o estilo inicial."""

    id: str
    nome: str
    largura_mm: float
    altura_mm: float
    altura_maxima_mm: float
    estilo: Estilo = field(default_factory=Estilo)
    livre: bool = False  # a figura nasce na composição livre (as folhas e os pôsteres), e não na grade


_SERIFA = Estilo()
_RELATORIO = Estilo(texto_pt=10.0, marcas_pt=9.0, rotulo_do_painel_pt=11.0, linha_pt=1.0, eixo_pt=0.6, legenda_pt=10.0)
_SLIDE = Estilo(
    "Inter", texto_pt=16.0, marcas_pt=14.0, rotulo_do_painel_pt=18.0, linha_pt=2.0, eixo_pt=1.0, legenda_pt=16.0
)
_POSTER = Estilo(
    "Inter", texto_pt=28.0, marcas_pt=24.0, rotulo_do_painel_pt=32.0, linha_pt=3.0, eixo_pt=1.5, legenda_pt=28.0
)


def _letras(texto_pt: float) -> Estilo:
    """O estilo de uma folha: as letras e as linhas na proporção do tamanho em que ela se lê."""
    return Estilo(
        "Inter",
        texto_pt=texto_pt,
        marcas_pt=round(texto_pt * 0.86, 1),
        rotulo_do_painel_pt=round(texto_pt * 1.15, 1),
        linha_pt=round(texto_pt * 0.11, 2),
        eixo_pt=round(texto_pt * 0.055, 2),
        legenda_pt=texto_pt,
    )


MODELOS_DE_ANTES = ("ieee_1", "ieee_2", "elsevier_1", "elsevier_15", "elsevier_2", "fapesp", "slide", "poster")
"""Os que as versões até a 1.4 conhecem (:func:`usa_o_estudio`)."""
MODELOS: tuple[ModeloDePagina, ...] = (
    ModeloDePagina("ieee_1", "IEEE, 1 coluna", 88.0, 66.0, 230.0, _SERIFA),
    ModeloDePagina("ieee_2", "IEEE, 2 colunas", 181.0, 90.0, 230.0, _SERIFA),
    ModeloDePagina("elsevier_1", "Elsevier, 1 coluna", 90.0, 68.0, 240.0, _SERIFA),
    ModeloDePagina("elsevier_15", "Elsevier, 1,5 coluna", 140.0, 90.0, 240.0, _SERIFA),
    ModeloDePagina("elsevier_2", "Elsevier, 2 colunas", 190.0, 100.0, 240.0, _SERIFA),
    ModeloDePagina("fapesp", "Relatório FAPESP (A4, margens da ABNT)", 160.0, 100.0, 247.0, _RELATORIO),
    ModeloDePagina("slide", "Slide 16:9", 254.0, 142.875, 142.875, _SLIDE),
    ModeloDePagina("poster", "Pôster A0", 841.0, 500.0, 1189.0, _POSTER),
    ModeloDePagina("a4", "Folha A4", 210.0, 297.0, 297.0, _letras(11.0), True),
    ModeloDePagina("a3", "Folha A3", 297.0, 420.0, 420.0, _letras(14.0), True),
    ModeloDePagina("a2", "Folha A2", 420.0, 594.0, 594.0, _letras(18.0), True),
    ModeloDePagina("a1", "Folha A1", 594.0, 841.0, 841.0, _letras(24.0), True),
    ModeloDePagina("a0", "Folha A0", 841.0, 1189.0, 1189.0, _letras(32.0), True),
    ModeloDePagina("banner", "Banner 90 × 120 cm", 900.0, 1200.0, 1200.0, _letras(34.0), True),
)
"""Os modelos de página (docs/gui-plan.md, 10.1). O relatório usa a largura do texto (A4 menos 3 + 2 cm de margem)."""


def modelo(id: str) -> ModeloDePagina:
    for m in MODELOS:
        if m.id == id:
            return m
    raise FiguraInvalida(f"modelo de página desconhecido: {id!r} (use {', '.join(m.id for m in MODELOS)})")


@dataclass(frozen=True)
class Painel:
    """Um painel da grade: a célula de cima e da esquerda (``linha``, ``coluna``, a partir de 0) e quantas ocupa;
    ``vista``, o id da vista ligada; ``congelado``, a cópia da vista no momento (então ``vista`` só diz de onde
    veio); ``rotulo``, ``None`` para o automático; ``limites_x`` e ``limites_y``, ``None`` para os da vista;
    ``tracos``, o estilo de cada traço que muda (pelo id do traço); ``legenda`` (:data:`LEGENDAS`); ``nome_x`` e
    ``nome_y``, o nome da grandeza de cada eixo (``None``: o automático; ``""``: sem rótulo); ``prefixo_x`` e
    ``prefixo_y``, o expoente do prefixo do SI (``None``: o automático); ``inset``, a ampliação (F5.8)."""

    id: str
    linha: int = 0
    coluna: int = 0
    linhas: int = 1
    colunas: int = 1
    vista: str | None = None
    congelado: VistaSalva | None = None
    rotulo: str | None = None
    limites_x: tuple[float, float] | None = None
    limites_y: tuple[float, float] | None = None
    tracos: tuple[tuple[str, EstiloDoTraco], ...] = ()
    legenda: str = "melhor"
    nome_x: str | None = None
    nome_y: str | None = None
    prefixo_x: int | None = None
    prefixo_y: int | None = None
    inset: Inset | None = None
    escala_x: str = ""  # ESCALAS: "" (como na vista), "linear" ou "log" (o espectro)
    escala_y: str = ""  # "" (linear) ou "log" (o espectro)
    numeros_y: str = ""  # NUMEROS: o formato dos números do y
    eixo_de_cima: str = ""  # EIXOS_DE_CIMA: um segundo x em cima (a ordem harmônica, no espectro)
    legenda_xy: tuple[float, float] | None = None  # o centro da legenda "livre", em fração do eixo
    deslocamentos: tuple[tuple[str, float, float], ...] = ()  # DESLOCAVEIS: (o texto, dx, dy) em pt
    titulo: str = ""  # o título no meio, em cima (o rótulo fica à esquerda)
    estilos_dos_textos: tuple[tuple[str, float, str], ...] = ()  # (TEXTOS_COM_ESTILO, o tamanho em pt ou 0, PESOS)
    legenda_colunas: int = 0  # 0: a automática
    legenda_moldura: str = ""  # MOLDURAS
    legenda_fundo: str = ""  # #rrggbb ("" : o branco translúcido de sempre)
    legenda_ordem: tuple[str, ...] = ()  # os ids dos traços na ordem da legenda (os outros, depois)
    legenda_escondidas: tuple[str, ...] = ()  # os ids dos traços fora da legenda
    imagem: str = ""  # o painel de imagem: o arquivo (a foto da bancada, o esquema), sem vista
    caixa: tuple[float, float, float, float] | None = None  # na composição livre: (x, y, largura, altura) da área
    # dos dados, em fração da página, o y de cima para baixo (None: a da célula)
    travado: bool = False  # na página livre: não se move nem muda de tamanho
    oculto: bool = False  # não aparece, nem na exportação
    grupo: str = ""  # os itens de mesmo grupo se escolhem e andam juntos

    def __post_init__(self):
        """Confere e normaliza, nesta ordem: o conteúdo (o id, o título, a imagem, a caixa), os estilos dos textos, a
        legenda, os deslocamentos, os eixos e a posição na grade, e os traços com os nomes e os prefixos."""
        self._conferir_o_conteudo()
        self._normalizar_os_estilos_dos_textos()
        self._conferir_a_legenda()
        self._normalizar_os_deslocamentos()
        self._conferir_os_eixos()
        self._conferir_os_tracos_e_os_nomes()

    def _conferir_o_conteudo(self) -> None:
        if not self.id:
            raise FiguraInvalida("um painel sem id")
        if not isinstance(self.titulo, str):
            raise FiguraInvalida(f"o painel {self.id}: título inválido {self.titulo!r}")
        _booleano(self.travado, f"o painel {self.id}: travado")
        _booleano(self.oculto, f"o painel {self.id}: oculto")
        if not isinstance(self.grupo, str):
            raise FiguraInvalida(f"o painel {self.id}: grupo inválido {self.grupo!r}")
        if not isinstance(self.imagem, str):
            raise FiguraInvalida(f"o painel {self.id}: a imagem é o caminho de um arquivo: {self.imagem!r}")
        if self.imagem and (self.vista is not None or self.congelado is not None):
            raise FiguraInvalida(f"o painel {self.id} tem uma imagem e uma vista: é um ou o outro")
        if self.caixa is not None:
            try:
                x, y, largura, altura = (float(v) for v in self.caixa)
            except (TypeError, ValueError):
                raise FiguraInvalida(f"o painel {self.id}: a caixa são 4 números: {self.caixa!r}") from None
            if not (
                -0.5 <= x <= 1.0
                and -0.5 <= y <= 1.0
                and CAIXA_MINIMA <= largura <= 1.5
                and CAIXA_MINIMA <= altura <= 1.5
            ):
                raise FiguraInvalida(f"o painel {self.id}: a caixa sai da página: {self.caixa!r}")
            object.__setattr__(self, "caixa", (x, y, largura, altura))

    def _normalizar_os_estilos_dos_textos(self) -> None:
        estilos = {}
        for item in self.estilos_dos_textos:
            try:
                nome, tamanho, peso = item
                tamanho = float(tamanho)
            except (TypeError, ValueError):
                raise FiguraInvalida(f"o painel {self.id}: estilo de texto inválido {item!r}") from None
            if (
                nome not in TEXTOS_COM_ESTILO
                or peso not in PESOS
                or not (tamanho == 0 or TAMANHO_PT[0] <= tamanho <= TAMANHO_PT[1])
            ):
                raise FiguraInvalida(
                    f"o painel {self.id}: estilo de texto inválido {item!r} (o tamanho de 4 a 400 pt, ou 0)"
                )
            if tamanho or peso:
                estilos[nome] = (round(tamanho, 2), peso)
        object.__setattr__(
            self, "estilos_dos_textos", tuple((n, *estilos[n]) for n in TEXTOS_COM_ESTILO if n in estilos)
        )

    def _conferir_a_legenda(self) -> None:
        if (
            isinstance(self.legenda_colunas, bool)
            or not isinstance(self.legenda_colunas, int)
            or not 0 <= self.legenda_colunas <= COLUNAS_DA_LEGENDA
        ):
            raise FiguraInvalida(f"o painel {self.id}: as colunas da legenda vão de 0 a {COLUNAS_DA_LEGENDA}")
        if self.legenda_moldura not in MOLDURAS:
            raise FiguraInvalida(f"o painel {self.id}: moldura da legenda desconhecida {self.legenda_moldura!r}")
        if self.legenda_fundo:
            object.__setattr__(
                self, "legenda_fundo", _cor(self.legenda_fundo, f"o painel {self.id}: o fundo da legenda")
            )
        for nome in ("legenda_ordem", "legenda_escondidas"):
            ids = tuple(getattr(self, nome))
            if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
                raise FiguraInvalida(f"o painel {self.id}: {nome.replace('_', ' ')} inválida")
            object.__setattr__(self, nome, ids)
        if self.legenda_xy is not None:
            try:
                fx, fy = (float(v) for v in self.legenda_xy)
            except (TypeError, ValueError):
                raise FiguraInvalida(f"o painel {self.id}: posição da legenda inválida {self.legenda_xy!r}") from None
            object.__setattr__(self, "legenda_xy", (min(max(fx, -1.0), 2.0), min(max(fy, -1.0), 2.0)))

    def _normalizar_os_deslocamentos(self) -> None:
        deslocamentos = {}
        for item in self.deslocamentos:
            try:
                nome, dx, dy = item
                dx, dy = float(dx), float(dy)
            except (TypeError, ValueError):
                raise FiguraInvalida(f"o painel {self.id}: deslocamento inválido {item!r}") from None
            if nome not in DESLOCAVEIS or not (abs(dx) <= 500 and abs(dy) <= 500):
                raise FiguraInvalida(f"o painel {self.id}: deslocamento inválido {item!r}")
            if dx or dy:
                deslocamentos[nome] = (round(dx, 2), round(dy, 2))
        object.__setattr__(
            self, "deslocamentos", tuple((n, *deslocamentos[n]) for n in DESLOCAVEIS if n in deslocamentos)
        )

    def _conferir_os_eixos(self) -> None:
        for nome, opcoes in (
            ("escala_x", ESCALAS),
            ("escala_y", ESCALAS),
            ("numeros_y", NUMEROS),
            ("eixo_de_cima", EIXOS_DE_CIMA),
        ):
            if getattr(self, nome) not in opcoes:
                raise FiguraInvalida(
                    f"o painel {self.id}: {nome} desconhecido {getattr(self, nome)!r} (use "
                    f"{', '.join(o for o in opcoes if o)})"
                )
        for nome, minimo in (("linha", 0), ("coluna", 0), ("linhas", 1), ("colunas", 1)):
            valor = getattr(self, nome)
            if isinstance(valor, bool) or not isinstance(valor, int) or valor < minimo:
                raise FiguraInvalida(f"o painel {self.id}: {nome} inválido: {valor!r}")
        for nome in ("limites_x", "limites_y"):
            if getattr(self, nome) is not None:
                object.__setattr__(self, nome, _limites(getattr(self, nome), f"o painel {self.id}: {nome}"))

    def _conferir_os_tracos_e_os_nomes(self) -> None:
        ids = [id_ for id_, _e in self.tracos]
        if len(set(ids)) != len(ids) or not all(isinstance(e, EstiloDoTraco) for _i, e in self.tracos):
            raise FiguraInvalida(f"o painel {self.id}: os estilos dos traços são inválidos")
        object.__setattr__(self, "tracos", tuple((i, e) for i, e in self.tracos if not e.vazio))
        if self.legenda not in LEGENDAS:
            raise FiguraInvalida(
                f"o painel {self.id}: legenda desconhecida {self.legenda!r} (use {', '.join(LEGENDAS)})"
            )
        for nome in ("nome_x", "nome_y", "rotulo"):
            if getattr(self, nome) is not None and not isinstance(getattr(self, nome), str):
                raise FiguraInvalida(f"o painel {self.id}: {nome} inválido: {getattr(self, nome)!r}")
        for nome in ("prefixo_x", "prefixo_y"):
            valor = getattr(self, nome)
            if valor is not None and (isinstance(valor, bool) or valor not in PREFIXOS):
                raise FiguraInvalida(
                    f"o painel {self.id}: {nome} inválido: {valor!r} (use um de {', '.join(map(str, PREFIXOS))})"
                )

    def estilo_do_traco(self, id_do_traco: str) -> EstiloDoTraco:
        return next((e for i, e in self.tracos if i == id_do_traco), EstiloDoTraco())

    def com_estilo_do_traco(self, id_do_traco: str, estilo: EstiloDoTraco) -> Painel:
        """O painel com ``estilo`` no traço (um estilo vazio volta o traço ao da vista)."""
        tracos = tuple((i, e) for i, e in self.tracos if i != id_do_traco)
        return replace(self, tracos=tracos + (((id_do_traco, estilo),) if not estilo.vazio else ()))

    def estilo_do_texto(self, nome: str) -> tuple[float, str]:
        """O tamanho (0: o da figura) e o peso ("": o da figura) do texto ``nome`` (:data:`TEXTOS_COM_ESTILO`)."""
        return next(((t, p) for n, t, p in self.estilos_dos_textos if n == nome), (0.0, ""))

    def com_estilo_do_texto(self, nome: str, tamanho: float, peso: str) -> Painel:
        outros = tuple(e for e in self.estilos_dos_textos if e[0] != nome)
        return replace(self, estilos_dos_textos=outros + ((nome, tamanho, peso),))

    @property
    def celulas(self) -> set[tuple[int, int]]:
        return {
            (i, j)
            for i in range(self.linha, self.linha + self.linhas)
            for j in range(self.coluna, self.coluna + self.colunas)
        }

    @property
    def vazio(self) -> bool:
        return self.vista is None and self.congelado is None


@dataclass(frozen=True)
class ExportacaoMantida:
    """A figura ligada a um arquivo ("Manter exportada"): o PDF que o LaTeX do artigo inclui, por exemplo, gravado de
    novo, sozinho, a cada mudança da figura (ou da vista ligada a ela). As opções são as da exportação."""

    caminho: str
    formato: str = "pdf"
    dpi: float = 600.0
    texto_editavel: bool = True
    rasterizar_curvas: bool = False

    def __post_init__(self):
        if not isinstance(self.caminho, str) or not self.caminho.strip():
            raise FiguraInvalida("a exportação mantida precisa de um caminho")
        if not isinstance(self.formato, str) or not isinstance(self.dpi, int | float) or self.dpi <= 0:
            raise FiguraInvalida("o formato ou o dpi da exportação mantida é inválido")
        for nome in ("texto_editavel", "rasterizar_curvas"):
            if not isinstance(getattr(self, nome), bool):
                raise FiguraInvalida(f"o campo {nome} da exportação mantida é sim ou não")


@dataclass(frozen=True)
class Figura:
    """Uma figura do projeto (o módulo diz o que é cada parte)."""

    id: str
    nome: str
    modelo: str = "ieee_1"
    altura_mm: float = None  # pyright: ignore[reportAssignmentType]  # sem ela, a do modelo (_aplicar_a_pagina)
    linhas: int = 1
    colunas: int = 1
    paineis: tuple[Painel, ...] = ()
    idioma: str = "pt-BR"
    estilo: Estilo = None  # pyright: ignore[reportAssignmentType]  # sem ele, o do modelo (_aplicar_a_pagina)
    eixos_x_compartilhados: bool = False  # na mesma coluna
    eixos_y_compartilhados: bool = False  # na mesma linha
    mantida: ExportacaoMantida | None = None  # o arquivo exportado de novo a cada mudança
    pesos_das_linhas: tuple[float, ...] = ()  # a altura relativa de cada linha da grade (vazio: iguais)
    pesos_das_colunas: tuple[float, ...] = ()  # a largura relativa de cada coluna
    legenda_unica: bool = False  # uma legenda para a figura inteira, embaixo, fora dos painéis
    objetos: tuple[Objeto, ...] = ()  # os objetos livres (``objetos_da_pagina.py``)
    vao_mm: float | None = None  # o vão entre os painéis (None: o padrão, ~2 % da página)
    livre: bool = False  # a composição livre (a prancheta): cada painel na caixa dele
    ordem: tuple[str, ...] = ()  # os painéis e os objetos, do fundo para a frente (vazio: os painéis, e os objetos)
    largura_propria_mm: float | None = None  # None: a do modelo de página
    fundo: str = ""  # a cor da página (vazia: branca)
    imagem_de_fundo: str = ""  # o arquivo de uma imagem que cobre a página
    margens_mm: tuple[float, float, float, float] | tuple[()] = ()  # as guias: esquerda, cima, direita, baixo
    sangria_mm: float = 0.0  # quanto o fundo passa da página, para o corte da gráfica
    unidade: str = "mm"  # UNIDADES_DA_PAGINA: a dos campos de tamanho

    def __post_init__(self):
        """Confere e normaliza, nesta ordem: os pesos da grade, o id, as opções, o nome, a página (a altura e o
        estilo), o idioma, a grade e os painéis nela."""
        self._normalizar_os_pesos()
        if not self.id:
            raise FiguraInvalida("uma figura sem id")
        self._conferir_as_opcoes()
        if not self.nome.strip():
            raise FiguraInvalida("uma figura sem nome")
        self._aplicar_a_pagina()
        if self.idioma not in IDIOMAS:
            raise FiguraInvalida(f"idioma desconhecido: {self.idioma!r} (use {', '.join(IDIOMAS)})")
        self._conferir_a_grade()
        self._conferir_os_paineis()
        self._conferir_os_objetos()

    def _normalizar_os_pesos(self) -> None:
        """Os pesos de cada linha e coluna da grade: vazios (o padrão) se a grade mudou ou se são todos iguais."""
        for nome, n in (("pesos_das_linhas", self.linhas), ("pesos_das_colunas", self.colunas)):
            pesos = getattr(self, nome)
            try:
                pesos = tuple(float(p) for p in pesos)
            except (TypeError, ValueError):
                raise FiguraInvalida(f"os {nome.replace('_', ' ')} da figura são números") from None
            if len(pesos) != n or all(abs(p - 1.0) < 1e-9 for p in pesos):
                pesos = ()  # a grade mudou, ou os pesos são iguais: o padrão
            elif not all(0.1 <= p <= 10.0 for p in pesos):
                raise FiguraInvalida(f"os {nome.replace('_', ' ')} vão de 0,1 a 10: {pesos!r}")
            object.__setattr__(self, nome, pesos)

    def _conferir_as_opcoes(self) -> None:
        _booleano(self.legenda_unica, "a legenda única da figura")
        _booleano(self.livre, "a composição livre da figura")
        if self.vao_mm is not None:
            object.__setattr__(
                self, "vao_mm", _no_intervalo(self.vao_mm, VAO_MM, f"o vão da figura {self.nome!r} (mm)")
            )
        if self.mantida is not None and not isinstance(self.mantida, ExportacaoMantida):
            raise FiguraInvalida(f"a exportação mantida da figura {self.nome!r} é inválida")

    def _aplicar_a_pagina(self) -> None:
        """A altura (a do modelo, se não houver) dentro dos limites da página, e o estilo do modelo, se não houver."""
        pagina = modelo(self.modelo)
        if self.largura_propria_mm is not None:
            largura = _no_intervalo(self.largura_propria_mm, LARGURA_MM, f"a largura da figura {self.nome!r} (mm)")
            object.__setattr__(self, "largura_propria_mm", None if largura == pagina.largura_mm else largura)
        if self.altura_mm is None:
            object.__setattr__(self, "altura_mm", pagina.altura_mm)
        limites = (self.altura_minima_mm, self.altura_maxima_mm)
        object.__setattr__(
            self, "altura_mm", _no_intervalo(self.altura_mm, limites, f"a altura da figura {self.nome!r} (mm)")
        )
        if self.fundo:
            object.__setattr__(self, "fundo", _cor(self.fundo, "o fundo da página"))
        if self.fundo == "#ffffff":
            object.__setattr__(self, "fundo", "")
        if not isinstance(self.imagem_de_fundo, str):
            raise FiguraInvalida(f"a imagem de fundo é o caminho de um arquivo: {self.imagem_de_fundo!r}")
        if self.margens_mm:
            margens = numeros(self.margens_mm, 4, "as margens da página")
            for m in margens:
                _no_intervalo(m, MARGEM_MM, "uma margem da página (mm)")
            object.__setattr__(self, "margens_mm", margens if any(margens) else ())
        object.__setattr__(self, "sangria_mm", _no_intervalo(self.sangria_mm, SANGRIA_MM, "a sangria (mm)"))
        if self.unidade not in UNIDADES_DA_PAGINA:
            raise FiguraInvalida(f"unidade desconhecida: {self.unidade!r} (use {', '.join(UNIDADES_DA_PAGINA)})")
        if self.estilo is None:
            object.__setattr__(self, "estilo", pagina.estilo)

    def _conferir_a_grade(self) -> None:
        for nome in ("linhas", "colunas"):
            valor = getattr(self, nome)
            if isinstance(valor, bool) or not isinstance(valor, int) or not 1 <= valor <= GRADE_MAXIMA:
                raise FiguraInvalida(f"a grade da figura {self.nome!r}: {nome} fora de 1 a {GRADE_MAXIMA}: {valor!r}")

    def _conferir_os_paineis(self) -> None:
        """Os painéis com ids únicos, dentro da grade e sem se sobrepor."""
        ocupadas: dict[tuple[int, int], str] = {}
        ids = set()
        for p in self.paineis:
            if p.id in ids:
                raise FiguraInvalida(f"dois painéis com o id {p.id!r} na figura {self.nome!r}")
            ids.add(p.id)
            if p.linha + p.linhas > self.linhas or p.coluna + p.colunas > self.colunas:
                raise FiguraInvalida(
                    f"o painel {p.id} sai da grade {self.linhas} × {self.colunas} da figura {self.nome!r}"
                )
            for celula in p.celulas:
                if celula in ocupadas:
                    raise FiguraInvalida(f"os painéis {ocupadas[celula]} e {p.id} se sobrepõem na figura {self.nome!r}")
                ocupadas[celula] = p.id

    def _conferir_os_objetos(self) -> None:
        """Os objetos com ids que não se repetem (nem o de um painel), e a ordem só com o que existe."""
        ids = {p.id for p in self.paineis}
        for o in self.objetos:
            if not isinstance(o, Objeto):
                raise FiguraInvalida(f"um objeto da figura {self.nome!r} é inválido: {o!r}")
            if o.id in ids:
                raise FiguraInvalida(f"dois itens com o id {o.id!r} na figura {self.nome!r}")
            ids.add(o.id)
        object.__setattr__(self, "objetos", tuple(self.objetos))
        de_sempre = [p.id for p in self.paineis] + [o.id for o in self.objetos]
        if not all(isinstance(i, str) for i in self.ordem):
            raise FiguraInvalida(f"a ordem das camadas da figura {self.nome!r} é inválida")
        ordem = [i for i in dict.fromkeys(self.ordem) if i in ids]
        ordem += [i for i in de_sempre if i not in ordem]
        object.__setattr__(self, "ordem", () if ordem == de_sempre else tuple(ordem))

    def em_camadas(self) -> tuple[str, ...]:
        """Os ids dos painéis e dos objetos, do fundo para a frente."""
        return self.ordem or tuple(p.id for p in self.paineis) + tuple(o.id for o in self.objetos)

    def item(self, id_: str) -> Painel | Objeto | None:
        """O painel ou o objeto ``id_``."""
        for grupo in (self.paineis, self.objetos):
            for item in grupo:
                if item.id == id_:
                    return item
        return None

    @property
    def pagina(self) -> ModeloDePagina:
        return modelo(self.modelo)

    @property
    def largura_mm(self) -> float:
        return self.pagina.largura_mm if self.largura_propria_mm is None else self.largura_propria_mm

    @property
    def altura_minima_mm(self) -> float:
        return ALTURA_MINIMA_MM if self.largura_propria_mm is None else LARGURA_MM[0]

    @property
    def altura_maxima_mm(self) -> float:
        """A do modelo de página; numa página de largura própria, a de :data:`LARGURA_MM`."""
        return self.pagina.altura_maxima_mm if self.largura_propria_mm is None else LARGURA_MM[1]

    @property
    def separador_decimal(self) -> str:
        return IDIOMAS[self.idioma]

    def em_ordem(self) -> tuple[Painel, ...]:
        """Os painéis na ordem de leitura: por linha, e na linha, por coluna."""
        return tuple(sorted(self.paineis, key=lambda p: (p.linha, p.coluna)))

    def rotulos(self) -> dict[str, str]:
        """O rótulo de cada painel (pelo id): o próprio, ou (a), (b)… na ordem de leitura, contando só os
        automáticos."""
        rotulos, n = {}, 0
        for p in self.em_ordem():
            if p.rotulo is not None:
                rotulos[p.id] = p.rotulo
            else:
                rotulos[p.id] = f"({_letra(n)})"
                n += 1
        return rotulos

    def vistas_ligadas(self) -> set[str]:
        """Os ids das vistas de que a figura depende (os painéis ligados, não os congelados)."""
        return {p.vista for p in self.paineis if p.vista is not None and p.congelado is None}

    def com(self, **mudancas) -> Figura:
        return replace(self, **mudancas)


def _letra(n: int) -> str:
    """a, b, …, z, aa, ab…"""
    letras = string.ascii_lowercase
    texto = ""
    n += 1
    while n:
        n, resto = divmod(n - 1, 26)
        texto = letras[resto] + texto
    return texto


MARGEM_DO_PRIMEIRO_PAINEL = 0.11
"""Onde começa o painel de uma página livre nova, em fração da largura: os números e o nome do eixo cabem antes dele."""
PROPORCAO_DO_PRIMEIRO_PAINEL = 0.42


def nova(id: str, nome: str, id_do_modelo: str = "ieee_1", vista: str | None = None, id_do_painel: str = "") -> Figura:
    """Uma figura de um painel só, ligado a ``vista`` (o "uma vista vira figura com um clique"). As páginas livres (as folhas,
    o banner) nascem na composição livre: com o painel no alto, na largura das margens, ou em branco, sem ``vista``."""
    pagina, id_do_painel = modelo(id_do_modelo), id_do_painel or f"{id}-1"
    if not pagina.livre:
        return Figura(id, nome, id_do_modelo, paineis=(Painel(id_do_painel, vista=vista),))
    if vista is None:
        return Figura(id, nome, id_do_modelo, livre=True, paineis=())
    x, largura = MARGEM_DO_PRIMEIRO_PAINEL, 0.95 - MARGEM_DO_PRIMEIRO_PAINEL
    altura = round(largura * pagina.largura_mm * PROPORCAO_DO_PRIMEIRO_PAINEL / pagina.altura_mm, 4)
    return Figura(
        id,
        nome,
        id_do_modelo,
        livre=True,
        paineis=(Painel(id_do_painel, vista=vista, caixa=(x, 0.1, largura, altura)),),
    )


# ------------------------------------------------------------------ as edições (a área Figuras)


def acrescentar_painel(f: Figura, id_do_painel: str, vista: str | None = None) -> Figura:
    """``f`` com um painel novo: na primeira célula livre (na ordem de leitura) ou, com a grade cheia, numa linha
    nova embaixo, da largura da grade; a página cresce a altura de uma linha (até a máxima do modelo)."""
    ocupadas = set().union(*(p.celulas for p in f.paineis)) if f.paineis else set()
    livre = next(((i, j) for i in range(f.linhas) for j in range(f.colunas) if (i, j) not in ocupadas), None)
    if livre is not None:
        return replace(f, paineis=f.paineis + (Painel(id_do_painel, livre[0], livre[1], vista=vista),))
    if f.livre and f.linhas >= GRADE_MAXIMA > f.colunas:  # na composição livre a célula não aparece: outra coluna
        return replace(f, colunas=f.colunas + 1, paineis=f.paineis + (Painel(id_do_painel, 0, f.colunas, vista=vista),))
    if f.linhas >= GRADE_MAXIMA:
        raise FiguraInvalida(f"a grade da figura {f.nome!r} já tem {GRADE_MAXIMA} linhas")
    altura = f.altura_mm if f.livre else min(f.altura_mm * (f.linhas + 1) / f.linhas, f.altura_maxima_mm)
    return replace(
        f,
        linhas=f.linhas + 1,
        altura_mm=altura,
        paineis=f.paineis + (Painel(id_do_painel, f.linhas, 0, colunas=f.colunas, vista=vista),),
    )


def bordas_da_grade(pesos: tuple[float, ...], n: int) -> list[float]:
    """As bordas das ``n`` linhas (ou colunas) da grade, de 0 a 1, pelos pesos."""
    atuais = list(pesos) if len(pesos) == n else [1.0] * n
    soma, saida = sum(atuais), [0.0]
    for p in atuais:
        saida.append(saida[-1] + p / soma)
    return saida


def caixa_da_celula(f: Figura, p: Painel) -> tuple[float, float, float, float]:
    """A caixa da área dos dados do painel na célula dele (fração da página, o y de cima para baixo): a célula menos
    as margens dos números e dos nomes (:data:`MARGENS_DA_PRANCHETA_MM`)."""
    bx, by = bordas_da_grade(f.pesos_das_colunas, f.colunas), bordas_da_grade(f.pesos_das_linhas, f.linhas)
    x0, x1 = bx[p.coluna], bx[min(p.coluna + p.colunas, f.colunas)]
    y0, y1 = by[p.linha], by[min(p.linha + p.linhas, f.linhas)]
    esquerda, direita, cima, baixo = MARGENS_DA_PRANCHETA_MM
    mx0, mx1 = esquerda / f.largura_mm, direita / f.largura_mm
    my0, my1 = cima / f.altura_mm, baixo / f.altura_mm
    largura = max(x1 - x0 - mx0 - mx1, 0.1 * (x1 - x0), CAIXA_MINIMA)
    altura = max(y1 - y0 - my0 - my1, 0.1 * (y1 - y0), CAIXA_MINIMA)
    return (
        round(x0 + min(mx0, x1 - x0 - largura), 4),
        round(y0 + min(my0, y1 - y0 - altura), 4),
        round(largura, 4),
        round(altura, 4),
    )


def caixa_do_painel(f: Figura, p: Painel) -> tuple[float, float, float, float]:
    """Onde o painel fica na composição livre: a caixa dele ou, sem ela, a da célula."""
    return p.caixa if p.caixa is not None else caixa_da_celula(f, p)


def trocar_painel(f: Figura, painel: Painel) -> Figura:
    """``f`` com ``painel`` no lugar do de mesmo id."""
    if painel.id not in {p.id for p in f.paineis}:
        raise FiguraInvalida(f"a figura {f.nome!r} não tem o painel {painel.id!r}")
    return replace(f, paineis=tuple(painel if p.id == painel.id else p for p in f.paineis))


def tirar_painel(f: Figura, id_do_painel: str) -> Figura:
    """``f`` sem o painel (a grade fica; a célula dele fica livre)."""
    if id_do_painel not in {p.id for p in f.paineis}:
        raise FiguraInvalida(f"a figura {f.nome!r} não tem o painel {id_do_painel!r}")
    return replace(f, paineis=tuple(p for p in f.paineis if p.id != id_do_painel))


def menor_grade(f: Figura) -> tuple[int, int]:
    """As linhas e as colunas que os painéis ocupam (a grade não encolhe abaixo disso)."""
    return (
        max((p.linha + p.linhas for p in f.paineis), default=1),
        max((p.coluna + p.colunas for p in f.paineis), default=1),
    )


def trocar_modelo(f: Figura, id_do_modelo: str) -> Figura:
    """``f`` noutro modelo de página: a largura e o estilo dele; a altura de agora, dentro do que ele aceita (o slide
    tem a altura dele)."""
    pagina = modelo(id_do_modelo)
    altura = pagina.altura_mm if pagina.livre else min(max(f.altura_mm, ALTURA_MINIMA_MM), pagina.altura_maxima_mm)
    escala = min(pagina.largura_mm / f.largura_mm, altura / f.altura_mm)
    return replace(
        f,
        modelo=id_do_modelo,
        largura_propria_mm=None,
        altura_mm=altura,
        estilo=pagina.estilo,
        objetos=_objetos_na_pagina(f, pagina.largura_mm, altura, escala),
    )


def com_o_tamanho(f: Figura, largura_mm: float, altura_mm: float) -> Figura:
    """``f`` numa página de ``largura_mm`` × ``altura_mm``. O lugar dos objetos acompanha a página, como o dos painéis; o
    tamanho deles fica."""
    propria = None if math.isclose(largura_mm, f.pagina.largura_mm, abs_tol=1e-6) else largura_mm
    if propria is None and not ALTURA_MINIMA_MM <= altura_mm <= f.pagina.altura_maxima_mm:
        # A largura é a do modelo, e a altura não cabe nele: a página é de tamanho próprio (com um triz a mais).
        propria = largura_mm + 1e-3
    return replace(
        f,
        largura_propria_mm=propria,
        altura_mm=altura_mm,
        objetos=_objetos_na_pagina(f, largura_mm, altura_mm, 1.0),
    )


def _objetos_na_pagina(f: Figura, largura_mm: float, altura_mm: float, escala: float) -> tuple[Objeto, ...]:
    """Os objetos de ``f`` no mesmo lugar relativo de outra página, com o tamanho vezes ``escala``."""
    kx, ky = largura_mm / f.largura_mm, altura_mm / f.altura_mm

    def levar(o: Objeto) -> Objeto:
        cx, cy = (o.x + o.largura / 2) * kx, (o.y + o.altura / 2) * ky
        largura, altura = o.largura * escala, o.altura * escala
        campos: dict[str, Any] = {  # o que está muito longe da página para no limite, e não impede a troca
            "x": prender(cx - largura / 2, objs.LUGAR_MM),
            "y": prender(cy - altura / 2, objs.LUGAR_MM),
            "largura": prender(largura, objs.LADO_MM),
            "altura": prender(altura, objs.LADO_MM),
            "alvo": (o.alvo[0] * kx, o.alvo[1] * ky) if o.alvo is not None else None,
        }
        if escala != 1.0:
            campos["espessura_pt"] = prender(o.espessura_pt * escala, objs.ESPESSURA_DO_OBJETO_PT)
            campos["raio_mm"] = prender(o.raio_mm * escala, objs.LADO_MM)
            campos["margem_mm"] = min(o.margem_mm * escala, 500.0)
            if o.tamanho_pt:
                campos["tamanho_pt"] = prender(o.tamanho_pt * escala, TAMANHO_PT)
        return replace(o, **campos)

    return tuple(levar(o) for o in f.objetos)


def usa_o_estudio(f: Figura) -> bool:
    """Se a figura tem o que só a v1.5 conhece: o projeto com ela sai na versão 10 do formato (``dados/projeto.py``)."""
    letras = [getattr(f.estilo, n) for n in ("texto_pt", "marcas_pt", "rotulo_do_painel_pt", "legenda_pt")]
    letras += [tamanho for p in f.paineis for _n, tamanho, _p in p.estilos_dos_textos]
    return bool(
        f.objetos
        or f.ordem
        or f.modelo not in MODELOS_DE_ANTES
        or f.largura_propria_mm is not None
        or f.fundo
        or f.imagem_de_fundo
        or f.margens_mm
        or f.sangria_mm
        or f.unidade != "mm"
        or any(p.travado or p.oculto or p.grupo for p in f.paineis)
        or any(e.preencher is not None for p in f.paineis for _i, e in p.tracos)
        or max(letras) > 72.0
    )


# ------------------------------------------------------------------ o arquivo de projeto

_CAMPOS_DO_ESTILO = tuple(c.name for c in fields(Estilo))
_CAMPOS_DO_TRACO = tuple(c.name for c in fields(EstiloDoTraco))
_CAMPOS_DO_INSET = tuple(c.name for c in fields(Inset))


def estilo_para_dict(estilo: Estilo) -> dict:
    # A grade secundária só quando ligada: um projeto sem ela abre na v1.0.
    return {
        nome: getattr(estilo, nome)
        for nome in _CAMPOS_DO_ESTILO
        if nome != "grade_secundaria" or estilo.grade_secundaria
    }


def estilo_de_dict(dados, onde: str, base: Estilo | None = None) -> Estilo:
    """O estilo de um JSON já lido; o que ele não diz vem de ``base`` (o do modelo de página). Um estilo da versão 5,
    sem o tamanho da legenda, a tem do tamanho do texto (como era desenhada)."""
    d = _objeto(dados, onde)
    if set(d) - set(_CAMPOS_DO_ESTILO):
        raise FiguraInvalida(f"{onde} tem campos desconhecidos: {', '.join(sorted(set(d) - set(_CAMPOS_DO_ESTILO)))}")
    if "legenda_pt" not in d and "texto_pt" in d:
        d = {**d, "legenda_pt": d["texto_pt"]}
    if d.get("familia") in FAMILIAS_QUE_SAIRAM:
        d = {**d, "familia": FAMILIAS_QUE_SAIRAM[d["familia"]]}
    return replace(base or Estilo(), **d)


def modelos_de_estilo_para_json(modelos) -> list[dict]:
    return [{"nome": m.nome, "estilo": estilo_para_dict(m.estilo)} for m in modelos]


def modelos_de_estilo_de_json(dados) -> list[ModeloDeEstilo]:
    """Os modelos de estilo das preferências; um que não vale fica de fora (o arquivo pode ser de outra versão)."""
    modelos: list[ModeloDeEstilo] = []
    for bruto in dados if isinstance(dados, list) else []:
        try:
            m = ModeloDeEstilo(_objeto(bruto, "o modelo")["nome"], estilo_de_dict(bruto.get("estilo", {}), "o estilo"))
        except (FiguraInvalida, KeyError, TypeError):
            continue
        modelos = [outro for outro in modelos if outro.nome != m.nome] + [m]
    return modelos


def para_dict(f: Figura, vista_para_dict: Callable[[VistaSalva], dict]) -> dict:
    estilo = estilo_para_dict(f.estilo)
    return {
        "id": f.id,
        "nome": f.nome,
        "modelo": f.modelo,
        "altura_mm": f.altura_mm,
        "linhas": f.linhas,
        "colunas": f.colunas,
        "idioma": f.idioma,
        "estilo": estilo,
        "eixos_compartilhados": {"x": f.eixos_x_compartilhados, "y": f.eixos_y_compartilhados},
        "paineis": [_painel_para_dict(p, vista_para_dict) for p in f.paineis],
        **({"mantida": asdict(f.mantida)} if f.mantida is not None else {}),
        **({"pesos_das_linhas": list(f.pesos_das_linhas)} if f.pesos_das_linhas else {}),
        **({"pesos_das_colunas": list(f.pesos_das_colunas)} if f.pesos_das_colunas else {}),
        **({"legenda_unica": True} if f.legenda_unica else {}),
        **({"vao_mm": f.vao_mm} if f.vao_mm is not None else {}),
        **({"livre": True} if f.livre else {}),
        **({"objetos": [objs.para_dict(o) for o in f.objetos]} if f.objetos else {}),
        **({"ordem": list(f.ordem)} if f.ordem else {}),
        **({"largura_propria_mm": f.largura_propria_mm} if f.largura_propria_mm is not None else {}),
        **({"fundo": f.fundo} if f.fundo else {}),
        **({"imagem_de_fundo": f.imagem_de_fundo} if f.imagem_de_fundo else {}),
        **({"margens_mm": list(f.margens_mm)} if f.margens_mm else {}),
        **({"sangria_mm": f.sangria_mm} if f.sangria_mm else {}),
        **({"unidade": f.unidade} if f.unidade != "mm" else {}),
    }


def _nao_nulo(valor) -> bool:
    return valor is not None


def _fora_do_melhor(legenda: str) -> bool:
    return legenda != "melhor"


def _valor(valor, _vista_para_dict) -> Any:
    return valor


def _em_lista(valores, _vista_para_dict) -> list:
    return list(valores)


def _em_listas(itens, _vista_para_dict) -> list:
    return [list(item) for item in itens]


def _tracos_para_dict(tracos, _vista_para_dict) -> dict:
    return {i: {c: getattr(e, c) for c in _CAMPOS_DO_TRACO if getattr(e, c) not in (None, "")} for i, e in tracos}


def _inset_para_dict(inset, _vista_para_dict) -> dict:
    valores = {c: getattr(inset, c) for c in _CAMPOS_DO_INSET}
    return {c: list(v) if isinstance(v, tuple) else v for c, v in valores.items() if v is not None}


_CAMPOS_DO_PAINEL: tuple[tuple[str, Callable[[Any], bool], Callable[[Any, Any], Any]], ...] = (
    ("vista", _nao_nulo, _valor),
    ("congelado", _nao_nulo, lambda vista, vista_para_dict: vista_para_dict(vista)),
    ("rotulo", _nao_nulo, _valor),
    ("limites_x", _nao_nulo, _em_lista),
    ("limites_y", _nao_nulo, _em_lista),
    ("tracos", bool, _tracos_para_dict),
    ("legenda", _fora_do_melhor, _valor),
    *((nome, _nao_nulo, _valor) for nome in ("nome_x", "nome_y", "prefixo_x", "prefixo_y")),
    *((nome, bool, _valor) for nome in ("escala_x", "escala_y", "numeros_y", "eixo_de_cima")),
    ("legenda_xy", _nao_nulo, _em_lista),
    ("deslocamentos", bool, _em_listas),
    ("titulo", bool, _valor),
    ("imagem", bool, _valor),
    ("caixa", _nao_nulo, _em_lista),
    ("estilos_dos_textos", bool, _em_listas),
    *((nome, bool, _valor) for nome in ("legenda_colunas", "legenda_moldura", "legenda_fundo")),
    ("legenda_ordem", bool, _em_lista),
    ("legenda_escondidas", bool, _em_lista),
    ("inset", _nao_nulo, _inset_para_dict),
    *((nome, bool, _valor) for nome in ("travado", "oculto", "grupo")),
)
"""Os campos opcionais do painel no arquivo, na ordem em que saem: (o nome, se vale gravar, como). Os que estão no
padrão não são gravados."""


def _painel_para_dict(p: Painel, vista_para_dict) -> dict:
    d: dict[str, Any] = {"id": p.id, "linha": p.linha, "coluna": p.coluna, "linhas": p.linhas, "colunas": p.colunas}
    for nome, vale_gravar, converter in _CAMPOS_DO_PAINEL:
        valor = getattr(p, nome)
        if vale_gravar(valor):
            d[nome] = converter(valor, vista_para_dict)
    return d


def _objeto(valor, onde: str) -> dict:
    if not isinstance(valor, dict):
        raise FiguraInvalida(f"{onde} não é um objeto")
    return valor


def _texto(dados: dict, nome: str, onde: str, padrao: str | None = None) -> str:
    valor = dados.get(nome, padrao)
    if not isinstance(valor, str):
        raise FiguraInvalida(f"o campo {nome!r} em {onde} tem um valor inválido: {valor!r}")
    return valor


def _limites_de_dict(p: dict, nome: str, onde_p: str) -> tuple | None:
    valor = p.get(nome)
    if valor is not None and not isinstance(valor, list):
        raise FiguraInvalida(f"{nome} de {onde_p} não é uma lista: {valor!r}")
    return tuple(valor) if valor is not None else None


def _painel_de_dict(bruto, onde_p: str, vista_de_dict: Callable[[Any, str], VistaSalva]) -> Painel:
    """Um painel do JSON (``onde_p``: "o painel 1 de a figura 2", para as mensagens)."""
    p = _objeto(bruto, onde_p)
    conhecidos_p = {
        "id",
        "linha",
        "coluna",
        "linhas",
        "colunas",
        "vista",
        "congelado",
        "rotulo",
        "limites_x",
        "limites_y",
        "tracos",
        "legenda",
        "nome_x",
        "nome_y",
        "prefixo_x",
        "prefixo_y",
        "inset",
        "escala_x",
        "escala_y",
        "numeros_y",
        "eixo_de_cima",
        "legenda_xy",
        "deslocamentos",
        "titulo",
        "estilos_dos_textos",
        "legenda_colunas",
        "legenda_moldura",
        "legenda_fundo",
        "legenda_ordem",
        "legenda_escondidas",
        "imagem",
        "caixa",
        "travado",
        "oculto",
        "grupo",
    }
    if set(p) - conhecidos_p:
        raise FiguraInvalida(f"{onde_p} tem campos desconhecidos: {', '.join(sorted(set(p) - conhecidos_p))}")
    vista = p.get("vista")
    if vista is not None and not isinstance(vista, str):
        raise FiguraInvalida(f"a vista de {onde_p} é inválida: {vista!r}")
    rotulo = p.get("rotulo")
    if rotulo is not None and not isinstance(rotulo, str):
        raise FiguraInvalida(f"o rótulo de {onde_p} é inválido: {rotulo!r}")
    limites = {nome: _limites_de_dict(p, nome, onde_p) for nome in ("limites_x", "limites_y")}
    congelado = vista_de_dict(p["congelado"], f"a vista congelada de {onde_p}") if "congelado" in p else None
    return Painel(
        _texto(p, "id", onde_p),
        p.get("linha", 0),
        p.get("coluna", 0),
        p.get("linhas", 1),
        p.get("colunas", 1),
        vista,
        congelado,
        rotulo,
        **limites,
        tracos=_tracos_de_dict(p.get("tracos", {}), onde_p),
        legenda=p.get("legenda", "melhor"),
        nome_x=p.get("nome_x"),
        nome_y=p.get("nome_y"),
        prefixo_x=p.get("prefixo_x"),
        prefixo_y=p.get("prefixo_y"),
        inset=_inset_de_dict(p.get("inset"), onde_p),
        escala_x=p.get("escala_x", ""),
        escala_y=p.get("escala_y", ""),
        numeros_y=p.get("numeros_y", ""),
        eixo_de_cima=p.get("eixo_de_cima", ""),
        legenda_xy=tuple(p["legenda_xy"]) if isinstance(p.get("legenda_xy"), list) else None,
        deslocamentos=tuple(tuple(d) for d in p.get("deslocamentos", []) if isinstance(d, list)),
        titulo=p.get("titulo", ""),
        imagem=p.get("imagem", ""),
        estilos_dos_textos=tuple(tuple(e) for e in p.get("estilos_dos_textos", []) if isinstance(e, list)),
        legenda_colunas=p.get("legenda_colunas", 0),
        legenda_moldura=p.get("legenda_moldura", ""),
        legenda_fundo=p.get("legenda_fundo", ""),
        legenda_ordem=tuple(p.get("legenda_ordem", ())),
        legenda_escondidas=tuple(p.get("legenda_escondidas", ())),
        caixa=tuple(p["caixa"]) if isinstance(p.get("caixa"), list) else p.get("caixa"),
        travado=p.get("travado", False),
        oculto=p.get("oculto", False),
        grupo=p.get("grupo", ""),
    )


def de_dict(dados, onde: str, vista_de_dict: Callable[[Any, str], VistaSalva]) -> Figura:
    """A figura de um JSON já lido (``onde``: "a figura 2", para as mensagens). :class:`FiguraInvalida` se não vale."""
    d = _objeto(dados, onde)
    conhecidos = {
        "id",
        "nome",
        "modelo",
        "altura_mm",
        "linhas",
        "colunas",
        "idioma",
        "estilo",
        "eixos_compartilhados",
        "paineis",
        "mantida",
        "pesos_das_linhas",
        "pesos_das_colunas",
        "legenda_unica",
        "textos",
        "vao_mm",
        "livre",
        "objetos",
        "ordem",
        "largura_propria_mm",
        "fundo",
        "imagem_de_fundo",
        "margens_mm",
        "sangria_mm",
        "unidade",
    }
    if set(d) - conhecidos:
        raise FiguraInvalida(f"{onde} tem campos desconhecidos: {', '.join(sorted(set(d) - conhecidos))}")
    estilo_bruto = _objeto(d.get("estilo", {}), f"o estilo de {onde}")
    compartilhados = _objeto(d.get("eixos_compartilhados", {}), f"os eixos compartilhados de {onde}")
    paineis = []
    brutos = d.get("paineis", [])
    if not isinstance(brutos, list):
        raise FiguraInvalida(f"os painéis de {onde} não são uma lista")
    for i, bruto in enumerate(brutos):
        paineis.append(_painel_de_dict(bruto, f"o painel {i + 1} de {onde}", vista_de_dict))
    x, y = compartilhados.get("x", False), compartilhados.get("y", False)
    if not isinstance(x, bool) or not isinstance(y, bool):
        raise FiguraInvalida(f"os eixos compartilhados de {onde} têm de ser verdadeiro ou falso")
    id_do_modelo = _texto(d, "modelo", onde, "ieee_1")
    # O que o estilo salvo não diz vem do modelo de página (um arquivo escrito à mão pode trazer só a família).
    estilo = estilo_de_dict(estilo_bruto, f"o estilo de {onde}", modelo(id_do_modelo).estilo) if estilo_bruto else None
    mantida = None
    if d.get("mantida") is not None:
        bruto = _objeto(d["mantida"], f"a exportação mantida de {onde}")
        try:
            mantida = ExportacaoMantida(**bruto)
        except TypeError as erro:
            raise FiguraInvalida(f"a exportação mantida de {onde} é inválida: {erro}") from None
    margens = d.get("margens_mm", ())
    figura = Figura(
        _texto(d, "id", onde),
        _texto(d, "nome", onde),
        id_do_modelo,
        d.get("altura_mm"),  # pyright: ignore[reportArgumentType]  # None: a do modelo
        d.get("linhas", 1),
        d.get("colunas", 1),
        tuple(paineis),
        _texto(d, "idioma", onde, "pt-BR"),
        estilo,  # pyright: ignore[reportArgumentType]  # None: o do modelo
        x,
        y,
        mantida,
        tuple(d.get("pesos_das_linhas", ())),
        tuple(d.get("pesos_das_colunas", ())),
        d.get("legenda_unica", False),
        tuple(objs.de_dict(o, f"o objeto {k + 1} de {onde}") for k, o in enumerate(_lista(d, "objetos", onde))),
        d.get("vao_mm"),
        d.get("livre", False),
        tuple(_lista(d, "ordem", onde)),
        d.get("largura_propria_mm"),
        _texto(d, "fundo", onde, ""),
        _texto(d, "imagem_de_fundo", onde, ""),
        tuple(margens) if isinstance(margens, list) else margens,
        d.get("sangria_mm", 0.0),
        _texto(d, "unidade", onde, "mm"),
    )
    return _com_os_textos_de_antes(figura, _lista(d, "textos", onde), onde)


def _lista(d: dict, nome: str, onde: str) -> list:
    valor = d.get(nome, [])
    if not isinstance(valor, list):
        raise FiguraInvalida(f"o campo {nome!r} de {onde} não é uma lista")
    return valor


def _com_os_textos_de_antes(f: Figura, textos: list, onde: str) -> Figura:
    """Os textos livres de um projeto das versões 1.1 a 1.4, como objetos (na frente de tudo, como eram desenhados)."""
    if not textos:
        return f
    novos = tuple(
        objs.do_texto_livre(t, f.largura_mm, f.altura_mm, f.estilo.eixo_pt, f"o texto livre {k + 1} de {onde}")
        for k, t in enumerate(textos)
    )
    return replace(f, objetos=f.objetos + novos)


def _tracos_de_dict(dados, onde: str) -> tuple[tuple[str, EstiloDoTraco], ...]:
    tracos = []
    for id_, bruto in _objeto(dados, f"os traços de {onde}").items():
        e = _objeto(bruto, f"o traço {id_} de {onde}")
        if set(e) - set(_CAMPOS_DO_TRACO):
            raise FiguraInvalida(
                f"o traço {id_} de {onde} tem campos desconhecidos: {', '.join(sorted(set(e) - set(_CAMPOS_DO_TRACO)))}"
            )
        tracos.append((id_, EstiloDoTraco(**e)))
    return tuple(tracos)


def _inset_de_dict(dados, onde: str) -> Inset | None:
    if dados is None:
        return None
    d = _objeto(dados, f"o inset de {onde}")
    if set(d) - set(_CAMPOS_DO_INSET) or "limites_x" not in d:
        raise FiguraInvalida(f"o inset de {onde} é inválido (campos: {', '.join(sorted(d))})")
    campos: dict[str, Any] = {k: tuple(v) if isinstance(v, list) else v for k, v in d.items()}
    return Inset(**campos)


# ------------------------------------------------------------------ os modelos de figura (5.4)


def modelo_de_figura(f: Figura) -> Figura:
    """A figura sem os dados, para começar outra igual: a página, a grade, os pesos, o estilo, a legenda única, os
    objetos livres e, de cada painel, o lugar, o título, o estilo dos textos e da legenda (as vistas, os limites, o
    estilo dos traços, os insets e a ordem das entradas, que são dos dados, ficam de fora)."""
    paineis = tuple(
        replace(
            p,
            vista=None,
            congelado=None,
            limites_x=None,
            limites_y=None,
            tracos=(),
            inset=None,
            legenda_ordem=(),
            legenda_escondidas=(),
            legenda_xy=None,
            legenda="melhor" if p.legenda == "livre" else p.legenda,
        )
        for p in f.paineis
    )
    return replace(f, paineis=paineis, mantida=None)


def modelos_de_figura_para_json(modelos: list[tuple[str, Figura]]) -> list[dict]:
    def sem_vista(_v):
        raise FiguraInvalida("o modelo de figura não guarda vistas")

    return [{"nome": nome, "figura": para_dict(modelo_de_figura(f), sem_vista)} for nome, f in modelos]


def modelos_de_figura_de_json(dados) -> list[tuple[str, Figura]]:
    """Os modelos de figura das preferências; um que não vale fica de fora."""

    def sem_vista(_d, onde):
        raise FiguraInvalida(f"{onde}: o modelo de figura não guarda vistas")

    modelos: list[tuple[str, Figura]] = []
    for bruto in dados if isinstance(dados, list) else []:
        try:
            nome = _texto(_objeto(bruto, "o modelo de figura"), "nome", "o modelo de figura").strip()
            f = de_dict(bruto.get("figura"), f"o modelo {nome!r}", sem_vista)
        except (FiguraInvalida, TypeError, AttributeError):
            continue
        if nome:
            modelos = [(n, m) for n, m in modelos if n != nome] + [(nome, f)]
    return modelos


def figura_do_modelo(m: Figura, id: str, nome: str, ids: Callable[[], str], vista: str | None = None) -> Figura:
    """Uma figura nova do modelo ``m``: ids novos (``ids()``), o nome, e ``vista`` no primeiro painel (na ordem de
    leitura)."""
    primeiro = m.em_ordem()[0].id if m.paineis else None
    novos = {i: ids() for i in m.em_camadas()}
    paineis = tuple(replace(p, id=novos[p.id], vista=vista if p.id == primeiro else None) for p in m.paineis)
    objetos = tuple(
        replace(o, id=novos[o.id], paineis=tuple(novos[p] for p in o.paineis if p in novos)) for o in m.objetos
    )
    ordem = tuple(novos[i] for i in m.ordem)
    return replace(m, id=id, nome=nome, paineis=paineis, objetos=objetos, ordem=ordem)
