"""O contrato comum das vistas (EST-02 do docs/master-plan.md, ``areas/analise/vista_base.py``): uma vista de cada
tipo do registro, aberta pela janela, cumpre o mesmo contrato (o tipo, a barra, o estado salvo, as anotações, a
imagem que se exporta e a ajuda). Um tipo registrado depois entra aqui sozinho. Sem tela."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from PySide6.QtWidgets import QWidget  # noqa: E402
from sh_analyzer_gui.areas.analise.anotacoes import AnotacoesDaVista  # noqa: E402
from sh_analyzer_gui.areas.analise.vista_base import MEMBROS_DO_CONTRATO, VistaBase  # noqa: E402
from sh_analyzer_gui.componentes.barra_da_vista import BarraDaVista  # noqa: E402
from sh_analyzer_gui.dados import tipos_de_vista  # noqa: E402
from test_gui_vista_tempo import abrir, captura, janela  # noqa: E402,F401


def _abrir_cada_tipo(j, fonte):
    """Uma vista de cada tipo registrado: o tempo pelo canal, a sonda pelos perfis, o resto pelas análises."""
    j.area.plotar_canal(fonte, 0)
    tempo = j.vista_ativa()
    vistas = {"tempo": tempo}
    for tipo in tipos_de_vista.IDS:
        if tipo == "tempo":
            continue
        j.area.ativar_vista(tempo)
        vistas[tipo] = j.area.abrir_perfis() if tipo == "sonda" else j.area.abrir_analise(tipo)
    return vistas


def test_toda_vista_registrada_cumpre_o_contrato(janela, qtbot, tmp_path):  # noqa: F811
    fonte = abrir(janela, qtbot, captura(tmp_path))
    vistas = _abrir_cada_tipo(janela, fonte)
    assert set(vistas) == set(tipos_de_vista.IDS)
    for tipo, vista in vistas.items():
        w = janela.area.widget_da_vista(vista)
        assert isinstance(w, VistaBase), tipo
        assert all(hasattr(w, m) for m in MEMBROS_DO_CONTRATO), (
            tipo,
            [m for m in MEMBROS_DO_CONTRATO if not hasattr(w, m)],
        )
        assert w.vista is vista and w.tipo == vista.tipo == tipo
        assert isinstance(getattr(w, "barra", None), BarraDaVista), tipo
        assert w.secao_da_ajuda == tipos_de_vista.SECOES_DA_AJUDA[tipo]
        anotacoes = w.anotacoes_da_vista()
        assert anotacoes is None or isinstance(anotacoes, AnotacoesDaVista), tipo
        imagem = w.widget_da_imagem()
        assert isinstance(imagem, QWidget) and not imagem.grab().isNull(), tipo
        assert callable(w.soltar) and callable(w.emitir_regiao), tipo
    # As vistas de tempo e de espectro têm anotações; as ligadas não (ainda).
    assert janela.area.widget_da_vista(vistas["tempo"]).anotacoes_da_vista() is not None
    assert janela.area.widget_da_vista(vistas["espectro"]).anotacoes_da_vista() is not None


def test_as_vistas_de_tempo_e_de_espectro_ficaram_em_partes():
    """EST-02: nenhum dos dois módulos passa de 600 linhas (as partes: a barra, a interação, os pedidos e o
    desenho, em ``partes_do_tempo/`` e ``partes_do_espectro/``)."""
    from pathlib import Path

    import sh_analyzer_gui.areas.analise as analise

    pasta = Path(analise.__file__).parent
    arquivos = [
        pasta / "vista_tempo.py",
        pasta / "vista_espectro.py",
        *sorted((pasta / "partes_do_tempo").glob("*.py")),
        *sorted((pasta / "partes_do_espectro").glob("*.py")),
    ]
    for arquivo in arquivos:
        assert len(arquivo.read_text(encoding="utf-8").splitlines()) <= 600, arquivo.name
