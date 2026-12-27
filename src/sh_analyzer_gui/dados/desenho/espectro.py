"""O desenhista do espectro: as curvas em escala de frequência, o inset e as anotações. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..figura import Figura
from .anotacoes import _anotar, _eixo_do_inset
from .base import _Curva, _Plano
from .eixos import _eixo_de_cima
from .estilo import _aplicar_a_paleta, _escala_y_log, _numeros, _numeros_do_log, _NumerosDoIdioma, _prefixo, _rotulo
from .legendas import _legenda, _ordem_dos_marcadores
from .planos import _limites_do_espectro
from .tempo import _plotar

if TYPE_CHECKING:
    from ...dados.figura import Inset

    pass


def _desenhar_o_espectro(eixo, plano: _Plano, figura: Figura, textos: dict, suavizar: bool) -> list[_Curva]:
    from matplotlib.ticker import NullFormatter  # sob demanda (EST-04): importar o desenho não carrega o Matplotlib

    _aplicar_a_paleta(plano, figura)
    painel = plano.painel
    fator_x, prefixo_x = _prefixo("Hz", max(abs(plano.janela[0]), abs(plano.janela[1])), painel.prefixo_x)
    ordem = _ordem_dos_marcadores(painel, [s.traco for s in plano.espectros + plano.direita])
    direito = eixo.twinx() if plano.direita else None
    curvas, linhas = [], []
    for alvo, series in ((eixo, plano.espectros), (direito, plano.direita)):
        for s in series:
            assert alvo is not None  # o da direita existe quando há séries nele
            linha = _plotar(
                alvo,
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
            d = s.desenho
            curvas.append(
                _Curva(linha, alvo, d.niveis, d.piramide, d.f0, d.df, fator_x, desenho_log=d if plano.log else None)
            )
    if plano.log:
        eixo.set_xscale("log")
    eixo.set_xlim(plano.janela[0] * fator_x, plano.janela[1] * fator_x)
    eixo.set_ylim(*plano.y)
    eixo._sh_eixo = (fator_x, 1.0, True, True)
    for ax in filter(None, (eixo, direito)):
        ax._sh_ate_a_borda = True  # um nível em dB não tem zero que sirva de base
    _numeros(eixo, figura.separador_decimal, painel.numeros_y)
    if plano.log:
        eixo.xaxis.set_major_formatter(_numeros_do_log(figura.separador_decimal))
        eixo.xaxis.set_minor_formatter(NullFormatter())
    if painel.escala_y == "log":
        _escala_y_log(eixo, figura.separador_decimal)
    _eixo_de_cima(eixo, painel, fator_x, figura)
    eixo.set_xlabel(_rotulo(textos["frequencia"], painel.nome_x, f"{prefixo_x}Hz"))
    eixo.set_ylabel(_rotulo(textos["nivel"], painel.nome_y, plano.rotulo_y))
    if direito is not None and plano.limites_y2 is not None:
        direito.set_ylim(*plano.limites_y2)
        # Só o y: o x é o mesmo objeto do eixo da esquerda (a escala log e o formatador dele).
        direito.yaxis.set_major_formatter(_NumerosDoIdioma(figura.separador_decimal))
        direito.set_ylabel(_rotulo(textos["nivel"], None, plano.rotulo_y2))
    _legenda(eixo, painel, linhas)
    if painel.inset is not None:
        curvas += _inset_do_espectro(eixo, painel.inset, plano, figura, suavizar, fator_x)
    for a in plano.anotacoes:
        _anotar(eixo, a, fator_x, 1.0, figura, frequencia=True)
    return curvas


def _inset_do_espectro(
    eixo, inset: Inset, plano: _Plano, figura: Figura, suavizar: bool, fator_x: float
) -> list[_Curva]:
    painel = plano.painel
    dentro = eixo.inset_axes(inset.posicao)
    eixo._sh_inset = tuple(inset.posicao)  # a legenda automática foge dele
    dentro._sh_e_inset = dentro._sh_ate_a_borda = True
    ordem = _ordem_dos_marcadores(painel, [s.traco for s in plano.espectros])
    curvas = []
    for s in plano.espectros:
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
        d = s.desenho
        curvas.append(
            _Curva(linha, dentro, d.niveis, d.piramide, d.f0, d.df, fator_x, desenho_log=d if plano.log else None)
        )
    limites_y = inset.limites_y or _limites_do_espectro(plano.espectros, inset.limites_x)
    _eixo_do_inset(
        eixo,
        dentro,
        inset,
        figura,
        (inset.limites_x[0] * fator_x, inset.limites_x[1] * fator_x),
        limites_y,
        log=plano.log,
    )
    return curvas
