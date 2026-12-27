"""Os objetos livres da página de uma figura (docs/plan-v1.5.md, FIG-03): o que cada um é, sem Qt e sem o desenho (que é
``dados/desenho/formas.py``).

**As medidas são em milímetros do papel**, a partir do canto de cima e da esquerda da página, com o y para baixo. Um objeto
é uma caixa (``x``, ``y``, ``largura``, ``altura``) girada ``giro`` graus em volta do meio dela, no sentido anti-horário.
Os pontos de uma linha ou de um polígono ficam em fração da caixa: mover um objeto só muda ``x`` e ``y``, e mudar o tamanho,
só a caixa.

**Um texto sem largura** (0) tem a caixa do tamanho do que está escrito, e o ``x`` e o ``y`` são o ponto a que ele se
alinha (o meio, num texto centralizado). Com largura, ele quebra a linha nela. O mesmo vale para a legenda e a equação.

**Um texto é feito de trechos** (:class:`Trecho`), cada um com o que muda do estilo do objeto: uma palavra em negrito, uma
cor, um índice.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields, replace
from typing import Any

from .valores_da_figura import ESPESSURA_PT, TAMANHO_PT, FiguraInvalida, booleano, cor_em_hexa, no_intervalo, numeros

TIPOS = {
    "texto": "Texto",
    "linha": "Linha",
    "seta": "Seta",
    "polilinha": "Polilinha",
    "retangulo": "Retângulo",
    "elipse": "Elipse",
    "poligono": "Polígono",
    "chave": "Chave",
    "balao": "Balão",
    "chamada": "Número de chamada",
    "imagem": "Imagem",
    "equacao": "Equação",
    "legenda": "Legenda",
    "qr": "Código QR",
}
"""Os tipos de objeto e o nome de cada um."""
DE_TEXTO = ("texto", "balao", "chamada", "equacao")
"""Os que têm um texto escrito neles."""
DE_PONTOS = ("linha", "seta", "polilinha", "poligono")
"""Os que são feitos de pontos."""
ABERTOS = ("linha", "seta", "polilinha")
"""Os que não têm dentro (e podem ter pontas)."""
DO_TAMANHO_DO_CONTEUDO = ("texto", "equacao", "legenda", "balao")
"""Os que, sem largura, têm a caixa do que levam dentro."""
NA_PROPORCAO = ("imagem", "qr", "chamada")
"""Os que mudam de tamanho sem mudar de forma."""
PONTAS = {"": "sem ponta", "seta": "seta", "aberta": "seta aberta", "circulo": "círculo", "barra": "barra"}
FORMAS_DO_BALAO = {
    "retangulo": "retângulo",
    "arredondado": "cantos redondos",
    "elipse": "elipse",
    "nenhuma": "só o texto",
}
LIGACOES = {"bico": "bico", "linha": "linha", "seta": "seta", "nenhuma": "sem ligação"}
"""Como o balão (e o número de chamada) aponta o alvo."""
ALINHAMENTOS = {"esquerda": "à esquerda", "centro": "no meio", "direita": "à direita"}
VERTICAIS = {"cima": "em cima", "meio": "no meio", "baixo": "embaixo"}
POSICOES = {"": "na linha", "sobre": "sobrescrito", "sub": "subscrito"}
TRACOS_DO_OBJETO = {"-": "contínuo", "--": "tracejado", ":": "pontilhado", "-.": "traço e ponto"}
FAMILIAS_DO_OBJETO = ("", "STIX", "Inter", "DejaVu Sans")
LUGAR_MM = (-5000.0, 10000.0)
LADO_MM = (0.0, 5000.0)
ESPESSURA_DO_OBJETO_PT = (0.0, 100.0)
TINTA = "#1a1a1a"


@dataclass(frozen=True)
class Trecho:
    """Um pedaço do texto e o que muda nele (``None`` ou vazio: o do objeto)."""

    texto: str
    negrito: bool | None = None
    italico: bool | None = None
    cor: str = ""
    tamanho_pt: float = 0.0
    posicao: str = ""  # POSICOES

    def __post_init__(self):
        if not isinstance(self.texto, str):
            raise FiguraInvalida(f"um trecho de texto inválido: {self.texto!r}")
        for nome in ("negrito", "italico"):
            if getattr(self, nome) is not None:
                booleano(getattr(self, nome), f"o {nome} do trecho")
        if self.cor:
            object.__setattr__(self, "cor", cor_em_hexa(self.cor, "a cor do trecho"))
        if self.tamanho_pt:
            object.__setattr__(self, "tamanho_pt", no_intervalo(self.tamanho_pt, TAMANHO_PT, "o tamanho do trecho"))
        if self.posicao not in POSICOES:
            raise FiguraInvalida(f"posição do trecho desconhecida: {self.posicao!r}")

    @property
    def estilo(self) -> tuple:
        """O que o trecho muda, sem o texto (dois vizinhos iguais viram um)."""
        return (self.negrito, self.italico, self.cor, self.tamanho_pt, self.posicao)


def juntar_trechos(trechos) -> tuple[Trecho, ...]:
    """Os trechos sem os vazios, e os vizinhos do mesmo estilo num só."""
    saida: list[Trecho] = []
    for t in trechos:
        if not t.texto:
            continue
        if saida and saida[-1].estilo == t.estilo:
            saida[-1] = replace(saida[-1], texto=saida[-1].texto + t.texto)
        else:
            saida.append(t)
    return tuple(saida)


@dataclass(frozen=True)
class Objeto:
    """Um objeto da página. Os campos de um tipo que outro não usa ficam no padrão."""

    id: str
    tipo: str
    x: float = 10.0
    y: float = 10.0
    largura: float = 40.0
    altura: float = 20.0
    giro: float = 0.0
    nome: str = ""  # o da lista de camadas (vazio: o do tipo ou o do texto)
    travado: bool = False
    oculto: bool = False
    grupo: str = ""  # os de mesmo grupo se escolhem e andam juntos
    opacidade: float = 1.0
    # o traço e o fundo
    cor: str = TINTA
    espessura_pt: float = 1.0  # 0: sem traço
    tracejado: str = "-"
    fundo: str = ""  # vazio: transparente
    fundo2: str = ""  # a segunda cor: um degradê da primeira até ela
    angulo_do_fundo: float = 0.0  # a direção do degradê (0: da esquerda para a direita; 90: de baixo para cima)
    raio_mm: float = 0.0  # os cantos redondos
    sombra: bool = False
    pontos: tuple[tuple[float, float], ...] = ()  # em fração da caixa, o y para baixo
    ponta_inicio: str = ""  # PONTAS
    ponta_fim: str = ""
    # o texto
    trechos: tuple[Trecho, ...] = ()
    familia: str = ""  # vazia: a da figura
    tamanho_pt: float = 0.0  # 0: o do texto da figura
    negrito: bool = False
    italico: bool = False
    cor_do_texto: str = TINTA
    alinhamento: str = "esquerda"
    vertical: str = "cima"
    entrelinha: float = 1.2
    margem_mm: float = 0.0  # entre a borda da caixa e o texto
    # o balão e o número de chamada
    forma: str = "arredondado"  # FORMAS_DO_BALAO
    ligacao: str = "bico"  # LIGACOES
    alvo: tuple[float, float] | None = None  # o que ele aponta (mm da página)
    # a imagem
    arquivo: str = ""
    corte: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # esquerda, cima, direita, baixo (fração)
    # a legenda
    paineis: tuple[str, ...] = ()  # os painéis de que ela mostra os traços (vazio: todos)
    colunas: int = 1

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id:
            raise FiguraInvalida("um objeto sem id")
        if self.tipo not in TIPOS:
            raise FiguraInvalida(f"tipo de objeto desconhecido: {self.tipo!r} (use {', '.join(TIPOS)})")
        self._conferir_o_lugar()
        self._conferir_o_traco()
        self._conferir_o_texto()
        self._conferir_o_resto()

    def _por(self, nome: str, valor) -> None:
        object.__setattr__(self, nome, valor)

    def _oque(self, nome: str) -> str:
        return f"o objeto {self.id}: {nome}"

    def _conferir_o_lugar(self) -> None:
        for nome, intervalo in (("x", LUGAR_MM), ("y", LUGAR_MM), ("largura", LADO_MM), ("altura", LADO_MM)):
            self._por(nome, round(no_intervalo(getattr(self, nome), intervalo, self._oque(nome)), 4))
        giro = numeros((self.giro,), 1, self._oque("o giro"))[0]
        giro = math.remainder(giro, 360.0)
        self._por("giro", round(180.0 if giro == -180.0 else giro, 3) + 0.0)
        for nome in ("travado", "oculto", "sombra", "negrito", "italico"):
            booleano(getattr(self, nome), self._oque(nome))
        for nome in ("nome", "grupo", "arquivo"):
            if not isinstance(getattr(self, nome), str):
                raise FiguraInvalida(f"{self._oque(nome)} inválido: {getattr(self, nome)!r}")
        self._por("opacidade", no_intervalo(self.opacidade, (0.0, 1.0), self._oque("a opacidade")))

    def _conferir_o_traco(self) -> None:
        for nome in ("cor", "cor_do_texto", "fundo", "fundo2"):
            valor = getattr(self, nome)
            if valor or nome in ("cor", "cor_do_texto"):
                self._por(nome, cor_em_hexa(valor, self._oque(nome)))
        self._por(
            "espessura_pt", no_intervalo(self.espessura_pt, ESPESSURA_DO_OBJETO_PT, self._oque("a espessura do traço"))
        )
        self._por("angulo_do_fundo", numeros((self.angulo_do_fundo,), 1, self._oque("o ângulo do fundo"))[0])
        self._por("raio_mm", no_intervalo(self.raio_mm, LADO_MM, self._oque("o raio dos cantos")))
        for nome, opcoes in (
            ("tracejado", TRACOS_DO_OBJETO),
            ("ponta_inicio", PONTAS),
            ("ponta_fim", PONTAS),
            ("forma", FORMAS_DO_BALAO),
            ("ligacao", LIGACOES),
            ("alinhamento", ALINHAMENTOS),
            ("vertical", VERTICAIS),
            ("familia", FAMILIAS_DO_OBJETO),
        ):
            if getattr(self, nome) not in opcoes:
                raise FiguraInvalida(f"{self._oque(nome)} desconhecido: {getattr(self, nome)!r}")
        pontos = tuple(numeros(p, 2, self._oque("um ponto")) for p in self.pontos)
        if self.tipo in DE_PONTOS and len(pontos) < (3 if self.tipo == "poligono" else 2):
            raise FiguraInvalida(f"o objeto {self.id} tem pontos de menos: {len(pontos)}")
        self._por("pontos", tuple((round(a, 6), round(b, 6)) for a, b in pontos))

    def _conferir_o_texto(self) -> None:
        if not all(isinstance(t, Trecho) for t in self.trechos):
            raise FiguraInvalida(f"o objeto {self.id}: os trechos do texto são inválidos")
        self._por("trechos", juntar_trechos(self.trechos))
        if self.tamanho_pt:
            self._por("tamanho_pt", no_intervalo(self.tamanho_pt, TAMANHO_PT, self._oque("o tamanho do texto (pt)")))
        self._por("entrelinha", no_intervalo(self.entrelinha, (0.5, 4.0), self._oque("a entrelinha")))
        self._por("margem_mm", no_intervalo(self.margem_mm, (0.0, 500.0), self._oque("a margem")))

    def _conferir_o_resto(self) -> None:
        if self.alvo is not None:
            a = numeros(self.alvo, 2, self._oque("o alvo"))
            self._por("alvo", (round(a[0], 4), round(a[1], 4)))
        corte = numeros(self.corte, 4, self._oque("o corte"))
        if min(corte) < 0 or corte[0] + corte[2] >= 0.99 or corte[1] + corte[3] >= 0.99:
            raise FiguraInvalida(f"o objeto {self.id}: o corte não deixa imagem: {self.corte!r}")
        self._por("corte", tuple(round(v, 4) for v in corte))
        if not all(isinstance(p, str) and p for p in self.paineis):
            raise FiguraInvalida(f"o objeto {self.id}: os painéis da legenda são inválidos")
        self._por("paineis", tuple(self.paineis))
        if isinstance(self.colunas, bool) or not isinstance(self.colunas, int) or not 1 <= self.colunas <= 12:
            raise FiguraInvalida(f"o objeto {self.id}: as colunas vão de 1 a 12: {self.colunas!r}")

    # ------------------------------------------------------------------ ler e mudar

    @property
    def texto(self) -> str:
        return "".join(t.texto for t in self.trechos)

    @property
    def automatico(self) -> bool:
        """Se a caixa é a do que ele leva dentro."""
        return self.tipo in DO_TAMANHO_DO_CONTEUDO and self.largura == 0.0

    @property
    def rotulo(self) -> str:
        """O nome na lista de camadas."""
        if self.nome:
            return self.nome
        texto = " ".join(self.texto.split())
        if texto and self.tipo == "chamada":
            return f"{TIPOS[self.tipo]} {texto}"
        if texto and self.tipo in DE_TEXTO:
            return texto if len(texto) <= 40 else texto[:39].rstrip() + "…"
        return TIPOS[self.tipo]

    def com(self, **mudancas) -> Objeto:
        return replace(self, **mudancas)

    def com_texto(self, texto: str) -> Objeto:
        """O mesmo objeto com ``texto``, sem os estilos misturados (o do primeiro trecho fica)."""
        primeiro = self.trechos[0] if self.trechos else Trecho("")
        return replace(self, trechos=(replace(primeiro, texto=texto),))

    def movido(self, dx: float, dy: float, *, com_o_alvo: bool = False) -> Objeto:
        alvo = self.alvo
        if com_o_alvo and alvo is not None:
            alvo = (alvo[0] + dx, alvo[1] + dy)
        return replace(self, x=self.x + dx, y=self.y + dy, alvo=alvo)

    def pontos_mm(self) -> list[tuple[float, float]]:
        """Os pontos na página, sem o giro."""
        return [(self.x + fx * self.largura, self.y + fy * self.altura) for fx, fy in self.pontos]

    def com_os_pontos(self, pontos) -> Objeto:
        """O mesmo objeto passando por ``pontos`` (mm da página): a caixa é a deles, e o giro volta a zero."""
        xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
        x, y, largura, altura = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
        fracoes = tuple(
            ((px - x) / largura if largura > 1e-9 else 0.0, (py - y) / altura if altura > 1e-9 else 0.0)
            for px, py in pontos
        )
        return replace(self, x=x, y=y, largura=largura, altura=altura, pontos=fracoes, giro=0.0)


# ------------------------------------------------------------------ os que nascem

TRIANGULO = ((0.5, 0.0), (1.0, 1.0), (0.0, 1.0))
LOSANGO = ((0.5, 0.0), (1.0, 0.5), (0.5, 1.0), (0.0, 0.5))
HEXAGONO = ((0.25, 0.0), (0.75, 0.0), (1.0, 0.5), (0.75, 1.0), (0.25, 1.0), (0.0, 0.5))
ESTRELA = tuple(
    (
        round(0.5 + (0.5 if k % 2 == 0 else 0.2) * math.sin(math.pi * k / 5), 6),
        round(0.5 - (0.5 if k % 2 == 0 else 0.2) * math.cos(math.pi * k / 5), 6),
    )
    for k in range(10)
)
_NASCEM: dict[str, dict[str, Any]] = {
    "texto": {"largura": 0.0, "altura": 0.0, "trechos": (Trecho("Texto"),)},
    "linha": {"altura": 0.0, "pontos": ((0.0, 0.0), (1.0, 0.0))},
    "seta": {"altura": 0.0, "pontos": ((0.0, 0.0), (1.0, 0.0)), "ponta_fim": "seta"},
    "polilinha": {"pontos": ((0.0, 1.0), (0.33, 0.0), (0.66, 1.0), (1.0, 0.0))},
    "poligono": {"pontos": TRIANGULO},
    "chave": {"altura": 5.0},
    "balao": {
        "largura": 0.0,
        "altura": 0.0,
        "trechos": (Trecho("Balão"),),
        "fundo": "#ffffff",
        "raio_mm": 1.5,
        "margem_mm": 2.0,
        "alinhamento": "centro",
        "vertical": "meio",
    },
    "chamada": {
        "largura": 7.0,
        "altura": 7.0,
        "trechos": (Trecho("1"),),
        "forma": "elipse",
        "ligacao": "linha",
        "fundo": TINTA,
        "cor_do_texto": "#ffffff",
        "negrito": True,
        "alinhamento": "centro",
        "vertical": "meio",
    },
    "imagem": {"espessura_pt": 0.0},
    "equacao": {"largura": 0.0, "altura": 0.0, "trechos": (Trecho(r"P = \frac{V^2}{R}"),)},
    "legenda": {"largura": 0.0, "altura": 0.0, "espessura_pt": 0.0, "margem_mm": 1.0},
    "qr": {"largura": 20.0, "trechos": (Trecho("https://"),), "espessura_pt": 0.0, "fundo": "#ffffff"},
}
"""O que cada tipo tem de diferente ao nascer."""


def novo(tipo: str, id: str, x: float, y: float, **campos) -> Objeto:
    """Um objeto de ``tipo`` com o jeito de fábrica dele, no lugar ``(x, y)`` (mm)."""
    nasce = {**_NASCEM.get(tipo, {}), **campos}
    if tipo in ("qr", "chamada") and "largura" in campos:  # estes são sempre quadrados
        nasce["altura"] = campos.get("altura", campos["largura"])
    return Objeto(id, tipo, x, y, **nasce)


# ------------------------------------------------------------------ o arquivo de projeto

_PADROES = {c.name: c.default for c in fields(Objeto)}
_SEMPRE = ("id", "tipo", "x", "y", "largura", "altura")
_PADROES_DO_TRECHO = {c.name: c.default for c in fields(Trecho)}


def _simples(valor):
    if isinstance(valor, tuple):
        return [_simples(v) for v in valor]
    return valor


def _trecho_para_dict(t: Trecho) -> dict:
    return {n: v for n in _PADROES_DO_TRECHO if (v := getattr(t, n)) != _PADROES_DO_TRECHO[n] or n == "texto"}


def para_dict(o: Objeto) -> dict:
    """O objeto para o JSON: o lugar e o que saiu do padrão."""
    d: dict[str, Any] = {}
    for nome, padrao in _PADROES.items():
        valor = getattr(o, nome)
        if nome in _SEMPRE or valor != padrao:
            d[nome] = [_trecho_para_dict(t) for t in valor] if nome == "trechos" else _simples(valor)
    return d


def _tupla(valor):
    return tuple(_tupla(v) for v in valor) if isinstance(valor, list) else valor


def de_dict(dados, onde: str) -> Objeto:
    """O objeto de um JSON já lido (``onde``: "o objeto 2 de a figura 1", para as mensagens)."""
    if not isinstance(dados, dict):
        raise FiguraInvalida(f"{onde} não é um objeto do JSON")
    if desconhecidos := sorted(set(dados) - set(_PADROES)):
        raise FiguraInvalida(f"{onde} tem campos desconhecidos: {', '.join(desconhecidos)}")
    if "id" not in dados or "tipo" not in dados:
        raise FiguraInvalida(f"{onde} não diz o id ou o tipo")
    campos: dict[str, Any] = {n: _tupla(v) for n, v in dados.items() if n != "trechos"}
    trechos = dados.get("trechos", [])
    if not isinstance(trechos, list) or not all(isinstance(t, dict) and "texto" in t for t in trechos):
        raise FiguraInvalida(f"o texto de {onde} é inválido")
    try:
        return Objeto(**campos, trechos=tuple(Trecho(**t) for t in trechos))
    except TypeError as erro:
        raise FiguraInvalida(f"{onde} é inválido: {erro}") from None


def do_texto_livre(d: dict, largura_mm: float, altura_mm: float, eixo_pt: float, onde: str) -> Objeto:
    """O texto livre das versões 1.1 a 1.4 (na fração da página, com o y para cima; ``seta``, a ponta dela) como objeto: um
    texto no mesmo lugar ou, com a seta, um balão sem forma que aponta com ela."""
    conhecidos = {"id", "texto", "x", "y", "tamanho_pt", "negrito", "cor", "seta"}
    if not isinstance(d, dict) or set(d) - conhecidos or "id" not in d or not isinstance(d.get("texto", ""), str):
        raise FiguraInvalida(f"{onde} é inválido")
    x, y = numeros((d.get("x", 0.5), d.get("y", 0.03)), 2, onde)
    cor = d.get("cor") or "#000000"
    campos: dict[str, Any] = {
        "x": x * largura_mm,
        "y": (1.0 - y) * altura_mm,
        "largura": 0.0,
        "altura": 0.0,
        "trechos": (Trecho(d.get("texto", "")),),
        "tamanho_pt": d.get("tamanho_pt", 0.0),
        "negrito": d.get("negrito", False),
        "cor": cor,
        "cor_do_texto": cor,
        "alinhamento": "centro",
        "vertical": "meio",
    }
    if d.get("seta") is None:
        return Objeto(d["id"], "texto", **campos)
    sx, sy = numeros(d["seta"], 2, onde)
    return Objeto(
        d["id"],
        "balao",
        **campos,
        forma="nenhuma",
        ligacao="seta",
        alvo=(sx * largura_mm, (1.0 - sy) * altura_mm),
        espessura_pt=round(eixo_pt * 1.4, 3),
    )


__all__ = [
    "ABERTOS",
    "ALINHAMENTOS",
    "DE_PONTOS",
    "DE_TEXTO",
    "DO_TAMANHO_DO_CONTEUDO",
    "ESPESSURA_PT",
    "ESTRELA",
    "FORMAS_DO_BALAO",
    "HEXAGONO",
    "LIGACOES",
    "LOSANGO",
    "NA_PROPORCAO",
    "PONTAS",
    "POSICOES",
    "TIPOS",
    "TRACOS_DO_OBJETO",
    "TRIANGULO",
    "VERTICAIS",
    "Objeto",
    "Trecho",
    "de_dict",
    "do_texto_livre",
    "juntar_trechos",
    "novo",
    "para_dict",
]
