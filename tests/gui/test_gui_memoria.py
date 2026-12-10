"""O teto de memória (DES-04): o cache dos resultados das vistas, com um orçamento só, e as páginas dos arquivos
mapeados devolvidas ao sistema."""

import sys
from dataclasses import dataclass

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from capturas_sinteticas import escrever_bin  # noqa: E402
from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.dados.mapeados import e_mapeado, soltar_paginas  # noqa: E402
from sh_analyzer_gui.modelo.comandos import MudarOpcoesDaVista  # noqa: E402
from sh_analyzer_gui.servicos.memoria import (  # noqa: E402
    GIB,
    MemoriaDosResultados,
    bytes_de,
    memoria_da_maquina,
    orcamento_padrao,
)
from test_gui_recortar import janela  # noqa: E402, F401


@dataclass(frozen=True)
class Resultado:
    x: np.ndarray
    y: np.ndarray | None = None


def de(bytes_: int) -> Resultado:
    return Resultado(np.zeros(bytes_, np.uint8))


# ------------------------------------------------------------------ o cache


def test_o_orcamento_padrao_e_um_quarto_da_memoria():
    assert [orcamento_padrao(n * GIB) // GIB for n in (2, 4, 8, 12, 15, 16, 64)] == [1, 1, 2, 3, 4, 4, 4]
    assert orcamento_padrao(0) == GIB  # o sistema não diz quanto tem
    assert memoria_da_maquina() > 256 * 1024**2


def test_bytes_de_conta_cada_vetor_uma_vez(tmp_path):
    x = np.zeros(1000)
    assert bytes_de(Resultado(x)) == 8000
    assert bytes_de(Resultado(x, x[::2])) == 8000  # a fatia segura o vetor inteiro, e só uma vez
    assert bytes_de({"a": [Resultado(x), (np.zeros(10),)], "b": "texto", "c": None}) == 8080
    (tmp_path / "v").write_bytes(bytes(800))
    mapeado = np.memmap(tmp_path / "v", mode="r", dtype=np.float64)
    assert bytes_de(Resultado(mapeado[10:20])) == 0


def test_passou_do_teto_sai_o_mais_antigo_que_ninguem_ve(qtbot):
    m = MemoriaDosResultados(1000)
    m.usar("vista", ["a"])
    for chave in "abc":
        m.guardar(chave, de(300))
    assert m.ocupado == 900
    assert m.obter("b") is not None  # o "b" passa a ser o mais recente
    m.guardar("d", de(300))
    assert [c in m for c in "abcd"] == [True, True, False, True] and m.ocupado == 900
    m.guardar("grande", de(5000))  # não cabe nem sozinho: não fica, e não derruba o que está à vista
    assert "grande" not in m and "a" in m and m.ocupado <= 1000
    m.largar("vista")
    m.orcamento = 100
    assert m.ocupado == 0


def test_o_que_esta_a_vista_fica_mesmo_acima_do_teto(qtbot):
    m = MemoriaDosResultados(1000)
    m.usar("vista", ["grande"])
    m.guardar("grande", de(5000))
    assert "grande" in m and m.ocupado == 5000
    with qtbot.waitSignal(m.mudou):
        assert m.limpar() == 0
    m.usar("vista", ["outro"])  # a vista foi para outro trecho
    assert "grande" not in m and m.ocupado == 0


def test_guardar_de_novo_a_mesma_chave_troca_o_valor(qtbot):
    m = MemoriaDosResultados(1000)
    m.guardar("a", de(300))
    m.guardar("a", de(500))
    assert m.ocupado == 500


# ------------------------------------------------------------------ os arquivos mapeados


@pytest.mark.skipif(sys.platform != "linux", reason="lê o /proc/self/statm")
def test_soltar_as_paginas_tira_o_arquivo_da_conta_do_processo(tmp_path):
    def residente() -> int:
        return int(open("/proc/self/statm").read().split()[1]) * 4096

    tamanho = 64 * 1024**2
    (tmp_path / "v").write_bytes(bytes(tamanho))
    vetor = np.memmap(tmp_path / "v", mode="r", dtype=np.uint8)
    vetor.sum()
    cheio = residente()
    soltar_paginas(np.asarray(vetor[10:]))  # uma fatia acha o arquivo
    assert cheio - residente() > 0.9 * tamanho
    assert vetor[::4096].sum() == 0  # e o conteúdo continua lá
    soltar_paginas(np.zeros(10))
    assert e_mapeado(vetor[5:]) and not e_mapeado(np.zeros(3))


# ------------------------------------------------------------------ na janela


def _capturas(pasta, n):
    t = np.arange(20_000) / 200_000
    return [
        escrever_bin(pasta / f"c{k}.bin", [np.sin(2 * np.pi * 60 * t) + k, 0.1 * np.cos(2 * np.pi * 180 * t)])
        for k in range(n)
    ]


def _pronta(w) -> bool:
    return w._tarefa is None and not w._espera.isActive()


def test_quatro_capturas_abertas_nao_passam_do_orcamento(janela, qtbot, tmp_path):  # noqa: F811
    janela.controle.abrir_capturas(_capturas(tmp_path, 4))
    qtbot.waitUntil(lambda: len(janela.projeto.fontes) == 4, timeout=10_000)
    qtbot.waitUntil(lambda: all(f.piramides is not None for f in janela.projeto.fontes), timeout=10_000)
    memoria = janela.memoria
    tetos = []
    for fonte in janela.projeto.fontes:
        for canal in fonte.canais:
            janela.area.plotar_canal(fonte, canal.numero)
        w = janela.area.widget_da_vista(janela.area.abrir_espectro())
        qtbot.waitUntil(lambda w=w: _pronta(w) and bool(w.resultados), timeout=10_000)
        tetos.append(memoria.ocupado)
    assert memoria.ocupado > 0 and tetos == sorted(tetos)
    a_vista = {c for chaves in memoria._em_uso.values() for c in chaves}
    memoria.orcamento = memoria.ocupado // 2
    assert memoria.ocupado <= memoria.orcamento or set(memoria._guardados) <= a_vista
    for vista in [v for v in janela.projeto.vistas if v.tipo == "espectro"]:
        janela.area._fechar_aba(janela.vistas.indexOf(janela.area.widget_da_vista(vista)))
    assert memoria.ocupado <= memoria.orcamento


def test_voltar_a_um_trecho_ja_calculado_e_imediato(janela, qtbot, tmp_path):  # noqa: F811
    janela.controle.abrir_capturas(_capturas(tmp_path, 1))
    qtbot.waitUntil(lambda: janela.projeto.fontes and janela.projeto.fontes[0].piramides is not None, timeout=10_000)
    janela.area.plotar_canal(janela.projeto.fontes[0], 0)
    janela.area.widget_da_vista(janela.projeto.vistas[0]).cursores = [0.01, 0.05]
    for tipo in ("espectro", "histograma"):
        vista = janela.area.abrir_analise(tipo)
        w = janela.area.widget_da_vista(vista)
        qtbot.waitUntil(lambda w=w: _pronta(w) and bool(getattr(w, "resultados", None) or w.resultado), timeout=10_000)
        antes = vista.opcoes
        primeiro = w.resultados[0].espectro if tipo == "espectro" else w.resultado
        outro = "cursores" if antes.trecho == "captura" else "captura"
        janela.projeto.pilha.push(MudarOpcoesDaVista(vista, antes.com(trecho=outro)))
        qtbot.waitUntil(lambda w=w: _pronta(w), timeout=10_000)
        assert (w.resultados[0].espectro if tipo == "espectro" else w.resultado) is not primeiro
        janela.projeto.pilha.undo()
        w._espera.stop()
        w._calcular()
        assert w._tarefa is None  # sem tarefa nova: o resultado de antes, na hora
        assert (w.resultados[0].espectro if tipo == "espectro" else w.resultado) is primeiro


def test_o_teto_nas_configuracoes_e_o_uso_no_painel(janela, qtbot):  # noqa: F811
    uso = janela.painel_inferior.findChild(type(janela.status_tarefa), "uso_da_memoria")
    assert "de" in uso.text() and janela.memoria.orcamento == preferencias.limite("resultados")
    dialogo = janela.abrir_configuracoes("cache")
    dialogo.limites["resultados"].setValue(2)
    assert janela.memoria.orcamento == 2 * GIB == preferencias.limite("resultados")
    janela.memoria.guardar("a", de(4096))
    antes = uso.text()
    dialogo.botoes_de_limpar["resultados"].click()
    assert janela.memoria.ocupado == 0 and uso.text() != antes
    dialogo.close()
