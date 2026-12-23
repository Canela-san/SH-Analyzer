"""As três portas de cada análise (CIE-13): a interface, a ``api`` e o lote dão o mesmo número, com a mesma captura, o mesmo
trecho e os mesmos parâmetros. Um tipo de vista novo sem a função na api, ou sem a conta daqui, derruba o teste."""

import csv
import json
import math

import numpy as np
import pytest
from capturas_sinteticas import FREQS_CAL, captura_producao, planta_h
from sh_analyzer_gui.dados import analises as an
from sh_analyzer_gui.dados import bancada as bc
from sh_analyzer_gui.dados import espectros as esp
from sh_analyzer_gui.dados import instrumento as ins
from sh_analyzer_gui.dados import perfis_de_sonda as ps
from sh_analyzer_gui.dados import qualidade as q
from sh_analyzer_gui.dados import tipos_de_vista as tipos
from sh_analyzer_gui.dados.cadeia import Cadeia, ContextoDaCadeia
from supraharmonicos import api
from supraharmonicos.cli_principal import main

DE_S, ATE_S = 0.5, 3.5


@pytest.fixture(scope="module")
def ambiente(tmp_path_factory):
    base = tmp_path_factory.mktemp("tres_portas")
    (base / "sondas").mkdir()
    perfil = {
        "id": "sonda_teste",
        "tipo": "resposta_frequencia",
        "pontos": [{"freq_hz": float(f), "ganho": float(planta_h(f))} for f in FREQS_CAL],
    }
    (base / "sondas" / "sonda_teste.json").write_text(json.dumps(perfil), encoding="utf-8")
    captura_producao(base / "c.bin", dur_s=4.0)
    return base


@pytest.fixture(scope="module")
def captura(ambiente):
    return api.abrir_captura(ambiente / "c.bin", sondas_dir=ambiente / "sondas")


def _canais(captura) -> tuple[int, int]:
    """O canal da análise (o que tem a sonda) e o outro."""
    com = next(c.numero for c in captura.canais if c.perfil is not None)
    return com, next(c.numero for c in captura.canais if c.numero != com)


def _trecho(captura, numero: int) -> esp.TrechoDoTraco:
    c = captura.canal(numero)
    a, b = round(DE_S * c.taxa_hz), round(ATE_S * c.taxa_hz)
    return esp.TrechoDoTraco(captura, numero, Cadeia(), ContextoDaCadeia(c.taxa_hz), a, b)


def _instrumento(t, _outro):
    corte = ins.CORTE_DO_REJEITAR_AF_HZ
    taxa = t.captura.canal(t.numero).taxa_hz
    h, antes, depois = api.disparo.ajuste_automatico(q.sinal_do_trecho(t), taxa, rejeitar_af_hz=corte)
    d = ins.disparos_do_trecho(t, 0.0, "subindo", h, antes, depois, rejeitar_af_hz=corte)
    ciclo = ins.ciclo_medio(t, d, antes, depois)
    return {"periodo": d.periodo_s, "rms": ciclo.rms}


def _harmonicos(t, _outro):
    r = esp.harmonicos_do_trecho(t, esp.OpcoesDosHarmonicos().parametros).tabela
    return {"fundamental": r.f0_hz, "thds": r.thds_pct}


def _potencia(t, outro):
    a, b = (x.captura.canal(x.numero) for x in (t, outro))
    unidades, grandezas = (a.unidade, b.unidade), (a.grandeza, b.grandeza)
    valores = an.valores_do_trecho(t), an.valores_do_trecho(outro)
    p = an.xy(*valores, a.taxa_hz, unidades=unidades, grandezas=grandezas).potencia
    return {"potencia_ativa": p.p, "defasagem": p.fi1_graus}


def _transferencia(t, outro):
    r = q.transferencia_do_trecho(t, outro, 100.0)
    k = int(np.argmax(r.pxx[1:])) + 1
    return {"ganho_na_mais_forte": float(r.magnitude_db[k]), "coerencia_na_mais_forte": float(r.coerencia[k])}


def _tempo(t, _outro):
    m = api.medir_regiao(t.captura, t.numero, t.inicio, t.fim)
    return {"rms": m.rms, "fundamental": m.f1_hz}


def _espectro(t, _outro):
    r = esp.espectro_do_trecho(t, esp.OpcoesDoEspectro().parametros)
    maior = max(esp.marcas(r, 5, False).picos, key=lambda p: p.db)
    return {"pico_1": maior.frequencia_hz, "pico_1_nivel": maior.db}


def _bandas(t, _outro):
    niveis = esp.bandas_do_trecho(t, esp.OpcoesDasBandas().parametros).bandas.niveis
    return {"banda_maior_p95": float(np.max(np.percentile(niveis, 95, axis=0)))}


def _espectrograma(t, _outro):
    return {"maior_nivel": float(np.max(esp.espectrograma_do_trecho(t, esp.OpcoesDoEspectrograma().parametros).db))}


def _qualidade(t, _outro):
    r = q.indices(t)
    r = {k: s.media for k, s in r.estatisticas_de(~r.marcadas()).items()}
    return {"frequencia_media": r["frequencia"], "supra_9_150k_media": r["supra_9_150k"]}


NA_INTERFACE = {
    "tempo": _tempo,
    "espectro": _espectro,
    "bandas": _bandas,
    "espectrograma": _espectrograma,
    "harmonicos": _harmonicos,
    "sonda": lambda t, _: {"ganho_minimo": float(np.min(ps.ler(t.captura.canal(t.numero).perfil.caminho).ganho))},
    "xy": _potencia,
    "histograma": lambda t, _: {"p95": an.histograma_e_estatisticas(t).estatisticas.percentis[95.0]},
    "eventos": lambda t, _: {
        "eventos": len(
            q.eventos(
                t,
                q.CriteriosDosEventos(tensao=t.captura.canal(t.numero).grandeza == api.GRANDEZA_TENSAO),
                indices_prontos=q.indices(t),
            )
        )
    },
    "qualidade": _qualidade,
    "transferencia": _transferencia,
    "metricas": lambda t, _: {"snr": bc.medir(t).espectro.snr_db, "rms_ca": bc.medir(t).basicas.rms_ac},
    "instrumento": _instrumento,
}
"""O que a vista de cada tipo calcula com as opções padrão, pelos nomes das medidas da api."""
PARAMETROS = {
    "espectro": {"metodo": "fft"},
    "bandas": {"freq_min": 2000.0},
    "instrumento": {"rejeitar_af": True},
}


def test_toda_vista_tem_as_tres_portas():
    assert set(tipos.IDS) == set(NA_INTERFACE)
    assert set(tipos.IDS) <= set(api.ANALISES)


@pytest.mark.parametrize("tipo", list(NA_INTERFACE))
def test_o_mesmo_numero_nas_tres_portas(tipo, captura, ambiente, tmp_path):
    canal, outro = _canais(captura)
    dois = api.ANALISES[tipo].sinais == 2
    parametros = PARAMETROS.get(tipo, {})
    da_interface = NA_INTERFACE[tipo](_trecho(captura, canal), _trecho(captura, outro))

    entrada = api.entrada_do_canal(captura, canal, de_s=DE_S, ate_s=ATE_S, segundo=outro if dois else None)
    da_api = api.analisar(tipo, entrada, **parametros).medidas

    receita = [
        "[entrada]",
        f"capturas = [{json.dumps(str(ambiente / 'c.bin'))}]",
        f"sondas = {json.dumps(str(ambiente / 'sondas'))}",
        f"canais = [{canal}]\nde_s = {DE_S}\nate_s = {ATE_S}",
        f'[[analise]]\ntipo = "{tipo}"',
        *([f"segundo = {outro}"] if dois else []),
        *(f"{k} = {json.dumps(v)}" for k, v in parametros.items()),
    ]
    (tmp_path / "receita.toml").write_text("\n".join(receita), encoding="utf-8")
    assert main(["lote", str(tmp_path / "receita.toml")]) == 0
    with (tmp_path / "resultados" / "resumo.csv").open(encoding="utf-8", newline="") as f:
        do_lote = {linha["medida"]: float(linha["valor"] or "nan") for linha in csv.DictReader(f)}

    for medida, valor in da_interface.items():
        assert math.isfinite(valor), medida
        assert da_api[medida][0] == pytest.approx(valor, rel=1e-9, abs=1e-12), medida
        assert do_lote[medida] == da_api[medida][0], medida
