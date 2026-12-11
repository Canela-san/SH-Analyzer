"""O manifesto do winget (DIS-02): ``winget install Canela-san.SH-Analyzer`` baixa o instalador da release, com a soma
conferida.

    python3 empacotamento/winget.py SAIDA --versao 1.4.3 --sha256 SOMA

Grava em ``SAIDA/manifests/c/Canela-san/SH-Analyzer/<versão>/`` os quatro arquivos que o ``microsoft/winget-pkgs`` pede (a
versão, o instalador e os textos em português e em inglês). O ``.github/workflows/winget.yml`` os gera de cada release
publicada, valida e instala por eles; quem os envia é o dono do projeto (``empacotamento/LOJA.md``).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ID = "Canela-san.SH-Analyzer"
ESQUEMA = "1.10.0"
PROJETO = "https://github.com/Canela-san/SH-Analyzer"
CODIGO_DO_PRODUTO = (
    "{CE39F86A-61D4-48AD-92F5-456A0D44150E}_is1"  # o AppId do sh-analyzer-gui.iss, como o Windows o lista
)
MARCADORES = [
    "supraharmonics",
    "power-quality",
    "fft",
    "spectrum-analyzer",
    "oscilloscope",
    "beaglebone",
    "signal-processing",
]
TEXTOS = {
    "en-US": {
        "curto": "Capture and analysis of supraharmonics (2 to 150 kHz) in power grids and loads.",
        "longo": (
            "Opens captures from the SH-Analyzer board, CSV, HDF5 and other formats, and shows them in time, spectrum, IEC "
            "bands, spectrogram, harmonics, power quality and events, with the uncertainty of each number. It also controls "
            "the board, applies probe calibration and exports publication-ready figures and reports. Free for noncommercial "
            "use."
        ),
    },
    "pt-BR": {
        "curto": "Captura e análise de supraharmônicos (2 a 150 kHz) em redes e cargas elétricas.",
        "longo": (
            "Abre as capturas da placa do SH-Analyzer, CSV, HDF5 e outros formatos, e as mostra no tempo, no espectro, nas "
            "bandas IEC, no espectrograma, nos harmônicos, na qualidade de energia e nos eventos, com a incerteza de cada "
            "número. Também controla a placa, aplica a calibração das sondas e exporta figuras e relatórios prontos para "
            "publicar. Gratuito para uso não comercial."
        ),
    },
}


def _yaml(campos: dict, tipo: str) -> str:
    """O YAML de um manifesto. Cada valor vai em JSON, que é YAML: assim, a versão e a data não viram números."""
    linhas = [
        f"# yaml-language-server: $schema=https://aka.ms/winget-manifest.{tipo}.{ESQUEMA}.schema.json",
        "",
    ]
    for campo, valor in {**campos, "ManifestType": tipo, "ManifestVersion": ESQUEMA}.items():
        linhas.append(f"{campo}: {json.dumps(valor, ensure_ascii=False)}")
    return "\n".join(linhas) + "\n"


def manifestos(versao: str, sha256: str, lancada: date) -> dict[str, str]:
    """Os quatro arquivos: o nome e o texto."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", versao):
        raise SystemExit(f"a versão {versao!r} não é X.Y.Z")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256):
        raise SystemExit("a soma não é um SHA-256")
    comum = {"PackageIdentifier": ID, "PackageVersion": versao}
    instalador = {
        **comum,
        "InstallerLocale": "pt-BR",
        "Platform": ["Windows.Desktop"],
        "MinimumOSVersion": "10.0.17763.0",
        "InstallerType": "inno",
        "Scope": "user",
        "InstallModes": ["interactive", "silent", "silentWithProgress"],
        "UpgradeBehavior": "install",
        "FileExtensions": ["shproj"],
        "ProductCode": CODIGO_DO_PRODUTO,
        "ReleaseDate": lancada.isoformat(),
        "Installers": [
            {
                "Architecture": "x64",
                "InstallerUrl": f"{PROJETO}/releases/download/v{versao}/sh-analyzer-v{versao}-windows-x64.exe",
                "InstallerSha256": sha256.upper(),
            }
        ],
    }

    def textos(idioma: str) -> dict:
        return {
            **comum,
            "PackageLocale": idioma,
            "Publisher": "Gabriel Canela",
            "PublisherUrl": "https://github.com/Canela-san",
            "PublisherSupportUrl": f"{PROJETO}/issues",
            "PackageName": "SH-Analyzer",
            "PackageUrl": PROJETO,
            "License": "PolyForm Noncommercial 1.0.0",
            "LicenseUrl": f"{PROJETO}/blob/main/LICENSE",
            "ShortDescription": TEXTOS[idioma]["curto"],
            "Description": TEXTOS[idioma]["longo"],
            "Tags": MARCADORES,
            "ReleaseNotesUrl": f"{PROJETO}/releases/tag/v{versao}",
        }

    return {
        f"{ID}.yaml": _yaml({**comum, "DefaultLocale": "en-US"}, "version"),
        f"{ID}.installer.yaml": _yaml(instalador, "installer"),
        f"{ID}.locale.en-US.yaml": _yaml({**textos("en-US"), "Moniker": "sh-analyzer"}, "defaultLocale"),
        f"{ID}.locale.pt-BR.yaml": _yaml(textos("pt-BR"), "locale"),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Grava o manifesto do winget de uma versão publicada.")
    p.add_argument("saida", type=Path)
    p.add_argument("--versao", required=True, help="X.Y.Z")
    p.add_argument("--sha256", required=True, help="a soma do instalador do Windows (o SHA256SUMS da release)")
    p.add_argument("--data", type=date.fromisoformat, default=date.today(), help="a da release (AAAA-MM-DD)")
    args = p.parse_args(argv)
    editor, pacote = ID.split(".")
    pasta = args.saida / "manifests" / editor[0].lower() / editor / pacote / args.versao
    pasta.mkdir(parents=True, exist_ok=True)
    for nome, texto in manifestos(args.versao, args.sha256, args.data).items():
        (pasta / nome).write_text(texto, encoding="utf-8", newline="\n")
    sys.stdout.write(f"{pasta}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
