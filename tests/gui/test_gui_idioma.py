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
    ruins = [
        (pt, en)
        for pt, en in _dicionario().items()
        if not en.strip() or sorted(_MARCAS.findall(pt)) != sorted(_MARCAS.findall(en))
    ]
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
    assert (
        QCoreApplication.translate("Qualquer", "um texto que o dicionário não tem")
        == "um texto que o dicionário não tem"
    )
    assert idioma.t("outro texto sem tradução") == "outro texto sem tradução"


def test_a_janela_em_ingles(ingles, qtbot, config_limpa):
    from sh_analyzer_gui.janela import JanelaPrincipal

    j = JanelaPrincipal()
    qtbot.addWidget(j)
    assert [b.text() for b in j.barra.areas._grupo.buttons()] == ["Analysis", "Figures", "Acquisition"]
    assert ajuda.caminho_do_guia().name == "gui-guide.en.md"
    j.close()


_ACENTOS = re.compile(r"[áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]")
_PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]{4,}")
_CODIGO = re.compile(r"`[^`]*`|--[\w-]+")


def _palavras_so_do_portugues(en: dict[str, str]) -> set[str]:
    """As palavras (de 4 letras ou mais) dos textos em português do catálogo que nenhuma tradução usa (fora das
    opções da linha de comando, como o ``--canais``, e do código entre crases)."""
    ingles = {p.lower() for v in en.values() for p in _PALAVRA.findall(_CODIGO.sub(" ", v))}
    return {p.lower() for k in en for p in _PALAVRA.findall(k)} - ingles


def _textos_visiveis(janela) -> dict[str, str]:
    """Cada pedaço de texto que a janela mostra agora (os rótulos, os botões, as abas, os campos, as dicas, as
    linhas das listas e das árvores, os textos dos gráficos), com o widget de onde veio."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QAbstractButton,
        QAbstractItemView,
        QComboBox,
        QGraphicsTextItem,
        QGraphicsView,
        QGroupBox,
        QLabel,
        QLineEdit,
        QTabBar,
        QWidget,
    )

    saida: dict[str, str] = {}

    def por(texto, widget) -> None:
        for parte in re.split(r"[\n·|]", re.sub(r"<[^>]+>", "\n", str(texto or ""))):
            if parte.strip():
                saida.setdefault(parte.strip(), f"{type(widget).__name__} {widget.objectName()}")

    def colunas(modelo, pai) -> int:
        try:
            return modelo.columnCount(pai)
        except TypeError:  # o columnCount de um modelo de lista é privado no PySide6
            return 1

    def linhas(widget, modelo, pai, nivel=0) -> None:
        for r in range(modelo.rowCount(pai)):
            for c in range(colunas(modelo, pai)):
                indice = modelo.index(r, c, pai)
                por(modelo.data(indice, Qt.ItemDataRole.DisplayRole), widget)
                por(modelo.data(indice, Qt.ItemDataRole.ToolTipRole), widget)
            if nivel < 3:
                linhas(widget, modelo, modelo.index(r, 0, pai), nivel + 1)

    for w in janela.findChildren(QWidget):
        if not w.isVisible():
            continue
        por(w.toolTip(), w)
        if isinstance(w, QLabel | QAbstractButton):
            por(w.text(), w)
        elif isinstance(w, QGroupBox):
            por(w.title(), w)
        elif isinstance(w, QLineEdit):
            por(w.placeholderText(), w)
        elif isinstance(w, QComboBox):
            por(w.currentText(), w)
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                por(w.tabText(i), w)
        if isinstance(w, QAbstractItemView) and w.model() is not None:
            linhas(w, w.model(), w.rootIndex())
            for c in range(colunas(w.model(), w.rootIndex())):
                por(w.model().headerData(c, Qt.Orientation.Horizontal), w)
        if isinstance(w, QGraphicsView) and w.scene() is not None:
            for item in w.scene().items():
                if isinstance(item, QGraphicsTextItem) and item.isVisible():
                    por(item.toPlainText(), w)
    return saida


def test_a_janela_em_ingles_sem_portugues(ingles, qtbot, config_limpa):
    """UX-01 (docs/master-plan.md): a janela em inglês com uma captura aberta, o sinal e o espectro dela, percorrida
    nas três áreas, nas vistas, no inspetor de cada item da árvore e no de um traço. Nenhum texto visível pode ser um
    texto em português do catálogo, ter acento ou ter uma palavra que só o português usa. Os dados da captura (o
    nome, o título, a descrição e o comando gravados nela) ficam como foram escritos."""
    from dialogos_falsos import DialogosFalsos
    from PySide6.QtWidgets import QTreeView
    from sh_analyzer_gui.areas.analise.vista_espectro import VistaDeEspectro
    from sh_analyzer_gui.janela import AREA_ANALISE, AREA_AQUISICAO, AREA_FIGURAS, JanelaPrincipal
    from vistas_dos_testes import widget_da_vista

    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1440, 900)
    j.show()
    qtbot.waitExposed(j)
    try:
        j.abrir_o_exemplo()
        fonte = j.projeto.fontes[0]
        qtbot.waitUntil(lambda: fonte.integridade == "confere", timeout=20_000)
        for canal in fonte.canais:  # a corrente e a tensão (os rótulos dos eixos de cada uma)
            j.area.plotar_canal(fonte, canal.numero)
        j.area.abrir_espectro()
        cab = fonte.fonte.captura.cabecalho
        dados = [
            str(fonte.caminho),
            fonte.caminho.name,
            fonte.caminho.stem,
            fonte.nome,
            cab.titulo,
            cab.descricao,
            f"ler_adc {cab.linha_de_comando}",
        ]
        en = _dicionario()
        traducoes = set(en.values())
        so_do_portugues = _palavras_so_do_portugues(en)
        achados: dict[str, str] = {}

        def olhar(onde: str) -> None:
            qtbot.wait(50)
            for texto, widget in _textos_visiveis(j).items():
                limpo = texto
                for dado in sorted(filter(None, dados), key=len, reverse=True):
                    limpo = limpo.replace(dado, " ")
                palavras = [p for p in _PALAVRA.findall(limpo) if p.lower() in so_do_portugues]
                if (texto in en and texto not in traducoes) or _ACENTOS.search(limpo) or palavras:
                    achados.setdefault(texto, f"{onde}: {widget} {palavras[:3]}")

        espectro = next(v for v in j.projeto.vistas if v.tipo != "tempo")
        qtbot.waitUntil(
            lambda: any(r.espectro is not None for r in widget_da_vista(j, VistaDeEspectro, espectro).resultados),
            timeout=20_000,
        )
        for vista in list(j.projeto.vistas):
            j.area.ativar_vista(vista)
            olhar(f"a vista {vista.nome}")
        tempo = next(v for v in j.projeto.vistas if v.tipo == "tempo")
        j.area.ativar_vista(tempo)
        j.selecao.definir([tempo.tracos[0]])
        olhar("o inspetor do traço")
        arvore = j.findChild(QTreeView, "arvore_projeto")
        modelo = arvore.model()

        def indices(pai, nivel=0):
            for r in range(modelo.rowCount(pai)):
                indice = modelo.index(r, 0, pai)
                yield indice
                if nivel < 2:
                    yield from indices(indice, nivel + 1)

        for indice in list(indices(arvore.rootIndex())):
            arvore.setCurrentIndex(indice)
            olhar(f"a árvore em {indice.data()}")
        for area in (AREA_FIGURAS, AREA_AQUISICAO, AREA_ANALISE):
            j.mostrar_area(area)
            olhar(f"a área {area}")
        assert not achados, "\n".join(f"{texto!r} ({onde})" for texto, onde in achados.items())
    finally:
        j.projeto.pilha.setClean()
        j.close()
        j.deleteLater()


def test_as_grandezas_do_catalogo_de_unidades_tem_traducao():
    """As grandezas das unidades (dados/unidades.py, sem Qt e sem o idioma) aparecem nos eixos: cada uma no en.json."""
    from sh_analyzer_gui.dados import unidades

    en = _dicionario()
    assert not {u.grandeza for u in unidades.CATALOGO} - set(en)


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
        preferencias.mudar_separador(".")  # o gravado ganha do idioma
        assert preferencias.separador_salvo() == "."
    finally:
        preferencias.mudar_separador(",")


def test_os_dois_guias_tem_as_mesmas_secoes():
    pt = [s.id for s in ajuda.ler_guia(ajuda.caminho_do_guia("pt-BR"))]
    en = [s.id for s in ajuda.ler_guia(ajuda.caminho_do_guia("en"))]
    assert ajuda.caminho_do_guia("en").name == "gui-guide.en.md" and pt == en and len(pt) > 20
