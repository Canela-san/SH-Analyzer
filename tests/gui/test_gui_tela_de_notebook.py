"""A janela em tela de notebook (GAR-02 do docs/plan-v1.5.md): com cada aba aberta uma vez, nenhum painel fica sobre outro, e
nenhum texto sai cortado."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from dialogos_falsos import DialogosFalsos  # noqa: E402
from fotografar import Fotografo  # noqa: E402
from PySide6.QtWidgets import QTabWidget  # noqa: E402
from sh_analyzer_gui import idioma  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE, AREA_FIGURAS  # noqa: E402
from textos_cortados import cortados, paineis_cobertos  # noqa: E402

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


def test_nada_se_cobre_nem_sai_cortado(fotografo):
    janela, ruins = fotografo.janela, []

    def ver(cena: str) -> None:
        fotografo.assentar(4)
        ruins.extend(f"{cena}: {o}" for o in [*paineis_cobertos(janela.estudio), *cortados(janela)])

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
    for cena, mostrar in fotografo.cenas():
        mostrar()
        ver(cena)
    janela.mostrar_area(AREA_FIGURAS)
    for aba in ("painel", "elemento", "exportar"):
        janela.figuras.propriedades.abrir_aba(aba)
        ver(f"Figuras, {aba}")
    assert not ruins, "\n".join(dict.fromkeys(ruins))
