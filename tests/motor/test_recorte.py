"""O recorte de uma captura (recorte.py e api.recortar_captura; DAD-01): os códigos iguais aos do original, o cabeçalho
refeito para o trecho, a origem escrita no arquivo e o original intacto."""

import hashlib
import json
import resource
import struct

import h5py
import numpy as np
import pytest
from capturas_sinteticas import escrever_bin, regravar_crc
from supraharmonicos import api
from supraharmonicos.cabecalho import (
    conferir_crc_das_amostras,
    interpretar_cabecalho,
    ler_cabecalho,
    linhas_do_resumo,
    refazer_cabecalho,
)
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.recorte import Edicao, juntar_edicoes

FS = 100_000
INICIO = 1_700_000_000


def capturar(pasta, versao=9, canais=2, segundos=1.0, nome="c.bin", **outros):
    n = int(FS * segundos)
    rng = np.random.default_rng(versao * 10 + canais)
    t = np.arange(n) / FS
    sinais = [2 * np.sin(2 * np.pi * 60 * t + i) + rng.normal(0, 0.01, n) for i in range(canais)]
    return escrever_bin(
        pasta / nome,
        sinais,
        canais=tuple(range(canais)),
        grandezas=(0,) * canais,
        sondas=("",) * canais,
        fs_total=FS * canais,
        versao=versao,
        amostras_por_buffer=4_096,
        **outros,
    )


def recortar(caminho, a, b, destino, **opcoes):
    captura = api.abrir_captura(caminho, **opcoes)
    plano = api.planejar_recorte(captura, a, b)
    return captura, plano, api.abrir_captura(api.recortar_captura(captura, plano, destino, aplicativo="v9.9.9"))


@pytest.mark.parametrize("versao", range(1, 10))
def test_os_codigos_sao_os_do_intervalo_em_toda_versao_do_cabecalho(tmp_path, versao):
    origem = capturar(tmp_path, versao)
    antes = hashlib.sha256(origem.read_bytes()).hexdigest()
    captura, plano, novo = recortar(origem, 0.25, 0.75, tmp_path / "r.bin")
    assert plano.extensao == ".bin" and plano.duracao_s == 0.5
    assert plano.bytes == novo.caminho.stat().st_size
    for de, para in zip(captura.canais, novo.canais, strict=True):
        np.testing.assert_array_equal(para.amostras, de.amostras[25_000:75_000])
        assert (para.taxa_hz, para.faixa_v, para.grandeza, para.sonda_id) == (
            de.taxa_hz,
            de.faixa_v,
            de.grandeza,
            de.sonda_id,
        )
    cab = novo.cabecalho
    assert cab.versao_cabecalho == versao and cab.crc32_valido
    assert cab.total_amostras_gravadas == 100_000 and cab.duracao_real_segundos == 0.5
    assert novo.avisos == captura.avisos
    assert hashlib.sha256(origem.read_bytes()).hexdigest() == antes


@pytest.mark.parametrize("canais", [1, 3, 8])
def test_o_corte_cai_no_comeco_de_um_ciclo_de_canais(tmp_path, canais):
    captura, plano, novo = recortar(capturar(tmp_path, canais=canais), 0.123_454, 0.4, tmp_path / "r.bin")
    assert [c.numero for c in novo.canais] == list(range(canais))
    for de, para in zip(captura.canais, novo.canais, strict=True):
        np.testing.assert_array_equal(para.amostras, de.amostras[plano.inicio : plano.fim])
    assert plano.inicio == round(0.123_454 * captura.canais[0].taxa_hz)


def test_o_cabecalho_v9_e_o_do_trecho(tmp_path):
    origem = capturar(tmp_path, timestamp_unix=INICIO)
    captura, _plano, novo = recortar(origem, 0.25, 0.75, tmp_path / "r.bin")
    de, cab = captura.cabecalho, novo.cabecalho
    assert de is not None and cab is not None and cab.timestamp_fim_unix is not None
    assert de.timestamp_ns is not None and cab.timestamp_ns is not None and cab.timestamp_fim_ns is not None
    inicio = de.timestamp_unix * 10**9 + de.timestamp_ns + 250_000_000
    assert cab.timestamp_unix * 10**9 + cab.timestamp_ns == inicio
    assert cab.timestamp_fim_unix * 10**9 + cab.timestamp_fim_ns == inicio + 500_000_000
    assert conferir_crc_das_amostras(novo.caminho, cab) is True
    for i, c in enumerate(novo.canais):
        codigos = np.asarray(c.amostras).astype(np.float64)
        assert cab.codigo_minimo_por_canal[i] == codigos.min() and cab.codigo_maximo_por_canal[i] == codigos.max()
        assert cab.media_codigos_por_canal[i] == pytest.approx(codigos.mean(), rel=1e-14)
        assert cab.desvio_codigos_por_canal[i] == pytest.approx(codigos.std(), rel=1e-12)
    assert len(cab.id_captura) == 32 and cab.id_captura != de.id_captura
    # O resto é o da captura inteira.
    assert (cab.titulo, cab.descricao, cab.linha_de_comando) == (de.titulo, de.descricao, de.linha_de_comando)
    assert cab.versao_firmware == de.versao_firmware and cab.amostras_atrasadas == de.amostras_atrasadas
    # O corte não cai numa troca de buffer: o arquivo novo não diz que tem uma no meio.
    assert (cab.blocos_gravados, cab.samples_per_buffer) == (1, 100_000)


def test_a_origem_vai_escrita_no_arquivo(tmp_path):
    captura, _plano, novo = recortar(capturar(tmp_path), 0.25, 0.75, tmp_path / "r.bin")
    (edicao,) = novo.edicoes
    assert edicao["operacao"] == "recorte" and edicao["origem"] == "c.bin" and edicao["aplicativo"] == "v9.9.9"
    assert (edicao["inicio"], edicao["fim"], edicao["inicio_s"], edicao["fim_s"]) == (25_000, 75_000, 0.25, 0.75)
    assert edicao["crc32_amostras"] == captura.crc32_amostras
    assert novo.cabecalho is not None
    assert any("Recorte de c.bin" in texto for _, texto in linhas_do_resumo(novo.cabecalho))
    campos = dict(api.descrever_cabecalho(novo)[0][1])
    assert campos["Edição"].startswith("Recorte de c.bin: de 0.25 a 0.75 s")
    assert api.cabecalho_em_dict(novo)["edicoes"] == [edicao]
    # O recorte de um recorte guarda os dois.
    _, _, segundo = recortar(novo.caminho, 0.1, 0.2, tmp_path / "r2.bin")
    assert [e["origem"] for e in segundo.edicoes] == ["c.bin", "r.bin"]
    assert captura.edicoes == ()


@pytest.mark.parametrize("descricao", ["", "curta", "ç" * 120])
@pytest.mark.parametrize("versao", [1, 8])
def test_ate_a_v8_a_origem_vai_no_fim_da_descricao(tmp_path, versao, descricao):
    _, _, novo = recortar(capturar(tmp_path, versao, descricao=descricao), 0.25, 0.75, tmp_path / "r.bin")
    assert novo.cabecalho.descricao.endswith("[recorte de 0.25 a 0.75 s de c.bin]")
    assert novo.cabecalho.descricao.startswith(descricao[:50])
    assert novo.edicoes == ()


def test_a_fft_do_recorte_e_a_da_mesma_regiao(tmp_path):
    captura, _, novo = recortar(capturar(tmp_path), 0.25, 0.75, tmp_path / "r.bin")
    taxa = captura.canais[0].taxa_hz
    da_captura = api.espectro(api.sinal_do_canal(captura, 1, 25_000, 75_000), taxa)
    do_recorte = api.espectro(api.sinal_do_canal(novo, 1), taxa)
    np.testing.assert_array_equal(da_captura.db, do_recorte.db)


def test_um_bin_legado_e_um_csv_saem_em_h5_com_a_taxa_e_a_edicao(tmp_path):
    origem = escrever_bin(tmp_path / "velho.bin", [np.sin(np.arange(1_000) / 9)] * 2, com_cabecalho=False)
    parametros = api.ParametrosSemCabecalho(20_000, (0, 3))
    captura, plano, novo = recortar(origem, 0.02, 0.05, tmp_path / "r.h5", parametros=parametros)
    assert plano.extensao == ".h5"
    assert [c.numero for c in novo.canais] == [0, 3] and novo.canais[0].taxa_hz == 10_000
    for de, para in zip(captura.canais, novo.canais, strict=True):
        np.testing.assert_array_equal(para.amostras, de.amostras[200:500])
        assert (para.escala, para.deslocamento, para.faixa_confiavel) == (de.escala, de.deslocamento, False)
    assert novo.edicoes[0]["origem"] == "velho.bin"


def test_um_h5_vira_outro_h5_com_o_cabecalho_e_os_atributos(tmp_path):
    origem = capturar(tmp_path)
    captura = api.abrir_captura(origem)
    primeiro = api.recortar_captura(captura, api.planejar_recorte(captura, 0.2, 0.8), tmp_path / "r.bin")
    from supraharmonicos.hdf5 import exportar_hdf5

    ctx = captura.contexto
    exportar_hdf5(
        primeiro, tmp_path / "e.h5", "uint16", [0, 1], ler_cabecalho(primeiro), ctx.faixas, ctx.ganhos, ctx.offsets,
        True, 4096, 20_000, 80_000,
    )  # fmt: skip
    com_mais = h5py.File(tmp_path / "e.h5", "a")
    com_mais.attrs["anotacao_do_usuario"] = "fica"
    com_mais.close()
    do_h5, _, novo = recortar(tmp_path / "e.h5", 0.1, 0.2, tmp_path / "e2.h5")
    np.testing.assert_array_equal(novo.canais[1].amostras, do_h5.canais[1].amostras[10_000:20_000])
    assert novo.hdf5.trecho == (40_000, 60_000)
    assert [e["origem"] for e in novo.edicoes] == ["c.bin", "e.h5"]
    with h5py.File(tmp_path / "e2.h5") as f5:
        assert f5.attrs["anotacao_do_usuario"] == "fica" and "tensao_v" not in f5


def test_um_cabecalho_com_o_crc_errado_vai_como_esta_para_o_h5(tmp_path):
    origem = capturar(tmp_path)
    bruto = bytearray(origem.read_bytes())
    bruto[700] ^= 1
    origem.write_bytes(bytes(bruto))
    _, plano, novo = recortar(origem, 0.25, 0.75, tmp_path / "r.h5")
    assert plano.extensao == ".h5" and not novo.cabecalho.crc32_valido


def test_o_que_nao_da_para_recortar_tem_a_razao(tmp_path):
    captura = api.abrir_captura(capturar(tmp_path))
    with pytest.raises(ErroSHAN, match="captura inteira"):
        api.planejar_recorte(captura, -1.0, 5.0)
    with pytest.raises(ErroSHAN, match="não tem amostras"):
        api.planejar_recorte(captura, 2.0, 3.0)
    plano = api.planejar_recorte(captura, 0.75, 0.25)  # ao contrário: o mesmo trecho
    assert (plano.inicio_s, plano.fim_s) == (0.25, 0.75)
    with pytest.raises(ErroSHAN, match="própria captura"):
        api.recortar_captura(captura, plano, captura.caminho)


def test_cancelado_ou_com_o_disco_falhando_nao_fica_nada(tmp_path, monkeypatch):
    captura = api.abrir_captura(capturar(tmp_path))
    plano = api.planejar_recorte(captura, 0.25, 0.75)
    with pytest.raises(api.Cancelado):
        api.recortar_captura(captura, plano, tmp_path / "r.bin", cancelado=lambda: True)
    from supraharmonicos import recorte

    certo = recorte._cabecalho_do_trecho
    monkeypatch.setattr(recorte, "_cabecalho_do_trecho", lambda *a: certo(*a)[:-1] + b"\x01")
    with pytest.raises(ErroSHAN, match="não confere"):
        api.recortar_captura(captura, plano, tmp_path / "r.bin")
    assert [p.name for p in tmp_path.iterdir()] == ["c.bin"]


def test_as_edicoes_cabem_no_espaco_da_reserva():
    edicao = Edicao("recorte", "x" * 200, 0, 10, 0.0, 1.0)
    muitas = juntar_edicoes([{"operacao": "recorte", "origem": f"{i}" * 200} for i in range(20)], edicao, 2047)
    assert len(muitas.encode()) <= 2047
    lidas = json.loads(muitas)
    assert lidas[0]["origem"] == "0" * 200 and lidas[-1]["origem"] == "x" * 200
    assert json.loads(juntar_edicoes([], Edicao("recorte", "x" * 5_000, 0, 10, 0.0, 1.0), 2047)) == [
        {"operacao": "recorte", "inicio": 0, "fim": 10}
    ]


def test_uma_captura_do_ler_adc_nao_tem_edicoes(tmp_path):
    caminho = capturar(tmp_path)
    assert ler_cabecalho(caminho).edicoes == ()
    bruto = caminho.read_bytes()[:4096]
    estragado = refazer_cabecalho(bruto, edicao={"edicoes": b"isto nao e json"})
    assert interpretar_cabecalho(estragado, "x").edicoes == ()
    with pytest.raises(ValueError, match="não tem a extensão"):
        refazer_cabecalho(capturar(tmp_path, 8, nome="v8.bin").read_bytes()[:1024], edicao={"edicoes": b"[]"})
    regravar_crc(caminho)
    assert struct.unpack_from("<I", caminho.read_bytes(), 4)[0] == 9


@pytest.mark.desempenho
def test_10_s_de_uma_hora_em_menos_de_1_s_e_de_200_mb(tmp_path):
    import time

    n = 1_440_000_000
    origem = capturar(tmp_path, canais=1, segundos=1.0)
    bruto = refazer_cabecalho(
        origem.read_bytes()[:4096],
        fixa={"total_amostras_gravadas": n, "frequencia_hz": 400_000, "sample_period_ticks": 500},
    )
    grande = tmp_path / "hora.bin"
    with open(grande, "wb") as f:
        f.write(bruto)
        f.truncate(4096 + 2 * n)  # esparso: 2,9 GB de zeros que não ocupam o disco
    antes = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    inicio = time.perf_counter()
    captura = api.abrir_captura(grande)
    plano = api.planejar_recorte(captura, 1_800.0, 1_810.0)
    novo = api.abrir_captura(api.recortar_captura(captura, plano, tmp_path / "r.bin"))
    gasto = time.perf_counter() - inicio
    assert novo.quadros == 4_000_000 and gasto < 1.0
    assert (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - antes) / 1024 < 200
