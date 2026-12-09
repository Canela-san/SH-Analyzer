"""As bibliotecas opcionais de que funções principais dependem, conferidas logo depois de a janela abrir.

O código-fonte rodado sem a parte ``placa`` do ``pyproject.toml`` abria em silêncio: a falta só aparecia como uma
linha na lista de placas da Aquisição, e só para quem ia até lá. Agora ela vira um aviso no painel de Avisos (com o
contador vermelho) e um toast, dizendo o que não vai funcionar e como instalar. Os instaladores levam todas.

A conferência não importa nada (o ``find_spec`` só procura o módulo): a partida continua sem a rede da placa
(``test_arquitetura``).
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication

from ..dados.captura import Aviso

ORIGEM = "bibliotecas"
COMANDO = 'pip install "sh-analyzer[gui,placa]"'
COMANDO_DO_CODIGO = "uv sync --extra gui --extra placa"


def _t(texto: str) -> str:
    return QCoreApplication.translate("Dependencias", texto)


@dataclass(frozen=True)
class Dependencia:
    modulo: str          # o nome do import
    pacote: str          # o nome no pip
    funcao: str          # o que não funciona sem ela (para a tela)
    essencial: bool      # sem ela, uma função principal para (a conexão com a placa)


def opcionais() -> tuple[Dependencia, ...]:
    """As da parte ``placa``: a Aquisição inteira depende delas."""
    return (
        Dependencia("asyncssh", "asyncssh", _t("a conexão com a placa (o SSH e o SFTP da Aquisição)"), True),
        Dependencia("keyring", "keyring", _t("as chaves e as senhas da placa (o cofre do sistema)"), True),
        Dependencia("zeroconf", "zeroconf", _t("a busca da placa na rede (o mDNS)"), False),
        Dependencia("serial", "pyserial", _t("a busca da placa pelo cabo USB (a porta serial)"), False),
        Dependencia("pyte", "pyte", _t("o terminal da placa"), False),
    )


def faltando(existe: Callable[[str], object] = importlib.util.find_spec) -> list[Dependencia]:
    """As opcionais que este Python não tem (``existe`` devolve ``None`` para um módulo que falta)."""
    faltas = []
    for dependencia in opcionais():
        try:
            achou = existe(dependencia.modulo) is not None
        except (ImportError, ValueError):
            achou = False
        if not achou:
            faltas.append(dependencia)
    return faltas


def aviso_das_faltas(faltas: list[Dependencia]) -> Aviso | None:
    """O aviso para a lista de Avisos: ``erro`` quando falta uma essencial; ``None`` sem faltas."""
    if not faltas:
        return None
    nivel = "erro" if any(d.essencial for d in faltas) else "aviso"
    pacotes = ", ".join(d.pacote for d in faltas)
    funcoes = "; ".join(dict.fromkeys(d.funcao for d in faltas))
    texto = _t("Faltam bibliotecas neste Python ({}), e não funcionam: {}. Instale-as com {} (no código-fonte, {}); "
               "os instaladores do SH-Analyzer já as trazem.").format(pacotes, funcoes, COMANDO, COMANDO_DO_CODIGO)
    return Aviso(nivel, texto)


def resumo_das_faltas(faltas: list[Dependencia]) -> str:
    """A frase curta do toast."""
    if any(d.essencial for d in faltas):
        return _t("Faltam bibliotecas da placa neste Python: a Aquisição não vai conectar. Veja os Avisos.")
    return _t("Faltam bibliotecas opcionais neste Python. Veja os Avisos.")


__all__ = ["ORIGEM", "Dependencia", "aviso_das_faltas", "faltando", "opcionais", "resumo_das_faltas"]
