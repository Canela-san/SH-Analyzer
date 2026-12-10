"""Os benchmarks contínuos (DES-01 do docs/master-plan.md: scripts/benchmarks/): o alerta de 15 % e, com uma lentidão
proposital num caso, o alerta disparando de ponta a ponta (dois processos por lado, como no job noturno)."""

import json
import sys
from pathlib import Path

import pytest

BENCHMARKS = Path(__file__).resolve().parent.parent / "scripts" / "benchmarks"
sys.path.insert(0, str(BENCHMARKS))

import comparar  # noqa: E402
import rodar  # noqa: E402
from casos import CASOS  # noqa: E402


def _medida(s, mb=100.0):
    return {"s": s, "pico_mb": mb}


def test_o_alerta_passa_de_15_por_cento_e_do_piso():
    antes = {"a": _medida(1.0), "b": _medida(1.0), "c": _medida(0.010), "d": _medida(1.0, 100.0)}
    depois = {"a": _medida(1.10), "b": _medida(1.20), "c": _medida(0.025), "d": _medida(1.0, 150.0)}
    linhas = {x.caso: x for x in comparar.comparar(antes, depois)}
    assert not linhas["a"].mais_lento  # 10 %: dentro
    assert linhas["b"].mais_lento  # 20 %: alerta
    assert not linhas["c"].mais_lento  # +150 %, mas 15 ms: o ruído da máquina
    assert linhas["d"].mais_memoria and not linhas["d"].mais_lento
    assert "⚠ tempo" in comparar.tabela(list(linhas.values()))


def test_a_rodada_padrao_tem_os_numeros_da_secao_1_3():
    padrao = rodar._escolher(None, com_interface=True)
    assert "vazio" not in padrao
    assert {
        "importar_motor",
        "importar_interface",
        "criar_janela",
        "montar_areas",
        "abrir_exemplo",
        "trocar_tema",
        "trocar_area",
        "qualidade",
    } <= set(padrao)
    assert set(rodar._escolher(None, com_interface=False)) == {n for n in padrao if not CASOS[n].interface}


@pytest.mark.parametrize("lentidao, alerta", [("", 0), ("vazio:0.2", 1)])
def test_a_lentidao_proposital_dispara_o_alerta(tmp_path, monkeypatch, lentidao, alerta):
    """O ``vazio`` medido duas vezes, em processos novos; com 0,2 s a mais no depois, o comparar sai com 1."""
    scripts = str(BENCHMARKS.parent)
    monkeypatch.delenv("SH_BENCHMARK_LENTIDAO", raising=False)
    assert (
        rodar.main(
            [
                "--codigo",
                f"x={scripts}",
                "--casos",
                "vazio",
                "--rodadas",
                "1",
                "--pasta",
                str(tmp_path),
                "--saida",
                str(tmp_path / "antes.json"),
            ]
        )
        == 0
    )
    if lentidao:
        monkeypatch.setenv("SH_BENCHMARK_LENTIDAO", lentidao)
    assert (
        rodar.main(
            [
                "--codigo",
                f"x={scripts}",
                "--casos",
                "vazio",
                "--rodadas",
                "1",
                "--pasta",
                str(tmp_path),
                "--saida",
                str(tmp_path / "depois.json"),
            ]
        )
        == 0
    )
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert comparar.main([str(tmp_path / "antes.json"), str(tmp_path / "depois.json")]) == alerta
    medidas = json.loads((tmp_path / "depois.json").read_text(encoding="utf-8"))["lados"]["x"]["vazio"]
    assert medidas["pico_mb"] > 0
