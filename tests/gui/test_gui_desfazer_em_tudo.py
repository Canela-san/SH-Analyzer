"""O desfazer em tudo (UX-04): cada ação dos menus e da paleta que muda o projeto passa pela pilha de comandos, e o Ctrl+Z
volta ao projeto de antes. E nenhum código fora do modelo mexe no projeto por conta própria. Sem tela."""

import ast
import json
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from PySide6.QtGui import QAction, QColor  # noqa: E402
from PySide6.QtWidgets import QColorDialog, QDialog, QFileDialog, QMenu  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados.projeto import para_dict  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.modelo.persistencia import descrever  # noqa: E402

GUI = Path(__file__).resolve().parents[2] / "src" / "sh_analyzer_gui"
MUDAM_O_MODELO = {
    "_definir_anotacoes",
    "_definir_nome",
    "_definir_opcoes",
    "_definir_ruins",
    "_fonte_voltou",
    "_inserir_fonte",
    "_inserir_vista",
    "_mover_figura",
    "_mover_vista",
    "_por_figura",
    "_por_modelo",
    "_retirar_fonte",
    "_retirar_vista",
    "_tirar_figura",
    "_tirar_modelo",
}
TROCAM_DE_PROJETO = {"novo_projeto", "abrir_projeto", "reabrir", "restaurar_de_fabrica"}
"""As que fecham o projeto e abrem outro, ou reiniciam o aplicativo: não o mudam (e perguntam antes, se ele não foi salvo)."""
DO_DESFAZER = {"desfazer", "refazer"}


class _Responde:
    """Os diálogos de arquivo e as perguntas: cancela tudo, menos a primeira opção de cada pergunta."""

    def perguntar(self, _titulo, _texto, opcoes, padrao):
        return next(iter(opcoes))

    def pedir_texto(self, _titulo, _rotulo, sugestao=""):
        return "Outro nome"

    def abrir_arquivos(self, *_a, **_k):
        return []

    def __getattr__(self, _nome):
        return lambda *_a, **_k: None


@pytest.fixture
def janela(qapp, config_limpa, qtbot, tmp_path, monkeypatch):
    criar_aplicacao([], tema="escuro")
    monkeypatch.setattr(QDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    monkeypatch.setattr(QMenu, "exec", lambda *_a, **_k: None)
    monkeypatch.setattr(QColorDialog, "getColor", lambda *_a, **_k: QColor("#123456"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_a, **_k: ("", ""))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_a, **_k: ("", ""))
    j = JanelaPrincipal()
    j.controle.dialogos = _Responde()
    monkeypatch.setattr(j.area, "abrir_url", lambda *_a: None)
    monkeypatch.setattr(j, "iniciar_processo", lambda *_a: None)
    j.resize(1400, 900)
    j.show()
    qtbot.waitExposed(j)
    t = np.arange(100_000) / 200_000.0
    caminho = escrever_bin(tmp_path / "c.bin", [np.sin(2 * np.pi * 60 * t), np.cos(2 * np.pi * 60 * t)], versao=9)
    (fonte,) = j.controle.abrir_capturas([caminho])
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=10_000)
    j.area.plotar_canal(fonte, 0)
    j.area.plotar_canal(fonte, 1)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _estado(janela) -> str:
    """O projeto como vai para o arquivo, sem o que é da janela (o zoom, os cursores, o leiaute)."""
    return json.dumps(para_dict(descrever(janela.projeto, Path("/"))), sort_keys=True, default=str)


def _acoes(janela) -> dict[str, QAction]:
    """As ações da janela, as da paleta e as de todos os menus montados, pelo nome (ou pelo texto)."""
    acoes = {**janela.acoes}
    soltas = list(janela.acoes_da_paleta())
    for menu in janela.findChildren(QMenu):
        soltas += menu.actions()
    for a in soltas:
        if a.menu() is None and not a.isSeparator() and a.text() and a not in acoes.values():
            acoes.setdefault(a.objectName() or a.text(), a)
    return acoes


def _fechar_o_que_abriu(janela, qtbot) -> None:
    for w in janela.findChildren(QDialog):
        w.close()
    qtbot.wait(1)


def _disparar(janela, qtbot, nome: str, acao: QAction) -> str | None:
    """Dispara a ação e a desfaz: None se ela não mudou o projeto, "" se mudou e voltou, ou o que está errado."""
    pilha = janela.projeto.pilha
    antes, indice = _estado(janela), pilha.index()
    projeto = janela.projeto
    acao.trigger()
    qtbot.wait(5)
    # Uma ação que começa uma tarefa (as demonstrações geram os sinais) muda o projeto quando ela termina: sem esperar,
    # a mudança caía na conta da ação seguinte (a CI de 17/12/2026).
    qtbot.waitUntil(lambda: not janela.tarefas.ativas, timeout=20_000)
    qtbot.wait(5)
    _fechar_o_que_abriu(janela, qtbot)
    if janela.projeto is not projeto:
        return f"{nome}: trocou de projeto"
    if _estado(janela) == antes:
        return None
    if pilha.index() <= indice:
        return f"{nome}: mudou o projeto fora da pilha"
    while pilha.index() > indice:
        pilha.undo()
    qtbot.wait(5)
    if _estado(janela) != antes:
        return f"{nome}: o desfazer não volta ao projeto de antes"
    return ""


@pytest.mark.parametrize("contexto", ["tempo", "traco", "espectro", "espectrograma", "figura"])
def test_cada_acao_que_muda_o_projeto_se_desfaz(janela, qtbot, contexto):
    vista = janela.projeto.vistas[0]
    if contexto == "traco":
        janela.selecao.definir([vista.tracos[0]])
    elif contexto == "figura":
        janela.acoes["figura_da_vista"].trigger()
    elif contexto != "tempo":
        janela.acoes[contexto].trigger()
    qtbot.wait(50)
    erros, mudaram = [], []
    for nome in [n for n in _acoes(janela) if n not in TROCAM_DE_PROJETO | DO_DESFAZER]:
        acao = _acoes(janela).get(nome)  # as de um menu refeito são outras
        if acao is None or not acao.isEnabled():
            continue
        erro = _disparar(janela, qtbot, nome, acao)
        if erro:
            erros.append(erro)
        elif erro == "":
            mudaram.append(nome)
    assert erros == []
    assert mudaram, "nenhuma ação mudou o projeto: o teste não está testando nada"


def _quem_chama(nomes: set[str]) -> dict[str, set[str]]:
    achados: dict[str, set[str]] = {}
    for arquivo in GUI.rglob("*.py"):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Attribute) and no.attr in nomes:
                achados.setdefault(no.attr, set()).add(arquivo.relative_to(GUI).as_posix())
    return achados


def test_so_os_comandos_e_a_abertura_mexem_no_modelo():
    permitidos = {"modelo/objetos.py", "modelo/comandos.py", "modelo/persistencia.py"}
    achados = _quem_chama(MUDAM_O_MODELO)
    assert {n: fora for n, onde in achados.items() if (fora := onde - permitidos)} == {}
    assert MUDAM_O_MODELO <= set(achados)  # um nome que mudou sai da lista, e o teste deixaria de o vigiar
