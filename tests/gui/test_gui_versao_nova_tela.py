"""O aviso de versão nova na tela: o cartão (``componentes/versao_nova.py``) em cada instalação e a janela
(consultar uma vez por dia, pular, baixar e fechar para instalar, o download que falha, o "Procurar agora" das
configurações). A consulta e o download são trocados por falsos: nada vai à internet."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from sh_analyzer_gui.servicos import versao_nova as vn  # noqa: E402

# ------------------------------------------------------------------ o cartão e a janela

LANCAMENTO = vn.Lancamento(
    "0.10",
    "https://exemplo/releases/v0.10",
    "As novidades.",
    vn.Arquivo("sh-analyzer-v0.10-windows-x64.exe", "https://exemplo/x.exe", 10),
    vn.Arquivo("SHA256SUMS", "https://exemplo/SHA256SUMS", 1),
)


@pytest.fixture
def qt(qapp, config_limpa):
    from sh_analyzer_gui.app import criar_aplicacao

    return criar_aplicacao([], tema="escuro")


def test_o_cartao_em_cada_instalacao(qt, qtbot):
    from PySide6.QtWidgets import QWidget
    from sh_analyzer_gui.componentes.versao_nova import CartaoDeVersaoNova

    pai = QWidget()
    qtbot.addWidget(pai)
    pai.resize(1000, 700)
    pai.show()
    qtbot.waitExposed(pai)
    abertas = []
    cartao = CartaoDeVersaoNova(pai, abrir_url=lambda url: abertas.append(url.toString()))
    cartao.mostrar(LANCAMENTO, "0.9.0", "windows")
    assert cartao.isVisible() and "0.10" in cartao.titulo.text() and "0.9.0" in cartao.texto.text()
    assert cartao.agir.text() == "Atualizar agora"
    with qtbot.waitSignal(cartao.atualizarPedido):
        cartao.agir.click()
    cartao.baixando(0.5)
    assert cartao.barra.isVisible() and cartao.barra.value() == 500 and not cartao.agir.isEnabled()
    cartao.falhou("sem rede")
    assert "sem rede" in cartao.texto.text() and cartao.agir.isEnabled() and not cartao.barra.isVisible()
    cartao.mostrar(LANCAMENTO, "0.9.0", "apt")
    assert not cartao.agir.isVisible() and "Atualizador de Programas" in cartao.texto.text()
    cartao.mostrar(LANCAMENTO, "0.9.0", "loja")
    assert not cartao.agir.isVisible() and "Microsoft Store" in cartao.texto.text()
    cartao.mostrar(LANCAMENTO, "0.9.0", "appimage")
    assert cartao.agir.isVisible() and cartao.agir.text() == "Atualizar agora"
    cartao.mostrar(LANCAMENTO, "0.9.0", "pasta")
    cartao.agir.click()
    cartao.novidades.click()
    assert abertas == [LANCAMENTO.pagina] * 2
    with qtbot.waitSignal(cartao.pularPedido):
        cartao.pular.click()
    assert not cartao.isVisible()
    assert cartao.x() + cartao.width() <= pai.width()  # no canto de cima, à direita


@pytest.fixture
def janela(qt, qtbot, tmp_path):
    from sh_analyzer_gui import preferencias
    from sh_analyzer_gui.janela import JanelaPrincipal

    preferencias.mudar_pasta("cache", tmp_path / "cache")
    j = JanelaPrincipal()
    j.resize(1200, 800)
    j.show()
    qtbot.waitExposed(j)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def test_a_janela_so_consulta_uma_vez_por_dia_e_fora_do_codigo(janela, monkeypatch):
    from sh_analyzer_gui import preferencias

    chamadas = []
    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: chamadas.append(local))
    assert janela.modo_de_instalacao == "dev" and janela.consultar_versao_nova() is None
    janela.modo_de_instalacao = "windows"
    preferencias.mudar_procurar_versoes_novas(False)
    assert janela.consultar_versao_nova() is None
    preferencias.mudar_procurar_versoes_novas(True)
    assert janela.consultar_versao_nova() is not None
    assert janela.consultar_versao_nova() is None  # a de hoje já foi
    assert preferencias.ultima_consulta() is not None


def test_a_janela_avisa_pula_e_atualiza(janela, qtbot, monkeypatch, tmp_path):
    from sh_analyzer_gui import preferencias

    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: LANCAMENTO)
    janela.modo_de_instalacao = "windows"
    tarefa = janela.consultar_versao_nova(forcar=True)
    qtbot.waitUntil(lambda: janela.versao_nova.isVisible())
    assert tarefa.estado == "concluida"
    # Pulada, a versão não volta na consulta do dia seguinte.
    janela.versao_nova.pular.click()
    assert preferencias.versao_pulada() == "0.10"
    monkeypatch.setattr(preferencias, "ultima_consulta", lambda: None)
    tarefa = janela.consultar_versao_nova()
    qtbot.waitUntil(lambda: tarefa.estado == "concluida")
    assert not janela.versao_nova.isVisible()
    # O Atualizar agora: baixa (numa tarefa) e fecha a janela; o instalador roda no closeEvent.
    preferencias.pular_versao("")
    janela.consultar_versao_nova(forcar=True)
    qtbot.waitUntil(lambda: janela.versao_nova.isVisible())
    baixado = tmp_path / "sh-analyzer-v0.10-windows-x64.exe"
    baixado.write_bytes(b"MZ")
    monkeypatch.setattr(vn, "baixar_instalador", lambda *a, **k: baixado)
    rodados = []
    monkeypatch.setattr(vn, "iniciar_instalador", rodados.append)
    janela.versao_nova.agir.click()
    qtbot.waitUntil(lambda: rodados == [baixado])
    assert not janela.isVisible()


def test_no_appimage_a_versao_nova_toma_o_lugar_da_antiga(janela, qtbot, monkeypatch, tmp_path):
    arquivo = tmp_path / "SH-Analyzer.AppImage"
    arquivo.write_bytes(b"antigo")
    monkeypatch.setenv("APPIMAGE", str(arquivo))
    janela.modo_de_instalacao = "appimage"
    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: LANCAMENTO)
    pedidos, trocados = [], []

    def baixar(_lancamento, _local, _progresso, _cancelado, pasta, modo):
        pedidos.append((pasta, modo))
        return tmp_path / ".novo"

    monkeypatch.setattr(vn, "baixar_instalador", baixar)
    monkeypatch.setattr(vn, "iniciar_o_appimage", lambda *a: trocados.append(a))
    janela.consultar_versao_nova(forcar=True)
    qtbot.waitUntil(lambda: janela.versao_nova.isVisible())
    janela.versao_nova.agir.click()
    qtbot.waitUntil(lambda: bool(trocados))
    assert pedidos == [(tmp_path, "appimage")] and trocados == [(tmp_path / ".novo", arquivo)]
    assert not janela.isVisible()


def test_uma_troca_que_falha_nao_impede_de_fechar(janela, monkeypatch, tmp_path):
    def falhar(*_a):
        raise PermissionError("sem permissão")

    monkeypatch.setattr(vn, "iniciar_instalador", falhar)
    janela.modo_de_instalacao, janela.instalador_ao_fechar = "windows", tmp_path / "x.exe"
    assert janela.close() and not janela.isVisible()


def test_o_botao_amarelo_fica_enquanto_houver_versao_nova(janela, qtbot, monkeypatch):
    """O pedido de 03/12/2026: além do cartão, um aviso constante. Achada a versão nova, o botão amarelo aparece na
    barra, ao lado do caderno, e fica (o cartão fechado, a janela reaberta no mesmo dia, sem consultar de novo); o
    clique mostra o cartão de novo. Some ao pular a versão, e quando a consulta não acha mais uma nova."""
    from sh_analyzer_gui import preferencias

    botao = janela.barra.botao_atualizacao
    janela.modo_de_instalacao = "windows"
    monkeypatch.setattr(janela, "_versao_local", lambda: "0.9.1")
    assert botao.isHidden()
    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: LANCAMENTO)
    janela.consultar_versao_nova(forcar=True)
    qtbot.waitUntil(lambda: janela.versao_nova.isVisible())
    assert not botao.isHidden() and botao.text() == "0.10" and "0.10" in botao.toolTip()
    janela.versao_nova.hide()  # o Fechar do cartão: o botão fica
    assert not botao.isHidden()
    botao.click()
    assert janela.versao_nova.isVisible() and janela.versao_nova.lancamento.versao == "0.10"
    # Guardada: a janela seguinte já abre com o botão, sem consultar.
    guardada = preferencias.versao_disponivel()
    assert guardada == LANCAMENTO and vn.lancamento_de_dict(vn.lancamento_para_dict(LANCAMENTO)) == LANCAMENTO
    janela.barra.mostrar_atualizacao(None)
    janela._mostrar_o_aviso_de_versao()
    assert not botao.isHidden()
    # Já nesta versão (ou numa mais nova), nada.
    monkeypatch.setattr(janela, "_versao_local", lambda: "0.10")
    janela._mostrar_o_aviso_de_versao()
    assert botao.isHidden()
    monkeypatch.setattr(janela, "_versao_local", lambda: "0.9.1")
    janela._mostrar_o_aviso_de_versao()
    assert not botao.isHidden()
    # Pulada, some.
    janela.versao_nova.pular.click()
    assert botao.isHidden()
    preferencias.pular_versao("")
    janela._mostrar_o_aviso_de_versao()
    assert not botao.isHidden()
    # A consulta que não acha uma nova o tira; a que falha (sem rede) deixa como estava.
    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: (_ for _ in ()).throw(OSError("sem rede")))
    tarefa = janela.consultar_versao_nova(forcar=True)
    qtbot.waitUntil(lambda: tarefa.estado == "concluida")
    assert not botao.isHidden()
    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: None)
    janela.consultar_versao_nova(forcar=True)
    # O estado muda na thread da tarefa, e o ao_terminar (que esconde o botão) roda depois, na da interface: espera ele.
    qtbot.waitUntil(lambda: botao.isHidden() and preferencias.versao_disponivel() is None)
    # No código (o desenvolvimento), nunca.
    preferencias.guardar_versao_disponivel(LANCAMENTO)
    janela.modo_de_instalacao = "dev"
    janela._mostrar_o_aviso_de_versao()
    assert botao.isHidden()


def test_o_download_que_falha_fica_no_cartao(janela, qtbot, monkeypatch):
    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: LANCAMENTO)

    def falhar(*_a, **_k):
        raise vn.ErroDeAtualizacao("a soma não confere")

    monkeypatch.setattr(vn, "baixar_instalador", falhar)
    janela.modo_de_instalacao = "windows"
    janela.consultar_versao_nova(forcar=True)
    qtbot.waitUntil(lambda: janela.versao_nova.isVisible())
    janela.versao_nova.agir.click()
    qtbot.waitUntil(lambda: "a soma não confere" in janela.versao_nova.texto.text())
    assert janela.isVisible() and janela.instalador_ao_fechar is None


def test_procurar_agora_nas_configuracoes(janela, qtbot, monkeypatch):
    from sh_analyzer_gui import preferencias
    from sh_analyzer_gui.areas.configuracoes import DialogoDeConfiguracoes

    monkeypatch.setattr(vn, "consultar", lambda local, *a, **k: None)
    dialogo = DialogoDeConfiguracoes(janela)
    qtbot.addWidget(dialogo)
    dialogo.mostrar_secao("atualizacoes")
    dialogo.procurar_versoes.setChecked(False)
    assert not preferencias.procurar_versoes_novas()
    dialogo.procurar_versoes.setChecked(True)
    pedidas = []
    original = janela.consultar_versao_nova
    monkeypatch.setattr(janela, "consultar_versao_nova", lambda **k: pedidas.append(k) or original(**k))
    from PySide6.QtWidgets import QPushButton

    dialogo.findChild(QPushButton, "procurar_versao_agora").click()
    assert pedidas == [{"forcar": True}]


def _linhas_do_contorno(botao, escala: float) -> list[list[int]]:
    """A opacidade de cada pixel das linhas de cima do botão que ficam inteiras dentro do contorno (o traço de 1 px:
    uma linha na escala 1, duas na 2), na ``escala`` da tela, de ponta a ponta (os arcos e a reta)."""
    import math

    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QWidget

    img = QImage(
        round(botao.width() * escala), round(botao.height() * escala), QImage.Format.Format_ARGB32_Premultiplied
    )
    img.setDevicePixelRatio(escala)
    img.fill(0)
    botao.render(img, renderFlags=QWidget.RenderFlag.DrawChildren)  # sem o fundo de janela do render
    return [[img.pixelColor(x, y).alpha() for x in range(img.width())] for y in range(math.floor(escala))]


@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_o_contorno_do_botao_amarelo_e_liso(qt, qtbot, tema):
    """O pedido de 17/12/2026: o contorno do botão amarelo parecia em baixa resolução. O QSS desenhava a borda
    arredondada em pedaços (os cantos e os lados), e a cor translúcida se somava nas emendas: pontos mais fortes onde
    o arco encontra a reta. Com a borda opaca (o ``_borda`` do tema), nenhum ponto do contorno é mais forte que a reta
    do meio, em toda escala de tela."""
    from PySide6.QtGui import QKeySequence
    from sh_analyzer_gui.componentes.barra_superior import BarraSuperior
    from sh_analyzer_gui.tema.aplicar import aparencia

    aparencia().aplicar(tema)
    barra = BarraSuperior(QKeySequence("Ctrl+K"))
    qtbot.addWidget(barra)
    barra.resize(1280, 44)
    barra.show()
    botao = barra.botao_atualizacao
    botao.setText("1.4.7")
    botao.show()
    qtbot.waitUntil(lambda: botao.width() == botao.sizeHint().width())
    assert botao.width() > botao.height() + botao.fontMetrics().horizontalAdvance("1.4.7")  # o ícone e o número
    for escala in (1.0, 1.25, 1.5, 2.0):
        for linha in _linhas_do_contorno(botao, escala):
            reta = linha[len(linha) // 2]
            assert reta > 0 and max(linha) <= reta + 2, (escala, linha)
