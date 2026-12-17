"""A folha de atalhos completa (UX-07): todo atalho registrado na janela, nas vistas, nas Figuras, no caderno e no terminal
aparece nela, e não há dois iguais na mesma área (o conflito do Y que a v1.1.4 corrigiu)."""

import re
from collections import defaultdict

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QAction, QKeySequence, QShortcut  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
from sh_analyzer_gui.componentes.barra_superior import AREAS  # noqa: E402
from test_gui_ferramentas_dos_graficos import todas  # noqa: E402,F401
from test_gui_vistas_de_mapa import janela, plotado  # noqa: E402,F401,F811

JANELA = {Qt.ShortcutContext.WindowShortcut, Qt.ShortcutContext.ApplicationShortcut}
NOMES_NA_FOLHA = {"Return": "Enter", "Left": "Setas", "Right": "Setas", "Up": "Setas", "Down": "Setas", "-": "−"}
REPETIDOS_DE_PROPOSITO = {
    "Esc",  # cada área desarma o que é dela
}


def _registrados(janela):  # noqa: F811
    """(o atalho, onde ele vale, quem é) de cada ação e de cada QShortcut da janela."""
    for objeto in (*janela.findChildren(QAction), *janela.findChildren(QShortcut)):
        acao = isinstance(objeto, QAction)
        contexto = objeto.shortcutContext() if acao else objeto.context()
        dono = None if contexto in JANELA else objeto.parent()
        for s in objeto.shortcuts() if acao else [objeto.key()]:
            texto = s.toString(QKeySequence.SequenceFormat.PortableText)
            if texto:
                yield texto, dono, objeto


def _vale(objeto) -> bool:
    """Se o atalho funciona agora: habilitado, e de um widget à vista (o Qt ignora os outros)."""
    if isinstance(objeto, QShortcut):
        pai = objeto.parent()
        assert isinstance(pai, QWidget), f"o atalho {objeto.key().toString()} não é de um widget"
        return objeto.isEnabled() and pai.isVisible()
    return objeto.isEnabled() and any(w.isVisible() for w in objeto.associatedObjects() if isinstance(w, QWidget))


def _na_folha(atalho, folha):
    *mods, tecla = atalho.replace("++", "+Mais").split("+")
    mods = [m for m in mods if m != "Num"]  # o teclado numérico
    tecla = "+" if tecla == "Mais" else tecla or "+"
    if any(atalho == linha for linha in folha):
        return True
    tecla = NOMES_NA_FOLHA.get(tecla, tecla)
    if tecla in ("Setas", "−", "+", "="):  # o zoom e o andar das teclas, com os modificadores explicados na mesma linha
        alvo = "+" if tecla == "=" else tecla
        return any(alvo in linha and all(m in linha or m == "Shift" for m in mods) for linha in folha)
    inteiro = "+".join([*mods, tecla])
    return any(re.search(rf"(?<![\w+]){re.escape(inteiro)}(?![\w+])", linha) for linha in folha)


def test_todo_atalho_registrado_aparece_na_folha(janela, todas):  # noqa: F811
    _ = (janela.figuras, janela.aquisicao)  # as áreas montam no primeiro uso
    QApplication.processEvents()
    folha = [atalho for _nome, atalho in janela.mostrar_atalhos().linhas]
    registrados = list(_registrados(janela))
    assert len(registrados) > 60
    faltam = sorted({a for a, _dono, _o in registrados if not _na_folha(a, folha)})
    assert not faltam, f"fora da folha de atalhos (GESTOS, em componentes/paleta.py): {faltam}"


def test_nenhum_atalho_repetido_na_mesma_area(janela, todas):  # noqa: F811
    _ = (janela.figuras, janela.aquisicao)
    for area in range(3):  # a Análise, as Figuras e a Aquisição
        janela.mostrar_area(area)
        QApplication.processEvents()
        por_dono = defaultdict(lambda: defaultdict(list))
        for atalho, dono, objeto in _registrados(janela):
            if _vale(objeto):
                por_dono[id(dono) if dono is not None else "janela"][atalho].append(objeto)
        repetidos = [
            (atalho, [o.objectName() or getattr(o, "text", lambda: "?")() for o in objetos])
            for atalhos in por_dono.values()
            for atalho, objetos in atalhos.items()
            if len(objetos) > 1 and atalho not in REPETIDOS_DE_PROPOSITO
        ]
        assert not repetidos, AREAS[area]
        # Um atalho da janela que também é de um gráfico fica ambíguo dentro dele: o Qt não roda nenhum dos dois.
        ambiguos = {a for d, atalhos in por_dono.items() if d != "janela" for a in atalhos if a in por_dono["janela"]}
        assert ambiguos <= REPETIDOS_DE_PROPOSITO, AREAS[area]
