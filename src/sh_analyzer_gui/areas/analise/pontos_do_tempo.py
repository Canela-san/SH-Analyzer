"""Os pontos que o ímã pega na vista de tempo (docs/plan-v1.5.md, IMA-02): os zeros e os picos da onda de cada traço
(``dados/pontos_da_onda.py``), e, se ligados, os ângulos dela, os picos do próprio sinal, as amostras, o cruzamento de
dois traços ou com um nível, e o começo e o fim dos eventos.

**A conta da onda** roda em segundo plano, só da janela visível (com folga), só quando o ímã vai ser usado (um cursor
ligado, uma ferramenta na mão), e só com o zoom que separa um ciclo do outro na tela. O que já se calculou fica
guardado até o traço, a referência ou a janela mudarem.

**Os outros** saem das amostras em volta do mouse, na hora: são poucas.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal
from shiboken6 import isValid
from supraharmonicos.api import ErroSHAN

from ... import idioma
from ...dados import pontos_da_onda as onda
from ...graficos.ajustes_do_ima import DaVista, ajustes
from ...graficos.ima import Pego
from ...graficos.ima_da_vista import Grupo
from ...idioma import N_
from ...servicos.medidas import valores_no_trecho

if TYPE_CHECKING:
    from ...graficos.traco_lod import TracoLOD
    from ...modelo.objetos import Traco
    from .vista_tempo import VistaDeTempo

ESPERA_MS = 90
MINIMO_POR_CICLO_PX = 12.0
"""Com menos pixels por ciclo, os zeros se amontoam: o ímã não teria como escolher um."""
APROXIME = N_("aproxime o zoom: os ciclos estão juntos demais na tela")
DA_ONDA = {"zero_sobe", "zero_desce", "pico", "vale", "angulo"}


@dataclass(frozen=True)
class _Pronto:
    chave: tuple
    inicio: float  # o trecho pedido, no tempo do traço
    fim: float
    pontos: onda.PontosDaOnda | None
    motivo: str = ""


class PontosDoTempo(QObject):
    """A :class:`~sh_analyzer_gui.graficos.ima_da_vista.FonteDePontos` da vista de tempo. ``prontos()``: a conta de um
    trecho terminou."""

    prontos = Signal()

    def __init__(self, vista: VistaDeTempo):
        super().__init__(vista)
        self.vista = vista
        self.eventos: Callable[[Traco], list[tuple[float, float]]] = lambda _traco: []  # a área diz (no tempo do traço)
        self._prontos: dict[Traco, _Pronto] = {}
        self._tarefa = None
        self._espera = QTimer(self)
        self._espera.setSingleShot(True)
        self._espera.setInterval(ESPERA_MS)
        self._espera.timeout.connect(self._pedir)

    # ------------------------------------------------------------------ a conta em segundo plano

    @property
    def ajuste(self) -> DaVista:
        return ajustes().da_vista("tempo")

    def preparar(self) -> None:
        if self.ajuste.pontos & {"zeros", "picos", "angulos"} and not self._espera.isActive() and self._faltam():
            self._espera.start()

    def chave_dos_dados(self, traco: Traco) -> tuple | None:
        """O que, mudando, muda a onda do traço."""
        fonte, r = self.vista._fonte_do(traco), traco.receita
        if fonte is None or fonte.esta_ausente:
            return None
        media = self.vista.materializacoes.media_conhecida(fonte, r.canal) if not r.cadeia.vazia else None
        return (fonte.id, r.canal, r.cadeia, r.ganho, r.offset, r.deslocamento_s, media)

    def _chave(self, traco: Traco) -> tuple | None:
        dados = self.chave_dos_dados(traco)
        return None if dados is None else (*dados, self.ajuste.referencia)

    def _visiveis(self, caixa=None) -> Iterator[tuple[Traco, TracoLOD]]:
        for traco, item in self.vista.itens.items():
            if isValid(item) and item.isVisible() and (caixa is None or item.getViewBox() is caixa):
                yield traco, item

    def _janela(self, traco: Traco) -> tuple[float, float] | None:
        """A janela visível no tempo do traço, dentro da captura."""
        janela, fonte = self.vista.janela_de_tempo(), self.vista._fonte_do(traco)
        if janela is None or fonte is None or fonte.esta_ausente:
            return None
        canal, t0 = fonte.canal(traco.receita.canal), traco.receita.deslocamento_s
        a, b = self.vista.regiao_do_traco(traco, *janela)
        a, b = max(a, t0), min(b, t0 + len(canal.amostras) / canal.taxa_hz)
        return (a, b) if b > a else None

    def _por_que_nao(self, traco: Traco, item: TracoLOD, janela: tuple[float, float]) -> str:
        """Por que o trecho visível não vai para a conta ('' se vai)."""
        caixa, r = item.getViewBox(), self.ajuste.referencia
        if caixa is None:
            return APROXIME
        a, b = self.vista.regiao_do_traco(traco, *(self.vista.janela_de_tempo() or (0.0, 1.0)))
        ordem = r.ordem if r.tipo == "harmonico" else 1
        por_ciclo = caixa.width() / max((b - a) * 60.0 * ordem, 1e-12)
        if por_ciclo < MINIMO_POR_CICLO_PX or (janela[1] - janela[0]) * item._taxa > onda.MAXIMO_DE_AMOSTRAS / 2:
            return APROXIME
        return ""

    def _faltam(self) -> list[tuple[Traco, tuple, float, float]]:
        """Os traços à vista cujo trecho visível ainda não se conhece: ``(traço, chave, início, fim)``."""
        faltam = []
        for traco, item in self._visiveis():
            chave, janela = self._chave(traco), self._janela(traco)
            if chave is None or janela is None:
                self._prontos.pop(traco, None)
                continue
            p = self._prontos.get(traco)
            if p is not None and p.chave == chave and p.inicio <= janela[0] and p.fim >= janela[1]:
                continue
            if motivo := self._por_que_nao(traco, item, janela):
                self._prontos[traco] = _Pronto(chave, *janela, None, motivo)
                continue
            faltam.append((traco, chave, *janela))
        return faltam

    def _pedir(self) -> None:
        if not isValid(self) or not isValid(self.vista):
            return
        planos = []
        for traco, chave, a, b in self._faltam():
            fonte, r = self.vista._fonte_do(traco), traco.receita
            assert fonte is not None  # o _faltam conferiu
            contexto = None if r.cadeia.vazia else self.vista.materializacoes.contexto(fonte, r.canal)
            folga = min(0.5 * (b - a), 0.5) + onda.MARGEM_CICLOS / 60.0
            planos.append((traco, chave, a - folga, b + folga, fonte, r, contexto))
        if not planos:
            return
        referencia = self.ajuste.referencia

        def contar(_progresso, cancelado):
            saida = {}
            for traco, chave, a, b, fonte, r, contexto in planos:
                if cancelado():
                    return None
                try:
                    valores, t0, taxa = valores_no_trecho(fonte, r, a, b, contexto)
                    saida[traco] = _Pronto(chave, a, b, onda.achar(valores, taxa, referencia, t0))
                except (onda.SemPontos, ErroSHAN, OSError) as erro:
                    saida[traco] = _Pronto(chave, a, b, None, str(erro))
            return saida

        if self._tarefa is not None:
            self._tarefa.cancelar()
        self._tarefa = self.vista.materializacoes.tarefas.iniciar(
            "Pontos da onda", contar, "pontos da onda", mostrar=False, ao_terminar=self._chegaram
        )

    def _chegaram(self, tarefa) -> None:
        if not isValid(self) or tarefa is not self._tarefa:
            return
        self._tarefa = None
        if tarefa.estado == "concluida" and tarefa.resultado is not None:
            self._prontos.update(tarefa.resultado)
            for traco in [t for t in self._prontos if t not in self.vista.itens]:
                del self._prontos[traco]
            self.prontos.emit()

    def da_onda(self, traco: Traco) -> onda.PontosDaOnda | None:
        """Os pontos da onda do traço (no tempo e na unidade dele), se já se conhecem e valem."""
        p = self._prontos.get(traco)
        return p.pontos if p is not None and p.chave == self._chave(traco) else None

    def motivo(self) -> str:
        """Por que os zeros e os picos não estão ali ('' se estão, ou se ninguém os pediu)."""
        a_vista = [self._prontos[t] for t, _i in self._visiveis() if t in self._prontos]
        if not a_vista or any(p.pontos is not None for p in a_vista):
            return ""
        return idioma.t(a_vista[0].motivo)

    # ------------------------------------------------------------------ o que o ímã pergunta

    def pontos(self, caixa, x0: float, x1: float, ajuste: DaVista, so_x: bool = False) -> Iterable[Grupo]:
        do_sinal = ajuste.pontos & {"picos_do_sinal", "amostras", "cruzamentos", "niveis"}
        perto = []
        aqui = list(self._visiveis(caixa))
        for traco, item in aqui:
            t = item.transform()
            nome = f" · {traco.nome}" if len(aqui) > 1 else ""
            a, b = item.janela_do_traco(x0, x1)
            for tipo, x, y, rotulos in self._da_onda(traco, a, b, ajuste):
                yield tipo, x * t.m11() + t.dx(), y * t.m22() + t.dy(), tuple(r + nome for r in rotulos)
            if "eventos" in ajuste.pontos:
                yield from self._dos_eventos(traco, a, b, t, nome)
            if do_sinal:
                xs, ys = item.amostras_em(x0, x1)
                perto.append((xs, ys))
                yield from self._do_sinal(xs, ys, ajuste, nome)
        yield from self._dos_cruzamentos(caixa, perto, ajuste)

    def _dos_cruzamentos(self, caixa, perto: list[tuple], ajuste: DaVista) -> Iterable[Grupo]:
        """Onde os traços ``perto`` do mouse se cruzam, e onde cruzam as linhas de nível."""
        if "cruzamentos" in ajuste.pontos:
            for i, um in enumerate(perto):
                for outro in perto[i + 1 :]:
                    yield "cruzamento", *_cruzamentos(*um, *outro), (idioma.t(N_("cruzamento dos traços")),)
        if "niveis" in ajuste.pontos:
            for nivel in self._niveis(caixa):
                for xs, ys in perto:
                    x = _onde_cruza(xs, ys - nivel)
                    yield "nivel", x, np.full(len(x), nivel), (idioma.t(N_("cruzamento com o nível")),)

    def _da_onda(self, traco: Traco, a: float, b: float, ajuste: DaVista) -> Iterator[Grupo]:
        p = self.da_onda(traco)
        if p is None:
            return
        de_quem = _de_quem(ajuste.referencia)
        for ponto, tipo, instantes, rotulo in (
            ("zeros", "zero_sobe", p.subindo, N_("zero {} ↑")),
            ("zeros", "zero_desce", p.descendo, N_("zero {} ↓")),
            ("picos", "pico", p.picos, N_("pico {}")),
            ("picos", "vale", p.vales, N_("vale {}")),
        ):
            if ponto in ajuste.pontos:
                t = _entre(instantes, a, b)
                yield tipo, t, p.y_em(t), (idioma.t(rotulo).format(de_quem),)
        if "angulos" in ajuste.pontos:
            t, graus = p.angulos(ajuste.passo_da_onda)
            dentro = (t >= a) & (t <= b)
            t, graus = t[dentro], graus[dentro]
            if len(t):
                yield "angulo", t, p.y_em(t), tuple(f"{g:g}° {de_quem}" for g in graus.tolist())

    def _dos_eventos(self, traco: Traco, a: float, b: float, t, nome: str) -> Iterator[Grupo]:
        deslocamento = traco.receita.deslocamento_s
        for inicio, duracao in self.eventos(traco):
            for instante, rotulo in (
                (inicio, N_("começo do evento")),
                (inicio + duracao, N_("fim do evento")),
            ):
                x = instante + deslocamento
                if a <= x <= b:
                    y = self._valor_em(traco, x)
                    yield (
                        "evento",
                        np.array([x * t.m11() + t.dx()]),
                        np.array([y * t.m22() + t.dy()]),
                        (idioma.t(rotulo) + nome,),
                    )

    def _valor_em(self, traco: Traco, x: float) -> float:
        lido = self.vista.itens[traco].valor_em(self.vista._tempo_de(traco).na_vista(x))
        return float("nan") if lido is None else (lido[1] + lido[2]) / 2

    @staticmethod
    def _do_sinal(xs: np.ndarray, ys: np.ndarray, ajuste: DaVista, nome: str) -> Iterator[Grupo]:
        if not len(xs):
            return
        if "picos_do_sinal" in ajuste.pontos and len(xs) > 2:
            for tipo, i, rotulo in (
                ("pico_do_sinal", int(np.argmax(ys)), N_("pico do sinal")),
                ("vale_do_sinal", int(np.argmin(ys)), N_("vale do sinal")),
            ):
                if 0 < i < len(xs) - 1:  # na borda do alcance, o extremo é do recorte, e não do sinal
                    yield tipo, xs[[i]], ys[[i]], (idioma.t(rotulo) + nome,)
        if "amostras" in ajuste.pontos:
            yield "amostra", xs, ys, (idioma.t(N_("amostra")) + nome,)

    def _niveis(self, caixa) -> list[float]:
        numero = self.vista.numero_da_caixa(caixa)
        return [
            a.y0
            for a in self.vista.vista.anotacoes
            if a.tipo == "nivel" and not a.oculta and (self.vista.sobrepor or a.faixa == numero)
        ]

    def curva(self, caixa, pego: Pego):
        if pego.tipo not in DA_ONDA:
            return None
        for traco, item in self._visiveis(caixa):
            p = self.da_onda(traco)
            if p is None:
                continue
            t = item.transform()
            u = (pego.x - t.dx()) / t.m11()
            if p.t[0] <= u <= p.t[-1] and abs(p.y_em(u) * t.m22() + t.dy() - pego.y) <= 1e-9 * max(1.0, abs(pego.y)):
                k, c, ky, cy = t.m11(), t.dx(), t.m22(), t.dy()

                def y(x, p=p, k=k, c=c, ky=ky, cy=cy):
                    u = (x - c) / k
                    return np.where((u >= p.t[0]) & (u <= p.t[-1]), p.y_em(u), np.nan) * ky + cy

                return y, (id(p), k, c, ky, cy)
        return None

    def posicoes(self, caixa, ajuste: DaVista) -> np.ndarray:
        """O x (na vista) de todos os zeros, picos e ângulos conhecidos dos traços da ``caixa`` (``None``: de todos), na
        janela visível e um pouco além dela."""
        xs = [np.empty(0)]
        ligados = replace(ajuste, pontos=ajuste.pontos & {"zeros", "picos", "angulos"})
        for traco, item in self._visiveis(caixa):
            t = item.transform()
            for _tipo, x, _y, _r in self._da_onda(traco, -np.inf, np.inf, ligados):
                xs.append(x * t.m11() + t.dx())
        return np.concatenate(xs)


def _de_quem(r: onda.Referencia) -> str:
    if r.tipo == "harmonico":
        return idioma.t(N_("do {}º harmônico")).format(r.ordem)
    if r.tipo == "filtrado":
        return idioma.t(N_("do sinal filtrado"))
    if r.tipo == "sinal":
        return idioma.t(N_("do sinal"))
    return idioma.t(N_("da fundamental"))


def _entre(instantes: np.ndarray, a: float, b: float) -> np.ndarray:
    i, j = np.searchsorted(instantes, (a, b))
    return instantes[i : j + 1] if j < len(instantes) and instantes[j] <= b else instantes[i:j]


def _onde_cruza(x: np.ndarray, d: np.ndarray) -> np.ndarray:
    """Onde ``d`` troca de sinal, na reta entre as amostras."""
    if len(x) < 2:
        return np.empty(0)
    i = np.flatnonzero((d[:-1] < 0) != (d[1:] < 0))
    return x[i] + (x[i + 1] - x[i]) * d[i] / (d[i] - d[i + 1])


def _cruzamentos(xa, ya, xb, yb) -> tuple[np.ndarray, np.ndarray]:
    if len(xa) < 2 or len(xb) < 2:
        return np.empty(0), np.empty(0)
    dentro = (xa >= xb[0]) & (xa <= xb[-1])
    xa, ya = xa[dentro], ya[dentro]
    x = _onde_cruza(xa, ya - np.interp(xa, xb, yb))
    return x, np.interp(x, xa, ya) if len(x) else np.empty(0)


__all__ = ["PontosDoTempo"]
