"""A página da figura aparece na hora (FIG-08, DEF-05 do docs/plan-v1.5.md): a folha em branco, com a forma dos painéis, no
tamanho certo, até o desenho chegar; e o Matplotlib preparado com o programa parado. A primeira figura ficava de 0,8 a 3,4 s
numa área vazia, sem dizer que estava desenhando (v1.4.7). Sem tela."""

import subprocess
import sys
from typing import cast

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import FS_TOTAL_2CH, escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.dados.desenho import aquecimento  # noqa: E402
from sh_analyzer_gui.janela import AREA_FIGURAS, JanelaPrincipal  # noqa: E402
from sh_analyzer_gui.servicos.ociosidade import QuandoParado  # noqa: E402

ESPERA_MS = 20_000


@pytest.fixture
def janela(qapp, config_limpa, tmp_path):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    t = np.arange(8000) / (FS_TOTAL_2CH / 2)
    x = np.sin(2 * np.pi * 60 * t)
    (fonte,) = j.controle.abrir_capturas([escrever_bin(tmp_path / "x.bin", [x, x], versao=9)])
    j.area.plotar_canal(fonte, 0)
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def _cor(folha, x: float, y: float) -> str:
    return folha.grab().toImage().pixelColor(round(x), round(y)).name()


def test_a_folha_em_branco_aparece_antes_do_desenho(janela, qtbot):
    janela.mostrar_area(AREA_FIGURAS)
    area = janela.figuras
    area.nova_figura()
    folha = area.pagina.folha
    assert folha.imagem is None and folha.esperando and folha.isVisible()  # na mesma hora do clique
    figura = area.figura
    assert folha.width() / folha.height() == pytest.approx(figura.largura_mm / figura.altura_mm, rel=0.02)
    assert _cor(folha, 3, 3) == "#ffffff"  # o papel, também no tema escuro
    meio = {_cor(folha, folha.width() / 2, folha.height() * f) for f in np.linspace(0.2, 0.8, 25)}
    assert len(meio) > 1  # a forma do painel que vem
    tamanho = folha.size()
    qtbot.waitUntil(lambda: folha.imagem is not None, timeout=ESPERA_MS)
    assert not folha.esperando and (folha.size() - tamanho).width() in (-1, 0, 1)  # o desenho entra no mesmo lugar


def test_mudar_a_figura_nao_pisca_a_folha_em_branco(janela, qtbot):
    janela.mostrar_area(AREA_FIGURAS)
    area = janela.figuras
    area.nova_figura()
    folha = area.pagina.folha
    qtbot.waitUntil(lambda: folha.imagem is not None, timeout=ESPERA_MS)
    antes = folha.imagem
    with qtbot.waitSignal(area.desenhada, timeout=ESPERA_MS):
        area.pedir_desenho()
        assert folha.imagem is antes and not folha.esperando  # a de antes fica até a nova chegar


def test_o_aquecimento_carrega_o_matplotlib_uma_vez_em_partes():
    """Num processo limpo: cada parte é pequena, e a última deixa o primeiro desenho pronto para sair."""
    codigo = """
import sys
from sh_analyzer_gui.dados.desenho import aquecimento as a
assert "matplotlib" not in sys.modules
partes = 0
while a.proxima_parte():
    partes += 1
assert partes >= 3 and "matplotlib.backends.backend_agg" in sys.modules and a.pronto()
assert not a.proxima_parte()
a.garantir()
"""
    subprocess.run([sys.executable, "-c", codigo], check=True, timeout=120)


def test_so_trabalha_com_o_programa_parado(qapp, qtbot):
    parado, feitas = [False], []

    def parte() -> bool:
        feitas.append(1)
        return len(feitas) < 3

    quando = QuandoParado(parte, esta_parado=lambda: parado[0], intervalo_ms=10)
    quando.comecar()
    qtbot.wait(80)
    assert not feitas  # alguém está usando
    parado[0] = True
    qtbot.waitUntil(lambda: len(feitas) == 3, timeout=3000)
    qtbot.wait(60)
    assert len(feitas) == 3 and not quando.ligado  # acabou: não olha mais nada


def test_o_desenho_garante_o_aquecimento(monkeypatch):
    """Quem abre as Figuras antes de o programa parar não disputa a importação com a outra thread."""
    chamadas = []
    monkeypatch.setattr(aquecimento, "garantir", lambda: chamadas.append(1))
    from sh_analyzer_gui.dados import desenho_da_figura as d
    from sh_analyzer_gui.dados import figura as fig

    f = fig.nova("f", "F", id_do_painel="a")
    d.desenhar(f, {}, cast(d.DadosDaFigura, object()), dpi=50, exato=False)
    assert chamadas
