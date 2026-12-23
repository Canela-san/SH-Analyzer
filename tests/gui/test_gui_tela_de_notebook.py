"""A janela em tela de notebook (GAR-02 do docs/plan-v1.5.md): com cada aba aberta uma vez, nenhum painel fica sobre outro,
nenhum texto sai cortado, e os números de todas as telas saem escritos do mesmo jeito (DEF-12)."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from fotografar import Fotografo  # noqa: E402
from PySide6.QtWidgets import QLabel, QTabWidget, QWidget  # noqa: E402
from sh_analyzer_gui import idioma  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE  # noqa: E402
from textos_cortados import cortados, numeros_mal_escritos, paineis_cobertos  # noqa: E402

LARGURAS = (1280, 1366, 1536)


@pytest.fixture(params=["pt-BR", "en"])
def fotografo(request, qapp, config_limpa, monkeypatch):
    monkeypatch.setenv(idioma.VARIAVEL_DO_IDIOMA, request.param)
    f = Fotografo()
    f.janela.controle.dialogos = DialogosFalsos()
    assert idioma.idioma_atual() == request.param
    yield f
    f.fechar()
    idioma.instalar(qapp, "pt-BR")


def test_nada_se_cobre_nem_sai_cortado_nem_mal_escrito(fotografo):
    janela, ruins, em_portugues = fotografo.janela, [], idioma.idioma_atual() == "pt-BR"

    def ver(cena: str) -> None:
        fotografo.assentar(4)
        achados = [*paineis_cobertos(janela.estudio), *cortados(janela), *numeros_mal_escritos(janela, em_portugues)]
        if cena.startswith("figuras") and janela.figuras.pagina.folha.imagem is None:
            achados.append("a página vazia (DEF-22: a foto dela não protegia esta tela)")
        ruins.extend(f"{cena}: {o}" for o in achados)

    janela.mostrar_area(AREA_ANALISE)
    janela.area.ativar_vista(fotografo.vistas["tempo"])
    abas = janela.dock_inferior.findChild(QTabWidget)
    for largura in LARGURAS:
        janela.resize(largura, 800)
        for i in [*range(abas.count()), 0]:  # e de volta à primeira: a janela não guarda o aperto de uma aba
            abas.setCurrentIndex(i)
            ver(f"{largura}, a aba {abas.tabText(i)}")
    janela.resize(LARGURAS[0], 800)
    janela.inspetor.mostrar("fonte", janela.projeto.fontes[0])
    ver("a captura no inspetor")
    for cena, mostrar in sorted(fotografo.cenas(), key=lambda c: c[0].startswith("figuras")):  # as figuras por último
        mostrar()
        ver(cena)
    assert janela.figuras.pagina.folha.elemento is not None  # a última cena: um elemento escolhido
    assert not ruins, "\n".join(dict.fromkeys(ruins))


@pytest.mark.parametrize(
    ("texto", "mal"),
    [
        ("−0,00 V", True),
        ("-0 ± 17 mA", True),
        ("a média: -0 V", True),
        ("−0,5 V", False),
        (
            "/tmp/sh-analyzer-dados-0fzbiwx5/lab/2026-12-23",
            False,
        ),  # a pasta sorteada do teste, lida como "-0" (23/12/2026)
    ],
)
def test_o_conferidor_nao_le_um_numero_no_nome_de_uma_pasta(qtbot, texto, mal):
    raiz = QWidget()
    qtbot.addWidget(raiz)
    QLabel(texto, raiz)
    raiz.show()
    assert bool(numeros_mal_escritos(raiz)) == mal, texto
