# Receita do PyInstaller para o aplicativo numa pasta (docs/gui-plan.md, seção 15; F0.11 e F7.12 em
# docs/gui-progress.md). Rode pelo empacotamento/construir.sh (o ambiente com os extras gui e placa, fora do .venv, e
# as conferências do pacote pronto); à mão:
#
#   uv run --extra gui --extra placa --with pyinstaller pyinstaller empacotamento/sh-analyzer-gui.spec \
#       --distpath PASTA/dist --workpath PASTA/obra --noconfirm
#
# (PASTA fora do repositório.) Sai em PASTA/dist/sh-analyzer-gui/ (e, no macOS, também em PASTA/dist/SH-Analyzer.app,
# com o ícone e o Info.plist do receita.info_do_mac): o executável e a pasta _internal com o Python, o
# Qt, as bibliotecas e os dados (o guia, as sondas, o firmware desta versão, os avisos e as licenças: o que vai, e
# por quê, está em empacotamento/receita.py). As bibliotecas do Qt, do zeroconf e do pyte ficam como arquivos
# separados (a LGPL pede que o usuário possa trocá-las).
# ruff: noqa  (é Python, mas o PyInstaller injeta Analysis, PYZ, EXE, COLLECT, SPECPATH e workpath)

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

RAIZ = Path(SPECPATH).parent          # noqa: F821 (SPECPATH é do PyInstaller)
FONTES = RAIZ / "src"
OBRA = Path(workpath)                 # noqa: F821 (a pasta de trabalho desta construção)
sys.path[:0] = [str(FONTES), str(RAIZ / "empacotamento")]

import enxugar  # noqa: E402
import receita  # noqa: E402

# Os módulos do Qt que o aplicativo não usa: tirar diminui a pasta em centenas de MB.
QT_FORA = [f"PySide6.{m}" for m in (
    "QtWebEngineCore", "QtWebEngineWidgets", "QtWebEngineQuick", "QtWebChannel", "QtWebSockets", "QtWebView",
    "Qt3DCore", "Qt3DRender", "Qt3DInput", "Qt3DLogic", "Qt3DAnimation", "Qt3DExtras", "QtQuick3D",
    "QtMultimedia", "QtMultimediaWidgets", "QtSpatialAudio", "QtCharts", "QtDataVisualization", "QtGraphs",
    "QtQuick", "QtQuickWidgets", "QtQuickControls2", "QtQml", "QtDesigner", "QtUiTools", "QtHelp", "QtPdf",
    "QtPdfWidgets", "QtBluetooth", "QtNfc", "QtPositioning", "QtLocation", "QtSensors", "QtSerialBus",
    "QtTextToSpeech", "QtRemoteObjects", "QtScxml", "QtSql", "QtTest", "QtHttpServer", "QtNetworkAuth",
    "QtNetwork",
)]

datas = collect_data_files("sh_analyzer_gui", includes=["recursos/*", "recursos/fontes/*", "recursos/traducoes/*"])
# Os .py que são dados (o refazer_figura.py do pacote da figura, a extensão de exemplo): o collect_data_files os pula.
datas += [(str(p), "sh_analyzer_gui/recursos") for p in sorted((FONTES / "sh_analyzer_gui" / "recursos").glob("*.py"))]
datas += [(str(RAIZ / "docs" / guia), "ajuda") for guia in ("gui-guide.md", "gui-guide.en.md")]  # caminho_do_guia
datas += [(str(p), "sondas") for p in sorted((RAIZ / "scripts" / "sondas").glob("*.json"))]  # supraharmonicos.sonda
datas += receita.preparar_firmware(OBRA / "firmware")                          # sh_placa.atualizacao e .agente
datas += receita.lista_de_fontes(OBRA / "matplotlib_cache")                    # entrada.py: o cache do Matplotlib
datas += [(str(RAIZ / "empacotamento" / "AVISOS.txt"), "."), (str(RAIZ / "LICENSE"), "."),
          *((str(p), "licencas") for p in sorted((RAIZ / "empacotamento" / "licencas").glob("*.txt")))]
for distribuicao in ["sh-analyzer", *receita.distribuicoes()]:          # a do projeto: o --versao
    datas += copy_metadata(distribuicao)

a = Analysis(  # noqa: F821
    [str(RAIZ / "empacotamento" / "entrada.py")],
    pathex=[str(FONTES)],
    # A interface importa as telas, o motor e a placa sob demanda: aqui entram todos, para o pacote ter o que o
    # aplicativo vai usar (o NumPy, o SciPy e o Matplotlib vêm com o motor). E os módulos do agente e dos programas da
    # placa simulada, que rodam com o executável fazendo de Python (sh_placa.como_python).
    # E as partes do SciPy que ele importa pelo nome (o array_api_compat: sem ele, o scipy.fft não carrega no pacote),
    # e os backends do Matplotlib de cada formato das Figuras, também carregados pelo nome (o SVG, o PDF, o EPS, o PGF).
    hiddenimports=(collect_submodules("sh_analyzer_gui") + collect_submodules("sh_placa")
                   + collect_submodules("supraharmonicos") + receita.modulos_dos_programas()
                   + list(receita.BACKENDS_DO_MATPLOTLIB)
                   + collect_submodules("scipy._external", filter=lambda nome: not any(
                       f".{outro}" in nome for outro in ("cupy", "torch", "dask", "jax")))),
    datas=datas,
    # O AVIF do Pillow (o _avif e a libavif, ~5 MB): o aplicativo não lê nem grava AVIF.
    # O pygments só serve ao rich para colorir código, e o setuptools, para compilar extensões. O HiGHS e o scipy.stats: scipy_menor.py.
    # O WebP e as cores ICC do Pillow: nenhuma exportação os usa.
    excludes=QT_FORA + ["tkinter", "PyQt5", "PyQt6", "PySide2", "IPython", "pytest", "PIL._avif", "PIL.AvifImagePlugin",
                        "pygments", "setuptools", "scipy.optimize._highspy._core", "scipy.stats",
                        "PIL._webp", "PIL.WebPImagePlugin", "PIL._imagingcms", "PIL.ImageCms"],
    runtime_hooks=[str(RAIZ / "empacotamento" / "scipy_menor.py")],
    # As bibliotecas LGPL em Python como arquivos .py (e não dentro do PYZ): dá para trocá-las.
    module_collection_mode={"zeroconf": "py", "pyte": "py"},
    noarchive=False,
)
# O que os hooks juntam e o aplicativo não usa (o teclado virtual com o Qt Quick e o Qml, o Qt Pdf, as plataformas sem
# janelas, as traduções do Qt): receita.fica_de_fora.
saem = [e for e in a.binaries if receita.fica_de_fora(e[0])]
a.binaries = [e for e in a.binaries if not receita.fica_de_fora(e[0])]
a.datas = [e for e in a.datas if not receita.fica_de_fora(e[0])]
if sys.platform == "linux":  # o DES-07: o ICU só com as nossas línguas, e as bibliotecas sem os símbolos de depuração
    enxugar.conferir_dependencias(a.binaries, saem)
    a.binaries = enxugar.enxugar(enxugar.sem_repetidas(a.binaries), OBRA / "enxuto")
pyz = PYZ(a.pure)  # noqa: F821
icone = receita.gerar_ico(OBRA / "sh-analyzer.ico") if sys.platform == "win32" else None
exe = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name="sh-analyzer-gui", console=False,
    # O ícone do executável é coisa do Windows (o .ico gerado da marca); no Linux, o ícone vem do atalho
    # (--instalar-atalho), e a janela usa o da marca (app.icone_do_aplicativo).
    icon=str(icone) if icone else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="sh-analyzer-gui")  # noqa: F821
if sys.platform == "darwin":
    # O .app do macOS (docs/gui-plano-v1.1.md, F.4): o .icns da marca, e o .shproj como documento dele (o duplo
    # clique chega ao aplicativo como um QFileOpenEvent: app.AbrirPeloSistema).
    app = BUNDLE(  # noqa: F821
        coll, name="SH-Analyzer.app", icon=str(receita.gerar_icns(OBRA / "sh-analyzer.icns")),
        bundle_identifier=receita.ID_DO_MAC, version=receita.versao_do_projeto(),
        info_plist=receita.info_do_mac(receita.versao_do_projeto()),
    )
