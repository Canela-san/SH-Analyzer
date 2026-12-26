"""Os tokens do sistema de design: as cores, os tamanhos e os espaços dos dois temas (docs/gui-plan.md, 12.2 a 12.5).

Definidos uma vez, aqui; a ``QPalette`` e o QSS (``aplicar.py``) e os mockups (``docs/gui-mockups/tema.css``) usam
os mesmos valores, e ``tests/dados/test_tema.py`` confere que o CSS dos mockups não divergiu e que as cores passam nas
contas de contraste e de daltonismo (``cores.py``).

Sem Qt: roda e se testa sem interface.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class Tema:
    """As cores de um tema (``#rrggbb``). Os nomes são os do CSS dos mockups, com ``_`` no lugar de ``-``."""

    nome: str
    fundo: str  # a janela
    superficie: str  # painéis
    elevada: str  # menus, popovers, cartões em destaque
    afundada: str  # a área dos dados (gráficos, terminal, campos)
    borda: str
    borda_forte: str
    texto: str
    texto2: str  # rótulos, unidades, eixos
    mudo: str  # dicas e metadados
    acento: str  # seleção, foco, ação principal
    acento_texto: str  # texto sobre o acento
    destaque: str  # cursores, marcadores, medidas destacadas
    destaque_texto: str
    ok: str
    aviso: str
    erro: str
    grade: str
    grade_forte: str
    eixo: str
    tracos: tuple[str, ...]  # as 6 cores dos traços, na ordem fixa (12.3)
    ansi: tuple[str, ...]  # as 16 cores do terminal da placa (preto, vermelho, verde, amarelo, azul, magenta,
    # ciano, branco, e as 8 claras), legíveis sobre a ``afundada``
    escuro: bool

    @property
    def tokens(self) -> dict[str, str]:
        """As cores como ``nome -> valor`` (sem os traços nem os campos que não são cores)."""
        return {
            f.name: getattr(self, f.name) for f in fields(self) if f.name not in ("nome", "tracos", "ansi", "escuro")
        }


ESCURO = Tema(
    nome="escuro",
    fundo="#0f1a2e",
    superficie="#16243b",
    elevada="#1d2e4a",
    afundada="#0c1526",
    borda="#2a3d5a",
    borda_forte="#3a5072",
    texto="#e6edf6",
    texto2="#9fb0c8",
    mudo="#7d8fa9",
    acento="#7dd3fc",
    acento_texto="#0c1526",
    destaque="#fbbf24",
    destaque_texto="#1a1205",
    ok="#4ade80",
    aviso="#fb923c",
    erro="#f87171",
    grade="#1c2a42",
    grade_forte="#26385a",
    eixo="#9fb0c8",
    tracos=("#7dd3fc", "#fbbf24", "#fb7185", "#818cf8", "#34d399", "#e879f9"),
    ansi=(
        "#2a3d5a",
        "#f87171",
        "#4ade80",
        "#fbbf24",
        "#60a5fa",
        "#e879f9",
        "#22d3ee",
        "#cbd5e1",
        "#7d8fa9",
        "#fca5a5",
        "#86efac",
        "#fde68a",
        "#93c5fd",
        "#f0abfc",
        "#67e8f9",
        "#f8fafc",
    ),
    escuro=True,
)

CLARO = Tema(
    nome="claro",
    fundo="#f3f5f9",
    superficie="#ffffff",
    elevada="#ffffff",
    afundada="#ffffff",
    borda="#d5dce6",
    borda_forte="#b8c3d3",
    texto="#0f172a",
    texto2="#4b5b73",
    mudo="#64748b",
    acento="#0369a1",
    acento_texto="#ffffff",
    destaque="#b45309",
    destaque_texto="#ffffff",
    ok="#15803d",
    aviso="#c2410c",
    erro="#b91c1c",
    grade="#e9eef4",
    grade_forte="#d5dce6",
    eixo="#4b5b73",
    tracos=("#0284c7", "#d97706", "#be123c", "#3730a3", "#047857", "#c026d3"),
    ansi=(
        "#0f172a",
        "#b91c1c",
        "#15803d",
        "#a16207",
        "#1d4ed8",
        "#a21caf",
        "#0e7490",
        "#cbd5e1",
        "#64748b",
        "#dc2626",
        "#166534",
        "#92400e",
        "#2563eb",
        "#c026d3",
        "#155e75",
        "#f1f5f9",
    ),
    escuro=False,
)

TEMAS = {"escuro": ESCURO, "claro": CLARO}

# A cor de acento e o alto contraste (docs/gui-melhorias.md, seção 2): variações dos dois temas, montadas por
# :func:`variante`. Os testes conferem as mesmas contas dos temas (o texto sobre a superfície, o texto sobre o acento).
ACENTOS = {
    "ceu": (("#7dd3fc", "#0c1526"), ("#0369a1", "#ffffff")),
    "indigo": (("#a5b4fc", "#0c1526"), ("#4338ca", "#ffffff")),
    "violeta": (("#c4b5fd", "#0c1526"), ("#6d28d9", "#ffffff")),
    "rosa": (("#f9a8d4", "#0c1526"), ("#be185d", "#ffffff")),
    "esmeralda": (("#6ee7b7", "#0c1526"), ("#047857", "#ffffff")),
    "grafite": (("#cbd5e1", "#0c1526"), ("#334155", "#ffffff")),
}
"""O acento de cada nome, ``((no escuro, o texto sobre ele), (no claro, o texto sobre ele))``; o céu é o da marca.
Sem o âmbar: ele é a cor do destaque (os cursores e os marcadores)."""
NOMES_DOS_ACENTOS = {
    "ceu": "Céu",
    "indigo": "Índigo",
    "violeta": "Violeta",
    "rosa": "Rosa",
    "esmeralda": "Esmeralda",
    "grafite": "Grafite",
}

CONTRASTES = ("sistema", "normal", "alto")

_ALTO_CONTRASTE = {
    True: {
        "fundo": "#000000",
        "superficie": "#0a0a0a",
        "elevada": "#141414",
        "afundada": "#000000",
        "borda": "#8a8a8a",
        "borda_forte": "#ffffff",
        "texto": "#ffffff",
        "texto2": "#f0f0f0",
        "mudo": "#d0d0d0",
        "destaque_texto": "#000000",
        "aviso": "#fdba74",
        "erro": "#fca5a5",
        "grade": "#333333",
        "grade_forte": "#5c5c5c",
        "eixo": "#ffffff",
    },
    False: {
        "fundo": "#ffffff",
        "superficie": "#ffffff",
        "elevada": "#ffffff",
        "afundada": "#ffffff",
        "borda": "#5c5c5c",
        "borda_forte": "#000000",
        "texto": "#000000",
        "texto2": "#1a1a1a",
        "mudo": "#333333",
        "ok": "#166534",
        "aviso": "#9a3412",
        "erro": "#991b1b",
        "grade": "#d0d0d0",
        "grade_forte": "#8a8a8a",
        "eixo": "#000000",
    },
}
"""O alto contraste: o fundo preto (ou branco), o texto branco (ou preto), as bordas e a grade bem marcadas; os
traços e o acento ficam os do tema (sobre o fundo puro, o contraste deles só sobe)."""


def variante(base: Tema, acento: str = "ceu", alto_contraste: bool = False) -> Tema:
    """O tema ``base`` (o escuro ou o claro) com a cor de ``acento`` e, se pedido, o alto contraste. Sem mudança
    nenhuma, devolve o próprio ``base``."""
    if acento not in ACENTOS:
        raise ValueError(f"acento desconhecido: {acento!r} (use {', '.join(ACENTOS)})")
    if acento == "ceu" and not alto_contraste:
        return base
    cor, texto = ACENTOS[acento][0 if base.escuro else 1]
    mudancas = dict(_ALTO_CONTRASTE[base.escuro]) if alto_contraste else {}
    mudancas.update(acento=cor, acento_texto=texto)
    sufixo = ("_alto_contraste" if alto_contraste else "") + ("" if acento == "ceu" else f"_{acento}")
    return replace(base, nome=base.nome + sufixo, **mudancas)


NOMES_DOS_TRACOS = ("céu", "âmbar", "rosa", "índigo", "esmeralda", "fúcsia")
"""O matiz de cada posição da paleta: a cor muda de tom entre os temas, nunca de matiz (o traço 1 é sempre o céu)."""

# Tipografia (12.4): tamanhos em pontos-pixel lógicos.
FONTE_INTERFACE = "Inter"
FONTE_MONO = "JetBrains Mono"
TAMANHOS = {"legenda": 11, "secundario": 12, "corpo": 13, "titulo_painel": 15, "secao": 18, "tela": 22}

# Espaço e forma (12.5): a grade de 4 px e os raios.
ESPACOS = (4, 8, 12, 16, 24, 32)
RAIOS = {"campo": 6, "cartao_pequeno": 8, "cartao": 10, "flutuante": 12}
ALTURA_LINHA = {"compacta": 26, "confortavel": 32}


def cor_da_receita(receita, tema: Tema) -> str:
    """A cor de um traço do projeto: a escolhida na aparência dele ou, sem uma, a da paleta do tema."""
    return cor_do_traco(receita.tinta, tema)[0]


def cor_do_traco(indice: int | str, tema: Tema) -> tuple[str, bool]:
    """A cor do traço ``indice`` (0, 1, 2...) e se ele é tracejado: do 7º em diante, os matizes se repetem
    tracejados (12.3) -- nunca uma cor inventada. A cor que o usuário escolheu (#rrggbb, a ``tinta`` da receita) vale
    como está."""
    if isinstance(indice, str):
        return indice, False
    return tema.tracos[indice % len(tema.tracos)], indice >= len(tema.tracos)
