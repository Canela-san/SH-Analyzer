"""O selo do programa (CAC-01 do docs/plan-v1.5.md): 12 dígitos que mudam a cada versão instalada, e com eles o cache de
cada uma. O que outra versão calculou não é usado: um defeito consertado numa conta não sobrevive guardado no disco.

Sem o selo, quem mudava uma conta tinha de lembrar de subir à mão o número do formato do cache dela. Esquecido uma vez
(a correção de sonda da v1.1.2), os traços guardados com o erro valeram até a v1.4.0.

* :func:`selo`: o tamanho e a data do executável, no pacote; as fontes, fora dele. Calculado uma vez, na abertura.
* **No nome do arquivo:** as pirâmides e as materializações começam por ele (``cache.py``, ``materializacao.py``), e a
  pasta do Matplotlib também (``empacotamento/entrada.py``).
* :func:`gerado`: o exemplo e as demonstrações, que um projeto salvo pode apontar, são refeitos no mesmo lugar.
* :func:`faxina`: na primeira abertura de outra versão, apaga o que as anteriores deixaram.
* :data:`CACHES`: a lista das pastas do cache, uma só: a faxina e o "Apagar os dados" (``servicos/redefinir.py``) a leem.

Só a biblioteca padrão: o ``empacotamento/entrada.py`` o importa antes de tudo.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Callable, Collection
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DIGITOS = 12
PACOTES = ("supraharmonicos", "sh_placa", "sh_analyzer_gui")
EXTENSAO_DO_SELO = ".selo"


@dataclass(frozen=True)
class Cache:
    """Uma pasta dentro da pasta do cache. ``nomes``: como o programa chama o que põe nela, em qualquer versão, com o selo no
    começo desde a v1.4.8 (uma expressão regular); a faxina apaga os de outra versão, e nada que não se chame assim: a
    pasta do cache pode ser uma escolhida, com outras coisas dentro. ``por_que_fica``: por que os dela não são refeitos a
    cada versão. ``so_no_sistema``: não vai para a pasta escolhida."""

    pasta: str
    nomes: str = ""
    por_que_fica: str = ""
    so_no_sistema: bool = False


CACHES = (
    Cache("piramides", r".+-c\d+-f\d+-\d+x\d+\.shpir(\..+\.tmp)?"),
    Cache("materializacoes", r"([0-9a-f]{12}-)?[0-9a-f]{32}\.(f64|f32|shpir)(\..+\.tmp)?"),
    Cache("matplotlib", r"[0-9a-f]{12}(-[0-9a-f]{8})?", so_no_sistema=True),
    Cache("exemplos", por_que_fica="refeito no mesmo lugar ao ser aberto (gerado)"),
    Cache("demonstracoes", por_que_fica="refeitas no mesmo lugar ao serem abertas (gerado)"),
    Cache("pacotes", por_que_fica="a captura extraída de um pacote: o CRC dela é conferido a cada abertura"),
    Cache("miniaturas", por_que_fica="o desenho de cada projeto recente, que só se refaz ao salvá-lo"),
)


def _resumo(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8", "surrogatepass")).hexdigest()[:DIGITOS]


def das_fontes(pasta: Path) -> str:
    """O selo de quem roda pelas fontes: muda com qualquer uma delas, e com o NumPy e o SciPy, que fazem as contas."""
    from importlib import metadata

    partes = []
    for pacote in PACOTES:
        for fonte in sorted((pasta / pacote).rglob("*.py")):
            estado = fonte.stat()
            partes.append(f"{fonte.relative_to(pasta).as_posix()}:{estado.st_size}:{estado.st_mtime_ns}")
    for biblioteca in ("numpy", "scipy"):
        try:
            partes.append(f"{biblioteca}:{metadata.version(biblioteca)}")
        except metadata.PackageNotFoundError:
            pass
    return _resumo("\n".join(partes))


def _estado_do_executavel() -> tuple[int, int] | None:
    """O tamanho e a data do executável do pacote; None fora dele, ou sem o arquivo."""
    if not getattr(sys, "frozen", False):
        return None
    try:
        estado = os.stat(sys.executable)
    except OSError:
        return None
    return estado.st_size, estado.st_mtime_ns


@lru_cache(maxsize=1)
def na_abertura() -> tuple[int, int] | None:
    """O executável como estava quando este processo abriu (a partida pede o selo, que o lê)."""
    return _estado_do_executavel()


@lru_cache(maxsize=1)
def selo() -> str:
    """O selo desta versão do programa (ver o módulo). No pacote, o executável leva o código do programa dentro dele: outra
    versão, ou a mesma montada de novo, tem outro tamanho ou outra data."""
    estado = na_abertura()
    return das_fontes(Path(__file__).resolve().parents[2]) if estado is None else _resumo(f"{estado[0]}:{estado[1]}")


def trocado() -> bool:
    """Se o executável do pacote não é mais o que este processo abriu: o programa foi atualizado com ele aberto. O que ainda
    não foi carregado sairia do arquivo novo, no lugar errado (CAC-02). Sem o arquivo (desinstalado, ou o meio da troca),
    não há o que reabrir."""
    agora = _estado_do_executavel()
    return agora is not None and agora != na_abertura()


def instalacao() -> Path:
    """Onde esta instalação está: o AppImage (o executável dele fica numa pasta que muda a cada abertura), o executável, ou a
    pasta das fontes."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parents[2]
    return Path(os.environ.get("APPIMAGE") or sys.executable)


# ------------------------------------------------------------------ o arquivo gerado


def gerado(caminho: Path, gravar: Callable[[Path], object]) -> Path:
    """O arquivo que o programa gera em ``caminho`` (o exemplo), feito por esta versão: se falta, ou se é de outra,
    ``gravar`` o faz numa pasta provisória, com o mesmo nome (o cabeçalho o guarda), e ele toma o lugar de uma vez. Quem
    tem o antigo aberto continua com ele inteiro; no Windows, que não troca um arquivo aberto, fica o antigo."""
    marca = caminho.with_name(caminho.name + EXTENSAO_DO_SELO)
    try:
        if caminho.is_file() and marca.read_text(encoding="ascii") == selo():
            return caminho
    except (OSError, ValueError):
        pass
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".", dir=caminho.parent) as provisoria:
        novo = Path(provisoria) / caminho.name
        gravar(novo)
        try:
            os.replace(novo, caminho)
        except PermissionError:
            if not caminho.is_file():
                raise
            return caminho
    marca.write_text(selo(), encoding="ascii")
    return caminho


# ------------------------------------------------------------------ a primeira abertura de outra versão


def registrar(guardado: str, onde: Path | None = None) -> tuple[str, set[str]] | None:
    """A conta dos selos das instalações deste computador (a do pacote, um AppImage, as fontes), que dividem o cache.
    ``guardado``: o texto da configuração. Devolve ``(o texto novo, os selos em uso)``, ou None se esta instalação já está
    nele com o selo de agora. As que não estão mais no disco saem."""
    onde = instalacao() if onde is None else onde
    try:
        selos = dict(json.loads(guardado))
    except (ValueError, TypeError):
        selos = {}
    if selos.get(str(onde)) == selo():
        return None
    selos[str(onde)] = selo()
    selos = {caminho: str(s) for caminho, s in selos.items() if Path(caminho).exists()}
    return json.dumps(selos, ensure_ascii=False), set(selos.values())


def _tamanho(caminho: Path) -> int:
    if caminho.is_dir():
        return sum(_tamanho(c) for c in caminho.iterdir())
    return caminho.stat().st_size


def faxina(pasta: Path, em_uso: Collection[str]) -> int:
    """Apaga da pasta do cache o que o programa pôs nela e não é de nenhum dos selos ``em_uso`` (só das que o levam no
    nome); devolve os bytes liberados. O que o sistema não deixa apagar (um arquivo aberto, no Windows) fica para a
    próxima."""
    prefixos = tuple(f"{s}-" for s in em_uso)
    liberados = 0
    for cache in CACHES:
        dentro = pasta / cache.pasta
        if not cache.nomes or not dentro.is_dir():
            continue
        for item in dentro.iterdir():
            if item.name.startswith(prefixos) or not re.fullmatch(cache.nomes, item.name):
                continue
            try:
                tamanho = _tamanho(item)
                shutil.rmtree(item) if item.is_dir() else item.unlink()
                liberados += tamanho
            except OSError:
                pass
    return liberados
