"""Os itens visuais da Onda 1 (docs/master-plan.md, seção 3.5): o que as fotos acharam vira teste."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.tema.aplicar import aparencia  # noqa: E402


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    from sh_analyzer_gui.janela import JanelaPrincipal

    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1280, 800)
    j.show()
    qtbot.waitExposed(j)
    yield j
    aparencia(qapp).aplicar("escuro")
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _exemplo(janela, qtbot):
    janela.abrir_o_exemplo()
    fonte = janela.projeto.fontes[0]
    qtbot.waitUntil(lambda: fonte.integridade == "confere", timeout=20_000)
    return fonte


def test_a_arvore_mostra_o_papel_do_canal_num_chip(janela, qtbot):
    """VIS-03: "corrente" e "tensão" viram o chip "I" e "V" (o nome inteiro fica na dica)."""
    from PySide6.QtCore import Qt
    from sh_analyzer_gui.areas.analise.arvore import PAPEL_CHIP, PAPEL_DETALHE, PAPEL_TIPO

    fonte = _exemplo(janela, qtbot)
    modelo = janela.painel_projeto.modelo
    canais = []

    def percorrer(pai):
        for i in range(modelo.rowCount(pai)):
            indice = modelo.index(i, 0, pai)
            if indice.data(PAPEL_TIPO) == "canal":
                canais.append(indice)
            percorrer(indice)

    from PySide6.QtCore import QModelIndex

    percorrer(QModelIndex())
    assert len(canais) == len(fonte.canais)
    assert sorted(c.data(PAPEL_CHIP) for c in canais) == ["I", "V"]
    assert all(c.data(PAPEL_DETALHE) == "" for c in canais)
    assert all(
        ("corrente" in c.data(Qt.ItemDataRole.ToolTipRole)) or ("tensão" in c.data(Qt.ItemDataRole.ToolTipRole))
        for c in canais
    )
    janela.painel_projeto.grab()  # o delegado pinta o chip sem quebrar


def test_o_painel_do_projeto_nao_encolhe_nem_muda_com_o_tema(janela, qtbot):
    """VIS-03: a largura do painel do projeto fica igual antes e depois de trocar o tema, e nunca abaixo de 220 px,
    nem numa janela estreita com várias vistas abertas."""
    from sh_analyzer_gui.janela import LARGURA_MINIMA_DO_PROJETO

    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    janela.area.abrir_espectro()
    janela.resize(1440, 900)
    janela.layout_padrao()
    qtbot.wait(100)
    antes = (janela.dock_projeto.width(), janela.dock_inspetor.width())
    aparencia().aplicar("claro")
    qtbot.wait(100)
    assert (janela.dock_projeto.width(), janela.dock_inspetor.width()) == antes
    aparencia().aplicar("escuro")
    for tipo in ("espectrograma", "bandas", "harmonicos"):
        janela.area.abrir_analise(tipo)
    janela.resize(1024, 700)
    qtbot.wait(100)
    assert janela.dock_projeto.width() >= LARGURA_MINIMA_DO_PROJETO


def test_as_figuras_sem_lista_crua_nem_metade_vazia(janela, qtbot):
    """VIS-04 e FIG-06: sem figura e sem vista, o estado vazio no lugar das listas; as vistas do projeto entram no painel de
    inserir com o ícone do tipo (ou a miniatura, depois de desenhadas) e se arrastam."""
    from sh_analyzer_gui.componentes.arrastar_vista import vista_dos_dados
    from sh_analyzer_gui.janela import AREA_FIGURAS

    janela.mostrar_area(AREA_FIGURAS)
    figuras = janela.figuras
    figuras.inserir.abrir("figuras")
    assert figuras.sem_figuras.isVisible() and not figuras.lista.isVisible() and not figuras.camadas.isVisible()
    vistas = figuras.inserir.vistas
    figuras.inserir.abrir("vistas")
    assert vistas.vazio.isVisible() and vistas.lista.count() == 0
    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    qtbot.waitUntil(lambda: vistas.lista.count() > 0, timeout=5000)
    item = vistas.lista.item(0)
    assert item.text() == janela.projeto.vistas[0].nome and not item.icon().isNull()
    assert vista_dos_dados(vistas.lista.mimeData([item])) == janela.projeto.vistas[0].id
    assert vistas.vazio.isHidden()
    vistas.lista.grab()


def test_o_painel_de_baixo_comeca_recolhido_e_abre_na_primeira_medida(janela, qtbot):
    """VIS-05: sem medida nem tarefa, o painel de baixo fica só nas abas (o trilho) e o gráfico ganha a altura dele;
    na primeira medida ele abre sozinho; recolhido pelo usuário, a escolha fica."""
    from sh_analyzer_gui.configuracao import ler_texto
    from sh_analyzer_gui.janela import CHAVE_DO_PAINEL_DE_BAIXO

    assert janela.dock_inferior.isHidden() and janela.trilhos["baixo"].isVisible()
    alto = janela.centro.height()
    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    qtbot.waitUntil(lambda: not janela.dock_inferior.isHidden(), timeout=5000)
    qtbot.wait(50)
    assert alto - janela.centro.height() >= 150  # a altura que o gráfico tinha a mais
    janela.findChild(type(janela.acoes["abrir"]), "recolher_inferior").trigger()
    assert janela.dock_inferior.isHidden() and ler_texto(CHAVE_DO_PAINEL_DE_BAIXO) == "do_usuario"
    janela.area.plotar_canal(fonte, fonte.canais[1].numero)  # a medida nova não o abre mais
    qtbot.wait(100)
    assert janela.dock_inferior.isHidden()


def test_a_linha_de_informacao_tem_uma_linha_so(janela, qtbot):
    """VIS-06: a 1 280 px, a linha do espectro (a mais comprida) fica numa linha, cortada com reticências, e o texto
    inteiro vai para a dica."""
    from sh_analyzer_gui.areas.analise.vista_espectro import VistaDeEspectro

    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    janela.area.abrir_espectro()
    vista = next(w for w in janela.findChildren(VistaDeEspectro) if w.isVisible())
    qtbot.waitUntil(lambda: bool(vista.resultados), timeout=20_000)
    info = vista.info
    inteiro = info.text()
    assert " · " in inteiro
    margens = info.contentsMargins()
    assert info.height() <= info.fontMetrics().height() + margens.top() + margens.bottom() + 4
    if info.fontMetrics().horizontalAdvance(inteiro) > info.contentsRect().width():
        assert info.toolTip() == inteiro and "…" in QLabel_texto(info)
    else:
        assert info.toolTip() == ""


def QLabel_texto(rotulo) -> str:  # noqa: N802
    """O texto que o rótulo mostra (o ``text()`` da linha de informação devolve o inteiro)."""
    from PySide6.QtWidgets import QLabel

    return QLabel.text(rotulo)


def test_cada_barra_numa_linha_com_o_resto_no_mais(janela, qtbot):
    """VIS-12: a 1 280 px, a barra de cada vista fica numa linha; o que não cabe vai para o "Mais ▾" (as ferramentas
    pela ação, as escolhas num painel), e cada ferramenta de fora continua na paleta."""
    from sh_analyzer_gui.componentes.barra_da_vista import BarraDaVista

    janela.resize(1280, 800)
    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    janela.area.abrir_espectro()
    for tipo in ("espectrograma", "bandas", "harmonicos", "qualidade", "eventos", "histograma", "instrumento"):
        janela.area.abrir_analise(tipo)
    vistas_com_mais = 0
    for i in range(janela.vistas.count()):
        janela.vistas.setCurrentIndex(i)
        qtbot.wait(30)
        barra = next(b for b in janela.vistas.widget(i).findChildren(BarraDaVista) if b.isVisible())
        alta = max(w.sizeHint().height() for w in [barra._direita, *barra._escolhas] if not w.isHidden())
        assert barra.height() <= alta + 12, janela.vistas.tabText(i)  # uma linha (8 de margem)
        if barra.mais.isHidden():
            assert not barra._fora and barra.escolhas_de_fora.layout().count() == 0
            continue
        vistas_com_mais += 1
        barra.menu_mais.aboutToShow.emit()
        no_menu = barra.menu_mais.actions()
        paleta = janela.acoes_da_paleta()
        for botao in barra._fora:
            acao = botao.defaultAction()
            assert botao.isHidden() and acao in paleta, acao.text()
            assert acao in no_menu or any(acao in (m.menu().actions() if m.menu() else []) for m in no_menu)
        if barra.escolhas_de_fora.layout().count():
            assert barra.escolhas_de_fora.parentWidget() is barra.menu_mais
        barra.menu_mais.aboutToShow.emit()  # abrir de novo não perde nem repete nada
        assert len(barra.menu_mais.actions()) == len(no_menu)
    assert vistas_com_mais >= 2
    janela.resize(1920, 1080)  # com espaço, o que saiu volta
    janela.vistas.setCurrentIndex(0)
    qtbot.wait(50)
    barra = next(b for b in janela.vistas.widget(0).findChildren(BarraDaVista) if b.isVisible())
    assert barra.mais.isHidden() and not barra._fora


def test_o_rotulo_de_um_campo_vai_junto_para_o_mais(qapp, qtbot):
    """VIS-12: "Resolução" e a caixa dela saem juntas; o rótulo nunca fica sozinho na barra."""
    from PySide6.QtWidgets import QComboBox, QLabel, QSpinBox, QWidget
    from sh_analyzer_gui.componentes.barra_da_vista import BarraDaVista, _largura

    barra = BarraDaVista()
    qtbot.addWidget(barra)
    for w in (QComboBox(), QComboBox(), QLabel("Resolução"), QSpinBox()):
        barra.adicionar_escolha(w)
    barra._escolhas[3].setMinimumWidth(120)  # a caixa mais larga que o sizeHint (o mínimo também conta)
    rotulo, caixa = barra._escolhas[2], barra._escolhas[3]
    barra.resize(560, 40)
    barra.show()
    qtbot.wait(20)
    largura = sum(_largura(w) + 8 for w in barra._escolhas) + 16 - 10  # 10 px a menos: só a caixa precisa sair
    barra.resize(largura, 40)  # falta espaço só para a caixa
    qtbot.wait(20)
    assert caixa.parentWidget() is barra.escolhas_de_fora
    assert rotulo.parentWidget() is barra.escolhas_de_fora
    assert isinstance(barra._escolhas[0].parentWidget(), QWidget) and barra._escolhas[0].parentWidget() is barra


def test_os_primeiros_passos_no_painel_mais_estreito_nao_espremem(janela, qtbot):
    """Com o painel do projeto no mínimo (220 px, VIS-03), o cartão dos primeiros passos pede a altura que os textos
    quebrados precisam, e o título não se corta (o "3 de 4" sai do cabeçalho; a pílula o mostra)."""
    from PySide6.QtWidgets import QLabel
    from sh_analyzer_gui.janela import LARGURA_MINIMA_DO_PROJETO

    cartao = janela.primeiros_passos
    cartao.mostrar()
    janela.painel_projeto.setMaximumWidth(LARGURA_MINIMA_DO_PROJETO)
    qtbot.waitUntil(
        lambda: cartao.isVisible() and janela.painel_projeto.width() == LARGURA_MINIMA_DO_PROJETO, timeout=2000
    )
    qtbot.wait(50)
    for rotulo in cartao.findChildren(QLabel):
        if rotulo.isVisible() and rotulo.wordWrap():
            assert rotulo.height() >= rotulo.heightForWidth(rotulo.width()), rotulo.text()[:40]
    assert cartao.titulo.width() >= cartao.titulo.sizeHint().width()
    janela.painel_projeto.setMaximumWidth(16_777_215)


def test_a_aba_que_desliza_leva_o_texto_junto(janela, qtbot):
    """Ao arrastar uma aba de vista, a vizinha desliza com o ícone, o texto e o × juntos: o texto não pula para o lugar
    final antes do resto (o QStyleSheetStyle do Qt 6 o punha no tabRect; componentes/basicos.BarraDeAbas)."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionTab, QTabBar

    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    janela.area.abrir_espectro()
    qtbot.wait(100)
    barra = janela.vistas.tabBar()
    assert barra.count() == 2

    def mouse(tipo, pos, botoes):
        QApplication.sendEvent(
            barra,
            QMouseEvent(
                tipo,
                QPointF(pos),
                QPointF(barra.mapToGlobal(pos)),
                Qt.MouseButton.LeftButton,
                botoes,
                Qt.KeyboardModifier.NoModifier,
            ),
        )

    r0, r1 = barra.tabRect(0), barra.tabRect(1)
    inicio, alvo = r0.center(), r1.center() + QPoint(r1.width() // 3, 0)
    mouse(QEvent.Type.MouseButtonPress, inicio, Qt.MouseButton.LeftButton)
    for k in range(1, 5):  # passa do meio da vizinha: ela começa a deslizar
        mouse(QEvent.Type.MouseMove, inicio + (alvo - inicio) * k / 8, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
    imagem = barra.grab().toImage()
    vizinha = next(i for i in range(barra.count()) if i != barra.currentIndex())
    opcao = QStyleOptionTab()
    QTabBar.initStyleOption(barra, opcao, vizinha)
    final = barra.style().subElementRect(QStyle.SubElement.SE_TabBarTabText, opcao, barra)
    x_do_x = barra.tabButton(vizinha, QTabBar.ButtonPosition.RightSide).x()
    lugar_do_x = barra.style().subElementRect(QStyle.SubElement.SE_TabBarTabRightButton, opcao, barra).x()
    deslocamento = x_do_x - lugar_do_x
    assert abs(deslocamento) > 20  # a vizinha está no meio do caminho
    arrastada = barra.tabButton(barra.currentIndex(), QTabBar.ButtonPosition.RightSide)
    tapado = range(arrastada.x() - barra.tabRect(barra.currentIndex()).width(), arrastada.x() + arrastada.width())
    animado = range(final.left() + deslocamento - 30, final.right() + deslocamento + 30)
    fundo = imagem.pixelColor(final.left(), final.top()).lightness()
    texto_no_lugar_final = sum(
        1
        for x in range(final.left(), final.right())
        if x not in tapado and x not in animado
        for y in range(final.top(), final.bottom())
        if imagem.pixelColor(x, y).lightness() > fundo + 60
    )
    mouse(QEvent.Type.MouseButtonRelease, alvo, Qt.MouseButton.NoButton)
    assert texto_no_lugar_final == 0
