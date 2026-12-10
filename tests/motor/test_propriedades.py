"""Testes de propriedades (QLD-04 do docs/master-plan.md): invariantes que valem para qualquer entrada, e não só para os
exemplos escolhidos à mão. O Hypothesis gera as entradas e, quando uma falha, encolhe-a até a menor que ainda falha.

Os perfis (``tests/conftest.py``): na CI e na máquina de quem desenvolve, ``derandomize`` (as mesmas entradas a cada
rodada: uma falha se repete); na rodada noturna, ``HYPOTHESIS_PROFILE=noturno`` faz a busca longa, com entradas novas.
"""

from __future__ import annotations

import math
import struct
import tempfile
import zlib
from pathlib import Path

import numpy as np
import pytest

hypothesis = pytest.importorskip("hypothesis")

from capturas_sinteticas import montar_cabecalho  # noqa: E402
from hypothesis import assume, given  # noqa: E402
from hypothesis import strategies as st  # noqa: E402
from supraharmonicos.amostras import converter_para_tensao  # noqa: E402
from supraharmonicos.cabecalho import interpretar_cabecalho  # noqa: E402
from supraharmonicos.compactacao import Desentrelacamento, desfazer_transformacao, ler_fluxo  # noqa: E402
from supraharmonicos.conversao import bin_para_csv, csv_para_bin  # noqa: E402
from supraharmonicos.espectro import calcular_espectro, calcular_espectro_welch, obter_janela  # noqa: E402
from supraharmonicos.filtros import projetar_filtro_sos  # noqa: E402

JANELAS = ("boxcar", "hann", "blackmanharris", "flattop", "kaiser")


def _sinal(semente: int, n: int, escala: float, media: float = 0.0) -> np.ndarray:
    """Um sinal de ruído com a semente do Hypothesis (que a encolhe): arrays inteiros gerados elemento a elemento
    seriam lentos e cheios de casos degenerados que não dizem nada sobre as contas."""
    return media + escala * np.random.default_rng(semente).standard_normal(n)


# ---------------------------------------------------------------------------------------------------- o cabeçalho
_TEXTO_ASCII = st.text(st.characters(min_codepoint=0x20, max_codepoint=0x7E), max_size=60)
_ID_DE_SONDA = st.text(st.sampled_from("abcdefghijklmnopqrstuvwxyz0123456789_-"), max_size=31)


@st.composite
def _cabecalhos(draw):
    versao = draw(st.integers(1, 9))
    canais = sorted(draw(st.sets(st.integers(0, 7), min_size=1, max_size=8)))
    k = len(canais)
    campos = dict(
        n_por_canal=draw(st.integers(1, 10_000_000)),
        canais=canais,
        grandezas=draw(st.lists(st.integers(0, 2), min_size=k, max_size=k)),
        sondas=draw(st.lists(_ID_DE_SONDA, min_size=k, max_size=k)),
        fs_total=draw(st.integers(1_000, 500_000)),
        versao=versao,
        titulo=draw(_TEXTO_ASCII),
        descricao=draw(_TEXTO_ASCII),
        timestamp_unix=draw(st.integers(0, 2**40)),
    )
    if versao >= 3:
        campos["codigos_faixa_adc"] = draw(st.lists(st.integers(0, 2), min_size=k, max_size=k))
    return campos


@given(_cabecalhos())
def test_o_cabecalho_de_qualquer_versao_volta_com_os_mesmos_campos(campos):
    bruto = montar_cabecalho(**campos)
    c = interpretar_cabecalho(bruto, "propriedade")
    assert c is not None and c.crc32_valido
    k = len(campos["canais"])
    assert c.versao_cabecalho == campos["versao"]
    assert c.num_canais == k and tuple(c.lista_canais)[:k] == tuple(campos["canais"])
    assert c.frequencia_hz == campos["fs_total"] and c.timestamp_unix == campos["timestamp_unix"]
    assert c.titulo == campos["titulo"] and c.descricao == campos["descricao"]
    if campos["versao"] >= 2:
        assert tuple(c.grandeza_por_canal)[:k] == tuple(campos["grandezas"])
        assert tuple(c.sonda_id_por_canal)[:k] == tuple(campos["sondas"])
    if campos["versao"] >= 3:
        assert tuple(c.faixa_adc_codigo_por_canal)[:k] == tuple(campos["codigos_faixa_adc"])


@given(_cabecalhos(), st.data())
def test_qualquer_bit_trocado_no_cabecalho_e_percebido(campos, dados):
    """O CRC-32 cobre o cabeçalho inteiro: um bit trocado fora dele nunca passa por um cabeçalho válido."""
    bruto = bytearray(montar_cabecalho(**campos))
    c = interpretar_cabecalho(bytes(bruto), "propriedade")
    tamanho = c.tamanho_cabecalho if campos["versao"] >= 9 else 1024
    crc = next(i for i in range(len(bruto) - 3) if struct.unpack_from("<I", bruto, i)[0] == c.header_crc32)
    posicao = dados.draw(st.integers(0, tamanho - 1).filter(lambda i: not crc <= i < crc + 4))
    bruto[posicao] ^= 1 << dados.draw(st.integers(0, 7))
    try:
        trocado = interpretar_cabecalho(bytes(bruto), "propriedade")
    except Exception:  # noqa: BLE001 (recusar o arquivo também percebe a troca)
        return
    assert trocado is None or not trocado.crc32_valido


def _valor_do_campo(campo):
    """A estratégia de um valor de ``campo`` da tabela do formato (formato_shan): o tipo do ``struct`` decide."""
    if campo.texto:
        tamanho = int(campo.tipo[:-1])
        return st.binary(min_size=tamanho, max_size=tamanho)
    limites = {"B": 8, "H": 16, "I": 32, "Q": 64}
    if campo.tipo == "d":
        return st.floats(allow_nan=False)
    return st.integers(0, 2 ** limites[campo.tipo] - 1)


@st.composite
def _campos_da_tabela(draw, campos):
    return {
        c.nome: draw(_valor_do_campo(c))
        if c.contagem == 1
        else tuple(draw(st.lists(_valor_do_campo(c), min_size=c.contagem, max_size=c.contagem)))
        for c in campos
    }


def _partes_do_formato():
    from supraharmonicos import formato_shan as shan

    return [*shan.LEIAUTES.values(), shan.EXTENSAO_V9, shan.RESERVA_V9]


@given(st.sampled_from(range(10)).flatmap(lambda i: st.tuples(st.just(i), _campos_da_tabela(_partes_do_formato()[i]))))
def test_a_tabela_do_formato_le_o_que_escreve(parte):
    """EST-05: cada versão (e a extensão e a reserva da v9) escrita pela tabela e lida de volta dá os mesmos campos."""
    from supraharmonicos import formato_shan as shan

    indice, valores = parte
    campos = _partes_do_formato()[indice]
    bruto = shan.escrever(campos, valores)
    assert len(bruto) == shan.tamanho(campos)
    assert shan.ler(campos, bruto) == valores


@given(st.integers(0, 9), st.data())
def test_os_bytes_de_qualquer_cabecalho_voltam_iguais(indice, dados):
    """E o contrário: quaisquer bytes, lidos pela tabela e escritos de novo, voltam iguais, bit a bit (nada se perde
    na leitura, nem um NaN de um campo de ponto flutuante)."""
    from supraharmonicos import formato_shan as shan

    campos = _partes_do_formato()[indice]
    bruto = dados.draw(st.binary(min_size=shan.tamanho(campos), max_size=shan.tamanho(campos)))
    assert shan.escrever(campos, shan.ler(campos, bruto)) == bruto


@given(st.integers(1, 9), st.data())
def test_o_cabecalho_escrito_pela_tabela_e_lido_pelo_aplicativo(versao, dados):
    """Um cabeçalho de qualquer versão montado pela tabela, com o CRC certo, é lido pelo ``interpretar_cabecalho`` com
    os mesmos números (os campos que não são texto nem convertidos)."""
    from supraharmonicos import formato_shan as shan

    campos = shan.leiaute(versao)
    valores = dados.draw(_campos_da_tabela(campos))
    valores.update(magic=b"SHAN", versao_cabecalho=versao, num_canais=dados.draw(st.integers(0, 8)), header_crc32=0)
    bruto = bytearray(shan.escrever(campos, valores))
    bruto += bytes(1024 - len(bruto))
    if versao >= 9:
        struct.pack_into("<I", bruto, 8, 4096)
        bruto += bytes(4096 - len(bruto))
    struct.pack_into("<I", bruto, shan.posicao(campos, "header_crc32"), zlib.crc32(bytes(bruto)))
    c = interpretar_cabecalho(bytes(bruto), "propriedade")
    assert c is not None and c.crc32_valido and c.versao_cabecalho == versao
    k = valores["num_canais"]
    for nome in (
        "timestamp_unix",
        "frequencia_hz",
        "auto_seq_mask",
        "samples_per_buffer",
        "bytes_por_amostra",
        "pru_clock_hz",
        "sample_period_ticks",
        "blocos_gravados",
        "total_amostras_gravadas",
    ):
        assert getattr(c, nome) == valores[nome], nome
    assert c.lista_canais == tuple(valores["lista_canais"][:k])
    if versao >= 2:
        assert c.grandeza_por_canal == tuple(valores["grandeza_por_canal"][:k])


# ---------------------------------------------------------------------------------------------------- a conversão
@given(
    st.sampled_from(("uint16", "int16")), st.integers(0, 2**32 - 1), st.integers(1, 3000), st.sampled_from((1, 2, 3, 8))
)
def test_bin_para_csv_e_de_volta_da_os_mesmos_bytes(formato, semente, n, canais):
    tipo = np.uint16 if formato == "uint16" else np.int16
    info = np.iinfo(tipo)
    codigos = np.random.default_rng(semente).integers(info.min, info.max, size=n * canais, endpoint=True, dtype=tipo)
    with tempfile.TemporaryDirectory() as pasta:
        original, csv, volta = Path(pasta) / "a.bin", Path(pasta) / "a.csv", Path(pasta) / "b.bin"
        codigos.tofile(original)
        lista = list(range(canais))
        bin_para_csv(
            original,
            csv,
            formato,
            0,
            None,
            True,
            lista,
            [20.48] * canais,
            [1.0] * canais,
            [10.24 if formato == "uint16" else 0.0] * canais,
            tamanho_chunk=777,
        )
        csv_para_bin(csv, volta, formato, 0, None, tamanho_chunk=555)
        assert volta.read_bytes() == original.read_bytes()


@given(
    st.sampled_from(("uint16", "int16")),
    st.integers(0, 2**32 - 1),
    st.sampled_from((5.12, 10.24, 20.48)),
    st.floats(1e-3, 1e3),
)
def test_codigos_para_volts_e_de_volta_dao_os_mesmos_codigos(formato, semente, faixa, ganho):
    tipo = np.uint16 if formato == "uint16" else np.int16
    info = np.iinfo(tipo)
    codigos = np.random.default_rng(semente).integers(info.min, info.max, size=500, endpoint=True, dtype=tipo)
    offset = faixa / 2 if formato == "uint16" else 0.0
    volts = converter_para_tensao(codigos, faixa, ganho, formato, offset)
    escala = (32768.0 if formato == "int16" else 65536.0) / faixa
    de_volta = np.rint((volts / ganho + offset) * escala).astype(np.int64)
    assert np.array_equal(de_volta, codigos.astype(np.int64))
    ordem = np.argsort(codigos, kind="stable")
    assert np.all(np.diff(volts[ordem]) >= 0)  # monótona: mais código, mais tensão


# ---------------------------------------------------------------------------------------------------- o espectro
def _psd(db: np.ndarray) -> np.ndarray:
    return 10.0 ** (db / 10.0)


@given(
    st.integers(0, 2**32 - 1), st.integers(16, 4096), st.floats(1e-2, 1e3), st.floats(-1e3, 1e3), st.floats(1e3, 1e6)
)
def test_parseval_na_fft_retangular(semente, n, escala, media, fs):
    """A soma da densidade (modo ruído) vezes a resolução é a variância do sinal: a energia não some nem aparece."""
    x = _sinal(semente, n, escala, media)
    freqs, db = calcular_espectro(x, fs, "boxcar", 0.0, modo="ruido")
    df = fs / n
    assert np.sum(_psd(db)) * df == pytest.approx(np.var(x), rel=1e-9)
    assert freqs[1] - freqs[0] == pytest.approx(df)


@given(st.integers(0, 2**32 - 1), st.integers(16, 4096), st.sampled_from(JANELAS), st.floats(0.0, 20.0))
def test_parseval_com_qualquer_janela(semente, n, janela, beta):
    """Com janela: a energia do trecho janelado (sem a média ponderada) dividida pela energia da janela."""
    fs = 100_000.0
    x = _sinal(semente, n, 1.0)
    w = obter_janela(janela, n, beta)
    _, db = calcular_espectro(x, fs, janela, beta, modo="ruido")
    janelado = (x - (x @ w) / np.sum(w)) * w
    assert np.sum(_psd(db)) * fs / n == pytest.approx(np.sum(janelado**2) / np.sum(w**2), rel=1e-9)


@given(
    st.integers(0, 2**32 - 1),
    st.integers(64, 6000),
    st.sampled_from((500.0, 1000.0, 2500.0)),
    st.sampled_from((0.0, 0.25, 0.5, 0.75)),
)
def test_parseval_no_welch(semente, n, resolucao, sobreposicao):
    """No Welch retangular: a média das variâncias dos segmentos que ele de fato usou."""
    fs = 100_000.0
    x = _sinal(semente, n, 1.0)
    segmento = max(16, int(round(fs / resolucao)))
    assume(n >= segmento)
    _, db, n_segmentos = calcular_espectro_welch(x, fs, "boxcar", 0.0, resolucao, sobreposicao, modo="ruido")
    passo = max(1, int(round(segmento * (1.0 - sobreposicao))))
    variancias = [np.var(x[i * passo : i * passo + segmento]) for i in range(n_segmentos)]
    assert n_segmentos == (n - segmento) // passo + 1
    assert np.sum(_psd(db)) * fs / segmento == pytest.approx(np.mean(variancias), rel=1e-9)


@given(
    st.integers(0, 2**32 - 1),
    st.integers(16, 2048),
    st.floats(1e-3, 1e3),
    st.booleans(),
    st.sampled_from(JANELAS),
    st.sampled_from(("tom", "ruido")),
)
def test_o_espectro_e_linear_na_amplitude(semente, n, fator, negativo, janela, modo):
    """Multiplicar o sinal por a soma 20·log10|a| dB em cada bin (fora do piso numérico)."""
    x = _sinal(semente, n, 1.0)
    a = -fator if negativo else fator
    _, db = calcular_espectro(x, 50_000.0, janela, 8.6, modo=modo)
    _, db_a = calcular_espectro(a * x, 50_000.0, janela, 8.6, modo=modo)
    acima_do_piso = db > (-200.0 if modo == "ruido" else -230.0) + 40.0
    assert np.allclose(db_a[acima_do_piso], db[acima_do_piso] + 20 * math.log10(fator), atol=1e-6)


@given(st.integers(0, 2**32 - 1), st.integers(16, 2048), st.floats(-1e4, 1e4), st.sampled_from(JANELAS))
def test_um_nivel_constante_nao_muda_o_espectro(semente, n, nivel, janela):
    """A média ponderada pela janela sai antes da FFT: somar uma constante não muda nenhum bin."""
    x = _sinal(semente, n, 1.0)
    _, db = calcular_espectro(x, 50_000.0, janela, 8.6, modo="tom")
    _, db_c = calcular_espectro(x + nivel, 50_000.0, janela, 8.6, modo="tom")
    visivel = db > -150.0
    assert np.allclose(db_c[visivel], db[visivel], atol=1e-6 * max(1.0, abs(nivel)))


# ---------------------------------------------------------------------------------------------------- os filtros
@st.composite
def _filtros(draw):
    fs = draw(st.floats(1_000.0, 1_000_000.0))
    tipo = draw(st.sampled_from(("low", "high", "bandpass", "bandstop")))
    ordem = draw(st.integers(1, 8))
    if tipo in ("low", "high"):
        corte = draw(st.floats(0.005, 0.95)) * fs / 2
    else:
        baixo = draw(st.floats(0.005, 0.75))
        alto = draw(st.floats(baixo * 1.2, 0.95))
        corte = (baixo * fs / 2, alto * fs / 2)
    return fs, tipo, corte, ordem


@given(_filtros())
def test_o_filtro_projetado_e_estavel(filtro):
    """Todos os polos de todas as seções dentro do círculo unitário: o filtro nunca diverge."""
    sos = projetar_filtro_sos(*filtro)
    for secao in sos:
        polos = np.roots(secao[3:])
        assert np.all(np.abs(polos) < 1.0), (filtro, polos)


# ---------------------------------------------------------------------------------------------------- a compactação
@given(
    st.integers(0, 4096),
    st.integers(2, 8),
    st.integers(1, 3000),
    st.integers(0, 300),
    st.integers(0, 2**32 - 1),
    st.data(),
)
def test_desentrelacar_e_voltar_da_o_mesmo_arquivo(prefixo, canais, quadros, cauda, semente, dados):
    """As transformações que o ``escolher_transformacao`` faz (2 canais ou mais, um quadro ou mais), em qualquer
    arquivo: o fluxo é uma permutação dos bytes, lido em pedaços dá o mesmo, e a volta é exata."""
    transf = Desentrelacamento(prefixo, canais, quadros)
    tamanho = transf.fim_amostras + cauda
    original = np.random.default_rng(semente).integers(0, 256, size=tamanho, dtype=np.uint8).tobytes()
    corte = dados.draw(st.integers(0, tamanho))
    with tempfile.TemporaryDirectory() as pasta:
        caminho, fluxo, volta = Path(pasta) / "a.bin", Path(pasta) / "fluxo", Path(pasta) / "b.bin"
        caminho.write_bytes(original)
        inteiro = ler_fluxo(caminho, transf, 0, tamanho)
        assert ler_fluxo(caminho, transf, 0, corte) + ler_fluxo(caminho, transf, corte, tamanho) == inteiro
        assert sorted(inteiro) == sorted(original)  # só uma permutação dos bytes
        fluxo.write_bytes(inteiro)
        desfazer_transformacao(fluxo, transf, volta, tamanho)
        assert volta.read_bytes() == original


# ---------------------------------------------------------------------------------------------------- o pedido
@st.composite
def _pedidos(draw):
    from sh_placa.pedido import FAIXAS_V, GRANDEZAS, MODOS_SPI, Canal, PedidoDeCaptura

    numeros = draw(st.sets(st.integers(0, 7), min_size=1, max_size=8))
    canais = tuple(
        Canal(
            n,
            grandeza=draw(st.sampled_from(GRANDEZAS)),
            sonda=draw(_ID_DE_SONDA),
            faixa_v=draw(st.sampled_from(FAIXAS_V)),
            ganho=draw(st.none() | st.floats(1e-3, 1e4, allow_nan=False)),
        )
        for n in sorted(numeros)
    )
    duracao = draw(st.none() | st.sampled_from((0.5, 1.0, 2.5, 10.0, 60.0, 120.0, 3600.0, 7200.0)))
    return PedidoDeCaptura(
        canais=canais,
        taxa_hz=draw(st.integers(1_000, 400_000)),
        duracao_s=duracao,
        blocos=draw(st.integers(0, 1000)),
        titulo=draw(_TEXTO_ASCII.filter(lambda t: not t.startswith("-"))),
        descricao=draw(_TEXTO_ASCII.filter(lambda t: not t.startswith("-"))),
        spi=draw(st.sampled_from(MODOS_SPI)),
        amostras_por_bloco=draw(st.none() | st.integers(1_024, 1_048_576)),
    )


@given(_pedidos())
def test_a_linha_de_comando_do_pedido_e_um_ponto_fixo(pedido):
    """Os argumentos de um pedido que o ``ler_adc`` aceita, lidos, guardam os canais, a taxa e os textos; o pedido
    lido, escrito e lido de novo é o mesmo, com os mesmos argumentos: nada se perde nem muda entre a interface e a
    placa. (O primeiro texto pode mudar: um ``--amostras-por-bloco`` fora dos quadros dos canais é arredondado para
    cima, como o C faz, e o pedido já o usava arredondado: ``amostras_do_bloco``.)"""
    from sh_placa.pedido import ErroDeUso, ler_argumentos

    argumentos = pedido.argumentos()
    try:
        lida = ler_argumentos(argumentos)
    except ErroDeUso:
        assume(False)
        return
    assert lida.pedido.numeros == pedido.numeros and lida.pedido.taxa_hz == pedido.taxa_hz
    assert lida.pedido.canais == pedido.canais
    assert lida.pedido.titulo == pedido.titulo and lida.pedido.descricao == pedido.descricao
    assert lida.pedido.amostras_do_bloco == pedido.amostras_do_bloco
    de_novo = lida.pedido.argumentos()
    segunda = ler_argumentos(de_novo).pedido
    assert segunda == lida.pedido and segunda.argumentos() == de_novo


def test_ha_pelo_menos_dez_propriedades():
    """O pronto-quando do QLD-04: dez propriedades ou mais na suíte."""
    propriedades = [nome for nome, f in globals().items() if nome.startswith("test_") and hasattr(f, "hypothesis")]
    assert len(propriedades) >= 10, propriedades
