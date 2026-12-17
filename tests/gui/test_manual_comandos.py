"""O manual de todas as funções (a etapa 3 do manual definitivo): cada ação da janela tem uma seção do guia que a cita
pelo nome ou pelo atalho, e a página dos comandos (``manual/paginas/comandos.md``) é a gerada do aplicativo de hoje."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "manual"))

import comandos  # noqa: E402
import montar  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.componentes.paleta import GESTOS  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402


@pytest.fixture
def janela(qapp, config_limpa):
    criar_aplicacao([], tema="claro")
    j = JanelaPrincipal()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def test_cada_acao_tem_uma_secao_do_guia_que_a_explica(janela):
    secoes = montar.secoes_do_guia("pt")
    assert set(janela.acoes) == set(comandos.SECAO_DE_CADA_ACAO), "uma ação nova (ou tirada) sem a seção do guia dela"
    faltam = [
        f"{nome} ({a.text()}) em {comandos.SECAO_DE_CADA_ACAO[nome]}"
        for nome, a in janela.acoes.items()
        if not comandos.citada(a.text(), a.shortcut().toString(), secoes[comandos.SECAO_DE_CADA_ACAO[nome]][1])
    ]
    assert faltam == [], "a seção não cita a ação pelo nome nem pelo atalho"


def test_a_pagina_dos_comandos_e_a_do_aplicativo(janela):
    acoes = [(nome, a.text(), a.shortcut().toString()) for nome, a in janela.acoes.items()]
    assert comandos.PAGINA.read_text(encoding="utf-8") == comandos.pagina(acoes, GESTOS), "rode manual/comandos.py"


def test_as_teclas_do_manual():
    assert comandos.teclas("Ctrl+Shift+E") == "++ctrl+shift+e++"
    assert comandos.teclas("Ctrl+=") == "++ctrl+equal++"
    assert comandos.teclas("Ctrl+/") == "++ctrl+slash++"
    assert comandos.teclas("Del") == "++del++"
    assert comandos.teclas("") == ""
