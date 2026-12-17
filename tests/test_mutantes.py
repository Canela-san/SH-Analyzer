"""O resumo dos testes de mutação (QLD-05): a contagem por módulo, a taxa e o que faz o job falhar. Os resultados são os
``*.meta`` que o mutmut grava; a rodada de verdade é do ``scripts/ci.sh mutacao`` (a noturna)."""

import json

import mutantes
import pytest


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    motor = tmp_path / "src" / "supraharmonicos"
    motor.mkdir(parents=True)
    # Três mortos (um teste que falhou, o prazo, o processo que caiu), um vivo, um que nenhum teste chama.
    _gravar(motor / "espectro.py.meta", {"a": 1, "b": 36, "c": -11, "d": 0, "e": 33})
    _gravar(motor / "fundamental.py.meta", {"f": 1, "g": 1, "h": 1})
    _gravar(motor / "sem_mutantes.py.meta", {})
    return tmp_path


def _gravar(caminho, codigos):
    caminho.write_text(json.dumps({"exit_code_by_key": codigos}), encoding="utf-8")


def test_a_tabela_conta_cada_modulo_e_o_conjunto(pasta):
    texto, taxa = mutantes.tabela(mutantes.ler(pasta))
    assert texto.splitlines()[2:] == [
        "| `espectro.py` | 5 | 3 | 1 | 1 | 60.0 % |",
        "| `fundamental.py` | 3 | 3 | 0 | 0 | 100.0 % |",
        "| **O conjunto** | 8 | 6 | 1 | 1 | 75.0 % |",
    ]
    assert taxa == 75.0


def test_os_que_nao_rodaram_ficam_fora_da_taxa_e_aparecem(tmp_path):
    _gravar(tmp_path / "x.py.meta", {"a": 1, "b": 0, "c": None, "d": None})
    texto, taxa = mutantes.tabela(mutantes.ler(tmp_path))
    assert taxa == 50.0
    assert "2 mutantes não rodaram" in texto


def test_abaixo_do_minimo_falha(pasta, capsys):
    assert mutantes.main([str(pasta), "--minimo", "75"]) == 0
    assert mutantes.main([str(pasta), "--minimo", "75.1"]) == 1
    assert "75.0 %" in capsys.readouterr().err


def test_a_tabela_vai_para_o_resumo_do_job(pasta, tmp_path, monkeypatch):
    resumo = tmp_path / "resumo.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumo))
    assert mutantes.main([str(pasta)]) == 0
    assert "| `fundamental.py` | 3 | 3 |" in resumo.read_text(encoding="utf-8")


def test_sem_resultado_diz_o_que_rodar(tmp_path, capsys):
    assert mutantes.main([str(tmp_path)]) == 2
    assert "scripts/ci.sh mutacao" in capsys.readouterr().err
