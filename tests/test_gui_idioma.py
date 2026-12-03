"""O idioma da interface (docs/gui-plano-v1.1.md, F.1): o dicionário do inglês cobre o código, o tradutor do Qt
devolve o texto original quando falta a tradução, a escolha nas Configurações, o separador decimal e o guia."""

from __future__ import annotations

import json
import re

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from sh_analyzer_gui import ajuda, idioma, preferencias  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402

_MARCAS = re.compile(r"\{[^{}]*\}|%[dmYHM]")


def _dicionario() -> dict[str, str]:
    with (idioma.pasta_das_traducoes() / "en.json").open(encoding="utf-8") as f:
        return json.load(f)


def test_o_dicionario_cobre_todo_texto_do_codigo():
    """Todo texto que o código passa pela tradução (ou marca com N_) tem a versão em inglês."""
    en = _dicionario()
    faltam = {texto: arquivos[0] for texto, arquivos in idioma.textos_do_codigo().items() if texto not in en}
    assert not faltam, f"{len(faltam)} textos sem tradução, por exemplo: {list(faltam.items())[:5]}"


def test_as_traducoes_guardam_as_marcas_de_formatacao():
    """O {} e o {0} de cada texto chegam iguais à tradução (um a menos quebraria o .format), e nada fica vazio."""
    ruins = [(pt, en) for pt, en in _dicionario().items()
             if not en.strip() or sorted(_MARCAS.findall(pt)) != sorted(_MARCAS.findall(en))]
    # O <data> do nome das cópias do uEnv.txt vira <date>: o resto tem as mesmas marcas.
    assert not ruins, ruins[:5]


@pytest.fixture
def ingles(qapp):
    criar_aplicacao([])
    idioma.instalar(qapp, "en")
    yield qapp
    idioma.instalar(qapp, "pt-BR")


def test_o_ingles_traduz_e_o_que_falta_fica_em_portugues(ingles):
    assert QCoreApplication.translate("Qualquer", "Abrir projeto") == "Open project"
    assert idioma.t("Análise") == "Analysis" and idioma.idioma_atual() == "en"
    # Sem a tradução, o Qt mostra o original (o tradutor devolve o nulo: um "" apagaria o texto da janela).
    assert QCoreApplication.translate("Qualquer", "um texto que o dicionário não tem") == \
        "um texto que o dicionário não tem"
    assert idioma.t("outro texto sem tradução") == "outro texto sem tradução"


def test_a_janela_em_ingles(ingles, qtbot, config_limpa):
    from sh_analyzer_gui.janela import JanelaPrincipal

    j = JanelaPrincipal()
    qtbot.addWidget(j)
    assert [b.text() for b in j.barra.areas._grupo.buttons()] == ["Analysis", "Figures", "Acquisition"]
    assert ajuda.caminho_do_guia().name == "gui-guide.en.md"
    j.close()


def test_o_pseudo_idioma_marca_os_textos(qapp):
    idioma.instalar(qapp, idioma.PSEUDO)
    try:
        texto = QCoreApplication.translate("Qualquer", "Abrir projeto")
        assert texto.startswith("[Abrir projeto") and texto.endswith("~]")
    finally:
        idioma.instalar(qapp, "pt-BR")


def test_a_escolha_nas_configuracoes_vale_ao_reabrir(qapp, config_limpa, monkeypatch):
    monkeypatch.delenv(idioma.VARIAVEL_DO_IDIOMA, raising=False)
    idioma.mudar_idioma("pt-BR")
    assert idioma.escolha_gravada() == "pt-BR" and not idioma.muda_ao_reabrir()
    idioma.mudar_idioma("en")
    assert idioma.idioma_efetivo() == "en" and idioma.muda_ao_reabrir()
    with pytest.raises(ValueError):
        idioma.mudar_idioma("fr")


def test_o_seletor_das_configuracoes(janela_de_configuracoes, monkeypatch):
    monkeypatch.delenv(idioma.VARIAVEL_DO_IDIOMA, raising=False)
    dialogo = janela_de_configuracoes
    caixa = dialogo.idioma
    assert [caixa.itemData(i) for i in range(caixa.count())] == list(idioma.IDIOMAS)
    caixa.setCurrentIndex(caixa.findData("en"))
    caixa.activated.emit(caixa.currentIndex())
    assert idioma.escolha_gravada() == "en" and not dialogo.reabrir.isHidden()


@pytest.fixture
def janela_de_configuracoes(qtbot, config_limpa):
    from sh_analyzer_gui.janela import JanelaPrincipal

    criar_aplicacao([])
    j = JanelaPrincipal()
    qtbot.addWidget(j)
    dialogo = j.abrir_configuracoes("aparencia")
    yield dialogo
    dialogo.close()
    j.close()


def test_o_separador_decimal_segue_o_idioma(qapp, config_limpa, monkeypatch):
    """Com o ``qapp``: mudar o separador reaplica o tema, que pede a QApplication (sozinho, o teste falhava, e o
    ponto ficava para os seguintes do mesmo processo)."""
    monkeypatch.setenv(idioma.VARIAVEL_DO_IDIOMA, "en")
    assert preferencias.separador_salvo() == "."
    monkeypatch.setenv(idioma.VARIAVEL_DO_IDIOMA, "pt-BR")
    assert preferencias.separador_salvo() == ","
    try:
        preferencias.mudar_separador(".")            # o gravado ganha do idioma
        assert preferencias.separador_salvo() == "."
    finally:
        preferencias.mudar_separador(",")


def test_os_dois_guias_tem_as_mesmas_secoes():
    pt = [s.id for s in ajuda.ler_guia(ajuda.caminho_do_guia("pt-BR"))]
    en = [s.id for s in ajuda.ler_guia(ajuda.caminho_do_guia("en"))]
    assert ajuda.caminho_do_guia("en").name == "gui-guide.en.md" and pt == en and len(pt) > 20
