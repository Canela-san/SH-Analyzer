"""A receita de um lote: um arquivo TOML que diz quais capturas, o que fazer com o sinal e quais análises (CIE-13).

    [entrada]
    capturas = ["amostras/*.bin"]     # relativas à pasta da receita
    canais = [0, 1]                   # sem isto, todos
    de_s = 0.0
    ate_s = 10.0
    etapas = [{tipo = "correcao_sonda"}]

    [[analise]]
    tipo = "qualidade"

    [[analise]]
    tipo = "espectro"
    nome = "Welch fino"
    resolucao_hz = 50

O que sai: o ``resumo.csv`` (uma linha por captura, canal, análise e medida), uma tabela CSV por análise que tem uma, e a
receita usada com a versão do programa."""

from __future__ import annotations

import csv
import math
import re
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..erros import Cancelado, ErroSHAN
from ._abertura import abrir_captura
from ._analisar import ANALISES, analisar
from ._captura import TIPOS_DE_ARQUIVO, Captura
from ._comum import Cancelar, Progresso
from ._entrada import ResultadoDaAnalise, entrada_do_canal

_DA_ENTRADA = {"capturas", "canais", "de_s", "ate_s", "etapas", "ignorar_s", "sondas"}
_DA_SAIDA = {"pasta", "tabelas", "separador", "decimal"}


@dataclass(frozen=True)
class PedidoDeAnalise:
    """Uma análise da receita: o tipo, o nome que ela tem no resumo, os canais e os parâmetros dela."""

    tipo: str
    nome: str
    parametros: Mapping[str, Any] = field(default_factory=dict)
    canais: tuple[int, ...] | None = None  # None: os da entrada
    segundo: int | None = None  # o outro canal de quem compara dois


@dataclass(frozen=True)
class Receita:
    """O que um lote faz. Os caminhos já vêm resolvidos a partir da pasta da receita."""

    capturas: tuple[str, ...]
    analises: tuple[PedidoDeAnalise, ...]
    pasta: Path
    canais: tuple[int, ...] | None = None
    de_s: float = 0.0
    ate_s: float | None = None
    etapas: tuple[Mapping[str, Any], ...] = ()
    ignorar_s: tuple[tuple[float, float], ...] = ()
    sondas: Path | None = None
    saida: Path = Path("resultados")
    tabelas: bool = True
    separador: str = ","
    decimal: str = "."
    texto: str = ""

    def arquivos(self) -> list[Path]:
        """As capturas que os padrões acham, em ordem e sem repetir. Levanta ``ErroSHAN`` quando um não acha nada."""
        achadas: dict[Path, None] = {}
        for padrao in self.capturas:
            inteiro = Path(padrao)
            base, resto = (
                (Path(inteiro.anchor), inteiro.relative_to(inteiro.anchor))
                if inteiro.is_absolute()
                else (
                    self.pasta,
                    inteiro,
                )
            )
            de_agora = [p for p in sorted(base.glob(str(resto))) if p.suffix.lower() in TIPOS_DE_ARQUIVO]
            if not de_agora:
                raise ErroSHAN(f"nenhuma captura em {base / resto}: confira o 'capturas' da receita")
            achadas |= dict.fromkeys(de_agora)
        return list(achadas)


@dataclass(frozen=True)
class LinhaDoResumo:
    captura: str
    canal: int
    analise: str
    medida: str
    valor: float
    unidade: str = ""
    erro: str = ""


def ler_receita(origem: Path | str, pasta: Path | None = None) -> Receita:
    """A receita de um arquivo ``.toml`` (ou do texto dele, com a ``pasta`` de onde os caminhos partem). Levanta ``ErroSHAN``
    com o que está errado: um campo que não existe, uma análise desconhecida, um parâmetro que ela não tem."""
    if isinstance(origem, Path):
        try:
            texto, pasta = origem.read_text(encoding="utf-8"), pasta or origem.resolve().parent
        except (OSError, UnicodeDecodeError) as e:
            raise ErroSHAN(
                f"não deu para ler a receita {origem}: {e}",
                o_que_fazer="Confira o caminho e se o arquivo é texto em UTF-8.",
                ajuda="scripts",
            ) from None
    else:
        texto, pasta = origem, pasta or Path.cwd()
    try:
        dados = tomllib.loads(texto)
    except tomllib.TOMLDecodeError as e:
        raise ErroSHAN(
            f"a receita não é um TOML válido: {e}", o_que_fazer="Corrija a linha que a mensagem diz.", ajuda="scripts"
        ) from None
    _so_os_campos(dados, {"entrada", "saida", "analise"}, "na receita")
    entrada, saida = _tabela(dados, "entrada"), _tabela(dados, "saida")
    _so_os_campos(entrada, _DA_ENTRADA, "em [entrada]")
    _so_os_campos(saida, _DA_SAIDA, "em [saida]")
    capturas = entrada.get("capturas")
    capturas = [capturas] if isinstance(capturas, str) else capturas
    if not (isinstance(capturas, list) and capturas and all(isinstance(c, str) for c in capturas)):
        raise ErroSHAN('a receita precisa das capturas: capturas = ["amostras/*.bin"] em [entrada]')
    pedidas = dados.get("analise")
    if not (isinstance(pedidas, list) and pedidas):
        raise ErroSHAN("a receita não pede nenhuma análise: ponha um bloco [[analise]] com o tipo")
    return Receita(
        tuple(capturas),
        tuple(_pedido(a) for a in pedidas),
        pasta,
        _canais(entrada.get("canais"), "em [entrada]"),
        _numero(entrada.get("de_s", 0.0), "de_s"),
        None if entrada.get("ate_s") is None else _numero(entrada["ate_s"], "ate_s"),
        tuple(entrada.get("etapas", ())),
        tuple((_numero(a, "ignorar_s"), _numero(b, "ignorar_s")) for a, b in entrada.get("ignorar_s", ())),
        None if entrada.get("sondas") is None else pasta / entrada["sondas"],
        pasta / str(saida.get("pasta", "resultados")),
        bool(saida.get("tabelas", True)),
        str(saida.get("separador", ",")),
        str(saida.get("decimal", ".")),
        texto,
    )


def _tabela(dados: Mapping[str, Any], nome: str) -> Mapping[str, Any]:
    valor = dados.get(nome, {})
    if not isinstance(valor, Mapping):
        raise ErroSHAN(
            f"[{nome}] é uma tabela da receita, e não {valor!r}",
            o_que_fazer="Escreva-a como no exemplo, examples/batch-recipe.toml.",
            ajuda="scripts",
        )
    return valor


def _so_os_campos(dados: Mapping[str, Any], aceitos: set[str], onde: str) -> None:
    sobram = sorted(set(dados) - aceitos)
    if sobram:
        raise ErroSHAN(f"{', '.join(sobram)} não existe {onde} (aceita: {', '.join(sorted(aceitos))})")


def _numero(valor: Any, nome: str) -> float:
    if not isinstance(valor, int | float) or isinstance(valor, bool) or not math.isfinite(valor):
        raise ErroSHAN(
            f"{nome} é um número, e não {valor!r}", o_que_fazer="Escreva um número, com ponto.", ajuda="scripts"
        )
    return float(valor)


def _canais(valor: Any, onde: str) -> tuple[int, ...] | None:
    if valor is None:
        return None
    lista = [valor] if isinstance(valor, int) and not isinstance(valor, bool) else valor
    if not (isinstance(lista, list) and lista and all(type(c) is int and c >= 0 for c in lista)):
        raise ErroSHAN(
            f"os canais {onde} são uma lista de números, como [0, 1] (recebido {valor!r})",
            o_que_fazer="Corrija a lista.",
            ajuda="scripts",
        )
    return tuple(lista)


def _pedido(dados: Any) -> PedidoDeAnalise:
    tipo = dados.get("tipo") if isinstance(dados, Mapping) else None
    registrada = ANALISES.get(str(tipo))
    if registrada is None:
        raise ErroSHAN(f"a análise {tipo!r} não existe: as que existem são {', '.join(ANALISES)}")
    parametros = {k: v for k, v in dados.items() if k not in {"tipo", "nome", "canais", "segundo"}}
    _so_os_campos(parametros, set(registrada.parametros), f"na análise {tipo}")
    segundo = dados.get("segundo")
    if registrada.sinais == 2 and type(segundo) is not int:
        raise ErroSHAN(f"a análise {tipo} compara dois canais: diga o outro com segundo = 1")
    return PedidoDeAnalise(
        registrada.id,
        str(dados.get("nome") or tipo),
        parametros,
        _canais(dados.get("canais"), f"da análise {tipo}"),
        segundo,
    )


# ------------------------------------------------------------------ rodar


def rodar_receita(
    receita: Receita,
    *,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
    ao_terminar: Callable[[Path, list[LinhaDoResumo]], None] | None = None,
) -> list[LinhaDoResumo]:
    """Roda a receita e devolve o resumo. Uma análise que falha vira uma linha com o ``erro``, e o lote continua.
    ``ao_terminar(captura, linhas)`` é chamada depois de cada captura. Não grava nada: ver :func:`gravar_lote`."""
    return [linha for linhas, _ in _rodar(receita, progresso, cancelado, ao_terminar) for linha in linhas]


type _Tabela = tuple[str, ResultadoDaAnalise]


def _rodar(
    receita: Receita, progresso: Progresso | None, cancelado: Cancelar | None, ao_terminar
) -> Iterator[tuple[list[LinhaDoResumo], list[_Tabela]]]:
    arquivos = receita.arquivos()
    nomes = _nomes_unicos(arquivos)
    for k, arquivo in enumerate(arquivos):
        linhas: list[LinhaDoResumo] = []
        tabelas: list[_Tabela] = []
        try:
            captura = abrir_captura(arquivo, sondas_dir=receita.sondas)
        except ErroSHAN as e:
            linhas.append(LinhaDoResumo(nomes[arquivo], -1, "", "", math.nan, erro=str(e)))
            captura = None
        for pedido in receita.analises if captura is not None else ():
            assert captura is not None
            for canal in pedido.canais or receita.canais or tuple(c.numero for c in captura.canais):
                if canal == pedido.segundo and pedido.canais is None:
                    continue  # a transferência de um canal para ele mesmo não diz nada
                if cancelado is not None and cancelado():
                    raise Cancelado()
                feitas, resultado = _uma(receita, captura, nomes[arquivo], canal, pedido, cancelado)
                linhas += feitas
                if resultado is not None and resultado.tabela:
                    tabelas.append((_para_arquivo(f"{nomes[arquivo]}-c{canal}-{pedido.nome}"), resultado))
        if ao_terminar is not None:
            ao_terminar(arquivo, linhas)
        if progresso is not None:
            progresso((k + 1) / len(arquivos))
        yield linhas, tabelas


def _uma(
    receita: Receita, captura: Captura, nome: str, canal: int, pedido: PedidoDeAnalise, cancelado: Cancelar | None
) -> tuple[list[LinhaDoResumo], ResultadoDaAnalise | None]:
    try:
        entrada = entrada_do_canal(
            captura,
            canal,
            de_s=receita.de_s,
            ate_s=receita.ate_s,
            segundo=pedido.segundo,
            etapas=receita.etapas,
            ignorar_s=receita.ignorar_s,
        )
        r = analisar(pedido.tipo, entrada, cancelado=cancelado, **pedido.parametros)
    except Cancelado:
        raise
    except (ErroSHAN, TypeError, ValueError) as e:  # o TypeError: um parâmetro do tipo errado na receita
        return [LinhaDoResumo(nome, canal, pedido.nome, "", math.nan, erro=str(e))], None
    return [LinhaDoResumo(nome, canal, pedido.nome, m, v, u) for m, (v, u) in r.medidas.items()], r


def _nomes_unicos(arquivos: Sequence[Path]) -> dict[Path, str]:
    """O nome de cada captura no resumo: o do arquivo ou, quando se repete, com a pasta."""
    repetidos = {p.name for p in arquivos if sum(q.name == p.name for q in arquivos) > 1}
    return {p: f"{p.parent.name}/{p.name}" if p.name in repetidos else p.name for p in arquivos}


def _para_arquivo(nome: str) -> str:
    return re.sub(r"[^\w.-]+", "_", nome).strip("_")


def gravar_lote(
    receita: Receita,
    versao: str = "",
    *,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
    ao_terminar: Callable[[Path, list[LinhaDoResumo]], None] | None = None,
) -> list[LinhaDoResumo]:
    """Roda a receita e grava na pasta de saída dela o ``resumo.csv``, a tabela de cada análise e a receita usada."""
    receita.saida.mkdir(parents=True, exist_ok=True)
    todas: list[LinhaDoResumo] = []
    for linhas, tabelas in _rodar(receita, progresso, cancelado, ao_terminar):
        todas += linhas
        for nome, resultado in tabelas if receita.tabelas else ():
            _csv(receita, receita.saida / f"{nome}.csv", list(resultado.tabela), zip(*resultado.tabela.values()))
    campos = ["captura", "canal", "analise", "medida", "valor", "unidade", "erro"]
    _csv(receita, receita.saida / "resumo.csv", campos, ([getattr(x, c) for c in campos] for x in todas))
    cabecalho = f"# SH-Analyzer {versao}\n" if versao else ""
    (receita.saida / "receita.toml").write_text(cabecalho + receita.texto.rstrip() + "\n", encoding="utf-8")
    return todas


def _csv(receita: Receita, caminho: Path, campos: Sequence[str], linhas) -> None:
    def texto(valor: Any) -> Any:
        if isinstance(valor, float | np.floating):
            return "" if math.isnan(valor) else repr(float(valor)).replace(".", receita.decimal)
        return valor

    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=receita.separador)
        escritor.writerow(campos)
        escritor.writerows([texto(v) for v in linha] for linha in linhas)
