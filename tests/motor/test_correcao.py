"""Corrigir os dados sobre a captura (DAD-02; api.corrigir_captura): as amostras iguais, os campos novos lidos de volta, os
de antes guardados na edição e o original intacto."""

import hashlib

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from supraharmonicos import api
from supraharmonicos.cabecalho import conferir_crc_das_amostras, descrever_edicoes
from supraharmonicos.erros import ErroSHAN

FS = 100_000


def capturar(pasta, versao=9, **outros):
    t = np.arange(20_000) / FS
    caminho = escrever_bin(
        pasta / "c.bin",
        [np.sin(300 * t), np.cos(300 * t)],
        canais=(1, 4),
        grandezas=(0, 0),
        sondas=("", "velha"),
        fs_total=2 * FS,
        versao=versao,
        titulo="Tomada da sala",
        descricao="sem carga",
        **outros,
    )
    return api.abrir_captura(caminho)


def corrigir(captura, pasta, **correcoes):
    antes = hashlib.sha256(captura.caminho.read_bytes()).hexdigest()
    nova = api.abrir_captura(api.corrigir_captura(captura, api.Correcoes(**correcoes), pasta / "n"))
    assert hashlib.sha256(captura.caminho.read_bytes()).hexdigest() == antes
    for de, para in zip(captura.canais, nova.canais, strict=True):
        np.testing.assert_array_equal(para.amostras, de.amostras)
        assert (para.numero, para.taxa_hz, para.faixa_v) == (de.numero, de.taxa_hz, de.faixa_v)
    assert api.instante_da_primeira_amostra(nova) == api.instante_da_primeira_amostra(captura)
    return nova


CANAL = api.CorrecaoDoCanal


def test_tudo_num_bin_v9(tmp_path):
    captura = capturar(tmp_path)
    nova = corrigir(
        captura,
        tmp_path,
        titulo="Tomada do laboratório",
        descricao="com o forno",
        canais={4: CANAL(grandeza=1, sonda_id="sct-013", ganho=20.0)},
    )
    cab = nova.cabecalho
    assert cab is not None
    assert nova.tipo == "bin" and (cab.titulo, cab.descricao) == ("Tomada do laboratório", "com o forno")
    assert cab.crc32_valido and conferir_crc_das_amostras(nova.caminho, cab)
    assert cab.crc32_amostras == captura.cabecalho.crc32_amostras  # a pirâmide da captura serve para a cópia
    um, quatro = nova.canais
    assert (um.grandeza, um.sonda_id, um.ganho, um.ganho_declarado) == (0, "", 1.0, False)
    assert (quatro.grandeza, quatro.sonda_id, quatro.ganho, quatro.ganho_declarado) == (1, "sct-013", 20.0, True)
    assert quatro.unidade == "A" and quatro.escala == 20 * captura.canais[1].escala
    edicao = nova.edicoes[-1]
    assert edicao["operacao"] == "correcao" and edicao["origem"] == "c.bin"
    assert edicao["antes"] == {
        "titulo": "Tomada da sala",
        "descricao": "sem carga",
        "canais": {"4": {"grandeza": 0, "sonda_id": "velha", "ganho": 0.0}},
    }
    assert descrever_edicoes(nova.edicoes) == [
        "Cópia de c.bin com os dados corrigidos; antes: título “Tomada da sala”; descrição “sem carga”; "
        "canal 4: tensão, sonda velha, ganho não declarado"
    ]
    # O resto do cabeçalho é o da captura: os contadores, a duração pedida, os blocos.
    for campo in (
        "blocos_gravados",
        "samples_per_buffer",
        "duracao_pedida_segundos",
        "timestamp_fim_unix",
        "id_captura",
    ):
        assert getattr(cab, campo) == getattr(captura.cabecalho, campo), campo


def test_o_ganho_volta_ao_nao_declarado(tmp_path):
    com = corrigir(capturar(tmp_path), tmp_path, canais={1: CANAL(ganho=5.0)})
    sem = api.abrir_captura(api.corrigir_captura(com, api.Correcoes(canais={1: CANAL(ganho=0.0)}), tmp_path / "s"))
    assert not sem.canais[0].ganho_declarado and sem.canais[0].ganho == 1.0
    assert [e["operacao"] for e in sem.edicoes] == ["correcao", "correcao"]


@pytest.mark.parametrize("versao", (1, 3, 8))
def test_antes_da_v9_o_que_nao_cabe_no_bin_vai_no_h5(tmp_path, versao):
    captura = capturar(tmp_path, versao)
    so_o_titulo = corrigir(captura, tmp_path, titulo="Outro")
    assert so_o_titulo.tipo == "bin" and so_o_titulo.cabecalho.titulo == "Outro"
    com_o_ganho = corrigir(captura, tmp_path, titulo="Outro", canais={1: CANAL(grandeza=2, ganho=3.0)})
    assert com_o_ganho.tipo == "h5" and com_o_ganho.cabecalho.titulo == "Outro"
    c = com_o_ganho.canais[0]
    assert (c.grandeza, c.ganho, c.ganho_declarado) == (2, 3.0, True)
    assert com_o_ganho.edicoes[0]["antes"]["titulo"] == "Tomada da sala"


def test_um_legado_e_o_recorte_em_h5_dele(tmp_path):
    caminho = escrever_bin(tmp_path / "v.bin", [np.sin(np.arange(9_000) / 9)] * 2, com_cabecalho=False)
    captura = api.abrir_captura(caminho, parametros=api.ParametrosSemCabecalho(20_000, (0, 3)))
    assert api.o_que_se_corrige(captura) == {"grandeza", "ganho"}
    nova = api.abrir_captura(
        api.corrigir_captura(captura, api.Correcoes(canais={3: CANAL(grandeza=1, ganho=2.0)}), tmp_path / "n")
    )
    assert (nova.tipo, nova.canais[1].ganho, nova.canais[1].taxa_hz) == ("h5", 2.0, 10_000)
    recorte = api.recortar_captura(nova, api.planejar_recorte(nova, 0.1, 0.3), tmp_path / "r.h5")
    assert api.abrir_captura(recorte).canais[1].ganho == 2.0


def test_o_que_nao_da_tem_a_razao(tmp_path):
    captura = capturar(tmp_path)
    recusas: tuple[tuple[dict, str], ...] = (
        ({}, "nada mudou"),
        ({"titulo": "Tomada da sala", "canais": {1: CANAL(grandeza=0)}}, "nada mudou"),
        ({"titulo": "x" * 128}, "não cabe"),
        ({"canais": {1: CANAL(sonda_id="é")}}, "sem acento"),
        ({"canais": {1: CANAL(grandeza=9)}}, "grandeza"),
        ({"canais": {1: CANAL(ganho=float("nan"))}}, "ganho"),
    )
    for correcoes, razao in recusas:
        with pytest.raises(ErroSHAN, match=razao):
            api.corrigir_captura(captura, api.Correcoes(**correcoes), tmp_path / "n")
    with pytest.raises(ErroSHAN, match="própria captura"):
        api.corrigir_captura(captura, api.Correcoes(titulo="x"), tmp_path / "c")
    assert not list(tmp_path.glob("*.parcial"))


def test_as_descricoes_longas_de_antes_nao_passam_do_espaco_da_edicao(tmp_path):
    """O atraso entre os canais, que muda a leitura da fase, fica; o texto de antes é o que sai."""
    captura = capturar(tmp_path)
    for i in range(8):
        captura = api.abrir_captura(
            api.corrigir_captura(captura, api.Correcoes(descricao=chr(97 + i) * 270), tmp_path / f"n{i}")
        )
        assert captura.edicoes[-1]["operacao"] == "correcao" and captura.cabecalho.crc32_valido
