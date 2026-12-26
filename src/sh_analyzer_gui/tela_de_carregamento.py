"""A tela de carregamento (o pedido de 03/12/2026): uma animação enquanto o aplicativo termina de carregar, e a janela
abre já pronta, com tudo funcionando. Sem barra de progresso nem estimativa de tempo: só a marca, a versão e o desenho.

**Os estilos** (:data:`ESTILOS`, escolhidos nas Configurações, em Aparência, numa grade de miniaturas) são os desenhos de
``desenhos_da_tela.py`` (o espectro é o padrão, desde a v1.1.3) e mais dois:

* **Aleatória**: um dos marcados na grade, sorteado a cada partida (e a cada "Ver");
* **Nenhuma**: sem a tela (a janela aparece na hora, e termina de carregar já na tela, como antes da v1.1.2).

As cores são as do tema escolhido (o claro, o escuro, o acento e o alto contraste); com o movimento reduzido (o das
Configurações, ou o do sistema), o desenho fica parado e a tela aparece e some sem esmaecer.

**Num processo à parte:** montar a janela e as áreas é trabalho da thread da interface (o Qt só cria widgets nela), e
uma animação no mesmo processo pararia a cada pedaço dele (até 1,5 s, medidos em 03/12/2026). A tela roda noutro
processo, o mesmo executável com :data:`OPCAO` (:mod:`inicio` a lança antes de importar o resto), e o aplicativo a
fecha pela entrada padrão quando a janela fica pronta (:class:`Carregamento`). Se o aplicativo cai, a entrada fecha, e
a tela some junto; e ela nunca passa de :data:`MAXIMO_S`.

Leve de propósito: só o PySide6, a configuração e os tokens do tema (nada do motor nem do PyQtGraph).
"""

from __future__ import annotations

import os
import random
import subprocess
import sys
import threading
from pathlib import Path
from typing import cast

from PySide6.QtCore import QCoreApplication, QElapsedTimer, QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QCursor,
    QGuiApplication,
    QPainter,
)
from PySide6.QtWidgets import QApplication, QWidget

from .configuracao import ler_lista, ler_texto
from .desenhos_da_tela import DESENHOS, INSTANTES, SOMBRA, pintar, suave
from .tema.tokens import Tema

OPCAO = "--tela-de-carregamento"
"""A opção do executável que roda só a tela (o processo à parte)."""
CHAVE = "aparencia/tela_de_carregamento"
CHAVE_DO_SORTEIO = "aparencia/telas_do_sorteio"
"""Os desenhos marcados para a "Aleatória" (sem nenhum gravado, todos)."""
ESTILOS = (*DESENHOS, "aleatoria", "nenhuma")
PADRAO = "espectro"


def N_(texto: str) -> str:
    """Marca um nome para a tradução (a varredura do ``idioma`` o acha; quem mostra o passa pelo ``tr``)."""
    return texto


NOMES = {
    "espectro": N_("Espectro"),
    "ciclo": N_("Ciclo"),
    "lissajous": "Lissajous",
    "fasores": N_("Fasores"),
    "cascata": N_("Cascata"),
    "relevo": N_("Relevo"),
    "pwm": "PWM",
    "trifasica": N_("Trifásica"),
    "fosforo": N_("Fósforo"),
    "harmonicos": N_("Harmônicos"),
    "trilhas": N_("Trilhas"),
    "aleatoria": N_("Aleatória"),
    "nenhuma": N_("Nenhuma"),
}
VARIAVEL_PARA_DESLIGAR = "SH_ANALYZER_SEM_TELA_DE_CARREGAMENTO"
"""Com ela no ambiente, a partida não lança a tela (quem roda o aplicativo por script, ou depura a partida)."""
MAXIMO_S = 90.0
"""A tela some sozinha depois disso, mesmo sem o aviso do aplicativo."""
VARIAVEL_DO_RELATORIO = "SH_ANALYZER_TELA_RELATORIO"
"""Com ela, o processo da tela escreve na saída de erros quantos quadros pintou e em quanto tempo (a conferência do
pacote e os testes: a animação andou enquanto o aplicativo carregava)."""

SO_DO_APLICATIVO = ("SHAN_COMO_PYTHON", "XDG_ACTIVATION_TOKEN", "DESKTOP_STARTUP_ID")
"""As variáveis do ambiente que o processo da tela não herda."""

LARGURA, ALTURA = 520, 320  # o cartão, em pixels lógicos
QUADRO_MS = 16  # ~60 quadros por segundo
ENTRADA_S = 0.35  # o esmaecer da entrada
SAIDA_S = 0.28  # e o da saída


def estilo_salvo() -> str:
    """O estilo gravado nas Configurações (:data:`PADRAO` sem um válido)."""
    estilo = ler_texto(CHAVE, PADRAO)
    return estilo if estilo in ESTILOS else PADRAO


def do_sorteio() -> tuple[str, ...]:
    """Os desenhos que entram no sorteio da "aleatoria"."""
    marcados = ler_lista(CHAVE_DO_SORTEIO)
    return tuple(d for d in DESENHOS if d in marcados) or tuple(DESENHOS)


def sortear(estilo: str) -> str:
    """O desenho de ``estilo``: o da "aleatoria" é um dos marcados, sorteado (nunca a "nenhuma")."""
    return random.choice(do_sorteio()) if estilo == "aleatoria" else estilo


class TelaDeCarregamento(QWidget):
    """A janela da tela: sem moldura, com o fundo transparente em volta do cartão arredondado. :meth:`mostrar` a
    centraliza e começa a animação; :meth:`terminar` esmaece e fecha (``terminou``). ``previa``: a das Configurações,
    que um clique fecha."""

    terminou = Signal()

    def __init__(
        self,
        estilo: str,
        tema: Tema,
        versao: str = "",
        *,
        parado: bool = False,
        previa: bool = False,
        parent: QWidget | None = None,
    ):
        # Sem o foco: o compositor não a marca como a janela ativa (o contorno colorido que o COSMIC e outros desenham
        # em volta da janela inteira, a margem da sombra junto). A prévia é uma dica presa à janela das Configurações
        # (no Wayland, um popup dela, que não é uma janela à parte); no X11, nenhuma das duas passa pelo gerenciador.
        tipo = Qt.WindowType.ToolTip if previa else Qt.WindowType.SplashScreen
        flags = tipo | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus
        if QGuiApplication.platformName() == "xcb":
            flags |= Qt.WindowType.X11BypassWindowManagerHint
        super().__init__(parent, flags)
        self.setObjectName("tela_de_carregamento")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, previa)
        self.setAccessibleName("SH-Analyzer")
        self.estilo = estilo if estilo in DESENHOS else PADRAO
        self.tema, self.versao, self.parado, self.previa = tema, versao, parado, previa
        self.setFixedSize(LARGURA + 2 * SOMBRA, ALTURA + 2 * SOMBRA)
        self._relogio = QElapsedTimer()
        self._saindo_desde: float | None = None
        self._quadros = QTimer(self)
        self._quadros.setTimerType(Qt.TimerType.PreciseTimer)
        self._quadros.setInterval(QUADRO_MS)
        self._quadros.timeout.connect(self._quadro)
        self.quadros_pintados = 0

    @property
    def tempo(self) -> float:
        return self._relogio.elapsed() / 1000.0 if self._relogio.isValid() else 0.0

    def mostrar(self, sobre: QRectF | None = None) -> None:
        """Centraliza (no retângulo ``sobre``, no monitor do mouse, ou no principal) e começa."""
        if sobre is None:
            tela = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            sobre = QRectF(tela.geometry()) if tela is not None else None
        if sobre is not None:
            self.move(int(sobre.center().x() - self.width() / 2), int(sobre.center().y() - self.height() / 2))
        self._relogio.start()
        if not self.parado:
            self._quadros.start()
        self.show()
        self.raise_()

    def terminar(self) -> None:
        """Esmaece e fecha; no movimento reduzido, fecha na hora."""
        if self._saindo_desde is not None:
            return
        if self.parado or not self.isVisible():
            self._fechar()
            return
        self._saindo_desde = self.tempo
        if not self._quadros.isActive():
            self._quadros.start()

    def _fechar(self) -> None:
        self._quadros.stop()
        self.hide()
        self.terminou.emit()
        if self.previa:
            self.close()

    def opacidade(self) -> float:
        if self.parado:
            return 1.0
        entrada = suave(self.tempo / ENTRADA_S)
        if self._saindo_desde is None:
            return entrada
        return entrada * (1.0 - suave((self.tempo - self._saindo_desde) / SAIDA_S))

    def _quadro(self) -> None:
        if self._saindo_desde is not None and self.tempo - self._saindo_desde >= SAIDA_S:
            self._fechar()
            return
        self.update()

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        p.setOpacity(self.opacidade())
        tempo = INSTANTES[self.estilo] if self.parado else self.tempo
        pintar(p, QRectF(SOMBRA, SOMBRA, LARGURA, ALTURA), self.tema, self.estilo, tempo, self.versao, self.parado)
        p.end()
        self.quadros_pintados += 1

    def mousePressEvent(self, evento) -> None:
        if self.previa:
            self.terminar()
        super().mousePressEvent(evento)


def mostrar_previa(estilo: str, janela: QWidget | None = None, segundos: float = 3.5) -> TelaDeCarregamento | None:
    """A prévia das Configurações: a tela de ``estilo`` sobre a janela, por ``segundos`` (um clique a fecha antes),
    no tema e no movimento de agora. None para "nenhuma"."""
    estilo = sortear(estilo)
    if estilo not in DESENHOS:
        return None
    from .app import versao
    from .tema.aplicar import aparencia

    tela = TelaDeCarregamento(
        estilo, aparencia().tema, versao(), parado=aparencia().movimento_reduzido, previa=True, parent=janela
    )
    sobre = QRectF(janela.frameGeometry()) if janela is not None and janela.isVisible() else None
    tela.mostrar(sobre)
    QTimer.singleShot(int(segundos * 1000), tela, tela.terminar)
    return tela


# ---------------------------------------------------------------------------
# O processo da tela e o aplicativo que a lança
# ---------------------------------------------------------------------------


def _tema_salvo(modo: str = "") -> tuple[Tema, bool]:
    """O tema das Configurações (ou o ``modo`` do ``--tema`` de quem abriu o aplicativo), resolvido (o do sistema, o
    acento, o contraste), e se o movimento é reduzido. Precisa da ``QApplication`` (o claro ou o escuro do sistema vem
    dela)."""
    from .tema.aplicar import alto_contraste_do_sistema, movimento_reduzido_do_sistema, tema_do_sistema
    from .tema.tokens import ACENTOS, TEMAS, variante

    modo = modo or ler_texto("aparencia/tema", "sistema")
    base = TEMAS[modo] if modo in TEMAS else tema_do_sistema()
    acento = ler_texto("aparencia/acento", "ceu")
    contraste = ler_texto("aparencia/contraste", "sistema")
    alto = contraste == "alto" or (contraste == "sistema" and alto_contraste_do_sistema())
    movimento = ler_texto("aparencia/movimento", "sistema")
    parado = movimento == "reduzido" or (movimento == "sistema" and movimento_reduzido_do_sistema())
    return variante(base, acento if acento in ACENTOS else "ceu", alto), parado


def _onde_a_janela_abre() -> QRectF | None:
    """O monitor onde a janela principal vai abrir (pela geometria gravada), para a tela aparecer no centro dele; None sem
    uma gravada. O monitor, e não a janela: fechada maximizada, a geometria que o Qt devolve é a de antes de maximizar,
    e o centro dela não é o da tela."""
    from PySide6.QtCore import QByteArray

    from .configuracao import configuracoes

    gravada = configuracoes().value("janela/geometria")
    if not isinstance(gravada, QByteArray) or gravada.isEmpty():
        return None
    medida = QWidget()
    if not medida.restoreGeometry(gravada):
        return None
    tela = QGuiApplication.screenAt(medida.geometry().center())
    return QRectF(tela.geometry()) if tela is not None else None


def _pelo_xwayland() -> bool:
    """Numa sessão Wayland com o XWayland, a tela vai pelo X11 (antes da ``QApplication``), como uma janela que o
    compositor não gerencia: sem o contorno da janela ativa, e no centro da tela (no Wayland, quem a posiciona é o
    compositor). Sem o XWayland, fica como está.

    O ``QT_QPA_PLATFORM`` vale quando ele não deixa escolha (``wayland``, ``offscreen``). O de uma sessão é uma lista dos
    que servem (o COSMIC põe ``wayland;xcb`` para tudo o que abre): com o ``xcb`` nela, ele só passa para a frente."""
    if not sys.platform.startswith("linux"):
        return False
    if not (os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY")):
        return False
    aceitos = [p for p in os.environ.get("QT_QPA_PLATFORM", "xcb;wayland").split(";") if p] or ["xcb", "wayland"]
    if "xcb" not in aceitos:
        return False
    os.environ["QT_QPA_PLATFORM"] = ";".join(
        ["xcb", *(p for p in aceitos if p != "xcb")]
    )  # os outros, se o X11 não subir
    return True


def _escala_salva() -> None:
    """A escala da interface das Configurações no ``QT_SCALE_FACTOR``, antes da ``QApplication``: o cartão do mesmo
    tamanho da janela que abre depois (a conta de ``preferencias.aplicar_escala_salva``, sem importar o motor: com a
    correção do Windows, ``escala_da_tela``)."""
    from .escala_da_tela import fator_do_qt, por_no_ambiente, posta_por_fora

    try:
        escala = int(ler_texto("aparencia/escala", "100"))
    except ValueError:
        escala = 100
    if not 50 <= escala <= 300 or posta_por_fora():
        return
    por_no_ambiente(fator_do_qt(escala, ler_texto("aparencia/seguir_a_escala_do_sistema", "nao") == "sim"))


def _sem_icone_no_dock() -> None:
    """No macOS, o processo da tela não ganha um segundo ícone no Dock (a política "acessório" do NSApplication; depois
    da ``QApplication``, que cria o NSApplication)."""
    if sys.platform != "darwin":
        return
    try:
        import ctypes
        import ctypes.util

        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        envio = objc.objc_msgSend
        envio.restype = ctypes.c_void_p
        envio.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        app = envio(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
        envio.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long]
        envio(app, objc.sel_registerName(b"setActivationPolicy:"), 1)  # NSApplicationActivationPolicyAccessory
    except Exception:  # noqa: BLE001 (sem o ajuste, só aparece o ícone)
        import logging

        logging.getLogger(__name__).debug("o ajuste do Dock falhou", exc_info=True)


class _Aviso(QObject):
    fim = Signal()


def _ouvir_a_entrada(aviso: _Aviso) -> None:
    """Numa thread: espera o "fim" (ou o fim da entrada, se o aplicativo caiu) e avisa a tela. Lê direto do descritor:
    presa num ``readline``, ela segura a trava do leitor, e o Python aborta (sinal 6) quando a tela termina sozinha, pelo
    limite de tempo."""
    resto = b""
    try:
        entrada = sys.stdin.fileno() if sys.stdin is not None else None
        while entrada is not None and (lido := os.read(entrada, 64)):
            *linhas, resto = (resto + lido).split(b"\n")
            if b"fim" in (linha.strip() for linha in linhas):
                break
    except (OSError, ValueError):
        pass
    aviso.fim.emit()


def rodar(argv: list[str]) -> int:
    """O processo da tela: ``OPCAO ESTILO [--versao V] [--tema MODO] [--por SEGUNDOS]``. Termina com o "fim" na
    entrada, com o fim dela, depois de ``--por`` (a conferência do pacote) ou de :data:`MAXIMO_S`."""

    def valor(opcao: str, padrao: str = "") -> str:
        return argv[argv.index(opcao) + 1] if opcao in argv[:-1] else padrao

    estilo = sortear(valor(OPCAO, PADRAO))
    _escala_salva()
    pelo_x11 = _pelo_xwayland()
    if sys.platform == "darwin":
        QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_PluginApplication, True)  # sem a barra de menus
    app = cast("QApplication | None", QApplication.instance()) or QApplication([argv[0] if argv else "sh-analyzer-gui"])
    app.setApplicationName("SH-Analyzer")
    app.setDesktopFileName("sh-analyzer")  # o app_id do Wayland: o mesmo .desktop e o mesmo ícone (atalho.py)
    _sem_icone_no_dock()
    from .tema.fontes import registrar_fontes

    registrar_fontes()
    tema, parado = _tema_salvo(valor("--tema"))
    tela = TelaDeCarregamento(estilo, tema, valor("--versao"), parado=parado)
    tela.terminou.connect(app.quit)
    aviso = _Aviso()
    aviso.fim.connect(tela.terminar)
    threading.Thread(target=_ouvir_a_entrada, args=(aviso,), daemon=True).start()
    por = float(valor("--por", "0") or 0)
    QTimer.singleShot(int((por if por > 0 else MAXIMO_S) * 1000), tela.terminar)
    # Pelo XWayland, a geometria gravada não tem a posição (o Wayland não a conta): no monitor do mouse, ou no principal.
    tela.mostrar(None if pelo_x11 and app.platformName() == "xcb" else _onde_a_janela_abre())
    codigo = app.exec()
    if os.environ.get(VARIAVEL_DO_RELATORIO):
        sys.stderr.write(f"quadros={tela.quadros_pintados} segundos={tela.tempo:.3f}\n")
        sys.stderr.flush()
    return codigo


class Carregamento:
    """A tela lançada pelo aplicativo (:func:`iniciar`): :meth:`terminar` a fecha (ela esmaece sozinha)."""

    def __init__(self, processo: subprocess.Popen):
        self.processo = processo

    def terminar(self) -> None:
        entrada = self.processo.stdin
        if entrada is None or entrada.closed:
            return
        try:
            entrada.write(b"fim\n")
            entrada.flush()
            entrada.close()
        except (OSError, ValueError):
            pass
        threading.Thread(target=self.processo.wait, daemon=True).start()  # recolhe o processo quando sair


def comando(estilo: str, versao: str, tema: str = "") -> list[str]:
    """O comando do processo da tela: o próprio executável no pacote; fora dele, o Python com este pacote. O ``tema``
    é o ``--tema`` de quem abriu o aplicativo (vazio: o das Configurações)."""
    opcoes = [OPCAO, estilo, "--versao", versao] + (["--tema", tema] if tema else [])
    if getattr(sys, "frozen", False):
        return [sys.executable, *opcoes]
    pasta = str(Path(__file__).resolve().parents[1])
    codigo = (
        f"import sys; sys.path.insert(0, {pasta!r}); from sh_analyzer_gui.inicio import main; raise SystemExit(main())"
    )
    return [sys.executable, "-c", codigo, *opcoes]


def iniciar(versao: str = "", tema: str = "") -> Carregamento | None:
    """Lança a tela no estilo das Configurações (None com "nenhuma", com :data:`VARIAVEL_PARA_DESLIGAR`, ou se o
    processo não sobe: o aplicativo abre como antes)."""
    estilo = estilo_salvo()
    if estilo == "nenhuma" or os.environ.get(VARIAVEL_PARA_DESLIGAR):
        return None
    # O pedido de ativação de quem abriu (o lançador) fica para a janela do aplicativo, não para a tela.
    ambiente = {k: v for k, v in os.environ.items() if k not in SO_DO_APLICATIVO}
    erros = None if os.environ.get(VARIAVEL_DO_RELATORIO) else subprocess.DEVNULL
    # No Windows, o python.exe de fora do pacote abriria um console junto (o pacote não tem console).
    sem_console = getattr(subprocess, "CREATE_NO_WINDOW", 0) if not getattr(sys, "frozen", False) else 0
    try:
        processo = subprocess.Popen(
            comando(sortear(estilo), versao, tema),
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=erros,
            env=ambiente,
            close_fds=True,
            creationflags=sem_console,
        )
    except OSError:
        return None
    return Carregamento(processo)
