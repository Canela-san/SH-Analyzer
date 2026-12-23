"""O que a receita do PyInstaller (``sh-analyzer-gui.spec``) junta ao aplicativo, fora do código (F7.12 em
docs/history/gui-progress.md, 4h). Separado da receita para os testes conferirem sem o PyInstaller (tests/test_empacotamento.py).

- **O firmware** desta versão (``firmware/``, para atualizar a placa sem o repositório, e o agente que vai a cada
  chamada), com a ``VERSAO`` do ``git describe``, os commits com o mesmo firmware (``firmware.commits``: a placa
  enviada de outro commit com o mesmo código não é "outra versão") e os arquivos executáveis pelo Git
  (``firmware.executaveis``: no Windows, os arquivos não têm o bit de execução);
- **os módulos** que o agente e os programas da placa simulada importam (o executável faz de Python para eles:
  ``sh_placa.como_python``), que o PyInstaller não acha sozinho;
- **o guia** (``docs/gui-guide.md``, em ``ajuda/``), **as sondas** (``scripts/sondas/*.json``, em ``sondas/``, onde o
  motor as procura) e **os avisos** das licenças;
- **o ícone** do Windows (um ``.ico`` com os PNGs da marca em cada tamanho) e o do macOS (um ``.icns``, do 128 ao
  1024 px), e **o Info.plist** do ``.app`` (:func:`info_do_mac`: o nome, a versão e o ``.shproj`` como documento dele).
"""

from __future__ import annotations

import ast
import re
import struct
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MAXIMO_DE_COMMITS = 400
"""Quantos commits, do último que mudou o firmware para cá, a lista confere (os mais antigos ficam de fora: a placa
deles é tratada como de outra versão, e a interface oferece a atualização, o que é seguro)."""
LADOS_DO_ICONE = (("app-icon-small.svg", (16, 24, 32)), ("app-icon.svg", (48, 64, 128, 256)))


FORA_DO_PACOTE = (
    # O teclado virtual do Qt (um plugin de entrada) puxa o Qt Quick e o Qml inteiros: ~20 MB que a janela não usa.
    re.compile(r"(^|[/\\])(lib)?qt6(virtualkeyboard|quick|qml)[^/\\]*$", re.I),
    re.compile(r"(^|[/\\])(lib)?qtvirtualkeyboardplugin\.[^/\\]*$", re.I),
    # O plugin de imagem do PDF (abrir um PDF como QImage) puxa o Qt Pdf.
    re.compile(r"(^|[/\\])(lib)?qt6pdf[^/\\]*$", re.I),
    re.compile(r"imageformats[/\\](lib)?qpdf\.[^/\\]*$", re.I),
    # As plataformas sem um sistema de janelas (a tela direta, o framebuffer, o VNC) e as bibliotecas delas.
    re.compile(r"platforms[/\\](lib)?q(eglfs|linuxfb|vnc|vkkhrdisplay|minimalegl)\.[^/\\]*$", re.I),
    re.compile(r"(^|[/\\])(lib)?qt6eglfs[^/\\]*$", re.I),
    re.compile(r"(^|[/\\])egldeviceintegrations[/\\]", re.I),
    # As traduções do Qt: o aplicativo não as carrega (os textos dele são dele).
    re.compile(r"(^|[/\\])pyside6[/\\](qt[/\\])?translations[/\\]", re.I),
    # A rede do Qt (a do aplicativo é a do Python): o módulo, os plugins dele, e o Kerberos e o OpenSSL que vêm junto. No
    # Windows, as DLLs do OpenSSL são do Python, têm outro nome e ficam.
    re.compile(r"(^|[/\\])(lib)?qt6network[^/\\]*$", re.I),
    re.compile(r"(^|[/\\])qtnetwork\.[^/\\]*$", re.I),
    re.compile(r"[/\\]plugins[/\\](tls|networkinformation)[/\\]", re.I),
    re.compile(r"generic[/\\](lib)?qtuiotouchplugin\.[^/\\]*$", re.I),
    re.compile(r"^lib(gssapi_krb5|krb5|k5crypto|com_err|krb5support|keyutils|ssl|crypto)\.so[^/]*$"),
    # O que o Matplotlib traz e as Figuras não usam: os dados dos exemplos dele e as métricas das fontes do PostScript.
    re.compile(r"mpl-data[/\\](sample_data|fonts[/\\](afm|pdfcorefonts))[/\\]", re.I),
    # O leitor de Matrix Market do SciPy (só o ``mmread`` o carrega).
    re.compile(r"_fast_matrix_market[/\\]_fmm_core\.[^/\\]*$", re.I),
    # O zeroconf compilado: o mesmo código está ao lado, em .py, e só ele dá para trocar (a licença é a LGPL). O carregador
    # do Python prefere o .so, e o .py ficava sem uso.
    re.compile(r"(^|[/\\])zeroconf[/\\].*\.(so|pyd)$", re.I),
    # As listas de peças que as rodas do PyPI trazem: a do pacote inteiro é a da release (``sbom.sh``).
    re.compile(r"\.dist-info[/\\](sboms[/\\]|record$)", re.I),
)
"""O que o PyInstaller junta e o aplicativo não usa (docs/gui-melhorias.md, seção 7): os caminhos no pacote, no
Linux e no Windows. O AVIF do Pillow sai pelo ``excludes`` da receita."""


def fica_de_fora(destino: str) -> bool:
    """Se o arquivo de ``destino`` (o caminho dele dentro do pacote) fica fora do pacote (:data:`FORA_DO_PACOTE`)."""
    return any(regra.search(destino) for regra in FORA_DO_PACOTE)


def _git(*argumentos: str, raiz: Path = RAIZ) -> str:
    return subprocess.run(
        ["git", "-C", str(raiz), *argumentos], capture_output=True, text=True, check=True, timeout=60
    ).stdout


def firmware(raiz: Path = RAIZ):
    """O ``firmware/`` desta versão, como o aplicativo o enviaria rodando do repositório."""
    from sh_placa.atualizacao import firmware_do_aplicativo

    fw = firmware_do_aplicativo(raiz)
    if fw is None:
        raise SystemExit("sem o firmware: a receita precisa do repositório com o git")
    return fw


def executaveis(raiz: Path = RAIZ) -> list[str]:
    """Os arquivos do ``firmware/`` com o modo 100755 no Git, relativos a ele."""
    saida = _git("ls-files", "-s", "--", "firmware", raiz=raiz)
    return sorted(
        linha.split("\t", 1)[1].removeprefix("firmware/") for linha in saida.splitlines() if linha.startswith("100755 ")
    )


def commits_com_o_mesmo_firmware(raiz: Path = RAIZ) -> list[str]:
    """Os commits (o hash inteiro) com o firmware igual ao de agora, do último que o mudou para cá; vazio se o
    ``firmware/`` tem mudanças não commitadas."""
    from sh_placa.versao import CAMINHOS_DO_FIRMWARE

    if _git("status", "--porcelain", "--", *CAMINHOS_DO_FIRMWARE, raiz=raiz).strip():
        return []
    ultimo = _git("log", "-1", "--format=%H", "--", *CAMINHOS_DO_FIRMWARE, raiz=raiz).strip()
    if not ultimo:
        return []
    candidatos = [ultimo, *_git("rev-list", f"--max-count={MAXIMO_DE_COMMITS}", f"{ultimo}..HEAD", raiz=raiz).split()]
    iguais = []
    for commit in candidatos:
        diferenca = subprocess.run(
            ["git", "-C", str(raiz), "diff", "--quiet", commit, "HEAD", "--", *CAMINHOS_DO_FIRMWARE],
            capture_output=True,
            timeout=60,
            check=False,  # o código de saída é a resposta: 0, igual; 1, diferente
        )
        if diferenca.returncode == 0:
            iguais.append(commit)
    return iguais


def preparar_firmware(destino: Path, raiz: Path = RAIZ) -> list[tuple[str, str]]:
    """Grava a ``VERSAO``, o ``firmware.commits`` e o ``firmware.executaveis`` em ``destino`` e devolve os
    ``datas`` do PyInstaller: os arquivos do firmware (do repositório) e esses três."""
    from sh_placa.versao import ARQUIVO_DOS_COMMITS, ARQUIVO_DOS_EXECUTAVEIS

    fw = firmware(raiz)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "VERSAO").write_text(fw.versao + "\n", encoding="utf-8")
    (destino / ARQUIVO_DOS_COMMITS).write_text(
        "".join(c + "\n" for c in commits_com_o_mesmo_firmware(raiz)), encoding="utf-8"
    )
    (destino / ARQUIVO_DOS_EXECUTAVEIS).write_text("".join(c + "\n" for c in executaveis(raiz)), encoding="utf-8")
    datas = [(str(raiz / "firmware" / a.caminho), str(Path("firmware", a.caminho).parent)) for a in fw.arquivos]
    return datas + [
        (str(destino / "VERSAO"), "firmware"),
        (str(destino / ARQUIVO_DOS_COMMITS), "."),
        (str(destino / ARQUIVO_DOS_EXECUTAVEIS), "."),
    ]


def lista_de_fontes(destino: Path) -> list[tuple[str, str]]:
    """A lista de fontes do Matplotlib já pronta (o ``fontlist-v*.json`` do cache dele), só com as que vêm com ele: as figuras
    usam essas e as do aplicativo (``dados/figura.py``, ``FAMILIAS``). Sem ela, a primeira figura de cada versão esperava o
    Matplotlib varrer todas as fontes do sistema (4,4 s num computador com 1 500). Devolve as ``datas`` do PyInstaller; o
    ``entrada.py`` a põe no cache. As AFM ficam fora do pacote (:data:`FORA_DO_PACOTE`)."""
    from matplotlib import font_manager

    as_do_sistema = font_manager.findSystemFonts
    font_manager.findSystemFonts = lambda fontpaths=None, fontext="ttf": (
        as_do_sistema(fontpaths, fontext) if fontpaths else []
    )
    try:
        gerente = font_manager.FontManager()
    finally:
        font_manager.findSystemFonts = as_do_sistema
    gerente.afmlist = []
    destino.mkdir(parents=True, exist_ok=True)
    arquivo = destino / f"fontlist-v{font_manager.FontManager.__version__}.json"
    font_manager.json_dump(gerente, str(arquivo))
    return [(str(arquivo), "matplotlib_cache")]


def _importados(texto: str) -> set[str]:
    nomes = set()
    for no in ast.walk(ast.parse(texto)):
        if isinstance(no, ast.Import):
            nomes |= {a.name for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            nomes.add(no.module)
    return nomes


BACKENDS_DO_MATPLOTLIB = tuple(f"matplotlib.backends.backend_{nome}" for nome in ("agg", "pdf", "svg", "ps", "pgf"))
"""Os backends que gravam os formatos das Figuras (o EPS sai pelo ``backend_ps``). O Matplotlib os carrega pelo nome,
na hora do ``savefig``, e o PyInstaller só junta os que vê em uso: sem esta lista, o pacote da v1.1.0 só gravava o
PNG e o TIFF (``tests/test_empacotamento.py`` confere que cada formato tem o dele)."""


def modulos_dos_programas(raiz: Path = RAIZ) -> list[str]:
    """Os módulos que o agente e os programas da placa simulada importam (todos da biblioteca padrão)."""
    from sh_placa import correcoes, servidor_do_simulador, simulador

    textos = [
        (raiz / "firmware" / "agente" / "shan_agente.py").read_text(encoding="utf-8"),
        correcoes.CODIGO_DO_RELOGIO,
        servidor_do_simulador.PGREP.format(python="python3", pgrep="pgrep"),
        *(t for t in simulador.programas_da_placa().values() if t.startswith(f"#!{sys.executable}\n")),
    ]
    nomes = set()
    for texto in textos:
        nomes |= _importados(texto)
    return sorted(nomes - {"__future__"})


def _pngs(lados_por_svg, pasta_das_svgs: Path | None = None) -> list[tuple[int, bytes]]:
    """A marca desenhada em PNG em cada lado (``((svg, (lado, ...)), ...)``)."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    if QGuiApplication.instance() is None:
        _app = QGuiApplication(["receita", "-platform", "offscreen"])  # noqa: F841 (o QPainter pede uma)
    pasta = pasta_das_svgs or RAIZ / "src" / "sh_analyzer_gui" / "recursos"
    imagens = []
    for nome, lados in lados_por_svg:
        desenho = QSvgRenderer(str(pasta / nome))
        if not desenho.isValid():
            raise SystemExit(f"o SVG da marca não se lê: {pasta / nome}")
        for lado in lados:
            imagem = QImage(lado, lado, QImage.Format.Format_ARGB32)
            imagem.fill(Qt.GlobalColor.transparent)
            pintor = QPainter(imagem)
            desenho.render(pintor)
            pintor.end()
            dados = QByteArray()
            buffer = QBuffer(dados)
            buffer.open(QIODevice.OpenModeFlag.WriteOnly)
            imagem.save(buffer, "PNG")
            buffer.close()
            imagens.append((lado, bytes(dados.data())))
    return imagens


def gerar_ico(destino: Path, pasta_das_svgs: Path | None = None) -> Path:
    """O ícone do Windows: um ``.ico`` com um PNG da marca em cada lado (o formato aceita PNGs desde o Vista)."""
    imagens = _pngs(LADOS_DO_ICONE, pasta_das_svgs)
    cabecalho = struct.pack("<HHH", 0, 1, len(imagens))
    deslocamento = len(cabecalho) + 16 * len(imagens)
    entradas, corpo = b"", b""
    for lado, png in imagens:
        entradas += struct.pack("<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(png), deslocamento + len(corpo))
        corpo += png
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(cabecalho + entradas + corpo)
    return destino


TIPOS_DO_ICNS = (("ic07", 128), ("ic08", 256), ("ic09", 512), ("ic10", 1024))
"""Os tamanhos do ícone do macOS, cada um um PNG (o ``ic10`` é o 512 px da tela Retina)."""


def gerar_icns(destino: Path, pasta_das_svgs: Path | None = None) -> Path:
    """O ícone do macOS: um ``.icns`` com o PNG da marca em cada tamanho de :data:`TIPOS_DO_ICNS` (o formato é o
    cabeçalho ``icns`` e, de cada imagem, o tipo, o tamanho com os 8 bytes dele e o PNG)."""
    imagens = dict(_pngs((("app-icon.svg", tuple(lado for _, lado in TIPOS_DO_ICNS)),), pasta_das_svgs))
    corpo = b"".join(
        tipo.encode("ascii") + struct.pack(">I", 8 + len(imagens[lado])) + imagens[lado] for tipo, lado in TIPOS_DO_ICNS
    )
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b"icns" + struct.pack(">I", 8 + len(corpo)) + corpo)
    return destino


ID_DO_MAC = "io.github.canela-san.sh-analyzer"
"""O ``CFBundleIdentifier`` do ``.app`` (o tipo dos projetos é ele com ``.projeto``)."""


def versao_do_projeto(raiz: Path = RAIZ) -> str:
    """A versão do ``pyproject.toml`` ("1.1.0")."""
    texto = (raiz / "pyproject.toml").read_text(encoding="utf-8")
    achada = re.search(r'^version\s*=\s*"([^"]+)"', texto, re.M)
    if achada is None:
        raise SystemExit("o pyproject.toml não tem a versão")
    return achada.group(1)


def info_do_mac(versao: str) -> dict:
    """O ``Info.plist`` do ``.app`` (o ``info_plist`` do ``BUNDLE``): o nome, a versão, a tela Retina e o ``.shproj``
    como um tipo de documento do aplicativo (o duplo clique abre o projeto nele; o Finder mostra o ícone)."""
    tipo = f"{ID_DO_MAC}.projeto"
    return {
        "CFBundleName": "SH-Analyzer",
        "CFBundleDisplayName": "SH-Analyzer",
        "CFBundleShortVersionString": versao,
        "CFBundleVersion": versao,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,  # o tema escuro do sistema vale
        "LSApplicationCategoryType": "public.app-category.developer-tools",
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Projeto do SH-Analyzer",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Owner",
                "LSItemContentTypes": [tipo],
            }
        ],
        "UTExportedTypeDeclarations": [
            {
                "UTTypeIdentifier": tipo,
                "UTTypeDescription": "Projeto do SH-Analyzer",
                "UTTypeConformsTo": ["public.data", "public.content"],
                "UTTypeTagSpecification": {
                    "public.filename-extension": ["shproj"],
                    "public.mime-type": ["application/x-sh-analyzer-projeto"],
                },
            }
        ],
    }


EXTRAS_DO_APLICATIVO = ("gui", "placa")


def distribuicoes(raiz: Path = RAIZ) -> list[str]:
    """As distribuições do Python que vão no aplicativo (as dependências do projeto com os extras
    :data:`EXTRAS_DO_APLICATIVO`, e as delas), as instaladas: os metadados de cada uma, com o texto da licença, vão
    junto (o ``copy_metadata`` do PyInstaller)."""
    import tomllib
    from importlib import metadata

    from packaging.requirements import Requirement

    projeto = tomllib.loads((raiz / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pedidos = list(projeto["dependencies"])
    for extra in EXTRAS_DO_APLICATIVO:
        pedidos += projeto["optional-dependencies"][extra]
    vistas: dict[str, str] = {}
    fila = [Requirement(p) for p in pedidos]
    while fila:
        pedido = fila.pop()
        if pedido.marker is not None and not pedido.marker.evaluate({"extra": ""}):
            continue
        chave = pedido.name.lower().replace("_", "-")
        if chave in vistas:
            continue
        try:
            dist = metadata.distribution(pedido.name)
        except metadata.PackageNotFoundError:
            continue  # uma dependência de outra plataforma
        vistas[chave] = dist.metadata["Name"]
        fila += [Requirement(r) for r in dist.requires or ()]
    return sorted(vistas.values(), key=str.lower)
