"""O que a receita do PyInstaller junta ao aplicativo (``empacotamento/receita.py``; F7.12), sem o PyInstaller: o
firmware com a versão, os commits com o mesmo firmware e os executáveis; os módulos do agente e da placa simulada; as
distribuições com as licenças; o ícone do Windows; e os dados que a receita e o instalador do Windows nomeiam. O
pacote construído é conferido por dentro pelo ``empacotamento/construir.sh`` (e na CI dos instaladores)."""

from __future__ import annotations

import ast
import ctypes
import fnmatch
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "empacotamento"))

import enxugar  # noqa: E402
import receita  # noqa: E402
from sh_placa.versao import ARQUIVO_DOS_COMMITS, ARQUIVO_DOS_EXECUTAVEIS, CAMINHOS_DO_FIRMWARE  # noqa: E402


def _git(*argumentos: str) -> str:
    return subprocess.run(["git", "-C", str(RAIZ), *argumentos], capture_output=True, text=True, check=True).stdout


def test_o_firmware_vai_com_a_versao_os_commits_e_os_executaveis(tmp_path):
    datas = receita.preparar_firmware(tmp_path)
    destinos = {
        Path(origem).relative_to(RAIZ).as_posix() if Path(origem).is_relative_to(RAIZ) else Path(origem).name: destino
        for origem, destino in datas
    }
    for nome in ("ler_adc.c", "modulos/captura.c", "pru_main.c", "Makefile", "coletar.sh", "coleta/comum.sh"):
        assert destinos[f"firmware/{nome}"] == str(Path("firmware", nome).parent)
    assert destinos["firmware/agente/shan_agente.py"] == str(Path("firmware", "agente"))
    assert destinos["VERSAO"] == "firmware" and destinos[ARQUIVO_DOS_COMMITS] == "."
    versao = (tmp_path / "VERSAO").read_text().strip()
    assert versao.split("-dirty")[0] == _git("describe", "--always").strip()
    executaveis = (tmp_path / ARQUIVO_DOS_EXECUTAVEIS).read_text().split()
    assert "coletar.sh" in executaveis and "agente/shan_agente.py" in executaveis
    assert executaveis == receita.executaveis()


def test_os_commits_com_o_mesmo_firmware():
    """O HEAD está na lista (com o firmware sem mudanças), e cada commit dela tem o mesmo firmware."""
    if _git("status", "--porcelain", "--", *CAMINHOS_DO_FIRMWARE).strip():
        assert receita.commits_com_o_mesmo_firmware() == []
        return
    commits = receita.commits_com_o_mesmo_firmware()
    assert _git("rev-parse", "HEAD").strip() in commits
    for commit in commits[:5]:
        assert (
            subprocess.run(
                ["git", "-C", str(RAIZ), "diff", "--quiet", commit, "HEAD", "--", *CAMINHOS_DO_FIRMWARE], check=False
            ).returncode
            == 0
        )


def test_os_modulos_do_agente_e_da_placa_simulada():
    """Os imports do agente (também os de dentro das funções) e dos programas Python da placa simulada: todos da
    biblioteca padrão, e o PyInstaller não os acharia sozinho."""
    modulos = receita.modulos_dos_programas()
    for nome in ("json", "zlib", "struct", "csv", "pwd", "hashlib", "subprocess", "socket"):
        assert nome in modulos
    for nome in modulos:
        assert importlib.util.find_spec(nome) is not None, nome


def test_as_distribuicoes_com_as_licencas():
    nomes = {n.lower() for n in receita.distribuicoes()}
    assert {"numpy", "scipy", "matplotlib", "h5py"} <= nomes
    assert {"asyncssh", "zeroconf", "pyte", "keyring"} <= nomes  # o extra placa
    assert not {"pytest", "ruff", "pytest-qt"} & nomes  # o dev não vai
    if importlib.util.find_spec("PySide6") is not None:
        assert {"pyside6", "shiboken6", "pyqtgraph", "platformdirs"} <= nomes


def test_o_icone_do_windows(tmp_path, request):
    """Com a aplicação dos testes (a ``qapp``): o ``gerar_ico`` só cria a dele sem nenhuma, e um ``QGuiApplication``
    no processo dos testes derrubava os da interface que viessem depois."""
    pytest.importorskip("PySide6.QtSvg")
    pytest.importorskip("pytestqt")
    request.getfixturevalue("qapp")
    icone = receita.gerar_ico(tmp_path / "x.ico").read_bytes()
    reservado, tipo, quantos = struct.unpack("<HHH", icone[:6])
    lados = [lado for _, lados in receita.LADOS_DO_ICONE for lado in lados]
    assert (reservado, tipo, quantos) == (0, 1, len(lados))
    for i, lado in enumerate(lados):
        largura, altura, _, _, planos, bits, tamanho, inicio = struct.unpack(
            "<BBBBHHII", icone[6 + 16 * i : 22 + 16 * i]
        )
        assert (largura, altura) == (lado % 256, lado % 256) and (planos, bits) == (1, 32)
        assert icone[inicio : inicio + 8] == b"\x89PNG\r\n\x1a\n" and inicio + tamanho <= len(icone)


def test_o_icone_do_mac(tmp_path, request):
    """O ``.icns``: o cabeçalho com o tamanho do arquivo e um PNG em cada tamanho de ``TIPOS_DO_ICNS``."""
    pytest.importorskip("PySide6.QtSvg")
    pytest.importorskip("pytestqt")
    request.getfixturevalue("qapp")
    icone = receita.gerar_icns(tmp_path / "x.icns").read_bytes()
    assert icone[:4] == b"icns" and struct.unpack(">I", icone[4:8])[0] == len(icone)
    posicao, tipos = 8, []
    while posicao < len(icone):
        tipo, tamanho = icone[posicao : posicao + 4].decode(), struct.unpack(">I", icone[posicao + 4 : posicao + 8])[0]
        assert icone[posicao + 8 : posicao + 16] == b"\x89PNG\r\n\x1a\n"
        largura = struct.unpack(">I", icone[posicao + 24 : posicao + 28])[0]  # o IHDR do PNG
        tipos.append((tipo, largura))
        posicao += tamanho
    assert posicao == len(icone) and tipos == list(receita.TIPOS_DO_ICNS)


def test_o_info_plist_do_mac():
    """O ``.shproj`` é um documento do ``.app`` (o tipo exportado com a extensão), e a versão é a do projeto."""
    import plistlib

    info = receita.info_do_mac("1.1.0")
    plistlib.loads(plistlib.dumps(info))  # vira um plist válido
    assert info["CFBundleShortVersionString"] == "1.1.0" and info["NSHighResolutionCapable"] is True
    (documento,) = info["CFBundleDocumentTypes"]
    (tipo,) = info["UTExportedTypeDeclarations"]
    assert documento["LSItemContentTypes"] == [tipo["UTTypeIdentifier"]] and documento["LSHandlerRank"] == "Owner"
    assert tipo["UTTypeTagSpecification"]["public.filename-extension"] == ["shproj"]
    assert receita.versao_do_projeto().count(".") >= 1
    spec = (RAIZ / "empacotamento" / "sh-analyzer-gui.spec").read_text()
    assert 'name="SH-Analyzer.app"' in spec and "receita.info_do_mac(" in spec


def test_a_appdir_do_appimage(tmp_path):
    """A AppDir (``empacotamento/appimage.py``) montada de uma pasta falsa: o AppRun chama o executável pela pasta
    de verdade, e o ``.desktop`` e o ícone estão na raiz, como o ``appimagetool`` pede."""
    import appimage
    from sh_analyzer_gui import atalho

    app = tmp_path / "app"
    (app / "_internal").mkdir(parents=True)
    (app / appimage.EXECUTAVEL).write_text("#!/bin/sh\n")
    appdir = tmp_path / "SH-Analyzer.AppDir"
    appimage.montar(app, appdir)
    apprun = appdir / "AppRun"
    assert (
        apprun.stat().st_mode & 0o111 and 'exec "$AQUI/usr/lib/sh-analyzer/sh-analyzer-gui" "$@"' in apprun.read_text()
    )
    assert (appdir / "usr/lib/sh-analyzer" / appimage.EXECUTAVEL).is_file()
    desktop = (appdir / f"{atalho.ID_DO_APLICATIVO}.desktop").read_text()
    assert "Exec=sh-analyzer %f" in desktop and "Icon=sh-analyzer\n" in desktop
    assert (appdir / "sh-analyzer.svg").read_bytes().lstrip().startswith(b"<")
    with pytest.raises(SystemExit):
        appimage.montar(tmp_path / "vazia", tmp_path / "outra")


def test_o_appimage_leva_onde_esta_a_versao_nova(tmp_path):
    """O ``appimagetool`` recebe a informação de atualização e grava o ``.zsync`` ao lado do arquivo; sem ele, a construção
    para (o AppImage sairia sem a atualização em pedaços, calado)."""
    import appimage
    from sh_analyzer_gui.servicos import versao_nova

    app = tmp_path / "app"
    app.mkdir()
    (app / appimage.EXECUTAVEL).write_text("#!/bin/sh\n")
    ferramenta = tmp_path / "appimagetool"
    ferramenta.write_text(
        "#!/bin/sh\n"
        f'echo "$@" > {tmp_path}/argumentos\n'
        'for destino; do :; done\necho x > "$destino"\n[ -n "$SEM_ZSYNC" ] || echo z > "$(basename "$destino").zsync"\n'
    )
    ferramenta.chmod(0o755)
    saida = tmp_path / "saida"
    arquivo = appimage.construir(app, saida, ferramenta, "v1.4.3")
    assert {p.name for p in saida.iterdir()} == {arquivo.name, f"{arquivo.name}.zsync"}
    assert f"--updateinformation {appimage.ATUALIZACAO} " in (tmp_path / "argumentos").read_text()
    # Os dois caminhos da atualização procuram na release o nome que este grava.
    _, dono, projeto, _, modelo = appimage.ATUALIZACAO.split("|")
    assert fnmatch.fnmatch(f"{arquivo.name}.zsync", modelo) and f"{dono}/{projeto}" == versao_nova.PROJETO
    assert arquivo.name.endswith(versao_nova.SUFIXO_DO_APPIMAGE)


def test_o_manifesto_da_loja(tmp_path, monkeypatch):
    import msix

    texto = msix.manifesto("1.4.3", msix.Identidade("A.B", 'CN="X & Y"', "X & Y <z>"))
    raiz = ElementTree.fromstring(texto)
    ns = {"a": "http://schemas.microsoft.com/appx/manifest/foundation/windows10"}
    identidade = raiz.find("a:Identity", ns)
    assert identidade.get("Publisher") == 'CN="X & Y"' and identidade.get("Version") == "1.4.3.0"
    assert raiz.findtext("a:Properties/a:PublisherDisplayName", namespaces=ns) == "X & Y <z>"
    assert raiz.findtext("a:Properties/a:Logo", namespaces=ns) == "Assets\\StoreLogo.png"
    assert raiz.find("a:Applications/a:Application", ns).get("Executable") == msix.EXECUTAVEL
    assert ".shproj" in "".join(raiz.itertext()) and "runFullTrust" in texto
    nomes = msix.nomes_dos_icones()
    assert {f"{n}.png" for n in msix.ICONES} <= set(nomes) and nomes["Square44x44Logo.scale-200.png"] == 88
    for versao in ("1.4", "1.4.3-rc1", "abc"):
        with pytest.raises(SystemExit):
            msix.versao_de_quatro(versao)
    # A identidade do cadastro vem inteira, ou não vem.
    for nome in ("SH_LOJA_NOME", "SH_LOJA_EDITOR", "SH_LOJA_EDITOR_VISIVEL"):
        monkeypatch.delenv(nome, raising=False)
    assert msix.Identidade.do_ambiente() == msix.Identidade()
    monkeypatch.setenv("SH_LOJA_NOME", "123.SH-Analyzer")
    with pytest.raises(SystemExit, match="três variáveis"):
        msix.Identidade.do_ambiente()


def test_a_pasta_do_pacote_da_loja(tmp_path, request):
    pytest.importorskip("PySide6.QtSvg")
    pytest.importorskip("pytestqt")
    request.getfixturevalue("qapp")
    import msix

    app = tmp_path / "app"
    (app / "_internal").mkdir(parents=True)
    (app / msix.EXECUTAVEL).write_bytes(b"MZ")
    pacote = msix.montar(app, tmp_path / "pacote", "1.4.3", msix.Identidade())
    assert (pacote / msix.EXECUTAVEL).is_file() and (pacote / "AppxManifest.xml").is_file()
    for nome, lado in msix.nomes_dos_icones().items():
        largura, altura = struct.unpack(">II", (pacote / "Assets" / nome).read_bytes()[16:24])
        assert (largura, altura) == (lado, lado), nome
    with pytest.raises(SystemExit):
        msix.montar(tmp_path / "vazia", tmp_path / "outro", "1.4.3", msix.Identidade())


def test_o_manifesto_do_winget(tmp_path):
    import json
    from datetime import date

    import winget
    from sh_analyzer_gui.servicos import versao_nova

    def ler(texto):  # cada campo é um JSON numa linha
        pares = (linha.split(": ", 1) for linha in texto.splitlines() if linha and not linha.startswith("#"))
        return {campo: json.loads(valor) for campo, valor in pares}

    arquivos = {n: ler(t) for n, t in winget.manifestos("1.4.3", "ab" * 32, date(2026, 12, 11)).items()}
    assert {d["ManifestType"] for d in arquivos.values()} == {"version", "installer", "defaultLocale", "locale"}
    assert {d["PackageVersion"] for d in arquivos.values()} == {"1.4.3"}
    instalador = arquivos[f"{winget.ID}.installer.yaml"]
    (arquivo,) = instalador["Installers"]
    assert arquivo["InstallerUrl"].endswith(versao_nova.SUFIXO_DO_WINDOWS) and arquivo["InstallerSha256"] == "AB" * 32
    # O código do produto é o AppId do instalador: é por ele que o winget acha o que está instalado.
    iss = (RAIZ / "empacotamento" / "sh-analyzer-gui.iss").read_text(encoding="utf-8")
    assert f"AppId={{{instalador['ProductCode'].removesuffix('_is1')}" in iss
    for dados in arquivos.values():  # os limites do esquema
        assert len(dados.get("ShortDescription", "")) <= 256 and len(dados.get("Tags", [])) <= 16
    assert winget.main([str(tmp_path), "--versao", "1.4.3", "--sha256", "ab" * 32]) == 0
    assert len(list((tmp_path / "manifests/c/Canela-san/SH-Analyzer/1.4.3").iterdir())) == 4
    with pytest.raises(SystemExit):
        winget.manifestos("1.4.3", "abc", date(2026, 12, 11))


def test_dentro_do_appimage_o_comando_e_o_arquivo(tmp_path, monkeypatch):
    """De um AppImage, o atalho e o "Reabrir agora" usam o arquivo ``.AppImage`` (o executável de dentro some com
    a montagem); fora dele, o executável do PyInstaller."""
    from sh_analyzer_gui import atalho

    arquivo = tmp_path / "SH-Analyzer.AppImage"
    arquivo.write_text("")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("APPIMAGE", str(arquivo))
    assert atalho.comando_para_abrir() == [str(arquivo)]
    monkeypatch.delenv("APPIMAGE")
    assert atalho.comando_para_abrir() == [sys.executable]


def test_os_dados_que_a_receita_e_o_instalador_nomeiam():
    receita_do_pyinstaller = (RAIZ / "empacotamento" / "sh-analyzer-gui.spec").read_text()
    assert (RAIZ / "docs" / "gui-guide.md").is_file() and (RAIZ / "docs" / "gui-guide.en.md").is_file()
    assert '("gui-guide.md", "gui-guide.en.md")' in receita_do_pyinstaller and '"ajuda")' in receita_do_pyinstaller
    assert (RAIZ / "scripts" / "sondas" / "cadeia_tensao.json").is_file()
    assert (RAIZ / "empacotamento" / "AVISOS.txt").is_file() and (RAIZ / "LICENSE").is_file()
    assert {p.name for p in (RAIZ / "empacotamento" / "licencas").glob("*.txt")} == {
        "LGPL-3.0.txt",
        "GPL-3.0.txt",
        "Lucide.txt",
    }
    instalador = (RAIZ / "empacotamento" / "sh-analyzer-gui.iss").read_text()
    assert r"{app}\_internal\AVISOS.txt" in instalador  # o atalho dos avisos e das licenças
    assert "SHAnalyzer.Projeto" in instalador and ".shproj" in instalador
    # Para leigos: o atalho na área de trabalho vem marcado, e a atualização calada reabre o aplicativo.
    assert 'Name: "atalho"' in instalador and "unchecked" not in instalador
    assert "{param:REABRIR|0}" in instalador and "CloseApplications=yes" in instalador


def test_o_pacote_deb(tmp_path):
    """O ``.deb`` (``empacotamento/deb.py``) montado de uma pasta falsa: o comando, o atalho com o tipo dos projetos,
    a fonte do apt (a mesma que o repositório publica) e o controle; a instalação de verdade é conferida em
    contêineres limpos pela CI dos instaladores."""
    import deb
    from sh_analyzer_gui import atalho

    app = tmp_path / "app"
    (app / "_internal").mkdir(parents=True)
    (app / deb.EXECUTAVEL).write_text("#!/bin/sh\n")
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    deb.montar(app, raiz, "0.9.0", b"chave")
    assert (raiz / "opt/sh-analyzer" / deb.EXECUTAVEL).is_file()
    assert (raiz / "usr/bin/sh-analyzer").read_text() == '#!/bin/sh\nexec /opt/sh-analyzer/sh-analyzer-gui "$@"\n'
    desktop = (raiz / "usr/share/applications/sh-analyzer.desktop").read_text()
    assert "Exec=/usr/bin/sh-analyzer %f" in desktop and "Icon=sh-analyzer\n" in desktop
    assert f"MimeType={atalho.TIPO_DO_PROJETO};" in desktop
    assert (raiz / "etc/apt/sources.list.d/sh-analyzer.sources").read_text() == deb.fonte_do_apt()
    assert "Signed-By: /usr/share/keyrings/sh-analyzer.gpg" in deb.fonte_do_apt()
    assert (raiz / "usr/share/keyrings/sh-analyzer.gpg").read_bytes() == b"chave"
    assert (raiz / "DEBIAN/conffiles").read_text() == "/etc/apt/sources.list.d/sh-analyzer.sources\n"
    controle = (raiz / "DEBIAN/control").read_text()
    assert "Package: sh-analyzer\nVersion: 0.9.0\n" in controle and "libxcb-cursor0" in controle
    for caminho in [raiz, *raiz.rglob("*")]:
        assert not caminho.stat().st_mode & 0o022, caminho  # o root é o único que escreve


def test_cada_formato_das_figuras_tem_o_backend_no_pacote():
    """O Matplotlib grava cada formato com um backend carregado pelo nome; o pacote leva os de todos os formatos
    das Figuras (a v1.1.0 saiu sem o do SVG, do PDF, do EPS e do PGF)."""
    pytest.importorskip("matplotlib")
    import receita
    from matplotlib.backend_bases import get_registered_canvas_class
    from sh_analyzer_gui.dados.exportar_figura import FORMATOS

    for formato in FORMATOS:
        if formato == "pgfplots":  # o código do pgfplots e o CSV, escritos à mão
            continue
        canvas = get_registered_canvas_class(formato)  # o módulo do backend que grava o formato
        assert canvas is not None, formato
        nome = canvas.__module__
        assert nome in receita.BACKENDS_DO_MATPLOTLIB, formato


def test_a_conferencia_das_exportacoes_sem_os_pacotes_opcionais(monkeypatch):
    """O pacote instalado não traz o pyarrow nem o npTDMS: a conferência dele exporta nos formatos que o diálogo oferece
    ali, e não em todos."""
    pytest.importorskip("matplotlib")
    import conferir_pacote

    monkeypatch.setitem(sys.modules, "pyarrow", None)  # como se não estivessem instalados
    monkeypatch.setitem(sys.modules, "nptdms", None)
    feitos = conferir_pacote.conferir_exportacoes()
    assert "hdf5" in feitos and "parquet" not in feitos and "tdms" not in feitos


def test_a_versao_do_pacote():
    import deb

    assert deb.mesma_versao("0.9", "0.9.0") and deb.mesma_versao("1", "1.0.0")
    assert not deb.mesma_versao("0.9", "0.9.1")
    versao = deb.versao_do_pacote()
    texto = (RAIZ / "pyproject.toml").read_text()
    assert f'version = "{versao.split("+")[0]}"' in texto
    assert "+" not in versao or versao.split("+")[1].startswith("git")


@pytest.mark.skipif(
    not all(shutil.which(p) for p in ("apt-ftparchive", "gpg", "gpgv", "dpkg-deb")),
    reason="sem o apt-ftparchive, o gpg ou o dpkg-deb",
)
def test_o_repositorio_apt(tmp_path, monkeypatch):
    """O repositório de um ``.deb`` mínimo, assinado por uma chave de teste: a lista, o ``InRelease`` que o ``gpgv``
    aceita com a chave publicada, e a fonte igual à do pacote. A instalação e o upgrade pelo apt são conferidos em
    contêineres limpos pela CI dos instaladores."""
    import deb
    import repositorio_apt

    gnupg = tmp_path / "gnupg"
    gnupg.mkdir(mode=0o700)
    monkeypatch.setenv("GNUPGHOME", str(gnupg))
    monkeypatch.setattr(deb, "chave_binaria", lambda: None)  # a chave de teste, e não a do projeto
    subprocess.run(
        ["gpg", "--batch", "--passphrase", "", "--quick-gen-key", "teste", "ed25519", "sign", "never"],
        check=True,
        capture_output=True,
    )
    raiz = tmp_path / "raiz" / "DEBIAN"
    raiz.mkdir(parents=True)
    (raiz / "control").write_text(
        "Package: sh-analyzer\nVersion: 0.9.0\nArchitecture: amd64\nMaintainer: x <x@x>\nDescription: x\n x\n"
    )
    debs = tmp_path / "debs"
    debs.mkdir()
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(raiz.parent), str(debs / "sh-analyzer_0.9.0_amd64.deb")],
        check=True,
        capture_output=True,
    )
    saida = tmp_path / "repo"
    inrelease = repositorio_apt.montar(sorted(debs.glob("*.deb")), saida)
    assert inrelease == saida / "dists/stable/InRelease"
    pacotes = (saida / "dists/stable/main/binary-amd64/Packages").read_text()
    assert "Package: sh-analyzer" in pacotes and "Filename: pool/main/s/sh-analyzer/sh-analyzer_0.9.0" in pacotes
    assert "Suite: stable" in (saida / "dists/stable/Release").read_text()
    assert (
        subprocess.run(
            ["gpgv", "--keyring", str(saida / "sh-analyzer.gpg"), str(inrelease)], capture_output=True, check=False
        ).returncode
        == 0
    )
    assert (saida / "sh-analyzer.sources").read_text() == deb.fonte_do_apt()
    assert "sudo apt install sh-analyzer" in (saida / "index.html").read_text()


def test_o_que_fica_fora_do_pacote():
    """O teclado virtual (com o Qt Quick e o Qml), o Qt Pdf, as plataformas sem janelas e as traduções do Qt ficam de
    fora, no Linux e no Windows; o resto do Qt (o xcb, o Wayland, o offscreen das conferências, o OpenGL), não."""
    fora = [
        "libQt6VirtualKeyboard.so.6",
        "libQt6Quick.so.6",
        "libQt6QmlModels.so.6",
        "PySide6/Qt6Qml.dll",
        "PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so",
        "PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
        "libQt6Pdf.so.6",
        "PySide6/Qt6Pdf.dll",
        "PySide6/Qt/plugins/imageformats/libqpdf.so",
        "PySide6/plugins/imageformats/qpdf.dll",
        "PySide6/Qt/plugins/platforms/libqeglfs.so",
        "PySide6/Qt/plugins/platforms/libqvnc.so",
        "libQt6EglFSDeviceIntegration.so.6",
        "PySide6/Qt/plugins/egldeviceintegrations/libqeglfs-kms-integration.so",
        "PySide6/Qt/translations/qtbase_de.qm",
        "libQt6Network.so.6",
        "PySide6\\Qt6Network.dll",
        "PySide6/QtNetwork.abi3.so",
        "PySide6/Qt/plugins/tls/libqopensslbackend.so",
        "PySide6/Qt/plugins/networkinformation/libqglib.so",
        "libkrb5.so.3",
        "libcrypto.so.3",
        "matplotlib/mpl-data/fonts/afm/phvr8a.afm",
        "matplotlib/mpl-data/sample_data/goog.npz",
        "zeroconf/_dns.cpython-313-x86_64-linux-gnu.so",
        "pyside6_essentials-6.12.1.dist-info/sboms/qtbase.json",
        "PySide6\\translations\\qt_pt_BR.qm",
    ]
    dentro = [
        "libQt6Core.so.6",
        "libQt6OpenGL.so.6",
        "libQt6OpenGLWidgets.so.6",
        "libQt6WaylandClient.so.6",
        "PySide6/Qt/plugins/platforms/libqxcb.so",
        "PySide6/Qt/plugins/platforms/libqwayland.so",
        "PySide6/Qt/plugins/platforms/libqoffscreen.so",
        "PySide6/plugins/platforms/qwindows.dll",
        "PySide6/Qt/plugins/platforminputcontexts/libibusplatforminputcontextplugin.so",
        "PySide6/Qt/plugins/imageformats/libqjpeg.so",
        "PySide6/QtOpenGL.abi3.so",
        "libcrypto-3.dll",  # a do Python, no Windows
        "cryptography/hazmat/bindings/_rust.abi3.so",
        "zeroconf/_dns.py",
        "pyside6_essentials-6.12.1.dist-info/METADATA",
        "pyside6_essentials-6.12.1.dist-info/licenses/LGPL-3.0-only.txt",
        "sh_analyzer_gui/recursos/traducoes.json",
        "matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf",
    ]
    assert [d for d in fora if not receita.fica_de_fora(d)] == []
    assert [d for d in dentro if receita.fica_de_fora(d)] == []


SO_DO_POSIX = {"fcntl", "termios", "pwd", "grp", "resource", "pty", "tty"}
ATRIBUTOS_SO_DO_POSIX = {
    "signal": {
        "SIGHUP",
        "SIGKILL",
        "SIGQUIT",
        "SIGUSR1",
        "SIGUSR2",
        "SIGALRM",
        "SIGCHLD",
        "SIGPIPE",
        "SIGTSTP",
        "SIGCONT",
        "SIGWINCH",
    },
    "os": {
        "getuid",
        "geteuid",
        "getgid",
        "fork",
        "setsid",
        "getpgid",
        "killpg",
        "O_CLOEXEC",
        "O_NONBLOCK",
        "WNOHANG",
        "sysconf",
        "uname",
    },
}


def _no_topo(arvore: ast.Module):
    """Os nós que rodam ao importar o módulo: tudo, menos o corpo das funções e das lambdas (os decoradores e os
    valores padrão dos argumentos rodam)."""
    pendentes = list(arvore.body)
    while pendentes:
        no = pendentes.pop()
        yield no
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pendentes += [*no.decorator_list, *no.args.defaults, *(d for d in no.args.kw_defaults if d is not None)]
        elif isinstance(no, ast.Lambda):
            pendentes += [*no.args.defaults, *(d for d in no.args.kw_defaults if d is not None)]
        else:
            pendentes += list(ast.iter_child_nodes(no))


def test_nada_do_posix_no_topo_dos_modulos_do_aplicativo():
    """O PyInstaller do Windows importa os módulos do aplicativo (o simulador também: ``receita.modulos_dos_programas``),
    e um ``import fcntl`` no topo de um deles derrubou o instalador do Windows da v1.1.5. Os módulos que só o POSIX
    tem vão dentro da função que os usa (ou sob um ``if``/``try``), nunca no topo do arquivo. Do mesmo jeito, os sinais e
    as funções do ``signal`` e do ``os`` que o Windows não tem (o ``signal.SIGHUP`` no topo derrubou o mesmo instalador
    logo depois): só dentro das funções, ou com o ``getattr``/``hasattr``."""
    achados = []
    for pacote in ("sh_placa", "supraharmonicos", "sh_analyzer_gui"):
        for arquivo in sorted((RAIZ / "src" / pacote).rglob("*.py")):
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
            for no in arvore.body:
                nomes = (
                    [a.name for a in no.names]
                    if isinstance(no, ast.Import)
                    else [no.module or ""]
                    if isinstance(no, ast.ImportFrom)
                    else []
                )
                achados += [
                    f"{arquivo.relative_to(RAIZ)}:{no.lineno} {n}" for n in nomes if n.split(".")[0] in SO_DO_POSIX
                ]
            for no in _no_topo(arvore):
                if (
                    isinstance(no, ast.Attribute)
                    and isinstance(no.value, ast.Name)
                    and no.attr in ATRIBUTOS_SO_DO_POSIX.get(no.value.id, ())
                ):
                    achados.append(f"{arquivo.relative_to(RAIZ)}:{no.lineno} {no.value.id}.{no.attr}")
    assert not achados, achados


# ------------------------------------------------------------------ o pacote menor (DES-07)


def _pacote_do_icu(itens: dict[str, bytes]) -> bytes:
    """Um pacote de dados do ICU (``CmnD``) com ``itens``, como o ``icupkg`` grava."""
    cabecalho = struct.pack("<HBB", 32, 0xDA, 0x27) + struct.pack("<HHBBBB", 20, 0, 0, 0, 2, 0) + b"CmnD" + bytes(16)
    nomes = sorted(itens)
    corpo = bytearray(4 + 8 * len(nomes))
    struct.pack_into("<I", corpo, 0, len(nomes))
    for k, nome in enumerate(nomes):
        struct.pack_into("<I", corpo, 4 + 8 * k, len(corpo))
        corpo += b"icudt73l/" + nome.encode() + b"\0"
    for k, nome in enumerate(nomes):
        corpo += b"\0" * (-(len(cabecalho) + len(corpo)) % 16)
        struct.pack_into("<I", corpo, 8 + 8 * k, len(corpo))
        corpo += itens[nome]
    return cabecalho[:32] + bytes(corpo)


def test_o_icu_fica_so_com_o_que_o_qt_usa():
    todos = {
        "coll/root.res": b"raiz" * 5,
        "coll/pt.res": b"pt" * 9,
        "coll/zh.res": b"chines" * 1000,
        "coll/ucadata.icu": b"uca" * 7,
        "brkitr/cjdict.dict": b"dicionario" * 1000,
        "curr/pt.res": b"moeda",
        "gb18030.cnv": b"codificacao",
        "pt.res": b"local",
        "zh.res": b"local",
        "nfc.nrm": b"normal",
        "unames.icu": b"nomes" * 100,
        "zoneinfo64.res": b"fusos",
    }
    pacote = _pacote_do_icu(todos)
    assert enxugar.dados_do_icu(b"\x7fELF" + bytes(60) + pacote) == pacote
    cabecalho, itens = enxugar._itens(enxugar.icu_menor(pacote))
    assert cabecalho == pacote[:32]
    ficaram = {nome.decode().split("/", 1)[1]: valor.rstrip(b"\0") for nome, valor in itens}
    esperados = {"coll/root.res", "coll/pt.res", "coll/ucadata.icu", "pt.res", "nfc.nrm", "zoneinfo64.res"}
    assert ficaram == {nome: todos[nome] for nome in esperados}
    assert list(ficaram) == sorted(ficaram)  # o ICU procura o nome por bisseção
    with pytest.raises(ValueError, match="ICU"):
        enxugar.dados_do_icu(b"\x7fELF" + bytes(100))


so_no_linux = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("cc") is None or shutil.which("strip") is None,
    reason="o pacote menor é do Linux, montado com o cc e o strip",
)


def _biblioteca(pasta: Path, nome: str, codigo: str, *mais: str) -> Path:
    destino = pasta / nome
    subprocess.run(
        [
            "cc",
            "-g",
            "-shared",
            "-fPIC",
            f"-Wl,-soname,{nome}",
            "-x",
            "c",
            "-",
            "-x",
            "none",
            "-o",
            str(destino),
            *mais,
        ],
        input=codigo,
        text=True,
        check=True,
        cwd=pasta,
    )
    return destino


@so_no_linux
def test_enxugar_tira_os_simbolos_e_junta_as_repetidas(tmp_path, capsys):
    """A cópia que serve a todos fica, e as outras viram um atalho; uma que não tem o que o dono pede não serve."""
    codigo = "int a(void) { return 1; } int b(void) { return 2; }"
    pequena = _biblioteca(tmp_path, "libzstd.so.1", "int a(void) { return 1; }")
    inteira = _biblioteca(
        tmp_path, "libzstd-0123abcd.so.1.5.7", codigo + " static char peso[90000] = {1}; char *p = peso;"
    )
    quem_pede_a = _biblioteca(
        tmp_path, "um.so", "int a(void); int um(void) { return a(); }", "-Wl,--no-as-needed", "./libzstd.so.1"
    )
    quem_pede_b = _biblioteca(
        tmp_path, "dois.so", "int b(void); int dois(void) { return b(); }", "-Wl,--no-as-needed", f"./{inteira.name}"
    )
    (tmp_path / "grande.so").write_bytes(b"isto nao e um ELF" * 5000)
    toc = [(p.name, str(p), "BINARY") for p in (pequena, inteira)]
    toc += [(f"pacote/{p.name}", str(p), "EXTENSION") for p in (quem_pede_a, quem_pede_b)]
    toc.append(("grande.so", str(tmp_path / "grande.so"), "BINARY"))
    juntas = enxugar.sem_repetidas(toc)
    assert juntas[0] == ("libzstd.so.1", "libzstd-0123abcd.so.1.5.7", "SYMLINK") and juntas[1:] == toc[1:]
    antes = {p: p.read_bytes() for p in (inteira, quem_pede_a)}
    menores = {n: (Path(o), t) for n, o, t in enxugar.enxugar(juntas, tmp_path / "obra")}
    assert menores["libzstd.so.1"][1] == "SYMLINK"
    menor = menores[inteira.name][0]
    assert menor.parent == tmp_path / "obra" and menor.stat().st_size < inteira.stat().st_size
    assert enxugar.elf_inteiro(menor) and ctypes.CDLL(str(menor)).b() == 2
    assert menores["grande.so"][0] == tmp_path / "grande.so"  # o strip recusou: fica como veio
    assert {p: p.read_bytes() for p in antes} == antes  # os originais são do ambiente: ninguém mexe
    assert "enxugar:" in capsys.readouterr().out


@so_no_linux
def test_a_receita_nao_tira_uma_biblioteca_que_faz_falta(tmp_path):
    b = _biblioteca(tmp_path, "libfalta.so.1", "int a(void) { return 1; }")
    dono = _biblioteca(
        tmp_path, "dono.so", "int a(void); int f(void) { return a(); }", "-Wl,--no-as-needed", "./libfalta.so.1"
    )
    ficam, saem = [("dono.so", str(dono), "BINARY")], [("libfalta.so.1", str(b), "BINARY")]
    assert enxugar.precisa_de(dono) >= {"libfalta.so.1"}
    enxugar.conferir_dependencias(ficam, [])
    with pytest.raises(SystemExit, match="dono.so precisa de libfalta.so.1"):
        enxugar.conferir_dependencias(ficam, saem)


def test_o_scipy_do_pacote_calcula_e_so_o_que_ficou_fora_reclama():
    """O ``scipy_menor.py`` num processo à parte, como o PyInstaller o roda: antes de tudo."""
    codigo = f"""
exec(open({str(RAIZ / "empacotamento" / "scipy_menor.py")!r}, encoding="utf-8").read())
import sys
sys.path.insert(0, {str(RAIZ / "src")!r})
import supraharmonicos.api as api
api.aquecer()
import numpy as np, scipy.optimize as o, scipy.signal as s
assert abs(o.minimize_scalar(lambda x: (x - 2) ** 2).x - 2) < 1e-6 and abs(o.brentq(lambda x: x - 1, 0, 3) - 1) < 1e-9
assert list(s.find_peaks(np.array([0, 1, 0, 2, 0.0]))[0]) == [1, 3]
for usar in (lambda: o.linprog([1], bounds=[(0, 1)]), lambda: s.find_peaks_cwt(np.ones(50), [1, 2])):
    try:
        usar()
    except NotImplementedError as e:
        print("avisou", e)
"""
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=False)
    assert saida.returncode == 0 and saida.stdout.count("avisou") == 2, saida.stdout + saida.stderr[-800:]


def test_a_lista_de_fontes_do_matplotlib_vai_pronta(tmp_path):
    """Sem ela, a primeira figura de cada versão esperava o Matplotlib varrer as fontes do sistema (4,4 s, FIG-08)."""
    pytest.importorskip("matplotlib")
    ((arquivo, destino),) = receita.lista_de_fontes(tmp_path)
    assert destino == "matplotlib_cache" and Path(arquivo).name.startswith("fontlist-v")
    codigo = """
import matplotlib
from pathlib import Path
from matplotlib import font_manager as fm
dele = Path(matplotlib.get_data_path())
assert fm.fontManager.ttflist and all(Path(f.fname).is_relative_to(dele) for f in fm.fontManager.ttflist)
assert not fm.fontManager.afmlist  # ficam fora do pacote
for familia in ("STIXGeneral", "DejaVu Sans"):
    assert Path(fm.findfont(familia, fallback_to_default=False)).is_relative_to(dele)
"""
    ambiente = {**os.environ, "MPLCONFIGDIR": str(tmp_path)}
    subprocess.run([sys.executable, "-c", codigo], check=True, timeout=60, env=ambiente)
