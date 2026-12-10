"""Cada ação da janela (os menus, a barra e a paleta do Ctrl+K) disparada com o exemplo aberto, duas vezes, sem um
erro inesperado (``servicos.erros``). Os diálogos são cancelados, as perguntas ficam na opção padrão e o "salvar"
grava numa pasta temporária: a ação vai até onde iria com o usuário. Pega a função que quebrou sem ninguém notar (a
revisão de 03/12/2026, depois do SVG que não saía do pacote). Sem tela."""

import re
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QColorDialog,
    QDialog,
    QFileDialog,
    QFontDialog,
    QInputDialog,
    QMenu,
    QMessageBox,
)
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.servicos import erros  # noqa: E402

ESPERA_MS = 20_000
FORA = {"sair", "reabrir"}          # fechar o processo e abrir outro (o "Reabrir" tem o teste dele)


class DialogosQueCancelam:
    """Abrir: cancela; salvar: um arquivo novo em ``pasta``; perguntar: a opção padrão; pedir um texto: cancela."""

    def __init__(self, pasta: Path):
        self.pasta, self.salvos = pasta, []

    def caminho(self, filtro: str = "", sugestao: str = "") -> Path:
        achado = re.search(r"\*(\.[A-Za-z0-9]+)", filtro or "")
        destino = self.pasta / f"saida_{len(self.salvos):03d}{Path(sugestao).suffix or (achado.group(1) if achado else '')}"
        self.salvos.append(destino)
        return destino

    def abrir_arquivos(self, titulo, filtro, pasta=""):
        return []

    def abrir_arquivo(self, titulo, filtro, pasta=""):
        return None

    def salvar_arquivo(self, titulo, filtro, sugestao=""):
        return self.caminho(filtro, sugestao)

    def escolher_pasta(self, titulo, pasta=""):
        return None

    def parametros_da_captura(self, caminho, pedido, sugestao):
        return None

    def perguntar(self, titulo, texto, opcoes, padrao):
        return padrao

    def pedir_texto(self, titulo, rotulo, sugestao=""):
        return None


@pytest.fixture
def janela(qapp, config_limpa, qtbot, tmp_path, monkeypatch):
    dialogos = DialogosQueCancelam(tmp_path / "salvos")
    dialogos.pasta.mkdir()

    def salvar(*a, **k):
        filtro = k.get("filter") or (a[3] if len(a) > 3 else "")
        return str(dialogos.caminho(filtro, k.get("dir") or (a[2] if len(a) > 2 else ""))), ""

    monkeypatch.setattr(QDialog, "exec", lambda self, *a, **k: (self.reject(), 0)[1])
    monkeypatch.setattr(QMenu, "exec", lambda self, *a, **k: None)
    monkeypatch.setattr(QMenu, "popup", lambda self, *a, **k: None)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(salvar))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", staticmethod(lambda *a, **k: ([], "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    for nome in ("question", "warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, nome, staticmethod(lambda *a, **k: QMessageBox.StandardButton.Cancel))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: ("", False)))
    monkeypatch.setattr(QInputDialog, "getInt", staticmethod(lambda *a, **k: (0, False)))
    monkeypatch.setattr(QInputDialog, "getDouble", staticmethod(lambda *a, **k: (0.0, False)))
    monkeypatch.setattr(QColorDialog, "getColor", staticmethod(lambda *a, **k: QColor()))
    monkeypatch.setattr(QFontDialog, "getFont", staticmethod(lambda *a, **k: (None, False)))
    criar_aplicacao([], tema="escuro")
    preferencias.mudar_pasta("cache", tmp_path / "cache")
    j = JanelaPrincipal()
    j.controle.dialogos = dialogos
    j.resize(1400, 900)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def test_cada_acao_da_janela_sem_erro_inesperado(janela, qtbot):
    vistos = []
    erros.relator().erroInesperado.connect(vistos.append)
    janela.primeiros_passos.passos[0].fazer()                        # o exemplo, para as ações terem o que usar
    qtbot.waitUntil(lambda: bool(janela.projeto.fontes), timeout=ESPERA_MS)
    janela.primeiros_passos.passos[1].fazer()
    qtbot.wait(500)
    def da_paleta() -> dict:
        """As da paleta que não estão nos menus (criadas a cada pedido: pegue-as na hora de disparar)."""
        return {a.objectName() or a.text(): a for a in janela.acoes_da_paleta()
                if a.objectName() not in janela.acoes and "sair" not in (a.objectName() or a.text()).lower()}

    nomes = sorted(n for n in janela.acoes if n not in FORA) + sorted(da_paleta())
    assert len(nomes) > 60
    problemas = []
    for rodada in (1, 2):                                            # a segunda pega o estado que a primeira deixou
        for nome in nomes:
            acao = janela.acoes.get(nome) or da_paleta().get(nome)
            if acao is None:
                continue                                             # a da paleta que não vale agora
            antes = len(vistos)
            if acao.isEnabled():
                acao.trigger()
                qtbot.wait(40)
            problemas += [f"{nome} (rodada {rodada}): {e.onde}: {e.tipo}: {e.mensagem}" for e in vistos[antes:]]
            for w in QApplication.topLevelWidgets():                 # o que abriu por cima, sem o exec
                if w is not janela and w.isVisible() and isinstance(w, QDialog):
                    w.close()
    assert not problemas, "\n".join(problemas)
