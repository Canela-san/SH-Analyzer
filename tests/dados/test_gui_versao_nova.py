"""O aviso de versão nova, sem Qt: a consulta, o download conferido e o comando do instalador
(``servicos/versao_nova.py``), contra um servidor HTTP local no papel do GitHub (os testes nunca usam a internet). O
cartão e a janela estão em ``test_gui_versao_nova_tela.py``."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from sh_analyzer_gui.servicos import versao_nova as vn

# ------------------------------------------------------------------ um GitHub local


class _Servidor:
    """Serve ``rotas`` (caminho → bytes, ou o status HTTP) e guarda os cabeçalhos dos pedidos."""

    def __init__(self):
        self.rotas: dict[str, bytes | int] = {}
        self.pedidos: list[dict[str, str]] = []
        servidor = self

        class Tratador(BaseHTTPRequestHandler):
            def do_GET(self):
                servidor.pedidos.append(dict(self.headers))
                corpo = servidor.rotas.get(self.path, 404)
                if isinstance(corpo, int):
                    self.send_error(corpo)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *_argumentos):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Tratador)
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture
def github():
    servidor = _Servidor()
    yield servidor
    servidor.fechar()


INSTALADOR = b"MZ" + bytes(range(256)) * 4000  # ~1 MB: vários blocos do download
APPIMAGE = b"\x7fELF" + bytes(range(255, -1, -1)) * 2000


def publicar(github, *, tag="v0.10", soma=None, draft=False):
    """Uma release com o instalador do Windows, o SHA256SUMS e as notas; devolve a URL da API."""
    nome = f"sh-analyzer-{tag}-windows-x64.exe"
    soma = soma or hashlib.sha256(INSTALADOR).hexdigest()
    github.rotas[f"/download/{nome}"] = INSTALADOR
    appimage = f"sh-analyzer-{tag}-linux-x86_64.AppImage"
    github.rotas[f"/download/{appimage}"] = APPIMAGE
    github.rotas["/download/SHA256SUMS"] = (
        f"{soma}  {nome}\n{'0' * 64}  sh-analyzer_0.10.0_amd64.deb\n"
        f"{hashlib.sha256(APPIMAGE).hexdigest()}  {appimage}\n"
    ).encode()
    github.rotas["/api/latest"] = json.dumps(
        {
            "tag_name": tag,
            "draft": draft,
            "prerelease": False,
            "html_url": f"{github.url}/releases/{tag}",
            "body": "As novidades.",
            "assets": [
                {"name": nome, "browser_download_url": f"{github.url}/download/{nome}", "size": len(INSTALADOR)},
                {"name": f"{appimage}.zsync", "browser_download_url": f"{github.url}/download/z", "size": 1},
                {"name": appimage, "browser_download_url": f"{github.url}/download/{appimage}", "size": len(APPIMAGE)},
                {"name": "SHA256SUMS", "browser_download_url": f"{github.url}/download/SHA256SUMS", "size": 1},
            ],
        }
    ).encode()
    return f"{github.url}/api/latest"


def a_publicada(github, **campos) -> vn.Lancamento:
    """A release que a consulta acha, a partir da 0.9.0."""
    lancamento = vn.consultar("0.9.0", publicar(github, **campos))
    assert lancamento is not None
    return lancamento


# ------------------------------------------------------------------ sem Qt


def test_as_versoes():
    assert vn.numeros("v0.9") == vn.numeros("0.9.0") == vn.numeros("0.9.0+git3.gabc") == (0, 9)
    assert vn.numeros("abc") is None
    assert vn.mais_nova("v0.10", "0.9.0") and vn.mais_nova("1.0", "0.9.9")
    assert not vn.mais_nova("v0.9", "0.9.0") and not vn.mais_nova("v0.9", "0.9.0+git12.gabc")
    assert not vn.mais_nova("v0.8", "0.9.0") and not vn.mais_nova("v0.10", "dev")


def test_como_foi_instalado(tmp_path):
    assert vn.como_foi_instalado(congelado=False) == "dev"
    pasta = tmp_path / "SH-Analyzer"
    pasta.mkdir()
    exe = pasta / "sh-analyzer-gui.exe"
    assert vn.como_foi_instalado(congelado=True, plataforma="win32", executavel=exe) == "pasta"
    (pasta / vn.DESINSTALADOR_DO_INNO).write_bytes(b"")
    assert vn.como_foi_instalado(congelado=True, plataforma="win32", executavel=exe) == "windows"
    lista = tmp_path / "sh-analyzer.list"
    no_opt = vn.PASTA_DO_APT / "sh-analyzer-gui"
    assert vn.como_foi_instalado(congelado=True, plataforma="linux", executavel=no_opt, lista_do_dpkg=lista) == "pasta"
    lista.write_text("/opt/sh-analyzer\n")
    assert vn.como_foi_instalado(congelado=True, plataforma="linux", executavel=no_opt, lista_do_dpkg=lista) == "apt"
    assert (
        vn.como_foi_instalado(congelado=True, plataforma="linux", executavel=tmp_path / "x", lista_do_dpkg=lista)
        == "pasta"
    )


def test_a_loja_e_o_appimage(tmp_path):
    na_loja = tmp_path / "Program Files" / "windowsapps" / "SH-Analyzer_1.4.3.0_x64__abc" / "sh-analyzer-gui.exe"
    assert vn.como_foi_instalado(congelado=True, plataforma="win32", executavel=na_loja) == "loja"
    arquivo = tmp_path / "SH-Analyzer.AppImage"

    def modo() -> str:
        dentro = tmp_path / "montagem" / "sh-analyzer-gui"
        return vn.como_foi_instalado(congelado=True, plataforma="linux", executavel=dentro, appimage=str(arquivo))

    assert modo() == "pasta"  # o arquivo sumiu
    arquivo.write_bytes(b"antigo")
    assert modo() == "appimage"
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        tmp_path.chmod(0o500)  # numa pasta em que o usuário não escreve, a versão nova vem de quem a pôs lá
        try:
            assert modo() == "pasta"
        finally:
            tmp_path.chmod(0o700)


def test_a_consulta(github):
    url = publicar(github)
    lancamento = vn.consultar("0.9.0", url)
    assert lancamento.versao == "0.10" and lancamento.notas == "As novidades."
    assert lancamento.instalador_do_windows.nome == "sh-analyzer-v0.10-windows-x64.exe"
    assert lancamento.somas.nome == "SHA256SUMS"
    assert github.pedidos[-1]["User-Agent"] == "SH-Analyzer/0.9.0"  # nada do usuário vai junto
    assert vn.consultar("0.10.0", url) is None  # já é a última
    assert vn.consultar("0.9.0", publicar(github, draft=True)) is None
    github.rotas["/api/latest"] = 500
    with pytest.raises(OSError):
        vn.consultar("0.9.0", url)


def test_o_download_conferido(github, tmp_path):
    lancamento = a_publicada(github)
    fracoes = []
    instalador = vn.baixar_instalador(lancamento, "0.9.0", fracoes.append, lambda: False, tmp_path)
    assert instalador.read_bytes() == INSTALADOR
    assert fracoes[-1] == 1.0 and fracoes == sorted(fracoes) and len(fracoes) > 2


def test_o_appimage_se_troca(github, tmp_path):
    lancamento = a_publicada(github)
    atual = tmp_path / lancamento.appimage.nome  # até com o nome do novo, o que está rodando só muda na troca
    atual.write_bytes(b"antigo")
    rodando = atual.open("rb")
    baixado = vn.baixar_instalador(lancamento, "0.9.0", lambda _f: None, lambda: False, tmp_path, "appimage")
    assert baixado.parent == tmp_path and baixado != atual and atual.read_bytes() == b"antigo"
    assert vn.trocar_o_appimage(baixado, atual) == atual
    assert atual.read_bytes() == APPIMAGE and os.access(atual, os.X_OK) and list(tmp_path.iterdir()) == [atual]
    with rodando:
        assert rodando.read() == b"antigo"  # o processo aberto continua com o arquivo dele
    github.rotas[f"/download/{lancamento.appimage.nome}"] = APPIMAGE[:-1]
    with pytest.raises(vn.ErroDeAtualizacao, match="não confere"):
        vn.baixar_instalador(lancamento, "0.9.0", lambda _f: None, lambda: False, tmp_path, "appimage")
    assert list(tmp_path.iterdir()) == [atual]  # nem um pedaço fica


@pytest.mark.skipif(sys.platform != "linux", reason="o AppImage é do Linux")
def test_o_appimage_novo_abre_sem_o_ambiente_do_antigo(tmp_path, monkeypatch):
    registro = tmp_path / "registro.txt"
    baixado, atual = tmp_path / ".novo", tmp_path / "SH.AppImage"
    baixado.write_text(f"#!/bin/sh\nenv > {registro}.parte && mv {registro}.parte {registro}\n")
    atual.write_text("antigo")
    for nome, valor in {
        "APPIMAGE": str(atual),
        "APPDIR": "/tmp/.mount_x",
        "LD_LIBRARY_PATH": "/tmp/.mount_x/_internal",
        "LD_LIBRARY_PATH_ORIG": "/opt/lib",
    }.items():
        monkeypatch.setenv(nome, valor)
    assert vn.iniciar_o_appimage(baixado, atual).wait(timeout=20) == 0
    ambiente = dict(linha.split("=", 1) for linha in registro.read_text().splitlines() if "=" in linha)
    assert "APPIMAGE" not in ambiente and "APPDIR" not in ambiente and "LD_LIBRARY_PATH_ORIG" not in ambiente
    assert ambiente["LD_LIBRARY_PATH"] == "/opt/lib" and ambiente["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_o_lancamento_guardado(github):
    lancamento = a_publicada(github)
    assert vn.lancamento_de_dict(json.loads(json.dumps(vn.lancamento_para_dict(lancamento)))) == lancamento
    antigo = vn.lancamento_para_dict(lancamento)
    del antigo["appimage"]  # o que a versão 1.4.2 guardou
    assert vn.lancamento_de_dict(antigo).appimage is None


def test_o_download_com_a_soma_errada_e_apagado(github, tmp_path):
    lancamento = a_publicada(github, soma="f" * 64)
    with pytest.raises(vn.ErroDeAtualizacao, match="não confere"):
        vn.baixar_instalador(lancamento, "0.9.0", lambda _f: None, lambda: False, tmp_path)
    assert not list(tmp_path.iterdir())


def test_o_download_cancelado(github, tmp_path):
    lancamento = a_publicada(github)
    with pytest.raises(InterruptedError):
        vn.baixar_instalador(lancamento, "0.9.0", lambda _f: None, lambda: True, tmp_path)
    assert not list(tmp_path.iterdir())


def test_sem_o_instalador_ou_sem_a_soma(github, tmp_path):
    lancamento = a_publicada(github)
    sem_somas = vn.Lancamento(lancamento.versao, lancamento.pagina, "", lancamento.instalador_do_windows, None)
    with pytest.raises(vn.ErroDeAtualizacao, match="página"):
        vn.baixar_instalador(sem_somas, "0.9.0", lambda _f: None, lambda: False, tmp_path)
    github.rotas["/download/SHA256SUMS"] = b"0" * 64 + b"  outro.exe\n"
    with pytest.raises(vn.ErroDeAtualizacao, match="não tem a soma"):
        vn.baixar_instalador(lancamento, "0.9.0", lambda _f: None, lambda: False, tmp_path)


def test_a_soma_esperada():
    soma = "a" * 64
    assert vn.soma_esperada(f"{soma}  x.exe\n{'b' * 64} *y.exe\n", "x.exe") == soma
    assert vn.soma_esperada(f"{'b' * 64} *y.exe\n", "y.exe") == "b" * 64
    assert vn.soma_esperada("lixo\n", "x.exe") is None


def test_o_instalador_calado_reabre_o_aplicativo():
    comando = vn.comando_do_instalador(Path("C:/t/sh.exe"))
    assert comando[1:] == ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS", "/REABRIR=1"]
    # O mesmo parâmetro que o instalador do Inno Setup lê para reabrir.
    iss = (Path(__file__).resolve().parents[2] / "empacotamento" / "sh-analyzer-gui.iss").read_text()
    assert "{param:REABRIR|0}" in iss


def test_uma_consulta_por_dia():
    assert vn.deve_consultar(None, 1000.0)
    assert not vn.deve_consultar(1000.0, 1000.0 + vn.INTERVALO_S - 1)
    assert vn.deve_consultar(1000.0, 1000.0 + vn.INTERVALO_S)
    assert vn.deve_consultar(5000.0, 1000.0)  # o relógio voltou
