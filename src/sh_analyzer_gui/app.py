"""O aplicativo: a ``QApplication`` com o nome, a versão e o ícone da marca, e a janela principal.

Depende de: ``janela``, ``tema``.
"""

from __future__ import annotations

import argparse
import gc
import logging
import sys
from importlib import metadata, resources
from pathlib import Path
from typing import cast

from PySide6.QtCore import QEvent, QLoggingCategory, QObject, QProcess, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from supraharmonicos.api import aquecer

from sh_analyzer_gui import atalho, idioma, preferencias
from sh_analyzer_gui.componentes import acessibilidade
from sh_analyzer_gui.configuracao import APLICATIVO, ORGANIZACAO
from sh_analyzer_gui.janela import JanelaPrincipal
from sh_analyzer_gui.registro import ligar_o_log
from sh_analyzer_gui.servicos import faxina, redefinir
from sh_analyzer_gui.servicos.erros import instalar_ganchos
from sh_analyzer_gui.tema.aplicar import aparencia
from sh_analyzer_gui.tema.fontes import fonte_da_interface, registrar_fontes

NOME = APLICATIVO

log = logging.getLogger(__name__)

# O ícone pequeno (traço grosso, sem grade) é desenhado para 16 a 32 px; o grande, de 48 px para cima
# (report/gerar_marca.py). As cópias em recursos/ são conferidas contra docs/images/ por tests/test_marca.py.
TAMANHOS_DO_ICONE = (("app-icon-small.svg", (16, 24, 32)), ("app-icon.svg", (48, 64, 128, 256)))


def versao() -> str:
    """A versão do pacote instalado (a do ``pyproject.toml``), ou ``"dev"`` fora de uma instalação."""
    try:
        return metadata.version("sh-analyzer")
    except metadata.PackageNotFoundError:
        return "dev"


def icone_do_aplicativo() -> QIcon:
    """O ícone da marca, desenhado dos SVGs no tamanho e na escala de cada pedido (nítido em qualquer escala da tela):
    o desenho pequeno até 32 px, e o grande dali em diante (``TAMANHOS_DO_ICONE``)."""
    from sh_analyzer_gui.tema.icones import MotorSvg

    pasta = resources.files("sh_analyzer_gui") / "recursos"
    (pequeno, lados_pequenos), (grande, lados_grandes) = TAMANHOS_DO_ICONE
    desenho_pequeno = (pasta / pequeno).read_bytes()
    desenho_grande = (pasta / grande).read_bytes()
    limite = max(lados_pequenos)

    def desenho(lado: int) -> bytes:
        return desenho_pequeno if lado <= limite else desenho_grande

    return QIcon(MotorSvg({(QIcon.Mode.Normal, QIcon.State.Off): desenho}, tamanhos=lados_pequenos + lados_grandes))


def criar_aplicacao(argv: list[str] | None = None, tema: str = "sistema") -> QApplication:
    """A ``QApplication`` com o nome, a organização, a versão, o ícone, as fontes e o tema (``"sistema"``,
    ``"escuro"`` ou ``"claro"``). Reaproveita a que já existir (o Qt só admite uma por processo; nos testes, a do
    pytest-qt)."""
    if QApplication.instance() is None:
        preferencias.aplicar_escala_salva()  # o Qt só lê a escala antes de criar a aplicação
    app = cast("QApplication | None", QApplication.instance()) or QApplication(sys.argv if argv is None else argv)
    app.setApplicationName(NOME)
    app.setOrganizationName(ORGANIZACAO)
    app.setApplicationVersion(versao())
    app.setWindowIcon(icone_do_aplicativo())
    # O app_id da janela no Wayland: é por ele que o painel acha o .desktop e o ícone (atalho.py). Antes das janelas.
    app.setDesktopFileName(atalho.ID_DO_APLICATIVO)
    idioma.instalar(app)  # antes de qualquer janela: os textos passam pelo tradutor ao nascer
    registrar_fontes()
    app.setFont(fonte_da_interface())
    aparencia(app).aplicar(tema)
    ligar_coleta_na_thread_da_interface(app)
    acessibilidade.instalar(app)  # os botões só com ícone com o nome da dica
    return app


def ligar_coleta_na_thread_da_interface(app: QApplication) -> None:
    """A coleta de lixo do Python só na thread da interface, num temporizador do Qt (o ``GarbageCollector`` do
    PyQtGraph: a automática desligada, a mesma regra de gerações). A automática roda em qualquer thread: numa tarefa
    em segundo plano, ela apagava widgets de uma janela fechada fora da thread da interface, e o processo caía (um
    segmentation fault na CI da interface, em 14/11/2026). Uma vez por aplicação."""
    if getattr(app, "_coletor_de_lixo", None) is None:
        from pyqtgraph.util.garbage_collector import GarbageCollector

        app._coletor_de_lixo = GarbageCollector(interval=1.0)  # pyright: ignore[reportAttributeAccessIssue]  # vive com ela


OPCAO_SAIR_AO_ABRIR = "--sair-ao-abrir"


def ler_opcoes(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    """As opções do aplicativo; o que sobra (as do Qt, como ``-platform offscreen``) segue para a ``QApplication``.

    O projeto a abrir (``PROJETO.shproj``, o que o sistema passa num duplo clique) é tirado antes do ``argparse``:
    como argumento posicional, ele engoliria o valor de uma opção do Qt (o ``offscreen`` de ``-platform``)."""
    projetos = [a for a in argv[1:] if a.lower().endswith(".shproj")]
    resto_bruto = [a for a in argv[1:] if a not in projetos]
    p = argparse.ArgumentParser(
        prog="sh-analyzer-gui",
        usage="%(prog)s [opções] [PROJETO.shproj]",
        description="A interface gráfica do SH-Analyzer.",
    )
    p.add_argument(
        "--tema",
        choices=("sistema", "escuro", "claro"),
        help="o tema da interface (padrão: o último escolhido, ou o do sistema)",
    )
    p.add_argument("--versao", action="store_true", help="mostra a versão e sai")
    p.add_argument(
        OPCAO_SAIR_AO_ABRIR,
        action="store_true",
        help="abre a janela, pinta o primeiro quadro e sai (o teste de partida do instalador)",
    )
    p.add_argument(
        "--instalar-atalho",
        action="store_true",
        help="Linux: põe o atalho (.desktop) e o ícone em ~/.local/share, para o ícone aparecer na barra "
        "de aplicativos e no menu, e sai",
    )
    p.add_argument("--remover-atalho", action="store_true", help="Linux: tira o atalho e o ícone, e sai")
    opcoes, resto = p.parse_known_args(resto_bruto)
    opcoes.arquivo = Path(projetos[0]) if projetos else None
    return opcoes, argv[:1] + resto


CATEGORIAS_SILENCIADAS = ("qt.qpa.wayland.textinput",)
"""Avisos do Qt que não dizem nada sobre o aplicativo. No Wayland, o plugin de entrada de texto do Qt escreve "Trying to
disable ... but ... is focused" a cada troca de foco entre superfícies (a janela, os menus, as dicas, a paleta) e
enchia o terminal. A variável ``QT_LOGGING_RULES`` ainda os liga de volta (ela tem precedência)."""


def silenciar_avisos_do_qt() -> None:
    QLoggingCategory.setFilterRules("\n".join(f"{c}=false" for c in CATEGORIAS_SILENCIADAS))


def _atalho(remover: bool) -> int:
    """``--instalar-atalho`` e ``--remover-atalho``, sem abrir janela."""
    if not sys.platform.startswith("linux"):
        sys.stderr.write("O atalho .desktop é do Linux; no Windows, o instalador cria o atalho.\n")
        return 1
    if remover:
        apagados = atalho.remover()
        sys.stdout.write("".join(f"apagado: {c}\n" for c in apagados) or "não havia atalho instalado\n")
        return 0
    if (do_sistema := atalho.do_sistema()) is not None:
        sys.stdout.write(f"O SH-Analyzer instalado pelo sistema já tem o atalho ({do_sistema}); nada a fazer.\n")
        return 0
    desktop, icone = atalho.instalar()
    sys.stdout.write(
        f"atalho: {desktop}\nícone: {icone}\nFeche e abra o SH-Analyzer de novo para o ícone aparecer na barra.\n"
    )
    return 0


class AbrirPeloSistema(QObject):
    """O projeto que o sistema manda abrir com o aplicativo já aberto ou abrindo: no macOS, o duplo clique num
    ``.shproj`` (e o arrastado ao ícone no Dock) chega como um ``QFileOpenEvent``, e não no ``argv``. Um projeto abre
    no lugar do de agora (``controle.abrir``, que pergunta das mudanças); uma captura entra no projeto."""

    def __init__(self, janela, parent: QObject | None = None):
        super().__init__(parent)
        self.janela = janela

    def eventFilter(self, objeto, evento) -> bool:
        if evento.type() != QEvent.Type.FileOpen:
            return False
        caminho = Path(evento.file())
        if not caminho.name:
            return False
        if caminho.suffix.lower() == ".shproj":
            QTimer.singleShot(0, lambda: self.janela.controle.abrir(caminho))
        else:
            QTimer.singleShot(0, lambda: self.janela.controle.abrir_capturas([caminho]))
        return True


def _ouvir_o_sistema(janela, app: QApplication) -> AbrirPeloSistema:
    """O :class:`AbrirPeloSistema` da janela, filho da aplicação (vive com ela). Só no macOS ele filtra os eventos: é o
    único que manda esse, e nos outros cada evento do aplicativo passaria pelo Python para nada."""
    filtro = AbrirPeloSistema(janela, app)
    if sys.platform == "darwin":
        app.installEventFilter(filtro)
    return filtro


def _em_segundo_plano(janela: JanelaPrincipal, *, com_o_scipy: bool) -> None:
    """O que se faz com a janela já aberta: o SciPy (``com_o_scipy``: sem a tela de carregamento, que já o traz), a limpeza
    dos caches de outra versão e o Matplotlib, em partes, com o programa parado."""
    if com_o_scipy:
        # A primeira medida o importaria (~1,5 s, com o GIL preso, travando a tela aos pedaços): importado agora, enquanto
        # a janela recém-aberta está parada.
        janela.tarefas.iniciar("Aquecer", lambda _progresso, _cancelado: aquecer(), mostrar=False)
    faxina.na_partida(janela.tarefas)
    janela.preparar_as_figuras()


def main(argv: list[str] | None = None, *, carregamento=None) -> int:
    """Abre a interface e devolve o código de saída do laço de eventos. Com ``carregamento`` (a tela de carregamento
    que o ``inicio`` lançou), a janela só aparece pronta: as áreas montadas e o SciPy importado antes dela, e a tela
    fecha depois do primeiro quadro (``tela_de_carregamento``). Sem ela, como antes: a janela na hora, e o resto
    montado já com ela na tela."""
    opcoes, argv_qt = ler_opcoes(list(sys.argv if argv is None else argv))
    if opcoes.versao:
        sys.stdout.write(f"{NOME} {versao()}\n")
        return 0
    if opcoes.instalar_atalho or opcoes.remover_atalho:
        return _atalho(remover=opcoes.remover_atalho)
    silenciar_avisos_do_qt()
    registro = ligar_o_log()
    app = criar_aplicacao(argv_qt, tema=opcoes.tema or preferencias.tema_salvo())
    # Daqui em diante, um erro inesperado (num slot, num evento, noutra thread) vai para o log e para o diálogo, e o
    # aplicativo segue (servicos/erros.py).
    instalar_ganchos()
    preferencias.aplicar_na_partida(app)
    janela = JanelaPrincipal()
    filtro = _ouvir_o_sistema(janela, app)
    if carregamento is not None:
        janela.montar_antes_de_abrir()
        if not opcoes.sair_ao_abrir:
            # O SciPy (~2,5 s), depois das áreas e não junto: as duas importações disputavam o GIL, e a janela
            # aparecia ~1 s mais tarde (medido em 03/12/2026). Com ele pronto, a primeira medida não trava.
            aquecer()
    janela.show()
    if carregamento is not None:
        app.processEvents()  # o primeiro quadro da janela, e então a tela esmaece por cima dela
        QTimer.singleShot(100, carregamento.terminar)
    if opcoes.sair_ao_abrir:
        QTimer.singleShot(0, app.quit)
    elif opcoes.arquivo is not None:
        QTimer.singleShot(0, lambda: janela.controle.abrir(opcoes.arquivo))
    else:
        QTimer.singleShot(0, janela.controle.na_partida)
    if not opcoes.sair_ao_abrir:
        _em_segundo_plano(janela, com_o_scipy=carregamento is None)
    codigo = app.exec()
    log.info("o aplicativo fechou (código %d); o log está em %s", codigo, registro.caminho)
    if redefinir.pedido() is not None:
        # A restauração ou a limpeza das Configurações, com a janela fechada (ela grava a disposição ao fechar) e
        # solta (os arquivos do cache abertos por ela não se apagariam no Windows).
        app.removeEventFilter(filtro)
        del janela, filtro
        gc.collect()
        comando = preferencias.comando_para_reabrir()
        redefinir.executar_o_pedido(lambda: QProcess.startDetached(comando[0], comando[1:]))
    return codigo
