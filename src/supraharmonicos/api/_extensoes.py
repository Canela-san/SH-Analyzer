"""As análises de terceiros (EST-07): um arquivo Python numa pasta do usuário, ou um pacote instalado.

Uma extensão é uma função com o decorador :func:`analise`:

    import numpy as np
    from supraharmonicos.api import analise

    @analise(nome="Fator de pico", parametros={"percentil": 99.9})
    def fator_de_pico(entrada, percentil):
        x = np.asarray(entrada.sinal)
        rms = np.sqrt(np.mean(x**2))
        return {"fator_de_pico": np.percentile(np.abs(x), percentil) / rms, "rms": (rms, entrada.unidade)}

Ela recebe uma :class:`EntradaDaAnalise` e devolve um dicionário com os números (um número, ou ``(valor, unidade)``) e os
vetores (que viram uma tabela), e aparece na interface, no :func:`analisar` e no lote.

**O código roda com as permissões de quem usa o programa.** Nada é carregado sozinho: quem chama :func:`carregar_extensoes`
é o usuário, pela opção da interface ou pelo ``--extensoes`` do lote."""

from __future__ import annotations

import functools
import importlib.metadata
import importlib.util
import logging
import re
import sys
import threading
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..erros import Cancelado, ErroSHAN
from ._analisar import ANALISES, AnaliseRegistrada, registrar_analise
from ._entrada import EntradaDaAnalise, ResultadoDaAnalise

_log = logging.getLogger(__name__)

GRUPO_DOS_PACOTES = "sh_analyzer.extensoes"
"""O grupo dos *entry points* de um pacote instalado: cada um aponta para um módulo que registra as suas análises."""
PREFIXO_DAS_EXTENSOES = "ext_"
"""O começo do id de uma análise de fora: ela nunca toma o lugar de uma do programa."""


@dataclass(frozen=True)
class ExtensaoCarregada:
    """Uma extensão: o nome, de onde veio, os ids das análises dela e o erro, se ela não carregou."""

    nome: str
    origem: str
    analises: tuple[str, ...] = ()
    erro: str = ""


_carregando = threading.local()


def analise(
    nome: str, *, id: str = "", entradas: int = 1, parametros: Mapping[str, Any] | None = None
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """O decorador de uma análise de fora. ``nome``: o que o menu mostra. ``entradas``: 1 ou 2 sinais (com 2, o segundo vem
    em ``entrada.segundo``). ``parametros``: o nome e o padrão de cada um; eles chegam à função pelo nome."""
    if not nome.strip():
        raise ErroSHAN("a análise precisa de um nome")
    if entradas not in (1, 2):
        raise ErroSHAN(
            f"uma análise recebe 1 ou 2 sinais, e não {entradas!r}",
            o_que_fazer="Use entradas=1 ou entradas=2 no decorador.",
            ajuda="extensoes",
        )
    padroes = dict(parametros or {})

    def registrar(funcao: Callable[..., Any]) -> Callable[..., Any]:
        origem = getattr(_carregando, "origem", "") or getattr(funcao, "__module__", "") or "?"

        @functools.wraps(funcao)
        def calcular(entrada: EntradaDaAnalise, *, progresso=None, cancelado=None, **dados) -> ResultadoDaAnalise:
            try:
                return ResultadoDaAnalise.de(funcao(entrada, **{**padroes, **dados}))
            except (ErroSHAN, Cancelado):
                raise
            except Exception as e:  # o código é de fora: o erro dele vira mensagem, e não derruba o programa
                _log.warning("a extensão %s falhou", origem, exc_info=True)
                raise ErroSHAN(
                    f'a análise "{nome}", da extensão {Path(origem).name}, falhou: {_o_erro(e)}',
                    o_que_fazer="Corrija a extensão e recarregue-a em Configurações → Extensões.",
                    ajuda="extensoes",
                ) from e

        registrar_analise(
            AnaliseRegistrada(PREFIXO_DAS_EXTENSOES + (_id(id or nome)), nome, calcular, padroes, entradas, origem)
        )
        return funcao

    return registrar


def _id(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\W+", "_", sem_acento.lower()).strip("_") or "analise"


def _o_erro(e: BaseException) -> str:
    return f"{type(e).__name__}: {e}" if str(e) else type(e).__name__


def carregar_extensoes(pasta: Path | None, *, pacotes: bool = True) -> list[ExtensaoCarregada]:
    """Carrega os ``.py`` de ``pasta`` (fora os que começam com ``_``) e os pacotes instalados que declaram o grupo
    ``sh_analyzer.extensoes``, e troca as análises de fora que já estavam no registro. Uma extensão com erro não impede as
    outras: o erro vem no resultado."""
    esquecer_extensoes()
    achadas = []
    arquivos = sorted(p for p in pasta.glob("*.py") if not p.name.startswith("_")) if pasta and pasta.is_dir() else []
    for arquivo in arquivos:
        achadas.append(_carregar(arquivo.stem, str(arquivo), functools.partial(_do_arquivo, arquivo)))
    for ponto in importlib.metadata.entry_points(group=GRUPO_DOS_PACOTES) if pacotes else ():
        achadas.append(_carregar(ponto.name, ponto.value, ponto.load))
    return achadas


def esquecer_extensoes() -> None:
    """Tira do registro as análises de fora."""
    for chave in [chave for chave, a in ANALISES.items() if a.origem]:
        del ANALISES[chave]


def _do_arquivo(arquivo: Path) -> None:
    nome = f"sh_analyzer_extensao_{_id(arquivo.stem)}"
    especificacao = importlib.util.spec_from_file_location(nome, arquivo)
    if especificacao is None or especificacao.loader is None:
        raise ErroSHAN(
            f"não deu para ler {arquivo.name}",
            o_que_fazer="Confira se o arquivo é um .py que o usuário pode ler.",
            ajuda="extensoes",
        )
    modulo = importlib.util.module_from_spec(especificacao)
    sys.modules[nome] = modulo  # os dataclasses e o pickle procuram o módulo ali
    especificacao.loader.exec_module(modulo)


def _carregar(nome: str, origem: str, executar: Callable[[], Any]) -> ExtensaoCarregada:
    antes = dict(ANALISES)
    _carregando.origem = origem
    erro = ""
    try:
        executar()
    except (Exception, SystemExit) as e:  # um sys.exit() no meio do arquivo não fecha o programa
        _log.warning("a extensão %s não carregou", origem, exc_info=True)
        erro = _o_erro(e)
        for chave in set(ANALISES) - set(antes):
            del ANALISES[chave]
    finally:
        _carregando.origem = ""
    novas = tuple(chave for chave, a in ANALISES.items() if antes.get(chave) is not a)
    if not erro and not novas:
        erro = "não registrou nenhuma análise (falta o decorador @analise)"
    return ExtensaoCarregada(nome, origem, novas, erro)
