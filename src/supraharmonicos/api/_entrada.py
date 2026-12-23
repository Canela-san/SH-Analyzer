"""O que entra e o que sai de uma análise: o sinal de um canal com a cadeia dele, e as medidas e a tabela."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from .. import trechos_ruins
from ..cabecalho import CabecalhoArquivo
from ..constantes import GRANDEZA_TENSAO
from ..erros import ErroSHAN
from ..sinal_em_blocos import BLOCO, Sinal, SinalEmBlocos, na_memoria_ou_em_blocos
from ..sonda import PerfilSonda
from ..trechos_ruins import Trechos
from ._cadeia import Cadeia
from ._captura import CanalDaCaptura, Captura, sinal_do_canal
from ._etapa import ContextoDaCadeia, EtapaInvalida
from ._etapas import RemoverDC


@dataclass(frozen=True, eq=False, repr=False)
class EntradaDaAnalise:
    """O sinal de uma análise, na unidade física, e o que ela pode querer saber dele. Só o ``sinal`` e a ``taxa_hz`` são
    obrigatórios: um vetor do NumPy basta."""

    sinal: Sinal
    taxa_hz: float
    unidade: str = "V"
    segundo: Sinal | None = None  # o outro sinal de quem compara dois (a saída da transferência, a corrente do XY)
    unidade_do_segundo: str = ""
    inicio: int = 0  # a amostra da captura em que o sinal começa: os instantes contam do começo da captura
    ignorar: Trechos = ()  # os trechos ruins, em amostras do sinal
    codigos: np.ndarray | None = None  # as mesmas amostras nos códigos do ADC (só sem filtro nem correção)
    formato: str = "uint16"
    degrau: float = 0.0  # o degrau do ADC, na unidade do sinal
    cabecalho: CabecalhoArquivo | None = None
    perfil: PerfilSonda | None = None
    tensao: bool = True  # o canal é uma tensão (os afundamentos só se procuram nela)
    grandeza: int | None = (
        None  # a GRANDEZA_* do canal: sem o ganho da sonda, só ela diz que os volts são de uma corrente
    )
    grandeza_do_segundo: int | None = None

    def __repr__(self) -> str:
        dois = "" if self.segundo is None else ", com o segundo sinal"
        return (
            f"EntradaDaAnalise({len(self.sinal)} amostras, {self.taxa_hz:g} S/s, {self.unidade or 'sem unidade'}{dois})"
        )

    @property
    def duracao_s(self) -> float:
        return len(self.sinal) / self.taxa_hz

    def contiguo(self) -> tuple[EntradaDaAnalise, tuple[str, ...]]:
        """A entrada de uma conta de um segmento só, que não tem como pular um trecho: a maior parte sem trechos ruins, e
        o aviso dela."""
        if not self.ignorar:
            return self, ()
        partes = trechos_ruins.fora(self.ignorar, 0, len(self.sinal))
        if not partes:
            raise ErroSHAN(
                "o trecho inteiro está marcado como ruim",
                o_que_fazer="Escolha outro trecho, ou desmarque uma parte dele.",
                ajuda="trechos-ruins",
            )
        a, b = max(partes, key=lambda parte: parte[1] - parte[0])
        aviso = (
            f"há um trecho marcado como ruim: a conta usou a maior parte sem ele, de "
            f"{(self.inicio + a) / self.taxa_hz:.6g} a {(self.inicio + b) / self.taxa_hz:.6g} s da captura"
        )
        return self.cortada(int(a), int(b)), (aviso,)

    def com_o_segundo(self, outra: EntradaDaAnalise) -> EntradaDaAnalise:
        """Esta entrada com o sinal de ``outra`` como o segundo (a corrente do XY, a saída da transferência): do mesmo tamanho,
        e sem os trechos ruins das duas."""
        if outra.taxa_hz != self.taxa_hz:
            raise ErroSHAN(
                f"os dois sinais têm taxas diferentes ({self.taxa_hz:g} e {outra.taxa_hz:g} Hz): a conta precisa das mesmas "
                "amostras no tempo"
            )
        n = min(len(self.sinal), len(outra.sinal))
        x, y = self.cortada(0, n), outra.cortada(0, n)
        ruins = trechos_ruins.juntar((*x.ignorar, *y.ignorar))
        return replace(x, segundo=y.sinal, unidade_do_segundo=y.unidade, grandeza_do_segundo=y.grandeza, ignorar=ruins)

    def cortada(self, a: int, b: int) -> EntradaDaAnalise:
        """As amostras ``[a, b)`` da entrada."""

        def corte(x: Sinal) -> Sinal:
            return x.trecho(a, b) if isinstance(x, SinalEmBlocos) else x[a:b]

        return replace(
            self,
            sinal=corte(self.sinal),
            segundo=None if self.segundo is None else corte(self.segundo),
            inicio=self.inicio + a,
            ignorar=tuple((c - a, d - a) for c, d in trechos_ruins.dentro(self.ignorar, a, b)),
            codigos=None if self.codigos is None else self.codigos[a:b],
        )


type Medida = tuple[float, str]
"""Um número e a unidade dele."""


@dataclass(frozen=True, eq=False, repr=False)
class ResultadoDaAnalise:
    """O que uma análise achou: as ``medidas`` (um número e a unidade, na ordem de mostrar), a ``tabela`` (colunas do mesmo
    tamanho, o nome com a unidade) e os avisos. ``completo``: o resultado da função da api que fez a conta."""

    medidas: dict[str, Medida] = field(default_factory=dict)
    tabela: dict[str, np.ndarray] = field(default_factory=dict)
    avisos: tuple[str, ...] = ()
    completo: Any = None

    def __post_init__(self) -> None:
        tamanhos = {len(coluna) for coluna in self.tabela.values()}
        if len(tamanhos) > 1:
            raise ErroSHAN(
                f"as colunas da tabela têm tamanhos diferentes: {sorted(tamanhos)}",
                o_que_fazer="Devolva todos os vetores com o mesmo tamanho.",
                ajuda="extensoes",
            )

    def __repr__(self) -> str:
        linhas = [f"  {nome} = {valor:.6g} {u}".rstrip() for nome, (valor, u) in self.medidas.items()]
        if self.tabela:
            n = len(next(iter(self.tabela.values())))
            linhas.append(f"  tabela: {', '.join(self.tabela)} ({n} linhas)")
        linhas += [f"  aviso: {a}" for a in self.avisos]
        return "\n".join(["ResultadoDaAnalise:", *linhas])

    @classmethod
    def de(cls, devolvido: Any) -> ResultadoDaAnalise:
        """O resultado do que uma extensão devolveu: um :class:`ResultadoDaAnalise`, um dicionário de números e de vetores
        (os vetores viram a tabela), uma matriz ou um número."""
        if isinstance(devolvido, ResultadoDaAnalise):
            return devolvido
        if isinstance(devolvido, Mapping):
            medidas: dict[str, Medida] = {}
            tabela: dict[str, np.ndarray] = {}
            for nome, valor in devolvido.items():
                if isinstance(valor, tuple) and len(valor) == 2 and isinstance(valor[1], str):
                    medidas[str(nome)] = (float(valor[0]), valor[1])
                elif (vetor := np.asarray(valor)).ndim == 0:
                    medidas[str(nome)] = (float(vetor), "")
                else:
                    tabela[str(nome)] = vetor
            return cls(medidas, tabela)
        valor = np.asarray(devolvido)
        if valor.ndim == 0 and np.issubdtype(valor.dtype, np.number):
            return cls({"valor": (float(valor), "")})
        if valor.ndim == 1:
            return cls(tabela={"valor": valor})
        raise ErroSHAN(
            "a análise devolveu algo que não dá para mostrar: use um dicionário com os números e os vetores "
            f"(recebido: {type(devolvido).__name__})"
        )


def media_do_canal(canal: CanalDaCaptura) -> float:
    """A média do canal inteiro, na unidade física: a que a etapa "remover o DC" tira."""
    n = len(canal.amostras)
    soma = sum(
        float(np.add.reduce(np.asarray(canal.amostras[a : a + BLOCO]), dtype=np.float64)) for a in range(0, n, BLOCO)
    )
    return soma / n * canal.escala + canal.deslocamento if n else 0.0


def entrada_do_canal(
    captura: Captura,
    canal: int,
    *,
    de_s: float = 0.0,
    ate_s: float | None = None,
    segundo: int | None = None,
    etapas: Sequence[Mapping[str, Any]] = (),
    ganho: float = 1.0,
    offset: float = 0.0,
    unidade: str = "",
    ignorar_s: Sequence[tuple[float, float]] = (),
) -> EntradaDaAnalise:
    """A entrada de uma análise a partir de um canal de uma captura: o trecho (em s), a cadeia de transformações
    (``etapas``, com os nomes do arquivo de projeto: ``[{"tipo": "correcao_sonda"}, {"tipo": "filtro", "filtro":
    "passa_altas", "cortes": [2000], "ordem": 4}]``; ver :class:`Cadeia`), e o ganho e o offset no fim. ``segundo``: o outro
    canal, com as mesmas etapas. ``ignorar_s``: os trechos ruins, em s da captura. Um trecho longo é lido aos pedaços, e não
    vai para a memória."""
    c = captura.canal(canal)
    n, taxa = len(c.amostras), c.taxa_hz
    inicio, fim = round(de_s * taxa), n if ate_s is None else min(n, round(ate_s * taxa))
    if not 0 <= inicio < fim:
        ate = "o fim" if ate_s is None else f"{ate_s:g}"
        raise ErroSHAN(
            f"o trecho pedido ({de_s:g} a {ate} s) não cabe na captura",
            o_que_fazer="Use um começo e um fim dentro da duração dela.",
        )
    try:
        cadeia = Cadeia.de_lista(list(etapas))
    except EtapaInvalida as e:
        raise ErroSHAN(
            f"a cadeia de transformações é inválida: {e}",
            o_que_fazer="Confira o nome e os campos de cada etapa.",
            ajuda="transformacoes",
        ) from None
    ruins = tuple((math.floor(a * taxa) - inicio, math.ceil(b * taxa) - inicio) for a, b in ignorar_s)
    cru = cadeia.vazia
    return EntradaDaAnalise(
        _sinal_com_a_cadeia(captura, c, cadeia, inicio, fim, ganho, offset),
        taxa,
        unidade or cadeia.unidade_de(c.unidade),
        None
        if segundo is None
        else _sinal_com_a_cadeia(captura, captura.canal(segundo), cadeia, inicio, fim, ganho, offset),
        "" if segundo is None else cadeia.unidade_de(captura.canal(segundo).unidade),
        inicio,
        trechos_ruins.dentro(trechos_ruins.juntar(ruins), 0, fim - inicio),
        c.amostras[inicio:fim] if cru else None,
        c.formato,
        abs(c.escala * ganho) if cru else 0.0,
        captura.cabecalho,
        c.perfil,
        c.grandeza == GRANDEZA_TENSAO,
        c.grandeza,
        None if segundo is None else captura.canal(segundo).grandeza,
    )


def _sinal_com_a_cadeia(
    captura: Captura, canal: CanalDaCaptura, cadeia: Cadeia, inicio: int, fim: int, ganho: float, offset: float
) -> Sinal:
    contexto = ContextoDaCadeia(
        canal.taxa_hz,
        canal.perfil,
        media_do_canal(canal) if any(isinstance(e, RemoverDC) for e in cadeia.ligadas) else None,
        canal.problema_sonda,
        ler_canal=lambda numero, a, b: sinal_do_canal(captura, captura.canais[numero].numero, a, b),
        n_canais=len(captura.canais),
    )
    cadeia.validar(contexto)
    n = len(canal.amostras)

    def ler(a: int, b: int) -> np.ndarray:
        if cadeia.vazia:
            return sinal_do_canal(captura, canal.numero, a, b)
        return cadeia.previa(lambda i, j: sinal_do_canal(captura, canal.numero, i, j), n, a, b, contexto).valores

    fim = min(fim, n)
    return na_memoria_ou_em_blocos(
        SinalEmBlocos(lambda a, b: ler(inicio + a, inicio + b) * ganho + offset, max(0, fim - inicio))
    )
