"""A validação contra uma referência (CIE-12): uma captura sintética com valores conhecidos, medida pelas contas do
aplicativo, o erro normalizado, o JSON dos casos e a troca das tabelas do relatório."""

import json
import math
from pathlib import Path

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from supraharmonicos import cli_validar
from supraharmonicos.erros import ErroSHAN
from supraharmonicos.validacao import Caso, com_incerteza, ler_casos, medir, tabela

FS = 100_000
RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture
def dados(tmp_path):
    t = np.arange(2 * FS) / FS
    sinal = 2 * math.sqrt(2) * np.sin(2 * np.pi * 60 * t) + 0.1 * np.sin(2 * np.pi * 20_003 * t) + 0.5
    escrever_bin(tmp_path / "a.bin", [sinal], canais=(0,), grandezas=(0,), sondas=("",), fs_total=FS, versao=9)
    return tmp_path


def caso(**campos) -> Caso:
    return Caso(
        **{"nome": "c", "arquivo": "a.bin", "canal": 0, "medida": "rms", "esperado": 1.0, "unidade": "V"} | campos
    )


@pytest.mark.parametrize(
    ("medida", "campos", "esperado"),
    [
        ("media", {}, 0.5),
        ("rms", {"fim_s": 1.0}, math.sqrt(4 + 0.25 + 0.005)),
        ("rms", {"fim_s": 1.0, "ganho": -10.0, "offset": 5.0}, 10 * math.sqrt(4.005)),
        ("frequencia", {}, 60.0),
        ("tom", {"frequencia_hz": 20_000.0}, 0.1 / math.sqrt(2)),
    ],
)
def test_cada_medida_acha_o_valor_conhecido(dados, medida, campos, esperado):
    r = medir(caso(medida=medida, esperado=esperado, limites=(("exata", 1e-9),), **campos), dados)
    assert r.en is not None and abs(r.en) <= 1
    assert abs(r.desvio) <= r.medido.expandida
    assert r.desvio == pytest.approx(0.0, abs=1e-3 * abs(esperado))


def test_um_valor_errado_fica_fora_e_sem_a_referencia_nao_ha_en(dados):
    fora = medir(caso(medida="media", esperado=0.45, limites=(("a", 1e-3), ("b", 2e-3))), dados)
    u_ref = 2 * math.sqrt((1e-6 + 4e-6) / 3)
    assert fora.en == pytest.approx(fora.desvio / math.hypot(fora.medido.expandida, u_ref)) and fora.en > 1
    sem = medir(caso(medida="media", esperado=0.5), dados)
    assert sem.en is None
    texto = tabela([fora, sem])
    assert "❌" in texto and "falta a incerteza da referência" in texto and "." not in texto


def test_os_casos_errados_dizem_o_motivo(dados, tmp_path):
    with pytest.raises(ErroSHAN, match="medida desconhecida"):
        caso(medida="thd")
    with pytest.raises(ErroSHAN, match="precisa da frequencia_hz"):
        caso(medida="tom")
    with pytest.raises(ErroSHAN, match="não registra uma sonda"):
        medir(caso(corrigir_sonda=True), dados)
    (tmp_path / "x.json").write_text('{"grupos": [{"titulo": "a"}]}')
    with pytest.raises(ErroSHAN, match="incompletos"):
        ler_casos(tmp_path / "x.json")
    with pytest.raises(ErroSHAN, match="não se leem"):
        ler_casos(tmp_path / "nao_existe.json")


def test_a_incerteza_tem_dois_algarismos_e_o_mesmo_prefixo():
    assert com_incerteza(2.00104, 0.00138, "V") == "2,0010 ± 0,0014 V"
    assert com_incerteza(0.0017767, 0.00042, "V") == "1,78 ± 0,42 mV"
    assert com_incerteza(0.0019, 0.034, "V") == "2 ± 34 mV"


def test_o_comando_poe_as_tabelas_entre_as_marcas(dados, tmp_path, capsys):
    casos = tmp_path / "casos.json"
    grupo = {
        "titulo": "O grupo",
        "texto": "O texto.",
        "comuns": {"arquivo": "a.bin", "canal": 0, "unidade": "V", "medida": "media"},
        "limites_da_referencia": [{"nome": "1 %", "relativo": 0.01}, {"nome": "0,1 dB", "db": 0.1}],
        "casos": [{"nome": "o certo", "esperado": 0.5}, {"nome": "o errado", "esperado": 1.0}],
    }
    casos.write_text(json.dumps({"grupos": [grupo]}))
    (lido,) = ler_casos(casos)
    assert dict(lido.casos[0].limites) == pytest.approx({"1 %": 0.005, "0,1 dB": 0.5 * (10**0.005 - 1)})
    saida = tmp_path / "r.md"
    argumentos = [str(casos), "--dados", str(dados), "--saida", str(saida)]
    saida.write_text("sem as marcas")
    assert cli_validar.main(argumentos) == 1
    saida.write_text(f"antes\n{cli_validar.MARCA_DO_INICIO}\nvelho\n{cli_validar.MARCA_DO_FIM}\ndepois\n")
    assert cli_validar.main(argumentos) == 0
    texto = saida.read_text()
    assert texto.startswith("antes\n") and texto.endswith("depois\n") and "velho" not in texto
    assert "### O grupo\n\nO texto.\n\n| Caso |" in texto and "| o certo |" in texto
    assert "1 caso(s) fora (|En| > 1): o errado." in "".join(capsys.readouterr())


def test_os_casos_do_repositorio_se_leem():
    """O JSON publicado está completo, e o relatório tem as tabelas de todos os grupos dele."""
    relatorio = (RAIZ / "docs" / "validation-report.md").read_text(encoding="utf-8")
    for grupo in ler_casos(RAIZ / "docs" / "validation-cases.json"):
        assert f"### {grupo.titulo}\n" in relatorio
        for c in grupo.casos:
            assert f"| {c.nome} |" in relatorio
