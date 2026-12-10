"""Recortar neste trecho (DAD-01) na janela: o diálogo, a gravação, a troca no projeto com o tempo das vistas, o
Desfazer e a lixeira."""

import hashlib

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.areas.analise import recortar as rec  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao  # noqa: E402
from sh_analyzer_gui.dados.figura import Figura, Painel  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.modelo.comandos import AdicionarFigura, MudarAnotacoes  # noqa: E402
from supraharmonicos import api  # noqa: E402
from test_gui_jornada_figura import _plotar  # noqa: E402

ESPERA_MS = 30_000
TAXA = 200_000
N = 100_000  # 0,5 s


@pytest.fixture
def janela(qapp, config_limpa):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def abrir(janela, qtbot, pasta, *nomes, canais=(0, 1)):
    t = np.arange(N) / TAXA
    pasta.mkdir(parents=True, exist_ok=True)
    caminhos = []
    for i, nome in enumerate(nomes):
        v = 3.0 * np.sin(2 * np.pi * 60 * t + i) + 0.3 * np.sin(2 * np.pi * 3000 * t)
        caminhos.append(
            escrever_bin(pasta / nome, [v, 0.5 * v], canais=(0, 1), fs_total=2 * TAXA, versao=9, titulo=nome)
        )
    assert janela.controle.abrir_capturas(caminhos)
    fontes = janela.projeto.fontes
    qtbot.waitUntil(lambda: all(f.piramides is not None for f in fontes), timeout=ESPERA_MS)
    for fonte in fontes:
        for numero in canais:
            _plotar(janela, fonte, numero)
    vista = janela.area.vista_ativa()
    widget = janela.area.widget_da_vista(vista)
    qtbot.waitUntil(lambda: len(widget.itens) == len(fontes) * len(canais), timeout=ESPERA_MS)
    return fontes, vista, widget


def recortar(janela, qtbot, dialogo):
    antes = janela.projeto.pilha.count()
    qtbot.mouseClick(dialogo.recortar, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: janela.projeto.pilha.count() > antes, timeout=ESPERA_MS)
    nova = janela.projeto.fontes[0]
    qtbot.waitUntil(lambda: nova.piramides is not None, timeout=ESPERA_MS)
    return nova


def test_recortar_pelos_cursores_e_desfazer(janela, qtbot, tmp_path):
    (fonte,), vista, widget = abrir(janela, qtbot, tmp_path / "d", "rede.bin")
    resumo = hashlib.sha256(fonte.caminho.read_bytes()).hexdigest()
    widget.ligar_cursores(True)
    widget.cursores = [0.35, 0.10]
    notas = (
        Anotacao("dentro", "texto", 0.2, 1.0, texto="aqui"),
        Anotacao("fora", "texto", 0.45, 1.0, texto="o afundamento"),
    )
    janela.projeto.pilha.push(MudarAnotacoes(vista, notas, texto="Anotar"))
    figura = Figura("f", "F", paineis=(Painel("p", vista=vista.id, limites_x=(0.15, 0.25)),))
    janela.projeto.pilha.push(AdicionarFigura(janela.projeto, figura))
    ys = widget.ys_das_faixas()
    receitas = [t.receita for t in vista.tracos]

    widget.acao_recortar.trigger()
    dialogo = janela.area.dialogo_de_recortar
    assert dialogo is not None and dialogo.isVisible()
    assert (dialogo.de.valor, dialogo.ate.valor) == (pytest.approx(0.10), pytest.approx(0.35))
    assert [c.text() for c in dialogo.numeros["duracao"]] == ["500 ms", "250 ms"]
    assert dialogo.numeros["amostras"][1].text() == "50 000"
    assert "o afundamento" in dialogo.aviso.text() and "aqui" not in dialogo.aviso.text()
    assert not dialogo.lixeira.isChecked() and dialogo.arquivo.text() == "rede 0.1-0.35 s.bin"

    nova = recortar(janela, qtbot, dialogo)
    assert janela.projeto.fontes == (nova,) and nova.caminho == tmp_path / "d" / "rede 0.1-0.35 s.bin"
    for c in range(2):
        np.testing.assert_array_equal(
            nova.canais[c].amostras, api.abrir_captura(fonte.caminho).canais[c].amostras[20_000:70_000]
        )
    assert all(t.receita.fonte == nova.id and t.receita.deslocamento_s == 0 for t in vista.tracos)
    # O tempo da vista é o da captura nova: a janela, os cursores, as anotações e o painel da figura.
    qtbot.waitUntil(lambda: len(widget.itens) == 2, timeout=ESPERA_MS)
    assert widget.janela_de_tempo() == (pytest.approx(0.0), pytest.approx(0.25))
    assert sorted(widget.cursores) == [pytest.approx(0.0), pytest.approx(0.25)]
    assert sorted(linhas[0].value() for linhas in widget._linhas_dos_cursores) == pytest.approx([0.0, 0.25])
    assert [(a.id, a.x0) for a in vista.anotacoes] == [("dentro", pytest.approx(0.1))]
    assert janela.projeto.figuras[0].paineis[0].limites_x == pytest.approx((0.05, 0.15))
    for (_, a0, a1), (_, b0, b1) in zip(ys, widget.ys_das_faixas(), strict=True):
        assert (a0, a1) == (pytest.approx(b0), pytest.approx(b1))
    assert all(len(i._amostras) == 50_000 for i in widget.itens.values())

    # O Desfazer volta à captura inteira, e o Refazer ao recorte, sem gravar de novo.
    janela.projeto.pilha.undo()
    assert janela.projeto.fontes == (fonte,) and [t.receita for t in vista.tracos] == receitas
    assert vista.anotacoes == notas and janela.projeto.figuras == (figura,)
    assert widget.janela_de_tempo() == (pytest.approx(0.10), pytest.approx(0.35))
    assert sorted(widget.cursores) == [pytest.approx(0.10), pytest.approx(0.35)]
    assert len(widget.itens) == 2 and all(len(i._amostras) == N for i in widget.itens.values())
    janela.projeto.pilha.redo()
    assert janela.projeto.fontes == (nova,) and len(widget.itens) == 2
    assert hashlib.sha256(fonte.caminho.read_bytes()).hexdigest() == resumo


def test_numa_vista_com_duas_capturas_quem_anda_e_o_traco(janela, qtbot, tmp_path):
    (a, b), vista, widget = abrir(janela, qtbot, tmp_path / "d", "a.bin", "b.bin", canais=(0,))
    antes = widget.janela_de_tempo()
    dialogo = janela.area.recortar()
    assert dialogo.escolha_da_fonte.count() == 2 and dialogo.fonte is a
    dialogo.de.setText("100 ms")
    dialogo.de.editingFinished.emit()
    dialogo.ate.setText("0,3")
    dialogo.ate.editingFinished.emit()
    assert dialogo.regiao.escolhida == rec.DIGITADOS and dialogo.plano.duracao_s == pytest.approx(0.2)
    nova = recortar(janela, qtbot, dialogo)
    assert janela.projeto.fontes == (nova, b)
    do_a, do_b = vista.tracos
    assert do_a.receita.deslocamento_s == pytest.approx(0.1) and do_b.receita.deslocamento_s == 0
    assert widget.janela_de_tempo() == antes


def test_a_escala_propria_do_tempo_anda_com_a_vista(janela, qtbot, tmp_path):
    """Um traço com o tempo próprio (destravado e ampliado) mostra, depois do recorte, o mesmo trecho dos dados no mesmo
    lugar da tela."""
    _fontes, vista, widget = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    traco, comum = vista.tracos
    widget.mostrar_tempo(0.1, 0.3)
    escalas = next(f.escalas for f in widget.faixas.values() if traco in f.escalas.tracos)
    escalas.travar([traco], False)
    assert escalas.mostrar_no_tempo(traco, 0.15, 0.25)
    antes = widget.regiao_do_traco(traco, 0.1, 0.3)
    assert antes == (pytest.approx(0.15), pytest.approx(0.25))
    recortar(janela, qtbot, janela.area.recortar())
    assert widget.janela_de_tempo() == (pytest.approx(0.0), pytest.approx(0.2))
    assert widget.regiao_do_traco(traco, 0.0, 0.2) == (pytest.approx(0.05), pytest.approx(0.15))
    assert widget.regiao_do_traco(comum, 0.0, 0.2) == (0.0, pytest.approx(0.2))
    janela.projeto.pilha.undo()
    assert widget.regiao_do_traco(traco, 0.1, 0.3) == (pytest.approx(0.15), pytest.approx(0.25))


def test_um_trecho_sem_dados_diz_por_que(janela, qtbot, tmp_path):
    abrir(janela, qtbot, tmp_path / "d", "a.bin")
    dialogo = janela.area.recortar()
    for de, ate, motivo in (("2 s", "3 s", "não tem amostras"), ("0", "9 s", "captura inteira")):
        dialogo.de.setText(de)
        dialogo.de.editingFinished.emit()
        dialogo.ate.setText(ate)
        dialogo.ate.editingFinished.emit()
        assert motivo in dialogo.aviso.text() and not dialogo.recortar.isEnabled()
    dialogo.reject()
    assert janela.area.dialogo_de_recortar is None


def test_o_original_so_vai_para_a_lixeira_quando_pedido(janela, qtbot, tmp_path, monkeypatch):
    (fonte,), vista, _widget = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    lixeira = tmp_path / "lixeira"
    lixeira.mkdir()

    def mandar(caminho):
        caminho.rename(lixeira / caminho.name)
        return True

    monkeypatch.setattr(rec, "mandar_para_a_lixeira", mandar)
    dialogo = janela.area.recortar()
    dialogo.ate.setText("0,25")
    dialogo.ate.editingFinished.emit()
    dialogo.lixeira.setChecked(True)
    nova = recortar(janela, qtbot, dialogo)
    qtbot.waitUntil(lambda: (lixeira / "a.bin").exists(), timeout=ESPERA_MS)
    assert not fonte.caminho.exists()
    # O Desfazer a devolve como ausente; localizada, volta com os traços.
    janela.projeto.pilha.undo()
    (de_volta,) = janela.projeto.fontes
    assert de_volta.esta_ausente and de_volta.id == fonte.id and len(vista.tracos) == 2
    janela.projeto.pilha.redo()
    assert janela.projeto.fontes == (nova,)


def test_o_original_que_outra_captura_usa_fica(janela, qtbot, tmp_path):
    from sh_analyzer_gui.dados.captura import abrir_fonte
    from sh_analyzer_gui.modelo.objetos import FonteDoProjeto

    (fonte,), _vista, _widget = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    janela.projeto._inserir_fonte(FonteDoProjeto(abrir_fonte(fonte.caminho)))
    dialogo = janela.area.recortar()
    assert not dialogo.lixeira.isEnabled() and "outra captura" in dialogo.lixeira.toolTip()
    dialogo.reject()


def test_o_projeto_salvo_com_o_recorte_abre_sem_o_original(janela, qtbot, tmp_path):
    (fonte,), _vista, widget = abrir(janela, qtbot, tmp_path / "d", "a.bin")
    widget.mostrar_tempo(0.1, 0.2)
    dialogo = janela.area.recortar()
    dialogo._destino_escolhido = tmp_path / "recorte"
    dialogo._atualizar()
    recortar(janela, qtbot, dialogo)
    projeto = tmp_path / "p.shproj"
    assert janela.controle.salvar_como(projeto)
    fonte.caminho.unlink()
    assert janela.controle.abrir(projeto)
    (aberta,) = janela.projeto.fontes
    assert not aberta.esta_ausente and aberta.caminho == tmp_path / "recorte.bin"
    assert len(aberta.canais[0].amostras) == 20_000


def test_sem_vista_de_tempo_o_recorte_explica(janela, qtbot):
    assert janela.area.recortar() is None
    assert not janela.acoes["recortar"].isEnabled()
