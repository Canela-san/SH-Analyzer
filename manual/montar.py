"""O site da documentação (DOC-02): junta as páginas e chama o MkDocs. Ele vai para o GitHub Pages em ``/manual/``, ao lado do
repositório apt (``.github/workflows/apt.yml``).

    uv run --extra manual python manual/montar.py SAÍDA      # o site em SAÍDA
    uv run --extra manual python manual/montar.py --servir   # em http://127.0.0.1:8000, para ver antes

O manual é só em português, em dez capítulos numerados (``CAPITULOS``; o desenho em
``docs/superpowers/specs/2026-12-17-manual-definitivo-design.md``). O guia (``docs/gui-guide.md``) é partido numa página por
seção, as receitas (``examples/recipes/``) rodam na hora, as páginas próprias do site (o início, a instalação, o glossário)
moram em ``manual/paginas/`` e o resto são os documentos de ``docs/``. Um link para um arquivo que não vira página aponta
para o GitHub. O MkDocs roda com ``--strict``: um link quebrado derruba a construção.
"""

from __future__ import annotations

import argparse
import json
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
    "notebook": "Esta página é um programa que roda de ponta a ponta nesta versão. Baixe o [notebook]({n}) ou o [programa]({p}).",
    "no_aplicativo": '*No aplicativo: a paleta (Ctrl+K), "Demonstração".*',
}

CAPITULOS: list[tuple[str, list[str]]] = [
    ("Instalar", ["instalar.md"]),
    ("Primeiros passos", ["guia:primeiros-passos", "guia:janela"]),
    (
        "Trabalhar com capturas",
        [
            "guia:abrir",
            "guia:gerar-sinal",
            "guia:projeto",
            "guia:inspetor",
            "guia:barra-da-vista",
            "guia:recortar",
            "guia:trechos-ruins",
            "guia:corrigir",
            "guia:alinhar",
            "guia:transformacoes",
        ],
    ),
    (
        "As análises",
        [
            "guia:tempo",
            "guia:aparencia",
            "guia:ima",
            "guia:espectro",
            "guia:tons",
            "guia:bandas",
            "guia:espectrograma",
            "guia:harmonicos",
            "guia:xy",
            "guia:histograma",
            "guia:eventos",
            "guia:qualidade",
            "guia:transferencia",
            "guia:metricas",
            "guia:aliasing",
            "guia:medidas",
            "guia:incerteza",
        ],
    ),
    (
        "Anotar, documentar e publicar",
        ["guia:anotacoes", "guia:caderno", "guia:figuras", "guia:relatorio", "guia:publicar"],
    ),
    (
        "A placa e a aquisição",
        ["guia:instrumento", "guia:aquisicao", "guia:perfis", "linha-de-comando.md", "laboratorio.md"],
    ),
    ("Automatizar", ["guia:lote", "guia:scripts", "guia:console", "guia:extensoes", "receitas", "api.md"]),
    ("Aprender", ["guia:didatico"]),
    (
        "Referência",
        [
            "comandos.md",
            "guia:configuracoes",
            "guia:acessibilidade",
            "formato.md",
            "incerteza.md",
            "validacao.md",
            "arquitetura.md",
        ],
    ),
    ("Ajuda", ["problemas.md", "glossario.md", "versoes.md", "contribuir.md", "uso-comercial.md", "privacidade.md"]),
]
"""Os capítulos do manual, na ordem: o título (o número vem da posição) e as entradas, cada uma uma seção do guia
(``guia:<id>``), uma página da pasta do site (``.md``) ou as receitas. Cada seção do guia mora em exatamente um capítulo."""

TITULOS = {
    "instalar.md": "Instalar o SH-Analyzer",
    "comandos.md": "Os comandos e os atalhos",
    "linha-de-comando.md": "A placa pela linha de comando",
    "laboratorio.md": "O roteiro de laboratório",
    "api.md": "A api em Python",
    "formato.md": "O formato SHAN",
    "incerteza.md": "A incerteza de medida",
    "validacao.md": "O relatório de validação",
    "arquitetura.md": "A arquitetura do software",
    "problemas.md": "Problemas e perguntas frequentes",
    "glossario.md": "O glossário",
    "versoes.md": "As novidades de cada versão",
    "contribuir.md": "Contribuir",
    "uso-comercial.md": "O uso comercial",
    "privacidade.md": "A privacidade",
}
"""O nome de cada página que não é do guia, na navegação."""

DESCRICOES = [
    "No Linux, no Windows e no macOS, passo a passo: atualizar, desinstalar e o que fazer quando algo dá errado.",
    "Do exemplo à primeira medida em dez minutos, e um passeio pela janela.",
    "Abrir, organizar, recortar e corrigir as capturas, e transformar os sinais.",
    "O tempo, o espectro, as bandas IEC, o espectrograma, os harmônicos, a qualidade de energia e as outras.",
    "As anotações no gráfico, o caderno, as figuras para artigo, o relatório e a publicação dos dados.",
    "A BeagleBone, a captura ao vivo, as sondas e a linha de comando da placa.",
    "O lote, os scripts, o console, as extensões, as receitas e a api em Python.",
    "O modo didático: as demonstrações para uma aula sobre o espectro.",
    "Todos os comandos e atalhos, as configurações, o formato dos arquivos, a incerteza e a validação.",
    "Os problemas e as perguntas frequentes, o glossário, as novidades e como contribuir.",
]
"""Uma frase por capítulo, no cartão do início."""

ICONES = [
    "material-download",
    "material-rocket-launch",
    "material-folder-open",
    "material-chart-bell-curve",
    "material-draw",
    "material-chip",
    "material-language-python",
    "material-school",
    "material-book-open-variant",
    "material-lifebuoy",
]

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


def _sem_links_do_aplicativo(texto: str) -> str:
    """Os botões ``[...](sh-analyzer:...)`` do guia abrem uma demonstração no aplicativo (CIE-08); no site, não abrem
    nada: ficam a dica de onde elas estão."""
    return re.sub(r"\[[^\]]*\]\(sh-analyzer:[^)]*\)", lambda _m: TEXTOS["no_aplicativo"], texto)


SITE_DO_PROJETO = "https://canela-san.github.io/SH-Analyzer/"
"""A página do projeto, onde o manual mora em ``manual/`` (o endereço do repositório apt, ``empacotamento/deb.py``)."""

PDF = "manual-do-sh-analyzer.pdf"
"""O manual inteiro em PDF, na pasta do manual: o workflow do Pages o imprime do ``print_page/`` (o plugin print-site),
com o Chrome, depois de montar o site."""


def _foto(nome: str, titulo: str, fotos: Path | None) -> str:
    """A foto da tela da seção, no alto da página, nos dois temas (``scripts/fotografar.py manual``), com o link para
    vê-la inteira; sem as fotos (a CI, os testes), nada."""
    if fotos is None or not all((fotos / f"{nome}-{t}.webp").is_file() for t in ("claro", "escuro")):
        return ""
    alt = f"A tela do SH-Analyzer: {titulo[0].lower()}{titulo[1:]}, com a captura de exemplo"
    return (
        "".join(
            f"[![{alt}](../assets/fotos/{nome}-{tema}.webp#only-{modo})](../assets/fotos/{nome}-{tema}.webp)\n"
            for tema, modo in (("claro", "light"), ("escuro", "dark"))
        )
        + "\n"
    )


PASSEIO = {
    "areas": "**As três áreas:** a **Análise**, as **Figuras** e a **Aquisição**.",
    "busca": "**A busca**, a paleta de comandos (++ctrl+k++): toda ação do aplicativo, com o atalho, e também as vistas, "
    "os traços, as anotações e as páginas do caderno.",
    "botoes": "**Os botões** do caderno, de desfazer e refazer (segurar o de desfazer mostra o histórico), do tema, da "
    "ajuda e das configurações.",
    "projeto": "**O Projeto** (++ctrl+b++): as capturas abertas, com os canais, e as vistas. O duplo clique num canal o "
    "plota.",
    "barra_da_vista": "**A barra da vista:** à esquerda, as escolhas dela; à direita, as ferramentas, sempre na mesma "
    "ordem.",
    "vista": "**A vista**, em abas ou numa grade (o botão das disposições). O menu **Análises**, no canto das abas, abre "
    "as análises dela.",
    "inspetor": "**O Inspetor** (++ctrl+i++): o que está selecionado, uma captura (o cabeçalho inteiro) ou um traço (a "
    "cor, a unidade, o ganho e a cadeia de processamento).",
    "inferior": "**O painel de baixo** (++ctrl+j++): as **Medidas**, as **Tarefas**, os **Avisos**, as "
    "**Anotações** e o **Console**.",
    "status": "**A barra de status:** a captura da vista e a integridade dela; à direita, o progresso das tarefas.",
}
"""O passeio numerado pela janela, no alto da seção dela: o texto de cada número, na ordem das marcas que o
``scripts/fotografar.py manual`` grava em ``janela.json`` (``PECAS_DO_PASSEIO``)."""


def _passeio(fotos: Path | None) -> str:
    """A foto da janela inteira com as marcas numeradas por cima, e a lista do que cada número é; sem as fotos e as
    marcas, nada."""
    if fotos is None or not all(
        (fotos / n).is_file() for n in ("janela-claro.webp", "janela-escuro.webp", "janela.json")
    ):
        return ""
    marcas = json.loads((fotos / "janela.json").read_text(encoding="utf-8"))
    alt = "A janela do SH-Analyzer com a captura de exemplo: os números marcam as partes explicadas abaixo"
    linhas = ['<div class="passeio" markdown>', ""]
    linhas += [
        f"![{alt}](../assets/fotos/janela-{tema}.webp#only-{modo})"
        for tema, modo in (("claro", "light"), ("escuro", "dark"))
    ]
    for numero, nome in enumerate(PASSEIO, 1):
        x, y = marcas[nome]
        linhas.append(f'<span class="passeio__marca" style="left: {x:.2%}; top: {y:.2%}">{numero}</span>')
    linhas += ["", "</div>", ""]
    linhas += [f"{numero}. {texto}" for numero, texto in enumerate(PASSEIO.values(), 1)]
    return "\n".join(linhas) + "\n\n"


def _guia(pasta: Path, fotos: Path | None = None) -> None:
    secoes = secoes_do_guia("pt")
    (pasta / "guia").mkdir(parents=True)
    for nome, (titulo, texto) in secoes.items():
        texto = _sem_links_do_aplicativo(texto)
        texto = re.sub(r"\]\(#([\w-]+)\)", lambda m: f"]({m[1]}.md)" if m[1] in secoes else m[0], texto)
        (pasta / "guia" / f"{nome}.md").write_text(
            f"# {titulo}\n\n{_passeio(fotos) if nome == 'janela' else _foto(nome, titulo, fotos)}{texto}\n",
            encoding="utf-8",
        )


def _receitas(pasta: Path, rodar: bool = True) -> list[tuple[str, str]]:
    """Roda as receitas e grava a página e o notebook de cada uma. Devolve (o nome do arquivo, o título). Sem ``rodar``
    (os testes), a página leva só o texto, sem as saídas."""
    import executar

    sys.path.insert(0, str(RAIZ / "src"))
    pasta.mkdir(parents=True)
    feitas = []
    for receita in sorted((RAIZ / "examples" / "recipes").glob("*.py")):
        celulas = executar.ler_celulas(receita.read_text(encoding="utf-8"))
        if rodar:
            executar.executar(celulas, receita.name)
        texto = executar.para_markdown(celulas, receita.stem, pasta)
        cabeca, _, resto = texto.partition("\n")
        aviso = TEXTOS["notebook"].format(n=f"{receita.stem}.ipynb", p=receita.name)
        (pasta / f"{receita.stem}.md").write_text(f"{cabeca}\n\n{aviso}\n{resto}", encoding="utf-8")
        (pasta / f"{receita.stem}.ipynb").write_text(executar.para_notebook(celulas), encoding="utf-8")
        shutil.copy(receita, pasta / receita.name)
        feitas.append((receita.stem, cabeca.removeprefix("# ")))
    return feitas


def versao_do_site() -> str:
    """A versão dos downloads e do rodapé: a da última release publicada, que o workflow do Pages passa em
    ``SH_ANALYZER_VERSAO_DO_SITE`` (o ``main`` pode estar à frente dela); sem a variável, a do ``pyproject.toml``."""
    return (os.environ.get("SH_ANALYZER_VERSAO_DO_SITE") or versao()).removeprefix("v")


def pagina_da_entrada(entrada: str) -> str:
    """O arquivo da página de uma entrada de ``CAPITULOS`` (as receitas: a primeira)."""
    if entrada.startswith("guia:"):
        return f"guia/{entrada.removeprefix('guia:')}.md"
    if entrada == "receitas":
        return "receitas/" + sorted((RAIZ / "examples" / "recipes").glob("*.py"))[0].stem + ".md"
    return entrada


def navegacao(receitas: list[tuple[str, str]]) -> str:
    """O ``nav`` do MkDocs: o início, e cada capítulo numerado com as páginas numeradas (3.1, 3.2...)."""
    secoes = secoes_do_guia("pt")
    linhas = ["nav:", "  - Início: index.md"]
    for n, (capitulo, entradas) in enumerate(CAPITULOS, 1):
        linhas.append(f"  - {_yaml(f'{n}. {capitulo}')}:")
        for m, entrada in enumerate(entradas, 1):
            numero = f"{n}.{m}"
            if entrada == "receitas":
                linhas.append(f"      - {_yaml(f'{numero} As receitas em Python')}:")
                linhas += [f"          - {_yaml(t)}: receitas/{nome}.md" for nome, t in receitas]
                continue
            titulo = secoes[entrada.removeprefix("guia:")][0] if entrada.startswith("guia:") else TITULOS[entrada]
            linhas.append(f"      - {_yaml(f'{numero} {titulo}')}: {pagina_da_entrada(entrada)}")
    return "\n".join(linhas) + "\n"


def _sem_markdown(texto: str) -> str:
    texto = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    return re.sub(r"[*_`]", "", texto).strip()


def abreviacoes(glossario: str) -> str:
    """As dicas do mouse (a extensão ``abbr``): ``*[TERMO]: a primeira frase da definição``, de cada termo do glossário
    (as listas de definição: o termo numa linha, a definição na seguinte, depois de ``:   ``)."""
    linhas = []
    for termo, definicao in re.findall(r"^([^\s:#*-][^\n]*)\n:   ([^\n]+(?:\n    [^\n]+)*)", glossario, re.MULTILINE):
        frase = _sem_markdown(" ".join(linha.strip() for linha in definicao.splitlines()))
        frase = frase[: frase.index(". ") + 1] if ". " in frase else frase
        linhas.append(f"*[{termo.strip()}]: {frase}")
    return "\n".join(linhas) + "\n"


def paginas_do_site(pasta: Path, versao_publicada: str) -> None:
    """As páginas de ``manual/paginas/`` em ``pasta``, com as marcas preenchidas (a versão, os comandos do apt, os
    links de download da release)."""
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    try:
        import deb
        import repositorio_apt
    finally:
        sys.path.remove(str(RAIZ / "empacotamento"))
    baixar = f"{deb.URL_DO_PROJETO}/releases/download/v{versao_publicada}"
    cartoes = []
    for n, ((capitulo, entradas), descricao, icone) in enumerate(zip(CAPITULOS, DESCRICOES, ICONES, strict=True), 1):
        cartoes.append(
            f"-   :{icone}:{{ .lg .middle }} **[{n}. {capitulo}]({pagina_da_entrada(entradas[0])})**\n\n"
            f"    ---\n\n    {descricao}\n"
        )
    trocas = {
        "@VERSAO@": versao_publicada,
        "@PROJETO@": deb.URL_DO_PROJETO,
        "@SITE@": deb.URL_DO_REPOSITORIO + "/",
        "@PDF@": PDF,
        "@COMANDOS_DO_APT@": "\n".join(repositorio_apt.instrucoes()),
        "@BAIXAR_WINDOWS@": f"{baixar}/sh-analyzer-v{versao_publicada}-windows-x64.exe",
        "@BAIXAR_MAC_ARM@": f"{baixar}/sh-analyzer-v{versao_publicada}-macos-arm64.dmg",
        "@BAIXAR_MAC_INTEL@": f"{baixar}/sh-analyzer-v{versao_publicada}-macos-x86_64.dmg",
        "@BAIXAR_APPIMAGE@": f"{baixar}/sh-analyzer-v{versao_publicada}-linux-x86_64.AppImage",
        "@CAPITULOS@": "\n".join(cartoes),
        "@ARQUIVO_DA_FONTE@": str(deb.ARQUIVO_DA_FONTE),
        "@ARQUIVO_DA_CHAVE@": str(deb.ARQUIVO_DA_CHAVE),
    }
    for origem in sorted((RAIZ / "manual" / "paginas").glob("*.md")):
        texto = origem.read_text(encoding="utf-8")
        for chave, valor in trocas.items():
            # um valor de várias linhas (os comandos) fica com o recuo da linha da marca (dentro de uma aba, de uma lista)
            texto = re.sub(
                rf"^([ \t]*){chave}$",
                lambda m, v=valor: "\n".join(m[1] + linha for linha in v.splitlines()),
                texto,
                flags=re.MULTILINE,
            )
            texto = texto.replace(chave, valor)
        if sobrou := sorted(set(re.findall(r"@[A-Z_]+@", texto))):
            raise SystemExit(f"{origem.name}: marcas sem valor: {', '.join(sobrou)}")
        (pasta / origem.name).write_text(texto, encoding="utf-8")


def montar(fonte: Path = FONTE, *, rodar_receitas: bool = True) -> Path:
    """As páginas em ``fonte``, e o ``mkdocs.yml`` pronto. Devolve o caminho dele."""
    shutil.rmtree(fonte, ignore_errors=True)
    docs = fonte / "docs"
    fotos = Path(os.environ["SH_ANALYZER_FOTOS_DO_MANUAL"]) if os.environ.get("SH_ANALYZER_FOTOS_DO_MANUAL") else None
    _guia(docs, fotos)
    paginas_do_site(docs, versao_do_site())
    receitas = _receitas(docs / "receitas", rodar_receitas)
    (docs / "api.md").write_text(API, encoding="utf-8")
    for origem, pagina in PAGINAS.items():
        texto = (RAIZ / origem).read_text(encoding="utf-8")
        (docs / pagina).write_text(_com_links(texto, RAIZ / origem, pagina), encoding="utf-8")
    recursos = docs / "assets"
    (recursos / "fontes").mkdir(parents=True)
    shutil.copy(RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "app-icon-small.svg", recursos / "icone.svg")
    shutil.copy(RAIZ / "manual" / "estilo.css", recursos / "estilo.css")
    letras = RAIZ / "src" / "sh_analyzer_gui" / "recursos" / "fontes"
    for peso in ("Regular", "SemiBold", "Bold"):
        shutil.copy(letras / f"AtkinsonHyperlegibleNext-{peso}.ttf", recursos / "fontes")
    shutil.copy(letras / "AtkinsonHyperlegibleNext-OFL.txt", recursos / "fontes" / "OFL.txt")
    for foto in ("aplicativo-claro.webp", "aplicativo-escuro.webp"):
        shutil.copy(RAIZ / "docs" / "images" / "readme" / foto, recursos / foto)
    if fotos is not None:
        (recursos / "fotos").mkdir()
        for foto in fotos.glob("*.webp"):
            shutil.copy(foto, recursos / "fotos" / foto.name)
    (fonte / "includes").mkdir()
    glossario = (RAIZ / "manual" / "paginas" / "glossario.md").read_text(encoding="utf-8")
    (fonte / "includes" / "abreviacoes.md").write_text(abreviacoes(glossario), encoding="utf-8")

    modelo = (RAIZ / "manual" / "mkdocs.yml").read_text(encoding="utf-8")
    texto = (
        modelo.replace("@NAVEGACAO@", navegacao(receitas))
        .replace("@GANCHOS@", (RAIZ / "manual" / "ganchos.py").as_posix())
        .replace("@SRC@", (RAIZ / "src").as_posix())
        .replace("@INCLUDES@", (fonte / "includes").as_posix())
        .replace("@CAPA@", "capa.html")
    )
    capa = (RAIZ / "manual" / "capa.html").read_text(encoding="utf-8")
    (fonte / "capa.html").write_text(
        capa.replace("@VERSAO@", versao_do_site()).replace("@SITE@", SITE_DO_PROJETO), encoding="utf-8"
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
