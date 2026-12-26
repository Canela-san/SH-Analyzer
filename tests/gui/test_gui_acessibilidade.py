"""A acessibilidade (UX-05, ``componentes/acessibilidade.py``): cada controle em que o Tab para tem um nome para o leitor de
tela, em todas as áreas, vistas, seções da placa e diálogos; os botões só com ícone ganham o da dica; e o Tab anda na
ordem em que se lê. O nome é o que o Qt entrega ao Orca e ao NVDA (o ``QAccessible``), e não só o ``accessibleName``: o
texto do botão e o rótulo ligado ao campo valem."""

import ast
import itertools

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")
import test_gui_desfazer_em_tudo as acoes  # noqa: E402
import test_gui_simulador  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QAccessible  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QDialog, QToolButton, QWidget  # noqa: E402
from sh_analyzer_gui.areas.analise.alinhar import DialogoDeAlinhar  # noqa: E402
from sh_analyzer_gui.areas.analise.dois_pontos import DialogoDeDoisPontos  # noqa: E402
from sh_analyzer_gui.areas.analise.limites import DialogoDosLimites  # noqa: E402
from sh_analyzer_gui.areas.analise.medir_tons import DialogoDosTons  # noqa: E402
from sh_analyzer_gui.areas.analise.recortar import DialogoDeRecortar  # noqa: E402
from sh_analyzer_gui.areas.analise.sem_cabecalho import DialogoSemCabecalho  # noqa: E402
from sh_analyzer_gui.areas.aquisicao.dialogo_de_conexao import DialogoDeConexao  # noqa: E402
from sh_analyzer_gui.areas.aquisicao.dialogo_de_correcao import DialogoDeCorrecao  # noqa: E402
from sh_analyzer_gui.areas.aquisicao.lateral import SECOES as SECOES_DA_PLACA  # noqa: E402
from sh_analyzer_gui.areas.aquisicao.manutencao.comuns import DialogoDaAcao, DialogoDaSenhaNova  # noqa: E402
from sh_analyzer_gui.areas.aquisicao.manutencao.firmware import DialogoDaAtualizacao  # noqa: E402
from sh_analyzer_gui.areas.aquisicao.manutencao.secao import PAGINAS as PAGINAS_DA_MANUTENCAO  # noqa: E402
from sh_analyzer_gui.componentes import ordem_do_tab  # noqa: E402
from sh_analyzer_gui.componentes.acessibilidade import nome_da_dica, rotular  # noqa: E402
from sh_analyzer_gui.componentes.dialogo_de_erro import DialogoDeErro  # noqa: E402
from sh_analyzer_gui.dados import tipos_de_vista  # noqa: E402

janela = acoes.janela  # a janela com uma captura de dois canais, e os diálogos respondidos
abrir = test_gui_simulador.abrir  # a área da aquisição ligada ao simulador


def _paradas(raiz: QWidget) -> list[QWidget]:
    """Os controles à vista em que o Tab para. Um que passa o foco a outro (o ``focusProxy``) conta pelo outro."""
    return [
        w
        for w in raiz.findChildren(QWidget)
        if w.isVisible()
        and w.focusPolicy() & Qt.FocusPolicy.TabFocus
        and w.focusProxy() is None
        and not w.objectName().startswith("qt_")  # as peças do Qt: as abas, o campo dentro do número
    ]


def _caminho(w: QWidget | None) -> str:
    partes = []
    while w is not None and len(partes) < 4:
        partes.append(type(w).__name__ + (f"#{w.objectName()}" if w.objectName() else ""))
        w = w.parentWidget()
    return " < ".join(partes)


def _mudos(raiz: QWidget) -> set[str]:
    achados = set()
    for w in _paradas(raiz):
        lido = QAccessible.queryAccessibleInterface(w)
        if lido is not None and not lido.text(QAccessible.Text.Name).strip():
            achados.add(_caminho(w))
    return achados


def _por_controle(mudos: dict[str, set[str]]) -> dict[str, list[str]]:
    """Cada controle sem nome e as telas em que ele aparece: a falha diz o que nomear."""
    return {c: sorted(t for t, v in mudos.items() if c in v) for c in sorted(set().union(*mudos.values()))}


def test_o_nome_que_a_dica_da():
    assert nome_da_dica("Ajustar tudo (F)") == "Ajustar tudo (F)"  # só os atalhos com tecla de controle
    assert nome_da_dica("Copiar a tabela (Ctrl+C)") == "Copiar a tabela"
    assert nome_da_dica("<b>Cursores</b>\nLiga os dois cursores") == "Cursores"
    assert nome_da_dica("") == ""


def test_os_botoes_so_com_icone_tem_nome(janela, qtbot):
    qtbot.wait(50)
    mudos = [
        b
        for b in janela.findChildren(QAbstractButton)
        if b.isVisible() and not b.text().strip() and b.toolTip().strip() and not b.accessibleName()
    ]
    assert not mudos, [b.toolTip() for b in mudos][:5]
    botao = QToolButton(janela)
    botao.setAccessibleName("Meu nome")
    botao.setToolTip("Outra coisa")
    botao.show()
    qtbot.wait(10)
    assert botao.accessibleName() == "Meu nome"
    rotular("O rótulo", botao)
    assert botao.accessibleName() == "Meu nome"
    botao.deleteLater()


def test_cada_controle_das_areas_tem_nome(janela, qtbot):
    vista, mudos = janela.projeto.vistas[0], {}
    janela.resize(1600, 1000)
    for tipo in tipos_de_vista.IDS:
        janela.area.ativar_vista(vista)
        if tipo == "tempo":
            janela.selecao.definir([vista.tracos[0]])  # com o inspetor do traço
        else:
            aberta = janela.area.abrir_perfis() if tipo == "sonda" else janela.area.abrir_analise(tipo)
            assert aberta is not None, tipo
        qtbot.wait(60)
        mudos[tipo] = _mudos(janela)
    janela.area.ativar_vista(vista)
    janela.acoes["figura_da_vista"].trigger()
    for i in range(janela.figuras.propriedades.count()):
        janela.figuras.propriedades.setCurrentIndex(i)
        qtbot.wait(60)
        mudos[f"figura, aba {i}"] = _mudos(janela)
    janela.mostrar_area(0)
    qtbot.wait(60)
    mudos["aquisição"] = _mudos(janela)
    assert _por_controle(mudos) == {}


DA_PLACA = {"DialogoDaAcao", "DialogoDaAtualizacao", "DialogoDaSenhaNova", "DialogoDeConexao", "DialogoDeCorrecao"}


def _os_dialogos() -> set[str]:
    """Os nomes de todos os diálogos do aplicativo, pelo código: um diálogo novo precisa passar por aqui."""
    return {
        no.name
        for arquivo in acoes.GUI.rglob("*.py")
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8")))
        if isinstance(no, ast.ClassDef)
        and any(b.id in DA_PLACA | {"QDialog"} for b in no.bases if isinstance(b, ast.Name))
    }


def test_cada_controle_dos_dialogos_tem_nome(janela, qtbot, tmp_path, monkeypatch):
    """Os diálogos que as ações abrem, e os que saem do inspetor e do menu de um traço."""
    vistos: dict[str, set[str]] = {}

    def olhar(dialogo: QDialog) -> None:
        if type(dialogo).__name__ not in vistos:
            qtbot.wait(20)
            vistos[type(dialogo).__name__] = _mudos(dialogo)

    def executar(dialogo: QDialog) -> QDialog.DialogCode:
        dialogo.show()
        olhar(dialogo)
        dialogo.close()
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", executar)
    vista, pilha = janela.projeto.vistas[0], janela.projeto.pilha
    traco, outro = vista.tracos[:2]
    tempo, fonte = janela.area.widget_da_vista(vista), janela.projeto.fontes[0]
    for dialogo in (
        DialogoDeAlinhar(outro, [traco], lambda: None, lambda *_a: None, janela),
        DialogoDosLimites(tmp_path, janela),
        DialogoDeRecortar(janela.area, tempo, [fonte], fonte, janela, trecho=(0.1, 0.2)),
        DialogoDeDoisPontos("V", "A", 1.0, 0.0, janela),
        DialogoSemCabecalho("x.bin", "bin", (0, 1), 1000, None, janela),
        DialogoDosTons(lambda: ([], ""), (2000.0, 9000.0), janela.tarefas, janela),
        DialogoDeErro(None, janela),
    ):
        executar(dialogo)
        dialogo.deleteLater()
    for contexto in ("traco", "espectro"):
        if contexto == "traco":
            janela.selecao.definir([traco])
        else:
            janela.acoes[contexto].trigger()
        qtbot.wait(50)
        for nome in [n for n in acoes._acoes(janela) if n not in acoes.TROCAM_DE_PROJETO | acoes.DO_DESFAZER]:
            acao, indice = acoes._acoes(janela).get(nome), pilha.index()
            if acao is None or not acao.isEnabled():
                continue
            acao.trigger()
            qtbot.wait(2)
            for w in QApplication.topLevelWidgets():
                if isinstance(w, QDialog) and w.isVisible():
                    olhar(w)
            acoes._fechar_o_que_abriu(janela, qtbot)
            while pilha.index() > indice:
                pilha.undo()
    assert _por_controle(vistos) == {}
    do_qt = {"QInputDialog"}  # o "Outro número de ciclos…" usa o do próprio Qt
    assert (set(vistos) - do_qt) | DA_PLACA == _os_dialogos() and do_qt <= set(vistos)


def test_cada_controle_da_placa_tem_nome(abrir, qtbot):
    area = abrir()
    mudos = {}
    for nome, _titulo, _icone in SECOES_DA_PLACA:
        area.mostrar_secao(nome)
        qtbot.wait(100)
        mudos[nome] = _mudos(area)
    manutencao = area.manutencao
    for nome, _titulo, _icone in PAGINAS_DA_MANUTENCAO:
        manutencao.mostrar_pagina(nome)
        qtbot.wait(100)
        mudos[f"manutenção: {nome}"] = _mudos(area)
    m = area.servico_da_manutencao
    qtbot.waitUntil(lambda: m.plano is not None and not m.lendo, timeout=test_gui_simulador.ESPERA_MS)
    conexao = DialogoDeConexao(area.conexao, area)
    conexao.show()
    for nome, pagina in conexao._paginas.items():
        pagina.setVisible(True)
        qtbot.wait(20)
        mudos[f"conexão: {nome}"] = _mudos(conexao)
    conexao.close()
    texto = {"janela": "J", "titulo": "T", "explicacao": "E", "confirmar": "Confirmar", "comecar": lambda *_a: None}
    sistema = manutencao.sistema
    for dialogo in (
        DialogoDeCorrecao(area.saude, "relogio", area),
        DialogoDaAtualizacao(m, "aplicativo", area),
        DialogoDaAcao(sistema, **texto, parent=area),
        DialogoDaSenhaNova(sistema, parent=area),
    ):
        dialogo.show()
        for w in dialogo.findChildren(QWidget):
            if w.focusPolicy() & Qt.FocusPolicy.TabFocus and w.parentWidget() is not None:
                w.setVisible(True)  # a senha, o comando e os passos só aparecem conforme a ação
        qtbot.wait(20)
        mudos[type(dialogo).__name__] = _mudos(dialogo)
        dialogo.close()
    assert _por_controle(mudos) == {}


def test_o_tab_anda_na_ordem_em_que_a_janela_se_le(janela, qtbot):
    """Na Análise: a barra de cima, o projeto, as abas, a vista, o painel de baixo, o inspetor e a barra de status, cada um de
    uma vez. Nas outras áreas, a página inteira entre a barra de cima e a de status."""
    janela.resize(1600, 1000)
    janela.selecao.definir([janela.projeto.vistas[0].tracos[0]])
    qtbot.wait(60)
    regioes = janela._regioes_do_tab()
    ordem = ordem_do_tab.paradas(janela, regioes)
    assert len(ordem) > 50

    def onde(w):
        return next((i for i, r in enumerate(regioes) if r is not None and (r is w or r.isAncestorOf(w))), None)

    lugares = [onde(w) for w in ordem]
    assert list(dict.fromkeys(lugares)) == [0, 1, 2, 3, None, 5, 6, 7, 9]  # o título de cada painel antes do conteúdo
    assert len(list(itertools.groupby(lugares))) == 9, "o foco entra e sai de uma região mais de uma vez"
    assert ordem.index(janela.vistas.currentWidget()) < ordem.index(janela.inspetor.do_traco.nome)

    ordem[0].setFocus()
    visitadas = [ordem[0]]
    while len(visitadas) <= len(ordem):
        qtbot.keyClick(janela.focusWidget(), Qt.Key.Key_Tab)
        if janela.focusWidget() is ordem[0]:  # o fim volta ao começo
            break
        visitadas.append(janela.focusWidget())
    # Um grupo de botões de escolha única vira uma parada só depois do primeiro foco (o Qt; as setas andam dentro dele).
    assert visitadas == [w for w in ordem if w in visitadas] and len(visitadas) > 45
    assert {onde(w) for w in visitadas} == set(lugares)
    qtbot.keyClick(janela.focusWidget(), Qt.Key.Key_Backtab)
    assert janela.focusWidget() is visitadas[-1]

    janela.acoes["figura_da_vista"].trigger()
    qtbot.wait(60)
    lugares = [onde(w) for w in ordem_do_tab.paradas(janela, regioes)]
    assert [k for k, _ in itertools.groupby(lugares)] == [0, None, 9]
