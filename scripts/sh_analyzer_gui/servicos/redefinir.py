"""Voltar às configurações de fábrica e apagar os dados do aplicativo neste computador (Configurações → Redefinir).

* :func:`restaurar_de_fabrica` tira da configuração tudo o que é preferência (a aparência, os números, os atalhos, as
  pastas, os limites do cache, a janela e os painéis). Fica o que a pessoa fez ou viu (:data:`FICAM_NA_RESTAURACAO`:
  os recentes, as suas unidades, os estilos e os modelos de figura, as disposições, as placas conhecidas);
* :func:`apagar_os_dados` apaga tudo o que o aplicativo guardou fora dos projetos (:func:`alvos`): a configuração
  inteira, a chave SSH da placa, a recuperação automática, as curvas de limite, o cache, o log, as pastas temporárias e
  as senhas da placa no cofre do sistema. Os projetos, as capturas e as pastas escolhidas nas Configurações ficam (do
  cache escolhido, só as pastas que o aplicativo criou dentro dele).

Os dois rodam depois de a janela fechar (:func:`pedir_ao_fechar` e :func:`executar_o_pedido`, no ``app.main``): o
fechamento grava a janela e os painéis, e uma restauração antes disso seria desfeita por ele; e os arquivos do cache
ainda abertos não se apagam no Windows.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import configuracao, preferencias, registro
from ..idioma import N_

log = logging.getLogger(__name__)

FICAM_NA_RESTAURACAO = (
    "recentes",
    "unidades/proprias",
    "figuras/modelos_de_estilo",
    "figuras/modelos_de_figura",
    "janela/disposicoes",
    "anotacoes/carimbos",
    "placa/conhecidas",
    "capturas/sem_cabecalho",
    "atualizacoes/ultima_versao_aberta",
)
"""As chaves (ou os grupos) que a restauração não toca: o que a pessoa criou ou viu, e não uma preferência."""
PASTAS_DO_CACHE = ("piramides", "materializacoes", "pacotes", "exemplos", "miniaturas", "matplotlib")
"""As pastas que o aplicativo cria dentro da pasta do cache (que pode ser uma escolhida: ela mesma fica)."""
PREFIXOS_TEMPORARIOS = ("sh-analyzer-", "sh-placa-simulada-")
RESTAURAR, APAGAR = "restaurar", "apagar"


def _fica(chave: str) -> bool:
    return any(chave == f or chave.startswith(f + "/") for f in FICAM_NA_RESTAURACAO)


def restaurar_de_fabrica() -> list[str]:
    """Tira da configuração as preferências (menos :data:`FICAM_NA_RESTAURACAO`); devolve as chaves tiradas."""
    c = configuracao.configuracoes()
    tiradas = [k for k in c.allKeys() if not _fica(k)]
    for chave in tiradas:
        c.remove(chave)
    c.sync()
    log.info("as configurações de fábrica: %d chaves tiradas", len(tiradas))
    return tiradas


# ------------------------------------------------------------------ apagar os dados


@dataclass(frozen=True)
class Alvo:
    """Uma pasta ou um arquivo que :func:`apagar_os_dados` apaga, com o nome que a confirmação mostra (a
    traduzir: ``idioma.t``)."""

    nome: str
    caminho: Path


def _pasta_do_log() -> Path:
    return registro.pasta_do_log()


def _bases_do_cache() -> set[Path]:
    """A pasta do cache em uso, a padrão e a do sistema (uma escolhida antes deixa as pastas na padrão)."""
    from platformdirs import user_cache_dir

    return {
        preferencias.pasta("cache"),
        preferencias.pasta_padrao("cache"),
        Path(user_cache_dir("sh-analyzer", appauthor=False)),
    }


def _pasta_temporaria() -> Path:
    return Path(tempfile.gettempdir())


def alvos() -> list[Alvo]:
    """O que o aplicativo guardou neste computador, fora dos projetos e das capturas (só o que existe)."""
    lista = [
        Alvo(
            N_("A configuração (as preferências, os recentes, as placas conhecidas)"),
            Path(configuracao.configuracoes().fileName()),
        ),
        Alvo(N_("A chave SSH do aplicativo e os hosts da placa"), preferencias.pasta_da_placa()),
        Alvo(N_("A recuperação automática dos projetos sem título"), configuracao.pasta_de_recuperacao()),
        Alvo(N_("As curvas de limite salvas"), configuracao.pasta_dos_limites()),
        Alvo(N_("O log"), _pasta_do_log()),
    ]
    for base in sorted(_bases_do_cache()):
        for nome in PASTAS_DO_CACHE:
            lista.append(Alvo(N_("O cache"), base / nome))
    temporaria = _pasta_temporaria()
    try:
        for caminho in sorted(temporaria.iterdir()):
            if caminho.name.startswith(PREFIXOS_TEMPORARIOS) and caminho.is_dir():
                lista.append(Alvo(N_("As pastas temporárias"), caminho))
    except OSError:
        pass
    vistos: set[Path] = set()
    unicos = []
    for alvo in lista:
        if alvo.caminho not in vistos and alvo.caminho.exists():
            vistos.add(alvo.caminho)
            unicos.append(alvo)
    return unicos


def tamanho(caminho: Path) -> int:
    """Os bytes de um arquivo ou de uma pasta inteira (o que não se lê conta zero)."""
    try:
        if caminho.is_file():
            return caminho.stat().st_size
        return sum(f.stat().st_size for f in caminho.rglob("*") if f.is_file())
    except OSError:
        return 0


def contas_da_placa() -> list[str]:
    """As contas (``debian@192.168.6.2``) das placas conhecidas, cujas senhas o cofre do sistema pode guardar."""
    contas = []
    for placa in preferencias.placas_conhecidas():
        for destino in placa.destinos:
            if destino.conta not in contas:
                contas.append(destino.conta)
    return contas


def _esquecer_as_senhas(contas: list[str]) -> None:
    if not contas:
        return
    try:
        from sh_placa.chaves import CofreDeSenhas
    except ImportError:  # o Python sem a parte da placa
        return
    cofre = CofreDeSenhas()
    for conta in contas:
        try:
            cofre.esquecer(conta)
        except Exception as e:  # noqa: BLE001 — um cofre trancado ou ausente não impede o resto
            log.warning("a senha de %s ficou no cofre do sistema: %s", conta, e)


def _apagar(caminho: Path) -> bool:
    try:
        if caminho.is_dir() and not caminho.is_symlink():
            shutil.rmtree(caminho)
        elif caminho.exists() or caminho.is_symlink():
            caminho.unlink()
    except OSError as e:
        log.warning("não apagou %s: %s", caminho, e)
        return False
    return True


def _tirar_as_pastas_vazias(caminho: Path) -> None:
    """As pastas de cima, vazias depois de apagar, que são do aplicativo (o nome dele no caminho)."""
    pasta = caminho.parent
    for _ in range(3):
        if "sh-analyzer" not in str(pasta).lower() or pasta == pasta.parent:
            return
        try:
            pasta.rmdir()  # só a vazia
        except OSError:
            return
        pasta = pasta.parent


def _apagar_depois(restos: list[Path]) -> None:
    """No Windows, um arquivo aberto (um do cache, o log) não se apaga: um ``cmd`` sem janela tenta de novo depois
    de este processo sair."""
    if sys.platform != "win32" or not restos:
        return
    partes = ["ping -n 4 127.0.0.1 >nul"]
    for caminho in restos:
        partes.append(f'rmdir /s /q "{caminho}"' if caminho.is_dir() else f'del /f /q "{caminho}"')
    bandeiras = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    try:
        subprocess.Popen(
            ["cmd.exe", "/c", " & ".join(partes)],
            creationflags=bandeiras,
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as e:
        log.warning("não deixou a limpeza para depois: %s", e)


def _fechar_o_log() -> None:
    """Fecha o arquivo do log do aplicativo (no Windows, aberto ele não se apaga); os outros registros ficam."""
    pasta = _pasta_do_log().resolve()
    raiz = logging.getLogger()
    for manipulador in list(raiz.handlers):
        arquivo = getattr(manipulador, "baseFilename", None)
        if arquivo and pasta in Path(arquivo).resolve().parents:
            raiz.removeHandler(manipulador)
            manipulador.close()


def apagar_os_dados() -> list[Path]:
    """Apaga os :func:`alvos` e esquece as senhas da placa; devolve o que não saiu (no Windows, apagado depois de o
    aplicativo fechar). O arquivo do log fecha antes (ele também é apagado)."""
    contas = contas_da_placa()
    lista = alvos()
    _esquecer_as_senhas(contas)
    _fechar_o_log()
    restos = []
    for alvo in lista:
        if _apagar(alvo.caminho):
            _tirar_as_pastas_vazias(alvo.caminho)
        else:
            restos.append(alvo.caminho)
    _apagar_depois(restos)
    return restos


# ------------------------------------------------------------------ depois de a janela fechar

_pedido: str | None = None


def pedir_ao_fechar(acao: str) -> None:
    """``acao`` (:data:`RESTAURAR` ou :data:`APAGAR`) roda quando a janela fechar (:func:`executar_o_pedido`)."""
    global _pedido
    if acao not in (RESTAURAR, APAGAR):
        raise ValueError(f"pedido desconhecido: {acao!r}")
    _pedido = acao


def cancelar_o_pedido() -> None:
    global _pedido
    _pedido = None


def pedido() -> str | None:
    return _pedido


def executar_o_pedido(reabrir: Callable[[], object]) -> str | None:
    """O pedido feito (no ``app.main``, depois do laço de eventos): restaura e reabre o aplicativo, ou apaga os dados
    (e ele fica fechado). Devolve o que fez."""
    global _pedido
    acao, _pedido = _pedido, None
    if acao == RESTAURAR:
        restaurar_de_fabrica()
        reabrir()
    elif acao == APAGAR:
        restos = apagar_os_dados()
        if restos:
            sys.stderr.write("ficou para depois: " + ", ".join(map(str, restos)) + "\n")
    return acao


__all__ = [
    "APAGAR",
    "Alvo",
    "FICAM_NA_RESTAURACAO",
    "RESTAURAR",
    "alvos",
    "apagar_os_dados",
    "cancelar_o_pedido",
    "contas_da_placa",
    "executar_o_pedido",
    "pedido",
    "pedir_ao_fechar",
    "restaurar_de_fabrica",
    "tamanho",
]
