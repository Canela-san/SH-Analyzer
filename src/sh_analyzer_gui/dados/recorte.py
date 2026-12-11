"""O recorte de uma captura no projeto (DAD-01 do docs/master-plan.md), sem Qt: o que anda no tempo quando a captura
inteira dá lugar a um trecho dela. A gravação é a da ``supraharmonicos.api`` (``recortar_captura``).

O tempo 0 da captura nova é o começo do trecho. **Uma vista só com traços dela** anda junto: o que estava em 1 805 s passa
para 5 s, com a janela, os cursores e as anotações. **Uma vista com traços de outras capturas** fica como está, porque as
outras não mudaram: ali, quem anda é o traço recortado, no deslocamento dele. Nos dois casos, o que se via continua na
tela, e os traços continuam alinhados.

Uma anotação inteira fora do trecho não tem mais o que apontar: ela sai da vista (o Desfazer a devolve), e o diálogo a
lista antes. Os traços de um canal que não ficou também saem.

**Repartir** (DAD-02: dividir, ou tirar um trecho do meio) põe várias capturas no lugar de uma. O tempo das vistas fica, e
cada parte continua onde estava: entre elas, o que saiu aparece como um vazio. As pontas nunca são coladas, porque a
emenda quebraria a fase e inventaria supraharmônicos."""

from __future__ import annotations

from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from supraharmonicos.api import trechos_ruins

from .anotacoes import Anotacao
from .figura import Painel
from .projeto import VistaSalva
from .receita import ReceitaDoTraco

VISTAS_NO_TEMPO = ("tempo", "bandas", "espectrograma", "eventos", "qualidade")
"""Os tipos de vista com o eixo x no tempo da captura (os limites de um painel delas são em segundos)."""


@dataclass(frozen=True)
class TrechoRecortado:
    """A fonte que saiu, a que entrou, e o começo e a duração do trecho (s, no tempo da que saiu)."""

    de: str
    para: str
    inicio_s: float
    duracao_s: float
    canais: frozenset[int] | None = None  # os que ficaram; None: todos

    def sai(self, receita: ReceitaDoTraco) -> bool:
        """Se o traço é de um canal da captura que não ficou."""
        return receita.fonte == self.de and self.canais is not None and receita.canal not in self.canais

    def andar(self, fontes: Iterable[str]) -> float:
        """Quanto anda (s) uma vista com traços dessas ``fontes``: só a que tem todos da captura recortada anda."""
        return -self.inicio_s if set(fontes) == {self.de} else 0.0

    def receita(self, receita: ReceitaDoTraco, andar: float) -> ReceitaDoTraco:
        """A receita de um traço numa vista que andou ``andar``."""
        if receita.fonte != self.de:
            return receita
        anda = self.inicio_s + andar  # 0 numa vista que andou inteira: o deslocamento fica exato
        return replace(receita, fonte=self.para, deslocamento_s=receita.deslocamento_s + anda)

    def ruins(self, trechos: Iterable[tuple[float, float]]) -> tuple[tuple[float, float], ...]:
        """Os trechos marcados como ruins na captura de antes que estão na nova, no tempo dela."""
        dentro = trechos_ruins.dentro(trechos, self.inicio_s, self.inicio_s + self.duracao_s)
        return tuple((a - self.inicio_s, b - self.inicio_s) for a, b in dentro)

    def anotacao(self, a: Anotacao, andar: float) -> Anotacao | None:
        """A anotação numa vista que andou ``andar``; ``None`` se ela ficou inteira fora do trecho."""
        if not andar:
            return a
        andou = a.movida(andar)
        if a.tipo == "nivel":  # uma linha na horizontal: o x é só o do texto
            return andou
        x0, x1, _y0, _y1 = andou.limites()
        return None if x1 < 0 or x0 > self.duracao_s else andou

    def anotacoes(self, anotacoes: Iterable[Anotacao], andar: float) -> tuple[Anotacao, ...]:
        return tuple(nova for a in anotacoes if (nova := self.anotacao(a, andar)) is not None)

    def de_fora(self, anotacoes: Iterable[Anotacao], andar: float) -> tuple[Anotacao, ...]:
        """As anotações que saem com o recorte."""
        return tuple(a for a in anotacoes if self.anotacao(a, andar) is None)

    def janela(self, janela: tuple[float, float], andar: float) -> tuple[float, float]:
        """A janela de uma vista que andou ``andar``, cortada na captura nova; sem nada dela, a captura nova inteira."""
        if not andar:
            return janela
        a, b = max(0.0, janela[0] + andar), min(self.duracao_s, janela[1] + andar)
        return (a, b) if b > a else (0.0, self.duracao_s)

    def cursores(self, cursores: Iterable[float], andar: float) -> list[float]:
        """Os cursores de uma vista que andou ``andar``; os de fora do trecho vão para a ponta mais perto."""
        if not andar:
            return list(cursores)
        return [min(self.duracao_s, max(0.0, c + andar)) for c in cursores]

    def painel(self, painel: Painel, vistas: Mapping[str, VistaSalva], andares: Mapping[str, float]) -> Painel:
        """Um painel de figura: os limites do x e o detalhe ampliado andam com a vista; a cópia congelada anda como uma
        vista à parte. ``andares``: quanto andou cada vista do projeto."""
        congelado = painel.congelado
        if congelado is not None:
            fontes = [t.receita.fonte for t in congelado.tracos]
            if self.de not in fontes:
                return painel
            andar = self.andar(fontes) if congelado.tipo == "tempo" else 0.0
            congelado = replace(
                congelado,
                tracos=tuple(
                    replace(t, receita=self.receita(t.receita, andar))
                    for t in congelado.tracos
                    if not self.sai(t.receita)
                ),
                anotacoes=self.anotacoes(congelado.anotacoes, andar),
            )
            painel = replace(painel, congelado=congelado)
        else:
            vista = vistas.get(painel.vista or "")
            if vista is None or vista.tipo not in VISTAS_NO_TEMPO:
                return painel
            andar = andares.get(vista_do_tempo(vista, vistas), 0.0)
        if not andar:
            return painel
        x, inset = painel.limites_x, painel.inset
        if inset is not None:
            inset = replace(inset, limites_x=(inset.limites_x[0] + andar, inset.limites_x[1] + andar))
        return replace(painel, limites_x=None if x is None else (x[0] + andar, x[1] + andar), inset=inset)

    def painel_de_fora(self, painel: Painel) -> bool:
        """Se o painel (já andado) mostra um trecho que não está na captura nova: ele fica sem dados."""
        x = painel.limites_x
        return x is not None and (x[1] <= 0 or x[0] >= self.duracao_s)


def painel_repartido(painel: Painel, partes: Sequence[TrechoRecortado], novo_id: Callable[[], str]) -> Painel:
    """Um painel de figura depois de a captura dele ser repartida: na cópia congelada, cada traço dela vira um por parte.
    O tempo não anda. Um painel ligado a uma vista a segue, e fica como está."""
    congelado = painel.congelado
    de = partes[0].de
    if congelado is None or all(t.receita.fonte != de for t in congelado.tracos):
        return painel
    tracos = [replace(t, receita=partes[0].receita(t.receita, 0.0)) for t in congelado.tracos]
    for i, parte in enumerate(partes[1:], 2):
        tracos += [
            replace(t, id=novo_id(), receita=receita_da_parte(t.receita, parte, i))
            for t in congelado.tracos
            if t.receita.fonte == de
        ]
    return replace(painel, congelado=replace(congelado, tracos=tuple(tracos)))


def receita_da_parte(receita: ReceitaDoTraco, parte: TrechoRecortado, numero: int) -> ReceitaDoTraco:
    """A receita do traço da parte ``numero`` (da 2ª em diante): a mesma cor, na mesma faixa, com o número no nome."""
    nova = parte.receita(receita, 0.0)
    return replace(nova, nome=f"{receita.nome} ({numero})")


def vista_do_tempo(vista: VistaSalva, vistas: Mapping[str, VistaSalva]) -> str:
    """O id da vista de tempo que ``vista`` segue (ela mesma, se é a de tempo; sem uma ligada, a primeira)."""
    if vista.tipo == "tempo":
        return vista.id
    ligada = vista.opcoes.get("vista_de_tempo")
    if ligada:
        return ligada
    return next((v.id for v in vistas.values() if v.tipo == "tempo"), "")


def nome_do_recorte(origem: Path, inicio_s: float, fim_s: float, extensao: str, ocupados: Container[Path] = ()) -> Path:
    """O arquivo sugerido, ao lado do original e sem cair num que existe (ou num dos ``ocupados``, os dos outros recortes
    do mesmo pedido): ``"c 1800-1810 s.bin"``."""

    def curto(s: float) -> str:
        return f"{s:.6f}".rstrip("0").rstrip(".")

    return nome_livre(origem.with_name(f"{origem.stem} {curto(inicio_s)}-{curto(fim_s)} s"), (extensao,), ocupados)


def nome_livre(base: Path, extensoes: Sequence[str], ocupados: Container[Path] = ()) -> Path:
    """``base`` com a primeira das ``extensoes``, ou com um número no fim, sem que nenhuma delas exista."""
    n = 1
    while True:
        nomes = [base.with_name(base.name + ("" if n == 1 else f" ({n})") + e) for e in extensoes]
        if not any(nome.exists() or nome in ocupados for nome in nomes):
            return nomes[0]
        n += 1
