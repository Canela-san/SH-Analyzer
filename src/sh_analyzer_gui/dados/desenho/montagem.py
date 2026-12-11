"""A montagem da página: cada painel no lugar dele (a célula da grade, ou a caixa da prancheta), com os eixos que ele
divide com os outros. Parte do desenho das figuras (EST-04; a página é ``dados/desenho_da_figura.py``)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .. import figura as fig
from .eixos import _desenhar_a_imagem, _eixos_das_faixas, _eixos_soltos, _folgas, _so_os_de_fora
from .espectro import _desenhar_o_espectro
from .estilo import _aviso_no_eixo, _grade_secundaria, _seguro
from .generico import _desenhar_o_generico
from .legendas import _estilizar_os_textos
from .tempo import _desenhar_o_tempo

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from .base import _Curva, _Plano


class Montagem:
    """Os painéis de ``figura`` postos em ``mpl``, um :meth:`por` de cada vez. ``curvas``: as que a redução ainda vai
    ler; ``eixos_do_painel``: os eixos de cada um, de cima para baixo."""

    def __init__(self, mpl, figura: fig.Figura, textos: dict[str, str], suavizar: bool):
        self.mpl, self.figura, self.textos, self.suavizar = mpl, figura, textos, suavizar
        self.curvas: list[_Curva] = []
        self.eixos_do_painel: dict[str, list] = {}
        self._rotulos = figura.rotulos()
        self._grade = None if figura.livre else self._nova_grade()
        # De cada eixo compartilhado (a chave do plano): o primeiro, que os outros copiam, e todos, com a posição.
        self._primeiro_x: dict[tuple | None, Axes] = {}
        self._primeiro_y: dict[tuple | None, Axes] = {}
        self._eixos_x: dict[tuple, list] = {}
        self._eixos_y: dict[tuple, list] = {}

    def _nova_grade(self):
        figura = self.figura
        vao_x = vao_y = 0.02
        if figura.vao_mm is not None:
            vao_x, vao_y = figura.vao_mm / figura.largura_mm, figura.vao_mm / figura.altura_mm
        _folgas(self.mpl, vao_x, vao_y)
        return self.mpl.add_gridspec(
            figura.linhas,
            figura.colunas,
            height_ratios=figura.pesos_das_linhas or None,
            width_ratios=figura.pesos_das_colunas or None,
        )

    def _celula(self, p: fig.Painel):
        if self._grade is not None:
            return self._grade[p.linha : p.linha + p.linhas, p.coluna : p.coluna + p.colunas]
        # A prancheta: a área dos dados na caixa do painel, sem o leiaute da grade.
        x, y, w, h = fig.caixa_do_painel(self.figura, p)
        return self.mpl.add_gridspec(1, 1, left=x, right=x + w, bottom=1.0 - y - h, top=1.0 - y)[0, 0]

    def por(self, plano: _Plano) -> None:
        figura, p = self.figura, plano.painel
        kx = plano.chave_x if figura.eixos_x_compartilhados and not figura.livre else None
        ky = plano.chave_y if figura.eixos_y_compartilhados and not figura.livre else None
        eixos = self._desenhar(plano, self._celula(p), self._primeiro_x.get(kx), self._primeiro_y.get(ky))
        if kx is not None:
            self._primeiro_x.setdefault(kx, eixos[-1])
            self._eixos_x.setdefault(kx, []).append((p.linha + p.linhas, eixos[-1]))
        if ky is not None:
            self._primeiro_y.setdefault(ky, eixos[0])
            self._eixos_y.setdefault(ky, []).append((p.coluna, eixos[0]))
        if self._rotulos[p.id]:
            eixos[0].set_title(_seguro(self._rotulos[p.id]))
        if p.titulo:
            eixos[0].set_title(_seguro(p.titulo), loc="center")
        _estilizar_os_textos(eixos, p)
        _grade_secundaria(eixos, figura.estilo)
        self.eixos_do_painel[p.id] = eixos

    def _desenhar(self, plano: _Plano, celula, primeiro_x: Axes | None, primeiro_y: Axes | None) -> list:
        """Os eixos do painel, com o desenho do tipo dele."""
        if plano.tipo == "tempo":
            eixos = _eixos_das_faixas(self.mpl, celula, len(plano.faixas), primeiro_x, primeiro_y)
            self.curvas += _desenhar_o_tempo(eixos, plano, self.figura, self.textos, self.suavizar)
            return eixos
        if plano.tipo == "generico" and plano.generico is not None:
            eixos = _eixos_soltos(self.mpl, celula, len(plano.generico.eixos))
            _desenhar_o_generico(eixos, plano, self.figura)
            return eixos
        eixo = self.mpl.add_subplot(celula, sharex=primeiro_x, sharey=primeiro_y)
        if plano.tipo == "espectro":
            self.curvas += _desenhar_o_espectro(eixo, plano, self.figura, self.textos, self.suavizar)
        elif plano.tipo == "imagem":
            _desenhar_a_imagem(eixo, plano.painel, self.textos)
        else:
            _aviso_no_eixo(eixo, self.textos[plano.tipo])
        return [eixo]

    def terminar(self) -> None:
        """Os números dos eixos compartilhados, só nos de fora."""
        _so_os_de_fora(self._eixos_x, self._eixos_y)
