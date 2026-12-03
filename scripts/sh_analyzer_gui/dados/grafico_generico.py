"""O gráfico de uma vista de análise como dados, para a figura (docs/gui-melhorias.md, 5.5), sem Qt: o que a vista
mostra (o espectrograma, as bandas, os harmônicos, a qualidade, os eventos, o XY, o histograma, a transferência, as
métricas, o instrumento e os perfis de sonda), eixo a eixo e artista a artista.

**Por que genérico:** cada um desses tipos já desenha o resultado dele na Análise (o PyQtGraph). A área Figuras lê
esse desenho (``areas/figuras/extrair.py``) e o refaz no Matplotlib com o estilo da figura (a fonte, as espessuras, a
paleta, as marcas): a figura mostra o que a vista mostra, sem um desenho próprio por tipo. As cores do tema escuro
viram as do claro (a página é branca).

**Os artistas** (nas unidades sem prefixo, como na vista; o x de um eixo logarítmico também): :class:`Linha` (a
curva, com os marcadores e o preenchimento até um nível), :class:`Barras`, :class:`Imagem` (o mapa de cores, com a
barra), :class:`Reta` (a linha infinita: um limite, um cursor), :class:`Regiao` (a faixa de x), :class:`Texto` e
:class:`Preenchimento` (entre duas curvas).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True, eq=False)
class Linha:
    x: np.ndarray
    y: np.ndarray
    cor: str = "#000000"
    tracejado: str = "-"              # "-", "--", ":", "-." ou "" (só os marcadores)
    grossa: bool = False              # mais grossa que as outras na vista (o destaque)
    nome: str = ""
    marcador: str = ""                # o do Matplotlib ("o", "s", "^"...), ou "" sem marcadores
    cor_do_marcador: str = ""
    tamanho_do_marcador: float = 0.0  # px na vista
    preencher_ate: float | None = None
    cor_do_preenchimento: str = ""
    alfa_do_preenchimento: float = 0.3


@dataclass(frozen=True, eq=False)
class Barras:
    x0: np.ndarray
    largura: np.ndarray
    base: np.ndarray
    altura: np.ndarray
    cores: tuple[str, ...] = ("#4c72b0",)     # uma para todas, ou uma por barra
    nome: str = ""
    horizontais: bool = False


@dataclass(frozen=True, eq=False)
class Imagem:
    valores: np.ndarray                        # [y, x]: a linha 0 embaixo
    bordas_x: tuple[float, float]              # as bordas da imagem (no log, as do log10)
    bordas_y: tuple[float, float]
    cores: tuple[str, ...] = ()                # o mapa de cores, do menor ao maior ("": o viridis)
    niveis: tuple[float, float] | None = None
    rotulo_da_barra: str | None = None         # None: sem a barra de cores
    log_x: bool = False                        # as bordas em x estão no log10 (o eixo é logarítmico)


@dataclass(frozen=True)
class Reta:
    valor: float
    vertical: bool = True
    cor: str = "#000000"
    tracejado: str = "--"


@dataclass(frozen=True)
class Regiao:
    x0: float
    x1: float
    cor: str = "#4c72b0"
    alfa: float = 0.15


@dataclass(frozen=True)
class Texto:
    x: float
    y: float
    texto: str
    cor: str = "#000000"


@dataclass(frozen=True, eq=False)
class Preenchimento:
    x: np.ndarray
    y_baixo: np.ndarray
    y_alto: np.ndarray
    cor: str = "#4c72b0"
    alfa: float = 0.3


@dataclass(frozen=True, eq=False)
class BarrasDeErro:
    """As barras de erro verticais dos pontos (os de calibração do Bode: ES-07): o quanto cada uma desce e sobe."""

    x: np.ndarray
    y: np.ndarray
    abaixo: np.ndarray
    acima: np.ndarray
    cor: str = "#000000"


@dataclass(frozen=True)
class EixoGenerico:
    """Um eixo da vista (de cima para baixo): os artistas e o que os eixos dela mostram. ``nome_x`` e ``unidade_x``
    (a unidade sem prefixo: "Hz", "V"; o desenho escolhe o prefixo), os limites que a vista mostra (``None``: os dos
    dados) e as escalas."""

    artistas: tuple = ()
    nome_x: str = ""
    unidade_x: str = ""
    nome_y: str = ""
    unidade_y: str = ""
    limites_x: tuple[float, float] | None = None
    limites_y: tuple[float, float] | None = None
    log_x: bool = False
    log_y: bool = False


@dataclass(frozen=True)
class GraficoGenerico:
    eixos: tuple[EixoGenerico, ...] = field(default_factory=tuple)

    @property
    def vazio(self) -> bool:
        return not any(e.artistas for e in self.eixos)


TIPOS_GENERICOS = ("espectrograma", "bandas", "harmonicos", "qualidade", "eventos", "xy", "histograma", "sonda",
                   "transferencia", "metricas", "instrumento")
"""Os tipos de vista que entram nas figuras pelo gráfico genérico (o tempo e o espectro têm desenhos próprios)."""
