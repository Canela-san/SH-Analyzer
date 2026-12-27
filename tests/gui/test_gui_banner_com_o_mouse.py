"""O critério de pronto da onda do estúdio (docs/plan-v1.5.md, seção 10): um banner montado do zero só com o mouse (o
teclado escreve os textos), dos azulejos e da barra de ferramentas até o arquivo exportado. Sem tela."""

import re

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QMimeData, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QToolButton  # noqa: E402
from sh_analyzer_gui.componentes.arrastar_vista import dados_da_vista  # noqa: E402
from sh_analyzer_gui.dados.exportar_figura import OpcoesDeExportacao  # noqa: E402
from sh_analyzer_gui.dados.figura import caixa_do_painel  # noqa: E402
from sh_analyzer_gui.dados.objetos_da_pagina import Objeto  # noqa: E402
from sh_analyzer_gui.janela import AREA_FIGURAS  # noqa: E402
from test_gui_a_mao_nas_figuras import CTRL, _parada, _px  # noqa: E402
from test_gui_figuras_no_mouse import _arrastar, _clicar  # noqa: E402
from test_gui_inserir_e_camadas import _soltar  # noqa: E402
from test_gui_jornada_estilo import janela  # noqa: E402,F401
from test_gui_jornada_figura import ESPERA_MS  # noqa: E402
from test_gui_visual import _exemplo  # noqa: E402

ESQUERDO = Qt.MouseButton.LeftButton


class Mesa:
    """O que a mão faz: clicar num azulejo ou numa ferramenta, e arrastar na página (em mm)."""

    def __init__(self, area, qtbot):
        self.area, self.qtbot = area, qtbot

    def esperar(self) -> None:
        self.qtbot.waitUntil(lambda: _parada(self.area), timeout=ESPERA_MS)

    def azulejo(self, aba: str, id_: str, dois: bool = False) -> None:
        painel = self.area.inserir
        QTest.mouseClick(painel.botoes[aba], ESQUERDO)
        for _titulo, lista in getattr(painel, aba).grupos:
            for k in range(lista.count()):
                if lista.item(k).data(256) == id_:
                    lista.scrollToItem(lista.item(k))
                    onde = lista.visualItemRect(lista.item(k)).center()
                    QTest.mouseClick(lista.viewport(), ESQUERDO, pos=onde)
                    if dois:
                        QTest.mouseDClick(lista.viewport(), ESQUERDO, pos=onde)
                    return
        raise AssertionError(f"não há o azulejo {id_}")

    def ferramenta(self, id_: str) -> None:
        acao = self.area.ferramentas.acoes[id_]
        botao = next(b for b in self.area.ferramentas.findChildren(QToolButton) if b.defaultAction() is acao)
        QTest.mouseClick(botao, ESQUERDO)

    def arrastar(self, de, ate, livre: bool = True) -> None:
        self.esperar()
        _arrastar(self.area.pagina.folha, _px(self.area, *de), _px(self.area, *ate), depois=CTRL if livre else None)

    def escrever(self, texto: str) -> None:
        editor = self.area.itens.editor
        assert editor is not None and editor.isVisible()
        editor.selectAll()
        editor.insertPlainText(texto)  # o keyClicks do Qt não sabe os acentos
        _clicar(self.area.pagina.folha, _px(self.area, 895, 1195))  # um clique fora grava

    def ultimo(self) -> Objeto:
        return self.area.figura.objetos[-1]


@pytest.fixture
def mesa(janela, qtbot):  # noqa: F811
    janela.resize(1600, 960)
    fonte = _exemplo(janela, qtbot)
    janela.area.plotar_canal(fonte, fonte.canais[0].numero)
    tempo = janela.vista_ativa()
    qtbot.waitUntil(lambda: janela.area.janela_da_vista(tempo) is not None, timeout=ESPERA_MS)
    janela.mostrar_area(AREA_FIGURAS)
    return Mesa(janela.figuras, qtbot)


def test_o_banner_do_zero_so_com_o_mouse(mesa, qtbot, tmp_path):
    area = mesa.area
    mesa.azulejo("modelos", "banner")
    figura = area.figura
    assert figura.livre and (figura.largura_mm, figura.altura_mm) == (900.0, 1200.0) and len(figura.paineis) == 2
    mesa.esperar()

    # O título: o azulejo, o lugar na página e o texto.
    mesa.azulejo("formas", "titulo")
    mesa.arrastar((60, 40), (840, 110))
    mesa.escrever("Supra-harmônicos na rede de baixa tensão")
    titulo = mesa.ultimo()
    assert titulo.texto == "Supra-harmônicos na rede de baixa tensão" and titulo.tamanho_pt > figura.estilo.texto_pt

    # Os dois painéis vão para o meio da página e ficam alinhados pela esquerda, com as guias.
    primeiro, segundo = figura.paineis
    x, y, largura, altura = caixa_do_painel(area.figura, primeiro)
    meio = ((x + largura / 2) * 900, (y + altura / 2) * 1200)
    mesa.arrastar(meio, (meio[0], meio[1] + 100))
    novo_y = caixa_do_painel(area.figura, area.figura.item(primeiro.id))[1]
    assert novo_y == pytest.approx(y + 100 / 1200, abs=0.003)

    # As formas da barra de ferramentas, desenhadas na página.
    mesa.ferramenta("retangulo")
    mesa.arrastar((60, 1000), (300, 1100))
    mesa.ferramenta("seta")
    mesa.arrastar((320, 1050), (420, 1050))
    mesa.ferramenta("chamada")
    mesa.arrastar((450, 420), (520, 360))
    mesa.ferramenta("balao")
    mesa.arrastar((600, 1000), (820, 1080))
    mesa.escrever("O conversor liga aqui")
    assert [o.tipo for o in area.figura.objetos[1:]] == ["retangulo", "seta", "chamada", "balao"]

    # Uma foto da bancada e outra vista, soltas na página.
    foto = QImage(400, 300, QImage.Format.Format_RGB32)
    foto.fill(QColor("#335577"))
    assert foto.save(str(tmp_path / "bancada.png"))
    dados = QMimeData()
    dados.setUrls([QUrl.fromLocalFile(str(tmp_path / "bancada.png"))])
    mesa.esperar()
    _soltar(area.pagina.folha, dados, _px(area, 200, 900))
    assert mesa.ultimo().tipo == "imagem"
    n = len(area.figura.paineis)
    _soltar(area.pagina.folha, dados_da_vista(area.projeto.vistas[0].id), _px(area, 700, 200))
    assert len(area.figura.paineis) == n + 1

    # O retângulo e o balão juntos, alinhados por cima pela barra ao lado deles.
    mesa.esperar()
    mesa.arrastar((880, 1160), (50, 985))  # o laço, do fundo da página
    escolhidos = {o.id: o for o in area.figura.objetos if o.id in area.pagina.folha.selecao}
    assert {o.tipo for o in escolhidos.values()} >= {"retangulo", "balao"}
    QTest.mouseClick(area.barra.campos["alinhar_cima"], ESQUERDO)
    alturas = {round(area.figura.item(i).y, 3) for i, o in escolhidos.items() if o.tipo in ("retangulo", "balao")}
    assert len(alturas) == 1

    # Tudo dentro da página, e o arquivo sai no tamanho dela.
    for o in area.figura.objetos:
        assert -1 <= o.x <= 901 and -1 <= o.y <= 1201, o
    destino = tmp_path / "banner.pdf"
    tarefa = area.exportar(OpcoesDeExportacao("pdf"), destino)
    qtbot.waitUntil(lambda: tarefa.estado in ("concluida", "falhou"), timeout=ESPERA_MS)
    assert tarefa.estado == "concluida", tarefa.erro
    caixa = re.search(rb"/MediaBox \[ ([^\]]*) \]", destino.read_bytes())
    assert caixa is not None
    lados = [float(v) / 72 * 25.4 for v in caixa.group(1).split()[2:]]
    assert lados == pytest.approx([900.0, 1200.0], abs=0.5)
