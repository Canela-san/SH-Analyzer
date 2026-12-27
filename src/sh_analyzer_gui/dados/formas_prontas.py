"""As formas prontas do painel de inserir das Figuras (docs/plan-v1.5.md, FIG-03 e FIG-06), sem Qt: cada uma é um tipo de
objeto (``objetos_da_pagina.py``) com os campos em que ela difere do de fábrica."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .figura import Figura
from .objetos_da_pagina import ESTRELA, HEXAGONO, LOSANGO, TRIANGULO, Trecho


def N_(texto: str) -> str:
    """Marca o texto para a tradução (a interface o traduz com ``idioma.t``; aqui não se importa o Qt)."""
    return texto


@dataclass(frozen=True)
class FormaPronta:
    """``letra``: o tamanho do texto, em vezes o texto da figura (0: o dela). ``palavras``: o que mais a busca acha."""

    id: str
    grupo: str
    nome: str
    tipo: str
    campos: dict = field(default_factory=dict)
    letra: float = 0.0
    palavras: str = ""

    def campos_na(self, figura: Figura) -> dict:
        """Os campos dela numa figura: o título de um banner é maior que o de uma coluna de artigo."""
        if not self.letra:
            return dict(self.campos)
        return {**self.campos, "tamanho_pt": round(min(self.letra * figura.estilo.texto_pt, 400.0), 1)}


def _bloco(pontas: int) -> tuple[tuple[float, float], ...]:
    """A seta larga, com uma ou duas pontas."""
    direita = ((0.65, 0.25), (0.65, 0.0), (1.0, 0.5), (0.65, 1.0), (0.65, 0.75))
    if pontas == 1:
        return ((0.0, 0.25), *direita, (0.0, 0.75))
    return ((0.35, 0.25), *direita, (0.35, 0.75), (0.35, 1.0), (0.0, 0.5), (0.35, 0.0))


def _regular(lados: int) -> tuple[tuple[float, float], ...]:
    voltas = [2 * math.pi * k / lados for k in range(lados)]
    return tuple((round(0.5 + 0.5 * math.sin(v), 6), round(0.5 - 0.5 * math.cos(v), 6)) for v in voltas)


TEXTO, LINHAS, FORMAS, ANOTAR, OUTROS = (
    N_("Texto"),
    N_("Linhas e setas"),
    N_("Formas"),
    N_("Anotar"),
    N_("Outros"),
)
GRUPOS = (TEXTO, LINHAS, FORMAS, ANOTAR, OUTROS)
PRONTAS: tuple[FormaPronta, ...] = (
    FormaPronta(
        "titulo",
        TEXTO,
        N_("Título"),
        "texto",
        {"trechos": (Trecho("Título"),), "negrito": True},
        2.4,
        "título cabeçalho",
    ),
    FormaPronta("subtitulo", TEXTO, N_("Subtítulo"), "texto", {"trechos": (Trecho("Subtítulo"),)}, 1.5),
    FormaPronta("texto", TEXTO, N_("Texto"), "texto", {}, 0.0, "nota legenda"),
    FormaPronta(
        "caixa",
        TEXTO,
        N_("Caixa"),
        "texto",
        {"trechos": (Trecho("Texto"),), "fundo": "#eef4fa", "margem_mm": 3.0, "raio_mm": 1.5, "largura": 60.0},
        0.0,
        "parágrafo quadro texto",
    ),
    FormaPronta("equacao", TEXTO, N_("Equação"), "equacao", {}, 0.0, "fórmula latex matemática"),
    FormaPronta("linha", LINHAS, N_("Linha"), "linha", {}, 0.0, "reta traço"),
    FormaPronta("tracejada", LINHAS, N_("Tracejada"), "linha", {"tracejado": "--"}, 0.0, "linha reta"),
    FormaPronta("seta", LINHAS, N_("Seta"), "seta", {}, 0.0, "flecha"),
    FormaPronta("seta_dupla", LINHAS, N_("Seta dupla"), "seta", {"ponta_inicio": "seta"}, 0.0, "cota medida distância"),
    FormaPronta("polilinha", LINHAS, N_("Quebrada"), "polilinha", {}, 0.0, "linha polilinha caminho pontos"),
    FormaPronta("chave", LINHAS, N_("Chave"), "chave", {}, 0.0, "grupo intervalo"),
    FormaPronta("retangulo", FORMAS, N_("Retângulo"), "retangulo", {}, 0.0, "quadrado caixa"),
    FormaPronta(
        "arredondado", FORMAS, N_("Arredondado"), "retangulo", {"raio_mm": 3.0}, 0.0, "retângulo cartão cantos redondos"
    ),
    FormaPronta("elipse", FORMAS, N_("Elipse"), "elipse", {}, 0.0, "círculo oval"),
    FormaPronta("triangulo", FORMAS, N_("Triângulo"), "poligono", {"pontos": TRIANGULO}),
    FormaPronta("losango", FORMAS, N_("Losango"), "poligono", {"pontos": LOSANGO}, 0.0, "decisão"),
    FormaPronta("hexagono", FORMAS, N_("Hexágono"), "poligono", {"pontos": HEXAGONO}),
    FormaPronta("pentagono", FORMAS, N_("Pentágono"), "poligono", {"pontos": _regular(5)}),
    FormaPronta("estrela", FORMAS, N_("Estrela"), "poligono", {"pontos": ESTRELA}),
    FormaPronta("seta_larga", FORMAS, N_("Seta larga"), "poligono", {"pontos": _bloco(1)}, 0.0, "bloco flecha"),
    FormaPronta(
        "seta_larga_dupla", FORMAS, N_("Larga dupla"), "poligono", {"pontos": _bloco(2)}, 0.0, "seta bloco flecha"
    ),
    FormaPronta("poligono", FORMAS, N_("Polígono"), "poligono", {}, 0.0, "pontos forma"),
    FormaPronta("balao", ANOTAR, N_("Balão"), "balao", {}, 0.0, "comentário fala"),
    FormaPronta("balao_redondo", ANOTAR, N_("Balão oval"), "balao", {"forma": "elipse"}, 0.0, "comentário fala"),
    FormaPronta(
        "texto_com_seta",
        ANOTAR,
        N_("Com seta"),
        "balao",
        {"forma": "nenhuma", "ligacao": "seta", "fundo": ""},
        0.0,
        "texto seta nota",
    ),
    FormaPronta("chamada", ANOTAR, N_("Número"), "chamada", {}, 0.0, "chamada marca item"),
    FormaPronta("legenda", OUTROS, N_("Legenda"), "legenda", {}, 0.0, "traços curvas cores"),
    FormaPronta("qr", OUTROS, N_("Código QR"), "qr", {}, 0.0, "link endereço site"),
    FormaPronta("imagem", OUTROS, N_("Imagem"), "imagem", {}, 0.0, "foto figura arquivo logotipo"),
)


def pronta(id_: str) -> FormaPronta:
    return next(f for f in PRONTAS if f.id == id_)


__all__ = ["GRUPOS", "PRONTAS", "FormaPronta", "pronta"]
