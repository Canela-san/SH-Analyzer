"""A incerteza de cada número (CIE-02): o orçamento contra um Monte Carlo independente.

O Monte Carlo daqui não usa nenhuma fórmula do módulo: sorteia um conversor inteiro por ensaio (o ganho, a referência, a
temperatura, o offset, o ruído, a sonda), digitaliza um sinal conhecido com ele, quantiza, e mede pelas contas da ``api``.
O desvio padrão do erro dos ensaios tem de bater com a incerteza combinada do orçamento.
"""

import json
import math
from dataclasses import replace

import numpy as np
import pytest
from supraharmonicos import api
from supraharmonicos.incerteza import (
    ADS8688,
    CadeiaDeMedida,
    Orcamento,
    erro_de_escalonamento,
    monte_carlo,
    normal,
    perda_no_bin,
    retangular,
    sem_sensor,
    vazamento,
)
from supraharmonicos.sonda import carregar_perfil_sonda

FAIXA = 10.24  # ±5,12 V
SEM_INL = replace(ADS8688, inl_lsb=0.0)  # a INL é um limite, e não um sorteio: o teste da cobertura a põe de volta


class Conversor:
    """Um conversor sorteado dentro do datasheet, com uma sonda de incerteza relativa ``u_sonda``."""

    def __init__(self, rng: np.random.Generator, escala: float = 1.0, u_sonda: float = 0.0, inl: bool = False):
        self.rng, self.escala = rng, escala
        relativo = 1.0
        for limite in (0.05e-2, 1e-3 / 4.096, 15.5e-6 * 10):
            relativo *= 1.0 + rng.uniform(-limite, limite)
        self.ganho = relativo * (1.0 + rng.normal(0.0, u_sonda))
        limite = 1e-3 + 3e-6 * 10 * FAIXA
        self.offset = rng.uniform(-limite, limite)
        self.sigma = FAIXA / (2 * math.sqrt(2)) * 10 ** (-89 / 20)
        self.inl = rng.uniform(-2, 2) * FAIXA / 65536 if inl else 0.0

    def ler(self, volts: np.ndarray) -> np.ndarray:
        """O sinal (no pino, em volts) digitalizado, na unidade física. O ruído do datasheet já tem a quantização."""
        x = volts * self.ganho + self.offset + self.rng.normal(0.0, self.sigma, len(volts))
        t = volts / (FAIXA / 2)
        return (x + self.inl * 2.598 * (t - t**3)) * self.escala  # uma curva cúbica de máximo ±INL


def cadeia(escala: float = 1.0, u_sonda: float = 0.0, adc=SEM_INL, taxa: float = 100_000.0) -> CadeiaDeMedida:
    return CadeiaDeMedida(adc, FAIXA, escala, taxa, lambda f: np.full(len(f), u_sonda))


def rede(fase: float, n: int, taxa: float, rms: float = 2.0, media: float = 0.0, f: float = 60.0) -> np.ndarray:
    t = np.arange(n) / taxa
    return media + rms * math.sqrt(2) * np.sin(2 * np.pi * f * t + fase)


# ------------------------------------------------------------------ o orçamento contra os ensaios


@pytest.mark.parametrize(("media", "u_sonda"), [(0.0, 0.0), (1.0, 0.0), (1.0, 0.005)])
def test_a_media_e_o_rms_batem_com_o_monte_carlo(media, u_sonda):
    rng, escala, taxa, n = np.random.default_rng(1), 25.0, 100_000.0, 10_000  # 6 ciclos inteiros
    erros_media, erros_rms, erros_ac = [], [], []
    rms = math.sqrt(4.0 + media**2)
    for _ in range(3000):
        y = Conversor(rng, escala, u_sonda).ler(rede(rng.uniform(0, 2 * np.pi), n, taxa, media=media))
        erros_media.append(y.mean() - media * escala)
        erros_rms.append(math.sqrt(np.mean(y**2)) - rms * escala)
        erros_ac.append(y.std() - 2.0 * escala)
    c = cadeia(escala, u_sonda)
    assert np.std(erros_media) == pytest.approx(c.da_media(media * escala, n).u, rel=0.05)
    assert np.std(erros_rms) == pytest.approx(c.do_rms(rms * escala, media * escala, n).u, rel=0.05)
    assert np.std(erros_ac) == pytest.approx(c.do_rms(2.0 * escala, 0.0, n).u, rel=0.05)


def test_uma_constante_somada_depois_nao_carrega_o_erro_do_ganho():
    """O offset de um traço é exato: só o que veio do conversor tem o erro relativo dele."""
    rng, n, somado = np.random.default_rng(10), 10_000, 3.0
    erros_media, erros_rms, certo = [], [], math.sqrt(4.0 + 4.0**2)
    for _ in range(3000):
        y = Conversor(rng, u_sonda=0.005).ler(rede(rng.uniform(0, 2 * np.pi), n, 100_000.0, media=1.0)) + somado
        erros_media.append(y.mean() - 4.0)
        erros_rms.append(math.sqrt(np.mean(y**2)) - certo)
    c = replace(cadeia(u_sonda=0.005), somado=somado)
    assert np.std(erros_media) == pytest.approx(c.da_media(4.0, n).u, rel=0.05)
    assert np.std(erros_rms) == pytest.approx(c.do_rms(certo, 4.0, n).u, rel=0.05)


def test_sem_o_dc_o_offset_sai_da_conta():
    nomes = {c.nome: c.u for c in replace(cadeia(), sem_dc=True).do_pico(1.0).componentes}
    assert nomes["offset do ADC"] == 0.0 and cadeia().offset > 1e-3


def test_o_pico_e_o_pico_a_pico_batem_com_o_monte_carlo():
    """Uma amostra conhecida no topo, e a diferença dela para a do fundo (o máximo de muitas amostras de ruído tem um viés,
    que o orçamento não promete)."""
    rng = np.random.default_rng(2)
    lidos = np.array([Conversor(rng).ler(np.array([4.0, -4.0])) for _ in range(40_000)])
    c = cadeia()
    assert np.std(lidos[:, 0]) == pytest.approx(c.do_pico(4.0).u, rel=0.03)
    assert np.std(lidos[:, 0] - lidos[:, 1]) == pytest.approx(c.do_pico_a_pico(8.0).u, rel=0.03)


@pytest.mark.parametrize("janela", ["hann", "blackmanharris", "flattop"])
def test_o_nivel_de_um_tom_bate_com_o_monte_carlo(janela):
    """Um tom de 100 mV em qualquer lugar entre dois bins do Welch, com 2 V de rede, lido pelos picos da api
    (refinados pela forma da janela) e pelo bin mais alto."""
    rng, taxa, n = np.random.default_rng(3), 100_000.0, 20_000
    p = api.ParametrosEspectro(metodo="welch", janela=janela, resolucao_hz=100.0)
    refinados, do_bin, t = [], [], np.arange(n) / taxa
    for _ in range(600):
        f = 20_000.0 + rng.uniform(-50, 50)
        tom = 0.1 * math.sqrt(2) * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi))
        e = api.espectro(Conversor(rng).ler(tom + rede(0.0, n, taxa)), taxa, p)
        (pico,) = api.picos(e, -60.0, freq_min=15_000, freq_max=25_000, maximo=1, distancia_minima_hz=3000)
        refinados.append(10 ** (pico.db / 20) / math.sqrt(2))
        perto = (e.freqs_hz > 19_000) & (e.freqs_hz < 21_000)
        do_bin.append(10 ** (e.db[perto].max() / 20) / math.sqrt(2))
    c = cadeia()
    for lidos, refinado in ((refinados, True), (do_bin, False)):
        o = c.do_tom(0.1, 20_000.0, resolucao_hz=100.0, janela=janela, refinado=refinado)
        medido = math.sqrt(
            np.mean((np.array(lidos) - 0.1) ** 2)
        )  # o escalonamento tem um viés: a raiz da média do erro²
        assert medido == pytest.approx(o.u, rel=0.10), (janela, refinado)


@pytest.mark.parametrize("janela", ["boxcar", "hann", "blackmanharris", "kaiser"])
def test_o_vizinho_diz_quanto_o_bin_perde(janela):
    """O erro de ler um tom no bin mais alto sai do nível do vizinho, sem saber onde o tom está."""
    taxa, t = 100_000.0, np.arange(20_000) / 100_000.0
    p = api.ParametrosEspectro(metodo="welch", janela=janela, kaiser_beta=14.0, resolucao_hz=100.0)
    for desvio in (0.0, 12.0, 31.0, 50.0):
        e = api.espectro(math.sqrt(2) * np.sin(2 * np.pi * (20_000 + desvio) * t), taxa, p)
        k = int(np.argmax(e.db))
        erro = 1.0 - 10 ** (e.db[k] / 20) / math.sqrt(2)
        vizinho = 10 ** ((max(e.db[k - 1], e.db[k + 1]) - e.db[k]) / 20)
        assert perda_no_bin(janela, 14.0, vizinho) == pytest.approx(erro, abs=2e-3), desvio
        o = cadeia().do_tom(1.0, 20_000, resolucao_hz=100, janela=janela, kaiser_beta=14.0, vizinho=vizinho)
        assert o.expandida >= erro


def test_o_piso_de_um_tom_fraco_bate_com_o_monte_carlo():
    """Um tom centrado no bin, 14 dB acima do ruído dele: a parte estatística e o que o ruído soma."""
    rng, taxa, n, sigma = np.random.default_rng(4), 100_000.0, 10_000, 0.02
    p = api.ParametrosEspectro(metodo="fft", janela="hann", sincronizar=False)
    piso = sigma * math.sqrt(1.5 * 2 / n)  # o RMS do ruído num bin da Hann (ENBW = 1,5), lido na escala de um tom
    t, lidos = np.arange(n) / taxa, []
    for _ in range(3000):
        y = 5 * piso * math.sqrt(2) * np.sin(2 * np.pi * 20_000 * t) + rng.normal(0, sigma, n)
        lidos.append(api.espectro(y, taxa, p).nivel_em(20_000))
    niveis = 10 ** (np.array(lidos) / 20) / math.sqrt(2)
    o = cadeia().do_tom(5 * piso, 20_000, resolucao_hz=10, sincronizado=True, piso=piso)
    u = {parte.nome: parte.u for parte in o.componentes}
    assert np.std(niveis) == pytest.approx(u["ruído no bin"], rel=0.06)
    assert math.sqrt(np.mean(niveis**2)) - 5 * piso == pytest.approx(u["ruído somado ao nível"], rel=0.2)


def test_o_nivel_de_uma_banda_bate_com_o_monte_carlo():
    """Ruído branco de nível conhecido, nas bandas de 200 Hz da IEC em janelas de 200 ms."""
    rng, taxa, n, sigma = np.random.default_rng(5), 100_000.0, 20_000, 0.05
    p = api.ParametrosBandasIEC(freq_min=10_000, freq_max=20_000)
    verdadeiro = sigma * math.sqrt(200 / (taxa / 2))
    erros = []
    for _ in range(60):
        y = Conversor(rng, u_sonda=0.02).ler(rng.normal(0, sigma, n))
        erros.extend(api.bandas_iec(y, taxa, p).bandas.niveis[0] - verdadeiro)
    o = cadeia(u_sonda=0.02).da_banda(verdadeiro, 14_900, 15_100, bins_independentes=200 * 0.2)
    assert math.sqrt(np.mean(np.array(erros) ** 2)) == pytest.approx(o.u, rel=0.08)


def test_a_frequencia_bate_com_o_monte_carlo():
    rng, taxa, n = np.random.default_rng(6), 20_000.0, 20_000
    lidas = []
    for _ in range(300):
        relogio = 1.0 + rng.uniform(-50e-6, 50e-6)
        y = Conversor(rng).ler(rede(rng.uniform(0, 2 * np.pi), n, taxa, f=60.0 * relogio))
        lidas.append(api.cruzamentos_da_fundamental(y, taxa, 40, 70)[1])
    assert np.std(lidas) == pytest.approx(cadeia(taxa=taxa).da_fundamental(60.0, 2.0, n / taxa).u, rel=0.15)


def test_a_expandida_cobre_95_por_cento_com_a_linearidade():
    """Com a INL de volta (uma curva cúbica sorteada dentro do limite), ±U contém o valor verdadeiro em pelo menos 95 %."""
    rng, n = np.random.default_rng(7), 10_000
    o = cadeia(adc=ADS8688).do_rms(math.sqrt(5.0), 1.0, n)
    dentro = 0
    for _ in range(2000):
        y = Conversor(rng, inl=True).ler(rede(rng.uniform(0, 2 * np.pi), n, 100_000.0, media=1.0))
        dentro += abs(math.sqrt(np.mean(y**2)) - math.sqrt(5.0)) <= o.expandida
    assert dentro / 2000 >= 0.95


# ------------------------------------------------------------------ as partes


def test_a_conta_feita_a_mao():
    """O exemplo do docs/uncertainty.md: 2 V RMS sem nível constante, na faixa de ±5,12 V, 1 s a 400 kS/s."""
    o = CadeiaDeMedida(ADS8688, 10.24, 1.0, 400_000, sem_sensor).do_rms(2.0, 0.0, 400_000)
    u = {parte.nome: parte.u for parte in o.componentes}
    assert u["ganho do ADC"] == pytest.approx(2.0 * 0.0005 / math.sqrt(3))  # 577 µV
    assert u["referência do ADC"] == pytest.approx(2.0 / 4096 / math.sqrt(3), rel=1e-9)  # 282 µV
    assert u["temperatura"] == pytest.approx(2.0 * 155e-6 / math.sqrt(3))  # 179 µV
    assert u["linearidade do ADC"] == pytest.approx(2 * 156.25e-6 / math.sqrt(3))  # 180 µV
    assert "offset do ADC" not in u and not o.faltando
    assert o.u == pytest.approx(0.691e-3, rel=2e-3)
    assert o.expandida == 2 * o.u and o.relativa == pytest.approx(0.0691e-2, rel=2e-3)


def test_a_correcao_da_sonda_multiplica_o_que_entra_depois_dela():
    """A sonda atenua 10 vezes acima de 10 kHz, e a correção devolve o sinal e multiplica por 10 o ruído do conversor ali."""
    rng, taxa, n = np.random.default_rng(11), 100_000.0, 20_000

    def corrigir(freqs):
        return np.where(np.asarray(freqs) > 10_000, 10.0, 1.0)

    plana = replace(cadeia(taxa=taxa), correcao=None)
    c = replace(plana, correcao=corrigir)
    espectro = np.fft.rfft(rng.normal(0, plana.ruido, n)) * corrigir(np.fft.rfftfreq(n, 1 / taxa))
    assert np.std(np.fft.irfft(espectro, n)) == pytest.approx(c.ruido, rel=0.02)
    u = {p.nome: p.u for p in c.do_tom(1e-3, 20e3, resolucao_hz=10, maior=(60.0, 2.0)).componentes}
    sem = {p.nome: p.u for p in plana.do_tom(1e-3, 20e3, resolucao_hz=10, maior=(60.0, 2.0)).componentes}
    assert u["distorção do ADC"] == pytest.approx(10 * sem["distorção do ADC"])


def test_sem_a_incerteza_da_sonda_o_orcamento_avisa():
    c = CadeiaDeMedida(ADS8688, FAIXA, 100.0, 100_000)
    for o in (c.da_media(1.0, 10), c.do_rms(1.0, 0.0, 10), c.do_tom(1.0, 5e3, resolucao_hz=100)):
        assert o.faltando == ("a incerteza da sonda ou do divisor",)
    assert not c.da_fundamental(60.0, 100.0, 1.0).faltando  # a sonda não muda a frequência


def test_o_intervalo_em_db_bate_com_o_do_suplemento_1():
    """A transformação exata das pontas, contra a propagação das distribuições (com 20 %, a linear erra 0,2 dB)."""
    o = Orcamento(1.0, tuple(c for c in cadeia(u_sonda=0.1).da_media(1.0, 1).componentes if c.nome == "sonda"))
    r = monte_carlo(lambda g: 20 * np.log10(g), {"g": normal(0.1, 1.0)}, n=400_000, semente=8)
    baixo, alto = o.em_db
    assert (baixo, alto) == pytest.approx(r.intervalo, abs=0.06)
    assert -baixo > alto  # assimétrico
    assert Orcamento(0.0, o.componentes).em_db == (-math.inf, math.inf)


def test_o_monte_carlo_generico():
    """A soma de duas retangulares iguais é triangular: u = a·√(2/3), e o intervalo de 95 % é conhecido."""
    entradas = {"a": retangular(1.0), "b": retangular(1.0, centro=3.0)}
    r = monte_carlo(lambda a, b: a + b, entradas, n=400_000, semente=9)
    ponta = 2 - math.sqrt(8 * 0.025)
    assert r.media == pytest.approx(3.0, abs=0.01) and r.u == pytest.approx(math.sqrt(2 / 3), rel=0.01)
    assert r.intervalo == pytest.approx((3 - ponta, 3 + ponta), abs=0.02)
    assert monte_carlo(lambda a: a, {"a": normal(1.0)}, 100, 1) == monte_carlo(lambda a: a, {"a": normal(1.0)}, 100, 1)


def test_o_escalonamento_e_o_vazamento_das_janelas():
    """O erro de ½ bin da Hann é 1,42 dB, e o RMS no bin fica perto de 0,5 dB (a parábola o reduz a um quarto); a flat-top
    não erra. O vazamento da retangular a 10 bins é ~1/(10π)."""
    assert 0.06 < erro_de_escalonamento("hann") < 0.09
    assert erro_de_escalonamento("hann", 0.0, True) < 0.02
    assert erro_de_escalonamento("flattop") < 0.002
    assert vazamento("retangular", 0.0, 10.0) == pytest.approx(1 / (math.pi * 9.5), rel=0.15)
    assert vazamento("hann", 0.0, 100.0) < 1e-5 and vazamento("hann", 0.0, 1e6) <= vazamento("hann", 0.0, 1000.0)


# ------------------------------------------------------------------ a incerteza do perfil da sonda


def _perfil(pasta, **campos):
    dados = {
        "id": "prova",
        "tipo": "resposta_frequencia",
        "pontos": [
            {"freq_hz": 100, "ganho": 1.0, "desvio_pct": 0.0},
            {"freq_hz": 10_000, "ganho": 0.9, "desvio_pct": 1.0},
        ],
        "faixa_freq_valida_hz": [100, 10_000],
    } | campos
    (pasta / "prova.json").write_text(json.dumps(dados))
    return carregar_perfil_sonda(pasta / "prova.json")


def test_o_perfil_traz_a_incerteza(tmp_path):
    p = _perfil(tmp_path, incerteza_estimada_pct=2.0)
    assert p.incerteza_em(np.array([100, 10_000])) == pytest.approx([0.01, math.hypot(0.01, 0.01)])
    assert (
        _perfil(tmp_path).incerteza_em(np.array([100])) is None
    )  # só o desvio das repetições não diz o erro da referência
    for sem in ("dois", -1.0, 0.0):  # o zero é o do modelo do arquivo, e não uma sonda perfeita
        assert _perfil(tmp_path, incerteza_estimada_pct=sem).incerteza_em(np.array([100])) is None
    c = CadeiaDeMedida(ADS8688, FAIXA, 1.0, 100_000, p.incerteza_em)
    u = {parte.nome: parte.u for parte in c.do_tom(1.0, 10_000, resolucao_hz=100).componentes}
    assert u["sonda"] == pytest.approx(math.hypot(0.01, 0.01))
