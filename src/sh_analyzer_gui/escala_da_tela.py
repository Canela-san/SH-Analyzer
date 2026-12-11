"""O mesmo tamanho da interface no Windows e no Linux, na mesma tela (sem o Qt: lido antes da ``QApplication``).

O Windows escolhe a escala da tela por uma conta própria, um degrau acima da do Linux: na tela de 15,6" com 1920×1080
(~143 dpi), ele recomenda 125 %, e o COSMIC e o GNOME ficam em 100 %. O aplicativo seguia a do sistema, e no Windows
tudo saía 25 % maior. Agora, no Windows, a escala do aplicativo sai da densidade física da tela
(:func:`escala_pela_densidade`, a conta do Linux), e o ``QT_SCALE_FACTOR`` desfaz a diferença
(:func:`fator_de_compensacao`). "Seguir a escala do Windows", nas Configurações, volta à do sistema.

Fora do Windows, ou sem a leitura (um monitor que não informa o tamanho, um projetor, um Windows antigo), o aplicativo
segue a escala do sistema, como antes.
"""

from __future__ import annotations

import logging
import os
import sys
import threading

log = logging.getLogger(__name__)

DPI_DE_REFERENCIA = 140.0
"""A densidade física (pontos por polegada) da escala de 100 %: a das telas de notebook com 1920×1080 que o Linux
mostra sem ampliar (15,6": 141 dpi; 14": 157 dpi). A escala sobe um quarto a cada 35 dpi acima dela (13,3" com 1920×1080:
125 %; 14" com 2560×1600: 150 %; 15,6" com 4K: 200 %), e nunca desce de 100 % (os monitores de mesa)."""
DPI_PLAUSIVEL = (50.0, 600.0)
"""Fora disto, o tamanho informado pelo monitor não é de confiança (um projetor, uma TV, um monitor que diz 0 mm)."""
ESCALA_PLAUSIVEL = (1.0, 5.0)
VARIAVEL_DA_MARCA = "SH_ANALYZER_ESCALA_POSTA"
"""O ``QT_SCALE_FACTOR`` que o próprio aplicativo pôs. O "Reabrir o aplicativo" e o instalador herdam o ambiente: sem
a marca, a variável herdada passaria por uma posta por quem abriu, e a escala nova não valeria ao reabrir."""


def escala_pela_densidade(dpi_fisico: float) -> float | None:
    """A escala da tela pela densidade física dela, em quartos (1, 1,25, 1,5…), ou ``None`` fora do plausível."""
    if not DPI_PLAUSIVEL[0] <= dpi_fisico <= DPI_PLAUSIVEL[1]:
        return None
    return max(1.0, round(dpi_fisico / DPI_DE_REFERENCIA * 4) / 4)


def fator_de_compensacao(leitura: tuple[float, float] | None) -> float:
    """O fator do ``QT_SCALE_FACTOR`` que leva a escala do sistema à da densidade da tela. ``leitura``: (a escala do
    sistema, o dpi físico), de :func:`ler_a_tela_do_windows`; sem ela, 1 (a escala do sistema fica)."""
    if leitura is None:
        return 1.0
    escala_do_sistema, dpi_fisico = leitura
    alvo = escala_pela_densidade(dpi_fisico)
    if alvo is None or not ESCALA_PLAUSIVEL[0] <= escala_do_sistema <= ESCALA_PLAUSIVEL[1]:
        return 1.0
    return alvo / escala_do_sistema


def ler_a_tela_do_windows() -> tuple[float, float] | None:
    """A escala do Windows e o dpi físico do monitor principal, ou ``None`` fora do Windows ou sem a leitura.

    A leitura roda numa thread à parte, com a percepção de dpi "por monitor" só nela: o Windows só dá a escala de
    verdade a quem a percebe, e marcar a thread principal (ou o processo) mudaria o que o Qt faz ao abrir."""
    if sys.platform != "win32":
        return None
    resultado: list[tuple[float, float] | None] = [None]

    def ler() -> None:
        try:
            resultado[0] = _ler_no_windows()
        except Exception:  # noqa: BLE001 — qualquer falha deixa a escala do sistema
            resultado[0] = None

    thread = threading.Thread(target=ler, name="escala-da-tela", daemon=True)
    thread.start()
    thread.join(2.0)
    return resultado[0]


def _ler_no_windows() -> tuple[float, float] | None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)  # pyright: ignore[reportAttributeAccessIssue]
    shcore = ctypes.WinDLL("shcore", use_last_error=True)  # pyright: ignore[reportAttributeAccessIssue]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.MonitorFromPoint.restype = ctypes.c_void_p
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    shcore.GetDpiForMonitor.restype = ctypes.c_long
    shcore.GetDpiForMonitor.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.POINTER(wintypes.UINT),
        ctypes.POINTER(wintypes.UINT),
    ]
    por_monitor_v2 = ctypes.c_void_p(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    if not user32.SetThreadDpiAwarenessContext(por_monitor_v2):
        return None
    monitor = user32.MonitorFromPoint(wintypes.POINT(0, 0), 1)  # MONITOR_DEFAULTTOPRIMARY
    if not monitor:
        return None

    def dpi(tipo: int) -> float | None:
        x, y = wintypes.UINT(), wintypes.UINT()
        if shcore.GetDpiForMonitor(monitor, tipo, ctypes.byref(x), ctypes.byref(y)) != 0 or not x.value:
            return None
        return float(x.value)

    efetivo, fisico = dpi(0), dpi(2)  # MDT_EFFECTIVE_DPI, MDT_RAW_DPI
    if efetivo is None or fisico is None:
        return None
    return efetivo / 96.0, fisico


def fator_do_qt(escala_em_porcento: int, seguir_o_sistema: bool, leitura=None) -> float:
    """O ``QT_SCALE_FACTOR`` do aplicativo: a escala das Configurações (em %) sobre a da tela; no Windows, sem
    "Seguir a escala do Windows", com a :func:`fator_de_compensacao`. ``leitura``: a da tela (``None``:
    :func:`ler_a_tela_do_windows`)."""
    fator = escala_em_porcento / 100
    if not seguir_o_sistema:
        lida = (leitura or ler_a_tela_do_windows)()
        correcao = fator_de_compensacao(lida)
        if lida is not None:
            log.info(
                "a tela principal no Windows: a escala em %.0f %%, %.0f dpi físicos; a correção, %.3g",
                lida[0] * 100,
                lida[1],
                correcao,
            )
        fator *= correcao
    return fator


def posta_por_fora(ambiente=None) -> bool:
    """Se o ``QT_SCALE_FACTOR`` do ambiente veio de quem abriu o aplicativo (ele ganha), e não deste aplicativo."""
    ambiente = os.environ if ambiente is None else ambiente
    valor = ambiente.get("QT_SCALE_FACTOR")
    return valor is not None and valor != ambiente.get(VARIAVEL_DA_MARCA)


def por_no_ambiente(fator: float, ambiente=None) -> None:
    """O ``fator`` no ``QT_SCALE_FACTOR``, com a marca (:data:`VARIAVEL_DA_MARCA`); 1 tira os dois (um herdado sai)."""
    ambiente = os.environ if ambiente is None else ambiente
    if abs(fator - 1) > 1e-3:
        valor = f"{fator:.4g}"
        ambiente["QT_SCALE_FACTOR"] = ambiente[VARIAVEL_DA_MARCA] = valor
    else:
        ambiente.pop("QT_SCALE_FACTOR", None)
        ambiente.pop(VARIAVEL_DA_MARCA, None)
