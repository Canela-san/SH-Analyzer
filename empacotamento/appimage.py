"""O AppImage (docs/gui-plano-v1.1.md, F.3): o aplicativo num arquivo só, que roda com dois cliques nas
distribuições sem o ``.deb`` (Fedora, Arch, openSUSE), montado da mesma pasta do PyInstaller:

- **a AppDir:** a pasta do aplicativo em ``usr/lib/sh-analyzer``, o ``AppRun`` que a chama, o ``.desktop`` do
  atalho (``sh_analyzer_gui.atalho``) e o ícone da marca na raiz (o ``appimagetool`` pede os dois ali);
- **o arquivo:** o ``appimagetool`` junta a AppDir num squashfs atrás do runtime estático (que roda sem a libfuse2 do
  sistema; sem FUSE nenhum, ``APPIMAGE_EXTRACT_AND_RUN=1``);
- **a atualização:** o arquivo leva, por dentro, onde está a versão nova (:data:`ATUALIZACAO`), e ao lado dele sai o
  ``.zsync``: o AppImageUpdate, o Gear Lever e o AppImageLauncher baixam só os pedaços que mudaram. O próprio aplicativo
  também se atualiza, sem nenhum deles (``servicos/versao_nova.py``).

O aplicativo, de dentro de um AppImage, usa o caminho do arquivo (``$APPIMAGE``) para reabrir e para o atalho
(``atalho.executavel_do_pacote``). A CI dos instaladores o abre em contêineres limpos do Fedora, do Arch e do
openSUSE (``empacotamento/testar_appimage.sh``).

    python3 empacotamento/appimage.py PASTA_DO_APP SAIDA --appimagetool CAMINHO [--versao V]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from sh_analyzer_gui import atalho  # noqa: E402

EXECUTAVEL = "sh-analyzer-gui"
PASTA_NA_APPDIR = Path("usr/lib/sh-analyzer")
ATUALIZACAO = "gh-releases-zsync|Canela-san|SH-Analyzer|latest|sh-analyzer-*-linux-x86_64.AppImage.zsync"
"""A informação de atualização do AppImage (a especificação dele): o ``.zsync`` da última release no GitHub."""
APPRUN = f"""#!/bin/sh
# O runtime do AppImage monta a AppDir e roda este: o aplicativo na pasta dele (o PyInstaller acha o resto pelo
# caminho de verdade do executável).
AQUI="$(dirname "$(readlink -f "$0")")"
exec "$AQUI/{PASTA_NA_APPDIR}/{EXECUTAVEL}" "$@"
"""


def montar(pasta_do_app: Path, appdir: Path) -> None:
    """A AppDir em ``appdir`` (o que o ``appimagetool`` empacota)."""
    if not (pasta_do_app / EXECUTAVEL).is_file():
        raise SystemExit(f"{pasta_do_app} não é a pasta do PyInstaller (sem o {EXECUTAVEL})")
    shutil.copytree(pasta_do_app, appdir / PASTA_NA_APPDIR, symlinks=True)
    apprun = appdir / "AppRun"
    apprun.write_text(APPRUN, encoding="utf-8")
    apprun.chmod(0o755)
    nome = atalho.ID_DO_APLICATIVO
    (appdir / f"{nome}.desktop").write_text(atalho.conteudo([nome], nome), encoding="utf-8")
    svg = (RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "app-icon.svg").read_bytes()
    (appdir / f"{nome}.svg").write_bytes(svg)
    icones = appdir / "usr/share/icons/hicolor/scalable/apps"
    icones.mkdir(parents=True)
    (icones / f"{nome}.svg").write_bytes(svg)


def construir(pasta_do_app: Path, saida: Path, appimagetool: Path, versao: str) -> Path:
    """Grava ``saida/sh-analyzer-<versão>-linux-x86_64.AppImage`` e o ``.zsync`` dele, e devolve o caminho."""
    saida.mkdir(parents=True, exist_ok=True)
    destino = saida / f"sh-analyzer-{versao}-linux-x86_64.AppImage"
    with tempfile.TemporaryDirectory(prefix="appdir-", dir=saida) as temporaria:
        appdir = Path(temporaria) / "SH-Analyzer.AppDir"
        montar(pasta_do_app, appdir)
        # O appimagetool é ele mesmo um AppImage: na CI (sem FUSE), extraído e rodado. Sem o AppStream: o metainfo
        # vai no .deb, e a validação dele aqui só atrasaria.
        ambiente = {**os.environ, "ARCH": "x86_64", "VERSION": versao, "APPIMAGE_EXTRACT_AND_RUN": "1"}
        # O appimagetool grava o .zsync na pasta de onde é chamado.
        comando = [str(appimagetool.resolve()), "--no-appstream", "--updateinformation", ATUALIZACAO]
        subprocess.run([*comando, str(appdir), str(destino)], check=True, env=ambiente, cwd=saida)
    destino.chmod(0o755)
    if not destino.with_name(f"{destino.name}.zsync").is_file():
        raise SystemExit(f"o appimagetool não gravou o {destino.name}.zsync (sem o zsyncmake?)")
    return destino


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monta o AppImage da pasta do PyInstaller.")
    parser.add_argument("pasta_do_app", type=Path)
    parser.add_argument("saida", type=Path)
    parser.add_argument("--appimagetool", type=Path, required=True)
    parser.add_argument("--versao", required=True)
    args = parser.parse_args(argv)
    sys.stdout.write(
        f"{construir(args.pasta_do_app.resolve(), args.saida.resolve(), args.appimagetool, args.versao)}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
