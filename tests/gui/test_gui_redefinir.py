"""A página vazia das Figuras, o "voltar ao padrão" de cada opção, as configurações de fábrica e a limpeza dos dados
do aplicativo (``servicos/redefinir.py``)."""

import logging

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QAbstractSpinBox, QComboBox, QLineEdit  # noqa: E402
from sh_analyzer_gui import configuracao, preferencias  # noqa: E402
from sh_analyzer_gui.configuracao import gravar, ler_texto  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE, AREA_FIGURAS  # noqa: E402
from sh_analyzer_gui.servicos import redefinir  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402
from test_gui_jornada_estilo import janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS, _captura, _plotar  # noqa: E402


@pytest.fixture(autouse=True)
def _sem_pedido():
    yield
    redefinir.cancelar_o_pedido()


def test_a_pagina_das_figuras_sem_figura(janela, qtbot, tmp_path):  # noqa: F811
    """Sem figura, as propriedades ficam apagadas e a página diz o passo seguinte: plotar na Análise (sem gráfico) ou
    a figura nova (com ele)."""
    area = janela.figuras
    janela.mostrar_area(AREA_FIGURAS)
    pagina, props = area.pagina, area.propriedades
    assert area.figura is None and not area.tem_graficos()
    assert pagina.vazio.isVisible() and not area.conferencia.isVisibleTo(area)
    assert props._veu.isVisible() and props._veu.geometry() == props.rect()
    assert not props.tabBar().isEnabled() and not props.widget(0).isEnabled()
    assert pagina.botao_ir_para_a_analise.isVisible() and pagina.botao_pagina_em_branco.isVisible()
    assert not pagina.botao_nova_figura.isVisible()
    qtbot.mouseClick(pagina.botao_ir_para_a_analise, Qt.MouseButton.LeftButton)
    assert janela.area_atual == AREA_ANALISE
    # O primeiro gráfico: a página oferece a figura nova, que traz tudo de volta ao normal.
    assert janela.controle.abrir_capturas([_captura(tmp_path / "dados")])
    (fonte,) = janela.projeto.fontes
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=ESPERA_MS)
    _plotar(janela, fonte, 1)
    janela.mostrar_area(AREA_FIGURAS)
    assert area.tem_graficos() and pagina.botao_nova_figura.isVisible()
    assert not pagina.botao_ir_para_a_analise.isVisible()
    qtbot.mouseClick(pagina.botao_nova_figura, Qt.MouseButton.LeftButton)
    assert area.figura is not None and area.figura.vistas_ligadas()
    assert not pagina.vazio.isVisible() and area.conferencia.isVisibleTo(area)
    assert not props._veu.isVisible() and props.tabBar().isEnabled() and props.widget(0).isEnabled()


def test_o_mouse_nao_muda_as_propriedades_apagadas(janela, qtbot):  # noqa: F811
    """Sem figura, o mouse que passa pelos campos apagados não os redesenha de outro jeito (com um
    QGraphicsOpacityEffect na coluna, o campo redesenhado saía sem o efeito e ficava assim)."""
    janela.resize(1400, 900)
    janela.mostrar_area(AREA_FIGURAS)
    props = janela.figuras.propriedades
    qtbot.waitUntil(props._veu.isVisible)
    qtbot.wait(100)
    campos = [
        w
        for w in props.currentWidget().findChildren(QLineEdit)
        + props.currentWidget().findChildren(QComboBox)
        + props.currentWidget().findChildren(QAbstractSpinBox)
        if w.isVisible()
    ]
    assert len(campos) >= 4

    def coluna():  # o que está de fato na janela (a imagem dela), e não um grab() novo
        imagem = janela.screen().grabWindow(janela.winId()).toImage()
        r = props.rect().translated(props.mapTo(janela, QPoint(0, 0)))
        razao = imagem.devicePixelRatio()
        return imagem.copy(int(r.x() * razao), int(r.y() * razao), int(r.width() * razao), int(r.height() * razao))

    antes = coluna()
    for campo in campos[:8]:
        qtbot.mouseMove(campo, campo.rect().center())
        qtbot.wait(20)
    qtbot.mouseMove(janela.figuras.pagina, QPoint(5, 5))
    qtbot.wait(100)
    assert coluna() == antes


def test_voltar_ao_padrao_cada_opcao(janela):  # noqa: F811
    dialogo = janela.abrir_configuracoes("aparencia")
    try:
        assert not dialogo.montada("numeros")  # cada página na primeira vez que aparece
        for secao in dialogo.SECOES:
            dialogo.mostrar_secao(secao)
        botoes = {b.objectName(): b for b, _p in dialogo._padroes}
        assert {
            "voltar_tema",
            "voltar_acento",
            "voltar_escala",
            "voltar_separador",
            "voltar_limite_piramides",
            "voltar_procurar_versoes_novas",
            "voltar_reabrir_o_ultimo_projeto",
        } <= set(botoes)
        assert botoes["voltar_escala"].isHidden() and botoes["voltar_acento"].isHidden()
        # Fora do padrão, o botão aparece (também pela mudança feita fora da tela, como o Ctrl+=); o clique volta.
        janela.mudar_a_escala(+1)
        preferencias.mudar_acento("rosa")
        preferencias.mudar_separador("," if preferencias.separador_padrao() == "." else ".")
        preferencias.mudar_limite("piramides", 2 * 1024**3)
        dialogo.mostrar_os_padroes()
        for nome in ("voltar_escala", "voltar_acento", "voltar_separador", "voltar_limite_piramides"):
            assert not botoes[nome].isHidden(), nome
            botoes[nome].click()
            assert botoes[nome].isHidden(), nome
        assert preferencias.escala_salva() == 100 and dialogo.escala.currentData() == 100
        assert aparencia().acento == "ceu" and dialogo.acento.currentData() == "ceu"
        assert not configuracao.tem("numeros/separador_decimal")
        assert preferencias.separador_salvo() == preferencias.separador_padrao()
        assert preferencias.limite("piramides") == preferencias.LIMITES_PADRAO["piramides"]
        assert dialogo.limites["piramides"].value() == preferencias.LIMITES_PADRAO["piramides"] // 1024**3
        # O que vale na hora volta na hora (o interruptor muda a preferência junto).
        dialogo.nomes_nas_ferramentas.setChecked(True)
        assert not botoes["voltar_nomes_nas_ferramentas"].isHidden()
        botoes["voltar_nomes_nas_ferramentas"].click()
        assert not dialogo.nomes_nas_ferramentas.isChecked() and ler_texto("aparencia/nomes_nas_ferramentas") == "nao"
    finally:
        aparencia().definir_cores("ceu", "sistema")
        dialogo.close()


def test_as_configuracoes_de_fabrica(config_limpa):
    gravar("aparencia/acento", "rosa")
    gravar("aparencia/escala", "125")
    gravar("janela/geometria", "x")
    gravar("atalhos/salvar", "Ctrl+Alt+S")
    gravar("recentes/projetos", ["/a.shproj"])
    gravar("unidades/proprias", "[]")
    gravar("figuras/modelos_de_estilo", "[]")
    gravar("placa/conhecidas", "[]")
    tiradas = redefinir.restaurar_de_fabrica()
    assert {"aparencia/acento", "aparencia/escala", "janela/geometria", "atalhos/salvar"} <= set(tiradas)
    for chave in ("recentes/projetos", "unidades/proprias", "figuras/modelos_de_estilo", "placa/conhecidas"):
        assert configuracao.tem(chave), chave
    assert not configuracao.tem("aparencia/acento") and preferencias.escala_salva() == 100


def test_o_pedido_espera_a_janela_fechar(janela):  # noqa: F811
    dialogo = janela.abrir_configuracoes("redefinir")
    janela.controle.dialogos.respostas.extend([None])  # a pergunta, cancelada
    assert not dialogo.restaurar_de_fabrica() and redefinir.pedido() is None and janela.isVisible()
    gravar("aparencia/acento", "rosa")
    janela.controle.dialogos.respostas.extend(["restaurar"])
    assert dialogo.restaurar_de_fabrica()
    assert redefinir.pedido() == redefinir.RESTAURAR and not janela.isVisible()
    # No app.main, depois do laço: as preferências saem e o aplicativo reabre.
    reaberto = []
    assert redefinir.executar_o_pedido(lambda: reaberto.append(True)) == redefinir.RESTAURAR
    assert reaberto and not configuracao.tem("aparencia/acento") and redefinir.pedido() is None


def test_apagar_os_dados(config_limpa, tmp_path, monkeypatch):
    """Sai tudo o que o aplicativo guardou; ficam os projetos, as capturas e as pastas escolhidas (do cache
    escolhido, só o que ele criou dentro)."""
    cache_escolhido = tmp_path / "meu_cache"
    padrao = tmp_path / "cache_do_sistema" / "sh-analyzer"
    log = tmp_path / "estado" / "sh-analyzer" / "log"
    temporaria = tmp_path / "tmp"
    for pasta in (
        cache_escolhido / "piramides",
        cache_escolhido / "materializacoes",
        cache_escolhido / "matplotlib",  # não é do programa: o do Matplotlib fica sempre na pasta do sistema
        padrao / "pacotes",
        padrao / "matplotlib",
        log,
        temporaria / "sh-analyzer-icones-x",
        temporaria / "outro-programa",
    ):
        pasta.mkdir(parents=True)
        (pasta / "f.bin").write_bytes(b"0" * 10)
    (cache_escolhido / "minhas_coisas.txt").write_text("fica")
    monkeypatch.setattr(redefinir, "bases_do_cache", lambda: {cache_escolhido, padrao})
    monkeypatch.setattr(redefinir, "_cache_do_sistema", lambda: padrao)
    monkeypatch.setattr(redefinir, "_pasta_do_log", lambda: log)
    monkeypatch.setattr(redefinir, "_pasta_temporaria", lambda: temporaria)
    esquecidas = []
    monkeypatch.setattr(redefinir, "_esquecer_as_senhas", esquecidas.extend)
    gravar("aparencia/acento", "rosa")
    preferencias.mudar_placas_conhecidas(())
    (config_limpa / "placa").mkdir()
    (config_limpa / "placa" / "id_ed25519").write_text("chave")
    (config_limpa / "recuperacao").mkdir()
    (config_limpa / "recuperacao" / "a.shproj").write_text("{}")
    projeto = tmp_path / "projetos" / "meu.shproj"
    projeto.parent.mkdir()
    projeto.write_text("{}")
    # O log do aplicativo aberto: ele fecha antes de sair (no Windows, aberto, não se apagaria).
    arquivo_do_log = logging.FileHandler(log / "sh-analyzer.log")
    logging.getLogger().addHandler(arquivo_do_log)

    nomes = {a.nome for a in redefinir.alvos()}
    assert {"O cache", "O log", "As pastas temporárias", "A chave SSH do aplicativo e os hosts da placa"} <= nomes
    assert redefinir.apagar_os_dados() == []
    assert arquivo_do_log not in logging.getLogger().handlers
    assert not (config_limpa / "SH-Analyzer.ini").exists() and not (config_limpa / "placa").exists()
    assert not (config_limpa / "recuperacao").exists()
    assert not (cache_escolhido / "piramides").exists() and not (cache_escolhido / "materializacoes").exists()
    assert (cache_escolhido / "minhas_coisas.txt").exists()  # a pasta escolhida fica
    assert (cache_escolhido / "matplotlib" / "f.bin").exists()
    assert not padrao.exists() and not log.exists() and not log.parent.exists()  # as vazias do aplicativo saem
    assert not (temporaria / "sh-analyzer-icones-x").exists() and (temporaria / "outro-programa").exists()
    assert projeto.exists()
    assert esquecidas == []  # nenhuma placa conhecida
