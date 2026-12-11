"""O "Preparar para publicar…" (CIE-11): o que falta é dito, a pasta sai com o projeto que reabre, e os autores ficam lembrados.
Sem tela."""

import json

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados import publicar as pub  # noqa: E402
from sh_analyzer_gui.janela import JanelaPrincipal  # noqa: E402

FS = 200_000.0


@pytest.fixture
def janela(qapp, config_limpa, qtbot):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.show()
    qtbot.waitExposed(j)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _com_uma_captura(janela, qtbot, tmp_path):
    t = np.arange(100_000) / FS
    caminho = escrever_bin(tmp_path / "rede.bin", [np.sin(2 * np.pi * 60 * t)], canais=(0,), grandezas=(0,),
                           fs_total=200_000, sondas=("",), versao=9)  # fmt: skip
    (fonte,) = janela.controle.abrir_capturas([caminho])
    qtbot.waitUntil(lambda: fonte.piramides is not None, timeout=10_000)
    janela.area.plotar_canal(fonte, 0)


def test_sem_capturas_um_aviso(janela):
    assert janela.preparar_para_publicar() is None


def test_a_pasta_sai_do_dialogo_e_reabre(janela, qtbot, tmp_path):
    _com_uma_captura(janela, qtbot, tmp_path)
    janela.acoes["publicar"].trigger()
    d = janela.dialogo_de_publicar
    assert d.preparar(tmp_path / "x") is None and "falta o título e a descrição e um autor" in d.estado.text()
    d.titulo.setText("Rede de casa")
    d.descricao.setPlainText("Meio segundo da tomada.")
    for c, texto in enumerate(("Ana", "Souza", "0000-0002-1825-0098", "Unicamp")):
        d.autores.item(0, c).setText(texto)
    assert d.preparar(tmp_path / "x") is None and "ORCID" in d.estado.text()
    d.autores.item(0, 2).setText("0000-0002-1825-0097")
    d.por_autor(pub.Autor("", ""))  # uma linha vazia fica de fora
    d.palavras.setText("tomada, , ruído")
    with qtbot.waitSignal(d.pronta, timeout=20_000) as sinal:
        d.preparar(tmp_path / "x")
    (feita,) = sinal.args
    assert "README.md" in d.estado.text() and not d.abrir_a_pasta.isHidden()
    crate = json.loads((feita.pasta / "ro-crate-metadata.json").read_text(encoding="utf-8"))
    raiz = next(e for e in crate["@graph"] if e["@id"] == "./")
    assert raiz["name"] == "Rede de casa" and raiz["keywords"] == "tomada, ruído"

    d.close()
    outro = janela.preparar_para_publicar()  # os autores e as palavras de antes
    assert outro.metadados().autores == (pub.Autor("Ana", "Souza", "0000-0002-1825-0097", "Unicamp"),)
    assert outro.palavras.text() == "tomada, ruído" and outro.titulo.text() == ""
    outro.close()

    janela.projeto.pilha.setClean()
    assert janela.controle.abrir(feita.pasta / "analise.shproj")
    qtbot.waitUntil(lambda: bool(janela.projeto.fontes), timeout=10_000)
    (fonte,) = janela.projeto.fontes
    assert not fonte.esta_ausente and fonte.caminho == feita.pasta / "dados" / "rede.h5"
    assert len(janela.projeto.vistas[0].tracos) == 1
