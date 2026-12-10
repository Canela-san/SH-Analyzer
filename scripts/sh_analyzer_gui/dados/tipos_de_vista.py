"""O registro único dos tipos de vista (EST-03 do docs/master-plan.md).

Acrescentar uma vista mexia em sete lugares: a lista do projeto, o dicionário das classes na área, os nomes, os
ícones, a ajuda, o inspetor e o menu das análises (e o desenho das figuras). Agora cada tipo é uma linha aqui
(:class:`TipoDeVista`), e esses lugares leem o registro na hora do uso: um tipo registrado com :func:`registrar`
aparece no menu, salva no projeto e desenha na figura. É a base das extensões (EST-07).

Sem o Qt (a camada de dados): a classe do widget, a das opções e o desenhista são caminhos ``"modulo:Nome"``,
importados no primeiro uso (ou o próprio objeto, para quem registra de fora). Os textos são marcados com :func:`N_`
(o dicionário de cada idioma os cobre, ``idioma.textos_do_codigo``) e traduzidos na tela.

As tabelas de antes (``TIPOS_DE_VISTA``, ``OPCOES_DO_TIPO``, ``SECAO_DO_TIPO``...) continuam, com os mesmos nomes,
como visões deste registro: quem as lê vê um tipo registrado depois da importação.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


def N_(texto: str) -> str:
    """Marca um texto para o dicionário dos idiomas sem traduzi-lo aqui (a tela o traduz)."""
    return texto


@dataclass(frozen=True)
class TipoDeVista:
    id: str  # o tipo gravado no projeto ("espectro")
    nome: str  # o nome curto de uma vista nova (as abas, a árvore)
    icone: str  # o da aba, da árvore e da ação
    secao_da_ajuda: str  # a seção do guia (o "?" da vista e o F1 com ela à frente)
    classe: str | type = ""  # o widget ("modulo:Classe"); vazio = a vista de tempo, que a área monta à parte
    opcoes: str | type = ""  # a classe das opções (dados/espectros.py); vazio = sem opções
    descricao: str = ""  # o que ela mostra, no inspetor
    acao: str = ""  # o texto da ação que a abre a partir da vista de tempo; vazio = sem ação
    dica: str = ""  # a dica da ação (vazio = o texto dela)
    atalho: str = ""
    grupo_do_menu: int | None = None  # o grupo no menu "Análises" das abas (0 a frequência, 1 as análises)
    desenhista: str = ""  # quem a desenha nas figuras: "tempo", "espectro" ou "generico"; vazio = sem figura


_PACOTE = "sh_analyzer_gui"
_REGISTRO: dict[str, TipoDeVista] = {}


def registrar(tipo: TipoDeVista) -> TipoDeVista:
    """Acrescenta (ou troca) um tipo de vista. A ordem do registro é a do menu e das listas."""
    _REGISTRO[tipo.id] = tipo
    return tipo


def remover(id_do_tipo: str) -> None:
    """Tira um tipo registrado (para um teste deixar o registro como estava)."""
    _REGISTRO.pop(id_do_tipo, None)


def tipo(id_do_tipo: str) -> TipoDeVista:
    """O tipo de ``id_do_tipo``; ``KeyError`` num desconhecido."""
    return _REGISTRO[id_do_tipo]


def tipos() -> tuple[TipoDeVista, ...]:
    return tuple(_REGISTRO.values())


def resolver(referencia: str | type | Callable) -> Any:
    """O objeto de um caminho ``"modulo:Nome"`` (o módulo relativo a ``sh_analyzer_gui`` quando começa com ``.``), ou o
    próprio objeto."""
    if not isinstance(referencia, str):
        return referencia
    modulo, _, nome = referencia.partition(":")
    pacote = _PACOTE if modulo.startswith(".") else None
    return getattr(importlib.import_module(modulo, pacote), nome)


# ---------------------------------------------------------------------------------------------------- as visões
class Ids(Sequence[str]):
    """Os ids dos tipos (todos, ou os que passam no filtro), lidos do registro a cada uso: uma tupla viva."""

    def __init__(self, filtro: Callable[[TipoDeVista], bool] = lambda _t: True) -> None:
        self._filtro = filtro

    def _ids(self) -> tuple[str, ...]:
        return tuple(t.id for t in _REGISTRO.values() if self._filtro(t))

    def __getitem__(self, i):  # type: ignore[override]
        return self._ids()[i]

    def __len__(self) -> int:
        return len(self._ids())

    def __iter__(self) -> Iterator[str]:
        return iter(self._ids())

    def __contains__(self, valor: object) -> bool:
        return valor in self._ids()

    def __eq__(self, outro: object) -> bool:
        return tuple(self) == (tuple(outro) if isinstance(outro, Sequence) else outro)

    def __hash__(self) -> int:
        return hash(self._ids())

    def __repr__(self) -> str:
        return repr(self._ids())


class PorTipo(Mapping[str, Any]):
    """Um campo de cada tipo (só dos tipos em que ele não é vazio), lido do registro a cada uso: um dicionário
    vivo. ``converter`` transforma o valor (resolver o caminho de uma classe, por exemplo)."""

    def __init__(self, campo: str, converter: Callable[[Any], Any] = lambda v: v) -> None:
        self._campo, self._converter = campo, converter

    def _tem(self, t: TipoDeVista) -> bool:
        valor = getattr(t, self._campo)
        return valor is not None and valor != ""

    def __getitem__(self, chave: str) -> Any:
        t = _REGISTRO.get(chave)
        if t is None or not self._tem(t):
            raise KeyError(chave)
        return self._converter(getattr(t, self._campo))

    def __iter__(self) -> Iterator[str]:
        return iter([t.id for t in _REGISTRO.values() if self._tem(t)])

    def __len__(self) -> int:
        return sum(1 for t in _REGISTRO.values() if self._tem(t))

    def __repr__(self) -> str:
        return repr({t.id: getattr(t, self._campo) for t in _REGISTRO.values() if self._tem(t)})


IDS = Ids()
"""Os tipos que esta versão abre (o ``TIPOS_DE_VISTA`` do projeto)."""
COM_FIGURA = Ids(lambda t: bool(t.desenhista))
"""Os tipos que viram figura (o ``TIPOS_COM_FIGURA`` das Figuras)."""
GENERICOS = Ids(lambda t: t.desenhista == "generico")
"""Os que entram nas figuras pelo gráfico genérico (o tempo e o espectro têm desenhos próprios)."""
OPCOES = PorTipo("opcoes", resolver)
"""A classe das opções de cada tipo (o ``OPCOES_DO_TIPO``)."""
ICONES = PorTipo("icone")
SECOES_DA_AJUDA = PorTipo("secao_da_ajuda")
DESCRICOES = PorTipo("descricao")
DESENHISTAS = PorTipo("desenhista")
"""Quem desenha cada tipo nas figuras (``dados/desenho/``): o tempo, o espectro ou o genérico."""


class GruposDoMenu(Sequence[tuple[str, ...]]):
    """Os grupos do menu "Análises": os de cada ``grupo_do_menu`` do registro, na ordem dele, e depois as
    ``ferramentas`` (que não são vistas)."""

    def __init__(self, ferramentas: tuple[str, ...]) -> None:
        self._ferramentas = ferramentas

    def _grupos(self) -> tuple[tuple[str, ...], ...]:
        numeros = sorted({t.grupo_do_menu for t in _REGISTRO.values() if t.grupo_do_menu is not None})
        return (*(tuple(t.id for t in _REGISTRO.values() if t.grupo_do_menu == n) for n in numeros), self._ferramentas)

    def __getitem__(self, i):  # type: ignore[override]
        return self._grupos()[i]

    def __len__(self) -> int:
        return len(self._grupos())

    def __iter__(self) -> Iterator[tuple[str, ...]]:
        return iter(self._grupos())

    def __repr__(self) -> str:
        return repr(self._grupos())


# ---------------------------------------------------------------------------------------------------- os tipos
_ANALISE = ".areas.analise"
_OPCOES = ".dados.espectros"

for _tipo in (
    TipoDeVista("tempo", N_("Tempo"), "onda", "tempo", opcoes=f"{_OPCOES}:OpcoesDoTempo", desenhista="tempo"),
    TipoDeVista(
        "espectro",
        N_("Espectro"),
        "espectro",
        "espectro",
        f"{_ANALISE}.vista_espectro:VistaDeEspectro",
        f"{_OPCOES}:OpcoesDoEspectro",
        acao=N_("Abrir o espectro da vista"),
        atalho="Ctrl+E",
        grupo_do_menu=0,
        desenhista="espectro",
    ),
    TipoDeVista(
        "bandas",
        N_("Bandas IEC"),
        "grade",
        "bandas",
        f"{_ANALISE}.vistas_de_mapa:VistaDeBandas",
        f"{_OPCOES}:OpcoesDasBandas",
        N_("As bandas de 200 Hz de 2 a 150 kHz (IEC 61000-4-7, anexo B), em tabela e no tempo."),
        N_("Abrir as bandas IEC da vista"),
        atalho="Ctrl+Shift+B",
        grupo_do_menu=0,
        desenhista="generico",
    ),
    TipoDeVista(
        "espectrograma",
        N_("Espectrograma"),
        "camadas",
        "espectrograma",
        f"{_ANALISE}.vistas_de_mapa:VistaDeEspectrograma",
        f"{_OPCOES}:OpcoesDoEspectrograma",
        N_("O espectro ao longo do tempo, num mapa de cores perceptual; clique para ir ao instante."),
        N_("Abrir o espectrograma da vista"),
        atalho="Ctrl+Shift+E",
        grupo_do_menu=0,
        desenhista="generico",
    ),
    TipoDeVista(
        "harmonicos",
        N_("Harmônicos"),
        "pulso",
        "harmonicos",
        f"{_ANALISE}.vistas_de_mapa:VistaDeHarmonicos",
        f"{_OPCOES}:OpcoesDosHarmonicos",
        N_("Os grupos e subgrupos harmônicos da IEC 61000-4-7, a THD, a THDG e a THDS, em barras e tabela."),
        N_("Abrir os harmônicos da vista"),
        atalho="Ctrl+Shift+H",
        grupo_do_menu=0,
        desenhista="generico",
    ),
    TipoDeVista(
        "sonda",
        N_("Perfis de sonda"),
        "sonda",
        "perfis",
        f"{_ANALISE}.vista_sonda:VistaDePerfis",
        f"{_OPCOES}:OpcoesDaSonda",
        desenhista="generico",
    ),
    TipoDeVista(
        "xy",
        N_("XY"),
        "mira",
        "xy",
        f"{_ANALISE}.vistas_de_analise:VistaDeXY",
        f"{_OPCOES}:OpcoesDoXY",
        N_(
            "Um canal contra o outro (a tensão contra a corrente), com a potência ativa, o fator de potência e "
            "a defasagem."
        ),
        N_("Abrir o XY e a potência da vista"),
        N_("Um traço contra outro (o laço V × I) e a potência pela IEEE 1459"),
        grupo_do_menu=1,
        desenhista="generico",
    ),
    TipoDeVista(
        "histograma",
        N_("Histograma"),
        "regua",
        "histograma",
        f"{_ANALISE}.vistas_de_analise:VistaDeHistograma",
        f"{_OPCOES}:OpcoesDoHistograma",
        N_("A distribuição das amostras do trecho, com as estatísticas (média, desvio, assimetria, curtose)."),
        N_("Abrir o histograma e as estatísticas da vista"),
        N_("A distribuição do traço, a saturação do ADC e as estatísticas do trecho"),
        grupo_do_menu=1,
        desenhista="generico",
    ),
    TipoDeVista(
        "eventos",
        N_("Eventos"),
        "alerta",
        "eventos",
        f"{_ANALISE}.vistas_de_analise:VistaDeEventos",
        f"{_OPCOES}:OpcoesDosEventos",
        N_(
            "Os afundamentos, as elevações, as interrupções, os picos de supraharmônicos, a saturação e as "
            "descontinuidades achados na captura; um clique leva até o evento no tempo."
        ),
        N_("Abrir os eventos da vista"),
        N_(
            "Os afundamentos, as elevações e as interrupções da tensão, os picos de supraharmônicos, a "
            "saturação do ADC e os saltos; um clique mostra o evento no tempo"
        ),
        grupo_do_menu=1,
        desenhista="generico",
    ),
    TipoDeVista(
        "qualidade",
        N_("Qualidade"),
        "raio",
        "qualidade",
        f"{_ANALISE}.vistas_de_analise:VistaDeQualidade",
        f"{_OPCOES}:OpcoesDaQualidade",
        N_(
            "Os índices de 12 ciclos da IEC 61000-4-30 (frequência, RMS, THD, fatores, supraharmônicos), as "
            "janelas com evento marcadas e fora das estatísticas, e os agregados de 150/180 ciclos."
        ),
        N_("Abrir a qualidade de energia da vista"),
        N_(
            "A frequência, o RMS, o THD, o fator K, os fatores de crista e de forma e os supraharmônicos em "
            "janelas de 10/12 ciclos (IEC 61000-4-30), com as estatísticas"
        ),
        grupo_do_menu=1,
        desenhista="generico",
    ),
    TipoDeVista(
        "transferencia",
        N_("Transferência"),
        "link",
        "transferencia",
        f"{_ANALISE}.vistas_de_analise:VistaDeTransferencia",
        f"{_OPCOES}:OpcoesDaTransferencia",
        N_(
            "A função de transferência entre dois canais (o ganho e a fase), com a coerência e o intervalo de "
            "confiança."
        ),
        N_("Abrir a transferência entre dois traços"),
        N_(
            "A função de transferência H₁ de um traço para outro (o ganho e a fase com o intervalo de "
            "confiança) e a coerência"
        ),
        grupo_do_menu=1,
        desenhista="generico",
    ),
    TipoDeVista(
        "metricas",
        N_("Métricas"),
        "chip",
        "metricas",
        f"{_ANALISE}.vistas_de_bancada:VistaDeMetricas",
        f"{_OPCOES}:OpcoesDasMetricas",
        N_("As métricas de bancada do medir_captura: o ruído, a SNR, o SINAD, o ENOB, o SFDR e o jitter."),
        N_("Abrir as métricas de bancada da vista"),
        N_(
            "O tom, o THD, o SINAD, o SNR, o ENOB, o SFDR, o ruído, o jitter e os saltos de fase: as contas do "
            "medir_captura (ME-05)"
        ),
        grupo_do_menu=1,
        desenhista="generico",
    ),
    TipoDeVista(
        "instrumento",
        N_("Instrumento"),
        "onda",
        "instrumento",
        f"{_ANALISE}.vista_instrumento:VistaDeInstrumento",
        f"{_OPCOES}:OpcoesDoInstrumento",
        N_("Os ciclos sobrepostos, como num osciloscópio, com o disparo no cruzamento por zero e a persistência."),
        N_("Abrir o Instrumento da vista"),
        N_(
            "Os traços sobrepostos no disparo de um deles, como num osciloscópio: a escala por divisão, a "
            "persistência e o ciclo médio"
        ),
        grupo_do_menu=1,
        desenhista="generico",
    ),
):
    registrar(_tipo)
del _tipo

__all__ = [
    "COM_FIGURA",
    "DESCRICOES",
    "GENERICOS",
    "ICONES",
    "IDS",
    "OPCOES",
    "SECOES_DA_AJUDA",
    "GruposDoMenu",
    "Ids",
    "N_",
    "PorTipo",
    "TipoDeVista",
    "registrar",
    "remover",
    "resolver",
    "tipo",
    "tipos",
]
