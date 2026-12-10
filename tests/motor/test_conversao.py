"""Conversão .bin <-> .csv e exportação HDF5 (sempre em blocos)."""

import h5py
import numpy as np
import pytest
from capturas_sinteticas import FAIXA, escrever_bin
from supraharmonicos.amostras import converter_para_tensao
from supraharmonicos.cabecalho import CABECALHO_TAMANHO_TOTAL, ler_cabecalho
from supraharmonicos.conversao import converter_arquivo
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.hdf5 import exportar_hdf5

T = np.arange(5000) / 200_000.0
SINAL = [3.0 * np.sin(2 * np.pi * 1000 * T), 1.5 * np.sin(2 * np.pi * 2000 * T)]
PAR = dict(canais=[0, 1], faixas=[FAIXA, FAIXA], ganhos=[1.0, 10.0], offsets=[FAIXA / 2, FAIXA / 2])


def bin_de_teste(tmp_path):
    return escrever_bin(tmp_path / "c.bin", SINAL)


def test_bin_csv_bin_preserva_os_codigos_brutos(tmp_path):
    original = bin_de_teste(tmp_path)
    csv = tmp_path / "c.csv"
    converter_arquivo(
        original, csv, "uint16", 0, None, False, **PAR, tamanho_chunk=777, offset_amostras=CABECALHO_TAMANHO_TOTAL
    )
    volta = tmp_path / "volta.bin"
    converter_arquivo(csv, volta, "uint16", 0, None, False, **PAR, tamanho_chunk=1234)
    esperado = np.fromfile(original, dtype="<u2", offset=CABECALHO_TAMANHO_TOTAL)
    np.testing.assert_array_equal(np.fromfile(volta, dtype="<u2"), esperado)


def test_csv_com_tensao_tem_a_coluna_convertida(tmp_path):
    csv = tmp_path / "c.csv"
    converter_arquivo(
        bin_de_teste(tmp_path),
        csv,
        "uint16",
        0,
        10,
        True,
        **PAR,
        tamanho_chunk=4,
        offset_amostras=CABECALHO_TAMANHO_TOTAL,
    )
    linhas = csv.read_text(encoding="utf-8").splitlines()
    assert "tensao_v" in linhas[0] and len(linhas) == 11


def test_extensao_desconhecida_e_erro_de_dominio(tmp_path):
    with pytest.raises(ErroSHAN, match="extensão '.txt' não reconhecida"):
        converter_arquivo(
            bin_de_teste(tmp_path), tmp_path / "x.txt", "uint16", 0, None, False, **PAR, tamanho_chunk=100
        )


def test_exportacao_hdf5_grava_metadados_e_dados(tmp_path):
    p = bin_de_teste(tmp_path)
    cab = ler_cabecalho(p)
    destino = tmp_path / "c.h5"
    n_linhas, n_canais = exportar_hdf5(
        p,
        destino,
        "uint16",
        [0, 1],
        cab,
        PAR["faixas"],
        PAR["ganhos"],
        PAR["offsets"],
        True,
        CABECALHO_TAMANHO_TOTAL,
        0,
        None,
        tamanho_chunk=999,
        grandeza_por_canal=[0, 1],
        sonda_id_por_canal=["", "sonda_x"],
        versao_codigo="v1.2-3-gabc",
    )
    assert (n_linhas, n_canais) == (5000, 2)
    with h5py.File(destino, "r") as f:
        bruto = f["amostras"][()]
        assert bruto.shape == (5000, 2)
        np.testing.assert_array_equal(bruto.ravel(), np.fromfile(p, dtype="<u2", offset=CABECALHO_TAMANHO_TOTAL))
        # tensao_v = (codigo/65536*faixa - offset) * ganho, por canal
        esperado = (bruto / 65536.0 * FAIXA - FAIXA / 2) * np.array([1.0, 10.0])
        np.testing.assert_allclose(f["tensao_v"][()], esperado, atol=1e-12)
        # DES-03: em float64, bit a bit os números que o aplicativo calcula dos códigos
        assert f["tensao_v"].dtype == np.float64
        for i, ganho in enumerate((1.0, 10.0)):
            conta = converter_para_tensao(bruto[:, i], FAIXA, ganho, "uint16", FAIXA / 2)
            np.testing.assert_array_equal(f["tensao_v"][:, i], conta)
        assert f.attrs["cabecalho_versao"] == 2 and f.attrs["frequencia_hz"] == 400_000
        assert list(f.attrs["canais_ordem"]) == [0, 1]
        assert list(f.attrs["grandeza_por_canal"]) == [0, 1]
        assert [s.decode() for s in f.attrs["sonda_id_por_canal"]] == ["", "sonda_x"]
        # P5: quem abre o .h5 fora do adc_tool sabe que /tensao_v não foi corrigida pela sonda, e de onde ela veio
        assert list(f.attrs["correcao_sonda_aplicada_por_canal"]) == [0, 0]
        assert f["tensao_v"].attrs["correcao_sonda"] == "nenhuma"
        assert f.attrs["frequencia_pru_hz"] == pytest.approx(400_000.0)
        assert (f.attrs["trecho_inicio_amostra_bruta"], f.attrs["trecho_fim_amostra_bruta"]) == (0, 10_000)
        assert f.attrs["versao_codigo"] == "v1.2-3-gabc"


def test_exportacao_hdf5_com_inicio_no_meio_do_ciclo_nao_troca_os_canais(tmp_path):
    p = escrever_bin(tmp_path / "dc.bin", [np.full(1000, 1.0), np.full(1000, -2.0)])  # canal 0 = +1 V, canal 1 = -2 V
    destino = tmp_path / "dc.h5"
    exportar_hdf5(
        p,
        destino,
        "uint16",
        [0, 1],
        ler_cabecalho(p),
        **{k: PAR[k] for k in ("faixas", "offsets")},
        ganhos=[1.0, 1.0],
        incluir_tensao=True,
        offset_amostras=CABECALHO_TAMANHO_TOTAL,
        inicio=1,
        fim=None,
    )
    with h5py.File(destino, "r") as f:
        tensao = f["tensao_v"][()]
    np.testing.assert_allclose(tensao[:, 0], 1.0, atol=1e-3)  # sem o alinhamento, a coluna 0 seria o canal 1
    np.testing.assert_allclose(tensao[:, 1], -2.0, atol=1e-3)


@pytest.mark.parametrize("valor", ["abc", "70000", "-1"])
def test_csv_com_valor_invalido_e_erro_claro_e_nao_deixa_bin_pela_metade(tmp_path, valor):
    csv = tmp_path / "x.csv"
    csv.write_text("amostra,valor_bruto\n0,100\n1,200\n2," + valor + "\n", encoding="utf-8")
    destino = tmp_path / "x.bin"
    with pytest.raises(ErroSHAN, match="linha de dados 3"):
        converter_arquivo(csv, destino, "uint16", 0, None, False, **PAR, tamanho_chunk=100)
    assert not destino.exists()


def test_hdf5_leva_o_perfil_da_sonda_e_o_cabecalho_bruto_sem_mexer_nas_amostras(tmp_path):
    """O perfil vai inteiro para /sondas/canalN e o cabeçalho de 1024 bytes para /cabecalho_bruto; /amostras continua
    idêntico ao .bin."""
    import hashlib
    import json

    from supraharmonicos.sonda import carregar_perfil_sonda

    p = bin_de_teste(tmp_path)
    perfil_json = tmp_path / "sonda_x.json"
    perfil_json.write_text(
        json.dumps(
            {
                "id": "sonda_x",
                "tipo": "resposta_frequencia",
                "data_calibracao": "2026-10-19",
                "faixa_freq_valida_hz": [100, 20000],
                "pontos": [
                    {"freq_hz": 1000, "ganho": 0.9},
                    {"freq_hz": 100, "ganho": 1.0},
                    {"freq_hz": 20000, "ganho": 0.5},
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    perfil = carregar_perfil_sonda(perfil_json)
    destino = tmp_path / "s.h5"
    exportar_hdf5(
        p,
        destino,
        "uint16",
        [0, 1],
        ler_cabecalho(p),
        PAR["faixas"],
        PAR["ganhos"],
        PAR["offsets"],
        True,
        CABECALHO_TAMANHO_TOTAL,
        0,
        None,
        tamanho_chunk=999,
        perfis_por_canal={1: perfil},
    )
    with h5py.File(destino, "r") as f:
        np.testing.assert_array_equal(
            f["amostras"][()].ravel(), np.fromfile(p, dtype="<u2", offset=CABECALHO_TAMANHO_TOTAL)
        )
        assert f["cabecalho_bruto"][()].tobytes() == p.read_bytes()[:CABECALHO_TAMANHO_TOTAL]
        g = f["sondas/canal1"]
        assert g.attrs["id"] == "sonda_x" and g.attrs["tipo"] == "resposta_frequencia"
        assert g.attrs["aplicado_em_tensao_v"] == 0 and g.attrs["data_calibracao"] == "2026-10-19"
        assert g.attrs["perfil_json"] == perfil_json.read_text(encoding="utf-8")  # o arquivo, como estava
        assert g.attrs["sha256"] == hashlib.sha256(perfil_json.read_bytes()).hexdigest()
        np.testing.assert_array_equal(g["freq_hz"][()], [100, 1000, 20000])  # em ordem de frequência
        np.testing.assert_array_equal(g["ganho"][()], [1.0, 0.9, 0.5])
        assert list(g.attrs["faixa_freq_valida_hz"]) == [100, 20000] and "PCHIP" in g.attrs["como_aplicar"]
        assert "sondas/canal0" not in f
