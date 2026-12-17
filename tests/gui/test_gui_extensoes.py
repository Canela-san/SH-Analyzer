"""As extensões na interface (EST-07): desligadas por padrão, com um aviso antes de ligar; a do repositório aparece no menu
das análises, desenha e vai para o script; e um projeto que usa uma desligada abre e não a perde."""

import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from capturas_sinteticas import captura_producao
from sh_analyzer_gui import preferencias
from sh_analyzer_gui.dados import tipos_de_vista
from sh_analyzer_gui.dados.extensoes import OpcoesDaExtensao
from sh_analyzer_gui.dados.script import parametros_da_api
from sh_analyzer_gui.servicos.extensoes import EXEMPLO, servico
from supraharmonicos import api
from test_gui_jornada_estilo import _plotar, janela  # noqa: F401

RAIZ = Path(__file__).resolve().parents[2]
TIPO = "ext_fator_de_crista_robusto"


@pytest.fixture(autouse=True)
def sem_extensoes():
    yield
    servico().descarregar()
    for tipo in [t for t in tipos_de_vista.IDS if t.startswith("ext_")]:
        tipos_de_vista.remover(tipo)


def test_o_exemplo_do_repositorio_e_o_que_vai_no_aplicativo():
    assert EXEMPLO.read_bytes() == (RAIZ / "examples" / "extensions" / "crest_factor.py").read_bytes()


def ligar(j, qtbot, resposta: str | None = "ligar"):
    j.controle.dialogos.perguntar = lambda *_a: resposta
    antes = servico().versao
    ficou = j.ligar_extensoes(True)
    if ficou:
        qtbot.waitUntil(lambda: servico().versao > antes and not servico().carregando, timeout=10_000)
    return ficou


def test_ligar_pergunta_e_carrega(janela, qtbot):  # noqa: F811
    assert not preferencias.extensoes_ligadas() and not janela.menu_das_extensoes.actions()
    servico().criar_o_exemplo()
    (preferencias.pasta_das_extensoes() / "ruim.py").write_text("import nao_existe_mesmo", encoding="utf-8")
    assert not ligar(janela, qtbot, resposta=None) and not preferencias.extensoes_ligadas() and not servico().carregadas
    assert ligar(janela, qtbot) and preferencias.extensoes_ligadas()
    assert [a.text() for a in janela.menu_das_extensoes.actions()] == ["Fator de crista robusto"]
    assert any(a.text() == "Fator de crista robusto" for a in janela.acoes_da_paleta())
    assert "nao_existe_mesmo" in " ".join(a.texto for a, _origem, _n in janela.avisos._avisos)
    janela.abrir_configuracoes("extensoes")
    pagina = janela.dialogo_de_configuracoes.extensoes
    assert pagina.ligadas.isChecked()
    pagina.ligadas.setChecked(False)
    assert (
        not preferencias.extensoes_ligadas() and not janela.menu_das_extensoes.actions() and not api.ANALISES.get(TIPO)
    )


def test_a_vista_da_extensao(janela, qtbot, tmp_path):  # noqa: F811
    captura_producao(tmp_path / "c.bin", dur_s=2.0)
    assert janela.controle.abrir_capturas([tmp_path / "c.bin"])
    (fonte,) = janela.projeto.fontes
    _plotar(janela, fonte, 0)
    preferencias.pasta_das_extensoes().mkdir(parents=True, exist_ok=True)
    shutil.copy(EXEMPLO, preferencias.pasta_das_extensoes())
    assert ligar(janela, qtbot)
    janela.menu_das_extensoes.actions()[0].trigger()
    w = janela.vistas.currentWidget()
    qtbot.waitUntil(lambda: w.resultado is not None, timeout=10_000)
    assert len(w.curvas) == 1 and w.tabela.rowCount() == 3 and len(w.resultado.tabela["instante_s"]) >= 9
    # Um parâmetro refaz a conta, e é um passo do desfazer.
    antes = w.resultado.medidas["fator_medio"][0]
    w._mudar_o_parametro("percentil", 50.0)
    qtbot.waitUntil(lambda: w.resultado.medidas["fator_medio"][0] < 0.95 * antes, timeout=10_000)
    assert parametros_da_api(TIPO, w.vista.opcoes) == {"percentil": 50.0}
    vista = janela.descrever_as_vistas()[w.vista.id]
    (resultado,) = vista.analisar().values()
    assert resultado.medidas["fator_medio"][0] == pytest.approx(w.resultado.medidas["fator_medio"][0])
    janela.projeto.pilha.undo()
    qtbot.waitUntil(lambda: w.resultado.medidas["fator_medio"][0] == antes, timeout=10_000)
    # Desligar: a vista fica e diz o motivo.
    janela.ligar_extensoes(False)
    qtbot.waitUntil(lambda: "não está carregada" in w.erro, timeout=10_000)
    # O projeto salvo abre com elas desligadas, e a vista continua lá.
    assert janela.controle.salvar_como(tmp_path / "p.shproj")
    tipos_de_vista.remover(TIPO)
    assert janela.controle.abrir(tmp_path / "p.shproj")
    assert [v.tipo for v in janela.projeto.vistas] == ["tempo", TIPO]


def test_as_opcoes_vao_e_voltam():
    o = OpcoesDaExtensao(parametros=(("a", 1.5), ("b", "x")))
    assert o.para_dict()["parametros"] == {"a": 1.5, "b": "x"} and OpcoesDaExtensao.de_dict(o.para_dict()) == o
    assert o.com_o_parametro("a", 2).parametros == (("a", 2), ("b", "x"))
    with pytest.raises(ValueError, match="parâmetro inválido"):
        OpcoesDaExtensao(parametros=(("a", [1]),))
