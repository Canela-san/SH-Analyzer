"""O recorte só com alguns canais e com a taxa reduzida (DAD-02; decimacao.py e recorte.Reducao): os códigos e a decimação
contra a conta direta no NumPy, a rejeição medida acima da nova metade da taxa, e o cabeçalho com a taxa, os canais e o
atraso entre eles que o arquivo novo tem de verdade."""

import h5py
import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from hdf5_dos_testes import atributo
from supraharmonicos import api, decimacao
from supraharmonicos.cabecalho import conferir_crc_das_amostras, descrever_edicoes, ler_cabecalho
from supraharmonicos.erros import ErroSHAN

FS = 100_000  # de cada canal


def capturar(pasta, sinais, canais, versao=9, **outros):
    return escrever_bin(
        pasta / "c.bin",
        sinais,
        canais=canais,
        grandezas=tuple(i % 3 for i in range(len(canais))),
        sondas=tuple(f"sonda-{c}" for c in canais),
        fs_total=FS * len(canais),
        versao=versao,
        **outros,
    )


def reduzir(captura, destino, a=0.0, b=1e9, **opcoes):
    plano = api.planejar_recorte(captura, a, b, **opcoes)
    return plano, api.abrir_captura(api.recortar_captura(captura, plano, destino.with_suffix(plano.extensao)))


def segundos_entre(a, b) -> float:
    antes, depois = api.instante_da_primeira_amostra(a), api.instante_da_primeira_amostra(b)
    assert antes is not None and depois is not None
    return (depois - antes).total_seconds()


def ruido(n, semente=0):
    return np.random.default_rng(semente).normal(0, 1.0, n)


@pytest.fixture
def quatro(tmp_path):
    t = np.arange(30_000) / FS
    return api.abrir_captura(
        capturar(
            tmp_path, [np.sin(2 * np.pi * 60 * t + c) + 0.1 * ruido(len(t), c) for c in (0, 2, 5, 7)], (0, 2, 5, 7)
        )
    )


def test_so_alguns_canais_com_os_codigos_iguais(quatro, tmp_path):
    plano, novo = reduzir(quatro, tmp_path / "r", 0.05, 0.25, canais=[2, 7])
    assert plano.extensao == ".bin" and plano.bytes == novo.caminho.stat().st_size
    for n in (2, 7):
        np.testing.assert_array_equal(novo.canal(n).amostras, quatro.canal(n).amostras[5_000:25_000])
        for campo in ("taxa_hz", "faixa_v", "grandeza", "sonda_id", "ganho"):
            assert getattr(novo.canal(n), campo) == getattr(quatro.canal(n), campo), campo
    cab = novo.cabecalho
    assert (cab.num_canais, cab.lista_canais, cab.auto_seq_mask) == (2, (2, 7), 0b1000_0100)
    assert cab is not None and cab.crc32_valido and conferir_crc_das_amostras(novo.caminho, cab)
    # O 2 era amostrado 2,5 µs depois do 0: o arquivo começa na amostra dele.
    assert segundos_entre(quatro, novo) == pytest.approx(0.05 + 2.5e-6, abs=1e-6)
    assert "Só com os canais 2, 7" in descrever_edicoes(cab.edicoes)[0]


def test_o_atraso_entre_os_canais_e_o_da_captura_original(quatro, tmp_path):
    """O 0 e o 2 saem a 2,5 µs um do outro numa varredura de quatro canais a 400 kS/s. Num arquivo só com os dois, a taxa
    total é 200 kS/s, e a conta da varredura daria 5 µs: a fase entre eles sairia errada."""
    _, novo = reduzir(quatro, tmp_path / "r", canais=[0, 2])
    assert novo.cabecalho.frequencia_pru_hz == 2 * FS
    assert novo.cabecalho.atraso_de_amostragem_por_canal_s == pytest.approx((0.0, 2.5e-6))
    # O recorte do reduzido leva o atraso junto, mesmo que as edições do meio saiam por falta de espaço.
    _, de_novo = reduzir(novo, tmp_path / "r2", 0.1, 0.2)
    assert de_novo.edicoes[-1]["atrasos_s"] == pytest.approx([0.0, 2.5e-6])
    # Um sim, um não: é a varredura de dois canais, e não há nada a guardar.
    _, alternados = reduzir(quatro, tmp_path / "r3", canais=[0, 5])
    assert alternados.cabecalho.atraso_de_amostragem_por_canal_s == pytest.approx((0.0, 5e-6))
    assert "atrasos_s" not in alternados.edicoes[-1]


@pytest.mark.parametrize("ficam", ((0,), (0, 5), (0, 2, 5)))
@pytest.mark.parametrize("fator", (1, 4))
def test_a_taxa_de_cada_canal_e_exata(quatro, tmp_path, ficam, fator):
    """De quatro canais para três, o período em ciclos da PRU não é inteiro: quem se ajusta é o relógio."""
    if fator == 1 and len(ficam) == 4:
        pytest.skip("é a captura inteira")
    _, novo = reduzir(quatro, tmp_path / "r", canais=ficam, fator=fator)
    for c in novo.canais:
        assert c.taxa_hz == FS / fator


@pytest.mark.parametrize("fator", (2, 5, 16))
def test_a_taxa_reduzida_contra_a_conta_direta(tmp_path, fator):
    n = 60_000
    sinais = [np.sin(2 * np.pi * 60 * np.arange(n) / FS) + 0.3 * ruido(n), 0.5 * ruido(n, 1)]
    captura = api.abrir_captura(capturar(tmp_path, sinais, (0, 1)))
    plano, novo = reduzir(captura, tmp_path / "r", 0.1, 0.45, fator=fator)
    assert plano.quadros == len(novo.canais[0].amostras) == -(-35_000 // fator)
    h = decimacao.filtro_antialias(fator)
    for de, para in zip(captura.canais, novo.canais, strict=True):
        direta = np.convolve(np.asarray(de.amostras, dtype=np.float64), h, mode="same")[10_000:45_000:fator]
        np.testing.assert_array_equal(para.amostras, np.rint(direta).astype("<u2"))
    cab = novo.cabecalho
    assert cab.frequencia_pru_hz == 2 * FS / fator and cab.total_amostras_gravadas == 2 * plano.quadros
    assert cab.atraso_de_amostragem_por_canal_s == pytest.approx((0.0, 5e-6))
    assert cab.media_codigos_por_canal[0] == pytest.approx(np.mean(novo.canais[0].amostras))


@pytest.mark.parametrize("bloco", (1_000, 7_777))
def test_os_blocos_nao_aparecem(bloco):
    x = (3_000 * ruido(20_000).reshape(-1, 2) + 32_768).astype("<u2")
    inteiro, em_blocos = (
        np.concatenate(
            [
                c
                for c, _ in decimacao.reduzir_em_blocos(
                    lambda a, b: x[a:b], len(x), 500, 9_900, 3, x.dtype, quadros_por_bloco=q
                )
            ]
        )
        for q in (1 << 20, bloco)
    )
    np.testing.assert_array_equal(inteiro, em_blocos)


def test_o_que_passaria_por_outro_some_e_o_resto_fica(tmp_path):
    """A rejeição medida: um tom acima da nova metade da taxa (25 kHz) cairia em 10 kHz; some no chão dos códigos. Um na
    faixa útil sai com a amplitude de antes."""
    t = np.arange(400_000) / FS
    alto = 2.0 * np.sin(2 * np.pi * 40_000 * t)
    baixo = 1.0 * np.sin(2 * np.pi * 9_000 * t)
    captura = api.abrir_captura(capturar(tmp_path, [alto, baixo], (0, 1)))
    plano, novo = reduzir(captura, tmp_path / "r", fator=4)
    assert plano.taxa_nova_hz == 25_000 and plano.faixa_util_hz == 10_000

    def amplitude(canal, f):
        x = np.asarray(canal.amostras, dtype=np.float64)[2_000:-2_000] * canal.escala
        janela = np.blackman(len(x))
        base = np.exp(-2j * np.pi * f * np.arange(len(x)) / canal.taxa_hz)
        return 2 * abs(np.sum((x - x.mean()) * janela * base)) / np.sum(janela)

    falso = 40_000 - 25_000 - 5_000  # 40 kHz dobra em 25 − 15 = 10 kHz
    rejeicao_db = 20 * np.log10(max(1e-12, amplitude(novo.canais[0], falso)) / 2.0)
    assert rejeicao_db < -95, rejeicao_db
    assert amplitude(novo.canais[1], 9_000) == pytest.approx(1.0, rel=2e-4)


def test_o_filtro_e_plano_na_faixa_util_e_rejeita_da_nova_metade_em_diante():
    from scipy.signal import freqz

    for fator in (2, 7, 50):
        h = decimacao.filtro_antialias(fator)
        np.testing.assert_allclose(h, h[::-1])  # simétrico: a fase não muda
        w, resposta = freqz(h, worN=1 << 17)
        db = 20 * np.log10(np.maximum(np.abs(resposta), 1e-30))
        assert np.abs(db[w <= 0.8 * np.pi / fator]).max() < 1e-3
        assert db[w >= np.pi / fator].max() < -100


def test_a_saturacao_continua_contada(tmp_path):
    """O filtro tira os códigos da ponta: quem conta as saturadas é a captura original."""
    x = np.full(40_000, 1.0)
    x[10_000:10_004] = 20.0  # satura 4 amostras, em dois grupos de 4: a nova 2 500 (10 000 a 10 003)
    captura = api.abrir_captura(capturar(tmp_path, [x, np.zeros(40_000)], (0, 1)))
    assert np.count_nonzero(captura.canais[0].amostras == 65_535) == 4
    _, novo = reduzir(captura, tmp_path / "r", fator=4)
    assert novo.cabecalho.amostras_saturadas_por_canal == (1, 0)


def test_uma_captura_mais_curta_que_o_filtro(tmp_path):
    captura = api.abrir_captura(capturar(tmp_path, [np.full(400, 1.5)] * 2, (0, 1)))
    _, novo = reduzir(captura, tmp_path / "r", fator=100)
    assert len(novo.canais[0].amostras) == 4 and set(novo.canais[0].amostras) == {captura.canais[0].amostras[0]}


@pytest.mark.parametrize("versao", (3, 8))
def test_ate_a_v8_sai_em_h5_com_o_cabecalho_refeito(tmp_path, versao):
    """O ``.bin`` de antes da v9 não tem onde guardar o atraso entre os canais."""
    t = np.arange(20_000) / FS
    captura = api.abrir_captura(capturar(tmp_path, [np.sin(50 * t * (i + 1)) for i in range(3)], (0, 1, 4), versao))
    plano, novo = reduzir(captura, tmp_path / "r", 0.05, 0.15, canais=[1, 4], fator=2)
    assert plano.extensao == ".h5"
    assert [c.numero for c in novo.canais] == [1, 4] and novo.canais[0].taxa_hz == captura.canais[0].taxa_hz / 2
    assert [c.sonda_id for c in novo.canais] == ["sonda-1", "sonda-4"]
    assert novo.cabecalho.lista_canais == (1, 4) and novo.cabecalho.total_amostras_gravadas == 2 * plano.quadros
    antes, depois = (api.instante_da_primeira_amostra(c) for c in (captura, novo))
    if versao == 8:  # antes dela, a hora do cabeçalho é em segundos inteiros
        assert antes is not None and depois is not None
        assert (depois - antes).total_seconds() == pytest.approx(0.05, abs=1e-3)
    # Com um canal só não há atraso a guardar: continua em .bin.
    assert api.planejar_recorte(captura, 0, 1, canais=[4]).extensao == ".bin"


def test_um_h5_reduzido_e_o_recorte_dele(tmp_path):
    t = np.arange(40_000) / FS
    captura = api.abrir_captura(capturar(tmp_path, [np.sin(300 * t), np.cos(300 * t)], (3, 6), versao=8))
    _, meio = reduzir(captura, tmp_path / "a", 0.1, 0.3, fator=2)  # v8 com dois canais: sai em .h5
    assert meio.tipo == "h5"
    _, novo = reduzir(meio, tmp_path / "b", 0.05, 0.1, canais=[6], fator=5)
    assert novo.canais[0].taxa_hz == FS / 10 and len(novo.canais) == 1
    assert segundos_entre(captura, novo) == pytest.approx(0.15, abs=2e-3)
    assert [e["operacao"] for e in novo.edicoes] == ["recorte", "recorte"]
    with h5py.File(novo.caminho) as f5:
        assert list(atributo(f5, "canais_ordem")) == [6] and f5.attrs["num_canais"] == 1


def test_o_que_nao_da_para_reduzir_tem_a_razao(quatro, tmp_path):
    recusas: tuple[tuple[dict, str], ...] = (
        ({"canais": []}, "pelo menos um"),
        ({"canais": [1]}, "pelo menos um"),
        ({"fator": 0}, "inteiro"),
        ({"fator": 1_001}, "inteiro"),
        ({"canais": [0, 2, 5, 7]}, "inteira"),
    )
    for opcoes, razao in recusas:
        with pytest.raises(ErroSHAN, match=razao):
            api.planejar_recorte(quatro, 0, 1e9, **opcoes)
    bruto = bytearray(quatro.caminho.read_bytes())
    bruto[700] ^= 1
    estragada = tmp_path / "e.bin"
    estragada.write_bytes(bytes(bruto))
    assert not ler_cabecalho(estragada).crc32_valido
    with pytest.raises(ErroSHAN, match="estragado"):
        api.planejar_recorte(api.abrir_captura(estragada), 0, 1e9, fator=2)
