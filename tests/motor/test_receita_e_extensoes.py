"""O lote por uma receita TOML (CIE-13) e as análises de terceiros (EST-07), pela api e pela linha de comando."""

import csv
from pathlib import Path

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from supraharmonicos import api
from supraharmonicos.cli_principal import main

RAIZ = Path(__file__).resolve().parents[2]
FS = 200_000.0


@pytest.fixture
def pasta(tmp_path):
    t = np.arange(int(FS)) / FS
    (tmp_path / "dia").mkdir()
    for nome, f in (("a.bin", 5000.0), ("b.bin", 9000.0)):
        x = 8 * np.sin(2 * np.pi * 60 * t) + 0.1 * np.sin(2 * np.pi * f * t)
        escrever_bin(tmp_path / "dia" / nome, [x, 0.5 * np.roll(x, 300)], versao=9)
    return tmp_path


@pytest.fixture(autouse=True)
def sem_extensoes():
    yield
    api.esquecer_extensoes()


def receita(pasta, *blocos, entrada="") -> api.Receita:
    texto = f'[entrada]\ncapturas = ["dia/*.bin"]\n{entrada}\n' + "\n".join(blocos)
    (pasta / "r.toml").write_text(texto, encoding="utf-8")
    return api.ler_receita(pasta / "r.toml")


def resumo(pasta) -> list[dict]:
    with (pasta / "resultados" / "resumo.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_o_lote_grava_o_resumo_as_tabelas_e_a_receita(pasta):
    r = receita(
        pasta, '[[analise]]\ntipo = "tempo"', '[[analise]]\ntipo = "espectro"\nnome = "fino"\nresolucao_hz = 50.0'
    )
    vistas = []
    linhas = api.gravar_lote(r, "9.9.9", ao_terminar=lambda captura, _linhas: vistas.append(captura.name))
    assert vistas == ["a.bin", "b.bin"] and not [x for x in linhas if x.erro]
    picos = {x["captura"]: float(x["valor"]) for x in resumo(pasta) if x["medida"] == "pico_1" and x["canal"] == "0"}
    assert picos == {"a.bin": pytest.approx(5000, abs=25), "b.bin": pytest.approx(9000, abs=25)}
    assert sorted(p.name for p in r.saida.glob("*fino*")) == [f"{c}.bin-c{k}-fino.csv" for c in "ab" for k in (0, 1)]
    assert (r.saida / "receita.toml").read_text(encoding="utf-8").startswith("# SH-Analyzer 9.9.9\n[entrada]")


def test_uma_captura_ruim_nao_para_o_lote(pasta):
    (pasta / "dia" / "c.bin").write_bytes(b"nada")
    linhas = api.rodar_receita(receita(pasta, '[[analise]]\ntipo = "tempo"'))
    assert {x.captura for x in linhas if not x.erro} == {"a.bin", "b.bin"}
    assert [x.captura for x in linhas if x.erro] == ["c.bin"]


def test_as_etapas_e_os_trechos_ruins_entram_na_conta(pasta):
    filtro = 'etapas = [{tipo = "filtro", filtro = "passa_altas", cortes = [2000.0], ordem = 4}]'
    linhas = api.rodar_receita(
        receita(pasta, '[[analise]]\ntipo = "tempo"\ncanais = [0]', entrada=filtro + "\nde_s = 0.2")
    )
    rms = [x.valor for x in linhas if x.medida == "rms_ca"]
    assert rms == [pytest.approx(0.1 / np.sqrt(2), rel=1e-2)] * 2  # só o tom: a rede saiu
    ruins = "ignorar_s = [[0.0, 0.5]]"
    linhas = api.rodar_receita(receita(pasta, '[[analise]]\ntipo = "histograma"\ncanais = [0]', entrada=ruins))
    assert not [x for x in linhas if x.erro]


@pytest.mark.parametrize(
    ("texto", "motivo"),
    [
        ("nada = ", "TOML"),
        ("[entrada]\ncapturas = []", "capturas"),
        ('[entrada]\ncapturas = ["x.bin"]', "nenhuma análise"),
        ('[entrada]\ncapturas = ["x.bin"]\nfim = 3', "fim não existe"),
        ('[entrada]\ncapturas = ["x.bin"]\n[[analise]]\ntipo = "fft"', "as que existem são"),
        ('[entrada]\ncapturas = ["x.bin"]\n[[analise]]\ntipo = "espectro"\nresolucao = 5', "resolucao não existe"),
        ('[entrada]\ncapturas = ["x.bin"]\n[[analise]]\ntipo = "xy"', "compara dois canais"),
        ('[entrada]\ncapturas = ["x.bin"]\ncanais = "0"\n[[analise]]\ntipo = "tempo"', "lista de números"),
    ],
)
def test_uma_receita_errada_diz_o_que_esta_errado(texto, motivo, tmp_path):
    with pytest.raises(api.ErroSHAN, match=motivo):
        api.ler_receita(texto, tmp_path)


def test_a_receita_sem_captura_avisa(tmp_path, capsys):
    (tmp_path / "r.toml").write_text('[entrada]\ncapturas = ["*.bin"]\n[[analise]]\ntipo = "tempo"', encoding="utf-8")
    assert main(["lote", str(tmp_path / "r.toml")]) == 1
    assert "nenhuma captura em" in capsys.readouterr().err


def test_a_receita_de_exemplo_vale(pasta, capsys):
    r = api.ler_receita(RAIZ / "examples" / "batch-recipe.toml")
    assert [p.tipo for p in r.analises] == ["qualidade", "bandas", "espectro", "xy"]
    assert main(["lote", "--listar"]) == 0
    assert "qualidade: Qualidade" in capsys.readouterr().out


# ------------------------------------------------------------------ as extensões


def test_a_extensao_de_exemplo_no_lote(pasta, capsys):
    (pasta / "r.toml").write_text(
        '[entrada]\ncapturas = ["dia/*.bin"]\ncanais = [0]\n[[analise]]\ntipo = "ext_fator_de_crista_robusto"\npercentil = 100.0',
        encoding="utf-8",
    )
    assert main(["lote", str(pasta / "r.toml")]) == 1  # sem o --extensoes, ela não existe
    assert "não existe" in capsys.readouterr().err
    assert main(["lote", str(pasta / "r.toml"), "--extensoes", str(RAIZ / "examples" / "extensions")]) == 0
    medio = [float(x["valor"]) for x in resumo(pasta) if x["medida"] == "fator_medio"]
    assert medio == [pytest.approx(8.1 / np.sqrt(32 + 0.005), rel=5e-3)] * 2
    assert len(list((pasta / "resultados").glob("*robusto*.csv"))) == 2


def test_uma_extensao_com_erro_nao_atrapalha_as_outras(tmp_path):
    (tmp_path / "boa.py").write_text(
        "from supraharmonicos.api import analise\n@analise(nome='Dobro')\ndef f(e):\n    return 2.0\n", encoding="utf-8"
    )
    (tmp_path / "quebrada.py").write_text("import nao_existe_mesmo\n", encoding="utf-8")
    (tmp_path / "sai.py").write_text("raise SystemExit(3)\n", encoding="utf-8")
    (tmp_path / "vazia.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "_ajuda.py").write_text("raise RuntimeError('não é para carregar')\n", encoding="utf-8")
    do_programa = list(api.ANALISES)
    achadas = {e.nome: e for e in api.carregar_extensoes(tmp_path, pacotes=False)}
    assert set(achadas) == {"boa", "quebrada", "sai", "vazia"}
    assert achadas["boa"].analises == ("ext_dobro",) and not achadas["boa"].erro
    assert "nao_existe_mesmo" in achadas["quebrada"].erro and "SystemExit" in achadas["sai"].erro
    assert "não registrou" in achadas["vazia"].erro
    entrada = api.EntradaDaAnalise(np.zeros(10), FS)
    assert api.analisar("ext_dobro", entrada).medidas == {"valor": (2.0, "")}
    api.carregar_extensoes(tmp_path / "outra", pacotes=False)  # recarregar esquece as de antes
    assert list(api.ANALISES) == do_programa


def test_o_erro_de_uma_extensao_vira_mensagem(tmp_path):
    (tmp_path / "e.py").write_text(
        "from supraharmonicos.api import analise\n@analise(nome='Falha')\ndef f(e):\n    return 1 / 0\n"
        "@analise(nome='Espectro')\ndef g(e):\n    return object()\n",
        encoding="utf-8",
    )
    api.carregar_extensoes(tmp_path, pacotes=False)
    entrada = api.EntradaDaAnalise(np.zeros(10), FS)
    with pytest.raises(api.ErroSHAN, match=r'"Falha", da extensão e\.py, falhou: ZeroDivisionError'):
        api.analisar("ext_falha", entrada)
    with pytest.raises(api.ErroSHAN, match="não dá para mostrar"):
        api.analisar("ext_espectro", entrada)
    assert api.ANALISES["espectro"].origem == ""  # a de fora com o mesmo nome não toma o lugar da do programa
