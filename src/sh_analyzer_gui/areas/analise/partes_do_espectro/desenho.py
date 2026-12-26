"""O desenho da vista de espectro: as curvas e as faixas mín/máx, as envoltórias, as marcas dos harmônicos, os limites do Y, as frequências e o tema.

Um mixin da ``VistaDeEspectro`` (EST-02): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import math
from collections.abc import Callable
from typing import TYPE_CHECKING

import numpy as np
import pyqtgraph as pg
import supraharmonicos.api as api
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from shiboken6 import isValid

from ....componentes.numeros import formatar_si
from ....dados import espectros as esp
from ....dados.cadeia import CorrecaoSonda
from ....dados.limites import FAIXAS_CENELEC
from ....graficos.curva_com_pincel import CurvaComPincel
from ....graficos.saltos import saltar
from ....graficos.traco_lod import TracoLOD, altura_do_traco
from ....modelo.objetos import Traco
from ....tema.aplicar import aparencia
from ....tema.fontes import fonte_da_interface
from ....tema.tokens import TAMANHOS, Tema, cor_da_receita
from .comuns import OPACIDADE_DA_FAIXA, LinhasVerticais, ResultadoDoTraco

if TYPE_CHECKING:
    from ..vista_espectro import VistaDeEspectro


class DesenhoDaVistaDeEspectro:
    def _desenhar_faixas(self: VistaDeEspectro) -> None:
        """As faixas A a D da EN 50065-1, atrás dos traços (fora do ajuste automático), com a letra no alto."""
        if not hasattr(self, "_faixas"):
            self._faixas = []
            for nome, _f0, _f1 in FAIXAS_CENELEC:
                regiao = pg.LinearRegionItem(movable=False)
                regiao.setZValue(-20)
                for linha in regiao.lines:
                    linha.setPen(pg.mkPen(None))
                rotulo = pg.InfiniteLine(
                    angle=90,
                    movable=False,
                    pen=pg.mkPen(None),
                    label=nome,
                    labelOpts={"position": 0.96, "anchors": [(0.5, 0), (0.5, 0)]},
                )
                rotulo.setZValue(-19)
                self.grafico.addItem(regiao, ignoreBounds=True)
                self.grafico.addItem(rotulo, ignoreBounds=True)
                self._faixas.append((regiao, rotulo))
            self._colorir_faixas(aparencia().tema)
        ligadas = self.opcoes.faixas_cenelec
        for (regiao, rotulo), (_nome, f0, f1) in zip(self._faixas, FAIXAS_CENELEC, strict=True):
            regiao.setVisible(ligadas)
            rotulo.setVisible(ligadas)
            if ligadas:
                regiao.setRegion((self._x(f0), self._x(f1)))
                rotulo.setValue(self._x(math.sqrt(f0 * f1)) if self.opcoes.frequencia_log else self._x((f0 + f1) / 2))

    def _colorir_faixas(self: VistaDeEspectro, t: Tema) -> None:
        for k, (regiao, rotulo) in enumerate(getattr(self, "_faixas", ())):
            cor = QColor(t.mudo)
            cor.setAlpha(30 if k % 2 == 0 else 16)
            regiao.setBrush(pg.mkBrush(cor))
            rotulo.label.setColor(QColor(t.mudo))
            rotulo.label.setFont(fonte_da_interface(TAMANHOS["secundario"]))

    def _x(self: VistaDeEspectro, f: float) -> float:
        """A posição de ``f`` no eixo (log10 na frequência logarítmica: é como o PyQtGraph posiciona os itens)."""
        return math.log10(max(f, 1e-12)) if self.opcoes.frequencia_log else f

    def _desenhar(self: VistaDeEspectro) -> None:
        t = aparencia().tema
        o = self.opcoes
        prontos = [r for r in self.resultados if r.desenho is not None]
        for traco in [tr for tr in self.curvas if tr not in {r.traco for r in prontos}]:
            self.grafico.removeItem(self.curvas.pop(traco))
        vb = self.grafico.getViewBox()
        trocou_o_log = self._log_desenhado is not None and self._log_desenhado != o.frequencia_log
        faixa_hz = None
        if trocou_o_log:
            x0, x1 = vb.viewRange()[0]
            faixa_hz = (10.0**x0, 10.0**x1) if self._log_desenhado else (x0, x1)
        self.grafico.setLogMode(x=o.frequencia_log, y=False)
        if trocou_o_log or self._log_desenhado is None:
            self.anotacoes.refazer()  # as posições no eixo mudaram (o log10 da frequência)
        self._log_desenhado = o.frequencia_log
        if faixa_hz is not None:
            # O PyQtGraph liga o ajuste automático ao trocar a escala: a mesma faixa de frequências, na escala nova.
            vb.disableAutoRange()
            vb.setXRange(*self._faixa_no_eixo(faixa_hz, prontos), padding=0)
        self.cursores.reposicionar()
        self._desenhar_faixas()
        for r in prontos:
            self._curva(r, QColor(cor_da_receita(r.traco.receita, t)))
        self.escalas.definir_itens({r.traco: self.curvas[r.traco] for r in prontos})
        self.escalas.definir_selecao(self.selecao.tracos)
        self._prontos_desenhados = prontos
        self._redesenhar_marcas()
        if o.frequencia_log:
            self._atualizar_envoltorias(inteira=True)
        if self._ajustar and prontos:
            self._ajustar = self._ajustar_y = False
            vb.autoRange(padding=0.02)
            if self._faixa_pedida is not None:  # a do projeto: o x dela, o y do ajuste
                self.mostrar_frequencias(*self._faixa_pedida)
            if self._y_pedido is not None:  # e o y dele, se guardou
                vb.setYRange(*self._y_pedido, padding=0)
                self._y_pedido = None
        elif self._ajustar_y and prontos:
            self._ajustar_y = False
            limites = list(self._limites_y_visiveis(prontos).values())
            if limites:
                vb.setYRange(min(a for a, _ in limites), max(b for _, b in limites), padding=0.05)
            # O Y mede outra coisa: a escala própria de antes não vale (depois do ajuste, que a acompanharia).
            self.escalas.igualar(self.escalas.tracos)
        elif prontos:
            self.escalas.manter(self._limites_y_visiveis(prontos))
        self._refazer_legenda()
        self._escalas_mudaram()
        self._mostrar_info()
        if self.cursores.ligados:
            self.emitir_regiao()  # os níveis nos cursores mudaram com o espectro

    def _faixa_no_eixo(self: VistaDeEspectro, faixa_hz: tuple[float, float], prontos) -> tuple[float, float]:
        """Uma faixa de frequências (Hz) no eixo x da escala atual; na log, a partir do primeiro bin acima de 0 Hz."""
        f0, f1 = faixa_hz
        if not self.opcoes.frequencia_log:
            return f0, f1
        menor = min((r.desenho.primeira_positiva for r in prontos), default=1.0)
        f0 = max(f0, menor)
        return math.log10(f0), math.log10(f1 if f1 > f0 else f0 * 10)  # vazia (toda abaixo de 0 Hz): uma década

    def _limites_y_visiveis(self: VistaDeEspectro, prontos) -> dict[Traco, tuple[float, float]]:
        """O mínimo e o máximo de cada espectro desenhado nas frequências visíveis (na unidade dele)."""
        x0, x1 = self.grafico.getViewBox().viewRange()[0]
        f0, f1 = (10.0**x0, 10.0**x1) if self.opcoes.frequencia_log else (x0, x1)
        limites = {}
        for r in prontos:
            d = r.curva
            i0 = max(0, math.ceil((f0 - d.f0) / d.df))
            i1 = min(len(d.niveis), math.floor((f1 - d.f0) / d.df) + 1)
            trecho = d.niveis[i0:i1] if i1 > i0 else d.niveis[:0]
            trecho = trecho[np.isfinite(trecho)]
            if len(trecho):
                limites[r.traco] = (float(trecho.min()), float(trecho.max()))
        return limites

    def _curva(self: VistaDeEspectro, r: ResultadoDoTraco, cor: QColor) -> None:
        """O item do traço: o ``TracoLOD`` sobre a pirâmide do espectro na frequência linear (os bins são uniformes:
        o bin ``i`` em ``f0 + i·df``); na log, uma curva com a envoltória por coluna."""
        d, item = r.curva, self.curvas.get(r.traco)
        ap, fundo = r.traco.receita.aparencia.no_espectro, QColor(aparencia().tema.afundada)
        if not self.opcoes.frequencia_log:
            if not isinstance(item, TracoLOD):
                if item is not None:
                    self.grafico.removeItem(item)
                item = TracoLOD(
                    d.piramide,
                    d.niveis,
                    1.0 / d.df,
                    t0=d.f0,
                    cor=cor,
                    nome=r.traco.nome,
                    faixa_translucida=OPACIDADE_DA_FAIXA,
                    aparencia=ap,
                    fundo=fundo,
                )
                self.grafico.addItem(item)
                self.curvas[r.traco] = item
            elif item.dados[0] is not d.piramide:
                # A grade inteira do espectro novo: o espaçamento dos bins e o número deles mudam com o trecho e o
                # método (sem isso, um pico de 130 kHz aparecia em 377 kHz, e o eixo passava da Nyquist).
                item.definir_dados(d.piramide, d.niveis, taxa_hz=1.0 / d.df, t0=d.f0, n_total=len(d.niveis))
            item.definir_aparencia(ap, fundo)
            item.definir_cor(cor)
            item.setZValue(altura_do_traco(r.traco.receita, r.traco in self.selecao.tracos))
            return
        if not isinstance(item, CurvaComPincel):
            if item is not None:
                self.grafico.removeItem(item)
            item = CurvaComPincel(r.traco.nome)
            self.grafico.addItem(item)
            self.curvas[r.traco] = item
        item.definir_aparencia(ap, cor, fundo)
        item.setZValue(altura_do_traco(r.traco.receita, r.traco in self.selecao.tracos))

    def faixa_de_frequencia(self: VistaDeEspectro) -> tuple[float, float]:
        """A frequência visível (Hz), na escala linear ou na log."""
        x0, x1 = self.grafico.getViewBox().viewRange()[0]
        return (10.0**x0, 10.0**x1) if self.opcoes.frequencia_log else (x0, x1)

    def mostrar_frequencias(self: VistaDeEspectro, f0: float, f1: float, animar: bool = False) -> None:
        """Mostra ``[f0, f1]`` (Hz) no eixo da frequência, sem mexer no Y (os eixos ligados da grade, a janela do
        projeto); na escala log, o que fica abaixo de 0 Hz não aparece. Sem espectro ainda, fica pedida: vale quando
        o primeiro chegar, no lugar do ajuste automático do x. ``animar``: um salto programado (MOV-06)."""
        if not self.resultados:
            self._faixa_pedida = (f0, f1)
            return
        self._faixa_pedida = None
        if self.opcoes.frequencia_log:
            if f1 <= 0:
                return
            f0 = f0 if f0 > 0 else f1 / 1e3
            f0, f1 = math.log10(f0), math.log10(f1)
        elif not f1 > f0:
            return
        vb = self.grafico.getViewBox()
        if animar:
            saltar([vb], lambda: vb.setXRange(f0, f1, padding=0))
        else:
            vb.setXRange(f0, f1, padding=0)

    def mostrar_y(self: VistaDeEspectro, y0: float, y1: float) -> None:
        """O Y do projeto: agora, com o espectro desenhado; sem ele, no primeiro desenho."""
        if not y1 > y0:
            return
        if self.resultados and not self._ajustar:
            self.grafico.getViewBox().setYRange(y0, y1, padding=0)
        else:
            self._y_pedido = (float(y0), float(y1))

    @property
    def tem_dados(self: VistaDeEspectro) -> bool:
        return bool(self.resultados)

    def _zoom_mudou(self: VistaDeEspectro, *_) -> None:
        if isValid(self):
            self.barra_do_traco.hide()
            self.frequenciaMudou.emit(*self.faixa_de_frequencia())
        if self.opcoes.frequencia_log:
            self._espera_da_envoltoria.start()

    def _atualizar_envoltorias(self: VistaDeEspectro, inteira: bool = False) -> None:
        """Na frequência log, a envoltória de cada traço para as colunas da faixa visível (com meia faixa de folga
        de cada lado: o pan curto não espera)."""
        if not isValid(self) or not self.opcoes.frequencia_log:
            return
        vb = self.grafico.getViewBox()
        tela = self.grafico.devicePixelRatioF() or 1.0
        colunas = max(64, int(vb.width() * tela))
        for r in self.resultados:
            item = self.curvas.get(r.traco)
            if r.desenho is None or not isinstance(item, CurvaComPincel):
                continue
            d = r.desenho
            if inteira:
                f_min, f_max = d.primeira_positiva, d.f0 + d.df * (len(d.niveis) - 1)
            else:
                x0, x1 = vb.viewRange()[0]
                largura = x1 - x0
                f_min, f_max = 10 ** max(x0 - largura / 2, -300.0), 10 ** min(x1 + largura / 2, 300.0)
            f, niveis = esp.envoltoria_log(d, f_min, f_max, 2 * colunas)
            item.setData(np.log10(f), niveis)  # a curva não tem escala própria: já na posição do eixo

    def _redesenhar_marcas(self: VistaDeEspectro) -> None:
        """As marcas de todos os traços desenhados, cada uma na escala do seu traço."""
        if not isValid(self):
            return
        for item in self._marcas_desenhadas:
            self.grafico.removeItem(item)
        self._marcas_desenhadas = []
        t = aparencia().tema
        for k, r in enumerate(self._prontos_desenhados):
            if r.traco in self.curvas:
                self._desenhar_marcas(r, QColor(cor_da_receita(r.traco.receita, t)), k == 0, t)

    def _por_a_marca(self: VistaDeEspectro, item) -> None:
        self.grafico.addItem(item, ignoreBounds=True)
        self._marcas_desenhadas.append(item)

    def _desenhar_marcas(self: VistaDeEspectro, r: ResultadoDoTraco, cor: QColor, primeiro: bool, t: Tema) -> None:
        e, m, o, d = r.espectro, r.marcas, self.opcoes, r.curva
        assert e is not None and m is not None
        escala = self.escalas.escala(r.traco)

        def nivel(f: float) -> float:  # na vista: pela escala do traço
            return escala.y.na_vista(d.nivel_em(f))

        if m.picos:
            xs = [self._x(p.frequencia_hz) for p in m.picos]
            ys = [nivel(p.frequencia_hz) for p in m.picos]
            pontos = pg.ScatterPlotItem(xs, ys, symbol="t", size=9, brush=cor, pen=pg.mkPen(None))
            pontos.setZValue(20)
            self._por_a_marca(pontos)
            for p, x, y in zip(m.picos if primeiro else (), xs, ys, strict=False):
                texto = pg.TextItem(formatar_si(p.frequencia_hz, "Hz", 4), color=t.texto2, anchor=(0.5, 1.6))
                texto.setPos(x, y)
                self._por_a_marca(texto)
        if primeiro and math.isfinite(m.piso_db) and o.escala != "rms":
            piso = m.piso_db if o.escala == "db" else m.piso_db + float(d.niveis[0] - e.db[d.primeiro_bin])
            self._por_a_marca(
                pg.InfiniteLine(
                    pos=escala.y.na_vista(piso),
                    angle=0,
                    movable=False,
                    pen=pg.mkPen(QColor(t.mudo), width=1, style=Qt.PenStyle.DashLine),
                    label=self.tr("piso"),
                    labelOpts={"position": 0.97, "color": t.mudo, "anchors": [(1, 1), (1, 1)]},
                )
            )
        if primeiro and o.harmonicos and m.harmonicos_hz:
            self._desenhar_os_harmonicos(m.harmonicos_hz, nivel, t)
        if o.faixa_da_sonda:
            self._desenhar_a_faixa_da_sonda(r.traco, cor)

    def _desenhar_os_harmonicos(self: VistaDeEspectro, frequencias, nivel: Callable[[float], float], t: Tema) -> None:
        """Na cor de acento, por cima da curva (atrás dela, na borda do tema, sumiam no ruído), com a ordem no alto e
        um ponto no nível de cada harmônico."""
        cor_das_linhas = QColor(t.acento)
        cor_das_linhas.setAlphaF(0.55)
        xs = [self._x(f) for f in frequencias]
        linhas = LinhasVerticais(
            xs,
            pg.mkPen(cor_das_linhas, width=1, style=Qt.PenStyle.DashLine),
            rotulos=[str(h) for h in range(2, 2 + len(xs))],
            cor_do_texto=t.acento,
        )
        linhas.setZValue(5)
        pontos = pg.ScatterPlotItem(
            xs, [nivel(f) for f in frequencias], symbol="o", size=6, brush=QColor(t.acento), pen=pg.mkPen(None)
        )
        pontos.setZValue(19)
        for item in (linhas, pontos):
            self._por_a_marca(item)

    def _desenhar_a_faixa_da_sonda(self: VistaDeEspectro, traco: Traco, cor: QColor) -> None:
        """A faixa válida do perfil de sonda (na cor do traço), se a cadeia corrige a sonda."""
        etapa = next((s for s in traco.receita.cadeia.ligadas if isinstance(s, CorrecaoSonda)), None)
        if etapa is None:
            return
        try:
            fonte = self.projeto.fonte(traco.receita.fonte)
            perfil = etapa.perfil_usado(self.materializacoes.contexto(fonte, traco.receita.canal))
        except (KeyError, api.ErroSHAN):
            return
        faixa = perfil.faixa_valida if perfil is not None else None
        if perfil is None or faixa is None:
            return
        fundo = QColor(cor)
        fundo.setAlpha(22)
        regiao = pg.LinearRegionItem(
            [self._x(f) for f in faixa],
            movable=False,
            brush=fundo,
            pen=pg.mkPen(cor, width=1, style=Qt.PenStyle.DashLine),
        )
        regiao.setZValue(-19)
        regiao.setToolTip(
            self.tr("A faixa válida do perfil {} ({} a {})").format(
                perfil.id, formatar_si(faixa[0], "Hz", 3), formatar_si(faixa[1], "Hz", 3)
            )
        )
        self._por_a_marca(regiao)

    def _tema_mudou(self: VistaDeEspectro, t: Tema) -> None:
        if not isValid(self):
            return
        self.grafico.setBackground(QColor(t.afundada))
        for eixo in (self.eixo_x, self.eixo_y):
            eixo.aplicar_tema(t)
        self.grade.aplicar_tema(t)
        self.cursores.aplicar_tema(t)
        self._colorir_faixas(t)
        self.anotacoes.refazer()
        self.valor_no_mouse.setColor(QColor(t.texto))
        self.valor_no_mouse.fill = pg.mkBrush(QColor(t.elevada))
        if self.resultados:
            self._desenhar()
        # Os números escritos (o separador decimal pode ter mudado): a informação e as medidas dos cursores.
        self._mostrar_info()
        self.emitir_regiao()
