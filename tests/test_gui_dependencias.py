"""A falta de uma biblioteca da placa (o código-fonte sem a parte ``placa``) aparece na partida, e não em silêncio."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.servicos import dependencias  # noqa: E402


def _sem(*modulos):
    import importlib.util
    return lambda nome: None if nome in modulos else importlib.util.find_spec(nome)


def test_sem_as_bibliotecas_da_placa_a_conexao_e_um_erro():
    faltas = dependencias.faltando(_sem("asyncssh", "pyte"))
    assert [d.pacote for d in faltas] == ["asyncssh", "pyte"]
    aviso = dependencias.aviso_das_faltas(faltas)
    assert aviso.nivel == "erro" and "asyncssh" in aviso.texto and "conexão com a placa" in aviso.texto
    assert 'pip install "sh-analyzer[gui,placa]"' in aviso.texto


def test_so_as_opcionais_faltando_e_um_aviso_e_nada_faltando_e_nada():
    assert dependencias.aviso_das_faltas(dependencias.faltando(_sem("pyte"))).nivel == "aviso"
    assert dependencias.aviso_das_faltas(dependencias.faltando(_sem())) is None


def test_a_janela_avisa_na_partida(qapp, config_limpa, qtbot):
    from sh_analyzer_gui.componentes.toast import Toast
    from sh_analyzer_gui.janela import JanelaPrincipal
    criar_aplicacao([], tema="escuro")
    janela = JanelaPrincipal()
    janela.controle.dialogos = DialogosFalsos()
    janela.show()
    qtbot.waitExposed(janela)
    qtbot.wait(20)
    assert not [a for a, origem in janela.avisos.avisos if origem == dependencias.ORIGEM]   # a CI tem todas
    faltas = janela.conferir_as_bibliotecas(_sem("asyncssh", "keyring", "zeroconf", "serial", "pyte"))
    assert len(faltas) == 5
    nossos = [a for a, origem in janela.avisos.avisos if origem == dependencias.ORIGEM]
    assert len(nossos) == 1 and nossos[0].nivel == "erro"
    assert janela.avisos.nao_vistos >= 1                       # o contador da aba de Avisos
    assert any(t.isVisible() for t in janela.findChildren(Toast))
    janela.conferir_as_bibliotecas(_sem("asyncssh"))             # conferir de novo não repete o aviso
    assert len([a for a, origem in janela.avisos.avisos if origem == dependencias.ORIGEM]) == 1
    janela.projeto.pilha.setClean()
    janela.close()
    janela.deleteLater()
