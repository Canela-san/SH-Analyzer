"""O desenhista do tempo: os traços reduzidos às colunas de pixel, o inset e as anotações. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from ..aparencia_do_traco import AparenciaDoTraco
from ..figura import EstiloDoTraco, Figura, Painel
from .anotacoes import _anotar, _eixo_do_inset, _rotulo_da_medida
from .aparencia import Vestido, estilo_do_traco, guardar_o_padrao
from .base import MARCADORES_POR_EIXO, _Curva, _Faixa, _Plano
from .estilo import (
    _aplicar_a_paleta,
    _fator_do_tempo,
    _nome_da_grandeza,
    _numeros,
    _prefixo,
    _rc_da_linha,
    _rotulo,
    _seguro,
)
from .legendas import _legenda, _ordem_dos_marcadores
from .planos import _faixa_do_inset, _limites_do_tempo

if TYPE_CHECKING:
    from ...dados.figura import Inset

    pass


def _plotar(
    eixo,
    painel: Painel,
    id_do_traco: str,
    cor: str,
    nome: str,
    tracejado: bool,
    suavizar: bool,
    ordem: tuple[int, int],
    da_paleta: tuple[str, str | None] | None = None,
    aparencia: AparenciaDoTraco | None = None,
):
    """Uma linha vazia (a redução a enche) com o estilo do traço no painel. ``ordem`` = (k, n): o k-ésimo dos n
    traços com marcador no eixo (os marcadores de um ficam entre os do outro). ``da_paleta``: a cor e o tracejado
    que a paleta da figura dá (o estilo do traço no painel ainda ganha dela). ``aparencia``: a do traço na Análise, que
    a paleta e o estilo do painel podem trocar."""
    e: EstiloDoTraco = painel.estilo_do_traco(id_do_traco)
    if da_paleta is not None:
        cor = da_paleta[0]
    aparencia = aparencia or AparenciaDoTraco()
    if e.preencher is not None and e.preencher != (aparencia.desenho == "area"):
        aparencia = replace(aparencia, desenho="area" if e.preencher else "linha")
    base = _rc_da_linha()
    herdado = estilo_do_traco(aparencia, base)
    tracejado_padrao = herdado.pop("linestyle", "--" if tracejado else "-")
    if da_paleta is not None and da_paleta[1] and tracejado_padrao != "None":
        tracejado_padrao = da_paleta[1]
    espessura_padrao = herdado.pop("linewidth", base)
    estilo = herdado | {
        "color": e.cor or cor,
        "linestyle": e.tracejado or tracejado_padrao,
        "linewidth": e.espessura_pt if e.espessura_pt is not None else espessura_padrao,
        "label": _seguro(e.nome if e.nome is not None else nome),
        "antialiased": suavizar,
    }
    if e.marcador:
        espessura = e.espessura_pt if e.espessura_pt is not None else base
        passo = 1.0 / MARCADORES_POR_EIXO
        k, n = ordem
        estilo.update(marker=e.marcador, markersize=2.5 + 2.5 * espessura, markevery=(passo * k / max(n, 1), passo))
    com_mais = not aparencia.simples
    contorno = Vestido.por_baixo(eixo, aparencia) if com_mais else None
    (linha,) = eixo.plot([], [], **estilo)
    guardar_o_padrao(linha, estilo["linestyle"])
    linha._sh_traco, linha._sh_painel = id_do_traco, painel.id
    # O estilo sem o do painel: o retoque (``dados/retoque.py``) volta a ele quando o painel desfaz o dele.
    linha._sh_padrao = {
        "color": cor,
        "linestyle": tracejado_padrao,
        "linewidth": espessura_padrao,
        "label": _seguro(nome),
    }
    if com_mais:
        linha._sh_vestido = vestido = Vestido(linha, eixo, aparencia, base, com_marcas=not e.marcador)
        vestido.contorno = contorno
        vestido.por_cima()
    return linha


def _desenhar_o_tempo(eixos: list, plano: _Plano, figura: Figura, textos: dict, suavizar: bool) -> list[_Curva]:
    _aplicar_a_paleta(plano, figura)
    janela, painel = plano.janela, plano.painel
    fator_x, unidade_x = _fator_do_tempo(janela, painel.prefixo_x)
    um_y = len(plano.faixas) == 1
    curvas, todas = [], []
    for eixo, faixa in zip(eixos, plano.faixas, strict=True):
        y0, y1 = faixa.limites_y
        fator_y, prefixo = _prefixo(faixa.unidade, max(abs(y0), abs(y1)), painel.prefixo_y if um_y else None)
        ordem = _ordem_dos_marcadores(painel, [s.traco for s in faixa.series])
        linhas = []
        for s in faixa.series:
            linha = _plotar(
                eixo,
                painel,
                s.traco,
                s.cor,
                s.nome,
                s.tracejado,
                suavizar,
                ordem[s.traco],
                plano.paleta.get(s.traco),
                s.aparencia,
            )
            linhas.append(linha)
            curvas.append(
                _Curva(
                    linha,
                    eixo,
                    s.amostras,
                    s.piramide,
                    s.t0 + s.inicio / s.taxa_hz,
                    1.0 / s.taxa_hz,
                    fator_x,
                    fator_y,
                    s.escala,
                    s.deslocamento,
                    s.inicio,
                )
            )
        eixo.set_ylim(y0 * fator_y, y1 * fator_y)
        eixo._sh_eixo = (fator_x, fator_y, True, um_y)
        nome = _nome_da_grandeza(faixa.unidade, faixa.grandeza, figura.idioma, textos)
        unidade = f"{prefixo}{faixa.unidade}" if faixa.unidade else ""
        eixo.set_ylabel(_rotulo(nome, painel.nome_y if um_y else None, unidade))
        _numeros(eixo, figura.separador_decimal, painel.numeros_y)
        if not painel.legenda.startswith("fora"):
            _legenda(eixo, painel, linhas)
        todas += linhas
    if painel.legenda.startswith("fora"):
        _legenda(eixos[0], painel, todas)
    eixos[0].set_xlim(janela[0] * fator_x, janela[1] * fator_x)
    eixos[-1].set_xlabel(_rotulo(textos["tempo"], painel.nome_x, unidade_x))
    fatores_y = [
        _prefixo(f.unidade, max(abs(f.limites_y[0]), abs(f.limites_y[1])), painel.prefixo_y if um_y else None)[0]
        for f in plano.faixas
    ]
    if painel.inset is not None:
        k = plano.faixas.index(_faixa_do_inset(plano, painel.inset))
        curvas += _inset_do_tempo(
            eixos[k], painel.inset, plano.faixas[k], plano, figura, suavizar, fator_x, fatores_y[k]
        )
    numeros = [f.numero for f in plano.faixas]
    for a in plano.anotacoes:
        if a.faixa in numeros:
            k = numeros.index(a.faixa)
            rotulo = _rotulo_da_medida(a, plano, plano.faixas[k], figura) if a.tipo == "medida" else None
            _anotar(
                eixos[k],
                a,
                fator_x,
                fatores_y[k],
                figura,
                frequencia=False,
                unidade_y=plano.faixas[k].unidade,
                rotulo=rotulo,
            )
    return curvas


def _inset_do_tempo(
    eixo, inset: Inset, faixa: _Faixa, plano: _Plano, figura: Figura, suavizar: bool, fator_x: float, fator_y: float
) -> list[_Curva]:
    painel = plano.painel
    dentro = eixo.inset_axes(inset.posicao)
    eixo._sh_inset = tuple(inset.posicao)  # a legenda automática foge dele
    dentro._sh_e_inset = True
    ordem = _ordem_dos_marcadores(painel, [s.traco for s in faixa.series])
    curvas = []
    for s in faixa.series:
        linha = _plotar(
            dentro,
            painel,
            s.traco,
            s.cor,
            s.nome,
            s.tracejado,
            suavizar,
            ordem[s.traco],
            plano.paleta.get(s.traco),
            s.aparencia,
        )
        curvas.append(
            _Curva(
                linha,
                dentro,
                s.amostras,
                s.piramide,
                s.t0 + s.inicio / s.taxa_hz,
                1.0 / s.taxa_hz,
                fator_x,
                fator_y,
                s.escala,
                s.deslocamento,
                s.inicio,
            )
        )
    y0, y1 = inset.limites_y or _limites_do_tempo(faixa.series, inset.limites_x)
    _eixo_do_inset(
        eixo,
        dentro,
        inset,
        figura,
        (inset.limites_x[0] * fator_x, inset.limites_x[1] * fator_x),
        (y0 * fator_y, y1 * fator_y),
    )
    return curvas
