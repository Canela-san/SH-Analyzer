"""O relato de um problema num clique (docs/gui-melhorias.md, 10.1; a ação "Relatar um problema"): um ``.zip`` para
mandar a quem cuida do programa, com o que ajuda a achar a causa e nada do trabalho do usuário.

Dentro:

* ``LEIA-ME.txt``: o que é o pacote e o que mandar junto (o que fazia, o que esperava, o que viu);
* ``versoes.txt``: o aplicativo, o Python, o Qt, o PySide6, o PyQtGraph, o NumPy, o sistema e a tela, o OpenGL;
* ``graficos.txt``: o estado de cada gráfico aberto (``graficos/diagnostico.py``: a geometria e os nomes dos traços);
* ``log/``: os arquivos do registro do aplicativo (os últimos :data:`BYTES_DE_CADA_LOG` de cada um) e os estados dos
  gráficos gravados antes (o Ctrl+Alt+Shift+G).

**Fica de fora:** as capturas, os projetos, as figuras, os textos do caderno e as configurações (que têm caminhos).
"""

from __future__ import annotations

import platform
import sys
import zipfile
from datetime import datetime
from pathlib import Path

BYTES_DE_CADA_LOG = 2_000_000
ARQUIVOS_DO_LOG = 20
URL_DAS_ISSUES = "https://github.com/Canela-san/SH-Analyzer/issues"

LEIA_ME = """O relato de um problema do SH-Analyzer ({quando}).

Mande este arquivo junto com:
- o que você fazia quando o problema apareceu;
- o que esperava ver e o que viu (uma foto da tela ajuda);
- se ele volta fazendo a mesma coisa.

Dentro: as versões, o estado dos gráficos abertos e o registro do aplicativo. As capturas, os projetos, as figuras,
o caderno e as configurações ficam de fora.
"""


def versoes() -> str:
    """As versões e o ambiente, uma por linha."""
    from PySide6 import __version__ as pyside
    from PySide6.QtCore import QCoreApplication, qVersion
    from PySide6.QtGui import QGuiApplication

    linhas = [
        f"SH-Analyzer {QCoreApplication.applicationVersion() or '?'}",
        f"Python {sys.version.split()[0]} ({platform.python_implementation()})",
        f"Qt {qVersion()} · PySide6 {pyside} · plataforma {QGuiApplication.platformName()}",
        f"Sistema: {platform.platform()} ({platform.machine()})",
    ]
    for nome in ("pyqtgraph", "numpy", "scipy", "matplotlib", "h5py"):
        try:
            modulo = __import__(nome)
            linhas.append(f"{nome} {getattr(modulo, '__version__', '?')}")
        except ImportError:
            linhas.append(f"{nome}: ausente")
    try:
        from ..graficos.opengl import opengl_ligado

        linhas.append(f"OpenGL nos gráficos: {'ligado' if opengl_ligado() else 'desligado'}")
    except ImportError:
        pass
    for tela in QGuiApplication.screens():
        g = tela.geometry()
        linhas.append(f"Tela {tela.name()}: {g.width()}×{g.height()}, escala {tela.devicePixelRatio():g}")
    return "\n".join(linhas) + "\n"


def nome_do_sistema() -> str:
    """O sistema como o modelo da issue o pede ("Ubuntu 24.04.1 LTS", "Windows 11", "macOS 15.1"): sem o nome do computador
    nem o de quem o usa."""
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    if sys.platform.startswith("linux"):
        try:
            return platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
        except OSError:
            return "Linux"
    return f"{platform.system()} {platform.release()}".strip()


def url_da_issue(titulo: str = "") -> str:
    """A página do GitHub que abre uma issue pelo modelo ``defeito.yml``, com a versão e o sistema já preenchidos (os ids dos
    campos do modelo). Nada é enviado: quem escreve e manda é o usuário, e o ``.zip`` do relato ele anexa à mão."""
    from urllib.parse import urlencode

    from PySide6.QtCore import QCoreApplication

    campos = {
        "template": "defeito.yml",
        "title": f"[defeito] {titulo}".rstrip() + ("" if titulo else " "),
        "versao": QCoreApplication.applicationVersion() or "?",
        "sistema": nome_do_sistema(),
    }
    return f"{URL_DAS_ISSUES}/new?{urlencode(campos)}"


def _logs(pasta: Path) -> list[Path]:
    if not pasta.is_dir():
        return []
    arquivos = [p for p in pasta.iterdir() if p.is_file() and (p.suffix in (".log", ".txt") or ".log." in p.name)]
    return sorted(arquivos, key=lambda p: p.stat().st_mtime, reverse=True)[:ARQUIVOS_DO_LOG]


def montar_relato(destino: Path, *, raiz=None, pasta_do_log: Path | None = None) -> Path:
    """Grava o relato em ``destino`` (um ``.zip``; a extensão entra se faltar) e devolve o caminho. ``raiz``: a janela
    cujos gráficos entram (sem ela, todas)."""
    from ..graficos import diagnostico
    from ..registro import pasta_do_log as pasta_padrao

    destino = Path(destino)
    if destino.suffix.lower() != ".zip":
        destino = destino.with_name(destino.name + ".zip")
    destino.parent.mkdir(parents=True, exist_ok=True)
    pasta = pasta_do_log or pasta_padrao()
    quando = datetime.now().isoformat(timespec="seconds")
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("relato/LEIA-ME.txt", LEIA_ME.format(quando=quando))
        z.writestr("relato/versoes.txt", versoes())
        try:
            z.writestr("relato/graficos.txt", diagnostico.estado(raiz))
        except RuntimeError as erro:  # um gráfico apagado no meio: o resto do relato sai
            z.writestr("relato/graficos.txt", f"não deu para ler o estado dos gráficos: {erro}\n")
        for arquivo in _logs(pasta):
            try:
                with arquivo.open("rb") as f:
                    tamanho = arquivo.stat().st_size
                    f.seek(max(0, tamanho - BYTES_DE_CADA_LOG))
                    z.writestr(f"relato/log/{arquivo.name}", f.read())
            except OSError:
                continue
    return destino


__all__ = ["montar_relato", "versoes"]
