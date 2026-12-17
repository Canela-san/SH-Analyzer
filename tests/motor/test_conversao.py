"""Conversão .bin <-> .csv e exportação HDF5 (sempre em blocos)."""

from pathlib import Path
from typing import TypedDict

import h5py
import numpy as np
import pytest
from capturas_sinteticas import FAIXA, escrever_bin
from hdf5_dos_testes import atributo, dataset, grupo
from supraharmonicos.amostras import converter_para_tensao
from supraharmonicos.cabecalho import CABECALHO_TAMANHO_TOTAL, ler_cabecalho
from supraharmonicos.conversao import converter_arquivo
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.hdf5 import exportar_hdf5

T = np.arange(5000) / 200_000.0
SINAL = [3.0 * np.sin(2 * np.pi * 1000 * T), 1.5 * np.sin(2 * np.pi * 2000 * T)]


class Canais(TypedDict):
    canais: list[int]
    faixas: list[float]
    ganhos: list[float]
    offsets: list[float]


PAR: Canais = {"canais": [0, 1], "faixas": [FAIXA, FAIXA], "ganhos": [1.0, 10.0], "offsets": [FAIXA / 2, FAIXA / 2]}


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
        bruto = dataset(f, "amostras")[()]
        assert bruto.shape == (5000, 2)
        np.testing.assert_array_equal(bruto.ravel(), np.fromfile(p, dtype="<u2", offset=CABECALHO_TAMANHO_TOTAL))
        # tensao_v = (codigo/65536*faixa - offset) * ganho, por canal
        esperado = (bruto / 65536.0 * FAIXA - FAIXA / 2) * np.array([1.0, 10.0])
        np.testing.assert_allclose(dataset(f, "tensao_v")[()], esperado, atol=1e-12)
        # DES-03: em float64, bit a bit os números que o aplicativo calcula dos códigos
        assert dataset(f, "tensao_v").dtype == np.float64
        for i, ganho in enumerate((1.0, 10.0)):
            conta = converter_para_tensao(bruto[:, i], FAIXA, ganho, "uint16", FAIXA / 2)
            np.testing.assert_array_equal(dataset(f, "tensao_v")[:, i], conta)
        assert f.attrs["cabecalho_versao"] == 2 and f.attrs["frequencia_hz"] == 400_000
        assert list(atributo(f, "canais_ordem")) == [0, 1]
        assert list(atributo(f, "grandeza_por_canal")) == [0, 1]
        assert [s.decode() for s in atributo(f, "sonda_id_por_canal")] == ["", "sonda_x"]
        # P5: quem abre o .h5 fora do adc_tool sabe que /tensao_v não foi corrigida pela sonda, e de onde ela veio
        assert list(atributo(f, "correcao_sonda_aplicada_por_canal")) == [0, 0]
        assert dataset(f, "tensao_v").attrs["correcao_sonda"] == "nenhuma"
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
        faixas=PAR["faixas"],
        offsets=PAR["offsets"],
        ganhos=[1.0, 1.0],
        incluir_tensao=True,
        offset_amostras=CABECALHO_TAMANHO_TOTAL,
        inicio=1,
        fim=None,
    )
    with h5py.File(destino, "r") as f:
        tensao = dataset(f, "tensao_v")[()]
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
            dataset(f, "amostras")[()].ravel(), np.fromfile(p, dtype="<u2", offset=CABECALHO_TAMANHO_TOTAL)
        )
        assert dataset(f, "cabecalho_bruto")[()].tobytes() == p.read_bytes()[:CABECALHO_TAMANHO_TOTAL]
        g = grupo(f, "sondas/canal1")
        assert g.attrs["id"] == "sonda_x" and g.attrs["tipo"] == "resposta_frequencia"
        assert g.attrs["aplicado_em_tensao_v"] == 0 and g.attrs["data_calibracao"] == "2026-10-19"
        assert g.attrs["perfil_json"] == perfil_json.read_text(encoding="utf-8")  # o arquivo, como estava
        assert g.attrs["sha256"] == hashlib.sha256(perfil_json.read_bytes()).hexdigest()
        np.testing.assert_array_equal(dataset(g, "freq_hz")[()], [100, 1000, 20000])  # em ordem de frequência
        np.testing.assert_array_equal(dataset(g, "ganho")[()], [1.0, 0.9, 0.5])
        assert list(atributo(g, "faixa_freq_valida_hz")) == [100, 20000] and "PCHIP" in atributo(g, "como_aplicar")
        assert "sondas/canal0" not in f


# ---------------------------------------------------------------------------
# Os limites da conversão (QLD-05): cada teste daqui acusa uma troca no código que nenhum outro acusava.
# ---------------------------------------------------------------------------
UM: Canais = {"canais": [0], "faixas": [FAIXA], "ganhos": [2.0], "offsets": [FAIXA / 2]}
TRES: Canais = {"canais": [0, 1, 2], "faixas": [FAIXA] * 3, "ganhos": [1.0] * 3, "offsets": [FAIXA / 2] * 3}


def bin_cru(tmp_path, codigos) -> Path:
    caminho = tmp_path / "cru.bin"
    np.array(codigos, dtype="<u2").tofile(caminho)
    return caminho


def csv_de(tmp_path, texto: str) -> Path:
    caminho = tmp_path / "e.csv"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


@pytest.mark.parametrize("tensao", [False, True])
def test_um_canal_vira_amostra_e_valor_contados_do_inicio(tmp_path, tensao, caplog):
    codigos = [100, 200, 300, 400, 500, 600, 700]
    csv = tmp_path / "s.csv"
    with caplog.at_level("INFO"):
        converter_arquivo(bin_cru(tmp_path, codigos), csv, "uint16", 2, 6, tensao, **UM, tamanho_chunk=3)
    linhas = csv.read_text(encoding="utf-8").splitlines()
    volts = converter_para_tensao(np.array(codigos[2:6]), FAIXA, 2.0, "uint16", FAIXA / 2)
    if tensao:
        assert linhas == ["amostra,valor_bruto,tensao_v"] + [
            f"{i},{c},{v:.6f}" for i, c, v in zip(range(2, 6), codigos[2:6], volts)
        ]
        assert "| 4 amostra(s) | --formato uint16 | coluna tensao_v incluída" in caplog.text
    else:
        assert linhas == ["amostra,valor_bruto", "2,300", "3,400", "4,500", "5,600"]
        assert caplog.text.rstrip().endswith("| 4 amostra(s) | --formato uint16")
    assert "--incluir-tensao só tem efeito" not in caplog.text


@pytest.mark.parametrize("tensao", [False, True])
def test_varios_canais_ganham_a_coluna_do_canal_pela_posicao_no_ciclo(tmp_path, tensao, caplog):
    codigos = [10, 20, 30, 11, 21, 31, 12]
    csv = tmp_path / "s.csv"
    with caplog.at_level("INFO"):
        converter_arquivo(bin_cru(tmp_path, codigos), csv, "uint16", 1, 5, tensao, **TRES, tamanho_chunk=2)
    linhas = csv.read_text(encoding="utf-8").splitlines()
    canais = [1, 2, 0, 1]
    if tensao:
        volts = converter_para_tensao(np.array(codigos[1:5]), FAIXA, 1.0, "uint16", FAIXA / 2)
        esperadas = [f"{i},{c},{v},{t:.6f}" for i, c, v, t in zip(range(1, 5), canais, codigos[1:5], volts)]
        assert linhas == ["amostra,canal,valor_bruto,tensao_v", *esperadas]
    else:
        assert linhas == ["amostra,canal,valor_bruto", "1,1,20", "2,2,30", "3,0,11", "4,1,21"]
    assert "| 3 canais intercalados [0, 1, 2] (coluna 'canal')" in caplog.text


def test_mesmo_formato_nos_dois_lados_e_erro(tmp_path):
    with pytest.raises(ErroSHAN, match=r"mesmo formato \(\.bin\)"):
        converter_arquivo(bin_cru(tmp_path, [1]), tmp_path / "b.bin", "uint16", 0, None, False, **UM, tamanho_chunk=9)


def test_a_tensao_pedida_do_csv_e_avisada_e_ignorada(tmp_path, caplog):
    destino = tmp_path / "v.bin"
    converter_arquivo(
        csv_de(tmp_path, "amostra,valor_bruto\n0,5\n"), destino, "uint16", 0, None, True, **UM, tamanho_chunk=9
    )
    assert "--incluir-tensao só tem efeito em .bin -> .csv" in caplog.text
    assert "NÃO tem o cabeçalho SHAN" in caplog.text
    np.testing.assert_array_equal(np.fromfile(destino, dtype="<u2"), [5])


def test_do_csv_vale_o_trecho_pedido_e_as_linhas_em_branco_sao_puladas(tmp_path, caplog):
    csv = csv_de(tmp_path, "amostra,valor_bruto\n0,1\n1,2\n\n2,3\n3,4\n4,5\n5,6\n")
    destino = tmp_path / "t.bin"
    converter_arquivo(csv, destino, "uint16", 2, 5, False, **UM, tamanho_chunk=2)
    # O --inicio e o --fim contam amostras: a linha em branco fica fora da conta (antes, ela tirava uma amostra do
    # trecho e o aviso dizia que o arquivo acabava antes do --fim).
    np.testing.assert_array_equal(np.fromfile(destino, dtype="<u2"), [3, 4, 5])
    assert "--fim pediu" not in caplog.text
    converter_arquivo(csv, destino, "uint16", -3, None, False, **UM, tamanho_chunk=2)
    np.testing.assert_array_equal(np.fromfile(destino, dtype="<u2"), [1, 2, 3, 4, 5, 6])


def test_o_fim_alem_do_arquivo_converte_o_que_ha_e_avisa(tmp_path, caplog):
    csv = csv_de(tmp_path, "amostra,valor_bruto\n" + "".join(f"{i},{i}\n" for i in range(5)))
    destino = tmp_path / "t.bin"
    converter_arquivo(csv, destino, "uint16", 2, 5, False, **UM, tamanho_chunk=9)
    assert "--fim pediu" not in caplog.text  # exatamente até o fim: nada a avisar
    converter_arquivo(csv, destino, "uint16", 2, 10, False, **UM, tamanho_chunk=9)
    assert "--fim pediu 10 amostra(s), mas" in caplog.text and "só tinha 5 linha(s). Convertida(s) 3." in caplog.text
    np.testing.assert_array_equal(np.fromfile(destino, dtype="<u2"), [2, 3, 4])


@pytest.mark.parametrize(
    ("canais", "fora"),
    [("0,1,2,0,1,2,0", 0), ("0,1,2,0,1,2,0,2", 1), ("0,1,2,0,2,1", 2)],
)
def test_a_coluna_do_canal_fora_do_ciclo_e_avisada_com_a_conta(tmp_path, caplog, canais, fora):
    linhas = "".join(f"{i},{c},{i}\n" for i, c in enumerate(canais.split(",")))
    destino = tmp_path / "c.bin"
    converter_arquivo(
        csv_de(tmp_path, "amostra,canal,valor_bruto\n" + linhas),
        destino,
        "uint16",
        0,
        None,
        False,
        **UM,
        tamanho_chunk=9,
    )
    if fora:
        assert f"({fora} linha(s) fora do padrão ['0', '1', '2'])" in caplog.text
    else:
        assert "fora do padrão" not in caplog.text
    assert len(np.fromfile(destino, dtype="<u2")) == len(canais.split(","))


@pytest.mark.parametrize(
    ("texto", "erro"),
    [
        ("", "está vazio"),
        ("amostra,tensao_v\n0,1.0\n", "não tem coluna 'valor_bruto'"),
        ("amostra,valor_bruto\n", "nenhuma amostra convertida"),
        ("amostra,valor_bruto\n0,1\n1\n", r"linha de dados 2: valor_bruto '\(ausente\)'"),
    ],
)
def test_um_csv_sem_amostras_validas_e_erro_e_nao_deixa_o_bin(tmp_path, texto, erro):
    destino = tmp_path / "x.bin"
    with pytest.raises(ErroSHAN, match=erro):
        converter_arquivo(csv_de(tmp_path, texto), destino, "uint16", 0, None, False, **UM, tamanho_chunk=9)
    assert not destino.exists()
