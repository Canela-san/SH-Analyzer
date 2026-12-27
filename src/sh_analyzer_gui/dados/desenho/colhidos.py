"""O que as Figuras colhem das vistas para desenhar: as séries do tempo e do espectro, sem o Qt. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import numpy as np

from ..aparencia_do_traco import AparenciaDoTraco
from ..espectros import Desenho
from ..figura import Figura, Painel
from ..grafico_generico import TIPOS_GENERICOS, GraficoGenerico
from ..piramide import Piramide
from ..projeto import VistaSalva
from ..receita import ReceitaDoTraco

if TYPE_CHECKING:
    pass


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
    grandeza: str = ""  # a do canal ("tensão"), quando a unidade não a diz (uma unidade digitada)
    traco: str = ""  # o id do traço na vista (o estilo dele no painel)
    ruins: tuple[
        tuple[int, int], ...
    ] = ()  # os trechos marcados como ruins, em amostras do canal (as medidas os pulam)
    aparencia: AparenciaDoTraco = AparenciaDoTraco()  # a da Análise; o estilo do painel ganha dela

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
    traco: str = ""  # o id do traço de tempo de que ele veio (o estilo dele no painel)
    aparencia: AparenciaDoTraco = AparenciaDoTraco()


class DadosDaFigura(Protocol):
    """O que o desenho pede a quem tem as capturas (a área Figuras, com o projeto aberto; um teste, com vetores)."""

    def tempo(self, vista: VistaSalva, receita: ReceitaDoTraco) -> SerieDoTempo | None: ...

    def espectros(self, vista: VistaSalva) -> Sequence[SerieDoEspectro]: ...

    def janela(self, vista: VistaSalva) -> tuple[float, float] | None: ...

    # ``generico(vista) -> GraficoGenerico | None`` é opcional: ver :func:`o_generico`.


def o_generico(dados: DadosDaFigura, vista: VistaSalva) -> GraficoGenerico | None:
    """O gráfico de uma vista de análise, de quem o sabe montar (a área Figuras); ``None`` de quem só tem traços."""
    montar = getattr(dados, "generico", None)
    return montar(vista) if montar is not None else None


class DadosColhidos:
    """O que :func:`colher` tirou de outro :class:`DadosDaFigura`, guardado: a área Figuras colhe na thread da
    interface (as vistas abertas, as materializações) e desenha numa de trabalho, que só lê estes vetores."""

    def __init__(self):
        self._tempo: dict[tuple[int, ReceitaDoTraco], SerieDoTempo | None] = {}
        self._espectros: dict[int, list[SerieDoEspectro]] = {}
        self._janela: dict[int, tuple[float, float] | None] = {}
        self._generico: dict[int, GraficoGenerico | None] = {}
        self._ids: dict[int, str] = {}  # id(vista) -> vista.id (a assinatura)

    def assinatura(self) -> tuple:
        """O que identifica os dados colhidos, com os vetores pela identidade: dois desenhos com a mesma assinatura
        leem os mesmos números (o retoque da página, ``dados/retoque.py``, só vale assim). O gráfico genérico,
        lido de novo da vista a cada vez, nunca se repete."""

        def chave(k):
            return (self._ids.get(k[0], k[0]), *k[1:]) if isinstance(k, tuple) else self._ids.get(k, k)

        return tuple(
            (nome, tuple(sorted(((repr(chave(k)), _assinar(v)) for k, v in d.items()), key=lambda c: c[0])))
            for nome, d in (
                ("tempo", self._tempo),
                ("espectros", self._espectros),
                ("janela", self._janela),
                ("generico", self._generico),
            )
        )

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
            colhidos._generico[id(vista)] = o_generico(dados, vista)
    return colhidos


def mesmos_dados(antes: tuple, depois: tuple) -> bool:
    """Se duas assinaturas têm os mesmos números no que as duas têm: um painel a mais, de outra vista, não refaz os outros."""
    for (_nome, de_antes), (_igual, de_depois) in zip(antes, depois, strict=True):
        valores = dict(de_antes)
        if any(chave in valores and valores[chave] != valor for chave, valor in de_depois):
            return False
    return True


def vista_do_painel(painel: Painel, vistas: Mapping[str, VistaSalva]) -> VistaSalva | None:
    """O que o painel desenha: a cópia congelada, ou a vista ligada (``None``: o painel vazio, ou a vista sumiu)."""
    return painel.congelado or (vistas.get(painel.vista) if painel.vista else None)


def _janela_da_vista(painel: Painel, vista: VistaSalva, dados: DadosDaFigura) -> tuple[float, float] | None:
    """Os limites do x: os do painel ou, num painel ligado, os que a vista mostra agora (o congelado sem limites
    próprios mostra tudo)."""
    return painel.limites_x or (dados.janela(vista) if painel.congelado is None else None)
