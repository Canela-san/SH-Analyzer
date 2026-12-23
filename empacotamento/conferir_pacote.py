"""Confere o aplicativo empacotado por dentro (F7.12 em docs/history/gui-progress.md, 4h): roda **no executável do pacote**,
fazendo de Python (``sh_placa.como_python``), e não no Python de quem construiu:

    SHAN_COMO_PYTHON=1 PASTA/dist/sh-analyzer-gui/sh-analyzer-gui empacotamento/conferir_pacote.py

(o ``construir.sh`` faz isso depois de cada construção, e a CI dos instaladores também). Confere o que só falha no
pacote: um módulo que o PyInstaller não achou (todos são importados), os dados que vão junto (o guia, as sondas, o
firmware com a versão e o agente), o agente rodado pelo executável, a captura de exemplo aberta e medida pelo motor e
pelas contas da interface, a figura e os dados exportados em cada formato, o PDF e as imagens pelo Qt, o cofre de
senhas do sistema, a tela de carregamento no processo dela e, fora do Windows, uma conferência de um bloco na placa simulada, pelo SSH (o ``ler_adc`` simulado e o ``sudo`` dela rodando
pelo executável). Sai com 0 se tudo passou; senão, com 1 e o que falhou.
"""

from __future__ import annotations

import asyncio
import importlib
import io
import os
import pkgutil
import sys
import tempfile
import time
import traceback
from functools import cmp_to_key
from pathlib import Path

PACOTES = ("sh_analyzer_gui", "sh_placa", "supraharmonicos")
SECOES_DO_GUIA = ("primeiros-passos", "espectro", "qualidade", "transferencia", "instrumento", "aquisicao")


def conferir_modulos() -> str:
    """Todos os módulos dos três pacotes importam (o PyInstaller acha os imports do topo; os de dentro das funções,
    nem sempre)."""
    falhas, total = [], 0
    for nome in PACOTES:
        pacote = importlib.import_module(nome)
        for info in pkgutil.walk_packages(pacote.__path__, nome + "."):
            if ".prototipos" in info.name or info.name.endswith(".__main__"):
                continue  # as bancadas de quem desenvolve; o __main__ abriria a janela
            total += 1
            try:
                importlib.import_module(info.name)
            except Exception as e:  # noqa: BLE001 (a lista do que falhou é o resultado)
                falhas.append(f"{info.name}: {type(e).__name__}: {e}")
    if falhas:
        raise AssertionError("módulos que não importam:\n  " + "\n  ".join(falhas))
    return f"{total} módulos"


def conferir_bibliotecas() -> str:
    """As bibliotecas da placa (a parte ``placa``) estão no pacote: a mesma conferência que a janela faz na partida
    (``servicos/dependencias.py``), que num pacote sem elas avisaria o usuário de que a Aquisição não conecta."""
    from sh_analyzer_gui.servicos.dependencias import faltando, opcionais

    faltas = faltando()
    if faltas:
        raise AssertionError("faltam no pacote: " + ", ".join(d.pacote for d in faltas))
    return ", ".join(d.pacote for d in opcionais())


def conferir_dados() -> str:
    from sh_analyzer_gui import ajuda
    from sh_placa import agente, atualizacao, versao
    from supraharmonicos import api

    secoes = {s.id for s in ajuda.ler_guia()}
    faltam = [s for s in SECOES_DO_GUIA if s not in secoes]
    assert not faltam, f"o guia ({ajuda.caminho_do_guia()}) sem as seções {faltam}"
    from sh_analyzer_gui.dados import pacote
    from sh_analyzer_gui.servicos import extensoes

    for arquivo in (pacote.SCRIPT, extensoes.EXEMPLO):  # .py que são dados: faltaram nos instaladores até a v1.4.2
        assert arquivo.is_file(), f"sem o {arquivo.name} em {arquivo.parent}"
    sondas = sorted(p.name for p in Path(api.PASTA_DAS_SONDAS_PADRAO).glob("*.json"))
    assert "cadeia_tensao.json" in sondas, f"sem as sondas em {api.PASTA_DAS_SONDAS_PADRAO}: {sondas}"
    api.carregar_perfil_sonda(Path(api.PASTA_DAS_SONDAS_PADRAO) / "cadeia_tensao.json")
    fw = atualizacao.firmware_do_aplicativo()
    assert fw is not None and fw.origem == "pacote", f"o firmware do pacote não foi achado: {fw}"
    nomes = {a.caminho: a for a in fw.arquivos}
    for nome in ("ler_adc.c", "modulos/captura.c", "pru_main.c", "Makefile", "coletar.sh", "agente/shan_agente.py"):
        assert nome in nomes, f"o firmware do pacote sem o {nome}"
    assert nomes["coletar.sh"].executavel, "o coletar.sh do pacote sem a marca de executável"
    assert versao.firmware_do_aplicativo(None) == fw.versao
    assert agente.AGENTE.is_file(), f"sem o agente em {agente.AGENTE}"
    import matplotlib

    assert "sh-analyzer" in Path(matplotlib.get_cachedir()).parts, (  # e não a temporária do gancho do PyInstaller
        f"o cache do Matplotlib numa pasta temporária: {matplotlib.get_cachedir()}"
    )
    from matplotlib import font_manager

    dele = Path(matplotlib.get_data_path())
    de_fora = [f.fname for f in font_manager.fontManager.ttflist if not Path(f.fname).is_relative_to(dele)]
    assert not de_fora, f"o Matplotlib varreu as fontes do sistema em vez de ler a lista do pacote: {de_fora[:3]}"
    return f"{len(secoes)} seções do guia, {len(sondas)} sondas, o firmware {fw.versao} ({len(fw.arquivos)} arquivos)"


def conferir_agente() -> str:
    from sh_placa.agente import ClienteDoAgente, TransporteLocal

    with tempfile.TemporaryDirectory() as pasta:
        resposta = asyncio.run(ClienteDoAgente(TransporteLocal(Path(pasta), Path(pasta) / "firmware")).chamar("versao"))
    assert "protocolo" in resposta, resposta
    return f"o agente local respondeu (protocolo {resposta['protocolo']})"


def conferir_exemplo() -> str:
    """A captura de exemplo dos primeiros passos (a placa simulada grava), aberta e medida pelo motor (a f1, o
    espectro) e pelas contas da interface (a transferência entre a corrente e a tensão)."""
    from sh_analyzer_gui.componentes.primeiros_passos import gerar_exemplo
    from sh_analyzer_gui.dados import qualidade
    from supraharmonicos import api

    with tempfile.TemporaryDirectory() as pasta:
        captura = api.abrir_captura(gerar_exemplo(Path(pasta)))
        integridade = api.conferir_integridade(captura)
        tensao, corrente = api.sinal_do_canal(captura, 1), api.sinal_do_canal(captura, 0)
        taxa = captura.canal(1).taxa_hz
        medidas = api.medir_sinal(tensao, taxa)
        espectro = api.espectro(tensao, taxa)
        transferencia = qualidade.transferencia(corrente, tensao, taxa, 100.0)
        del captura  # o memmap, antes de a pasta sumir (no Windows, ele a prende)
    assert medidas.f1_hz is not None and abs(medidas.f1_hz - 60.0) < 0.05, f"a f1 do exemplo: {medidas.f1_hz}"
    assert len(espectro.freqs_hz) > 400 and len(transferencia.frequencias) > 900
    return (
        f"o exemplo: {len(tensao)} amostras a {taxa:g} Hz, {integridade}, f1 = {medidas.f1_hz:.3f} Hz, "
        f"{medidas.rms:.1f} V rms"
    )


def conferir_exportacoes() -> str:
    """A figura em cada formato das Figuras e os dados em cada formato da exportação, pelo código do aplicativo. O
    Matplotlib carrega o backend de cada formato pelo nome, na hora de gravar, e o PyInstaller só junta os que vê: no
    pacote da v1.1.0, o SVG, o PDF, o EPS e o PGF não saíam (``ModuleNotFoundError: matplotlib.backends.backend_svg``).
    O PGF pede um LaTeX para medir o texto: sem ele, só o backend."""
    import numpy as np
    from matplotlib.backend_bases import get_registered_canvas_class
    from sh_analyzer_gui.dados import desenho_da_figura as dd
    from sh_analyzer_gui.dados import exportar_dados as ed
    from sh_analyzer_gui.dados import exportar_figura as ef
    from sh_analyzer_gui.dados.figura import Figura, Painel
    from sh_analyzer_gui.dados.piramide import construir
    from sh_analyzer_gui.dados.projeto import TracoSalvo, VistaSalva
    from sh_analyzer_gui.dados.receita import ReceitaDoTraco

    taxa = 200_000.0
    sinal = (3000 * np.sin(2 * np.pi * 60 * np.arange(40_000) / taxa)).astype(np.int16)
    piramide = construir(sinal)[0]

    class Dados:  # o que a área Figuras dá ao desenho (dd.DadosDaFigura)
        def tempo(self, vista, receita):
            return dd.SerieDoTempo(piramide, sinal, taxa, receita.nome, "#1f77b4", "V", escala=0.1)

        def espectros(self, vista):
            return []

        def janela(self, vista):
            return None

    vistas = {"v": VistaSalva("v", "Tensão", "tempo", (TracoSalvo("t0", ReceitaDoTraco("f1", 0, "V_A", 0)),), {})}
    figura = Figura("f", "Conferência", "ieee_1", paineis=(Painel("a", 0, 0, vista="v"),))
    figuras, dados = [], []
    with tempfile.TemporaryDirectory() as pasta:
        for formato in ef.FORMATOS.values():
            if formato.id == "pgf" and ef.sistema_do_latex() is None:
                get_registered_canvas_class("pgf")
                figuras.append("pgf (só o backend: sem o LaTeX)")
                continue
            destino = Path(pasta) / f"figura{formato.extensao}"
            ef.exportar(figura, vistas, Dados(), destino, ef.OpcoesDeExportacao(formato.id), aplicativo="conferência")
            assert destino.stat().st_size > 0, formato.id
            figuras.append(formato.id)
        for formato in ("pdf", "svg", "eps"):  # o "copiar" e o arrastar: para a memória, e não para um arquivo
            memoria = io.BytesIO()
            ef.exportar(figura, vistas, Dados(), memoria, ef.OpcoesDeExportacao(formato), aplicativo="conferência")
            assert memoria.getvalue(), f"{formato} na memória"
        coluna = ed.ColunaDeDados("V_A", sinal, taxa, escala=0.1, unidade="V", grandeza="tensão", fonte="f1")
        trecho = ed.recortar([coluna])
        for formato in (ed.FORMATOS[f] for f in ed.formatos()):  # os do diálogo: sem o Parquet, opcional
            saidas = ed.exportar(
                trecho,
                Path(pasta) / f"dados-{formato.id}{formato.extensao}",
                ed.OpcoesDosDados(formato.id),
                proveniencia={"aplicativo": "conferência"},
            )
            assert saidas and all(Path(c).stat().st_size > 0 for c in saidas), formato.id
            dados.append(formato.id)
    return f"a figura em {', '.join(figuras)}; os dados em {', '.join(dados)}"


def conferir_qt() -> str:
    """O que o Qt faz sozinho, com os plugins dele: o PDF do relatório e do caderno (o ``QPdfWriter``) e as imagens
    que o caderno lê (o PNG, o JPEG e o TIFF; os dois últimos são plugins do Qt)."""
    from PySide6.QtCore import QBuffer, QByteArray, QCollator, QIODevice, QLocale, QUrl
    from PySide6.QtGui import QGuiApplication, QImage, QImageReader, QPdfWriter, QTextDocument

    app = QGuiApplication.instance() or QGuiApplication([])
    lidos = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
    faltam = {"png", "jpg", "jpeg", "tif", "tiff", "svg"} - lidos
    assert not faltam, f"o Qt não lê {sorted(faltam)}"
    imagem = QImage(64, 32, QImage.Format.Format_RGB32)
    imagem.fill(0x3366CC)
    for formato in ("PNG", "JPG", "TIFF"):
        bruto = QByteArray()
        buffer = QBuffer(bruto)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        assert imagem.save(buffer, formato), f"o Qt não grava {formato}"
        assert not QImage.fromData(bruto).isNull(), f"o Qt não relê {formato}"
    with tempfile.TemporaryDirectory() as pasta:
        caminho = Path(pasta) / "relatorio.pdf"
        documento = QTextDocument()
        documento.addResource(QTextDocument.ResourceType.ImageResource, QUrl("figura-1.png"), imagem)
        documento.setHtml("<h1>Conferência</h1><p>O relatório em PDF.</p><img src='figura-1.png'>")
        escritor = QPdfWriter(str(caminho))
        documento.print_(escritor)
        del escritor  # fecha o arquivo
        assert caminho.read_bytes()[:5] == b"%PDF-", "o PDF do Qt"
    # A ordenação vem do ICU, que no Linux vai só com as nossas línguas (enxugar.py).
    ordem = QCollator(QLocale("pt_BR"))
    ordem.setNumericMode(True)
    nomes = ["c10", "bola", "ábaco", "c2", "abacate"]
    assert sorted(nomes, key=cmp_to_key(ordem.compare)) == ["abacate", "ábaco", "bola", "c2", "c10"], "a ordem do Qt"
    assert QLocale("pt_BR").toUpper("ação") == "AÇÃO", "as maiúsculas do Qt"
    del app
    return f"o PDF pelo Qt e as imagens ({', '.join(sorted(lidos & {'png', 'jpg', 'tif', 'svg'}))})"


def conferir_cofre() -> str:
    """O cofre de senhas do sistema, onde o aplicativo guarda a senha da placa (``sh_placa.chaves``, pelo keyring): o
    keyring acha os backends pelos entry points, e o pacote precisa levar o do sistema e o que ele usa (no Windows, o
    ``win32ctypes``). No Windows, uma senha de teste é gravada, lida e apagada no Gerenciador de Credenciais; no macOS,
    confere que o Chaveiro vale; no Linux, os módulos do Secret Service (o chaveiro do GNOME e do KDE: a CI não tem a
    sessão do D-Bus para usá-lo)."""
    from keyring.backend import get_all_keyring

    achados = sorted(type(k).__module__.rsplit(".", 1)[-1] for k in get_all_keyring())
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        assert WinVaultKeyring.priority > 0
        cofre, servico, conta = WinVaultKeyring(), "SH-Analyzer (conferência do pacote)", "teste"
        cofre.set_password(servico, conta, "senha de teste")
        try:
            assert cofre.get_password(servico, conta) == "senha de teste"
        finally:
            cofre.delete_password(servico, conta)
        return f"o Gerenciador de Credenciais do Windows: gravada, lida e apagada ({', '.join(achados)})"
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring

        assert Keyring.priority > 0
        return f"o Chaveiro do macOS ({', '.join(achados)})"
    import jeepney  # noqa: F401
    import secretstorage  # noqa: F401
    from keyring.backends import SecretService  # noqa: F401

    return f"os módulos do Secret Service ({', '.join(achados)})"


def conferir_tela_de_carregamento() -> str:
    """A tela de carregamento no processo à parte, como a partida a lança (o próprio executável com a opção dela):
    ela anima (os quadros que pintou, por segundo) e sai com o "fim" na entrada."""
    import subprocess

    from sh_analyzer_gui import tela_de_carregamento as tc

    ambiente = {k: v for k, v in os.environ.items() if k != "SHAN_COMO_PYTHON"}
    ambiente[tc.VARIAVEL_DO_RELATORIO] = "1"
    with tempfile.TemporaryDirectory() as pasta:
        ambiente["SH_ANALYZER_CONFIG"] = pasta
        processo = subprocess.Popen(
            tc.comando("ciclo", "conferência"),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=ambiente,
        )
        time.sleep(2.0)
        processo.stdin.write(b"fim\n")
        processo.stdin.flush()
        _, erros = processo.communicate(timeout=60)
    texto = erros.decode("utf-8", errors="replace")
    assert processo.returncode == 0, (processo.returncode, texto[-2000:])
    relatorio = dict(par.split("=", 1) for par in texto.split() if par.startswith(("quadros=", "segundos=")))
    quadros, segundos = int(relatorio["quadros"]), float(relatorio["segundos"])
    assert quadros / segundos > 10, relatorio
    return f"o processo à parte: {quadros} quadros em {segundos:.1f} s ({quadros / segundos:.0f} por segundo), e saiu"


def conferir_placa_simulada() -> str:
    from sh_placa.conexao import ConexaoSSH
    from sh_placa.conferencia import conferir
    from sh_placa.pedido import Canal, PedidoDeCaptura
    from sh_placa.registro import RegistroDeAtividade
    from sh_placa.servidor_do_simulador import ServidorDoSimulador

    async def cenario(pasta: Path):
        async with ServidorDoSimulador(pasta / "placa", vazao_bytes_s=None) as placa:
            chave, hosts = placa.acesso()
            async with ConexaoSSH(
                placa.destino, chave=chave, hosts=hosts, registro=RegistroDeAtividade(), senha=placa.senha_do_sudo
            ) as c:
                pedido = PedidoDeCaptura((Canal(1, faixa_v=10.24),), 400_000, duracao_s=60.0)
                return await conferir(c, pedido, pasta / "conferencias", senha_do_sudo=placa.senha_do_sudo)

    with tempfile.TemporaryDirectory() as pasta:
        feita = asyncio.run(cenario(Path(pasta)))
    assert feita.recebida.codigo == 0 and feita.conferencia.integra, (feita.recebida.codigo, feita.recebida.texto)
    canal = feita.conferencia.canais[0]
    return f"um bloco da placa simulada pelo SSH: o canal {canal.canal}, {canal.amostras} amostras, íntegro"


def _dizer(texto: str) -> None:
    sys.stdout.write(texto + "\n")
    sys.stdout.flush()


def main() -> int:
    if not getattr(sys, "frozen", False):
        sys.stderr.write("rode no executável do pacote, com SHAN_COMO_PYTHON=1 (ver o começo deste arquivo)\n")
        return 2
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    conferencias = [
        conferir_modulos,
        conferir_bibliotecas,
        conferir_dados,
        conferir_agente,
        conferir_exemplo,
        conferir_exportacoes,
        conferir_qt,
        conferir_cofre,
        conferir_tela_de_carregamento,
    ]
    if sys.platform != "win32":
        conferencias.append(conferir_placa_simulada)
    falhas = 0
    for conferencia in conferencias:
        inicio = time.perf_counter()
        try:
            resultado = conferencia()
        except Exception:  # noqa: BLE001
            falhas += 1
            _dizer(f"✗ {conferencia.__name__}\n{traceback.format_exc()}")
        else:
            _dizer(f"✓ {conferencia.__name__}: {resultado} ({time.perf_counter() - inicio:.1f} s)")
    _dizer("o pacote confere" if not falhas else f"{falhas} conferência(s) falharam")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
