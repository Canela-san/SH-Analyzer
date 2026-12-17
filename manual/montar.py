"""O site da documentação (DOC-02): junta as páginas e chama o MkDocs. Ele vai para o GitHub Pages em ``/manual/``, ao lado do
repositório apt (``.github/workflows/apt.yml``).

    uv run --extra manual python manual/montar.py SAÍDA      # o site em SAÍDA
    uv run --extra manual python manual/montar.py --servir   # em http://127.0.0.1:8000, para ver antes

Nenhum texto mora aqui: o guia (``docs/gui-guide.md`` e ``.en.md``) é partido numa página por seção, as receitas
(``examples/recipes/``) rodam na hora, e o resto são os documentos de ``docs/``. Um link para um arquivo que não vira página
aponta para o GitHub. O MkDocs roda com ``--strict``: um link quebrado derruba a construção.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FONTE = RAIZ / "build" / "manual"
GITHUB = "https://github.com/Canela-san/SH-Analyzer/blob/main"
SECAO = re.compile(r"^## (?P<titulo>.+?) \{#(?P<id>[\w-]+)\}\s*$", re.MULTILINE)
LINK = re.compile(r"(?P<antes>!?\[[^\]]*\]\()(?P<alvo>[^)\s]+)(?P<depois>\))")

PAGINAS = {  # o documento do repositório: a página do site
    "docs/user-guide.md": "linha-de-comando.md",
    "docs/uncertainty.md": "incerteza.md",
    "docs/validation-report.md": "validacao.md",
    "docs/shan-format.md": "formato.md",
    "docs/software-architecture.md": "arquitetura.md",
    "docs/lab-procedure.md": "laboratorio.md",
    "docs/commercial-use.md": "uso-comercial.md",
    "docs/privacy.md": "privacidade.md",
    "CHANGELOG.md": "versoes.md",
    "CONTRIBUTING.md": "contribuir.md",
}
TEXTOS = {
    "pt": {
        "guia": "O aplicativo",
        "receitas": "Receitas",
        "inicio": "Início",
        "notebook": "Esta página é um programa que roda de ponta a ponta nesta versão. Baixe o [notebook]({n}) ou o [programa]({p}).",
        "no_aplicativo": '*No aplicativo: a paleta (Ctrl+K), "Demonstração".*',
    },
    "en": {
        "guia": "The application",
        "receitas": "Recipes",
        "inicio": "Home",
        "notebook": "",
        "no_aplicativo": '*In the application: the palette (Ctrl+K), "Demonstration".*',
    },
}
INICIO = {
    "pt": """# SH-Analyzer

Captura e análise de supraharmônicos (2 a 150 kHz) em redes e cargas elétricas: uma placa aberta, um aplicativo e um motor em
Python, com os números conferidos contra uma referência.

- **[Instalar](https://github.com/Canela-san/SH-Analyzer#-instalação)** no Linux, no Windows ou no macOS.
- **[Primeiros passos](guia/primeiros-passos.md)**: do nada à primeira medida, com a captura de exemplo.
- **[Receitas](receitas/01-first-measurement.md)**: cinco programas prontos, do arquivo ao artigo.
- **[A api em Python](api.md)**: as mesmas contas da tela, num script ou num notebook.
- **[O formato SHAN](formato.md)**: o `.bin` campo a campo, para ler em outra linguagem.
- **[Incerteza](incerteza.md)** e **[validação](validacao.md)**: de onde vem cada número, e o quanto ele acerta.

Este manual é o da versão {versao}.
""",
    "en": """# SH-Analyzer

Capture and analysis of supraharmonics (2 to 150 kHz) in power grids and loads: an open board, an application and a Python
engine, with its numbers checked against a reference.

- **[Install](https://github.com/Canela-san/SH-Analyzer#-instalação)** on Linux, Windows or macOS.
- **[First steps](guia/primeiros-passos.md)**: from nothing to the first measurement, with the example capture.

The application and this guide are in English; the recipes, the command line and the reference documents are in Portuguese, and
the pages below open in it.

This manual is for version {versao}.
""",
}
API = """# A api em Python

```python
import supraharmonicos.api as api

captura = api.abrir_captura("amostras/minha.bin")
entrada = api.entrada_do_canal(captura, 0)
api.analisar("qualidade", entrada)
```

É a porta que a interface, o lote e as extensões usam: os números saem iguais nos três. As [receitas](receitas/01-first-measurement.md)
mostram o uso, e aqui está a referência do que é público.

::: supraharmonicos.api
"""


def versao() -> str:
    return tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def secoes_do_guia(idioma: str) -> dict[str, tuple[str, str]]:
    """As seções do guia, pelo id: (o título, o texto sem o título)."""
    texto = (RAIZ / "docs" / ("gui-guide.md" if idioma == "pt" else "gui-guide.en.md")).read_text(encoding="utf-8")
    achadas = list(SECAO.finditer(texto))
    fins = [m.start() for m in achadas[1:]] + [len(texto)]
    return {m["id"]: (m["titulo"], texto[m.end() : fim].strip()) for m, fim in zip(achadas, fins, strict=True)}


def _com_links(texto: str, origem: Path, pagina: str) -> str:
    """Os links de ``texto`` (o documento ``origem``) como a página ``pagina`` os precisa: para outra página do site, ou para o
    arquivo no GitHub."""
    acima = "../" * pagina.count("/")

    def trocar(m: re.Match) -> str:
        alvo, _, ancora = m["alvo"].partition("#")
        if not alvo or "://" in alvo or alvo.startswith("mailto:"):
            return m[0]
        arquivo = (origem.parent / alvo).resolve()
        relativo = arquivo.relative_to(RAIZ).as_posix() if arquivo.is_relative_to(RAIZ) else alvo
        ancora = f"#{ancora}" if ancora else ""
        if relativo in PAGINAS:
            return f"{m['antes']}{acima}{PAGINAS[relativo]}{ancora}{m['depois']}"
        if relativo == "docs/gui-guide.md":
            return f"{m['antes']}{acima}guia/{ancora.lstrip('#') or 'janela'}.md{m['depois']}"
        return f"{m['antes']}{GITHUB}/{relativo}{ancora}{m['depois']}"

    partes = re.split(r"(^```.*?^```$)", texto, flags=re.MULTILINE | re.DOTALL)  # o código fica como está
    return "".join(p if p.startswith("```") else LINK.sub(trocar, p) for p in partes)


def _sem_links_do_aplicativo(texto: str, idioma: str) -> str:
    """Os botões ``[...](sh-analyzer:...)`` do guia abrem uma demonstração no aplicativo (CIE-08); no site, não abrem
    nada: ficam a dica de onde elas estão."""
    return re.sub(r"\[[^\]]*\]\(sh-analyzer:[^)]*\)", lambda _m: TEXTOS[idioma]["no_aplicativo"], texto)


def _guia(pasta: Path, idioma: str) -> None:
    secoes = secoes_do_guia(idioma)
    (pasta / "guia").mkdir(parents=True)
    for nome, (titulo, texto) in secoes.items():
        texto = _sem_links_do_aplicativo(texto, idioma)
        texto = re.sub(r"\]\(#([\w-]+)\)", lambda m: f"]({m[1]}.md)" if m[1] in secoes else m[0], texto)
        (pasta / "guia" / f"{nome}.md").write_text(f"# {titulo}\n\n{texto}\n", encoding="utf-8")


def _receitas(pasta: Path) -> list[tuple[str, str]]:
    """Roda as receitas e grava a página e o notebook de cada uma. Devolve (o nome do arquivo, o título)."""
    import executar

    sys.path.insert(0, str(RAIZ / "src"))
    pasta.mkdir(parents=True)
    feitas = []
    for receita in sorted((RAIZ / "examples" / "recipes").glob("*.py")):
        celulas = executar.ler_celulas(receita.read_text(encoding="utf-8"))
        executar.executar(celulas, receita.name)
        texto = executar.para_markdown(celulas, receita.stem, pasta)
        cabeca, _, resto = texto.partition("\n")
        aviso = TEXTOS["pt"]["notebook"].format(n=f"{receita.stem}.ipynb", p=receita.name)
        (pasta / f"{receita.stem}.md").write_text(f"{cabeca}\n\n{aviso}\n{resto}", encoding="utf-8")
        (pasta / f"{receita.stem}.ipynb").write_text(executar.para_notebook(celulas), encoding="utf-8")
        shutil.copy(receita, pasta / receita.name)
        feitas.append((receita.stem, cabeca.removeprefix("# ")))
    return feitas


def montar(fonte: Path = FONTE) -> Path:
    """As páginas em ``fonte``, e o ``mkdocs.yml`` pronto. Devolve o caminho dele."""
    shutil.rmtree(fonte, ignore_errors=True)
    for idioma in ("pt", "en"):
        pasta = fonte / "docs" / idioma
        _guia(pasta, idioma)
        (pasta / "index.md").write_text(INICIO[idioma].format(versao=versao()), encoding="utf-8")
    pt = fonte / "docs" / "pt"
    receitas = _receitas(pt / "receitas")
    (pt / "api.md").write_text(API, encoding="utf-8")
    for origem, pagina in PAGINAS.items():
        texto = (RAIZ / origem).read_text(encoding="utf-8")
        (pt / pagina).write_text(_com_links(texto, RAIZ / origem, pagina), encoding="utf-8")
    recursos = fonte / "docs" / "assets"
    recursos.mkdir()
    shutil.copy(RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "app-icon-small.svg", recursos / "icone.svg")
    shutil.copy(RAIZ / "manual" / "estilo.css", recursos / "estilo.css")

    secoes = secoes_do_guia("pt")
    em_ingles = {titulo: secoes_do_guia("en")[nome][0] for nome, (titulo, _) in secoes.items()}
    navegacao = [f"  - {_yaml(t)}: guia/{nome}.md" for nome, (t, _) in secoes.items()]
    modelo = (RAIZ / "manual" / "mkdocs.yml").read_text(encoding="utf-8")
    texto = (
        modelo.replace("@GUIA@", "\n".join("    " + linha for linha in navegacao).strip())
        .replace("@RECEITAS@", "\n".join(f"      - {_yaml(t)}: receitas/{n}.md" for n, t in receitas).strip())
        .replace("@TRADUCOES@", "\n".join(f"            {_yaml(p)}: {_yaml(e)}" for p, e in em_ingles.items()).strip())
        .replace("@GANCHOS@", (RAIZ / "manual" / "ganchos.py").as_posix())
        .replace("@SRC@", (RAIZ / "src").as_posix())
    )
    assert "@" not in re.sub(r"@media|\S+@\S+\.\S+", "", texto), "um marcador do mkdocs.yml ficou sem valor"
    (fonte / "mkdocs.yml").write_text(texto, encoding="utf-8")
    return fonte / "mkdocs.yml"


def _yaml(texto: str) -> str:
    return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("saida", nargs="?", type=Path, help="onde gravar o site")
    p.add_argument("--servir", action="store_true", help="abre o site neste computador, em vez de gravar")
    args = p.parse_args(argv)
    if args.saida is None and not args.servir:
        p.error("diga a pasta de saída, ou --servir")
    configuracao = montar()
    comando = [sys.executable, "-m", "mkdocs"]
    os.environ["NO_MKDOCS_2_WARNING"] = "1"  # a versão está travada no pyproject
    if args.servir:
        return subprocess.run([*comando, "serve", "--config-file", str(configuracao)], check=False).returncode
    saida = args.saida.resolve()
    return subprocess.run(
        [*comando, "build", "--strict", "--config-file", str(configuracao), "--site-dir", str(saida)], check=False
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
