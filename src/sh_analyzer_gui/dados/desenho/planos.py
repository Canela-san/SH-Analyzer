"""O plano de cada painel: o que ele mostra (o tempo, o espectro ou o gráfico genérico de uma análise), a faixa e os limites; os eixos compartilhados entre painéis. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np

from ...dados.desenho.colhidos import o_generico
from .. import tipos_de_vista
from ..figura import Figura, Painel
from ..piramide import Piramide
from ..projeto import VistaSalva
from .base import _com_folga, _Faixa, _Plano
from .colhidos import DadosDaFigura, SerieDoEspectro, SerieDoTempo, _janela_da_vista, vista_do_painel

if TYPE_CHECKING:
    pass


def extremos(piramide: Piramide, valores: np.ndarray, i0: int, i1: int) -> tuple[float, float] | None:
    """O mínimo e o máximo exatos de ``valores[i0:i1]``: os blocos inteiros pela pirâmide (do nível mais grosso ao
    mais fino) e as pontas que sobram (menos de um bloco do nível 0 de cada lado) lidas das amostras. Sem os NaN;
    ``None`` se não sobra valor."""
    mn, mx = math.inf, -math.inf
    pedacos = [(i0, i1)] if i1 > i0 else []
    for nivel in reversed(piramide.niveis):
        b, restantes = nivel.bloco, []
        for a, z in pedacos:
            ba, bz = -(-a // b), z // b
            if bz > ba:
                mins, maxs = nivel.minimos[ba:bz], nivel.maximos[ba:bz]
                if np.isfinite(mins).any():
                    mn, mx = min(mn, float(np.nanmin(mins))), max(mx, float(np.nanmax(maxs)))
                restantes += [(a, ba * b), (bz * b, z)]
            else:
                restantes.append((a, z))
        pedacos = [(a, z) for a, z in restantes if z > a]
    for a, z in pedacos:
        trecho = np.asarray(valores[a:z], np.float64)
        trecho = trecho[np.isfinite(trecho)]
        if len(trecho):
            mn, mx = min(mn, float(trecho.min())), max(mx, float(trecho.max()))
    return (mn, mx) if mn <= mx else None


def _plano(painel: Painel, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura) -> _Plano:
    if painel.imagem:
        return _Plano(painel, "imagem")
    vista = vista_do_painel(painel, vistas)
    if vista is None:
        return _Plano(painel, "vazio")
    desenhista = tipos_de_vista.DESENHISTAS.get(vista.tipo)
    if desenhista == "tempo":
        return _plano_do_tempo(painel, vista, dados)
    if desenhista == "espectro":
        return _plano_do_espectro(painel, vista, dados)
    if desenhista == "generico":
        if painel.congelado is not None:
            return _Plano(painel, "depois")
        grafico = o_generico(dados, vista)
        if grafico is None or grafico.vazio:
            return _Plano(painel, "sem_dados")
        return _Plano(painel, "generico", generico=grafico)
    return _Plano(painel, "depois")


def _plano_do_tempo(painel: Painel, vista: VistaSalva, dados: DadosDaFigura) -> _Plano:
    por_faixa: dict[int, list[SerieDoTempo]] = {}
    sobrepor = bool(vista.opcoes.get("sobrepor", False))
    for t in vista.tracos:
        if t.receita.visivel and (s := dados.tempo(vista, t.receita)) is not None and s.piramide.n_amostras:
            por_faixa.setdefault(0 if sobrepor else t.receita.faixa, []).append(
                s if s.traco == t.id else replace(s, traco=t.id)
            )
    if not por_faixa:
        return _Plano(painel, "sem_dados")
    todas = [s for series in por_faixa.values() for s in series]
    janela = _janela_da_vista(painel, vista, dados) or (
        min(s.t0 + s.inicio / s.taxa_hz for s in todas),
        max(s.t0 + (s.inicio + s.piramide.n_amostras - 1) / s.taxa_hz for s in todas),
    )
    faixas = []
    for numero in sorted(por_faixa):
        series = por_faixa[numero]
        unidades, grandezas = {s.unidade for s in series}, {s.grandeza for s in series}
        unidade = next(iter(unidades)) if len(unidades) == 1 else ""
        grandeza = next(iter(grandezas)) if len(unidades) == 1 and len(grandezas) == 1 else ""
        faixas.append(_Faixa(series, unidade, _limites_do_tempo(series, janela), grandeza, numero))
    if painel.limites_y and len(faixas) == 1:
        faixas[0].limites_y = painel.limites_y
    visiveis = tuple(a for a in vista.anotacoes if not a.oculta)
    anotacoes = tuple(replace(a, faixa=0) for a in visiveis) if sobrepor else visiveis
    return _Plano(painel, "tempo", janela, faixas=faixas, anotacoes=anotacoes)


def _limites_do_tempo(series: list[SerieDoTempo], janela: tuple[float, float]) -> tuple[float, float]:
    mn, mx = math.inf, -math.inf
    for s in series:
        a = math.ceil((janela[0] - s.t0) * s.taxa_hz) - s.inicio  # só as de dentro da janela
        z = math.floor((janela[1] - s.t0) * s.taxa_hz) - s.inicio + 1
        e = extremos(s.piramide, s.amostras, max(0, a), min(s.piramide.n_amostras, z))
        if e is not None:
            v = (e[0] * s.escala + s.deslocamento, e[1] * s.escala + s.deslocamento)
            mn, mx = min(mn, *v), max(mx, *v)
    return _com_folga(mn, mx)


def _plano_do_espectro(painel: Painel, vista: VistaSalva, dados: DadosDaFigura) -> _Plano:
    if painel.congelado is not None:
        return _Plano(painel, "espectro_congelado")
    series = list(dados.espectros(vista))
    if not series:
        return _Plano(painel, "sem_dados")
    log = series[0].frequencia_log if not painel.escala_x else painel.escala_x == "log"
    f_min = min(s.desenho.primeira_positiva if log else s.desenho.f0 for s in series)
    f_max = max(s.desenho.f0 + s.desenho.df * (len(s.desenho.niveis) - 1) for s in series)
    janela = _janela_da_vista(painel, vista, dados) or (f_min, f_max)
    # Grandezas diferentes (a tensão em dBV e a corrente em dBA) nunca dividem um eixo: a unidade da primeira série
    # fica à esquerda, e as outras vão para o eixo da direita, com o rótulo delas.
    esquerda = [s for s in series if s.rotulo_y == series[0].rotulo_y]
    direita = [s for s in series if s.rotulo_y != series[0].rotulo_y]
    limites_y = painel.limites_y or _limites_do_espectro(esquerda, janela)
    rotulo_y2 = " · ".join(dict.fromkeys(s.rotulo_y for s in direita))
    return _Plano(
        painel,
        "espectro",
        janela,
        espectros=esquerda,
        log=log,
        limites_y=limites_y,
        rotulo_y=series[0].rotulo_y,
        anotacoes=tuple(a for a in vista.anotacoes if not a.oculta),
        direita=direita,
        limites_y2=_limites_do_espectro(direita, janela) if direita else None,
        rotulo_y2=rotulo_y2,
    )


def _limites_do_espectro(series: list[SerieDoEspectro], janela: tuple[float, float]) -> tuple[float, float]:
    mn, mx = math.inf, -math.inf
    for s in series:
        d = s.desenho
        a = max(0, math.ceil((janela[0] - d.f0) / d.df))
        z = min(len(d.niveis), math.floor((janela[1] - d.f0) / d.df) + 1)
        trecho = d.niveis[a:z][np.isfinite(d.niveis[a:z])]
        if len(trecho):
            mn, mx = min(mn, float(trecho.min())), max(mx, float(trecho.max()))
    return _com_folga(mn, mx)


def pontos(figura: Figura, vistas: Mapping[str, VistaSalva], dados: DadosDaFigura) -> int:
    """Quantos pontos as curvas da figura têm na janela de cada painel: o que "todos os pontos" desenha (e o que deixa
    o arquivo vetorial grande)."""
    planos = [_plano(p, vistas, dados) for p in figura.em_ordem()]
    _compartilhar(planos, figura)
    total = 0
    for plano in planos:
        inset = plano.painel.inset if plano.tipo in ("tempo", "espectro") else None
        for janela, faixas in (
            (plano.janela, plano.faixas),
            *(((inset.limites_x, [_faixa_do_inset(plano, inset)]),) if inset else ()),
        ):
            for faixa in faixas:
                for s in faixa.series:
                    a = math.ceil((janela[0] - s.t0) * s.taxa_hz) - s.inicio
                    z = math.floor((janela[1] - s.t0) * s.taxa_hz) - s.inicio + 1
                    total += max(0, min(s.piramide.n_amostras, z) - max(0, a))
            if plano.tipo == "espectro":
                for s in plano.espectros:
                    d = s.desenho
                    a = max(0, math.floor((janela[0] - d.f0) / d.df))
                    z = min(len(d.niveis), math.ceil((janela[1] - d.f0) / d.df) + 1)
                    total += max(0, z - a)
    return total


def _faixa_do_inset(plano: _Plano, inset) -> _Faixa:
    """A faixa que o inset amplia (a última, se ele pede uma que a vista não tem mais); o espectro não tem faixas."""
    return plano.faixas[min(inset.faixa, len(plano.faixas) - 1)] if plano.faixas else _Faixa([], "", (0.0, 1.0))


def _compartilhar(planos: list[_Plano], figura: Figura) -> None:
    """Os painéis que dividem um eixo passam a ter a mesma janela (a união) ou os mesmos limites do y (a união)."""
    if figura.eixos_x_compartilhados:
        for grupo in _grupos(planos, lambda p: p.chave_x):
            janela = (min(p.janela[0] for p in grupo), max(p.janela[1] for p in grupo))
            for p in grupo:
                p.janela = janela
    if figura.eixos_y_compartilhados:
        for grupo in _grupos(planos, lambda p: p.chave_y):
            limites = [p.faixas[0].limites_y if p.tipo == "tempo" else p.limites_y for p in grupo]
            ditos = [v for v in limites if v is not None]
            uniao = (min(v[0] for v in ditos), max(v[1] for v in ditos))
            for p in grupo:
                if p.tipo == "tempo":
                    p.faixas[0].limites_y = uniao
                else:
                    p.limites_y = uniao


def _grupos(planos: list[_Plano], chave) -> list[list[_Plano]]:
    grupos: dict[tuple, list[_Plano]] = {}
    for p in planos:
        if (k := chave(p)) is not None:
            grupos.setdefault(k, []).append(p)
    return [g for g in grupos.values() if len(g) > 1]
