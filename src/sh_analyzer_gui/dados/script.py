"""O que está na tela, descrito sem o Qt, e o script Python que o refaz fora do aplicativo (CIE-09).

A janela descreve cada vista (:class:`VistaDescrita`): o tipo, os parâmetros com os nomes da ``supraharmonicos.api`` e o
trecho de cada traço. O console entrega essa descrição a quem escreve nele, e :func:`script` a transforma num arquivo
``.py`` que abre as mesmas capturas, aplica as mesmas etapas e faz as mesmas análises, só com a api.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import supraharmonicos.api as api

from . import espectros as esp


@dataclass(frozen=True)
class TracoDescrito:
    """Um traço e o trecho dele que a vista usa, em segundos da captura."""

    nome: str
    captura: api.Captura = field(repr=False)
    canal: int
    de_s: float = 0.0
    ate_s: float | None = None
    etapas: tuple[Mapping[str, Any], ...] = ()
    ganho: float = 1.0
    offset: float = 0.0
    unidade: str = ""
    ignorar_s: tuple[tuple[float, float], ...] = ()

    @property
    def argumentos(self) -> dict[str, Any]:
        """O que a ``api.entrada_do_canal`` recebe além da captura e do canal: só o que não é o padrão dela."""
        tudo = {
            "de_s": self.de_s,
            "ate_s": self.ate_s,
            "etapas": [dict(e) for e in self.etapas],
            "ganho": self.ganho,
            "offset": self.offset,
            "unidade": self.unidade,
            "ignorar_s": [tuple(t) for t in self.ignorar_s],
        }
        padrao = {"de_s": 0.0, "ate_s": None, "etapas": [], "ganho": 1.0, "offset": 0.0, "unidade": "", "ignorar_s": []}
        return {k: v for k, v in tudo.items() if v != padrao[k]}

    def entrada(self) -> api.EntradaDaAnalise:
        """O sinal do traço no trecho, pronto para o ``api.analisar``."""
        return api.entrada_do_canal(self.captura, self.canal, **self.argumentos)


@dataclass(frozen=True)
class VistaDescrita:
    """Uma vista: o nome, o tipo, os parâmetros da api que não são o padrão e os traços (o primeiro e o segundo, nas
    análises de dois sinais). ``perfis``: os da vista de sonda."""

    nome: str
    tipo: str
    tracos: tuple[TracoDescrito, ...] = ()
    parametros: Mapping[str, Any] = field(default_factory=dict)
    perfis: tuple[str, ...] = ()

    def entradas(self) -> list[tuple[str, api.EntradaDaAnalise]]:
        """O nome e a entrada de cada conta da vista: uma por traço, ou uma só nas análises de dois sinais."""
        if self.perfis:
            vazio = np.zeros(0)
            return [
                (Path(p).stem, api.EntradaDaAnalise(vazio, 1.0, perfil=api.carregar_perfil(Path(p))))
                for p in self.perfis
            ]
        if _dois_sinais(self.tipo):
            if len(self.tracos) < 2:
                raise api.ErroSHAN(f"a vista {self.nome} precisa de dois traços")
            x, y = self.tracos[:2]
            return [(f"{x.nome} e {y.nome}", x.entrada().com_o_segundo(y.entrada()))]
        return [(t.nome, t.entrada()) for t in self.tracos]

    def analisar(self) -> dict[str, api.ResultadoDaAnalise]:
        """O resultado de cada conta da vista, pelo nome do traço."""
        return {nome: api.analisar(self.tipo, e, **self.parametros) for nome, e in self.entradas()}


def _dois_sinais(tipo: str) -> bool:
    analise = api.ANALISES.get(tipo)
    return analise is not None and analise.sinais == 2


# ------------------------------------------------------------------ das opções da vista aos parâmetros da api


def _do_espectro(o) -> dict[str, Any]:
    return {**dataclasses.asdict(o.parametros), "picos": o.picos}


def _do_espectrograma(o) -> dict[str, Any]:
    p = dataclasses.asdict(o.parametros)
    if o.crista is not None:
        p |= {"crista_hz": tuple(o.crista.faixa_hz), "crista_largura_hz": o.crista.largura_hz}
    return p


_PARAMETROS = {
    "espectro": _do_espectro,
    "bandas": lambda o: dataclasses.asdict(o.parametros),
    "espectrograma": _do_espectrograma,
    "harmonicos": lambda o: dataclasses.asdict(o.parametros),
    "histograma": lambda o: {"colunas": o.colunas},
    "eventos": lambda o: {
        "referencia": o.referencia or None,
        "tensao": o.tensao,
        "supraharmonicos": o.supraharmonicos,
    },
    "qualidade": lambda o: {"marcar": o.marcar},
    "transferencia": lambda o: {"resolucao_hz": o.resolucao_hz},
    "metricas": lambda o: {"harmonicos": o.harmonicos},
    "instrumento": lambda o: {
        nome: getattr(o, nome)
        for nome in ("nivel", "borda", "histerese", "tempo_por_divisao", "posicao_do_disparo", "rejeitar_af")
    },
}


def parametros_da_api(tipo: str, opcoes: Any = None) -> dict[str, Any]:
    """Os parâmetros do ``api.analisar`` para as ``opcoes`` de uma vista, sem os que já são o padrão da api. ``None``: as
    opções com que a vista abre."""
    if opcoes is None:
        classe = esp.OPCOES_DO_TIPO.get(tipo)
        opcoes = classe() if classe is not None else None
    de = _PARAMETROS.get(tipo)
    if de is None or opcoes is None:
        return dict(getattr(opcoes, "parametros", None) or {}) if tipo.startswith(api.PREFIXO_DAS_EXTENSOES) else {}
    padrao = api.ANALISES[tipo].parametros
    return {k: v for k, v in de(opcoes).items() if k in padrao and v != padrao[k]}


# ------------------------------------------------------------------ o script

_COMECO = '''"""{titulo}

Gravado pelo SH-Analyzer{versao}: abre as mesmas capturas e refaz as análises das vistas, com os mesmos parâmetros e os
mesmos números da tela. Rode com ``uv run python {arquivo}`` na pasta do SH-Analyzer, ou em qualquer Python que tenha o
pacote ``supraharmonicos``.
{passos}"""

from pathlib import Path

from supraharmonicos import api

# Troque os caminhos se as capturas mudaram de lugar.
CAPTURAS = {{
{capturas}
}}


def analisar(nome, tipo, entrada, **parametros):
    """Faz a conta, guarda em ``resultados`` e mostra as medidas (ou o motivo de não dar, e o script continua)."""
    print(f"\\n{{nome}}")
    try:
        resultado = resultados[nome] = api.analisar(tipo, entrada, **parametros)
    except api.ErroSHAN as e:
        print(f"  sem resultado: {{e}}")
        return
    for medida, (valor, unidade) in resultado.medidas.items():
        print(f"  {{medida}}: {{valor:.6g}} {{unidade}}".rstrip())
    for aviso in resultado.avisos:
        print(f"  aviso: {{aviso}}")


captura = {{
{aberturas}
}}
resultados = {{}}
'''
_FIM = """
# resultados["..."].tabela tem as colunas de cada análise (um vetor do NumPy por coluna), e .completo, tudo o que a conta
# devolveu. Para gravar uma tabela em CSV:
# import numpy as np
# tabela = resultados["..."].tabela
# np.savetxt("tabela.csv", np.column_stack(list(tabela.values())), delimiter=",", header=",".join(tabela), comments="")
"""


def script(
    vistas: Sequence[VistaDescrita],
    *,
    titulo: str = "As análises do projeto",
    versao: str = "",
    passos: Iterable[str] = (),
    arquivo: str = "analise.py",
    sondas: Path | None = None,
) -> str:
    """O script que refaz ``vistas``. ``passos``: os textos do desfazer, para o começo do arquivo contar como se chegou
    ali. ``sondas``: a pasta dos perfis, se não for a do programa. Levanta ``ErroSHAN`` sem nenhuma análise para refazer."""
    nomes = nomes_das_capturas(t.captura for v in vistas for t in v.tracos)
    blocos, usados = [], set()
    for vista in vistas:
        blocos += _da_vista(vista, nomes, usados)
    if not blocos:
        raise api.ErroSHAN("nenhuma vista com um traço: plote um canal antes de gravar o script")
    passos = [_uma_linha(p) for p in passos]
    outra_pasta = (
        "" if sondas is None or sondas == api.PASTA_DAS_SONDAS_PADRAO else f", sondas_dir=Path({str(sondas)!r})"
    )
    lista = "".join(f"\n{k}. {p}" for k, p in enumerate(passos, 1))
    return (
        _COMECO.format(
            titulo=_uma_linha(titulo),
            versao=f" {versao}" if versao else "",
            arquivo=arquivo,
            passos=f"\nOs passos do projeto, do primeiro ao último:\n{lista}\n" if passos else "",
            capturas="\n".join(f"    {nome!r}: Path({str(c.caminho)!r})," for nome, c in nomes.values())
            or "    # nenhuma",
            aberturas="\n".join(f"    {nome!r}: {_abrir(nome, c, outra_pasta)}," for nome, c in nomes.values())
            or "    # nenhuma",
        )
        + "\n".join(blocos)
        + _FIM
    )


def _uma_linha(texto: str) -> str:
    return " ".join(texto.replace("\\", "/").replace('"""', "'").split())


def nomes_das_capturas(capturas: Iterable[api.Captura]) -> dict[int, tuple[str, api.Captura]]:
    """O nome curto de cada captura no script (o do arquivo, com um número quando se repete), pelo ``id`` do objeto."""
    nomes: dict[int, tuple[str, api.Captura]] = {}
    for c in capturas:
        if id(c) in nomes:
            continue
        nome, k = c.caminho.stem, 2
        while nome in {n for n, _ in nomes.values()}:
            nome, k = f"{c.caminho.stem} ({k})", k + 1
        nomes[id(c)] = (nome, c)
    return nomes


def _abrir(nome: str, captura: api.Captura, extras: str = "") -> str:
    if captura.formato != "uint16" and (captura.cabecalho is None or captura.tipo == "csv"):
        extras += f", formato={captura.formato!r}"
    if captura.parametros is not None:
        p = captura.parametros
        extras += f", parametros=api.ParametrosSemCabecalho({p.taxa_total_hz!r}, {p.canais!r})"
    return f"api.abrir_captura(CAPTURAS[{nome!r}]{extras})"


def _chamada(funcao: str, posicionais: Sequence[str], nomeados: Mapping[str, Any]) -> str:
    """Uma chamada, em uma linha ou, quando não cabe, com um argumento em cada."""
    partes = [*posicionais, *(f"{k}={_valor(v)}" for k, v in nomeados.items())]
    linha = f"{funcao}({', '.join(partes)})"
    if len(linha) <= 110:
        return linha
    return f"{funcao}(\n" + "".join(f"    {p},\n" for p in partes) + ")"


def _valor(v: Any) -> str:
    return repr(v.item() if hasattr(v, "item") else v)


def _da_vista(vista: VistaDescrita, nomes: Mapping[int, tuple[str, api.Captura]], usados: set[str]) -> list[str]:
    analise = api.ANALISES.get(vista.tipo)
    if analise is None:
        return [f"\n# {_uma_linha(vista.nome)}: a análise {vista.tipo} não está na api\n"]

    def entrada(variavel: str, t: TracoDescrito) -> str:
        nome, _ = nomes[id(t.captura)]
        return f"{variavel} = " + _chamada("api.entrada_do_canal", [f"captura[{nome!r}]", str(t.canal)], t.argumentos)

    contas: list[tuple[str, str]] = []
    if vista.perfis:
        for p in vista.perfis:
            perfil = f"api.carregar_perfil(Path({p!r}))"
            contas.append((Path(p).stem, f"entrada = api.EntradaDaAnalise([], 1.0, perfil={perfil})"))
    elif analise.sinais == 2:
        if len(vista.tracos) >= 2:
            x, y = vista.tracos[:2]
            juntas = f"{entrada('entrada', x)}\n{entrada('outra', y)}\nentrada = entrada.com_o_segundo(outra)"
            contas.append((f"{x.nome} e {y.nome}", juntas))
    else:
        contas = [(t.nome, entrada("entrada", t)) for t in vista.tracos]
    blocos = []
    for nome, preparo in contas:
        chave, k = f"{vista.nome}: {nome}", 2
        while chave in usados:
            chave, k = f"{vista.nome}: {nome} ({k})", k + 1
        usados.add(chave)
        conta = _chamada("analisar", [repr(chave), repr(vista.tipo), "entrada"], vista.parametros)
        blocos.append(f"\n# {_uma_linha(chave)}\n{preparo}\n{conta}\n")
    return blocos
