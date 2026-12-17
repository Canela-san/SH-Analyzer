"""O Parquet e o TDMS (CIE-10): a ida e volta pela exportação e pela importação, os arquivos de outros programas e o aviso
de quem não tem a biblioteca."""

import sys

import numpy as np
import pytest
from sh_analyzer_gui.dados import exportar_dados as ed
from supraharmonicos import importacao as imp
from supraharmonicos import interoperabilidade as inter
from supraharmonicos.erros import ErroSHAN

N, FS = 10_000, 50_000.0


def trecho() -> ed.TrechoDeDados:
    codigos = (9000 * np.sin(2 * np.pi * 60 * np.arange(N) / FS)).astype(np.int16)
    return ed.recortar(
        [
            ed.ColunaDeDados("V", codigos, FS, escala=2.5e-4, deslocamento=0.1, unidade="V", grandeza="tensao"),
            ed.ColunaDeDados("V", codigos // 2, FS, escala=1e-3, unidade="A", grandeza="corrente"),  # o nome se repete
        ]
    )


@pytest.mark.parametrize("crus", [False, True])
@pytest.mark.parametrize(("formato", "modulo"), [("parquet", "pyarrow"), ("tdms", "nptdms")])
def test_a_ida_e_volta(tmp_path, formato, modulo, crus):
    pytest.importorskip(modulo)
    assert formato in ed.formatos()
    t, destino = trecho(), tmp_path / f"d{ed.FORMATOS[formato].extensao}"
    ed.exportar(t, destino, ed.OpcoesDosDados(formato, crus=crus), proveniencia={"x": 1}, linhas_por_bloco=999)
    lido = imp.ler(destino)
    assert lido.taxa_hz == pytest.approx(FS) and lido.n_amostras == N
    assert [(c.nome, c.unidade) for c in lido.canais] == [("V", "V"), ("V (2)", "A")]
    for k, canal in enumerate(lido.canais):
        np.testing.assert_allclose(canal.valores[:], t.coluna(k, 0, N, crus=False), rtol=0, atol=1e-12)
    captura = imp.gravar_como_captura(lido, tmp_path / "importada.h5")
    assert captura is None or (tmp_path / "importada.h5").is_file()


def test_um_parquet_de_outro_programa(tmp_path):
    pa, pq = pytest.importorskip("pyarrow"), pytest.importorskip("pyarrow.parquet")
    t = np.arange(1000) / 10_000
    tabela = pa.table({"nota": ["x"] * 1000, "time": t, "v": np.sin(t), "i": np.arange(1000)})
    pq.write_table(tabela, tmp_path / "a.parquet")
    lido = imp.ler(tmp_path / "a.parquet")  # a taxa, da coluna de tempo; o texto fica de fora
    assert lido.taxa_hz == pytest.approx(10_000) and [c.nome for c in lido.canais] == ["v", "i"]
    instantes = pa.array((t * 1e9).astype("datetime64[ns]"))
    pq.write_table(pa.table({"quando": instantes, "v": np.sin(t)}), tmp_path / "b.parquet")
    assert imp.ler(tmp_path / "b.parquet").taxa_hz == pytest.approx(10_000)
    pq.write_table(pa.table({"v": np.sin(t)}), tmp_path / "c.parquet")
    with pytest.raises(ErroSHAN, match="não diz a taxa"):
        imp.ler(tmp_path / "c.parquet")
    assert imp.ler(tmp_path / "c.parquet", taxa_hz=5e3).taxa_hz == 5e3
    (tmp_path / "d.parquet").write_bytes(b"nada")
    with pytest.raises(ErroSHAN, match="não é um Parquet"):
        imp.ler(tmp_path / "d.parquet")


def test_um_tdms_do_labview(tmp_path):
    tdms = pytest.importorskip("nptdms")
    onda = {"wf_increment": 1e-4, "unit_string": "A"}
    with tdms.TdmsWriter(str(tmp_path / "a.tdms")) as w:
        w.write_segment(
            [
                tdms.ChannelObject("G", "corrente", np.arange(500.0), properties=onda),
                tdms.ChannelObject("G", "curto", np.arange(5.0), properties=onda),
                tdms.ChannelObject("G", "nomes", ["a", "b", "c"]),
            ]
        )
    lido = imp.ler(tmp_path / "a.tdms")
    assert lido.taxa_hz == pytest.approx(1e4) and [(c.nome, c.unidade) for c in lido.canais] == [("corrente", "A")]
    assert "de fora" in lido.avisos[0]
    (tmp_path / "b.tdms").write_bytes(b"nada")
    with pytest.raises(ErroSHAN, match="nenhum canal numérico|não é um TDMS"):
        imp.ler(tmp_path / "b.tdms")


@pytest.mark.parametrize(("formato", "modulo"), [("parquet", "pyarrow"), ("tdms", "nptdms")])
def test_sem_a_biblioteca_diz_como_instalar(tmp_path, monkeypatch, formato, modulo):
    for nome in [m for m in sys.modules if m.split(".")[0] == modulo]:
        monkeypatch.delitem(sys.modules, nome)
    monkeypatch.setitem(sys.modules, modulo, None)
    (tmp_path / f"a.{formato}").write_bytes(b"x")
    with pytest.raises(ErroSHAN, match=f"uv sync --extra {formato}"):
        imp.ler(tmp_path / f"a.{formato}")
    monkeypatch.setattr(inter, "disponivel", lambda _f: False)
    assert formato not in ed.formatos() and "npz" in ed.formatos()
