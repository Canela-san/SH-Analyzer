"""O que cada análise do programa calcula para o :func:`analisar`: as medidas e a tabela de cada uma."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import replace
from typing import Any

import numpy as np

from .. import bancada, disparo, estatisticas, eventos, potencia, qualidade, transferencia, trechos_ruins
from ..erros import ErroSHAN
from ._bandas import ParametrosBandasIEC, ParametrosHarmonicos, bandas_iec, harmonicos
from ._entrada import EntradaDaAnalise, Medida, ResultadoDaAnalise
from ._espectro import ParametrosEspectro, espectro, picos_principais
from ._espectrograma import ParametrosEspectrograma, espectrograma, seguir_crista
from ._medidas import medir_sinal


def _textos(avisos: Iterable[Any]) -> tuple[str, ...]:
    return tuple(getattr(a, "texto", None) or str(a) for a in avisos)


def _tempo(e: EntradaDaAnalise, *, progresso, cancelado, fundamental: bool = True) -> ResultadoDaAnalise:
    partes = [np.asarray(e.sinal[a:b]) for a, b in trechos_ruins.fora(e.ignorar, 0, len(e.sinal))]
    if not partes:
        raise ErroSHAN(
            "o trecho inteiro está marcado como ruim",
            o_que_fazer="Escolha outro trecho, ou desmarque uma parte dele.",
            ajuda="trechos-ruins",
        )
    if len(partes) == 1:
        m = medir_sinal(partes[0], e.taxa_hz, fundamental=fundamental)
    else:
        m = medir_sinal(np.concatenate(partes), e.taxa_hz, fundamental=False)
        if fundamental:  # ela precisa de um sinal contínuo: a da maior parte boa
            da_maior = medir_sinal(max(partes, key=len), e.taxa_hz)
            m = replace(m, f1_hz=da_maior.f1_hz, problema_f1=da_maior.problema_f1)
    u = e.unidade
    medidas: dict[str, Medida] = {
        "media": (m.media, u),
        "rms": (m.rms, u),
        "rms_ca": (m.rms_ac, u),
        "minimo": (m.minimo, u),
        "maximo": (m.maximo, u),
        "pico_a_pico": (m.pico_a_pico, u),
        "fundamental": (math.nan if m.f1_hz is None else m.f1_hz, "Hz"),
    }
    return ResultadoDaAnalise(medidas, avisos=(m.problema_f1,) if fundamental and m.problema_f1 else (), completo=m)


def _espectro(e: EntradaDaAnalise, *, progresso, cancelado, picos: int = 5, **parametros) -> ResultadoDaAnalise:
    p = ParametrosEspectro(**_com_tuplas(parametros))
    e, avisos = e.contiguo() if p.um_segmento else (e, ())
    r = espectro(e.sinal, e.taxa_hz, p, progresso=progresso, cancelado=cancelado, ignorar=e.ignorar)
    maior = int(np.argmax(r.db[1:])) + 1  # sem o DC
    medidas: dict[str, Medida] = {"maior": (float(r.freqs_hz[maior]), "Hz"), "maior_nivel": (float(r.db[maior]), "dB")}
    for k, pico in enumerate(sorted(picos_principais(r, picos), key=lambda pico: -pico.db), 1):
        medidas[f"pico_{k}"] = (pico.frequencia_hz, "Hz")
        medidas[f"pico_{k}_nivel"] = (pico.db, "dB")
    tabela = {"frequencia_hz": r.freqs_hz, "nivel_db": r.db}
    return ResultadoDaAnalise(medidas, tabela, (*avisos, *_textos(r.avisos)), r)


def _bandas(e: EntradaDaAnalise, *, progresso, cancelado, **parametros) -> ResultadoDaAnalise:
    r = bandas_iec(
        e.sinal,
        e.taxa_hz,
        ParametrosBandasIEC(**parametros),
        progresso=progresso,
        cancelado=cancelado,
        ignorar=e.ignorar,
    )
    b = r.bandas
    with np.errstate(invalid="ignore"):
        rms = np.sqrt(np.nanmean(b.niveis**2, axis=0))
        p95, maximo = np.nanpercentile(b.niveis, 95, axis=0), np.nanmax(b.niveis, axis=0)
    maior = int(np.nanargmax(p95))
    medidas: dict[str, Medida] = {
        "banda_maior": (float(b.centros_hz[maior]), "Hz"),
        "banda_maior_p95": (float(p95[maior]), e.unidade),
        "janelas": (len(b.tempos_s), ""),
    }
    tabela = {"centro_hz": b.centros_hz, "rms": rms, "p95": p95, "maximo": maximo}
    return ResultadoDaAnalise(medidas, tabela, _textos(r.avisos), r)


def _espectrograma(
    e: EntradaDaAnalise, *, progresso, cancelado, crista_hz=None, crista_largura_hz: float = 2000.0, **parametros
) -> ResultadoDaAnalise:
    r = espectrograma(
        e.sinal,
        e.taxa_hz,
        ParametrosEspectrograma(**parametros),
        progresso=progresso,
        cancelado=cancelado,
        ignorar=e.ignorar,
    )
    linha, coluna = np.unravel_index(int(np.nanargmax(r.db)), r.db.shape)
    por_frequencia = r.db.shape[0] == len(r.freqs_hz)
    f, t = (linha, coluna) if por_frequencia else (coluna, linha)
    medidas: dict[str, Medida] = {
        "maior_nivel": (float(r.db[linha, coluna]), "dB"),
        "maior_nivel_frequencia": (float(r.freqs_hz[f]), "Hz"),
        "maior_nivel_instante": (float(r.tempos_s[t]) + e.inicio / e.taxa_hz, "s"),
    }
    media = np.nanmean(r.db, axis=1 if por_frequencia else 0)
    tabela = {"frequencia_hz": r.freqs_hz, "nivel_medio_db": media}
    if crista_hz is not None:
        c = seguir_crista(r, (float(crista_hz[0]), float(crista_hz[1])), largura_hz=crista_largura_hz)
        tabela = {
            "instante_s": c.tempos_s + e.inicio / e.taxa_hz,
            "frequencia_hz": c.frequencia_hz,
            "rms": c.rms,
        }
        medidas["crista_media"] = (float(np.nanmean(c.frequencia_hz)), "Hz")
    return ResultadoDaAnalise(medidas, tabela, completo=r)


def _harmonicos(e: EntradaDaAnalise, *, progresso, cancelado, **parametros) -> ResultadoDaAnalise:
    e, avisos = e.contiguo()
    r = harmonicos(np.asarray(e.sinal), e.taxa_hz, ParametrosHarmonicos(**parametros))
    t = r.tabela
    medidas: dict[str, Medida] = {
        "fundamental": (t.f0_hz, "Hz"),
        "rms_da_fundamental": (t.harmonicos[0].rms, e.unidade),
        "thd": (t.thd_pct, "%"),
        "thdg": (t.thdg_pct, "%"),
        "thds": (t.thds_pct, "%"),
    }
    colunas = ("ordem", "frequencia_hz", "rms", "rms_grupo", "rms_subgrupo", "pct_fundamental", "fase_graus")
    tabela = {nome: np.array([getattr(h, nome) for h in t.harmonicos]) for nome in colunas}
    return ResultadoDaAnalise(medidas, tabela, (*avisos, *_textos(r.avisos)), r)


def _sonda(e: EntradaDaAnalise, *, progresso, cancelado) -> ResultadoDaAnalise:
    p = e.perfil
    if p is None:
        raise ErroSHAN(
            "o canal não tem um perfil de sonda: a captura não registra a sonda dele, ou o perfil falta",
            o_que_fazer="Escolha o perfil na correção de sonda do traço, ou grave-o na pasta das sondas.",
            ajuda="perfis",
        )
    f, ganho = p.pontos
    medidas: dict[str, Medida] = {
        "ganho_minimo": (float(np.min(ganho)), ""),
        "ganho_maximo": (float(np.max(ganho)), ""),
        "pontos": (len(f), ""),
    }
    return ResultadoDaAnalise(medidas, {"frequencia_hz": f, "ganho": ganho}, completo=p)


def _xy(e: EntradaDaAnalise, *, progresso, cancelado) -> ResultadoDaAnalise:
    e, avisos = e.contiguo()
    v, i, unidade_da_corrente = potencia.tensao_e_corrente(
        np.asarray(e.sinal),
        np.asarray(e.segundo),
        (e.unidade, e.unidade_do_segundo),
        (e.grandeza, e.grandeza_do_segundo),
    )
    p = potencia.potencia(v, i, e.taxa_hz)
    w, va, var = potencia.unidades_da_potencia(unidade_da_corrente)
    medidas: dict[str, Medida] = {
        "potencia_ativa": (p.p, w),
        "potencia_aparente": (p.s, va),
        "fator_de_potencia": (p.fp, ""),
        "potencia_reativa_fundamental": (p.q1, var),
        "cos_fi": (p.cos_fi1, ""),
        "defasagem": (p.fi1_graus, "°"),
        "v_rms": (p.v_rms, "V"),
        "i_rms": (p.i_rms, unidade_da_corrente),
        "thd_v": (100 * p.thd_v, "%"),
        "thd_i": (100 * p.thd_i, "%"),
        "fundamental": (p.f1_hz, "Hz"),
    }
    return ResultadoDaAnalise(medidas, avisos=avisos, completo=p)


def _histograma(e: EntradaDaAnalise, *, progresso, cancelado, colunas: int = 200) -> ResultadoDaAnalise:
    r = estatisticas.histograma_e_estatisticas(
        e.sinal, colunas, ignorar=e.ignorar, progresso=progresso, cancelado=cancelado
    )
    s, h, u = r.estatisticas, r.histograma, e.unidade
    medidas: dict[str, Medida] = {
        "media": (s.media, u),
        "rms": (s.rms, u),
        "desvio": (s.desvio, u),
        "assimetria": (s.assimetria, ""),
        "curtose": (s.curtose, ""),
        **{f"p{p:g}": (v, u) for p, v in s.percentis.items()},
    }
    tabela = {"de": h.bordas[:-1], "ate": h.bordas[1:], "amostras": h.contagens}
    return ResultadoDaAnalise(medidas, tabela, completo=r)


def _qualidade(e: EntradaDaAnalise, *, progresso, cancelado, marcar: bool | None = None) -> ResultadoDaAnalise:
    marcar = e.tensao if marcar is None else marcar  # as janelas com um evento, fora das estatísticas
    q = qualidade.indices(
        e.sinal, e.taxa_hz, inicio=e.inicio, ignorar=e.ignorar, progresso=progresso, cancelado=cancelado
    )
    unidades = {"frequencia": "Hz", "thd": "", "fator_k": "", "crista": "", "forma": ""}
    medidas: dict[str, Medida] = {
        "janelas": (q.n_janelas, ""),
        "janelas_marcadas": (int(np.sum(q.marcadas())) if marcar else 0, ""),
    }
    validas = q.estatisticas_de(~q.marcadas()) if marcar else q.estatisticas
    for nome, s in validas.items():
        u = unidades.get(nome, e.unidade)
        medidas |= {f"{nome}_media": (s.media, u), f"{nome}_p95": (s.p95, u), f"{nome}_maximo": (s.maximo, u)}
    return ResultadoDaAnalise(medidas, {"inicio_s": q.inicios_s, **q.valores}, completo=q)


def _eventos(
    e: EntradaDaAnalise,
    *,
    progresso,
    cancelado,
    referencia: float | None = None,
    tensao: bool | None = None,
    supraharmonicos: bool = True,
) -> ResultadoDaAnalise:
    prontos, avisos = None, ()
    try:
        if supraharmonicos:
            prontos = qualidade.indices(e.sinal, e.taxa_hz, inicio=e.inicio, ignorar=e.ignorar, cancelado=cancelado)
    except ErroSHAN as erro:
        avisos = (f"sem os picos de supraharmônicos: {erro}",)
    lista = eventos.eventos(
        e.sinal,
        e.taxa_hz,
        eventos.CriteriosDosEventos(referencia, e.tensao if tensao is None else tensao),
        codigos=e.codigos,
        degrau=e.degrau,
        inicio=e.inicio,
        ignorar=e.ignorar,
        cabecalho=e.cabecalho,
        indices_prontos=prontos,
        progresso=progresso,
        cancelado=cancelado,
    )
    medidas: dict[str, Medida] = {"eventos": (len(lista), "")}
    medidas |= {tipo: (sum(x.tipo == tipo for x in lista), "") for tipo in eventos.TIPOS_DE_EVENTO}
    tabela = {
        "tipo": np.array([x.tipo for x in lista], dtype=object),
        "inicio_s": np.array([x.inicio_s for x in lista]),
        "duracao_s": np.array([x.duracao_s for x in lista]),
        "valor": np.array([x.valor for x in lista]),
        "detalhe": np.array([x.detalhe for x in lista], dtype=object),
    }
    return ResultadoDaAnalise(medidas, tabela, avisos, lista)


def _transferencia(
    e: EntradaDaAnalise, *, progresso, cancelado, resolucao_hz: float = 100.0, confianca: float = 0.95
) -> ResultadoDaAnalise:
    e, avisos = e.contiguo()
    assert e.segundo is not None  # o analisar já conferiu
    x, y = e.sinal, e.segundo
    t = transferencia.transferencia_lida(
        lambda a, b: x[a:b],
        lambda a, b: y[a:b],
        min(len(x), len(y)),
        e.taxa_hz,
        resolucao_hz,
        progresso=progresso,
        cancelado=cancelado,
    )
    baixo, alto, fase = t.intervalo(confianca)
    tabela = {
        "frequencia_hz": t.frequencias,
        "ganho_db": t.magnitude_db,
        "ganho_db_de": baixo,
        "ganho_db_ate": alto,
        "fase_graus": t.fase_graus,
        "fase_incerteza": fase,
        "coerencia": t.coerencia,
    }
    k = int(np.argmax(t.pxx[1:])) + 1  # onde a entrada tem mais sinal
    medidas: dict[str, Medida] = {
        "medias": (t.medias, ""),
        "frequencia_mais_forte": (float(t.frequencias[k]), "Hz"),
        "ganho_na_mais_forte": (float(t.magnitude_db[k]), "dB"),
        "fase_na_mais_forte": (float(t.fase_graus[k]), "°"),
        "coerencia_na_mais_forte": (float(t.coerencia[k]), ""),
    }
    return ResultadoDaAnalise(medidas, tabela, avisos, t)


def _metricas(e: EntradaDaAnalise, *, progresso, cancelado, harmonicos: int | None = None) -> ResultadoDaAnalise:
    e, avisos = e.contiguo()
    if not e.degrau > 0:
        raise ErroSHAN("as métricas de bancada medem o ADC: use o canal sem transformações")
    quantos = bancada.mc.HARMONICOS_PADRAO if harmonicos is None else harmonicos
    m = bancada.medir(
        e.sinal,
        e.taxa_hz,
        lsb=e.degrau,
        inicio=e.inicio,
        codigos=e.codigos,
        formato=e.formato,
        cabecalho=e.cabecalho,
        harmonicos=quantos,
        cancelado=cancelado,
    )
    b, s, u = m.basicas, m.espectro, e.unidade
    medidas: dict[str, Medida] = {
        "media": (b.media, u),
        "rms_ca": (b.rms_ac, u),
        "rms_ca_lsb": (b.rms_ac_lsb, "LSB"),
        "saturacao": (100 * m.saturacao, "%"),
        "tom": (s.freq_tom_hz if s.tem_tom else math.nan, "Hz"),
        "thd": (s.thd_db if s.tem_tom else math.nan, "dB"),
        "sinad": (s.sinad_db, "dB"),
        "snr": (s.snr_db, "dB"),
        "enob": (s.enob_bits, "bits"),
        "sfdr": (s.sfdr_dbc, "dBc"),
    }
    return ResultadoDaAnalise(medidas, avisos=(*avisos, *m.avisos), completo=m)


def _instrumento(
    e: EntradaDaAnalise,
    *,
    progresso,
    cancelado,
    nivel: float = 0.0,
    borda: str = "subindo",
    histerese: float = 0.0,
    tempo_por_divisao: float = 0.0,
    posicao_do_disparo: float = 0.1,
    rejeitar_af: bool = False,
    maximo: int = disparo.CICLOS_DO_INSTRUMENTO,
) -> ResultadoDaAnalise:
    if borda not in disparo.BORDAS:
        raise ErroSHAN(
            f"a borda do disparo é {' ou '.join(disparo.BORDAS)} (recebido {borda!r})",
            o_que_fazer="Use uma das duas.",
            ajuda="instrumento",
        )
    corte = disparo.CORTE_DO_REJEITAR_AF_HZ if rejeitar_af else 0.0
    h, antes, depois = disparo.ajuste_automatico(
        e.sinal,
        e.taxa_hz,
        nivel,
        borda,
        histerese=histerese,
        tempo_por_divisao=tempo_por_divisao,
        posicao=posicao_do_disparo,
        rejeitar_af_hz=corte,
    )
    d = disparo.achar_disparos(
        e.sinal,
        e.taxa_hz,
        nivel,
        borda,
        h,
        antes,
        depois,
        ruins=e.ignorar,
        rejeitar_af_hz=corte,
        maximo=maximo,
        cancelado=cancelado,
    )
    if not d.n:
        raise ErroSHAN(
            f"nenhum disparo: o sinal não cruza {nivel:g} {e.unidade} com a janela inteira no trecho",
            o_que_fazer="Mude o nível, ou reduza o tempo por divisão.",
            ajuda="instrumento",
        )
    c = disparo.ciclo_medio(e.sinal, e.taxa_hz, d, antes, depois, cancelado=cancelado)
    medidas: dict[str, Medida] = {
        "ciclos": (c.ciclos, ""),
        "periodo": (d.periodo_s, "s"),
        "desvio_do_periodo": (d.desvio_do_periodo_s, "s"),
        "rms": (c.rms, e.unidade),
        "pico_a_pico": (c.pico_a_pico, e.unidade),
    }
    tabela = {"instante_s": c.tempos_s, "media": c.media, "desvio": c.desvio}
    return ResultadoDaAnalise(medidas, tabela, completo=(d, c))


def _com_tuplas(parametros: dict[str, Any]) -> dict[str, Any]:
    """As listas (as do TOML e do JSON) como as tuplas que os parâmetros guardam."""
    return {nome: tuple(v) if isinstance(v, list) else v for nome, v in parametros.items()}
