"""A incerteza dos números da interface (CIE-02): a cadeia de medida que sai do canal, da cadeia e do ganho do traço, e os
orçamentos das medidas, dos níveis do espectro e das bandas. Sem Qt."""

import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from sh_analyzer_gui.dados import cadeia as cad
from sh_analyzer_gui.dados import incerteza as inc
from supraharmonicos import api
from supraharmonicos.sonda import PerfilSonda

FS = 100_000
VAZIA = cad.Cadeia()


@pytest.fixture
def captura(tmp_path):
    t = np.arange(FS) / FS
    sinal = 2 * np.sin(2 * np.pi * 60 * t) + 0.1 * np.sin(2 * np.pi * 9_103 * t) + 0.5
    caminho = escrever_bin(
        tmp_path / "a.bin", [sinal, sinal], versao=9, grandezas=(0, 1), extensao={"ganhos": [1.0, 20.0]}
    )
    return api.abrir_captura(caminho)


def perfil(estimada: float | None) -> PerfilSonda:
    return PerfilSonda(
        "prova",
        "resposta_frequencia",
        Path("prova.json"),
        np.array([10.0, 50_000.0]),
        np.array([1.0, 1.0]),
        (10.0, 50_000.0),
        incerteza_estimada=estimada,
    )


def test_a_cadeia_de_medida_e_a_do_canal_e_a_do_traco(captura):
    canal = captura.canal(1)
    medida, motivo = inc.cadeia_de_medida(captura, 1, VAZIA, None, ganho=-2.0, offset=3.0)
    assert motivo == "" and medida is not None
    assert medida.escala == pytest.approx(-40.0) and medida.somado == 3.0 and medida.taxa_hz == canal.taxa_hz
    assert medida.lsb == pytest.approx(abs(canal.escala) * 2.0)  # um código, com o ganho do traço
    assert medida.incerteza_do_sensor is None  # o ganho de 20 A/V é de uma sonda, e ninguém disse o erro dela
    assert inc.das_medidas(medida, api.medir_regiao(captura, 1, 0, FS)).so_o_conversor


def test_um_traco_sem_orcamento_diz_por_que(captura):
    derivada = cad.Cadeia((cad.Derivar(),))
    assert inc.cadeia_de_medida(captura, 0, derivada, None) == (None, inc.OUTRA_GRANDEZA)
    desligada = cad.Cadeia((cad.Derivar(ligada=False),))
    assert inc.cadeia_de_medida(captura, 0, desligada, None)[0] is not None
    sem_faixa = replace(captura, canais=tuple(replace(c, faixa_confiavel=False) for c in captura.canais))
    assert inc.cadeia_de_medida(sem_faixa, 0, VAZIA, None) == (None, inc.SEM_A_FAIXA)
    de_fora = replace(captura, hdf5=api.OrigemDoHdf5("a.csv", (0, 10), None, importado_de="osciloscópio"))
    assert inc.cadeia_de_medida(de_fora, 0, VAZIA, None) == (None, inc.DADOS_DE_FORA)


def test_a_incerteza_da_sonda_vem_do_perfil_aplicado(captura):
    correcao = cad.Cadeia((cad.CorrecaoSonda(),))
    contexto = cad.ContextoDaCadeia(FS, perfil_do_canal=perfil(0.02))
    medida, _ = inc.cadeia_de_medida(captura, 1, correcao, contexto)
    u = {c.nome: c.u for c in medida.do_rms(100.0, 0.0, FS).componentes}
    assert u["sonda"] == pytest.approx(1.0)  # 2 % expandida: 1 % padrão
    sem, _ = inc.cadeia_de_medida(captura, 1, correcao, replace(contexto, perfil_do_canal=perfil(None)))
    assert sem.incerteza_do_sensor is None


def test_o_passa_altas_leva_o_offset_do_conversor(captura):
    for etapa in (cad.Filtro(filtro="passa_altas", cortes=(2000.0,)), cad.RemoverDC()):
        assert inc.cadeia_de_medida(captura, 0, cad.Cadeia((etapa,)), None)[0].offset == 0.0
    baixas = cad.Cadeia((cad.Filtro(filtro="passa_baixas", cortes=(2000.0,)),))
    assert inc.cadeia_de_medida(captura, 0, baixas, None)[0].offset > 0.0


def test_o_nivel_de_um_tom_no_espectro_cabe_no_mais_ou_menos(captura):
    """O tom de 0,1 V de pico a 9 103 Hz, fora do centro do bin: o nível lido mais a incerteza contém o certo."""
    medida, _ = inc.cadeia_de_medida(captura, 0, VAZIA, None)
    assert medida is not None
    certo = 0.1 / math.sqrt(2)
    for parametros in (
        api.ParametrosEspectro(metodo="welch", resolucao_hz=10.0),
        api.ParametrosEspectro(metodo="fft"),
        api.ParametrosEspectro(metodo="fft", sincronizar=False, janela="blackmanharris"),
    ):
        e = api.espectro(api.sinal_do_canal(captura, 0), FS, parametros)
        niveis = api.incerteza.NiveisDoEspectro(medida, e)
        o = niveis.no_bin(9_103.0)
        assert abs(o.valor - certo) <= o.expandida and o.relativa < 0.8, parametros
        assert niveis.maior[0] == pytest.approx(60.0, abs=e.resolucao_hz)
        assert niveis.piso_em(int(9_103 / e.resolucao_hz)) < 1e-3


def test_o_rms_das_bandas_tem_um_orcamento_por_banda(captura):
    medida, _ = inc.cadeia_de_medida(captura, 0, VAZIA, None)
    assert medida is not None
    bandas = api.bandas_iec(
        api.sinal_do_canal(captura, 0), FS, api.ParametrosBandasIEC(freq_min=2_000, freq_max=20_000)
    )
    orcamentos = inc.das_bandas(medida, bandas.bandas)
    assert len(orcamentos) == len(bandas.bandas.centros_hz)
    do_tom = orcamentos[int(np.argmin(np.abs(bandas.bandas.centros_hz - 9_103)))]
    assert abs(do_tom.valor - 0.1 / math.sqrt(2)) <= do_tom.expandida
