#!/usr/bin/env python3
"""A página do projeto, em https://canela-san.github.io/SH-Analyzer/: monta o ``index.html`` a partir do modelo
(``site/index.html``), com a versão, os comandos do apt, os números de bancada do README e o espectro do topo.

    python3 site/montar.py SAIDA [--versao 1.4.5]     # a página, os estilos, as fontes e as imagens em SAIDA
    python site/montar.py --espectro                  # refaz o site/espectro.json (precisa do motor e do PySide6)

Só a biblioteca padrão na montagem: o ``.github/workflows/apt.yml`` a roda no Python do runner, depois de montar o
repositório apt na mesma pasta (o apt lê ``dists/``, ``pool/``, ``sh-analyzer.gpg`` e ``sh-analyzer.sources``, que
ficam onde estão; esta página só substitui o ``index.html`` da raiz). O manual entra em ``SAIDA/manual``.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

PASTA = Path(__file__).resolve().parent
RAIZ = PASTA.parent
sys.path.insert(0, str(RAIZ / "empacotamento"))

import deb  # noqa: E402
import repositorio_apt  # noqa: E402

ESPECTRO = PASTA / "espectro.json"
FAIXA_HZ = 100_000.0
"""O eixo do espectro do topo, linear de 0 a 100 kHz: a captura de exemplo é de 200 kS/s."""
FAIXA_DB = (-70.0, 50.0)
COLUNAS = 600
"""Quantos pontos o traço tem: o máximo de cada coluna, como o desenho do espectro no aplicativo."""
INICIO_DA_FAIXA_HZ = 2_000.0

FONTES = RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "fontes"
IMAGENS = RAIZ / "docs" / "images"
COPIAR = {
    "estilo.css": PASTA / "estilo.css",
    "pagina.js": PASTA / "pagina.js",
    "imagens/icone.svg": IMAGENS / "app-icon.svg",
    "imagens/aplicativo-claro.webp": IMAGENS / "readme" / "aplicativo-claro.webp",
    "imagens/aplicativo-escuro.webp": IMAGENS / "readme" / "aplicativo-escuro.webp",
    "imagens/cadeia-claro.svg": IMAGENS / "readme" / "cadeia-light.svg",
    "imagens/cadeia-escuro.svg": IMAGENS / "readme" / "cadeia-dark.svg",
    "imagens/previa-social.png": IMAGENS / "social-preview.png",  # a og:image (site/previa_social.py)
    "fontes/AtkinsonHyperlegibleNext-Regular.ttf": FONTES / "AtkinsonHyperlegibleNext-Regular.ttf",
    "fontes/AtkinsonHyperlegibleNext-SemiBold.ttf": FONTES / "AtkinsonHyperlegibleNext-SemiBold.ttf",
    "fontes/AtkinsonHyperlegibleNext-Bold.ttf": FONTES / "AtkinsonHyperlegibleNext-Bold.ttf",
    "fontes/OFL.txt": FONTES / "AtkinsonHyperlegibleNext-OFL.txt",
}

PICOS = (
    (16_000.0, "16 kHz", "um inversor"),
    (40_000.0, "~40 kHz", "drivers de LED"),
    (72_000.0, "72 kHz", "comunicação pela rede"),
)
"""Os supraharmônicos da captura de exemplo, como a descrição dela os nomeia (``gerar_exemplo``)."""


def versao_do_projeto() -> str:
    return tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def _markdown_curto(texto: str) -> str:
    """O pouco de markdown das células do README: ``**negrito**`` e ``código``."""
    texto = html.escape(texto.strip(), quote=False)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", texto)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", texto)


def numeros_de_bancada() -> list[tuple[str, str]]:
    """As linhas da tabela "Medida | Resultado" do README, que é de onde os números saem (um lugar só)."""
    linhas = (RAIZ / "README.md").read_text(encoding="utf-8").splitlines()
    inicio = linhas.index("| Medida | Resultado |") + 2
    tabela = []
    for linha in linhas[inicio:]:
        if not linha.startswith("|"):
            break
        medida, resultado = (c for c in linha.strip("|").split("|"))
        tabela.append((medida, resultado))
    if not tabela:
        raise SystemExit("a tabela de bancada do README está vazia")
    return tabela


def _citacao() -> dict[str, str]:
    """Os campos do CITATION.cff que a referência usa (sem o PyYAML: as linhas ``chave: valor`` do topo)."""
    campos: dict[str, str] = {}
    for linha in (RAIZ / "CITATION.cff").read_text(encoding="utf-8").splitlines():
        if m := re.match(r"\s*(?:- )?([a-z-]+):\s*\"?([^\">][^\"]*?)\"?\s*$", linha):
            campos.setdefault(m.group(1), m.group(2))
    return campos


def bibtex(versao: str) -> str:
    c = _citacao()
    ano = c["date-released"][:4]
    return "\n".join(
        [
            f"@software{{{c['family-names'].lower()}_sh_analyzer_{ano},",
            f"  author  = {{{c['family-names']}, {c['given-names']}}},",
            f"  title   = {{{c['title']}}},",
            f"  version = {{{versao}}},",
            f"  year    = {{{ano}}},",
            f"  url     = {{{c['repository-code']}}},",
            f"  license = {{{c['license']}}}",
            "}",
        ]
    )


def _x(hz: float) -> float:
    return 1000.0 * hz / FAIXA_HZ


def _y(db: float) -> float:
    baixo, alto = FAIXA_DB
    return 300.0 * (alto - min(max(db, baixo), alto)) / (alto - baixo)


def desenho_do_espectro() -> dict[str, str]:
    """O traço do topo, em coordenadas de 1000 × 300 (o SVG estica: o traço não engrossa, os rótulos são HTML)."""
    dados = json.loads(ESPECTRO.read_text(encoding="utf-8"))
    pontos = list(zip(dados["freqs_hz"], dados["db"], strict=True))
    caminho = "M" + " L".join(f"{_x(f):.1f},{_y(d):.1f}" for f, d in pontos)
    area = f"{caminho} L{_x(pontos[-1][0]):.1f},300 L{_x(pontos[0][0]):.1f},300 Z"
    rotulos = []
    for hz, nome, origem in PICOS:
        db = max(d for f, d in pontos if abs(f - hz) <= 1500)
        rotulos.append(
            f'<span class="rotulo" style="left:{_x(hz) / 10:.2f}%;top:{_y(db) / 3:.2f}%">'
            f"<strong>{html.escape(nome)}</strong> {html.escape(origem)}</span>"
        )
    db60 = max(d for f, d in pontos if f <= 200)
    rotulos.append(
        f'<span class="rotulo rotulo-rede" style="left:0%;top:{_y(db60) / 3:.2f}%"><strong>60 Hz</strong> a rede</span>'
    )
    grade = "".join(
        f'<line x1="{_x(k * 10_000):.0f}" y1="0" x2="{_x(k * 10_000):.0f}" y2="300"/>' for k in range(1, 10)
    )
    grade += "".join(f'<line x1="0" y1="{_y(db):.1f}" x2="1000" y2="{_y(db):.1f}"/>' for db in range(-80, 60, 20))
    eixo = "".join(f'<span style="left:{_x(k * 10_000) / 10:.0f}%">{k * 10} kHz</span>' for k in range(0, 11, 2))
    return {
        "@ESPECTRO_TRACO@": caminho,
        "@ESPECTRO_AREA@": area,
        "@ESPECTRO_GRADE@": grade,
        "@ESPECTRO_CORTE@": f"{_x(INICIO_DA_FAIXA_HZ):.1f}",
        "@ESPECTRO_ROTULOS@": "\n".join(rotulos),
        "@ESPECTRO_EIXO@": eixo,
        "@ESPECTRO_RESOLUCAO@": f"{dados['resolucao_hz']:g}",
    }


def pagina(versao: str) -> str:
    projeto = deb.URL_DO_PROJETO
    baixar = f"{projeto}/releases/download/v{versao}"
    trocas = {
        "@VERSAO@": versao,
        "@PROJETO@": projeto,
        "@RELEASE@": f"{projeto}/releases/tag/v{versao}",
        "@SITE@": deb.URL_DO_REPOSITORIO + "/",
        "@BAIXAR_WINDOWS@": f"{baixar}/sh-analyzer-v{versao}-windows-x64.exe",
        "@BAIXAR_MAC_ARM@": f"{baixar}/sh-analyzer-v{versao}-macos-arm64.dmg",
        "@BAIXAR_MAC_INTEL@": f"{baixar}/sh-analyzer-v{versao}-macos-x86_64.dmg",
        "@BAIXAR_APPIMAGE@": f"{baixar}/sh-analyzer-v{versao}-linux-x86_64.AppImage",
        "@COMANDOS_DO_APT@": html.escape("\n".join(repositorio_apt.instrucoes()), quote=False),
        "@BIBTEX@": html.escape(bibtex(versao), quote=False),
        "@BANCADA@": "\n".join(
            f"<tr><th scope=row>{_markdown_curto(m)}</th><td>{_markdown_curto(r)}</td></tr>"
            for m, r in numeros_de_bancada()
        ),
        **desenho_do_espectro(),
    }
    texto = (PASTA / "index.html").read_text(encoding="utf-8")
    for chave, valor in trocas.items():
        texto = texto.replace(chave, valor)
    if sobrou := sorted(set(re.findall(r"@[A-Z_]+@", texto))):
        raise SystemExit(f"o modelo tem marcas sem valor: {', '.join(sobrou)}")
    return texto


def montar(saida: Path, versao: str | None = None) -> Path:
    saida.mkdir(parents=True, exist_ok=True)
    for destino, origem in COPIAR.items():
        (saida / destino).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origem, saida / destino)
    indice = saida / "index.html"
    indice.write_text(pagina(versao or versao_do_projeto()), encoding="utf-8")
    (saida / ".nojekyll").write_text("")  # o Pages serve os arquivos como estão
    return indice


def refazer_o_espectro() -> None:
    """O espectro de Welch da tensão da captura de exemplo do aplicativo, com o máximo de cada coluna."""
    import tempfile

    import numpy as np
    import supraharmonicos.api as api
    from sh_analyzer_gui.componentes.primeiros_passos import gerar_exemplo

    resolucao = 50.0
    with tempfile.TemporaryDirectory() as pasta:
        captura = api.abrir_captura(gerar_exemplo(Path(pasta)))
        canal = next(c.numero for c in captura.canais if c.grandeza == api.GRANDEZA_TENSAO)
        entrada = api.entrada_do_canal(captura, canal)
        espectro = api.espectro(
            entrada.sinal, entrada.taxa_hz, api.ParametrosEspectro(metodo="welch", modo="tom", resolucao_hz=resolucao)
        )
    freqs, db = np.asarray(espectro.freqs_hz), np.asarray(espectro.db)
    bordas = np.linspace(0.0, FAIXA_HZ, COLUNAS + 1)
    coluna = np.clip(np.searchsorted(bordas, freqs, side="right") - 1, 0, COLUNAS - 1)
    maximos = np.full(COLUNAS, -np.inf)
    np.maximum.at(maximos, coluna, db)
    centros = (bordas[:-1] + bordas[1:]) / 2
    dados = {
        "origem": "a captura de exemplo do aplicativo (exemplo-rede-60Hz.bin), o canal de tensão; site/montar.py --espectro",
        "resolucao_hz": resolucao,
        "freqs_hz": [round(float(f)) for f in centros],
        "db": [round(float(d), 1) for d in maximos],
    }
    ESPECTRO.write_text(json.dumps(dados, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    partes = argparse.ArgumentParser(
        description="A página do projeto: o index.html, os estilos, as fontes e as imagens."
    )
    partes.add_argument("saida", nargs="?", type=Path, help="a pasta do site (a do repositório apt, no workflow)")
    partes.add_argument("--versao", help="a versão dos links de download (padrão: a do pyproject.toml)")
    partes.add_argument("--espectro", action="store_true", help="refazer o site/espectro.json com o motor")
    args = partes.parse_args(argv)
    if args.espectro:
        refazer_o_espectro()
        print(ESPECTRO)
    if args.saida:
        print(montar(args.saida, args.versao.removeprefix("v") if args.versao else None))
    elif not args.espectro:
        partes.error("diga a pasta de saída (ou --espectro)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
