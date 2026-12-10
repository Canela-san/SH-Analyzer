"""O registro único dos tipos de vista (EST-03 do docs/master-plan.md): um tipo novo, registrado num lugar só
(``dados/tipos_de_vista.py``), aparece no menu das análises, abre a vista dele, salva no projeto e volta com ele, e
desenha na figura. Os lugares que tinham a lista à mão (o projeto, a área, os ícones, a ajuda, o inspetor, o menu e as
Figuras) leem o registro. Sem tela."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from dialogos_falsos import DialogosFalsos  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from sh_analyzer_gui.app import criar_aplicacao  # noqa: E402
from sh_analyzer_gui.areas.analise.vistas_de_analise import VistaDeHistograma  # noqa: E402
from sh_analyzer_gui.dados import tipos_de_vista  # noqa: E402
from sh_analyzer_gui.dados.desenho_da_figura import desenhar  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE, AREA_FIGURAS, JanelaPrincipal  # noqa: E402

ESPERA_MS = 30_000
ID = "teste_do_registro"


class VistaDeTeste(VistaDeHistograma):
    """A vista do tipo de teste: a do histograma, com outra classe (a que o registro manda montar)."""


@pytest.fixture
def tipo_registrado():
    tipo = tipos_de_vista.registrar(
        tipos_de_vista.TipoDeVista(
            ID,
            "Vista de teste",
            "regua",
            "histograma",
            VistaDeTeste,
            ".dados.espectros:OpcoesDoHistograma",
            acao="Abrir a vista de teste",
            grupo_do_menu=1,
            desenhista="generico",
        )
    )
    yield tipo
    tipos_de_vista.remover(ID)


@pytest.fixture
def janela(qapp, config_limpa, tipo_registrado):
    criar_aplicacao([], tema="escuro")
    j = JanelaPrincipal()
    j.controle.dialogos = DialogosFalsos()
    j.resize(1400, 900)
    j.show()
    yield j
    j.projeto.pilha.setClean()
    j.close()
    j.deleteLater()


def test_um_tipo_registrado_num_lugar_so_vai_do_menu_ao_projeto_e_a_figura(janela, qtbot, tmp_path):
    fs = 50_000.0
    t = np.arange(int(fs * 0.4)) / fs
    (fonte,) = janela.controle.abrir_capturas(
        [
            escrever_bin(
                tmp_path / "rede.bin",
                [3.0 * np.sin(2 * np.pi * 60 * t)],
                canais=(0,),
                grandezas=(0,),
                sondas=("",),
                versao=9,
            )
        ]
    )
    janela.area.plotar_canal(fonte, 0)

    # O menu: a ação do tipo novo, no grupo das análises, com o nome e o ícone do registro.
    acao = janela.acoes[ID]
    assert acao in janela.menu_de_analises.actions() and acao.text() == "Abrir a vista de teste"
    acao.trigger()
    vista = janela.vista_ativa()
    assert vista.tipo == ID and vista.nome == "Vista de teste"
    widget = janela.area.widget_da_vista(vista)
    assert type(widget) is VistaDeTeste
    qtbot.waitUntil(lambda: widget.resultado is not None, timeout=ESPERA_MS)

    # A figura: o desenhista genérico do registro desenha as barras do histograma.
    assert janela.acoes["figura_da_vista"].isEnabled()
    janela.mostrar_area(AREA_FIGURAS)
    area = janela.figuras
    figura = area.figura_da_vista(vista)
    vistas, colhidos = area._colher(figura)
    eixo = desenhar(figura, vistas, colhidos, dpi=60).mpl.axes[0]
    assert not [x for x in eixo.texts if x.get_text() in ("Sem dados", "Painel vazio")]
    assert sum(isinstance(p, Rectangle) for p in eixo.patches) >= 3

    # O projeto: salvo e aberto de novo, a vista volta com o tipo e a classe do registro.
    janela.mostrar_area(AREA_ANALISE)
    caminho = tmp_path / "registro.shproj"
    assert janela.controle.salvar_como(caminho)
    assert janela.controle.abrir(caminho)
    (de_volta,) = [v for v in janela.projeto.vistas if v.tipo == ID]
    assert type(janela.area.widget_da_vista(de_volta)) is VistaDeTeste
    assert type(de_volta.opcoes).__name__ == "OpcoesDoHistograma"


def test_sem_o_registro_o_tipo_nao_existe(qapp):
    """O registro de um teste não vaza: fora dele, o tipo é desconhecido para o projeto."""
    from sh_analyzer_gui.dados.projeto import TIPOS_DE_VISTA

    assert ID not in TIPOS_DE_VISTA and "histograma" in TIPOS_DE_VISTA
    assert tuple(TIPOS_DE_VISTA)[:2] == ("tempo", "espectro")
