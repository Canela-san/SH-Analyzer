"""As outras edições dos dados na janela (DAD-02): escolher os canais e a taxa no recorte, tirar um trecho, dividir a
captura e um arquivo por região, cada uma contra a conta direta no NumPy, com o original intacto e o Desfazer."""

import hashlib

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.areas.analise import outras_edicoes as oe  # noqa: E402
from sh_analyzer_gui.areas.analise import recortar as rec  # noqa: E402
from sh_analyzer_gui.dados import projeto  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.dados.figura import Figura, Painel  # noqa: E402
from sh_analyzer_gui.modelo.comandos import AdicionarFigura, MudarAnotacoes, MudarTracos  # noqa: E402
from sh_analyzer_gui.modelo.persistencia import descrever_vista  # noqa: E402
from sh_analyzer_gui.tema import movimento  # noqa: E402
from supraharmonicos import api  # noqa: E402
from test_gui_recortar import ESPERA_MS, TAXA, N, abrir, janela, recortar  # noqa: E402, F401


@pytest.fixture(autouse=True)
def sem_animacao(monkeypatch):
    monkeypatch.setattr(movimento, "sem_animacao", lambda: True)


def codigos(fonte) -> np.ndarray:
    return np.array(fonte.fonte.captura.amostras).reshape(-1, len(fonte.canais))


def editar(janela, qtbot, pedir):  # noqa: F811
    """``pedir()`` e a espera do passo no histórico."""
    antes = janela.projeto.pilha.index()
    pedir()
    qtbot.waitUntil(lambda: janela.projeto.pilha.index() > antes, timeout=ESPERA_MS)


def selecionar(w, a, b):
    w.edicao.abrir(True)
    w.edicao.selecao.definir(a, b)


def test_so_um_canal_com_a_taxa_reduzida(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    do_0, do_1 = vista.tracos
    direto = fonte.canais[0].amostras[:] * 1.0
    dialogo = janela.area.recortar(vista)
    dialogo.regiao.escolher(rec.INTEIRA)
    assert not dialogo.recortar.isEnabled()  # a captura inteira, com tudo: nada a recortar
    dialogo.caixas[1].setChecked(False)
    assert dialogo.recortar.isEnabled() and do_1.nome in dialogo.aviso.text()
    dialogo.taxa.setCurrentIndex(dialogo.taxa.findData(10))
    assert "20 kS/s" in dialogo.taxa.currentText() and "8 kHz" in dialogo.taxa.currentText()
    assert dialogo.plano.canais == (0,) and dialogo.plano.quadros == N // 10
    nova = recortar(janela, qtbot, dialogo)
    assert [c.numero for c in nova.canais] == [0] and nova.canais[0].taxa_hz == TAXA / 10
    assert vista.tracos == (do_0,) and do_0.receita.fonte == nova.id
    # 60 Hz e 3 kHz passam inteiros: uma amostra a cada dez é a mesma, a menos de um código.
    np.testing.assert_allclose(nova.canais[0].amostras[50:-50], direto[::10][50:-50], atol=1.5)
    janela.projeto.pilha.undo()
    assert vista.tracos == (do_0, do_1) and do_0.receita.fonte == fonte.id
    janela.projeto.pilha.redo()
    assert vista.tracos == (do_0,)


def test_tirar_o_meio(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    resumo, antes = hashlib.sha256(fonte.caminho.read_bytes()).hexdigest(), codigos(fonte)
    painel = Painel(id="p", vista="", congelado=descrever_vista(vista))
    janela.projeto.pilha.push(AdicionarFigura(janela.projeto, Figura("f", "F", paineis=(painel,))))
    tracos, receitas = vista.tracos, [t.receita for t in vista.tracos]
    janela_de_antes = w.janela_de_tempo()
    selecionar(w, 0.1, 0.3)
    editar(janela, qtbot, lambda: qtbot.mouseClick(w.edicao.barra.tirar, Qt.MouseButton.LeftButton))
    um, dois = janela.projeto.fontes
    np.testing.assert_array_equal(codigos(um), antes[:20_000])
    np.testing.assert_array_equal(codigos(dois), antes[60_000:])
    assert hashlib.sha256(fonte.caminho.read_bytes()).hexdigest() == resumo
    # Cada parte na hora dela: o tempo da vista não anda, e a hora do relógio é a de quando foi medida.
    assert not w.edicao.aberta and w.janela_de_tempo() == pytest.approx(janela_de_antes)
    assert [(t.receita.fonte, t.receita.canal) for t in vista.tracos] == [(f.id, c) for f in (um, dois) for c in (0, 1)]
    assert vista.tracos[:2] == tracos and [t.receita.deslocamento_s for t in vista.tracos[2:]] == [0.3, 0.3]
    assert [t.receita.cor for t in vista.tracos[2:]] == [r.cor for r in receitas]
    assert vista.tracos[2].nome == f"{tracos[0].nome} (2)"
    inicio, do_segundo = (api.instante_da_primeira_amostra(f.fonte.captura) for f in (fonte, dois))
    assert inicio is not None and do_segundo is not None
    assert (do_segundo - inicio).total_seconds() == pytest.approx(0.3)
    (do_painel,) = janela.projeto.figuras[0].paineis
    assert [t.receita.fonte for t in do_painel.congelado.tracos] == [um.id, um.id, dois.id, dois.id]
    qtbot.waitUntil(lambda: len(w.itens) == 4, timeout=ESPERA_MS)

    janela.projeto.pilha.undo()
    assert janela.projeto.fontes == (fonte,) and vista.tracos == tracos
    assert [t.receita for t in vista.tracos] == receitas and janela.projeto.figuras[0].paineis == (painel,)
    janela.projeto.pilha.redo()
    assert len(janela.projeto.fontes) == 2 and len(vista.tracos) == 4


def test_tirar_o_comeco_nao_anda_com_o_tempo(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin", canais=(0,))
    antes = codigos(fonte)
    selecionar(w, 0.0, 0.2)
    editar(janela, qtbot, w.edicao.barra.tirar.click)
    (nova,) = janela.projeto.fontes
    np.testing.assert_array_equal(codigos(nova), antes[40_000:])
    assert vista.tracos[0].receita.deslocamento_s == pytest.approx(0.2)
    # A captura inteira não sai por aqui.
    selecionar(w, 0.2, 0.5)
    passos = janela.projeto.pilha.count()
    w.edicao.barra.tirar.click()
    assert w.edicao.aberta and janela.projeto.pilha.count() == passos


def test_dividir_numa_vista_com_duas_capturas(janela, qtbot, tmp_path):  # noqa: F811
    fontes, vista, w = abrir(janela, qtbot, tmp_path / "d", "a.bin", "b.bin", canais=(0,))
    antes = [codigos(f) for f in fontes]
    janela.projeto.pilha.push(MudarTracos([vista.tracos[1]], deslocamento_s=0.1))
    # O corte do menu do gráfico, num instante só: em 0,2 s da primeira, que é 0,1 s da segunda.
    editar(janela, qtbot, lambda: w.edicao.divisaoPedida.emit(0.2, 0.2))
    assert len(janela.projeto.fontes) == 4
    partes = [codigos(f) for f in janela.projeto.fontes]
    for i, corte in enumerate((40_000, 20_000)):
        np.testing.assert_array_equal(partes[2 * i], antes[i][:corte])
        np.testing.assert_array_equal(partes[2 * i + 1], antes[i][corte:])
    assert [t.receita.deslocamento_s for t in vista.tracos] == pytest.approx([0.0, 0.1, 0.2, 0.2])
    janela.projeto.pilha.undo()  # um passo só
    assert janela.projeto.fontes == tuple(fontes) and len(vista.tracos) == 2


def test_um_arquivo_por_regiao(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    antes, passos = codigos(fonte), janela.projeto.pilha.count()
    assert oe.recortar_as_regioes(janela.area, w) is None and janela.projeto.pilha.count() == passos
    regioes = (
        Anotacao("r2", "regiao", 0.3, x1=0.25),
        Anotacao("r1", "regiao", 0.05, x1=0.1),
        Anotacao("t", "texto", 0.2),
    )
    janela.projeto.pilha.push(MudarAnotacoes(vista, regioes, texto="Marcar"))
    selecionar(w, 0.1, 0.3)
    editar(janela, qtbot, w.edicao.barra.regioes.trigger)
    original, um, dois = janela.projeto.fontes
    assert original is fonte and len(vista.tracos) == 2  # a captura e a vista ficam como estavam
    np.testing.assert_array_equal(codigos(um), antes[10_000:20_000])
    np.testing.assert_array_equal(codigos(dois), antes[50_000:60_000])
    assert {f.caminho.parent for f in (um, dois)} == {fonte.caminho.parent} and um.caminho != dois.caminho
    janela.projeto.pilha.undo()
    assert janela.projeto.fontes == (fonte,)


def test_corrigir_os_dados_da_captura(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    resumo, antes = hashlib.sha256(fonte.caminho.read_bytes()).hexdigest(), codigos(fonte)
    _de_0, do_1 = vista.tracos
    janela.projeto.pilha.push(MudarTracos([do_1], nome="a carga", deslocamento_s=0.05))
    receita, janela_de_antes = do_1.receita, w.janela_de_tempo()
    dialogo = janela.area.corrigir_os_dados(fonte)
    assert not dialogo.gravar.isEnabled()  # nada mudou ainda
    do_canal = dialogo.canais[1]
    do_canal.ganho.setText("vinte")
    assert not dialogo.gravar.isEnabled() and "vinte" in dialogo.aviso.text()
    do_canal.ganho.setText("20")
    do_canal.grandeza.setCurrentIndex(do_canal.grandeza.findData(1))
    do_canal.sonda.setEditText("sct-013")
    dialogo.titulo.setText("Tomada do laboratório")
    assert dialogo.gravar.isEnabled() and not dialogo.aviso.isVisible()
    editar(janela, qtbot, lambda: qtbot.mouseClick(dialogo.gravar, Qt.MouseButton.LeftButton))

    (nova,) = janela.projeto.fontes
    np.testing.assert_array_equal(codigos(nova), antes)
    assert hashlib.sha256(fonte.caminho.read_bytes()).hexdigest() == resumo
    assert nova.caminho.name == "rede corrigida.bin" and nova.piramides is not None
    assert nova.fonte.captura.cabecalho.titulo == "Tomada do laboratório"
    canal = nova.canais[1]
    assert (canal.ganho, canal.unidade, canal.sonda_id) == (20.0, "A", "sct-013")
    # O traço é o mesmo, com o nome e o deslocamento dele, e a vista não anda.
    assert vista.tracos[1] is do_1 and do_1.receita.diferencas(receita) == {"fonte"}
    assert w.janela_de_tempo() == pytest.approx(janela_de_antes)
    item = w.itens[do_1]
    qtbot.waitUntil(lambda: w.itens[do_1].dados is not None, timeout=ESPERA_MS)
    assert item is not None and janela.projeto.pilha.undoText().startswith("Corrigir")
    janela.projeto.pilha.undo()
    assert janela.projeto.fontes == (fonte,) and do_1.receita == receita


def test_marcar_um_trecho_como_ruim(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    antes, medidas = codigos(fonte), janela.area.tabela_de_medidas
    w.ligar_cursores(True)
    w.cursores = [0.05, 0.45]
    qtbot.waitUntil(lambda: bool(medidas.medidas) and medidas.medidas[0].fim_s == 0.45, timeout=ESPERA_MS)
    sem_marca = medidas.medidas[0].medidas
    selecionar(w, 0.1, 0.2)
    w.edicao.barra.ruim.trigger()
    assert fonte.ruins == ((0.1, 0.2),) and w.edicao.aberta  # para marcar outro em seguida
    assert fonte.ruins_do_canal(1) == ((20_000, 40_000),)
    assert len(w.ruins._itens) == len(w.faixas) and w._ruins_da_caixa(w.faixas[0].getViewBox()) == [(0.1, 0.2)]
    w.grab()  # a hachura se pinta
    qtbot.waitUntil(lambda: medidas.medidas[0].ruins == 1, timeout=ESPERA_MS)
    m, canal = medidas.medidas[0].medidas, fonte.canais[0]
    boas = np.r_[10_000:20_000, 40_000:90_000]
    v = api.sinal_do_canal(fonte.fonte.captura, 0)[boas]
    assert m.n_amostras == len(boas) == sem_marca.n_amostras - 20_000
    assert m.rms == pytest.approx(np.sqrt(np.mean(v**2)), rel=1e-12) and m.f1_hz == pytest.approx(60, abs=0.01)
    assert "ruim" in medidas.resumo.text() and canal.amostras[0] == antes[0, 0]

    selecionar(w, 0.15, 0.3)
    w.edicao.barra.ruim.trigger()
    assert fonte.ruins == ((0.1, 0.3),)  # os que se tocam viram um
    selecionar(w, 0.2, 0.25)
    w.edicao.barra.bom.trigger()
    assert fonte.ruins == (pytest.approx((0.1, 0.2)), pytest.approx((0.25, 0.3)))
    janela.projeto.pilha.undo()
    janela.projeto.pilha.undo()
    assert fonte.ruins == ((0.1, 0.2),)
    w.edicao.marcaPedida.emit(*w._ruins_da_caixa(w.faixas[0].getViewBox())[0], False)  # o clique direito nela
    assert fonte.ruins == () and not w.ruins._itens
    np.testing.assert_array_equal(codigos(fonte), antes)


def test_a_marca_vai_para_o_projeto_para_as_contas_e_para_o_recorte(janela, qtbot, tmp_path):  # noqa: F811
    (fonte,), vista, w = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    we = janela.area.widget_da_vista(janela.area.abrir_espectro())
    we._mudar(metodo="welch", trecho="captura")
    qtbot.waitUntil(lambda: bool(we.resultados) and we.resultados[0].espectro is not None, timeout=ESPERA_MS)
    segmentos = we.resultados[0].espectro.n_segmentos
    oe.marcar_como_ruim(janela.area, w, 0.1, 0.2)
    qtbot.waitUntil(lambda: we.resultados[0].espectro.n_segmentos < segmentos, timeout=ESPERA_MS)
    assert "ruim" in we.info.text()

    destino = tmp_path / "p.shproj"
    assert janela.controle.salvar_como(destino)
    assert projeto.abrir(destino).fontes[0].trechos_ruins == ((0.1, 0.2),)
    # O recorte leva a marca, no tempo dele; dividir a reparte.
    selecionar(w, 0.15, 0.4)
    editar(janela, qtbot, w.edicao.recortar)
    (nova,) = janela.projeto.fontes
    assert nova.ruins == (pytest.approx((0.0, 0.05)),)
    janela.projeto.pilha.undo()
    editar(janela, qtbot, lambda: w.edicao.divisaoPedida.emit(0.15, 0.15))
    assert [f.ruins for f in janela.projeto.fontes] == [(pytest.approx((0.1, 0.15)),), (pytest.approx((0.0, 0.05)),)]
