"""A aparência de um traço (docs/plan-v1.5.md, TRA-01): a cor, a espessura, o traço, o desenho, os marcadores e os
destaques. Fica na receita dele (``dados/receita.py``): a Análise a desenha na tela (``graficos/pincel_do_traco.py``), e a
figura a herda (``dados/desenho/tempo.py``).

Tudo no padrão, o traço é o de sempre: a cor da paleta do tema, 1 px, contínuo. No projeto só vão os campos mudados.
Sem Qt.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, fields, replace
from typing import Any

from .tipos_de_vista import N_

TRACOS = {
    "solido": N_("Contínuo"),
    "tracejado": N_("Tracejado"),
    "pontilhado": N_("Pontilhado"),
    "traco_ponto": N_("Traço e ponto"),
    "traco_longo": N_("Traço longo"),
    "proprio": N_("Um padrão próprio"),
}
PADROES = {
    "solido": (),
    "tracejado": (5.0, 3.0),
    "pontilhado": (1.0, 2.0),
    "traco_ponto": (6.0, 2.5, 1.0, 2.5),
    "traco_longo": (12.0, 4.0),
}
"""O cheio e o vão de cada traço, em espessuras da linha."""
DESENHOS = {
    "linha": N_("Linha"),
    "degraus": N_("Degraus"),
    "pontos": N_("Só pontos"),
    "linha_e_pontos": N_("Linha com pontos"),
    "hastes": N_("Hastes"),
    "area": N_("Área até o zero"),
    "envoltoria": N_("Envoltória"),
}
COM_MARCADORES = ("pontos", "linha_e_pontos", "hastes")
"""Os desenhos com um marcador nas amostras."""
MARCADORES = {
    "circulo": N_("Círculo"),
    "quadrado": N_("Quadrado"),
    "losango": N_("Losango"),
    "triangulo": N_("Triângulo"),
    "x": N_("X"),
    "mais": N_("Mais"),
}
ORDENS = {-1: N_("Atrás dos outros"), 0: N_("Na ordem da lista"), 1: N_("Na frente dos outros")}
ESPESSURA = (1.0, 8.0)
OPACIDADE = (0.1, 1.0)
TAMANHO = (2.0, 16.0)
ESPACAMENTO = (0, 400)
MAXIMO_DO_PADRAO = 8
OPACIDADE_DA_AREA = 0.25
FOLGA_DO_CONTORNO = 1.5
"""O que o contorno passa de cada lado da linha, em px."""
_COR = re.compile(r"^#[0-9a-f]{6}$")


class AparenciaInvalida(ValueError):
    """Um campo fora do que a aparência aceita."""


def _numero(valor, limites: tuple[float, float], o_que: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not limites[0] <= valor <= limites[1]:
        raise AparenciaInvalida(f"{o_que} vai de {limites[0]:g} a {limites[1]:g}: {valor!r}")
    return float(valor)


def _cor(valor, o_que: str) -> str:
    cor = valor.strip().lower() if isinstance(valor, str) else valor
    if not isinstance(cor, str) or (cor and not _COR.match(cor)):
        raise AparenciaInvalida(f"{o_que} é #rrggbb, ou vazia: {valor!r}")
    return cor


def _escolha(valor, opcoes, o_que: str):
    if isinstance(valor, bool) or valor not in opcoes:
        raise AparenciaInvalida(f"{o_que} desconhecido: {valor!r} (use {', '.join(map(str, opcoes))})")
    return valor


def passo_dos_marcadores(px_por_amostra: float, espaco_px: float) -> int:
    """De quantas em quantas amostras vai um marcador, para haver ``espaco_px`` entre eles: 1, 2, 5, 10, 20... Contado da
    amostra 0, o marcador fica na amostra dele quando a janela anda."""
    if px_por_amostra <= 0 or not math.isfinite(px_por_amostra):
        return 1
    precisa = espaco_px / px_por_amostra
    if precisa <= 1:
        return 1
    decada = 10 ** math.floor(math.log10(precisa))
    return int(next(m * decada for m in (1, 2, 5, 10) if m * decada >= precisa * (1 - 1e-9)))


@dataclass(frozen=True)
class AparenciaDoTraco:
    cor: str = ""  # #rrggbb; vazia: a da paleta do tema (o ``cor`` da receita)
    espessura: float = 1.0  # px
    traco: str = "solido"  # TRACOS
    padrao: tuple[float, ...] = ()  # só do "proprio": cheio, vão, cheio, vão..., em espessuras
    opacidade: float = 1.0
    desenho: str = "linha"  # DESENHOS
    marcador: str = "circulo"  # MARCADORES
    tamanho: float = 5.0  # o do marcador, em px
    espacamento: int = 0  # px entre um marcador e outro (0: um em cada amostra, enquanto couber)
    limite: float | None = None  # acima dele (na unidade do traço), a outra cor
    cor_do_limite: str = "#e11d48"
    dos_dois_lados: bool = False  # e também abaixo de −limite
    contorno: bool = False  # um contorno da cor do fundo, para separar os traços sobrepostos
    ordem: int = 0  # ORDENS
    nome_na_curva: bool = False  # o nome na ponta da curva

    def __post_init__(self) -> None:
        definir = object.__setattr__
        definir(self, "cor", _cor(self.cor, "a cor do traço"))
        definir(self, "cor_do_limite", _cor(self.cor_do_limite, "a cor acima do limite") or "#e11d48")
        definir(self, "espessura", _numero(self.espessura, ESPESSURA, "a espessura do traço"))
        definir(self, "opacidade", _numero(self.opacidade, OPACIDADE, "a opacidade do traço"))
        definir(self, "tamanho", _numero(self.tamanho, TAMANHO, "o tamanho do marcador"))
        definir(self, "espacamento", int(_numero(self.espacamento, ESPACAMENTO, "o espaço entre os marcadores")))
        _escolha(self.traco, TRACOS, "o traço")
        _escolha(self.desenho, DESENHOS, "o desenho do traço")
        _escolha(self.marcador, MARCADORES, "o marcador")
        definir(self, "ordem", int(_escolha(self.ordem, ORDENS, "a ordem")))
        if self.limite is not None:
            if isinstance(self.limite, bool) or not isinstance(self.limite, (int, float)):
                raise AparenciaInvalida(f"o limite é um número: {self.limite!r}")
            if not math.isfinite(self.limite):
                raise AparenciaInvalida(f"o limite é um número finito: {self.limite!r}")
            definir(self, "limite", float(self.limite))
        for campo in ("dos_dois_lados", "contorno", "nome_na_curva"):
            if not isinstance(getattr(self, campo), bool):
                raise AparenciaInvalida(f"{campo} é sim ou não: {getattr(self, campo)!r}")
        self._conferir_o_padrao()

    def _conferir_o_padrao(self) -> None:
        if self.traco != "proprio":
            object.__setattr__(self, "padrao", ())
            return
        if not isinstance(self.padrao, (tuple, list)):
            raise AparenciaInvalida(f"o padrão é uma lista de números: {self.padrao!r}")
        padrao = tuple(_numero(v, (0.5, 100.0), "cada trecho do padrão") for v in self.padrao)
        if len(padrao) < 2 or len(padrao) % 2 or len(padrao) > MAXIMO_DO_PADRAO:
            raise AparenciaInvalida("o padrão tem pares de números, o cheio e o vão: de 2 a 8 números")
        object.__setattr__(self, "padrao", padrao)

    def com(self, **mudancas) -> AparenciaDoTraco:
        if mudancas.get("traco") == "proprio" and not mudancas.get("padrao", self.padrao):
            mudancas["padrao"] = self.tracejado or PADROES["tracejado"]
        return replace(self, **mudancas)

    @property
    def tracejado(self) -> tuple[float, ...]:
        """O cheio e o vão, em espessuras (vazio: contínuo)."""
        return self.padrao if self.traco == "proprio" else PADROES[self.traco]

    @property
    def simples(self) -> bool:
        """Se o traço é o de 1 px, contínuo e sem mais nada (só a cor e a ordem podem mudar): o caminho mais rápido."""
        return replace(self, cor="", ordem=0) == _PADRAO

    @property
    def no_espectro(self) -> AparenciaDoTraco:
        """A do mesmo traço no espectro: a cor, a espessura, o tracejado, o contorno e o nome. O desenho, os marcadores e o
        limite são do tempo (o limite está na unidade do sinal, e não em dB)."""
        return replace(self, desenho="linha", limite=None)

    def para_dict(self) -> dict:
        """Só o que não é o padrão."""
        dados = {}
        for f in fields(self):
            valor = getattr(self, f.name)
            if valor != f.default:
                dados[f.name] = list(valor) if isinstance(valor, tuple) else valor
        return dados

    @classmethod
    def de_dict(cls, dados: dict) -> AparenciaDoTraco:
        """A aparência gravada; um campo que esta versão não conhece fica de fora."""
        if not isinstance(dados, dict):
            raise AparenciaInvalida(f"a aparência do traço é inválida: {dados!r}")
        conhecidos = {f.name for f in fields(cls)}
        valores: dict[str, Any] = {
            k: tuple(v) if isinstance(v, list) else v for k, v in dados.items() if k in conhecidos
        }
        return cls(**valores)


_PADRAO = AparenciaDoTraco()

PALETAS = {
    N_("Segura para o daltonismo"): (
        "#0072b2",
        "#d55e00",
        "#009e73",
        "#cc79a7",
        "#e69f00",
        "#56b4e9",
        "#f0e442",
        "#000000",
    ),
    N_("Viva"): ("#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00", "#ffd92f", "#a65628", "#f781bf"),
    N_("Sóbria"): ("#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02", "#a6761d", "#666666"),
}
"""As paletas prontas, além das cores do tema: a de Okabe e Ito, e a Set1 e a Dark2 do ColorBrewer."""

__all__ = [
    "AparenciaDoTraco",
    "AparenciaInvalida",
    "COM_MARCADORES",
    "DESENHOS",
    "MARCADORES",
    "PALETAS",
    "TRACOS",
    "passo_dos_marcadores",
]
